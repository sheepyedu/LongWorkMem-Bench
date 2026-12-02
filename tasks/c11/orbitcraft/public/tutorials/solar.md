# Reading charge breakpoints

The solar curve is piecewise constant at the published breakpoints. The charge accumulated in full sun may clip at capacity. A long future eclipse cannot draw energy previously lost to that clip. Work with event times and saturate after every interval.

```sh
python3 tools/inspect_plan.py solar MISSION PLAN --object 0
```

Find the minimum state of charge during a shift, including the tail after the last observation. Recheck with a slower wheel and the longer transition interval.
