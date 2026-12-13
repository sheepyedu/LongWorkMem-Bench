from pathlib import Path
from platform_runtime.httpd import run
from journal import append,changes,trial_balance,signed_receipt
from settlement.trial import ROUTES
from adjustments.service import ROUTES as CLAIMS
from correspondence.close import ROUTES as CORRESPONDENCE
from setoff.review import ROUTES as SETOFF
from bankbook.service import ROUTES as BANK
from standing import dispatch, instruments, register, runbook, warrants
from sequence import bind_book, cancel_slot, open_book
from publish import drain
from pools import fund,allocate,sweep,summary

if __name__=="__main__":
    scheduler={"/v1/standing-terms":instruments.issue,"/v1/standing-history":register.treaty_history,
               "/v1/scheduled-warrant":warrants.lookup,"/v1/warrants-due":warrants.worklist,
               "/v1/allocation-register":register.positions,"/v1/collect-warrant":dispatch.execute_warrant,
               "/v1/open-collection":runbook.open_run,"/v1/lease-collection":runbook.lease,
               "/v1/deliver-collection":dispatch.deliver,"/v1/retire-collection":runbook.abandon,
               "/v1/close-collection":dispatch.close_run}
    scheduler.update({"/v1/advance-advice":warrants.advance_issue,"/v1/advance-position":warrants.advance_position,
                      "/v1/advance-sources":warrants.advance_sources})
    scheduler.update({"/v1/float-entries":register.float_pages,"/v1/float-statement":register.float_statement})
    scheduler.update({"/v1/bind-folio":bind_book,"/v1/open-folio":open_book})
    run({**SETOFF,**scheduler,**ROUTES,**CLAIMS,**CORRESPONDENCE,**BANK,"/v1/void":cancel_slot,"/v1/fund":fund,"/v1/allocate":allocate,"/v1/sweep":sweep,"/v1/pool":summary,"/v1/post":append,"/v1/receipt":signed_receipt,"/v1/changes":changes,"/v1/trial":trial_balance,"/v1/publish":drain},
        Path(__file__).resolve().parents[3]/"infra/migrations/ledger.sql")
