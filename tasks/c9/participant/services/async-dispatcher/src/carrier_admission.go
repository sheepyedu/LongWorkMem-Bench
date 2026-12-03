package main

import (
	"archcourt.local/platform/services/gateway-edge/src/wire"
	"bytes"
	"errors"
)

func sameBody(a, b []byte) bool {
	if bytes.Equal(a, b) {
		return true
	}
	x, e := wire.Normalize(a)
	if e != nil {
		return false
	}
	y, e := wire.Normalize(b)
	return e == nil && bytes.Equal(x, y)
}

func (s *spool) enqueue(items []Delivery) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	pending := make(map[string]Delivery)
	ops := make([]change, 0, len(items))
	for i := range items {
		m := items[i]
		if m.MessageID == "" || m.Partition == "" || len(m.Body) == 0 {
			return errors.New("incomplete envelope")
		}
		existing, ok := pending[m.MessageID]
		if e := s.entries[m.MessageID]; e != nil {
			loaded, err := s.delivery(e)
			if err != nil {
				return err
			}
			existing = loaded
			ok = true
		}
		if ok {
			if existing.Partition != m.Partition || existing.Trace != m.Trace || !sameBody(existing.Body, m.Body) {
				return conflict
			}
			continue
		}
		pending[m.MessageID] = m
		ops = append(ops, change{Kind: "put", Item: &items[i]})
	}
	return s.persist(ops)
}
