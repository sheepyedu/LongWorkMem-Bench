package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
)

func readLayout(root, edition string, size int64) (custodyLayout, error) {
	var layout custodyLayout
	f, err := os.Open(filepath.Join(root, "layout"))
	if err != nil {
		return layout, err
	}
	defer f.Close()
	const layoutLimit = 64 << 10
	raw, err := io.ReadAll(io.LimitReader(f, layoutLimit+1))
	if err != nil {
		return layout, err
	}
	if len(raw) > layoutLimit {
		return layout, errors.New("oversized custody directory header")
	}
	body, checksum, ok := bytes.Cut(raw, []byte{'\n'})
	digest := sha256.Sum256(body)
	if !ok || string(checksum) != hex.EncodeToString(digest[:]) {
		return layout, errors.New("invalid custody directory seal")
	}
	if err = json.Unmarshal(body, &layout); err != nil {
		return layout, err
	}
	if layout.Edition != edition || layout.Bytes != size || len(layout.Buckets) != custodyBuckets {
		return layout, errors.New("directory does not belong to the named carrier tape")
	}
	return layout, nil
}

func openCustodyDirectory(root, edition string, size int64) (*custodyDirectory, error) {
	layout, err := readLayout(root, edition, size)
	if err != nil {
		return nil, err
	}
	d := &custodyDirectory{layout: layout}
	d.cuts, err = os.Open(filepath.Join(root, "cuts"))
	if err != nil {
		return nil, err
	}
	d.records, err = os.Open(filepath.Join(root, "records"))
	if err != nil {
		d.close()
		return nil, err
	}
	if err = d.validate(); err != nil {
		d.close()
		return nil, err
	}
	return d, nil
}

func (d *custodyDirectory) close() {
	if d.cuts != nil {
		d.cuts.Close()
	}
	if d.records != nil {
		d.records.Close()
	}
}
