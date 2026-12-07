// Package check exposes the independent Porcupine register model.
package check

import (
	"fmt"
	"strconv"
	"time"

	"github.com/anishathalye/porcupine"
)

type Register struct {
	Kind     string `json:"kind"`
	Key      string `json:"key"`
	Value    int64  `json:"value"`
	Expected int64  `json:"expected"`
}

type Return struct {
	Status string `json:"status"`
	Value  int64  `json:"value"`
}

type Call struct {
	ID       uint64   `json:"id"`
	Input    Register `json:"input"`
	Invoked  int64    `json:"invoked"`
	Returned int64    `json:"returned"`
	Output   Return   `json:"output"`
}

func registerStep(state, input, output interface{}) []interface{} {
	value := state.(int64)
	req := input.(Register)
	reply := output.(Return)
	switch reply.Status {
	case "conflict":
		if req.Kind == "cas" && value != req.Expected {
			return []interface{}{value}
		}
	case "pending":
		if req.Kind == "put" || (req.Kind == "cas" && value == req.Expected) {
			return []interface{}{value, req.Value}
		}
		return []interface{}{value}
	case "ok":
		switch req.Kind {
		case "get":
			if reply.Value == value {
				return []interface{}{value}
			}
		case "put":
			return []interface{}{req.Value}
		case "cas":
			if value == req.Expected {
				return []interface{}{req.Value}
			}
		}
	}
	return nil
}

func Linearizable(history []Call, timeout time.Duration) (string, error) {
	model := porcupine.NondeterministicModel{
		Init: func() []interface{} { return []interface{}{int64(0)} },
		Step: registerStep,
		Partition: func(history []porcupine.Operation) [][]porcupine.Operation {
			keys := make(map[string]int)
			var parts [][]porcupine.Operation
			for _, operation := range history {
				key := operation.Input.(Register).Key
				index, exists := keys[key]
				if !exists {
					index = len(parts)
					keys[key] = index
					parts = append(parts, nil)
				}
				parts[index] = append(parts[index], operation)
			}
			return parts
		},
		DescribeState: func(state interface{}) string { return strconv.FormatInt(state.(int64), 10) },
	}
	var horizon int64
	for _, item := range history {
		horizon = max(horizon, item.Invoked, item.Returned)
	}
	var operations []porcupine.Operation
	for index, item := range history {
		if item.Returned != 0 && item.Returned < item.Invoked {
			return "invalid", fmt.Errorf("client completion precedes invocation for %d", item.ID)
		}
		if item.Returned == 0 {
			if item.Input.Kind == "get" {
				continue
			}
			item.Returned, item.Output = horizon+1, Return{Status: "pending"}
		} else if item.Output.Status != "ok" && item.Output.Status != "conflict" {
			continue
		}
		operations = append(operations, porcupine.Operation{
			ClientId: index, Input: item.Input, Call: item.Invoked, Output: item.Output, Return: item.Returned,
		})
	}
	switch porcupine.CheckOperationsTimeout(model.ToModel(), operations, timeout) {
	case porcupine.Ok:
		return "pass", nil
	case porcupine.Illegal:
		return "fail", nil
	default:
		return "unknown", nil
	}
}
