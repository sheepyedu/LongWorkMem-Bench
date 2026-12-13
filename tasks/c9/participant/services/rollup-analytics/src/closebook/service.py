from .books import closing,comparison,cross_accounts
from .certificates import issue,recover,compare_live
from .evidence import provenance,reconcile


def reader(fn):
    def apply(store,request):
        return fn(store.connect(),request)
    return apply


ROUTES={
    "/v1/daily-close":reader(closing),
    "/v1/compare-periods":reader(comparison),
    "/v1/account-slices":reader(cross_accounts),
    "/v1/statement-lines":reader(provenance),
    "/v1/read-reconciliation":reader(reconcile),
    "/v1/sign-close":issue,
    "/v1/previous-close":recover,
    "/v1/close-delta":compare_live
}
