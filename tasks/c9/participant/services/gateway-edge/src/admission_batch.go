package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
)

func decodeRecordBatch(line []byte, accept func(admissionRecord) error) error {
	var batch registrationBatch
	if e := json.Unmarshal(line, &batch); e != nil {
		return e
	}
	sum := sha256.Sum256(batch.Body)
	checksum, e := hex.DecodeString(batch.SHA)
	if e != nil || subtle.ConstantTimeCompare(checksum, sum[:]) != 1 {
		return errors.New("admission checksum mismatch")
	}
	var rows []admissionRecord
	if e = json.Unmarshal(batch.Body, &rows); e != nil {
		return e
	}
	for _, r := range rows {
		if r.Business == "" || r.Carrier == "" || r.Hash == "" || r.Expiry <= r.FirstSeen {
			return errors.New("invalid persisted admission")
		}
		if e = accept(r); e != nil {
			return e
		}
	}
	return nil
}
