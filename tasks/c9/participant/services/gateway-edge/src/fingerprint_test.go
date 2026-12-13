package main
import ("testing";"fmt";"archcourt.local/platform/services/gateway-edge/src/registertree")
func TestLengthFramedMerchantKeys(t *testing.T) {
    if fingerprint("ab","cd")==fingerprint("a","bcd"){t.Fatal("field boundaries collapsed")}
    if fingerprint("m","invoice")!=fingerprint("m","invoice"){t.Fatal("unstable receipt")}
    if len(fingerprint("merchant","reference"))!=32{t.Fatal("unexpected receipt width")}
}

func TestReceiptWindowAndFreshCarrier(t *testing.T){
 r,e:=openRegistry(t.TempDir()+"/window.log");if e!=nil{t.Fatal(e)};defer r.log.file.Close()
 makeEnvelope:=func()envelope{v,err:=encode(fixture(t,"issued-sale"),500);if err!=nil{t.Fatal(err)};return v}
 one,e:=r.prepare([]envelope{makeEnvelope()},500);if e!=nil{t.Fatal(e)}
 two,e:=r.prepare([]envelope{makeEnvelope()},500+86399);if e!=nil||two[0].ID!=one[0].ID{t.Fatal(e)}
 three,e:=r.prepare([]envelope{makeEnvelope()},500+86400)
 if e!=nil||three[0].Trace!=one[0].Trace||three[0].ID==one[0].ID{t.Fatal("merchant promise and carrier delivery must have separate lifetimes",e)}
}

func TestRegisterWitnessesOddAndPowerOfTwoPopulations(t *testing.T){
    for count:=1;count<=34;count++{
        values:=make([][]byte,count)
        leaves:=make([]registertree.Digest,count)
        for i:=range leaves{values[i]=[]byte(fmt.Sprintf("receipt/%d",i));leaves[i]=registertree.Leaf(values[i])}
        tree:=registertree.New(leaves)
        for i,v:=range values{
            proof,err:=tree.Path(i);if err!=nil{t.Fatal(err)}
            if !registertree.Verify(v,i,count,proof,tree.Root().Text()){t.Fatal("lost valid proof",count,i)}
            if registertree.Verify([]byte("another business"),i,count,proof,tree.Root().Text()){
                t.Fatal("accepted another receipt",count,i)
            }
            if count>1&&registertree.Verify(v,(i+1)%count,count,proof,tree.Root().Text()){
                t.Fatal("accepted another register position",count,i)
            }
        }
    }
}

func TestCommercialRegisterPrefixAcrossNonAlignedClosingFiles(t *testing.T) {
    leaves:=make([]registertree.Digest,91)
    for i:=range leaves{leaves[i]=registertree.Leaf([]byte(fmt.Sprintf("booking-%03d",i)))}
    for count:=0;count<=len(leaves);count++{
        expected:=registertree.New(leaves[:count]).Root().Text()
        for cut:=0;cut<=count;cut++{
            previous,_:=registertree.Begin(0)
            suffix,_:=registertree.Begin(cut)
            for _,leaf:=range leaves[:cut]{if err:=previous.Add(leaf);err!=nil{t.Fatal(err)}}
            for _,leaf:=range leaves[cut:count]{if err:=suffix.Add(leaf);err!=nil{t.Fatal(err)}}
            old:=registertree.New(leaves[:cut]).Root().Text()
            if !registertree.Follows(cut,old,count,expected,previous.Receipt(),suffix.Receipt()){t.Fatal("lost prefix",cut,count)}
            if cut<count && registertree.Follows(cut,old,count,expected,previous.Receipt(),nil){t.Fatal("accepted missing suffix",cut,count)}
        }
    }
    f,_:=registertree.Begin(0)
    if err:=f.Add(leaves[0]);err!=nil{t.Fatal(err)}
    original,_:=f.Root()
    err:=f.Extend([]registertree.Segment{{Offset:1,Count:1,Seal:leaves[1].Text()},{Offset:3,Count:1,Seal:leaves[2].Text()}})
    end,_:=f.Root()
    if err==nil||end!=original||f.Next()!=1{t.Fatal("partially applied discontinuous register")}
}

func TestReservedRegisterExcludesBlankTailAndReopensOldCuts(t *testing.T) {
    path:=t.TempDir()+"/gate.log"
    r,err:=openRegistry(path);if err!=nil{t.Fatal(err)}
    defer func(){r.log.file.Close()}()
    if err=r.log.writer.SetExtent(4096);err!=nil{t.Fatal(err)}
    e,err:=encode(fixture(t,"issued-sale"),50);if err!=nil{t.Fatal(err)}
    originals,err:=r.prepare([]envelope{e},50);if err!=nil{t.Fatal(err)}
    scope:=registerScope{From:0,Until:1000}
    w,err:=r.window(scope);if err!=nil{t.Fatal(err)}
    info,err:=r.log.file.Stat()
    if err!=nil||info.Size()!=4096||w.receipt.Cut!=r.log.end||w.receipt.Cut>=info.Size()||w.receipt.Count!=1{t.Fatal(info,w.receipt,err)}
    // A following job died before writing its record terminator.
    if _,err=r.log.file.WriteAt([]byte("{partial"),r.log.end);err!=nil{t.Fatal(err)}
    if err=r.log.file.Sync();err!=nil{t.Fatal(err)}
    r.log.file.Close()
    r,err=openRegistry(path);if err!=nil{t.Fatal(err)}
    rebuilt,err:=r.window(scope);if err!=nil||rebuilt.receipt!=w.receipt{t.Fatal(rebuilt.receipt,err)}
    e,err=encode(fixture(t,"issued-sale"),80);if err!=nil{t.Fatal(err)}
    retried,err:=r.prepare([]envelope{e},80);if err!=nil||retried[0].ID!=originals[0].ID{t.Fatal(retried,err)}
}
