package main

import (
	"archcourt.local/platform/services/gateway-edge/src/filings"
	"net/http"
)

func (g gatewayCarrier) mount(mux *http.ServeMux, store *filings.Store) {
	mux.HandleFunc("POST /v1/file-declare", serveFiling(store.Declare))
	mux.HandleFunc("POST /v1/file-part", serveFiling(store.Receive))
	mux.HandleFunc("POST /v1/file-status", serveFiling(store.Inspect))
	mux.HandleFunc("POST /v1/file-release", serveFiling(func(q filings.Endorsement) (filings.Progress, error) {
		return store.Publish(q, g)
	}))
}
