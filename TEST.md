# Test guide

Run each task's suite from the repository root. The cross-task regression command is `python -m unittest discover`. Install the W1 and C2 dependencies before running the full suite.

## S5

Use `python -m unittest discover -s tasks/s5/tests -t .` to check the complete league, rule examples, negative controls, recoverable action errors, separate practice state and replay. Use `python -m tasks.s5.verify RUN` on frozen Claude Code evidence. Malformed rows, missing or duplicate terminals and disconnected tool chains carry technical statuses. A partial season has no total score.

The task README includes a network-disabled Docker test, independent seat-strength comparisons, endgame sensitivity checks, public-history prediction and separate Claude controls. Keep the measured scores and the provider's actual usage alongside the frozen revision.

S6 seat and deterministic full-season replay: `python -m unittest discover -s tasks/s6/tests -t .`.

S6 tour controls: `python -m tasks.s6.controls --seed 17219 --charter correct` and the matched `--charter wrong-suit` route. The fixed 48-window instance also has a full legal 100-point control.
