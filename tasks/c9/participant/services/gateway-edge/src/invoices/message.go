package invoices

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"time"

	"archcourt.local/platform/services/gateway-edge/src/wire"
)

type heading struct {
	request, order, merchant, market, currency, kind string
	instant, sequence                                int64
	supplements                                      map[string]json.RawMessage
}

func (h *heading) references(s segment) error {
	if len(s.fields) != 1 || len(s.fields[0]) != 2 {
		return errors.New("invalid invoice reference")
	}
	v := s.fields[0][1]
	if v == "" {
		return errors.New("empty invoice reference")
	}
	switch s.fields[0][0] {
	case "ON":
		if h.order != "" {
			return errors.New("more than one buyer order reference")
		}
		h.order = v
	case "ZZZ":
		if h.sequence != 0 {
			return errors.New("duplicate bilateral sequence")
		}
		n, err := integer(v, 1, math.MaxInt64)
		if err != nil {
			return err
		}
		h.sequence = n
	default:
		return errors.New("unknown invoice reference qualifier")
	}
	return nil
}

func (h *heading) update(s segment) error {
	switch s.tag {
	case "RFF":
		return h.references(s)
	case "DTM":
		if h.instant >= 0 || len(s.fields) != 1 || len(s.fields[0]) != 3 || s.fields[0][0] != "137" || s.fields[0][2] != "204" {
			return errors.New("invalid or repeated invoice time")
		}
		t, err := time.Parse("20060102150405", s.fields[0][1])
		if err != nil || t.Unix() < 0 {
			return errors.New("invalid UTC accounting timestamp")
		}
		h.instant = t.Unix()
	case "NAD":
		who, err := s.one(0)
		if err != nil {
			return err
		}
		key, err := s.one(1)
		if err != nil {
			return err
		}
		switch who {
		case "SU":
			if h.merchant != "" {
				return errors.New("duplicate supplier")
			}
			h.merchant = key
		case "BY":
			if h.market != "" {
				return errors.New("duplicate buyer office")
			}
			h.market = key
		default:
			return errors.New("unknown invoice party")
		}
	case "CUX":
		if h.currency != "" || len(s.fields) != 1 || len(s.fields[0]) != 3 || s.fields[0][0] != "2" || s.fields[0][2] != "4" {
			return errors.New("invalid invoice denomination")
		}
		h.currency = s.fields[0][1]
		if h.currency != "EUR" && h.currency != "USD" {
			return errors.New("unsupported invoice currency")
		}
	case "FTX":
		if h.supplements != nil || len(s.fields) != 4 {
			return errors.New("unexpected commercial enclosure")
		}
		subject, err := s.one(0)
		if err != nil || subject != "ZZZ" {
			return errors.New("unknown enclosure subject")
		}
		raw, err := s.one(3)
		if err != nil {
			return err
		}
		h.supplements, err = wire.Object([]byte(raw))
		if err != nil {
			return err
		}
		for key := range h.supplements {
			switch key {
			case "merchant_tier", "commission_bps", "rider_owner", "contract_volume", "firm_nomination", "registered_party", "registered_alias", "claim_id", "partner_extension":
			default:
				return fmt.Errorf("unexpected agreement column %q", key)
			}
		}
	default:
		return fmt.Errorf("unsupported invoice header %s", s.tag)
	}
	return nil
}

func (h heading) orderBody(amount int64) (json.RawMessage, error) {
	if h.request == "" || h.order == "" || h.market == "" || h.merchant == "" || h.currency == "" || h.sequence == 0 || h.instant < 0 {
		return nil, errors.New("missing supplier, dated invoice, buyer or source order")
	}
	row := map[string]any{"x_req_dedup_id": h.request, "order_ref": h.order, "merchant_id": h.merchant,
		"market": h.market, "currency": h.currency, "action": h.kind, "merchant_sequence": h.sequence,
		"ingress_ts": h.instant, "gross_minor": amount}
	for k, v := range h.supplements {
		row[k] = v
	}
	return json.Marshal(row)
}

func readMessage(s *scanner, unh segment) (string, json.RawMessage, error) {
	number, err := unh.one(0)
	if err != nil {
		return "", nil, err
	}
	if len(unh.fields) != 2 || len(unh.fields[1]) != 4 {
		return "", nil, errors.New("absent message directory")
	}
	for i, v := range []string{"INVOIC", "D", "96A", "UN"} {
		if unh.fields[1][i] != v {
			return "", nil, errors.New("unknown invoice directory")
		}
	}
	doc, err := s.expect("BGM")
	if err != nil {
		return "", nil, err
	}
	code, err := doc.one(0)
	if err != nil {
		return "", nil, err
	}
	h := heading{instant: -1}
	switch code {
	case "380":
		h.kind = "confirm"
	case "381":
		h.kind = "reverse"
	default:
		return "", nil, errors.New("unsupported commercial document")
	}
	h.request, err = doc.one(1)
	if err != nil {
		return "", nil, err
	}
	mode, err := doc.one(2)
	if err != nil || mode != "9" {
		return "", nil, errors.New("a replacement must use its own credit and invoice")
	}
	var amount int64
	var lines int64
	for {
		next, ok, err := s.read()
		if err != nil {
			return "", nil, err
		}
		if !ok {
			return "", nil, errors.New("unclosed invoice")
		}
		if next.tag == "UNS" {
			section, err := next.one(0)
			if err != nil || section != "S" || lines == 0 {
				return "", nil, errors.New("invalid summary section")
			}
			break
		}
		if next.tag == "LIN" {
			row, err := readLine(s, next, lines+1)
			if err != nil {
				return "", nil, err
			}
			if math.MaxInt64-amount < row.declared {
				return "", nil, errors.New("invoice total overflow")
			}
			amount += row.declared
			lines++
			continue
		}
		if lines != 0 {
			return "", nil, errors.New("invoice header follows merchandise")
		}
		if err := h.update(next); err != nil {
			return "", nil, err
		}
	}
	total, err := s.expect("MOA")
	if err != nil {
		return "", nil, err
	}
	raw, err := total.qualified(0, "77")
	if err != nil {
		return "", nil, err
	}
	boxed, err := minor(raw, s.sep.decimal)
	if err != nil || boxed != amount {
		return "", nil, errors.New("printed invoice total disagrees with its merchandise")
	}
	trailer, err := s.expect("UNT")
	if err != nil {
		return "", nil, err
	}
	count, err := trailer.one(0)
	if err != nil {
		return "", nil, err
	}
	expected, err := integer(count, 1, 100000)
	if err != nil || expected != int64(trailer.ordinal-unh.ordinal+1) {
		return "", nil, errors.New("incorrect message segment count")
	}
	ref, err := trailer.one(1)
	if err != nil || ref != number {
		return "", nil, errors.New("message trailer identifies a different invoice")
	}
	body, err := h.orderBody(amount)
	return number, body, err
}
