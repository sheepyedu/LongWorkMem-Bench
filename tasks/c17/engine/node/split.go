package node

import (
	"encoding/json"
	"errors"
	"slices"

	"faultforge/simenv"
	"faultforge/store"
	"faultforge/wal"
	pb "go.etcd.io/raft/v3/raftpb"
)

type splitState struct {
	Boundary store.Boundary  `json:"boundary"`
	Region   simenv.Region   `json:"region"`
	Catalog  []simenv.Region `json:"catalog,omitempty"`
}

type regionSeed struct {
	Split    splitState  `json:"split"`
	Snapshot pb.Snapshot `json:"snapshot"`
}

func within(boundary *store.Boundary, key string) bool {
	return key >= boundary.Start && (boundary.Stop == "" || key < boundary.Stop)
}

func blocks(boundary *store.Boundary, ops []simenv.Operation) bool {
	for _, op := range ops {
		if within(boundary, op.Key) {
			return true
		}
	}
	return false
}

func (n *Node) rangeBlocked(g *group, req simenv.Request) bool {
	if req.Kind != "write" && req.Kind != "read" {
		return false
	}
	for _, op := range req.Ops {
		if n.route(op.Key) != g.spec.ID {
			return true
		}
	}
	return g.store.Fence != nil && blocks(g.store.Fence, req.Ops)
}

func (n *Node) beginSplit(g *group, req simenv.Request) {
	if g.spec.ID != 1 || req.SplitAt == "" || req.SplitInto == 0 {
		n.complete(g, req.Call, store.Outcome{Status: "invalid"}, "")
		return
	}
	if moving := g.store.Split; moving != nil && moving.Into == req.SplitInto && moving.Start == req.SplitAt {
		if moving.Ready {
			n.complete(g, req.Call, store.Outcome{Status: "ok", Index: g.applied}, "")
		}
		return
	}
	if g.store.Split != nil && !g.store.Split.Ready || n.groups[req.SplitInto] != nil {
		n.complete(g, req.Call, store.Outcome{Status: "conflict"}, "")
		return
	}
	regions := n.regions
	if len(g.store.Ranges) != 0 {
		regions = g.store.Ranges
	}
	var upper string
	from := n.route(req.SplitAt)
	donor := n.groups[from]
	if donor == nil || donor.spec.Start == req.SplitAt || len(donor.mem.membership.VotersOutgoing) != 0 {
		n.complete(g, req.Call, store.Outcome{Status: "conflict"}, "")
		return
	}
	for i, region := range regions {
		if region.ID == from && i+1 < len(regions) {
			upper = regions[i+1].Start
		}
	}
	voters := append([]uint64(nil), donor.mem.membership.Voters...)
	region := simenv.Region{ID: req.SplitInto, Start: req.SplitAt, Voters: voters}
	catalog := append(append([]simenv.Region(nil), regions...), region)
	sortedRegions(catalog)
	move := splitState{
		Boundary: store.Boundary{From: from, Into: req.SplitInto, Start: req.SplitAt, Stop: upper},
		Region:   region, Catalog: catalog,
	}
	n.propose(g, command{Kind: "split-begin", Request: req, Split: &move, Origin: n.id})
}

func (g *group) applySplit(index uint64, cmd command) store.Outcome {
	if cmd.Split == nil {
		return store.Outcome{Status: "invalid"}
	}
	switch cmd.Kind {
	case "split-begin":
		if g.store.Split == nil || g.store.Split.Ready {
			boundary := cmd.Split.Boundary
			g.store.Split = &boundary
		}
	case "split-seal":
		boundary := cmd.Split.Boundary
		for key := range g.store.Locks {
			if within(&boundary, store.PartitionKey(key)) {
				return store.Outcome{Status: "busy"}
			}
		}
		if len(g.mem.membership.VotersOutgoing) != 0 {
			return store.Outcome{Status: "busy"}
		}
		boundary.Cut = index
		boundary.Voters = append([]uint64(nil), g.mem.membership.Voters...)
		frozen, err := captureInterval(g.store, boundary)
		if err != nil {
			return store.Outcome{Status: "unavailable"}
		}
		g.store.Fence, g.store.Handoff = &boundary, frozen
	case "split-finish":
		boundary := cmd.Split.Boundary
		if g.store.Split != nil && g.store.Split.Into == boundary.Into {
			boundary.Ready = true
			g.store.Split = &boundary
			g.store.Ranges = cmd.Split.Catalog
			g.store.Epoch++
		}
	default:
		return store.Outcome{Status: "invalid"}
	}
	return store.Outcome{Status: "ok", Index: index}
}

func (n *Node) splitApplied(g *group, cmd command) {
	if cmd.Kind != "split-finish" || cmd.Split == nil {
		return
	}
	for _, call := range store.SortedKeys(g.requests) {
		req := g.requests[call]
		if req.Kind == "split" && req.SplitInto == cmd.Split.Boundary.Into && req.SplitAt == cmd.Split.Boundary.Start {
			n.complete(g, call, store.Outcome{Status: "ok", Index: g.applied}, "")
		}
	}
}

func (n *Node) splitDescriptor(boundary *store.Boundary, root *group) (splitState, bool) {
	donor := n.groups[boundary.From]
	if donor == nil || len(donor.mem.membership.Voters) == 0 {
		return splitState{}, false
	}
	region := simenv.Region{ID: boundary.Into, Start: boundary.Start, Voters: donor.mem.membership.Voters}
	regions := n.regions
	if root != nil && len(root.store.Ranges) != 0 {
		regions = root.store.Ranges
	}
	catalog := append(append([]simenv.Region(nil), regions...), region)
	sortedRegions(catalog)
	return splitState{Boundary: *boundary, Region: region, Catalog: catalog}, true
}

func (n *Node) driveSplit(g *group) {
	if n.ticks%4 != 0 {
		return
	}
	if move := g.store.Split; g.spec.ID == 1 && move != nil && !move.Ready {
		// Freeze routing for the moving interval at the coordinator, then let the
		// earlier participants finish before sealing the donor's key interval.
		for _, tx := range g.store.Txns {
			if !tx.Finalized && blocks(move, tx.Ops) {
				return
			}
		}
		if descriptor, ok := n.splitDescriptor(move, g); ok {
			body, _ := json.Marshal(descriptor)
			n.sendGroup(move.From, "split-prepare", body)
		}
	}
	if fence := g.store.Fence; fence != nil && n.route(fence.Start) == fence.From && g.pending == nil {
		if descriptor, ok := n.splitDescriptor(fence, n.groups[1]); ok {
			seed, err := n.exportInterval(g, descriptor)
			if err == nil {
				body, _ := json.Marshal(seed)
				for _, peer := range n.peers {
					n.send(peer, descriptor.Region.ID, "bootstrap-region", body)
				}
			}
		}
	}
	if birth := g.store.Birth; birth != nil && n.route(birth.Start) == birth.From &&
		g.raft.BasicStatus().Commit > g.birthIndex {
		if descriptor, ok := n.splitDescriptor(birth, n.groups[1]); ok {
			descriptor.Region.Voters = g.mem.membership.Voters
			body, _ := json.Marshal(descriptor)
			n.sendGroup(1, "split-ack", body)
		}
	}
}

func (n *Node) splitMessage(g *group, message simenv.Envelope) error {
	if !g.isLeader() {
		return nil
	}
	var descriptor splitState
	if err := json.Unmarshal(message.Body, &descriptor); err != nil {
		return nil
	}
	transfer := descriptor.Boundary
	switch message.Kind {
	case "split-prepare":
		if transfer.From == g.spec.ID && (g.store.Fence == nil || g.store.Fence.Into != transfer.Into) {
			n.proposeOnce(g, "seal:"+transfer.Start, command{Kind: "split-seal", Split: &descriptor})
		}
	case "split-ack":
		if active := g.store.Split; g.spec.ID == 1 && active != nil && !active.Ready &&
			active.Into == transfer.Into && slices.Contains(descriptor.Region.Voters, message.From) {
			n.proposeOnce(g, "route:"+transfer.Start, command{Kind: "split-finish", Split: &descriptor})
		}
	}
	return nil
}

func captureInterval(donor store.Snapshot, cut store.Boundary) ([]byte, error) {
	state := store.New()
	state.Start, state.Birth = cut.Start, &cut
	state.Oldest = donor.Oldest
	for key, rows := range donor.Rows {
		if within(&cut, store.PartitionKey(key)) {
			state.Rows[key] = rows
		}
	}
	for key, outcome := range donor.Done {
		state.Done[key] = outcome
	}
	return json.Marshal(state)
}

func (n *Node) exportInterval(g *group, descriptor splitState) (regionSeed, error) {
	cut := g.store.Fence
	if cut == nil || len(g.store.Handoff) == 0 || cut.Cut == 0 {
		return regionSeed{}, errors.New("no frozen source interval")
	}
	descriptor.Region.Voters = cut.Voters
	descriptor.Boundary = *cut
	// The original cut is immutable while the donor serves other keys.
	return regionSeed{Split: descriptor, Snapshot: pb.Snapshot{
		Data: g.store.Handoff, Metadata: pb.SnapshotMetadata{Index: cut.Cut, Term: 1,
			ConfState: pb.ConfState{Voters: cut.Voters}},
	}}, nil
}

func (n *Node) installRegion(message simenv.Envelope) error {
	var seed regionSeed
	if err := json.Unmarshal(message.Body, &seed); err != nil || seed.Snapshot.Metadata.Index == 0 ||
		seed.Split.Region.ID != message.Group ||
		!slices.Contains(seed.Snapshot.Metadata.ConfState.Voters, message.From) {
		return nil
	}
	spec := seed.Split.Region
	record := wal.Record{Snapshot: seed.Snapshot,
		HardState: pb.HardState{Term: seed.Snapshot.Metadata.Term, Commit: seed.Snapshot.Metadata.Index}}
	log := wal.Journal{}
	if err := log.Apply(record); err != nil {
		return err
	}
	g, err := loadGroup(n.id, spec, log)
	if err != nil {
		return err
	}
	if g.store.Birth == nil {
		return errors.New("imported region has no source boundary")
	}
	g.corrupt, g.installing = true, true
	n.groups[spec.ID] = g
	return g.persist(n, pendingWrite{record: record, repair: true, replace: true, directory: true, sync: true})
}
