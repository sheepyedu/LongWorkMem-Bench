package main

import (
	"encoding/csv"
	"errors"
	"fmt"
	"io"
)

type fileColumn struct {
	name     string
	optional bool
}

type intakeLayout struct {
	version   string
	delimiter rune
	headers   []fileColumn
}

var exportLayouts = map[string]intakeLayout{
	"cash-1":      {"cash-1", ',', []fileColumn{{"merchant", false}, {"sale_id", false}, {"slip", false}, {"counter", false}, {"booking_epoch", false}, {"market", false}, {"unit", false}, {"principal", false}, {"event", false}, {"band", true}, {"commission", true}}},
	"sales-tab-2": {"sales-tab-2", '\t', []fileColumn{{"origin_slip", false}, {"account_key", false}, {"purchase_key", false}, {"source_counter", false}, {"bound_at", false}, {"division", false}, {"denomination", false}, {"amount_minor", false}, {"movement", false}, {"price_class", true}, {"commission_bps", true}}},
}

func (layout intakeLayout) scan(source io.Reader, consume func(int, map[string]string) error) error {
	r := csv.NewReader(source)
	r.Comma = layout.delimiter
	r.ReuseRecord = true
	header, e := r.Read()
	if e != nil {
		return e
	}
	index, e := layout.index(header)
	if e != nil {
		return e
	}
	for n := 1; ; n++ {
		fields, e := r.Read()
		if e == io.EOF {
			return nil
		}
		if e != nil {
			return fmt.Errorf("line %d: %w", n+1, e)
		}
		if n > 1024 {
			return errors.New("file contains more than 1024 movements")
		}
		values := make(map[string]string, len(index))
		for key, i := range index {
			if i >= len(fields) {
				return fmt.Errorf("line %d lacks column %q", n+1, key)
			}
			values[key] = fields[i]
		}
		if e = consume(n+1, values); e != nil {
			return fmt.Errorf("line %d: %w", n+1, e)
		}
	}
}
