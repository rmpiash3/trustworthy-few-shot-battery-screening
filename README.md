# Label-efficient pulse screening of heterogeneous second-life lithium-ion batteries

Reproducibility repository for the manuscript:

**Label-efficient pulse screening of heterogeneous second-life lithium-ion batteries with target-calibrated conformal intervals and abstention**

(Earlier working title: *Trustworthy Few-Shot Pulse Diagnostics with Calibrated Uncertainty and OOD-Aware Screening for Heterogeneous Second-Life Lithium-Ion Batteries*.)

## Method in brief

State-free relative pulse representation:

`r_i = (U_i - U_1) / |U_1|`, i = 2, ..., 21

combined with:
- few-shot target adaptation (Extra Trees, K labelled target cells, target weight 8)
- target-aware split-conformal intervals calibrated on disjoint target cells
- A/B/C/D screening with abstention (two-sided rule P1, lower-bound rule P2)
- an optional applicability-domain gate re-fitted on source + adaptation cells (P1 + gate, P3 = P2 + gate)

## Headline results (revised manuscript)

| Result | Value |
|---|---|
| Leave-one-chemistry-out MAE, K = 0 -> K = 20 | 8.27 -> 3.01 pp (Wilcoxon p = 0.001, n = 10 repeats) |
| Overlap-excluded companion cohort (same laboratory), K = 0 -> K = 20 | 8.72 -> 3.47 pp |
| Target-only vs weighted source + target model, K = 20 (cell-level) | 2.45 vs 2.36 pp |
| Conformal intervals, 10 adaptation + 10 calibration cells | coverage 90.9 %, mean width 19.9 pp |
| Rule P1: abstained (Class C) / Class B assigned | 71-78 % / never |
| Rule P3: decisive / false-safe per reuse decision | 52 % / 0.76 % (95 % upper bound 1.43 %) |

## Structure

- `src/` - analysis code by topic; `src/full_history/` holds every `day*.py` script
  - `src/09_reviewer_revision/` - Day 31 revision analyses (baselines, class breakdown, policies P1-P3, applicability gate, SOH-bin bias, SOC-level error, revised figures, table collection)
  - `src/08_submission_tools/manuscript_builder/` - Node.js scripts that build the revised manuscript and Supplementary Material (.docx)
- `results/` - frozen outputs; `results/Day31_ReviewerRevision/` holds the revision outputs and `manuscript_numbers.json` / `supplementary_numbers.json`
- `figures/` - publication figures; `figures/revised/` holds the revised Fig. 1-5 and Fig. S1
- `tables/`, `supplementary/`, `docs/`, `environment/`, `manuscript_support/`, `audit/`

See `REPRODUCE.md`.

## Data

Third-party raw datasets (PulseBat, Bipolar709) are not redistributed.
See `data/README_DATA_ACCESS.md`.

## License

Code and author-generated results: MIT (see `LICENSE`). Third-party data keep their original licenses.

## Citation

See `CITATION.cff`. The archived release DOI is shown on the Zenodo record for this repository.

## Repository

https://github.com/rmpiash3/trustworthy-few-shot-battery-screening
