package filings

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

func (o office) read(name string, target any) (bool, error) {
	contents, err := os.ReadFile(filepath.Join(o.dir, name))
	if errors.Is(err, os.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if err = json.Unmarshal(contents, target); err != nil {
		return false, fmt.Errorf("cannot decode stored %s: %w", name, err)
	}
	return true, nil
}

func (o office) write(name string, data any) error {
	body, err := json.Marshal(data)
	if err != nil {
		return err
	}
	dst := filepath.Join(o.dir, name)
	previous, err := os.ReadFile(dst)
	if err == nil {
		if bytes.Equal(previous, body) {
			return nil
		}
		return fmt.Errorf("%w: %s is immutable", ErrConflict, name)
	}
	if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	f, err := os.CreateTemp(o.dir, ".receiving-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if _, err = f.Write(body); err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err = os.Rename(f.Name(), dst); err != nil {
		return err
	}
	return syncDir(o.dir)
}
