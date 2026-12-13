package main

import (
	"errors"
)

// Consumer positions are ordinals assigned by the carrier, not journal positions.
// A client can page through receipts even after a gap or delayed return.
type offsetPage struct {
	After   uint64       `json:"after"`
	Through uint64       `json:"through"`
	More    bool         `json:"more"`
	Items   []offsetView `json:"items"`
}

type offsetView struct {
	Position     uint64 `json:"position"`
	Carrier      string `json:"carrier"`
	Trace        string `json:"trace_ref"`
	Lane         string `json:"lane"`
	State        string `json:"state"`
	Lease        uint64 `json:"lease"`
	NextEligible int64  `json:"next_eligible"`
}

type offsetQuery struct {
	Partition string
	After     uint64
	Through   uint64
	Now       int64
	Limit     int
	Only      string
}

func (s *spool) page(q offsetQuery) (offsetPage, error) {
	if q.Partition == "" || q.Now < 0 || q.Limit < 1 || q.Limit > 512 {
		return offsetPage{}, errors.New("invalid carrier page")
	}
	switch q.Only {
	case "", "closed", "leased", "delayed", "available":
	default:
		return offsetPage{}, errors.New("unknown delivery predicate")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	through := q.Through
	if through == 0 || through > uint64(len(s.order)) {
		through = uint64(len(s.order))
	}
	page := offsetPage{After: q.After, Through: through, Items: []offsetView{}}
	for i := q.After; i < through; i++ {
		id := s.order[i]
		e := s.entries[id]
		state := classifyEntry(e, q.Now)
		if e.Item.Partition != q.Partition || (q.Only != "" && q.Only != state) {
			continue
		}
		if len(page.Items) == q.Limit {
			page.More = true
			break
		}
		due := e.Item.Available
		if end := e.custodyEnd(); end > due {
			due = end
		}
		page.Items = append(page.Items, offsetView{i + 1, id, e.Item.Trace, e.Item.Partition, state, e.Token, due})
	}
	return page, nil
}
