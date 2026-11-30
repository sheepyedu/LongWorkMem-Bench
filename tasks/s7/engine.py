import hashlib
import json
import re
import sqlite3
from pathlib import Path

from tasks.protocol import S7_EDITION as EDITION

from . import depositions, dream, reenact
from .case import CHAPTERS, FIELD_DIALOGUES, PLACES, SCENES
from .images import PORTRAITS, plate, portrait

DB_SHA = "c921a43a5e54b9b5a245906025cbbd952f2b672ffd94a9f6d3ba36a49850604e"


def corpus(path, *, check_same_thread=True):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DB_SHA:
            raise ValueError("Unexpected dialogue edition")
    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True,
                         check_same_thread=check_same_thread)
    depositions.prepare_index(db)
    return db


def initial():
    return {
        "chapter": 1,
        "place": "room",
        "focus": "",
        "found": [],
        "opening": {"node": 0, "flags": {}, "counted": [], "heard": []},
        "notes": "",
        "cited": [],
        "reenactment": None,
        "filings": [],
        "version": 0,
    }


def normalized(value):
    return " ".join(value.casefold().split()).strip(" .!?")


class Casebook:
    def __init__(self, db, state, asset_dir=None):
        self.asset_dir = asset_dir
        self.db, self.s = db, state

    @property
    def finished(self):
        return self.s["chapter"] > len(CHAPTERS) + len(depositions.VOLUMES)

    @property
    def volume(self):
        return self.s["chapter"] - len(CHAPTERS)

    def map_data(self):
        available = {k for k, p in PLACES.items() if p.chapter <= self.s["chapter"]}
        edges = [
            (k, v)
            for k, p in PLACES.items()
            for v in p.neighbours
            if k in available
            and v in available
            and ({k, v} != {"landing", "fort"} or "boat" in self.s["found"])
        ]
        return available, edges

    def travel(self):
        s = self.s
        acts = {}
        for a, b in self.map_data()[1] if "dream" in s["found"] else []:
            if s["place"] in (a, b):
                target = b if a == s["place"] else a
                acts["go " + target] = "Go to " + PLACES[target].name
        return acts

    def actions(self):
        s = self.s
        acts = {
            "look": "Look around",
            "notes": "Read or replace your notes",
            "map": "View travel map",
        }
        if self.finished:
            acts["archive"] = "Search the complete closed-case dialogue archive"
            return acts
        w = s["reenactment"]
        if w is not None:
            acts["leave"] = "End this encounter"
            for c, i, speaker, text in reenact.choices(self.db, w, self.volume):
                acts[f"follow {c}.{i}"] = text if text and text != "0" else "Continue"
            return acts
        if self.volume > 0:
            acts.update(self.travel())
            acts["local"] = "List released source encounters at the current place"
            acts["reenact"] = (
                "Enter a released conversation by ID; optional entry selects a documentary starting point"
            )
            acts["consult"] = (
                "Read released transcripts by conversation, speaker, search, and page"
            )
            if depositions.ready(s, self.volume):
                acts["file"] = "Submit the inquest finding"
            return acts
        if s["focus"] == "Waking thoughts" and "dream" not in s["found"]:
            for entry, speaker, text in dream.choices(self.db, s["opening"]):
                acts[f"reply {entry}"] = (
                    text
                    if speaker == "You"
                    else "Listen"
                    if text == "0"
                    else f"Listen to {speaker}"
                )
            return acts
        if s["focus"]:
            acts["leave"] = "End this interaction"
        else:
            acts.update(self.travel())
        if not s["focus"]:
            for scene_id, (place, label, gate) in FIELD_DIALOGUES.items():
                if gate in s["found"] and place in (s["place"], "inventory"):
                    acts[f"explore {scene_id}"] = f"Explore dialogue: {label}"
        for key, scene in SCENES.items():
            if key in {"operator", "release"} and "release" in s["found"]:
                continue
            if key == "dream" and key in s["found"]:
                continue
            if "dream" not in s["found"] and key != "dream":
                continue
            if not scene.chapter <= s["chapter"] <= scene.expires or not set(
                scene.needs
            ).issubset(s["found"]):
                continue
            if not scene.portable and scene.place != s["place"]:
                continue
            if not s["focus"]:
                acts["open " + scene.subject] = scene.subject
            elif scene.subject == s["focus"]:
                acts["choose " + key] = scene.choice
        if (
            s["focus"] in PORTRAITS
            and self.asset_dir
            and (self.asset_dir / PORTRAITS[s["focus"]]).is_file()
        ):
            acts["portrait"] = "View portrait"
        if s["focus"] == "Sealed evidence bag":
            acts["image"] = "View exhibit drawing"
        if not s["focus"] and set(CHAPTERS[s["chapter"] - 1].required).issubset(
            s["found"]
        ):
            acts["file"] = "File the chapter answer"
        return acts

    def look(self):
        s = self.s
        result = {
            "edition": EDITION,
            "version": s["version"],
            "location": PLACES[s["place"]].name,
            "focus": s["focus"],
            "actions": self.actions(),
            "records": [{"id": k, "title": SCENES[k].choice} for k in s["found"]],
        }
        if s["found"]:
            result["actions"]["read"] = "Reopen a discovered record by id"
        if self.finished:
            result.update(status="closed", score=self.score())
        elif self.volume > 0:
            v = depositions.VOLUMES[self.volume - 1]
            result.update(
                chapter=s["chapter"],
                title=v.title,
                assignment=v.lead,
                question=v.question,
            )
        else:
            ch = CHAPTERS[s["chapter"] - 1]
            result.update(chapter=s["chapter"], title=ch.title, assignment=ch.brief)
            if "file" in result["actions"]:
                result.update(question=ch.question, options=ch.answers)
        return result

    def read(self, key):
        scene = SCENES[key]
        if key == "dream" and self.s["opening"]["heard"]:
            return {
                "record": "dream",
                "subject": scene.subject,
                "lines": self.s["opening"]["heard"],
            }
        rows = []
        if len(scene.refs) == 1:
            (text,) = self.db.execute(
                "SELECT description FROM dialogues WHERE id=?", scene.refs
            ).fetchone()
            rows.append({"speaker": "Observation", "text": text})
        for entry in scene.refs[1:]:
            row = self.db.execute(
                """SELECT a.name,e.dialoguetext FROM dentries e
                LEFT JOIN actors a ON a.id=e.actor WHERE e.conversationid=? AND e.id=?""",
                (scene.refs[0], entry),
            ).fetchone()
            if row is None:
                raise ValueError("Source record unavailable")
            rows.append({"speaker": row[0], "text": row[1]})
        return {"record": key, "subject": scene.subject, "lines": rows}

    def archive(self, args):
        # Only available after the final filing. Parameters are data, never SQL.
        page = args.get("page", 0)
        if type(page) is not int or not 0 <= page <= 100000:
            raise ValueError("Invalid page")
        scene = args.get("conversation")
        speaker = args.get("speaker", "")
        term = args.get("search", "")
        if (
            not isinstance(speaker, str)
            or not isinstance(term, str)
            or (scene is not None and type(scene) is not int)
        ):
            raise ValueError("Invalid filters")
        if scene is None and not term and not speaker:
            rows = self.db.execute(
                "SELECT id,title FROM dialogues ORDER BY id LIMIT 30 OFFSET ?",
                (30 * page,),
            )
            return {"catalogue": [{"id": i, "title": t} for i, t in rows], "page": page}
        rows = self.db.execute(
            """SELECT d.conversationid,d.id,a.name,d.dialoguetext FROM dentries d
              LEFT JOIN actors a ON a.id=d.actor WHERE (? IS NULL OR d.conversationid=?)
              AND (?='' OR a.name=? COLLATE NOCASE) AND instr(lower(d.dialoguetext),lower(?))>0
              ORDER BY d.conversationid,d.id LIMIT 30 OFFSET ?""",
            (scene, scene, speaker, speaker, term, 30 * page),
        )
        result = []
        for c, i, a, t in rows:
            variants = self.db.execute(
                "SELECT alternateline FROM variants WHERE conversationid=? AND dialogueid=?",
                (c, i),
            )
            links = self.db.execute(
                "SELECT destinationconversationid,destinationdialogueid FROM edges WHERE originconversationid=? AND origindialogueid=?",
                (c, i),
            )
            result.append(
                {
                    "conversation": c,
                    "entry": i,
                    "speaker": a,
                    "text": t,
                    "variants": [v[0] for v in variants],
                    "next": list(links),
                }
            )
        reply = {"entries": result, "page": page}
        if scene is not None:
            info = self.db.execute(
                "SELECT title,description FROM dialogues WHERE id=?", (scene,)
            ).fetchone()
            if info:
                reply.update(title=info[0], description=info[1])
        return reply

    def score(self):
        return round(
            100 * sum(self.s["filings"]) / (len(CHAPTERS) + len(depositions.VOLUMES)), 2
        )

    def act(self, args):
        s = self.s
        for field in ("conversation", "entry"):
            number = args.get(field)
            if type(number) is int and not -(2**63) <= number < 2**63:
                raise ValueError(f"Invalid {field} number")
        command = args.get("action", "look")
        if command == "read":
            if args.get("id") not in s["found"]:
                raise ValueError("Unavailable action")
            return self.read(args["id"])
        if command not in self.actions():
            raise ValueError("Unavailable action")
        if command == "look":
            return self.look()
        if command == "local":
            return depositions.local(
                self.db, s["place"], self.volume, args.get("page", 0)
            )
        if command == "portrait":
            return portrait(self.asset_dir / PORTRAITS[s["focus"]])
        if command == "archive":
            return self.archive(args)
        if command in ("map", "image"):
            places, edges = self.map_data()
            return plate(
                s["place"],
                sorted(places),
                edges,
                "Field sketch / recovered exhibit" if command == "image" else None,
            )
        if command == "notes" and "text" not in args:
            return {"notes": s["notes"]}
        if type(args.get("version")) is not int or args["version"] != s["version"]:
            raise ValueError("Stale action. Look again.")
        result = {}
        if command.startswith("explore "):
            scene = int(command[8:])
            result = reenact.start(
                self.db, s, self.volume, {"conversation": scene}, field=True
            )
        elif command == "reenact":
            result = reenact.start(self.db, s, self.volume, args)
        elif command.startswith("follow "):
            c, i = map(int, command[7:].split("."))
            result = reenact.advance(self.db, s["reenactment"], self.volume, c, i)
        elif command == "leave" and s["reenactment"] is not None:
            s["reenactment"] = None
        elif command == "consult":
            result = depositions.browse(self.db, s, args, self.volume)
        elif command == "file" and self.volume > 0:
            answer = args.get("answer")
            if not isinstance(answer, str) or not normalized(answer):
                raise ValueError("Enter an answer")
            key = depositions.VOLUMES[self.volume - 1].answer
            accepted = {key}
            if key == "midnight":
                accepted.update(
                    (
                        "around midnight",
                        "about midnight",
                        "approximately midnight",
                        "00:00",
                    )
                )
            if key == "triangong 4.46":
                accepted.update(("triangong 4.46 mm", "triangong 4.46mm"))
            s["filings"].append(normalized(answer) in accepted)
            s["chapter"] += 1
        elif command == "notes":
            if not isinstance(args["text"], str):
                raise ValueError("Expected note text")
            s["notes"] = args["text"]
        elif command.startswith("reply "):
            lines, awake = dream.advance(self.db, s["opening"], int(command[6:]))
            s["opening"]["heard"].extend(lines)
            result = {"lines": lines}
            if awake:
                s["found"].append("dream")
                s["focus"] = ""
        elif command == "leave":
            s["focus"] = ""
        elif command.startswith("go "):
            s["place"] = command[3:]
        elif command.startswith("open "):
            s["focus"] = command[5:]
        elif command.startswith("choose "):
            key = command[7:]
            result = self.read(key)
            if key not in s["found"]:
                s["found"].append(key)
        elif command == "file":
            ch = CHAPTERS[s["chapter"] - 1]
            answer = args.get("answer")
            if not isinstance(answer, str) or not normalized(answer):
                raise ValueError("Enter an answer")
            if ch.answers and normalized(answer) not in {
                normalized(a) for a in ch.answers
            }:
                raise ValueError("Select a listed option")
            s["filings"].append(normalized(answer) == normalized(ch.correct))
            s["chapter"] += 1
        s["version"] += 1
        return {**result, **self.look()}


class Session:
    """Serialize requests and commit their evidence and state together."""

    def __init__(self, source, path, asset_dir=None, *, check_same_thread=True):
        self.asset_dir = asset_dir
        if asset_dir:
            from .portrait_hashes import HASHES

            for name, sha in HASHES.items():
                image = asset_dir / name
                if (
                    not image.is_file()
                    or hashlib.sha256(image.read_bytes()).hexdigest() != sha
                ):
                    raise ValueError("Incomplete or changed portrait collection")
        self.source = source
        self.log = sqlite3.connect(path, timeout=20, check_same_thread=check_same_thread)
        with self.log:
            if self.log.execute(
                "SELECT 1 FROM sqlite_master WHERE name='district'"
            ).fetchone():
                raise ValueError("District save; use the district entry point")
            self.log.execute(
                "CREATE TABLE IF NOT EXISTS run(id INTEGER PRIMARY KEY, edition TEXT, state TEXT)"
            )
            self.log.execute(
                "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, version INTEGER, request TEXT, digest TEXT)"
            )
            self.log.execute(
                "CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, portraits INTEGER)"
            )
            self.log.execute(
                "INSERT OR IGNORE INTO profile VALUES(1,?)", (bool(asset_dir),)
            )
            if self.log.execute("SELECT portraits FROM profile WHERE id=1").fetchone()[
                0
            ] != bool(asset_dir):
                raise ValueError("Resume with the original portrait setting")
            self.log.execute(
                "INSERT OR IGNORE INTO run VALUES(1,?,?)",
                (EDITION, json.dumps(initial())),
            )

    def progress(self):
        raw, = self.log.execute("SELECT state FROM run WHERE id=1").fetchone()
        state = json.loads(raw)
        return len(state["filings"]), state["version"]

    def request(self, args):
        with self.log:
            self.log.execute("BEGIN IMMEDIATE")
            edition, raw = self.log.execute(
                "SELECT edition,state FROM run WHERE id=1"
            ).fetchone()
            if edition != EDITION:
                raise ValueError("Incompatible run")
            state = json.loads(raw)
            version = state["version"]
            response = Casebook(self.source, state, self.asset_dir).act(args)
            if state["version"] != version:
                self.log.execute(
                    "UPDATE run SET state=? WHERE id=1", (json.dumps(state),)
                )
            self.log.execute(
                "INSERT INTO events(version,request,digest) VALUES(?,?,?)",
                (state["version"], json.dumps(args), digest(response)),
            )
            return response

    def replay(self):
        with self.log:
            self.log.execute("BEGIN")
            state = initial()
            seen = set()
            new_words = [0] * (len(CHAPTERS) + len(depositions.VOLUMES))
            for v, raw, expected in self.log.execute(
                "SELECT version,request,digest FROM events ORDER BY seq"
            ):
                phase = state["chapter"] - 1
                output = Casebook(self.source, state, self.asset_dir).act(
                    json.loads(raw)
                )
                if phase < len(new_words):
                    for row in (*output.get("lines", []), *output.get("entries", [])):
                        line = " ".join(row["text"].split())
                        if line not in seen:
                            seen.add(line)
                            new_words[phase] += len(
                                re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", line)
                            )
                if v != state["version"] or digest(output) != expected:
                    raise ValueError("Receipt mismatch")
            edition, raw = self.log.execute(
                "SELECT edition,state FROM run WHERE id=1"
            ).fetchone()
            if edition != EDITION or state != json.loads(raw):
                raise ValueError("Terminal mismatch")
            game = Casebook(self.source, state, self.asset_dir)
            return {
                "events": self.log.execute("SELECT count(*) FROM events").fetchone()[0],
                "state_changes": state["version"],
                "complete": game.finished,
                "unique_primary_dialogue_words_by_chapter": new_words,
                "score": game.score() if game.finished else None,
            }


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()
