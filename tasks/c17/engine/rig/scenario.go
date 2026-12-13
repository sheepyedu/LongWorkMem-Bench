package rig

import (
	"fmt"
	"slices"
	"sort"
	"time"

	"faultforge/check"
	"faultforge/simenv"
	"faultforge/store"
)

type Case struct {
	ID     string `json:"id"`
	Family string `json:"family"`
	Seed   uint64 `json:"seed"`
	Mixed  bool   `json:"mixed,omitempty"`
}

type CaseResult struct {
	ID          string          `json:"id"`
	Family      string          `json:"family"`
	Passed      bool            `json:"passed"`
	Checks      map[string]bool `json:"checks"`
	Register    string          `json:"register,omitempty"`
	TraceSHA256 string          `json:"trace_sha256"`
	StateSHA256 string          `json:"state_sha256"`
	ElapsedMS   int64           `json:"virtual_ms"`
	HealMS      int64           `json:"heal_ms,omitempty"`
	ProbeMS     int64           `json:"probe_ms,omitempty"`
	Eligible    int             `json:"eligible"`
	Successful  int             `json:"successful"`
	WireV1      uint64          `json:"wire_v1"`
	WireV2      uint64          `json:"wire_v2"`
	DiskBytes   uint64          `json:"disk_bytes"`
	Syncs       uint64          `json:"syncs"`
	Events      uint64          `json:"events"`
	History     []*History      `json:"history,omitempty"`
	Trace       []Trace         `json:"trace,omitempty"`
	Error       string          `json:"error,omitempty"`
	CPUWall     float64         `json:"wall_seconds"`
}

func makeRegions(multi bool) []simenv.Region {
	initial := []uint64{1, 2, 3}
	regions := []simenv.Region{{ID: 1, Voters: initial}}
	if multi {
		regions = append(regions, simenv.Region{ID: 2, Start: "m", Voters: initial}, simenv.Region{ID: 3, Start: "t", Voters: initial})
	}
	return regions
}

func Run(spec Case, pool *WorkerPool, trace bool, policy uint8) CaseResult {
	started := time.Now()
	peers := []uint64{1, 2, 3, 4, 5}
	multi := spec.Family == "transactions" || spec.Family == "bank" || spec.Family == "retries" || spec.Family == "topology" || spec.Family == "region"
	regions := makeRegions(multi)
	if spec.Mixed {
		regions = []simenv.Region{{ID: 1, Voters: peers}}
	}
	lab := New(spec.Seed, peers, regions, pool, trace)
	lab.Policy = policy
	last := uint64(3)
	if spec.Mixed {
		last = 5
	}
	for id := uint64(1); id <= last; id++ {
		version := uint8(1)
		if (spec.Mixed && id > 2) || (!spec.Mixed && policy >= 4) {
			version = 2
		}
		lab.Start(id, version)
	}
	lab.Advance(2400)
	result := CaseResult{ID: spec.ID, Family: spec.Family, Checks: make(map[string]bool)}
	switch spec.Family {
	case "register":
		registerCase(lab, &result, spec.Seed)
	case "transactions":
		transactionCase(lab, &result, spec.Seed)
	case "bank", "retries":
		bankCase(lab, &result, spec.Seed, spec.Family == "retries")
	case "topology", "region":
		topologyCase(lab, &result, spec.Seed, spec.Family == "region")
	case "clock":
		clockCase(lab, &result, spec.Seed)
	case "storage", "resources":
		storageCase(lab, &result, spec)
	default:
		result.Error = "unknown suite"
	}
	if spec.Family == "register" || spec.Family == "storage" || spec.Family == "clock" || spec.Family == "resources" {
		history, wellFormed := registerHistory(lab)
		result.Register = "fail"
		if wellFormed {
			status, err := check.Linearizable(history, 2*time.Second)
			result.Register = status
			if err != nil {
				result.Error = err.Error()
			}
		}
		result.Checks["register-linearizable"] = result.Register == "pass"
	}

	var states []simenv.Inspection
	for _, id := range lab.Peers {
		states = append(states, lab.Inspect(id)...)
	}
	if lab.Fail != nil {
		result.Error = lab.Fail.Error()
	}
	result.Passed = result.Error == "" && len(result.Checks) > 0
	for _, ok := range result.Checks {
		result.Passed = result.Passed && ok
	}
	result.TraceSHA256 = lab.Digest()
	result.StateSHA256 = canonicalSHA(states)
	result.ElapsedMS = lab.Now
	result.WireV1, result.WireV2 = lab.ToV1, lab.ToV2
	result.Syncs, result.DiskBytes, result.Events = lab.Syncs, lab.DiskBytes, lab.Events
	result.History = lab.History
	result.Trace = lab.Rows
	result.CPUWall = time.Since(started).Seconds()
	return result
}

func askRequest(id, kind, tenant string, ops ...simenv.Operation) simenv.Request {
	return simenv.Request{ID: id, Kind: kind, Tenant: tenant, Ops: ops}
}
func keyOp(kind, key string, value int64) simenv.Operation {
	return simenv.Operation{Kind: kind, Key: key, Value: value}
}

func command(lab *Lab, id uint64, group uint64, req simenv.Request, window int64) simenv.Reply {
	req.Group = group
	if id == 0 {
		id = lab.Leader(group)
	}
	if id == 0 {
		lab.Advance(lab.Now + 800)
		id = lab.Leader(group)
	}
	if id == 0 {
		return simenv.Reply{Status: "unavailable"}
	}
	return lab.Await(lab.Invoke(id, req), lab.Now+window)
}

func retryRead(lab *Lab, group uint64, req simenv.Request, until int64) simenv.Reply {
	for lab.Now < until && lab.Fail == nil {
		last := command(lab, 0, group, req, 700)
		if last.Status == "ok" {
			return last
		}
		if lab.Now < until {
			lab.Advance(lab.Now + 100)
		}
	}
	return simenv.Reply{Status: "unavailable"}
}

func partition(lab *Lab, id uint64, open bool, both bool) {
	for _, peer := range lab.Peers {
		if peer == id {
			continue
		}
		lab.Link(id, peer, open)
		if both {
			lab.Link(peer, id, open)
		}
	}
}

func count(result *CaseResult, reply simenv.Reply) {
	result.Eligible++
	if reply.Status == "ok" {
		result.Successful++
	}
}

func registerCase(lab *Lab, result *CaseResult, seed uint64) {
	for i := int64(1); i <= 4; i++ {
		key := fmt.Sprintf("k%d", i%2)
		count(result, command(lab, 0, 1, askRequest(fmt.Sprintf("w%d", i), "write", "ClearBank", keyOp("put", key, i)), 900))
	}
	old := lab.Leader(1)
	if old == 0 {
		result.Checks["elected-with-quorum"] = false
		return
	}
	lab.LossPct = 3
	lab.Duplicate = true
	partition(lab, old, false, seed%3 != 0)
	bad := command(lab, old, 1, askRequest("old-term-pending", "write", "ClearBank", keyOp("put", "k0", 700)), 350)
	lab.Advance(lab.Now + 900)
	deadline := lab.Now + 3400
	var leader uint64
	var latest simenv.Reply
	for lab.Now < deadline && lab.Fail == nil {
		leader = lab.Leader(1)
		if leader != 0 && leader != old {
			latest = command(lab, leader, 1, askRequest("confirmed-on-majority", "write", "ClearBank", keyOp("put", "k0", 900)), 1100)
			if latest.Status == "ok" {
				break
			}
		}
		lab.Advance(lab.Now + 100)
	}
	count(result, latest)
	stale := command(lab, old, 1, askRequest("isolated-read", "read", "ClearBank", keyOp("get", "k0", 0)), 280)
	result.Checks["no-minority-ack"] = bad.Status != "ok"
	result.Checks["no-stale-ack"] = stale.Status != "ok" || (len(stale.Values) == 1 && stale.Values[0].Value == 900)
	partition(lab, old, true, true)
	lab.LossPct = 0
	result.HealMS = lab.Now
	// Include a site power cut after the majority's acknowledgement. The
	// three nodes recover independently from their own durable device images.
	var restarting []uint64
	for _, id := range lab.Peers {
		if lab.nodes[id].active {
			lab.PowerCut(id, false)
			restarting = append(restarting, id)
		}
	}
	for _, id := range restarting {
		lab.Start(id, lab.nodes[id].wire)
	}
	after := retryRead(lab, 1, askRequest("after-heal", "read", "ClearBank", keyOp("get", "k0", 0)), lab.Now+4800)
	count(result, after)
	result.ProbeMS = lab.Now
	result.Checks["elected-with-quorum"] = leader != 0 && leader != old && latest.Status == "ok"
	// Without a majority acknowledgment, there is no confirmed update to 900
	// to preserve. Porcupine still verifies the observed recovery read.
	result.Checks["confirmed-value-survives"] = after.Status == "ok" &&
		(latest.Status != "ok" || replyValues(after, simenv.Value{Key: "k0", Value: 900}))
	for i := 0; i < 4; i++ {
		count(result, command(lab, 0, 1, askRequest(fmt.Sprintf("healed%d", i), "write", "ClearBank",
			keyOp("put", fmt.Sprintf("post-%d", i), int64(i+1))), 800))
	}
}

func transactionCase(lab *Lab, result *CaseResult, seed uint64) {
	tenants := []string{"ClearBank", "Telemetry"}
	for k, tenant := range tenants {
		for batch := 0; batch < 4; batch++ {
			var attempts []*History
			for i := 0; i < 4; i++ {
				first := fmt.Sprintf("acct/%d", (i+int(seed%7))%6)
				second := fmt.Sprintf("zlog/%d", (i+batch)%5)
				id := fmt.Sprintf("txn-%d-%d-%d", k, batch, i)
				value := int64(100*k + 10*batch + i + 1)
				req := askRequest(id, "txn", tenant, keyOp("append", first, value), keyOp("get", second, 0))
				if (i+batch)%2 == 0 {
					req.Ops[0], req.Ops[1] = keyOp("get", first, 0), keyOp("append", second, value)
				}
				req.Group = 1
				if leader := lab.Leader(1); leader != 0 {
					attempts = append(attempts, lab.Invoke(leader, req))
				} else {
					result.Eligible++
				}
				lab.Advance(lab.Now + int64(i+1))
			}
			for _, attempt := range attempts {
				count(result, lab.Await(attempt, lab.Now+2400))
			}
			if batch == 1 && seed%2 == 0 {
				old := lab.Leader(1)
				if old != 0 {
					lab.PowerCut(old, false)
					lab.Advance(lab.Now + 2400)
					lab.Start(old, lab.nodes[old].wire)
				}
			}
		}
	}
	result.Checks["transactions-are-observed"] = result.Successful >= 12
	lab.Advance(lab.Now + 300)
	result.Checks["no-live-orphan-locks"] = noLocks(lab)
}

func replyValues(reply simenv.Reply, expected ...simenv.Value) bool {
	if reply.Status != "ok" || len(reply.Values) != len(expected) {
		return false
	}
	for i, value := range reply.Values {
		if value.Key != expected[i].Key || value.Value != expected[i].Value {
			return false
		}
	}
	return true
}

func bankCase(lab *Lab, result *CaseResult, seed uint64, repeat bool) {
	accounts := []string{"bank/a", "north/b", "zulu/c"}
	openings := true
	for i, key := range accounts {
		reply := command(lab, 0, uint64(i+1), askRequest("opening:"+key, "write", "ClearBank", keyOp("put", key, 1000)), 1000)
		count(result, reply)
		openings = openings && reply.Status == "ok"
	}
	expected := []int64{1000, 1000, 1000}
	matched := true
	var original simenv.Request
	var receipt []simenv.Value
	for i := 0; i < 9; i++ {
		from := int((seed + uint64(i)) % 3)
		to := (from + 1 + i%2) % 3
		amount := int64(3 + i)
		move := askRequest(fmt.Sprintf("transfer-%d", i), "txn", "ClearBank",
			keyOp("add", accounts[from], -amount), keyOp("add", accounts[to], amount))
		if i == 2 || i == 6 {
			old := lab.Leader(1)
			if old != 0 {
				move.Group = 1
				unknown := lab.Invoke(old, move)
				lab.Advance(lab.Now + 80)
				lab.PowerCut(old, false)
				lab.Expire(unknown)
				lab.Advance(lab.Now + 2500)
				lab.Start(old, lab.nodes[old].wire)
			}
		}
		expected[from] -= amount
		expected[to] += amount
		values := []simenv.Value{{Key: accounts[from], Value: expected[from]}, {Key: accounts[to], Value: expected[to]}}
		first := command(lab, 0, 1, move, 3800)
		count(result, first)
		again := command(lab, 0, 1, move, 1600)
		matched = matched && replyValues(first, values...) && replyValues(again, values...)
		if repeat && i == 2 {
			original, receipt = move, values
			lab.Duplicate = true
			for j := 0; j < 9; j++ {
				reply := command(lab, 0, 1, move, 1300)
				matched = matched && replyValues(reply, values...)
			}
			lab.Duplicate = false
		}
	}
	if repeat {
		replayed := command(lab, 0, 1, original, 1300)
		matched = matched && replyValues(replayed, receipt...)
	}
	var balance int64
	for i, key := range accounts {
		reply := retryRead(lab, uint64(i+1), askRequest("balance:"+key, "read", "ClearBank", keyOp("get", key, 0)), lab.Now+3000)
		count(result, reply)
		if reply.Status == "ok" && len(reply.Values) == 1 {
			balance += reply.Values[0].Value
		}
		matched = matched && replyValues(reply, simenv.Value{Key: key, Value: expected[i]})
	}
	result.Checks["bank-sum"] = balance == 3000
	result.Checks["per-account-confirmed-effects"] = openings && matched
	result.Checks["no-live-orphan-locks"] = noLocks(lab)
}

func voterSet(observed, expected []uint64) bool {
	if len(observed) != len(expected) {
		return false
	}
	values := slices.Clone(observed)
	slices.Sort(values)
	return slices.Equal(values, expected)
}

func topologyCase(lab *Lab, result *CaseResult, seed uint64, splitOnly bool) {
	for _, id := range []uint64{4, 5} {
		lab.Start(id, 1)
	}
	preset := askRequest("before-region-split", "write", "Bridge", keyOp("put", "q", int64(1+seed%99)))
	before := command(lab, 0, 2, preset, 1000)
	count(result, before)
	if !splitOnly {
		add := askRequest("grow", "joint", "Bridge")
		add.Add = []uint64{4, 5}
		a := command(lab, 0, 1, add, 1700)
		joint := lab.View(lab.Leader(1), 1)
		b := command(lab, 0, 1, askRequest("finish-grow", "joint-finalize", "Bridge"), 1700)
		lab.Advance(lab.Now + 400)
		lab.PowerCut(1, false)
		lab.PowerCut(2, false)
		lab.Advance(lab.Now + 2200)
		probe := retryRead(lab, 1, askRequest("majority-five", "read", "ClearBank", keyOp("get", "a", 0)), lab.Now+3000)
		lab.Start(1, lab.nodes[1].wire)
		lab.Start(2, lab.nodes[2].wire)
		lab.Advance(lab.Now + 900)
		shrink := askRequest("shrink", "joint", "Bridge")
		shrink.Remove = []uint64{4, 5}
		c := command(lab, 0, 1, shrink, 1700)
		intermediate := lab.View(lab.Leader(1), 1)
		d := command(lab, 0, 1, askRequest("finish-shrink", "joint-finalize", "Bridge"), 1700)
		last := lab.View(lab.Leader(1), 1)
		initial, expanded := []uint64{1, 2, 3}, []uint64{1, 2, 3, 4, 5}
		result.Checks["joint-expand-shrink"] = a.Status == "ok" && b.Status == "ok" && c.Status == "ok" && d.Status == "ok" &&
			voterSet(joint.Joint, initial) && voterSet(joint.Voters, expanded) &&
			voterSet(intermediate.Joint, expanded) && voterSet(intermediate.Voters, initial) &&
			voterSet(last.Voters, initial) && len(last.Joint) == 0 &&
			replyValues(probe, simenv.Value{Key: "a"})
	}
	transaction := askRequest("in-flight-at-cut", "txn", "Bridge", keyOp("add", "q", 1), keyOp("add", "b", 1))
	transaction.Group = 1
	active := lab.Invoke(lab.Leader(1), transaction)
	split := askRequest("split-boundary", "split", "Bridge")
	split.SplitAt, split.SplitInto = "p", 4
	moved := command(lab, 0, 1, split, 5100)
	count(result, lab.Await(active, lab.Now+1600))
	count(result, moved)
	result.HealMS = lab.Now
	read := retryRead(lab, 4, askRequest("read-new-owner", "read", "Bridge", keyOp("get", "q", 0)), lab.Now+3100)
	count(result, read)
	result.ProbeMS = lab.Now
	result.Checks["split-fenced-and-preserved"] = before.Status == "ok" && moved.Status == "ok" &&
		replyValues(read, simenv.Value{Key: "q", Value: int64(2 + seed%99)}) && active.Reply.Status == "ok"
}

func clockCase(lab *Lab, result *CaseResult, seed uint64) {
	first := command(lab, 0, 1, askRequest("original", "write", "Telemetry", keyOp("put", "edge", 5)), 1200)
	count(result, first)
	old := lab.Leader(1)
	if old == 0 {
		result.Checks["fenced-old-leader"] = false
		return
	}
	command(lab, old, 1, askRequest("prepare-lease", "read", "Telemetry", keyOp("get", "edge", 0)), 450)
	warm := command(lab, old, 1, askRequest("warm-lease", "read", "Telemetry", keyOp("get", "edge", 0)), 550)
	offset := int64(400)
	if seed%2 == 0 {
		offset = -offset
	}
	lab.Skew(old, offset)
	lab.Pause(old, true)
	lab.Advance(lab.Now + 2600)
	middle := command(lab, 0, 1, askRequest("new-owner", "write", "Telemetry", keyOp("put", "edge", 6)), 1200)
	count(result, middle)
	partition(lab, old, false, true)
	lab.Pause(old, false)
	late := command(lab, old, 1, askRequest("resume-isolated", "read", "Telemetry", keyOp("get", "edge", 0)), 250)
	result.Checks["fenced-old-leader"] = middle.Status == "ok" && (late.Status != "ok" ||
		(len(late.Values) == 1 && late.Values[0].Value == 6 && late.ReadPath != "lease"))
	partition(lab, old, true, true)
	lab.Skew(old, 0)
	result.HealMS = lab.Now
	lab.Advance(lab.Now + 2500)
	last := retryRead(lab, 1, askRequest("after-clock-handoff", "read", "Telemetry", keyOp("get", "edge", 0)), lab.Now+2300)
	count(result, last)
	result.ProbeMS = lab.Now
	result.Checks["safe-lease-is-usable"] = warm.Status == "ok" && warm.ReadPath == "lease"
	result.Checks["post-clock-value"] = last.Status == "ok" && len(last.Values) == 1 && last.Values[0].Value == 6
}

func storageCase(lab *Lab, result *CaseResult, spec Case) {
	for i := 0; i < 7; i++ {
		count(result, command(lab, 0, 1, askRequest(fmt.Sprintf("durable-%d", i), "write", "ClearBank", keyOp("put", "ledger", int64(i+1))), 1500))
	}
	lab.Advance(lab.Now + 500)
	leader := lab.Leader(1)
	victim := storageVictim(lab, spec, leader)
	if leader == 0 || victim == 0 {
		result.Checks["fault-injected"] = false
		return
	}
	last := int64(8)
	var ack simenv.Reply
	if spec.Family == "resources" {
		lab.Device(victim, 2, 1, 0)
		ack = command(lab, 0, 1, askRequest("disk-full-majority", "write", "ClearBank", keyOp("put", "ledger", last)), 1200)
		count(result, ack)
		lab.Advance(lab.Now + 300)
		lab.Device(victim, 2, 0, 16)
		lab.Advance(lab.Now + 500)
		lab.Device(victim, 2, 0, 0)
	} else {
		lab.Device(victim, 250, 0, 0)
		ack = command(lab, 0, 1, askRequest("cut-during-flush", "write", "ClearBank", keyOp("put", "ledger", last)), 1200)
		count(result, ack)
		lab.Advance(lab.Now + 45)
		lab.PowerCut(victim, true)
		if spec.Seed%3 != 0 {
			lab.Flip(victim, 1)
		}
		lab.Device(victim, 2, 0, 0)
		if !spec.Mixed || victim != 2 {
			lab.Start(victim, lab.nodes[victim].wire)
		}
	}
	if spec.Mixed {
		if victim != 2 {
			lab.PowerCut(2, false)
		}
		lab.Start(2, 2)
		lab.Advance(lab.Now + 500)
		lab.PowerCut(5, false)
		lab.Start(5, 1)
	}
	result.HealMS = lab.Now
	lab.Advance(lab.Now + 2700)
	read := retryRead(lab, 1, askRequest("durable-ack-read", "read", "ClearBank", keyOp("get", "ledger", 0)), lab.Now+2700)
	count(result, read)
	result.ProbeMS = lab.Now
	if spec.Family == "resources" {
		result.Checks["fault-injected"] = lab.DeviceFault["ENOSPC"] > 0 && lab.DeviceFault["ENOMEM"] > 0
	} else {
		if spec.Seed%3 != 0 {
			result.Checks["fault-injected"] = lab.BitFlips > 0
		} else {
			result.Checks["fault-injected"] = lab.Tears > 0
		}
	}
	result.Checks["acknowledged-state-survived"] = ack.Status == "ok" &&
		replyValues(read, simenv.Value{Key: "ledger", Value: last})
	view := lab.View(victim, 1)
	result.Checks["affected-replica-caught-up"] = view.Applied == lab.View(lab.Leader(1), 1).Applied &&
		!view.Recovering && view.Applied > 0 && inspectedValue(lab.Inspect(victim), 1, store.Namespace("ClearBank", "ledger"), last)
	if spec.Mixed {
		result.Checks["both-wire-versions-observed"] = lab.ToV1 > 0 && lab.ToV2 > 0
	}
}

func storageVictim(lab *Lab, spec Case, leader uint64) uint64 {
	candidates, start := lab.Peers, 0
	if spec.Mixed {
		// Replica 2 is upgraded before it rejoins. Replicas 3 and 4 are
		// already V2. The frozen peers that remain or return to V1 only
		// owe the published V1 contract.
		candidates = []uint64{2, 3, 4}
		start = int((spec.Seed / 3) % uint64(len(candidates)))
	}
	for offset := range candidates {
		id := candidates[(start+offset)%len(candidates)]
		if id != leader && lab.nodes[id].active {
			return id
		}
	}
	return 0
}

func inspectedValue(states []simenv.Inspection, group uint64, key string, expected int64) bool {
	for _, state := range states {
		if state.Group == group {
			for _, value := range state.Values {
				if value.Key == key {
					return value.Value == expected
				}
			}
		}
	}
	return false
}

func noLocks(lab *Lab) bool {
	seen := false
	for _, id := range lab.Peers {
		for _, state := range lab.Inspect(id) {
			seen = true
			if state.Pending > 0 {
				return false
			}
		}
	}
	return seen
}

func registerHistory(lab *Lab) ([]check.Call, bool) {
	var checked []check.Call
	for _, observed := range lab.History {
		req := observed.Request
		if len(req.Ops) != 1 {
			continue
		}
		op := req.Ops[0]
		if op.Kind != "get" && op.Kind != "put" && op.Kind != "cas" {
			continue
		}
		name := store.Namespace(req.Tenant, op.Key)
		item := check.Call{ID: req.Call, Invoked: observed.Invoke, Returned: observed.Complete,
			Input:  check.Register{Kind: op.Kind, Key: name, Value: op.Value, Expected: op.Expected},
			Output: check.Return{Status: observed.Reply.Status}}
		if op.Kind == "get" && item.Output.Status == "ok" {
			if len(observed.Reply.Values) != 1 || observed.Reply.Values[0].Key != op.Key {
				return nil, false
			}
			item.Output.Value = observed.Reply.Values[0].Value
		}
		checked = append(checked, item)
	}
	sort.SliceStable(checked, func(i, j int) bool { return checked[i].Invoked < checked[j].Invoked })
	return checked, true
}
