// Package filings records the wholesale office's paged closing files. The
// gateway can restart between carrier acknowledgement and local publication.
package filings

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"unicode"
)

var ErrConflict = errors.New("conflicting closing file")
var ErrInput = errors.New("invalid closing file")

type File struct {
	Office string `json:"office"`
	Number string `json:"file_number"`
}

type Header struct {
	File
	Currency string `json:"currency"`
	Pages    int    `json:"pages"`
	Count    int    `json:"entries"`
	Balance  int64  `json:"net_minor"`
	Received int64  `json:"received_at"`
}

type Page struct {
	File
	NumberInFile int               `json:"page"`
	Entries      []json.RawMessage `json:"orders"`
}

type Endorsement struct {
	File
	Declaration string `json:"declaration"`
}

type Acknowledgement struct {
	Page     int      `json:"page"`
	Content  string   `json:"content"`
	Receipts []string `json:"receipts"`
}

type Delivery struct {
	Page     int             `json:"page"`
	Content  string          `json:"content"`
	Carrier  json.RawMessage `json:"carrier"`
	Receipts []string        `json:"receipts"`
}

type Closing struct {
	Header      Header   `json:"header"`
	Declaration string   `json:"declaration"`
	Contents    []string `json:"contents"`
}

type Progress struct {
	File
	State       string   `json:"state"`
	Declaration string   `json:"declaration"`
	Received    []int    `json:"received_pages"`
	Published   []int    `json:"published_pages"`
	Missing     []int    `json:"missing_pages"`
	Receipts    []string `json:"receipts,omitempty"`
}

func digest(raw []byte) string {
	key := sha256.Sum256(raw)
	return hex.EncodeToString(key[:])
}

func validName(s string) bool {
	if s == "" || len(s) > 160 || s != strings.TrimSpace(s) {
		return false
	}
	return strings.IndexFunc(s, unicode.IsControl) < 0
}

func (f File) valid() error {
	if !validName(f.Office) || !validName(f.Number) {
		return fmt.Errorf("%w: office and file number are required", ErrInput)
	}
	return nil
}

func (h Header) valid() error {
	if err := h.File.valid(); err != nil {
		return err
	}
	if h.Currency != "USD" && h.Currency != "EUR" {
		return fmt.Errorf("%w: unknown settlement denomination", ErrInput)
	}
	if h.Pages < 1 || h.Pages > 256 || h.Count < h.Pages || h.Count > h.Pages*1024 || h.Received < 0 {
		return fmt.Errorf("%w: inconsistent file declaration", ErrInput)
	}
	return nil
}

func (f File) directory() string {
	// Length framing distinguishes e.g. an office suffix from a file prefix.
	return digest([]byte(fmt.Sprintf("%d:%s%d:%s", len(f.Office), f.Office, len(f.Number), f.Number)))
}
