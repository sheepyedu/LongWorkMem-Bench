// Package parcel expands the wholesale desk's scheduled booking manifest into
// the same stream of individually addressable instructions as a retail order.
package parcel

import (
	"encoding/json"
	"errors"
	"math"
)

type Line struct {
	Reference  string          `json:"line"`
	Position   int64           `json:"position"`
	Units      int64           `json:"quantity"`
	UnitMinor  int64           `json:"unit_minor"`
	Discount   int64           `json:"discount_minor"`
	Movement   string          `json:"movement"`
	Commission json.RawMessage `json:"commission_bps"`
}

type Manifest struct {
	Customer      string          `json:"merchant_id"`
	Contract      string          `json:"contract"`
	Dispatch      string          `json:"dispatch"`
	FirstSequence int64           `json:"first_sequence"`
	Epoch         int64           `json:"ingress_ts"`
	Currency      string          `json:"currency"`
	Region        string          `json:"market"`
	Band          string          `json:"merchant_tier"`
	Discount      int64           `json:"discount_minor"`
	Commission    json.RawMessage `json:"commission_bps"`
	Extension     json.RawMessage `json:"partner_extension"`
	Lines         []Line          `json:"lines"`
}

func (m Manifest) validate() error {
	for _, v := range []string{m.Customer, m.Contract, m.Dispatch, m.Region, m.Currency, m.Band} {
		if err := component(v); err != nil {
			return err
		}
	}
	if m.FirstSequence < 1 || m.Epoch < 0 || m.Discount < 0 || len(m.Lines) < 1 || len(m.Lines) > 512 {
		return errors.New("invalid wholesale manifest bounds")
	}
	if m.FirstSequence > math.MaxInt64-int64(len(m.Lines)-1) {
		return errors.New("merchant sequence exhausted")
	}
	return nil
}
