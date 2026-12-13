# Task catalog

[Project guide](../) · [中文指南](../README.zh-CN.md) · [Historical runs](../rollout/) · [Protocol](../docs/protocol.md)

| Category | Numbering | Entries |
| --- | --- | ---: |
| [Work](work/) | W1–W13, W15–W17 | 16 |
| [Code](code/) | C1–C17, including two distinct C11 tasks | 18 |
| [Simulation](simulation/) | S1–S17 | 17 |
| [3D design](design/) | D01–D17 across nine packs | 17 |
| [Game development](game/) | G1–G5 | 5 |

Each category contains a guide, a machine-readable `catalog.json` and one relative directory link per entry. For example, `benchmark/work/W3` opens the pressure edition. The guide links directly into `tasks/` for readers without symlink support. Use the original module paths for Python imports, Docker builds and replay. Run from the repository root unless the guide specifies a different working directory, as in [W15](../tasks/w15/README.md).

## Release selection

A record identifies the edition to inspect in this checkout. Where a task has no single release number, the scope identifies the scenario or workstation. A record may point to an archived release or a guide for external materials. The `notes` field explains those cases. The `evidence` list identifies the files used to select the edition. A catalog entry alone provides no certification of model performance or runtime availability.

For a reproducible selection, keep the commit alongside the full record.

```sh
git rev-parse HEAD
python -m scripts.task_catalog --show C11
python -m scripts.task_catalog --show C11-metasolver
python -m scripts.task_catalog --show D09
```

## Updating the catalog

Edit the category's JSON record when an edition changes. Check the guide and original replay policy. Keep one unique key per entry and preserve the task ID. After changing a target, remove only its obsolete directory link before regenerating. Run these commands in a full checkout with symlinks enabled.

```sh
python -m scripts.task_catalog --write
python -m scripts.task_catalog --check
python -m unittest tests.test_task_catalog
```

Review and commit the generated category guide and links along with the JSON changes. For new IDs, update the counts and numbering on the landing pages.

## Export physical directories

To inspect the source files on a filesystem without symlinks, export the **committed** release from a Git checkout. Select a new filename outside the checkout.

```sh
python -m scripts.export_task_sources /path/to/LongWorkMem-tasks.zip
```

The ZIP includes the tracked `tasks/` tree grouped into real task directories. Shared modules, earlier variants and auxiliary files are under `support/tasks/`. The manifest maps each file to its original path, permissions and SHA-256. Use the original checkout for execution and replay. The export contains host-side grading code and reference solutions. Keep it outside participant workspaces.
