package main

import (
	"encoding/json"
)

func readAdmission(fields map[string]json.RawMessage) (admission, error) {
	var terms admission
	type textBinding struct {
		key   string
		value *string
	}
	for _, field := range [...]textBinding{
		{"x_req_dedup_id", &terms.RequestID}, {"merchant_id", &terms.Tenant}, {"market", &terms.Region},
		{"order_ref", &terms.Booking}, {"action", &terms.Operation}, {"currency", &terms.Denomination},
	} {
		value, err := textField(fields, field.key)
		if err != nil {
			return terms, err
		}
		*field.value = value
	}
	type numberBinding struct {
		key   string
		value *int64
	}
	for _, field := range [...]numberBinding{
		{"merchant_sequence", &terms.Sequence}, {"ingress_ts", &terms.Entered}, {"gross_minor", &terms.Amount},
	} {
		value, err := integerField(fields, field.key)
		if err != nil {
			return terms, err
		}
		*field.value = value
	}
	return terms, nil
}
