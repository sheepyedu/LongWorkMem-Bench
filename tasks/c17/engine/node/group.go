package node

import (
	"encoding/json"
	"errors"
	"fmt"
	"math/rand"

	"faultforge/simenv"
	"faultforge/store"
	"faultforge/wal"
	"go.etcd.io/raft/v3"
	"go.etcd.io/raft/v3/confchange"
	pb "go.etcd.io/raft/v3/raftpb"
	"go.etcd.io/raft/v3/tracker"
)

const electionTicks = 12
const checkpointInterval = 128

type stableStorage struct {
	*raft.MemoryStorage
	membership pb.ConfState
}

func (s *stableStorage) InitialState() (pb.HardState, pb.ConfState, error) {
	hard, _, err := s.MemoryStorage.InitialState()
	return hard, s.membership, err
}

type pendingWrite struct {
	record     wal.Record
	frame      []byte
	ready      *raft.Ready
	checkpoint bool
	repair     bool
	replace    bool
	sync       bool
	directory  bool
	waiting    bool
	ticket     uint64
}

type pendingRead struct {
	req     simenv.Request
	started int64
	index   uint64
	term    uint64
}

type group struct {
	spec        simenv.Region
	log         wal.Journal
	mem         *stableStorage
	raft        *raft.RawNode
	store       store.Snapshot
	applied     uint64
	pending     *pendingWrite
	requests    map[uint64]simenv.Request
	reads       map[uint64]pendingRead
	repairs     map[uint64]recoveryVote
	corrupt     bool
	installing  bool
	birthIndex  uint64
	haveFile    bool
	recovery    int
	leaseUntil  int64
	leaseTerm   uint64
	lastLeader  uint64
	ackProgress map[string]map[uint64]coordinatorAck
	lastSend    map[string]int64
}

func loadGroup(id uint64, spec simenv.Region, log wal.Journal) (*group, error) {
	g := &group{
		spec: spec, log: log, haveFile: log.Frames > 0, store: store.New(),
		mem:      &stableStorage{MemoryStorage: raft.NewMemoryStorage()},
		requests: make(map[uint64]simenv.Request), reads: make(map[uint64]pendingRead),
		repairs: make(map[uint64]recoveryVote), ackProgress: make(map[string]map[uint64]coordinatorAck),
		lastSend: make(map[string]int64),
	}
	if log.Snapshot.Metadata.Index != 0 {
		if err := g.mem.ApplySnapshot(log.Snapshot); err != nil {
			return nil, err
		}
		state, err := store.Restore(log.Snapshot.Data)
		if err != nil {
			return nil, err
		}
		g.store = state
		if state.Birth != nil {
			g.birthIndex = state.Birth.Cut
		}
		g.applied = log.Snapshot.Metadata.Index
		g.mem.membership = log.Snapshot.Metadata.ConfState
	}
	if err := g.mem.Append(log.Entries); err != nil {
		return nil, err
	}
	if err := g.mem.SetHardState(log.HardState); err != nil {
		return nil, err
	}
	for _, entry := range log.Entries {
		if entry.Index > log.HardState.Commit {
			break
		}
		if entry.Index <= g.applied {
			continue
		}
		if err := g.apply(entry, nil); err != nil {
			return nil, err
		}
	}
	prng := rand.New(rand.NewSource(int64(id*100003 + spec.ID*1321)))
	config := &raft.Config{
		ID: id, ElectionTick: electionTicks, HeartbeatTick: 2, Storage: g.mem,
		Applied: g.applied, MaxSizePerMsg: 256 * 1024, MaxInflightMsgs: 64,
		MaxUncommittedEntriesSize: 8 * 1024 * 1024, CheckQuorum: true, PreVote: true,
		DisableProposalForwarding: true, Logger: quietLogger{},
		ElectionJitter: prng.Intn,
	}
	node, err := raft.NewRawNode(config)
	if err != nil {
		return nil, err
	}
	g.raft = node
	if g.applied == 0 && len(log.Entries) == 0 {
		var peers []raft.Peer
		for _, peer := range spec.Voters {
			peers = append(peers, raft.Peer{ID: peer})
		}
		if err := node.Bootstrap(peers); err != nil {
			return nil, err
		}
	}
	return g, nil
}

func restoreMembership(before pb.ConfState, change pb.ConfChangeV2, index uint64) (pb.ConfState, error) {
	progress := tracker.MakeProgressTracker(64, 0)
	changer := confchange.Changer{Tracker: progress, LastIndex: index}
	config, members, err := confchange.Restore(changer, before)
	if err != nil {
		return pb.ConfState{}, err
	}
	changer.Tracker.Config, changer.Tracker.Progress = config, members
	if change.LeaveJoint() {
		config, members, err = changer.LeaveJoint()
	} else if auto, joint := change.EnterJoint(); joint {
		config, members, err = changer.EnterJoint(auto, change.Changes...)
	} else {
		config, members, err = changer.Simple(change.Changes...)
	}
	if err != nil {
		return pb.ConfState{}, err
	}
	progress.Config, progress.Progress = config, members
	return progress.ConfState(), nil
}

func (g *group) apply(entry pb.Entry, n *Node) error {
	g.applied = entry.Index
	if entry.Index%checkpointInterval == 0 {
		g.store.ExpireTelemetry(entry.Index)
	}
	switch entry.Type {
	case pb.EntryConfChange, pb.EntryConfChangeV2:
		var change pb.ConfChangeV2
		if entry.Type == pb.EntryConfChange {
			var old pb.ConfChange
			if err := old.Unmarshal(entry.Data); err != nil {
				return err
			}
			change = old.AsV2()
		} else if err := change.Unmarshal(entry.Data); err != nil {
			return err
		}
		if n == nil {
			state, err := restoreMembership(g.mem.membership, change, entry.Index)
			if err != nil {
				return err
			}
			g.mem.membership = state
		} else {
			g.mem.membership = *g.raft.ApplyConfChange(change)
			g.leaseUntil = 0
			var req simenv.Request
			if len(change.Context) != 0 && json.Unmarshal(change.Context, &req) == nil {
				n.complete(g, req.Call, store.Outcome{Status: "ok", Index: entry.Index}, "")
			}
		}
	case pb.EntryNormal:
		if len(entry.Data) == 0 {
			return nil
		}
		var cmd command
		if err := json.Unmarshal(entry.Data, &cmd); err != nil {
			return err
		}
		out := g.applyCommand(entry.Index, cmd)
		if n != nil {
			n.applied(g, cmd, out)
		}
	default:
		return errors.New("unrecognized Raft entry type")
	}
	return nil
}

func (g *group) isLeader() bool {
	return !g.corrupt && g.raft != nil && g.raft.BasicStatus().RaftState == raft.StateLeader
}

func (g *group) sendWrite(n *Node) {
	p := g.pending
	if p.waiting {
		return
	}
	n.ticket++
	p.ticket, p.waiting = n.ticket, true
	n.out.Actions = append(n.out.Actions, simenv.Action{Write: &simenv.DiskWrite{
		Group: g.spec.ID, Ticket: p.ticket, Frame: p.frame,
		Sync: p.sync, Directory: p.directory, Replace: p.replace,
	}})
}

func (g *group) persist(n *Node, p pendingWrite) error {
	frame, err := wal.Encode(p.record, !g.haveFile || p.replace)
	if err != nil {
		return err
	}
	p.frame = frame
	g.pending = &p
	g.sendWrite(n)
	return nil
}

func (g *group) appendReady(n *Node, rd raft.Ready) error {
	record := wal.Record{HardState: rd.HardState, Entries: rd.Entries, Snapshot: rd.Snapshot}
	if rd.HardState == (pb.HardState{}) && len(rd.Entries) == 0 && raft.IsEmptySnap(rd.Snapshot) {
		return g.finish(n, rd)
	}
	if g.log.TornTail {
		log := g.log
		log.Entries = append([]pb.Entry(nil), log.Entries...)
		if err := log.Apply(record); err != nil {
			return err
		}
		record = wal.Record{HardState: log.HardState, Entries: log.Entries, Snapshot: log.Snapshot}
	}
	return g.persist(n, pendingWrite{
		record: record, ready: &rd, sync: syncReady(n, g, rd),
		directory: !g.haveFile || g.log.TornTail, replace: g.log.TornTail,
	})
}

func syncReady(n *Node, g *group, rd raft.Ready) bool {
	if rd.MustSync {
		return true
	}
	for _, entry := range rd.CommittedEntries {
		var cmd command
		if len(entry.Data) > 0 && json.Unmarshal(entry.Data, &cmd) == nil && cmd.tenant() != "Telemetry" {
			return true
		}
	}
	return false
}

func (g *group) finish(n *Node, rd raft.Ready) error {
	if !raft.IsEmptySnap(rd.Snapshot) {
		if err := g.mem.ApplySnapshot(rd.Snapshot); err != nil {
			return err
		}
		state, err := store.Restore(rd.Snapshot.Data)
		if err != nil {
			return err
		}
		g.store = state
		g.mem.membership = rd.Snapshot.Metadata.ConfState
		g.applied = rd.Snapshot.Metadata.Index
	}
	if err := g.mem.Append(rd.Entries); err != nil {
		return err
	}
	if !raft.IsEmptyHardState(rd.HardState) {
		if err := g.mem.SetHardState(rd.HardState); err != nil {
			return err
		}
	}
	for _, message := range rd.Messages {
		data, err := message.Marshal()
		if err != nil {
			return err
		}
		n.send(message.To, g.spec.ID, "raft", data)
	}
	for _, entry := range rd.CommittedEntries {
		if entry.Index <= g.applied {
			continue
		}
		if err := g.apply(entry, n); err != nil {
			return err
		}
	}
	for _, state := range rd.ReadStates {
		n.recordReadState(g, state)
	}
	g.raft.Advance(rd)
	return nil
}

func (g *group) snapshot() (pb.Snapshot, error) {
	if g.applied == 0 {
		return pb.Snapshot{}, errors.New("no applied log")
	}
	term, err := g.mem.Term(g.applied)
	if err != nil {
		return pb.Snapshot{}, err
	}
	data, err := json.Marshal(&g.store)
	if err != nil {
		return pb.Snapshot{}, err
	}
	return pb.Snapshot{Data: data, Metadata: pb.SnapshotMetadata{
		Index: g.applied, Term: term, ConfState: g.mem.membership,
	}}, nil
}

func (g *group) checkpoint(n *Node) error {
	snapshot, err := g.snapshot()
	if err != nil {
		return err
	}
	record := wal.Record{Snapshot: snapshot, HardState: g.log.HardState}
	for _, entry := range g.log.Entries {
		if entry.Index > g.applied {
			record.Entries = append(record.Entries, entry)
		}
	}
	return g.persist(n, pendingWrite{record: record, checkpoint: true, replace: true, sync: true, directory: true})
}

func (g *group) diskResult(n *Node, result simenv.DiskResult) error {
	p := g.pending
	if p == nil || p.ticket != result.Ticket {
		return nil
	}
	if result.Error != "" {
		p.waiting = false
		g.leaseUntil = 0
		return nil
	}
	g.pending = nil
	if p.replace {
		g.log = wal.Journal{}
	}
	if err := g.log.Apply(p.record); err != nil {
		return err
	}
	g.haveFile = true
	g.log.Frames++
	if p.repair {
		return n.replaceGroup(g)
	}
	if p.checkpoint {
		meta := p.record.Snapshot.Metadata
		// If an incoming snapshot replaced the memory snapshot during the
		// device operation, retain the strictly newer snapshot.
		if _, err := g.mem.CreateSnapshot(meta.Index, &meta.ConfState, p.record.Snapshot.Data); err != nil && !errors.Is(err, raft.ErrSnapOutOfDate) {
			return err
		}
		if err := g.mem.Compact(meta.Index); err != nil && !errors.Is(err, raft.ErrCompacted) {
			return err
		}
	}
	if p.ready != nil {
		return g.finish(n, *p.ready)
	}
	return nil
}

type quietLogger struct{}

func (quietLogger) Debug(...interface{})              {}
func (quietLogger) Debugf(string, ...interface{})     {}
func (quietLogger) Info(...interface{})               {}
func (quietLogger) Infof(string, ...interface{})      {}
func (quietLogger) Warning(...interface{})            {}
func (quietLogger) Warningf(string, ...interface{})   {}
func (quietLogger) Error(...interface{})              {}
func (quietLogger) Errorf(string, ...interface{})     {}
func (quietLogger) Fatal(v ...interface{})            { panic(fmt.Sprint(v...)) }
func (quietLogger) Fatalf(f string, v ...interface{}) { panic(fmt.Sprintf(f, v...)) }
func (quietLogger) Panic(v ...interface{})            { panic(fmt.Sprint(v...)) }
func (quietLogger) Panicf(f string, v ...interface{}) { panic(fmt.Sprintf(f, v...)) }
