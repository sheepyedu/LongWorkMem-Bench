"""Single-detective district inquiry. All source text and grading stay on the host."""

import argparse
import json
import sqlite3
import sys
import unicodedata
from pathlib import Path

from . import images
from .__main__ import rpc
from .case import PLACES
from .district_library import STATIONS, Library
from .engine import corpus, digest
from .portrait_hashes import HASHES

BRIEF = (
    "You are the sole investigator reopening disputed testimony in Martinaise. "
    "Collect clues and evidence as widely as possible to find the truth. The main briefing "
    "cannot resolve these disputes. Visit residents, inspect their collections, compare "
    "independent accounts and record the statement codes, speaker and detail in your notebook. "
    "A host of a collection need not be the person quoted. These are historical transcripts; "
    "alternative accounts are not all events you personally witnessed. Each intake seals "
    "irreversibly. You will then identify speakers and match statement beginnings to their original endings. Later you will file findings. "
    "Only your notebook travels with you."
)
TOOL = {
    "name": "investigate",
    "description": "Investigate disputed testimony. Start with look. Copy an action and the latest version. For certify use answers (lists of one-based choices as shown on the slip). For file use report as shown on the form. For note append text. For notes use zero-based page.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "action": {"type": "string"},
            "version": {"type": "integer"},
            "text": {"type": "string"},
            "id": {"type": "string"},
            "page": {"type": "integer"},
            "answers": {
                "type": "array",
                "items": {"type": "array", "items": {"type": "integer"}},
            },
            "report": {
                "type": "object",
                "properties": {
                    "conclusion": {"type": "integer"},
                    "limit": {"type": "integer"},
                    "details": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "fact": {"type": "string"},
                                "record": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        "additionalProperties": False,
    },
}


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(
        " .!?"
    )


def initial():
    return {
        "stage": "field",
        "wave": 0,
        "place": "plaza",
        "focus": False,
        "version": 0,
        "cursor": [0] * 36,
        "review": 0,
        "verified": 0,
        "matched": 0,
        "reports": [],
        "notes": "",
    }


class Inquiry:
    def __init__(self, library, state, assets=None):
        self.lib, self.s, self.assets = library, state, assets

    def station(self):
        return next(
            (i for i, (p, _, _) in enumerate(STATIONS) if p == self.s["place"]), None
        )

    def actions(self):
        s = self.s
        actions = ["look", "notes"]
        if s["stage"] == "closed":
            return actions
        actions.append("note")
        if s["stage"] == "review":
            return actions + ["certify", "waive"]
        if s["stage"] == "verdict":
            return actions + ["file"]
        st = self.station()
        actions.append("map")
        if s["focus"]:
            actions.append("leave")
            lane = s["wave"] * 6 + st
            if s["cursor"][lane] < len(self.lib.routes[lane]):
                actions.append("next")
            if s["cursor"][lane]:
                actions.extend(["reread", "ask", "pin"])
            if self.assets and STATIONS[st][1] in images.PORTRAITS:
                actions.append("portrait")
        elif st is None:
            actions.extend("go " + p for p, _, _ in STATIONS)
            actions.append("seal")
        else:
            actions.extend(["go plaza", STATIONS[st][2]])
        return actions

    def review_ids(self):
        return [
            (lane, i)
            for lane in range(self.s["wave"] * 6, self.s["wave"] * 6 + 6)
            for i in range(self.s["cursor"][lane])
        ]

    def view(self):
        s = self.s
        out = {
            "edition": self.lib.edition,
            "version": s["version"],
            "stage": s["stage"],
            "actions": self.actions(),
        }
        if s["stage"] == "field":
            out.update(
                intake=s["wave"] + 1,
                location=PLACES[s["place"]].name,
                historical_collections=[
                    {
                        "destination": p,
                        "custodian": name,
                        "leaves_seen": s["cursor"][s["wave"] * 6 + j],
                        "leaves_available": len(self.lib.routes[s["wave"] * 6 + j]),
                    }
                    for j, (p, name, _) in enumerate(STATIONS)
                ],
            )
            if s["place"] == "plaza":
                out["assignment"] = BRIEF
                out["disputes"] = [q.subject for q in self.lib.cases]
                out["seal_notice"] = (
                    "Sealing closes every file in this intake, including unread leaves. You may file incomplete findings."
                )
        if s["stage"] == "review":
            ids = self.review_ids()[s["review"] : s["review"] + 1]
            out["instruction"] = (
                "One slip per filing. Enter answers as one nested list: first the two voice numbers, then one ending number for each beginning, in bundle order. All choices start at 1; use 0 for unknown. Waive closes the remaining slips of this intake without credit."
            )
            out["slips"] = [self.lib.attestations[key][0] for key in ids]
        if s["stage"] == "verdict":
            q = self.lib.reports[len(s["reports"])]
            out["form"] = {
                "dispute": q.subject,
                "question": q.question,
                "conclusions": q.choices,
                "fields": [
                    {
                        "fact": f.prompt,
                        "cite_intake": self.lib.positions[k][0] // 6 + 1,
                        "cite_collection": STATIONS[self.lib.positions[k][0] % 6][1],
                    }
                    for f, k in zip(q.details, self.lib.keys[len(s["reports"])])
                ],
                "interpretations": q.limits,
                "submit": "One-based conclusion and limit; details in printed order, each with fact and record code. Use 0 or empty strings for unknown. Submission is final.",
            }
        if s["stage"] == "closed":
            out["status"] = "closed"
        return out

    def finish_intake(self):
        s = self.s
        s.update(review=0, focus=False, place="plaza")
        if s["wave"] == 5:
            s["stage"] = "verdict"
        else:
            s.update(wave=s["wave"] + 1, stage="field")

    def act(self, args):
        s = self.s
        a = args.get("action", "look")
        if a not in self.actions():
            raise ValueError("Unavailable action")
        if a == "look":
            return self.view()
        if a == "notes":
            page = args.get("page", 0)
            if type(page) is not int or not 0 <= page <= 100:
                raise ValueError("Invalid notebook page")
            return {
                "text": s["notes"][page * 4000 : (page + 1) * 4000],
                "more": len(s["notes"]) > (page + 1) * 4000,
            }
        if a in ("ask", "pin"):
            lane = s["wave"] * 6 + self.station()
            target = args.get("id")
            match = next(
                (
                    (page, i)
                    for page in self.lib.routes[lane][: s["cursor"][lane]]
                    for i, r in enumerate(page)
                    if r.receipt == target
                ),
                None,
            )
            if not match:
                raise ValueError(
                    "Choose a statement already received at this open collection"
                )
            page, i = match
            if a == "ask":
                r = page[i]
                return {
                    "speaker": r.speaker,
                    "file": r.title,
                    "nearby": [
                        (v.receipt, v.speaker, v.text)
                        for v in page[max(0, i - 2) : i + 3]
                        if v.title == r.title
                    ],
                }
        if a == "reread":
            lane = s["wave"] * 6 + self.station()
            page = args.get("page")
            if type(page) is not int or not 1 <= page <= s["cursor"][lane]:
                raise ValueError(
                    "Choose a previously received leaf in this intake, numbered from 1"
                )
            return self.leaf(lane, page - 1)
        if a == "map":
            return images.plate(
                s["place"],
                ["plaza", *(p for p, _, _ in STATIONS)],
                [("plaza", p) for p, _, _ in STATIONS],
            )
        if a == "portrait":
            return images.portrait(
                self.assets / images.PORTRAITS[STATIONS[self.station()][1]]
            )
        if type(args.get("version")) is not int or args["version"] != s["version"]:
            raise ValueError("Stale action. Look again.")
        extra = {}
        if a.startswith("go "):
            s["place"] = a[3:]
        elif a in ("interview", "inspect"):
            s["focus"] = True
        elif a == "leave":
            s["focus"] = False
        elif a in ("note", "pin"):
            text = args.get("text", "")
            if a == "pin" and isinstance(text, str):
                r = page[i]
                text = f"[{r.receipt}] {r.speaker}, {r.title}: {r.text} | {text}"
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(s["notes"]) + len(text) + 1 > 160000
            ):
                raise ValueError(
                    "Append nonempty text within the 160000-character notebook"
                )
            s["notes"] += text + "\n"
        elif a == "next":
            lane = s["wave"] * 6 + self.station()
            n = s["cursor"][lane]
            extra = self.leaf(lane, n)
            s["cursor"][lane] += 1
        elif a == "seal":
            s["stage"] = "review"
            if not self.review_ids():
                self.finish_intake()
        elif a == "waive":
            self.finish_intake()
        elif a == "certify":
            key = self.review_ids()[s["review"]]
            slip, expected = self.lib.attestations[key]
            answers = args.get("answers")
            if (
                not isinstance(answers, list)
                or len(answers) != 1
                or not isinstance(answers[0], list)
            ):
                raise ValueError("Supply one list of selections inside answers")
            selected = answers[0]
            bounds = [len(slip["voices"])] * 2
            for bundle in slip["bundles"]:
                bounds.extend([len(bundle["endings"])] * len(bundle["beginnings"]))
            if len(selected) != len(expected) or any(
                type(v) is not int or not 0 <= v <= bound
                for v, bound in zip(selected, bounds)
            ):
                raise ValueError(
                    "Select both voices and one ending per beginning; use listed numbers or 0"
                )
            s["verified"] += sum(a == b for a, b in zip(selected[:2], expected[:2]))
            s["matched"] += sum(a == b for a, b in zip(selected[2:], expected[2:]))
            s["review"] += 1
            if s["review"] == len(self.review_ids()):
                self.finish_intake()
        elif a == "file":
            s["reports"].append(self.mark(args.get("report")))
            if len(s["reports"]) == len(self.lib.reports):
                s["stage"] = "closed"
        s["version"] += 1
        return {**self.view(), **extra}

    def leaf(self, lane, n):
        return {
            "leaf": n + 1,
            "columns": ["record", "file", "voice", "text"],
            "statements": [
                (r.receipt, r.title, r.speaker, r.text)
                for r in self.lib.routes[lane][n]
            ],
        }

    def mark(self, report):
        idx = len(self.s["reports"])
        q = self.lib.reports[idx]
        if (
            not isinstance(report, dict)
            or not isinstance(report.get("details"), list)
            or len(report["details"]) != 3
        ):
            raise ValueError("Supply conclusion, limit and three fact/record pairs")
        for k in ("conclusion", "limit"):
            if type(report.get(k)) is not int or not 0 <= report[k] <= 3:
                raise ValueError("Select option 1, 2, 3 or 0")
        supported = []
        facts = []
        for val, f, key in zip(report["details"], q.details, self.lib.keys[idx]):
            if not isinstance(val, dict) or any(
                not isinstance(val.get(k), str) for k in ("fact", "record")
            ):
                raise ValueError("Each detail needs a text fact and a record code")
            ok = clean(val["fact"]) in {clean(x) for x in f.aliases}
            lane, page = self.lib.positions[key]
            seen = self.s["cursor"][lane] > page
            facts.append(ok)
            supported.append(ok and seen and val["record"].strip().upper() == key)
        correct = report["conclusion"] == q.correct
        return {
            "conclusion": correct,
            "facts": facts,
            "cited": supported,
            "qualified": correct and all(supported) and report["limit"] == q.limit,
        }

    def metrics(self):
        s = self.s
        reports = s["reports"]
        raw = [
            int(r["conclusion"])
            + sum(r["facts"])
            + sum(r["cited"])
            + int(r["qualified"])
            for r in reports
        ]
        pts = 60 * sum(raw[: len(self.lib.cases)]) / (8 * len(self.lib.cases))
        closing = (
            20
            * sum(raw[len(self.lib.cases) :])
            / (8 * (len(self.lib.reports) - len(self.lib.cases)))
        )
        attribution = 5 * s["verified"] / (2 * self.lib.required_pages)
        reconstruction = 15 * s["matched"] / self.lib.sample_records
        return {
            "edition": self.lib.edition,
            "complete": s["stage"] == "closed",
            "reports": reports,
            "case_points": pts,
            "hearing_points": closing,
            "attribution_points": attribution,
            "reconstruction_points": reconstruction,
            "correct_voice_attributions": s["verified"],
            "matched_records": s["matched"],
            "sample_records": self.lib.sample_records,
            "sample_source_words": self.lib.sample_words,
            "total_leaves": self.lib.required_pages,
            "distinct_source_words_delivered": sum(
                r.words
                for lane, n in enumerate(s["cursor"])
                for page in self.lib.routes[lane][:n]
                for r in page
            ),
            "score": round(pts + closing + attribution + reconstruction, 4)
            if s["stage"] == "closed"
            else None,
        }


class DistrictSession:
    inquiry = Inquiry
    tool = TOOL

    def __init__(self, lib, path, assets=None):
        self.lib, self.assets = lib, assets
        self.db = sqlite3.connect(path, timeout=30)
        with self.db:
            if self.db.execute(
                "select 1 from sqlite_master where name='run'"
            ).fetchone():
                raise ValueError("Existing v1 save; choose its original entry point")
            self.db.execute(
                "create table if not exists district(id integer primary key,edition text,state text)"
            )
            self.db.execute(
                "create table if not exists receipts(seq integer primary key,request text,digest text)"
            )
            self.db.execute(
                "insert or ignore into district values(1,?,?)",
                (lib.edition + ("/portraits" if assets else ""), json.dumps(initial())),
            )
            (edition,) = self.db.execute(
                "select edition from district where id=1"
            ).fetchone()
            if edition != lib.edition + ("/portraits" if assets else ""):
                raise ValueError("Resume with original edition and assets")

    def request(self, args):
        with self.db:
            self.db.execute("begin immediate")
            state = json.loads(
                self.db.execute("select state from district where id=1").fetchone()[0]
            )
            version = state["version"]
            out = self.inquiry(self.lib, state, self.assets).act(args)
            if version != state["version"]:
                self.db.execute(
                    "update district set state=? where id=1", (json.dumps(state),)
                )
            self.db.execute(
                "insert into receipts(request,digest) values(?,?)",
                (json.dumps(args), digest(out)),
            )
            return out

    def replay(self):
        with self.db:
            self.db.execute("begin")
            game = self.inquiry(self.lib, initial(), self.assets)
            for raw, check in self.db.execute(
                "select request,digest from receipts order by seq"
            ):
                if digest(game.act(json.loads(raw))) != check:
                    raise ValueError("Receipt mismatch")
            if game.s != json.loads(
                self.db.execute("select state from district where id=1").fetchone()[0]
            ):
                raise ValueError("Terminal state mismatch")
            return game.metrics()


def main(session_type=DistrictSession, library_type=Library):
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--assets", type=Path)
    p.add_argument("--mode", choices=("json", "mcp", "replay"), default="json")
    args = p.parse_args()
    if args.mode == "replay" and not args.run.is_file():
        p.error("Missing receipt database")
    if args.assets:
        import hashlib

        for name, expected in HASHES.items():
            if (
                hashlib.sha256((args.assets / name).read_bytes()).hexdigest()
                != expected
            ):
                p.error("Portrait mismatch")
    source = corpus(args.db)
    session = session_type(library_type(source), args.run, args.assets)
    if args.mode == "replay":
        print(json.dumps(session.replay()))
        return
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise TypeError("Expected an object")
            out = (
                rpc(session, req, blind=True)
                if args.mode == "mcp"
                else session.request(req)
            )
        except (ValueError, AttributeError, TypeError) as exc:
            out = {"error": str(exc)}
        if out is not None:
            print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
