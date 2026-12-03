package main

func (h laneHeap) Len() int { return len(h) }

func (h laneHeap) Less(i, j int) bool {
	if h[i].due != h[j].due {
		return h[i].due < h[j].due
	}
	return h[i].ordinal < h[j].ordinal
}

func (h laneHeap) Swap(i, j int) {
	h[i], h[j] = h[j], h[i]
	h[i].slot = i
	h[j].slot = j
}

func (h *laneHeap) Push(v any) {
	t := v.(*laneTicket)
	t.slot = len(*h)
	*h = append(*h, t)
}

func (h *laneHeap) Pop() any {
	a := *h
	last := len(a) - 1
	t := a[last]
	a[last] = nil
	*h = a[:last]
	t.slot = -1
	return t
}
