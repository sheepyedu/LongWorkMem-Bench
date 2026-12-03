package main

import (
	"errors"
)

func (s *spool) fileCounter(r counterFiling) ([]string, error) {
	if r.Now < 0 || r.Returns == nil || len(r.Returns) > 1024 {
		return nil, errors.New("invalid counter returns")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	accepted := make([]string, 0, len(r.Returns))
	ops := make([]change, 0, len(r.Returns))
	seen := make(map[string]bool, len(r.Returns))
	for _, receipt := range r.Returns {
		if receipt.ID == "" || seen[receipt.ID] || (receipt.Counterfoil == "") == (receipt.Lease == 0) {
			return nil, errors.New("each return requires one issued credential and a distinct delivery")
		}
		seen[receipt.ID] = true
		record := s.entries[receipt.ID]
		if record == nil {
			return nil, conflict
		}
		accepted = append(accepted, receipt.ID)
		if receipt.Lease != 0 {
			if record.Token != receipt.Lease || (!record.Done && record.Until == 0) {
				return nil, conflict
			}
			if !record.Done {
				ops = append(ops, change{Kind: "ack", ID: receipt.ID})
			}
			continue
		}
		if !validJournal(receipt.Counterfoil) {
			return nil, conflict
		}
		imprint := "attended/" + receipt.Counterfoil
		if record.Done {
			if record.Handoff != imprint {
				return nil, conflict
			}
			continue
		}
		ticket := record.scheduled
		if ticket == nil || ticket.counterfoil != receipt.Counterfoil || ticket.counterEnd <= r.Now {
			return nil, conflict
		}
		ops = append(ops, change{Kind: "handoff", ID: receipt.ID, Receipt: imprint})
	}
	if err := s.persist(ops); err != nil {
		return nil, err
	}
	return accepted, nil
}
