package main

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestMalformedOrders(t *testing.T) {
	var cases []json.RawMessage
	if e := json.Unmarshal(fixture(t, "invalid-admissions"), &cases); e != nil {
		t.Fatal(e)
	}
	for i, c := range cases {
		if _, e := encode(c, 1); e == nil {
			t.Errorf("unexpected admission %d", i)
		}
	}
}
func TestReservedSchemaIsOwnedAtGateway(t *testing.T) {
	if _, err := encode(fixture(t, "reserved-field"), 47000); err == nil {
		t.Fatal("accepted ambiguous field")
	}
}

func TestInvoiceAgreementBalancesBeforeAdmission(t *testing.T) {
	original := "UNA:+.? '\nUNB+UNOC:3+Quay+ARCHCOURT+250228:1000+March'" +
		"UNH+2+INVOIC:D:96A:UN'BGM+381+RA??001+9'" +
		"DTM+137:20250228110000:204'RFF+ON:P?+445'RFF+ZZZ:4'NAD+SU+West Pier'NAD+BY+EU'CUX+2:EUR:4'" +
		"LIN+1'QTY+47:3:EA'PRI+AAA:0.80'MOA+203:2.40'UNS+S'MOA+77:2.40'UNT+15+2'UNZ+1+March'"
	packet := incoming{Layout: "invoice-desk/96A", Contents: original}
	if err := packet.normalize(); err != nil {
		t.Fatal(err)
	}
	body, err := encode(packet.Orders[0], 1740736800)
	if err != nil {
		t.Fatal(err)
	}
	if string(body.Body["base_units"]) != "240" || string(body.Body["booking_uuid"]) != `"P+445"` ||
		string(body.Body["transition"]) != `"reverse"` {
		t.Fatalf("wrong credit terms: %v", body.Body)
	}
	equivalent := incoming{Layout: "invoice-desk/96A", Contents: strings.ReplaceAll(original, "0.80", "0.8000")}
	if err := equivalent.normalize(); err != nil || string(equivalent.Orders[0]) != string(packet.Orders[0]) {
		t.Fatalf("equivalent denomination: %v", err)
	}
	for _, bad := range [][2]string{
		{"47:3:EA", "47:4:EA"}, {"AAA:0.80", "AAA:0.805"}, {"77:2.40", "77:2.41"},
		{"UNT+15+2", "UNT+15+3"}, {"UNT+15+2", "UNT+14+2"}, {"UNZ+1", "UNZ+2"},
		{"RFF+ON:P?+445", "RFF+ON:P?+445'RFF+ON:M"}, {"+ARCHCOURT+", " +OUTSIDE+"},
		{"UNZ+1+March'", "UNZ+1+March'UNH+X'"}, {"?+445", "?x445"},
	} {
		test := incoming{Layout: "invoice-desk/96A", Contents: strings.Replace(original, bad[0], bad[1], 1)}
		if test.normalize() == nil || len(test.Orders) != 0 {
			t.Errorf("partially accepted a rejected supplier file: %v", bad)
		}
	}
}
