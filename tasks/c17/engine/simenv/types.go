// Package simenv defines the session between one node and the FaultForge rig.
// The rig owns transports, durable devices, clocks and client histories.
package simenv

type Clock struct {
	// MonoMS is monotone. WallMS can drift or jump.
	MonoMS        int64 `json:"mono_ms"`
	WallMS        int64 `json:"wall_ms"`
	UncertaintyMS int64 `json:"uncertainty_ms"`
}

type Region struct {
	ID     uint64   `json:"id"`
	Start  string   `json:"start,omitempty"`
	Voters []uint64 `json:"voters"`
}

type Image struct {
	Group uint64 `json:"group"`
	Bytes []byte `json:"bytes"`
}

type Boot struct {
	Node     uint64   `json:"node"`
	Protocol uint8    `json:"protocol"`
	Epoch    uint8    `json:"epoch"`
	Audit    bool     `json:"audit,omitempty"`
	Peers    []uint64 `json:"peers"`
	Regions  []Region `json:"regions"`
	Images   []Image  `json:"images,omitempty"`
}

type Operation struct {
	Kind     string `json:"kind"`
	Key      string `json:"key"`
	Value    int64  `json:"value,omitempty"`
	Expected int64  `json:"expected,omitempty"`
}

type Request struct {
	Call      uint64      `json:"call"`
	ID        string      `json:"id"`
	Tenant    string      `json:"tenant"`
	Kind      string      `json:"kind"`
	Group     uint64      `json:"group,omitempty"`
	Ops       []Operation `json:"ops,omitempty"`
	Add       []uint64    `json:"add,omitempty"`
	Remove    []uint64    `json:"remove,omitempty"`
	SplitAt   string      `json:"split_at,omitempty"`
	SplitInto uint64      `json:"split_into,omitempty"`
	At        uint64      `json:"at,omitempty"`
}

type Value struct {
	Key     string  `json:"key"`
	Value   int64   `json:"value"`
	List    []int64 `json:"list,omitempty"`
	Version uint64  `json:"version,omitempty"`
}

type Reply struct {
	Call     uint64  `json:"call"`
	Status   string  `json:"status"`
	Values   []Value `json:"values,omitempty"`
	Leader   uint64  `json:"leader,omitempty"`
	Index    uint64  `json:"index,omitempty"`
	ReadPath string  `json:"read_path,omitempty"`
	Decision string  `json:"decision,omitempty"`
}

type Envelope struct {
	From  uint64 `json:"from,omitempty"`
	To    uint64 `json:"to"`
	Group uint64 `json:"group,omitempty"`
	Wire  uint8  `json:"wire"`
	Kind  string `json:"kind"`
	Body  []byte `json:"body,omitempty"`
}

type DiskWrite struct {
	Group     uint64 `json:"group"`
	Ticket    uint64 `json:"ticket"`
	Frame     []byte `json:"frame"`
	Sync      bool   `json:"sync"`
	Directory bool   `json:"directory"`
	Replace   bool   `json:"replace,omitempty"`
}

type DiskResult struct {
	Group  uint64 `json:"group"`
	Ticket uint64 `json:"ticket"`
	Error  string `json:"error,omitempty"`
}

type Event struct {
	Kind    string      `json:"kind"`
	Clock   Clock       `json:"clock"`
	Boot    *Boot       `json:"boot,omitempty"`
	Message *Envelope   `json:"message,omitempty"`
	Disk    *DiskResult `json:"disk,omitempty"`
	Client  *Request    `json:"client,omitempty"`
}

type Action struct {
	Send  *Envelope  `json:"send,omitempty"`
	Write *DiskWrite `json:"write,omitempty"`
	Reply *Reply     `json:"reply,omitempty"`
}

type GroupView struct {
	ID         uint64   `json:"id"`
	Leader     uint64   `json:"leader"`
	Term       uint64   `json:"term"`
	Applied    uint64   `json:"applied"`
	Voters     []uint64 `json:"voters,omitempty"`
	Joint      []uint64 `json:"joint,omitempty"`
	Recovering bool     `json:"recovering,omitempty"`
	Fenced     bool     `json:"fenced,omitempty"`
}

type Inspection struct {
	Group       uint64  `json:"group"`
	Applied     uint64  `json:"applied"`
	Values      []Value `json:"values"`
	StateSHA256 string  `json:"state_sha256"`
	Pending     int     `json:"pending"`
	Recovery    int     `json:"recovery"`
	Start       string  `json:"start,omitempty"`
}

type ProcessMetrics struct {
	CPUSeconds  float64 `json:"cpu_seconds"`
	ResidentRSS uint64  `json:"resident_rss_bytes"`
	PeakRSS     uint64  `json:"peak_rss_bytes"`
}

type Output struct {
	CPUProfile  []byte          `json:"cpu_profile,omitempty"`
	LockProfile []byte          `json:"lock_profile,omitempty"`
	System      *ProcessMetrics `json:"system,omitempty"`
	Actions     []Action        `json:"actions,omitempty"`
	Groups      []GroupView     `json:"groups,omitempty"`
	State       []Inspection    `json:"state,omitempty"`
	Error       string          `json:"error,omitempty"`
}
