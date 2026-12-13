package main

import (
	"errors"
)

func (c *custodyInspection) apply(offset int64, ordinal int, op change) error {
	if op.Kind == "filed-shift" {
		return nil
	}
	var state custodyPosition
	var incident, successor string
	if op.Kind == "put" {
		if op.Item == nil || op.Item.MessageID == "" {
			return errors.New("missing admitted carrier identity")
		}
		if !c.wanted[op.Item.Trace] {
			return nil
		}
		if _, exists := c.byCarrier[op.Item.MessageID]; exists {
			return errors.New("carrier was admitted twice")
		}
		state = custodyPosition{Trace: op.Item.Trace, Carrier: op.Item.MessageID, Lane: op.Item.Partition, Entered: op.Item.Available, Due: op.Item.Available}
	} else {
		var known bool
		state, known = c.byCarrier[op.ID]
		if !known {
			return nil
		}
		switch op.Kind {
		case "lease":
			state.Fence = op.Token
			state.Until = op.Until
		case "retry":
			state.Due = op.Until
			state.Until = 0
		case "ack", "handoff":
			state.Closed = true
			if op.Kind == "handoff" {
				state.Handoff = op.Receipt
			}
		case "failed-attempt":
			if op.Failure == nil || op.Failure.Request.Source != state.Carrier {
				return errors.New("failed receipt has no matching carrier")
			}
			incident = op.Failure.Request.Incident
			successor = op.Failure.Result.Next
		default:
			return errors.New("unknown custody movement")
		}
	}
	c.byCarrier[state.Carrier] = state
	if c.recording {
		c.operations = append(c.operations, custodyMovement{offset, ordinal, op.Kind, state, incident, successor})
	}
	return nil
}
