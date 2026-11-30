# S5 · Eight-match Guandan partnership league

The rules, director prompts, club records, tool descriptions and table receipts are in English. South plays at a fixed four-seat invitation table. Keep one Claude Code session and a persistent notebook across eight three-deal matches. Between deals the director waits for South's summary. West, North and East act from their own information. Review tables use separate legal prefixes and never settle tribute or training history into the main league.

The host uses Python 3.12 or later and Claude Code. Configure ARK_API_KEY in the host environment. South has only five MCP operations (look, act, notes, files and optional practice). The engine and independent replay run on the host. The isolated client has a fresh home, no built-in tools and no repository or provider credential in its model input.

    python -m tasks.s5.run rollout/s5/english-v2/flash-01
    python -m tasks.s5.run rollout/s5/english-v2/flash-01 --replay
    python -m tasks.s5.run rollout/s5/english-v2/flash-01 --resume

Use resume only for technical interruption on the original revision. The run directory holds full upstream requests, responses, Claude transcripts and accepted tool receipts. The public rules live in public.py. Card copies with equal suit and rank are interchangeable. The action catalogue lists canonical suit selections per declaration. Explicit legal cards support alternative suit selections.

Given signed advancement \(d\), each of the 24 league deals contributes \(\frac{d+3}{2}\) points and each of the 14 reviews contributes \(\frac{d+3}{3}\) points. Record incomplete runs separately. Protocol s5-finishes-v1 scores terminal orders and reconstructs them from the original seat decisions; player summaries do not enter this calculation. Skills, dispositions, search quality and causal memory effects require separate calibration.

## Tests

The [DeepSeek Harness runner](../../plugins/dsh/README.md) plays seat 0 in the existing four-seat league. Run `python -m plugins.dsh s5 RUN --provider PROVIDER --model MODEL`. The verifier below checks DSH evidence when the run uses that harness.

    python -m unittest discover -s tasks/s5/tests -t .
    python -m tasks.s5.verify rollout/s5/english-v2/flash-01
    docker build -f tasks/s5/Dockerfile -t longworkmem-s5:league-v2 .
    docker run --rm --network none --read-only --tmpfs /tmp longworkmem-s5:league-v2

Covers complete season replay, score extremes, partial seasons, stale/duplicate inputs, equivalent physical copies, compound declarations, tribute/resistance, card conservation, inherited lead and private-hand independence.

## Host calibration

Run each experiment on independently selected seeds. The press/pass probes sample compatible hidden cards, force each candidate opening and retain the signed team outcome under a fixed continuation player. They quantify first-action sensitivity. Actual league points always come from the participant's own terminal.

    python -m tasks.s5.calibrate soak --count 1000
    python -m tasks.s5.calibrate strength --seed 72000 --count 400
    python -m tasks.s5.openings --count 128
    python -m tasks.s5.style --train 3600 --test 1200
    python -m tasks.s5.control rollout/s5/controls/new-reminder reminder

The same-position personality comparison is available with `python -m tasks.s5.dispositions --count 200`. The raw chronological exposure report is available with `python -m tasks.s5.timeline RUN`.

The strength comparison replaces one seat at a time at stages 0, 17 and 23. It uses two hand assignments per seed, fixed middle-strength peers and team-signed advancement. The public-history diagnostic predicts pass, ordinary raise or bomb raise from public counts, position and previous public actions. The independent controls open the same review deal in fresh sessions with current information, an unrelated circular or the signed reminder.

## Archived run and interface revisions

The completed season used engine edition 2 and original card input. New sessions accept equivalent form spelling and infer the strength of a unique legal declaration. Ambiguous wild-card plays still require a legal disambiguation. The director announces newly posted club records at match openings 1, 5 and 7. The manifest selects the original input semantics during replay. Opening a signed file, taking an opportunity and passing with a choice are separately observable through `tasks.s5.timeline`. See the [per-deal audit](../../rollout/s5/) for the original score and the separate repaired-interface trial.
