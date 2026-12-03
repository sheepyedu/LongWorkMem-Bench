from decimal import Decimal, ROUND_HALF_EVEN
from valuation.customer_terms import apply_rider
from fixings.rate_window import row_at, selected_row
from valuation.basis import CASH, TICKET, MARGIN, Principal


from cash_units import signed_integer, round_once


def value(store, request, terms):
    principal = Principal.read(request)
    instant = terms.cut.read(request)
    row = selected_row(store, principal.band, principal.denomination, instant)
    basis = principal.units
    rate = terms.election.resolve(request, row["rate_bps"])
    gross = round_once(basis * 100 * row["fx_num"], row["fx_den"])
    fee = round_once(gross * rate, 10000)
    quoted = {"gross_atoms": gross, "fee_atoms": fee, "net_atoms": gross-fee,
            "rate_origin":row["authority"], "effective_from":row["valid_from"]}
    return apply_rider(request,quoted)


def quote(store, request):
    return value(store, request, CASH)


def dealer_value(store, request):
    return value(store, request, TICKET)


def collateral(store, request):
    return value(store, request, MARGIN)
