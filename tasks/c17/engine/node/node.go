// Package node implements a single FaultForge replica.
// Each replica receives all I/O through its simenv event stream.
package node

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"hash/crc32"
	"slices"

	"faultforge/simenv"
	"faultforge/store"
	"faultforge/wal"
	"go.etcd.io/raft/v3"
	pb "go.etcd.io/raft/v3/raftpb"
)

type Node struct {
	id       uint64
	protocol uint8
	epoch    uint8
	audit    bool
	peers    []uint64
	caps     map[uint64]uint8
	regions  []simenv.Region
	groups   map[uint64]*group
	now      simenv.Clock
	prev     simenv.Clock
	fence    int64
	ticket   uint64
	ticks    uint64
	out      simenv.Output
}

func New() *Node {
	return &Node{}
}

func (n *Node) Step(event simenv.Event) simenv.Output {
	n.out = simenv.Output{}
	if event.Kind == "boot" && event.Boot != nil {
		if err := n.boot(*event.Boot, event.Clock); err != nil {
			n.out.Error = err.Error()
		}
		n.views()
		return n.out
	}
	if n.id == 0 {
		return simenv.Output{Error: "node must be initialized before processing events"}
	}
	if event.Clock.MonoMS < n.now.MonoMS {
		return simenv.Output{Error: "virtual monotonic clock moved backward"}
	}
	n.now = event.Clock
	if n.audit {
		if event.Kind == "inspect" {
			n.inspect()
		} else if event.Kind == "client" && event.Client != nil {
			n.auditRequest(*event.Client)
		}
		n.views()
		return n.out
	}
	var err error
	switch event.Kind {
	case "tick":
		n.tick()
	case "client":
		if event.Client == nil {
			err = errors.New("missing client request")
		} else {
			n.client(*event.Client)
		}
	case "network":
		if event.Message == nil {
			err = errors.New("missing network envelope")
		} else {
			err = n.deliver(*event.Message)
		}
	case "disk":
		if event.Disk == nil {
			err = errors.New("missing disk completion")
		} else if g := n.groups[event.Disk.Group]; g != nil {
			err = g.diskResult(n, *event.Disk)
		}
	case "inspect":
		n.inspect()
	default:
		err = fmt.Errorf("unknown event kind %q", event.Kind)
	}
	if err == nil {
		err = n.drain()
	}
	if err != nil {
		n.out.Error = err.Error()
	}
	n.views()
	return n.out
}

func (n *Node) boot(boot simenv.Boot, clk simenv.Clock) error {
	if boot.Node == 0 || (boot.Protocol != 1 && boot.Protocol != 2) || len(boot.Regions) == 0 {
		return errors.New("invalid boot parameters")
	}
	*n = Node{
		id: boot.Node, protocol: boot.Protocol, epoch: boot.Epoch, audit: boot.Audit,
		peers: append([]uint64(nil), boot.Peers...), regions: append([]simenv.Region(nil), boot.Regions...),
		caps: make(map[uint64]uint8), groups: make(map[uint64]*group), now: clk, prev: clk,
	}
	slices.Sort(n.peers)
	slices.SortFunc(n.regions, func(a, b simenv.Region) int {
		if a.Start < b.Start {
			return -1
		}
		if a.Start == b.Start {
			return 0
		}
		return 1
	})
	images := make(map[uint64][]byte)
	for _, image := range boot.Images {
		images[image.Group] = image.Bytes
	}
	for _, spec := range n.regions {
		image := images[spec.ID]
		log, readErr := wal.Read(image)
		g, err := loadGroup(n.id, spec, log)
		if err != nil {
			return err
		}
		g.haveFile = len(image) > 0
		g.corrupt = readErr != nil
		n.groups[spec.ID] = g
	}

	for _, id := range store.SortedKeys(images) {
		if n.groups[id] != nil {
			continue
		}
		log, failure := wal.Read(images[id])
		spec := simenv.Region{ID: id, Voters: boot.Peers}
		if log.Snapshot.Metadata.Index != 0 {
			spec.Voters = log.Snapshot.Metadata.ConfState.Voters
			state, parseErr := store.Restore(log.Snapshot.Data)
			if parseErr != nil {
				return parseErr
			}
			spec.Start = state.Start
		}
		g, err := loadGroup(n.id, spec, log)
		if err != nil {
			return err
		}
		g.haveFile, g.corrupt = true, failure != nil
		n.groups[id] = g
	}
	if n.audit {
		return nil
	}
	n.greet()
	return n.drain()
}

func (n *Node) greet() {
	for _, peer := range n.peers {
		if peer != n.id {
			n.send(peer, 0, "hello", []byte{n.protocol})
		}
	}
}

func (n *Node) send(to, groupID uint64, kind string, body []byte) {
	wire := uint8(1)
	if kind != "hello" && n.protocol == 2 && n.caps[to] == 2 {
		wire = 2
		body = append(binary.LittleEndian.AppendUint32(nil, crc32.ChecksumIEEE(body)), body...)
	}
	n.out.Actions = append(n.out.Actions, simenv.Action{Send: &simenv.Envelope{
		From: n.id, To: to, Group: groupID, Wire: wire, Kind: kind, Body: body,
	}})
}

func (n *Node) deliver(message simenv.Envelope) error {
	if message.To != n.id || !slices.Contains(n.peers, message.From) {
		return errors.New("misdirected network envelope")
	}
	if message.Kind == "hello" {
		if message.Wire == 1 && len(message.Body) == 1 && (message.Body[0] == 1 || message.Body[0] == 2) {
			n.caps[message.From] = message.Body[0]
		}
		return nil
	}
	if message.Wire == 2 {
		if n.protocol < 2 {
			return nil
		}
		if len(message.Body) < 4 || crc32.ChecksumIEEE(message.Body[4:]) != binary.LittleEndian.Uint32(message.Body) {
			return nil
		}
		message.Body = message.Body[4:]
	} else if message.Wire != 1 {
		return nil
	}
	g := n.groups[message.Group]
	if g == nil {
		if message.Kind == "bootstrap-region" {
			return n.installRegion(message)
		}
		return nil
	}
	switch message.Kind {
	case "raft":
		if g.corrupt {
			return nil
		}
		var wire pb.Message
		if err := wire.Unmarshal(message.Body); err != nil {
			return nil
		}
		if wire.From != message.From || wire.To != message.To {
			return errors.New("Raft sender differs from the transport sender")
		}
		err := g.raft.Step(wire)
		if errors.Is(err, raft.ErrStepPeerNotFound) {
			return nil
		}
		return err
	case "recover-request", "recover-state":
		return n.recoverMessage(g, message)
	case "txn-prepare", "txn-resolve", "txn-ack":
		n.txnMessage(g, message)
	case "split-prepare", "split-ack":
		return n.splitMessage(g, message)
	}
	return nil
}

func (n *Node) tick() {
	n.ticks++
	wallDelta := n.now.WallMS - n.prev.WallMS
	monoDelta := n.now.MonoMS - n.prev.MonoMS
	if n.now.UncertaintyMS > 150 || wallDelta-monoDelta > 150 || monoDelta-wallDelta > 150 || monoDelta > 350 {
		n.fence = n.now.MonoMS + 2*electionTicks*100
	}
	n.prev = n.now
	if n.ticks%13 == 0 {
		n.greet()
	}
	for _, id := range store.SortedKeys(n.groups) {
		g := n.groups[id]
		if g.pending != nil && !g.pending.waiting {
			g.sendWrite(n)
		}
		if g.corrupt {
			if g.pending == nil && n.ticks%5 == 0 {
				n.requestRecovery(g)
			}
			continue
		}
		g.raft.Tick()
		if g.isLeader() {
			n.driveTransactions(g)
			n.driveSplit(g)
		} else if g.lastLeader == n.id {
			g.leaseUntil = 0
		}
		g.lastLeader = g.raft.BasicStatus().Lead
	}
}

func (n *Node) drain() error {
	for _, id := range store.SortedKeys(n.groups) {
		g := n.groups[id]
		if g.corrupt || g.pending != nil {
			continue
		}
		for g.pending == nil && g.raft.HasReady() {
			if err := g.appendReady(n, g.raft.Ready()); err != nil {
				return fmt.Errorf("group %d: %w", id, err)
			}
		}
		n.finishReads(g)
		if g.pending == nil && g.applied >= g.log.Snapshot.Metadata.Index+checkpointInterval {
			if err := g.checkpoint(n); err != nil {
				return fmt.Errorf("group %d checkpoint: %w", id, err)
			}
		}
	}
	return nil
}

func (n *Node) views() {
	for _, id := range store.SortedKeys(n.groups) {
		g := n.groups[id]
		view := simenv.GroupView{ID: id, Applied: g.applied, Recovering: g.corrupt,
			Fenced: n.now.MonoMS < n.fence, Voters: g.mem.membership.Voters, Joint: g.mem.membership.VotersOutgoing}
		if g.raft != nil {
			status := g.raft.BasicStatus()
			view.Leader, view.Term = status.Lead, status.Term
		}
		n.out.Groups = append(n.out.Groups, view)
	}
}

func (n *Node) inspect() {
	for _, id := range store.SortedKeys(n.groups) {
		g := n.groups[id]
		values := g.store.Values()
		data, _ := json.Marshal(values)
		digest := sha256.Sum256(data)
		n.out.State = append(n.out.State, simenv.Inspection{
			Group: id, Applied: g.applied, StateSHA256: hex.EncodeToString(digest[:]), Values: values,
			Pending: len(g.store.Locks), Recovery: g.recovery, Start: g.spec.Start,
		})
	}
}

func (n *Node) auditRequest(req simenv.Request) {
	if req.Kind != "audit" {
		n.reply(simenv.Reply{Call: req.Call, Status: "read-only"})
		return
	}
	g := n.groups[req.Group]
	if g == nil {
		n.reply(simenv.Reply{Call: req.Call, Status: "invalid"})
		return
	}
	status := "ok"
	if g.corrupt {
		status = "damaged"
	}
	n.reply(simenv.Reply{Call: req.Call, Status: status, Values: g.store.Values(), Index: g.applied})
}

func (n *Node) reply(reply simenv.Reply) {
	n.out.Actions = append(n.out.Actions, simenv.Action{Reply: &reply})
}

func (n *Node) complete(g *group, call uint64, out store.Outcome, readPath string) {
	if _, exists := g.requests[call]; !exists {
		return
	}
	delete(g.requests, call)
	n.reply(simenv.Reply{Call: call, Status: out.Status, Values: out.Values, Index: out.Index, ReadPath: readPath})
}

func (n *Node) route(key string) uint64 {
	regions := n.regions
	if root := n.groups[1]; root != nil && len(root.store.Ranges) != 0 {
		regions = root.store.Ranges
	}
	g := regions[0].ID
	for _, r := range regions[1:] {
		if key < r.Start {
			break
		}
		g = r.ID
	}
	return g
}

func tenantValid(tenant string) bool {
	return tenant == "ClearBank" || tenant == "Telemetry" || tenant == "Escrow" || tenant == "Bridge"
}

func (n *Node) client(req simenv.Request) {
	if req.Call == 0 || req.ID == "" || !tenantValid(req.Tenant) || len(req.Ops) > 64 {
		n.reply(simenv.Reply{Call: req.Call, Status: "invalid"})
		return
	}
	id := req.Group
	if id == 0 {
		id = 1
		if len(req.Ops) > 0 && req.Kind != "txn" {
			id = n.route(req.Ops[0].Key)
		}
	}
	g := n.groups[id]
	if g == nil || g.corrupt {
		n.reply(simenv.Reply{Call: req.Call, Status: "unavailable"})
		return
	}
	if !g.isLeader() {
		n.reply(simenv.Reply{Call: req.Call, Status: "not-leader", Leader: g.raft.BasicStatus().Lead})
		return
	}
	if n.rangeBlocked(g, req) {
		n.reply(simenv.Reply{Call: req.Call, Status: "busy"})
		return
	}
	g.requests[req.Call] = req
	switch req.Kind {
	case "read":
		n.beginRead(g, req)
	case "write":
		n.propose(g, command{Kind: "write", Origin: n.id, Request: req})
	case "txn":
		n.beginTransaction(g, req)
	case "joint", "joint-finalize":
		n.membership(g, req)
	case "split":
		n.beginSplit(g, req)
	default:
		n.complete(g, req.Call, store.Outcome{Status: "invalid"}, "")
	}
}

func (n *Node) beginRead(g *group, req simenv.Request) {
	status := g.raft.BasicStatus()
	if n.leaseAllowed(req.Tenant) && g.leaseTerm == status.Term && n.now.MonoMS < g.leaseUntil &&
		n.now.MonoMS >= n.fence && g.applied == status.Commit {
		out := g.store.Read(req.Tenant, req.Ops, req.At)
		out.Index = g.applied
		n.complete(g, req.Call, out, "lease")
		return
	}
	g.reads[req.Call] = pendingRead{req: req, started: n.now.MonoMS, term: status.Term}
	g.raft.ReadIndex(binary.LittleEndian.AppendUint64(nil, req.Call))
}

func (n *Node) leaseAllowed(tenant string) bool {
	return tenant == "Telemetry" || (tenant == "ClearBank" && n.epoch != 0 && n.epoch < 4)
}

func (n *Node) recordReadState(g *group, state raft.ReadState) {
	if len(state.RequestCtx) != 8 {
		return
	}
	call := binary.LittleEndian.Uint64(state.RequestCtx)
	if request, ok := g.reads[call]; ok {
		request.index = state.Index
		g.reads[call] = request
	}
}

func (n *Node) finishReads(g *group) {
	status := g.raft.BasicStatus()
	for _, call := range store.SortedKeys(g.reads) {
		pending := g.reads[call]
		if status.Term != pending.term || !g.isLeader() || n.now.MonoMS-pending.started > 2000 {
			n.complete(g, call, store.Outcome{Status: "unavailable"}, "")
			delete(g.reads, call)
		} else if pending.index != 0 && pending.index <= g.applied {
			out := g.store.Read(pending.req.Tenant, pending.req.Ops, pending.req.At)
			out.Index = g.applied
			n.complete(g, call, out, "read-index")
			if n.leaseAllowed(pending.req.Tenant) && len(g.mem.membership.VotersOutgoing) == 0 &&
				n.now.MonoMS >= n.fence && n.now.UncertaintyMS <= 150 && n.now.MonoMS-pending.started < 250 {
				g.leaseTerm, g.leaseUntil = status.Term, pending.started+300
			}
			delete(g.reads, call)
		}
	}
}

func (n *Node) membership(g *group, req simenv.Request) {
	var change pb.ConfChangeV2
	change.Context, _ = json.Marshal(req)
	if req.Kind == "joint" {
		if len(req.Add)+len(req.Remove) == 0 || len(g.mem.membership.VotersOutgoing) != 0 {
			n.complete(g, req.Call, store.Outcome{Status: "conflict"}, "")
			return
		}
		change.Transition = pb.ConfChangeTransitionJointExplicit
		for _, id := range req.Add {
			if !slices.Contains(n.peers, id) {
				n.complete(g, req.Call, store.Outcome{Status: "invalid"}, "")
				return
			}
			change.Changes = append(change.Changes, pb.ConfChangeSingle{Type: pb.ConfChangeAddNode, NodeID: id})
		}
		for _, id := range req.Remove {
			change.Changes = append(change.Changes, pb.ConfChangeSingle{Type: pb.ConfChangeRemoveNode, NodeID: id})
		}
	} else if len(g.mem.membership.VotersOutgoing) == 0 {
		n.complete(g, req.Call, store.Outcome{Status: "conflict"}, "")
		return
	}
	if err := g.raft.ProposeConfChange(change); err != nil {
		n.complete(g, req.Call, store.Outcome{Status: "busy"}, "")
	}
}
