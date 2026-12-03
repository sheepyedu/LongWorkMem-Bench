package main
import(
    "bytes"
    "encoding/json"
    "net/http"
)

// Closing-file import is atomic at the protocol boundary. A repeated file may mix signed and new lines.
func(s *state) closeFile(w http.ResponseWriter,r *http.Request) {
    var docs []voucher
    if err:=json.NewDecoder(http.MaxBytesReader(w,r.Body,4<<20)).Decode(&docs);err!=nil||len(docs)==0||len(docs)>1024{
        http.Error(w,"ERR_FORM",422);return
    }
    s.mu.Lock();defer s.mu.Unlock()
    pending:=map[string]voucher{};last:=map[string]int64{}
    repeated:=[]string{}
    ids:=make([]string,0,len(docs));var buf bytes.Buffer
    for _,doc:=range docs{
        if doc.Customer==""||doc.Key==""||doc.Principal!=doc.Proceeds+doc.Commission ||
           (doc.Format!="legacy"&&doc.Format!="current"){http.Error(w,"ERR_RECON_MISMATCH_BATCH_19",422);return}
        id:=receipt(doc);ids=append(ids,id)
        old,seen:=pending[id];if !seen {old,seen=s.rows[id];if seen{repeated=append(repeated,id)}}
        if seen {if old!=doc{http.Error(w,"ERR_PRIOR_RECEIPT",409);return};continue}
        highest,ok:=last[doc.Customer];if !ok{highest=s.frontier[doc.Customer]}
        if doc.Sequence<=highest{http.Error(w,"ERR_BATCH_ORDER",409);return}
        last[doc.Customer]=doc.Sequence
        pending[id]=doc
        if err:=json.NewEncoder(&buf).Encode(doc);err!=nil{http.Error(w,"ERR_FORM",422);return}
    }
    if buf.Len()>0 {
        if _,err:=s.file.Write(buf.Bytes());err!=nil{http.Error(w,"ERR_STORE",503);return}
        if err:=s.file.Sync();err!=nil{http.Error(w,"ERR_STORE",503);return}
        newly:=make([]string,0,len(pending))
        for _,doc:=range docs{if _,ok:=pending[receipt(doc)];ok{s.remember(doc);newly=append(newly,doc.Key);delete(pending,receipt(doc))}}
        if err:=s.witness(newly);err!=nil{http.Error(w,"ERR_WITNESS",503);return}
    }
    checkpoint(s.file.Name())
    stopped,err:=s.interceptReply(w,ids,repeated)
    if err!=nil{http.Error(w,"ERR_WITNESS",503);return};if stopped{return}
    json.NewEncoder(w).Encode(map[string]any{"receipts":ids})
}
