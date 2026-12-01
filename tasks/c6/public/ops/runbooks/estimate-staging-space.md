# Estimate staging space

Two disk copies must coexist while control verifies a release.

```sh
python3 services/harbor-store/ops/forecast_space.py fixtures/cold/cork scratch
```

Compare copy_bytes to available_bytes before starting the copy. The estimate describes this volume at the time it was measured.
