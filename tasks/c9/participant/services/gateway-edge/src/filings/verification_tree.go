package filings

import (
	"archcourt.local/platform/services/gateway-edge/src/wire"
	"encoding/json"
	"fmt"
	"math/big"
)

func leaf(rows []json.RawMessage) (Leaf, error) {
	if len(rows) == 0 || len(rows) > 1024 {
		return Leaf{}, fmt.Errorf("%w: unexpected page cardinality", ErrInput)
	}
	normalized := make([]json.RawMessage, len(rows))
	for i, row := range rows {
		data, err := wire.Normalize(row)
		if err != nil {
			return Leaf{}, fmt.Errorf("%w: invalid commercial instruction %d: %v", ErrInput, i+1, err)
		}
		normalized[i] = data
	}
	packed, err := json.Marshal(normalized)
	if err != nil {
		return Leaf{}, err
	}
	return Leaf{digest(packed), normalized}, nil
}

func newAudit() *audit {
	return &audit{keys: make(map[[2]string]bool), last: make(map[string]int64)}
}

func (a *audit) accept(h Header, rows []json.RawMessage) error {
	for _, raw := range rows {
		var row commercial
		if err := json.Unmarshal(raw, &row); err != nil {
			return fmt.Errorf("%w: unreadable order: %v", ErrInput, err)
		}
		id := [2]string{row.Office, row.Origin}
		if !validName(row.Office) || !validName(row.Origin) || row.Currency != h.Currency || row.Units < 0 {
			return fmt.Errorf("%w: ineligible row on a single-currency close", ErrInput)
		}
		if a.keys[id] {
			return fmt.Errorf("%w: repeated origin within the file", ErrInput)
		}
		if row.Sequence <= a.last[row.Office] {
			return fmt.Errorf("%w: merchant sequence regressed within the file", ErrInput)
		}
		a.keys[id] = true
		a.last[row.Office] = row.Sequence
		v := big.NewInt(row.Units)
		switch row.Mode {
		case "confirm":
			a.total.Add(&a.total, v)
		case "reverse":
			a.total.Sub(&a.total, v)
		case "cancel": // A withdrawn instruction counts as one submission with zero tender.
		default:
			return fmt.Errorf("%w: unrecognized settlement movement", ErrInput)
		}
		a.count++
	}
	return nil
}
