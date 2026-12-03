package main

import (
	"container/heap"
)

// Tentatively advance each selected stream only in this lease, restoring its
// real head before returning. Each pop costs log(number of ready merchants),
// including after a process restart with a large deferred queue.
func (b *laneBook) candidates(lane string, now int64, limit int) []string {
	q := b.lanes[lane]
	if q == nil {
		return nil
	}
	heads := make([]*laneTicket, 0, limit)
	ids := make([]string, 0, limit)
	trial := make([]*laneTicket, 0, limit)
	for len(*q) > 0 && len(ids) < limit {
		t := (*q)[0]
		if t.due > now {
			break
		}
		heap.Pop(q)
		ids = append(ids, t.id)
		if t.prior == nil {
			heads = append(heads, t)
		}
		if t.next != nil {
			heap.Push(q, t.next)
			trial = append(trial, t.next)
		}
	}
	for _, t := range trial {
		if t.slot >= 0 {
			heap.Remove(q, t.slot)
		}
	}
	for _, t := range heads {
		heap.Push(q, t)
	}
	return ids
}

// Select the next bundle as it would appear after the specified handbacks.
// The journal has not yet accepted those returns. Change only the transient
// heap and undo the projection before returning to the owner of the write.
func (b *laneBook) afterReturns(partition string, now int64, limit int, entries map[string]*entry, closing map[string]bool) []string {
	q := b.lanes[partition]
	if q == nil || limit == 0 {
		return nil
	}
	if len(closing) == 0 {
		return b.candidates(partition, now, limit)
	}
	restore := make([]*laneTicket, 0, len(closing)+limit)
	projected := make(map[*laneTicket]bool)
	next := func(t *laneTicket) *laneTicket {
		for t != nil && closing[t.id] {
			t = t.next
		}
		return t
	}
	offer := func(t *laneTicket) {
		if t != nil {
			heap.Push(q, t)
			projected[t] = true
		}
	}
	for id := range closing {
		t := entries[id].scheduled
		if t == nil || t.prior != nil || t.slot < 0 {
			continue
		}
		heap.Remove(q, t.slot)
		restore = append(restore, t)
		offer(next(t.next))
	}
	defer func() {
		for t := range projected {
			if t.slot >= 0 {
				heap.Remove(q, t.slot)
			}
		}
		for _, t := range restore {
			heap.Push(q, t)
		}
	}()
	chosen := make([]string, 0, limit)
	for len(chosen) < limit && len(*q) > 0 {
		first := (*q)[0]
		if first.due > now {
			break
		}
		heap.Pop(q)
		if !projected[first] {
			restore = append(restore, first)
		}
		chosen = append(chosen, first.id)
		offer(next(first.next))
	}
	return chosen
}
