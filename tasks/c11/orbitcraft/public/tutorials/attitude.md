# Working with three-axis transitions

Angles are in millidegrees. Use the maximum change across the three components and the effective speed and settling penalty. On a crosslink the receiving endpoint has its own pose. Observe the zero-motion special case before imposing a settling delay.

```sh
python3 tools/inspect_plan.py attitude MISSION PLAN --object 0
```

Place two geometrically disjoint opportunities on the same timeline, then change just the wheel's operating rate. Inspect both neighbours after a reorder.
