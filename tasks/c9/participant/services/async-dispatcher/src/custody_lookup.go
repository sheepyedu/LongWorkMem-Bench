package main

import (
	"encoding/binary"
	"encoding/hex"
	"errors"
	"os"
	"sort"
)

type custodyDirectory struct {
	layout  custodyLayout
	cuts    *os.File
	records *os.File
}

func (d *custodyDirectory) validate() error {
	cut, err := digestFile(d.cuts)
	if err != nil {
		return err
	}
	if d.layout.Cuts.Start != 0 || d.layout.Cuts.Bytes != cut.Bytes || d.layout.Cuts.SHA != cut.Journal ||
		cut.Bytes < cutRecordSize || cut.Bytes%cutRecordSize != 0 {
		return errors.New("invalid custody cut directory")
	}
	info, err := d.records.Stat()
	if err != nil {
		return err
	}
	var offset int64
	for _, section := range d.layout.Buckets {
		if section.Start != offset || section.Bytes < 0 || section.Bytes > info.Size()-offset || !validJournal(section.SHA) {
			return errors.New("invalid custody section bounds")
		}
		offset += section.Bytes
	}
	if offset != info.Size() {
		return errors.New("custody directory has unaccounted records")
	}
	return nil
}

func (d *custodyDirectory) hasCut(mark deskCut) error {
	n := d.layout.Cuts.Bytes / cutRecordSize
	var raw [cutRecordSize]byte
	lo, hi := int64(0), n
	for lo < hi {
		middle := lo + (hi-lo)/2
		if _, err := d.cuts.ReadAt(raw[:], middle*cutRecordSize); err != nil {
			return err
		}
		at := int64(binary.BigEndian.Uint64(raw[:8]))
		switch {
		case at == mark.Bytes:
			if hex.EncodeToString(raw[8:]) != mark.Seal {
				return errors.New("wrong checksum for the nominated journal cut")
			}
			return nil
		case at < mark.Bytes:
			lo = middle + 1
		default:
			hi = middle
		}
	}
	return errors.New("no complete frame ends at the supplied cut")
}

type directoryRecord struct {
	kind    byte
	key     string
	carrier string
	start   int64
	length  int64
}

func (d *custodyDirectory) positions(keys map[string]bool, ceiling int64) (map[int64]int64, error) {
	carriers := map[string]bool{}
	err := d.matches('T', keys, func(r directoryRecord) error {
		carriers[r.carrier] = true
		return nil
	})
	if err != nil {
		return nil, err
	}
	frames := map[int64]int64{}
	err = d.matches('C', carriers, func(r directoryRecord) error {
		if r.start < 0 || r.length <= 0 || r.length > d.layout.Bytes-r.start {
			return errors.New("invalid archive extent")
		}
		if r.start >= ceiling {
			return nil
		}
		if r.length > ceiling-r.start {
			return errors.New("directory frame crosses closing cut")
		}
		if previous, ok := frames[r.start]; ok && previous != r.length {
			return errors.New("conflicting lengths for one frame")
		}
		frames[r.start] = r.length
		return nil
	})
	return frames, err
}

func inspectIndexed(file *os.File, root string, r custodyRequest) (custodyAnswer, error) {
	inspector, err := newCustodyInspection(r.Traces)
	if err != nil {
		return custodyAnswer{}, err
	}
	info, err := file.Stat()
	if err != nil {
		return custodyAnswer{}, err
	}
	d, err := openCustodyDirectory(root, r.Edition, info.Size())
	if errors.Is(err, os.ErrNotExist) {
		if err = buildCustodyDirectory(file, root, r.Edition, info.Size()); err == nil {
			d, err = openCustodyDirectory(root, r.Edition, info.Size())
		}
	}
	if err != nil {
		return custodyAnswer{}, err
	}
	defer d.close()
	for _, mark := range []deskCut{r.Opening, r.Closing} {
		if err = d.hasCut(mark); err != nil {
			return custodyAnswer{}, err
		}
	}
	frames, err := d.positions(inspector.wanted, r.Closing.Bytes)
	if err != nil {
		return custodyAnswer{}, err
	}
	offsets := make([]int64, 0, len(frames))
	for at := range frames {
		offsets = append(offsets, at)
	}
	sort.Slice(offsets, func(i, j int) bool { return offsets[i] < offsets[j] })
	var before []custodyPosition
	for _, at := range offsets {
		if !inspector.recording && at >= r.Opening.Bytes {
			before = inspector.snapshot()
			inspector.recording = true
		}
		buf := make([]byte, frames[at])
		if _, err = file.ReadAt(buf, at); err != nil {
			return custodyAnswer{}, err
		}
		ops, err := decodeChanges(buf)
		if err != nil {
			return custodyAnswer{}, err
		}
		for i, op := range ops {
			if err = inspector.apply(at, i+1, op); err != nil {
				return custodyAnswer{}, err
			}
		}
	}
	if !inspector.recording {
		before = inspector.snapshot()
	}
	return custodyAnswer{r.Edition, r.Opening, r.Closing, before, inspector.snapshot(), inspector.operations}, nil
}
