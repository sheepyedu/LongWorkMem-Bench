package main
import("bytes";"reflect";"errors";"path/filepath";"archcourt.local/platform/services/gateway-edge/src/filings";"encoding/json";"strings";"testing";"archcourt.local/platform/services/gateway-edge/src/wire")
func TestExplicitNullAndZeroCrossTheBoundary(t *testing.T){
    var cases []json.RawMessage
    if e:=json.Unmarshal(fixture(t,"commission-elections"),&cases);e!=nil{t.Fatal(e)}
    for i,b:=range cases {
        env,err:=encode(b,1);if err!=nil{t.Fatal(err)}
        v,present:=env.Body["commission_bps"]
        if i==0&&present||i==1&&string(v)!="null"||i==2&&string(v)!="0"{t.Fatalf("election %d: %s",i,v)}
    }
}
func TestExternalLabelsRemainOpaque(t *testing.T){
    e,err:=encode(fixture(t,"named-lane"),1);if err!=nil{t.Fatal(err)}
    if string(e.Body["jurisdiction"])!=`"AP"`||string(e.Body["merchant_tier"])!=`"enterprise"`{t.Fatal(e)}
}

func TestLegacyCashFilesUseSameTerms(t *testing.T){
 p:=incoming{Layout:"cash-1",Contents:"merchant,sale_id,slip,counter,booking_epoch,market,unit,principal,event,band,commission,ext.dock\nArden,P-81,s1,2,4000,AP,EUR,30.00,confirm,enterprise,0,east\n"}
 if err:=p.normalize();err!=nil{t.Fatal(err)}
 e,err:=encode(p.Orders[0],4200);if err!=nil{t.Fatal(err)}
 if string(e.Body["base_units"])!="3000"||string(e.Body["commission_bps"])!="0"{t.Fatal("cash terms changed")}
 if string(e.Body["partner_extension"])!=`{"dock":"east"}`{t.Fatal("lost customer data")}
}
func TestOpaqueTermsHaveAnExactStructuralIdentity(t *testing.T){
 a:=[]byte(`{"k":{"a":1.50000,"z":9007199254740993},"parts":[null,false]}`)
 b:=[]byte(` { "parts" : [null,false], "k" : { "z" : 9007199254740993, "a":15e-1 } } `)
 x,e:=wire.Normalize(a);if e!=nil{t.Fatal(e)};y,e:=wire.Normalize(b);if e!=nil{t.Fatal(e)}
 if string(x)!=string(y){t.Fatalf("structural fingerprint changed: %s and %s",x,y)}
 if _,e:=wire.Normalize([]byte(`{"k":3,"k":4}`));e==nil{t.Fatal("accepted duplicate business identity")}
}

func TestCorrespondentTapeSealsBeforeAdmission(t *testing.T) {
    raw := "H|MC1|CS-2024-07\r\nDHail                    advice-2                        ticket-3                        000000000002000000031500EU  USDA00000000000876            00000\r\nX|advice-2|{\"contract_volume\":3456,\"rider_owner\":\"Hail\"}\r\nT|CS-2024-07|1|-876|f146776c1de216a9ad7478ce049fcdefd2fd78f5fe521949c9b57781f223bbca\r\n"
    batch := incoming{Layout:"merchant-cash-tape/1",Contents:raw}
    if err:=batch.normalize();err!=nil{t.Fatal(err)}
    if len(batch.Orders)!=1{t.Fatalf("received %d orders",len(batch.Orders))}
    got,err:=encode(batch.Orders[0],32000);if err!=nil{t.Fatal(err)}
    if string(got.Body["base_units"])!="876"||string(got.Body["commission_bps"])!="0"||
        string(got.Body["contract_volume"])!="3456"||string(got.Body["transition"])!=`"reverse"`{
        t.Fatal("tape lost signed booking terms")
    }
    for _,bad:=range []string{
        strings.Replace(raw,"|-876|","|876|",1),
        strings.Replace(raw,"advice-2|{","other-slip|{",1),
        strings.Split(raw,"T|")[0],
        raw+"D1\n",
    }{
        incoming:=incoming{Layout:"merchant-cash-tape/1",Contents:bad}
        if incoming.normalize()==nil||len(incoming.Orders)>0{t.Fatal("unsealed cash tape reached admission")}
    }
}

func TestParcelPreservesLineAmountsAcrossReordering(t *testing.T){
    raw:=`{"parcels":[{"merchant_id":"Elm","contract":"PO-31","dispatch":"issuance","first_sequence":70,"ingress_ts":1020,"market":"GB","currency":"EUR","merchant_tier":"retail","discount_minor":2,"lines":[{"line":"c","position":3,"quantity":1,"unit_minor":100,"movement":"withdraw"},{"line":"a","position":1,"quantity":1,"unit_minor":100,"movement":"release","commission_bps":0},{"line":"b","position":2,"quantity":1,"unit_minor":100,"movement":"release"}]}]}`
    var batch incoming
    if err:=json.Unmarshal([]byte(raw),&batch);err!=nil{t.Fatal(err)}
    if err:=batch.normalize();err!=nil{t.Fatal(err)}
    for i,expected:=range []string{"99","99","100"}{
        item,e:=encode(batch.Orders[i],1100)
        if e!=nil||string(item.Body["base_units"])!=expected{t.Fatal(i,item,e)}
        if i==0&&string(item.Body["commission_bps"])!="0"{t.Fatal("lost pricing election")}
        if i==2&&string(item.Body["transition"])!=`"cancel"`{t.Fatal("withdrawn line escaped the dispatch")}
    }
}

func TestStatementEnvelopeKeepsEquivalentLargeDecimalIDs(t *testing.T){
    magnitude:="1"+strings.Repeat("0",128)
    for _,raw:=range []string{magnitude,"1e128",magnitude+".0"}{
        got,err:=wire.Normalize([]byte(raw))
        if err!=nil||string(got)!="1e128"{t.Fatalf("canonical %s: %s %v",raw,got,err)}
    }
    fields,err:=wire.Object([]byte(`{"bank\u005fkey":{"b":"<","a":[-0,1.5000]}}`))
    if err!=nil||string(fields["bank_key"])!=`{"a":[0,1.5],"b":"\u003c"}`{t.Fatal(fields,err)}
    if _,err=wire.Object([]byte(`{"cash":2,"c\u0061sh":3}`));err==nil{t.Fatal("duplicate decoded member")}
}

type interruptedCarrier struct {
    sent int
    prepared int
    seen [][]byte
}

func(c *interruptedCarrier)Validate(rows []json.RawMessage,at int64)error{
    for _,raw:=range rows{if _,err:=encode(raw,at);err!=nil{return err}}
    return nil
}

func(c *interruptedCarrier)Prepare(rows []json.RawMessage,at int64)(json.RawMessage,[]string,error){
    c.prepared++
    result:=make([]string,len(rows))
    for i,raw:=range rows{
        e,err:=encode(raw,at);if err!=nil{return nil,nil,err};result[i]=e.Trace
    }
    packed,err:=json.Marshal(rows)
    return packed,result,err
}

func(c *interruptedCarrier)Send(body json.RawMessage)error{
    c.sent++
    c.seen=append(c.seen,append([]byte(nil),body...))
    if c.sent==2{return errors.New("connection closed after remote acceptance")}
    return nil
}

func TestFileReceiptRecoveryAfterLostLastPageReply(t *testing.T){
    root:=filepath.Join(t.TempDir(),"filings")
    desk,err:=filings.Open(root);if err!=nil{t.Fatal(err)}
    source:=filings.File{Office:"receiving/desk",Number:"year-end/12"}
    header:=filings.Header{File:source,Currency:"EUR",Pages:2,Count:2,Balance:6000,Received:45000}
    status,err:=desk.Declare(header);if err!=nil{t.Fatal(err)}
    first:=fixture(t,"issued-sale")
    var next map[string]json.RawMessage
    if err=json.Unmarshal(first,&next);err!=nil{t.Fatal(err)}
    next["x_req_dedup_id"]=json.RawMessage(`"second"`)
    next["merchant_sequence"]=json.RawMessage(`3`)
    second,err:=json.Marshal(next);if err!=nil{t.Fatal(err)}
    tail:=filings.Page{File:source,NumberInFile:2,Entries:[]json.RawMessage{second}}
    if _,err=desk.Receive(tail);err!=nil{t.Fatal(err)}
    gate:=&interruptedCarrier{}
    release:=filings.Endorsement{File:source,Declaration:status.Declaration}
    if _,err=desk.Publish(release,gate);err==nil||gate.prepared!=0{t.Fatal("incomplete register reached carrier")}
    if _,err=desk.Receive(filings.Page{File:source,NumberInFile:1,Entries:[]json.RawMessage{first}});err!=nil{t.Fatal(err)}
    if _,err=desk.Publish(release,gate);err==nil{t.Fatal("lost reply hidden")}
    recovered,err:=filings.Open(root);if err!=nil{t.Fatal(err)}
    partial,err:=recovered.Inspect(source);if err!=nil||partial.State!="partially-published"{t.Fatal(partial,err)}
    closed,err:=recovered.Publish(release,gate)
    if err!=nil||closed.State!="released"||len(closed.Receipts)!=2||gate.sent!=3||gate.prepared!=2{t.Fatal(closed,gate,err)}
    if !bytes.Equal(gate.seen[1],gate.seen[2]){t.Fatal("recovery changed prepared bytes")}
    retry,err:=recovered.Publish(release,gate)
    if err!=nil||!reflect.DeepEqual(retry,closed)||gate.sent!=3{t.Fatal("released file sent again")}
    tail.Entries=[]json.RawMessage{first}
    if _,err=recovered.Receive(tail);!errors.Is(err,filings.ErrConflict){t.Fatal("accepted a changed published page",err)}
}
