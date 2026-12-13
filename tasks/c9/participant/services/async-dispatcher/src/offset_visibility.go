package main

func classifyEntry(e *entry, now int64) string {
	switch {
	case e.Done:
		return "closed"
	case e.custodyEnd() > now:
		return "leased"
	case e.Item.Available > now:
		return "delayed"
	default:
		return "available"
	}
}
