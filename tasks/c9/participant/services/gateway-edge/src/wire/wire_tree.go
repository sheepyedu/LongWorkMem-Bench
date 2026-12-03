package wire

import (
	"encoding/json"
	"errors"
)

func (c *cursor) value(depth int) ([]byte, error) {
	if depth > 64 {
		return nil, errors.New("partner metadata nested too deeply")
	}
	switch c.data[c.pos] {
	case '{':
		fields, err := c.object(depth)
		if err != nil {
			return nil, err
		}
		return fields.canonical()
	case '[':
		c.pos++
		c.space()
		result := []byte{'['}
		if c.data[c.pos] == ']' {
			c.pos++
			return append(result, ']'), nil
		}
		for {
			item, err := c.value(depth + 1)
			if err != nil {
				return nil, err
			}
			result = append(result, item...)
			c.space()
			delim := c.data[c.pos]
			c.pos++
			result = append(result, delim)
			if delim == ']' {
				return result, nil
			}
			c.space()
		}
	case '"':
		return canonicalString(c.quoted())
	default:
		return c.plainValue()
	}
}

func Normalize(raw []byte) ([]byte, error) {
	c, err := scan(raw)
	if err != nil {
		return nil, err
	}
	return c.value(0)
}

// Object prepares one mutable field directory for the gateway's transport
// mapping. The values are canonical; callers retain the input until emission.
func Object(raw []byte) (map[string]json.RawMessage, error) {
	c, err := scan(raw)
	if err != nil {
		return nil, err
	}
	if c.data[c.pos] != '{' {
		return nil, errors.New("an admission must be an object")
	}
	return c.object(0)
}
