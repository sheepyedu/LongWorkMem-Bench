// Package folio writes the clearing desks' line-oriented journals. The
// custodian can reserve a written extent while keeping the same on-disk
// records and byte offsets used by earlier readers.
package folio

import (
	"bytes"
	"errors"
	"io"
	"math"
	"os"
	"path/filepath"
)

var blank = bytes.Repeat([]byte{' '}, 64<<10)

// A Writer belongs to one file and is used under that owner's journal lock.
// reserved describes backing space, independently of the last filed byte.
type Writer struct {
	extent   int64
	reserved int64
}

// Open also makes a newly created directory entry durable. Only the creator
// has to sync the directory; an existing journal retains its original inode.
func Open(path string) (*os.File, error) {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if errors.Is(err, os.ErrExist) {
		return os.OpenFile(path, os.O_RDWR, 0600)
	}
	if err != nil {
		return nil, err
	}
	dir, err := os.Open(filepath.Dir(path))
	if err == nil {
		err = dir.Sync()
		closed := dir.Close()
		if err == nil {
			err = closed
		}
	}
	if err != nil {
		f.Close()
		return nil, err
	}
	return f, nil
}

func writeAt(file *os.File, p []byte, position int64) error {
	n, err := file.WriteAt(p, position)
	if err == nil && n != len(p) {
		return io.ErrShortWrite
	}
	return err
}

func (w *Writer) Append(file *os.File, end int64, record []byte) error {
	if len(record) == 0 || record[len(record)-1] != '\n' || end < 0 || int64(len(record)) > math.MaxInt64-end {
		return errors.New("invalid journal frame boundary")
	}
	if err := w.prepare(file, end, end+int64(len(record))); err != nil {
		return err
	}
	if err := writeAt(file, record, end); err != nil {
		return err
	}
	return file.Sync()
}
