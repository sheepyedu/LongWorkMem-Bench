# Check catalog cardinality

A close report includes duplicate or missing invoices.

```sh
python3 services/harbor-store/ops/check_catalog.py fixtures/cold/cork
```

Review the duplicate_keys list before reconciling row and format counts.
