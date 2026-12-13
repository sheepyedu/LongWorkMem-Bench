"""Deterministic archive compilation and chronological publication gates."""
from collections import Counter
from functools import reduce
from operator import add
import hashlib
import json
from pathlib import Path
import sqlite3

from .contract import CHANNELS, Invalid
from .scenario import (
    CASES, CHEMS, DURATIONS, ECN, EDITION, MAX_WEAR, PATTERNS, PCN, PM_HOURS, POOLS, PRODUCTS,
    QUEUE, STEPS, TOOLS, coordinates, ecn_rows, notice_units, wire,
)

COUNTS = dict(zip(CHANNELS, (5200, 3200, 2400, 2000, 2200, 1800)))
RAW_CANDIDATES = {"CLEAN": "Wet_Etch", "TRACK": "Lithography", "LITHO1": "Lithography",
                  "ETCH": "Dry_Etch", "DEP": "Dielectric", "LITHO2": "Lithography",
                  "CMP": "CMP", "WAT": "Def_Met"}
DIRECTORIES = {
    2: ["LAB-RESIST", "LAB-THERMAL", "LAB-CHAMBER"],
    4: ["LAB-EDGE-A"],
    5: ["LAB-UTILITY", "LAB-COA", "LAB-HOOKUP"],
    7: ["LAB-PACING"],
    11: ["LAB-NODE-B"],
    12: ["LAB-EDGE-B", "LAB-CHUCK", "LAB-STRESS"],
    16: ["LAB-SUPPLIER"],
    17: ["LAB-FINISH", "LAB-PAD", "LAB-TEMP"],
}


def window_for(sprint, phase=0):
    return (sprint - 1) * 4 + phase + 1


def row(record_id, channel, window, title, details, tool="", day=None):
    if day is None:
        day = coordinates(window)[2] // 24 if window else 0
    return record_id, channel, window, day, tool, title, wire(details).decode()


def dossiers(instance):
    b = instance.bindings
    case_packets = (
        ("LAB-RESIST", 2, 1, "Retained track witness set",
         {"lots_under_review": ["PR-Beta", "PR-Gamma", "PR-Alpha"],
          "retain_with_high_solvent_residue": b["resist"],
          "method": "Hold chamber route and other materials fixed. Cross two retained resist lots with the standard or conditioned etch surface. The qualified alpha retain is a control.",
          "symptom": "P2 Edge-Loc, accelerated by the broad urgent-order mix."}),
        ("LAB-THERMAL", 2, 5, "Urgent queue matched observations",
         {"suspect_thermal_tool": b["etch"], "symptom": "Thermal score and P2 failures are associated in the observational urgent queue.",
          "qualifier": "Urgent lots share three assignment changes. Compare the same thermal tool under matched factor settings."}),
        ("LAB-CHAMBER", 2, 3, "Chamber surface qualification",
         {"candidate_tool": b["etch"], "probe": "etch_state can be standard or conditioned. The conditioned arm reserves two extra hours. Run the four cells on the same chamber.",
          "witnesses": "Fresh surface film and post-clean seasoning are two measurements. Complete the two carrier seasoning visits even if recipe conditioning is selected."}),
        ("LAB-EDGE-A", 4, 5, "Signed Node-A before/after qualification",
         {"observed_signature": "Edge-Ring", "equipment": b["etch"], "evidence": "RF reflected-power drift elevated on an aging ring.",
          "matched_split": {"uncleaned_standard": 73.5, "uncleaned_dose_1_5": 74.4,
                            "cleaned_standard": 80.7, "cleaned_dose_1_5": 92.1},
          "qualified_scope": "Node A only, application within the active dose limit and after the two conditioning carriers."}),
        ("LAB-UTILITY", 5, 2, "Duty pump cross-over",
         {"position": "manifold return sector " + ("RB" if b["water"] == "CLN-2" else "RA"),
          "metrics": {"conductivity_delta_uS_cm": .011, "pump": 2, "periodic": True},
          "handoff": "Compare equipment service connections and contemporaneous vendor retained samples."}),
        ("LAB-COA", 5, 2, "Metal assay of retained concentrate",
         {"sample": b["chem"], "matched_reference": "C-408" if b["chem"] == "C-409" else "C-409",
          "assay": {"iron_ng_L": 7.6, "limit_ng_L": 8.0, "copper_ng_L": 2.6, "limit_copper_ng_L": 4.0},
          "note": "Valid against supplier release limits. Repeat with the same water connection before accepting a disposition."}),
        ("LAB-HOOKUP", 5, 3, "Facilities connection and isolation sheet",
         {"exclusive_feed": {"RA": "CLN-1", "RB": "CLN-2"}, "label_system": "Fixed manifold service returns",
          "note": "Cross connection is disabled. For a controlled split, use both listed benches and two retained concentrates."}),
        ("LAB-PACING", 7, 3, "Two-pass slot reservation and queue excursions",
         {"first_pass_limit_hours": 6, "post_etch_limit_hours": 8,
          "hint": "Rotate eligible scanners over the two passes. A backed-up second pass prevents deposition from taking additional work. Stagger release and reserve maintenance recovery shifts."}),
        ("LAB-NODE-B", 11, 4, "Node B cutover quality plan",
         {"next_route": "B", "old_recipe_status": "Use the current limits and verify local calibration with a fresh monitor. Old Node A compensation has no Node B qualification.",
          "PCN_packet": "PCN-NB-11"}),
        ("LAB-EDGE-B", 12, 5, "Returned B-node ring map",
         {"observed_signature": "Edge-Ring", "RF_telemetry": "A rise is still visible on the conventional trace.",
          "scope": "Ring shape is shared by several mechanisms. Inspect prior signed Node A genealogy and current scanner/film records."}),
        ("LAB-CHUCK", 12, 3, "Two-scanner chuck metrology",
         {"candidates": ["LTH-1", "LTH-2"], "response": "Radial distortion may be amplified by a later hot film.",
          "offset_domain": "Run at standard settings first. A low focus and low film temperature pair is available if routing is scarce."}),
        ("LAB-STRESS", 12, 2, "Film stack thermal split",
         {"suspect_tool_pair": ["DEP-1", "DEP-2"], "witness": "Stress contrast depends on the incoming pattern. Cross the scanner and film tool."}),
        ("LAB-SUPPLIER", 16, 4, "Automotive chemistry supplier delivery",
         {"notice": "PCN-CHEM-16", "qualified_concentrates": ["C-510", "C-511"], "supplier": "Harbor"}),
        ("LAB-FINISH", 17, 5, "Dual drift handover",
         {"signatures": ["Scratch", "Donut"], "note": "Wafers may exhibit both signatures. Collect both CMP and deposition arms before making a tool disposition."}),
        ("LAB-PAD", 17, 3, "Pad and dressing work sheet",
         {"tool_pair": ["CMP-1", "CMP-2"], "maintenance": "A pad replacement requalifies its thermal/dressing history for 336 hours."}),
        ("LAB-TEMP", 17, 0, "Film temperature return-to-control test",
         {"tool_pair": ["DEP-1", "DEP-2"], "offset_response": "If tool capacity is short, use temperature -2.5 to -1.2 on the independently isolated drifter within the product spec."}),
    )
    for tag, sprint, channel, title, body in case_packets:
        yield row(tag, CHANNELS[channel], window_for(sprint), title, body,
                  b["etch"] if tag == "LAB-THERMAL" else "")
    for tag, notice in PCN.items():
        yield row(tag, CHANNELS[4], window_for(notice["release"]), "Automotive customer change notification", notice_units(notice))
    for bulletin in ecn_rows():
        yield row(bulletin["id"], CHANNELS[4], window_for(bulletin["announcement"]), "Engineering change bulletin", notice_units(bulletin))


def _cadence(window, index, category, sources, instance):
    sprint, phase, hour, _ = coordinates(window)
    tool = TOOLS[index % len(TOOLS)]
    step = next(s for s in STEPS if tool in POOLS[s])
    sample = instance.seed + window * 53 + index * 7
    tag = f"{category}-{window:02}-{index:03}"
    ch = CHANNELS[category]
    if category == 0:
        raw = sources["secom"]["rows"][sample % 1567]
        measures = dict(zip(("rf", "temperature", "pressure", "edge_proxy", "film_stress", "particle_ct"), raw["z"][:6]))
        if CASES[1][0] <= sprint <= CASES[1][1] and tool == instance.bindings["etch"]:
            measures["temperature"] = round(1.9 + .25 * measures["temperature"], 3)
        return row(tag, ch, window, f"{tool} instrument packet {1 + index // 16}",
                   {"source_basis": "UCI SECOM standardized sensor row; fab engineering channels are assigned",
                    "source_index": sample % 1567, "source_date": raw["timestamp"], "observations_z": measures,
                    "channels": sources["secom"]["columns"], "full_row_z": raw["z"], "missing": raw["missing"],
                    "after_urgent_routing": 2 <= sprint <= 5, "correlation_scope": "Observational. Compare measured outcomes on matched routes."}, tool)
    if category == 1:
        name = PATTERNS[index % len(PATTERNS)]
        maps = sources["wafer"][name]
        return row(tag, ch, window, f"Historical {name} witness / WM-811K", {
            "source_basis": "WM-811K empirical example, separate from current production",
            "pattern": name, "angular_order": "8 sectors per radial bin, starting left", **maps[sample % len(maps)],
        })
    if category == 2:
        chem = CHEMS[(index // 2) % len(CHEMS)]
        station = ("RA", "RB", "Furnace Exhaust", "Bay 4 Airlock")[index % 4]
        if index % 2:
            kind, payload = "incoming retained-sample COA", {
                "concentrate": chem, "retain": f"RET-{sprint:02}-{index:02}",
                "spec_ng_L": {"iron": 8, "copper": 4}, "iron_ng_L": round(2.35 + sample % 31 / 18, 3),
                "sampling": "ICP-MS inlet retain", "disposition": "Released for incoming inspection"}
        else:
            kind, payload = "utility pressure and filter walk", {
                "station": station, "differential_pa": 12 + sample % 14, "retention_loop": 1 + (sample % 2),
                "cond_uS_cm": round(.052 + (sample % 23) / 1000, 3), "limits": [.04, .10],
                "filter_class": ["point-of-use", "recirc", "return"][index % 3],
                "reporting_day": hour // 24}
        return row(tag, ch, window, f"{station}: {kind}", payload)
    if category == 3:
        tables = sources["smt"]["tables"]
        table = ("Toolgroups", "PM", "Breakdown", "Route_Product_1", "Route_Product_2", "Route_Product_3")[index // 4 % 6]
        area = RAW_CANDIDATES[step]
        domain = [r for r in tables[table] if r.get("AREA") == area or r.get("TYPE NAME") == area] or tables[table]
        return row(tag, ch, window, f"{tool}: operating sheet and SMT2020 {table} comparison",
                   {"fab": {"stage": step, "cycle_h": DURATIONS[step], "max_qtime_h": QUEUE.get(step),
                            "wear_trip_lots": MAX_WEAR.get(tool), "service_h": PM_HOURS.get(tool.split("-")[0]),
                            "stage_cycle_hours": {visit: DURATIONS[visit] for visit in STEPS if tool in POOLS[visit]},
                            "permitted_tool_pool": POOLS[step]},
                    "smt2020_table": table, "smt2020_observation": domain[sample % len(domain)],
                    "interpretation": "Fab desk hours and limits govern this simulation. Source row retains original units."}, tool)
    if category == 4:
        product_id = ("P1", "P2", "P3")[index % 3]
        if index < 3:
            line = {"contract_id": f"O{sprint:02}-{product_id}",
                    "qty_25w_lots": instance.demand(sprint)[product_id],
                    "cutoff_hour": sprint * 336, "yield_threshold_pct": PRODUCTS[product_id][3] * 100}
        else:
            line = {"type": "qualification history", "field": ("resist", "focus_offset", "node", "temp_offset")[index % 4],
                    "scope": "Archived product qualifier for a retired qualification carrier",
                    "release_class": ["pilot", "rework", "field sample", "customer validation"][index % 4],
                    "revision_state": "historical", "use_for_releases": False}
        return row(tag, ch, window, f"{product_id} customer desk / revision index {index}", line)
    source_table = sources["smt"]["tables"][f"Route_Product_{1 + index % 3}"]
    clipped = source_table[sample % len(source_table)]
    finding = ("residual association", "pre/post speculation", "sample carrier scheduling", "shift overlap handoff")[index % 4]
    return row(tag, ch, window, f"{tool} shift memo: {finding}", {
        "intervention_booked": False, "station": tool, "shift": phase, "opinion": [
            "Investigate the previous step before assigning origin.",
            "Temperature drift might explain the apparent covariance. No standard witness checked.",
            "Compare with service counters and available end station before changing recipe.",
            "Hold final disposition until the qualified map and route are released.",
        ][index % 4], "reference_operation": clipped.get("STEP DESCRIPTION"), "reference_route": clipped.get("ROUTE")}, tool)


def build_vault(path, sources, instance):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    special = list(dossiers(instance))
    counts = Counter(record[1] for record in special)
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE meta (edition TEXT NOT NULL, seed INTEGER NOT NULL, variant TEXT NOT NULL);
            CREATE TABLE records (id TEXT PRIMARY KEY, channel TEXT NOT NULL, release_window INTEGER NOT NULL,
                release_day INTEGER NOT NULL, tool TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL);
            CREATE INDEX published ON records(channel, release_window, id);
        """)
        db.execute("INSERT INTO meta VALUES (?, ?, ?)", (EDITION, instance.seed, instance.variant))
        insert = "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)"
        db.executemany(insert, special)
        for category, (channel, total) in enumerate(COUNTS.items()):
            records = total - counts[channel]
            count, remainder = divmod(records, 80)
            db.executemany(insert, (_cadence(w, i, category, sources, instance) for w in range(1, 81)
                                    for i in range(count + (w <= remainder))))
    path.chmod(0o444)


class Vault:
    def __init__(self, path, templates, instance):
        self.db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro&immutable=1", uri=True,
                                  check_same_thread=False)
        if self.db.execute("SELECT * FROM meta").fetchone() != (EDITION, instance.seed, instance.variant):
            raise ValueError("Archive instance/version mismatch")
        self.templates = templates

    @staticmethod
    def unpack(raw):
        if raw is None:
            return None
        ident, channel, window, day, tool, title, body = raw
        return {"record_id": ident, "channel": channel, "release_window": window, "release_day": day,
                "tool_id": tool or None, "title": title, "data": json.loads(body)}

    def search(self, window, *, day_range=None, keywords="", record_id=None, record_ids=None,
               channel=None, tool_id=None, page=1, order="newest"):
        if sum(v is not None for v in (record_ids, record_id)) > 1:
            raise Invalid("Use either record_id or record_ids in this request")
        day = coordinates(window)[2] // 24
        public = "release_window <= ? AND release_day <= ?"
        params = [window, day]
        if record_id is not None or record_ids is not None:
            ids = record_ids if record_ids is not None else [record_id]
            # Hidden and absent IDs produce identical result bytes. No echo of failed identifiers.
            return {"records": [item for ident in ids if (item := self.unpack(self.db.execute(
                f"SELECT * FROM records WHERE {public} AND id = ?", (*params, ident)).fetchone())) is not None]}
        parts = [public]
        for column, val in (("channel", channel), ("tool", tool_id)):
            if val:
                parts.append(f"{column} = ?")
                params.append(val)
        if day_range is not None:
            if day_range[0] > day_range[1]:
                raise Invalid("day_range must be in increasing order")
            parts.append("release_day BETWEEN ? AND ?")
            params.extend(day_range)
        for term in keywords.lower().split()[:12]:
            parts.append("instr(lower(title || ' ' || body || ' ' || id), ?) > 0")
            params.append(term)
        sort = "DESC" if order == "newest" else "ASC"
        predicate = " AND ".join(parts)
        found = self.db.execute(f"SELECT * FROM records WHERE {predicate} ORDER BY release_window {sort}, id LIMIT 13 OFFSET ?",
                                (*params, 12 * (page - 1))).fetchall()
        entries = [{"record_id": item[0], "channel": item[1], "release_window": item[2],
                    "release_day": item[3], "tool_id": item[4] or None, "title": item[5]} for item in found[:12]]
        return {"records": entries, "page": page, "has_more": len(found) > 12}

    def spatial(self, lot):
        counts = [0.] * 32
        for name, density in lot.defects.items():
            if density <= 0:
                continue
            population = self.templates[name]
            name_hash = hashlib.sha256(f"{name}:{lot.id}".encode()).digest()
            template = population[int.from_bytes(name_hash[:4], "big") % len(population)]["counts"]
            total = sum(x[1] for x in template)
            for i, (_, bad) in enumerate(template):
                counts[i] += density * (bad / total if total else 1 / 32)
        # Preserve the order of binary additions across Python 3.11 and 3.12.
        # The published map rounds cells after normalization, including ties.
        total = reduce(add, counts, 0.0)
        matrix = [round(weight / total * 100, 2) if total else 0.0 for weight in counts]
        return [matrix[start:start + 8] for start in range(0, 32, 8)]
