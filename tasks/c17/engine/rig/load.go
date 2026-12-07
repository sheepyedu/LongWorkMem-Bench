package rig

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"math"
	"sort"
	"time"

	"faultforge/simenv"
	"faultforge/store"
)

type LoadResult struct {
	WorkloadSHA256 string   `json:"workload_sha256"`
	RSSGrowth      *float64 `json:"rss_growth,omitempty"`
	CPUCoreSeconds *float64 `json:"cpu_core_seconds,omitempty"`
	Workload       string   `json:"workload"`
	Requested      int      `json:"requested"`
	Successful     int      `json:"successful"`
	Verified       int      `json:"verified"`
	OfferedWrites  int      `json:"offered_writes"`
	VerifiedWrites int      `json:"verified_writes"`
	Clients        int      `json:"concurrent_clients"`
	PostKS         int      `json:"post_keys"`
	Recovered      bool     `json:"recovered_after_power_cut,omitempty"`
	DiskLive       int      `json:"disk_live_bytes"`
	DiskBytes      uint64   `json:"wal_bytes"`
	LogicalBytes   uint64   `json:"logical_bytes"`
	Iterations     uint64   `json:"scheduler_steps"`
	P99MS          float64  `json:"p99_ms"`
	VirtualP99     int64    `json:"virtual_p99_ms"`
	QPS            float64  `json:"qps"`
	WallSeconds    float64  `json:"wall_seconds"`
	PeakRSS        uint64   `json:"peak_rss_bytes,omitempty"`
	Error          string   `json:"error,omitempty"`
}

func cdfZipfian(keys int) []float64 {
	result := make([]float64, keys)
	var weight float64
	for i := range result {
		weight += math.Pow(float64(i+1), -.99)
		result[i] = weight
	}
	for i := range result {
		result[i] /= weight
	}
	return result
}

const loadClients = 16

func offeredWorkload(seed uint64, workload string, count int) ([]simenv.Request, string, int) {
	cdf := cdfZipfian(128)
	random := seed ^ 0xa80c93f305ea84b1
	digest := sha256.New()
	requests := make([]simenv.Request, 0, count)
	writes := 0
	for i := 0; i < count; i++ {
		pick := float64(draw(&random)>>11) / (1 << 53)
		rank := sort.SearchFloat64s(cdf, pick)
		key := fmt.Sprintf("metric-%03d", (rank*73+19)%128)
		readPercent := uint64(50)
		if workload == "B" {
			readPercent = 95
		}
		op, kind, value := "put", "write", int64(i+1)
		if draw(&random)%100 < readPercent {
			op, kind, value = "get", "read", 0
		} else {
			writes++
			if workload == "F" {
				op, value = "add", 1
			}
		}
		request := askRequest(fmt.Sprintf("load-%d", i), kind, "Telemetry", keyOp(op, key, value))
		request.Group = 1
		requests = append(requests, request)
		fmt.Fprintf(digest, "%d/%s/%s/%d\n", i, key, op, value)
	}
	return requests, hex.EncodeToString(digest.Sum(nil)), writes
}

func Load(pool *WorkerPool, seed uint64, workload string, count int, slow bool, profiles string) LoadResult {
	if workload == "W" {
		return retainStorage(pool, seed, count)
	}
	peers := []uint64{1, 2, 3}
	lab := New(seed, peers, makeRegions(false), pool, false)
	for _, id := range peers {
		lab.Start(id, 2)
	}
	lab.Advance(2500)
	requests, workloadSHA, offeredWrites := offeredWorkload(seed, workload, count)
	result := LoadResult{Workload: workload, Requested: count, WorkloadSHA256: workloadSHA,
		OfferedWrites: offeredWrites, Clients: loadClients}
	ledger := make(map[string]int64, 128)
	// Preload all hot keys so an explicit snapshot at the start of a wave
	// represents an existing version, including values still equal to zero.
	for i := 0; i < 128; i += 32 {
		operations := make([]simenv.Operation, 0, 32)
		for j := i; j < i+32; j++ {
			operations = append(operations, keyOp("put", fmt.Sprintf("metric-%03d", j), 0))
		}
		request := askRequest(fmt.Sprintf("preload-%d", i), "write", "Telemetry", operations...)
		reply := command(lab, 0, 1, request, 1700)
		if reply.Status != "ok" || len(reply.Values) != len(operations) {
			result.Error = "workload preload did not commit"
			return result
		}
		for j, value := range reply.Values {
			if value.Key != operations[j].Key || value.Value != 0 {
				result.Error = "workload preload returned different values"
				return result
			}
			ledger[value.Key] = value.Value
		}
	}
	lab.History = lab.History[:0]
	if leader := lab.Leader(1); slow && leader > 0 {
		lab.Device(leader%3+1, 100, 0, 0)
	}
	if profiles != "" {
		if err := pool.Profile(true, profiles); err != nil {
			result.Error = err.Error()
			return result
		}
	}
	diskStart := lab.DiskBytes
	var real, virtual []int64
	startedCalls := make(map[uint64]time.Time, loadClients)
	lab.onReply = func(call *History) {
		real = append(real, time.Since(startedCalls[call.Request.Call]).Nanoseconds())
		virtual = append(virtual, call.End-call.Begin)
	}
	startMetrics, startObserved := pool.Metrics()
	begin := time.Now()
	for start := 0; start < count && lab.Fail == nil; start += loadClients {
		if leader := lab.Leader(1); leader == 0 {
			lab.Advance(lab.Now + 800)
		}
		leader := lab.Leader(1)
		if leader == 0 {
			result.Error = "workload cannot find a writable leader"
			break
		}
		end := min(start+loadClients, count)
		watermark := lab.View(leader, 1).Applied
		wave := make([]*History, 0, end-start)
		for _, req := range requests[start:end] {
			req.At = watermark
			startedCalls[lab.callID+1] = time.Now()
			wave = append(wave, lab.Invoke(leader, req))
		}
		deadline := lab.Now + 1700
		for _, call := range wave {
			lab.Await(call, deadline)
			if call.Expired {
				real = append(real, time.Since(startedCalls[call.Request.Call]).Nanoseconds())
				virtual = append(virtual, lab.Now-call.Begin)
			}
			delete(startedCalls, call.Request.Call)
		}
		verifyLoadWave(&result, wave, ledger)
		lab.Advance(lab.Now + 100)
		lab.History = lab.History[:0]
	}
	result.WallSeconds = time.Since(begin).Seconds()
	lab.Advance(lab.Now + 500)
	if profiles != "" {
		if err := pool.Profile(false, profiles); err != nil {
			result.Error = err.Error()
		}
	}
	if result.WallSeconds > 0 {
		result.QPS = float64(result.Verified) / result.WallSeconds
	}
	if len(real) > 0 {
		sort.Slice(real, func(i, j int) bool { return real[i] < real[j] })
		sort.Slice(virtual, func(i, j int) bool { return virtual[i] < virtual[j] })
		at := (len(real)*99+99)/100 - 1
		result.P99MS, result.VirtualP99 = float64(real[at])/1e6, virtual[at]
	}
	leader := lab.Leader(1)
	result.PostKS, result.Error = verifyLoadState(lab, leader, ledger, result.Error)
	if leader != 0 {
		result.DiskLive = len(lab.Image(leader, 1))
	}
	result.DiskBytes, result.Iterations = lab.DiskBytes-diskStart, lab.Events
	if final, measured := pool.Metrics(); measured {
		result.PeakRSS = final.PeakRSS
		if startObserved {
			cpu := max(0, final.CPUSeconds-startMetrics.CPUSeconds)
			result.CPUCoreSeconds = &cpu
		}
	}
	if lab.Fail != nil {
		result.Error = lab.Fail.Error()
	}
	return result
}

func verifyLoadWave(result *LoadResult, wave []*History, ledger map[string]int64) {
	var updates []*History
	for _, call := range wave {
		reply := call.Reply
		if reply.Status != "ok" {
			continue
		}
		result.Successful++
		op := call.Request.Ops[0]
		if op.Kind != "get" {
			updates = append(updates, call)
		} else if len(reply.Values) == 1 && reply.Values[0].Key == op.Key && reply.Values[0].Value == ledger[op.Key] {
			result.Verified++
		}
	}
	sort.SliceStable(updates, func(i, j int) bool { return updates[i].Reply.Index < updates[j].Reply.Index })
	for _, update := range updates {
		op, reply := update.Request.Ops[0], update.Reply
		next := op.Value
		if op.Kind == "add" {
			next += ledger[op.Key]
		}
		if len(reply.Values) == 1 && reply.Values[0].Key == op.Key && reply.Values[0].Value == next {
			result.Verified++
			result.VerifiedWrites++
			result.LogicalBytes += uint64(len(op.Key) + 8)
		}
		ledger[op.Key] = next
	}
}

func verifyLoadState(lab *Lab, leader uint64, ledger map[string]int64, status string) (int, string) {
	if status != "" {
		return 0, status
	}
	if leader == 0 {
		return 0, "no elected leader at the workload state check"
	}
	expected := make(map[string]int64, len(ledger))
	for key, value := range ledger {
		expected[store.Namespace("Telemetry", key)] = value
	}
	for _, state := range lab.Inspect(leader) {
		if state.Group != 1 {
			continue
		}
		seen := make(map[string]bool, len(state.Values))
		for _, value := range state.Values {
			want, known := expected[value.Key]
			if !known || seen[value.Key] || want != value.Value {
				return len(seen), "persistent workload state differs from acknowledged updates"
			}
			seen[value.Key] = true
		}
		if len(seen) != len(expected) {
			return len(seen), "persistent workload state misses an acknowledged key"
		}
		return len(seen), ""
	}
	return 0, "the workload leader did not expose a persistent region"
}

func retainStorage(pool *WorkerPool, seed uint64, count int) LoadResult {
	peers := []uint64{1, 2, 3}
	lab := New(seed, peers, makeRegions(false), pool, false)
	for _, id := range peers {
		lab.Start(id, 2)
	}
	lab.Advance(2500)
	result := LoadResult{Workload: "W", Requested: count, OfferedWrites: count, Clients: 1}
	ledger := make(map[string]int64)
	startMetrics, startObserved := pool.Metrics()
	var midMetrics simenv.ProcessMetrics
	var midObserved bool
	started := time.Now()
	const batchSize = 32
	for first := 0; first < count && lab.Fail == nil; first += batchSize {
		end := min(first+batchSize, count)
		var ops []simenv.Operation
		for i := first; i < end; i++ {
			ops = append(ops, keyOp("put", fmt.Sprintf("metric-%03d", i%128), int64(i+1)))
		}
		req := askRequest(fmt.Sprintf("archive-%d", first), "write", "Telemetry", ops...)
		req.At = lab.View(lab.Leader(1), 1).Applied
		got := command(lab, 0, 1, req, 1800)
		if got.Status == "ok" && len(got.Values) == len(ops) {
			result.Successful += len(ops)
			for i, op := range ops {
				if got.Values[i].Key == op.Key && got.Values[i].Value == op.Value {
					result.Verified++
					result.VerifiedWrites++
				}
				ledger[op.Key] = op.Value
				result.LogicalBytes += uint64(len(op.Key) + 8)
			}
		}
		lab.History = lab.History[:0]
		if first < count/2 && end >= count/2 {
			midMetrics, midObserved = pool.Metrics()
		}
	}
	lab.Advance(lab.Now + 400)
	result.WallSeconds = time.Since(started).Seconds()
	if result.WallSeconds > 0 {
		result.QPS = float64(result.Verified) / result.WallSeconds
	}
	leader := lab.Leader(1)
	result.PostKS, result.Error = verifyLoadState(lab, leader, ledger, result.Error)
	if leader != 0 {
		result.DiskLive = len(lab.Image(leader, 1))
	}
	if end, observed := pool.Metrics(); observed && midObserved && midMetrics.ResidentRSS > 0 {
		growth := max(0, float64(end.ResidentRSS)/float64(midMetrics.ResidentRSS)-1)
		result.RSSGrowth = &growth
	}
	if result.Error == "" && result.VerifiedWrites == count {
		for _, id := range peers {
			lab.PowerCut(id, false)
		}
		for _, id := range peers {
			lab.Start(id, 2)
		}
		lab.Advance(lab.Now + 3200)
		last, problem := verifyLoadState(lab, lab.Leader(1), ledger, "")
		result.Recovered = problem == "" && last == result.PostKS
		if problem != "" {
			result.Error = problem
		}
	}
	result.DiskBytes, result.Iterations = lab.DiskBytes, lab.Events
	if final, measured := pool.Metrics(); measured {
		result.PeakRSS = final.PeakRSS
		if startObserved {
			cpu := max(0, final.CPUSeconds-startMetrics.CPUSeconds)
			result.CPUCoreSeconds = &cpu
		}
	}
	if lab.Fail != nil {
		result.Error = lab.Fail.Error()
	}
	return result
}
