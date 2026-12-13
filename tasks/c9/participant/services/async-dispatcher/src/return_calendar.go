package main
import("errors";"sort")

type dayActivity struct{
    Day int64 `json:"service_day"`
    LocalRetries int `json:"local_retries"`
    ScheduledReturns int `json:"next_day_returns"`
    AcknowledgedReturns int `json:"signed_returns"`
}
type calendarQuery struct{
    From int64
    Until int64
    Partition string
}
func(s *spool) calendar(query calendarQuery)([]dayActivity,error){
    if query.From<0||query.Until<=query.From||query.Until-query.From>366*86400{return nil,errors.New("invalid failure calendar interval")}
    s.mu.Lock();defer s.mu.Unlock()
    days:=map[int64]*dayActivity{}
    for _,proof:=range s.failedNotices{
        result:=proof.Result
        if result.Available<query.From||result.Available>=query.Until{continue}
        original:=s.entries[result.Source]
        if original==nil || query.Partition!="" && original.Item.Partition!=query.Partition {continue}
        day:=result.Available/86400
        item:=days[day];if item==nil{item=&dayActivity{Day:day};days[day]=item}
        if result.Mode=="deferred"{item.LocalRetries++;continue}
        item.ScheduledReturns++
        next:=s.entries[result.Next]
        if next!=nil&&next.Done{item.AcknowledgedReturns++}
    }
    result:=make([]dayActivity,0,len(days));for _,d:=range days{result=append(result,*d)}
    sort.Slice(result,func(i,j int)bool{return result[i].Day<result[j].Day})
    return result,nil
}
