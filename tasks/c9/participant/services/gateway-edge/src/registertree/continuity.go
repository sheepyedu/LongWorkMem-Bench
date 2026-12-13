package registertree

import (
	"crypto/sha256"
	"errors"
)

// Segment is a perfect subtree. Offsets refer to the numbering used by the
// issuing office, including for a suffix that starts in the middle of a tree.
type Segment struct {
	Offset int    `json:"offset"`
	Count  int    `json:"count"`
	Seal   string `json:"seal"`
}

type span struct {
	offset int
	width  int
	sum    Digest
}

// Frontier holds only adjacent perfect subtrees; no raw commercial details are
// retained. A suffix whose first offset is odd cannot merge its first leaf left.
type Frontier struct {
	first int
	next  int
	spans []span
}

func Begin(offset int) (*Frontier, error) {
	if offset < 0 {
		return nil, errors.New("negative register offset")
	}
	return &Frontier{first: offset, next: offset}, nil
}

func (f *Frontier) Next() int { return f.next }

func (f *Frontier) Receipt() []Segment {
	proof := make([]Segment, 0, len(f.spans))
	for _, s := range f.spans {
		proof = append(proof, Segment{s.offset, s.width, s.sum.Text()})
	}
	return proof
}

func (f *Frontier) Root() (Digest, error) {
	if f.first != 0 {
		return Digest{}, errors.New("a suffix has no independent register root")
	}
	if len(f.spans) == 0 {
		return sha256.Sum256(nil), nil
	}
	result := f.spans[len(f.spans)-1].sum
	for i := len(f.spans) - 2; i >= 0; i-- {
		result = join(f.spans[i].sum, result)
	}
	return result, nil
}
