package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

// A sealed tape is never repaired in place; recovering a writable live spool
// and verifying a historical edition use different tail policies.
func loadClosedTape(path, edition string) (*spool, error) {
	if !validJournal(edition) {
		return nil, errors.New("a closed carrier journal digest is required")
	}
	name := filepath.Join(archiveDir(path), edition+".jsonl")
	file, err := os.Open(name)
	if err != nil {
		return nil, err
	}
	archived, err := digestFile(file)
	if err != nil {
		file.Close()
		return nil, err
	}
	if archived.Journal != edition {
		file.Close()
		return nil, errors.New("closed carrier book differs from its receipt")
	}
	snapshot := emptySpool(name, file, 0)
	if err = snapshot.readTape(false); err != nil {
		file.Close()
		return nil, fmt.Errorf("reading closed carrier book: %w", err)
	}
	return snapshot, nil
}
