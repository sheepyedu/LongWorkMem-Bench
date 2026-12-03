package filings

import (
	"fmt"
	"os"
	"path/filepath"
)

func syncDir(path string) error {
	directory, err := os.Open(path)
	if err != nil {
		return err
	}
	defer directory.Close()
	return directory.Sync()
}

func directory(path string) error {
	err := os.Mkdir(path, 0700)
	if os.IsExist(err) {
		state, err := os.Stat(path)
		if err != nil {
			return err
		}
		if !state.IsDir() {
			return fmt.Errorf("closing-file store occupied by a file")
		}
		return nil
	}
	if err != nil {
		return err
	}
	return syncDir(filepath.Dir(path))
}

func Open(path string) (*Store, error) {
	if err := directory(path); err != nil {
		return nil, err
	}
	return &Store{root: path}, nil
}

func (s *Store) lock(file File) (office, func(), error) {
	if err := file.valid(); err != nil {
		return office{}, nil, err
	}
	bucket := file.directory()
	var index uint
	for _, b := range []byte(bucket[:8]) {
		index = index*33 + uint(b)
	}
	l := &s.stripes[index%uint(len(s.stripes))]
	l.Lock()
	return office{filepath.Join(s.root, bucket), file}, l.Unlock, nil
}
