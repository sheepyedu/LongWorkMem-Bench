package main

import (
	"archcourt.local/platform/services/gateway-edge/src/filings"
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
)

func (g gatewayCarrier) Send(body json.RawMessage) error {
	resp, err := g.client.Post(g.broker+"/v1/enqueue", "application/json", bytes.NewReader(body))
	if err != nil {
		return &dispatchError{503, "admission temporarily unavailable"}
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		detail, _ := io.ReadAll(io.LimitReader(resp.Body, 8192))
		return &dispatchError{resp.StatusCode, string(detail)}
	}
	_, err = io.Copy(io.Discard, resp.Body)
	return err
}

func failAdmission(w http.ResponseWriter, err error) {
	status := 503
	var carrier *dispatchError
	switch {
	case errors.As(err, &carrier):
		status = carrier.status
	case errors.Is(err, incompatibleTerms), errors.Is(err, filings.ErrConflict):
		status = 409
	case errors.Is(err, filings.ErrInput):
		status = 422
	}
	http.Error(w, err.Error(), status)
}
