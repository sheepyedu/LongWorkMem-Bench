"""Single serving desk for the conservative release's cash workflows."""
from threading import Lock
from platform_runtime.httpd import Conflict
from platform_runtime.peer import post, PeerResponseError


class ServingDesk:
    def __init__(self):
        self.counter = Lock()

    def serve(self, function):
        def serialized(store, request):
            with self.counter:
                return function(store, request)
        return serialized


def forward(owner, operation, request):
    try:
        return post(owner, operation, request)
    except PeerResponseError as exc:
        if exc.status == 409:
            raise Conflict("the serving counter declined conflicting terms") from exc
        if exc.status == 422:
            raise ValueError("the serving counter declined the instruction") from exc
        raise


def booking_routes(pump, reserve):
    def gateway(route, previous):
        def dispatch(store, request):
            try:
                return forward("LEDGER",route,request)
            except PeerResponseError as exc:
                if not exc.operation_unavailable():
                    raise
                # A previous cash owner does not host the consolidated serving desk.
                return previous(store,request)
        return dispatch
    book = gateway("/v1/serve-bookings", pump)

    def book_file(store, request):
        limit = request.get("limit", 100)
        if request.get("fleet_mode") != "bulk-v2" or type(limit) is not int or not 24 < limit <= 1024:
            return book(store, request)
        total = {"consumed": 0, "posted": 0}
        for offset in range(0, limit, 24):
            width = min(24, limit - offset)
            reply = book(store, {**request, "limit": width})
            total["consumed"] += reply["consumed"]
            total["posted"] += reply["posted"]
            if not reply["consumed"] and not reply["posted"]:
                break
        return total

    return {
        "/v1/reserve":gateway("/v1/serve-reservation",reserve),
        "/v1/pump":book_file,
        "/v1/window-reservation":reserve,
        "/v1/window-bookings":pump,
    }


def cash_routes(publish, sweep, fund):
    counter=ServingDesk()
    def reservation(store,request):
        return forward("BOOKING_CALLBACK","/v1/window-reservation",request)
    def bookings(store,request):
        return forward("BOOKING_CALLBACK","/v1/window-bookings",request)
    # Owner-level allocation, posting and notification callbacks can complete
    # inside the admitted workflow. Only the initiating operations take the lock.
    return {
        "/v1/serve-reservation":counter.serve(reservation),
        "/v1/serve-bookings":counter.serve(bookings),
        "/v1/sweep":counter.serve(sweep),
        "/v1/publish":counter.serve(publish),
        "/v1/fund":counter.serve(fund),
    }
