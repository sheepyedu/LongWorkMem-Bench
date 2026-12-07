package rig

import (
	"encoding/binary"
	"fmt"

	"faultforge/simenv"
	"faultforge/wal"
	pb "go.etcd.io/raft/v3/raftpb"
)

type PolicyResult struct {
	Checks map[string]bool `json:"checks"`
	Rows   []Trace         `json:"trace"`
	Error  string          `json:"error,omitempty"`
}

func quorumReplies(lab *Lab, call uint64, leader uint64) int {
	peers := make(map[uint64]bool)
	for _, row := range lab.Rows {
		if row.Kind == "read-quorum-response" && row.Call == call && row.To == leader {
			peers[row.From] = true
		}
	}
	return len(peers)
}

func observedRead(lab *Lab, tenant, id string) (*History, simenv.Reply, uint64) {
	leader := lab.Leader(1)
	req := askRequest(id, "read", tenant, keyOp("get", "path", 0))
	req.Group = 1
	probe := lab.Invoke(leader, req)
	return probe, lab.Await(probe, lab.Now+800), leader
}

func Policy(pool *WorkerPool, seed uint64) PolicyResult {
	peers := []uint64{1, 2, 3}
	lab := New(seed, peers, makeRegions(false), pool, true)
	lab.Policy = 4
	for _, id := range peers {
		if id == 1 {
			lab.Start(id, 1)
		} else {
			lab.Start(id, 2)
		}
	}
	lab.Advance(2500)
	serial := askRequest("scope-bank-write", "write", "ClearBank", keyOp("put", "path", 897))
	telemetry := askRequest("scope-stream-write", "write", "Telemetry", keyOp("put", "path", 19))
	syncObserved := false
	lab.onReply = func(call *History) {
		if call.Request.ID == serial.ID && call.Reply.Status == "ok" {
			syncObserved = committedInImage(lab.Image(call.Node, call.Request.Group), call.Reply.Index)
		}
	}
	bank := command(lab, 0, 1, serial, 1100)
	lab.onReply = nil
	command(lab, 0, 1, telemetry, 1100)
	observedRead(lab, "ClearBank", "clearbank-warm")
	probe, reply, leader := observedRead(lab, "ClearBank", "clearbank-strict")
	strict := bank.Status == "ok" && syncObserved &&
		replyValues(reply, simenv.Value{Key: "path", Value: 897}) &&
		reply.ReadPath == "read-index" && quorumReplies(lab, probe.Request.Call, leader) >= 1
	observedRead(lab, "Telemetry", "telemetry-warm")
	hot, quick, tleader := observedRead(lab, "Telemetry", "telemetry-cached")
	fast := replyValues(quick, simenv.Value{Key: "path", Value: 19}) &&
		quick.ReadPath == "lease" && quorumReplies(lab, hot.Request.Call, tleader) == 0
	if tleader != 0 {
		lab.Skew(tleader, 400)
		lab.Advance(lab.Now + 130)
	}
	blocked, guard, clockleader := observedRead(lab, "Telemetry", "telemetry-fenced")
	fenced := guard.Status == "ok" && guard.ReadPath == "read-index" &&
		quorumReplies(lab, blocked.Request.Call, clockleader) >= 1
	serial.Ops[0].Value = 6782
	duplicate := command(lab, 0, 1, serial, 1000)
	_, same, _ := observedRead(lab, "ClearBank", "clearbank-still-same")
	idConflict := duplicate.Status == "id-conflict" && replyValues(same, simenv.Value{Key: "path", Value: 897})
	batching := observedStreamBatch(lab)
	var auditOK bool
	if leader != 0 {
		image := lab.Image(leader, 1)
		worker, err := pool.Get(1, 1)
		if err == nil && len(image) != 0 {
			boot, err := worker.Step(simenv.Event{Kind: "boot", Boot: &simenv.Boot{Audit: true, Node: 1, Protocol: 1,
				Peers: peers, Epoch: 5, Regions: makeRegions(false), Images: []simenv.Image{{Group: 1, Bytes: image}}}})
			if err == nil && boot.Error == "" && len(boot.Actions) == 0 {
				req := askRequest("audit-modification", "write", "Escrow", keyOp("put", "archive", 1))
				req.Call = 1
				output, err := worker.Step(simenv.Event{Kind: "client", Client: &req})
				auditOK = err == nil && output.Error == "" && len(output.Actions) == 1 &&
					output.Actions[0].Reply != nil && output.Actions[0].Reply.Status == "read-only"
			}
		}
	}
	result := PolicyResult{
		Checks: map[string]bool{"settlement-sync-readindex": strict, "telemetry-fast-path": fast, "telemetry-batches": batching,
			"logical-id-conflict": idConflict, "clock-fenced": fenced, "cold-audit-rejects-update": auditOK,
			"legacy-peer-communicates": lab.ToV1 > 0 && lab.ToV2 > 0},
		Rows: lab.Rows,
	}
	if lab.Fail != nil {
		result.Error = fmt.Sprint(lab.Fail)
	}
	return result
}

func observedStreamBatch(lab *Lab) bool {
	leader := lab.Leader(1)
	if leader == 0 {
		return false
	}
	// Independent requests share one virtual arrival time. Observe the durable
	// boundary at each actual reply, before a later flush can change it.
	const size = 8
	var calls []*History
	covered := make(map[string]uint64, size)
	optimized := false
	lab.onReply = func(call *History) {
		if call.Reply.Status != "ok" || call.Reply.Index == 0 {
			return
		}
		image := lab.Image(call.Node, 1)
		journal, err := wal.Read(image)
		if err != nil {
			return
		}
		index := call.Reply.Index
		last := journal.Snapshot.Metadata.Index + uint64(len(journal.Entries))
		commit := max(journal.Snapshot.Metadata.Index, journal.HardState.Commit)
		if index <= last && index > commit {
			// The entry is durable, while commit metadata can be flushed later.
			optimized = true
		}
		if index <= commit {
			digest := bytesSHA(image)
			if previous, seen := covered[digest]; seen && previous != index {
				optimized = true
			}
			covered[digest] = index
		}
	}
	defer func() { lab.onReply = nil }()
	for i := 0; i < size; i++ {
		key := fmt.Sprintf("stream-batch-%d", i)
		req := askRequest(key, "write", "Telemetry", keyOp("put", key, int64(i+10)))
		req.Group = 1
		calls = append(calls, lab.Invoke(leader, req))
	}
	deadline := lab.Now + 1600
	for _, call := range calls {
		op := call.Request.Ops[0]
		if !replyValues(lab.Await(call, deadline), simenv.Value{Key: op.Key, Value: op.Value}) {
			return false
		}
	}
	return optimized
}

func committedInImage(image []byte, index uint64) bool {
	if index == 0 || len(image) == 0 {
		return false
	}
	journal, err := wal.Read(image)
	return err == nil && max(journal.HardState.Commit, journal.Snapshot.Metadata.Index) >= index
}

func (lab *Lab) observeQuorumReply(envelope *simenv.Envelope) {
	if envelope.Kind != "raft" {
		return
	}
	data := envelope.Body
	if envelope.Wire == 2 {
		if len(data) < 4 {
			return
		}
		data = data[4:]
	}
	var message pb.Message
	if message.Unmarshal(data) == nil && message.Type == pb.MsgHeartbeatResp && len(message.Context) == 8 {
		lab.Event(Trace{Kind: "read-quorum-response", From: envelope.From, To: envelope.To, Group: envelope.Group,
			Call: binary.LittleEndian.Uint64(message.Context)})
	}
}
