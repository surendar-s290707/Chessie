# Player intelligence and learning experiments — 18 November 2026

This milestone extends the existing optional Insights panel. Stockfish configuration, searches, classifiers and deployment files are unchanged. No new dependency, service or database is introduced. The previously implemented canonical index, parsed games, review checkpoints and universal filters remain authoritative.

## What to open

| User question | View | Implemented behaviour |
|---|---|---|
| What do my games look like? | Patterns → Chess DNA (new default) | Median and middle-half range of game-level activity, familiarity, timing and review quality; expandable outcome comparisons |
| Is my performance changing? | Patterns → Over time | Calendar-month game score and game-weighted flagged rate, with separate known/reviewed denominators |
| What decisions should I inspect? | Patterns → Recurring decision contexts | Existing objective decision partitions ranked by contributing games, then flagged decisions; actual example replay |
| Do I play different kinds of games? | Patterns → Game styles | Two experimental activity clusters with profile bars, outcomes, game links and silhouette separation |
| Where did I repeat a mistake? | Positions | Exact repeated or flagged positions, distinct flagged-game counts, choices and dated replay trail, including later flagged visits within one game |
| What should I work on next? | Try next | Real review positions, candidate notes, delayed engine comparison and session-only reviewed markers; contrasting recorded choices when engine examples are absent |
| Is the relationship curved? | Compare → Quadratic | Optional second-degree least-squares curve, unchanged Pearson/Spearman, and chronological comparison against linear/mean baselines |

The compact move explorer shows SAN, distinct games and W/D/L percentages in one bar. Hover exposes exact outcome counts; the row tooltip retains unknown outcomes and total occurrences. Percent labels below 12% are omitted only to fit narrow segments; their counts and percentages remain in the tooltip. This is a display rule, not a chess threshold.

## Definitions, examples and limits

### Chess DNA / decision fingerprint

Inputs are the existing per-game feature vectors in `relationship_data`, not independent move observations. For each available field, show median and linearly interpolated empirical 25th/75th percentiles. At percentile p the sorted-array index is `(n−1)p`; interpolate between neighbouring observations. Example [0, .25, .75, 1] → median .5, middle half [.1875, .8125]. Display coverage independently for each field. Outcome comparisons use each outcome's available game values, not imputed zeros.

“DNA” is a product label for a descriptive activity profile, not biological, cognitive or stable personality inference. These features retain the assumptions in [patterns](patterns-methodology.md) and [relationships](relationships-methodology.md). A higher queen-move share is not intrinsically worse. Percent bars share a 0–100 scale; seconds/CP bars use their displayed field's scale and must not be compared across units.

### Longitudinal performance

Group valid dated games by calendar month. Game score is `(wins + .5 draws)/known results`; reviewed quality is the mean of each compatible completely reviewed game's eligible flagged fraction. Show both denominators. Example: W,W,D,L gives 62.5% game score; reviewed rates 0% and 50% give 25%, regardless of game length. Missing dates are excluded, missing reviews remain missing.

This is a historical description, not evidence of training effects. Colour, opponent strength, time controls, rating changes, opening selection, selective review and short engine search confound interpretation. No age inference or phase classifier has been introduced.

### Recurring mistakes and review notebook

Position identity remains placement, side to move, castling and legal en-passant; counters excluded. Each game contributes once to distinct-game and first-choice outcome statistics. Any eligible flag at a visit adds that game once to the flagged-game set. The trail contains first visits plus all flagged visits, so a later error in a repeated position stays replayable. Two flagged games are displayed as repeated flagged decisions; this is the definition of repetition, not a statistical significance threshold. Single flagged positions are also useful review material when exact recurrence is sparse.

Candidates rank by distinct flagged games and then distinct games. Up to three different (game-set, flagged-game-set) groups are shown to keep the panel compact. This suppresses some adjacent positions and is not an exhaustive tactical motif detector. First-choice results are not engine recommendations. Dates/plies locate evidence rather than manufacturing explanations.

The destination-map review found the existing numerator counted flagged eligible decisions correctly. It lacked visible exposure. Each flagged-square tooltip now includes **flagged / eligible reviewed moves**. Unreviewed moves remain in the activity map but never in that review denominator. Example: two knight moves to f3, only one eligible reviewed and flagged → activity 2, reviewed 1, flagged 1. Mate events and forced/search-inconsistent decisions retain their existing exclusions. Raw destination counts remain counts, not error probabilities.

Try next keeps user candidate notes and reviewed markers in memory for the current page session. It does not grade SAN, verify tactical uniqueness, create a spaced-repetition schedule or persist training achievement. The engine suggestion is the existing quick-search suggestion. With no flagged examples, positions with different recorded continuations provide a self-review comparison; if neither evidence source exists, an honest empty state remains.

### Unsupervised game clustering

Input: complete per-game queen-move, same-piece-repeat and capture shares. Standardize each field by this selected sample's mean and population standard deviation (constant fields use scale 1 and become zero). Minimize within-cluster squared Euclidean distance using Lloyd assignment/mean-update iterations for **k=2**, up to 50 iterations or unchanged assignments. Initialize at the point farthest from standardized zero and then the point farthest from that first point. Results, ratings and dates are not fit inputs.

These are explicit experimental engineering choices: k=2 is a compact comparison, not an inferred number of styles; four complete games is an execution safeguard, not adequate statistical evidence. Identical profiles produce no groups. Outputs are group membership, raw feature means, W/D/L and silhouette. Standardized activities near [0,0,0] and [1,1,1] in a two-separated-group fixture are recovered independently of result labels.

Silhouette per evaluated point is `(b−a)/max(a,b)`, with a the average distance to other members of its cluster, b the average distance to the other cluster. Singletons score zero. Average over a deterministic stride sample (all points below 200; roughly 100–199 beyond that), using all points for distances. This is a separation diagnostic, not stability, predictive validity or an automatic acceptance badge. Feature correlation, outliers, composition changes and spherical-cluster assumptions matter. No per-player population clustering or skill labels are claimed.

### Nonlinear correlation and predictive experiment

Pearson r can be zero for a real U-shaped relationship: x=[−2,−1,0,1,2], y=x² gives r=0. An optional quadratic fits `y = b0 + b1 z + b2 z²`, where `z=(x−mean(x))/max|x−mean(x)|`. Solve the 3×3 least-squares normal equations with pivoting; singular systems return unavailable. The 1e−12 pivot tolerance is numerical, not a scientific threshold. At least three distinct X values are necessary. The line/curve only covers observed X. The linear-reference equation is explicitly labelled when a quadratic is displayed.

Only numeric pairs permit this fit; categorical game outcomes still do not receive a linear/quadratic probability forecast. A curve can overfit and does not fix confounding or mixtures. Coefficients are exposed under the experiment details in normalized units. Pearson/Spearman values are not replaced with a more flattering number.

For a basic chronological test, discard undated pairs, sort distinct dates and split at floor(70% of dates). Every game on the boundary date goes to the test side, preventing same-date leakage. Require six earlier pairs and three later pairs across at least four dates, again only execution safeguards. Fit a training-mean baseline, straight line and quadratic using **training pairs only**, including their scaling. Report later-game `RMSE = sqrt(mean((y−prediction)²))` for each model. The displayed curve separately fits all observed pairs and is not the held-out model. Synthetic y=x² recovers the true curve; adding 100 only to later Y values increases quadratic test MSE to 10000 without changing its training fit.

This is one exploratory chronological split, not rolling validation or an independently confirmed predictive system. Repeatedly choosing axes after viewing test errors compromises independence. Whole-game activity fields are available only after games: predicting another retrospective field is not pre-game forecasting. One account is in scope; player-held-out generalisation cannot be tested here. No p-values, causal claims, automated best-model selection, SHAP output, random forest or calibrated win predictor is implied.

## Research sources and adaptations

- Stuart P. Lloyd (1982), **Least Squares Quantization in PCM**, IEEE Transactions on Information Theory 28(2), 129–137. DOI https://doi.org/10.1109/TIT.1982.1056489; [paper](https://web.stanford.edu/class/ee398a/handouts/papers/Lloyd%20-%20Least%20Squares%20Q%20in%20PCM.pdf). Supports alternating nearest-centroid assignment and centroid updates. Our chess features, deterministic initialization, k and iteration bound are adaptations, not results validated in that paper.
- Peter J. Rousseeuw (1987), **Silhouettes: A graphical aid to the interpretation and validation of cluster analysis**, Journal of Computational and Applied Mathematics 20, 53–65. DOI https://doi.org/10.1016/0377-0427(87)90125-7. Supports separation diagnostics, not proof of chess styles. Sampling is our bounded approximation.
- [scikit-learn clustering guide](https://scikit-learn.org/stable/modules/clustering.html), official documentation, accessed 18 November 2026: assumptions and limitations of K-means. No scikit-learn dependency was added for these bounded algorithms.
- [NIST/SEMATECH quadratic regression example](https://www.itl.nist.gov/div898/handbook/pmd/section6/pmd617.htm) and [model checking](https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd44.htm), accessed 18 November 2026: polynomial fitting and the need for model checks, not chess validation.
- [scikit-learn cross-validation guide](https://scikit-learn.org/stable/modules/cross_validation.html), accessed 18 November 2026: chronology matters for dependent observations. Our single calendar-date holdout is a simpler adaptation, not full TimeSeriesSplit.
- The original engine, chess-memory and longitudinal references in [research-review.md](research-review.md) remain relevant motivation, not validation of these operational features. Existing formulas and review thresholds are unchanged.

## Maintenance

`player_intelligence.py` contains profile/trend preparation and the small clustering experiment. `insight_patterns.py` supplies compatible game features, exposure counts and position evidence. `relationships.js` owns pure numeric fitting/validation; `insight_patterns.js` renders the views; `insights.js` owns review interaction. `workspace.js` only changes continuation presentation. Existing experiments such as `review_game.py`, legacy heuristic calculations, engine and hosting code remain untouched.

Tests: `test_player_intelligence.py`, expanded `test_relationships.cjs`, `test_insight_visuals.cjs` and `test_board_controls.cjs`; run the normal full suites from README. DOM tests exercise real report data but do not establish browser pixel fidelity. The next research step is rolling validation, opponent/control adjustment and cluster stability on real cohorts before presenting any predictive model as reliable.

Local verification: 103 Python tests passed in the full run, followed by all six player-intelligence tests including the additional later-visit regression (104 unique tests total). JavaScript passed: 17 board, 15 relationship, 13 visual-data and 14 Insights lifecycle tests, plus the existing evaluation/loading/progress suites. Syntax and whitespace checks passed. Tests use synthetic/mock data and do not establish real-player predictive accuracy. Browser visual inspection remains outstanding; existing local urllib3/LibreSSL warning remains.

Re-running the existing synthetic benchmark (50/100/200 games) measured cached report times of .033/.086/.152 seconds and additional traced allocation peaks of 4.60/8.65/17.16 MiB. At 200 games the uncompressed response was 765.2 KiB, including compatibility cohort summaries. These exclude engine memory and are local observations, not resource guarantees. No engine calls or archive downloads are added by these profile/model views.

Increment files: new `player_intelligence.py` and `tests/test_player_intelligence.py`; edits to `insight_patterns.py`, `static/js/insight_patterns.js`, `static/js/insights.js`, `static/js/relationships.js`, `static/js/workspace.js`, `static/css/workspace.css`, three existing JavaScript tests, README and this methodology. No deployment, dependency or engine file was edited in this milestone.
