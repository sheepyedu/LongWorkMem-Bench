package main
import("encoding/json";"reflect";"sync";"time";"os";"path/filepath";"testing";"fmt")
func TestTailRepairPreservesDurablePrefix(t *testing.T){
 file:=filepath.Join(t.TempDir(),"spool")
 s,e:=openSpool(file);if e!=nil{t.Fatal(e)}
 input:=examples(t,"closing-file");s.enqueue(input);s.log.Close()
 f,_:=os.OpenFile(file,os.O_APPEND|os.O_WRONLY,0600);f.WriteString(`{"kind":"pu`);f.Close()
 restored,e:=openSpool(file);if e!=nil{t.Fatal(e)};defer restored.log.Close()
 out,_:=restored.take(input[0].Partition,999999,1,100);if len(out)!=len(input){t.Fatal(len(out))}
}
func TestInteriorCorruptionIsVisible(t *testing.T){
 f:=filepath.Join(t.TempDir(),"spool")
 os.WriteFile(f,[]byte("broken\n"),0600)
 if s,e:=openSpool(f);e==nil{s.log.Close();t.Fatal("silently discarded internal record")}
}

func TestRestartRetainsHandoffAndSuccessor(t *testing.T){
 path:=filepath.Join(t.TempDir(),"carrier")
 s,e:=openSpool(path);if e!=nil{t.Fatal(e)}
 in:=examples(t,"retry-window");if e=s.enqueue(in);e!=nil{t.Fatal(e)}
 rows,e:=s.take("east",7000,5,1);if e!=nil||len(rows)!=1{t.Fatal(e,rows)}
 next:=in[0];next.MessageID="downstream-1";next.Partition="down"
 request:=handoffBatch{Source:rows[0].MessageID,Lease:rows[0].Lease,Notices:[]Delivery{next}}
 if _,e=s.handoff(request);e!=nil{t.Fatal(e)}
 s.log.Close();s,e=openSpool(path);if e!=nil{t.Fatal(e)};defer s.log.Close()
 if _,e=s.handoff(request);e!=nil{t.Fatal("identical handoff failed",e)}
 request.Notices=nil
 if _,e=s.handoff(request);e==nil{t.Fatal("changed handoff accepted")}
 found,_:=s.take("down",9000,5,5);if len(found)!=1{t.Fatal(found)}
 page,e:=s.page(offsetQuery{Partition:"east",Now:9000,Limit:5,Only:"closed"})
 if e!=nil||len(page.Items)!=1{t.Fatal(e,page)}
}

func TestClosingEditionRetainsOutstandingLeaseAndDeferredRetry(t *testing.T){
    s:=spoolFor(t)
    items:=[]Delivery{{"one","lane","customer-ref",1,[]byte(`{"key":9}`)},{"two","lane","other-ref",2,[]byte(`{"key":8}`)}}
    if e:=s.enqueue(items);e!=nil{t.Fatal(e)}
    leases,e:=s.take("lane",10,5,2)
    if e!=nil||len(leases)!=2{t.Fatal(leases,e)}
    fail:=failedAttempt{"one",leases[0].Lease,11,"writer-busy","cohort-stall"}
    disposition,e:=s.failAttempt(fail);if e!=nil{t.Fatal(e)}
    stale:=uint64(1)
    if _,e=s.checkpoint(checkpointRequest{&stale});e!=conflict{t.Fatal("stale population accepted",e)}
    cut,e:=s.checkpoint(checkpointRequest{});if e!=nil{t.Fatal(e)}
    if cut.State.OpenLeases!=1||cut.State.Dispositions!=1||cut.State.Deliveries!=2{t.Fatal(cut)}
    page,e:=s.archivePage(archiveQuery{Limit:10})
    if e!=nil||len(page["entries"].([]archiveEntry))!=1{t.Fatal(page,e)}
    // Write after rotating; both inode identity and the original evidence must stay intact.
    if e=s.confirm([]confirmation{{ID:"two",Lease:leases[1].Lease}});e!=nil{t.Fatal(e)}
    frozen,e:=os.Open(filepath.Join(archiveDir(s.path),cut.Original.Journal+".jsonl"));if e!=nil{t.Fatal(e)}
    actual,e:=digestFile(frozen);frozen.Close();if e!=nil||actual!=cut.Original{t.Fatal(actual,e)}
    path:=s.path
    s.log.Close()
    restored,e:=openSpool(path);if e!=nil{t.Fatal(e)};defer restored.log.Close()
    again,e:=restored.failAttempt(fail);if e!=nil||again!=disposition{t.Fatal(again,e)}
    next,e:=restored.take("lane",disposition.Available,10,2)
    if e!=nil||len(next)!=1||next[0].MessageID!="one"||next[0].Lease<=leases[0].Lease{t.Fatal(next,e)}
}

func TestEvictedBodiesSurviveGroupedHandoffAndSecondCheckpoint(t *testing.T) {
    s:=spoolFor(t)
    s.bodyBudget=0
    source:=Delivery{"first","origin","trace/1",1,[]byte(`{"total":9007199254740993,"metadata":["A",false]}`)}
    if err:=s.enqueue([]Delivery{source});err!=nil{t.Fatal(err)}
    first,err:=s.take("origin",1,10,1)
    if err!=nil||len(first)!=1||!sameBody(first[0].Body,source.Body){t.Fatal(first,err)}
    child:=Delivery{"handed","child","trace/1",5,[]byte(`{"status":"unseen"}`)}
    hand:=handoffBatch{Source:"first",Lease:first[0].Lease,Notices:[]Delivery{child}}
    if _,err=s.handoff(hand);err!=nil{t.Fatal(err)}
    if s.resident!=0||s.entries["first"].Item.Body!=nil||s.entries["handed"].Item.Body!=nil{t.Fatal("retained cold bytes")}
    copy,err:=s.delivery(s.entries["handed"]);if err!=nil||!sameBody(copy.Body,child.Body){t.Fatal(copy,err)}
    if _,err=s.checkpoint(checkpointRequest{});err!=nil{t.Fatal(err)}
    if _,err=s.handoff(hand);err!=nil{t.Fatal("closed idempotent handoff",err)}
    if err=s.enqueue([]Delivery{source});err!=nil{t.Fatal("lost old merchant body",err)}
    changed:=source;changed.Body=[]byte(`{"total":9007199254740992,"metadata":["A",false]}`)
    if err=s.enqueue([]Delivery{changed});err!=conflict{t.Fatal("distinct commercial ID accepted",err)}
    if _,err=s.redrive(redrive{Source:"first",Ticket:"late",Release:90000});err!=nil{t.Fatal(err)}
    s.log.Close()
    restored,err:=openSpool(s.path);if err!=nil{t.Fatal(err)}
    defer restored.log.Close()
    if _,err=restored.checkpoint(checkpointRequest{});err!=nil{t.Fatal(err)}
    for _,v:=range []Delivery{source,child}{
        row,err:=restored.delivery(restored.entries[v.MessageID])
        if err!=nil||!sameBody(row.Body,v.Body){t.Fatal("corrupt checkpoint extent",v.MessageID,err)}
    }
}

func TestBatchCrashNeverRestoresOnlyAPrefixOfOnePublication(t *testing.T) {
    path:=filepath.Join(t.TempDir(),"dispatch")
    s,err:=openSpool(path)
    if err!=nil{t.Fatal(err)}
    base:=Delivery{"prior","lane","p",1,[]byte(`{"amount":10}`)}
    if err=s.enqueue([]Delivery{base});err!=nil{t.Fatal(err)}
    start:=s.end
    rows:=[]Delivery{{"new-1","lane","a",2,[]byte(`{"amount":20}`)},{"new-2","lane","b",2,[]byte(`{"amount":30}`)}}
    if err=s.enqueue(rows);err!=nil{t.Fatal(err)}
    at:=s.entries["new-1"].source
    end:=s.end
    s.log.Close()
    for _,cut:=range []int64{at.start+int64(at.length),end-1,start+1} {
        content,err:=os.ReadFile(path)
        if err!=nil{t.Fatal(err)}
        partial:=filepath.Join(t.TempDir(),"dispatch")
        if err=os.WriteFile(partial,content[:cut],0600);err!=nil{t.Fatal(err)}
        reopened,err:=openSpool(partial)
        if err!=nil{t.Fatal(err)}
        if reopened.end!=start||len(reopened.entries)!=1||reopened.entries["prior"]==nil{t.Fatal("partly committed group",cut)}
        if err=reopened.enqueue(rows);err!=nil{t.Fatal(err)}
        if len(reopened.entries)!=3{t.Fatal("retry lost delivery")}
        reopened.log.Close()
    }
}

func TestEvictedMemberReopenReadsOnlyThatMember(t *testing.T) {
    path:=filepath.Join(t.TempDir(),"dispatch")
    s,err:=openSpool(path);if err!=nil{t.Fatal(err)}
    var rows []Delivery
    for i:=0;i<120;i++ {
        id:=fmt.Sprintf("settlement-%d",i)
        rows=append(rows,Delivery{id,"lane",id,1,[]byte(`{"changes":[{"a":1}],"amount":120}`)})
    }
    if err=s.enqueue(rows);err!=nil{t.Fatal(err)}
    s.log.Close()
    restored,err:=openSpool(path);if err!=nil{t.Fatal(err)}
    defer restored.log.Close()
    for _,v:=range rows {
        item:=restored.entries[v.MessageID]
        restored.discard(item)
        if item.source.length>300{t.Fatal("cold lookup spans unrelated deliveries")}
        got,err:=restored.delivery(item);if err!=nil||!sameBody(got.Body,v.Body){t.Fatal(got,err)}
    }
    chosen:=restored.entries["settlement-22"]
    if _,err=restored.log.WriteAt([]byte("X"),chosen.source.start+1);err!=nil{t.Fatal(err)}
    if _,err=restored.delivery(chosen);err==nil{t.Fatal("cold record changed without detection")}
}

func TestCompareImmutableCarrierRegistersAcrossReturnAndRestart(t *testing.T){
    s:=spoolFor(t)
    items:=[]Delivery{
        {MessageID:"A",Trace:"A-old",Partition:"receipt",Body:[]byte(`{"office":"Flint","amount":19}`)},
        {MessageID:"C",Trace:"C-old",Partition:"receipt",Body:[]byte(`{"office":"Finch","amount":12}`)},
    }
    if err:=s.enqueue(items);err!=nil{t.Fatal(err)}
    first,err:=s.checkpoint(checkpointRequest{});if err!=nil{t.Fatal(err)}
    l,err:=s.take("receipt",80,10,2);if err!=nil ||len(l)!=2{t.Fatal(l,err)}
    due:=int64(120)
    if err=s.confirm([]confirmation{{ID:"A",Lease:l[0].Lease},{ID:"C",Lease:l[1].Lease,RetryAt:&due}});err!=nil{t.Fatal(err)}
    if err=s.enqueue([]Delivery{{MessageID:"B",Trace:"B-new",Partition:"other",Body:[]byte(`{"fee":0}`)}});err!=nil{t.Fatal(err)}
    last,err:=s.checkpoint(checkpointRequest{});if err!=nil{t.Fatal(err)}
    saved:=bridgeScope{Before:first.Original.Journal,After:last.Original.Journal,ChangesOnly:true}
    reopened,err:=openSpool(s.path);if err!=nil{t.Fatal(err)};defer reopened.log.Close()
    var cursor,seal string
    var entries []bridgeEdge
    for{
        page,err:=reopened.compareClosed(bridgeRequest{bridgeScope:saved,Limit:1,Cursor:cursor})
        if err!=nil{t.Fatal(err)}
        if seal==""{seal=page.BodyID}else if seal!=page.BodyID{t.Fatal("register changed on later page")}
        if page.Summary.BeforeCount!=2 || page.Summary.AfterCount!=3 || page.Summary.AfterClosed!=1 ||
            page.Summary.Changes["closed"]!=1 || page.Summary.Changes["first-filed"]!=1{
            t.Fatal("unexpected movements",page.Summary)
        }
        entries=append(entries,page.Rows...)
        if page.Next==""{break}
        if cursor==page.Next {t.Fatal("stalled cursor")}
        cursor=page.Next
    }
    if len(entries)!=3 || entries[0].After.Trace!="A-old" || entries[1].Before!=nil || entries[2].After.Due!=due {
        t.Fatal(entries)
    }
    saved.Partition="receipt"
    if _,err:=reopened.compareClosed(bridgeRequest{bridgeScope:saved,Limit:5,Cursor:cursor});err==nil{
        t.Fatal("accepted a cursor from a different scope")
    }
    noChange,err:=reopened.compareClosed(bridgeRequest{bridgeScope:bridgeScope{Before:last.Original.Journal,After:last.Original.Journal,ChangesOnly:true},Limit:4})
    if err!=nil||len(noChange.Rows)!=0||noChange.Summary.Unchanged!=3{t.Fatal(noChange,err)}
}

func TestCustodyCutsDistinguishHistoricalLeasesAndRetries(t *testing.T) {
	s:=spoolFor(t)
	base,err:=s.deskCut()
	if err!=nil {t.Fatal(err)}
	orders:=[]Delivery{{"slip-1","open","ref-A",10,[]byte(`{"units":1}`)},{"slip-2","open","ref-B",10,[]byte(`{"units":2}`)}}
	if err=s.enqueue(orders);err!=nil{t.Fatal(err)}
	if _,err=s.take("open",12,4,2);err!=nil{t.Fatal(err)}
	mid,err:=s.deskCut()
	if err!=nil{t.Fatal(err)}
	later:=int64(20)
	if err=s.confirm([]confirmation{{ID:"slip-1",Lease:1,RetryAt:&later},{ID:"slip-2",Lease:1}});err!=nil{t.Fatal(err)}
	if _,err=s.take("open",20,5,1);err!=nil{t.Fatal(err)}
	if err=s.confirm([]confirmation{{ID:"slip-1",Lease:2}});err!=nil{t.Fatal(err)}
	end,err:=s.deskCut()
	if err!=nil{t.Fatal(err)}
	_,err=s.checkpoint(checkpointRequest{})
	if err!=nil{t.Fatal(err)}
	r:=custodyRequest{end.Seal,mid,end,[]string{"ref-A"}}
	receipt,err:=inspectCustody(s.path,r)
	if err!=nil || len(receipt.Movements)!=3 || len(receipt.Before)!=1 || len(receipt.After)!=1 {t.Fatal(receipt,err)}
	if receipt.Before[0].Closed || receipt.Before[0].Fence!=1 || !receipt.After[0].Closed || receipt.After[0].Fence!=2 {t.Fatal(receipt)}
	for i,kind:=range []string{"retry","lease","ack"} {if receipt.Movements[i].Operation!=kind {t.Fatal(receipt)}}
	r.Opening=base;r.Closing=mid
	prefix,err:=inspectCustody(s.path,r)
	if err!=nil || len(prefix.Before)!=0 || len(prefix.Movements)!=2 || prefix.After[0]!=receipt.Before[0] {t.Fatal(prefix,err)}
	r.Opening.Bytes=1
	if _,err=inspectCustody(s.path,r);err==nil{t.Fatal("accepted a cut inside a frame")}
	r.Opening=deskCut{0,mid.Seal}
	if _,err=inspectCustody(s.path,r);err==nil{t.Fatal("accepted a different prefix at the same byte offset")}
}

func TestHistoricalDirectoryMatchesOriginalTapeAfterRotation(t *testing.T) {
	s:=spoolFor(t)
	cuts:=[]deskCut{}
	mark:=func(){v,e:=s.deskCut();if e!=nil{t.Fatal(e)};cuts=append(cuts,v)}
	mark()
	for page:=0;page<20;page++{
		var input []Delivery
		for i:=0;i<40;i++{
			n:=page*40+i
			input=append(input,Delivery{fmt.Sprintf("D%04d",n),"ordinary",fmt.Sprintf("M%04d",n),int64(page),[]byte(`{"units":4}`)})
		}
		if e:=s.enqueue(input);e!=nil{t.Fatal(e)}
		held,e:=s.take("ordinary",int64(page),3,40);if e!=nil{t.Fatal(e)}
		returns:=make([]confirmation,0,len(held))
		for _,h:=range held{returns=append(returns,confirmation{ID:h.MessageID,Lease:h.Lease})}
		if e=s.confirm(returns);e!=nil{t.Fatal(e)}
		mark()
	}
	last:=cuts[len(cuts)-1]
	if _,e:=s.checkpoint(checkpointRequest{});e!=nil{t.Fatal(e)}
	dir:=filepath.Join(archiveDir(s.path),last.Seal+".custody-v1")
	want:=[]string{"M0025","M0067","M0432","M0766","unfiled"}
	r:=custodyRequest{last.Seal,cuts[2],last,want}
	file,e:=custodyFile(s.path,r.Edition,r.Opening,r.Closing);if e!=nil{t.Fatal(e)};defer file.Close()
	inspector,e:=newCustodyInspection(want);if e!=nil{t.Fatal(e)}
	whole,e:=inspectSequential(file,r,inspector);if e!=nil{t.Fatal(e)}
	var wait sync.WaitGroup
	for i:=0;i<3;i++{
		wait.Add(1)
		go func() {
			defer wait.Done()
			part,e:=inspectIndexed(file,dir,r)
			if e!=nil || !reflect.DeepEqual(part,whole){t.Errorf("concurrent indexed read differs: %v",e)}
		}()
	}
	wait.Wait()
	for i:=0;i<len(cuts);i++{
		q:=custodyRequest{last.Seal,cuts[i],last,want}
		inspect,_:=newCustodyInspection(want)
		a,e:=inspectSequential(file,q,inspect);if e!=nil{t.Fatal(e)}
		b,e:=inspectIndexed(file,dir,q)
		if e!=nil || !reflect.DeepEqual(a,b){t.Fatalf("cut %d differs: %v",i,e)}
	}
	timer:=func(indexed bool)time.Duration{
		begin:=time.Now()
		for i:=0;i<16;i++{
			if indexed {
				if _,e:=inspectIndexed(file,dir,r);e!=nil{t.Fatal(e)}
			} else {
				inspect,_:=newCustodyInspection(want)
				if _,e:=inspectSequential(file,r,inspect);e!=nil{t.Fatal(e)}
			}
		}
		return time.Since(begin)
	}
	t.Logf("16 reads of five folios in 800 deliveries: stream %s, indexed %s",timer(false),timer(true))
	if e=os.WriteFile(filepath.Join(dir,"records"),[]byte("unfinished derived table"),0600);e!=nil{t.Fatal(e)}
	if _,e=inspectIndexed(file,dir,r);e==nil{t.Fatal("accepted truncated index")}
	got,e:=inspectCustody(s.path,r)
	if e!=nil || !reflect.DeepEqual(whole,got){t.Fatal("lost original evidence when derived index was damaged",e)}
}

func TestAttendedCounterRestartAndDurableCustomerReceipts(t *testing.T) {
	s := spoolFor(t)
	lane := "booking.lifecycle"
	body := func(owner string) json.RawMessage { return json.RawMessage(`{"segment_code":"`+owner+`"}`) }
	items := []Delivery{{"aa",lane,"a/1",0,body("A")},{"ab",lane,"a/2",0,body("A")},{"ba",lane,"b/1",0,body("B")}}
	if err:=s.enqueue(items);err!=nil{t.Fatal(err)}
	source:=s.end
	rows,err:=s.checkout(counterRequest{lane,10,30,1})
	if err!=nil || len(rows)!=1 || rows[0].MessageID!="aa" || s.end!=source {t.Fatal(rows,err)}
	first:=counterReturn{ID:"aa",Counterfoil:rows[0].Counterfoil}
    if view:=s.report(lane,11); view.Visible!=2 || view.Offerable!=1 || view.WaitingForPredecessor!=1 {
        t.Fatalf("a second clerk must receive B and leave A's younger slip: %+v",view)
    }
	b,err:=s.take(lane,11,5,8)
	if err!=nil || len(b)!=1 || b[0].MessageID!="ba" {t.Fatal(b,err)}
	if view:=s.report(lane,11);view.Inflight!=2 || view.Offerable!=0 || view.WaitingForPredecessor!=1 ||
        view.NextCheckout==nil || *view.NextCheckout!=16 {t.Fatal(view)}
    if view:=s.report(lane,40);view.Visible!=3 || view.Offerable!=3 || view.WaitingForPredecessor!=0 {
        t.Fatalf("expired holds should allow complete merchant prefixes: %+v",view)
    }
	if _,err=s.checkpoint(checkpointRequest{});err!=nil{t.Fatal(err)}
	if _,err=s.fileCounter(counterFiling{12,[]counterReturn{first,{ID:"unknown",Counterfoil:first.Counterfoil}}});err==nil {t.Fatal("partial filing")}
	if s.entries["aa"].Done {t.Fatal("partial commit")}
	path:=s.path
	s.log.Close()
	s,err=openSpool(path);if err!=nil{t.Fatal(err)}
	defer func(){s.log.Close()}()
	if _,err=s.fileCounter(counterFiling{12,[]counterReturn{first}});err==nil{t.Fatal("grant survived process loss")}
	rows,err=s.checkout(counterRequest{lane,12,10,2})
	if err!=nil || len(rows)!=2 || rows[0].Counterfoil==first.Counterfoil || rows[1].MessageID!="ab"{t.Fatal(rows,err)}
	closes:=[]counterReturn{{ID:"aa",Counterfoil:rows[0].Counterfoil},{ID:"ab",Counterfoil:rows[1].Counterfoil}}
	if _,err=s.fileCounter(counterFiling{13,closes});err!=nil{t.Fatal(err)}
	if _,err=s.checkpoint(checkpointRequest{});err!=nil{t.Fatal(err)}
	s.log.Close()
	s,err=openSpool(path);if err!=nil{t.Fatal(err)}
	stamp:=s.end
	if _,err=s.fileCounter(counterFiling{200,closes});err!=nil || s.end!=stamp{t.Fatal("original filed receipt not recoverable",err)}
	rows,err=s.checkout(counterRequest{lane,17,10,1})
	if err!=nil||len(rows)!=1||rows[0].Lease<=b[0].Lease||rows[0].Counterfoil!=""{t.Fatal("legacy successor lost its durable fence",rows,err)}
	if err=s.confirm([]confirmation{{ID:"ba",Lease:b[0].Lease}});err==nil{t.Fatal("old durable owner could still close")}
	if _,err=s.fileCounter(counterFiling{20,[]counterReturn{{ID:"ba",Lease:rows[0].Lease}}});err!=nil{t.Fatal(err)}
}

func TestReservedSpoolPublishesExactArchiveAndReopensWithOrdinaryReader(t *testing.T) {
    s:=spoolFor(t)
    if err:=s.writer.SetExtent(65536);err!=nil{t.Fatal(err)}
    deliveries:=examples(t,"overnight")
    if err:=s.enqueue(deliveries);err!=nil{t.Fatal(err)}
    before,err:=s.deskCut();if err!=nil{t.Fatal(err)}
    st,err:=s.log.Stat();if err!=nil||st.Size()<=before.Bytes{t.Fatal(st,err)}
    snapshot,err:=s.checkpoint(checkpointRequest{});if err!=nil{t.Fatal(err)}
    if snapshot.Original.Bytes!=before.Bytes||snapshot.Original.Journal!=before.Seal{t.Fatal("reserved suffix entered archive",snapshot,before)}
    leased,err:=s.take("night",1000,60,2);if err!=nil||len(leased)==0{t.Fatal(leased,err)}
    cut,err:=s.deskCut();if err!=nil{t.Fatal(err)}
    path:=s.path;s.log.Close()
    again,err:=openSpool(path);if err!=nil{t.Fatal(err)}
    defer again.log.Close()
    restored,err:=again.deskCut();if err!=nil||restored!=cut{t.Fatal(restored,cut,err)}
    if err=again.confirm([]confirmation{{ID:leased[0].MessageID,Lease:leased[0].Lease}});err!=nil{t.Fatal(err)}
    if !again.entries[leased[0].MessageID].Done{t.Fatal("unfiled legacy handback")}
}

func TestFiledFailureCanBeReadAfterCustodyChanges(t *testing.T) {
	path := filepath.Join(t.TempDir(), "carrier")
	s, err := openSpool(path)
	if err != nil { t.Fatal(err) }
	defer func() { s.log.Close() }()
	send := Delivery{"F71", "east", "merchant-copy", 0, json.RawMessage(`{"segment_code":"Tide"}`)}
	if err := s.enqueue([]Delivery{send}); err != nil { t.Fatal(err) }
	take := func(at int64) uint64 {
		rows, err := s.take(send.Partition, at, 60, 1)
		if err != nil || len(rows) != 1 { t.Fatal(rows, err) }
		return rows[0].Lease
	}
	notice := failedAttempt{send.MessageID, take(100), 101, "writer-busy", "Tide/17"}
	first, err := s.failAttempt(notice)
	if err != nil || first.Mode != "deferred" { t.Fatal(first, err) }
	next := take(first.Available)
	if next <= notice.Lease { t.Fatal("carrier kept obsolete custody fence") }
	for phase := 0; phase < 3; phase++ {
		end := s.end
		repeated, err := s.failAttempt(notice)
		if err != nil || repeated != first { t.Fatalf("phase %d: %v %v", phase, repeated, err) }
		changed := notice
		changed.Category = "region-offline"
		if _, err = s.failAttempt(changed); err != conflict { t.Fatal("changed copy", err) }
		unfiled := notice
		unfiled.Incident = "Tide/18"
		if _, err = s.failAttempt(unfiled); err != conflict { t.Fatal("obsolete new notice", err) }
		if end != s.end { t.Fatal("reading a filed notice changed the carrier journal") }
		switch phase {
		case 0:
			if _, err = s.checkpoint(checkpointRequest{}); err != nil { t.Fatal(err) }
			if err = s.log.Close(); err != nil { t.Fatal(err) }
			s, err = openSpool(path)
			if err != nil { t.Fatal(err) }
		case 1:
			if err = s.confirm([]confirmation{{ID: send.MessageID, Lease: next}}); err != nil { t.Fatal(err) }
		}
	}
}

func TestCommercialAgeAfterHandoff(t *testing.T) {
    states:=[]custodyPosition{
        {Trace:"A",Carrier:"first",Lane:"north",Entered:50,Due:50,Closed:true},
        {Trace:"A",Carrier:"next",Lane:"north",Entered:70,Due:200},
        {Trace:"B",Carrier:"held",Lane:"east",Entered:80,Due:80,Until:120},
    }
    view,err:=exposureAt([]string{"missing","B","A"},states,100,[]int64{25,50})
    if err!=nil{t.Fatal(err)}
    if len(view.Entries)!=3||view.Dispositions["scheduled"]!=1||view.Dispositions["in custody"]!=1||view.Dispositions["unseen"]!=1{
        t.Fatalf("incorrect merchant dispositions: %+v",view)
    }
    first:=view.Entries[0]
    if first.Copies!=2||first.Retired!=1||*first.Age!=50||*first.Band!=2||view.Bands[0]!=1{
        t.Fatalf("replacement misattributed: %+v",view)
    }
    expired,err:=exposureAt([]string{"A","B"},states,120,[]int64{25,50})
    if err!=nil||expired.Dispositions["available"]!=1{t.Fatalf("lease boundary: %+v %v",expired,err)}
}
