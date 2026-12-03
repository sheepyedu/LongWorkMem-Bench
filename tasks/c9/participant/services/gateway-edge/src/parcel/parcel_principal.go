package parcel

import (
	"errors"
	"math"
)

func (l Line) principal() (int64, error) {
	if l.Units <= 0 || l.UnitMinor < 0 || l.Discount < 0 {
		return 0, errors.New("invalid line economics")
	}
	if l.UnitMinor > math.MaxInt64/l.Units {
		return 0, errors.New("line principal overflows minor units")
	}
	gross := l.Units * l.UnitMinor
	if l.Discount > gross {
		return 0, errors.New("line discount exceeds principal")
	}
	return gross - l.Discount, nil
}
