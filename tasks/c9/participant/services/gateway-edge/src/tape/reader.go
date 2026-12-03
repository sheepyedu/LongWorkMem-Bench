// Package tape imports the correspondent's zoned cash files into ordinary gateway orders.
package tape

import(
    "bufio"
    "bytes"
    "encoding/json"
    "errors"
    "fmt"
    "io"
    "strings"

    "archcourt.local/platform/services/gateway-edge/src/wire"
)

var additions = map[string]bool{
    "rider_owner":true, "contract_volume":true, "partner_extension":true,
    "registered_party":true, "registered_alias":true, "claim_id":true, "firm_nomination":true,
}

func attach(row map[string]any,line string)error{
    parts:=strings.SplitN(line,"|",3)
    if len(parts)!=3||parts[0]!="X"||row["x_req_dedup_id"]!=parts[1]{return errors.New("supplement does not name its preceding detail")}
    clean,err:=wire.Normalize([]byte(parts[2]))
    if err!=nil{return err}
    var items map[string]json.RawMessage
    if err=json.Unmarshal(clean,&items);err!=nil||len(items)==0{return errors.New("empty or invalid supplement")}
    for key,v:=range items{
        if !additions[key]{return fmt.Errorf("unregistered supplement field %s",key)}
        if _,ok:=row[key];ok{return fmt.Errorf("duplicate supplement field %s",key)}
        row[key]=json.RawMessage(bytes.Clone(v))
    }
    return nil
}

func Read(r io.Reader)([]json.RawMessage,error){
    scan:=bufio.NewScanner(r)
    scan.Buffer(make([]byte,4096),256*1024)
    if !scan.Scan(){if scan.Err()!=nil{return nil,scan.Err()};return nil,errors.New("empty cash tape")}
    closing,err:=header(scan.Text())
    if err!=nil{return nil,err}
    closing.observe(scan.Text())
    completed:=[]json.RawMessage{}
    var current map[string]any
    sealed:=false
    flush:=func()error{
        if current==nil{return nil}
        if err:=closing.add(current);err!=nil{return err}
        raw,err:=json.Marshal(current)
        if err!=nil{return err}
        completed=append(completed,raw)
        current=nil
        return nil
    }
    for number:=2;scan.Scan();number++{
        line:=scan.Text()
        if sealed||line==""{return nil,fmt.Errorf("unexpected record at line %d",number)}
        switch line[0]{
        case 'D':
            if err=flush();err==nil{current,err=detail(line)}
        case 'X':
            if current==nil{return nil,errors.New("orphan cash supplement")}
            err=attach(current,line)
        case 'T':
            if err=flush();err==nil{err=closing.close(line)}
            sealed=true
        default:
            return nil,fmt.Errorf("unknown cash record on line %d",number)
        }
        if err!=nil{return nil,fmt.Errorf("cash tape line %d: %w",number,err)}
        if !sealed{closing.observe(line)}
    }
    if scan.Err()!=nil{return nil,scan.Err()}
    if !sealed{return nil,errors.New("cash tape missing its closing trailer")}
    return completed,nil
}
