package wire

import (
	"bytes"
	"fmt"
)

func (c *cursor) plainValue() ([]byte, error) {
	start := c.pos
	for c.pos < len(c.data) {
		switch c.data[c.pos] {
		case ',', ']', '}', ' ', '\n', '\r', '\t':
			return canonicalScalar(c.data[start:c.pos])
		default:
			c.pos++
		}
	}
	return canonicalScalar(c.data[start:c.pos])
}

func canonicalScalar(value []byte) ([]byte, error) {
	if len(value) == 0 {
		return nil, fmt.Errorf("missing envelope value")
	}
	switch value[0] {
	case 'n', 't', 'f':
		return value, nil
	}
	// A plain integer can remain a raw token. This avoids rounding uint64 or a
	// business identifier larger than 2^53, and preserves the old size bound.
	if len(value) <= 2048 && !bytes.ContainsAny(value, ".eE") && !bytes.Equal(value, []byte("-0")) && (len(value) <= 128 || value[len(value)-1] != '0') {
		return value, nil
	}
	number, err := canonicalNumber(string(value))
	return []byte(number), err
}
