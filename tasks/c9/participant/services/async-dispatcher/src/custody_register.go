package main

import (
	"errors"
	"sort"
)

type custodyRequest struct {
	Edition string   `json:"edition"`
	Opening deskCut  `json:"opening"`
	Closing deskCut  `json:"closing"`
	Traces  []string `json:"traces"`
}

type custodyPosition struct {
	Trace   string `json:"trace"`
	Carrier string `json:"carrier"`
	Lane    string `json:"lane"`
	Entered int64  `json:"admitted_at"`
	Due     int64  `json:"due"`
	Fence   uint64 `json:"fence"`
	Until   int64  `json:"until"`
	Closed  bool   `json:"closed"`
	Handoff string `json:"handoff,omitempty"`
}

type custodyMovement struct {
	Offset    int64           `json:"frame"`
	Item      int             `json:"item"`
	Operation string          `json:"operation"`
	State     custodyPosition `json:"state"`
	Incident  string          `json:"incident,omitempty"`
	Successor string          `json:"successor,omitempty"`
}

type custodyAnswer struct {
	Edition   string            `json:"edition"`
	Opening   deskCut           `json:"opening"`
	Closing   deskCut           `json:"closing"`
	Before    []custodyPosition `json:"before"`
	After     []custodyPosition `json:"after"`
	Movements []custodyMovement `json:"movements"`
}

type custodyInspection struct {
	wanted     map[string]bool
	byCarrier  map[string]custodyPosition
	recording  bool
	operations []custodyMovement
}

func newCustodyInspection(traces []string) (*custodyInspection, error) {
	if len(traces) == 0 || len(traces) > 256 {
		return nil, errors.New("a custody inquiry requires between one and 256 commercial receipts")
	}
	wanted := make(map[string]bool, len(traces))
	for _, trace := range traces {
		if trace == "" || wanted[trace] {
			return nil, errors.New("empty or duplicate commercial receipt")
		}
		wanted[trace] = true
	}
	return &custodyInspection{wanted: wanted, byCarrier: make(map[string]custodyPosition), operations: []custodyMovement{}}, nil
}

func (c *custodyInspection) snapshot() []custodyPosition {
	values := make([]custodyPosition, 0, len(c.byCarrier))
	for _, state := range c.byCarrier {
		values = append(values, state)
	}
	sort.Slice(values, func(i, j int) bool {
		if values[i].Trace != values[j].Trace {
			return values[i].Trace < values[j].Trace
		}
		return values[i].Carrier < values[j].Carrier
	})
	return values
}
