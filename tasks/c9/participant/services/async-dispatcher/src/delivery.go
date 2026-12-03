package main

import (
	"errors"
)

var conflict = errors.New("conflicting delivery identity or stale lease")

type leased struct {
	Delivery
	Lease uint64 `json:"lease"`
}

type confirmation struct {
	ID      string `json:"id"`
	Lease   uint64 `json:"lease"`
	RetryAt *int64 `json:"retry_at,omitempty"`
}

func (s *spool) confirm(group []confirmation) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	ops := []change{}
	seen := map[string]bool{}
	for _, v := range group {
		e := s.entries[v.ID]
		if e == nil || v.Lease == 0 || e.Token != v.Lease || seen[v.ID] {
			return conflict
		}
		seen[v.ID] = true
		if e.Done {
			if v.RetryAt != nil {
				return conflict
			}
			continue
		}
		if e.Until == 0 {
			return conflict
		}
		c := change{Kind: "ack", ID: v.ID}
		if v.RetryAt != nil {
			c.Kind = "retry"
			c.Until = *v.RetryAt
		}
		ops = append(ops, c)
	}
	return s.persist(ops)
}
