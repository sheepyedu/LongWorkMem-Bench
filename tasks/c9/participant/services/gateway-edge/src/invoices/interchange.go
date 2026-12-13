package invoices

import (
	"encoding/json"
	"errors"
	"time"
)

func Read(contents string) ([]json.RawMessage, error) {
	s, err := newScanner(contents)
	if err != nil {
		return nil, err
	}
	unb, err := s.expect("UNB")
	if err != nil {
		return nil, err
	}
	if len(unb.fields) != 5 || len(unb.fields[0]) != 2 || unb.fields[0][0] != "UNOC" || unb.fields[0][1] != "3" {
		return nil, errors.New("unexpected invoice interchange agreement")
	}
	if _, err = unb.one(1); err != nil {
		return nil, err
	}
	recipient, err := unb.one(2)
	if err != nil || recipient != "ARCHCOURT" {
		return nil, errors.New("invoice addressed to another clearing office")
	}
	if len(unb.fields[3]) != 2 {
		return nil, errors.New("invalid interchange preparation date")
	}
	if _, err = time.Parse("0601021504", unb.fields[3][0]+unb.fields[3][1]); err != nil {
		return nil, errors.New("invalid interchange preparation time")
	}
	reference, err := unb.one(4)
	if err != nil {
		return nil, err
	}
	rows := []json.RawMessage{}
	messages := map[string]bool{}
	for {
		seg, ok, err := s.read()
		if err != nil {
			return nil, err
		}
		if !ok {
			return nil, errors.New("missing interchange trailer")
		}
		if seg.tag == "UNZ" {
			count, err := seg.one(0)
			if err != nil {
				return nil, err
			}
			n, err := integer(count, 1, 1024)
			if err != nil || int(n) != len(rows) {
				return nil, errors.New("interchange message count differs")
			}
			final, err := seg.one(1)
			if err != nil || final != reference {
				return nil, errors.New("wrong interchange control reference")
			}
			_, extra, err := s.read()
			if err != nil {
				return nil, err
			}
			if extra {
				return nil, errors.New("unexpected data after interchange")
			}
			return rows, nil
		}
		if seg.tag != "UNH" || len(rows) >= 1024 {
			return nil, errors.New("unexpected message at interchange level")
		}
		number, body, err := readMessage(s, seg)
		if err != nil {
			return nil, err
		}
		if messages[number] {
			return nil, errors.New("message control reference reused in interchange")
		}
		messages[number] = true
		rows = append(rows, body)
	}
}
