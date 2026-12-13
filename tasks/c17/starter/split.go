package node

import (
	"faultforge/simenv"
	"faultforge/store"
)

func (n *Node) rangeBlocked(g *group, req simenv.Request) bool {
	for _, op := range req.Ops {
		if (req.Kind == "write" || req.Kind == "read") && n.route(op.Key) != g.spec.ID {
			return true
		}
	}
	return false
}

func (n *Node) beginSplit(g *group, req simenv.Request) {
	n.complete(g, req.Call, store.Outcome{Status:"not-supported"}, "")
}

func (n *Node) driveSplit(g *group) {}
func (n *Node) splitMessage(g *group, msg simenv.Envelope) error { return nil }
func (n *Node) installRegion(msg simenv.Envelope) error { return nil }
