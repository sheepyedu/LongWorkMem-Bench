package main

import (
	"container/heap"
	"encoding/json"
)

type streamKey struct {
	partition string
	owner     string
}

type laneTicket struct {
	id          string
	stream      streamKey
	ordinal     uint64
	due         int64
	counterEnd  int64
	counterfoil string
	slot        int
	prior, next *laneTicket
}

type laneHeap []*laneTicket

type laneBook struct {
	ordinal uint64
	lanes   map[string]*laneHeap
	tails   map[streamKey]*laneTicket
}

func newLaneBook() *laneBook {
	return &laneBook{lanes: make(map[string]*laneHeap), tails: make(map[streamKey]*laneTicket)}
}

func ownerOf(d Delivery) string {
	if d.Partition != "booking.lifecycle" {
		return ""
	}
	var fields struct {
		Merchant string `json:"segment_code"`
	}
	if json.Unmarshal(d.Body, &fields) != nil {
		return ""
	}
	return fields.Merchant
}

// A merchant's next commercial message can travel alongside its predecessor
// in one lease. A different worker must wait until the predecessor has been
// durably handed off or becomes eligible again. Other merchants remain ready.
func (b *laneBook) add(id string, e *entry) {
	lane := e.Item.Partition
	q := b.lanes[lane]
	if q == nil {
		q = &laneHeap{}
		b.lanes[lane] = q
	}
	b.ordinal++
	key := streamKey{lane, ownerOf(e.Item)}
	t := &laneTicket{id: id, stream: key, ordinal: b.ordinal, due: e.Item.Available, slot: -1}
	e.scheduled = t
	if key.owner != "" {
		t.prior = b.tails[key]
		if t.prior != nil {
			t.prior.next = t
		}
		b.tails[key] = t
	}
	if t.prior == nil {
		heap.Push(q, t)
	}
}

func (b *laneBook) updated(id string, e *entry) {
	t := e.scheduled
	if t == nil {
		// A duplicate acknowledgement can follow a successful but unobserved reply.
		if !e.Done {
			b.add(id, e)
		}
		return
	}
	q := b.lanes[t.stream.partition]
	if e.Done {
		if t.slot >= 0 {
			heap.Remove(q, t.slot)
		}
		if t.prior != nil {
			t.prior.next = t.next
		}
		if t.next != nil {
			t.next.prior = t.prior
			if t.prior == nil {
				heap.Push(q, t.next)
			}
		}
		if t.stream.owner != "" && b.tails[t.stream] == t {
			if t.prior == nil {
				delete(b.tails, t.stream)
			} else {
				b.tails[t.stream] = t.prior
			}
		}
		t.prior, t.next, e.scheduled = nil, nil, nil
		return
	}
	t.due = e.Item.Available
	if end := e.custodyEnd(); end > t.due {
		t.due = end
	}
	if t.slot >= 0 {
		heap.Fix(q, t.slot)
	}
}
