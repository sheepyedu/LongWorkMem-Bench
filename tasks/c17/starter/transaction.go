package node

import (
	"encoding/json"

	"faultforge/simenv"
	"faultforge/store"
)

type command struct {
	Kind    string
	Origin  uint64
	Request simenv.Request
}

type coordinatorAck struct{}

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
	switch cmd.Kind {
	case "write":
		return g.store.Mutate(index, cmd.Request)
	default:
		return store.Outcome{Status: "not-supported"}
	}
}

func (n *Node) applied(g *group, cmd command, out store.Outcome) {
	if cmd.Origin == n.id && cmd.Request.Call != 0 {
		n.complete(g, cmd.Request.Call, out, "")
	}
}

func (n *Node) beginTransaction(g *group, req simenv.Request) {
	n.complete(g, req.Call, store.Outcome{Status: "not-supported"}, "")
}

func (n *Node) driveTransactions(g *group) {}

func (n *Node) txnMessage(g *group, message simenv.Envelope) {}
