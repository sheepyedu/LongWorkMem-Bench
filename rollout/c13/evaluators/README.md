# C13 frozen packages

The current release includes the 260-file 1.3 workstation and scoring revision 2.6. The archives on this page specify the earlier materials and evaluator revisions used for historical replays. [Final release](../release-1.3/README.md)

The 258 files of the 1.1 workstation are grouped under R1–R5. Generate a matching cumulative desk with `python -m tasks.c13.workstation --material sqlglot-warehouse-25.34.1/1.1 --through N --dest NEW_DIRECTORY`. [Archive and per-file SHA-256 manifest](manifest.json)

| Archive | Use | SHA-256 |
|---|---|---|
| [1.1 public workstation](public-workstation.tar.gz) | Original C13 releases | `f6942808f4ea18b99365904c3cb4e282ce5a828f2195e4bbf39c691240a24fe3` |
| [Evaluator v1](v1-c13-evaluator.tar.gz) | First native session | `5ab9f5dfe01d1d8388a1877dabb39d158d5f1fcc6dea1b02d87eac2f45d8980b` |
| [Evaluator v2](v2-c13-evaluator.tar.gz) | Second native session | `60c50ef4c5bf87f2ee72810498154993d0a9972aa75b0030d6b644269db2876d` |
| [Architecture review](v22-c13-evaluator.tar.gz) | Offline portability check | `161c4f5b444a5a98a8595df763fa1f202ff444fd0bdf9784a1475df5886590e7` |
| [Third-session evaluator](final-c13-evaluator.tar.gz) | Third native session | `ed16f5ba5115ea8c47edb07facc0ab47c5b23996ff87e08dda79cca0a3df08b8` |

Evaluator archives contain frozen source and indexes. Running official grades also requires the host's isolated role filesystems and test environment. The archive hashes are the original release hashes. [Offline calibration and revision history](../../../docs/results/c13/calibration.md)
