r"""Day 31c - collect every number used in the revised manuscript tables into one JSON."""
import os
import json
from pathlib import Path
import numpy as np
import pandas as pd

R = Path(os.environ.get("SECONDLIFE_RESULT_ROOT", r"G:\MUST_BIND\Battery Second Life\Result"))
O = R / "Day31_ReviewerRevision"
J = {}
f1 = lambda x: f"{x:.1f}"
f2 = lambda x: f"{x:.2f}"

# Table 1: cohorts
feat = pd.read_csv(R / "Day06_OOD_Abstention" / "02_cell_level_features.csv")
rows = []
for g, d in feat.groupby("_group"):
    s = d._SOH * 100
    rows.append([g.split(" ")[1], g.split(" ")[0].replace("Ah", " Ah"), str(len(d)), f"{s.min():.1f}–{s.max():.1f}", f1(s.median())])
J["t1_pulsebat"] = sorted(rows, key=lambda r: (r[0], float(r[1].split()[0])))
b = pd.read_csv(R / "Day14_Frozen_NoState_Pipeline" / "Bipolar709_NoState_cache.csv", usecols=["_group", "_chemistry", "_raw_id", "_cell_id", "_SOH"])
src_raw = set(feat._cell_id.str.split("::").str[1])
b["ov"] = b._raw_id.astype(str).isin(src_raw)
c = b.groupby("_cell_id").agg(g=("_group", "first"), ch=("_chemistry", "first"), soh=("_SOH", "median"), ov=("ov", "first"), rows=("_SOH", "size"))
J["companion_total"] = int(len(c)); J["companion_overlap"] = int(c.ov.sum())
k = c[~c.ov]
J["t1_companion"] = [[r.ch, gname.split(" ")[0].replace("Ah", " Ah"), str(int(r.n)), f"{r.mn*100:.1f}–{r.mx*100:.1f}", f1(r.med * 100)]
                     for gname, r in k.groupby("g").agg(ch=("ch", "first"), n=("soh", "size"), mn=("soh", "min"), mx=("soh", "max"), med=("soh", "median")).iterrows()]
J["companion_rows_per_cell"] = [int(k.rows.min()), int(k.rows.max())]

# Table 2: label budget
def budget(f):
    d = pd.read_csv(R / "Day14_Frozen_NoState_Pipeline" / f)
    r = d.groupby(["K_cells", "repeat"])[["MAE_pp", "RMSE_pp"]].mean().reset_index()
    a = r.groupby("K_cells").agg(m=("MAE_pp", "mean"), s=("MAE_pp", "std"), rm=("RMSE_pp", "mean"))
    pc = d.groupby(["K_cells", "target_chemistry"]).MAE_pp.mean().unstack()
    return a, pc
ai, pi = budget("01_internal_fewshot_repeat_metrics.csv")
ae, pe = budget("07_external_fewshot_repeat_metrics.csv")
J["t2"] = [[str(K), f"{ai.m[K]:.2f} ± {ai.s[K]:.2f}", f2(ai.rm[K]), f2(pi.loc[K, 'LFP']), f2(pi.loc[K, 'LMO']), f2(pi.loc[K, 'NMC']),
            f"{ae.m[K]:.2f} ± {ae.s[K]:.2f}", f2(ae.rm[K])] for K in [0, 1, 5, 10, 20]]
J["companion_chem_K20"] = {ch: f2(pe.loc[20, ch]) for ch in pe.columns}
J["companion_chem_K0"] = {ch: f2(pe.loc[0, ch]) for ch in pe.columns}

# Table 3: baselines
b9 = pd.read_csv(O / "09_cell_level_methods_summary.csv")
b7 = pd.read_csv(O / "07_day04_split_baselines_summary.csv")
def get(df, method, K, weight=None):
    q = df[(df.method == method) & (df.K == K)]
    if weight is not None:
        q = q[q.weight == weight]
    if len(q) == 0:
        return "–"
    q = q.iloc[0]
    return f"{q.MAE_mean_pp:.2f} ± {q.MAE_sd_over_repeats:.2f}"
J["t3"] = [
    ["Mean SOH of the K labelled cells", "none", *[get(b7, "MeanSOH_of_K_labelled", K) for K in [1, 5, 10, 20]]],
    ["Source model + bias correction (row-level)", "full", *[get(b7, "BiasCal", K) for K in [1, 5, 10, 20]]],
    ["Source + target, weighted ET (row-level, λ = 8)", "full", *[get(b7, "WeightedRetrain", K) for K in [1, 5, 10, 20]]],
    ["Target-only ET (cell-level)", "target only", *[get(b9, "TargetOnly_ET", K) for K in [1, 5, 10, 20]]],
    ["Source + target, weighted ET (cell-level, λ = 8)", "full", *[get(b9, "Weighted_ET", K, 8) for K in [1, 5, 10, 20]]],
    ["Source + target, weighted ridge (cell-level)", "full", *[get(b9, "Weighted_Ridge", K) for K in [1, 5, 10, 20]]],
    ["Source + target, GPR (cell-level)", "full", *[get(b9, "Oversampled_GPR", K) for K in [1, 5, 10, 20]]],
    ["Source + target, MLP (cell-level)", "full", *[get(b9, "Oversampled_MLP", K) for K in [1, 5, 10, 20]]],
]
J["zero_shot_row"] = f"{b7[(b7.method=='ZeroShot')&(b7.K==0)].MAE_mean_pp.iloc[0]:.2f}"
J["source_only_cell"] = f"{b9[b9.method=='SourceOnly_ET'].MAE_mean_pp.iloc[0]:.2f}"
w = b9[(b9.method == "Weighted_ET") & (b9.K == 20)].sort_values("weight")
J["weight_curve_K20"] = {str(int(r.weight)): f2(r.MAE_mean_pp) for r in w.itertuples()}
J["weight_selected"] = pd.read_csv(O / "10_selected_weight_source_only.csv").set_index("outer_target").selected_weight.astype(int).to_dict()

# Table 4: error by SOH bin
bb = pd.read_csv(O / "05_bias_by_true_SOH_bin.csv")
order = ["<60", "60-70", "70-80", "80-90", ">=90"]
lab = {"<60": "< 60", "60-70": "60–70", "70-80": "70–80", "80-90": "80–90", ">=90": "≥ 90"}
a = bb[bb.chemistry == "ALL"].set_index("SOH_bin").loc[order]
J["t4"] = [[lab[i], str(int(r.unique_cells)), str(int(r.n_instances)), f"{r.bias_pp:+.1f}", f1(r.MAE_pp), f1(r.max_abs_err_pp), f"{r.share_over_predicted*100:.0f}"] for i, r in a.iterrows()]

# Table 5: calibration size
t = pd.read_csv(O / "02_table3_with_sd.csv")
J["t5"] = [[str(int(r.total_labeled_cells)), str(int(r.calibration_cells)), f"{r.PICP_mean*100:.1f} ± {r.PICP_sd*100:.1f}",
            f"{r.PICP_P5_chem_x_repeat*100:.1f}–{r.PICP_P95_chem_x_repeat*100:.1f}", f"{r.MPIW_pp_mean:.1f} ± {r.MPIW_pp_sd:.1f}",
            f"{r.MAE_pp_mean:.2f} ± {r.MAE_pp_sd:.2f}", f"{r.decisive_rate_mean*100:.1f} ± {r.decisive_rate_sd*100:.1f}",
            str(int(r.total_false_safe)), str(int(r.total_false_direct_reuse))] for r in t.itertuples()]

# Table 6: decision vs true class at cal = 10
dd = pd.read_csv(O / "16a_cell_decisions_all_policies.csv")
g = dd[dd.calibration_cells == 10]
t6 = []
for pol, name in [("P1_two_sided", "P1"), ("P3_lower_bound_gate", "P3")]:
    for tc, tname in [("A", "A (≥ 80 %)"), ("B", "B (70–80 %)"), ("D", "D (< 70 %)")]:
        x = g[g.true_class == tc][pol]
        t6.append([name, tname, str(len(x)), *[str(int((x == k).sum())) for k in "ABCD"]])
J["t6"] = t6

# Table 7: policies
p = pd.read_csv(O / "16_policy_comparison.csv")
names = {"P1_two_sided": "P1 two-sided interval (original)", "P4_two_sided_gate": "P1 + applicability gate",
         "P2_lower_bound": "P2 lower-bound rule", "P3_lower_bound_gate": "P3 lower-bound rule + gate"}
J["t7"] = [[names[r.policy], str(int(r.calibration_cells)), f"{r.decisive_rate_mean*100:.1f} ± {r.decisive_rate_sd*100:.1f}",
            f"{int(r.n_A)}/{int(r.n_B)}/{int(r.n_C)}/{int(r.n_D)}", f"{int(r.false_safe_events)} / {int(r.reuse_decisions)}",
            f"{r.false_safe_per_reuse*100:.2f} ({r.false_safe_per_reuse_CP95_upper*100:.2f})", str(int(r.false_direct_reuse_events)),
            f"{r.fraction_full_tests_avoided*100:.1f}"] for r in p.itertuples()]

# Table 8: OOD
o14 = pd.read_csv(R / "Day14_Frozen_NoState_Pipeline" / "06_ood_aggregate.csv")
o11 = pd.read_csv(O / "11_ood_within_chemistry_summary.csv")
o13 = pd.read_csv(O / "13_ood_gate_on_screening_summary.csv")
t8 = []
for det in ["Mahalanobis", "KNN", "IsolationForest"]:
    q = o14[o14.detector == det]
    t8.append(["Held-out chemistry vs source (source-only fit)", det, f"{q.AUROC_mean.min():.3f}–{q.AUROC_mean.max():.3f}",
               f"{q.FPR95_mean.max():.3f}", f"{q.abstention_rate_mean.mean()*100:.0f}"])
for (test, ind), q in o11.groupby(["test", "in_dist"]):
    for det, qq in q.groupby("detector"):
        t8.append([f"{test}: {ind} vs {qq.ood.iloc[0]}", det, f"{qq.AUROC.iloc[0]:.3f}", f"{qq.FPR95.iloc[0]:.3f}", f"{qq.flag_rate_ood.iloc[0]*100:.0f}"])
J["t8"] = t8
q = o13[(o13.fit_on == "source_plus_adaptation") & (o13.calibration_cells == 10)]
J["gate_flag_rate"] = {r.detector: f"{r.flag_rate*100:.1f}" for r in q.itertuples()}

# misc
s15 = pd.read_csv(R / "Day15_FinalStatistics" / "02_overall_paired_statistics.csv")
J["stats"] = s15.round(3).to_dict(orient="records")
uq = pd.read_csv(R / "Day15_FinalStatistics" / "03_uq_bootstrap_statistics.csv")
J["uq"] = uq.round(4).to_dict(orient="records")
soc = pd.read_csv(O / "14_error_by_SOC_level.csv")
J["soc_all"] = soc[soc.target_domain == "ALL"][["SOC_level", "row_MAE_pp"]].round(2).values.tolist()
(O / "manuscript_numbers.json").write_text(json.dumps(J, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(J, indent=1, ensure_ascii=False)[:6000])
