package main
import("errors";"fmt";"crypto/sha256";"encoding/hex";"encoding/json";"archcourt.local/platform/services/gateway-edge/src/wire")

// A consumer can atomically close a lease and submit consecutive downstream notices.
// Crash recovery must observe either both durable transitions or neither.
type handoffBatch struct{
    Source string `json:"source"`
    Lease uint64 `json:"lease"`
    Notices []Delivery `json:"notices"`
}
type handoffReply struct{
    Source string `json:"source"`
    Accepted []string `json:"accepted"`
}
func(s *spool) handoff(r handoffBatch)(handoffReply,error){
    if r.Source==""||r.Lease==0||len(r.Notices)>256{return handoffReply{},errors.New("invalid carrier handoff")}
    s.mu.Lock();defer s.mu.Unlock()
    e:=s.entries[r.Source]
    if e==nil||e.Token!=r.Lease{return handoffReply{},conflict}
    terms,err:=json.Marshal(r.Notices);if err!=nil{return handoffReply{},err}
    terms,err=wire.Normalize(terms);if err!=nil{return handoffReply{},err}
    digest:=sha256.Sum256(terms);signature:=hex.EncodeToString(digest[:])
    if e.Done && e.Handoff!=signature{return handoffReply{},conflict}
    pending:=map[string]Delivery{}
    ops:=make([]change,0,len(r.Notices)+1)
    reply:=handoffReply{Source:r.Source,Accepted:[]string{}}
    for i:=range r.Notices {
        item:=r.Notices[i]
        if item.MessageID==""||item.MessageID==r.Source||item.Partition==""||len(item.Body)==0{return handoffReply{},errors.New("invalid routed notice")}
        if _,duplicate:=pending[item.MessageID];duplicate{return handoffReply{},fmt.Errorf("repeated notice %s",item.MessageID)}
        pending[item.MessageID]=item
        old:=s.entries[item.MessageID]
        if old==nil {
            if e.Done{return handoffReply{},conflict}
            ops=append(ops,change{Kind:"put",Item:&r.Notices[i]})
        }else{
            previous,err:=s.delivery(old);if err!=nil{return handoffReply{},err}
            if previous.Trace!=item.Trace||previous.Partition!=item.Partition||!sameBody(previous.Body,item.Body){
                return handoffReply{},conflict
            }
        }
        reply.Accepted=append(reply.Accepted,item.MessageID)
    }
    if !e.Done{ops=append(ops,change{Kind:"handoff",ID:r.Source,Receipt:signature})}
    if len(ops)>0{
        if err:=s.atomicGroup(ops);err!=nil{return handoffReply{},err}
    }
    return reply,nil
}
