package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
)

type bridgeScope struct {
	Before      string `json:"from_journal"`
	After       string `json:"to_journal"`
	Partition   string `json:"partition"`
	ChangesOnly bool   `json:"changes_only"`
}

type bridgeRequest struct {
	bridgeScope
	Cursor string `json:"cursor,omitempty"`
	Limit  int    `json:"limit"`
}

type bridgeSummary struct {
	Compared     int            `json:"compared"`
	Unchanged    int            `json:"unchanged"`
	BeforeCount  int            `json:"before_count"`
	AfterCount   int            `json:"after_count"`
	BeforeClosed int            `json:"before_closed"`
	AfterClosed  int            `json:"after_closed"`
	Changes      map[string]int `json:"changes"`
}

type bridgePage struct {
	Scope   bridgeScope   `json:"scope"`
	ScopeID string        `json:"scope_seal"`
	BodyID  string        `json:"register_seal"`
	Summary bridgeSummary `json:"summary"`
	Rows    []bridgeEdge  `json:"rows"`
	Next    string        `json:"next,omitempty"`
}

type bridgeCursor struct {
	Scope    string `json:"scope"`
	AfterKey string `json:"after"`
}

func (b *bridgeSummary) fold(e bridgeEdge) {
	b.Compared++
	if e.Before != nil {
		b.BeforeCount++
		if e.Before.Done {
			b.BeforeClosed++
		}
	}
	if e.After != nil {
		b.AfterCount++
		if e.After.Done {
			b.AfterClosed++
		}
	}
	if len(e.Reasons) == 0 {
		b.Unchanged++
	}
	for _, reason := range e.Reasons {
		b.Changes[reason]++
	}
}

func (s *spool) compareClosed(r bridgeRequest) (bridgePage, error) {
	var result bridgePage
	if r.Limit < 1 || r.Limit > 256 {
		return result, errors.New("carrier comparison page must contain 1 to 256 entries")
	}
	scope, err := r.bridgeScope.digest()
	if err != nil {
		return result, err
	}
	after, err := r.cursor(scope)
	if err != nil {
		return result, err
	}
	left, err := loadClosedTape(s.path, r.Before)
	if err != nil {
		return result, err
	}
	defer left.log.Close()
	right, err := loadClosedTape(s.path, r.After)
	if err != nil {
		return result, err
	}
	defer right.log.Close()
	p, q := positions(left), positions(right)
	result.Scope = r.bridgeScope
	result.ScopeID = scope
	result.Summary.Changes = make(map[string]int)
	result.Rows = []bridgeEdge{}
	audit := sha256.New()
	encoder := json.NewEncoder(audit)
	found := after == ""
	more := false
	for _, id := range jointKeys(left, right) {
		l, err := faceAt(left, id, p[id])
		if err != nil {
			return result, err
		}
		v, err := faceAt(right, id, q[id])
		if err != nil {
			return result, err
		}
		if r.Partition != "" && (l == nil || l.Partition != r.Partition) && (v == nil || v.Partition != r.Partition) {
			continue
		}
		edge := difference(id, l, v)
		result.Summary.fold(edge)
		if err = encoder.Encode(edge); err != nil {
			return result, err
		}
		if r.ChangesOnly && len(edge.Reasons) == 0 {
			continue
		}
		if id == after {
			found = true
		}
		if id <= after {
			continue
		}
		if len(result.Rows) < r.Limit {
			result.Rows = append(result.Rows, edge)
		} else {
			more = true
		}
	}
	if !found {
		return result, errors.New("cursor does not identify an eligible row")
	}
	result.BodyID = hex.EncodeToString(audit.Sum(nil))
	if more {
		mark, err := json.Marshal(bridgeCursor{scope, result.Rows[len(result.Rows)-1].Key})
		if err != nil {
			return result, err
		}
		result.Next = string(mark)
	}
	return result, nil
}
