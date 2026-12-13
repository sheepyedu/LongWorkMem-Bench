package node

import (
	"crypto/sha256"
	"encoding/json"
	"slices"

	"faultforge/simenv"
	"faultforge/store"
	"faultforge/wal"
	pb "go.etcd.io/raft/v3/raftpb"
)

type recoveryVote struct {
	Snapshot pb.Snapshot `json:"snapshot"`
	Term     uint64      `json:"term"`
	Leader   uint64      `json:"leader"`
}

func (n *Node) requestRecovery(g *group) {
	for _, id := range n.peers {
		if id != n.id {
			n.send(id, g.spec.ID, "recover-request", nil)
		}
	}
}

func (n *Node) recoverMessage(g *group, message simenv.Envelope) error {
	if message.Kind == "recover-request" {
		if !g.corrupt && g.applied > 0 {
			snapshot, err := g.snapshot()
			if err != nil {
				return err
			}
			status := g.raft.BasicStatus()
			body, _ := json.Marshal(recoveryVote{Snapshot: snapshot, Term: status.Term, Leader: status.Lead})
			n.send(message.From, g.spec.ID, "recover-state", body)
		}
		return nil
	}
	if !g.corrupt || g.pending != nil {
		return nil
	}
	var vote recoveryVote
	if json.Unmarshal(message.Body, &vote) != nil || vote.Snapshot.Metadata.Index == 0 ||
		vote.Snapshot.Metadata.Index < g.log.HardState.Commit {
		return nil
	}
	if _, err := store.Restore(vote.Snapshot.Data); err != nil {
		return nil
	}
	voters := g.mem.membership.Voters
	if len(voters) == 0 {
		voters = g.spec.Voters
	}
	if !slices.Contains(voters, message.From) && !slices.Contains(g.mem.membership.VotersOutgoing, message.From) {
		return nil
	}
	g.repairs[message.From] = vote
	digest := func(s pb.Snapshot) [32]byte {
		data, _ := json.Marshal(s)
		return sha256.Sum256(data)
	}
	target := digest(vote.Snapshot)
	incoming, outgoing := 0, 0
	best := vote
	for _, id := range store.SortedKeys(g.repairs) {
		other := g.repairs[id]
		if digest(other.Snapshot) != target {
			continue
		}
		if slices.Contains(voters, id) {
			incoming++
		}
		if slices.Contains(g.mem.membership.VotersOutgoing, id) {
			outgoing++
		}
		if other.Term > best.Term {
			best = other
		}
	}
	old := g.mem.membership.VotersOutgoing
	if incoming <= len(voters)/2 || (len(old) != 0 && outgoing <= len(old)/2) {
		return nil
	}
	hard := pb.HardState{Term: best.Term, Vote: best.Leader, Commit: best.Snapshot.Metadata.Index}
	if g.log.HardState.Term >= hard.Term {
		hard.Term, hard.Vote = g.log.HardState.Term, g.log.HardState.Vote
	}
	record := wal.Record{Snapshot: best.Snapshot, HardState: hard}
	return g.persist(n, pendingWrite{record: record, repair: true, replace: true, directory: true, sync: true})
}

func (n *Node) replaceGroup(old *group) error {
	g, err := loadGroup(n.id, old.spec, old.log)
	if err != nil {
		return err
	}
	g.recovery = old.recovery
	if !old.installing {
		g.recovery++
	}
	n.groups[g.spec.ID] = g
	return nil
}
