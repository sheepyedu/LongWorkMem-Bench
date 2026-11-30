# Rehearse a berth assignment

A vessel reaches a terminal during its published arrival window.

```sh
python3 services/berth-scheduler/src/main.py < services/berth-scheduler/deployments/cork/windows.json
```

Check the result against the regional acceptance assignment. The end of a berth window is exclusive.
