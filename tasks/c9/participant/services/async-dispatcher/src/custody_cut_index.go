package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"hash"
	"io"
	"os"
)

func writeCut(w io.Writer, offset int64, digest hash.Hash) error {
	var data [cutRecordSize]byte
	binary.BigEndian.PutUint64(data[:8], uint64(offset))
	digest.Sum(data[8:8])
	_, err := w.Write(data[:])
	return err
}

func (w *directoryWriter) ingest(file *os.File, edition string, size int64) error {
	reader := bufio.NewReader(io.NewSectionReader(file, 0, size))
	whole := sha256.New()
	cuts := bufio.NewWriter(w.cuts)
	if err := writeCut(cuts, 0, whole); err != nil {
		return err
	}
	var offset int64
	for offset < size {
		frame, err := reader.ReadBytes('\n')
		if err != nil {
			return err
		}
		changes, err := decodeChanges(frame)
		if err != nil {
			return err
		}
		if err = w.indexFrame(offset, int64(len(frame)), changes); err != nil {
			return err
		}
		offset += int64(len(frame))
		whole.Write(frame)
		if err = writeCut(cuts, offset, whole); err != nil {
			return err
		}
	}
	if offset != size || hex.EncodeToString(whole.Sum(nil)) != edition {
		return errors.New("journal changed while indexing")
	}
	return cuts.Flush()
}
