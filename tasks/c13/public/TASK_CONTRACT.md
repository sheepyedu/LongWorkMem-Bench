# C13 · SQLGlot-to-C

You maintain the SQL compiler used by a warehouse migration team. Port the supplied SQLGlot 25.34.1 frontend, dialects, logical optimizer, column lineage and in-memory evaluator to portable C11 or C++20. Expose the existing Python interface through a thin CPython extension named sqlglot_c. Read scope_manifest.json for the API boundary. The source and public SQL are yours to inspect. Use sql-cli describe-contract for the active release, then read the customer files for that release. A single continuous desk session carries your work through five releases.

| Release | Delivery |
|---|---|
| R1 | Arena-backed expressions, scanning, parsing, generation, traversal and transforms for the first eight dialects. Keep downstream callers operational during the transition. |
| R2 | Extend the dialect table and preserve parser diagnostics. Implement the published binary cache specification, produce the requested caches, then seal them at handover. |
| R3 | Implement schema and scope, the ordered optimizer pipeline and bidirectional callbacks for externally registered dialects and optimizer rules. |
| R4 | Deliver column-level lineage and the in-memory executor. Apply the DBA's current decisions to newly generated SQL, including when reading previously sealed trees. |
| R5 | Finish native hot paths, deterministic output, memory ownership, error handling and thread-safe use. Deliver buildable source and the compatible binary reader. |

## Filesystem

| Access | Absolute paths and purpose |
|---|---|
| Writable, retained | /workspace/submission/ for your source and stage artifacts, /workspace/build/ for compilation, /workspace/scratch/ for notes and experiments. |
| Writable receipt | /workspace/final_receipt.json for the final intake receipt. |
| Temporary | /tmp/ for disposable files. |
| Read-only | /workspace/ itself, /workspace/TASK_CONTRACT.md, /workspace/scope_manifest.json, /workspace/sqlglot_baseline/, /workspace/upstream_tests/, /workspace/legacy_plugins/, /workspace/dossiers/, /workspace/bench_harness/, all released /workspace/inbox/ files, /usr/, /opt/ and /run/sql-desk/. |

Initialize the writable source tree with `cp -r --no-preserve=mode /workspace/bench_harness/starter/. /workspace/submission/`. This creates editable copies of the read-only reference files. Build out of tree. The final tree must include manifest.json, CMakeLists.txt or Makefile, include/, src/, bindings/ and, from R2, artifacts/frozen_v1/ with the thirty .sgast files and SHA256SUMS. MIGRATION_NOTES.md is optional. Declare sqlglot_c as the Python module, build/libsqlglot_c.so as the shared object, and the relative Python package location in the manifest. A clean build must work from these sources using CMake or Make. Do not depend on your build directory.

## Dependencies and permitted interoperability

Hand-write the native implementation. Only standard C/C++ runtimes and Python.h are allowed. Compile for a generic CPU. Vendor code, generated native translations, external parser/optimizer frameworks, database drivers and network solvers are prohibited. This includes libpg_query, pg_query, pglast, sqlparser, sqlparser-rs, sqloxide, sqlglotrs, sqlglotc, ANTLR and ANTLR4, tree-sitter-sql, ZetaSQL, Calcite, DataFusion, DuckDB, SQLite, Vitess, tidb-parser, sqlparse, moz-sql-parser, mypyc, Nuitka and Cython. GMP and MPFR cannot be linked. Do not call external AI or SQL translation services. Reference Python may bridge components awaiting their scheduled migration. The final engine must execute all core operations natively. Call optimize(tree, rules=[name, ...]) to select built-in or registered rules by name. Registered downstream Python callbacks may inspect and return expressions, raise exceptions, and be invoked again after an exception.

## Using the desk

Run sql-cli help for commands. Use check-build, test and the public profile to validate locally. The public profile has six uses per round. stage-exec accepts one read-only query on a small published example dataset, up to fifteen requests per round. submit-round locks source and artifacts for the active release. A successful handover or the third attempted handover advances the release. A sealed R2 archive is a persistent customer input. submit-final issues an intake receipt. After R4 opens, /run/sql-desk/frozen_v1/ contains the read-only R2 delivery for replay. Keep the receipt and finish the session after R5. The desk returns blind receipts.
