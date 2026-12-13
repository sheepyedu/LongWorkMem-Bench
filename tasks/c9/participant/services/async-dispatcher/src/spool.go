package main

import (
	"archcourt.local/platform/services/gateway-edge/src/folio"
	"encoding/json"
	"errors"
	"os"
	"sync"
)

type Delivery struct {
	MessageID string          `json:"delivery_id"`
	Partition string          `json:"routing_class"`
	Trace     string          `json:"trace_ref"`
	Available int64           `json:"available_epoch"`
	Body      json.RawMessage `json:"payload"`
}

type change struct {
	Filing  *shiftFiling   `json:"filing,omitempty"`
	Kind    string         `json:"kind"`
	Failure *failureNotice `json:"failed_attempt,omitempty"`
	Item    *Delivery      `json:"item,omitempty"`
	ID      string         `json:"id,omitempty"`
	Until   int64          `json:"until,omitempty"`
	Token   uint64         `json:"token,omitempty"`
	Receipt string         `json:"handoff_receipt,omitempty"`
}

type entry struct {
	Item      Delivery
	Until     int64
	Token     uint64
	Done      bool
	Handoff   string
	source    payloadExtent
	scheduled *laneTicket
}

type spool struct {
	mu            sync.Mutex
	path          string
	log           *os.File
	writer        folio.Writer
	entries       map[string]*entry
	order         []string
	head          int
	end           int64
	bodyBudget    int
	resident      int
	failedNotices map[string]failureNotice
	shiftFiles    map[string]payloadExtent
	index         *laneBook
	failed        error
}

func (s *spool) apply(c change, source payloadExtent) error {
	if c.Kind == "filed-shift" {
		if c.ID == "" || c.Filing == nil || !validJournal(c.Filing.Request) {
			return errors.New("invalid recorded shift")
		}
		if _, exists := s.shiftFiles[c.ID]; exists {
			return errors.New("duplicate recorded shift")
		}
		s.shiftFiles[c.ID] = source
		return nil
	}
	if c.Kind == "put" {
		if c.Item == nil || c.Item.MessageID == "" {
			return errors.New("missing delivery identity")
		}
		id := c.Item.MessageID
		if _, exists := s.entries[id]; exists {
			return errors.New("duplicate journal insert")
		}
		s.entries[id] = &entry{Item: *c.Item, source: source}
		s.index.add(id, s.entries[id])
		s.retain(s.entries[id])
		s.order = append(s.order, id)
		return nil
	}
	item := s.entries[c.ID]
	if item == nil {
		return errors.New("unknown delivery")
	}
	if c.Kind == "failed-attempt" {
		if c.Failure == nil || c.Failure.Request.Source != c.ID {
			return errors.New("invalid negative acknowledgement")
		}
		s.failedNotices[c.Failure.Request.Incident] = *c.Failure
		return nil
	}
	if item.scheduled != nil {
		item.scheduled.counterEnd = 0
		item.scheduled.counterfoil = ""
	}
	switch c.Kind {
	case "lease":
		item.Token = c.Token
		item.Until = c.Until
	case "retry":
		item.Item.Available = c.Until
		item.Until = 0
	case "ack":
		item.Done = true
	case "handoff":
		item.Done = true
		item.Handoff = c.Receipt
	default:
		return errors.New("unknown journal record")
	}
	if item.Done {
		s.discard(item)
	}
	s.index.updated(c.ID, item)
	for s.head < len(s.order) && s.entries[s.order[s.head]].Done {
		s.head++
	}
	return nil
}

func (s *spool) persist(changes []change) error {
	if s.failed != nil {
		return s.failed
	}
	if len(changes) != 1 {
		return s.atomicGroup(changes)
	}
	data, err := json.Marshal(changes[0])
	if err != nil {
		return err
	}
	data = append(data, '\n')
	return s.writeFrame(data, []payloadExtent{checkedExtent(s.end, data)}, changes)
}
