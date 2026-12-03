package main

import (
	"archcourt.local/platform/services/gateway-edge/src/wire"
	"crypto/sha256"
	"encoding/hex"
	"errors"
)

type carrierFace struct {
	Position  int    `json:"position"`
	Trace     string `json:"trace"`
	Partition string `json:"partition"`
	Body      string `json:"body_seal"`
	Due       int64  `json:"available"`
	Expiry    int64  `json:"fence_until"`
	Fence     uint64 `json:"fence"`
	Done      bool   `json:"closed"`
	Handoff   string `json:"handoff,omitempty"`
}

func faceAt(s *spool, id string, ordinal int) (*carrierFace, error) {
	item := s.entries[id]
	if item == nil {
		return nil, nil
	}
	if ordinal < 1 || ordinal > len(s.order) || s.order[ordinal-1] != id {
		return nil, errors.New("historical carrier ordinal disagrees with its key")
	}
	d, err := s.delivery(item)
	if err != nil {
		return nil, err
	}
	body, err := wire.Normalize(d.Body)
	if err != nil {
		return nil, err
	}
	sum := sha256.Sum256(body)
	return &carrierFace{Position: ordinal, Trace: d.Trace, Partition: d.Partition, Body: hex.EncodeToString(sum[:]),
		Due: d.Available, Expiry: item.Until, Fence: item.Token, Done: item.Done, Handoff: item.Handoff}, nil
}

type bridgeEdge struct {
	Key     string       `json:"carrier"`
	Reasons []string     `json:"changes"`
	Before  *carrierFace `json:"before"`
	After   *carrierFace `json:"after"`
}
