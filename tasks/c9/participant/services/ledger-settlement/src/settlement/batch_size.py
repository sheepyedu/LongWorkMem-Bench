"""Capacity of the individual-voucher correspondent window."""


def presentment_limit(request):
    return min(512,max(1,request.get("limit",100)))
