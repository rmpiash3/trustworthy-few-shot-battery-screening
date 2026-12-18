r"""
Day 31b - Screening-policy comparison (with/without a re-fitted OOD gate) and
regenerated Figures 1-3 for the revised manuscript.

Inputs: Day19 cell predictions, Day06 cell-level features, Day14 aggregates,
Day31 baseline outputs. Output folder: Result/Day31_ReviewerRevision.
"""
import os
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from scipy.stats import beta
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors

ROOT = Path(os.environ.get("SECONDLIFE_RESULT_ROOT", r"G:\MUST_BIND\Battery Second Life\Result"))
OUT = ROOT / "Day31_ReviewerRevision"
SEED, REPEATS, ADAPT, SRC_CAL = 42, 10, 10, 0.20
DIRECT, RECYCLE = 0.80, 0.70
CHEMS = ["LFP", "LMO", "NMC"]
COL = {"LFP": "#1f77b4", "LMO": "#d62728", "NMC": "#2ca02c"}
plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})

d19 = pd.read_csv(ROOT / "Day19_CorrectedCalibrationSensitivity" / "01_cell_corrected_calibration_predictions.csv")
feat = pd.read_csv(ROOT / "Day06_OOD_Abstention" / "02_cell_level_features.csv").set_index("_cell_id")
chem = feat["_chemistry"]
ood_cols = [c for c in feat.columns if c.startswith("RAW_") or c.startswith("REL_")]


def tc(s):
    s = np.asarray(s)
    return np.where(s >= DIRECT, "A", np.where(s >= RECYCLE, "B", "D"))


def two_sided(lo, up):
    d = np.full(len(lo), "C", dtype=object)
    d[lo >= DIRECT] = "A"; d[(lo >= RECYCLE) & (up < DIRECT)] = "B"; d[up < RECYCLE] = "D"
    return d


def lower_bound(lo, up):
    d = np.full(len(lo), "C", dtype=object)
    d[(lo >= RECYCLE) & (lo < DIRECT)] = "B"; d[lo >= DIRECT] = "A"; d[up < RECYCLE] = "D"
    return d


def knn_gate(fit_ids, thr_ids, test_ids):
    imp = SimpleImputer(strategy="median").fit(feat.loc[fit_ids, ood_cols])
    sc = StandardScaler().fit(imp.transform(feat.loc[fit_ids, ood_cols]))
    Z = lambda ids: sc.transform(imp.transform(feat.loc[ids, ood_cols]))
    nn = NearestNeighbors(n_neighbors=5).fit(Z(fit_ids))
    s = lambda ids: nn.kneighbors(Z(ids))[0].mean(axis=1)
    return s(test_ids) > np.quantile(s(thr_ids), 0.95)


# --- per-cell gate flags on the exact Day19 splits
flags = []
for c in CHEMS:
    src = np.array(sorted(chem[chem != c].index)); tgt = np.array(sorted(chem[chem == c].index))
    for rep in range(REPEATS):
        rng = np.random.default_rng(SEED + rep)
        s = src.copy(); rng.shuffle(s); t = tgt.copy(); rng.shuffle(t)
        ncal = max(10, int(round(len(s) * SRC_CAL)))
        g = d19[(d19.target_chemistry == c) & (d19.repeat == rep)]
        ids = g._cell_id.unique()
        f = knn_gate(list(s[ncal:]) + list(t[:ADAPT]), list(s[:ncal]), list(ids))
        flags.append(pd.DataFrame({"target_chemistry": c, "repeat": rep, "_cell_id": ids, "gate_flag": f}))
flags = pd.concat(flags)
d = d19.merge(flags, on=["target_chemistry", "repeat", "_cell_id"], how="left")
d["true_class"] = tc(d.true_SOH)
d["P1_two_sided"] = two_sided(d.lower.values, d.upper.values)
d["P2_lower_bound"] = lower_bound(d.lower.values, d.upper.values)
d["P3_lower_bound_gate"] = np.where(d.gate_flag, "C", d.P2_lower_bound)
d["P4_two_sided_gate"] = np.where(d.gate_flag, "C", d.P1_two_sided)
d.to_csv(OUT / "16a_cell_decisions_all_policies.csv", index=False)

cells_per_chem = pd.Series({c: int((chem == c).sum()) for c in CHEMS})
rows = []
for pol in ["P1_two_sided", "P4_two_sided_gate", "P2_lower_bound", "P3_lower_bound_gate"]:
    for cal, g in d.groupby("calibration_cells"):
        dec = g[pol].values
        fs = (g.true_class.values == "D") & np.isin(dec, ["A", "B"])
        fd = (g.true_class.values != "A") & (dec == "A")
        g = g.assign(dec=dec, fs=fs, fd=fd)
        per = g.groupby(["repeat", "target_chemistry"]).agg(
            decisive=("dec", lambda x: (x != "C").mean()), fs=("fs", "mean")).reset_index()
        per_rep = per.groupby("repeat").mean(numeric_only=True)
        reuse = int(np.isin(dec, ["A", "B"]).sum())
        # testing cost: fraction of all cells in the batch that avoid a full capacity test
        chem_dec = per.groupby("target_chemistry").decisive.mean()
        avoided = sum(chem_dec[c] * (cells_per_chem[c] - cal - ADAPT) for c in CHEMS) / cells_per_chem.sum()
        rows.append({
            "policy": pol, "calibration_cells": cal,
            **{f"n_{k}": int((dec == k).sum()) for k in "ABCD"},
            "decisive_rate_mean": per_rep.decisive.mean(), "decisive_rate_sd": per_rep.decisive.std(ddof=1),
            "false_safe_events": int(fs.sum()), "false_direct_reuse_events": int(fd.sum()),
            "reuse_decisions": reuse, "false_safe_per_reuse": fs.sum() / reuse if reuse else np.nan,
            "false_safe_per_reuse_CP95_upper": (1.0 if reuse == 0 else float(beta.ppf(0.95, fs.sum() + 1, reuse - fs.sum()))),
            "n_instances": len(g), "fraction_full_tests_avoided": avoided,
        })
pol = pd.DataFrame(rows)
pol.to_csv(OUT / "16_policy_comparison.csv", index=False)
print(pol.round(4).to_string())

# =====================================================================
# Figure 1 - framework (no embedded title, no code names)
# =====================================================================
fig, ax = plt.subplots(figsize=(12, 3.7)); ax.set_xlim(0, 12); ax.set_ylim(0.45, 4.15); ax.axis("off")


def box(x, y, w, h, text, fc="#f2f2f2", ec="#333333", bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12", fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=9.2, weight="bold" if bold else "normal", wrap=True)


def arrow(x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=1.2, color="#333333"))


top = 2.9; h = 1.15; w = 1.75
xs = [0.1, 2.05, 4.0, 5.95, 7.9, 9.85]
labels = ["Retired cells\nof a new domain\n(pulse test only)",
          "Turning-point\nvoltages U1–U21\n(5 s pulses, 10 SOC levels)",
          "State-free relative\nrepresentation\n$r_i=(U_i-U_1)/|U_1|$",
          "Extra-Trees SOH model\nsource cells + $K_{ad}$\ntarget cells (weight $\\lambda$)",
          "Split-conformal\ninterval from $n_{cal}$\ndisjoint target cells",
          "Screening rule\nA / B / C / D\n(C = abstain → full test)"]
for i, (x, t) in enumerate(zip(xs, labels)):
    box(x, top, w, h, t, fc="#e8f0fa" if i in (3, 4) else "#f2f2f2")
    if i:
        arrow(xs[i - 1] + w, top + h / 2, x, top + h / 2)
box(4.0, 0.55, 3.7, 1.15, "$K_{ad}+n_{cal}$ labelled target cells\n(full capacity test; adaptation and\ncalibration sets are disjoint)", fc="#fff4e0")
arrow(5.2, 1.7, 6.6, top); arrow(6.9, 1.7, 8.6, top)
box(8.35, 0.55, 3.45, 1.15, "Optional applicability-domain gate\n(KNN distance, re-fitted on source +\nadaptation cells) → flagged cells to C", fc="#f7e8f3")
arrow(10.1, 1.7, 10.7, top)
ax.text(0.1, 0.95, "Domain-level check:\nsource-only detector flags\nthe new domain → collect\ntarget labels first", fontsize=8.6, va="center", style="italic")
fig.tight_layout()
for e in ("png", "pdf"):
    fig.savefig(OUT / f"Fig1_revised_framework.{e}", dpi=300)
plt.close(fig)

# =====================================================================
# Figure 2 - raw vs relative pulse features per group (cell-level means)
# =====================================================================
groups = ["2.1Ah NMC", "21Ah NMC", "10Ah LMO", "35Ah LFP"]
gcol = {"2.1Ah NMC": "#2ca02c", "21Ah NMC": "#98df8a", "10Ah LMO": "#d62728", "35Ah LFP": "#1f77b4"}
raw = [f"RAW_MEAN_U{i}" for i in range(1, 22)]
rel = [f"REL_MEAN_RATIO_U{i}" for i in range(2, 22)]
fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.2))
for gname in groups:
    gg = feat[feat._group == gname]
    for a, cols, x in [(ax[0], raw, np.arange(1, 22)), (ax[1], rel, np.arange(2, 22))]:
        q = gg[cols].quantile([.1, .5, .9]).to_numpy()
        a.plot(x, q[1], marker="o", ms=3, color=gcol[gname], label=f"{gname} (n={len(gg)})")
        a.fill_between(x, q[0], q[2], color=gcol[gname], alpha=.18, lw=0)
ax[0].set(xlabel="Turning-point index i", ylabel="Cell-mean voltage $U_i$ (V)", xticks=range(1, 22, 2))
ax[1].set(xlabel="Turning-point index i", ylabel="Relative ratio $r_i=(U_i-U_1)/|U_1|$", xticks=range(2, 22, 2))
fig.legend(*ax[0].get_legend_handles_labels(), loc="lower center", ncol=4, frameon=False, fontsize=9)
for a, l in zip(ax, "ab"):
    a.text(-0.13, 1.02, f"({l})", transform=a.transAxes, weight="bold")
fig.tight_layout(rect=(0, 0.07, 1, 1))
for e in ("png", "pdf"):
    fig.savefig(OUT / f"Fig2_revised_raw_vs_relative.{e}", dpi=300)
plt.close(fig)

# =====================================================================
# Figure 3 - label budget (Day14, SD bars) and baselines (cell-level replication)
# =====================================================================
fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.4))
for name, f, mk in [("Internal leave-one-chemistry-out", "01_internal_fewshot_repeat_metrics.csv", "o-"),
                    ("Overlap-excluded companion cohort", "07_external_fewshot_repeat_metrics.csv", "s--")]:
    r = pd.read_csv(ROOT / "Day14_Frozen_NoState_Pipeline" / f).groupby(["K_cells", "repeat"]).MAE_pp.mean().reset_index()
    a = r.groupby("K_cells").MAE_pp.agg(["mean", "std"])
    ax[0].errorbar(a.index, a["mean"], yerr=a["std"], fmt=mk, capsize=3, label=name)
ax[0].set(xlabel="Labelled target adaptation cells K", ylabel="SOH MAE (pp)", xticks=[0, 1, 5, 10, 20])
ax[0].legend(frameon=False)
b = pd.read_csv(OUT / "09_cell_level_methods_summary.csv")
m7 = pd.read_csv(OUT / "07_day04_split_baselines_summary.csv")
series = [("Source + target, weighted ET (λ=8)", b[(b.method == "Weighted_ET") & (b.weight == 8)], "o-"),
          ("Target-only ET", b[b.method == "TargetOnly_ET"], "s-"),
          ("Source + target, weighted ridge", b[b.method == "Weighted_Ridge"], "^-"),
          ("Mean SOH of the K labelled cells", m7[m7.method == "MeanSOH_of_K_labelled"], "d--")]
for lab, s, mk in series:
    s = s.sort_values("K")
    ax[1].errorbar(s.K, s.MAE_mean_pp, yerr=s.MAE_sd_over_repeats, fmt=mk, capsize=3, label=lab)
so = b[b.method == "SourceOnly_ET"].MAE_mean_pp.iloc[0]
ax[1].axhline(so, color="grey", ls=":", lw=1.2, label="Source-only ET (K = 0)")
ax[1].set(xlabel="Labelled target cells K", ylabel="SOH MAE (pp), cell-level features", xticks=[1, 5, 10, 20])
ax[1].set_ylim(1.5, 15.5); ax[1].set_yticks(range(2, 13, 2))
ax[1].legend(frameon=False, fontsize=8.3, loc="upper right", ncol=2, borderaxespad=0.3, handlelength=2.2)
for a, l in zip(ax, "ab"):
    a.text(-0.13, 1.02, f"({l})", transform=a.transAxes, weight="bold")
fig.tight_layout()
for e in ("png", "pdf"):
    fig.savefig(OUT / f"Fig3_revised_label_budget_and_baselines.{e}", dpi=300)
plt.close(fig)
print("Day31b complete")
