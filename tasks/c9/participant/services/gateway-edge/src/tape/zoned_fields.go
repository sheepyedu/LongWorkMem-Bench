package tape

import (
	"errors"
	"strconv"
	"strings"
)

func decodeColumn(raw string, f field) (any, error) {
	if strings.TrimSpace(raw) == "" {
		if f.optional {
			return nil, nil
		}
		return nil, errors.New("blank " + f.key)
	}
	if f.numeric {
		// A blank optional election and five ASCII zeroes have different commercial effects.
		for i := 0; i < len(raw); i++ {
			if raw[i] < '0' || raw[i] > '9' {
				return nil, errors.New("invalid digits for " + f.key)
			}
		}
		n, err := strconv.ParseInt(raw, 10, 64)
		if err != nil {
			return nil, err
		}
		if f.key == "merchant_sequence" && n == 0 {
			return nil, errors.New("merchant counter starts at one")
		}
		if f.key == "commission_bps" && n > 10000 {
			return nil, errors.New("commission exceeds principal")
		}
		return n, nil
	}
	value := strings.TrimRight(raw, " ")
	for i := 0; i < len(value); i++ {
		if value[i] < ' ' || value[i] > '~' {
			return nil, errors.New("non-ASCII tape field " + f.key)
		}
	}
	if value[0] == ' ' {
		return nil, errors.New("unexpected leading pad on " + f.key)
	}
	if f.key == "action" {
		switch value {
		case "B":
			return "confirm", nil
		case "A":
			return "reverse", nil
		case "V":
			return "cancel", nil
		default:
			return nil, errors.New("unknown tape movement")
		}
	}
	return value, nil
}
