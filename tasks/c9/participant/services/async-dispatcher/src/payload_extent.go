package main

import (
	"io"
)

const ordinaryBodyBudget = 12 << 20

func (s *spool) retain(item *entry) {
	size := len(item.Item.Body)
	if size > s.bodyBudget-s.resident {
		item.Item.Body = nil
	} else {
		s.resident += size
	}
}

func (s *spool) discard(item *entry) {
	s.resident -= len(item.Item.Body)
	item.Item.Body = nil
}

type countedOutput struct {
	dst   io.Writer
	count int64
}

func (w *countedOutput) Write(b []byte) (int, error) {
	n, err := w.dst.Write(b)
	w.count += int64(n)
	return n, err
}
