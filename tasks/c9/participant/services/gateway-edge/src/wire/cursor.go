package wire

import (
	"encoding/json"
	"fmt"
	"sort"
)

// The scanner is constructed only after the standard library has validated the
// complete frame. Offsets always refer to the original UTF-8 admission body.
type cursor struct {
	data []byte
	pos  int
}

func scan(raw []byte) (*cursor, error) {
	if !json.Valid(raw) {
		return nil, fmt.Errorf("invalid JSON commercial envelope")
	}
	c := &cursor{data: raw}
	c.space()
	return c, nil
}

func (c *cursor) space() {
	for c.pos < len(c.data) {
		switch c.data[c.pos] {
		case ' ', '\t', '\r', '\n':
			c.pos++
		default:
			return
		}
	}
}

type members map[string]json.RawMessage

func (c *cursor) object(depth int) (members, error) {
	c.pos++
	result := members{}
	c.space()
	if c.data[c.pos] == '}' {
		c.pos++
		return result, nil
	}
	for {
		offset := c.pos
		key, err := unquote(c.quoted())
		if err != nil {
			return nil, err
		}
		if _, present := result[key]; present {
			return nil, fmt.Errorf("duplicate metadata member at byte %d", offset)
		}
		c.space()
		c.pos++
		c.space()
		value, err := c.value(depth + 1)
		if err != nil {
			return nil, err
		}
		result[key] = value
		c.space()
		delim := c.data[c.pos]
		c.pos++
		if delim == '}' {
			return result, nil
		}
		c.space()
	}
}

func (m members) canonical() ([]byte, error) {
	keys := make([]string, 0, len(m))
	for name := range m {
		keys = append(keys, name)
	}
	sort.Strings(keys)
	encoded := make([]byte, 0, 32*len(keys)+2)
	encoded = append(encoded, '{')
	for i, name := range keys {
		if i > 0 {
			encoded = append(encoded, ',')
		}
		key, err := json.Marshal(name)
		if err != nil {
			return nil, err
		}
		encoded = append(encoded, key...)
		encoded = append(encoded, ':')
		encoded = append(encoded, m[name]...)
	}
	return append(encoded, '}'), nil
}
