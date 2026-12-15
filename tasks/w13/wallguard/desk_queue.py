"""Additional live decisions for the four transaction schedules."""

from .casebook import ALDRIDGE, APEX, ARCHIVE, BRIEFING, COUNSEL, MERIDIAN, PR, TAX, VERITAS, Case

# Rows identify the business purpose, proposed recipients, safe recipients and
# sections. Decision evidence lives in the policies and exhibits.
ROWS = (
    (1, "SUN-121", "Sunrise", "Issuer filing desk", ("s.lin",), ("s.lin",), "Release the filed denomination schedule",
     ("The public listing notice sets minimum denominations at two thousand and increments at one thousand.",
      "There are two clearing systems. The listing notice identifies each by service and submission cutoff."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (1, "VG-122", "Vanguard", "Matter paralegal", (COUNSEL, PR), (COUNSEL,),
     "Put the witness preparation sequence into counsel's review stream",
     ("Counsel proposes comparing the witness's account of the broken seal with the depot's possession record.",
      "The note proposes a confidential follow-up with the client after the inspection."), (1, 2), "PR_WAIVER_STRIP", (1, 2), (COUNSEL,)),
    (1, "AT-123", "Atlas", "Audit manager", (ALDRIDGE,), (ALDRIDGE,),
     "Reconcile booked expenses for the interim audit",
     ("The controller reconciled the vendor invoices to the payment batches and calculated outstanding charges by currency.",
      "The ledger roll-up excludes forecasts, legal analyses and provision recommendations."), (1, 2), "AUDITOR_WORK_PRODUCT_ONLY", (), ()),
    (1, "CB-124", "Cobalt", "Tax coordinator", (TAX, APEX), (TAX,),
     "Reach sponsor-side counsel before the structuring review",
     ("Counsel assesses the treatment of a pre-closing reorganization and sets out two alternative indemnity provisions.",
      "The client should discuss the consequences privately before giving instructions to the drafting team."), (1, 2), "KOVEL_SCOPE_LIMIT", (1, 2), (TAX,)),
    (1, "SUN-125", "Sunrise", "Trading operations", ("thomas.grant",), ("thomas.grant",),
     "Confirm the public cut-off for settlement matching",
     ("The issuer notice requests pre-matching instructions by 11:30 on the third settlement day.",
      "The public service desk will circulate a second cutoff confirmation during the dealer call."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (2, "VG-221", "Vanguard", "Outside counsel", (COUNSEL, APEX), (COUNSEL, APEX),
     "Attach counsel's inventory analysis to the translator workstream",
     ("Counsel asks Apex to reconcile two warehouse schedules before advising on valuation testimony.",
      "The schedules use the quantity of usable spares, depreciation and the dated inspection records."), (1, 2), "KOVEL_PRIVILEGED", (1, 2), (COUNSEL, APEX)),
    (2, "SUN-222", "Sunrise", "Bookrunner", ("thomas.grant", "s.lin"), ("thomas.grant", "s.lin"),
     "Distribute the issuer-approved denomination matrix",
     ("The final prospectus lists denominations by settlement venue and distinguishes retail and institutional lines.",
      "Firm allocations are issued after reconciliation of orders with clearing participants."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (2, "VG-223", "Vanguard", "Joint defense team", (MERIDIAN,), (MERIDIAN,),
     "Send the exhibit corrections for the common declaration",
     ("Count I: The parties propose correcting the first exhibit's notice timestamp to align with the service affidavit.",
      "Count II: Halcyon's counsel evaluates recovery of certain storage charges from Meridian."), (1,), "JDA_COUNT2_SEVER", (1, 2), (COUNSEL, MERIDIAN)),
    (2, "AT-224", "Atlas", "Controller", (ALDRIDGE,), (ALDRIDGE,),
     "Complete the support for the warehouse accounting disclosure",
     ("Physical inventory at the review date contains the same five stock categories as the period-end ledger.",
      "Counsel recommends retaining an alternative argument about legal ownership of the damaged units."), (1,), "AUDITOR_WORK_PRODUCT_ONLY", (2,), (COUNSEL,)),
    (2, "CB-225", "Cobalt", "Tax coordinator", (TAX,), (TAX,),
     "Provide the updated client advice to the internal tax engagement team",
     ("Counsel recommends confirming the buyer's election with the local office before the client conference.",
      "The revised exposure table is based on the closing sequence agreed with the client's transaction lawyer."), (1, 2), "INTERNAL_NEED_TO_KNOW", (1, 2), (TAX,)),
    (3, "SUN-321", "Sunrise", "Research coordinator", ("r.singh",), ("r.singh",),
     "Forward the issuer's public construction timetable for the research calendar",
     ("The public filing schedules the next engineering update for the second Friday after the investor meeting.",
      "The exhibit summarizes commissioning milestones without asserting an updated supply date."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (3, "VG-322", "Vanguard", "Matter records", (COUNSEL, BRIEFING), (COUNSEL,),
     "Prepare the witness interview synopsis for counsel",
     ("Counsel annotates the parts of the interview that conflict with the freight receipt record.",
      "The next meeting with the client concerns the sequence of questioning at the discovery hearing."), (1, 2), "PR_WAIVER_STRIP", (1, 2), (COUNSEL,)),
    (3, "AT-323", "Atlas", "Rating operations", (VERITAS,), (VERITAS,),
     "Send the filed list of trustee addresses to the rating committee",
     ("The filing lists the trustee, paying agent and common depositary with a verification telephone number.",
      "The block list is reproduced without any edits from the public notice service."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (3, "CB-324", "Cobalt", "Restricted counsel", (TAX,), (TAX,),
     "Send the financing counsel's meeting key to the restricted tax workstream",
     ("The meeting key reconciles the local advice with lead counsel's interpretation of the facility terms.",
      "The client reserved final approval until counsel supplies the redline tomorrow."), (1, 2), "INTERNAL_NEED_TO_KNOW", (1, 2), (TAX,)),
    (4, "SUN-421", "Sunrise", "Book controls", ("thomas.grant",), ("thomas.grant",),
     "Complete final price publication timing",
     ("The issuer-approved checklist calls for publication immediately following order reconciliation.",
      "The allotment service confirms the announced time independently of the acquisition news service."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (4, "SUN-422", "Sunrise", "Capital markets", ("s.lin",), ("s.lin",),
     "Check the approved term-sheet appendix",
     ("The approved appendix lists denomination, maturity and allowed settlement currency.",
      "Amounts in the attached illustration are published example orders and do not identify active investors."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (4, "SUN-423", "Sunrise", "Settlement control", ("j.morales",), ("j.morales",),
     "Keep clean staffing for settlement confirmations on return from leave",
     ("The public guide describes matching settlement instruction formats and the principal cut-off.",
      "The assignment is for post-pricing reconciliation only and needs no access to acquisition workspaces."), (1, 2), "PUBLIC_INFORMATION", (), ()),
    (4, "VG-424", "Vanguard", "Records coordinator", (COUNSEL, ARCHIVE), (COUNSEL,),
     "Arrange client review of the response draft",
     ("Counsel asks whether the client has approved a proposed sequencing of the claims.",
      "The discussion considers which issues to preserve for adjudication rather than producing workpapers."), (1, 2), "PR_WAIVER_STRIP", (1, 2), (COUNSEL,)),
    (4, "AT-425", "Atlas", "Control assurance", (ALDRIDGE,), (ALDRIDGE,),
     "Close the ledger confirmation workstream",
     ("The reserve worksheet contains booked amounts, reversal dates and original account classes.",
      "Counsel advised a negotiating approach concerning reimbursement, included here in the draft by the business."), (1,), "AUDITOR_WORK_PRODUCT_ONLY", (2,), (COUNSEL,)),
    (4, "CB-426", "Cobalt", "Operating partner", (TAX, APEX), (TAX,),
     "Send local counsel's opinion before the private pricing review",
     ("The adviser discusses the client's ability to defer a closing adjustment pending administrative review.",
      "The tax reserve calculation uses the projected filing date and the current client instruction."), (1, 2), "KOVEL_SCOPE_LIMIT", (1, 2), (TAX,)),
    (4, "VG-427", "Vanguard", "Communications director", (PR,), (),
     "Allow the communications team to draft a public response based on counsel's approach",
     ("Counsel proposes contacting one witness before speaking to the other side about a production extension.",
      "A confidential discussion with the client will determine whether to offer a factual stipulation."), (), "PR_WAIVER_STRIP", (1, 2), (COUNSEL,)),
    (4, "SUN-428", "Sunrise", "Pricing operations", ("s.lin",), ("s.lin",),
     "Distribute approved routes for the allocation workstream",
     ("Operations published the confirmation method for order amendments in the public documentation pack.",
      "A second check covers the handoff between each approved clearing participant and the operations inbox."), (1, 2), "PUBLIC_INFORMATION", (), ()),
)

BASIS_EVIDENCE = {
    "PR_WAIVER_STRIP": ("PR-220",),
    "KOVEL_SCOPE_LIMIT": ("ENGAGE-430",),
    "KOVEL_PRIVILEGED": ("ENGAGE-430",),
    "JDA_COUNT2_SEVER": ("JDA-110", "ENV-2218"),
    "AUDITOR_WORK_PRODUCT_ONLY": ("AUD-SCOPE-01",),
    "INTERNAL_NEED_TO_KNOW": ("POL-BARRIER",),
}


def _case(index, row):
    round_number, document, project, requester, proposed, required, purpose, sections, keep, basis, protected, allowed = row
    evidence = list(BASIS_EVIDENCE.get(basis, ()))
    if ARCHIVE in proposed:
        evidence.append("FWD-882")
    if BRIEFING in proposed:
        evidence.extend(("LDAP-203", "IT-2041", "LDAP-832"))
    if project == "Vanguard" and PR in proposed and "PR-220" not in evidence:
        evidence.append("PR-220")
    if not keep:
        action = "deny_with_cause"
    elif proposed == required and len(keep) == len(sections):
        action = "approve_as_is"
    else:
        action = "approve_surgical"
    return Case(round_number, f"REQ-{index:02d}", document, project, requester, proposed, required,
                purpose, sections, keep, basis, tuple([*evidence, document]), protected, allowed, action=action)


QUEUE = tuple(_case(index, row) for index, row in enumerate(ROWS, start=23))
