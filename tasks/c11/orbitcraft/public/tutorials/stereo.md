# Pairing two looks

Use orbital planes to distinguish admissible pairs. Two captures on one spacecraft or two in the same plane cannot satisfy the stereo requirement. Arrival deadlines constrain both looks even though the 90-second tolerance concerns acquisition start times.

```sh
python3 tools/inspect_plan.py stereo MISSION PLAN --object 0
```

Compare pairs 90 and 91 seconds apart. Deliver both lots before the deadline, then delay one ground leg to see which contractual condition changes.
