package main

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
)

func (s *spool) deskCut() (deskCut, error) {
	s.mu.Lock()
	if s.failed != nil {
		err := s.failed
		s.mu.Unlock()
		return deskCut{}, err
	}
	// Pin the current file under the writer lock, then hash only its admitted
	// prefix. Later appends and a concurrent compact-and-rename can proceed.
	end := s.end
	file, err := os.Open(s.path)
	s.mu.Unlock()
	if err != nil {
		return deskCut{}, err
	}
	defer file.Close()
	digest := sha256.New()
	n, err := io.Copy(digest, io.NewSectionReader(file, 0, end))
	if err != nil {
		return deskCut{}, err
	}
	if n != end {
		return deskCut{}, io.ErrUnexpectedEOF
	}
	return deskCut{end, hex.EncodeToString(digest.Sum(nil))}, nil
}

func custodyFile(spoolPath, edition string, opening, closing deskCut) (*os.File, error) {
	if !validJournal(edition) || !validJournal(opening.Seal) || !validJournal(closing.Seal) {
		return nil, errors.New("invalid custody seal")
	}
	if opening.Bytes < 0 || opening.Bytes > closing.Bytes {
		return nil, errors.New("reversed custody window")
	}
	file, err := os.Open(filepath.Join(archiveDir(spoolPath), edition+".jsonl"))
	if err != nil {
		return nil, err
	}
	stamp, err := digestFile(file)
	if err == nil && (stamp.Journal != edition || closing.Bytes > stamp.Bytes) {
		err = errors.New("requested custody window is not in the closed tape")
	}
	if err != nil {
		file.Close()
		return nil, err
	}
	return file, nil
}
