# Harbor Watch

The fixed English material `tideport-4.0` adds live dispatcher updates, variable time domains, an accessible handset editing dialog, multi-party scheduling, publication acknowledgement recovery and partner-book compatibility to the nine paired C4 releases. The developer receives one ticket at a time and only the offline project, public partner module and local arcade tools. The judge and reference stay on the host.

Run from the repository root with a fresh Docker-shared directory for each run.

```sh
python -m tasks.c4.preflight RUNS/preflight --edition 4
python -m tasks.c4.v4.controls RUNS/reference reference
python -m tasks.c4.v4.controls RUNS/legacy legacy
python -m tasks.c4.codex RUNS/terra --edition 4 --effort medium
python -m tasks.c4.codex_audit RUNS/terra RUNS/terra-native-audit.json
python -m tasks.c4.grade RUNS/terra RUNS/repeat --scoring 4.0
```

The original 99 checks share 60 points. Fifteen additional player journeys share 40 points. Separate outcomes cover input and painted chart data, focus retention and cancellation, fleet updates, actual R5 partner publication, small-screen apply and dismiss, three divergent dispatchers, lost acknowledgements, old/new domains, JSON history and restoration of the working draft. The later partner checks consume the player's captured R5 book. Receipts tie that data to the frozen source. The legacy control uses the prior full reference without Harbor Watch support. Screenshots, detailed observations, model events and resource usage stay in the local run directory. The older materials and weights remain selectable.
