package tape

import (
	"encoding/hex"
	"errors"
	"fmt"
	"hash"
	"strconv"
	"strings"
)

type control struct {
	serial    string
	digest    hash.Hash
	count     int
	principal int64
}

func (c *control) close(line string) error {
	parts := strings.Split(line, "|")
	if len(parts) != 5 || parts[0] != "T" || parts[1] != c.serial {
		return errors.New("trailer does not name this batch")
	}
	count, e := strconv.Atoi(parts[2])
	if e != nil || count != c.count || count == 0 {
		return errors.New("trailer count differs from detail")
	}
	amount, e := strconv.ParseInt(parts[3], 10, 64)
	if e != nil || amount != c.principal {
		return fmt.Errorf("signed trailer principal differs from the tape")
	}
	if hex.EncodeToString(c.digest.Sum(nil)) != parts[4] {
		return errors.New("cash file content digest differs")
	}
	return nil
}
