# C8 · SectorTwin

The official release contains one DeepSeek 4.1 Flash submission through native
Claude Code. R1 through R6 share one conversation and one engineering work area.
The physical and same-access field scores describe those same six signed
packages. Each shift includes its incoming work order, the model's visible
messages, its station tool requests and responses, and its outgoing handover.
A request sent after sealing receives a desk-closed notice. The station export
preserves the response and marks that command with `executed: false`.

[Official result](official/result.json) · [Six-shift review](official/REVIEW.md) · [Trajectory files](official/) · [Task and isolated launch](../../tasks/c8/)

From the repository root use the host-image Python for score verification.
The verifier replays the business-receipt hash chain and both settlements
without contacting a model. Use a new directory to restore a working desk.

```sh
phys=tasks/c8/.local/images/host-sim/usr/local/bin/python
"$phys" -m tasks.c8.archive verify rollout/c8/official
tar -xzf tasks/c8/evidence/official/public-handovers.tar.gz -C tasks/c8/.local
"$phys" -m tasks.c8.archive restore rollout/c8/official --releases tasks/c8/.local/releases --dest tasks/c8/.local/restored
```

A restored desk can be graded with `tasks.c8.grade measure` against the
registered private cases. The recorded measurements reproduce the published
resource scoring. A fresh physical replay measures wall-clock time on its
own host. The complete provider archive and native runtime logs are retained
by the experiment operator.
