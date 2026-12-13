// Package invoices reads a bilateral INVOIC D.96A profile used by the clearing office.
package invoices

import (
	"errors"
	"fmt"
	"strings"
	"unicode/utf8"
)

type separators struct{ component, element, decimal, escape, terminator byte }

type segment struct {
	tag     string
	fields  [][]string
	ordinal int
}

func delimiters(source string) (separators, string, error) {
	sep := separators{':', '+', '.', '?', '\''}
	if !strings.HasPrefix(source, "UNA") {
		return sep, source, nil
	}
	if len(source) < 9 {
		return sep, "", errors.New("truncated service string advice")
	}
	seen := map[byte]bool{}
	for _, c := range []byte(source[3:9]) {
		if c < 32 || c > 126 || seen[c] {
			return sep, "", errors.New("invalid or duplicate service character")
		}
		seen[c] = true
	}
	if source[7] != ' ' || !strings.ContainsRune(".,", rune(source[5])) {
		return sep, "", errors.New("unsupported version-three service advice")
	}
	sep = separators{source[3], source[4], source[5], source[6], source[8]}
	return sep, source[9:], nil
}

type scanner struct {
	source string
	sep    separators
	next   int
	number int
}

func newScanner(source string) (*scanner, error) {
	if !utf8.ValidString(source) || len(source) > 8<<20 {
		return nil, errors.New("invalid interchange text")
	}
	sep, rest, err := delimiters(source)
	if err != nil {
		return nil, err
	}
	return &scanner{source: rest, sep: sep}, nil
}

func (s *scanner) read() (segment, bool, error) {
	for s.next < len(s.source) && (s.source[s.next] == '\r' || s.source[s.next] == '\n') {
		s.next++
	}
	if s.next == len(s.source) {
		return segment{}, false, nil
	}
	s.number++
	var token strings.Builder
	var elements [][]string
	var parts []string
	finishComponent := func() { parts = append(parts, token.String()); token.Reset() }
	finishElement := func() { finishComponent(); elements = append(elements, parts); parts = nil }
	for s.next < len(s.source) {
		c := s.source[s.next]
		s.next++
		switch c {
		case s.sep.escape:
			if s.next == len(s.source) {
				return segment{}, false, errors.New("dangling release character")
			}
			next := s.source[s.next]
			s.next++
			if next != s.sep.escape && next != s.sep.element && next != s.sep.component && next != s.sep.terminator && next != s.sep.decimal {
				return segment{}, false, errors.New("release character precedes an ordinary byte")
			}
			token.WriteByte(next)
		case s.sep.component:
			finishComponent()
		case s.sep.element:
			finishElement()
		case s.sep.terminator:
			finishElement()
			if len(elements) < 2 || len(elements[0]) != 1 || len(elements[0][0]) != 3 {
				return segment{}, false, fmt.Errorf("invalid tag at segment %d", s.number)
			}
			tag := elements[0][0]
			for _, v := range tag {
				if v < 'A' || v > 'Z' {
					return segment{}, false, errors.New("invalid segment tag")
				}
			}
			return segment{tag, elements[1:], s.number}, true, nil
		default:
			if c < 32 || c == 127 {
				return segment{}, false, errors.New("control character inside a data element")
			}
			token.WriteByte(c)
		}
		if token.Len() > 65535 || len(elements) > 128 || len(parts) > 64 {
			return segment{}, false, errors.New("data element exceeds bilateral profile")
		}
	}
	return segment{}, false, fmt.Errorf("unterminated segment %d", s.number)
}

func (s segment) one(field int) (string, error) {
	if field >= len(s.fields) || len(s.fields[field]) != 1 || s.fields[field][0] == "" {
		return "", fmt.Errorf("%s segment %d lacks elementary field %d", s.tag, s.ordinal, field+1)
	}
	return s.fields[field][0], nil
}

func (s segment) qualified(field int, qualifier string) (string, error) {
	if field >= len(s.fields) || len(s.fields[field]) != 2 || s.fields[field][0] != qualifier || s.fields[field][1] == "" {
		return "", fmt.Errorf("expected %s component in %s", qualifier, s.tag)
	}
	return s.fields[field][1], nil
}

func (s *scanner) expect(tag string) (segment, error) {
	next, ok, err := s.read()
	if err != nil {
		return segment{}, err
	}
	if !ok || next.tag != tag {
		return segment{}, fmt.Errorf("expected %s at interchange position %d", tag, s.number)
	}
	return next, nil
}
