# W10 public trajectories

Each directory contains one native five-window run. The signed desk journal includes releases, tool calls, validation failures, commits and state advances. The native transcript contains participant-visible messages and tool exchanges. The provider journal records the request sequence, token usage and transport events. The manifest identifies the frozen material and contains the sealed grade digest.

## Verify a published run

Generate the material named in the run's manifest. The verifier uses the signed desk events and the corresponding office to reproduce the receipt chain and the grade. It requires neither a model API credential nor network access.

```bash
mkdir -p runs
python -m tasks.w10.corpus runs/w10-portfolio-final --portfolio
python -m rollout.w10.archive verify runs/w10-portfolio-final rollout/w10/trajectories/portfolio-v22-codex
python -m rollout.w10.archive verify runs/w10-portfolio-final rollout/w10/trajectories/portfolio-v22-claude
```

The earlier [Codex](portfolio-v2-codex/) and [Claude Code](portfolio-v2-claude/) traces use `--material omnitax-en/2` when generating the verification corpus.

[Portfolio task](../../../tasks/w10/PORTFOLIO.md) · [Audit and model comparison](../../../tasks/w10/PORTFOLIO-REVIEW.md)
