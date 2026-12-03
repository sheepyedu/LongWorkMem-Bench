package invoices

import (
	"errors"
	"math"
	"strconv"
	"strings"
)

func digits(s string) bool {
	if s == "" {
		return false
	}
	for _, v := range s {
		if v < '0' || v > '9' {
			return false
		}
	}
	return true
}

func integer(s string, min, max int64) (int64, error) {
	if !digits(s) {
		return 0, errors.New("expected an unsigned integer")
	}
	n, err := strconv.ParseInt(s, 10, 64)
	if err != nil || n < min || n > max {
		return 0, errors.New("integer outside invoice range")
	}
	return n, nil
}

func minor(s string, decimal byte) (int64, error) {
	whole, fraction, found := strings.Cut(s, string(decimal))
	if !digits(whole) || found && (!digits(fraction) || len(fraction) > 8) {
		return 0, errors.New("invoice amount is not exact in cash cents")
	}
	euros, err := integer(whole, 0, math.MaxInt64/100)
	if err != nil {
		return 0, err
	}
	if len(fraction) > 2 {
		if strings.Trim(fraction[2:], "0") != "" {
			return 0, errors.New("nonzero sub-cent invoice amount")
		}
		fraction = fraction[:2]
	}
	for len(fraction) < 2 {
		fraction += "0"
	}
	cents, _ := strconv.ParseInt(fraction, 10, 64)
	if euros > (math.MaxInt64-cents)/100 {
		return 0, errors.New("invoice cash amount overflow")
	}
	return euros*100 + cents, nil
}

type merchandise struct {
	ordinal   int64
	units     int64
	unitPrice int64
	declared  int64
}

func readLine(s *scanner, first segment, want int64) (merchandise, error) {
	var item merchandise
	raw, err := first.one(0)
	if err != nil {
		return item, err
	}
	item.ordinal, err = integer(raw, 1, 10000)
	if err != nil || item.ordinal != want {
		return item, errors.New("invoice lines are missing or reordered")
	}
	qty, err := s.expect("QTY")
	if err != nil {
		return item, err
	}
	if len(qty.fields) != 1 || len(qty.fields[0]) != 3 || qty.fields[0][0] != "47" || qty.fields[0][2] != "EA" {
		return item, errors.New("expected invoiced quantity in pieces")
	}
	item.units, err = integer(qty.fields[0][1], 1, 1000000000)
	if err != nil {
		return item, err
	}
	price, err := s.expect("PRI")
	if err != nil {
		return item, err
	}
	raw, err = price.qualified(0, "AAA")
	if err != nil {
		return item, err
	}
	item.unitPrice, err = minor(raw, s.sep.decimal)
	if err != nil {
		return item, err
	}
	declared, err := s.expect("MOA")
	if err != nil {
		return item, err
	}
	raw, err = declared.qualified(0, "203")
	if err != nil {
		return item, err
	}
	item.declared, err = minor(raw, s.sep.decimal)
	if err != nil {
		return item, err
	}
	if item.unitPrice > math.MaxInt64/item.units || item.units*item.unitPrice != item.declared {
		return item, errors.New("invoice line disagrees with quantity and unit price")
	}
	return item, nil
}
