package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"sort"
)

func identification(request shiftExchange) (string, error) {
	sorted := append([]confirmation{}, request.Returns...)
	sort.Slice(sorted, func(i, j int) bool { return sorted[i].ID < sorted[j].ID })
	request.Returns = sorted
	raw, err := json.Marshal(request)
	if err != nil {
		return "", err
	}
	digest := sha256.Sum256(raw)
	return hex.EncodeToString(digest[:]), nil
}

func (s *spool) originalFiling(id string, source payloadExtent) (shiftFiling, error) {
	if source.start < 0 || source.length < 1 || int64(source.length) > s.end-source.start {
		return shiftFiling{}, errors.New("shift receipt is outside the retained journal")
	}
	raw := make([]byte, source.length)
	if _, err := s.log.ReadAt(raw, source.start); err != nil {
		return shiftFiling{}, err
	}
	if err := source.verify(raw); err != nil {
		return shiftFiling{}, err
	}
	var c change
	if err := json.Unmarshal(raw, &c); err != nil {
		return shiftFiling{}, err
	}
	if c.Kind != "filed-shift" || c.ID != id || c.Filing == nil {
		return shiftFiling{}, errors.New("wrong shift receipt at journal address")
	}
	return *c.Filing, nil
}

func (s *spool) reproduceFiling(name, stamp string) (shiftReceipt, bool, error) {
	extent, present := s.shiftFiles[name]
	if !present {
		return shiftReceipt{}, false, nil
	}
	doc, err := s.originalFiling(name, extent)
	if err != nil {
		return shiftReceipt{}, true, err
	}
	if doc.Request != stamp {
		return shiftReceipt{}, true, conflict
	}
	result := shiftReceipt{Closed: doc.Closed, Reassigned: doc.Reassigned, Tickets: make([]leased, 0, len(doc.Granted))}
	for _, grant := range doc.Granted {
		entry := s.entries[grant.Carrier]
		if entry == nil || entry.Token < grant.Token {
			return shiftReceipt{}, true, errors.New("shift filing refers to an absent lease")
		}
		view, err := s.delivery(entry)
		if err != nil {
			return shiftReceipt{}, true, err
		}
		view.Available = grant.Available
		result.Tickets = append(result.Tickets, leased{Delivery: view, Lease: grant.Token})
	}
	return result, true, nil
}
