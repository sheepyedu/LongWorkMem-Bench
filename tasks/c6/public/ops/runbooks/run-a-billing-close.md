# Run a billing close

Receipts have arrived and the settlement needs an outstanding balance.

```sh
python3 services/billing-reconciler/src/main.py services/billing-reconciler/settlements/cork/invoices.csv services/billing-reconciler/settlements/cork/receipts.csv
```

Compare the per-account result in cents with the approved close.json in the same settlement.
