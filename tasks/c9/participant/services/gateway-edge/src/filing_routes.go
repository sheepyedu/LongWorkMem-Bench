package main

import (
	"archcourt.local/platform/services/gateway-edge/src/filings"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
)

// Admission and the office filing desk use the same carrier front door.
type gatewayCarrier struct {
	registry *admissionRegistry
	client   *http.Client
	broker   string
}

type dispatchError struct {
	status int
	detail string
}

func (e *dispatchError) Error() string { return e.detail }

func (g gatewayCarrier) Validate(rows []json.RawMessage, now int64) error {
	for _, body := range rows {
		if _, err := encode(body, now); err != nil {
			return fmt.Errorf("%w: %v", filings.ErrInput, err)
		}
	}
	return nil
}

func (g gatewayCarrier) Prepare(rows []json.RawMessage, now int64) (json.RawMessage, []string, error) {
	batch := make([]envelope, 0, len(rows))
	keys := make([]string, 0, len(rows))
	for _, raw := range rows {
		item, err := encode(raw, now)
		if err != nil {
			return nil, nil, fmt.Errorf("%w: %v", filings.ErrInput, err)
		}
		batch = append(batch, item)
		keys = append(keys, item.Trace)
	}
	ready, err := g.registry.prepare(batch, now)
	if err != nil {
		return nil, nil, err
	}
	body, err := json.Marshal(ready)
	return body, keys, err
}

func serveFiling[T any](f func(T) (filings.Progress, error)) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var req T
		decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 8<<20))
		if err := decoder.Decode(&req); err != nil {
			http.Error(w, "invalid closing-file operation", 422)
			return
		}
		var extra json.RawMessage
		if err := decoder.Decode(&extra); err != io.EOF {
			http.Error(w, "unexpected second filing in request", 422)
			return
		}
		record, err := f(req)
		if err != nil {
			failAdmission(w, err)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(record)
	}
}
