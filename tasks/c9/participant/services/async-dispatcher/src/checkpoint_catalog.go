package main

import (
	"errors"
	"os"
	"sort"
	"strings"
)

type archiveEntry struct {
	Journal string `json:"journal"`
	Bytes   int64  `json:"bytes"`
}

type archiveQuery struct {
	After string `json:"after"`
	Limit int    `json:"limit"`
}

func archiveDir(path string) string {
	return path + ".closed"
}

func (s *spool) archivePage(q archiveQuery) (map[string]any, error) {
	if q.Limit < 1 || q.Limit > 128 || q.After != "" && !validJournal(q.After) {
		return nil, errors.New("invalid archived journal cursor")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	root := archiveDir(s.path)
	files, err := os.ReadDir(root)
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return nil, err
	}
	entries := []archiveEntry{}
	for _, f := range files {
		id, ok := strings.CutSuffix(f.Name(), ".jsonl")
		if !ok || !validJournal(id) || id <= q.After {
			continue
		}
		stat, err := f.Info()
		if err != nil {
			return nil, err
		}
		if stat.Mode().IsRegular() {
			entries = append(entries, archiveEntry{id, stat.Size()})
		}
	}
	sort.Slice(entries, func(i, j int) bool { return entries[i].Journal < entries[j].Journal })
	next := ""
	if len(entries) > q.Limit {
		entries = entries[:q.Limit]
		next = entries[q.Limit-1].Journal
	}
	return map[string]any{"entries": entries, "next": next}, nil
}
