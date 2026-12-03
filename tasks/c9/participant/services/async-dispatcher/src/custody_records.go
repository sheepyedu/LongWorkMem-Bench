package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"io"
)

func directoryString(r io.Reader) (string, error) {
	var length [4]byte
	if _, err := io.ReadFull(r, length[:]); err != nil {
		return "", err
	}
	size := binary.BigEndian.Uint32(length[:])
	if size > 8<<20 {
		return "", errors.New("key exceeds the public delivery frame size")
	}
	raw := make([]byte, int(size))
	if _, err := io.ReadFull(r, raw); err != nil {
		return "", err
	}
	return string(raw), nil
}

func readDirectoryRecord(r *bufio.Reader) (directoryRecord, error) {
	var row directoryRecord
	var err error
	row.kind, err = r.ReadByte()
	if err != nil {
		return row, err
	}
	row.key, err = directoryString(r)
	if err != nil {
		return row, err
	}
	switch row.kind {
	case 'T':
		row.carrier, err = directoryString(r)
	case 'C':
		var loc [16]byte
		if _, err = io.ReadFull(r, loc[:]); err == nil {
			row.start = int64(binary.BigEndian.Uint64(loc[:8]))
			row.length = int64(binary.BigEndian.Uint64(loc[8:]))
		}
	default:
		return row, errors.New("unrecognized custody directory record")
	}
	return row, err
}

func (d *custodyDirectory) matches(kind byte, keys map[string]bool, visit func(directoryRecord) error) error {
	needed := map[int]bool{}
	for key := range keys {
		needed[bucketFor(kind, key)] = true
	}
	for i, section := range d.layout.Buckets {
		if !needed[i] {
			continue
		}
		digest := sha256.New()
		reader := bufio.NewReader(io.TeeReader(io.NewSectionReader(d.records, section.Start, section.Bytes), digest))
		for {
			if _, err := reader.Peek(1); err != nil {
				if err == io.EOF {
					break
				}
				return err
			}
			item, err := readDirectoryRecord(reader)
			if err != nil {
				return err
			}
			if item.kind == kind && keys[item.key] {
				if err = visit(item); err != nil {
					return err
				}
			}
		}
		if hex.EncodeToString(digest.Sum(nil)) != section.SHA {
			return errors.New("custody section differs from its receipt")
		}
	}
	return nil
}
