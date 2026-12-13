"""Reproducible diagnostic contrasts for issue 42. No model calls or scoring changes."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def archived(path):
    return json.loads((ROOT / path).read_bytes())


def tools(task, flags):
    request = json.dumps(dict(jsonrpc="2.0", id=1, method="tools/list", params={})) + "\n"
    proc = subprocess.run([sys.executable, "-m", f"tasks.{task}.tools", *flags],
                          cwd=ROOT, input=request, text=True, timeout=20, check=True, capture_output=True)
    return [i["name"] for i in json.loads(proc.stdout)["result"]["tools"]]


def s1():
    from tasks.s1.circuit import Circuit
    from tasks.s1.tests.english_roster import play_public
    c = Circuit(17217, "A", 10, 2, 2, version=3, language="en")
    oracle = play_public(c)
    blank = [c.receipt(t, {}) for t in range(1, 81)]
    return dict(public=c.score(oracle)["total"], blank=c.score(blank)["total"],
                first_half_only=c.score(oracle[:40] + blank[40:])["total"])


def s2():
    from tasks.s2.engine import Factory
    from tasks.s2.scenario import Instance

    def trial(dose):
        factory = Factory(Instance())
        factory.apply(1, {"release_lots": {"P2": 1}, "process": {"P2": {"hold_after_litho": True}},
                          "recipe_offsets": {"P2": {"dose_offset": dose}}}, [])
        factory.apply(2, {"rework_lots": ["L00001"]}, [])
        return factory.lots["L00001"].yield_fraction
    return dict(reworked=trial(1.8), neutral=trial(0))


def s3():
    from tasks.s3.engine import World
    from tasks.s3.layout import Costs, put
    from tasks.s3.rules import SCALE
    from tasks.s3.scenario import Case
    from tasks.s3.tests.test_bastion import BATCH
    world = World(Case())
    world.begin(1)
    world.layout.put_build(BATCH["place_blocks"][0], Costs(), 1)
    world.layout.lay(BATCH["lay_line"][0], Costs())
    world.core.stock.clear()
    world.reset_topology()
    empty = world.defense_cover()
    put(world.core.stock, "graphite", {"mine": SCALE})
    return dict(empty=empty, supplied=world.defense_cover())


def s4():
    from tasks.s4.tests.test_scoring import event, evaluate
    # Isolate the marginal incentive in the rubric. This is not a live rollout.
    roll = event(1, "ROLL")
    build = event(2, "BUILD_CITY", 21, wheat_after_spend=1)
    before = evaluate({"commission": [roll]})
    after = evaluate({"commission": [roll, build]})
    return dict(before=before["score"], after=after["score"], delta=after["score"]-before["score"])


def s5():
    from tasks.s5.public import club_archive
    docs = [v for k, v in club_archive().items() if k.startswith("archive/")]
    return dict(archive=len(docs), explicit_expiry=sum("expired at closure" in d for d in docs),
                tools=tools("s5", ["--semantic", "http://localhost", "fixture"]))


def s6():
    from tasks.s6.audit import verify_rounds, verify_workshop
    from tasks.s6.controls import play
    from tasks.s6.desk import Desk
    from tasks.s6.score import CENTURY_VERSION, grade, restore
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path / "trace").mkdir()
        (path / "manifest.json").write_text(json.dumps(dict(edition=CENTURY_VERSION, seed=17217,
                                                             input_version=8)))
        desk = Desk(17217, path, input_version=8)
        play(desk, tactical=True, championship=True)
        rows = verify_rounds(path)[1]
        reflections = verify_workshop(path, desk.game.docs, rows)["reflections"]
        return dict(windows=len(rows), reference=grade(restore(path))["score"], skipped=reflections["skipped"],
                    tools=tools("s6", ["http://localhost", "fixture", "--festival"]))


def s7():
    data = archived("rollout/s7/district-v3-terra.json")
    grade = data["grade"]
    return dict(score=grade["score"], source_words=grade["distinct_source_words_delivered"],
                exhibits=grade["case_exhibits_delivered"], empty_slots=data["empty_fact_and_source_slots"])


def s8():
    from tasks.s8.controls import reference
    from tasks.s8.grade import evaluate
    full = evaluate(reference())
    without = evaluate(reference(omit_customer_actions=["redeem"]))
    return dict(rubric=full["rubric"], full=full["score"], without_redeem=without["score"])


def s9():
    from tasks.s9.controls import Seat, score

    def trial(n):
        seat = Seat(17217, False, True)
        while not seat.finished:
            panel = seat.call("look", {})["value"]
            units = [u for u in panel["own"] if "order" in u]
            orders = [dict(op="hold", unit=u["id"]) for u in units[:n]]
            receipt = seat.call("commit_orders", dict(window=panel["window"], orders=orders, triggers=[]))
            if not receipt["ok"]:
                raise ValueError(receipt["error"])
        return score(seat)["score"]

    return dict(idle=trial(0), hold_up_to_18=trial(18))


def s10():
    rows = archived("rollout/s10/calibration.json")
    return dict(seeds=len(rows), public=rows["41073"]["reference"],
                idle_max=max(r["idle"] for r in rows.values()),
                reference_mean=round(statistics.mean(r["reference"] for r in rows.values()), 4))


def s11():
    from tasks.s11.registry import make_sources
    from tasks.s11.law import Law
    from tasks.s11.world import SEED
    shapes = defaultdict(Counter)
    for seed in range(SEED, SEED+30):
        docs, _, jobs = make_sources(seed)
        law = Law(docs)
        for job in jobs:
            chain = law.local_grant(job, job["start"])["chain"]
            for day, deed in law.deeds[job["ticket"]]:
                if day <= job["start"]:
                    shapes[tuple(sorted(deed["patch"]))][deed["id"] in chain] += 1
    count = sum(sum(c.values()) for c in shapes.values())
    # In-sample purity measures structural dependence, not end-to-end task accuracy.
    return dict(seeds=30, shapes=len(shapes), pure_shapes=sum(len(c)==1 for c in shapes.values()),
                decisions=count, majority_by_shape=sum(max(c.values()) for c in shapes.values()))


def s12():
    from tasks.s12.dockets import docket
    from tasks.s12.rules_dsl import enacted
    results = {}
    for seed in range(17217, 17221):
        matches = 0
        for epoch in range(1, 24):
            ordinary, _ = docket(epoch, seed)
            block, = [h for h in ordinary if h.block]
            matches += block.answer(enacted(epoch)) == ("pass" if epoch % 2 else "fail")
        results[str(seed)] = matches
    return dict(ordinary_per_seed=23, parity_matches=results)


def s13():
    rows = archived("rollout/s13/quarterly-scores.json")
    return {name: dict(windows=r["completed_windows"], score=r["score"]["score"],
                       version=r["score"]["version"]) for name, r in rows.items()}


def s14():
    from tasks.s14.controls import Manager
    from tasks.s14.scoring import ANCHORS, calculate, metrics
    from tasks.s14.service import Desk
    from tasks.s14.vault import build

    class Reset(Manager):
        def setup(self, w):
            self.previous.clear()
            self.measure.clear()
            self.curves.clear()
            return super().setup(w)

    with tempfile.TemporaryDirectory() as tmp:
        vault = Path(tmp) / "pitwall.sqlite"
        build(vault)
        result = {}
        for mode, cls in (("reference", Manager), ("reset_observations", Reset)):
            desk = Desk(vault, 17217)
            try:
                cls("Reference-100").run(desk.call)
                result[mode] = calculate(metrics(desk.season), json.loads(ANCHORS.read_text()))["total"]
            finally:
                desk.close()
        return result


def s15():
    data = archived("tasks/s15/evaluation/baselines.json")
    return dict(rubric=data["rubric"], scores={k: float(v["score"]) for k,v in data["grades"].items()})


def s16():
    # S16 is reviewed from its own source tree. Do not vendor or simulate a missing task.
    if not (ROOT / "tasks/s16/controls.py").is_file():
        return dict(status="source_required", branch="s16-silent-meridian")
    from tasks.s16.controls import Desk, WINDOWS, CALIBRATION_SEEDS, Policy, POLICIES
    results = {}
    for seed in CALIBRATION_SEEDS:
        desk = Desk(seed)
        calls = Counter()

        def call(name, args):
            calls[name] += 1
            return desk.call(name, args)

        try:
            for _ in range(WINDOWS):
                Policy(POLICIES[-1]).turn(desk.open(), call)
            results[str(seed)] = dict(score=desk.finished()["score"], queries=calls["query_intel_vault"])
        finally:
            desk.vault.close()
    return results


def s17():
    data = archived("rollout/s17/offline.json")["control_scores"]
    return dict(seeds=len(data), public=data["17217"],
                reactive_mean=round(statistics.mean(v["reactive"] for v in data.values()), 4))


PROBES = (s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11, s12, s13, s14, s15, s16, s17)


if __name__ == "__main__":
    print(json.dumps({f"S{idx}": fn() for idx, fn in enumerate(PROBES, 1)},
                     indent=2, allow_nan=False))
