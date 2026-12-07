package rig

import (
	"container/heap"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"hash"
	"sort"

	"faultforge/simenv"
)

type Trace struct {
	At     int64  `json:"at"`
	Order  uint64 `json:"order"`
	Kind   string `json:"kind"`
	From   uint64 `json:"from,omitempty"`
	To     uint64 `json:"to,omitempty"`
	Group  uint64 `json:"group,omitempty"`
	Call   uint64 `json:"call,omitempty"`
	Wire   uint8  `json:"wire,omitempty"`
	Bytes  int    `json:"bytes,omitempty"`
	Status string `json:"status,omitempty"`
	Detail string `json:"detail,omitempty"`
}

type History struct {
	Request  simenv.Request `json:"request"`
	Node     uint64         `json:"node"`
	Invoke   int64          `json:"invoke"`
	Complete int64          `json:"complete,omitempty"`
	Begin    int64          `json:"begin_ms"`
	End      int64          `json:"end_ms,omitempty"`
	Reply    simenv.Reply   `json:"reply"`
	Expired  bool           `json:"expired,omitempty"`
}

type device struct {
	cached  []byte
	durable []byte
	visible bool
}

type replica struct {
	worker     Worker
	active     bool
	wire       uint8
	epoch      uint64
	paused     bool
	offset     int64
	uncertain  int64
	diskDelay  int64
	diskLimit  int
	memoryCap  int
	disk       map[uint64]*device
	views      []simenv.GroupView
	lastTicket uint64
}

type scheduled struct {
	due     int64
	order   uint64
	epoch   uint64
	node    uint64
	message *simenv.Envelope
	write   *simenv.DiskWrite
	tick    bool
}

type agenda []scheduled

func (a agenda) Len() int { return len(a) }
func (a agenda) Less(i, j int) bool {
	if a[i].due == a[j].due {
		return a[i].order < a[j].order
	}
	return a[i].due < a[j].due
}
func (a agenda) Swap(i, j int)       { a[i], a[j] = a[j], a[i] }
func (a *agenda) Push(v interface{}) { *a = append(*a, v.(scheduled)) }
func (a *agenda) Pop() interface{} {
	last := len(*a) - 1
	value := (*a)[last]
	(*a)[last] = scheduled{}
	*a = (*a)[:last]
	return value
}

type Lab struct {
	Tears       uint64
	BitFlips    uint64
	DeviceFault map[string]int
	Now         int64
	Pool        *WorkerPool
	Regions     []simenv.Region
	Peers       []uint64
	Policy      uint8
	History     []*History
	Rows        []Trace
	DiskBytes   uint64
	Syncs       uint64
	Sends       uint64
	Events      uint64
	ToV2        uint64
	ToV1        uint64
	Fail        error

	onReply     func(*History)
	keepTrace   bool
	traceDigest hash.Hash
	nodes       map[uint64]*replica
	pending     map[uint64]*History
	blocked     map[[2]uint64]bool
	queue       agenda
	scheduleID  uint64
	traceID     uint64
	callID      uint64
	random      uint64
	LossPct     uint64
	Duplicate   bool
}

func New(seed uint64, peers []uint64, regions []simenv.Region, pool *WorkerPool, trace bool) *Lab {
	lab := &Lab{
		Pool: pool, Peers: append([]uint64(nil), peers...), Regions: regions, Policy: 6,
		traceDigest: sha256.New(), DeviceFault: make(map[string]int), keepTrace: trace, random: seed,
		nodes: make(map[uint64]*replica), pending: make(map[uint64]*History), blocked: make(map[[2]uint64]bool),
	}
	for _, p := range peers {
		lab.nodes[p] = &replica{disk: make(map[uint64]*device), diskDelay: 2}
	}
	lab.push(scheduled{due: 100, tick: true})
	return lab
}

func draw(source *uint64) uint64 {
	*source += 0x9e3779b97f4a7c15
	value := *source
	value = (value ^ (value >> 30)) * 0xbf58476d1ce4e5b9
	value = (value ^ (value >> 27)) * 0x94d049bb133111eb
	return value ^ (value >> 31)
}

func (lab *Lab) draw() uint64 { return draw(&lab.random) }

func (lab *Lab) Event(row Trace) {
	lab.traceID++
	row.At, row.Order = lab.Now, lab.traceID
	data, _ := json.Marshal(row)
	lab.traceDigest.Write(data)
	lab.traceDigest.Write([]byte{'\n'})
	if lab.keepTrace {
		lab.Rows = append(lab.Rows, row)
	}
}

func (lab *Lab) Digest() string { return hex.EncodeToString(lab.traceDigest.Sum(nil)) }

func (lab *Lab) push(event scheduled) {
	lab.scheduleID++
	event.order = lab.scheduleID
	heap.Push(&lab.queue, event)
}

func (lab *Lab) clock(replica *replica) simenv.Clock {
	return simenv.Clock{
		MonoMS: lab.Now, WallMS: 1000000 + lab.Now + replica.offset, UncertaintyMS: replica.uncertain,
	}
}

func (lab *Lab) Image(id, group uint64) []byte {
	r := lab.nodes[id]
	if d := r.disk[group]; d != nil && d.visible {
		return append([]byte(nil), d.durable...)
	}
	return nil
}

func (lab *Lab) SetImage(id, group uint64, data []byte) {
	durable := append([]byte(nil), data...)
	lab.nodes[id].disk[group] = &device{cached: durable, durable: durable, visible: len(data) > 0}
}

func (lab *Lab) Start(id uint64, wire uint8) {
	r := lab.nodes[id]
	if lab.Fail != nil || r == nil {
		return
	}
	worker, err := lab.Pool.Get(id, wire)
	if err != nil {
		lab.Fail = err
		return
	}
	r.epoch++
	r.worker, r.wire, r.active, r.paused, r.lastTicket = worker, wire, true, false, 0
	boot := simenv.Boot{Node: id, Protocol: wire, Epoch: lab.Policy, Peers: lab.Peers, Regions: lab.Regions}
	var groups []uint64
	for group := range r.disk {
		groups = append(groups, group)
	}
	sort.Slice(groups, func(i, j int) bool { return groups[i] < groups[j] })
	for _, group := range groups {
		if data := lab.Image(id, group); len(data) != 0 {
			boot.Images = append(boot.Images, simenv.Image{Group: group, Bytes: data})
		}
	}
	lab.Event(Trace{Kind: "boot", To: id, Wire: wire})
	lab.step(id, simenv.Event{Kind: "boot", Boot: &boot})
}

func (lab *Lab) PowerCut(id uint64, tear bool) {
	r := lab.nodes[id]
	lab.Event(Trace{Kind: "power-cut", To: id})
	if tear {
		var earliest *scheduled
		for i := range lab.queue {
			event := &lab.queue[i]
			if event.node == id && event.epoch == r.epoch && event.write != nil &&
				(earliest == nil || event.due < earliest.due || (event.due == earliest.due && event.order < earliest.order)) {
				earliest = event
			}
		}
		if earliest != nil {
			write := earliest.write
			if d := r.disk[write.Group]; d != nil && d.visible && !write.Replace && len(write.Frame) > 12 {
				count := 8 + int(lab.draw()%uint64(min(4096, len(write.Frame))-9))
				lab.Tears++
				d.durable = append(d.durable[:len(d.durable):len(d.durable)], write.Frame[:count]...)
				lab.Event(Trace{Kind: "torn-prefix", To: id, Group: write.Group, Bytes: count})
			}
		}
	}
	for _, d := range r.disk {
		if d.visible {
			d.cached = d.durable[:len(d.durable):len(d.durable)]
		} else {
			d.cached, d.durable = nil, nil
		}
	}
	r.active, r.views = false, nil
	r.epoch++
}

func (lab *Lab) Flip(id, group uint64) bool {
	d := lab.nodes[id].disk[group]
	if d == nil || !d.visible || len(d.durable) < 24 {
		return false
	}
	copy := append([]byte(nil), d.durable...)
	index := 16 + int(lab.draw()%uint64(len(copy)-16))
	copy[index] ^= 1 << uint(lab.draw()%8)
	d.durable, d.cached = copy, copy
	lab.BitFlips++
	lab.Event(Trace{Kind: "bit-flip", To: id, Group: group, Bytes: index})
	return true
}

func (lab *Lab) Link(from, to uint64, open bool) {
	lab.blocked[[2]uint64{from, to}] = !open
	lab.Event(Trace{Kind: "link", From: from, To: to, Status: fmt.Sprint(open)})
}

func (lab *Lab) Pause(id uint64, paused bool) {
	lab.nodes[id].paused = paused
	lab.Event(Trace{Kind: "pause", To: id, Status: fmt.Sprint(paused)})
}

func (lab *Lab) Skew(id uint64, offset int64) {
	r := lab.nodes[id]
	r.offset, r.uncertain = offset, offset
	if r.uncertain < 0 {
		r.uncertain = -r.uncertain
	}
	lab.Event(Trace{Kind: "clock-offset", To: id, Detail: fmt.Sprint(offset)})
}

func (lab *Lab) Device(id uint64, delay int64, capacity, memory int) {
	r := lab.nodes[id]
	r.diskDelay, r.diskLimit, r.memoryCap = delay, capacity, memory
	lab.Event(Trace{Kind: "device", To: id, Detail: fmt.Sprintf("%d/%d/%d", delay, capacity, memory)})
}

func (lab *Lab) step(id uint64, event simenv.Event) simenv.Output {
	if lab.Fail != nil {
		return simenv.Output{}
	}
	r := lab.nodes[id]
	if r == nil || !r.active || r.paused {
		return simenv.Output{}
	}
	event.Clock = lab.clock(r)
	out, err := r.worker.Step(event)
	lab.Events++
	if err != nil || out.Error != "" {
		lab.Fail = fmt.Errorf("replica %d %s at %d: %v %s", id, event.Kind, lab.Now, err, out.Error)
		return out
	}
	if out.System != nil || len(out.CPUProfile) != 0 || len(out.LockProfile) != 0 {
		lab.Fail = errors.New("unexpected process counters in a candidate action response")
		return out
	}
	r.views = out.Groups
	if len(out.Actions) > 10000 {
		lab.Fail = errors.New("too many actions in one node step")
		return out
	}
	for _, action := range out.Actions {
		switch {
		case action.Send != nil && action.Write == nil && action.Reply == nil:
			message := action.Send
			if message.From != id || lab.nodes[message.To] == nil || message.Wire < 1 || message.Wire > r.wire {
				lab.Fail = fmt.Errorf("replica %d sent an invalid transport envelope", id)
				return out
			}
			lab.Sends++
			lab.Event(Trace{Kind: "send", From: id, To: message.To, Group: message.Group,
				Wire: message.Wire, Bytes: len(message.Body), Detail: message.Kind})
			if lab.blocked[[2]uint64{id, message.To}] || lab.draw()%100 < lab.LossPct {
				lab.Event(Trace{Kind: "drop", From: id, To: message.To, Group: message.Group, Detail: message.Kind})
				continue
			}
			due := lab.Now + 1 + int64(lab.draw()%9)
			lab.push(scheduled{due: due, node: message.To, epoch: lab.nodes[message.To].epoch, message: message})
			if lab.Duplicate && lab.draw()%5 == 0 {
				lab.push(scheduled{due: due + 2, node: message.To, epoch: lab.nodes[message.To].epoch, message: message})
			}
		case action.Write != nil && action.Send == nil && action.Reply == nil:
			w := action.Write
			if w.Ticket <= r.lastTicket || w.Group == 0 || len(w.Frame) == 0 || len(w.Frame) > 40*1024*1024 {
				lab.Fail = fmt.Errorf("replica %d requested an invalid disk operation", id)
				return out
			}
			r.lastTicket = w.Ticket
			lab.Event(Trace{Kind: "write", To: id, Group: w.Group, Bytes: len(w.Frame),
				Detail: fmt.Sprintf("sync=%t dir=%t replace=%t", w.Sync, w.Directory, w.Replace)})
			lab.push(scheduled{due: lab.Now + r.diskDelay, node: id, epoch: r.epoch, write: w})
		case action.Reply != nil && action.Send == nil && action.Write == nil:
			reply := action.Reply
			observed := lab.pending[reply.Call]
			if observed == nil || observed.Expired {
				continue
			}
			if observed.Node != id {
				lab.Fail = fmt.Errorf("replica %d replied to another replica's call", id)
				return out
			}
			lab.Event(Trace{Kind: "return", From: id, Call: reply.Call, Status: reply.Status, Detail: reply.ReadPath})
			observed.Reply, observed.Complete, observed.End = *reply, int64(lab.traceID), lab.Now
			delete(lab.pending, reply.Call)
			if lab.onReply != nil {
				lab.onReply(observed)
			}
		default:
			lab.Fail = errors.New("action must describe exactly one I/O operation")
			return out
		}
	}
	return out
}

func (lab *Lab) completeWrite(event scheduled) {
	r := lab.nodes[event.node]
	w := event.write
	result := simenv.DiskResult{Group: w.Group, Ticket: w.Ticket}
	d := r.disk[w.Group]
	if d == nil {
		d = &device{}
		r.disk[w.Group] = d
	}
	size := len(w.Frame)
	if !w.Replace {
		size += len(d.cached)
	}
	switch {
	case r.diskLimit > 0 && size > r.diskLimit:
		result.Error = "ENOSPC"
	case r.memoryCap > 0 && len(w.Frame) > r.memoryCap:
		result.Error = "ENOMEM"
	default:
		if w.Replace {
			d.cached = append([]byte(nil), w.Frame...)
		} else {
			d.cached = append(d.cached, w.Frame...)
		}
		lab.DiskBytes += uint64(len(w.Frame))
		if w.Sync {
			lab.Syncs++
			d.durable = d.cached
		}
		d.visible = d.visible || w.Directory
	}
	if result.Error != "" {
		lab.DeviceFault[result.Error]++
	}
	lab.Event(Trace{Kind: "disk-complete", To: event.node, Group: w.Group, Status: result.Error, Bytes: len(w.Frame)})
	lab.step(event.node, simenv.Event{Kind: "disk", Disk: &result})
}

func (lab *Lab) Advance(target int64) {
	for lab.Fail == nil && len(lab.queue) > 0 && lab.queue[0].due <= target {
		event := heap.Pop(&lab.queue).(scheduled)
		lab.Now = event.due
		if event.tick {
			for _, id := range lab.Peers {
				lab.step(id, simenv.Event{Kind: "tick"})
			}
			lab.push(scheduled{due: lab.Now + 100, tick: true})
			continue
		}
		r := lab.nodes[event.node]
		if !r.active || event.epoch != r.epoch {
			continue
		}
		if r.paused && event.write != nil {
			event.due = lab.Now + 100
			lab.push(event)
			continue
		}
		if r.paused {
			continue
		}
		if event.message != nil {
			if event.message.Kind == "raft" {
				if event.message.Wire == 1 {
					lab.ToV1++
				} else {
					lab.ToV2++
				}
			}
			lab.observeQuorumReply(event.message)
			lab.step(event.node, simenv.Event{Kind: "network", Message: event.message})
		} else if event.write != nil {
			lab.completeWrite(event)
		}
	}
	if target > lab.Now {
		lab.Now = target
	}
}

func (lab *Lab) Invoke(id uint64, req simenv.Request) *History {
	lab.callID++
	req.Call = lab.callID
	lab.Event(Trace{Kind: "invoke", To: id, Group: req.Group, Call: req.Call, Detail: req.Kind})
	observed := &History{Request: req, Node: id, Begin: lab.Now, Invoke: int64(lab.traceID)}
	lab.pending[req.Call] = observed
	lab.History = append(lab.History, observed)
	lab.step(id, simenv.Event{Kind: "client", Client: &req})
	return observed
}

func (lab *Lab) Await(observed *History, deadline int64) simenv.Reply {
	for observed.Complete == 0 && lab.Now < deadline && lab.Fail == nil {
		at := deadline
		if len(lab.queue) > 0 && lab.queue[0].due < at {
			at = lab.queue[0].due
		}
		lab.Advance(at)
	}
	if observed.Complete == 0 {
		lab.Expire(observed)
		return simenv.Reply{Call: observed.Request.Call, Status: "timeout"}
	}
	return observed.Reply
}

func (lab *Lab) Expire(observed *History) {
	if observed.Complete == 0 && !observed.Expired {
		observed.Expired = true
		lab.Event(Trace{Kind: "timeout", To: observed.Node, Call: observed.Request.Call})
		delete(lab.pending, observed.Request.Call)
	}
}

func (lab *Lab) Leader(group uint64) uint64 {
	var bestTerm, best uint64
	for _, id := range lab.Peers {
		r := lab.nodes[id]
		if !r.active || r.paused {
			continue
		}
		for _, g := range r.views {
			if g.ID == group && g.Leader == id && !g.Recovering && (g.Term > bestTerm || best == 0) {
				bestTerm, best = g.Term, id
			}
		}
	}
	return best
}

func (lab *Lab) View(id, group uint64) simenv.GroupView {
	if lab.nodes[id] == nil {
		return simenv.GroupView{}
	}
	for _, g := range lab.nodes[id].views {
		if g.ID == group {
			return g
		}
	}
	return simenv.GroupView{}
}

func (lab *Lab) Inspect(id uint64) []simenv.Inspection {
	return lab.step(id, simenv.Event{Kind: "inspect"}).State
}
