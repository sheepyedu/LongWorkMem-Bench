# Resolving a serviced facility

Maintenance intervals are half open. A contact ending at the closing second remains timely. A contact beginning one second before reopening still overlaps the closure. A commercial booking and a controller release have different authority.

```sh
python3 tools/inspect_plan.py closure MISSION PLAN --object 0
```

Follow the station call sign to its numeric registry index, identify the effective release, and verify whether each adjacent candidate crosses a boundary.
