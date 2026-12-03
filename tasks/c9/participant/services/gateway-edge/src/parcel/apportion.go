package parcel

import (
	"errors"
	"math"
	"math/bits"
	"sort"
)

type share struct {
	index     int
	remainder uint64
	position  int64
}

// For an accepted manifest an order-wide rebate follows the original signed
// principal of every line, including a line subsequently withheld. Its share
// stays on that line when calculating the amount of the withdrawn commitment.
func allocate(principal []int64, lines []Line, rebate int64) ([]int64, error) {
	var total int64
	for _, amount := range principal {
		if amount < 0 || amount > math.MaxInt64-total {
			return nil, errors.New("manifest value exceeds clearing limit")
		}
		total += amount
	}
	if rebate < 0 || rebate > total {
		return nil, errors.New("manifest rebate exceeds total")
	}
	output := append([]int64(nil), principal...)
	if rebate == 0 {
		return output, nil
	}
	residues := make([]share, len(principal))
	left := rebate
	for i, amount := range principal {
		hi, lo := bits.Mul64(uint64(amount), uint64(rebate))
		quotient, rem := bits.Div64(hi, lo, uint64(total))
		output[i] -= int64(quotient)
		left -= int64(quotient)
		residues[i] = share{i, rem, lines[i].Position}
	}
	sort.Slice(residues, func(i, j int) bool {
		if residues[i].remainder != residues[j].remainder {
			return residues[i].remainder > residues[j].remainder
		}
		return residues[i].position < residues[j].position
	})
	for i := int64(0); i < left; i++ {
		output[residues[i].index]--
	}
	return output, nil
}
