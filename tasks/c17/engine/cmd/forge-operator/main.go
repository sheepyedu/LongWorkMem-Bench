// forge-operator is the trusted native driver, test workload and history
// collector. It stays outside participant workspaces.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"sync"
	"time"

	"faultforge/rig"
)

func run() error {
	family := flag.String("family", "register", "one public workload family")
	seed := flag.Uint64("seed", 17217, "deterministic virtual event seed")
	question := flag.String("cases", "", "JSON list of trusted cases")
	mode := flag.String("mode", "simulate", "simulate, cold, images, or load")
	trace := flag.Bool("trace", false, "include event trace")
	mixed := flag.Bool("mixed", false, "use the frozen V1 binary in the cluster")
	stage := flag.Uint("policy", 6, "active tenant policy release")
	binary := flag.String("binary", "", "path to candidate executable")
	old := flag.String("old", "", "path to sealed legacy executable")
	docker := flag.String("docker", "", "Docker executable for isolated nodes")
	image := flag.String("image", "lwmb-c17:runtime", "clean runtime image")
	cpus := flag.String("cpus", "", "shared simulator/trial allocation")
	label := flag.String("label", "local", "unique container scope")
	managed := flag.Bool("managed", false, "drop privileges within a managed Docker launch")
	workers := flag.Int("workers", 1, "independent cases evaluated concurrently")
	caseTime := flag.Duration("case-time", 12*time.Second, "independent schedule I/O deadline")
	progress := flag.String("progress", "", "trusted JSONL journal of completed schedules")
	out := flag.String("out", "", "asset directory for images, or JSON result filename")
	wal := flag.String("wal", "", "cold recovery image")
	advance := flag.Bool("advance", false, "exercise a write after cold recovery")
	workload := flag.String("workload", "A", "YCSB operation mix")
	count := flag.Int("operations", 800, "number of requested operations")
	slow := flag.Bool("slow-follower", false, "introduce a 50x follower device delay")
	profiles := flag.String("profiles", "", "trusted destination for native CPU and mutex profiles")
	flag.Parse()
	if *stage > 6 || *stage == 0 || *workers < 1 || *workers > 8 || *count < 1 || *count > 200000 || *caseTime <= 0 {
		return errors.New("invalid evaluator resource parameters")
	}
	if *docker != "" && *binary == "" {
		return errors.New("a participant binary is required in isolated Docker mode")
	}
	if *old == "" {
		*old = *binary
	}
	newPool := func(mixed bool) *rig.WorkerPool {
		v1 := *binary
		if mixed {
			v1 = *old
		}
		return &rig.WorkerPool{Binaries: map[uint8]string{1: v1, 2: *binary},
			Box: rig.Sandbox{Docker: *docker, Image: *image, CPUs: *cpus, Label: *label, Managed: *managed}}
	}
	var value interface{}
	switch *mode {
	case "simulate":
		cases := []rig.Case{{ID: "local", Family: *family, Seed: *seed, Mixed: *mixed}}
		if *question != "" {
			data, err := os.ReadFile(*question)
			if err != nil {
				return err
			}
			if err = json.Unmarshal(data, &cases); err != nil {
				return err
			}
		}
		results := make([]rig.CaseResult, len(cases))
		completed := make(chan rig.CaseResult, len(cases))
		var journal *os.File
		if *progress != "" {
			var err error
			journal, err = os.OpenFile(*progress, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
			if err != nil {
				return err
			}
			defer journal.Close()
		}
		jobs := make(chan int)
		var pool sync.WaitGroup
		for worker := 0; worker < *workers; worker++ {
			pool.Add(1)
			go func() {
				defer pool.Done()
				candidate := newPool(false)
				rolling := newPool(true)
				defer candidate.Close()
				defer rolling.Close()
				for i := range jobs {
					lane := candidate
					if cases[i].Mixed {
						lane = rolling
					}
					if err := lane.BeginCase(*caseTime); err != nil {
						results[i] = rig.CaseResult{ID: cases[i].ID, Family: cases[i].Family, Error: err.Error()}
					} else {
						results[i] = rig.Run(cases[i], lane, *trace, uint8(*stage))
					}
					completed <- results[i]
					if results[i].Error != "" {
						_ = lane.Close()
					}
				}
			}()
		}
		go func() {
			for i := range cases {
				jobs <- i
			}
			close(jobs)
			pool.Wait()
			close(completed)
		}()
		var journalError error
		for row := range completed {
			if journal != nil && journalError == nil {
				journalError = json.NewEncoder(journal).Encode(row)
			}
		}
		if journalError != nil {
			return journalError
		}
		value = results
	case "cold":
		data, err := os.ReadFile(*wal)
		if err != nil {
			return err
		}
		pool := newPool(false)
		defer pool.Close()
		value, err = rig.Cold(pool, data, *advance)
		if err != nil {
			return err
		}
	case "images":
		pool := newPool(false)
		defer pool.Close()
		generated, err := rig.GenerateImages(*out, pool)
		if err != nil {
			return err
		}
		return json.NewEncoder(os.Stdout).Encode(generated)
	case "policy":
		pool := newPool(false)
		defer pool.Close()
		value = rig.Policy(pool, *seed)
	case "load":
		pool := newPool(false)
		defer pool.Close()
		value = rig.Load(pool, *seed, *workload, *count, *slow, *profiles)
	default:
		return errors.New("unknown operator action")
	}
	var destination io.Writer = os.Stdout
	if *out != "" {
		file, err := os.Create(*out)
		if err != nil {
			return err
		}
		defer file.Close()
		destination = file
	}
	return json.NewEncoder(destination).Encode(value)
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}
