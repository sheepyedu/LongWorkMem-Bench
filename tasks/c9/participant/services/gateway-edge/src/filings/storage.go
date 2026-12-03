package filings

import (
	"errors"
	"fmt"
	"sync"
)

type Store struct {
	root string
	// The index is striped by business identity. Work on another office's
	// close can continue while the carrier acknowledges a page.
	stripes [64]sync.Mutex
}

type office struct {
	dir string
	ref File
}

func pagePath(index int, kind string) string {
	return fmt.Sprintf("part-%04d.%s.json", index, kind)
}

func (o office) header() (Header, error) {
	var h Header
	ok, err := o.read("file.json", &h)
	if err != nil {
		return h, err
	}
	if !ok {
		return h, fmt.Errorf("%w: file has not been declared", ErrInput)
	}
	if h.File != o.ref {
		return h, errors.New("stored declaration has the wrong business identity")
	}
	return h, h.valid()
}

func (s *Store) Declare(h Header) (Progress, error) {
	if err := h.valid(); err != nil {
		return Progress{}, err
	}
	office, unlock, err := s.lock(h.File)
	if err != nil {
		return Progress{}, err
	}
	defer unlock()
	if err := directory(office.dir); err != nil {
		return Progress{}, err
	}
	if err := office.write("file.json", h); err != nil {
		return Progress{}, err
	}
	return office.progress(h)
}
