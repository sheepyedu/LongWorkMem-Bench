package main

import (
	"archcourt.local/platform/services/gateway-edge/src/registertree"
	"encoding/json"
	"errors"
	"net/http"
)

type admissionInclusion struct {
	Index  int                      `json:"index"`
	Record admissionRecord          `json:"record"`
	Path   []registertree.Neighbour `json:"path"`
}

func (w registerWindow) inclusion(r registerRequest) (map[string]any, error) {
	if r.Edition != w.receipt.Edition || r.Cut == nil {
		return nil, errors.New("proof requires the issued register extent and edition")
	}
	if r.Business == "" {
		return nil, errors.New("missing business identity")
	}
	matches := []admissionInclusion{}
	// A merchant can present several carrier identities over the life of one commercial receipt.
	for i, record := range w.records {
		if record.Business != r.Business {
			continue
		}
		proof, err := w.tree.Path(i)
		if err != nil {
			return nil, err
		}
		matches = append(matches, admissionInclusion{i, record, proof})
	}
	return map[string]any{"register": w.receipt, "matches": matches}, nil
}

func (r *admissionRegistry) mountRegister(mux *http.ServeMux) {
	mux.HandleFunc("POST /v1/register-continuation", r.serveContinuity)
	for _, route := range []string{"admission-register", "admission-proof"} {
		route := route
		mux.HandleFunc("POST /v1/"+route, func(w http.ResponseWriter, req *http.Request) {
			var q registerRequest
			if err := json.NewDecoder(http.MaxBytesReader(w, req.Body, 64<<10)).Decode(&q); err != nil {
				http.Error(w, "invalid admission register request", 422)
				return
			}
			window, err := r.window(q.registerScope)
			if err != nil {
				http.Error(w, err.Error(), 422)
				return
			}
			var result any = window.receipt
			if route == "admission-proof" {
				result, err = window.inclusion(q)
				if err != nil {
					http.Error(w, err.Error(), 409)
					return
				}
			}
			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(result)
		})
	}
}
