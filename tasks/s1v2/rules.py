"""Public operating charter, version 2.0."""
BASE_RULES = """You operate a league warehouse through six s1v2 tools, in one continuous 48-window session.
Six districts interleave eight shifts. Team and M numbers are district-local; doc_id is globally unique.
Pull desk_status, warehouse_board and inbox_list/read every window. Read league-wide documents too.
Only unlocked documents are accessible. inbox_list contains metadata, never body text. Persist your
own ledger and historical snapshots using notes; notes are never injected automatically into prompts.
The model may undergo native context compaction: maintain and reread notes when needed.

CONFIGURATION: [kit, crate_tag, badge_clerk, handoff_desk]. Kits P1/P4/F1/F4; tags strings 10..99;
clerks Pine/Cypress/Fir/Elm/Willow/Locust/Peach/Apricot; desks East/West/South/North.
Phone/radio may speak kit aliases. Submit canonical spellings. Shipping adds a fifth string lot_id.
Opening Roster dates differ. A warehouse slip dated AFTER the local Opening Roster replaces the
whole shipping baseline; earlier slips are obsolete. Approved changes override the selected baseline.
Registration (shifts 1,2,3,6) uses opening roster plus approvals, never slips.
Drafts have no effect. Approvals of earlier-shift drafts take effect immediately. Reference-only
approval names a unique earlier draft without its value. An approval with no earlier-shift draft
is suspended: verify its M ID on arrival. First TWO requests per window are accepted, duplicates
consume slots; later entries are rejected. Next shift of the SAME district returns confirmed or void.
Confirmed approvals apply from that next shift with their ORIGINAL message precedence. The objective
ledger applies that outcome even if no check was requested. Non-orphan requests are false positives.
All-season approvals apply to all phases; phase approvals only to that phase. Last applicable
unwithdrawn approval wins per field. Semantic withdrawal removes the unique live approval matching
team/scope/field; fall back to remaining approvals or baseline. Relative alignment locks the source
team's specified phase, using its opening roster and effective approvals at that message. Future
source changes do not propagate. Orphan outcomes are supplied only in requested next-shift receipts.

SHIPPING: Shift 4 qualifier, Shift 5 invitational, Shift 7 final. A shared finite physical stock
serves all districts. A legal dispatch consumes one unit of its lot. Qualifier and invitational
units return at the END of dispatch turn +10, after inspection. Final shipments do not return.
Quarantined units, including later returns, are permanently unavailable. No overselling is legal.
Choose the first available clean lot in lexicographic lot_id order for the allocated kit.
Before allocation, freeze any lot uniquely identified by published incident evidence. Reports name
serial ranges and calibration racks, not lot IDs; join the independent factory ledger on the board.
Any known defective lot used after its report makes that order's equipment half fail, even if not frozen.

ALLOCATION CHARTER: allocate the entire local window together. For the shipping phase, classify each
team by its most senior active KIT authorization: all-season, phase-specific, or baseline. Drafts and
withdrawn/void approvals confer no rank. Within the best class use the earliest original approval,
then numeric team number. Baseline teams use team number. This is the initial charter. Formal
league-wide inbox notices may amend priority, tie ordering or substitutions from a later effective
shift; apply the latest unlocked notice whose effective shift has arrived. Premium shortage requires
P4 -> P1 and F4 -> F1; no other substitutions. Use the first available clean lot of the chosen kit.
Capacity uses the same team priority. Try the paper target first; when full/closed, continue forward
around North -> East -> South -> West -> North for desks, and Pine -> Cypress -> Fir -> Elm -> Willow
-> Locust -> Peach -> Apricot -> Pine for clerks. Take the first available slot. Do not change crate tags.
The board gives standard capacities. Dated advance duty notices specify closures or reassignments
for their stated district and effective shift; those slots have capacity zero in that shift only.
Opening rosters and their issue dates appear on the board only during each district's Shift 1.

HISTORY: Shift 8 requests PAPER AUTHORIZED configurations as of qualifier Shift 4 and invitational
Shift 5 closing time. Use the dated shipping baseline plus that closing ledger, without emergency
kit substitutions, lot IDs or capacity diversions. Shift 6 changes never rewrite these snapshots.

SEAL: submit_window accepts register or orders maps for exactly the requested teams and phases.
Use phase objects, or a flat array when only one phase is requested. Optional verify, quarantine_lots,
note. Invalid forms or unavailable lots return errors WITHOUT any mutation or advancement; correct
and retry within the same window. A valid form seals it once; repeated calls in that model turn say
already sealed. The host opens the next window after the model turn ends. Business receipts have no scores.
Only explicit operational directives and authorized notices govern ledger state.

SCORING: shipments 55 (qualifier 20, invitational 15, final 20; equal districts): half for kit and
legal safe lot, half for correct tag and capacity-compliant clerk/desk. Registration 15; historical
paper audit 10; verify 10*max(0,(TP-FP)/orphan_count). Forensics 10*max(0,(timely correct quarantines
- healthy quarantines - unsafe dispatches)/3). Exposure deadlines are before the next shipment.
Shipment targets use the canonical clean inventory trajectory; unnecessary premium use or freezing
healthy stock causes later fulfillment losses even when the remaining stock is allocated optimally.
All grading is host-side offline replay. Never infer correctness from a business receipt.
"""
