package main

func difference(id string, left, right *carrierFace) bridgeEdge {
	reasons := []string{}
	switch {
	case left == nil:
		reasons = append(reasons, "first-filed")
	case right == nil:
		reasons = append(reasons, "absent-from-later-book")
	default:
		if left.Trace != right.Trace || left.Body != right.Body || left.Partition != right.Partition {
			reasons = append(reasons, "commercial-identity-changed")
		}
		if left.Position != right.Position {
			reasons = append(reasons, "ordinal-changed")
		}
		if left.Fence != right.Fence {
			reasons = append(reasons, "fence-changed")
		}
		if left.Expiry != right.Expiry || left.Due != right.Due {
			reasons = append(reasons, "schedule-changed")
		}
		if left.Done != right.Done {
			if right.Done {
				reasons = append(reasons, "closed")
			} else {
				reasons = append(reasons, "reopened")
			}
		}
		if left.Handoff != right.Handoff {
			reasons = append(reasons, "handoff-changed")
		}
	}
	return bridgeEdge{Key: id, Reasons: reasons, Before: left, After: right}
}
