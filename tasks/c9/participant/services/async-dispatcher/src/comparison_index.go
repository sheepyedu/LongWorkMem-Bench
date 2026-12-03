package main

import (
	"sort"
)

func positions(s *spool) map[string]int {
	result := make(map[string]int, len(s.order))
	for i, key := range s.order {
		result[key] = i + 1
	}
	return result
}

func jointKeys(left, right *spool) []string {
	keys := append([]string(nil), left.order...)
	for _, id := range right.order {
		if left.entries[id] == nil {
			keys = append(keys, id)
		}
	}
	sort.Strings(keys)
	return keys
}
