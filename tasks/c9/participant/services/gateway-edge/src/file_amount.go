package main

import (
	"errors"
	"strings"
)

func cashMinor(text string, places int) (int64, error) {
	if places < 0 || places > 6 {
		return 0, errors.New("unsupported cash precision")
	}
	pair := strings.Split(text, ".")
	if len(pair) > 2 || !asciiDigits(pair[0]) {
		return 0, errors.New("invalid cash notation")
	}
	frac := ""
	if len(pair) == 2 {
		if !asciiDigits(pair[1]) || len(pair[1]) > places {
			return 0, errors.New("cash value is finer than its denomination")
		}
		frac = pair[1]
	}
	return unsignedField(pair[0]+frac+strings.Repeat("0", places-len(frac)), "principal", 100000000000000)
}
