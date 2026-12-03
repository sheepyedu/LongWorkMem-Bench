package wire
import("errors";"strconv";"strings")

func asciiDigits(s string) bool {
    if len(s)==0{return false};for i:=0;i<len(s);i++{if s[i]<'0'||s[i]>'9'{return false}};return true
}

// Canonical JSON decimals retain every input digit. The business hash must never merge
// distinct 64-bit partner references simply because a generic float representation can.
func canonicalNumber(input string)(string,error){
    if len(input)>2048{return "",errors.New("decimal literal too long")}
    signed:=strings.HasPrefix(input,"-")
    unsigned:=strings.TrimPrefix(input,"-")
    exponent:=0
    if idx:=strings.IndexAny(unsigned,"Ee");idx>=0{
        n,e:=strconv.Atoi(unsigned[idx+1:]);if e!=nil||n < -4096||n>4096{return "",errors.New("decimal exponent outside wire range")}
        exponent=n;unsigned=unsigned[:idx]
    }
    whole,fraction,found:=strings.Cut(unsigned,".")
    if !asciiDigits(whole)||(found&&!asciiDigits(fraction)){return "",errors.New("invalid decimal literal")}
    digits:=strings.TrimLeft(whole+fraction,"0")
    if digits==""{return "0",nil}
    power:=exponent-len(fraction)
    trimmed:=strings.TrimRight(digits,"0");power+=len(digits)-len(trimmed);digits=trimmed
    prefix:="";if signed{prefix="-"}
    point:=len(digits)+power
    if point>0&&point<=len(digits){
        if point==len(digits){return prefix+digits,nil}
        return prefix+digits[:point]+"."+digits[point:],nil
    }
    if power>=0&&point<=128{return prefix+digits+strings.Repeat("0",power),nil}
    if point<=0&&point>=-32{return prefix+"0."+strings.Repeat("0",-point)+digits,nil}
    return prefix+digits+"e"+strconv.Itoa(power),nil
}
