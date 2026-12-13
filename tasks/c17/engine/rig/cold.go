package rig

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"

	"faultforge/simenv"
	"faultforge/wal"
)

type ImageReceipt struct {
	File     string `json:"file"`
	SHA256   string `json:"sha256"`
	State    string `json:"state_sha256"`
	Bytes    int    `json:"bytes"`
	Frames   int    `json:"frames"`
	TornTail bool   `json:"torn_tail"`
	Damaged  bool   `json:"damaged"`
	Group    uint64 `json:"group"`
	Applied  uint64 `json:"applied"`
}

type ColdResult struct {
	Status    string         `json:"status"`
	ImageHash string         `json:"image_sha256"`
	State     string         `json:"state_sha256"`
	Values    []simenv.Value `json:"values"`
	Applied   uint64         `json:"applied"`
	Actions   int            `json:"side_effect_actions"`
	Continued bool           `json:"continued,omitempty"`
	Error     string         `json:"error,omitempty"`
}

func bytesSHA(data []byte) string {
	hash := sha256.Sum256(data)
	return hex.EncodeToString(hash[:])
}

func Cold(pool *WorkerPool, image []byte, advance bool) (ColdResult, error) {
	out := ColdResult{Status: "unavailable", ImageHash: bytesSHA(image)}
	worker, err := pool.Get(1, 1)
	if err != nil {
		return out, err
	}
	peers := []uint64{1, 2, 3}
	event := simenv.Event{Kind: "boot", Boot: &simenv.Boot{Node: 1, Protocol: 1, Epoch: 6, Audit: true, Peers: peers,
		Regions: makeRegions(false), Images: []simenv.Image{{Group: 1, Bytes: image}}}}
	boot, err := worker.Step(event)
	if err != nil || boot.Error != "" {
		out.Error = fmt.Sprintf("cold image boot: %v %s", err, boot.Error)
		return out, nil
	}
	reply, err := worker.Step(simenv.Event{Kind: "client", Client: &simenv.Request{
		Call: 1, Kind: "audit", Group: 1, Tenant: "Escrow", ID: "cold-recovery",
	}})
	if err != nil || reply.Error != "" {
		out.Error = fmt.Sprintf("cold audit: %v %s", err, reply.Error)
		return out, nil
	}
	for _, actions := range [][]simenv.Action{boot.Actions, reply.Actions} {
		for _, a := range actions {
			if a.Write != nil || a.Send != nil {
				out.Actions++
			}
			if a.Reply != nil && a.Reply.Call == 1 {
				out.Status, out.Values, out.Applied = a.Reply.Status, a.Reply.Values, a.Reply.Index
			}
		}
	}
	if out.Values == nil {
		out.Values = []simenv.Value{}
	}
	out.State = canonicalSHA(out.Values)
	if advance && out.Status == "ok" {
		lab := New(15332, peers, makeRegions(false), pool, false)
		for _, id := range peers {
			lab.SetImage(id, 1, image)
			lab.Start(id, 1)
		}
		lab.Advance(2700)
		put := command(lab, 0, 1, askRequest("new-post-restore-write", "write", "Escrow", keyOp("put", "receipt/new", 71)), 1700)
		get := command(lab, 0, 1, askRequest("new-post-restore-read", "read", "Escrow", keyOp("get", "receipt/new", 0)), 1700)
		out.Continued = put.Status == "ok" && get.Status == "ok" && len(get.Values) == 1 && get.Values[0].Value == 71 && lab.Fail == nil
	}
	return out, nil
}

func GenerateImages(out string, pool *WorkerPool) ([]ImageReceipt, error) {
	if err := os.MkdirAll(out, 0755); err != nil {
		return nil, err
	}
	var receipts []ImageReceipt
	for i := 0; i < 12; i++ {
		peers := []uint64{1, 2, 3}
		lab := New(uint64(2531+17*i), peers, makeRegions(false), pool, false)
		lab.Policy = 1
		for _, id := range peers {
			lab.Start(id, 1)
		}
		lab.Advance(2350)
		for j := 0; j < 45+3*i; j++ {
			number := fmt.Sprintf("portfolio/%02d/member/%03d", i, j%24)
			id := fmt.Sprintf("retained-%03d", j)
			reply := command(lab, 0, 1, askRequest(id, "write", "Escrow", keyOp("put", number, int64(20000+i*53+j))), 1100)
			if reply.Status != "ok" || lab.Fail != nil {
				return nil, fmt.Errorf("archive %d did not execute a real write: %v %s", i, lab.Fail, reply.Status)
			}
		}
		lab.Advance(lab.Now + 300)
		victim := uint64(1)
		if lab.Leader(1) == victim {
			victim = 2
		}
		if i >= 8 {
			lab.Device(victim, 120, 0, 0)
			command(lab, 0, 1, askRequest("pending-tail", "write", "Escrow", keyOp("put", "closing-window", int64(i+1))), 1000)
			lab.PowerCut(victim, true)
		}
		image := lab.Image(victim, 1)
		log, err := wal.Read(image)
		if len(image) == 0 || err != nil {
			return nil, fmt.Errorf("generated invalid WAL asset: %w", err)
		}
		if i >= 8 && !log.TornTail {
			return nil, fmt.Errorf("archive %d did not exercise a torn write", i)
		}
		observed, err := Cold(pool, image, false)
		if err != nil || observed.Status != "ok" || observed.Actions != 0 {
			return nil, fmt.Errorf("reference could not audit generated image %d: %v", i, err)
		}
		file := fmt.Sprintf("escrow-%02d.walimg", i+1)
		if err := os.WriteFile(filepath.Join(out, file), image, 0444); err != nil {
			return nil, err
		}
		receipts = append(receipts, ImageReceipt{File: file, SHA256: bytesSHA(image), State: observed.State,
			Bytes: len(image), Frames: log.Frames, Applied: observed.Applied, TornTail: log.TornTail, Group: 1})

		if i < 4 {
			// A separate damaged source is built from an actually written image.
			// Its prefix is available for read-only inspection.
			broken := append([]byte(nil), image...)
			broken[len(broken)-11] ^= 0x20
			seen, err := Cold(pool, broken, false)
			if err != nil || seen.Status != "damaged" || seen.Actions != 0 {
				return nil, fmt.Errorf("archive corruption was not detected: %v %s", err, seen.Status)
			}
			corrupt := fmt.Sprintf("audit-damaged-%02d.walimg", i+1)
			if err := os.WriteFile(filepath.Join(out, corrupt), broken, 0444); err != nil {
				return nil, err
			}
			receipts = append(receipts, ImageReceipt{File: corrupt, SHA256: bytesSHA(broken), State: seen.State,
				Bytes: len(broken), Frames: log.Frames - 1, Applied: seen.Applied, Damaged: true, Group: 1})
		}
	}
	return receipts, nil
}
