package main
import("encoding/json";"os";"testing")
func fixture(t *testing.T,name string)json.RawMessage {
    b,e:=os.ReadFile("../tests/"+name+".json");if e!=nil{t.Fatal(e)};return b
}
func TestIntakeCrosswalk(t *testing.T){
    e,err:=encode(fixture(t,"issued-sale"),48000);if err!=nil{t.Fatal(err)}
    if string(e.Body["booking_uuid"])!=`"P-81"`||string(e.Body["base_units"])!="3000"{t.Fatal(e.Body)}
    if _,ok:=e.Body["x_req_dedup_id"];ok{t.Fatal("leaked ingress field")}
    if e.Partition!="booking.lifecycle"||e.Trace!=e.ID{t.Fatal("routing identity")}
}
func TestBusinessTimeSeparateFromRelease(t *testing.T){
    e,err:=encode(fixture(t,"late-dollar"),160000);if err!=nil{t.Fatal(err)}
    if e.Available!=160000||string(e.Body["committed_at"])!="600"{t.Fatal(e)}
}
