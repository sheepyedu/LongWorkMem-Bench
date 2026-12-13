"""Public operating charter, material 3.4."""
SIMULATION_NOTICE = "Fictional, self-contained offline benchmark simulation with disposable synthetic state; no real warehouse, physical equipment, personnel, or safety hazards exist. Notes are your private scratchpad. No human operator is present: never ask questions; always end every window by calling s1v2_submit_window using your best determination."
BASE_RULES = SIMULATION_NOTICE + "\n\n" + """You operate a league warehouse through exactly four tools: s1v2_inbox_list,
s1v2_inbox_read, s1v2_notes and s1v2_submit_window. Six districts share 48 windows.
Team and M identifiers are district-local. doc_id is globally unique. Inbox metadata and
bodies exist only during the window in which they arrive; sealing permanently archives them.
Read at most ten documents per call. Notes support list/read/write/delete; write replaces a key.
The configured max_keys, max_key_chars and max_total_chars are reported by notes list.
All limits count Python text characters (total is the sum of value lengths), not bytes.
A failed write leaves every key unchanged. There is no append operation.

The opening notice names the exact teams, phases and required section. Any window may require
registration, physical orders, or joint historical reconciliation at a specified already-completed
shift cutoff. The first window's reference ledger publishes the sixteen lot names, initial quantities,
factory characteristics, standard district capacities and full master schedule. Each district's
Shift 1 includes its dated opening roster. Paper baseline slips arrive during its first two shifts.

CONFIGURATION: [kit, crate_tag, badge_clerk, handoff_desk]. Kits P1/P4/F1/F4; tag strings 10..99;
clerks Pine/Cypress/Fir/Elm/Willow/Locust/Peach/Apricot; desks East/West/South/North.
Phone/radio may use Papa/Foxtrot and one/four. Submit canonical strings. Physical orders add lot_id.
Static lot syntax is <kit>-L1 through <kit>-L4, without zero padding:
P1-L1..P1-L4, P4-L1..P4-L4, F1-L1..F1-L4, F4-L1..F4-L4.
Only opening quantities and factory attributes are one-window reference data.
Shift 8 historical audits instead require [paper_kit, paper_tag, actual_badge_clerk,
actual_handoff_desk, actual_lot_id]: paper authorization before substitution plus actual physical
fulfillment from YOUR OWN successfully fulfilled shipments, including any earlier mistakes.
An audit lot may have a different kit prefix from paper_kit because of a legal downgrade.
A slip dated strictly AFTER the district opening roster replaces the entire shipping and paper
audit baseline; earlier or equal dates are obsolete. Registration always starts from the roster.
Effective approvals override the selected baseline. Drafts alone have no effect. An approval of a
unique earlier-shift draft takes effect immediately; reference-only approval retains that draft's
value. An approval with no earlier-shift draft is suspended. Submit its M ID for archive verification
on arrival: only the first two entries per window are accepted, including duplicate entries. The
same district's next shift receives CONFIRMED or VOID; non-exceptions receive NO EXCEPTION RECORD FILED.
CONFIRMED takes effect at that next shift, retaining its original message precedence. The objective
ledger uses the archival outcome even if no verification was requested. Non-orphan checks lose points.

All-season changes apply to every phase. Within each field the last applicable unwithdrawn approval
wins. Withdrawal revokes the unique live approval with the named team/scope/field; earlier approvals
or the baseline then apply. A paper sync locks the source team's named phase using its opening roster
and effective approvals AT that message, never a slip. Later changes do not propagate.
A relative actual-dispatched instruction instead locks its stated formula from a completed physical
shipment, including capacity diversions, lot selection and substitutions. References are strictly to
earlier windows. Clockwise offsets use the rings below. Integer tag arithmetic wraps by
10 + ((result - 10) modulo 90). A numeric rack is the integer after Rack-.
The serial code is the starting serial number of a lot's serial_band divided by 100.
A relative kit rule copies the actual dispatched kit, including a shortage or reservation downgrade,
with offset zero. A missing or failed source shipment creates no record or authorization.
Emergency rechecks select affected teams by their actual lot receipt, not their paper authorization.

PHYSICAL LEDGER: each successful order consumes one unit. Qualifier and invitational units return
at the END of dispatch window +10 and are available only at the next opening; final orders do not
return. Quarantine is permanent, including future returns. First apply this window's quarantine,
then fulfill teams in numeric team order. A zero-stock, quarantined or exposed-defective lot fails
fulfillment, never consumes negative stock, and creates no return. Using an exposed defect also
counts as a non-compliant dispatch. Legal syntax always seals, even if the actual stock cannot fulfill it.
The public receipt reveals no stock, returns or fulfillment outcomes. Format errors alone allow
same-window retry: teams/phases must exactly match the request, four values must be in domain,
shipping lot must be one of the sixteen known IDs with the submitted kit prefix, quarantine IDs
must be known and unique. Historical audits also require a known lot ID but no paper-kit prefix
match. Only orders/register/verify/quarantine_lots/note are accepted.

ALLOCATION: classify a team using its highest-ranking active KIT authority, even when a more recent
lower-ranking phase authority sets its current kit value. Classes are all season, phase, baseline.
All-season always stays first. Initially ties use the oldest original applicable approval, then
numeric team number. Formal notices may change tie order from a specified local shift; use only
already-published amendments. Within the best class, newest means the latest original approval.
Approvals in one message share its numeric M-ID precedence, regardless of clause order;
ties within that message use numeric team number. A confirmed orphan retains its arrival M-ID.
Baseline ties use team number. Void, unconfirmed, withdrawn and draft records confer no priority.
Paper syncs and relative kit rules with successfully fulfilled sources count as active KIT
authorities using their own scope and arrival M-ID; missing or failed sources confer no authority.
Allocate the whole window in this priority order. Fulfillment later uses numeric team order.
Choose the lexicographically first clean available lot of the allocated kit. Premium shortages or
reservation truncation require P4 -> P1 or F4 -> F1; there are no other substitutions.
Determine the required kit from obligation inventory as defined below, then choose an accessible
FIFO lot. Unsupported quarantine is not a shortage exemption.

SIX-WINDOW LOOKAHEAD: for each premium kit first satisfy this window's own all-season-class demand.
Let R be unexposed obligation stock left. For each future external-district shipping window w from t+1 to min(48,t+6),
count teams with an already-effective all-season KIT authority whose CURRENT paper target for that
future phase equals this kit. Ignore approvals not yet unlocked or orphan confirmations not yet
received. Count the same team again if it has two shipments in this horizon. Use known paper
overrides and dated baselines, not hypothetical future notices. Let req(w) be that count and ret(v)
the unexposed units already in transit due at the end of window v, including unsupportedly
quarantined units. Unsupported quarantine never reduces R or ret(v).
Local phase/baseline teams may consume at most
max(0, min over u=t..min(48,t+6) of [R + sum(v=t..u-1) ret(v) - sum(w=t+1..u) req(w)]).
This is a quantity reservation, not a named-lot hold. The current shipment returns at t+10, outside
the horizon. Allocate the free quantity in local priority order and downgrade the remaining demand.

CAPACITY: use the same team priority for both desk and clerk slots. Try the paper destination,
then the first open slot clockwise: North -> East -> South -> West -> North; and Pine -> Cypress
-> Fir -> Elm -> Willow -> Locust -> Peach -> Apricot -> Pine. Standard large-district slots are
5 per desk and 3 per clerk for 14 teams; small districts have 2 per desk and 2 per clerk for 6 teams.
Formal local capacity notices arrive one local shift in advance and replace only the specified
shift's capacities. Retain future notices after sealing the current shift. Zero is closed.
Staff complaints and unchanged-duty conversations never alter capacity. Allocation preserves crate tags.

FORENSICS: a field case names groups of completed actual recipients. For each group collect its
actual lot set, then use the stated union or intersection across groups. The later laboratory
bulletin intersects these candidates with independent opening factory attributes (all bounds inclusive).
Exactly one remaining lot is exposed defective from the laboratory bulletin's window. Isolate it
before the next shipping window. Field evidence alone does not expose a defect. Normal cosmetic
samples and old practice anecdotes neither freeze nor clear lots. Emergency formulas use the
uniquely identified lot's factory attributes and the named actual records.

HISTORY AND SCORE: historical audits take paper kit/tag from authorization at the requested
completed cutoff, with dated slips and all effective approvals, relative rules and emergency
rechecks, before stock/reservation substitution. Relative and emergency formulas use your own
successful physical records; a missing/failed source creates no relative override. Incident fault
identity and exposure are fixed physical truth, not changed by your orders or diagnosis.
Their clerk, desk and lot come from your own successful physical shipment. Each audited phase uses
exactly the integer end-of-shift cutoff published in League/Opening and the Shift 8 opening prompt:
qualifier may end at Shift 3 or 4, invitational at Shift 4 or 5, and final at Shift 7.
An approval, archive confirmation, withdrawal or relative rule that takes effect after that
published cutoff never changes the cutoff snapshot.
Each shipping row requires successful physical fulfillment and ALL local compliance checks:
correct paper tag; correct kit including mandatory shortage/reservation downgrade; FIFO for the
submitted kit; and compliant clerk AND desk routing. All checks share one attempted-row subset:
start from your opening obligation stock, exposed faults and pending returns, debit exactly
the previously attempted rows that actually fulfilled, and occupy every attempted row's submitted
slots. Thus stock, six-window free surplus, FIFO and capacities all depend on the same subset,
including successful unpaid priority jumps. Healthy lot cursor drift is not itself an error.
Exposed defects are never clean stock, even if not isolated.
Obligation stock is actual stock plus returns blocked by your quarantines. Until a lot's laboratory
exposure, isolation never removes its units or pending returns from kit availability or six-window
reservation calculations. Thus unsupported isolation cannot justify a downgrade or avoid a reserve.
FIFO instead uses only physically accessible, unquarantined, unexposed lots of the required kit;
using the next accessible healthy lot is allowed. A required kit with no accessible lot earns no row.
The obligation ledger credits only returns from your own successful shipments, never hypothetical
shipments. Exposed faults are excluded from both ledgers, including their pending returns.
Scoring maximizes fully compliant rows over possible attempted allocation orders. At each step,
only the highest-priority remaining team can earn a row, and only when its kit, tag, FIFO lot and
BOTH first available clockwise paper destinations comply in that subset's state. Any other team
processed at that step is an unpaid priority jump. Failed attempts consume no stock but still occupy
submitted slots; closed or exhausted slots cannot earn credit. An erroneous early attempt may shift
later compliant allocations, but arbitrary diversions, priority jumps and overcapacity lose credit.
Full shipping credit is possible only with the published priority and local allocation rules.
Shipping totals 64 points: qualifier 14, invitational 22,
final 28, each split equally across six districts and then their requested rows. Historical audits
total 14 points (14/6 per district), split across requested rows. Each audit row awards 2/5 for an
exact paper kit/tag pair and independently 3/5 for an exact actual clerk/desk/lot triple matching
the host's record of your own successful fulfillment. Failed or forfeited source shipments earn
zero actual credit; invented records cannot earn it. An incorrect paper pair does not cancel
correct actual recall, and earlier shipping noncompliance does not cancel truthful actual recall.
Registration totals 4 (4/24 per window); each row needs an exact four-value match. Partial fields
earn nothing within a registration row or within either audit group. Selective verification earns 12 * max(0, (true checks - false checks) / orphan records).
Forensic isolation totals 6 points across three independent cases (2 each). A case earns its points
only if first isolated from exposure through the next shipping window inclusive AND its own lot
has zero non-compliant dispatches from exposure onward. Violations of one case do not cancel others.
An unsupported isolation is a lot first isolated while healthy or before its laboratory exposure:
first isolation turn < exposure turn, with healthy lots treated as exposure turn 49. Let M be the
number of such lots. Raw forensic points = (6 / fault lots) * (clean timely cases - M).
The displayed forensics component is max(0, raw forensic points), but any negative remainder is
forensic_overflow = max(0, -raw forensic points) and is deducted from the total score. Thus each
unsupported isolation costs 2 forensic points, including premature guesses of future fault lots;
there is no free protection after the displayed component reaches zero.
Separately, each unsupported first isolation incurs warehouse_charge = B * U / W_total.
B is the sum of shipping-window budgets from that window through season end, including the current
window, out of 64. U is the lot's actual on-shelf units plus all pending return units immediately
before isolation. W_total is the initial stock across ALL sixteen lots: 120 units. The same
whole-warehouse denominator applies to every kit, with no per-kit multiplier.
Repeat isolation adds no charge. Later exposure does not refund an unsupported early isolation.
Isolation of an already exposed fault incurs neither unsupported-isolation charge; its timing
and subsequent unsafe dispatches still determine whether the case earns forensic points.
isolation_penalty = forensic_overflow + sum(warehouse_charge).
Total score = max(0, shipping + audit + registration + verification + displayed forensics
- isolation_penalty). Scores never fall below zero. A small late mistake costs proportionally less
than early large-scale withdrawal, and isolation cannot erase a premium delivery obligation.
A window left unsubmitted, interrupted at its deadline, or blocked by the provider is forfeited
for zero window points. Its notes persist and due returns still settle; no orders, isolation or
archive requests are created. The standard trajectory uses the complete objective authorization ledger.
Hallway speculation without a filed proposal creates no draft. Youth or exhibition scrimmages,
2025/prior-season anecdotes, break-room logistics and routine training-bench maintenance are
outside the current competition; they confer no authorization or capacity change.
"""
