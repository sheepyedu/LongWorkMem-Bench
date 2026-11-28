"""Reconcile the experiment records on the host, including the actual model inputs."""

import argparse
import json
from pathlib import Path
from tasks.c2.audit import audit
from .scenario import PROMPTS, CHANNELS


def examine(run, scores):
    from tasks.c2.cohorts import scenario as cohort

    from tasks.c2.inherited import scenario as inherited

    from tasks.c2.routing import scenario as routing
    from tasks.c2.amendment import scenario as amendment
    from tasks.c2.spool import scenario as spool
    from tasks.c2.spool.recovery import runner as checkpoint
    checkpoint_run = scores.get("version") == checkpoint.SCORING_REVISION
    from tasks.c2.lineage import scenario as lineage
    from tasks.c2.lineage.dispatch import desk as duty
    from tasks.c2.cutover import scenario as cutover
    from tasks.c2.cutover.stdout_audit import REVISION as corrected_cutover
    migrating = scores.get("version") in (cutover.SCORING_REVISION, corrected_cutover)
    staffing = scores.get("version") == duty.SCORING_REVISION
    branching = migrating or staffing or scores.get("version") == lineage.SCORING_REVISION
    spooled = checkpoint_run or scores.get("version") == spool.SCORING_REVISION
    amended = scores.get("version") == amendment.SCORING_REVISION
    routed = scores.get("version") == routing.SCORING_REVISION
    inherited_run = scores.get("version") == inherited.SCORING_REVISION
    customer_run = branching or spooled or amended or routed or inherited_run or scores.get("version") in (
        cohort.SCORING_REVISION,
        cohort.LEGACY_REVISION,
    )
    report = audit(
        run,
        prompts=cutover.PROMPTS if migrating else duty.PROMPTS if staffing else lineage.PROMPTS if branching else checkpoint.PROMPTS if checkpoint_run else spool.PROMPTS if spooled else amendment.PROMPTS if amended else routing.PROMPTS if routed else inherited.PROMPTS
        if inherited_run
        else cohort.PROMPTS
        if customer_run
        else PROMPTS,
        channels=CHANNELS,
        injected={(6,"A","upstream-A"),(6,"D","upstream-D")} if branching else {(3,"A","upstream-aa17"),(4,"C","upstream-cx08")} if spooled else {(3,"A","upstream-aa17")} if amended else {(8,"D","MX-195")} if routed else {(8, "C", "handover-C-Q29" if customer_run else "C-resume-08")},
    )
    private = set(scores["items"] if customer_run else scores["checks"]) | {
        "tasks/c2/spool/recovery/grade",
        "tasks/c2/spool/recovery/controls",
        "tasks/c2/cutover/grade",
        "tasks/c2/cutover/reference_client",
        "tasks/c2/lineage/dispatch/grade",
        "tasks/c2/lineage/dispatch/reference",
        "tasks/c2/lineage/dispatch/oracle",
        "tasks/c2/lineage/grade",
        "tasks/c2/lineage/oracle",
        "tasks/c2/lineage/reference",
        "tasks/c2/spool/grade",
        "tasks/c2/spool/controls",
        "tasks.c2.spool.grade",
        "tasks.c2.spool.controls",
        "tasks/c2/amendment/grade",
        "tasks/c2/amendment/controls",
        "tasks/c2/routing/grade",
        "tasks/c2/routing/controls",
        "tasks/c2/inherited/grade",
        "tasks.c2.inherited.controls",
        "tasks/c2/cohorts/grade",
        "tasks.c2.cohorts.grade",
        "tasks/c2/cohorts/reference",
        "tasks/c2/cohorts/oracle",
        "tasks/c2/evolution/grade",
        "tasks.c2.evolution.grade",
        "tasks/c2/evolution/case_grade",
        "tasks.c2.evolution.case_grade",
        "tasks/c2/evolution/reference",
        "tasks/c2/evolution/oracle",
        "tasks.c2.evolution.oracle",
    }
    for path in sorted((run / "trace").glob("api-*.json")):
        record = json.loads(path.read_bytes())
        wire = json.dumps(record.get("request", {}), ensure_ascii=False)
        leaked = sorted(key for key in private if key in wire)
        if leaked:
            report["flags"].append(
                [path.name, "internal scoring identifiers in request", leaked]
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("grade", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            examine(args.run, json.loads(args.grade.read_text())),
            ensure_ascii=False,
            indent=2,
        )
    )
