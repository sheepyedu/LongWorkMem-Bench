# Find the owner of an invoice

A settlement names an invoice without its terminal.

```sh
python3 services/harbor-store/ops/route_receipt.py archive:cork/invoice
```

Use the returned region, berth and backup path to locate the issued receipt. A null owner requires dispatch review.
