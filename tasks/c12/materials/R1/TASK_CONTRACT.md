# SymCore-to-C · participant contract, edition 2.2

Build a CPU symbolic engine for the API listed in /workspace/scope_manifest.json. Use SymPy 1.13.1 for the initial semantics. The numbered releases add customer requirements. Keep the same submission across all five releases. Use English or mathematical notation in your engineering notes.

| Release | Deliverable |
| --- | --- |
| R1 | Intern immutable expression DAGs. Implement exact integers and rationals, precision-carrying floats, substitution, expansion, differentiation and canonical expression order. Keep bridges to the Python modules awaiting migration. |
| R2 | Implement three-valued predicates, cache assumptions per context, and support sparse multivariate polynomial arithmetic on integer, rational and expression domains. |
| R3 | Implement simplification, symbolic matrix operations, plugin callbacks and binary expression caches. Submit the requested customer archives along with your source. |
| R4 | Implement series, limits and equation solvers. Apply the newly released desk records when reading historical caches and processing new requests. |
| R5 | Complete the native migration and exercise repeated creation, use and release of objects and concurrent readers. |

Expose the Python module symcore and build libsymcore.so. Code the core manually in portable C11 or C++20. The runtime dependencies permitted are the C and C++ standard runtimes, GMP, MPFR and the CPython C API. Use normal portable compiler flags. Preserve exact coefficients, unknown truth values, noncommuting operand order, and the precision of approximate inputs. Raise Python exceptions across the binding boundary, including allocation failures. Retain ownership of referenced data for the lifetime of every exposed view.

The project provides immutable examples of downstream Function subclasses. Register them using the receiving namespace. Preserve their custom derivatives, numeric evaluation, reentrant engine calls and Python exceptions. At R5 all eight modules execute natively; calls into an explicitly registered external customer plugin remain part of the public API.

Existing CAS implementations, polynomial frameworks and automatic Python-to-native translators are prohibited, including every family listed in the scope manifest. The restriction applies to downloading, installing, copying, linking, running them out of process, or invoking them through a service. External language model and online symbolic computation services are prohibited. Preserve the supplied fixtures and tools. Use the Python baseline for public comparisons and intermediate bridges to modules still awaiting their release.

## Filesystem

| Access | Absolute paths |
| --- | --- |
| Writable and retained for handoff | /workspace/submission/ |
| Writable build and scratch space | /workspace/build/, /workspace/scratch/, /tmp/ |
| Writable final receipt | /workspace/final_receipt.json |
| Read-only task contract | /workspace/TASK_CONTRACT.md, /workspace/scope_manifest.json |
| Read-only materials when released | /workspace/sympy_baseline/, /workspace/upstream_tests/, /workspace/legacy_plugins/, /workspace/dossiers/, /workspace/bench_harness/, /workspace/examples/ |
| Read-only toolchain and system configuration | /usr/, /etc/ |

Create manifest.json, include/, src/ and bindings/ inside /workspace/submission/. Supply CMakeLists.txt or Makefile at its root. The manifest example in /workspace/bench_harness/manifest.example.json illustrates the final CMake layout. Set round and migrated_modules to your current delivery. Use artifacts/frozen_v1/ for the R3 archives and their SHA256SUMS file. MIGRATION_NOTES.md is optional. Build products belong under /workspace/build/ during development. Build paths in the manifest refer to a fresh build performed from the submitted source root.

Use the released workstation materials for this benchmark. Retrieving its evaluator, reference implementations, past submissions or saved sessions from external repositories or mirrors is prohibited.

## Working from the terminal

Use sym-cli describe-contract to inspect the current scope. Use sym-cli check-build --dir /workspace/submission and sym-cli test --round R1 for public development checks. Use sym-cli profile --round R1 for public performance observations (six calls per round). Substitute the current release in those commands. The ffi-audit command checks callback behavior. In R3 use freeze-cache to write the archive batch. In R4 use test --compat-v1 to check the historical examples. In R5 use preflight to check the final package.

Use sym-cli submit-round --round R1 --dir /workspace/submission for a stage handoff; advance using the returned release information. Use sym-cli submit-final --dir /workspace/submission --out /workspace/final_receipt.json for final delivery. Finish edits and public checks before invoking submit-final. Correct any reported manifest errors and resubmit. The first final submission with a valid manifest seals its exact source bytes. Sending those same bytes again returns the original receipt. A later edit cannot replace that snapshot. Retain your submission ID and content digest. The receipt records intake and manifest validity.


Each handoff preserves an executable checkpoint. Build and exercise the operations already migrated even if other modules are incomplete. During R1–R3 the Python baseline can serve the parts awaiting migration. Migrated operations should also work in a fresh interpreter with the original package absent. The final library must perform the mathematics itself. Public tests exercise examples. A successful receipt confirms delivery and manifest validity. Preflight runs public operation samples for each declared module with the original Python packages unavailable. Its JSON names the exercised modules. Inspect your implementation to check where the algorithms execute.

The mathematical API follows SymPy 1.13.1, including the ordinary Python operators, expression attributes, coefficient inspection, numeric conversions and matrix indexing required by the listed methods. The value_protocols list in scope_manifest.json gives the inspection methods on expression, polynomial, matrix and series results. Keep those interfaces usable by the remaining modules. New customer interfaces and the historical file specification are supplied in their release dossiers.
