package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
)

// Encode every mutation once. The array checksum is identical to encoding the
// complete []change with json.Marshal. Each member boundary remains available
// for an independent read when an old lease returns after memory eviction.
func frameBytes(ops []change, start int64) ([]byte, []payloadExtent, error) {
	raw := []byte(`{"format":"dispatch/atomic-v1","changes":`)
	arrayStart := len(raw)
	raw = append(raw, '[')
	locations := make([]payloadExtent, 0, len(ops))
	for i, op := range ops {
		if i > 0 {
			raw = append(raw, ',')
		}
		body, err := json.Marshal(op)
		if err != nil {
			return nil, nil, err
		}
		locations = append(locations, checkedExtent(start+int64(len(raw)), body))
		raw = append(raw, body...)
	}
	raw = append(raw, ']')
	digest := sha256.Sum256(raw[arrayStart:])
	raw = append(raw, `,"digest":"`...)
	raw = hex.AppendEncode(raw, digest[:])
	raw = append(raw, '"', '}', '\n')
	return raw, locations, nil
}

func (s *spool) writeFrame(raw []byte, locations []payloadExtent, ops []change) error {
	if s.failed != nil {
		return s.failed
	}
	err := s.writer.Append(s.log, s.end, raw)
	if err != nil {
		s.failed = err
		return err
	}
	s.end += int64(len(raw))
	for i, op := range ops {
		if err = s.apply(op, locations[i]); err != nil {
			s.failed = err
			return err
		}
	}
	return nil
}
