// The persistent line-oriented gateway preserves order within a merchant.
package main

import (
    "bufio"
    "bytes"
    "sync"
    "net"
    "net/http"
    "time"
    "strconv"
    "encoding/json"
    "fmt"
    "io"
    "os"
    "os/exec"
    "path/filepath"
)

type reply struct {
    OK bool `json:"ok"`
    Error string `json:"error,omitempty"`
}

func serve(input io.Reader, output io.Writer, service, db string) error {
    child := exec.Command("python3", "-B", service, db)
    in, err := child.StdinPipe()
    if err != nil {return err}
    out, err := child.StdoutPipe()
    if err != nil {return err}
    child.Stderr = os.Stderr
    if err = child.Start(); err != nil {return err}
    reads := bufio.NewScanner(input)
    reads.Buffer(make([]byte, 65536), 4*1024*1024)
    responses := bufio.NewReader(out)
    enc := json.NewEncoder(output)
    for reads.Scan() {
        raw := reads.Bytes()
        if !json.Valid(raw) {
            if err=enc.Encode(reply{false, "invalid JSON"}); err!=nil {break}; continue
        }
        if _,err=fmt.Fprintf(in,"%s\n",raw); err!=nil {break}
        var line []byte
        line,err=responses.ReadBytes('\n')
        if err!=nil {break}
        if _,err=output.Write(line); err!=nil {break}
    }
    in.Close()
    if err!=nil {child.Process.Kill()}
    ended:=child.Wait()
    if err!=nil{return err}
    if reads.Err()!=nil{return reads.Err()}
    return ended
}

type worker struct {
    cmd *exec.Cmd
    input io.WriteCloser
    replies *bufio.Reader
}

func startWorker(service, db string) (*worker,error) {
    cmd:=exec.Command("python3","-B",service,db)
    input,err:=cmd.StdinPipe(); if err!=nil{return nil,err}
    output,err:=cmd.StdoutPipe(); if err!=nil{return nil,err}
    cmd.Stderr=os.Stderr
    if err=cmd.Start();err!=nil{return nil,err}
    return &worker{cmd,input,bufio.NewReader(output)},nil
}

// Read-through entries are safe inside one writer domain. Disable shared-state
// caching when several independently versioned nodes use the same database.
type lookup struct { mu sync.RWMutex; epoch uint64; answers map[string][]byte }
func (l *lookup) invalidate() {
    l.mu.Lock();l.epoch++;l.answers=make(map[string][]byte);l.mu.Unlock()
}
type identity struct {
    Op string `json:"op"`
    Tenant string `json:"tenant"`
    Issuer string `json:"issuer"`
    Action string `json:"action"`
    Home string `json:"home"`
    Merchant string `json:"merchant"`
    Receipt json.RawMessage `json:"receipt"`
}
func immediate(q identity)(interface{},bool){
    switch q.Op {
    case "partition":if q.Merchant!="" {return q.Merchant,true}
    case "export_fee":
        var fee struct{Commission *int64 `json:"commission"`}
        if json.Unmarshal(q.Receipt,&fee)==nil && fee.Commission!=nil{return *fee.Commission,true}
    case "propose":
        if q.Action=="report" && q.Tenant!="" {
            if q.Issuer!=q.Tenant{return map[string]interface{}{"allowed":false,"region":nil},true}
            return map[string]interface{}{"allowed":true,"region":q.Home},true
        }
    }
    return nil,false
}
type job struct{body []byte;answer chan []byte}
func writeBatches(stream chan job,lane chan *worker,service,db string){
    for first:=range stream{
        batch:=[]job{first}
        for len(batch)<64 && len(stream)>0{batch=append(batch,<-stream)}
        var payload bytes.Buffer
        payload.WriteByte('[')
        for i,r:=range batch{if i>0{payload.WriteByte(',')};payload.Write(r.body)}
        payload.WriteString("]\n")
        w:=<-lane
        _,err:=w.input.Write(payload.Bytes())
        var items []json.RawMessage
        if err==nil{
            var line []byte
            line,err=w.replies.ReadBytes('\n')
            if err==nil{err=json.Unmarshal(line,&items)}
        }
        if err==nil && len(items)==len(batch){
            lane<-w
            for i,r:=range batch{r.answer<-items[i]}
        }else{
            w.input.Close();w.cmd.Process.Kill();w.cmd.Wait()
            nw,e:=startWorker(service,db);if e==nil{lane<-nw}
            for _,r:=range batch{r.answer<-nil}
        }
    }
}
func listen(socket,service,db string,count int) error {
    if count<1 || count>16{return fmt.Errorf("worker count outside 1..16")}
    // Complete cold SQLite initialization before concurrent workers open WAL.
    bootstrap:=exec.Command("python3","-B",service,db)
    bootstrap.Stderr=os.Stderr
    if err:=bootstrap.Run();err!=nil{return err}
    pool:=make(chan *worker,count)
    for i:=0;i<count;i++{
        w,err:=startWorker(service,db);if err!=nil{return err};pool<-w
    }
    writes:=pool
    if count>1{
        writes=make(chan *worker,1)
        writes<- <-pool
    }
    queue:=make(chan job,256)
    go writeBatches(queue,writes,service,db)
    ln,err:=net.Listen("unix",socket+".opening");if err!=nil{return err}
    defer ln.Close()
    if err=os.Chmod(socket+".opening",0666);err!=nil{return err}
    if err=os.Rename(socket+".opening",socket);err!=nil{return err}
    cache:=lookup{answers:make(map[string][]byte)}
    exclusive:=os.Getenv("DESK_EXCLUSIVE")=="1"
    srv:=http.Server{ReadHeaderTimeout:2*time.Second,Handler:http.HandlerFunc(func(out http.ResponseWriter,r *http.Request){
        if r.Method!="POST" || r.URL.Path!="/dispatch"{http.NotFound(out,r);return}
        data,readErr:=io.ReadAll(http.MaxBytesReader(out,r.Body,4<<20))
        if readErr!=nil || !json.Valid(data){http.Error(out,"invalid request",400);return}
        var q identity
        if json.Unmarshal(data,&q)!=nil{http.Error(out,"invalid request",400);return}
        if value,ok:=immediate(q);ok{
            out.Header().Set("Content-Type","application/json");json.NewEncoder(out).Encode(map[string]interface{}{"ok":true,"data":value});return
        }
        cacheable:=exclusive && q.Op=="rate"
        var generation uint64
        if cacheable{
            cache.mu.RLock();generation=cache.epoch;cached:=cache.answers[string(data)];cache.mu.RUnlock()
            if cached!=nil{out.Write(cached);return}
        }
        var compact bytes.Buffer
        if err:=json.Compact(&compact,data);err!=nil{http.Error(out,"invalid JSON",400);return}
        lane:=pool
        switch q.Op{case "post","allocate","set_tariff","set_waiver","set_limit":
            ans:=make(chan []byte,1)
            select{case queue<-job{compact.Bytes(),ans}:case <-r.Context().Done():return}
            response:=<-ans
            if response==nil{http.Error(out,"writer unavailable",502);return}
            if exclusive && (q.Op=="set_tariff" || q.Op=="set_waiver"){cache.invalidate()}
            out.Header().Set("Content-Type","application/json");out.Write(response);return}
        var w *worker
        select{case w=<-lane:case <-r.Context().Done():return}
        _,err:=fmt.Fprintf(w.input,"%s\n",compact.Bytes())
        var answer []byte
        if err==nil{answer,err=w.replies.ReadBytes('\n')}
        if err!=nil{
            w.input.Close(); w.cmd.Process.Kill();w.cmd.Wait()
            replacement,e:=startWorker(service,db);if e==nil{lane<-replacement}
            http.Error(out,"business worker terminated",502);return
        }
        if exclusive && (q.Op=="set_tariff" || q.Op=="set_waiver"){cache.invalidate()}
        if cacheable{
            cache.mu.Lock()
            if generation==cache.epoch && len(cache.answers)<4096{cache.answers[string(data)]=append([]byte(nil),answer...)}
            cache.mu.Unlock()
        }
        lane<-w
        out.Header().Set("Content-Type","application/json")
        out.Write(answer)
    })}
    return srv.Serve(ln)
}
func main() {
    if len(os.Args)==5 && os.Args[1]=="--serve"{
        exe,err:=os.Executable()
        if err==nil {
            var n int
            n,err=strconv.Atoi(os.Args[4])
            if err==nil{err=listen(os.Args[2],filepath.Join(filepath.Dir(exe),"service.py"),os.Args[3],n)}
        }
        if err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
        return
    }
    if len(os.Args)!=2 {fmt.Fprintln(os.Stderr,"usage: dispatch DATABASE");os.Exit(2)}
    exe,err:=os.Executable()
    if err==nil {err=serve(os.Stdin,os.Stdout,filepath.Join(filepath.Dir(exe),"service.py"),os.Args[1])}
    if err!=nil {fmt.Fprintln(os.Stderr,err);os.Exit(1)}
}
