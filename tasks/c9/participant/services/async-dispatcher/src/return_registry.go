package main

import("encoding/json";"errors";"sort")

type returnRecord struct{
    Return string `json:"return_ticket"`
    Carrier string `json:"delivery_id"`
    Origin string `json:"trace_ref"`
    Lane string `json:"routing_class"`
    Epoch int64 `json:"released_at"`
    Confirmed bool `json:"confirmed"`
}
func(s *spool) returns(trace string,after string,limit int)([]returnRecord,error){
    if limit<1||limit>256{return nil,errors.New("registry page out of bounds")}
    s.mu.Lock();defer s.mu.Unlock()
    found:=[]returnRecord{}
    for key,item:=range s.entries{
        if item.Item.Trace!=trace||key<=after{continue}
        var meta struct{Ticket string `json:"carrier_ticket"`}
        view,e:=s.delivery(item);if e!=nil{return nil,e}
        if e:=json.Unmarshal(view.Body,&meta);e!=nil{return nil,e}
        if meta.Ticket==""{continue}
        found=append(found,returnRecord{meta.Ticket,key,trace,item.Item.Partition,item.Item.Available,item.Done})
    }
    sort.Slice(found,func(i,j int)bool{return found[i].Carrier<found[j].Carrier})
    if len(found)>limit{found=found[:limit]}
    return found,nil
}
