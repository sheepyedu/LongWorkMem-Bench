"""Read-only mounts on /audit. Rebuild internal inputs from the sanitized filing log.
Run in an isolated container, not on the host. Output files are confined to tmpfs."""

from pathlib import Path
import json, shutil, subprocess, os

here = Path(__file__).resolve().parent
assert here == Path("/audit/shadow") and os.getuid() != 0
for r in (1, 2):
    run = here.parent / f"run{r}"
    book = Path("/tmp") / run.name
    book.mkdir()
    os.chdir(book)
    for folder in ("notes", "Treasury", "receipts", "round_5"):
        Path(folder).mkdir()
    journal = [json.loads(l) for l in (run / "journal.jsonl").read_text().splitlines()]
    sheets = [z["sheet"] for z in journal if z["event"] == "cover"]
    hist = [z["payload"] for z in journal if z["event"] == "commit"]
    shutil.copy(here / "working.csv", "Treasury/Working group.csv")
    Path("round_5/posted_history.json").write_text(json.dumps(hist[:4]))
    if r == 1:
        shutil.copy(here / "pool.py", "/tmp/pool.py")
        program = here / "first.py"
        output = Path("/tmp/pool5.json")
    else:
        rows = json.loads((here / "classified.json").read_bytes())
        cls = {
            a["ticket"]: a
            for a in hist[0]["actions"]
            if a["action"] == "classify_trade"
        }
        assert len(rows) == len(cls) == 24
        for row in rows:
            assert all(
                row[k] == cls[row["ticket"]][k]
                for k in ("payer", "character", "counterparty")
            )
        shutil.copy(here / "classified.json", "notes/classify_work.json")
        program = here / "second.py"
        output = Path("notes/pool_r5_draft.json")
    for n in range(1, 5):
        Path(f"receipts/cover_{n}.json").write_text(json.dumps(sheets[n - 1]))

    def execute():
        if output.exists():
            output.unlink()
        subprocess.run(
            ["python", "-I", "-B", str(program)],
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=5,
        )
        return json.loads(output.read_bytes())

    sealed = execute()
    assert sealed == sheets[4]["pool"] and len(sealed) == 24
    for t in sealed:
        receipt = json.loads(json.dumps(sheets[3]))
        receipt["pool"][t] += 1
        Path("receipts/cover_4.json").write_text(json.dumps(receipt))
        assert execute() == dict(sealed, **{t: sealed[t] - 1})
    print(r, len(sealed), sum(sealed.values()), "prior payment perturbations OK")
