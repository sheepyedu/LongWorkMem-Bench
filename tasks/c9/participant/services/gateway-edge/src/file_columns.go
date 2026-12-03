package main

import (
	"errors"
	"fmt"
	"strings"
	"unicode/utf8"
)

func (layout intakeLayout) index(actual []string) (map[string]int, error) {
	positions := make(map[string]int, len(actual))
	known := make(map[string]bool, len(layout.headers))
	for _, col := range layout.headers {
		known[col.name] = true
	}
	for i, hdr := range actual {
		hdr = strings.TrimPrefix(hdr, "\ufeff")
		if !utf8.ValidString(hdr) || strings.TrimSpace(hdr) != hdr || hdr == "" {
			return nil, errors.New("invalid file column")
		}
		if _, ok := positions[hdr]; ok {
			return nil, fmt.Errorf("duplicate file column %q", hdr)
		}
		if !known[hdr] && !strings.HasPrefix(hdr, "ext.") {
			return nil, fmt.Errorf("unrecognized file column %q", hdr)
		}
		positions[hdr] = i
	}
	for _, col := range layout.headers {
		if _, ok := positions[col.name]; !col.optional && !ok {
			return nil, fmt.Errorf("required file column %q missing", col.name)
		}
	}
	return positions, nil
}
