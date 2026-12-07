package node

import (
	"errors"

	"faultforge/simenv"
)

type recoveryVote struct{}

func (n *Node) requestRecovery(g *group) {}

func (n *Node) recoverMessage(g *group, msg simenv.Envelope) error {
	return nil
}

func (n *Node) replaceGroup(old *group) error {
	return errors.New("the starter has no replica recovery path")
}
