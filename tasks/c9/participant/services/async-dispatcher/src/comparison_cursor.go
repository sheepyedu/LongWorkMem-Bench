package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
)

func (r bridgeScope) digest() (string, error) {
	if !validJournal(r.Before) || !validJournal(r.After) || len(r.Partition) > 160 {
		return "", errors.New("invalid carriers or partition in comparison")
	}
	raw, err := json.Marshal(r)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:]), nil
}

func (r bridgeRequest) cursor(scope string) (string, error) {
	if r.Cursor == "" {
		return "", nil
	}
	var mark bridgeCursor
	if err := json.Unmarshal([]byte(r.Cursor), &mark); err != nil {
		return "", errors.New("invalid comparison cursor")
	}
	if mark.Scope != scope || mark.AfterKey == "" {
		return "", errors.New("cursor belongs to another pair of closed books")
	}
	return mark.AfterKey, nil
}
