# Inspecting nominal energy use

Run the replay utility on your own submitted operations and compare its minimum charge with the dated battery floor. The public training readout describes nominal hardware. The mission desk's signed register determines the operational floor in a live release.

```sh
python3 tools/replay_energy.py MISSION PLAN VEHICLE
```

Compare the same sequence under two effective floors. A repair can restore capacity without changing the ephemeris or the hardware ID.
