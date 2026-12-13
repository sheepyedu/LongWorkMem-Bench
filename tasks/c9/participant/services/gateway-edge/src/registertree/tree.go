// Package registertree numbers the leaves of an issued commercial register in
// journal order. A prefix with an odd population is never padded with a repeated leaf.
package registertree

import (
	"crypto/sha256"
)

type Digest [sha256.Size]byte

type branch struct {
	start, end  int
	value       Digest
	left, right *branch
}

type Tree struct {
	root   *branch
	length int
}

func build(leaves []Digest, start, end int) *branch {
	if end-start == 1 {
		return &branch{start: start, end: end, value: leaves[start]}
	}
	// Divide at the largest perfect subtree strictly smaller than this range.
	width := 1
	for 2*width < end-start {
		width *= 2
	}
	split := start + width
	left := build(leaves, start, split)
	right := build(leaves, split, end)
	return &branch{start: start, end: end, value: join(left.value, right.value), left: left, right: right}
}

func New(leaves []Digest) *Tree {
	t := &Tree{length: len(leaves)}
	if len(leaves) > 0 {
		t.root = build(leaves, 0, len(leaves))
	}
	return t
}

func (t *Tree) Root() Digest {
	if t.root == nil {
		return sha256.Sum256(nil)
	}
	return t.root.value
}

type Neighbour struct {
	Side   string `json:"side"`
	Digest string `json:"digest"`
}
