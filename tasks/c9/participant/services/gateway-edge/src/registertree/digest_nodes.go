package registertree

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
)

func Leaf(record []byte) Digest {
	h := sha256.New()
	h.Write([]byte{0})
	h.Write(record)
	var out Digest
	copy(out[:], h.Sum(nil))
	return out
}

func join(left, right Digest) Digest {
	var buf [1 + 2*sha256.Size]byte
	buf[0] = 1
	copy(buf[1:], left[:])
	copy(buf[1+sha256.Size:], right[:])
	return sha256.Sum256(buf[:])
}

func (d Digest) Text() string { return hex.EncodeToString(d[:]) }

func parseDigest(text string) (Digest, error) {
	var d Digest
	bytes, err := hex.DecodeString(text)
	if err != nil || len(bytes) != len(d) {
		return d, errors.New("invalid register digest")
	}
	copy(d[:], bytes)
	return d, nil
}
