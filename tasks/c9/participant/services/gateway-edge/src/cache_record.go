package main

import (
	"errors"
	"strconv"
)

type admissionRecord struct {
	Business  string `json:"business"`
	Hash      string `json:"terms_hash"`
	Carrier   string `json:"carrier"`
	FirstSeen int64  `json:"first_seen"`
	Expiry    int64  `json:"expiry"`
}

func newAdmission(e envelope, now int64, hash string) (admissionRecord, error) {
	bounds, err := admissionWindow(now)
	if err != nil {
		return admissionRecord{}, err
	}
	if len(e.Trace) == 0 || len(hash) == 0 {
		return admissionRecord{}, errors.New("admission identity unavailable")
	}
	return admissionRecord{Business: e.Trace, Hash: hash, Carrier: fingerprint(e.Trace, "carrier", strconv.FormatInt(now, 10)), FirstSeen: bounds.Start, Expiry: bounds.End}, nil
}
