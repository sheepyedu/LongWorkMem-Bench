package main

import (
	"errors"
	"hash/crc32"
)

// Extents are local to the current inode. The on-disk format remains the same
// checksummed envelope understood by carriers installed before this index.
type payloadExtent struct {
	start   int64
	length  int
	crc     uint32
	checked bool
}

func checkedExtent(start int64, raw []byte) payloadExtent {
	return payloadExtent{
		start:   start,
		length:  len(raw),
		crc:     crc32.ChecksumIEEE(raw),
		checked: true,
	}
}

func (extent payloadExtent) verify(raw []byte) error {
	if len(raw) != extent.length {
		return errors.New("incomplete carrier extent")
	}
	if extent.checked && crc32.ChecksumIEEE(raw) != extent.crc {
		return errors.New("carrier payload changed after its durable frame was indexed")
	}
	return nil
}
