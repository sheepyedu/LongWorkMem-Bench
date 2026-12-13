// Package store is the replicated MVCC state machine. It contains no I/O.
package store

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"math"
	"sort"

	"faultforge/simenv"
)

const RetainedVersions = 16

type Outcome struct {
	Digest string         `json:"digest,omitempty"`
	Status string         `json:"status"`
	Values []simenv.Value `json:"values,omitempty"`
	Index  uint64         `json:"index"`
}

type Participant struct {
	Group uint64             `json:"group"`
	Ops   []simenv.Operation `json:"ops"`
}

type Transaction struct {
	ID           string             `json:"id"`
	Tenant       string             `json:"tenant"`
	Digest       string             `json:"digest"`
	Participants []Participant      `json:"participants"`
	Ops          []simenv.Operation `json:"ops"`
	Decision     string             `json:"decision,omitempty"`
	Outcome      Outcome            `json:"outcome"`
	Finalized    bool               `json:"finalized,omitempty"`
}

type Intent struct {
	Keys     []string       `json:"keys,omitempty"`
	Writes   []simenv.Value `json:"writes,omitempty"`
	Outcome  Outcome        `json:"outcome"`
	Decision string         `json:"decision,omitempty"`
}

type Boundary struct {
	From   uint64   `json:"from"`
	Into   uint64   `json:"into"`
	Start  string   `json:"start"`
	Stop   string   `json:"stop,omitempty"`
	Ready  bool     `json:"ready,omitempty"`
	Cut    uint64   `json:"cut,omitempty"`
	Voters []uint64 `json:"voters,omitempty"`
}

type Snapshot struct {
	Rows    map[string][]simenv.Value `json:"rows"`
	Intents map[string]Intent         `json:"intents"`
	Locks   map[string]string         `json:"locks"`
	Done    map[string]Outcome        `json:"done"`
	Txns    map[string]Transaction    `json:"transactions"`
	Ranges  []simenv.Region           `json:"ranges,omitempty"`
	Split   *Boundary                 `json:"split,omitempty"`
	Fence   *Boundary                 `json:"fence,omitempty"`
	Birth   *Boundary                 `json:"birth,omitempty"`
	Start   string                    `json:"start,omitempty"`
	Handoff []byte                    `json:"handoff,omitempty"`
	Oldest  uint64                    `json:"oldest,omitempty"`
	Epoch   uint64                    `json:"epoch,omitempty"`
}

func New() Snapshot {
	return Snapshot{
		Rows: make(map[string][]simenv.Value), Intents: make(map[string]Intent),
		Locks: make(map[string]string), Done: make(map[string]Outcome),
		Txns: make(map[string]Transaction),
	}
}

func Restore(data []byte) (Snapshot, error) {
	result := New()
	if len(data) != 0 {
		if err := json.Unmarshal(data, &result); err != nil {
			return Snapshot{}, err
		}
	}
	return result, nil
}

func Namespace(tenant, key string) string {
	return tenant + "\x00" + key
}

func PartitionKey(namespace string) string {
	for i := range len(namespace) {
		if namespace[i] == 0 {
			return namespace[i+1:]
		}
	}
	return namespace
}

func KeyDigest(req simenv.Request) string {
	req.Call, req.At = 0, 0
	data, _ := json.Marshal(req)
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func (state *Snapshot) current(key string, at uint64) (simenv.Value, bool) {
	versions := state.Rows[key]
	if len(versions) == 0 {
		return simenv.Value{Key: key}, true
	}
	if at == 0 {
		return versions[len(versions)-1], true
	}
	next := sort.Search(len(versions), func(i int) bool { return versions[i].Version > at })
	if next != 0 {
		return versions[next-1], true
	}
	return simenv.Value{}, false
}

func (state *Snapshot) Read(tenant string, ops []simenv.Operation, at uint64) Outcome {
	out := Outcome{Status: "ok"}
	for _, op := range ops {
		key := Namespace(tenant, op.Key)
		if state.Locks[key] != "" {
			return Outcome{Status: "busy"}
		}
		value, found := state.current(key, at)
		if !found {
			return Outcome{Status: "expired"}
		}
		value.Key = op.Key
		value.List = append([]int64(nil), value.List...)
		out.Values = append(out.Values, value)
	}
	return out
}

func (state *Snapshot) evaluate(tenant, id string, ops []simenv.Operation) (Outcome, []simenv.Value, []string) {
	values := make(map[string]simenv.Value)
	var result []simenv.Value
	unique := make(map[string]bool)
	for _, op := range ops {
		key := Namespace(tenant, op.Key)
		if state.Locks[key] != "" && state.Locks[key] != id {
			return Outcome{Status: "busy"}, nil, nil
		}
		unique[key] = true
		value, found := values[key]
		if !found {
			value, _ = state.current(key, 0)
		}
		switch op.Kind {
		case "get":
		case "put":
			value = simenv.Value{Key: key, Value: op.Value}
			values[key] = value
		case "cas":
			if value.Value != op.Expected {
				return Outcome{Status: "conflict"}, nil, nil
			}
			value.Value = op.Value
			values[key] = value
		case "add":
			if (op.Value > 0 && value.Value > math.MaxInt64-op.Value) ||
				(op.Value < 0 && (value.Value < math.MinInt64-op.Value || value.Value+op.Value < 0)) {
				return Outcome{Status: "conflict"}, nil, nil
			}
			value.Value += op.Value
			values[key] = value
		case "append":
			value.List = append(append([]int64(nil), value.List...), op.Value)
			values[key] = value
		default:
			return Outcome{Status: "invalid"}, nil, nil
		}
		value.Key = op.Key
		value.List = append([]int64(nil), value.List...)
		result = append(result, value)
	}
	keys := SortedKeys(unique)
	writes := make([]simenv.Value, 0, len(values))
	for _, key := range keys {
		if value, ok := values[key]; ok {
			value.Key = key
			writes = append(writes, value)
		}
	}
	return Outcome{Status: "ok", Values: result}, writes, keys
}

func (state *Snapshot) install(index uint64, changes []simenv.Value) {
	for _, value := range changes {
		value.Version = index
		versions := state.Rows[value.Key]
		versions = append(versions, value)
		// Keep a bounded MVCC tail. Pending readers protect the corresponding key.
		if len(versions) > 2*RetainedVersions {
			versions = append([]simenv.Value(nil), versions[len(versions)-RetainedVersions:]...)
		}
		state.Rows[value.Key] = versions
	}
}

func (state *Snapshot) Mutate(index uint64, req simenv.Request) Outcome {
	id := Namespace(req.Tenant, req.ID)
	digest := KeyDigest(req)
	if prior, exists := state.Done[id]; exists {
		if prior.Digest != digest {
			return Outcome{Status: "id-conflict"}
		}
		return prior
	}
	if req.Tenant == "Telemetry" && req.At != 0 && req.At < state.Oldest {
		return Outcome{Status: "expired"}
	}
	out, writes, _ := state.evaluate(req.Tenant, id, req.Ops)
	out.Index, out.Digest = index, digest
	if out.Status == "ok" {
		state.install(index, writes)
		state.Done[id] = out
	}
	return out
}

func (state *Snapshot) Prepare(index uint64, tx Transaction, ops []simenv.Operation) Outcome {
	id := Namespace(tx.Tenant, tx.ID)
	if prior, ok := state.Intents[id]; ok {
		if prior.Outcome.Digest != "" && prior.Outcome.Digest != tx.Digest {
			return Outcome{Status: "id-conflict"}
		}
		if prior.Decision == "abort" {
			return Outcome{Status: "conflict"}
		}
		return prior.Outcome
	}
	out, writes, keys := state.evaluate(tx.Tenant, id, ops)
	out.Digest, out.Index = tx.Digest, index
	intent := Intent{Outcome: out}
	if out.Status == "ok" {
		intent.Writes, intent.Keys = writes, keys
		for _, key := range keys {
			state.Locks[key] = id
		}
	}
	state.Intents[id] = intent
	return out
}

func (state *Snapshot) Resolve(index uint64, tx Transaction) Outcome {
	id := Namespace(tx.Tenant, tx.ID)
	intent, found := state.Intents[id]
	if intent.Decision == tx.Decision {
		return Outcome{Status: "ok", Index: index}
	}
	if intent.Decision != "" || (tx.Decision == "commit" && (!found || intent.Outcome.Status != "ok" || intent.Outcome.Digest != tx.Digest)) {
		return Outcome{Status: "conflict", Index: index}
	}
	if tx.Decision == "commit" {
		state.install(index, intent.Writes)
	}
	for _, key := range intent.Keys {
		if state.Locks[key] == id {
			delete(state.Locks, key)
		}
	}
	intent.Decision = tx.Decision
	intent.Keys, intent.Writes = nil, nil
	state.Intents[id] = intent
	return Outcome{Status: "ok", Index: index}
}

func (state *Snapshot) Values() []simenv.Value {
	values := make([]simenv.Value, 0, len(state.Rows))
	for _, key := range SortedKeys(state.Rows) {
		value, _ := state.current(key, 0)
		values = append(values, value)
	}
	return values
}

func (state *Snapshot) ExpireTelemetry(index uint64) {
	const retain = 2048
	if index <= retain {
		return
	}
	state.Oldest = index - retain
	for id, record := range state.Done {
		if len(id) > len("Telemetry") && id[:len("Telemetry")+1] == "Telemetry\x00" && record.Index < state.Oldest {
			delete(state.Done, id)
		}
	}
}

func SortedKeys[K ~string | ~uint64, V any](items map[K]V) []K {
	keys := make([]K, 0, len(items))
	for key := range items {
		keys = append(keys, key)
	}
	sort.Slice(keys, func(i, j int) bool { return keys[i] < keys[j] })
	return keys
}
