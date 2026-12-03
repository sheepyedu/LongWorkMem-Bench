package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
)

func fingerprintGroup(changes []change) (string, error) {
	data, e := json.Marshal(changes)
	if e != nil {
		return "", e
	}
	digest := sha256.Sum256(data)
	return hex.EncodeToString(digest[:]), nil
}

func (s *spool) atomicGroup(changes []change) error {
	if s.failed != nil {
		return s.failed
	}
	if len(changes) == 0 {
		return nil
	}
	raw, locations, err := frameBytes(changes, s.end)
	if err != nil {
		return err
	}
	return s.writeFrame(raw, locations, changes)
}
