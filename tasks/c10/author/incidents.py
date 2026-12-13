"""Known service reports. These customer labels are public; the causal manifest is private."""
REGISTRY={
 "B01":(1,"SUP-410","Imported high-value sales are absent from the posting journal."),
 "B02":(1,"FIN-386","A fully waived sale was still charged ordinary commission."),
 "B03":(2,"RCV-182","A promotion retry with a new transport token received a second receipt."),
 "B04":(2,"ANL-833","The report proposal following an aggregate view carries the wrong issuing party."),
 "B05":(2,"FX-621","Beneficiary allocations drift by minor ledger units after the reporting merge."),
 "B06":(3,"PAR-911","The legacy receipt reader rejects a signed payload after the codec change."),
 "B07":(3,"REC-314","Two concurrent queue restores do not recognize the same business reference."),
 "B08":(4,"REG-129","Cache destinations proposed for the campaign disagree with the pilot enrollment record."),
 "B09":(4,"FIN-814","A historical export restates a fee after a dated waiver."),
 "B10":(5,"CBK-946","The returning partner sees its acknowledged sequence move backwards."),
 "X01":(3,"DLY-338","An overnight replay after a long promotion backlog opens a second receipt."),
 "X02":(3,"RTE-209","Two quotes in the same trading day disagree around the new intraday cutover."),
 "X03":(4,"CAP-712","The collection and interactive desks disagree about the same shared reservation."),
 "X04":(4,"CLS-552","A February credit changes sign in the live month view."),
 "X05":(4,"EUO-690","A late retry got a remote destination proposal before both signatures were effective."),
 "X06":(5,"BUS-108","During mixed deployment one merchant appears on two callback lanes.")}
