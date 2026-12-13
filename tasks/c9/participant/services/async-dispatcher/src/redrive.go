package main
import(
    "encoding/json"
    "errors"
    "fmt"
)
type redrive struct {
    Source string `json:"source"`
    Ticket string `json:"ticket"`
    Release int64 `json:"release_at"`
}

func(s *spool) redrive(r redrive) (string,error) {
    s.mu.Lock()
    old:=s.entries[r.Source]
    if old==nil {
        for _,key:=range s.order {
            if s.entries[key].Item.Trace==r.Source{old=s.entries[key];break}
        }
    }
    if old==nil {s.mu.Unlock();return "",errors.New("unknown delivery")}
    fresh,loadErr:=s.delivery(old)
    s.mu.Unlock()
    if loadErr!=nil{return "",loadErr}
    if r.Ticket==""||r.Release<fresh.Available {return "",errors.New("invalid release instruction")}
    var fields map[string]json.RawMessage
    if e:=json.Unmarshal(fresh.Body,&fields);e!=nil{return "",e}
    attempt,_:=json.Marshal(r.Ticket)
    fields["carrier_ticket"]=attempt
    b,e:=json.Marshal(fields);if e!=nil{return "",e}
    fresh.Body=b;fresh.MessageID=fmt.Sprintf("%s:return:%s",r.Source,r.Ticket);fresh.Available=r.Release
    return fresh.MessageID,s.enqueue([]Delivery{fresh})
}
