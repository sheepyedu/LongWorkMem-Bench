package node

import (
	"encoding/json"
	"sort"

	"faultforge/simenv"
	"faultforge/store"
)

type command struct {
	Kind    string             `json:"kind"`
	Origin  uint64             `json:"origin,omitempty"`
	Request simenv.Request     `json:"request"`
	Txn     store.Transaction  `json:"transaction"`
	Ops     []simenv.Operation `json:"ops,omitempty"`
	Split   *splitState        `json:"split,omitempty"`
}

func (c command) tenant() string {
	if c.Txn.Tenant != "" {
		return c.Txn.Tenant
	}
	return c.Request.Tenant
}

func (n *Node) propose(g *group, cmd command) bool {
	data, err := json.Marshal(cmd)
	if err == nil {
		err = g.raft.Propose(data)
	}
	if err != nil && cmd.Request.Call != 0 {
		n.complete(g, cmd.Request.Call, store.Outcome{Status: "busy"}, "")
	}
	return err == nil
}

func (g *group) applyCommand(index uint64, cmd command) store.Outcome {
	tx := cmd.Txn
	key := store.Namespace(tx.Tenant, tx.ID)
	switch cmd.Kind {
	case "write":
		if g.store.Fence != nil && blocks(g.store.Fence, cmd.Request.Ops) {
			return store.Outcome{Status: "busy"}
		}
		return g.store.Mutate(index, cmd.Request)
	case "begin":
		if old, exists := g.store.Txns[key]; exists {
			if old.Digest != tx.Digest {
				return store.Outcome{Status: "id-conflict"}
			}
			return old.Outcome
		}
		g.store.Txns[key] = tx
	case "prepare":
		if g.store.Fence != nil && blocks(g.store.Fence, cmd.Ops) {
			return store.Outcome{Status: "busy"}
		}
		return g.store.Prepare(index, tx, cmd.Ops)
	case "decide":
		old, exists := g.store.Txns[key]
		if exists && old.Digest == tx.Digest && old.Decision == "" {
			old.Decision, old.Outcome = tx.Decision, tx.Outcome
			g.store.Txns[key] = old
		}
	case "resolve":
		return g.store.Resolve(index, tx)
	case "finalize":
		old, exists := g.store.Txns[key]
		if exists && old.Digest == tx.Digest && old.Decision != "" {
			old.Finalized, old.Outcome.Index = true, index
			g.store.Txns[key] = old
		}
	default:
		return g.applySplit(index, cmd)
	}
	return store.Outcome{Status: "ok", Index: index}
}

func (n *Node) beginTransaction(g *group, req simenv.Request) {
	if g.spec.ID != 1 || len(req.Ops) == 0 {
		n.complete(g, req.Call, store.Outcome{Status: "invalid"}, "")
		return
	}
	key := store.Namespace(req.Tenant, req.ID)
	digest := store.KeyDigest(req)
	if tx, exists := g.store.Txns[key]; exists {
		if tx.Digest != digest {
			n.complete(g, req.Call, store.Outcome{Status: "id-conflict"}, "")
		} else if tx.Finalized {
			n.complete(g, req.Call, tx.Outcome, "")
		}
		return
	}
	if g.store.Split != nil && blocks(g.store.Split, req.Ops) {
		n.complete(g, req.Call, store.Outcome{Status: "busy"}, "")
		return
	}
	groups := make(map[uint64][]simenv.Operation)
	for _, op := range req.Ops {
		id := n.route(op.Key)
		groups[id] = append(groups[id], op)
	}
	tx := store.Transaction{ID: req.ID, Tenant: req.Tenant, Digest: digest, Ops: req.Ops}
	for _, id := range store.SortedKeys(groups) {
		tx.Participants = append(tx.Participants, store.Participant{Group: id, Ops: groups[id]})
	}
	n.propose(g, command{Kind: "begin", Origin: n.id, Request: req, Txn: tx})
}

type coordinatorAck struct {
	ID     string        `json:"id"`
	Tenant string        `json:"tenant"`
	Digest string        `json:"digest"`
	Phase  string        `json:"phase"`
	Group  uint64        `json:"group"`
	Out    store.Outcome `json:"outcome"`
}

func (n *Node) applied(g *group, cmd command, out store.Outcome) {
	switch cmd.Kind {
	case "write":
		if cmd.Origin == n.id {
			n.complete(g, cmd.Request.Call, out, "")
		}
	case "prepare", "resolve":
		if g.isLeader() {
			n.sendAck(g, cmd, out)
		}
	case "begin":
		if cmd.Origin == n.id && out.Status == "id-conflict" {
			n.complete(g, cmd.Request.Call, out, "")
		}
	case "finalize":
		key := store.Namespace(cmd.Txn.Tenant, cmd.Txn.ID)
		tx := g.store.Txns[key]
		delete(g.ackProgress, key)
		delete(g.lastSend, key)
		for _, call := range store.SortedKeys(g.requests) {
			req := g.requests[call]
			if req.Kind == "txn" && req.ID == tx.ID && req.Tenant == tx.Tenant && store.KeyDigest(req) == tx.Digest {
				n.complete(g, call, tx.Outcome, "")
			}
		}
	case "decide":
		key := store.Namespace(cmd.Txn.Tenant, cmd.Txn.ID)
		delete(g.ackProgress, key)
		delete(g.lastSend, key)
	default:
		n.splitApplied(g, cmd)
	}
}

func (n *Node) sendAck(g *group, cmd command, out store.Outcome) {
	ack := coordinatorAck{
		ID: cmd.Txn.ID, Tenant: cmd.Txn.Tenant, Digest: cmd.Txn.Digest,
		Group: g.spec.ID, Phase: cmd.Kind, Out: out,
	}
	data, _ := json.Marshal(ack)
	n.sendGroup(1, "txn-ack", data)
}

func (n *Node) sendGroup(id uint64, kind string, data []byte) {
	if g := n.groups[id]; g != nil && !g.corrupt {
		if lead := g.raft.BasicStatus().Lead; lead != 0 {
			n.send(lead, id, kind, data)
			return
		}
	}
	for _, peer := range n.peers {
		n.send(peer, id, kind, data)
	}
}

func (n *Node) txnMessage(g *group, message simenv.Envelope) {
	if !g.isLeader() {
		return
	}
	if message.Kind == "txn-ack" && g.spec.ID == 1 {
		var ack coordinatorAck
		if json.Unmarshal(message.Body, &ack) != nil {
			return
		}
		key := store.Namespace(ack.Tenant, ack.ID)
		tx, exists := g.store.Txns[key]
		if !exists || tx.Digest != ack.Digest || tx.Finalized ||
			(tx.Decision == "" && ack.Phase != "prepare") || (tx.Decision != "" && ack.Phase != "resolve") {
			return
		}
		known := false
		for _, participant := range tx.Participants {
			known = known || participant.Group == ack.Group
		}
		if !known {
			return
		}
		if g.ackProgress[key] == nil {
			g.ackProgress[key] = make(map[uint64]coordinatorAck)
		}
		g.ackProgress[key][ack.Group] = ack
		n.decideTransaction(g, key, tx)
		return
	}
	var cmd command
	if json.Unmarshal(message.Body, &cmd) != nil {
		return
	}
	key := store.Namespace(cmd.Txn.Tenant, cmd.Txn.ID)
	switch message.Kind {
	case "txn-prepare":
		cmd.Kind = "prepare"
		if known, ok := g.store.Intents[key]; ok && known.Outcome.Digest == cmd.Txn.Digest {
			result := known.Outcome
			if known.Decision == "abort" {
				result.Status = "conflict"
			}
			n.sendAck(g, cmd, result)
			return
		}
	case "txn-resolve":
		cmd.Kind = "resolve"
		if known, ok := g.store.Intents[key]; ok && known.Decision == cmd.Txn.Decision {
			n.sendAck(g, cmd, store.Outcome{Status: "ok"})
			return
		}
	default:
		return
	}
	lock := cmd.Kind + "\x00" + key
	if sent, exists := g.lastSend[lock]; exists && n.now.MonoMS-sent < 300 {
		return
	}
	g.lastSend[lock] = n.now.MonoMS
	n.propose(g, cmd)
}

func (n *Node) driveTransactions(g *group) {
	if g.spec.ID != 1 || n.ticks%2 != 0 {
		return
	}
	for _, key := range store.SortedKeys(g.store.Txns) {
		tx := g.store.Txns[key]
		if tx.Finalized {
			continue
		}
		n.decideTransaction(g, key, tx)
		if sent, exists := g.lastSend[key]; exists && n.now.MonoMS-sent < 400 {
			continue
		}
		g.lastSend[key] = n.now.MonoMS
		phase := "prepare"
		if tx.Decision != "" {
			phase = "resolve"
		}
		for _, part := range tx.Participants {
			ack := g.ackProgress[key][part.Group]
			if ack.Phase == phase && ack.Out.Status == "ok" {
				continue
			}
			data, _ := json.Marshal(command{Kind: phase, Txn: tx, Ops: part.Ops})
			n.sendGroup(part.Group, "txn-"+phase, data)
		}
	}
}

func (n *Node) decideTransaction(g *group, key string, tx store.Transaction) {
	progress := g.ackProgress[key]
	if tx.Decision != "" {
		for _, part := range tx.Participants {
			if ack := progress[part.Group]; ack.Phase != "resolve" || ack.Out.Status != "ok" {
				return
			}
		}
		n.proposeOnce(g, "finish:"+key, command{Kind: "finalize", Txn: tx})
		return
	}
	for _, part := range tx.Participants {
		if ack := progress[part.Group]; ack.Phase == "prepare" && ack.Out.Status != "ok" {
			tx.Decision = "abort"
			tx.Outcome = store.Outcome{Status: "conflict"}
			n.proposeOnce(g, "decide:"+key, command{Kind: "decide", Txn: tx})
			return
		}
	}
	for _, part := range tx.Participants {
		if ack := progress[part.Group]; ack.Phase != "prepare" || ack.Out.Status != "ok" {
			return
		}
	}
	tx.Decision = "commit"
	tx.Outcome.Status = "ok"
	// Return exactly one value per operation in the client's original order.
	values := make(map[string][]simenv.Value)
	for _, part := range tx.Participants {
		for _, value := range progress[part.Group].Out.Values {
			values[value.Key] = append(values[value.Key], value)
		}
	}
	for _, op := range tx.Ops {
		list := values[op.Key]
		if len(list) != 0 {
			tx.Outcome.Values = append(tx.Outcome.Values, list[0])
			values[op.Key] = list[1:]
		}
	}
	n.proposeOnce(g, "decide:"+key, command{Kind: "decide", Txn: tx})
}

func (n *Node) proposeOnce(g *group, key string, cmd command) {
	if last, exists := g.lastSend[key]; exists && n.now.MonoMS-last < 400 {
		return
	}
	if n.propose(g, cmd) {
		g.lastSend[key] = n.now.MonoMS
	}
}

func sortedRegions(regions []simenv.Region) {
	sort.Slice(regions, func(i, j int) bool { return regions[i].Start < regions[j].Start })
}
