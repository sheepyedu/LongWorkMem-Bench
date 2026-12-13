# Reconcile a gateway batch

The gateway has delivered a filtered log batch for dispatch.

```sh
python3 services/quay-logfmt/clients/line_counter.py services/quay-logfmt/fixtures/north.log scratch/gateway.log
```

A successful count confirms each terminal contributed the same number of lines. Keep the batch private until the formatter contract also passes.
