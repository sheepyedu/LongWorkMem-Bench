"""Project the archival office onto an English workspace. All staging is host-only."""

from contextlib import contextmanager
import csv
import hashlib
import html
import io
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError
from tasks.w1.runstate import safe_file
from .catalog import catalog, HAN

# Preserve member order, worksheet styles, raw formulas, comments and workbook properties.
XML_TEXT = re.compile(r'(?<=>)([^<>]+)(?=<)|(?<=name=")([^"]+)(?=")')


def scalar(cat, s, *, inverse=False):
    if inverse:
        return cat.symbol(s, True)
    if not HAN.search(s):
        return s
    if (
        s not in cat.terms
        and (len(s) > 28 or re.search("[。；，：！？“”\n]", s))
        and not re.search(r"\b[A-Z]+\(", s)
        and not s.startswith("=")
    ):
        return cat.text(s)
    try:
        return cat.symbol(s)
    except ValueError:
        return cat.text(s)


def project_file(source, target, cat, *, inverse=False, extension=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    ext = (extension or source.suffix).lower()
    if ext == ".xlsx":
        try:
            if inverse:
                from tasks.w1.scoring_workbook import inspect_package

                inspect_package(source)
            with ZipFile(source) as zin, ZipFile(target, "w") as zout:
                # Freeze/draft identity is scored on real delivered bytes. Keep different
                # English containers distinct even if their normalized XML would match.
                zout.comment = (
                    hashlib.sha256(source.read_bytes()).hexdigest().encode()
                    if inverse
                    else zin.comment
                )
                for info in zin.infolist():
                    data = zin.read(info)
                    if info.filename.endswith(".xml"):

                        def sub(m):
                            v = html.unescape(m[0])
                            # Only text values and worksheet names can be localized.
                            out = scalar(cat, v, inverse=inverse)
                            return m[0] if v == out else escape(out, {'"': "&quot;"})

                        data = XML_TEXT.sub(sub, data.decode("utf-8")).encode()
                    zout.writestr(info, data)
        except (
            ValueError,
            BadZipFile,
            ParseError,
            KeyError,
            TypeError,
            IndexError,
            UnicodeError,
            EOFError,
            OverflowError,
        ):
            if not inverse:
                raise
            # The original grader classifies invalid workbooks and preserves independent evidence.
            shutil.copyfile(source, target)
        return
    if ext not in (".txt", ".csv", ".md", ".eml", ".json", ".jsonl"):
        shutil.copyfile(source, target)
        return
    raw = source.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
        if ext == ".csv" and inverse:
            # Preserve original quoting, BOM and newlines for byte-exact frozen deliveries.
            out = cat.symbol(text, True)
        elif ext == ".csv":
            buf = io.StringIO(newline="")
            writer = csv.writer(buf, lineterminator="\n")
            for row in csv.reader(io.StringIO(text, newline=""), strict=True):
                writer.writerow([scalar(cat, v, inverse=inverse) for v in row])
            out = buf.getvalue()
        elif inverse:
            out = cat.symbol(text, True)
        else:
            out = cat.text(text)
        target.write_bytes(
            raw
            if text == out
            else (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"")
            + out.encode("utf-8")
        )
    except (UnicodeError, csv.Error):
        if not inverse:
            raise
        shutil.copyfile(source, target)


def source_root(work):
    return work.parent / "source-materials"


def publish(work, task, issue):
    """Run the original date generator on its own tree and synchronize only its releases."""
    cat = catalog(task)
    src = source_root(work)
    for name in ("input", "inbox", "out", "notes", "scratch"):
        (src / name).mkdir(parents=True, exist_ok=True)
    index = src.parent / "source-material-index.json"
    before = json.loads(index.read_text()) if index.exists() else {}
    issue(src)
    after = {}
    for top in ("input", "inbox", "out"):
        for path in (src / top).rglob("*"):
            if not path.is_file():
                continue
            key = path.relative_to(src).as_posix()
            stamp = path.stat().st_mtime_ns
            after[key] = stamp
            if before.get(key) != stamp:
                target = work / cat.symbol(key)
                project_file(path, target, cat)
    retired_file = src.parent / "retired-public-paths.json"
    retired = (
        set(json.loads(retired_file.read_text())) if retired_file.is_file() else set()
    )
    retired.difference_update(
        cat.symbol(path) for path in after if path.startswith("inbox/")
    )
    for removed in before.keys() - after.keys():
        if removed.startswith(("input/", "inbox/")):
            name = cat.symbol(removed)
            (work / name).unlink(missing_ok=True)
            if removed.startswith("inbox/"):
                retired.add(name)
    retired_file.write_text(json.dumps(sorted(retired)))
    # Retired borrowing folders must also disappear, including from directory listings.
    for top in ("input", "inbox"):
        for directory in sorted(
            (work / top).rglob("*"), key=lambda p: len(p.parts), reverse=True
        ):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
    index.write_text(json.dumps(after))


def canonical_mail(run, dst, task):
    """Reconstruct the counterparty input from immutable delivered bytes, retaining receipt IDs."""
    cat = catalog(task)
    (dst / "mail").mkdir(parents=True, exist_ok=True)
    for eventfile in (run / "mail").glob("*/*/event.json"):
        end = dst / eventfile.parent.relative_to(run)
        if (end / "event.json").is_file():
            continue
        safe_file(run, eventfile)
        safe_file(run, eventfile.parent / "payload")
        ev = json.loads(eventfile.read_text())
        ev["subject"] = cat.symbol(ev["subject"], True)
        ext = Path(ev["attachment"]).suffix
        ev["attachment"] = cat.symbol(ev["attachment"], True)
        end.mkdir(parents=True, exist_ok=True)
        project_file(
            eventfile.parent / "payload",
            end / "payload",
            cat,
            inverse=True,
            extension=ext,
        )
        (end / "event.json").write_text(json.dumps(ev, ensure_ascii=False))


@contextmanager
def canonical_score(run, task):
    cat = catalog(task)
    with TemporaryDirectory(prefix="office-score-") as td:
        dst = Path(td)
        if not (run / "mail").is_dir():
            raise ValueError("Missing host mail archive")
        canonical_mail(run, dst, task)
        shutil.copyfile(run / "manifest.json", dst / "manifest.json")
        for folder in (run / "snapshots").iterdir():
            (dst / "snapshots" / folder.name).mkdir(parents=True)
            for path in folder.rglob("*"):
                if path.is_file():
                    safe_file(run, path)
                    target = (
                        dst
                        / "snapshots"
                        / cat.symbol(
                            path.relative_to(run / "snapshots").as_posix(), True
                        )
                    )
                    project_file(path, target, cat, inverse=True)
        yield dst
