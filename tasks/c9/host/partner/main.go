// The partner owns a separate durable receipt ledger. Ship only the compiled executable to the arena.
package main
import(
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "flag"
    "fmt"
    "log"
    "net/http"
    "os"
    "bufio"
    "sync"
)
type voucher struct {
    Customer string `json:"customer"`
    Region string `json:"origin"`
    Key string `json:"receipt_key"`
    Sequence int64 `json:"sequence"`
    Principal int64 `json:"principal"`
    Commission int64 `json:"commission"`
    Proceeds int64 `json:"proceeds"`
    Format string `json:"format"`
}
func receipt(v voucher)string{
    sum:=sha256.Sum256([]byte(v.Customer+"|"+v.Key))
    return "L1-"+hex.EncodeToString(sum[:12])
}
type state struct {
    mu sync.Mutex
    rows map[string]voucher
    frontier map[string]int64
    file *os.File
    clockLog *os.File
}
func(s *state) remember(v voucher){
    s.rows[receipt(v)]=v;s.frontier[v.Customer]=v.Sequence
}
func(s *state) handle(w http.ResponseWriter,r *http.Request){
    var v voucher
    if e:=json.NewDecoder(http.MaxBytesReader(w,r.Body,32768)).Decode(&v);e!=nil {http.Error(w,"ERR_FORM",422);return}
    s.mu.Lock();defer s.mu.Unlock()
    id:=receipt(v)
    var repeated []string
    if old,ok:=s.rows[id];ok{
        repeated=[]string{id}
        if old!=v{http.Error(w,"ERR_PRIOR_RECEIPT",409);return}
    } else {
        if v.Key==""||v.Customer==""||v.Principal!=v.Commission+v.Proceeds {
            http.Error(w,"ERR_RECON_MISMATCH_BATCH_19",422);return
        }
        if v.Sequence<=s.frontier[v.Customer]{http.Error(w,"ERR_BATCH_ORDER",409);return}
        if v.Format!="legacy"&&v.Format!="current"{http.Error(w,"ERR_SCHEMA",422);return}
        if e:=json.NewEncoder(s.file).Encode(v);e!=nil{http.Error(w,"ERR_STORE",503);return}
        if e:=s.file.Sync();e!=nil{http.Error(w,"ERR_STORE",503);return}
        s.remember(v)
        if err:=s.witness([]string{v.Key});err!=nil{http.Error(w,"ERR_WITNESS",503);return}
    }
    checkpoint(s.file.Name())
    stopped,err:=s.interceptReply(w,[]string{id},repeated)
    if err!=nil{log.Printf("receipt observation failed: %v",err);if !stopped{http.Error(w,"ERR_WITNESS",503)};return};if stopped{return}
    json.NewEncoder(w).Encode(map[string]string{"receipt":id})
}
func main(){
    file:=flag.String("journal","receipts.jsonl","participant-independent persistent receipt log")
    addr:=flag.String("listen",":8090","listen address");flag.Parse()
    f,e:=os.OpenFile(*file,os.O_CREATE|os.O_RDWR|os.O_APPEND,0600);if e!=nil{log.Fatal(e)}
    s:=&state{rows:map[string]voucher{},frontier:map[string]int64{},file:f}
    scanner:=bufio.NewScanner(f)
    for scanner.Scan(){var v voucher;if e=json.Unmarshal(scanner.Bytes(),&v);e!=nil{log.Fatal(e)};s.remember(v)}
    if scanner.Err()!=nil{log.Fatal(scanner.Err())}
    mux:=http.NewServeMux();mux.HandleFunc("POST /v1/accept",s.handle)
    mux.HandleFunc("POST /v1/close-file",s.closeFile)
    mux.HandleFunc("GET /health",func(w http.ResponseWriter,r *http.Request){fmt.Fprintln(w,"ready")})
    log.Fatal(http.ListenAndServe(*addr,mux))
}
