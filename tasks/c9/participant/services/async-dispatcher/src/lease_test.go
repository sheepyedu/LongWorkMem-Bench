package main
import("encoding/json";"os";"path/filepath";"testing")
func spoolFor(t *testing.T)*spool{
  s,e:=openSpool(filepath.Join(t.TempDir(),"carrier.log"));if e!=nil{t.Fatal(e)}
  t.Cleanup(func(){s.log.Close()});return s
}
func examples(t *testing.T,name string)[]Delivery{
  b,e:=os.ReadFile("../tests/"+name+".json");if e!=nil{t.Fatal(e)}
  var ds []Delivery;if e=json.Unmarshal(b,&ds);e!=nil{t.Fatal(e)};return ds
}
func TestLeasesExpireOnBusinessClock(t *testing.T){
 s:=spoolFor(t);if e:=s.enqueue(examples(t,"overnight"));e!=nil{t.Fatal(e)}
 a,_:=s.take("night",199,10,1);if len(a)!=0{t.Fatal("early release")}
 a,_=s.take("night",200,10,1);if len(a)!=1{t.Fatal(a)}
 b,_:=s.take("night",209,10,1);if len(b)!=0{t.Fatal("concurrent ownership")}
 b,_=s.take("night",210,10,1);if len(b)!=1||b[0].Lease<=a[0].Lease{t.Fatal("lease fence")}
}

func TestMerchantWithAnUnacknowledgedLeaseCannotBeOvertaken(t *testing.T){
    s:=spoolFor(t)
    lane:="booking.lifecycle"
    body:=func(owner string)json.RawMessage{return json.RawMessage(`{"segment_code":"`+owner+`"}`)}
    items:=[]Delivery{{"a1",lane,"x1",0,body("A")},{"a2",lane,"x2",1,body("A")},
                      {"b1",lane,"y1",2,body("B")},{"a3",lane,"x3",3,body("A")}}
    if err:=s.enqueue(items);err!=nil{t.Fatal(err)}
    first,err:=s.take(lane,4,20,1);if err!=nil||len(first)!=1||first[0].MessageID!="a1"{t.Fatal(first,err)}
    others,err:=s.take(lane,6,5,4);if err!=nil||len(others)!=1||others[0].MessageID!="b1"{t.Fatal(others,err)}
    if err=s.confirm([]confirmation{{ID:"b1",Lease:others[0].Lease}});err!=nil{t.Fatal(err)}
    if rows,err:=s.take(lane,20,5,4);err!=nil||len(rows)!=0{t.Fatal("later instruction escaped",rows,err)}
    path:=s.path
    if _,err=s.checkpoint(checkpointRequest{});err!=nil{t.Fatal(err)}
    s.log.Close()
    restored,err:=openSpool(path);if err!=nil{t.Fatal(err)}
    defer restored.log.Close()
    reopened,err:=restored.take(lane,24,10,3)
    if err!=nil||len(reopened)!=3{t.Fatal(reopened,err)}
    for i,id:=range []string{"a1","a2","a3"}{if reopened[i].MessageID!=id{t.Fatal("merchant sequence changed")}}
    if reopened[0].Lease<=first[0].Lease{t.Fatal("old consumer fence was renewed after restart")}
}
