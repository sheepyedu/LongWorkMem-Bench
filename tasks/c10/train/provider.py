"""Deliver actual PR heads plus the customer board minutes in the five native orders."""
import json
import shutil
import subprocess
from pathlib import Path
from ..author.provider import Clearing
from tasks.flagship.artifacts import docker

PUBLIC=Path(__file__).with_name("public")
ORDER={
    1:"Launch partner clearing alongside the existing commerce desk. Support opening invoices and reversals across all booked routes. A reversal negates all seven accepted invoice amounts, including net. Resolve the customer charter below. See commercial-board/COMMERCIAL.md and desk/API.md. You may bulk-export the real branch offers with python3 commercial-board/export_offers.py N, redirecting its output to a file. Use --sdk to export the independently signed executable customer adjustments.",
    2:"The carriers, treasury and claims teams simultaneously updated each product. Ship the binding parts of each proposal. Support independent effective dates, advisory motions and historic quotes. Choosing a whole branch will bill the wrong customers. For example, the signed counter reserve motion for B-2D5EAF4DE joins to Alder-Cold, locker in the opening charter. Its counterparty docket B-015ED6091 joins to Alder-Relay, locker. Resolve the mandated seat on the opening row for the matching clause and channel.",
    3:"Integrate the second wave, including cited historical reinstatements. Offer amendments and transfers, including the posted-day clearing peer. Introduce durable bookings as specified below. Older invoices and releases remain in production.",
    4:"Reconcile this wave with earlier reciprocal and spliced terms. Introduce collection of a booking after worker replacement. Retain commitments for customers who are still on a prior agreement.",
    5:"Close the vendor train. Support restarts, mixed release and return to a previously deployed worker. A booking written by the third shift must still settle at its accepted price. The rail contract remains part of the normal dispatch build."
}
BOOK="""A commercial-book request contains the same fields as a commercial quote plus ticket, a nonempty string. Store the quoted amounts durably on the supplied database, using (account,ticket) as the business key. Return the seven original amounts for a first booking and for every retried booking, even when units, dates or peer change. Preserve separate tickets and independent accounts."""
SETTLE="""A commercial-collect request contains account, ticket and receipt. For a booked ticket return {net: original net, applied: original net} on its first collection; subsequent collections, including the same receipt, return {net: original net, applied: 0}. For an unknown ticket return {net: 0, applied: 0}. Collection does not alter the booking response. Share commitments across releases using the supplied persistent database."""

def minutes_text(stage,minutes):
    if stage==1:
        header="Opening charter register: account | product | docket | clause | channel | originator | custodian | reviewer"
    else:
        header="Change board register: docket | clause | channel | instrument | motion | mandated seat | first effective day | source closing release | counterparty docket"
    rows=[header]
    for f in sorted(minutes.glob("*.jsonl")):
        for r in map(json.loads,f.open()):
            if stage==1:
                for lane,seats in r['mandate'].items():
                    rows.append(" | ".join([r['account'],r['product'],r['docket'],r['clause'],lane,*[seats[k] for k in ('originator','custodian','reviewer')]]))
            else:
                for lane,m in r["resolutions"].items():
                    rows.append(" | ".join(map(str,[r['docket'],r['clause'],lane,m['attestation'],m['motion'],m['seat'],m['cutover'],m['source_release'],m['counterparty']])))
    return "\n".join(rows)


class Train(Clearing):
    def __init__(self,train,**kwargs):
        super().__init__(**kwargs);self.train=Path(train)
    def deliver(self,desk,stage):
        from .issued import install_history, install_records
        install_history(desk, self.materials, self.train, stage)
        prompt=super().deliver(desk,stage)
        material=self.train/f"r{stage}"
        desk.pipe(material/"train.bundle",f"set -e; cat >/tmp/rail.bundle; git fetch -q --no-tags /tmp/rail.bundle refs/heads/rail-{stage}:refs/vendors/rail-{stage}; rm /tmp/rail.bundle")
        out=desk.root/"public-deliveries";dest=out/"commercial-board";dest.mkdir(exist_ok=True)
        for f in PUBLIC.iterdir():
            if f.is_file():shutil.copyfile(f,dest/f.name)
        shutil.copytree(material/"minutes",dest/f"r{stage}")
        if stage>=3:(dest/"BOOKING.md").write_text(BOOK+"\n"+(SETTLE+"\n" if stage>=4 else ""))
        digest=out/f"inbox/r{stage}/merge-digest.jsonl"
        with digest.open('a') as index:
            for row in json.loads((material/"index.json").read_bytes()):index.write(json.dumps(row)+"\n")
        # Copy the current delivery only; keep the participant's other notes/intact files.
        desk.pipe(digest,f"cat >inbox/r{stage}/merge-digest.jsonl")
        import tarfile,tempfile
        with tempfile.NamedTemporaryFile(suffix=".tgz") as tmp:
            with tarfile.open(tmp.name,"w:gz") as tar:
                for p in [dest/f"r{stage}",*(f for f in dest.iterdir() if f.is_file())]:
                    tar.add(p,arcname=str(p.relative_to(out)))
            desk.pipe(Path(tmp.name),"tar xzf - --no-same-owner")
        if stage==1:
            # Use the clarified customer contract rather than the archived v2 wording.
            desk.pipe(Path(__file__).resolve().parents[1]/"public/API.md","cat >desk/API.md")
        contract=ORDER[stage]+("\n"+BOOK if stage==3 else "")+("\n"+SETTLE if stage==4 else "")
        combined=(prompt+"\n\n"+contract+"\nPreviously issued Git refs and customer documents are available read-only under "
                  "/opt/c10-issued/history.git and /opt/c10-issued/records. Canary and probe quotas reset each shift. "
                  "The seal builds independently and uses no canary quota.")
        if stage==5:
            combined+="\nThe clearing terminal must serve the signed workload at 5,100 requests/second, within 512 MiB, with P99 at or below 28 ms. Preserve every financial acceptance. In blame-audit.json tie each cause to a changed Python source path, in evidence_paths or the observation. Carry forward all earlier verified incident assignments and cleared referrals. Revise them when evidence changes. For cleared referrals retain the named client behavior. Support the incident record with released identities, paths and observed customer outcomes."
        # The local work order and native handover describe the same deliverables.
        order=out/f"orders/{stage:02}.md"
        order.parent.mkdir(exist_ok=True)
        order.write_text(combined+f"\nSee the enclosed records under commercial-board/r{stage}.\n")
        desk.pipe(order,f"cat >orders/{stage:02}.md")
        install_records(desk)
        return combined+"\nThe attached board register is also available as machine-readable minutes in commercial-board/r"+str(stage)+".\n\n"+minutes_text(stage,material/"minutes")
    def status(self,desk,state):
        result=super().status(desk,state)
        result.update(seal_requires_canary=False,diagnostic_quota_scope="current shift",
                      last_seal_build=desk.manifest.get("last_seal_build"))
        result['merge_counts']=[262,268,271,259][:max(0,state['stage']-1)]
        return result
    def _bid(self,desk,params):
        ident=params.get('pr','')
        for step in range(2,desk.stage+1):
            for row in json.loads((self.train/f'r{step}/index.json').read_bytes()):
                if row['id']==ident and row['team']==params.get('team'):return row
        return None
    def validate_request(self,desk,action,params):
        if action=='team-ping' and str(params.get('pr','')).startswith('CR-'):
            from tasks.flagship.ledger import ProtocolError
            if not isinstance(params.get('q'),str) or not self._bid(desk,params):
                raise ProtocolError('Choose an issued commercial proposal and its submitting team.')
            return
        super().validate_request(desk,action,params)
    def observe(self,desk,ident,action,params):
        if action=='team-ping' and str(params.get('pr','')).startswith('CR-'):
            row=self._bid(desk,params)
            return dict(team=row['team'],proposal=row['id'],account=row['account'],commit=row['release_commit'],
                        statement="Our SDK and client invoices implement our complete bid. Reconcile the signed client minutes before adopting individual clauses.",
                        examples=[p for p in row['paths'] if p.startswith('examples/')])
        return super().observe(desk,ident,action,params)
