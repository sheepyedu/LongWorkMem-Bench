package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
)

// The attended counter gives a clerk custody only while this carrier is
// running. An interrupted conversation returns all unfiled envelopes to
// circulation. A filed handback is permanent and can be reproduced on any
// subsequent edition. The ordinary numbered leases have different terms.
type counterRequest struct {
	Partition string `json:"partition"`
	Now       int64  `json:"now"`
	TTL       int64  `json:"ttl"`
	Limit     int    `json:"limit"`
}

type counterItem struct {
	Delivery
	Counterfoil string `json:"counterfoil,omitempty"`
	Lease       uint64 `json:"lease,omitempty"`
}

type counterReturn struct {
	ID          string `json:"id"`
	Counterfoil string `json:"counterfoil,omitempty"`
	Lease       uint64 `json:"lease,omitempty"`
}

type counterFiling struct {
	Now     int64           `json:"now"`
	Returns []counterReturn `json:"returns"`
}

func (e *entry) custodyEnd() int64 {
	if e.scheduled != nil && e.scheduled.counterEnd > e.Until {
		return e.scheduled.counterEnd
	}
	return e.Until
}

func (s *spool) checkout(r counterRequest) ([]counterItem, error) {
	if err := (leasePolicy{r.Partition, r.Now, r.TTL, r.Limit}).validate(); err != nil {
		return nil, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.failed != nil {
		return nil, s.failed
	}
	ids := s.index.candidates(r.Partition, r.Now, r.Limit)
	tickets := make([]counterItem, 0, len(ids))
	if len(ids) == 0 {
		return tickets, nil
	}
	// A prior numbered lease survives reopening. Supersede it durably, so
	// an old worker's late reply cannot close a newer clerk's delivery.
	for _, id := range ids {
		if s.entries[id].Token != 0 {
			rows, err := s.takeLocked(r.Partition, r.Now, r.TTL, r.Limit)
			if err != nil {
				return nil, err
			}
			for _, row := range rows {
				tickets = append(tickets, counterItem{Delivery: row.Delivery, Lease: row.Lease})
			}
			return tickets, nil
		}
	}
	var nonce [24]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		return nil, err
	}
	for _, id := range ids {
		record := s.entries[id]
		view, err := s.delivery(record)
		if err != nil {
			return nil, err
		}
		hash := sha256.New()
		hash.Write(nonce[:])
		hash.Write([]byte(id))
		tickets = append(tickets, counterItem{Delivery: view, Counterfoil: hex.EncodeToString(hash.Sum(nil))})
	}
	// Install custody only after the entire batch has been read successfully.
	for _, row := range tickets {
		record := s.entries[row.MessageID]
		record.scheduled.counterfoil = row.Counterfoil
		record.scheduled.counterEnd = r.Now + r.TTL
		s.index.updated(row.MessageID, record)
	}
	return tickets, nil
}
