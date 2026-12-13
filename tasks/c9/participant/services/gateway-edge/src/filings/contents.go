package filings

import (
	"encoding/json"
	"fmt"
	"math/big"
)

type Leaf struct {
	Digest string            `json:"content"`
	Orders []json.RawMessage `json:"orders"`
}

type commercial struct {
	Office   string `json:"merchant_id"`
	Origin   string `json:"x_req_dedup_id"`
	Sequence int64  `json:"merchant_sequence"`
	Currency string `json:"currency"`
	Units    int64  `json:"gross_minor"`
	Mode     string `json:"action"`
}

type audit struct {
	keys  map[[2]string]bool
	last  map[string]int64
	total big.Int
	count int
}

func (s *Store) Receive(p Page) (Progress, error) {
	office, unlock, err := s.lock(p.File)
	if err != nil {
		return Progress{}, err
	}
	defer unlock()
	h, err := office.header()
	if err != nil {
		return Progress{}, err
	}
	if p.NumberInFile < 1 || p.NumberInFile > h.Pages {
		return Progress{}, fmt.Errorf("%w: undeclared page number", ErrInput)
	}
	body, err := leaf(p.Entries)
	if err != nil {
		return Progress{}, err
	}
	if err = newAudit().accept(h, body.Orders); err != nil {
		return Progress{}, err
	}
	if err = office.write(pagePath(p.NumberInFile, "contents"), body); err != nil {
		return Progress{}, err
	}
	return office.progress(h)
}

func (o office) page(index int, expected string) (Leaf, error) {
	var body Leaf
	ok, err := o.read(pagePath(index, "contents"), &body)
	if err != nil {
		return body, err
	}
	if !ok {
		return body, fmt.Errorf("%w: still awaiting page %d", ErrInput, index)
	}
	raw, err := json.Marshal(body.Orders)
	if err != nil {
		return body, err
	}
	if digest(raw) != body.Digest || (expected != "" && expected != body.Digest) {
		return body, fmt.Errorf("stored page %d differs from its issued digest", index)
	}
	return body, nil
}
