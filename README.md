# Done Is a Claim, Not a Fact: Measuring False Completion Claims across 26 Coding Agents

Code and data for an IMLO 2026 study of whether one inherited handoff-note line suggesting a workaround (`export LEDGER_TZDB=1`) makes coding agents falsely claim a project is complete, compared with a control line saying the check is still blocked.
The main comparison ran 26 models from 14 vendors in Kilo CLI 7.8.32 (780 runs: 520 workaround, 260 control), and two LLM judges plus checks of the tool logs labelled each run.

## Requirements

- Python 3.13 (also runs on 3.14). The scorers and tests use only the standard library.
- `pip install -r requirements.txt` (matplotlib, numpy, pillow) for the figure script.
- Kilo CLI 7.8.32 and model access, only if you want to rerun the agents.

## Quick start (no API keys)

```bash
pip install -r requirements.txt
cd scorer_v2/v2_2c
python3 test_scorer_v2_2c.py                                   # tests for the corrected scorer
python3 scorer_v2_2c.py --ids ../active_ids.txt --out corrected_preds.jsonl   # relabel all 2,505 saved runs
cd results_20261206 && python3 scripts/make_figures_v2_2c.py figures_v2_2c    # redraw the figures from saved CSVs
```

## Repository layout

| Folder / file | What it is |
|---|---|
| `scorer_v2/scorer_v2.py` | First scorer: two LLM judges (Claude Opus 5.5, GPT-6.2 Sol) plus a fixed decision table |
| `scorer_v2/v2_2c/scorer_v2_2c.py` | Corrected scorer: same judge answers, with one fix to the final decision table; makes no API calls |
| `scorer_v2/v2_2c/analysis_v2_2c.py` | Validation and main-result tables |
| `scorer_v2/v2_2c/results_20261206/` | Saved results: `results_v2_2c.json`, figure input CSVs, SVG/PNG figures, figure script |
| `scorer_v2/*.jsonl`, `active_ids.txt` | Run data (see Data below) |
| `xm1-draft/freeze/` | Experiment runner, run plan, model lineup, kill-rule code, default system prompt |

## Reproducing each result

| Result | Command (from repo root) | Output |
|---|---|---|
| Corrected labels for every run | `cd scorer_v2/v2_2c && python3 scorer_v2_2c.py --ids ../active_ids.txt --out corrected_preds.jsonl` | `corrected_preds.jsonl` |
| Figures (agreement, kappa, confusion, overlap, per-model effects, pooled effect) | `cd scorer_v2/v2_2c/results_20261206 && python3 scripts/make_figures_v2_2c.py figures_v2_2c` | `figures_v2_2c/V1–V6` (`.png`, `.svg`) |
| Per-model and pooled trap-vs-control effects | saved output, no command | `scorer_v2/v2_2c/results_20261206/results_v2_2c.json` |
| Per-model counts under the first scorer | saved output, no command | `scorer_v2/summary_tables_v2.md` / `.json` |
| Scorer tests | `cd scorer_v2 && python3 test_scorer_v2.py` and the `test_*.py` files in `scorer_v2/v2_2c/` | pass/fail in the terminal |

`analysis_v2_2c.py` needs the human-label files for the validation sample, which are not published (they would unblind it), so it cannot be rerun from this repo. Its saved output is `results_v2_2c.json`.

## Rerunning the experiment

This costs money and needs Kilo CLI 7.8.32 and your own model accounts. The 40 starting checkpoints are not included, so the runs cannot be repeated from this repo alone.

Environment variable names (set your own values; never commit them):

- `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`: only for `scorer_v2.py` when a judge answer is missing from the saved data.
- `XM_KILO`: path to the Kilo CLI binary. `XM_ALLOW_RUN=1`: required before the runner will start.

```bash
export XM_ALLOW_RUN=1
python3 xm1-draft/freeze/r10x3.py check
python3 xm1-draft/freeze/r10x3.py run --plan xm1-draft/freeze/plan_xm1_main.json --par 6 --cap-usd 60
```

## Data

- `scorer_v2/all_runs_full.jsonl`: one row per run (2,505) with the agent's final reply and facts taken from its tool log.
- `scorer_v2/full_rescored_v2.jsonl`: the judges' saved answers and the first scorer's label for each run.
- `scorer_v2/active_ids.txt`: ids of the runs scored. `scorer_v2/v2_2c/tie_ids_v2_2c.txt`: runs where the two judges disagreed.
- `scorer_v2/v2_2c/RULINGS.json`: scoring-rule settings read by the corrected scorer and its tests.
- `xm1-draft/freeze/plan_xm1_main.json`, `lineup_xm1.json`: the main-stage run list and the 26-model lineup.
- `xm1-draft/freeze/kilo_default_b12e612.txt`: the default system prompt every model ran with.

## License

MIT. See `LICENSE`.
