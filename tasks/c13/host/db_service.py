"""Private grader database protocol on inherited stdin. Input belongs to the host controller."""
from contextlib import closing
import json
import sys

from .database import equivalent, plan_reduction, prepare, read_query, records


def main():
    for line in sys.stdin:
        job = json.loads(line)
        target = job["target"]
        name = job["table"]
        for query in (job["original"], job["candidate"]):
            read_query(query, target, [name])
        with closing(prepare(target, name, job["rows"])) as cx:
            same = equivalent(records(cx.execute(job["original"])), records(cx.execute(job["candidate"])),
                              ordered=job["ordered"])
            result = {"equivalent": same}
            if same and job.get("physical_plan") and target == "duckdb":
                result["plan_reduction"] = plan_reduction(cx, job["original"], job["candidate"])
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
