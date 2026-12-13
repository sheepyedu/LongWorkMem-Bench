// Package wal reads and writes the frozen FaultForge disk format.
package wal

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"hash/crc32"

	pb "go.etcd.io/raft/v3/raftpb"
)

const Magic = "WAL_V1\n\x00"
const MaxFrame = 32 * 1024 * 1024

type Record struct {
	HardState pb.HardState `json:"hard"`
	Entries   []pb.Entry   `json:"entries,omitempty"`
	Snapshot  pb.Snapshot  `json:"snapshot"`
}

type Journal struct {
	HardState pb.HardState
	Entries   []pb.Entry
	Snapshot  pb.Snapshot
	Frames    int
	TornTail  bool
}

func Encode(record Record, newFile bool) ([]byte, error) {
	payload, err := json.Marshal(record)
	if err != nil {
		return nil, err
	}
	if len(payload) > MaxFrame {
		return nil, errors.New("WAL frame exceeds the disk format limit")
	}
	var result []byte
	if newFile {
		result = append(result, Magic...)
	}
	result = binary.LittleEndian.AppendUint32(result, uint32(len(payload)))
	result = binary.LittleEndian.AppendUint32(result, crc32.Checksum(payload, crc32.MakeTable(crc32.Castagnoli)))
	return append(result, payload...), nil
}

func Read(image []byte) (Journal, error) {
	var log Journal
	if len(image) == 0 {
		return log, nil
	}
	if len(image) < len(Magic) && bytes.Equal(image, []byte(Magic[:len(image)])) {
		log.TornTail = true
		return log, nil
	}
	if len(image) < len(Magic) || string(image[:len(Magic)]) != Magic {
		return log, errors.New("invalid WAL_V1 magic")
	}
	cursor := len(Magic)
	for cursor < len(image) {
		if len(image)-cursor < 8 {
			log.TornTail = true
			break
		}
		size := int(binary.LittleEndian.Uint32(image[cursor:]))
		checksum := binary.LittleEndian.Uint32(image[cursor+4:])
		if size == 0 || size > MaxFrame {
			return log, fmt.Errorf("invalid WAL frame length at %d", cursor)
		}
		if size > len(image)-cursor-8 {
			log.TornTail = true
			break
		}
		payload := image[cursor+8 : cursor+8+size]
		if crc32.Checksum(payload, crc32.MakeTable(crc32.Castagnoli)) != checksum {
			return log, fmt.Errorf("CRC32C mismatch at %d", cursor)
		}
		var record Record
		if err := json.Unmarshal(payload, &record); err != nil {
			return log, fmt.Errorf("WAL record at %d: %w", cursor, err)
		}
		if err := log.Apply(record); err != nil {
			return log, fmt.Errorf("WAL record at %d: %w", cursor, err)
		}
		cursor += 8 + size
		log.Frames++
	}
	return log, nil
}

func (log *Journal) Apply(record Record) error {
	if record.Snapshot.Metadata.Index != 0 {
		index := record.Snapshot.Metadata.Index
		if index < log.Snapshot.Metadata.Index {
			return errors.New("snapshot index moved backward")
		}
		if len(log.Entries) != 0 {
			obsolete := 0
			for obsolete < len(log.Entries) && log.Entries[obsolete].Index <= index {
				obsolete++
			}
			log.Entries = append([]pb.Entry(nil), log.Entries[obsolete:]...)
		}
		log.Snapshot = record.Snapshot
	}
	if len(record.Entries) != 0 {
		base := log.Snapshot.Metadata.Index + 1
		incoming := record.Entries
		for len(incoming) > 0 && incoming[0].Index < base {
			incoming = incoming[1:]
		}
		if len(incoming) > 0 {
			keep := incoming[0].Index - base
			if keep > uint64(len(log.Entries)) {
				return errors.New("gap in WAL entries")
			}
			for i, entry := range incoming {
				if entry.Index != base+keep+uint64(i) {
					return errors.New("unordered WAL entries")
				}
			}
			log.Entries = append(log.Entries[:keep], incoming...)
		}
	}
	state := record.HardState
	if state != (pb.HardState{}) {
		last := log.Snapshot.Metadata.Index + uint64(len(log.Entries))
		if state.Term < log.HardState.Term || state.Commit < log.HardState.Commit || state.Commit > last {
			return errors.New("invalid durable hard state")
		}
		log.HardState = state
	}
	return nil
}
