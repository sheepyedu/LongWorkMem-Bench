package main

import (
	"bufio"
	"crypto/sha256"
	"hash"
	"io"
	"os"
	"path/filepath"
)

// A desk cut identifies the complete durable prefix observed by the clerk. Byte
// positions alone cannot identify a prefix after the operator compacts the spool.
type deskCut struct {
	Bytes int64  `json:"bytes"`
	Seal  string `json:"seal"`
}

type tapeWalker struct {
	reader   *bufio.Reader
	hash     hash.Hash
	position int64
}

func inspectCustody(path string, r custodyRequest) (custodyAnswer, error) {
	inspector, err := newCustodyInspection(r.Traces)
	if err != nil {
		return custodyAnswer{}, err
	}
	file, err := custodyFile(path, r.Edition, r.Opening, r.Closing)
	if err != nil {
		return custodyAnswer{}, err
	}
	defer file.Close()
	// An index is never required to recover cash evidence. A restored
	// read-only archive, or an interrupted cache build, can be read directly.
	root := filepath.Join(archiveDir(path), r.Edition+".custody-v1")
	if indexed, indexErr := inspectIndexed(file, root, r); indexErr == nil {
		return indexed, nil
	}
	return inspectSequential(file, r, inspector)
}

func inspectSequential(file *os.File, r custodyRequest, inspector *custodyInspection) (custodyAnswer, error) {
	var err error
	w := tapeWalker{reader: bufio.NewReader(io.NewSectionReader(file, 0, r.Closing.Bytes)), hash: sha256.New()}
	if err = w.advance(r.Opening, inspector.apply); err != nil {
		return custodyAnswer{}, err
	}
	before := inspector.snapshot()
	inspector.recording = true
	if err = w.advance(r.Closing, inspector.apply); err != nil {
		return custodyAnswer{}, err
	}
	return custodyAnswer{r.Edition, r.Opening, r.Closing, before, inspector.snapshot(), inspector.operations}, nil
}
