package registertree

import (
	"errors"
)

func (t *Tree) Path(index int) ([]Neighbour, error) {
	if index < 0 || index >= t.length {
		return nil, errors.New("register position is outside the issued range")
	}
	path := []Neighbour{}
	node := t.root
	for node.left != nil {
		if index < node.left.end {
			path = append(path, Neighbour{"right", node.right.value.Text()})
			node = node.left
		} else {
			path = append(path, Neighbour{"left", node.left.value.Text()})
			node = node.right
		}
	}
	for i, j := 0, len(path)-1; i < j; i, j = i+1, j-1 {
		path[i], path[j] = path[j], path[i]
	}
	return path, nil
}

func Verify(record []byte, index, length int, path []Neighbour, root string) bool {
	if index < 0 || index >= length {
		return false
	}
	expected := []string{}
	start, end := 0, length
	for end-start > 1 {
		width := 1
		for width < (end-start+1)/2 {
			width *= 2
		}
		if index < start+width {
			expected = append(expected, "right")
			end = start + width
		} else {
			expected = append(expected, "left")
			start += width
		}
	}
	if len(expected) != len(path) {
		return false
	}
	value := Leaf(record)
	for i, adjacent := range path {
		if adjacent.Side != expected[len(expected)-1-i] {
			return false
		}
		other, err := parseDigest(adjacent.Digest)
		if err != nil {
			return false
		}
		if adjacent.Side == "left" {
			value = join(other, value)
		} else {
			value = join(value, other)
		}
	}
	return value.Text() == root
}
