# Two-parameter comparison

Implemented 17 November 2026. Open **Personal Insights → Compare**. Choose X and Y; the scatter plot, coefficients and eligible fitted line update locally. This is descriptive exploration of your selected games, not a causal explanation or a trained predictor.

## One selection, one observation per game

The screenshot's **Compare like-for-like** dropdown has been removed. `/insights` receives the same `select_games` parameters as the workspace, including opening selection. Its `selected` summary contains the whole filtered collection. Existing `cohorts` summaries remain in the response for compatibility but do not restrict the interface or review queue. There is no separate Insights filter state. Axis fields change only what is drawn, never which games are selected.

Mixed colours and time controls are pooled and identified in the selection caption. Use the universal Filters to narrow them. Pooling can reverse associations (Simpson's paradox); no opponent/clock adjustment is implied. Each unique game contributes at most one point. Incomplete pairs are excluded from the chosen graph and counted visibly. Unknown outcomes remain available for other pairs; they are not coded as losses.

## Parameters and assumptions

| Field | Definition / required data | Important limit |
|---|---|---|
| Your rating | Account's recorded rating in that game | Missing stays null; ratings across time controls need not be comparable |
| Opponent rating | Opponent's recorded rating | Not a universal measure of position difficulty |
| Rating difference | Your rating − opponent rating | Algebraically related to both rating fields; correlations between them can be mechanical |
| Previously encountered positions | Fraction of unique own-decision positions present on strictly earlier dates in the filtered sample | Exact canonical positions; excludes normal start; first-date or undated games have no estimate |
| Queen-move share | Own queen moves / own moves | Activity, not a quality measure; promotions count as pawn moves |
| Same-piece repeat share | Own turns using the same physical piece as the previous own turn / turns with a previous own turn | First own move excluded; repetitions are not intrinsically mistakes |
| Capture share | Own captures / own moves | Includes en passant; not tactical strength |
| Game length | Recorded plies / 2 | Can reflect a consequence of the result; includes half move-pairs |
| Median time per move | Median valid own clock-derived seconds | Increment-aware existing extraction; missing/unsupported clocks and first observations excluded; not exact thinking time |
| Flagged-move rate | Eligible flagged decisions / eligible reviewed decisions, per game | Only complete current-method reviews from the dominant engine version; no partial-game extrapolation |
| Mean evaluation loss | Mean finite CP loss over eligible decisions in that same review | Mate transitions, forced decisions and search inconsistencies excluded; quick engine estimates |
| Game result | Loss=0, draw=0.5, win=1, from the account's perspective | Chess score encoding; no linear probability fit when either axis is this field |

See [patterns](patterns-methodology.md) and [engine/clock definitions](insights-methodology.md) for inherited algorithms, limitations and references. These behavioural features are Chessie operational definitions, not published validated measures of skill. Selected engine-version coverage is reported separately. Missing engine data does not start analysis automatically.

Percentages are multiplied by 100 before fitting: a slope uses **percentage points**, not fractions. Example: rates 0.1 and 0.2 display as 10% and 20%. A game with eligible CP losses 20 and 180, plus a mate transition, has mean finite loss 100 cp; one flagged eligible move gives a 50% flagged rate. The mate event remains in review information but not this denominator.

## Calculations and sources

Let n be the complete pairs, x̄ and ȳ their means; Sxx=Σ(x−x̄)², Syy=Σ(y−ȳ)² and Sxy=Σ(x−x̄)(y−ȳ).

- **Pearson r = Sxy / √(Sxx Syy).** Measures linear association; undefined with fewer than two pairs or zero variance. Implementation reference: [NIST Dataplot, “Correlation”](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/correlat.htm), official technical manual, accessed 17 November 2026. Its significance-test procedure is deliberately not used.
- **Spearman ρ:** apply Pearson to average ranks, with equal values assigned their mean rank. Reference: [NIST Dataplot, “Rank Correlation,” 1997](https://www.itl.nist.gov/div898/software/dataplot/refman2/ch2/rankcorr.pdf); original Spearman reference remains in the patterns document. Measures monotone association, not causation.
- **Ordinary least squares:** b=Sxy/Sxx, a=ȳ−b x̄, fitted y=a+bx. Minimize SSE=Σ(y−a−bx)². R²=1−SSE/Syy; undefined for constant Y. Report arithmetic RMSE=√(SSE/n), not the residual standard error with n−2 denominator. Reference: [NIST/SEMATECH e-Handbook, §4.1.4.1 “Linear Least Squares Regression”](https://www.itl.nist.gov/div898/handbook/pmd/section1/pmd141.htm), official technical reference, accessed 17 November 2026. This supports the fit, not chess-specific interpretation.

OLS is available for numeric pairs with nonconstant X and at least two observations. A constant Y gives a horizontal line with undefined r/ρ/R². Two observations mechanically determine a perfect line: displayed n is essential and is not evidence of predictive validity. Result-category pairs show correlations with the declared score encoding but no fitted line. Same-field pairs ask for a different field.

Hand checks: x=[1,2,3], y=[3,5,7] gives r=ρ=1, a=1, b=2, R²=1. For y=[2,1,3], r=0.5, a=1, b=0.5, SSE=1.5, R²=0.25 and RMSE=√0.5. Tied ranks x=[1,1,2,3], y=[0,1,1,2] give ρ=5/6. These are test inputs, never user-facing fabricated observations.

## Interpretation and presentation

The dashed line covers only the observed X range. No confidence band, p-value, significance threshold, causal effect or out-of-sample prediction is produced. OLS arithmetic does not require normality; inference and prediction would require an adequately checked model and validation. Repeated opponents/sessions, changing ability, confounding, missing-not-at-random clocks, short searches and interactive selection all limit interpretation. A zero coefficient does not establish independence. Trying many pairs is not a discovery procedure. A descriptive fit to percentages can leave 0–100%; it is not a calibrated probability model.

Dots stay at exact values. Overlapping observations share a counted bubble; the expandable game list preserves access to every observation. Both pointer and keyboard replay the actual game through the existing board. Secondary explanation is in a collapsed details section. Axis labels and units remain visible, while no additional filter bar or board is introduced.

## Code and verification

- `insight_patterns.py::relationship_data`: reuses cached board facts and compatible saved reviews; no PGN parsing, archive fetch or engine request on axis changes.
- `insights.py::build_report`: distinct-game shared summary; old subgroup summaries retained for compatibility.
- `static/js/relationships.js`: pure Pearson, tied-rank Spearman and OLS calculations, independent of the DOM.
- `static/js/insight_patterns.js::renderRelationship`: two-axis controls, SVG graph and replay; the existing Insights lifecycle handles stale collection responses.
- `tests/test_relationships.cjs`: exact/noisy/negative lines, ties, missing/nonfinite values, constant axes, small n, categorical outcomes, nonlinear zero association and large offsets.
- Python tests cover missing metadata, engine eligibility, account-perspective clocks/ratings, mixed shared selections and filter propagation. DOM tests cover actual Python report rendering and graph controls without network activity.

This implements the syllabus's Pearson/Spearman and simple regression topics. Multiple regression, confidence intervals for coefficients, longitudinal adjustment and causal modelling remain unimplemented. Do not advertise the graph as identifying which habit will cause more wins.

## Verification record

Executed locally for this change:

- Full Python suite: **98 tests passed**, including seven new shared-selection/relationship/template checks.
- Pure comparison math: **11 JavaScript tests passed**.
- Actual Python report → DOM renderer: **11 visual-data interaction tests passed**.
- Insights lifecycle: **14 tests passed**, including mixed-colour/control review queues and stale-filter responses.
- Existing 16 board tests and evaluation, loading and progress suites passed.
- JavaScript syntax and `git diff --check` passed. Tests use deterministic fixtures, temporary databases and mocked engines; no live archives or production services are required.

Reproduce with the README test commands. `python -B scripts/benchmark_patterns.py` now measures the expanded response, including retained compatibility subgroup data:

| Games | Cold report with allocation tracing | Cached report | Peak additional allocation | Uncompressed JSON |
|---:|---:|---:|---:|---:|
| 50 | 0.349 s | 0.026 s | 4.33 MiB | 274.0 KiB |
| 100 | 0.677 s | 0.051 s | 8.21 MiB | 434.9 KiB |
| 200 | 1.384 s | 0.108 s | 16.40 MiB | 723.3 KiB |

These are local Python 3.9.6 synthetic single-colour/control reports, not actual user observations or production RSS. Mixed-group reports also calculate the full-selection summary and can cost more. Retaining legacy `cohorts` duplicates some response data; a later versioned API cleanup could remove it after consumers migrate. No additional archive fetch, PGN parse or evaluation happens for the two-axis controls.

Browser tests use a DOM double. Pixel alignment, native dropdown behaviour and responsive rendering remain unverified in a real browser because the available headless browser crashed in the preceding milestone. Docker/Render execution is also unverified. The local Python environment still warns about urllib3 with LibreSSL; dependencies were not changed during this task.

Files changed for this increment: `insight_patterns.py`, `insights.py`, `static/js/relationships.js`, `static/js/insight_patterns.js`, `static/js/insights.js`, `static/css/insights.css`, `templates/_insights.html`, `templates/analysis_studio.html`, five Insights/relationship test files, `.github/workflows/tests.yml`, README and methodology/hosting documents. Existing engine, board implementation, source data, opening databases and unrelated Phase 2 experiments were preserved. No production configuration was changed, committed or deployed.
