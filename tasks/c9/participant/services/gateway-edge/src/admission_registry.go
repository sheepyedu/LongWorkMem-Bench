package main

import (
	"encoding/json"
	"errors"
	"sync"
)

var incompatibleTerms = errors.New("an active admission has different commercial terms")

type admissionRegistry struct {
	mu        sync.Mutex
	book      map[string]admissionRecord
	log       *admissionLog
	lastSweep int64
}

func (r *admissionRegistry) prepare(proposed []envelope, now int64) ([]envelope, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.expire(now)
	staged := map[string]admissionRecord{}
	newRows := []admissionRecord{}
	outbound := make([]envelope, 0, len(proposed))
	for _, e := range proposed {
		terms, err := canonicalTerms(e)
		if err != nil {
			return nil, err
		}
		state, have := staged[e.Trace]
		if !have {
			state, have = r.book[e.Trace]
		}
		if have && (reservationWindow{state.FirstSeen, state.Expiry}).contains(now) {
			if state.Hash != terms {
				return nil, incompatibleTerms
			}
		} else {
			state, err = newAdmission(e, now, terms)
			if err != nil {
				return nil, err
			}
			staged[e.Trace] = state
			newRows = append(newRows, state)
		}
		e.ID = state.Carrier
		carrier, _ := json.Marshal(e.ID)
		e.Body["carrier_ticket"] = carrier
		outbound = append(outbound, e)
	}
	if err := r.log.commit(newRows); err != nil {
		return nil, err
	}
	for _, x := range newRows {
		r.book[x.Business] = x
	}
	return outbound, nil
}
