// The persistent line-oriented gateway preserves order within a merchant.
package main

import (
    "bufio"
    "bytes"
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

func listen(socket,service,db string,count int) error {
    if count<1 || count>16{return fmt.Errorf("worker count outside 1..16")}
    pool:=make(chan *worker,count)
    for i:=0;i<count;i++{
        w,err:=startWorker(service,db);if err!=nil{return err};pool<-w
    }
    ln,err:=net.Listen("unix",socket+".opening");if err!=nil{return err}
    defer ln.Close()
    if err=os.Chmod(socket+".opening",0666);err!=nil{return err}
    if err=os.Rename(socket+".opening",socket);err!=nil{return err}
    srv:=http.Server{ReadHeaderTimeout:2*time.Second,Handler:http.HandlerFunc(func(out http.ResponseWriter,r *http.Request){
        if r.Method!="POST" || r.URL.Path!="/dispatch"{http.NotFound(out,r);return}
        data,readErr:=io.ReadAll(http.MaxBytesReader(out,r.Body,4<<20))
        if readErr!=nil || !json.Valid(data){http.Error(out,"invalid request",400);return}
        var compact bytes.Buffer
        if err:=json.Compact(&compact,data);err!=nil{http.Error(out,"invalid JSON",400);return}
        var w *worker
        select{case w=<-pool:case <-r.Context().Done():return}
        _,err:=fmt.Fprintf(w.input,"%s\n",compact.Bytes())
        var answer []byte
        if err==nil{answer,err=w.replies.ReadBytes('\n')}
        if err!=nil{
            w.input.Close(); w.cmd.Process.Kill();w.cmd.Wait()
            replacement,e:=startWorker(service,db);if e==nil{pool<-replacement}
            http.Error(out,"business worker terminated",502);return
        }
        pool<-w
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
