package main

import (
	"archcourt.local/platform/services/gateway-edge/src/registertree"
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"net/http"
)

type continuityRequest struct {
	Earlier  registerReceipt `json:"earlier"`
	UntilCut *int64          `json:"through_cut,omitempty"`
}

type continuityResult struct {
	Earlier         registerReceipt        `json:"earlier"`
	Later           registerReceipt        `json:"later"`
	EarlierSegments []registertree.Segment `json:"earlier_segments"`
	Additions       []registertree.Segment `json:"additions"`
}

func (r *admissionRegistry) continuation(q continuityRequest) (continuityResult, error) {
	var result continuityResult
	earlier := q.Earlier
	if earlier.Cut < 0 || earlier.Count < 0 {
		return result, errors.New("invalid earlier commercial register")
	}
	scope := registerScope{From: earlier.From, Until: earlier.Until, Cut: q.UntilCut}
	f, limit, err := r.prefix(scope)
	if err != nil {
		return result, err
	}
	defer f.Close()
	if limit < earlier.Cut {
		return result, errors.New("new register predates the earlier file cut")
	}
	prior, _ := registertree.Begin(0)
	var added *registertree.Frontier
	if earlier.Cut == 0 {
		added, _ = registertree.Begin(0)
	}
	scanner := bufio.NewReader(io.NewSectionReader(f, 0, limit))
	var at int64
	for at < limit {
		frame, err := scanner.ReadBytes('\n')
		if err != nil {
			return result, err
		}
		next := at + int64(len(frame))
		if at < earlier.Cut && earlier.Cut < next {
			return result, errors.New("earlier cut bisects a filing batch")
		}
		target := prior
		if added != nil {
			target = added
		}
		err = decodeRecordBatch(frame, func(a admissionRecord) error {
			if a.FirstSeen < scope.From || a.FirstSeen >= scope.Until {
				return nil
			}
			raw, err := json.Marshal(a)
			if err != nil {
				return err
			}
			return target.Add(registertree.Leaf(raw))
		})
		if err != nil {
			return result, err
		}
		at = next
		if at == earlier.Cut {
			added, _ = registertree.Begin(prior.Next())
		}
	}
	old, err := prior.Root()
	if err != nil {
		return result, err
	}
	if old.Text() != earlier.Edition || prior.Next() != earlier.Count || added == nil {
		return result, errors.New("earlier signed population is not present at that cut")
	}
	result.Earlier = earlier
	result.EarlierSegments = prior.Receipt()
	result.Additions = added.Receipt()
	if err = prior.Extend(result.Additions); err != nil {
		return result, err
	}
	root, err := prior.Root()
	if err != nil {
		return result, err
	}
	result.Later = registerReceipt{From: scope.From, Until: scope.Until, Cut: limit, Count: prior.Next(), Edition: root.Text()}
	return result, nil
}

func (r *admissionRegistry) serveContinuity(w http.ResponseWriter, req *http.Request) {
	var q continuityRequest
	if err := json.NewDecoder(http.MaxBytesReader(w, req.Body, 65536)).Decode(&q); err != nil {
		http.Error(w, "invalid prior register receipt", 422)
		return
	}
	result, err := r.continuation(q)
	if err != nil {
		http.Error(w, err.Error(), 409)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(result)
}
