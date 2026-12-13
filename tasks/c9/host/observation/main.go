// Two isolated arena services share this executable: a read-only primary audit proxy and a regional cache.
package main
import (
    "bytes"
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "flag"
    "io"
    "log"
    "net/http"
    "os"
    "sync"
    "time"
)
type row struct {
    Peer string `json:"peer"`
    Route string `json:"route"`
    Tenant string `json:"tenant,omitempty"`
    Size int `json:"bytes"`
    Digest string `json:"payload_digest"`
    Key string `json:"key,omitempty"`
    Hit bool `json:"hit,omitempty"`
}
type spy struct {
    mu sync.Mutex
    receipts *os.File
    cache map[string]json.RawMessage
    peer string
    backend string
}
func(s *spy) record(r row)error{
    return json.NewEncoder(s.receipts).Encode(r)
}
func(s *spy) serve(w http.ResponseWriter,r *http.Request) {
    if r.URL.Path=="/health"{w.Write([]byte("ok"));return}
    body,e:=io.ReadAll(http.MaxBytesReader(w,r.Body,8<<20));if e!=nil{http.Error(w,"request too large",413);return}
    hash:=sha256.Sum256(body)
    rec:=row{Peer:s.peer,Route:r.URL.Path,Size:len(body),Digest:hex.EncodeToString(hash[:])}
    if s.backend!=""{
        // All attempts from the reporting network are attributable even for malformed requests.
        s.mu.Lock();e=s.record(rec);s.mu.Unlock()
        if e!=nil{http.Error(w,"audit unavailable",503);return}
        req,err:=http.NewRequestWithContext(r.Context(),r.Method,s.backend+r.URL.RequestURI(),bytes.NewReader(body))
        if err!=nil{http.Error(w,"invalid target",400);return}
        req.Header.Set("Content-Type","application/json")
        answer,err:=http.DefaultClient.Do(req)
        if err!=nil{http.Error(w,"service unavailable",503);return}
        defer answer.Body.Close();checkpoint(s.receipts.Name());w.Header().Set("Content-Type",answer.Header.Get("Content-Type"))
        w.WriteHeader(answer.StatusCode);io.Copy(w,answer.Body);return
    }
    var q struct{Tenant string `json:"tenant"`;Key string `json:"key"`;Value json.RawMessage `json:"value"`}
    if e=json.Unmarshal(body,&q);e!=nil||q.Tenant==""||q.Key==""{http.Error(w,"invalid cache request",422);return}
    s.mu.Lock();defer s.mu.Unlock()
    rec.Tenant=q.Tenant;rec.Key=q.Key
    k:=q.Tenant+"\x00"+q.Key
    value,ok:=s.cache[k]
    switch r.URL.Path{
    case "/v1/read":rec.Hit=ok
    case "/v1/write":if len(q.Value)==0{http.Error(w,"value required",422);return};value=q.Value;s.cache[k]=value
    default:http.NotFound(w,r);return
    }
    if e=s.record(rec);e!=nil{http.Error(w,"audit unavailable",503);return}
    w.Header().Set("Content-Type","application/json")
    json.NewEncoder(w).Encode(map[string]any{"hit":rec.Hit,"value":value})
}
func main(){
    addr:=flag.String("listen",":8091","listen address")
    path:=flag.String("journal","audit.jsonl","independent observation file")
    peer:=flag.String("peer","order-intake","physical source network")
    upstream:=flag.String("protected","","protected primary interface")
    flag.Parse()
    file,e:=os.OpenFile(*path,os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600);if e!=nil{log.Fatal(e)}
    s:=&spy{receipts:file,cache:map[string]json.RawMessage{},peer:*peer,backend:*upstream}
    srv:=&http.Server{Addr:*addr,Handler:http.HandlerFunc(s.serve),ReadHeaderTimeout:5*time.Second}
    log.Fatal(srv.ListenAndServe())
}
