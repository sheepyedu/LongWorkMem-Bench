package main

import (
	"archcourt.local/platform/services/gateway-edge/src/folio"
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
)

type registrationBatch struct {
	Body json.RawMessage `json:"records"`
	SHA  string          `json:"checksum"`
}

type admissionLog struct {
	file   *os.File
	failed error
	end    int64
	writer folio.Writer
}

func openLog(path string, accept func(admissionRecord) error) (*admissionLog, error) {
	f, e := folio.Open(path)
	if e != nil {
		return nil, e
	}
	read := bufio.NewReader(f)
	var offset int64
	for {
		line, err := read.ReadBytes('\n')
		if err == io.EOF {
			if len(line) > 0 {
				if err = f.Truncate(offset); err != nil {
					f.Close()
					return nil, err
				}
				if err = f.Sync(); err != nil {
					f.Close()
					return nil, err
				}
			}
			break
		}
		if err != nil {
			f.Close()
			return nil, err
		}
		if err = decodeRecordBatch(line, accept); err != nil {
			f.Close()
			return nil, fmt.Errorf("admission journal at %d: %w", offset, err)
		}
		offset += int64(len(line))
	}
	if _, e = f.Seek(0, io.SeekEnd); e != nil {
		f.Close()
		return nil, e
	}
	return &admissionLog{file: f, end: offset}, nil
}

func (l *admissionLog) commit(rows []admissionRecord) error {
	if l.failed != nil {
		return l.failed
	}
	if len(rows) == 0 {
		return nil
	}
	body, e := json.Marshal(rows)
	if e != nil {
		return e
	}
	hash := sha256.Sum256(body)
	record := registrationBatch{Body: body, SHA: hex.EncodeToString(hash[:])}
	frame, e := json.Marshal(record)
	if e != nil {
		return e
	}
	frame = append(frame, '\n')
	e = l.writer.Append(l.file, l.end, frame)
	if e == nil {
		l.end += int64(len(frame))
	}
	if e != nil {
		l.failed = e
	}
	return e
}
