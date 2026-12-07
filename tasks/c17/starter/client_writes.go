package node

import (
	"faultforge/store"
)

func (g *group) replicationCaughtUp(index uint64) bool {
	if !g.isLeader() {
		return false
	}
	peers := g.raft.Status().Progress
	for _, info := range peers {
		if info.Match < index {
			return false
		}
	}
	return len(peers) > 0
}

func (n *Node) flushClientWrites(g *group) {
	for _, call := range store.SortedKeys(g.waitingWrites) {
		outcome := g.waitingWrites[call]
		if g.replicationCaughtUp(outcome.Index) {
			n.complete(g, call, outcome, "")
			delete(g.waitingWrites, call)
		}
	}
}
