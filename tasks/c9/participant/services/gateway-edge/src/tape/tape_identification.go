package tape

import (
	"crypto/sha256"
	"errors"
	"strings"
)

func header(s string) (*control, error) {
	fields := strings.Split(s, "|")
	if len(fields) != 3 || fields[0] != "H" || fields[1] != "MC1" || len(fields[2]) == 0 || len(fields[2]) > 64 {
		return nil, errors.New("invalid correspondent header")
	}
	for _, c := range fields[2] {
		if !(c >= '0' && c <= '9' || c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c == '-' || c == '.') {
			return nil, errors.New("invalid batch serial")
		}
	}
	return &control{serial: fields[2], digest: sha256.New()}, nil
}
