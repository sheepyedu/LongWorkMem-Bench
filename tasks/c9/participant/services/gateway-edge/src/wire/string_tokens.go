package wire

import (
	"encoding/json"
)

func (c *cursor) quoted() []byte {
	start := c.pos
	c.pos++
	for c.pos < len(c.data) {
		v := c.data[c.pos]
		c.pos++
		switch v {
		case '\\':
			c.pos++
		case '"':
			return c.data[start:c.pos]
		}
	}
	panic("unreachable: unterminated validated JSON string")
}

// Plain ASCII strings are already in encoding/json's canonical representation.
func plain(raw []byte) bool {
	for _, v := range raw[1 : len(raw)-1] {
		if v == '\\' || v == '<' || v == '>' || v == '&' || v >= 0x80 {
			return false
		}
	}
	return true
}

func unquote(raw []byte) (string, error) {
	if plain(raw) {
		return string(raw[1 : len(raw)-1]), nil
	}
	var value string
	err := json.Unmarshal(raw, &value)
	return value, err
}

func canonicalString(raw []byte) ([]byte, error) {
	if plain(raw) {
		return raw, nil
	}
	value, err := unquote(raw)
	if err != nil {
		return nil, err
	}
	return json.Marshal(value)
}
