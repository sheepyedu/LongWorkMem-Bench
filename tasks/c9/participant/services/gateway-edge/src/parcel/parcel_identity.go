package parcel

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
)

func component(raw string) error {
	if raw == "" || len(raw) > 160 || strings.TrimSpace(raw) != raw {
		return errors.New("invalid commercial reference")
	}
	for _, r := range raw {
		if r < 32 || r == 127 {
			return errors.New("control character in commercial reference")
		}
	}
	return nil
}

func businessID(prefix string, parts ...string) string {
	digest := sha256.New()
	for _, v := range parts {
		fmt.Fprintf(digest, "%d:", len(v))
		digest.Write([]byte(v))
	}
	return prefix + hex.EncodeToString(digest.Sum(nil)[:16])
}
