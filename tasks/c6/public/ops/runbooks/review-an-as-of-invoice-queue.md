# Review an as-of invoice queue

Billing needs to enumerate invoices visible by a signed cutoff.

```sh
python3 services/harbor-exporter/customers/overdue.py out/cork.csv 2026-04-30T23:00:00+00:00
```

The cutoff is inclusive. A missing account and a zero-valued account have different accounting consequences.
