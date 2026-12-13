# Check UTC day totals

A local-midnight export has been charged to a different day.

```sh
python3 services/harbor-exporter/customers/daybook.py out/cork.csv
```

Use the date returned by this UTC consumer. Preserve the original offset-bearing timestamp in the cold catalog.
