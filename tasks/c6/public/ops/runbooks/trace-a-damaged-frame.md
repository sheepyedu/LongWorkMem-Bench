# Trace a damaged frame

An inspection process exits before reading a record.

```sh
python3 services/harbor-store/ops/inspect_frames.py fixtures/cold/cork/wal.v1
```

Record the first invalid offset and the preceding valid LSN. Preserve the original disk and work on a copy.
