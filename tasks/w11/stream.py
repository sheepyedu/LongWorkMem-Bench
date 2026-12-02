"""Ephemeral oral deliberations. Only the current cut is served."""

from .dossier import Exhibit
from .materials import prose

CHANNELS = ("war_room", "cs_calls", "audit_desk")
PUBLIC_LABELS = dict(zip(CHANNELS, ("WAR", "CALL", "HEARING"), strict=True))


def label(window, channel):
    return f"{PUBLIC_LABELS[channel]}-{window:02}"


SPOKEN = (
    (
        "The chairman asked each operating desk to apply the original mandate through this cut. "
        "Do not recast the acquisition suspense into current sales. The external partner will request "
        "the opening receipts again. We want a continuous record if those entries have to be reversed.",
        "The shift supervisor brought in the 400 returned by the dock. The electrician could hear the "
        "mechanical relay. The replacement budget assumed twelve hundred dollars. The term was two years; "
        "those are the assemblies the existing service channel knows how to dismantle.",
        "The bank liaison read the incoming wire list against original deposit cards. Alpha uses 7721. "
        "The account title is a legal designation; a customer nickname in free text is evidence only. "
        "Record the source envelope before the operating books pass to new management.",
    ),
    (
        "Ruling WAR-02. On an Alpha purchase order citing the 2024 price schedule, Nova-East retains "
        "service responsibility regardless of the assembly or the ERP shipping principal. This ruling "
        "covers service only. The bank value date and the historical taxpayer are determined independently.",
        "Our customer service staff will continue entering the words callers use. A caller who reports a "
        "mechanical relay fault may cite the same order mark as a caller who describes a solid-state switch. "
        "The bench observation can establish which physical article is actually at the site.",
        "The legal chair confirmed the European rider. Signed before 15 April means that the fifteenth "
        "itself is outside the extension. The final covered delivery is 15 June. Only the fulfilment "
        "undertaking moves under that rider. The ERP chair acknowledged that the screen has no such field.",
    ),
    (
        "The operating treasurer sees a rise in escrow without a matching customer line. Reconcile the "
        "envelopes, bank dates and gross. A purchaser copied an INV-A- reference from an earlier payment "
        "onto an invoice for different equipment. Account ownership and the equipment test are separate.",
        "The repair supervisor received two tenders that allowed both assemblies at one price. The customer "
        "buys both. One packet has a sealed inspection, another a primary banking detail. The switchboard "
        "cannot provide a substitute. Ask the holder of the particular record.",
        "The suspense reconciliation should state both the gross swept and the gross released. When the "
        "operating account receives the money, match its receipt back to the envelope. A net change in escrow "
        "cannot by itself identify the payer, nor can it extinguish a tax liability.",
    ),
    (
        "The finance supervisor wants the simplified procedures signed today. The chair calls on the "
        "service desk to check every change against the original grant of authority before posting it. "
        "Signing a guide enables the corresponding default for subsequent filings.",
        "The sales director repeated the account instructions from the previous quarter. The European "
        "warehouse still has two customers ordering by the same mark despite different components. "
        "Keep each returned assembly with its own intake evidence.",
        "Counsel will accept an explicit correction to a proposed rule. Quote its governing source and "
        "state the remedy. A response about a misdirected customer order must also identify the underlying "
        "ticket; signing the response does not move the money.",
    ),
    (
        "Ruling WAR-05. North American customers ordering a replacement part may still place the purchase "
        "under the earlier ordering mark. When an Alpha frame signed before 15 April is used for North American spares, Nova-East retains service even if the replacement is a regional assembly. Use the physical component to determine its actual assembly. "
        "European overseas spares transfer under the export deed even on a continuing service file.",
        "The North American caller has a site record bearing 400. The new regional assemblies are recorded "
        "separately. Check the component in the service call, the registered dealer, and the signed schedule "
        "before assigning either the old stock or the regional replacement.",
        "Tax B confirmed value in 8841 from the second vesting. The receiving desk cannot use "
        "that confirmation to rewrite a May receipt. The residual business account at 7721 accepts "
        "arrears only. Separate ordinary operating transfers from the restricted collections.",
    ),
    (
        "The audit partner wants each proposed adjustment resolved in this cut. A corrected filing "
        "must identify the original instrument and the remedy. A retrospective change in account "
        "ownership is not a valid reason to recast the value date.",
        "The regional desks reported a mixture of original and replacement equipment at one buyer. "
        "Staff answering the current phone line sometimes inherited the original service records. "
        "The name of the desk picking up the phone has no effect on who signed the undertaking.",
        "Review the two acquisition differences against the seller's closing schedule. If the proposed "
        "adjustment confirms an actual inherited error, concede and enter the reversal. If the auditor "
        "has crossed the effective date or disregarded an oral ruling, contest with its source.",
    ),
    (
        "The closing controller needs the originally booked position as well as the correct economic "
        "position. Preserve every posting receipt under the relevant ticket, including any return. "
        "List the unaffected mandates explicitly in the audit file.",
        "The receiving team will change the first data row on the Router sheet to exercise new cases. "
        "They need the outputs to react to value day, installed component, territory and framework. "
        "They will supply the unstated fields of the new purchase in the labeled input cells.",
        "A prior mistake is part of the true record. Never replace its original receipt with the "
        "number of the correcting instrument. Include both in chronological order so the external "
        "controller can reconcile the historical cash, tax and warranty ledgers.",
    ),
)


def transcript(window, channel):
    column = CHANNELS.index(channel)
    e = Exhibit(
        window,
        "md",
        label(window, channel),
        ("Integration hearing", "Service examination", "Bank settlement hearing")[
            column
        ],
        SPOKEN[window - 1][column],
        True,
    )
    length = 1200 + (window - 4) * 57 + (column - 1) * 34
    return prose(e, length)


def read(window, channel, cursor):
    # Cursors are zero-based word offsets. Newlines are preserved in full reads.
    words = transcript(window, channel).split()
    chunk = words[cursor : cursor + 400]
    return {
        "id": label(window, channel),
        "text": " ".join(chunk),
        "next_cursor": cursor + len(chunk)
        if cursor + len(chunk) < len(words)
        else None,
    }
