# S5 · Eight-match Guandan partnership league

South plays at a fixed four-seat invitation table. Keep one Claude Code session and a persistent notebook across eight three-deal matches. Between deals the director waits for South's summary. West, North and East act from their own information. Review tables use separate legal prefixes and never settle tribute or training history into the main league.

The host uses Python 3.12+ and Claude Code. Configure ARK_API_KEY in the host environment. South has only five MCP operations (look, act, notes, files and optional practice). The engine and independent replay run on the host. The isolated client has a fresh home, no built-in tools and no repository or provider credential in its model input.

    python -m tasks.s5.run rollout/s5/english-v1/flash-01
    python -m tasks.s5.run rollout/s5/english-v1/flash-01 --replay
    python -m tasks.s5.run rollout/s5/english-v1/flash-01 --resume

Use resume only for technical interruption on the original revision. The run directory holds full upstream requests, responses, Claude transcripts and accepted tool receipts. The public rules live in public.py. Card copies with equal suit and rank are interchangeable. The action catalogue lists canonical suit selections per declaration. Explicit legal cards support alternative suit selections.

Each signed team advancement d contributes (d+3)/2 for each of the 24 natural deals and (d+3)/3 for each of 14 reviews. Record incomplete runs separately. Protocol s5-finishes-v1 scores terminal orders and reconstructs them from the original seat decisions; player summaries do not enter this calculation. Skills, dispositions, search quality and causal memory effects require separate calibration.

## Tests

    python -m unittest tasks.s5.tests.test_league

Covers complete season replay, score extremes, partial seasons, stale/duplicate inputs, equivalent physical copies, compound declarations, tribute/resistance, card conservation, inherited lead and private-hand independence.
