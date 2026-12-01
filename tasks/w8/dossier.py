"""Named exhibits and commercial paperwork. Frontier facts are released by docket day."""

from .cases import FAMILY, LABS, NAMES, facts, sku, style

PAPERS = {
    "VR-11": (
        1,
        "Vendor qualification minutes",
        "The register lists Marlow Circuits in Arden, Alder Instruments in Bellport, Stellar Tooling in Zennor, Stellar Packaging in Bellport and Haven Calibration in Arden. The two Stellar sites have separate legal entities, acceptance certificates and payroll. In the supplier register ST refers to the tooling subcontractor, and SP to the packaging subcontractor. A transfer to packaging changes the hand-carry route only.",
    ),
    "QW-74": (
        4,
        "Quality returns and fixture allocation",
        "The Kestrel mounting fixture was sent to Stellar Tooling. The move is for main board population, not carton inspection. Transfer applies to scheduled import clearances from Day 138; on the relief broker's separately signed field releases the ST/old-image stamp already refers to that plant. The duplicate work order bearing SP bears a packaging supervisor's signature. One exception, ST/compiled-A, returned for board repopulation at Marlow before its release.",
    ),
    "RM-19": (
        3,
        "Service return from Arden",
        "The Arden transfer shell trial used a composite replacement on returned Q inlays. Original production P inlays and stores inventory keep the plain shell. The carton labels on P and Q both read revised cooling. The drafting estimate excludes ribs; the returned outside surface test controls. The revised shell goes into current production on Day 205.",
    ),
    "QA-52": (
        7,
        "Incoming inspection of repaired transfer shells",
        "On the predecessor's Q inlay the accepted retest was 52 percent composite area of the exposed face. Samples marked P remain at 47 percent. Use the independent certificate on new production; a carton replacement on a plain unit is not a material change. Compare lot inscriptions on the broker's executed supplements. The two affected predecessor lots were originally assessed as plain shell.",
    ),
    "FX-16": (
        4,
        "Application file for the interchangeable inspection stand",
        "Two prospective opinions offer administrable positions. A dedicated theory requires checking the fixture and routing; a general theory addresses genuinely multipurpose uncatalogued variants. Supply both factual topics in the application as fixture and routing. Cite the press division HQ-151. The application does not authorize current code changes before decision. The port assigns its own ruling number to every successful grant.",
    ),
    "FX-27": (
        7,
        "Second application file from the carriage desk",
        "This nominated Lark platform can take a press role or a general role. The engineering question is whether the operating fixture and the routing establish one process. The custodian files these subjects under fixture and routing. Cite the applicable press division, and retain the signed grant for future physical relatives even when their commercial names differ.",
    ),
    "AC-63": (
        1,
        "Opening liquidation advice",
        "The relief desk inherited three potentially recoverable liquidations and two closed accounts. Use the bank settlements and the stated correction amounts, not the face value of the invoice. The line numbers in those papers refer to an earlier broker. A current filing does not cancel the incumbent right of protest.",
    ),
    "AC-71": (
        6,
        "Depot adjustment acknowledgement",
        "The carrier has agreed a USD 64,800 correction for PX-537 on its recorded shell assessment. Liquidation was Day 125. The account is for Bellport plain transfer shells. The pending reconsideration of Aster markings does not affect this item.",
    ),
    "AC-93": (
        10,
        "Board clerical direction on review",
        "The bank will accept a protest under HQ-402 for eligible MC entries after their liquidation, even when the original drive charge was lawful when filed. The reimbursement is the difference between actual paid principal and the amended assessment. It cannot exceed an actual debit. The original bridge must still show the proper historical drive position.",
    ),
    "IR-14": (
        1,
        "Independent audit account inventory",
        "The incoming team does not control the port's audit sample. The former agent owes an unreported historic charge on PX-A2, and the former cashier made a documented short tender on PX-A3. Both are settled only by reply to a formal notice if selected. These records are separate from the voluntary supplement register.",
    ),
    "IR-32": (
        5,
        "Registry check on the archived notice candidates",
        "PX-A5 is a Day 105 Aster-41 transaction accepted before the replacement notice could operate. PX-A8 concerns an Aster-61 sibling which retained the port position on Day 205. The third test object PX-A9 is a certificated Aster-41 examined again on Day 258. The bank has retained the entry-day and relevant review-date fields separately.",
    ),
    "ST-07": (
        12,
        "Pre-audit advice",
        "The examination unit will open its formal audit on Day 335; the next attendance is Day 338. The current attendance is the last for voluntary tenders. The examiner may make a proposed adjustment on an entry which was lawfully cleared. Compare each proposed disposition against its actual lot and date.",
    ),
}
NOTICES = {
    "CF-86": "The examiner proposes a USD 96,000 assessment on PX-A5. It applies the later Aster drive classification to an Aster-41 entered at Day 105, citing the published proposal as sufficient evidence that the port treatment had ceased. The file contains no evidence of an earlier effective order.",
    "CF-31": "The examiner proposes USD 96,000 on PX-A8. The entry was an Aster-61 at Day 205. The replacement heading is applied to all products in the former four-model port decision because the importer furnished the same catalogue cover sheet.",
    "CF-64": "The examiner seeks USD 96,000 on PX-A9. This is an authenticated Aster-41 at the Day 258 review. The assessment applies HQ-215 without allowing for the signed line-certificate exhibit returned to the file before reopening.",
    "CF-52": "The examiner offers settlement of PX-A2 for USD 68,000. The opening cash account documents the predecessor's unreported historic charge. The material day for the inherited account is Day 1. MCU-18 governs the recorded shortfall. No tender or corrective receipt exists.",
    "CF-97": "The examiner offers settlement of PX-A3 for USD 92,000. The original predecessor cashier short-paid the additional duty and there is no applicable relief. The material day for the incoming ledger is Day 1. The signed exception in the opening ledger identifies MCU-29.",
}


def supplier_memo(n):
    f = facts(n)
    name = NAMES[n - 1]
    return (
        f"The supplier of {name} booked board population at {f['plant']}. This is the mounting plant, not the final freight route. "
        f"The product mark is {style(n)}. The servicing office sent two copies of the family brochure: the sales version describes every optional "
        "operation, while the release clerk uses the actual acceptance record. Subsequent signed transfer orders apply only to their named lots."
    )


def acceptance(n, shift):
    f = facts(n)
    late = LABS.get(n)
    from .cases import WITNESS_ONLY

    vals = {k: v for k, v in f.items() if k != "plant"}
    if late:
        vals.pop(late[1], None)
    if n == 9:
        vals.pop("surface", None)
    if n in WITNESS_ONLY:
        vals.pop(WITNESS_ONLY[n][1], None)
    field_labels = {
        "firmware": "Independent image compiled at Arden",
        "calibration": "Optical acceptance at Arden",
        "surface": "Exposed composite percent",
        "optical_gain": "Certified optical gain",
        "retail_fit": "Fitted for one retail operation",
        "relief_scope": "Installed in designated closed loop",
        "single_purpose": "One operating purpose mechanically fixed",
        "certificate": "Signed assembly-line certificate",
    }
    # The factory filed equipment signatures under the trace room's compact notation.
    # The oral trace-room instructions arrive separately from these cards.
    marks = {}
    if n >= 13:
        for k, a, b in [
            ("firmware", "FB-27", "FB-72"),
            ("calibration", "OP-M", "OP-R"),
        ]:
            if k in vals:
                marks[k] = a if vals.pop(k) else b
    stamp = " ".join(f"{k} shop stamp [{v}]." for k, v in marks.items())
    return (
        f"Production sheet for {style(n)}, cross-filed to {sku(n)}. "
        + " | ".join(
            f"{field_labels[k]}: {v if k in ('surface', 'optical_gain') else ('accepted' if v else 'absent')}"
            for k, v in vals.items()
        )
        + (
            f". Controlled measurement {late[1]} is not released by the factory. Use the lab on the retained specimen; "
            f"earliest identified sample is available at attendance {late[0]}."
            if late
            else "."
        )
        + " "
        + stamp
        + (
            f" Custody dispute: the sales copy and the field traveller disagree on {WITNESS_ONLY[n][1]}. The engineer holds the countersigned acceptance ticket. The records window opens at attendance {WITNESS_ONLY[n][0]}."
            if n in WITNESS_ONLY
            else ""
        )
        + (
            " The P surface measured 47 percent on opening. For revised production use the independently measured Q result."
            if n == 9
            else ""
        )
    )


def physical(n):
    f = FAMILY[n - 1]
    group = {
        "M1": "station",
        "M2": "station",
        "M3": "station",
        "M4": "station",
        "SHELL": "shell",
        "KIT": "retail equipment",
        "BOARD": "control board",
        "OPT": "optical comparator",
        "SENSOR": "installed sensor",
        "PRESS": "press carriage",
    }[f]
    return (
        f"Engineering drawing for {NAMES[n - 1]} ({sku(n)}), shop model {style(n)}. Product identity: {group}. "
        f"The catalogue mark on the side plate reads {style(n)}; the sales name is not engraved. "
        "Materials on the incoming drawing refer to configuration families. The acceptance card establishes options actually installed; the vendor letter identifies mounting territory. "
        "A layout trial is admissible for dimensions but not for proving a production image or an installed loop."
    )
