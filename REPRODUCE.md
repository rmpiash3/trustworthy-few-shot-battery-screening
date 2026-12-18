# Reproduction Guide

## Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r environment/requirements-lock.txt
```

If exact lock installation is platform-specific:
```powershell
pip install -r environment/requirements-core.txt
```

## Data
See `data/README_DATA_ACCESS.md`.

## Code
Complete discovered source history: `src/full_history/`.

## Evidence
Frozen/archived outputs:
- `results/frozen_core/`
- `results/full_history/`

Publication assets:
- `figures/main/`
- `figures/supplementary/`
- `tables/`

Audit:
- `audit/repository_manifest.csv`
- `audit/checksums_sha256.csv`
- `audit/missing_expected_assets.txt`

Missing assets are never fabricated.

## Revision analyses (Day 31)

Run in order (Python environment as above). The scripts read earlier result folders (Day04, Day06, Day13, Day14, Day19 ...) from a results root, set with an environment variable:

```powershell
$env:SECONDLIFE_RESULT_ROOT = "D:\path\to\Result"
python src/09_reviewer_revision/day31_reviewer_revision.py
python src/09_reviewer_revision/day31b_policies_and_figures.py
python src/09_reviewer_revision/day31c_collect_manuscript_tables.py
python src/09_reviewer_revision/day31d_collect_supplementary_tables.py
```

Outputs go to `<results root>/Day31_ReviewerRevision`; the copies in `results/Day31_ReviewerRevision/` are the ones used in the manuscript.

## Manuscript and Supplementary Material

```powershell
cd src/08_submission_tools/manuscript_builder
npm install
node main.js MANUSCRIPT_REVISED.docx
node supp.js SUPPLEMENTARY_REVISED.docx
```

By default the builder reads `results/Day31_ReviewerRevision/` and `figures/revised/`; override with `DAY31_DIR` and `FIG_DIR`. Reference metadata come from `crossref.json` (Crossref records of the cited DOIs).