package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
)

type checkpointRequest struct {
	Through *uint64 `json:"through,omitempty"`
}

type checkpointReceipt struct {
	Original archiveEntry    `json:"original"`
	Active   archiveEntry    `json:"active"`
	State    checkpointStats `json:"state"`
}

func (s *spool) checkpoint(q checkpointRequest) (checkpointReceipt, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	var result checkpointReceipt
	if s.failed != nil {
		return result, s.failed
	}
	if q.Through != nil && uint64(len(s.order)) != *q.Through {
		return result, conflict
	}
	if err := s.writer.CloseExtent(s.log,s.end); err != nil {
		return result, err
	}
	old, err := recordPredecessor(s.path, s.log)
	if err != nil {
		return result, err
	}
	result.Original = old

	path := s.path + ".installing"
	next, err := os.OpenFile(path, os.O_CREATE|os.O_TRUNC|os.O_RDWR, 0600)
	if err != nil {
		return result, err
	}
	defer os.Remove(path)
	replaced := false
	defer func() {
		if !replaced {
			next.Close()
		}
	}()
	checksum := sha256.New()
	buffer := bufio.NewWriterSize(io.MultiWriter(next, checksum), 65536)
	locations := make(map[string]payloadExtent, len(s.entries))
	filings := make(map[string]payloadExtent, len(s.shiftFiles))
	result.State, err = s.writeRestart(buffer, locations, filings)
	if err != nil {
		return result, err
	}
	if err = buffer.Flush(); err != nil {
		return result, err
	}
	if err = next.Sync(); err != nil {
		return result, err
	}
	active, err := digestFile(next)
	if err != nil {
		return result, err
	}
	if active.Journal != hex.EncodeToString(checksum.Sum(nil)) {
		return result, errors.New("restart image failed readback")
	}
	if err = os.Rename(path, s.path); err != nil {
		return result, err
	}
	replaced = true
	previous := s.log
	s.log = next
	s.end = active.Bytes
	s.shiftFiles = filings
	for id, location := range locations {
		s.entries[id].source = location
	}
	result.Active = active
	if err = previous.Close(); err == nil {
		err = syncDirectory(filepath.Dir(s.path))
	}
	if err != nil {
		s.failed = err
		return result, err
	}
	return result, nil
}
