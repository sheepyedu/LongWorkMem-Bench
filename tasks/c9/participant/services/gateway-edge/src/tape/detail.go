package tape

import (
	"errors"
	"fmt"
)

type field struct {
	key      string
	width    int
	numeric  bool
	optional bool
}

var layout = []field{
	{"merchant_id", 24, false, false},
	{"x_req_dedup_id", 32, false, false},
	{"order_ref", 32, false, false},
	{"merchant_sequence", 12, true, false},
	{"ingress_ts", 12, true, false},
	{"market", 4, false, false},
	{"currency", 3, false, false},
	{"action", 1, false, false},
	{"gross_minor", 14, true, false},
	{"merchant_tier", 12, false, true},
	{"commission_bps", 5, true, true},
}

func detail(raw string) (map[string]any, error) {
	row := make(map[string]any, len(layout))
	pos := 1
	for _, f := range layout {
		if pos+f.width > len(raw) {
			return nil, fmt.Errorf("short record at %s", f.key)
		}
		v, err := decodeColumn(raw[pos:pos+f.width], f)
		if err != nil {
			return nil, err
		}
		if v != nil {
			row[f.key] = v
		}
		pos += f.width
	}
	if pos != len(raw) {
		return nil, errors.New("unexpected columns after tape detail")
	}
	return row, nil
}
