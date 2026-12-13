package registertree

import (
	"errors"
	"math"
)

func (f *Frontier) appendBlock(offset, width int, sum Digest) error {
	if offset != f.next || width <= 0 || width&(width-1) != 0 || offset%width != 0 || width > math.MaxInt-offset {
		return errors.New("unaligned or non-contiguous register segment")
	}
	f.next += width
	current := span{offset, width, sum}
	for len(f.spans) > 0 {
		left := f.spans[len(f.spans)-1]
		if left.width != current.width || left.offset/left.width%2 != 0 {
			break
		}
		f.spans = f.spans[:len(f.spans)-1]
		current = span{left.offset, 2 * left.width, join(left.sum, current.sum)}
	}
	f.spans = append(f.spans, current)
	return nil
}

func (f *Frontier) Add(sum Digest) error { return f.appendBlock(f.next, 1, sum) }
