package main

func openRegistry(path string) (*admissionRegistry, error) {
	book := map[string]admissionRecord{}
	log, err := openLog(path, func(r admissionRecord) error {
		book[r.Business] = r
		return nil
	})
	if err != nil {
		return nil, err
	}
	return &admissionRegistry{book: book, log: log}, nil
}

func (r *admissionRegistry) expire(now int64) {
	// An expired record remains recoverable from the immutable admission journal.
	if now-r.lastSweep < 3600 {
		return
	}
	for id, v := range r.book {
		if v.Expiry <= now {
			delete(r.book, id)
		}
	}
	r.lastSweep = now
}
