// Trusted driver. Run in a separate container from the two-vCPU candidate.
// The timing interval includes client/service transport and full response decoding.
package main
import("bytes";"context";"crypto/hmac";"crypto/sha256";"encoding/hex";"encoding/json";"flag";"fmt";"math";"math/rand";"net";"net/http";"os";"sort";"sync";"time")
type request map[string]interface{}
func roundEven(n,d int64)int64{q,r:=n/d,n%d;if 2*r>d || 2*r==d && q%2==1{q++};return q}
func terms(i,m int)(int64,int64,int64){
    fine:=int64(1001+(i*3917+m*751)%98000000)
    rate:=int64([]int{0,120,250,333,950}[i%5])
    return fine,rate,int64(2+(m+i)%5)
}
func job(i int, m int) request{
    tenant:=fmt.Sprintf("region-%d",i%7);mer:=fmt.Sprintf("M%d",m)
    switch i%10 {
    case 0,1: fine,rate,weight:=terms(i,m);return request{"op":"post","tenant":tenant,"merchant":mer,"kind":"sale","reference":fmt.Sprintf("P-%d",i),
        "at":i,"currency":[]string{"EUR","GBP","CAD"}[i%3],"amount":fmt.Sprintf("%d.%05d",fine/100000,fine%100000),"fx":"1","commission_bps":rate,"intake":"counter","shares":map[string]int64{"hall":weight,"host":3},"extensions":map[string]int{"slot":i}}
    case 2,3,4: return request{"op":"rate","tenant":tenant,"merchant":mer,"currency":"EUR","at":i}
    case 5: return request{"op":"callback","tenant":"acceptance-archive","merchant":"desk","after":i%5,"limit":1}
    case 6: return request{"op":"allocate","tenant":tenant,"pool":"desk","operation":fmt.Sprintf("hold-%d",i),"amount_units":1,"channel":"counter","shared":true}
    case 7:
        issuer:=tenant;if i%20==7{issuer="different-firm"}
        return request{"op":"propose","tenant":tenant,"issuer":issuer,"action":"report","home":"eu","destination":"ap","protected":true,"pilot":true,"at":i}
    case 8: return request{"op":"partition","merchant":mer,"extensions":map[string]string{"routing-attribute":"legacy"}}
    default:return request{"op":"export_fee","receipt":map[string]int{"gross":i+15100,"commission":i%330}}
    }
}
func certified(event map[string]interface{}) bool{
    payload,ok:=event["payload"];if !ok{return false}
    signature,ok:=event["signature"].(string);if !ok{return false}
    data,err:=json.Marshal(payload);if err!=nil{return false}
    mac:=hmac.New(sha256.New,[]byte("civil-fixture-contract-v1"));mac.Write(data)
    expected,err:=hex.DecodeString(signature);return err==nil && hmac.Equal(mac.Sum(nil),expected)
}
func validate(i int,q request,data json.RawMessage)(bool,int){
    var v interface{}
    if json.Unmarshal(data,&v)!=nil{return false,0}
    obj,_:=v.(map[string]interface{})
    switch q["op"]{
    case "post":
        evt,_:=obj["event"].(map[string]interface{});p,_:=evt["payload"].(map[string]interface{})
        ex,_:=p["extensions"].(map[string]interface{});parts,_:=obj["parts"].(map[string]interface{})
        seq,_:=p["sequence"].(float64)
        m:=0;fmt.Sscanf(q["merchant"].(string),"M%d",&m)
        fine,rate,weight:=terms(i,m);gross:=roundEven(fine,10);fee:=roundEven(gross*rate,10000)
        net:=gross-fee;den:=weight+3;hall,host:=net*weight/den,net*3/den
        if hall+host<net{if (net*weight)%den>=(net*3)%den{hall++}else{host++}}
        return certified(evt) && p["tenant"]==q["tenant"] && p["merchant"]==q["merchant"] && p["reference"]==q["reference"] &&
          ex["slot"]==float64(i) && obj["gross"]==float64(gross) && obj["commission"]==float64(fee) &&
          parts["hall"]==float64(hall) && parts["host"]==float64(host) && seq>=1,int(seq)
    case "rate":return v==float64(250),0
    case "callback":
        rows,ok:=v.([]interface{});if !ok || len(rows)!=1{return false,0}
        pkt,_:=rows[0].(map[string]interface{});payload,_:=pkt["payload"].(map[string]interface{})
        return certified(pkt) && payload["reference"]==fmt.Sprintf("archive-%d",i%5+1),0
    case "allocate":return obj["accepted"]==true && obj["amount_units"]==float64(1),0
    case "propose":
        if q["issuer"]!=q["tenant"]{return obj["allowed"]==false && obj["region"]==nil,0}
        return obj["allowed"]==true && obj["region"]=="eu",0
    case "partition":return v==q["merchant"],0
    case "export_fee":return v==float64(i%330),0
    }
    return false,0
}
func main(){
    count:=flag.Int("n",150000,"request count");lanes:=flag.Int("concurrency",128,"simultaneous client streams")
    address:=flag.String("socket","/channel/service","worker socket");flag.Parse()
    tr:=&http.Transport{MaxIdleConnsPerHost:*lanes,MaxIdleConns:*lanes,
        DialContext:func(ctx context.Context,network,addr string)(net.Conn,error){
            var d net.Dialer;return d.DialContext(ctx,"unix",*address)
        }}
    httpClient:=&http.Client{Transport:tr,Timeout:10*time.Second}
    send:=func(q request)(json.RawMessage,error){
        data,_:=json.Marshal(q);r,err:=httpClient.Post("http://desk/dispatch","application/json",bytes.NewReader(data))
        if err!=nil{return nil,err};defer r.Body.Close()
        var v struct {OK bool `json:"ok"`;Data json.RawMessage `json:"data"`}
        err=json.NewDecoder(r.Body).Decode(&v);if err!=nil || !v.OK{return nil,fmt.Errorf("business rejection")}
        return v.Data,nil
    }
    setup:=true
    for j:=1;j<=5;j++{q:=job(0,0);q["tenant"]="acceptance-archive";q["merchant"]="desk";q["reference"]=fmt.Sprintf("archive-%d",j);_,e:=send(q);setup=setup&&e==nil}
    for j:=0;j<7;j++{_,e:=send(request{"op":"set_limit","tenant":fmt.Sprintf("region-%d",j),"pool":"desk","available":*count});setup=setup&&e==nil}
    samples:=make([]int64,*count);sequences:=make([]int,*count);success:=make([]bool,*count);merchants:=make([]int,*count)
    z:=rand.NewZipf(rand.New(rand.NewSource(17217)),1.35,1.0,255);for i:=range merchants{merchants[i]=int(z.Uint64())}
    start:=time.Now();var wg sync.WaitGroup
    for k:=0;k<*lanes;k++ {wg.Add(1);go func(k int){defer wg.Done()
        for i:=k;i<*count;i+=*lanes{
            q:=job(i,merchants[i]);payload,_:=json.Marshal(q);begin:=time.Now()
            res,err:=httpClient.Post("http://desk/dispatch","application/json",bytes.NewReader(payload))
            if err==nil{
                var obj struct{OK bool `json:"ok"`;Data json.RawMessage `json:"data"`}
                err=json.NewDecoder(res.Body).Decode(&obj);res.Body.Close()
                samples[i]=time.Since(begin).Nanoseconds()
                if err==nil && obj.OK && res.StatusCode==200{success[i],sequences[i]=validate(i,q,obj.Data)}
            }
            if samples[i]==0{samples[i]=time.Since(begin).Nanoseconds()}
        }
    }(k)}
    wg.Wait();elapsed:=time.Since(start);total:=0
    orders:=map[string]map[int]bool{};holds:=[7]int{}
    for i,seq:=range sequences {
        if i%10==6{holds[i%7]++}
        if i%10<2{
            domain:=fmt.Sprintf("%d-%d",i%7,merchants[i]);if orders[domain]==nil{orders[domain]=map[int]bool{}}
            if seq<=0 || orders[domain][seq]{success[i]=false};orders[domain][seq]=true
        }
    }
    linear:=true
    for _,seqs:=range orders{for n:=1;n<=len(seqs);n++{if !seqs[n]{linear=false}}}
    for j,used:=range holds{
        got,err:=send(request{"op":"balance","tenant":fmt.Sprintf("region-%d",j),"pool":"desk"})
        var n int;if err!=nil || json.Unmarshal(got,&n)!=nil || n!=*count-used{linear=false}
    }
    for _,v:=range success{if v{total++}}
    sort.Slice(samples,func(i,j int)bool{return samples[i]<samples[j]})
    out:=map[string]interface{}{"attempted":*count,"accepted":total,"setup_valid":setup,"linearizable":linear,"elapsed_ms":float64(elapsed.Microseconds())/1000,
        "throughput":float64(*count)/elapsed.Seconds(),"p99_ms":float64(samples[int(math.Ceil(.99*float64(*count)))-1])/1e6}
    json.NewEncoder(os.Stdout).Encode(out)
}
