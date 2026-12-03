package main

import(
    "encoding/json"
    "errors"
    "fmt"
)

type failedAttempt struct {
    Source string `json:"delivery_id"`
    Lease uint64 `json:"lease"`
    FailedAt int64 `json:"at"`
    Category string `json:"category"`
    Incident string `json:"incident"`
}
type retryDisposition struct{
    Mode string `json:"mode"`
    Source string `json:"source"`
    Available int64 `json:"available"`
    Next string `json:"successor,omitempty"`
}

func(s *spool) failAttempt(r failedAttempt)(retryDisposition,error){
    if r.Source==""||r.Incident==""||len(r.Incident)>160||r.Lease==0{return retryDisposition{},errors.New("missing failed attempt identity")}
    switch r.Category{case "counterparty-unavailable","region-offline","writer-busy","schema-dispute":default:return retryDisposition{},errors.New("unknown failure class")}
    s.mu.Lock();defer s.mu.Unlock()
    original:=s.entries[r.Source]
    if original==nil{return retryDisposition{},errors.New("unknown original delivery")}
    if old,exists:=s.failedNotices[r.Incident];exists{
        if old.Request!=r{return retryDisposition{},conflict}
        return old.Result,nil
    }
    if original.Token!=r.Lease || original.Done || original.Until==0{return retryDisposition{},conflict}
    actions:=[]change{}
    result:=retryDisposition{Source:r.Source}
    if r.Lease<ordinaryClock.LocalAttempts&&r.Category!="schema-dispute"{
        when,err:=ordinaryClock.delayed(r.FailedAt,r.Lease,r.Source)
        if err!=nil{return result,err}
        result.Mode="deferred";result.Available=when
        actions=append(actions,change{Kind:"retry",ID:r.Source,Until:when})
    }else{
        when,err:=ordinaryClock.nextClose(r.FailedAt);if err!=nil{return result,err}
        next,err:=s.delivery(original);if err!=nil{return result,err};next.MessageID=fmt.Sprintf("%s/close/%d/%s",r.Source,r.Lease,r.Incident)
        next.Available=when
        var wire map[string]json.RawMessage
        if err=json.Unmarshal(next.Body,&wire);err!=nil{return result,err}
        v,_:=json.Marshal(r.Incident);wire["carrier_ticket"]=v
        next.Body,err=json.Marshal(wire);if err!=nil{return result,err}
        if _,exists:=s.entries[next.MessageID];exists{return result,conflict}
        result.Mode="next-close";result.Available=when;result.Next=next.MessageID
        actions=append(actions,change{Kind:"put",Item:&next},change{Kind:"ack",ID:r.Source})
    }
    note:=failureNotice{Request:r,Result:result}
    actions=append(actions,change{Kind:"failed-attempt",ID:r.Source,Failure:&note})
    if err:=s.atomicGroup(actions);err!=nil{return result,err}
    return result,nil
}

type failureNotice struct{
    Request failedAttempt `json:"request"`
    Result retryDisposition `json:"result"`
}
