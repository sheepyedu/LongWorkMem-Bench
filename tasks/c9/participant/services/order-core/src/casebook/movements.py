"""Read intake and durable posting evidence owned by the booking service."""
from dataclasses import dataclass
import json
from .scope import signature


from .journal_source import Movement, scan
from .issued_sale import share, IssuedFace, CreditFile


def owner_state(db, case):
    row=db.execute("SELECT phase,committed_at,last_position FROM bookings WHERE segment_code=? AND booking_uuid=?",
                   (case.merchant,case.booking)).fetchone()
    return dict(row) if row else None


def closing_files(db, opening, closing):
    """Read two book positions together. A change to another booking cannot consume this booking's lots."""
    from itertools import groupby
    ledger = db.execute(
        """SELECT i.rowid AS number,i.segment_code,i.booking_uuid,i.trace_ref,
                  i.request,i.outcome,i.received_epoch,p.payload AS posting
           FROM intake i JOIN posting p ON p.trace_ref=i.trace_ref
           WHERE i.rowid<=? ORDER BY i.segment_code,i.booking_uuid,i.rowid""",
        (closing,),
    )

    def owner(row):
        return row["segment_code"], row["booking_uuid"]

    for (merchant, booking), records in groupby(ledger, owner):
        file = CreditFile()
        earlier = []
        newest = None
        for row in records:
            if newest is None and row["number"] > opening:
                earlier = file.balances()
                newest = row["number"]
            file.accept(Movement.from_record(row))
            # Only balances are carried into the close. The separate booking
            # enquiry reconstructs detailed matches from the original movements.
            file.allocations.clear()
        if newest is not None:
            yield merchant, booking, earlier, file.balances(), newest
