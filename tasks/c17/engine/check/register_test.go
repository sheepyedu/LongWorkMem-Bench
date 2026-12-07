package check

import (
	"testing"
	"time"
)

func TestUnknownWriteIsOptionalButCannotExplainEveryOutcome(t *testing.T) {
	pending := Call{ID: 1, Invoked: 1, Input: Register{Kind: "put", Key: "x", Value: 7}}
	read := Call{ID: 2, Invoked: 2, Returned: 3, Input: Register{Kind: "get", Key: "x"}}
	for _, example := range []struct {
		value int64
		want  string
	}{{0, "pass"}, {7, "pass"}, {9, "fail"}} {
		read.Output = Return{Status: "ok", Value: example.value}
		got, err := Linearizable([]Call{pending, read}, time.Second)
		if err != nil || got != example.want {
			t.Fatalf("read %d: got %s, want %s: %v", example.value, got, example.want, err)
		}
	}
}
