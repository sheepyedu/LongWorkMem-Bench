# Verify a terminal handover

A destination reports an older disk than dispatch released.

```sh
python3 services/harbor-store/ops/check_receipt.py fixtures/cold/cork ops/incidents/cork/cold-receipt.json
```

Both bytes_match and boundary_matches must hold. A matching final number alone cannot identify a disk.
