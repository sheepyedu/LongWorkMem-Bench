package parcel

import (
	"encoding/json"
	"errors"
	"fmt"
	"sort"
)

func expandOne(m Manifest) ([]json.RawMessage, error) {
	if err := m.validate(); err != nil {
		return nil, err
	}
	lines := append([]Line(nil), m.Lines...)
	sort.Slice(lines, func(i, j int) bool { return lines[i].Position < lines[j].Position })
	principal := make([]int64, len(lines))
	refs := map[string]bool{}
	operations := map[string]string{"release": "confirm", "withdraw": "cancel", "credit": "reverse"}
	for i, line := range lines {
		if err := component(line.Reference); err != nil {
			return nil, err
		}
		if line.Position != int64(i+1) || refs[line.Reference] {
			return nil, errors.New("duplicate or missing commercial line ordinal")
		}
		refs[line.Reference] = true
		if _, exists := operations[line.Movement]; !exists {
			return nil, errors.New("unrecognized line movement")
		}
		amount, err := line.principal()
		if err != nil {
			return nil, err
		}
		principal[i] = amount
	}
	tender, err := allocate(principal, lines, m.Discount)
	if err != nil {
		return nil, err
	}
	output := make([]json.RawMessage, 0, len(lines))
	for i, l := range lines {
		order := map[string]any{
			"merchant_id": m.Customer, "order_ref": businessID("line-", m.Contract, l.Reference),
			"x_req_dedup_id":    businessID("dispatch-", m.Contract, m.Dispatch, l.Reference),
			"merchant_sequence": m.FirstSequence + int64(i), "ingress_ts": m.Epoch, "gross_minor": tender[i],
			"action": operations[l.Movement], "market": m.Region, "currency": m.Currency, "merchant_tier": m.Band,
			"commercial_context": map[string]any{"contract": m.Contract, "dispatch": m.Dispatch,
				"line": l.Reference, "ordinal": l.Position, "rebate_minor": principal[i] - tender[i]},
		}
		value := l.Commission
		if value == nil {
			value = m.Commission
		}
		if value != nil {
			order["commission_bps"] = value
		}
		if m.Extension != nil {
			order["partner_extension"] = m.Extension
		}
		raw, err := json.Marshal(order)
		if err != nil {
			return nil, err
		}
		output = append(output, raw)
	}
	return output, nil
}

func Expand(manifests []Manifest) ([]json.RawMessage, error) {
	if len(manifests) == 0 {
		return nil, errors.New("no manifests in delivery")
	}
	var out []json.RawMessage
	type identity struct{ customer, contract, dispatch string }
	seen := map[identity]bool{}
	for _, m := range manifests {
		id := identity{m.Customer, m.Contract, m.Dispatch}
		if seen[id] {
			return nil, errors.New("duplicate manifest in delivery")
		}
		seen[id] = true
		if len(m.Lines) > 1024-len(out) {
			return nil, errors.New("expanded delivery exceeds 1024 instructions")
		}
		rows, err := expandOne(m)
		if err != nil {
			return nil, fmt.Errorf("manifest %s: %w", m.Dispatch, err)
		}
		out = append(out, rows...)
	}
	return out, nil
}
