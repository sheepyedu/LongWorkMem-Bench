package main

func (s *spool) take(partition string, now, ttl int64, limit int) ([]leased, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.takeLocked(partition, now, ttl, limit)
}

func (s *spool) takeLocked(partition string, now, ttl int64, limit int) ([]leased, error) {
	if err := (leasePolicy{partition, now, ttl, limit}).validate(); err != nil {
		return nil, err
	}
	items := []leased{}
	ops := []change{}
	for _, id := range s.index.candidates(partition, now, limit) {
		e := s.entries[id]
		if e.Done || e.Item.Partition != partition || e.Until > now || e.Item.Available > now {
			continue
		}
		next := e.Token + 1
		ops = append(ops, change{Kind: "lease", ID: id, Until: now + ttl, Token: next})
		view, err := s.delivery(e)
		if err != nil {
			return nil, err
		}
		items = append(items, leased{Delivery: view, Lease: next})
		if len(items) == limit {
			break
		}
	}
	return items, s.persist(ops)
}
