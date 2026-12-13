package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
)

func (s *spool) delivery(item *entry) (Delivery, error) {
	copy := item.Item
	if copy.Body != nil {
		return copy, nil
	}
	at := item.source
	if at.length <= 0 || at.start < 0 || int64(at.length) > s.end-at.start {
		return Delivery{}, errors.New("delivery has no durable payload extent")
	}
	row := make([]byte, at.length)
	count, err := s.log.ReadAt(row, at.start)
	if err != nil {
		return Delivery{}, err
	}
	if count != at.length {
		return Delivery{}, io.ErrUnexpectedEOF
	}
	var put change
	if err = at.verify(row); err != nil {
		return Delivery{}, err
	}
	if err = json.Unmarshal(row, &put); err != nil {
		return Delivery{}, err
	}
	if put.Kind != "put" || put.Item == nil || put.Item.MessageID != copy.MessageID ||
		put.Item.Trace != copy.Trace || put.Item.Partition != copy.Partition || len(put.Item.Body) == 0 {
		return Delivery{}, fmt.Errorf("journal extent no longer identifies delivery %q", copy.MessageID)
	}
	// Visibility can be rescheduled. The payload is immutable; retry metadata
	// comes from the current entry rather than the original put.
	copy.Body = put.Item.Body
	return copy, nil
}
