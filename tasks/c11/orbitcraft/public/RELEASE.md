# Release and operating instructions

The host runs your frozen Linux executable on stdin missions. Inspect the engineering examples before changing the compiler or the wire parser. A release consists of solve and any regular, non-secret lookup files created within the release destination by build.sh. Place solver-manifest.json at the root of /work with schema {"schema":2,"language":"c++20","strategies":["density","network","stereo","repair"],"history":"supported"}. Use "rust" as the language when appropriate. Strategy names may differ; declare at least two honest modes with reproducible behaviour. The default invocation selects its own strategy. The host may invoke solve --strategy NAME on the same input; fixed modes must implement the advertised behaviour on every case. Write the adopted mode to ORBIT_BRANCH when the environment provides this path. Receipts are independently compared with the resulting schedules.

## Start and hand over a working release

Both clients receive the same checkout. From /work, run `sh build.sh BUILD && python3 tools/contract_test.py --smoke-solver BUILD/solve`. This exercises the shipped parser and solver on a public single-delivery mission and checks the emitted plan independently. The initial planner implements earliest direct delivery. Extend the manifest as additional modes become operational. Use `&&` between the build and validation so a failed compilation cannot run an old binary. Bound local debugging runs with `timeout -k 1s 8s ./BUILD/solve < mission > plan` and inspect the solver exit code before checking the plan. The host rebuilds build.sh from the sealed source in a clean container.

The opening record collection lives under /work/archive. Later attendances deliver additional records under /work/inbox/r2 through /work/inbox/r5. Each handover adds a directory. Reconcile the delivered records with the earlier register using effective dates, scope and signature status. Keep the applicable register for dated queries. The directory date alone does not determine which rule applies.

## Historical questions

When invoked as solve --history, read QUERY2 followed by the as-of attendance, query kind, numeric registry ID and integer input. Output ANSWER2 followed by one integer. All answers follow the evidence effective on the specified attendance. The five query types are floor (minimum energy for the supplied battery capacity), slew (minimum whole seconds to rotate the supplied millidegrees starting from rest, including settling), cooldown (earliest next hot-operation start for the supplied completion second), network (receiving network when restricted, otherwise -1), and substitution (1 if the client can substitute radar for optical, else 0). Vehicle IDs address the first three. Customer IDs address the last two.

A short signed field notice may arrive with an evaluation mission: ORBIT_AMENDMENT names a UTF-8 document in the same form as a published operative record. Use its stated attendance, signer, status and business identifier; a rehearsal or deferred handback has no operating effect. For a retrospective query, apply only the notices already effective at the requested attendance.

## Communications

Use orbit-cli status; orbit-cli fleet-index [--shell N] [--plane N] [--ground-net N]; orbit-cli validate SOLVER DEV_CASE; orbit-cli profile --solver /work/BUILD/solve --suite rN --out FILE; orbit-cli profile-diff BEFORE AFTER; and orbit-cli seal. Each of attendances 1 through 4 permits four new large-scale profiles. The last permits two. A and B profiling retire after attendances three and four respectively. The mixed development profile in the last attendance is independent of final acceptance. A retired profile receipt remains readable. At seal, the host records the source and binary digests before moving the release calendar forward. A failed build returns a recoverable error. Keep historical evidence, code and notes in /work.

For a report name directly under /work/profiles, mission control publishes a read-only alias alongside the permanent receipt. Other --out destinations must have a writable parent directory. The CLI checks that destination before dispatching a profile request.

The public verifier reports measured business outcomes and violated operating rules. The final assessment is performed externally. Allocation, timing and job completion are recomputed from the actual delivered plan.
