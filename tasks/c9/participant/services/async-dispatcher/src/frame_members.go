package main

import (
	"bytes"
	"encoding/json"
	"errors"
)

// Recovery can encounter a legacy writer with a different member order or
// whitespace. Take positions from the JSON decoder rather than searching for a
// marker that can also occur inside a merchant's opaque metadata.
func locateMembers(frame []byte, start int64, count int) ([]payloadExtent, error) {
	dec := json.NewDecoder(bytes.NewReader(frame))
	token, err := dec.Token()
	if err != nil || token != json.Delim('{') {
		return nil, errors.New("invalid carrier transaction envelope")
	}
	var spans []payloadExtent
	found := false
	for dec.More() {
		key, err := dec.Token()
		if err != nil {
			return nil, err
		}
		if key != "changes" {
			var unused json.RawMessage
			if err := dec.Decode(&unused); err != nil {
				return nil, err
			}
			continue
		}
		if found {
			return nil, errors.New("repeated transaction member list")
		}
		found = true
		token, err := dec.Token()
		if err != nil || token != json.Delim('[') {
			return nil, errors.New("expected an ordered carrier operation list")
		}
		spans = make([]payloadExtent, 0, count)
		for dec.More() {
			var op json.RawMessage
			if err := dec.Decode(&op); err != nil {
				return nil, err
			}
			end := dec.InputOffset()
			begin := end - int64(len(op))
			spans = append(spans, checkedExtent(start+begin, frame[begin:end]))
		}
		if _, err := dec.Token(); err != nil {
			return nil, err
		}
	}
	if !found || len(spans) != count {
		return nil, errors.New("carrier member count differs from authenticated transaction")
	}
	return spans, nil
}
