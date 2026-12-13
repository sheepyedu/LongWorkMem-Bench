package main
import("encoding/json";"errors";"strings")
func field(values map[string]string,key string)(string,error){
    v,found:=values[key]
    if !found||v==""||strings.TrimSpace(v)!=v{return "",errors.New("missing or invalid "+key)}
    return v,nil
}
func fileOrder(layout string,values map[string]string)(json.RawMessage,error){
    names:=map[string]string{}
    if layout=="cash-1"{
        names=map[string]string{"merchant_id":"merchant","order_ref":"sale_id","x_req_dedup_id":"slip","merchant_sequence":"counter","ingress_ts":"booking_epoch","market":"market","currency":"unit","gross_minor":"principal","action":"event","merchant_tier":"band","commission_bps":"commission"}
    }else{
        names=map[string]string{"merchant_id":"account_key","order_ref":"purchase_key","x_req_dedup_id":"origin_slip","merchant_sequence":"source_counter","ingress_ts":"bound_at","market":"division","currency":"denomination","gross_minor":"amount_minor","action":"movement","merchant_tier":"price_class","commission_bps":"commission_bps"}
    }
    raw:=map[string]any{}
    for _,target:=range []string{"merchant_id","order_ref","x_req_dedup_id","market","currency","action"}{
        v,e:=field(values,names[target]);if e!=nil{return nil,e}
        raw[target]=v
    }
    if raw["currency"]!="EUR"&&raw["currency"]!="USD"{return nil,errors.New("unpriced file denomination")}
    for _,target:=range []string{"merchant_sequence","ingress_ts"}{
        v,e:=unsignedField(values[names[target]],target,9223372036854775807);if e!=nil{return nil,e}
        raw[target]=v
    }
    var amount int64;var err error
    if layout=="cash-1"{amount,err=cashMinor(values[names["gross_minor"]],2)}else{amount,err=unsignedField(values[names["gross_minor"]],"amount_minor",100000000000000)}
    if err!=nil{return nil,err};raw["gross_minor"]=amount
    if b:=values[names["merchant_tier"]];b!=""{raw["merchant_tier"]=b}
    if x:=values[names["commission_bps"]];x!=""{
        v,e:=unsignedField(x,"commission",10000);if e!=nil{return nil,e};raw["commission_bps"]=v
    }
    opaque:=map[string]string{}
    for key,value:=range values{if strings.HasPrefix(key,"ext."){opaque[strings.TrimPrefix(key,"ext.")]=value}}
    if len(opaque)>0{raw["partner_extension"]=opaque}
    return json.Marshal(raw)
}
