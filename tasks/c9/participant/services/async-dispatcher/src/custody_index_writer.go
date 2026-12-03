package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"io"
	"os"
	"strconv"
)

func writeString(w io.Writer, value string) error {
	var raw [4]byte
	if uint64(len(value)) > uint64(^uint32(0)) {
		return errors.New("carrier key exceeds the size of a tape record")
	}
	binary.BigEndian.PutUint32(raw[:], uint32(len(value)))
	if _, err := w.Write(raw[:]); err != nil {
		return err
	}
	_, err := io.WriteString(w, value)
	return err
}

func (b *custodyBucketWriter) add(record []byte) error {
	if _, err := b.writer.Write(record); err != nil {
		return err
	}
	b.hash.Write(record)
	b.bytes += int64(len(record))
	return nil
}

func (w *directoryWriter) bucket(kind byte, key string) (*custodyBucketWriter, error) {
	i := bucketFor(kind, key)
	if b := w.buckets[i]; b != nil {
		return b, nil
	}
	f, err := os.CreateTemp(w.root, "part-"+strconv.Itoa(i)+"-")
	if err != nil {
		return nil, err
	}
	b := &custodyBucketWriter{file: f, writer: bufio.NewWriterSize(f, 16*1024), hash: sha256.New()}
	w.buckets[i] = b
	return b, nil
}

func (w *directoryWriter) key(kind byte, key string, body func(*bytes.Buffer) error) error {
	var record bytes.Buffer
	record.WriteByte(kind)
	if err := writeString(&record, key); err != nil {
		return err
	}
	if err := body(&record); err != nil {
		return err
	}
	dest, err := w.bucket(kind, key)
	if err != nil {
		return err
	}
	return dest.add(record.Bytes())
}

func (w *directoryWriter) indexFrame(start, length int64, ops []change) error {
	var loc [16]byte
	binary.BigEndian.PutUint64(loc[:8], uint64(start))
	binary.BigEndian.PutUint64(loc[8:], uint64(length))
	// Write a locator once per carrier per frame, even when a return, its
	// disposition and the successor are committed together.
	touched := make(map[string]bool, len(ops))
	for _, op := range ops {
		if op.Kind == "filed-shift" {
			continue
		}
		carrier := op.ID
		if op.Kind == "put" {
			if op.Item == nil || op.Item.MessageID == "" {
				return errors.New("invalid filed delivery")
			}
			carrier = op.Item.MessageID
			if err := w.key('T', op.Item.Trace, func(out *bytes.Buffer) error { return writeString(out, carrier) }); err != nil {
				return err
			}
		}
		if carrier == "" {
			return errors.New("carrier movement without an identity")
		}
		if !touched[carrier] {
			if err := w.key('C', carrier, func(out *bytes.Buffer) error { _, e := out.Write(loc[:]); return e }); err != nil {
				return err
			}
			touched[carrier] = true
		}
	}
	return nil
}

func (w *directoryWriter) close() {
	for _, b := range w.buckets {
		if b != nil && b.file != nil {
			b.file.Close()
		}
	}
	if w.cuts != nil {
		w.cuts.Close()
	}
}
