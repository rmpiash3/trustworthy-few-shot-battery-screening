r"""Day 31d - collect the Supplementary Material tables into one JSON."""
import os
import json
from pathlib import Path
import numpy as np
import pandas as pd

R = Path(os.environ.get("SECONDLIFE_RESULT_ROOT", r"G:\MUST_BIND\Battery Second Life\Result"))
O = R / "Day31_ReviewerRevision"
S = {}

# S1 per-chemistry screening for P1 and P3
d = pd.read_csv(O / "16a_cell_decisions_all_policies.csv")
feat = pd.read_csv(R / "Day06_OOD_Abstention" / "02_cell_level_features.csv")
ncell = feat.groupby("_chemistry").size()
rows = []
for (cal, ch), g in d.groupby(["calibration_cells", "target_chemistry"]):
    out = [ch, str(cal), f"{g.covered.mean()*100:.1f}", f"{((g.upper-g.lower)*100).mean():.1f}"]
    for pol in ["P1_two_sided", "P3_lower_bound_gate"]:
        dec = g[pol]
        decisive = (dec != "C").groupby(g.repeat).mean().mean()
        fs = int(((g.true_class == "D") & dec.isin(["A", "B"])).sum())
        avoided = decisive * (ncell[ch] - cal - 10) / ncell[ch]
        out += [f"{decisive*100:.1f}", str(fs), f"{avoided*100:.1f}"]
    rows.append(out)
S["s1"] = rows

# S2 representation / state sensitivity (zero-shot)
a = pd.read_csv(R / "Day13_StateSensitivity" / "04_state_sensitivity_aggregate.csv")
name = {"RAW_WITH_STATE": "Raw voltages + state descriptor", "RAW_NO_STATE": "Raw voltages", "REL_RATIO_WITH_STATE": "Relative ratios + state descriptor", "REL_RATIO_NO_STATE": "Relative ratios (used)"}
piv = a.pivot(index="feature_set", columns="experiment", values="mean_MAE_pp")
S["s2"] = [[name[k], f"{piv.loc[k,'LeaveOneChemistryOut']:.2f}", f"{piv.loc[k,'LeaveOneGroupOut']:.2f}"] for k in ["RAW_WITH_STATE", "RAW_NO_STATE", "REL_RATIO_WITH_STATE", "REL_RATIO_NO_STATE"]]

# S3 model benchmark
m = pd.read_csv(R / "Day03_PhysicsNormalizedFeatures" / "02_feature_set_cross_domain_metrics.csv")
x = m[(m.experiment == "LeaveOneChemistryOut") & m.feature_set.isin(["RAW", "REL_RATIO"])]
pv = x.pivot_table(index=["feature_set", "model"], columns="target_domain", values="MAE_pp")
mn = {"ExtraTrees": "Extra Trees", "RandomForest": "Random forest", "HistGradientBoosting": "Hist. gradient boosting"}
S["s3"] = [["Raw voltages" if fs == "RAW" else "Relative ratios", mn[mo], *[f"{pv.loc[(fs, mo), c]:.2f}" for c in ["LFP", "LMO", "NMC"]], f"{pv.loc[(fs, mo)].mean():.2f}"]
           for fs in ["RAW", "REL_RATIO"] for mo in ["ExtraTrees", "RandomForest", "HistGradientBoosting"]]
b1 = pd.read_csv(R / "Day1_PulseBat_Baseline_Results" / "baseline_metrics.csv")
S["s3_random"] = {r.model: f"{r.MAE_pp:.2f}" for r in b1.itertuples()}

# S4 weight sensitivity
b9 = pd.read_csv(O / "09_cell_level_methods_summary.csv")
w = b9[b9.method == "Weighted_ET"].pivot(index="weight", columns="K", values="MAE_mean_pp")
S["s4"] = [[str(int(k)), *[f"{w.loc[k, K]:.2f}" for K in [1, 5, 10, 20]]] for k in w.index]
inner = pd.read_csv(O / "10b_inner_weight_curve.csv").pivot(index="weight", columns="outer_target", values="MAE_pp")
S["s4_inner"] = [[str(int(k)), *[f"{inner.loc[k, c]:.2f}" for c in ["LFP", "LMO", "NMC"]]] for k in inner.index]

# S5 ECM ablation
e = pd.read_csv(R / "Day12_ECM_PhysicsFeatures" / "05_feature_set_aggregate.csv")
en = {"REL_RATIO": "Relative ratios", "REL_PLUS_PHYSICS": "Relative ratios + ECM-inspired features", "PHYSICS": "ECM-inspired features only"}
pe = e.pivot(index="feature_set", columns="experiment", values="mean_MAE_pp")
pb = e.pivot(index="feature_set", columns="experiment", values="mean_abs_bias_pp")
S["s5"] = [[en[k], f"{pe.loc[k,'LeaveOneChemistryOut']:.2f}", f"{pb.loc[k,'LeaveOneChemistryOut']:.2f}", f"{pe.loc[k,'LeaveOneGroupOut']:.2f}", f"{pb.loc[k,'LeaveOneGroupOut']:.2f}"] for k in ["REL_RATIO", "REL_PLUS_PHYSICS", "PHYSICS"]]

# S6 error by SOC level
s = pd.read_csv(O / "14_error_by_SOC_level.csv")
rows = []
for lvl in range(1, 11):
    q = s[s.SOC_level == lvl].set_index("target_domain")
    rows.append([f"{lvl*5}", *[f"{q.loc[c,'row_MAE_pp']:.2f}" for c in ["LFP", "LMO", "NMC", "ALL"]], f"{q.loc['ALL','row_bias_pp']:+.2f}"])
S["s6"] = rows

# S7 false-safe event details
f = pd.read_csv(O / "03b_false_safe_events_detail.csv")
f = f[f.calibration_cells == 10].rename(columns={"_cell_id": "cell_id"})
S["s7"] = [[r.cell_id.replace("::", " / "), str(int(r.repeat)), f"{r.true_SOH*100:.2f}", f"{r.pred_SOH*100:.1f}", f"{r.lower*100:.1f}\u2013{r.upper*100:.1f}", r.decision] for r in f.itertuples()]

# S8 bias by SOH bin per chemistry
bb = pd.read_csv(O / "05_bias_by_true_SOH_bin.csv")
bb = bb[bb.chemistry != "ALL"]
S["s8"] = [[r.chemistry, r.SOH_bin.replace(">=", "\u2265 ").replace("<", "< ").replace("-", "\u2013"), str(int(r.unique_cells)), str(int(r.n_instances)), f"{r.bias_pp:+.1f}", f"{r.MAE_pp:.1f}"] for r in bb.itertuples()]

(O / "supplementary_numbers.json").write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: v[:3] if isinstance(v, list) else v for k, v in S.items()}, indent=1, ensure_ascii=False))

