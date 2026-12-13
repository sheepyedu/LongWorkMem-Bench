package main
import ("testing";"path/filepath";"fmt";"bytes";"reflect")
func TestOldOwnerCannotConfirmNewLease(t *testing.T){
 s:=spoolFor(t);s.enqueue(examples(t,"retry-window"))
 a,_:=s.take("east",7000,5,1);b,_:=s.take("east",7010,5,1)
 if s.confirm([]confirmation{{ID:a[0].MessageID,Lease:a[0].Lease}})==nil{t.Fatal("stale confirmation")}
 ack:=[]confirmation{{ID:b[0].MessageID,Lease:b[0].Lease}}
 if e:=s.confirm(ack);e!=nil{t.Fatal(e)};if e:=s.confirm(ack);e!=nil{t.Fatal(e)}
 rows,_:=s.take("east",9999,1,1);if len(rows)!=0{t.Fatal(rows)}
}
func TestDelayMovesOnlyOneItem(t *testing.T){
 s:=spoolFor(t);s.enqueue(examples(t,"dual-lane"))
 a,_:=s.take("east",9000,10,1);at:=int64(18000)
 if e:=s.confirm([]confirmation{{ID:a[0].MessageID,Lease:a[0].Lease,RetryAt:&at}});e!=nil{t.Fatal(e)}
 west,_:=s.take("west",9000,5,1);if len(west)!=1{t.Fatal("independent lane stalled")}
}
func TestScheduledReturnAndIncidentReplay(t *testing.T){
 s:=spoolFor(t)
 if e:=s.enqueue(examples(t,"retry-window"));e!=nil{t.Fatal(e)}
 a,_:=s.take("east",7900,10,1)
 failure:=failedAttempt{Source:a[0].MessageID,Lease:a[0].Lease,FailedAt:7902,Category:"schema-dispute",Incident:"incident-16"}
 next,e:=s.failAttempt(failure);if e!=nil{t.Fatal(e)}
 same,e:=s.failAttempt(failure);if e!=nil||same!=next{t.Fatal("negative acknowledgement changed",same,e)}
 if next.Available!=122400{t.Fatal(next)}
 early,_:=s.take("east",next.Available-1,10,2);if len(early)!=0{t.Fatal("return published early")}
 delayed,_:=s.take("east",next.Available,10,2);if len(delayed)!=1||delayed[0].Trace!=a[0].Trace{t.Fatal(delayed)}
 calendar,e:=s.calendar(calendarQuery{From:0,Until:180000,Partition:"east"})
 if e!=nil||len(calendar)!=1||calendar[0].ScheduledReturns!=1{t.Fatal(calendar,e)}
}

func TestShiftHandbackNeverClosesAnExpiredAndReassignedFence(t *testing.T) {
    s:=spoolFor(t)
    items:=[]Delivery{
        {MessageID:"a",Partition:"merchant",Trace:"a",Body:[]byte("{}")},
        {MessageID:"b",Partition:"merchant",Trace:"b",Body:[]byte("{}")},
        {MessageID:"c",Partition:"merchant",Trace:"c",Body:[]byte("{}")},
    }
    if err:=s.enqueue(items);err!=nil{t.Fatal(err)}
    ask:=shiftExchange{Partition:"merchant",Now:700,TTL:5,Limit:1}
    a,err:=s.exchange(ask);if err!=nil||len(a.Tickets)!=1{t.Fatal(a,err)}
    first:=a.Tickets[0]
    ask.Returns=[]confirmation{{ID:first.MessageID,Lease:first.Lease}}
    b,err:=s.exchange(ask);if err!=nil||len(b.Closed)!=1||len(b.Tickets)!=1{t.Fatal(b,err)}
    // Lose that reply and the worker. The original return survives reopening;
    // the unclaimed bundle is available to the traditional shift after expiry.
    reopened,err:=openSpool(s.path);if err!=nil{t.Fatal(err)}
    defer reopened.log.Close()
    recovered,err:=reopened.take("merchant",706,10,3);if err!=nil{t.Fatal(err)}
    var taken leased
    for _,v:=range recovered{if v.MessageID==b.Tickets[0].MessageID{taken=v}}
    if taken.Lease<=b.Tickets[0].Lease{t.Fatal("previously issued bundle did not return",recovered)}
    ask.Limit=0;ask.Now=706
    ask.Returns=append(ask.Returns,confirmation{ID:taken.MessageID,Lease:b.Tickets[0].Lease})
    old,err:=reopened.exchange(ask)
    if err!=nil||len(old.Reassigned)!=1||len(old.Closed)!=1||len(old.Tickets)!=0{t.Fatal(old,err)}
    if reopened.entries[taken.MessageID].Done{t.Fatal("stale handback closed another clerk's ticket")}
    ask.Returns=[]confirmation{{ID:taken.MessageID,Lease:taken.Lease},{ID:"unknown",Lease:1}}
    if _,err:=reopened.exchange(ask);err==nil||reopened.entries[taken.MessageID].Done{t.Fatal("invalid bundle was partially applied")}
}

func TestFiledReturnAndCollectionSurviveExpiryAndCompaction(t *testing.T) {
	file:=filepath.Join(t.TempDir(),"market")
	s,e:=openSpool(file);if e!=nil{t.Fatal(e)}
	defer func(){s.log.Close()}()
	var all []Delivery
	for i:=0;i<7;i++{
		id:=fmt.Sprintf("debit-%d",i)
		all=append(all,Delivery{id,"booking.lifecycle",id,40,[]byte(`{"segment_code":"A","extra":{"terms":0}}`)})
	}
	if e=s.enqueue(all);e!=nil{t.Fatal(e)}
	t0,e:=s.exchange(shiftExchange{Partition:"booking.lifecycle",Now:40,TTL:5,Limit:2,Filing:"initial"})
	if e!=nil || len(t0.Tickets)!=2{t.Fatal(t0,e)}
	ch:=shiftExchange{Partition:"booking.lifecycle",Now:41,TTL:5,Limit:3,Filing:"next",
		Returns:[]confirmation{{ID:"debit-1",Lease:1},{ID:"debit-0",Lease:1}}}
	cut,e:=s.deskCut();if e!=nil{t.Fatal(e)}
	got,e:=s.exchange(ch);if e!=nil || len(got.Tickets)!=3 || got.Tickets[0].MessageID!="debit-2"{t.Fatal(got,e)}
	after,e:=s.deskCut();if e!=nil || after.Bytes<=cut.Bytes{t.Fatal(e)}
	raw:=make([]byte,after.Bytes-cut.Bytes)
	if _,e=s.log.ReadAt(raw,cut.Bytes);e!=nil || bytes.Count(raw,[]byte{'\n'})!=1{t.Fatal("not committed in one frame",e)}
	again:=ch;again.Returns=[]confirmation{ch.Returns[1],ch.Returns[0]}
	expect:=func(){
		issued,e:=s.exchange(again)
		if e!=nil || !reflect.DeepEqual(issued,got){t.Fatalf("changed receipt %v: %v",issued,e)}
		different:=ch;different.Now++
		if _,e=s.exchange(different);e!=conflict{t.Fatal("changed visit accepted",e)}
	}
	expect()
	retaken,e:=s.take("booking.lifecycle",48,10,3)
	if e!=nil || len(retaken)!=3 || retaken[0].Lease!=2{t.Fatal(retaken,e)}
	expect()
	if _,e=s.checkpoint(checkpointRequest{});e!=nil{t.Fatal(e)}
	expect()
	if e=s.log.Close();e!=nil{t.Fatal(e)}
	s,e=openSpool(file);if e!=nil{t.Fatal(e)}
	expect()
	if e=s.confirm([]confirmation{{ID:got.Tickets[0].MessageID,Lease:got.Tickets[0].Lease}});e!=conflict{
		t.Fatal("original receipt wrongly refreshed the expired fence",e)
	}
}
