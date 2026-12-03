package main

import (
	"errors"
	"strconv"
)

func asciiDigits(value string) bool {
	if len(value) == 0 {
		return false
	}
	for _, c := range []byte(value) {
		if c < '0' || c > '9' {
			return false
		}
	}
	return true
}

func unsignedField(text, name string, limit int64) (int64, error) {
	if !asciiDigits(text) {
		return 0, errors.New(name + " requires unsigned digits")
	}
	n, e := strconv.ParseInt(text, 10, 64)
	if e != nil || n > limit {
		return 0, errors.New(name + " outside accepted range")
	}
	return n, nil
}
