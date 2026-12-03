package main

import (
	"errors"
)

// A returning shift clerk can hand back completed tickets and collect the next
// bundle in one visit. The return and the collection have separate durable
// commit points. A lost reply never undoes a completed return. An uncollected
// bundle becomes available again at its ordinary lease expiry.
type shiftExchange struct {
	Filing    string         `json:"filing,omitempty"`
	Partition string         `json:"partition"`
	Now       int64          `json:"now"`
	TTL       int64          `json:"ttl"`
	Limit     int            `json:"limit"`
	Returns   []confirmation `json:"returns"`
}

type shiftReceipt struct {
	Closed     []string `json:"closed"`
	Reassigned []string `json:"reassigned"`
	Tickets    []leased `json:"tickets"`
}

func (s *spool) exchange(r shiftExchange) (shiftReceipt, error) {
	receipt := shiftReceipt{Closed: []string{}, Reassigned: []string{}, Tickets: []leased{}}
	limit := r.Limit
	if limit == 0 {
		limit = 1
	} // A return-only visit still needs valid shift and expiry terms.
	if err := (leasePolicy{r.Partition, r.Now, r.TTL, limit}).validate(); err != nil {
		return receipt, err
	}
	if len(r.Returns) > 1024 {
		return receipt, errors.New("return bundle exceeds the shift limit")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	var stamp string
	if r.Filing != "" {
		if len(r.Filing) > 256 {
			return receipt, errors.New("issued shift number too long")
		}
		var err error
		stamp, err = identification(r)
		if err != nil {
			return receipt, err
		}
		if old, found, err := s.reproduceFiling(r.Filing, stamp); found || err != nil {
			return old, err
		}
	}
	seen := make(map[string]bool, len(r.Returns))
	changes := make([]change, 0, len(r.Returns))
	for _, c := range r.Returns {
		item := s.entries[c.ID]
		if item == nil || item.Item.Partition != r.Partition || c.RetryAt != nil || c.Lease == 0 || seen[c.ID] || c.Lease > item.Token {
			return shiftReceipt{}, conflict
		}
		seen[c.ID] = true
		if c.Lease < item.Token || (!item.Done && item.Until == 0) {
			receipt.Reassigned = append(receipt.Reassigned, c.ID)
			continue
		}
		receipt.Closed = append(receipt.Closed, c.ID)
		if !item.Done {
			changes = append(changes, change{Kind: "ack", ID: c.ID})
		}
	}
	if r.Filing != "" {
		return s.fileExchange(r, stamp, receipt, changes)
	}
	if err := s.persist(changes); err != nil {
		return shiftReceipt{}, err
	}
	if r.Limit == 0 {
		return receipt, nil
	}
	tickets, err := s.takeLocked(r.Partition, r.Now, r.TTL, r.Limit)
	receipt.Tickets = tickets
	return receipt, err
}

// A recorded visit returns the original receipt after a lost reply. An old
// receipt is evidence of the original fence, not an extension of its lifetime.
type issuedFence struct {
	Carrier   string `json:"carrier"`
	Token     uint64 `json:"token"`
	Available int64  `json:"available"`
}

type shiftFiling struct {
	Request    string        `json:"request_hash"`
	Closed     []string      `json:"closed"`
	Reassigned []string      `json:"reassigned"`
	Granted    []issuedFence `json:"granted"`
}

func (s *spool) fileExchange(r shiftExchange, stamp string, receipt shiftReceipt, acks []change) (shiftReceipt, error) {
	if s.failed != nil {
		return shiftReceipt{}, s.failed
	}
	closed := map[string]bool{}
	for _, ack := range acks {
		closed[ack.ID] = true
	}
	ids := s.index.afterReturns(r.Partition, r.Now, r.Limit, s.entries, closed)
	stored := shiftFiling{Request: stamp, Closed: receipt.Closed, Reassigned: receipt.Reassigned, Granted: make([]issuedFence, 0, len(ids))}
	operations := append([]change{}, acks...)
	for _, id := range ids {
		record := s.entries[id]
		view, err := s.delivery(record)
		if err != nil {
			return shiftReceipt{}, err
		}
		if record.Done || record.Until > r.Now || record.Item.Available > r.Now {
			return shiftReceipt{}, errors.New("ineligible projected carrier")
		}
		token := record.Token + 1
		if token == 0 {
			return shiftReceipt{}, errors.New("carrier fence exhausted")
		}
		receipt.Tickets = append(receipt.Tickets, leased{Delivery: view, Lease: token})
		operations = append(operations, change{Kind: "lease", ID: id, Until: r.Now + r.TTL, Token: token})
		stored.Granted = append(stored.Granted, issuedFence{Carrier: id, Token: token, Available: view.Available})
	}
	operations = append(operations, change{Kind: "filed-shift", ID: r.Filing, Filing: &stored})
	if err := s.persist(operations); err != nil {
		return shiftReceipt{}, err
	}
	return receipt, nil
}
