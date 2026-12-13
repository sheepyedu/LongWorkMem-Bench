package main

import (
	"bufio"
	"os"
	"strconv"
	"strings"
	"syscall"

	"faultforge/simenv"
)

// counters runs in the sealed framing adapter, outside the candidate's event
// handler. It reports cumulative kernel counters for the current process.
func counters() *simenv.ProcessMetrics {
	var usage syscall.Rusage
	if err := syscall.Getrusage(syscall.RUSAGE_SELF, &usage); err != nil {
		return nil
	}
	metrics := &simenv.ProcessMetrics{
		CPUSeconds: float64(usage.Utime.Sec+usage.Stime.Sec) + float64(usage.Utime.Usec+usage.Stime.Usec)/1e6,
		PeakRSS:    uint64(max(0, usage.Maxrss)) * 1024,
	}
	file, err := os.Open("/proc/self/status")
	if err != nil {
		return metrics
	}
	defer file.Close()
	for s := bufio.NewScanner(file); s.Scan(); {
		line := s.Text()
		if !strings.HasPrefix(line, "VmRSS:") {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) > 1 {
			count, _ := strconv.ParseUint(fields[1], 10, 64)
			metrics.ResidentRSS = count * 1024
		}
		break
	}
	return metrics
}
