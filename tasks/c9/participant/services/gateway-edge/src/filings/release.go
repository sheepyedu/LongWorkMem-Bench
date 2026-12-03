package filings

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

// The carrier boundary has separate steps because a timeout can follow a
// successful delivery. Save prepared bytes before attempting a delivery.
type Carrier interface {
	Validate([]json.RawMessage, int64) error
	Prepare([]json.RawMessage, int64) (json.RawMessage, []string, error)
	Send(json.RawMessage) error
}

func (o office) progress(h Header) (Progress, error) {
	raw, err := json.Marshal(h)
	if err != nil {
		return Progress{}, err
	}
	status := Progress{File: h.File, State: "receiving", Declaration: digest(raw),
		Received: []int{}, Published: []int{}, Missing: []int{}}
	var order Closing
	ready, err := o.read("closing.json", &order)
	if err != nil {
		return status, err
	}
	if ready && (order.Header != h || order.Declaration != status.Declaration || len(order.Contents) != h.Pages) {
		return status, errors.New("closing book disagrees with the original declaration")
	}
	for n := 1; n <= h.Pages; n++ {
		_, err := os.Stat(filepath.Join(o.dir, pagePath(n, "contents")))
		if errors.Is(err, os.ErrNotExist) {
			status.Missing = append(status.Missing, n)
			continue
		}
		if err != nil {
			return status, err
		}
		status.Received = append(status.Received, n)
		var ack Acknowledgement
		ok, err := o.read(pagePath(n, "accepted"), &ack)
		if err != nil {
			return status, err
		}
		if ok {
			if !ready || ack.Page != n || ack.Content != order.Contents[n-1] || len(ack.Receipts) == 0 {
				return status, fmt.Errorf("page %d acknowledgement disagrees with the close", n)
			}
			status.Published = append(status.Published, n)
			status.Receipts = append(status.Receipts, ack.Receipts...)
		}
	}
	switch {
	case len(status.Published) == h.Pages:
		if len(status.Receipts) != h.Count {
			return status, errors.New("acknowledged count differs from declaration")
		}
		status.State = "released"
	case len(status.Published) > 0:
		status.State = "partially-published"
	case ready:
		status.State = "endorsed"
	case len(status.Missing) == 0:
		status.State = "assembled"
	}
	return status, nil
}

func (s *Store) Inspect(ref File) (Progress, error) {
	office, unlock, err := s.lock(ref)
	if err != nil {
		return Progress{}, err
	}
	defer unlock()
	h, err := office.header()
	if err != nil {
		return Progress{}, err
	}
	return office.progress(h)
}

func (s *Store) Publish(request Endorsement, c Carrier) (Progress, error) {
	o, unlock, err := s.lock(request.File)
	if err != nil {
		return Progress{}, err
	}
	defer unlock()
	header, err := o.header()
	if err != nil {
		return Progress{}, err
	}
	close, err := o.endorse(header, request.Declaration, c)
	if err != nil {
		return Progress{}, err
	}
	for part := 1; part <= header.Pages; part++ {
		if err = o.deliver(close, part, c); err != nil {
			return Progress{}, err
		}
	}
	return o.progress(header)
}
