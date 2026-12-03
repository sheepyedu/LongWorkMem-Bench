package main

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
)

func (w *tapeWalker) verify(mark deskCut) error {
	if w.position != mark.Bytes {
		return errors.New("cut is inside a durable frame")
	}
	if hex.EncodeToString(w.hash.Sum(nil)) != mark.Seal {
		return errors.New("different journal generation at the nominated cut")
	}
	return nil
}

func decodeChanges(line []byte) ([]change, error) {
	var head struct {
		Format string `json:"format"`
		Kind   string `json:"kind"`
	}
	if err := json.Unmarshal(line, &head); err != nil {
		return nil, err
	}
	if head.Format == "" && head.Kind != "" {
		var one change
		if err := json.Unmarshal(line, &one); err != nil {
			return nil, err
		}
		return []change{one}, nil
	}
	if head.Format != "dispatch/atomic-v1" || head.Kind != "" {
		return nil, errors.New("unknown carrier tape format")
	}
	return readGroup(line)
}

func (w *tapeWalker) advance(mark deskCut, visit func(int64, int, change) error) error {
	for w.position < mark.Bytes {
		start := w.position
		row, err := w.reader.ReadBytes('\n')
		if err != nil {
			return fmt.Errorf("unfinished frame at %d: %w", start, err)
		}
		w.position += int64(len(row))
		if w.position > mark.Bytes {
			return errors.New("a desk cut cannot divide an atomic frame")
		}
		w.hash.Write(row)
		changes, err := decodeChanges(row)
		if err != nil {
			return fmt.Errorf("invalid frame at %d: %w", start, err)
		}
		for i, operation := range changes {
			if err := visit(start, i+1, operation); err != nil {
				return fmt.Errorf("frame %d item %d: %w", start, i+1, err)
			}
		}
	}
	return w.verify(mark)
}
