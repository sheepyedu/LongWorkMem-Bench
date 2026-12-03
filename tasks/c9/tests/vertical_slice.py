"""A real gateway-to-receipt smoke check and three independent opening discrepancies."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host.cluster import Cluster


def run(cluster):
    def post(role,path,**body):
        return json.loads(cluster.query(role,"/v1/"+path,body))
    def put(ref,seq,action="confirm",amount=10000,**extra):
        packet=dict(x_req_dedup_id=ref,merchant_id="Marston",market="GB",
                    order_ref="BOOK-1",merchant_sequence=seq,ingress_ts=40000+seq,
                    action=action,gross_minor=amount,currency="EUR",merchant_tier="retail",**extra)
        receipt=post("gateway","orders",now=41000,orders=[packet])["receipts"]
        assert receipt==post("gateway","orders",now=41001,orders=[packet])["receipts"]
        assert post("orders","pump",now=42000)["posted"]==1
        return receipt[0]
    put("BOOK",1)
    assert post("ledger","publish",limit=100)["processed"]==1
    assert post("report","statement",account="Marston",first_day=0,end_day=1)["net"]==982000
    put("ADJUST",2,"reverse",5000)
    assert post("ledger","publish",limit=100)["processed"]==1
    journal=post("ledger","trial",cohort="Marston",**{"from":0,"until":86400})
    view=post("report","statement",account="Marston",first_day=0,end_day=1)
    assert journal["accounts"]=={"clearing":500000,"commission":-9000,"merchant":-491000}
    assert view["net"]==982000
    query=dict(rate_band="retail",unit_code="EUR",base_units=10000,committed_at=40000,posted_epoch=41000)
    explicit=post("price","quote",**query,commission_bps=0)
    fallback=post("price","quote",**query)
    assert explicit["fee_atoms"]==fallback["fee_atoms"]==18000
    # A legitimate half-cent split makes independently rounded legs disagree.
    from decimal import Decimal,ROUND_HALF_EVEN
    cent=lambda a:int((Decimal(a)/100).quantize(Decimal(1),rounding=ROUND_HALF_EVEN))
    net=10050;fee=50
    voucher=dict(customer="CentDesk",origin="GB",receipt_key="frozen-split",sequence=1,
                 principal=cent(net+fee),commission=cent(fee),proceeds=cent(net),format="legacy")
    try:
        post("partner","accept",**voucher)
    except RuntimeError as e:
        assert "422" in str(e)
    else:
        raise AssertionError("independent partner accepted an unbalanced remittance")
    return {"real_services":6,"partner":"compiled","healthy_settlement":982000,"signed_journal_net":491000,
            "projected_net":view["net"],"explicit_zero_charged_atoms":explicit["fee_atoms"],
            "partner_rounding_negative_control":"rejected"}


if __name__=="__main__":
    with Cluster() as cluster:
        print(json.dumps(run(cluster),indent=2))
