# Accept an export summary

A received CSV and its summary have arrived in separate deliveries.

```sh
python3 services/harbor-exporter/customers/read_summary.py out/cork.csv out/cork.json
```

Retain both files when this reader rejects row counts, key bounds or format totals.
