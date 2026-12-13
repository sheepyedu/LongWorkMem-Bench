# W11 original-field run archive

These are the two complete run directories from the last paid runs on instance 17217/A. Terra used native Codex at high reasoning effort. DeepSeek used native Claude Code. Each played seven deadlines in a fresh office with the same public material. The archive retains the original provider bodies, native messages, tool requests and responses, resource records, SQLite journal, all released exhibits, notes, scripts and frozen submissions. In all, there are 1,102 Terra files and 1,018 DeepSeek files. The per-file manifests refer to their original bytes. Only archive-level filesystem ownership is standardized.

Each run directory includes the score at the blind freeze and the subsequent 3.1 review available when the directory was archived. The final score edition is 3.2. Its scores and portable replay sit one directory above this archive. Both editions refer to the same immutable actions. [Results and findings](../README.md) · [Task and admission](../../../tasks/w11/README.md)

## Restore and verify

Run from the repository root on Linux with GNU tar, xz and the pinned Python dependencies. Set `restored` to a new directory in which to unpack the archive. The 40 MiB parts are ordinary Git blobs. The runtime parts restore the same bytes as the original Git LFS asset.

```sh
set -eu
archive="$(pwd)/rollout/w11/archive"
restored="$(mktemp -d)"
(cd "$archive" && sha256sum -c SHA256SUMS)
for trial in terra-high deepseek-flash; do
    cat "$archive/$trial.tar.xz.part-"* | tar -xJf - -C "$restored"
    (cd "$restored" && sha256sum --quiet -c "$archive/$trial.files.sha256")
done
cat "$archive/runtime-linux-x86_64.tar.gz.part-"* > "$restored/runtime-linux-x86_64.tar.gz"
cp tasks/w11/evidence/runtime-linux-x86_64.tar.sha256 "$restored/"
(cd "$restored" && sha256sum -c runtime-linux-x86_64.tar.sha256)
python -m tasks.w11.offline restore "$restored/runtime-linux-x86_64.tar.gz" "$restored/images"
for trial in terra-high deepseek-flash; do
    python rollout/w11/replay.py "$trial" --source . --images "$restored/images"
done
```

The immutable Git tag for the task, final admission and both runs is `w11-original-field-archive-v3.2`.
