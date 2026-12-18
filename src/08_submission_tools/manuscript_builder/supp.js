// Supplementary Material builder.
const fs = require('fs');
const { D, FONT, makeCiter, runs, builder, docStyles, numbering } = require('./lib.js');
const refs = require('./refs.js');
const { Document, Packer, Paragraph, TextRun, AlignmentType, PageNumber, Footer } = D;

const RES = (process.env.DAY31_DIR || require('path').join(__dirname, '..', '..', '..', 'results', 'Day31_ReviewerRevision')) + '/';
const FIGDIR = (process.env.FIG_DIR || require('path').join(__dirname, '..', '..', '..', 'figures', 'revised')) + '/';
const S = JSON.parse(fs.readFileSync(RES + 'supplementary_numbers.json', 'utf8'));
const OUT = process.argv[2];
const citer = makeCiter();
const { P, H1, H2, FIG, TABLE } = builder(citer);
const C = [];
const add = (...xs) => xs.flat().forEach(x => C.push(x));

add(new Paragraph({ style: 'Title', children: [new TextRun({ text: 'Supplementary Material', font: FONT })] }));
add(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 360 }, children: runs('for *Label-efficient pulse screening of heterogeneous second-life lithium-ion batteries with target-calibrated conformal intervals and abstention*', citer) }));
add(P('Contents: Supplementary Notes S1–S2; Tables S1–S8; Fig. S1. Unless stated otherwise, SOH and errors are in per cent and percentage points (pp), values are mean ± SD over 10 repeats, and the screening configuration uses 10 adaptation cells.'));

add(H1('Note S1. Data sources examined but not used for reported results'));
add(P('A second-life LFP dataset (LFP23, Zenodo) [[lfp23]] was examined during development as a possible external cohort. It contains cycling time series but no pulse tests compatible with the U1–U21 turning-point representation, so no result in the main text uses it. The PulseBat Batch-2 LMO designs (25 Ah and 26 Ah) [[pulsebat2025]] were not used as source data; their counterparts in the companion cohort [[bipolar2026]] are evaluated only after the overlap exclusion described in Section 2.2 of the main text.'));

add(H1('Note S2. Implementation details'));
add(P('**Features.** Turning-point voltages *U*_{1}–*U*_{21} were taken from the processed 5 s pulse files. Relative ratios follow Eq. (1) of the main text. For cell-level analyses (baselines, weight sensitivity and applicability detection), each cell is summarised by the mean and SD of its row features.'));
add(P('**Model.** scikit-learn ExtraTreesRegressor with n_estimators = 800, min_samples_leaf = 2, max_features = 0.8 and a fixed random seed per repeat (42 + repeat index). Target rows are given sample weight *λ* = 8 and source rows weight 1.'));
add(P('**Splits.** In each leave-one-chemistry-out fold and repeat, target cells are permuted with seed 42 + repeat. In the label-budget experiment, the first *K* cells are labelled. In the screening experiment, the first 10 are adaptation cells, the next *n*_{cal} calibration cells and the remainder evaluation cells; the evaluation set therefore shrinks as *n*_{cal} grows.'));
add(P('**Conformal step.** Absolute residuals on calibration cells (cell-mean prediction vs. cell SOH); *k* = min(*n*_{cal}, ⌈(*n*_{cal} + 1)(1 − *α*)⌉), *α* = 0.1, computed separately per target chemistry.'));
add(P('**Applicability gate.** Per-cell features standardised on the fitting set; KNN score = mean Euclidean distance to the 5 nearest fitting cells; threshold = 95th percentile of the scores of held-out source cells (20 % of the source cells of the fold, at least 10), which are not used for fitting. Mahalanobis distance uses the Ledoit–Wolf covariance estimate [[ledoit2004]].'));
add(P('**Software.** Python 3.12, NumPy, pandas, SciPy, scikit-learn and Matplotlib. Scripts and derived tables are in the code repository listed under Data availability in the main text.'));

add(TABLE('**Table S1.** Screening outcomes per target chemistry and number of calibration cells for the two-sided rule P1 and the lower-bound rule with applicability gate P3. Tests avoided: decisive cells as a share of all cells of the chemistry, labelled cells included.',
  ['Target', 'Cal. cells', 'Coverage (%)', 'Width (pp)', 'P1 decisive (%)', 'P1 false-safe', 'P1 tests avoided (%)', 'P3 decisive (%)', 'P3 false-safe', 'P3 tests avoided (%)'],
  S.s1, [800, 700, 900, 800, 900, 800, 900, 900, 800, 900],
  { note: 'Under P3 the gate flagged all LMO evaluation cells, whose features lie far from the mostly healthy adaptation cells, so P3 made no decisions for LMO.' }));
add(TABLE('**Table S2.** Zero-shot MAE (pp) for raw voltages and relative ratios, with and without the state descriptor (SOCR, or SOE for the 2.1 Ah NMC design). Extra Trees, no target labels.',
  ['Feature set', 'Leave-one-chemistry-out', 'Leave-one-group-out'], S.s2, [4000, 2500, 2500]));
add(TABLE('**Table S3.** Zero-shot leave-one-chemistry-out MAE (pp) of three tree ensembles by held-out chemistry. These development runs include the state descriptor as an input.',
  ['Features', 'Model', 'LFP', 'LMO', 'NMC', 'Mean'], S.s3, [1800, 2400, 1000, 1000, 1000, 1000],
  { note: `In-distribution reference (random 80/20 cell split within the source data): Extra Trees ${S.s3_random.ExtraTrees} pp, random forest ${S.s3_random.RandomForest} pp, histogram gradient boosting ${S.s3_random.HistGradientBoosting} pp.` }));
add(TABLE('**Table S4.** Sensitivity of the weighted Extra-Trees model (cell-level features) to the target weight *λ*: MAE (pp) by number of labelled target cells *K*.',
  ['λ', 'K = 1', 'K = 5', 'K = 10', 'K = 20'], S.s4, [1200, 1500, 1500, 1500, 1500], { centerFirst: true }));
add(TABLE('**Table S4b.** Inner leave-one-chemistry-out weight search that uses only the two source chemistries of each outer fold (*K* = 20 within the inner fold). MAE (pp); the selected weight is the minimum of each column.',
  ['λ', 'Outer target LFP', 'Outer target LMO', 'Outer target NMC'], S.s4_inner, [1200, 2000, 2000, 2000], { centerFirst: true }));
add(TABLE('**Table S5.** Ablation with equivalent-circuit-inspired pulse features (apparent ohmic-resistance, polarisation and relaxation surrogates computed from *U*_{1}–*U*_{21}; these are not identified circuit parameters). Zero-shot MAE and mean absolute bias in pp; Extra Trees; development runs that include the state descriptor as an input.',
  ['Feature set', 'LOCO MAE', 'LOCO |bias|', 'LOGO MAE', 'LOGO |bias|'], S.s5, [3600, 1300, 1300, 1300, 1300]));
add(TABLE('**Table S6.** Row-level MAE (pp) by SOC set-point for the development model with *K* = 20 labelled target cells (leave-one-chemistry-out), and the signed error of all rows.',
  ['SOC (%)', 'LFP', 'LMO', 'NMC', 'All', 'Signed error, all (pp)'], S.s6, [1200, 1200, 1200, 1200, 1200, 2000], { centerFirst: true }));
add(TABLE('**Table S7.** The seven false-safe instances (rule P1, 10 adaptation + 10 calibration cells). All are 2.1 Ah NMC cells from repeat 3.',
  ['Design / cell', 'Repeat', 'True SOH (%)', 'Predicted SOH (%)', 'Interval (%)', 'Class'], S.s7, [2600, 900, 1300, 1500, 1500, 800]));
add(TABLE('**Table S8.** Mean signed error (predicted − measured) and MAE by measured-SOH bin and target chemistry (10 adaptation + 10 calibration cells, pooled over repeats).',
  ['Chemistry', 'Measured SOH (%)', 'Cells', 'Instances', 'Signed error (pp)', 'MAE (pp)'], S.s8, [1300, 1700, 1000, 1200, 1600, 1200]));
add(FIG(FIGDIR + 'FigS_decisive_rate_vs_width.png', '**Fig. S1.** Effect of scaling the conformal half-width on rule P1 (10 adaptation + 10 calibration cells). Narrowing the intervals raises the decisive rate but lowers empirical coverage well below the nominal 90 %, so a decisive rate above 50 % cannot be obtained with valid intervals from the present model.', 560));

add(H1('Supplementary references'));
citer.order.forEach((k, i) => add(new Paragraph({
  spacing: { after: 80, line: 276 }, indent: { left: 567, hanging: 567 }, tabStops: [{ type: D.TabStopType.LEFT, position: 567 }],
  children: [new TextRun({ text: `[S${i + 1}]\t${refs.format(k)}`, font: FONT, size: 20 })],
})));

const doc = new Document({
  creator: 'Riad Mahamud Piash', title: 'Supplementary Material', styles: docStyles(), numbering,
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: ['S', PageNumber.CURRENT], font: FONT, size: 20 })] })] }) },
    children: C,
  }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('written', OUT); });
