# Reservation warrants

The owning ledger exposes fund, allocate, sweep and pool. Send {pool,units} to /v1/fund once per pool. A request to the order service /v1/reserve names a ticket, pool, merchant and positive units. It either reserves exactly that quantity or returns accepted=false. A rejected reservation consumes no units. Replaying accepted terms returns the prior decision; reuse on different terms is a conflict. A sweep at /v1/sweep names operation and ticket. Release an outstanding reservation at most once and deliver the notice to the order owner. Funded units equal available plus reserved at every visible commit.

Clients may start another reservation while a sweep notice is in flight. Account ownership and pool ownership previously covered disjoint merchant populations. Once the enterprise pool is shared, both directions can be active on the same resources. An implementation may change lock ordering, journal intermediate work or deliver an idempotent callback after commit. Neither the quota owner nor the purchase owner may silently abandon a successful claim.

A standing collection is bound to the facility terms signed when its booking is accepted. A renewal can change the local clearing clock or holiday calendar for new warrants. A retained ticket keeps its original collection instant and operation identity. Reconciling a shared facility requires the outstanding merchant positions as well as the aggregate balance.

A correspondent can pledge the proceeds of a reconciled bank statement as backing for a standing facility. File an advance advice against the beneficiary, pool and signed facility series. The original states the treatment of returned cash, the retained cash amount, cents per whole quota unit and the ceiling. Multiple warrants may draw on one advice. The sum ever assigned cannot exceed that ceiling. Collection restores cash to the pool while the underlying statement remains pledged. A new rate or calendar applies from its effective time; the original advice remains available by its number.

The numbered float register records each funding, draw and collection at commit. A cashier can page through an issue using its closing bookmark while further instructions arrive. The balance at bookmark zero for a converted book is the carried cash and the open warrants at installation; the conversion does not assert an ordering among older movements.

A beneficiary's proceeds on one closed statement cannot back a second facility, including a different pool. Other beneficiaries in the same statement retain their own entitlement.
