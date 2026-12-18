// Reference database: Crossref-verified metadata (crossref.json) + verified manual entries.
const fs = require('fs');
const CR = JSON.parse(fs.readFileSync(require('path').join(__dirname, 'crossref.json'), 'utf8'));

const RIS = {
  martinez2018: 1, tao2024gen: 2, ma2022tl: 3, li2025cross: 4, angelopoulos2023: 5, hu2012ecm: 9,
  ma2024pathway: 12, vignesh2024: 13, farajiniri2023: 14, yang2023screen: 15, ran2022cluster: 16, tao2023fed: 17,
  tao2024pulse: 18, ran2023gpr: 19, nowacki2025: 20, ibraheem2025: 21, fu2024fm: 22, che2023: 23, guo2024semi: 24,
  liu2024da: 25, qiu2024: 26, chen2024sa: 27, yang2024dtl: 28, li2025sl: 29, tang2025: 30, guo2026kg: 31,
  liu2026moe: 32, wang2026survey: 33, ozarslan2026: 34, thelen2024: 35, rizanov2026: 36, song2024interval: 37,
  salek2024: 38, patel2024: 39, gu2024: 40, akram2024: 41, steininger2023: 42, tao2023cross: 43, weng2023: 44,
  bai2023: 45, seger2022: 46, lu2023: 51, tao2025ees: 52, zhao2024: 53, chen2024dg: 54, su2024: 55, fu2026: 56,
  zhang2026hftl: 57,
};

const MANUAL = {
  pulsebat2025: 'S. Tao, G. Ma, H. Yang, M. Lu, G. Wei, G. Zhou, X. Zhang, PulseBat: A field-accessible dataset for second-life battery diagnostics from realistic histories using multidimensional rapid pulse test, arXiv preprint arXiv:2502.16848 (2025). https://doi.org/10.48550/arXiv.2502.16848',
  bipolar2026: 'S. Tao, C. Xia, C. Liang, M. Lu, X. Zhang, G. Zhou, C. Zou, A rapid and scalable observable for battery capacity loss detection enabled by symmetric bipolar pulse perturbations [dataset], Zenodo, version 2.0.0 (2026). https://doi.org/10.5281/zenodo.23634967',
  lfp23: 'M. Ji, H. Yue, Y. Shao, Q. Zhu, Second-life LFP battery dataset [dataset], Zenodo (2026). https://doi.org/10.5281/zenodo.18630889',
  romano2019: 'Y. Romano, E. Patterson, E.J. Candès, Conformalized quantile regression, in: Advances in Neural Information Processing Systems 32 (NeurIPS 2019), 2019, pp. 3543–3553.',
  hendrycks2017: 'D. Hendrycks, K. Gimpel, A baseline for detecting misclassified and out-of-distribution examples in neural networks, in: International Conference on Learning Representations (ICLR), 2017.',
  geifman2017: 'Y. Geifman, R. El-Yaniv, Selective classification for deep neural networks, in: Advances in Neural Information Processing Systems 30 (NIPS 2017), 2017, pp. 4878–4887.',
  lei2018: 'J. Lei, M. G’Sell, A. Rinaldo, R.J. Tibshirani, L. Wasserman, Distribution-free predictive inference for regression, Journal of the American Statistical Association 113 (2018) 1094–1111. https://doi.org/10.1080/01621459.2017.1307116',
  geurts2006: 'P. Geurts, D. Ernst, L. Wehenkel, Extremely randomized trees, Machine Learning 63 (2006) 3–42. https://doi.org/10.1007/s10994-006-6226-1',
  clopper1934: 'C.J. Clopper, E.S. Pearson, The use of confidence or fiducial limits illustrated in the case of the binomial, Biometrika 26 (1934) 404–413. https://doi.org/10.1093/biomet/26.4.404',
  ledoit2004: 'O. Ledoit, M. Wolf, A well-conditioned estimator for large-dimensional covariance matrices, Journal of Multivariate Analysis 88 (2004) 365–411. https://doi.org/10.1016/S0047-259X(03)00096-4',
};

function initials(given) {
  if (!given) return '';
  return given.trim().split(/\s+/).map(part =>
    part.split('-').map(p => p.replace(/\./g, '')).filter(Boolean).map(p => p[0].toUpperCase() + '.').join('-')
  ).join('');
}
function fixCase(s) {
  s = s.replace(/&amp;/g, '&');
  if (s === s.toUpperCase()) s = s.toLowerCase().replace(/\b\w/g, c => c.toUpperCase()).replace(/\b(And|Of|In|For|The)\b/g, w => w.toLowerCase());
  return s.replace(/\s+/g, ' ').trim();
}
function sentenceTitle(t) {
  return t.replace(/<[^>]+>/g, '').replace(/\u2010|\u2011/g, '-').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
}

function format(key) {
  if (MANUAL[key]) return MANUAL[key];
  const n = RIS[key];
  if (!n) throw new Error('unknown ref ' + key);
  const r = CR[`Reference_${String(n).padStart(2, '0')}.ris`];
  if (!r || !r.found) throw new Error('crossref missing ' + key);
  const authors = r.authors.map(a => {
    const [fam, giv] = a.split(', ');
    const f = fam === fam.toUpperCase() && fam.length > 3 ? fam[0] + fam.slice(1).toLowerCase() : fam;
    return `${initials(giv)} ${f}`.trim();
  });
  const au = authors.join(', ');
  const pages = r.page ? r.page.replace('-', '–') : (r.article_number || '');
  const vol = r.volume ? `${r.volume} ` : '';
  const YEAR_FIX = { ran2023gpr: 2023 };
  const year = YEAR_FIX[key] || r.year;
  const journal = fixCase(r.journal).replace('®', '');
  return `${au}, ${sentenceTitle(r.title)}, ${journal} ${vol}(${year}) ${pages}. https://doi.org/${r.doi}`.replace(/\s+\./g, '.');
}

module.exports = { format };
