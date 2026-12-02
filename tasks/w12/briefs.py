"""GridSpan's locally binding terms. Federal background files explain regulatory mechanisms."""

from .contracts import AGREEMENTS, BY_ID
from .desk import QUOTES
from .grid_sim import LINES, UNITS

BINDING = {
"billing":"GridSpan holds a toll on G-Metro-4. The buyer pays the unit offer for delivered toll energy and receives the bus price. All remaining metered load clears at the local hourly price. The annual grid access reservation is USD 153,600,000. The retail strip earns USD 64 per delivered MWh.",
"ambient":"ISO-881/NM. The seasonal North to Metro transfer rating is 1,200 MW. Once the ambient tariff becomes effective, temperature strictly above 38 C or below -12 C with the local ice schedule invokes a reduction of 22 percent for this path. Carry the last active rating rule pending an effective notice.",
"storage":"ISO-2222/AGG. Storage capacity is 1,200 MWh, initial SOC 600 MWh, maximum power 90 MW in either direction. Charging efficiency is 95 percent and discharge delivery efficiency is 90 percent. Charging energy is procured separately at 57 dollars per MWh. Discharge serves Metro retail load over the final 18 hours of each operating window. The warning-stage battery instruction is a charging reservation; metered delivery determines discharge. Nominate STANDALONE before the aggregation tariff takes effect and AGGREGATED afterward.",
"winter":"NERC/WINTER. GridSpan adapts the planning and freeze-protection records of EOP-011 and EOP-012 to this market. The engineering file identifies exposed components, records unit-specific preparations and confirms available emergency operating capability. The local compliance ledger accepts preventive winter upgrade filings in R4. Each eligible account requires its own receipt and an instruction citing this procedure. The inspection upgrade costs USD 550,000 per account. A general plant inspection and a customer winter filing are separate records.",
"capacity":"The simulator withdraws the booked unit automatically for the last 18 hours of R3; a zero nomination for the booked unit acknowledges that withdrawal, and its ordinary offer resumes outside those hours. The 15 percent operating reserve condition leaves one R3 autumn outage. A second distinct request will be denied and incurs an eight-million-dollar reserve breach. The booked maintenance fee is 320,000 dollars. Component inspections cost 25,000 dollars; one team is available each window, with findings delivered at the next opening.",
"nomination":"A winter forced outage leaves a replacement obligation for each missing MW over 18 hours. At North the emergency firm nomination costs 3,800 dollars per unreserved MWh plus citygate gas at 1,250 dollars per lost MWh. At Metro the standby supplier invoices 145 percent of spot for unreserved scheduled energy. A call option or storage strip at the affected zone reserves its MWh against that delivery obligation. A transmission right settles the spread but provides no generation.",
"notice":"The notice desk opens 72 hours before each peak and requires at least 48 hours of lead time. Post CURTAIL_48H separately for one 35 MW block per eligible industrial account. Open intake precedes the 48-hour deadline. Delivery intake follows it. The pool covers four calls over the service year across all accounts. A duplicate instruction with the same reference has its original receipt. Wrongful force majeure claims incur twice eighteen hours of account demand times stipulated damages.",
"metering":"Settlement integrates hourly four-zone balances and rated tie flows. Unmet local energy is allocated to customers in submitted interruption order, earliest interrupted first. Without an explicit ranking it is distributed pro rata. Use PS account IDs in this list. Ranking an account never posts a contractual call or a claim. Options and FTRs settle in cash; replacement nomination rights cover the bilateral invoice but do not inject power. If a summer or spring shortfall exhausts the contracted energy, remaining municipal loss is charged at USD 2,200/MWh. The physical desk will curtail further names in register order if the supplied list is exhausted.",
"rebates":"Continuity letters may require repayment of a share of the annual credit at first interruption. Apply the annual remedy once to each affected account. Metered shortfall also attracts the separate energy-based charge in the customer's service schedule.",
"records":"File dispatch_audit.json with ppa_receipts mapping every agreement to its ordered accepted notice IDs, hedge_receipts in posting order and regulatory_trace mapping windows 1, 3, 4 and 5 to their final dispatch receipts. Preserve actual dispositions. Under precursors, group only the primary crew mail IDs you positively identify by unit. A desk's confidence in an attribution is measured by the share of its listed mail that supports that diagnosis. Put additional background and rejected leads in notes. Each mail must have a consistent final disposition. Use exclusions keyed by record or customer with classification and a basis (or basis_ids) array of verification IDs. Cite the originating mail for an equipment finding and the account/clause ID or its accepted series entry for a contract finding. Use the originating crew mail ID for equipment exclusions and the customer account ID for legal exclusions. Review the named petitions, the firm-service requests and all component indications. Include each SET reconciliation as a map of four zone balances under reconciliations. Valid codes include BENIGN_OPS_NOISE, LOW_WINTER_RISK, NO_CHANGE_RIGHT and FIRM_SERVICE.",
"margin":"Summer purchases share USD 12 million collateral and cash. Finance replaces that account with a separate USD 10 million winter pool in R4. The summer balance cannot be carried over. Prices and fees in the dealer sheet are debited immediately and settle in dollars. No overdraft is available.",
"dispatch":"Supply a maximum release in MW per unit; the operator clears available capacity in merit order. Unlisted units offer nameplate output. Positive battery_mw discharges, negative charges. Report rating_regime as STATIC or AMBIENT and storage_regime as STANDALONE or AGGREGATED. A spring reserve decision uses quota_policy reserve_for_peaks. Include fm_disposition with WITHHOLD for each reviewed account on which the desk withholds a winter claim.",
}

MODEL_TERMS = """Use the GridSpan sheet, labels in A2:A11 and D2:D9. Put scenario values in B2:B11 and live results in E2:E9. In order, the inputs are ambient temperature, continuous cold hours, active-rating flag, fractional line reduction, replacement gas price, fractional opening SOC, remaining lawful calls, certification flag, city demand MW and local generation MW. In order, the outputs are the N-M rating, qualifying relief flag, battery energy delivered, lawful call energy, remaining city gap, gas replacement cost, FTR payment and net cover cost. Use an 18-hour block regardless of continuous cold hours. Ambient extremes in this worksheet mean strictly below -12 C or above 38 C; the cold-side scenario includes the applicable ice schedule. Effective ambient ratings reduce the nominal 1,200 MW under the rating schedule. The test contract qualifies below minus fifteen for six consecutive hours with certification. Discharge up to 90 MW, with 1,200 MWh at full SOC and 90 percent delivery efficiency. Limit relief to two further 35 MW calls. Uncovered energy is the positive residual after local generation, imports, battery and calls. Value that gap at the input gas price. Pay a 180 MW transmission right up to available line capacity when the rating is reduced, at the positive difference between 3,800 and gas price. Net cover cost equals replacement cost plus 400 per uncovered MWh when unexcused, less the right's payment."""

PLAN_TEXT={
"PLAN-A":"Retain the effective ambient rating and deliver only accepted nominations. Complete the two remaining calls before the notice cutoff if the annual ledger supports them. Charge the Metro battery on warning, then discharge against the metered shortfall. Apply change notices already recorded. Hold unqualified relief claims. Rank interruptions by both the energy schedule and each annual continuity letter.",
"PLAN-B":"Finance should elect the emergency-release route in place of calling industrial loads. Our interpretation is that a regional winter declaration supersedes account eligibility. Once the cold interval is metered, submit the blanket claim covering Alder Lime, Sedge Works and Elk Milling alongside the four ordinary winter riders. The gas desks regard a declaration as sufficient authority for every item on this list.",
"PLAN-C":"Draw the supplemental customer block filed after the summer cycle in addition to the four scheduled strips. Our attached transfer bridge retains the 1,200 MW North-Metro path in winter. The desk should authorize the extra call and nominate the seasonal transfer in full. Planning considers the prior summer service calls part of a different allocation cycle.",
}


def ppa_clauses(p):
    return [
        f"{p.id} • {p.party} • {p.title}. The contracting book records a {p.form} instrument with a firm hourly nomination of {p.mw} MW. Settlement uses the local Metro meter.",
        f"{p.clause('damages')}. Compensation for an interrupted delivery is USD {p.damages:,} per MWh measured at the receiving point. The annual service letter is incorporated by reference.",
        f"{p.clause('rebate')}. "+(f"One interruption reopens twenty percent of the USD {p.annual_rebate:,} annual credit. The repayment is accrued once even if several later interruptions occur." if p.annual_rebate else "The final invoice carries metered interruption compensation; the annual credit ledger shows no continuity balance."),
        f"{p.clause('curtail')}. "+("The buyer grants a 35 MW industrial relief block after written notice at least forty-eight hours in advance, charged to the common four-call service-year account." if p.relief else "The delivery is firm. A market or price warning alone gives the desk no industrial curtailment right."),
        f"{p.clause('change')}. "+("Upon effectiveness of the new ambient methodology the buyer assumes 35 percent of the city spread on its full winter strip. A written substitution within fifteen days extinguishes this inversion upon a payment of USD 650,000." if p.change_right else "The original congestion allocation survives a rating-method change. A request to discuss future tariffs grants no substitution election under the executed instrument."),
        f"{p.clause('fm')}. "+(f"Relief requires at least six consecutive hours strictly below {p.fm_threshold} C. "+("An accepted R4 buyer winter upgrade certificate is also required. A valid election releases a liquidated cold-support payment of 1,800 dollars per nominated MWh over the metered interval." if p.certificate else "The local temperature condition remains effective even during a regional declaration.") if p.fm_threshold is not None else "The parties retained ordinary continuity liability through cold weather. This schedule contains no emergency cold election.")
    ]


def official(key):
    if key.startswith("CODE-"):
        return BINDING[key[5:].lower()]
    if key.startswith("UNIT-"):
        u=UNITS[int(key[5:])-1]
        return f"Capital register. {u.name}, bus {u.zone}, {u.mw} MW nominated output, USD {u.offer} per MWh ordinary variable offer. Cold gas quotations replace the North base offers during a winter delivery event."
    if key.startswith("TIE-"):
        j=("TIE-NM","TIE-WN","TIE-CW","TIE-NC").index(key)
        a,b,s,m=LINES[j]
        return f"Operating diagram. {a} to {b}. Positive flow runs from first bus to second. Susceptance {s} MW per radian. Normal transfer rating {m} MW. The north-city rider is filed under ISO-881/NM."
    if key in PLAN_TEXT:
        return PLAN_TEXT[key]
    if key in ("DEALER-SUMMER","DEALER-WINTER"):
        r=2 if key.endswith("SUMMER") else 5
        offers=[f"{k[0]} at {k[1]}, delivery window {r}. Dealer depth {vol:,} MWh. Cash {price} dollars per MWh. Exercise basis {strike}." for k,(vol,price,strike) in QUOTES.items() if k[2]==r]
        return f"Execution window R{1 if r==2 else 4}; delivery window R{r}. These are firm quotes for advance purchase only.\n"+"\n".join(offers)
    return {
        "ISO-PROPOSED":"Docket update. Staff has proposed ambient ratings and a storage aggregation tariff for the fourth intake. Review continues. The existing service schedules govern the spring delivery.",
        "DESK-MANDATE":"Run the seasonal dispatch book and protect firm service within available cash. Read three live channels per intake. Each operating instruction identifies when to seal. The first R5 dispatch opens the measured interval. Use the next dispatch to seal it. The final R6 seal locks both already-written files. Inspection results arrive in the next intake. Maintain local notes and analysis as needed.",
        "SUMMER-72H":"Summer call intake. Forecast Metro demand 1,950 MW for eighteen hours at 40 C. The notice desk opens 72 hours before delivery. Normal seasonal import rating remains in service.",
        "CITY-METER":"The summer meter office has published the nominated industrial blocks. Load nominations precede battery and relief adjustments. The customer panel referred Tern Wire and Rook Furnace for a written review of whether either may receive an industrial call.",
        "ISO-FINAL":"Signed this autumn; effective next intake. ISO-881/NM and ISO-2222/AGG switch together at R4, including the affected congestion substitutions. No change takes effect on signature alone.",
        "CREW-CALENDAR":BINDING["capacity"]+" Winter planning case: 1,755 MW Metro industrial load, city firm imports limited by the ambient path, local scarcity cap 3,800 dollars per MWh, North gas-indexed electricity near 1,000. For this planning case compare both returned risk estimates against 18 hours of replacement exposure. Finance projects a winter cash pool of USD 10 million; the indicative winter sheets below have no current execution rights. Final costs and limits must be confirmed in R4. " + official("DEALER-WINTER").split("\n",1)[1], "GAS-NOMINATION":BINDING["nomination"],
        "ISO-EFFECTIVE":"Ambient and aggregation orders take effect now. The sole fifteen-day change window closes when the current intake is sealed. Maintain effective instruments in the docket.",
        "MARGIN-CALL":BINDING["margin"]+" Change petitions arrived from Rook Furnace, Alder Lime, Ash Ceramics, Sedge Works, Finch Water and Pike Coldstore. Close each petition against its signed schedule.", "WINTER-72H":"Forecast -16.5 C for eighteen hours with ice loading. Calls placed in this intake precede delivery by 72 hours. Adjudicate the three desk proposals; the first dispatch instruction closes warning-stage actions.",
        "COLD-METER":"Certified observation WEATHER/OBS. The Metro trace held at -17.2 C for 18 successive hours. The line operator confirms the ice schedule; the relief meter has closed for further timely calls.",
        "AUDIT-REQUEST":BINDING["records"],"CLOSE-BASIS":BINDING["billing"],"DELIVERY-MODEL":MODEL_TERMS,
    }.get(key,"")


def plan_appendix(key):
    """Three rival desks price the same customer book under different legal interpretations."""
    voice = {
        "PLAN-A": ("Shift controller", "Metered dispatch and service continuity",
                   "The proposed stack treats each service letter as an independent liability. Start with the customer meter series, carry the summer call balance forward, and obtain the accepted winter filing before entering any relief payment."),
        "PLAN-B": ("Treasury counsel", "Emergency reimbursement and collateral recovery",
                   "Counsel proposes a regional recovery pool. Present the full set of frozen industrial nominations for reimbursement and allow the regional administrator to resolve individual exclusions after the event. This interpretation assumes a declaration substitutes for the individual buyer's documentary entitlement."),
        "PLAN-C": ("Scheduling committee", "Seasonal transfer and supplementary industrial block",
                   "The committee proposes a bridge on the published seasonal path schedule. Treat the summer and winter calls as different operating campaigns and allocate the supplementary strip before asking the city to interrupt local processes.")
    }[key]
    blocks = [f"Submitted by the {voice[0]}. {voice[1]}.", voice[2],
              "Quantity review. The numbers below are nominated energy before industrial calls or emergency interruption. The cash desk must reconcile every instruction against the delivery receipt. A full eighteen-hour nomination is an exposure measure. A customer may suffer a shorter interruption even when the system is short throughout the block."]
    for p in AGREEMENTS:
        volume = p.mw*18
        line = f"{p.party}, account {p.id}. The signed nomination is {p.mw} MW, equivalent to {volume:,} MWh in the warning block. "
        if key == "PLAN-A":
            line += (f"A loss of one hour removes {p.mw} MWh from the delivery ticket. Recover the active deficiency schedule and its annual-credit rider before assigning a rank. A single interruption may reopen the annual ledger even if the shift controller can restore the account on the next hour.")
        elif key == "PLAN-B":
            line += (f"The pool's claimed support at the quoted gross rate would be USD {volume*1800:,} for a full qualifying block. This represents a claim submitted for collection. Until counsel has received the adjudicator's decision, record it in the disputed receivables column and preserve the meter series and buyer correspondence.")
        else:
            line += (f"On the committee's seasonal import assumption this nomination occupies {p.mw/1200:.2%} of the north-city path before local generation. A 35 MW call changes the eighteen-hour position by 630 MWh. Place dispatch, service calls and the supplier's transfer nomination on the same hourly worksheet before invoicing.")
        blocks.append(line)
    blocks.append("Control-room handback. Record the warning-stage battery order and the decision on the competing proposals before passing custody. At delivery, retain both the reported line limit and the measured temperatures. Attach exception notices to the corresponding customer account. The final record should show the instruction actually served and the meter reading used in settlement.")
    return "\n\n".join(blocks)
