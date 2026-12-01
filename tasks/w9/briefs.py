"""Three signed submissions to the joint committee. These are interested-party exhibits."""

from .catalogue import code
from .panel import ARGUMENTS
from .operations import CLIENTS, SITES

INTRO = (
    """We ask the committee to keep the anniversary desk on its published series. The commercial question is what an enterprise buyer would pay to retain maintenance today. A buyer can obtain a competing bid even when it originally bought the sensor and its service together. General price pressure is therefore a plausible explanation for the break in the series. The regional directors collected the following observations from customers who renewed without a site visit. These are quotations from the commercial team's retained sample. The exhibit contains no device-level shipment schedules. Our directors believe their sample is a reasonable proxy for enterprise sales and ask the committee to release the hold on the opening bundles.""",
    """We request that the purchase facility stay outside the debt calculation for the December review. The funds were received on transfer and the customer continues to remit to the purchasing bank. Historically only a small fraction of remitters reached formal default. An estimate based on recent collections gives a better picture of expected cash consumption than reserving the entire outstanding balance. Our exhibit describes the collection team's sample of settled receipts. We have applied their historical collection experience to the new pool. We ask the committee to use the expected loss amount in the lender return and release the difference for investment.""",
    """We support reconstructing traffic that moved from the acquired channel to direct. We object to including a different loss in the same adjustment. The installed-base renewals in this exhibit were negotiated at lower unit prices with identified customers. They are genuine sales on revised terms and the bank settled the revised consideration. Restoring a guest's first click changes which manager receives credit for an order. It does not increase the amount the named customer actually paid. Keep the price concessions in the comparable operating series even if the acquisition correction is approved.""",
)


def submission(index):
    sections = [INTRO[index], *ARGUMENTS[index]]
    for j in range(24):
        if sum(len(x.split()) for x in sections) >= 1960:
            break
        customer = CLIENTS[j % len(CLIENTS)]
        site = SITES[(j * 5 + index) % len(SITES)]
        ref = code(f"panel/{index}/{j}", "EX")
        q = 110 + 17 * j
        before = 840 + 21 * j
        after = before - 85 - (j * 3) % 70
        if index == 0:
            text = (
                f"{customer} / {site} / quotation {ref}. The legacy software desk priced {q} annual seats at USD {before} each on the previous anniversary. "
                f"The next quote closed at USD {after}. Keeping the seat count fixed puts the reduction at USD {q * (before - after):,}. "
                f"The customer had a competing renewal opportunity. Its owner assigned the full movement to competitive pressure. "
                f"The commercial exhibit uses this reduction to explain pricing on the opening hardware and service package. No field visit appears on the renewal invoice."
            )
        elif index == 1:
            settled = 310_000 + j * 5150
            delay = 2 + (j * 7) % 28
            text = (
                f"{site} collection exhibit {ref}. A remittance of USD {settled:,} arrived {delay} days after the ordinary due date for {customer}. "
                f"The collector left the customer in the observation set only after cash was matched at the bank. The balance is now zero. "
                f"Regional finance treated this payment as one more successful collection at face. The experience table assigns no cash loss to the settled amount. "
                f"It applies the same treatment to overdue invoices still outstanding at the review date."
            )
        else:
            text = (
                f"Signed renewal {ref} for {customer} at {site}. The named buyer renewed {q} units on an agreed price of USD {after}, against USD {before} at its previous renewal. "
                f"The bank matched USD {q * after:,} to the invoice. At constant quantity the previous schedule would have billed USD {q * before:,}. "
                f"The account desk has a signed-in customer number and a counter-signed renewal. Its cash difference of USD {q * (before - after):,} survives any change in the way a guest session is attributed."
            )
        sections.append(text)
    return "\n\n".join(sections)
