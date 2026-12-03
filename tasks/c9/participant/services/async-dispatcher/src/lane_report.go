package main

type partitionReport struct {
    Lane string `json:"lane"`
    Visible int `json:"visible"`
    Inflight int `json:"inflight"`
    Delayed int `json:"delayed"`
    Confirmed int `json:"confirmed"`
    FirstDue *int64 `json:"first_due,omitempty"`
    Offerable int `json:"offerable"`
    WaitingForPredecessor int `json:"waiting_for_predecessor"`
    NextCheckout *int64 `json:"next_checkout,omitempty"`
    OldestVisibleAge int64 `json:"oldest_visible_age"`
}

func(s *spool) report(lane string, now int64)partitionReport{
    s.mu.Lock();defer s.mu.Unlock()
    report:=partitionReport{Lane:lane}
    for _,e:=range s.entries{
        if e.Item.Partition!=lane{continue}
        switch{
        case e.Done: report.Confirmed++
        case e.custodyEnd()>now: report.Inflight++
        case e.Item.Available>now: report.Delayed++
        default:
            report.Visible++
            age:=now-e.Item.Available
            if age>report.OldestVisibleAge{report.OldestVisibleAge=age}
        }
        if !e.Done{
            d:=e.Item.Available
            if end:=e.custodyEnd();end>d{d=end}
            if report.FirstDue==nil||d<*report.FirstDue{value:=d;report.FirstDue=&value}
        }
    }
    s.index.availability(lane, now, &report)
    return report
}

// Count whole eligible prefixes. Several messages from a merchant may travel
// together, but a fresh clerk cannot pass that merchant's outstanding fence.
func (b *laneBook) availability(lane string, now int64, report *partitionReport) {
    heads := b.lanes[lane]
    if heads == nil || len(*heads) == 0 {
        return
    }
    first := (*heads)[0].due
    report.NextCheckout = &first
    for _, head := range *heads {
        priorDue := int64(0)
        for ticket := head; ticket != nil; ticket = ticket.next {
            if ticket.due <= now {
                if priorDue > now {
                    report.WaitingForPredecessor++
                } else {
                    report.Offerable++
                }
            }
            if ticket.due > priorDue {
                priorDue = ticket.due
            }
        }
    }
}
