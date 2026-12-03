package main

import (
	"archcourt.local/platform/services/gateway-edge/src/invoices"
	"archcourt.local/platform/services/gateway-edge/src/parcel"
	"archcourt.local/platform/services/gateway-edge/src/tape"
	"bytes"
	"encoding/json"
	"errors"
	"strings"
)

type incoming struct {
	Now      int64             `json:"now"`
	Parcels  []parcel.Manifest `json:"parcels"`
	Orders   []json.RawMessage `json:"orders"`
	Layout   string            `json:"layout"`
	Contents string            `json:"contents"`
}

func (p *incoming) normalize() error {
	if p.Parcels != nil {
		if p.Orders != nil || p.Contents != "" || p.Layout != "" {
			return errors.New("mixed wholesale and retail delivery")
		}
		orders, err := parcel.Expand(p.Parcels)
		if err == nil {
			p.Orders = orders
		}
		return err
	}
	if p.Layout == "" {
		if p.Contents != "" {
			return errors.New("file content without layout")
		}
		return nil
	}
	if len(p.Orders) != 0 {
		return errors.New("supply one delivery representation")
	}
	if p.Layout == "invoice-desk/96A" {
		orders, err := invoices.Read(p.Contents)
		if err == nil {
			p.Orders = orders
		}
		return err
	}
	if p.Layout == "merchant-cash-tape/1" {
		orders, err := tape.Read(strings.NewReader(p.Contents))
		if err == nil {
			p.Orders = orders
		}
		return err
	}
	layout, ok := exportLayouts[p.Layout]
	if !ok {
		return errors.New("unregistered clearing-file edition")
	}
	orders := make([]json.RawMessage, 0)
	err := layout.scan(strings.NewReader(p.Contents), func(_ int, v map[string]string) error {
		raw, err := fileOrder(layout.version, v)
		if err != nil {
			return err
		}
		orders = append(orders, bytes.Clone(raw))
		return nil
	})
	if err == nil {
		p.Orders = orders
	}
	return err
}
