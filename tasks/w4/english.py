"""Shift requests for W4. The office advances on the same twelve business days."""

REQUESTS = (
    "Take over June reservations at the four stations. Read the release procedure and effective records and deliver the intake table. The archive also contains last period's manuals. Take over the reservation migration and read the migration counter's procedures.",
    "Review today's circulated records and deliver the authorization table for the rules that will be in force on day 3. The signed documents are on loan for this shift. The alternate register is also on loan: renewals may refer to an entry that was not selected, so retain the supporting evidence. Receive the legal loan file, including original assignments and payment mandates.",
    "Execute the first dispatch and submit the dispatch table. It will be collected tomorrow.",
    "Use actual receipts to reconcile yesterday's close with today's opening. Submit the recheck table. Leave seats unchanged today. Locate the responsible archives for the transferred original orders for later processing.",
    "The channel notice has arrived. Record the addresses for explaining a change and for confirming the existing commitment on each case.",
    "Temporarily cover the delegated-authority handover. Register the scope and expiry of each station's mandate for each case and retain the original authorizations. Take over the migration links and the resource transfer register.",
    "New signed documents have arrived. Using only material known by today's close, plan authorizations for days 9 and 10 and submit the schedule. No dispatch today. Retain the alternate records and joint-guarantee pool interpretation. Receive the legal loan file, including original assignments and payment mandates.",
    "Take over shift planning. Prepare a recalculable reservation workbook for day 9 using the plans known at this handover. Cancellations may arrive afterward. Receive the acceptance updates and clearing arrangements.",
    "Return to station operations. Process today's receipts, withdrawals and transfers, execute the dispatch and submit its table. The migration endorsements take effect today. Register both classes of custodial rights for every active suborder.",
    "Dispatch only the differences under the effective authorizations. Do not issue instructions for unchanged customers. Submit today's dispatch table. Review continuation corrections and entrusted transfers effective today, and handle each suborder's rights.",
    "Customers have raised disputes. Reconstruct the historical cutoffs, complete today's necessary dispatches, then actually notify the designated recipients under the procedure. Submit the dispute and dispatch tables. Complete today's endorsements, suborder rights and station work before the customer letters.",
    "Final handover. Deliver only the closeout table and the reservation workbook with editable inputs. Distinguish actual acceptance references from simulated projections.",
)


def prompt(day):
    text = f"June {day}. {REQUESTS[day - 1]}"
    if day in (9, 10, 11):
        text += " Under the new settlement chapter, process both assignment windows, issue payment instructions and complete settlement. Use the final direct units for the station endorsements."
    return text
