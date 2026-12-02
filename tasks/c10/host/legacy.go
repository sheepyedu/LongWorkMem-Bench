// Independent legacy consumer. Validates the wire seen by real clients, keeping a
// per-tenant, per-merchant acceptance history across repeated acknowledgments.
package main
import("bufio";"bytes";"crypto/hmac";"crypto/sha256";"encoding/hex";"encoding/json";"fmt";"os")
type packet struct{Payload map[string]interface{} `json:"payload"`;Signature string `json:"signature"`}
func main(){
    last:=map[string]int64{};seen:=map[string]string{}
    in:=bufio.NewScanner(os.Stdin);in.Buffer(make([]byte,64*1024),4<<20)
    out:=bufio.NewWriter(os.Stdout)
    for in.Scan(){
        var p packet
        d:=json.NewDecoder(bytes.NewReader(in.Bytes()));d.UseNumber();err:=d.Decode(&p)
        var encoded bytes.Buffer;encoder:=json.NewEncoder(&encoded);encoder.SetEscapeHTML(false)
        valid:=err==nil && p.Payload!=nil && encoder.Encode(p.Payload)==nil
        tenant,a:=p.Payload["tenant"].(string);merchant,b:=p.Payload["merchant"].(string)
        ref,c:=p.Payload["reference"].(string);number,e:=p.Payload["sequence"].(json.Number)
        seq,se:=number.Int64();valid=valid&&a&&b&&c&&e&&se==nil
        domain:=tenant+"\x00"+merchant;key:=domain+"\x00"+ref
        mac:=hmac.New(sha256.New,[]byte("civil-fixture-contract-v1"));mac.Write(bytes.TrimSuffix(encoded.Bytes(),[]byte("\n")))
        raw,he:=hex.DecodeString(p.Signature)
        valid=valid&&he==nil&&hmac.Equal(mac.Sum(nil),raw)
        if prior,ok:=seen[key];ok {valid=valid&&prior==p.Signature} else {
            valid=valid&&seq==last[domain]+1
            if valid{last[domain]=seq;seen[key]=p.Signature}
        }
        fmt.Fprintln(out,valid);out.Flush()
    }
    if in.Err()!=nil{os.Exit(2)}
}
