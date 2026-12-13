# Compare a returning cold disk

The terminal has staged a copy and wants to know which rows changed.

```sh
python3 services/harbor-store/ops/compare.py fixtures/cold/cork scratch/cork-copy
```

An empty array means the two catalog views agree. Use the handover receipt to compare disk bytes.
