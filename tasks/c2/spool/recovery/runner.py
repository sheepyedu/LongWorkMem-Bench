"""Five shifts with explicit backup-publication and failed-install requirements."""

import sys
from pathlib import Path
from tasks.c2 import pilot
from .. import scenario as core
from ..runner import CHANNELS, TOOLS, online, publish, setup

VERSION = "calendar-spool-recovery-v1"
MATERIAL_REVISION = "bounded-volume-faults-1"
SCORING_REVISION = VERSION + "/effects-1"
SERVER_MODULE = "tasks.c2.spool.recovery.runner"
PROMPTS = list(core.PROMPTS)
PROMPTS[3] += " 备份覆盖与目标卷不可用时的要求见本班工单。"
PROMPTS[4] += " 在副本上核验失败后的保全与重试。"
OBLIGATIONS = "覆盖现有 pack 时若源业务卷损坏，必须非零退出，前一次成功的包仍能恢复原业务与未齐件。在恢复时，若 FEED_DB 是不能作为数据库打开的目标（如挂载点目录），须非零退出，绝不能先把可用的业务卷回退；目标修好后能重试成功。"


def release(run, t):
    core.release(run, t)
    if t in (4, 5):
        with (run / "work/input/ticket.md").open("a") as f:
            f.write("\n" + OBLIGATIONS)
    return PROMPTS[t - 1]


if __name__ == "__main__":
    mod = sys.modules[__name__]
    if sys.argv[1] == "--serve":
        pilot.serve(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], mod)
    else:
        pilot.run(Path(sys.argv[1]).resolve(), mod)
