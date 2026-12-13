package main
import "testing"
func TestBatchIsAtomicOnIdentityConflict(t *testing.T){
 s:=spoolFor(t);data:=examples(t,"conflict");if e:=s.enqueue(data);e==nil{t.Fatal("conflict accepted")}
 if len(s.entries)!=0{t.Fatal("partial enqueue")}
}
func TestDuplicateWithinBundle(t *testing.T){
 s:=spoolFor(t);data:=examples(t,"repeated");if e:=s.enqueue(data);e!=nil{t.Fatal(e)}
 if len(s.entries)!=1{t.Fatal("duplicate envelope")}
}
