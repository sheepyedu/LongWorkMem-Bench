package wal

import (
	"testing"

	pb "go.etcd.io/raft/v3/raftpb"
)

func TestTornTailAndCompleteFrameCorruptionDiffer(t *testing.T) {
	first, err := Encode(Record{HardState: pb.HardState{Term: 1, Commit: 1},
		Entries: []pb.Entry{{Index: 1, Term: 1, Data: []byte("confirmed")}}}, true)
	if err != nil {
		t.Fatal(err)
	}
	second, err := Encode(Record{HardState: pb.HardState{Term: 1, Commit: 2},
		Entries: []pb.Entry{{Index: 2, Term: 1, Data: []byte("another entry")}}}, false)
	if err != nil {
		t.Fatal(err)
	}
	torn := append(append([]byte(nil), first...), second[:21]...)
	log, err := Read(torn)
	if err != nil || log.Frames != 1 || !log.TornTail || log.HardState.Commit != 1 {
		t.Fatalf("incomplete tail was mishandled: %+v %v", log, err)
	}
	damaged := append(append([]byte(nil), first...), second...)
	damaged[len(damaged)-7] ^= 0x20
	log, err = Read(damaged)
	if err == nil || log.TornTail || log.HardState.Commit != 1 {
		t.Fatalf("CRC damage was mistaken for a torn tail: %+v %v", log, err)
	}
}
