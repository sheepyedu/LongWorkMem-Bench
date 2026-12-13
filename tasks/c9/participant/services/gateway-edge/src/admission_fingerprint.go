package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
)

func canonicalTerms(e envelope) (string, error) {
	canonical, err := json.Marshal(e.Body)
	if err != nil {
		return "", err
	}
	var compact bytes.Buffer
	if err = json.Compact(&compact, canonical); err != nil {
		return "", err
	}
	sum := sha256.Sum256(compact.Bytes())
	return hex.EncodeToString(sum[:]), nil
}
