package main

import (
	"errors"
	"io"
	"os"
	"path/filepath"
)

func syncDirectory(path string) error {
	dir, err := os.Open(path)
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

func recordPredecessor(path string, file *os.File) (archiveEntry, error) {
	source, err := digestFile(file)
	if err != nil {
		return archiveEntry{}, err
	}
	root := archiveDir(path)
	if err = os.MkdirAll(root, 0700); err != nil {
		return archiveEntry{}, err
	}
	target := filepath.Join(root, source.Journal+".jsonl")
	// Copy, do not link. A crash before replacing the active file must never
	// leave an archive sharing a writable inode with the restarted dispatcher.
	prior, err := os.Open(target)
	if err == nil {
		defer prior.Close()
		existing, e := digestFile(prior)
		if e != nil {
			return archiveEntry{}, e
		}
		if existing != source {
			return archiveEntry{}, errors.New("archived edition failed validation")
		}
		return source, nil
	}
	if !errors.Is(err, os.ErrNotExist) {
		return archiveEntry{}, err
	}
	pending := filepath.Join(root, "copy.pending")
	output, err := os.OpenFile(pending, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0600)
	if err != nil {
		return archiveEntry{}, err
	}
	defer os.Remove(pending)
	n, copyErr := io.Copy(output, io.NewSectionReader(file, 0, source.Bytes))
	if copyErr == nil && n != source.Bytes {
		copyErr = io.ErrShortWrite
	}
	if copyErr == nil {
		copyErr = output.Sync()
	}
	closeErr := output.Close()
	if copyErr != nil {
		return archiveEntry{}, copyErr
	}
	if closeErr != nil {
		return archiveEntry{}, closeErr
	}
	if err = os.Rename(pending, target); err != nil {
		return archiveEntry{}, err
	}
	return source, syncDirectory(root)
}
