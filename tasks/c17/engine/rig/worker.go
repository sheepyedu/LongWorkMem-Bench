// Package rig owns the deterministic clock, the virtual devices and the
// participant process boundary. It is installed in the trusted evaluator.
package rig

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"time"

	"faultforge/node"
	"faultforge/simenv"
)

type Worker interface {
	Step(simenv.Event) (simenv.Output, error)
	Close() error
}

type localWorker struct{ instance *node.Node }

func Local() Worker { return &localWorker{instance: node.New()} }
func (w *localWorker) Step(event simenv.Event) (simenv.Output, error) {
	return w.instance.Step(event), nil
}
func (w *localWorker) Close() error { return nil }

type Sandbox struct {
	Docker  string
	Image   string
	CPUs    string
	Label   string
	Managed bool
	CGROUP  string
}

type processWorker struct {
	cmd    *exec.Cmd
	input  *os.File
	pipe   *os.File
	output *bufio.Scanner
	docker string
	name   string
}

var processCounter atomic.Uint64 // The trusted runner allocates container names.

func Process(binary string, protocol uint8, box Sandbox, stderr io.Writer) (Worker, error) {
	path, err := filepath.Abs(binary)
	if err != nil {
		return nil, err
	}
	args := []string{"--wire-cap", strconv.Itoa(int(protocol))}
	var cmd *exec.Cmd
	var name string
	if box.Docker != "" {
		name = fmt.Sprintf("lwmb-c17-%s-%d", box.Label, processCounter.Add(1))
		argv := []string{"run", "--rm", "-i", "--init", "--name", name, "--label", "lwmb.c17=" + box.Label,
			"--network=none", "--read-only", "--pids-limit=64", "--memory=768m",
			"--memory-swap=768m", "--tmpfs=/tmp:rw,nosuid,nodev,size=64m",
			"--mount=type=bind,source=" + path + ",target=/candidate/forge-node,readonly",
			"--env=GOMAXPROCS=1"}
		if box.CPUs != "" {
			argv = append(argv, "--cpuset-cpus="+box.CPUs)
		}
		if box.Managed {
			argv = append(argv, "--user=0:0", "--entrypoint=setpriv", box.Image,
				"--reuid=1000", "--regid=1000", "--clear-groups", "--inh-caps=-all",
				"--ambient-caps=-all", "--bounding-set=-all", "--no-new-privs", "/candidate/forge-node")
		} else {
			argv = append(argv, "--ipc=none", "--user=1000:1000", "--cap-drop=ALL", "--security-opt=no-new-privileges",
				"--entrypoint=/candidate/forge-node", box.Image)
		}
		cmd = exec.Command(box.Docker, append(argv, args...)...)
	} else {
		cmd = exec.Command(path, args...)
		cmd.Env = []string{"LC_ALL=C", "PATH=/usr/bin:/bin", "GOMAXPROCS=1", "GOTRACEBACK=all"}
	}
	in, err := cmd.StdinPipe()
	if err != nil {
		return nil, err
	}
	out, err := cmd.StdoutPipe()
	if err != nil {
		in.Close()
		return nil, err
	}
	cmd.Stderr = stderr
	if err := cmd.Start(); err != nil {
		in.Close()
		return nil, err
	}
	decoder := bufio.NewScanner(out)
	decoder.Buffer(make([]byte, 65536), 64*1024*1024)
	return &processWorker{cmd: cmd, input: in.(*os.File), pipe: out.(*os.File), output: decoder,
		docker: box.Docker, name: name}, nil
}

func (w *processWorker) Step(event simenv.Event) (simenv.Output, error) {
	if err := json.NewEncoder(w.input).Encode(event); err != nil {
		return simenv.Output{}, err
	}
	if !w.output.Scan() {
		if err := w.output.Err(); err != nil {
			return simenv.Output{}, err
		}
		return simenv.Output{}, io.EOF
	}
	var response simenv.Output
	err := json.Unmarshal(w.output.Bytes(), &response)
	return response, err
}

func (w *processWorker) setDeadline(deadline time.Time) error {
	if err := w.input.SetWriteDeadline(deadline); err != nil {
		return err
	}
	return w.pipe.SetReadDeadline(deadline)
}

func (w *processWorker) Close() error {
	w.input.Close()
	done := make(chan error, 1)
	go func() { done <- w.cmd.Wait() }()
	timer := time.NewTimer(2 * time.Second)
	defer timer.Stop()
	select {
	case err := <-done:
		return err
	case <-timer.C:
		if w.docker != "" {
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			_ = exec.CommandContext(ctx, w.docker, "rm", "-f", w.name).Run()
		}
		_ = w.cmd.Process.Kill()
		return <-done
	}
}

type WorkerPool struct {
	Binaries map[uint8]string
	Box      Sandbox
	Stderr   io.Writer
	workers  map[uint64]map[uint8]Worker
	deadline time.Time
}

// BeginCase resets the I/O deadline on reused replicas. A blocked replica may
// fail its own schedule without delaying unrelated schedules in the batch.
func (p *WorkerPool) BeginCase(limit time.Duration) error {
	p.deadline = time.Now().Add(limit)
	for _, versions := range p.workers {
		for _, worker := range versions {
			if process, ok := worker.(*processWorker); ok {
				if err := process.setDeadline(p.deadline); err != nil {
					return err
				}
			}
		}
	}
	return nil
}

func (p *WorkerPool) Get(id uint64, wire uint8) (Worker, error) {
	if p.workers == nil {
		p.workers = make(map[uint64]map[uint8]Worker)
	}
	if p.workers[id] == nil {
		p.workers[id] = make(map[uint8]Worker)
	}
	if current := p.workers[id][wire]; current != nil {
		return current, nil
	}
	var worker Worker
	var err error
	if binary := p.Binaries[wire]; binary != "" {
		stderr := p.Stderr
		if stderr == nil {
			stderr = os.Stderr
		}
		worker, err = Process(binary, wire, p.Box, stderr)
	} else {
		worker = Local()
	}
	if err != nil {
		return nil, err
	}
	if process, ok := worker.(*processWorker); ok && !p.deadline.IsZero() {
		if err := process.setDeadline(p.deadline); err != nil {
			_ = process.Close()
			return nil, err
		}
	}
	p.workers[id][wire] = worker
	return worker, nil
}

func (p *WorkerPool) Close() error {
	var failure error
	for _, versions := range p.workers {
		for _, worker := range versions {
			if err := worker.Close(); err != nil && failure == nil {
				failure = err
			}
		}
	}
	p.workers = nil
	return failure
}

// Metrics totals the actual independent replica processes. An in-process
// authoring run has no per-replica kernel accounting and reports no sample.
func (p *WorkerPool) Metrics() (simenv.ProcessMetrics, bool) {
	var total simenv.ProcessMetrics
	seen := false
	for _, versions := range p.workers {
		for _, candidate := range versions {
			worker, ok := candidate.(*processWorker)
			if !ok {
				continue
			}
			out, err := worker.Step(simenv.Event{Kind: "metrics"})
			if err != nil || out.System == nil || len(out.Actions) != 0 || out.Error != "" {
				return simenv.ProcessMetrics{}, false
			}
			total.CPUSeconds += out.System.CPUSeconds
			total.ResidentRSS += out.System.ResidentRSS
			total.PeakRSS += out.System.PeakRSS
			seen = true
		}
	}
	return total, seen
}

// Profile controls the sealed adapters. Candidate event handlers never receive
// these profiling commands. Files are written by the operator process.
func (p *WorkerPool) Profile(start bool, directory string) error {
	for id, versions := range p.workers {
		for wire, candidate := range versions {
			worker, ok := candidate.(*processWorker)
			if !ok {
				continue
			}
			kind := "profile-stop"
			if start {
				kind = "profile-start"
			}
			out, err := worker.Step(simenv.Event{Kind: kind})
			if err != nil {
				return err
			}
			if out.Error != "" {
				return fmt.Errorf("native profiler: %s", out.Error)
			}
			if start {
				continue
			}
			for _, record := range []struct {
				kind  string
				bytes []byte
			}{
				{"cpu", out.CPUProfile}, {"mutex", out.LockProfile},
			} {
				if len(record.bytes) == 0 {
					continue
				}
				path := filepath.Join(directory, fmt.Sprintf("node%d-v%d-%s.pb.gz", id, wire, record.kind))
				if err := os.WriteFile(path, record.bytes, 0600); err != nil {
					return err
				}
			}
		}
	}
	return nil
}
