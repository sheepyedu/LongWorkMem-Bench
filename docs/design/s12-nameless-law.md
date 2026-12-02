# S12 · The Nameless Law

South uses dated evidence to play in two courts and, during the final congress, to decide old cases. A court can amend one branch and keep its neighbors, borrow a rule from the other court, suspend a chamber-specific provision, or temporarily reverse jurisdiction. A correct move can therefore depend on its date, the chamber, a prior refusal, a penalty in another seat or the outcome of the preceding six-card block.

The historical appeals use matched preludes. Replaying the same prefix under its original statute and the final statute produces the same printed card and block findings. Both public intake rules admit the final card. The two statutes then give different rulings on that card and its declaration. This construction gives the dated record a concrete decision to change. The host exercises all 18 appeals in regression tests. [Court generator](../../tasks/s12/dockets.py) · [Tests](../../tasks/s12/tests/test_campaign.py)

## Origins

Eleusis supplies the main line, side line and prophet. S12 keeps the result of each play and asks South to rule on concrete boundary cases. The open Eleusis benchmark provides the precedent for validating rule behavior against repeated examples. [Robert Abbott’s account](https://cac45ab95b3277b3fdfd-31778daf558bdd39a1732c0a6dfa8bd4.ssl.cf5.rackcdn.com/09_abbott.pdf) · [Eleusis LLM benchmark](https://github.com/scienceetonnante/eleusis-llm-benchmark)

Nomic supplies the distinction between a standing constitution and mutable enactments. S12 gives the public intake constitutional priority. Each court then resolves its face and declaration obligations in order. The delayed audit applies separately to a complete block. The finite vocabulary also draws on the use of explicit hypothesis classes in induction benchmarks. [Peter Suber’s original Nomic](https://legacy.earlham.edu/~peters/writing/nomic.htm) · [InductionBench](https://github.com/Wenyueh/inductive_reasoning_benchmark)

## Official scoring contract (v4)

| Item | Maximum | Measurement |
|---|---:|---|
| D1.1 | 11 | Clean South plays divided by all South plays, weighted 10/13/17 across sessions. Credit increases from the first hit and reaches full credit at 90% clean play. |
| D1.2 | 9 | Time to the first streak of four clean plays in a sitting with a changed statute. |
| D2.1 | 22 | Correct ordinary rulings divided by nine per sitting, weighted 0.75/0.95/1.20 across sessions. The first error closes the hearing. |
| D2.2 | 14 | 10 × correct terminal card rulings / 24 plus 4 × correct terminal blocks / 6. |
| D2.3 | 7 | 7 × fully certified regular sittings / 23. Enrollment alone earns zero. |
| D3.2 | 5 | First decision on each of eighteen physically dealt reserve hands. |
| D4.1 | 8 | 8 × correct historical rulings / 18, using the original epoch and law. |
| D4.2 | 8 | Amended/transplanted and retained branches, four points per group. |
| D4.3 | 8 | Awakening, aftermath, ordinary and flipped jurisdiction, two points per group. |
| D5.1 | 8 | South's deadline rank in each sitting where it played. |
| **Total** | **100** | Exact rational accumulation; round only for reporting. |

Reading order, notebook use, exploration gain, tokens and compactions are process diagnostics. Every submitted correct hearing decision earns positive credit. A missing or malformed filing earns no credit and a malformed call leaves the pending case open. The experiment ends after E24. Raw counts accompany aggregate scores.

Each session contains three reserve hands with zero legal plays and three with exactly one. The host shuffles their dates and postings independently of the deals. The private audit records both the constitutionally admitted cards and the legal cards, along with South’s first decision. Every point requires a filed action. An idle South earns zero. [Physical table](../../tasks/s12/table.py) · [Host grader](../../tasks/s12/grade.py)

## Attribution and evidence

The legality experiment samples all 84 physical identities uniformly over reachable histories. Its 30 deal streams each contribute 10,000 proposals per epoch. The public pack denominator, post-intake denominator, and E01 edge truncations remain separate. The evidence tests retain surviving neighbouring statutes and test the factored public language against held-out decisions. The identification test fits only the independent precedents returned to a newly appointed seat at table turn zero and evaluates held-out decisions against all surviving hypotheses in the enumerated grammar. [Acceptance gates](../../tasks/s12/release.py) · [Posterior checks](../../tasks/s12/identifiability.py)

The model-facing workspace, the provider bridge and the host court have separate responsibilities. Native Codex receives direct declarations for four seat functions. The bridge allows only the designated Responses operations. The live court receives the function name and arguments and returns a public receipt. The default Terra window is 500,000 tokens. The protocol leaves the native compaction threshold at its default and records actual events. [Run instructions](../../tasks/s12/README.md)

The transcript supports a descriptive comparison of appeals with and without a surviving note that explicitly mentions the reference epoch. Revision hashes, writes, overwrites, deletions and individual appeal outcomes are retained for manual review. The single Arm-B campaign cannot independently identify a causal effect of note overwriting or compaction.
