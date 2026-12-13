package filings

import (
	"encoding/json"
	"errors"
	"fmt"
	"math/big"
)

func (o office) endorse(h Header, claim string, c Carrier) (Closing, error) {
	form, _ := json.Marshal(h)
	if claim != digest(form) {
		return Closing{}, fmt.Errorf("%w: different file declaration", ErrConflict)
	}
	var prior Closing
	ok, err := o.read("closing.json", &prior)
	if err != nil {
		return Closing{}, err
	}
	if ok {
		if prior.Header != h || prior.Declaration != claim || len(prior.Contents) != h.Pages {
			return Closing{}, errors.New("file terms changed after endorsement")
		}
		return prior, nil
	}
	formBook := Closing{Header: h, Declaration: claim, Contents: make([]string, h.Pages)}
	checks := newAudit()
	for n := 1; n <= h.Pages; n++ {
		page, err := o.page(n, "")
		if err != nil {
			return Closing{}, err
		}
		if err = checks.accept(h, page.Orders); err != nil {
			return Closing{}, err
		}
		if err = c.Validate(page.Orders, h.Received); err != nil {
			return Closing{}, err
		}
		formBook.Contents[n-1] = page.Digest
	}
	if checks.count != h.Count || checks.total.Cmp(big.NewInt(h.Balance)) != 0 {
		return Closing{}, fmt.Errorf("%w: row count or signed face differs from declaration", ErrInput)
	}
	if err = o.write("closing.json", formBook); err != nil {
		return Closing{}, err
	}
	return formBook, nil
}

func (o office) deliver(closing Closing, part int, c Carrier) error {
	expected := closing.Contents[part-1]
	var prior Acknowledgement
	done, err := o.read(pagePath(part, "accepted"), &prior)
	if err != nil {
		return err
	}
	if done {
		if prior.Page != part || prior.Content != expected {
			return errors.New("previous publication names another page")
		}
		return nil
	}
	var flight Delivery
	ready, err := o.read(pagePath(part, "prepared"), &flight)
	if err != nil {
		return err
	}
	if !ready {
		body, err := o.page(part, expected)
		if err != nil {
			return err
		}
		data, receipts, err := c.Prepare(body.Orders, closing.Header.Received)
		if err != nil {
			return err
		}
		if len(receipts) != len(body.Orders) || len(data) == 0 {
			return errors.New("carrier produced an incomplete manifest")
		}
		flight = Delivery{part, expected, data, receipts}
		if err = o.write(pagePath(part, "prepared"), flight); err != nil {
			return err
		}
	}
	if flight.Page != part || flight.Content != expected || len(flight.Receipts) == 0 || len(flight.Carrier) == 0 {
		return fmt.Errorf("prepared delivery disagrees with page %d", part)
	}
	if err = c.Send(flight.Carrier); err != nil {
		return err
	}
	return o.write(pagePath(part, "accepted"), Acknowledgement{part, expected, flight.Receipts})
}
