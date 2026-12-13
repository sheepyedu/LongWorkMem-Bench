package rig

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"faultforge/simenv"
	"faultforge/wal"
)

func runLab(t *testing.T, seed uint64, multi bool) *Lab {
	t.Helper()
	peers := []uint64{1, 2, 3, 4, 5}
	initial := []uint64{1, 2, 3}
	regions := []simenv.Region{{ID: 1, Voters: initial}}
	if multi {
		regions = append(regions, simenv.Region{ID: 2, Start: "m", Voters: initial}, simenv.Region{ID: 3, Start: "t", Voters: initial})
	}
	lab := New(seed, peers, regions, &WorkerPool{}, true)
	for _, id := range initial {
		lab.Start(id, 1)
	}
	lab.Advance(2600)
	if lab.Fail != nil || lab.Leader(1) == 0 {
		t.Fatalf("failed to elect: %v", lab.Fail)
	}
	return lab
}

func ask(t *testing.T, lab *Lab, group uint64, req simenv.Request) simenv.Reply {
	t.Helper()
	leader := lab.Leader(group)
	if leader == 0 {
		t.Fatalf("group %d has no leader: %v", group, lab.Fail)
	}
	req.Group = group
	call := lab.Invoke(leader, req)
	result := lab.Await(call, lab.Now+5000)
	if result.Status != "ok" || lab.Fail != nil {
		t.Fatalf("%s %s: %v result=%+v", req.Kind, req.ID, lab.Fail, result)
	}
	return result
}

func request(id string, kind, tenant string, ops ...simenv.Operation) simenv.Request {
	return simenv.Request{ID: id, Kind: kind, Tenant: tenant, Ops: ops}
}

func TestReplicatedWriteAndTotalPowerCycle(t *testing.T) {
	lab := runLab(t, 17, false)
	leader := lab.Leader(1)
	req := request("deposit", "write", "ClearBank", simenv.Operation{Kind: "put", Key: "acct", Value: 51})
	ask(t, lab, 1, req)
	lab.Advance(lab.Now + 500)
	for id := uint64(1); id <= 3; id++ {
		image := lab.Image(id, 1)
		log, err := wal.Read(image)
		if err != nil || log.HardState.Commit == 0 {
			t.Fatalf("replica %d has no committed disk state: %v", id, err)
		}
		lab.PowerCut(id, false)
	}
	for id := uint64(1); id <= 3; id++ {
		lab.Start(id, 1)
	}
	lab.Advance(lab.Now + 2700)
	read := ask(t, lab, 1, request("balance", "read", "ClearBank", simenv.Operation{Kind: "get", Key: "acct"}))
	if len(read.Values) != 1 || read.Values[0].Value != 51 || read.ReadPath != "read-index" {
		t.Fatalf("incorrect cold read after leader %d resumed: %+v", leader, read)
	}
}

func TestCrossShardRetryUsesOneDecision(t *testing.T) {
	lab := runLab(t, 121, true)
	alice := simenv.Operation{Kind: "put", Key: "a", Value: 100}
	zelda := simenv.Operation{Kind: "put", Key: "z", Value: 100}
	ask(t, lab, 1, request("opening-a", "write", "ClearBank", alice))
	ask(t, lab, 3, request("opening-z", "write", "ClearBank", zelda))
	move := request("transfer", "txn", "ClearBank", simenv.Operation{Kind: "add", Key: "a", Value: -17},
		simenv.Operation{Kind: "add", Key: "z", Value: 17})
	ask(t, lab, 1, move)
	leader := lab.Leader(1)
	lab.PowerCut(leader, false)
	lab.Advance(lab.Now + 2400)
	ask(t, lab, 1, move)
	a := ask(t, lab, 1, request("get-a", "read", "ClearBank", simenv.Operation{Kind: "get", Key: "a"}))
	z := ask(t, lab, 3, request("get-z", "read", "ClearBank", simenv.Operation{Kind: "get", Key: "z"}))
	if a.Values[0].Value != 83 || z.Values[0].Value != 117 {
		t.Fatalf("logical transfer replayed: a=%v z=%v", a.Values, z.Values)
	}
}

func TestRegionSplitKeepsMovedData(t *testing.T) {
	lab := runLab(t, 989, true)
	ask(t, lab, 2, request("opening", "write", "Bridge", simenv.Operation{Kind: "put", Key: "q", Value: 19}))
	req := request("split", "split", "Bridge")
	req.SplitAt, req.SplitInto = "p", 4
	ask(t, lab, 1, req)
	lab.Advance(lab.Now + 500)
	value := ask(t, lab, 4, request("moved", "read", "Bridge", simenv.Operation{Kind: "get", Key: "q"}))
	if value.Values[0].Value != 19 {
		t.Fatalf("moved data missing: %+v", value)
	}
	ask(t, lab, 4, request("post-split", "write", "Bridge", simenv.Operation{Kind: "add", Key: "q", Value: 1}))
	value = ask(t, lab, 4, request("post-split-value", "read", "Bridge", simenv.Operation{Kind: "get", Key: "q"}))
	if value.Values[0].Value != 20 {
		t.Fatalf("new region could not commit: %+v", value)
	}
}

func TestDeterministicSchedule(t *testing.T) {
	var evidence []string
	for i := 0; i < 2; i++ {
		lab := runLab(t, 269, true)
		lab.LossPct = 4
		lab.Duplicate = true
		for j := 0; j < 15; j++ {
			ask(t, lab, 2, request(fmt.Sprint("append-", j), "write", "Telemetry",
				simenv.Operation{Kind: "append", Key: "n", Value: int64(j)}))
		}
		lab.Advance(lab.Now + 1000)
		evidence = append(evidence, lab.Digest())
	}
	if evidence[0] != evidence[1] {
		t.Fatalf("identical schedule produced divergent traces: %v", evidence)
	}
}

func TestJointMembershipExpand(t *testing.T) {
	lab := runLab(t, 703, false)
	lab.Start(4, 1)
	lab.Start(5, 1)
	add := request("grow", "joint", "Bridge")
	add.Add = []uint64{4, 5}
	ask(t, lab, 1, add)
	view := lab.View(lab.Leader(1), 1)
	if len(view.Joint) != 3 || len(view.Voters) != 5 {
		t.Fatalf("no actual joint configuration: %+v", view)
	}
	ask(t, lab, 1, request("grow-seal", "joint-finalize", "Bridge"))
	lab.Advance(lab.Now + 700)
	view = lab.View(lab.Leader(1), 1)
	if len(view.Joint) != 0 || len(view.Voters) != 5 {
		t.Fatalf("joint configuration was not closed: %+v", view)
	}
	if lab.View(5, 1).Applied < view.Applied {
		t.Fatalf("new voter has not caught up")
	}
}

func TestOverlappingLoadAndSlowFollowerHaveTheSameOfferedWork(t *testing.T) {
	normal := Load(&WorkerPool{}, 3982, "F", 256, false, "")
	slow := Load(&WorkerPool{}, 3982, "F", 256, true, "")
	for _, sample := range []LoadResult{normal, slow} {
		if sample.Error != "" || sample.Verified != 256 || sample.PostKS != 128 ||
			sample.VerifiedWrites != sample.OfferedWrites || sample.Clients != 16 {
			t.Fatalf("concurrent writes or snapshot reads failed: %#v", sample)
		}
	}
	if normal.WorkloadSHA256 != slow.WorkloadSHA256 {
		t.Fatal("disk timing changed the offered load")
	}
}

func TestRetentionWorkloadActuallyRestarts(t *testing.T) {
	result := Load(&WorkerPool{}, 5144, "W", 480, false, "")
	if result.Error != "" || result.VerifiedWrites != 480 || !result.Recovered || result.PostKS != 128 {
		t.Fatalf("retention workload did not recover: %#v", result)
	}
}

func TestReplicaDeadlineThenPoolReuse(t *testing.T) {
	dir := t.TempDir()
	stalled, ready := filepath.Join(dir, "stalled"), filepath.Join(dir, "ready")
	if err := os.WriteFile(stalled, []byte("#!/bin/sh\nread -r first\nread -r release\n"), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(ready, []byte("#!/bin/sh\nwhile read -r event; do printf '{}\\n'; done\n"), 0700); err != nil {
		t.Fatal(err)
	}
	pool := &WorkerPool{Binaries: map[uint8]string{1: stalled}}
	defer pool.Close()
	if err := pool.BeginCase(200 * time.Millisecond); err != nil {
		t.Fatal(err)
	}
	worker, err := pool.Get(1, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := worker.Step(simenv.Event{Kind: "boot"}); !errors.Is(err, os.ErrDeadlineExceeded) {
		t.Fatalf("stalled reply did not hit its deadline: %v", err)
	}
	// The stalled script finishes on EOF. Its exit status is that of its
	// interrupted read. A new schedule must start with a fresh worker.
	_ = pool.Close()
	pool.Binaries[1] = ready
	if err := pool.BeginCase(3 * time.Second); err != nil {
		t.Fatal(err)
	}
	worker, err = pool.Get(1, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := worker.Step(simenv.Event{Kind: "boot"}); err != nil {
		t.Fatalf("the next schedule inherited a stalled replica: %v", err)
	}
}
