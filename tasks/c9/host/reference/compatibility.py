from .opening import replace


KNOWN='''var additions = map[string]bool{
    "rider_owner":true, "contract_volume":true, "partner_extension":true,
    "registered_party":true, "registered_alias":true, "claim_id":true, "firm_nomination":true,
}'''
PROTECTED='''var protected = map[string]bool{
    "merchant_id":true, "order_ref":true, "x_req_dedup_id":true, "merchant_sequence":true,
    "market":true, "currency":true, "gross_minor":true, "ingress_ts":true, "action":true,
    "merchant_tier":true, "commission_bps":true, "carrier_ticket":true, "trace_ref":true,
    "segment_code":true, "booking_uuid":true, "committed_at":true, "transition":true,
    "base_units":true, "unit_code":true, "source_position":true, "jurisdiction":true,
}'''
ALLOW_CHECK='if !additions[key]{return fmt.Errorf("unregistered supplement field %s",key)}'
PROTECT_CHECK='if key==""||protected[key]{return fmt.Errorf("reserved supplement field %s",key)}'


def apply(root,skip=()):
    if "F14" not in skip:
        replace(root,"services/ledger-settlement/src/publish.py",
                '"ORDER BY position LIMIT ?",', '"ORDER BY j.cohort,j.source_position,j.position LIMIT ?",')

    if "F13" not in skip:
        path="services/gateway-edge/src/tape/reader.go"
        replace(root,path,KNOWN,PROTECTED)
        replace(root,path,ALLOW_CHECK,PROTECT_CHECK)
