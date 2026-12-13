package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"sort"
)

// A commercial obligation and a carrier copy are different populations. A
// successor may be waiting overnight although a predecessor has been filed.
type ageingRequest struct {
	custodyRequest
	At     int64   `json:"at"`
	Limits []int64 `json:"age_limits_seconds"`
}

type dispatchExposure struct {
	Trace       string `json:"trace"`
	Lane        string `json:"lane"`
	Copies      int    `json:"physical_copies"`
	Retired     int    `json:"retired_copies"`
	Available   int    `json:"available_copies"`
	Held        int    `json:"leased_copies"`
	Later       int    `json:"deferred_copies"`
	Earliest    int64  `json:"first_admission"`
	Age         *int64 `json:"age_seconds"`
	Band        *int   `json:"age_band"`
	Disposition string `json:"disposition"`
}

type ageingPopulation struct {
	Entries      []dispatchExposure `json:"entries"`
	Bands        []int              `json:"business_age_bands"`
	Dispositions map[string]int     `json:"commercial_dispositions"`
	Physical     map[string]int     `json:"physical_dispositions"`
}

func (r ageingRequest) validate() error {
	if r.At < 0 || len(r.Limits) == 0 || len(r.Limits) > 64 {
		return errors.New("supply a business clock and one to 64 ageing boundaries")
	}
	prior := int64(0)
	for _, limit := range r.Limits {
		if limit <= prior {
			return errors.New("ageing boundaries must increase from zero")
		}
		prior = limit
	}
	return nil
}

func exposureAt(traces []string, states []custodyPosition, at int64, limits []int64) (ageingPopulation, error) {
	byTrace := make(map[string]*dispatchExposure, len(traces))
	for _, key := range traces {
		if key == "" || byTrace[key] != nil {
			return ageingPopulation{}, errors.New("repeated or empty customer receipt")
		}
		byTrace[key] = &dispatchExposure{Trace: key}
	}
	seen := make(map[string]bool)
	p := ageingPopulation{Entries: []dispatchExposure{}, Bands: make([]int, len(limits)+1),
		Dispositions: map[string]int{}, Physical: map[string]int{}}
	for _, state := range states {
		owner := byTrace[state.Trace]
		if owner == nil || seen[state.Carrier] || state.Carrier == "" {
			return p, errors.New("unbound or repeated physical consignment")
		}
		seen[state.Carrier] = true
		if owner.Copies == 0 {
			owner.Earliest = state.Entered
			owner.Lane = state.Lane
		} else {
			if owner.Lane != state.Lane {
				return p, errors.New("re-presentation changed the commercial lane")
			}
			if state.Entered < owner.Earliest {
				owner.Earliest = state.Entered
			}
		}
		owner.Copies++
		switch {
		case state.Closed:
			owner.Retired++
			p.Physical["retired"]++
		case state.Due > at:
			owner.Later++
			p.Physical["scheduled"]++
		case state.Until > at:
			owner.Held++
			p.Physical["in custody"]++
		default:
			owner.Available++
			p.Physical["available"]++
		}
	}
	keys := append([]string(nil), traces...)
	sort.Strings(keys)
	for _, key := range keys {
		owner := byTrace[key]
		switch {
		case owner.Copies == 0:
			owner.Disposition = "unseen"
		case owner.Copies == owner.Retired:
			owner.Disposition = "retired"
		case owner.Available > 0:
			owner.Disposition = "available"
		case owner.Held > 0:
			owner.Disposition = "in custody"
		default:
			owner.Disposition = "scheduled"
		}
		if owner.Copies > owner.Retired {
			// A future-dated clearing file has not yet started accruing delay.
			seconds := int64(0)
			if at > owner.Earliest {
				seconds = at - owner.Earliest
			}
			band := sort.Search(len(limits), func(i int) bool { return seconds < limits[i] })
			owner.Age = &seconds
			owner.Band = &band
			p.Bands[band]++
		}
		p.Dispositions[owner.Disposition]++
		p.Entries = append(p.Entries, *owner)
	}
	return p, nil
}

type custodyTransition struct {
	From  string `json:"from"`
	To    string `json:"to"`
	Count int    `json:"obligations"`
}
type signedAgeing struct {
	Edition   string              `json:"edition"`
	Opening   deskCut             `json:"opening"`
	Closing   deskCut             `json:"closing"`
	At        int64               `json:"at"`
	Limits    []int64             `json:"age_limits_seconds"`
	Before    ageingPopulation    `json:"before"`
	After     ageingPopulation    `json:"after"`
	Transfers []custodyTransition `json:"transfers"`
	Seal      string              `json:"seal,omitempty"`
}

func inspectAgeing(path string, r ageingRequest) (signedAgeing, error) {
	var result signedAgeing
	if err := r.validate(); err != nil {
		return result, err
	}
	cut, err := inspectCustody(path, r.custodyRequest)
	if err != nil {
		return result, err
	}
	before, err := exposureAt(r.Traces, cut.Before, r.At, r.Limits)
	if err != nil {
		return result, err
	}
	after, err := exposureAt(r.Traces, cut.After, r.At, r.Limits)
	if err != nil {
		return result, err
	}
	moves := map[[2]string]int{}
	for i, left := range before.Entries {
		right := after.Entries[i]
		if right.Trace != left.Trace || right.Copies < left.Copies || right.Retired < left.Retired {
			return result, errors.New("closed carrier book reversed a recorded disposition")
		}
		moves[[2]string{left.Disposition, right.Disposition}]++
	}
	transfers := make([]custodyTransition, 0, len(moves))
	for pair, n := range moves {
		transfers = append(transfers, custodyTransition{pair[0], pair[1], n})
	}
	sort.Slice(transfers, func(i, j int) bool {
		if transfers[i].From != transfers[j].From {
			return transfers[i].From < transfers[j].From
		}
		return transfers[i].To < transfers[j].To
	})
	result = signedAgeing{cut.Edition, cut.Opening, cut.Closing, r.At, r.Limits, before, after, transfers, ""}
	raw, err := json.Marshal(result)
	if err != nil {
		return signedAgeing{}, err
	}
	digest := sha256.Sum256(raw)
	result.Seal = hex.EncodeToString(digest[:])
	return result, nil
}
