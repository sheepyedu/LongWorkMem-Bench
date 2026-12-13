package registertree

func (f *Frontier) Extend(parts []Segment) error {
	// A malformed continuation must leave the caller's existing root unchanged.
	copyOf := Frontier{first: f.first, next: f.next, spans: append([]span(nil), f.spans...)}
	for _, part := range parts {
		sum, err := parseDigest(part.Seal)
		if err != nil {
			return err
		}
		if err = copyOf.appendBlock(part.Offset, part.Count, sum); err != nil {
			return err
		}
	}
	*f = copyOf
	return nil
}

func Follows(earlierCount int, earlierRoot string, laterCount int, laterRoot string, before, extra []Segment) bool {
	if earlierCount < 0 || laterCount < earlierCount {
		return false
	}
	chain, _ := Begin(0)
	if chain.Extend(before) != nil || chain.Next() != earlierCount {
		return false
	}
	old, err := chain.Root()
	if err != nil || old.Text() != earlierRoot {
		return false
	}
	if chain.Extend(extra) != nil || chain.Next() != laterCount {
		return false
	}
	end, err := chain.Root()
	return err == nil && end.Text() == laterRoot
}
