# Why does this player win or lose? — research roadmap

Implementation update, 17 November 2026: the optional Personal Insights panel now implements a bounded descriptive slice: colour/time-control results, clock-derived pace by outcome, opt-in move review, paired pace/error comparisons and replayable decisions. See [the exact methodology, sources and limitations](insights-methodology.md). The broader models below remain proposals; their original data-feasibility assessments describe the planning baseline. No fitted predictive or causal model is implemented.

References R1–R15 are fully identified in [the research review](research-review.md). A panel can show evidence associated with results; it cannot identify causes from these observational PGNs. No universal player score is proposed.

## Ranked analytical directions

Ranks combine methodological validity, practical usefulness and feasibility, qualitatively rather than using invented numeric weights. “Current data” means the loaded sample, not the player's complete history. Minimum evidence is determined by desired uncertainty and model complexity, not a magic number of games. A row with two wins and no losses remains a description, not a supported strength.

### 1. Performance by colour and time control — descriptive

- **Question/data:** Where do observed outcomes differ? Unique games, account colour, result, time class, date and sample exclusions; available now.
- **Method/reference:** Stratified W/D/L counts and denominators; R5. Future intervals with a justified game/time-block resampling scheme (R8 adaptation).
- **Visual:** Compact stacked bars, n and unknown count; date-range comparison. **Sample:** Both comparison groups need outcome coverage; display interval width rather than asserting a universal minimum.
- **Confounders/limits:** Rating, opponent mix, opening, time trends and selection; recent downloaded games are not random. **Feasibility/priority:** High / first; statistically defensible description, not causal attribution.

### 2. Opponent-adjusted performance — association

- **Question/data:** Does a colour/opening difference remain after accounting for opponent strength? Actual contemporaneous ratings, colour, time control, date and W/D/L; most available, missing ratings explicit.
- **Method/reference:** Prespecified multinomial logistic baseline, win/draw/loss retained (R5); standardized predictions over a common opponent mix. Compare with a rating/colour-only baseline.
- **Visual:** Adjusted differences with uncertainty alongside raw proportions. **Sample:** Estimate model degrees of freedom versus independent games and rare draw counts; reject separated or unstable fits.
- **Confounders/limits:** Rating systems are time-control-specific, ratings noisy, unobserved fatigue/intent remain. **Feasibility/priority:** Medium / second, after missingness and overlap audit. No causal interpretation.

### 3. Longitudinal improvement — descriptive, then association

- **Question/data:** Is performance or move quality changing over calendar time? Dates, ratings, time control and stable engine measurements; dates available, quality not yet stored.
- **Method/reference:** Non-overlapping time summaries first; later GAM/time effects and player effects (R3, R6, R7), with held-forward evaluation (R14).
- **Visual:** Timeline, sample sizes, uncertainty, marked engine-version changes. **Sample:** Multiple periods with comparable opponent/colour coverage; sparse periods remain unpooled descriptions.
- **Confounders/limits:** Opponent pool, rating drift, practice, engine changes and cohort selection. **Feasibility/priority:** Medium / third; available chronology does not establish improvement caused by training.

### 4. Move-quality distribution — descriptive

- **Question/data:** Are losses concentrated in a few costly decisions or many small inaccuracies? Parsed positions, account-to-move flags, fixed-version engine alternatives and mate states; requires new offline analysis.
- **Method/reference:** Signed mover-perspective losses, per-game summaries, quantiles and distribution (R1/R2 motivation; our estimator). No invented blunder threshold.
- **Visual:** Per-game distribution and clickable representative positions. **Sample:** Independent games, not thousands of correlated moves; report analyzed/eligible moves and search stability.
- **Confounders/limits:** Position difficulty, opponent pressure, time and opening preparation; finite engine search can misrank moves. **Feasibility/priority:** Medium / fourth; too expensive to analyze whole histories synchronously on Free.

### 5. Game-phase quality — association

- **Question/data:** Does quality deteriorate in particular board states? Material configuration, castling state, ply, engine loss and clock; only board facts currently available.
- **Method/reference:** Quality conditioned on explicit features, with game-level clustering (R1/R3/R7). Prefer material strata to unsupported “middlegame starts on move N” rules.
- **Visual:** Phase/material rows with distributions and examples. **Sample:** Enough independent games in each state; no inference from one long endgame contributing many moves.
- **Confounders/limits:** Survivorship into later phases, losing positions prolonging/shortening games, fatigue and move difficulty. **Feasibility/priority:** Medium / fifth; phase definitions require preregistered validation.

### 6. Conversion of advantageous positions — association

- **Question/data:** How often does an advantage survive to the result? Versioned position evaluations, first eligible position per game and final outcome; engine history missing.
- **Method/reference:** Outcome curve over continuous advantage, not arbitrary “winning above X” labels; multinomial/GAM adjustment (R5/R6), R2 utility motivation.
- **Visual:** Outcome probability curve with uncertainty and example games. **Sample:** Coverage across advantage levels and result classes; extreme regions may be unestimable.
- **Confounders/limits:** Opponent strength, clocks, tactical complexity, draw claims and censored/resigned games. Engine advantage is not human conversion probability. **Feasibility/priority:** Medium-low / sixth.

### 7. Defence of difficult positions — association

- **Question/data:** Does the player recover from disadvantage? Same data as conversion plus opponent mistakes; requires evaluated histories.
- **Method/reference:** Outcome curve conditional on initial disadvantage, counting one specified opportunity per game (R5/R6; chess adaptation).
- **Visual:** Recovery curve and representative defended positions. **Sample:** Sufficient independent disadvantaged games across the predictor range, not repeated snapshots of one loss.
- **Confounders/limits:** Opponent errors, time control and resignation habits. Do not call all recoveries defensive skill. **Feasibility/priority:** Medium-low / seventh.

### 8. Opening structures and transpositions — descriptive, then association

- **Question/data:** Which recurrent positions have poor results across move orders? Canonical position keys, unique games, path-specific labels and opponent context; available now.
- **Method/reference:** Existing distinct-game index first; adjusted outcome models with partial pooling only after sufficient groups (R5/R7). Correct multiple comparisons over tested positions (R9).
- **Visual:** Result bars beside actual positions; path tabs and n. **Sample:** Broad coverage across positions and both outcomes; thousands of overlapping positions are not independent discoveries.
- **Confounders/limits:** Player selects openings; opponent mix differs; position may already reflect earlier errors. **Feasibility/priority:** High descriptive / eighth overall; no invented opening names.

### 9. Time pressure and decision quality — association

- **Question/data:** Does quality worsen with less time remaining? PGN clock comments, time-control increments/delays, legal moves and engine quality. Some raw PGNs may contain clocks, but normalized clock data are not currently available.
- **Method/reference:** Within-game nonlinear clock/quality association with game effects (R6/R7); missing-clock audit mandatory. No paper here validates a particular time-pressure cutoff.
- **Visual:** Quality versus clock remaining with missingness and per-game traces. **Sample:** Many games with reliable clocks across the relevant range, not many moves from few games.
- **Confounders/limits:** Hard positions consume time and induce errors; lag and premoves obscure actual thinking time. **Feasibility/priority:** Low until clock extraction / ninth; not causal.

### 10. Recurrent tactical or positional themes — exploratory description

- **Question/data:** Do similar verified errors recur? Stable best/played lines, board facts, reviewed tactical labels; needs human annotation and engine stability tests.
- **Method/reference:** Transparent, validated motif detectors and retrieval of similar positions; R4 motivates position patterns but **does not validate detectors**. Compare against annotated fixtures before reporting accuracy.
- **Visual:** A few replayable examples and supported motif counts. **Sample:** Evaluate precision/recall on independent annotated positions, split by game/player; report disagreements.
- **Confounders/limits:** Engine lines may be impractical for humans; motifs overlap; labels not objective cognition measures. **Feasibility/priority:** Low / tenth; avoid automatically calling quiet moves positional weaknesses.

### 11. Interaction of opponent strength and decision quality — association

- **Question/data:** Does the player's measured quality change against stronger opponents? Rating difference, engine quality, colour, time control, date; needs quality pipeline.
- **Method/reference:** Prespecified rating-difference interaction in a simple outcome/quality model; GAM only if justified (R5/R6), grouped uncertainty (R7).
- **Visual:** Curves with overlapping data support shown. **Sample:** Sufficient independent games on both sides of rating parity; restrict to observed support.
- **Confounders/limits:** Opponents create harder positions; pairing and opening choice; cannot infer intimidation or psychology. **Feasibility/priority:** Medium-low / eleventh.

### 12. Prediction and explanation — prediction only

- **Question/data:** Can measured pre-position/pre-game information improve held-out W/D/L predictions? Multi-player histories, ratings, timestamps, features available at prediction time; current small samples inadequate.
- **Method/reference:** Multinomial baseline before forests/boosting (R5/R10/R11), held-out permutation importance; SHAP optional (R12), calibration curves (R13), player/time splits (R14).
- **Visual:** Calibration, baseline comparison, then restrained feature contributions. **Sample:** Learning curves, rare-class coverage, independent validation players and test periods; no fixed universal n.
- **Confounders/limits:** Correlated features share attribution; outcomes may reflect unobserved factors. Explanations describe model predictions, not causes. **Feasibility/priority:** Low / last.

### 13. Coaching effectiveness — future causal study, not this panel

- **Question/data:** Does a specific exercise intervention improve later play? Randomized assignment, consent, adherence, prespecified outcomes, follow-up and engine settings; absent now.
- **Method/reference:** Explicit intervention and estimand, randomized comparison where feasible, design/identification discipline from R15.
- **Visual:** Intervention effect with uncertainty and participant flow. **Sample:** Prospective power/precision calculation based on plausible effect and attrition, not post hoc threshold hunting.
- **Confounders/limits:** Adherence, outside practice and interference; observational before/after improvement is not evidence of the intervention's effect. **Feasibility/priority:** Not feasible currently / defer.

## Proposed panel structure

1. **Results & coverage:** W/D/L, colour/time control, dates, sample exclusions and missingness.
2. **Observed strengths / recurring difficulties:** qualified associations, n, uncertainty, actual replayable games; no claim if evidence is weak.
3. **Phases & positions:** material-conditioned quality and recurring shared positions; link to the existing board.
4. **Opponent-adjusted view:** raw versus adjusted differences; keep adjustment covariates visible.
5. **Evidence:** source method, engine/version/settings, validation scope, data coverage, multiplicity handling and known confounders.

Each result carries a label: **description**, **association** or **prediction**. Causal findings require a separate approved study. Empty/sparse states say “insufficient evidence”; never fill them with a generated explanation.

## Experimental methodology — ideation only

- Define the target before fitting: future games of this account versus previously unseen players. Use chronological holdout for the former; player-disjoint and chronological evaluation for the latter. A game shared between two accounts must never cross splits. Exact duplicate PGNs, game IDs and near-identical analyzed positions need leakage checks.
- Freeze the feature schema, engine version/options, search budget, evaluation perspective, mate handling, inclusion criteria and hypothesis family. Cache research evaluations separately by those settings if later implemented; the interactive cache is not research data.
- Distinguish retrospective explanation from prediction. Final length, resignation type and post-outcome board features can describe completed games but leak the outcome in a pre-game prediction. Clock pressure and length may be mediators/colliders; do not blindly “control for everything.” Draw a causal diagram before any causal design (R15).
- Measure rating difference at game time, colour, time control, date and opening state. Audit missing ratings/clocks/PGN headers; do not silently impute invented measurements. Full game length, phase and result type need explicit timing in the estimand.
- Treat the game as the statistical unit; moves are repeated within games, games within players/opponent pairs/time sessions. Mixed effects require enough independent groups; otherwise report descriptive account-specific estimates. Adapt bootstrap units to this dependence and validate coverage with synthetic clustered/time-correlated data.
- No universal minimum sample size: choose desired precision, outcome prevalence and model degrees of freedom, then simulate expected coverage/power under plausible dependence. Display actual n and intervals; suppress unstable comparisons. No unsupported “at least 30 games proves a weakness” rule.
- Synthetic acceptance tests before release: known null association; known nonzero association; a confounded association disappearing under correct adjustment; clustered moves with inflated naive precision; class imbalance/separation; temporal drift; missing clock/rating patterns; correlated features; leakage introduced intentionally to confirm detection. Verify interval coverage and held-out calibration, not only optimizer convergence.
- Baseline before complexity: proportions → limited multinomial model → optional smooth terms → optional ensembles. Retain complexity only with reproducible held-out benefit. Report negative results and engine/search sensitivity. Preregister multiplicity handling and avoid selecting only significant openings.
- Store dataset provenance and experiment settings; require consent/privacy review before pooling accounts for research. No model training, panel implementation or new ML dependencies in this milestone.
