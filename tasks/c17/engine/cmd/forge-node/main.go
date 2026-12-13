// forge-node is the trusted framing adapter. Storage-engine code consumes only
// simenv events. The evaluator installs its own copy of this adapter.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"runtime"
	"runtime/pprof"
	"strconv"

	"faultforge/node"
	"faultforge/simenv"
)

func serve(in io.Reader, out io.Writer, ceiling uint) error {
	reader := bufio.NewReaderSize(in, 64*1024)
	writer := bufio.NewWriterSize(out, 64*1024)
	engine := node.New()
	var cpu bytes.Buffer
	profiling := false
	for {
		line, err := reader.ReadBytes('\n')
		if err == io.EOF && len(line) == 0 {
			return nil
		}
		if err != nil {
			return err
		}
		if len(line) > 64*1024*1024 {
			return fmt.Errorf("event exceeds the node transport limit")
		}
		var event simenv.Event
		if err := json.Unmarshal(line, &event); err != nil {
			return fmt.Errorf("invalid event: %w", err)
		}
		if event.Boot != nil && uint(event.Boot.Protocol) > ceiling {
			return fmt.Errorf("boot requests wire level %d above binary ceiling %d", event.Boot.Protocol, ceiling)
		}
		var output simenv.Output
		switch event.Kind {
		case "metrics":
			output.System = counters()
		case "profile-start":
			if !profiling {
				cpu.Reset()
				runtime.SetMutexProfileFraction(1)
				if err := pprof.StartCPUProfile(&cpu); err != nil {
					output.Error = err.Error()
				} else {
					profiling = true
				}
			}
		case "profile-stop":
			if profiling {
				pprof.StopCPUProfile()
				profiling = false
				runtime.SetMutexProfileFraction(0)
				var locks bytes.Buffer
				if profile := pprof.Lookup("mutex"); profile != nil {
					_ = profile.WriteTo(&locks, 0)
				}
				output.CPUProfile, output.LockProfile = cpu.Bytes(), locks.Bytes()
			}
		default:
			output = engine.Step(event)
		}

		if err := json.NewEncoder(writer).Encode(output); err != nil {
			return err
		}
		if err := writer.Flush(); err != nil {
			return err
		}
	}
}

var compiledCeiling = "2"

func main() {
	ceiling, err := strconv.ParseUint(compiledCeiling, 10, 8)
	if err != nil || ceiling < 1 || ceiling > 2 {
		fmt.Fprintln(os.Stderr, "invalid compiled wire capability")
		os.Exit(2)
	}
	wire := flag.Uint("wire-cap", uint(ceiling), "highest supported protocol for this node process")
	flag.Parse()
	if *wire < 1 || *wire > uint(ceiling) {
		fmt.Fprintln(os.Stderr, "wire capability must be one or two")
		os.Exit(2)
	}
	if err := serve(os.Stdin, os.Stdout, *wire); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
