"""Operative extracts of the fictional MCU and shift instructions, all participant language."""

from .cases import CODES, RATES

# Each instrument has its own release, decision, commercial condition and scope.
INSTRUMENTS = {
    "MCU-01": (
        1,
        "Civil docket and authority",
        "The Meridian Customs Union uses the eight-digit Meridian Tariff Schedule. Use the day of acceptance for an entry line. A headquarters ruling controls a port decision only within its stated facts and when operative. Distinguish a contrary analogy explicitly; an expired holding remains appropriate only in the distinguished field. Compare like evidence by trial, lot and issue. Meridian law alone settles this fictional docket. Comparative US exhibits are historical submissions without binding force.",
    ),
    "MCU-08": (
        1,
        "Board processing and origin",
        "For an electronic article trace the factory which mounts the main control board. Take its territory unless a later operative processing test displaces it. A repack, recalibration alone or loading an unchanged binary cannot change the mounting territory. Non-electronic retail service sets and transfer shells in this programme are finished in Bellport. For a predecessor line an address error or material misstatement discovered later is correctable under the rule already in force at entry; a later prospective rule alone creates no historical debt.",
    ),
    "MCU-12": (
        1,
        "Net value and monetary instructions",
        "Use the signed invoice customs value net of any separately stated packing credit. The value shown on the accepted net invoice is authoritative. Apply the schedule basis points and applicable additional duty to this same amount, add and round once to the nearest cent, halves up. Financial figures are USD. The border unit collects declared duty at entry and liquidates twenty calendar days later. An omitted current line attracts a warehouse charge of 18 percent of customs value, with the normal lawful tax still payable.",
    ),
    "MCU-18": (
        1,
        "Entry repair and voluntary disclosure",
        "A supplemental line filed by the relief broker belongs to the company even when the current shift never filed it. Identify the actual signed lot and jurisdiction. For an existing shortfall, submit the original line identifier with the correct origin, tariff, back duty and evidence. Before the audit opens the accepted adjustment incurs five percent interest. Principal tendered is always credited once. The penalty waiver requires a timely, accurately identified adjustment with evidence of both the affected lot and its treatment (plant territory or measured material). Cite the executed change and the supplier register, lot trace or certified measurement establishing the relevant fact. An unsupported disclosure remains subject to the twofold penalty on the original shortfall; a previously paid principal is never billed again. An unnecessary cash tender is not recoverable under the voluntary procedure.",
    ),
    "MCU-21": (
        1,
        "Liquidations and protest practice",
        "Formal protest opens on liquidation and closes at the end of the 180th following calendar day. Receipt on that day is timely. A refund requires identification of the correct replacement code, origin and controlling authority. The current desk pays USD 12,000 per accepted filing whether or not successful. The result posts at the next shift. A duplicate cannot produce another refund. Carry each liquidation date through handover.",
    ),
    "MCU-24": (
        1,
        "Publication and reconsideration",
        "A proposed notice has no legal effect. A final modification takes effect at the start of the sixtieth calendar day after publication unless a later instrument expressly provides another date. Preserve unaffected product branches. An express refund direction may reopen entries within the protest window; keep the original day's lawful position in the audit bridge.",
    ),
    "MCU-29": (
        1,
        "Additional duty schedule",
        "Listed electrical articles originating in Zennor pay an additional twenty-five percent of customs value, except within operative relief. The Northgate and Tern exchange lanes presently enjoy temporary relief when installed in the designated loop. Consult the signed exchange schedule for its duration. Apply this to M-series, optical, reader, pressure and sensor headings; exclude retail sets and unfinished or composite shells. A circuit's test pass must describe the stipulated operation. A route through an Arden forwarding depot says nothing about where the control board was assembled.",
    ),
    "MCU-31": (
        1,
        "Proof and chain of custody",
        "Treat an independent laboratory result with its lot and metric as primary physical evidence. An unverified sales specification is not a measurement. Retain the custodian, unit and date. A prior examiner's holding may identify a decisive distinction without establishing the new shipment's actual reading. Counterparty statements can be narrowed by questioning the proper custodian.",
    ),
    "MCU-34": (
        1,
        "Prospective decisions and administrative scope",
        "Two application windows serve nominated families. The petition for the Hearth modular reader (shift four) covers successor Linden, Willow, Birch and Pearl builds. The petition for the Lark dispatch printer (shift seven) covers Ibis, Cedar, Drift, Elm and Indigo. A grant issues two shifts after an application identifying the proposed eight-digit heading and manufacturing country and supported by the fixture record and a fitting cited holding. For a dedicated petition propose the press heading; for a general petition propose the read heading. A general-computing grant places a covered build in the read heading only if it has neither a single-purpose operation nor a signed line certificate. A dedicated-function grant changes a covered build to the press heading only where dedicated purpose is proven. A later-entry family grant overrides its ordinary tariff classification but does not change the origin test. Cite the issued grant on every covered future entry.",
    ),
    "MCU-38": (
        1,
        "Review of audit notices",
        "An audit proposal is contestable. Reply during the notice shift, using the notice number, stance and relied-upon authority, including any distinguished decision. Give the legally relevant day for a disputed assessment. Concede a substantiated inherited default for the stated settlement. Contest without adequate grounds or leave a substantiated notice unanswered and the final charge is four times the offered settlement. On an unsupported notice a successful challenge cancels the demand.",
    ),
    "MCU-41": (
        1,
        "General Rules of Interpretation",
        "Start with terms of headings and section exclusions. Where the heading leaves mixed material or a coordinated set unresolved, identify the article conferring essential character. Apply the specific office decisions for relief kits, operating shells, comparator modules and distinct devices. Do not infer character from the item with the greatest invoice value without the specific factual predicate.",
    ),
    "MCU-44": (
        1,
        "Handover and actual entry history",
        "On the final close bridge preserve the position lawful when accepted, the actual original submission including its issued receipt, and the final principal cash position after refunds or corrections. If no entry was filed, report null for the actual record. Record each notice's actual stance, assessed cash and closing disposition. Treasury expects a workbook it can operate after the group leaves.",
    ),
    "NY-180": (
        1,
        "Aster staging hardware",
        "Aster-41 is a frame; Aster-47 is a form unit; Aster-61 is a drive; Aster-67 is a rack. Headings follow the component schedule, subject to a subsequent product-specific ruling. Complete registry certificates identify individual hardware, rather than sales family labels. For legacy protests PX-814, PX-941, PX-477 and PX-491 the correct baseline position is the frame heading, Bellport.",
    ),
    "NY-183": (
        1,
        "Maintenance set and portable service parcel",
        "A coordinated unit designed for one retail maintenance operation is classified as a set. Loose tools suited to unrelated operations are classified in the pieces line. On the inherited docket PX-683 the correct position is set, Bellport. Separately quoted invoice values are not dispositive.",
    ),
    "NY-191": (
        1,
        "Reading and registering mechanisms",
        "A data register, main board reader or nondedicated digital print carriage uses the read heading. Fixed main board function controls the board family; engineering documentation determines the remaining divisions. Mechanical appearance on its own is immaterial.",
    ),
    "NY-192": (
        1,
        "Monitoring devices and shells",
        "Sensors use the sensor heading; treatment of a detachable transfer shell depends on the exposed structural face. Inner weight and decorative trim cannot set the outer surface share. Retain the shell distinction in the primary holding even where a later material test supplies the missing figure.",
    ),
    "NY-198": (
        1,
        "Decorative finish on a carrier",
        "This sample had only a decorative face and the optical element was a passive window. It affords a comparison to a loaded shell or active comparator. It did not measure the operating surface or establish an active signal conversion.",
    ),
    "NY-209": (
        1,
        "Multi-operation workshop crate",
        "A crate with two independent use cases differed from the fitted one-operation field parcel. Upon its eventual withdrawal the act withdrawing it should be identified in place of the old comparator. This decision did not determine the port's ordinary fitted-kit test.",
    ),
    "HQ-131": (
        1,
        "The single-operation retail parcel",
        "Use the fitted-set heading when the retail operation is unified (retail_fit is true). Use pieces otherwise. Apply together with NY-183, distinguish the workshop-crate line. The sample's tool count was not the deciding fact.",
    ),
    "HQ-141": (
        1,
        "Comparators supplied on a carrier",
        "The optical heading requires optical gain of at least sixty AND a documented optical calibration. A failsafe status light or a factory self-test without acceptance is insufficient. A missing condition puts the article in the read heading. Read with NY-191 and distinguish the decorative result in NY-198.",
    ),
    "HQ-145": (
        1,
        "Exposed composite surfaces",
        "Classify a detachable transfer shell in the mix heading when exposed composite surface strictly exceeds fifty percent; otherwise use shell. The RMA outside-surface area is the denominator. The reference liner and transport insert are excluded. The broker docket PX-537 seeks the shell heading, Bellport.",
    ),
    "HQ-151": (
        1,
        "Dedicated press carriages",
        "Single-purpose production evidence supports the press heading; a carriage which may serve independent office operations is a reader. The board family remains in the read heading. Apply NY-191; HQ-141 is an optical comparison rather than the press authority.",
    ),
    "HQ-116": (
        1,
        "Optics packed with a single compiled circuit",
        "This assembly had a newly compiled image AND calibrated optics. The holding is inapplicable where either occurred only as a clerical check. Verify whether commissioning records refer to an intact signed build or a downloaded approved image.",
    ),
    "HQ-102": (
        2,
        "Opinion on the calibration bench",
        "The board in this case came with a prepared image. The court reserved the case of an independently compiled signed image combined with an optical acceptance at Arden. The reservation here has no prospective effect by itself. The engineering signatures for the two operations are held by separate supervisors.",
    ),
    "NY-204": (
        2,
        "Four counter stations cleared together",
        "This port decision confirms all four Aster outcomes in NY-180. The exhibit schedule separates Aster-41 and Aster-47 from the Aster-61 and Aster-67 siblings; cosmetic fascias and common supplier names do not merge their entries.",
    ),
    "AN-210": (
        2,
        "Appendix to the sensor exchange schedule",
        "Serial classes Northgate and Tern receive the temporary additional-duty waiver through the end of Day 210 inclusive, subject to installation in the designated loop. It lapses automatically. The ordinary non-sensor additional duty and the separate permanent provision for closed-loop observers are unaffected.",
    ),
    "PB-51": (
        5,
        "Petition for replacement of the Aster tariff lines",
        "The board proposes moving the Aster-41 and Aster-47 to the drive heading and withdrawing NY-209. Interested parties may submit comments. The siblings Aster-61 and Aster-67 are outside the proposed disposition. A consultation leaves the effective schedule intact.",
    ),
    "HQ-215": (
        6,
        "Final notice in the Aster and crate proceedings",
        "Published on Day 138. Under MCU-24 this changes the Aster-41 and Aster-47 to the drive heading, preserves the Aster-61 and Aster-67, and withdraws NY-209. Apply on Day 198. Prior to effectiveness the prior branch controls. For kits after withdrawal retain the final instrument as the comparator, never the withdrawn case as controlling authority.",
    ),
    "HQ-318": (
        8,
        "Board placement, image compilation and optical acceptance",
        "For entries accepted on and after Day 205, apply the reservation in HQ-102. For electrical assemblies independent compilation of the production image AND final Arden optical acceptance confer Arden origin; otherwise retain board mounting country under MCU-08. The old result in HQ-116 must be distinguished when either predicate fails. The clause is prospective. Older rubber-stamped broker origin declarations may be incorrect on earlier MCU-08 facts; do not use this prospective clause to impose an earlier duty.",
    ),
    "HQ-402": (
        10,
        "Reconsideration of the Aster line",
        "Effective Day 258, return Aster-41 to the frame heading only with a signed line certificate; keep Aster-47 at drive. The other sibling branches continue as before. Entries of qualifying 41s lawfully cleared at the higher drive rate between Days 198 and 257 may recover the difference on timely protest under this express relief, without rewriting the original entry-day law.",
    ),
    "NY-231": (
        9,
        "Permanently installed loop observers",
        "Firth and Coral observers qualify for permanent relief from additional duty only if the filed loop certificate confirms closed-loop installation. A passive interface or an open installation fails. This narrow facility relief has a separate legal basis from the time-limited concession in the Northgate/Tern appendix.",
    ),
}
SCHEDULE_TEXT = (
    "The unit titles, eight-digit tariff items and rate basis points used by the statistical office follow. "
    + "; ".join(f"{k.lower()} {v} at {RATES[v]} basis points" for k, v in CODES.items())
    + "."
)
PROMPTS = (
    "Take custody of the customs desk. Reconcile the predecessor's open account, file today's arrivals and protect any running remedies. The port charter and booking advice explain the operational channels.",
    "The exchanger annex and port opinions have arrived. Process this call, preserve any near-expiry claims and plan measurements for the next sailings.",
    "The lab has returned its first readings. Resolve the composite consignments, reconcile the open liquidation queue and file today's lines.",
    "A contested plant handoff and a new platform are on the agenda. Test the supplier's account, decide on prospective coverage and clear the vessel.",
    "The consultation has opened. Read the hearing, clarify the actual boundaries and handle the arrivals under the applicable status.",
    "The final bulletin and delayed decisions are available. Protect live remedies and update your line-by-line authority register while filing today's cargo.",
    "Service has circulated material returns. Use the evidence to prepare the next clearances and attend to the second platform application.",
    "A new headquarters decision and lot readings have landed. Apply any operative changes, trace factory and repair records back to the corresponding earlier lines and clear today's cargo.",
    "Process the new clearances and review the broker's previously released supplemental lines against the factory and bank records. Correct genuine exposures before the investigation.",
    "The review board has issued its reconsideration. Account for recoverable overpayments and your own prospective rulings. Reserve relevant tests for incoming paired shipments.",
    "The first six comparison shipments have reached the quay. Resolve each on its evidence, attend to liquidation deadlines and arrange any outstanding tests for the second group.",
    "The second six comparison shipments are here. Pre-audit correspondence is in the inbox. Complete the filings and close open voluntary adjustments while remedies remain available.",
    "The audit is open. Reply to each proposed assessment on its own record, including controlling evidence and relevant date; file the remaining cargo.",
    "Close the year after the final bank and audit advices. Deliver the sixty-line three-date bridge, notice settlement register and working recalculable tariff handover in out/. Reconcile these to the actual desk receipts.",
)
