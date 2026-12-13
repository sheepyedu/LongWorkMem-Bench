package main

import (
	"archcourt.local/platform/services/gateway-edge/src/wire"
	"encoding/json"
	"errors"
)

type admission struct {
	RequestID    string `json:"x_req_dedup_id"`
	Tenant       string `json:"merchant_id"`
	Region       string `json:"market"`
	Booking      string `json:"order_ref"`
	Sequence     int64  `json:"merchant_sequence"`
	Entered      int64  `json:"ingress_ts"`
	Operation    string `json:"action"`
	Amount       int64  `json:"gross_minor"`
	Denomination string `json:"currency"`
}

type envelope struct {
	ID        string                     `json:"delivery_id"`
	Partition string                     `json:"routing_class"`
	Trace     string                     `json:"trace_ref"`
	Available int64                      `json:"available_epoch"`
	Body      map[string]json.RawMessage `json:"payload"`
}

func encode(raw json.RawMessage, arrival int64) (envelope, error) {
	fields, err := wire.Object(raw)
	if err != nil {
		return envelope{}, err
	}
	in, err := readAdmission(fields)
	if err != nil {
		return envelope{}, err
	}
	if in.RequestID == "" || in.Tenant == "" || in.Booking == "" || in.Sequence < 1 || in.Entered < 0 || in.Amount < 0 || in.Region == "" {
		return envelope{}, errors.New("invalid admission fields")
	}
	switch in.Operation {
	case "confirm", "cancel", "reverse":
	default:
		return envelope{}, errors.New("unknown action")
	}
	// The partner contract allows different merchants to issue the same request number.
	trace := fingerprint(in.Tenant, in.RequestID)
	keys := map[string]string{"merchant_id": "segment_code", "order_ref": "booking_uuid", "ingress_ts": "committed_at", "action": "transition", "gross_minor": "base_units", "currency": "unit_code", "merchant_sequence": "source_position", "market": "jurisdiction"}
	for src, dst := range keys {
		if _, ok := fields[dst]; ok {
			return envelope{}, errors.New("reserved envelope key")
		}
		fields[dst] = fields[src]
		delete(fields, src)
	}
	delete(fields, "x_req_dedup_id")
	ref, _ := json.Marshal(trace)
	fields["trace_ref"] = ref
	return envelope{trace, "booking.lifecycle", trace, arrival, fields}, nil
}
