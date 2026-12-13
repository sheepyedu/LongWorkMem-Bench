package main

import (
	"archcourt.local/platform/services/gateway-edge/src/folio"
	"bufio"
	"fmt"
	"io"
	"os"
)

func openSpool(path string) (*spool, error) {
	f, err := folio.Open(path)
	if err != nil {
		return nil, err
	}
	s := emptySpool(path, f, ordinaryBodyBudget)
	if err = s.readTape(true); err != nil {
		f.Close()
		return nil, err
	}
	if _, err = f.Seek(0, io.SeekEnd); err != nil {
		f.Close()
		return nil, err
	}
	return s, nil
}

func emptySpool(path string, f *os.File, budget int) *spool {
	return &spool{path: path, log: f, bodyBudget: budget, entries: make(map[string]*entry), index: newLaneBook(), shiftFiles: make(map[string]payloadExtent), failedNotices: map[string]failureNotice{}}
}

func (s *spool) readTape(repairTail bool) error {
	f := s.log
	r := bufio.NewReader(f)
	var consumed int64
	for {
		line, e := r.ReadBytes('\n')
		if e == io.EOF {
			// Only a torn final record is recoverable. Interior corruption requires repair.
			if len(line) > 0 {
				if !repairTail {
					return io.ErrUnexpectedEOF
				}
				if err := f.Truncate(consumed); err != nil {
					return err
				}
				if err := f.Sync(); err != nil {
					return err
				}
			}
			break
		}
		if e != nil {
			return e
		}
		if err := s.replayLine(line, consumed); err != nil {
			return fmt.Errorf("journal offset %d: %w", consumed, err)
		}
		consumed += int64(len(line))
	}
	s.end = consumed
	return nil
}
