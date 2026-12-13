from pathlib import Path
from allowances import register as allowances, posting as allowance_post, closing as allowance_close
from platform_runtime.httpd import run
from treasury.portfolio import rate_history
from treasury.service import ROUTES
from publication.price_sheets import ROUTES as SHEETS
from publication.enquiry import ROUTES as CIRCULARS
from fixings.editions import ROUTES as FIXINGS
from forward.enquiry import ROUTES as FORWARDS
from valuation.bridge import explain, cash_restatement
from ratebook import quote, row_at, collateral

if __name__=="__main__":
    run({"/v1/allowance-agreement":allowances.adopt,"/v1/allowance-post":allowance_post.post,"/v1/allowance-file":allowance_post.post_file,
         "/v1/allowance-close":allowance_close.close,"/v1/allowance-lines":allowance_close.page,"/v1/credit-consideration":cash_restatement,"/v1/valuation-bridge":explain,"/v1/collateral-indication":collateral,**SHEETS,**FIXINGS,**FORWARDS,**ROUTES,**CIRCULARS,"/v1/customer-rate-history":rate_history,"/v1/quote":quote, "/v1/rate":lambda s,r: row_at(s, r["band"], r["currency"], r["at"])},
        Path(__file__).resolve().parents[3]/"infra/migrations/pricing.sql")
