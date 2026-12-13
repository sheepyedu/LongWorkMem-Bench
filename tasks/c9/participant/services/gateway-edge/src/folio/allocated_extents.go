package folio

import (
	"errors"
	"fmt"
	"math"
	"os"
)

func (w *Writer) SetExtent(size int64) error {
	if size < 0 || size > 8<<20 || (size != 0 && size%4096 != 0) {
		return errors.New("journal extent must be zero or a page multiple up to eight MiB")
	}
	w.extent = size
	return nil
}

func (w *Writer) prepare(file *os.File, end, through int64) error {
	if w.extent == 0 || through <= w.reserved {
		return nil
	}
	capacity := through
	if rem := through % w.extent; rem != 0 {
		delta := w.extent - rem
		if through > math.MaxInt64-delta {
			return errors.New("journal reservation exceeds filesystem offsets")
		}
		capacity += delta
	}
	// Initializing the blocks matters. Reserving unwritten extents leaves a
	// metadata change on every later durable commit. Never touch a filed byte.
	pos := max(end, w.reserved)
	for pos < capacity {
		length := min(int64(len(blank)), capacity-pos)
		if err := writeAt(file, blank[:length], pos); err != nil {
			return fmt.Errorf("formatting journal extent at %d: %w", pos, err)
		}
		pos += length
	}
	if err := file.Sync(); err != nil {
		return err
	}
	w.reserved = capacity
	return nil
}

// Before a whole-file archive is made, retire any reserved suffix. It has no
// line terminator and old writable readers already discard it on restart.
func (w *Writer) CloseExtent(file *os.File, end int64) error {
	if w.reserved > end {
		if err := file.Truncate(end); err != nil {
			return err
		}
	}
	w.reserved = 0
	return file.Sync()
}
