package main

import (
	"encoding/json"
	"fmt"
	"io"
	"sort"
)

type checkpointStats struct {
	Deliveries   int `json:"deliveries"`
	Acknowledged int `json:"acknowledged"`
	OpenLeases   int `json:"open_leases"`
	Dispositions int `json:"dispositions"`
	Records      int `json:"records"`
}

// Emit a restart image in the ordinary carrier journal dialect. The original
// insertion order supplies the offset cursor and the tie break between due times.
func (s *spool) writeRestart(dst io.Writer, locations, filings map[string]payloadExtent) (checkpointStats, error) {
	var stats checkpointStats
	counter := &countedOutput{dst: dst}
	out := json.NewEncoder(counter)
	write := func(c change) error {
		if err := out.Encode(c); err != nil {
			return err
		}
		stats.Records++
		return nil
	}
	for _, id := range s.order {
		record := s.entries[id]
		if record == nil || record.Item.MessageID != id {
			return stats, fmt.Errorf("carrier offset without matching delivery %q", id)
		}
		view, err := s.delivery(record)
		if err != nil {
			return stats, err
		}
		begin := counter.count
		if err := write(change{Kind: "put", Item: &view}); err != nil {
			return stats, err
		}
		locations[id] = payloadExtent{start: begin, length: int(counter.count - begin)}
		stats.Deliveries++
		if record.Token != 0 {
			if err := write(change{Kind: "lease", ID: id, Until: record.Until, Token: record.Token}); err != nil {
				return stats, err
			}
			if !record.Done && record.Until != 0 {
				stats.OpenLeases++
			}
		}
		if record.Done {
			ack := change{Kind: "ack", ID: id}
			if record.Handoff != "" {
				ack.Kind = "handoff"
				ack.Receipt = record.Handoff
			}
			if err := write(ack); err != nil {
				return stats, err
			}
			stats.Acknowledged++
		}
	}
	incidents := make([]string, 0, len(s.failedNotices))
	for id := range s.failedNotices {
		incidents = append(incidents, id)
	}
	sort.Strings(incidents)
	for _, id := range incidents {
		report := s.failedNotices[id]
		if err := write(change{Kind: "failed-attempt", ID: report.Request.Source, Failure: &report}); err != nil {
			return stats, err
		}
		stats.Dispositions++
	}
	names := make([]string, 0, len(s.shiftFiles))
	for name := range s.shiftFiles {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		old, err := s.originalFiling(name, s.shiftFiles[name])
		if err != nil {
			return stats, err
		}
		begin := counter.count
		if err = write(change{Kind: "filed-shift", ID: name, Filing: &old}); err != nil {
			return stats, err
		}
		filings[name] = payloadExtent{start: begin, length: int(counter.count - begin)}
	}
	return stats, nil
}
