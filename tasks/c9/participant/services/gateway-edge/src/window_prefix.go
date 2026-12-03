package main

import (
	"errors"
	"os"
)

func (r *admissionRegistry) prefix(scope registerScope) (*os.File, int64, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.log.failed != nil {
		return nil, 0, r.log.failed
	}
	if scope.From < 0 || scope.Until <= scope.From {
		return nil, 0, errors.New("invalid admission register period")
	}
	// An independent read descriptor binds the same inode while new batches append.
	f, err := os.Open(r.log.file.Name())
	if err != nil {
		return nil, 0, err
	}
	// The trailing reserved space has no issued commercial folios.
	bound := r.log.end
	if scope.Cut != nil {
		if *scope.Cut < 0 || *scope.Cut > bound {
			f.Close()
			return nil, 0, errors.New("register extends beyond durable journal")
		}
		bound = *scope.Cut
	}
	return f, bound, nil
}
