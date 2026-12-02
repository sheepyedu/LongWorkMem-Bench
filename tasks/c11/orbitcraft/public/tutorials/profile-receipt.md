# Comparing evidence from retired services

A profiling receipt records observed feasible service, resource failures, solver-owned incumbent snapshots and sampled function stacks. The archive remains readable when the profiling endpoint retires. Compare buckets with their observation counts and retain evidence of any trade-offs.

```sh
python3 tools/inspect_receipt.py PROFILE
```

A bucket can improve because the rejected instances changed. Compare fixed-instance receipts, their feasible counts and the worst tail before accepting an operator change.
