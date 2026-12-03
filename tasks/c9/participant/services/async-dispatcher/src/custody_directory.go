package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"hash"
	"io"
	"os"
	"path/filepath"
)

// The directory is a derived view. The sealed journal is the source of truth.
// Every bucket is independently verifiable, so a clerk looking up one folio
// need not decode every other customer's JSON journal movements.
const custodyBuckets = 64

const cutRecordSize = 8 + sha256.Size

type custodySection struct {
	Start int64  `json:"start"`
	Bytes int64  `json:"bytes"`
	SHA   string `json:"sha256"`
}

type custodyLayout struct {
	Edition string           `json:"edition"`
	Bytes   int64            `json:"journal_bytes"`
	Cuts    custodySection   `json:"cuts"`
	Buckets []custodySection `json:"buckets"`
}

type custodyBucketWriter struct {
	file   *os.File
	writer *bufio.Writer
	hash   hash.Hash
	bytes  int64
}

func bucketFor(kind byte, key string) int {
	h := sha256.New()
	h.Write([]byte{kind})
	io.WriteString(h, key)
	return int(h.Sum(nil)[0]) % custodyBuckets
}

type directoryWriter struct {
	root    string
	buckets [custodyBuckets]*custodyBucketWriter
	cuts    *os.File
}

func (w *directoryWriter) pack(edition string, size int64) (custodyLayout, error) {
	layout := custodyLayout{Edition: edition, Bytes: size, Buckets: make([]custodySection, custodyBuckets)}
	cutStamp, err := digestFile(w.cuts)
	if err != nil {
		return layout, err
	}
	layout.Cuts = custodySection{0, cutStamp.Bytes, cutStamp.Journal}
	out, err := os.Create(filepath.Join(w.root, "records"))
	if err != nil {
		return layout, err
	}
	defer out.Close()
	var offset int64
	for i, b := range w.buckets {
		section := custodySection{Start: offset, SHA: hex.EncodeToString(sha256.New().Sum(nil))}
		if b != nil {
			if err = b.writer.Flush(); err != nil {
				return layout, err
			}
			n, err := io.Copy(out, io.NewSectionReader(b.file, 0, b.bytes))
			if err != nil {
				return layout, err
			}
			if n != b.bytes {
				return layout, io.ErrUnexpectedEOF
			}
			section.Bytes = n
			section.SHA = hex.EncodeToString(b.hash.Sum(nil))
			name := b.file.Name()
			if err = b.file.Close(); err != nil {
				return layout, err
			}
			b.file = nil
			if err = os.Remove(name); err != nil {
				return layout, err
			}
		}
		layout.Buckets[i] = section
		offset += section.Bytes
	}
	return layout, out.Sync()
}

func buildCustodyDirectory(file *os.File, root, edition string, size int64) error {
	tmp, err := os.MkdirTemp(filepath.Dir(root), ".index-in-progress-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(tmp)
	w := directoryWriter{root: tmp}
	defer w.close()
	w.cuts, err = os.OpenFile(filepath.Join(tmp, "cuts"), os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	if err = w.ingest(file, edition, size); err != nil {
		return err
	}
	if err = w.cuts.Sync(); err != nil {
		return err
	}
	layout, err := w.pack(edition, size)
	if err != nil {
		return err
	}
	raw, err := json.Marshal(layout)
	if err != nil {
		return err
	}
	digest := sha256.Sum256(raw)
	raw = append(append(raw, '\n'), hex.EncodeToString(digest[:])...)
	manifest, err := os.OpenFile(filepath.Join(tmp, "layout"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	if _, err = manifest.Write(raw); err == nil {
		err = manifest.Sync()
	}
	closeErr := manifest.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err = syncDirectory(tmp); err != nil {
		return err
	}
	if err = os.Rename(tmp, root); err != nil {
		// Another clerk may have just published a complete independently built
		// directory. Its seals are checked by the ordinary read path.
		if _, other := os.Stat(filepath.Join(root, "layout")); other == nil {
			return nil
		}
		return err
	}
	return syncDirectory(filepath.Dir(root))
}
