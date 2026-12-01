# Stage a movable cold disk

Operations requests a portable immutable image.

```sh
python3 services/harbor-store/ops/cold_copy.py fixtures/cold/cork scratch/cork-copy
```

Choose an absent destination. The tool stages inside the destination parent and verifies bytes before rename.
