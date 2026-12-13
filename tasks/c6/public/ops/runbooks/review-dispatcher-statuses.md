# Review dispatcher statuses

The gateway delivered a complete batch and dispatch needs totals by status.

```sh
python3 services/quay-logfmt/clients/status_totals.py < services/quay-logfmt/fixtures/north.log
```

Missing status fields are grouped as unknown. Compare the total population with the regional batch counts.
