from activityfile.processing import ingest as activity
from liquidity.position import ROUTES as LIQUIDITY
from bankxml.importer import ingest, page_status, finish_pages
from bankxml.status import ROUTES as STATUS
from .advice import advice
from .clearance import allocate, reconcile
from .closing import position, trace
from .mandate import install
from .payments import detail, issue
from .statement import import_statement

ROUTES={
    **LIQUIDITY,**STATUS,
    "/v1/bank-activity": activity,
    "/v1/bank-message": ingest,
    "/v1/bank-page-status":page_status,
    "/v1/finish-bank-pages":finish_pages,
    "/v1/historic-payment-advice": advice,
    "/v1/bank-mandate": install,
    "/v1/release-payments": issue,
    "/v1/payment-detail": detail,
    "/v1/bank-statement": import_statement,
    "/v1/match-bank-lines": reconcile,
    "/v1/apportion-bank-line": allocate,
    "/v1/close-bank-period": position,
    "/v1/payment-trace": trace,
}
