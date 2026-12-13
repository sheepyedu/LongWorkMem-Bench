package main

import (
	"archcourt.local/platform/services/gateway-edge/src/registertree"
	"bufio"
	"encoding/json"
	"fmt"
	"io"
)

type registerScope struct {
	From  int64  `json:"from"`
	Until int64  `json:"until"`
	Cut   *int64 `json:"cut,omitempty"`
}

type registerRequest struct {
	registerScope
	Business string `json:"business"`
	Edition  string `json:"edition"`
}

type registerReceipt struct {
	From    int64  `json:"from"`
	Until   int64  `json:"until"`
	Cut     int64  `json:"cut"`
	Count   int    `json:"count"`
	Edition string `json:"edition"`
}

type registerWindow struct {
	receipt registerReceipt
	records []admissionRecord
	tree    *registertree.Tree
}

func (r *admissionRegistry) window(scope registerScope) (registerWindow, error) {
	var w registerWindow
	f, bound, err := r.prefix(scope)
	if err != nil {
		return w, err
	}
	defer f.Close()
	reader := bufio.NewReader(io.NewSectionReader(f, 0, bound))
	leaves := []registertree.Digest{}
	var offset int64
	for offset < bound {
		line, e := reader.ReadBytes('\n')
		if e != nil {
			return w, fmt.Errorf("incomplete admission frame at %d: %w", offset, e)
		}
		e = decodeRecordBatch(line, func(a admissionRecord) error {
			if a.FirstSeen < scope.From || a.FirstSeen >= scope.Until {
				return nil
			}
			raw, err := json.Marshal(a)
			if err != nil {
				return err
			}
			w.records = append(w.records, a)
			leaves = append(leaves, registertree.Leaf(raw))
			return nil
		})
		if e != nil {
			return w, e
		}
		offset += int64(len(line))
	}
	w.tree = registertree.New(leaves)
	w.receipt = registerReceipt{scope.From, scope.Until, bound, len(leaves), w.tree.Root().Text()}
	return w, nil
}
