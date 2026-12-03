package main
import(
    "archcourt.local/platform/services/gateway-edge/src/filings"
    "encoding/json"
    "flag"
    "fmt"
    "log"
    "net/http"
    "time"
)

func main(){
    addr:=flag.String("listen",":8080","listen address")
    broker:=flag.String("broker","http://dispatcher:8081","enqueue endpoint")
    file:=flag.String("admissions","/state/admissions.log","merchant receipt window")
    extent:=flag.Int64("journal-extent",0,"written bytes reserved per admission journal extent")
    flag.Parse()
    registry,err:=openRegistry(*file);if err!=nil{log.Fatal(err)}
    defer registry.log.file.Close()
    if err:=registry.log.writer.SetExtent(*extent);err!=nil{log.Fatal(err)}
    c:=&http.Client{Timeout:8*time.Second}
    mux:=http.NewServeMux()
    registry.mountRegister(mux)
    office,err:=filings.Open(*file+".filings");if err!=nil{log.Fatal(err)}
    carrier:=gatewayCarrier{registry,c,*broker}
    carrier.mount(mux,office)
    mux.HandleFunc("GET /health",func(w http.ResponseWriter,r *http.Request){fmt.Fprintln(w,"ok")})
    mux.HandleFunc("POST /v1/orders",func(w http.ResponseWriter,r *http.Request){
        var packet incoming
        if e:=json.NewDecoder(http.MaxBytesReader(w,r.Body,8<<20)).Decode(&packet);e!=nil||packet.normalize()!=nil||len(packet.Orders)==0||len(packet.Orders)>1024{
            http.Error(w,"invalid admission batch",422);return
        }
        body,ids,e:=carrier.Prepare(packet.Orders,packet.Now)
        if e!=nil{failAdmission(w,e);return}
        if e=carrier.Send(body);e!=nil{failAdmission(w,e);return}
        w.Header().Set("Content-Type","application/json");json.NewEncoder(w).Encode(map[string]any{"receipts":ids})
    })
    s:=&http.Server{Addr:*addr,Handler:mux,ReadHeaderTimeout:5*time.Second}
    log.Fatal(s.ListenAndServe())
}
