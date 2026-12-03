package main

import (
	"crypto/sha256"
	"encoding/hex"
	"io"
	"os"
	"strings"
)

func digestFile(file *os.File) (archiveEntry, error) {
	stat, err := file.Stat()
	if err != nil {
		return archiveEntry{}, err
	}
	hash := sha256.New()
	n, err := io.Copy(hash, io.NewSectionReader(file, 0, stat.Size()))
	if err != nil {
		return archiveEntry{}, err
	}
	if n != stat.Size() {
		return archiveEntry{}, io.ErrUnexpectedEOF
	}
	return archiveEntry{hex.EncodeToString(hash.Sum(nil)), n}, nil
}

func validJournal(name string) bool {
	if len(name) != 64 || name != strings.ToLower(name) {
		return false
	}
	_, err := hex.DecodeString(name)
	return err == nil
}
