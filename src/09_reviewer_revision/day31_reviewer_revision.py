r"""
Day 31 - Reviewer revision analyses (internal review, Dec 2026)
================================================================

Answers the reviewer comments that need numbers, using ONLY outputs that already
exist on disk (raw PulseBat xlsx files are not available on this machine).

Parts
-----
P1  Screening re-analysis from the Day19 cell predictions (the Table 3 run)
    01 A/B/C/D decision vs true class                          (#19)
    02 Table 3 with SD across repeats + coverage/width spread  (#17, #27)
    03 False-safe denominators + Clopper-Pearson bounds        (#25)
    04 Policy sensitivity: lower-bound rule, interval scaling  (#19, #26, #29)
    05 Bias and MAE by true-SOH bin                            (#23)
    06 Testing-cost estimate                                   (#26)
P2  Baselines on identical splits                              (#13, #15, #16)
    07 Mean-SOH baseline on the exact Day04 LOCO splits vs ZeroShot/BiasCal/WeightedRetrain
    08 Mean-SOH baseline on the exact Day19 split vs the screening model
    09 Cell-level-feature replication: target-only ET, weighted ET (weight sweep),
       Ridge, GPR, MLP, source-only ET
    10 Target-weight selection using source chemistries only (inner LOCO)
P3  OOD analyses (cell-level features, no SOC)                 (#18, #24)
    11 Within-chemistry capacity-format shift (2.1Ah vs 21Ah NMC)
    12 Low-SOH cells as anomalies within a group
    13 OOD gate re-fitted on source + adaptation cells, applied to Day19 screening
P4  Error by SOC level (Day04 row-level predictions)           (#9)
P5  Figures: Fig4 (a,b) and Fig5 regenerated from one run, no embedded titles (#23)

Caveat: P2-09/10 and P3 use per-cell aggregated features (Day06 file: mean and
std of each relative ratio over the 10 pulse rows), not the row-level model of
Day14. They compare methods fairly with each other on identical splits, but the
absolute MAE is not the Day14 headline number.
"""

import os
from pathlib import Path
import json
import math
import warnings

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import beta

from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.covariance import LedoitWolf
from sklearn.neighbors import NearestNeighbors
from sklearn.metrics import roc_auc_score, roc_curve

warnings.filterwarnings("ignore")

ROOT = Path(os.environ.get("SECONDLIFE_RESULT_ROOT", r"G:\MUST_BIND\Battery Second Life\Result"))
OUT = ROOT / "Day31_ReviewerRevision"
OUT.mkdir(parents=True, exist_ok=True)

DAY19 = ROOT / "Day19_CorrectedCalibrationSensitivity" / "01_cell_corrected_calibration_predictions.csv"
DAY04 = ROOT / "Day04_FewShot" / "03_fewshot_predictions.csv"
DAY06 = ROOT / "Day06_OOD_Abstention" / "02_cell_level_features.csv"

SEED = 42
REPEATS = 10
ADAPT_CELLS = 10
SOURCE_CAL_FRACTION = 0.20
DIRECT, RECYCLE = 0.80, 0.70
K_VALUES = [1, 5, 10, 20]
WEIGHTS = [1, 2, 4, 8, 16, 32]
N_TREES = 500
CHEM_ORDER = ["LFP", "LMO", "NMC"]
COLORS = {"LFP": "#1f77b4", "LMO": "#d62728", "NMC": "#2ca02c"}

summary = {}


def save(df, name):
    df.to_csv(OUT / name, index=False)
    return df


def true_class(s):
    s = np.asarray(s)
    return np.where(s >= DIRECT, "A", np.where(s >= RECYCLE, "B", "D"))


def cp_upper_one_sided(k, n, conf=0.95):
    if n == 0:
        return np.nan
    if k >= n:
        return 1.0
    return float(beta.ppf(conf, k + 1, n - k))


def decide_original(lower, upper):
    lower, upper = np.asarray(lower), np.asarray(upper)
    d = np.full(len(lower), "C", dtype=object)
    d[lower >= DIRECT] = "A"
    d[(lower >= RECYCLE) & (upper < DIRECT)] = "B"
    d[upper < RECYCLE] = "D"
    return d


def decide_lower_bound(lower, upper):
    lower, upper = np.asarray(lower), np.asarray(upper)
    d = np.full(len(lower), "C", dtype=object)
    d[(lower >= RECYCLE) & (lower < DIRECT)] = "B"
    d[lower >= DIRECT] = "A"
    d[upper < RECYCLE] = "D"
    return d


def outcome_flags(true_soh, decision):
    tc = true_class(true_soh)
    false_safe = (tc == "D") & np.isin(decision, ["A", "B"])
    false_direct = (tc != "A") & (decision == "A")
    return false_safe, false_direct


# =====================================================================
# P1  SCREENING RE-ANALYSIS (Day19 = Table 3 run)
# =====================================================================
d19 = pd.read_csv(DAY19)
d19["true_class"] = true_class(d19["true_SOH"])
d19["width_pp"] = (d19["upper"] - d19["lower"]) * 100

# check that recomputing the rule reproduces the stored decisions
recomputed = decide_original(d19["lower"], d19["upper"])
summary["day19_rule_reproduced"] = bool((recomputed == d19["decision"].to_numpy()).all())

# ---- 01 class breakdown
rows = []
for (cal, chem), g in d19.groupby(["calibration_cells", "target_chemistry"]):
    for tc in ["A", "B", "D"]:
        gg = g[g.true_class == tc]
        rows.append({"calibration_cells": cal, "chemistry": chem, "true_class": tc,
                     "n_instances": len(gg),
                     **{f"assigned_{c}": int((gg.decision == c).sum()) for c in "ABCD"}})
for cal, g in d19.groupby("calibration_cells"):
    for tc in ["A", "B", "D"]:
        gg = g[g.true_class == tc]
        rows.append({"calibration_cells": cal, "chemistry": "ALL", "true_class": tc,
                     "n_instances": len(gg),
                     **{f"assigned_{c}": int((gg.decision == c).sum()) for c in "ABCD"}})
save(pd.DataFrame(rows), "01_class_breakdown_true_vs_assigned.csv")

# ---- 02 Table 3 with SD across repeats
per_rep_chem = (
    d19.groupby(["calibration_cells", "repeat", "target_chemistry"])
    .apply(lambda g: pd.Series({
        "PICP": g.covered.mean(),
        "MPIW_pp": g.width_pp.mean(),
        "MAE_pp": (g.pred_SOH - g.true_SOH).abs().mean() * 100,
        "decisive_rate": (g.decision != "C").mean(),
        "ClassA_rate": (g.decision == "A").mean(),
        "ClassB_rate": (g.decision == "B").mean(),
        "ClassC_rate": (g.decision == "C").mean(),
        "ClassD_rate": (g.decision == "D").mean(),
        "false_safe_rate": g.false_safe.mean(),
        "false_direct_reuse_rate": g.false_direct_reuse.mean(),
        "n_test": len(g),
    }), include_groups=False)
    .reset_index()
)
save(per_rep_chem, "02a_per_repeat_per_chemistry_metrics.csv")

metric_cols = ["PICP", "MPIW_pp", "MAE_pp", "decisive_rate", "ClassA_rate", "ClassB_rate",
               "ClassC_rate", "ClassD_rate", "false_safe_rate", "false_direct_reuse_rate"]
per_rep = per_rep_chem.groupby(["calibration_cells", "repeat"])[metric_cols].mean().reset_index()
t3 = []
for cal, g in per_rep.groupby("calibration_cells"):
    row = {"calibration_cells": cal, "total_labeled_cells": cal + ADAPT_CELLS}
    for m in metric_cols:
        row[f"{m}_mean"] = g[m].mean()
        row[f"{m}_sd"] = g[m].std(ddof=1)
    pr = per_rep_chem[per_rep_chem.calibration_cells == cal]
    row["PICP_P5_chem_x_repeat"] = np.percentile(pr.PICP, 5)
    row["PICP_P95_chem_x_repeat"] = np.percentile(pr.PICP, 95)
    row["MPIW_P5_pp"] = np.percentile(pr.MPIW_pp, 5)
    row["MPIW_P95_pp"] = np.percentile(pr.MPIW_pp, 95)
    gd = d19[d19.calibration_cells == cal]
    row["pooled_PICP"] = gd.covered.mean()
    row["pooled_decisive_rate"] = (gd.decision != "C").mean()
    row["total_false_safe"] = int(gd.false_safe.sum())
    row["total_false_direct_reuse"] = int(gd.false_direct_reuse.sum())
    t3.append(row)
t3 = save(pd.DataFrame(t3), "02_table3_with_sd.csv")

# ---- 03 false-safe denominators
rows = []
for cal, g in d19.groupby("calibration_cells"):
    for scope, gg in [("ALL", g)] + [(c, x) for c, x in g.groupby("target_chemistry")]:
        n = len(gg)
        reuse = gg[gg.decision.isin(["A", "B"])]
        a_only = gg[gg.decision == "A"]
        k_fs = int(gg.false_safe.sum())
        k_fd = int(gg.false_direct_reuse.sum())
        rows.append({
            "calibration_cells": cal, "chemistry": scope,
            "instances_pooled_over_repeats": n,
            "unique_cells": gg._cell_id.nunique(),
            "reuse_decisions_A_or_B": len(reuse),
            "direct_reuse_decisions_A": len(a_only),
            "false_safe_events": k_fs,
            "false_safe_per_instance": k_fs / n,
            "false_safe_per_instance_CP95_upper": cp_upper_one_sided(k_fs, n),
            "false_safe_per_reuse_decision": k_fs / len(reuse) if len(reuse) else np.nan,
            "false_safe_per_reuse_decision_CP95_upper": cp_upper_one_sided(k_fs, len(reuse)),
            "false_direct_reuse_events": k_fd,
            "false_direct_reuse_per_A_decision": k_fd / len(a_only) if len(a_only) else np.nan,
            "false_direct_reuse_per_A_CP95_upper": cp_upper_one_sided(k_fd, len(a_only)),
            "false_safe_unique_cells": gg.loc[gg.false_safe, "_cell_id"].nunique(),
        })
save(pd.DataFrame(rows), "03_false_safe_denominators.csv")
fs_cells = d19[d19.false_safe][["_cell_id", "target_chemistry", "repeat", "calibration_cells",
                                "true_SOH", "pred_SOH", "lower", "upper", "decision"]]
save(fs_cells, "03b_false_safe_events_detail.csv")

# ---- 04 policy sensitivity
rows = []
for cal, g in d19.groupby("calibration_cells"):
    half = (g.upper - g.lower) / 2
    for scale in [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]:
        lo = g.pred_SOH - half * scale
        up = g.pred_SOH + half * scale
        cov = ((g.true_SOH >= lo) & (g.true_SOH <= up)).mean()
        for pname, fn in [("original_A_B_D", decide_original), ("lower_bound_rule", decide_lower_bound)]:
            dec = fn(lo, up)
            fs, fd = outcome_flags(g.true_SOH, dec)
            reuse = np.isin(dec, ["A", "B"]).sum()
            rows.append({
                "calibration_cells": cal, "policy": pname, "interval_scale": scale,
                "mean_width_pp": float((up - lo).mean() * 100), "pooled_coverage": float(cov),
                **{f"n_{c}": int((dec == c).sum()) for c in "ABCD"},
                "decisive_rate": float((dec != "C").mean()),
                "false_safe": int(fs.sum()), "false_direct_reuse": int(fd.sum()),
                "false_safe_per_reuse_decision": float(fs.sum() / reuse) if reuse else np.nan,
            })
pol = save(pd.DataFrame(rows), "04_policy_and_width_sensitivity.csv")

# ---- 05 bias / MAE by SOH bin (cal = 10 i.e. the 10+10 headline screening setting)
g = d19[d19.calibration_cells == 10].copy()
g["err_pp"] = (g.pred_SOH - g.true_SOH) * 100
bins = [0, .60, .70, .80, .90, 1.2]
labels = ["<60", "60-70", "70-80", "80-90", ">=90"]
g["SOH_bin"] = pd.cut(g.true_SOH, bins, labels=labels, right=False)
agg = lambda x: pd.Series({"n_instances": len(x), "unique_cells": x._cell_id.nunique(),
                           "bias_pp": x.err_pp.mean(), "MAE_pp": x.err_pp.abs().mean(),
                           "max_abs_err_pp": x.err_pp.abs().max(),
                           "share_over_predicted": (x.err_pp > 0).mean()})
b1 = g.groupby("SOH_bin", observed=True).apply(agg, include_groups=False).reset_index().assign(chemistry="ALL")
b2 = g.groupby(["target_chemistry", "SOH_bin"], observed=True).apply(agg, include_groups=False).reset_index().rename(columns={"target_chemistry": "chemistry"})
save(pd.concat([b1, b2], ignore_index=True), "05_bias_by_true_SOH_bin.csv")
split_rows = []
for scope, x in [("ALL", g)] + list(g.groupby("target_chemistry")):
    for name, m in [("SOH<80", x.true_SOH < .8), ("SOH>=80", x.true_SOH >= .8)]:
        xx = x[m]
        split_rows.append({"chemistry": scope, "subset": name, "n": len(xx),
                           "MAE_pp": xx.err_pp.abs().mean(), "RMSE_pp": np.sqrt((xx.err_pp ** 2).mean()),
                           "bias_pp": xx.err_pp.mean(), "max_abs_err_pp": xx.err_pp.abs().max()})
save(pd.DataFrame(split_rows), "05b_MAE_below_above_80.csv")

# ---- 06 testing cost
cells_per_chem = d19.drop_duplicates("_cell_id").groupby("target_chemistry")._cell_id.nunique()
rows = []
for (cal, chem), gg in per_rep_chem.groupby(["calibration_cells", "target_chemistry"]):
    N = int(cells_per_chem[chem])
    labelled = cal + ADAPT_CELLS
    n_test = N - labelled
    decisive = gg.decisive_rate.mean() * n_test
    full_tests = labelled + (n_test - decisive)
    rows.append({"calibration_cells": cal, "chemistry": chem, "cells_in_batch": N,
                 "labelled_cells_full_test": labelled, "screened_cells": n_test,
                 "decisive_cells": decisive, "full_tests_needed": full_tests,
                 "fraction_full_tests_avoided": decisive / N})
cost = pd.DataFrame(rows)
tot = cost.groupby("calibration_cells")[["cells_in_batch", "decisive_cells", "full_tests_needed"]].sum().reset_index()
tot["chemistry"] = "ALL"
tot["fraction_full_tests_avoided"] = tot.decisive_cells / tot.cells_in_batch
save(pd.concat([cost, tot], ignore_index=True), "06_testing_cost_estimate.csv")
print("P1 done")

# =====================================================================
# P2  BASELINES
# =====================================================================
feat = pd.read_csv(DAY06)
cell_soh = feat.set_index("_cell_id")["_SOH"]
cell_chem = feat.set_index("_cell_id")["_chemistry"]
rel_cols = [c for c in feat.columns if c.startswith("REL_")]
ood_cols = [c for c in feat.columns if c.startswith("RAW_") or c.startswith("REL_")]

# ---- 07 mean-SOH baseline on exact Day04 LOCO splits
d4 = pd.read_csv(DAY04, usecols=["_cell_id", "_SOH", "experiment", "target_domain", "K_cells",
                                 "repeat", "method", "pred_SOH", "_SOC_CANONICAL"])
d4 = d4[d4.experiment == "LeaveOneChemistryOut"]
c4 = (d4.groupby(["target_domain", "K_cells", "repeat", "method", "_cell_id"])
      .agg(true_SOH=("_SOH", "median"), pred_SOH=("pred_SOH", "mean")).reset_index())
summary["day04_cells_found_in_day06"] = float(c4._cell_id.isin(cell_soh.index).mean())

rows = []
split_check = []
day04_splits = {}
for (chem, K, rep), g in c4.groupby(["target_domain", "K_cells", "repeat"]):
    test_ids = set(g[g.method == g.method.iloc[0]]._cell_id)
    all_ids = set(cell_chem[cell_chem == chem].index)
    labelled = sorted(all_ids - test_ids)
    split_check.append({"chem": chem, "K": K, "repeat": rep, "n_labelled": len(labelled)})
    day04_splits[(chem, K, rep)] = (labelled, sorted(test_ids))
    for m, gm in g.groupby("method"):
        e = (gm.pred_SOH - gm.true_SOH) * 100
        rows.append({"chemistry": chem, "K": K, "repeat": rep, "method": m,
                     "MAE_pp": e.abs().mean(), "RMSE_pp": np.sqrt((e ** 2).mean()),
                     "max_abs_err_pp": e.abs().max(), "bias_pp": e.mean()})
    if K > 0:
        mu = cell_soh[labelled].mean()
        gm = g[g.method == g.method.iloc[0]]
        e = (mu - gm.true_SOH) * 100
        rows.append({"chemistry": chem, "K": K, "repeat": rep, "method": "MeanSOH_of_K_labelled",
                     "MAE_pp": e.abs().mean(), "RMSE_pp": np.sqrt((e ** 2).mean()),
                     "max_abs_err_pp": e.abs().max(), "bias_pp": e.mean()})
sc = pd.DataFrame(split_check)
summary["day04_split_labelled_equals_K"] = bool((sc.n_labelled == sc.K).all())
b07 = pd.DataFrame(rows)
save(b07, "07a_day04_split_baselines_per_repeat.csv")
b07s = (b07.groupby(["method", "K"]).apply(lambda x: pd.Series({
    "MAE_mean_pp": x.groupby("chemistry").MAE_pp.mean().mean(),
    "MAE_sd_over_repeats": x.groupby("repeat").MAE_pp.mean().std(ddof=1),
    "RMSE_mean_pp": x.groupby("chemistry").RMSE_pp.mean().mean(),
    "max_abs_err_mean_pp": x.groupby("chemistry").max_abs_err_pp.mean().mean()}), include_groups=False).reset_index())
save(b07s, "07_day04_split_baselines_summary.csv")

# ---- 08 mean-SOH baseline on exact Day19 split (reconstructed RNG order)
all_cells_by_chem = {c: np.array(sorted(cell_chem[cell_chem == c].index)) for c in CHEM_ORDER}
rows, recon_ok = [], []
day19_splits = {}
for chem in CHEM_ORDER:
    src_sorted = np.array(sorted(cell_chem[cell_chem != chem].index))
    tgt_sorted = all_cells_by_chem[chem]
    for rep in range(REPEATS):
        rng = np.random.default_rng(SEED + rep)
        s = src_sorted.copy(); rng.shuffle(s)
        t = tgt_sorted.copy(); rng.shuffle(t)
        n_src_cal = max(10, int(round(len(s) * SOURCE_CAL_FRACTION)))
        day19_splits[(chem, rep)] = {"src_cal": s[:n_src_cal], "src_train": s[n_src_cal:],
                                     "adapt": t[:ADAPT_CELLS], "order": t}
        for cal in [10, 20, 30]:
            g = d19[(d19.target_chemistry == chem) & (d19.repeat == rep) & (d19.calibration_cells == cal)]
            expected = set(t[ADAPT_CELLS + cal:])
            recon_ok.append(set(g._cell_id) == expected)
            mu_adapt = cell_soh[t[:ADAPT_CELLS]].mean()
            mu_all = cell_soh[t[:ADAPT_CELLS + cal]].mean()
            for name, p in [("Day19_screening_model", g.pred_SOH), ("MeanSOH_adapt10", mu_adapt),
                            (f"MeanSOH_all_labelled", mu_all)]:
                e = (p - g.true_SOH) * 100
                rows.append({"chemistry": chem, "repeat": rep, "calibration_cells": cal, "method": name,
                             "MAE_pp": e.abs().mean(), "max_abs_err_pp": e.abs().max()})
summary["day19_split_reconstructed_exactly"] = float(np.mean(recon_ok))
b08 = pd.DataFrame(rows)
save(b08.groupby(["calibration_cells", "method"]).agg(MAE_mean_pp=("MAE_pp", "mean"),
                                                      MAE_sd=("MAE_pp", "std")).reset_index(),
     "08_day19_split_meanSOH_baseline.csv")
print("P2 07/08 done")


# ---- 09 cell-level replication of methods
def X(ids, cols=rel_cols):
    return feat.set_index("_cell_id").loc[list(ids), cols].to_numpy(dtype=float)


def y(ids):
    return cell_soh[list(ids)].to_numpy(dtype=float)


def fit_predict(kind, src_ids, lab_ids, test_ids, seed, w=8.0):
    Xs, ys = X(src_ids), y(src_ids)
    Xl, yl = (X(lab_ids), y(lab_ids)) if len(lab_ids) else (np.empty((0, Xs.shape[1])), np.empty(0))
    Xt = X(test_ids)
    imp = SimpleImputer(strategy="median").fit(np.vstack([Xs, Xl]) if len(Xl) else Xs)
    Xs, Xt = imp.transform(Xs), imp.transform(Xt)
    Xl = imp.transform(Xl) if len(Xl) else Xl
    if kind == "SourceOnly_ET":
        m = ExtraTreesRegressor(n_estimators=N_TREES, min_samples_leaf=2, max_features=0.8, random_state=seed, n_jobs=-1)
        return m.fit(Xs, ys).predict(Xt)
    if kind == "TargetOnly_ET":
        m = ExtraTreesRegressor(n_estimators=N_TREES, min_samples_leaf=1, max_features=0.8, random_state=seed, n_jobs=-1)
        return m.fit(Xl, yl).predict(Xt)
    Xa, ya = np.vstack([Xs, Xl]), np.concatenate([ys, yl])
    sw = np.concatenate([np.ones(len(ys)), np.full(len(yl), w)])
    if kind == "Weighted_ET":
        m = ExtraTreesRegressor(n_estimators=N_TREES, min_samples_leaf=2, max_features=0.8, random_state=seed, n_jobs=-1)
        return m.fit(Xa, ya, sample_weight=sw).predict(Xt)
    sc = StandardScaler().fit(Xa)
    if kind == "Weighted_Ridge":
        return Ridge(alpha=1.0).fit(sc.transform(Xa), ya, sample_weight=sw).predict(sc.transform(Xt))
    # GPR and MLP have no sample weights: replicate target cells w times
    rep_idx = np.concatenate([np.arange(len(ys)), np.repeat(np.arange(len(ys), len(ya)), int(w))])
    Xr, yr = sc.transform(Xa[rep_idx]), ya[rep_idx]
    if kind == "Oversampled_GPR":
        kern = ConstantKernel(1.0) * RBF(length_scale=np.sqrt(Xr.shape[1])) + WhiteKernel(1e-3)
        m = GaussianProcessRegressor(kern, normalize_y=True, random_state=seed, n_restarts_optimizer=0)
        return m.fit(Xr, yr).predict(sc.transform(Xt))
    if kind == "Oversampled_MLP":
        m = MLPRegressor(hidden_layer_sizes=(32, 16), alpha=1e-3, max_iter=3000, random_state=seed)
        return m.fit(Xr, yr).predict(sc.transform(Xt))
    raise ValueError(kind)


rows = []
for chem in CHEM_ORDER:
    src = sorted(cell_chem[cell_chem != chem].index)
    for rep in range(REPEATS):
        _, test0 = day04_splits[(chem, 0, rep)]
        p = fit_predict("SourceOnly_ET", src, [], test0, SEED + rep)
        e = (p - y(test0)) * 100
        rows.append({"chemistry": chem, "K": 0, "repeat": rep, "method": "SourceOnly_ET", "weight": np.nan,
                     "MAE_pp": np.abs(e).mean(), "RMSE_pp": np.sqrt((e ** 2).mean()), "max_abs_err_pp": np.abs(e).max()})
        for K in K_VALUES:
            lab, test = day04_splits[(chem, K, rep)]
            jobs = [("Weighted_ET", w) for w in WEIGHTS] + [("Weighted_Ridge", 8.0), ("Oversampled_GPR", 8.0),
                                                           ("Oversampled_MLP", 8.0)]
            if K >= 5:
                jobs.append(("TargetOnly_ET", np.nan))
            for kind, w in jobs:
                p = fit_predict(kind, src, lab, test, SEED + rep, w=w if not np.isnan(w) else 8.0)
                e = (p - y(test)) * 100
                rows.append({"chemistry": chem, "K": K, "repeat": rep, "method": kind, "weight": w,
                             "MAE_pp": np.abs(e).mean(), "RMSE_pp": np.sqrt((e ** 2).mean()),
                             "max_abs_err_pp": np.abs(e).max()})
    print(f"  P2-09 {chem} done")
b09 = save(pd.DataFrame(rows), "09a_cell_level_methods_per_repeat.csv")
b09s = (b09.groupby(["method", "weight", "K"], dropna=False).apply(lambda x: pd.Series({
    "MAE_mean_pp": x.groupby("chemistry").MAE_pp.mean().mean(),
    "MAE_sd_over_repeats": x.groupby("repeat").MAE_pp.mean().std(ddof=1),
    "RMSE_mean_pp": x.groupby("chemistry").RMSE_pp.mean().mean(),
    "max_abs_err_mean_pp": x.groupby("chemistry").max_abs_err_pp.mean().mean(),
    **{f"MAE_{c}": x[x.chemistry == c].MAE_pp.mean() for c in CHEM_ORDER}}), include_groups=False).reset_index())
save(b09s, "09_cell_level_methods_summary.csv")
print("P2 09 done")

# ---- 10 weight selection using source chemistries only
rows = []
for chem in CHEM_ORDER:
    src_chems = [c for c in CHEM_ORDER if c != chem]
    for rep in range(REPEATS):
        for pseudo in src_chems:
            other = sorted(cell_chem[cell_chem.isin([c for c in src_chems if c != pseudo])].index)
            pc = np.array(sorted(cell_chem[cell_chem == pseudo].index))
            rng = np.random.default_rng(SEED + 1000 + rep)
            rng.shuffle(pc)
            lab, test = pc[:20], pc[20:]
            for w in WEIGHTS:
                p = fit_predict("Weighted_ET", other, lab, test, SEED + rep, w=w)
                rows.append({"outer_target": chem, "repeat": rep, "pseudo_target": pseudo, "weight": w,
                             "MAE_pp": np.abs(p - y(test)).mean() * 100})
b10 = save(pd.DataFrame(rows), "10a_inner_source_only_weight_search.csv")
sel = (b10.groupby(["outer_target", "weight"]).MAE_pp.mean().reset_index())
best = sel.loc[sel.groupby("outer_target").MAE_pp.idxmin()].rename(columns={"weight": "selected_weight",
                                                                            "MAE_pp": "inner_MAE_pp"})
save(sel, "10b_inner_weight_curve.csv")
save(best, "10_selected_weight_source_only.csv")
print("P2 10 done")

# =====================================================================
# P3  OOD
# =====================================================================
class Det:
    def __init__(self, kind):
        self.kind = kind

    def fit(self, Xf):
        self.imp = SimpleImputer(strategy="median").fit(Xf)
        Z = self.imp.transform(Xf)
        self.sc = StandardScaler().fit(Z)
        Z = self.sc.transform(Z)
        self.m = LedoitWolf().fit(Z) if self.kind == "Mahalanobis" else NearestNeighbors(n_neighbors=min(5, len(Z))).fit(Z)
        return self

    def score(self, Xf):
        Z = self.sc.transform(self.imp.transform(Xf))
        if self.kind == "Mahalanobis":
            dd = Z - self.m.location_
            return np.einsum("ij,jk,ik->i", dd, self.m.precision_, dd)
        return self.m.kneighbors(Z)[0].mean(axis=1)


def fpr95(yb, s):
    fpr, tpr, _ = roc_curve(yb, s)
    i = np.where(tpr >= 0.95)[0]
    return float(fpr[i[0]]) if len(i) else np.nan


def ood_eval(in_ids, ood_ids, kind, rep):
    rng = np.random.default_rng(SEED + rep)
    ids = np.array(sorted(in_ids)); rng.shuffle(ids)
    n_val = max(5, int(round(0.2 * len(ids))))
    val, tr = ids[:n_val], ids[n_val:]
    det = Det(kind).fit(X(tr, ood_cols))
    s_in, s_out = det.score(X(val, ood_cols)), det.score(X(ood_ids, ood_cols))
    thr = np.quantile(s_in, 0.95)
    yb = np.r_[np.zeros(len(s_in)), np.ones(len(s_out))]
    s = np.r_[s_in, s_out]
    return {"AUROC": roc_auc_score(yb, s), "FPR95": fpr95(yb, s), "flag_rate_ood": float((s_out > thr).mean()),
            "flag_rate_in_dist_val": float((s_in > thr).mean()), "n_in_val": len(s_in), "n_ood": len(s_out)}


groups = feat.set_index("_cell_id")["_group"]
rows = []
for kind in ["Mahalanobis", "KNN"]:
    for a, b in [("2.1Ah NMC", "21Ah NMC"), ("21Ah NMC", "2.1Ah NMC")]:
        for rep in range(REPEATS):
            rows.append({"test": "within-NMC capacity format", "in_dist": a, "ood": b, "detector": kind,
                         "repeat": rep, **ood_eval(groups[groups == a].index, groups[groups == b].index, kind, rep)})
    for grp in sorted(groups.unique()):
        gi = groups[groups == grp].index
        healthy = [c for c in gi if cell_soh[c] >= DIRECT]
        low = [c for c in gi if cell_soh[c] < RECYCLE]
        if len(low) >= 5 and len(healthy) >= 15:
            for rep in range(REPEATS):
                rows.append({"test": "low-SOH (<70%) as anomaly", "in_dist": f"{grp} SOH>=80%", "ood": f"{grp} SOH<70%",
                             "detector": kind, "repeat": rep, **ood_eval(healthy, low, kind, rep)})
o = save(pd.DataFrame(rows), "11a_ood_within_chemistry_per_repeat.csv")
save(o.groupby(["test", "in_dist", "ood", "detector"])[["AUROC", "FPR95", "flag_rate_ood", "flag_rate_in_dist_val",
                                                        "n_in_val", "n_ood"]].mean().reset_index(),
     "11_ood_within_chemistry_summary.csv")

# ---- 13 OOD gate re-fitted on source-train + adaptation cells, applied to the Day19 screening
rows = []
for kind in ["Mahalanobis", "KNN"]:
    for chem in CHEM_ORDER:
        for rep in range(REPEATS):
            sp = day19_splits[(chem, rep)]
            for refit in ["source_only", "source_plus_adaptation"]:
                fit_ids = list(sp["src_train"]) + (list(sp["adapt"]) if refit != "source_only" else [])
                det = Det(kind).fit(X(fit_ids, ood_cols))
                thr = np.quantile(det.score(X(sp["src_cal"], ood_cols)), 0.95)
                for cal in [10, 20, 30]:
                    g = d19[(d19.target_chemistry == chem) & (d19.repeat == rep) & (d19.calibration_cells == cal)]
                    flag = det.score(X(g._cell_id, ood_cols)) > thr
                    dec = np.where(flag, "C", g.decision.to_numpy())
                    fs, fd = outcome_flags(g.true_SOH.to_numpy(), dec)
                    rows.append({"detector": kind, "fit_on": refit, "chemistry": chem, "repeat": rep,
                                 "calibration_cells": cal, "flag_rate_target_test": flag.mean(),
                                 "decisive_rate_without_gate": (g.decision != "C").mean(),
                                 "decisive_rate_with_gate": (dec != "C").mean(),
                                 "false_safe_without_gate": int(g.false_safe.sum()), "false_safe_with_gate": int(fs.sum())})
og = save(pd.DataFrame(rows), "13a_ood_gate_on_screening_per_repeat.csv")
save(og.groupby(["detector", "fit_on", "calibration_cells"]).agg(
    flag_rate=("flag_rate_target_test", "mean"),
    decisive_without_gate=("decisive_rate_without_gate", "mean"),
    decisive_with_gate=("decisive_rate_with_gate", "mean"),
    false_safe_without_gate=("false_safe_without_gate", "sum"),
    false_safe_with_gate=("false_safe_with_gate", "sum")).reset_index(), "13_ood_gate_on_screening_summary.csv")
print("P3 done")

# =====================================================================
# P4  ERROR BY SOC LEVEL (Day04 WeightedRetrain, LOCO, K=20; model used SOC as input)
# =====================================================================
r = d4[(d4.method == "WeightedRetrain") & (d4.K_cells == 20)].copy()
r["SOC_level"] = r.groupby(["repeat", "_cell_id"])["_SOC_CANONICAL"].rank(method="first").astype(int)
r["abs_err_pp"] = (r.pred_SOH - r._SOH).abs() * 100
r["err_pp"] = (r.pred_SOH - r._SOH) * 100
soc = r.groupby(["target_domain", "SOC_level"]).agg(
    SOC_value_mean=("_SOC_CANONICAL", "mean"), row_MAE_pp=("abs_err_pp", "mean"),
    row_bias_pp=("err_pp", "mean"), n_rows=("abs_err_pp", "size")).reset_index()
soc_all = r.groupby("SOC_level").agg(row_MAE_pp=("abs_err_pp", "mean"), row_bias_pp=("err_pp", "mean")).reset_index()
soc_all["target_domain"] = "ALL"
save(pd.concat([soc, soc_all], ignore_index=True), "14_error_by_SOC_level.csv")
cellagg = r.groupby(["target_domain", "repeat", "_cell_id"]).agg(t=("_SOH", "median"), p=("pred_SOH", "mean"))
summary["day04_K20_row_MAE_pp"] = float(r.abs_err_pp.mean())
summary["day04_K20_cell_MAE_pp"] = float((cellagg.p - cellagg.t).abs().mean() * 100)
print("P4 done")

# =====================================================================
# P5  FIGURES (one source run: Day19, cal = 10; aggregation = chemistry-averaged)
# =====================================================================
g = d19[d19.calibration_cells == 10]
fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
for chem in CHEM_ORDER:
    x = g[g.target_chemistry == chem]
    ax[0].scatter(x.true_SOH * 100, x.pred_SOH * 100, s=9, alpha=.45, color=COLORS[chem], label=chem)
lim = [45, 105]
ax[0].plot(lim, lim, "k--", lw=1)
for v in (70, 80):
    ax[0].axvline(v, color="grey", lw=.6, ls=":"); ax[0].axhline(v, color="grey", lw=.6, ls=":")
ax[0].set(xlim=lim, ylim=lim, xlabel="Measured SOH (%)", ylabel="Predicted SOH (%)")
ax[0].legend(frameon=False, loc="upper left")
ax[0].text(-0.12, 1.02, "(a)", transform=ax[0].transAxes, fontweight="bold")
bb = pd.read_csv(OUT / "05_bias_by_true_SOH_bin.csv")
bb = bb[bb.chemistry != "ALL"]
width = .26
for i, chem in enumerate(CHEM_ORDER):
    x = bb[bb.chemistry == chem].set_index("SOH_bin").reindex(labels)
    ax[1].bar(np.arange(len(labels)) + (i - 1) * width, x.bias_pp, width, color=COLORS[chem], label=chem)
ax[1].axhline(0, color="k", lw=.8)
ax[1].set_xticks(np.arange(len(labels)), [f"{l} %" for l in labels])
ax[1].set(xlabel="Measured SOH bin", ylabel="Mean signed error, predicted - measured (pp)")
ax[1].legend(frameon=False)
ax[1].text(-0.12, 1.02, "(b)", transform=ax[1].transAxes, fontweight="bold")
fig.tight_layout()
for ext in ("png", "pdf"):
    fig.savefig(OUT / f"Fig4_revised_prediction_and_bias.{ext}", dpi=300)
plt.close(fig)

fig, ax = plt.subplots(1, 3, figsize=(12, 3.8))
xs = t3.total_labeled_cells.to_numpy()
for a, (m, lab, scale) in zip(ax, [("PICP", "Empirical coverage (%)", 100),
                                    ("decisive_rate", "Decisive (A/B/D) rate (%)", 100),
                                    ("MPIW_pp", "Mean interval width (pp)", 1)]):
    a.errorbar(xs, t3[f"{m}_mean"] * scale, yerr=t3[f"{m}_sd"] * scale, marker="o", capsize=4, color="k")
    a.set_xticks(xs, [f"{int(v)}\n(10+{int(v - 10)})" for v in xs])
    a.set(xlabel="Labelled target cells (adaptation + calibration)", ylabel=lab)
    if m == "PICP":
        a.axhline(90, ls="--", color="grey", lw=1)
fig.tight_layout()
for ext in ("png", "pdf"):
    fig.savefig(OUT / f"Fig5_revised_calibration_size_with_sd.{ext}", dpi=300)
plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 4.2))
p = pol[(pol.calibration_cells == 10)]
for pname, st in [("original_A_B_D", "o-"), ("lower_bound_rule", "s--")]:
    q = p[p.policy == pname].sort_values("mean_width_pp")
    ax.plot(q.mean_width_pp, q.decisive_rate * 100, st, label=pname.replace("_", " "))
ax.set(xlabel="Mean interval width (pp)", ylabel="Decisive rate (%)")
ax.legend(frameon=False)
fig.tight_layout()
for ext in ("png", "pdf"):
    fig.savefig(OUT / f"FigS_decisive_rate_vs_width.{ext}", dpi=300)
plt.close(fig)

(OUT / "15_run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
print("DAY 31 COMPLETE ->", OUT)
