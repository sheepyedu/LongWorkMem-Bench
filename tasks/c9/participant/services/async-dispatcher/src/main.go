package main

import(
    "encoding/json"
    "errors"
    "flag"
    "log"
    "net/http"
    "time"
)

func main(){
    addr:=flag.String("listen",":8081","listen address")
    db:=flag.String("journal","dispatch.log","delivery journal")
    extent:=flag.Int64("journal-extent",0,"written bytes reserved per carrier journal extent")
    flag.Parse()
    q,e:=openSpool(*db);if e!=nil{log.Fatal(e)}
    if err:=q.writer.SetExtent(*extent);err!=nil{log.Fatal(err)}
    mux:=http.NewServeMux()
    mux.HandleFunc("GET /health",func(w http.ResponseWriter,r *http.Request){w.Write([]byte("ok\n"))})
    mux.HandleFunc("POST /v1/{op}",func(w http.ResponseWriter,r *http.Request){
        defer r.Body.Close()
        dec:=json.NewDecoder(http.MaxBytesReader(w,r.Body,8<<20))
        var err error;var out any=map[string]bool{"accepted":true}
        switch r.PathValue("op"){
        case "counter-checkout":var a counterRequest;err=dec.Decode(&a);if err==nil{out,err=q.checkout(a)}
        case "counter-file":var a counterFiling;err=dec.Decode(&a);if err==nil{out,err=q.fileCounter(a)}
        case "desk-cut":out,err=q.deskCut()
        case "exposure-register":var a ageingRequest;err=dec.Decode(&a);if err==nil{out,err=inspectAgeing(q.path,a)}
        case "custody-window":var a custodyRequest;err=dec.Decode(&a);if err==nil{out,err=inspectCustody(q.path,a)}
        case "journal-checkpoint":var a checkpointRequest;err=dec.Decode(&a);if err==nil{out,err=q.checkpoint(a)}
        case "journal-comparison":var a bridgeRequest;err=dec.Decode(&a);if err==nil{out,err=q.compareClosed(a)}
        case "journal-editions":var a archiveQuery;err=dec.Decode(&a);if err==nil{out,err=q.archivePage(a)}
        case "enqueue":var a []Delivery;err=dec.Decode(&a);if err==nil{err=q.enqueue(a)}
        case "reject":var a failedAttempt;err=dec.Decode(&a);if err==nil{out,err=q.failAttempt(a)}
        case "return-calendar":var a calendarQuery;err=dec.Decode(&a);if err==nil{out,err=q.calendar(a)}
        case "offsets":var a offsetQuery;err=dec.Decode(&a);if err==nil{out,err=q.page(a)}
        case "handoff":var a handoffBatch;err=dec.Decode(&a);if err==nil{out,err=q.handoff(a)}
        case "backlog":var a struct{Partition string; Now int64};err=dec.Decode(&a);if err==nil{out=q.report(a.Partition,a.Now)}
        case "returns":var a struct{Trace string;After string;Limit int};err=dec.Decode(&a);if err==nil{out,err=q.returns(a.Trace,a.After,a.Limit)}
        case "redrive":var a redrive;err=dec.Decode(&a);if err==nil{var id string;id,err=q.redrive(a);out=map[string]string{"delivery_id":id}}
        case "shift-exchange":var a shiftExchange;err=dec.Decode(&a);if err==nil{out,err=q.exchange(a)}
        case "take":var a struct{Partition string;Now,TTL int64;Limit int};err=dec.Decode(&a);if err==nil{out,err=q.take(a.Partition,a.Now,a.TTL,a.Limit)}
        case "confirm":var a []confirmation;err=dec.Decode(&a);if err==nil{err=q.confirm(a)}
        default:http.NotFound(w,r);return
        }
        if err!=nil{status:=400;if errors.Is(err,conflict){status=409};http.Error(w,err.Error(),status);return}
        w.Header().Set("Content-Type","application/json")
        json.NewEncoder(w).Encode(out)
    })
    server:=&http.Server{Addr:*addr,Handler:mux,ReadHeaderTimeout:5*time.Second}
    log.Fatal(server.ListenAndServe())
}
