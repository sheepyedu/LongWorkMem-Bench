package main

import (
	"encoding/json"
	"errors"
	"fmt"
)

type groupedFrame struct {
	Format  string   `json:"format"`
	Changes []change `json:"changes"`
	Digest  string   `json:"digest"`
}

func (s *spool) replayLine(line []byte, start int64) error {
	var token struct {
		Format string `json:"format"`
		Kind   string `json:"kind"`
	}
	if e := json.Unmarshal(line, &token); e != nil {
		return e
	}
	if token.Format == "" {
		var ch change
		if e := json.Unmarshal(line, &ch); e != nil {
			return e
		}
		return s.apply(ch, checkedExtent(start, line))
	}
	if token.Format != "dispatch/atomic-v1" || token.Kind != "" {
		return errors.New("unrecognized carrier frame")
	}
	changes, e := readGroup(line)
	if e != nil {
		return e
	}
	locations, e := locateMembers(line, start, len(changes))
	if e != nil {
		return e
	}
	for i, op := range changes {
		if e = s.apply(op, locations[i]); e != nil {
			return e
		}
	}
	return nil
}

func readGroup(line []byte) ([]change, error) {
	var group groupedFrame
	if err := json.Unmarshal(line, &group); err != nil {
		return nil, err
	}
	if group.Format != "dispatch/atomic-v1" {
		return nil, errors.New("unknown grouped carrier edition")
	}
	expected, err := fingerprintGroup(group.Changes)
	if err != nil {
		return nil, err
	}
	if group.Digest != expected {
		return nil, fmt.Errorf("carrier transaction checksum mismatch")
	}
	return group.Changes, nil
}
