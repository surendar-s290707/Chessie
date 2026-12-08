# Visual player patterns — methods, course mapping and verification

This extends Personal Insights beyond clocks. Existing opening calculations, filters, engine settings, position identity and board state remain authoritative. These are descriptive patterns and review leads, not a diagnosis of why a player lost or a promise that changing one habit will cause wins.

Update: the [two-parameter comparison](relationships-methodology.md) now adds Pearson/Spearman and descriptive OLS for numeric pairs. All views use the entire shared selection; mixed colours/clocks are identified, with narrowing performed only through universal Filters. Earlier cohort-only behaviour is superseded.

## Course material actually read

The supplied **maths syllabus.pdf**, BAMAT207 *Probability and Statistics*, syllabus version 1, pages 1–3, was read in full. It lists conditional probability and joint distributions (Module 1), distributions (Module 2), confidence intervals/hypothesis tests (Module 3), Pearson/Spearman correlation and regression (Module 4), and ANOVA/experimental design (Module 5). Its practical list includes descriptive summaries and scatter plots.

| Course topic | Application here | Decision |
|---|---|---|
| Conditional frequency / joint distributions | W/D/L within opening, opponent-rating, month and rated-status groups; outcomes following a first decision at an exact position | Implement descriptive empirical frequencies, with denominators |
| Expectation | Known-game score `(W + 0.5 D)/(W+D+L)` in the report; no future-win probability claim | Implement arithmetic only |
| Descriptive analysis / visualisation | Destination counts on a board, compact result bars, clickable scatter plots, actual-position miniatures | Implement |
| Spearman rank correlation | Game-level feature versus ordinal loss/draw/win, with average ranks for ties | Implement as exploratory association, no p-values |
| Confidence intervals | Existing approximate Wilson interval for selected-game win proportion | Retain existing independent-binomial caveat |
| Pearson / simple regression | Two numeric axes, complete game pairs and descriptive OLS; no linear win-probability model | Implement; multiple regression and inference remain deferred |
| Chi-square / Z / t / F / ANOVA | Sparse cells, repeated opponents/sessions, dependent moves and post-hoc selection undermine naive tests | Do not add significance badges |
| Experimental design | A future prospective comparison of a specific review habit needs a declared protocol, held-forward games and comparable opponents/time controls | Proposal only; observational games are not a randomized experiment |

## Sources verified and what they support

1. **Charles Spearman (1904), “The Proof and Measurement of Association between Two Things,” The American Journal of Psychology 15(1), 72–101**, DOI https://doi.org/10.2307/1412159. Original rank-association reference. The 2010 reprint is https://doi.org/10.1093/ije/dyq191. This does not validate any chess-specific feature below.
2. **NIST, DATAPLOT Reference Manual, “Rank Correlation,” 18 March 1997**, https://www.itl.nist.gov/div898/software/dataplot/refman2/ch2/rankcorr.pdf . Direct implementation reference: correlate ranks and average tied ranks.
3. **NIST/SEMATECH e-Handbook, §1.3.3.26 “Scatter Plot”**, https://itl.nist.gov/div898/handbook/eda/section3/eda33q.htm . Supports displaying paired observations and inspecting associations without inferring causation. Accessed 17 November 2026.
4. **python-chess 1.11.2 core documentation**, https://python-chess.readthedocs.io/en/stable/core.html . Rule-based inputs use the board's moving piece, captures including en passant, castling, check and legal en-passant-aware FEN. Documentation supports correctness of board facts, not behavioural interpretation.
5. **Guid & Bratko (2006)** and the engine/clock sources in [the existing research review](research-review.md) and [clock methodology](insights-methodology.md) remain the background for provisional move review. No new engine classifier or threshold is introduced here.

The pawn/queen/repeated-piece features, contextual comparisons and familiarity construction below are **Chessie adaptations**, not published validated skill measures. All associated advice is an invitation to inspect a real decision.

## Definitions and hand-checkable examples

### 1. Game-group outcomes

Inputs: unique selected game IDs, account result, opening label, ratings, date, rated flag and finish metadata. Output: counts W/D/L/unknown by group. W/D/L bar fractions divide by all group games, leaving unknown results unfilled. The known-game score divides by W+D+L. Example: 2 wins, 1 draw, 1 loss, 1 unknown → bar 40/20/20%, unknown 20%; known-game score 0.625.

Opponent categories use the recorded rating gap `player rating − opponent rating`: positive/lower-rated opponent, zero/equal, negative/higher-rated opponent; missing is separate. There are no invented “strong opponent” ranges. Groups follow the complete universal-filter selection. Mixed clock/colour groups are pooled, not adjusted for opponent, opening, date or rating changes.

Months use recorded calendar dates. Finish codes use the opponent's result for a win and the account's result otherwise; unsupported codes remain visible. Finish types describe an outcome and must never be treated as pre-game predictors. Opening labels retain existing classifier uncertainty. Clicking an opening selects the existing shared opening filter; other group rows replay a representative game, not an automatically recommended training example.

### 2. Piece activity and destination map

For piece type p, `moves(p) = number of account moves made by p`, and share is `moves(p)/all account moves`. A destination cell counts moves by that type ending on that square. Distinct games containing the piece's moves are separate from move counts. Examples: `Nf3, Ng1, Nf3` produces three knight moves and two f3 destinations; it does not imply three games or three errors.

Piece type is read before moving. Promotion is a pawn move; subsequent moves of that promoted piece use its new type. Castling counts as one king move. This describes activity, not development quality or positional skill. A frequently moved piece naturally has more chances to accumulate errors.

The alternate heatmap counts only eligible **flagged** decisions from complete compatible engine reviews. It is explicitly a count map, not a risk map; zero can mean no reviewed eligible decision. Piece-specific quality is shown separately with its actual reviewed denominator.

### 3. Decision context and piece-specific review rate

Eligible decisions use the existing inaccuracy/mistake/blunder convention plus unflagged finite-CP comparisons. Forced moves, mate transitions and negative-loss/search inconsistencies are excluded. Review settings and engine version must match; incomplete games do not enter these rates.

For each game g and group c, `r(g,c) = flagged eligible moves / eligible moves`. The displayed rate is the arithmetic mean of `r(g,c)` over games with eligible group moves. Raw flagged/move counts and contributing games are also shown. Example: one game has 1/1 flagged, another 0/8 → displayed rate 50%, raw count 1/9. This prevents a long game dominating the chart. Counts are not independent statistical trials.

Six objective context partitions are available: capture/non-capture; in-check/not-in-check before the move; any queen on board/no queens; same physical piece as the previous account turn/different piece; gives check/does not; castling/other moves. First account moves have no previous piece and are excluded from that partition. Example: castling then moving that king again is a same-piece repeat; moving the castling rook next is not.

Unlike the earlier paired clock comparison, these context groups can contain different games. They are **unadjusted descriptive rates**. Queens-off is not a validated endgame classifier. Captures, checks, castling or repeating a piece are not intrinsically good/bad; an engine flag on the actual decision is required before presenting it as a review lead.

### 4. Exact recurring decision positions

Inputs: already parsed moves and existing canonical position keys. Include placement, side to move, castling and legal en-passant availability; ignore move counters. Aggregate account-to-move positions immediately before a recorded account decision, excluding the normal start position. Terminal positions without another decision remain available in the existing explorer, not this decision summary.

A repeated position has at least two distinct game IDs: this is the definition of recurrence, not a statistical evidence threshold. Count all occurrences separately. For continuation results use each game's **first** decision there, so choices partition games even when repetition occurs. Example: two games each reach a node twice → two games, four occurrences, at most one counted first choice per game.

Both supplied Four Knights move orders match. Alternative initial move sequences remain in the source games and full explorer; the compact panel displays the number of first-visit paths. Display up to three groups, ordered by distinct reviewed games containing flags, then distinct games, then canonical key. Suppress adjacent candidates with identical game-ID sets to avoid a long redundant sidebar. These are display choices, not a weighted weakness score or an exhaustive report. A historically successful continuation is not necessarily the best legal move.

### 5. Prior-date position familiarity

For a game g, let P(g) be its unique non-start account-decision positions. Let H(g) contain such positions from selected games on **strictly earlier dates**. Where earlier exposure and current decisions exist, `familiarity(g) = |P(g) ∩ H(g)| / |P(g)|`. Example: four unique decision positions, three previously recorded → 75%. Repeated visits within the game do not inflate the denominator or exposure.

All games on one date are evaluated against the same earlier-date history, then added together. This conservative choice avoids claiming an unknown ordering between games when only a date is reliable. First-date games and missing dates have no familiarity estimate. This measures coverage of the **filtered sample**, not lifetime familiarity, memorization or learning. Similar-looking positions that are not canonically equal do not match. No clustering model is implied.

### 6. Game-level association plots

One point per known-result game: y=0 loss, 0.5 draw, 1 win. Available x factors are recorded rating gap, prior-date familiarity, queen-move share, same-piece-repeat share (excluding the first account move), capture share, and game length in move pairs (`plies/2`, with halves permitted). Missing feature values are omitted and n is displayed. These are retrospectively observed features, not pre-game predictors.

Rank both x and y independently, using mean ranks for ties. Spearman rho is `sum((Rx−mean(Rx))*(Ry−mean(Ry))) / sqrt(sum((Rx−mean(Rx))²)*sum((Ry−mean(Ry))²))`. Return no value for fewer than two pairs or constant ranks. Example x=[1,1,2,3], y=[0,1,1,2] → ranks [1.5,1.5,3,4] and [1,2.5,2.5,4] → rho=5/6. The generic arithmetic example is not player data.

No p-values, multiple-comparison “discoveries,” significance cutoffs or causal claims. The Compare tab adds a descriptive line for numeric pairs only; see its methodology for the exact rules. A zero rank association does not prove independence. Repeated opponents/sessions, selected filters, sparse outcomes and survivorship matter. In particular game length and piece shares can be consequences of positions/results; their association does not justify shortening games or avoiding queen moves. Context is not opponent-adjusted merely because rating data are available.

Points remain at their exact coordinates, without fabricated jitter. Coincident points become one bubble with a count; the expandable list retains every plotted game. Keyboard and pointer activation replay actual games. This avoids losing access to overlapping observations.

### 7. Concise review prompts

The existing engine-selected examples now show their actual pre-move board. Context supplies a small question: compare legal replies to check; inspect a recapture; inspect the reply to a checking move; compare moving the same piece again with another move; or look for a forcing reply. These are authored review prompts, not engine-verified tactical explanations or unique-solution puzzles. The engine suggestion remains hidden until requested. No fixed win-rate improvement is claimed.

## Architecture and limits

`insight_patterns.py` prepares board facts and descriptive aggregations. SAN is replayed once per cached game; `_insight_facts` lives with the existing in-memory workspace. It is cheap derived data, rebuilt after cache eviction/restart. No PGN is parsed for these views, no engine is started by GET and no archive is downloaded. Canonical keys are reused; this is not a competing persisted position index.

`static/js/insight_patterns.js` renders bars, CSS boards and SVG data plots, called by the existing `insights.js`. All interactions use `review()` or `chooseOpening()`. The panel remains optional, independently hideable and placeable in either dock. No framework, charting dependency, database migration, production change or Phase 2 rewrite was introduced.

The broader causal/model-based research roadmap remains deferred. Existing weak early-queen/development/castling-delay rules were not restored.

Files added: `insight_patterns.py`, `static/js/insight_patterns.js`, `tests/test_insight_patterns.py`, `tests/test_insight_visuals.cjs`, `scripts/benchmark_patterns.py`, and this document. Integration edits: `insights.py`, `static/js/insights.js`, `static/css/insights.css`, `templates/_insights.html`, `templates/analysis_studio.html`, the existing Insights UI test, CI test list, README and prior methodology/verification links. Source PGNs, opening databases, engine adapter, legacy experiments and deployment configuration were left unchanged by this expansion.

## Verification and resource measurements

- **91 Python tests passed**, including 12 new pattern tests: tied ranks, cache reuse, black perspective, castling, promotion, en passant, strict chronology, Four Knights transposition, repeated occurrences, weighted quality, missing data and no engine/PGN work on report access.
- **8 new visual-data interaction tests passed**, using reports generated by the actual Python implementation: default non-clock view, opening selection, 64-square destination map/replay, black orientation, flag-count distinction, miniature/continuation replay, scatter/keyboard actions and review previews.
- Existing **13 Insights UI tests**, **16 board tests**, and evaluation/loading/progress suites passed. These cover stale-response protection and preserve current workspace interactions.
- A real local **Stockfish 18** batch through Flask completed, then the expanded report returned six piece groups and six context groups with correct account move totals. The Studio rendered HTTP 200 with one Insights panel and the new renderer included. Python/JavaScript syntax and whitespace checks passed.
- JavaScript tests use a DOM double; full browser pixel/responsive verification remains outstanding because the available headless browser crashes. Render/Docker production verification remains outstanding.

Reproduce the bounded benchmark with `python -B scripts/benchmark_patterns.py`. It generates seed-19 synthetic legal games of at most 80 plies, synthetic dates/ratings/outcomes and explicitly mocked review labels. It never uses user data or starts Stockfish. Cold reports clear cached board facts first; warm reports reuse them. Measurements below are local Python 3.9.6, with allocation tracing for cold reports only:

| Games | Cold report (traced) | Cached report | Peak additional allocations | JSON response |
|---:|---:|---:|---:|---:|
| 50 | 0.353 s | 0.020 s | 4.33 MiB | 115.3 KiB |
| 100 | 0.680 s | 0.049 s | 8.21 MiB | 174.7 KiB |
| 200 | 1.475 s | 0.121 s | 16.40 MiB | 276.5 KiB |

These exclude existing game/index memory, opening-book allocation, engine RSS, network and browser rendering. They do not establish that every collection fits Render Free's 512 MB. Existing ephemeral workspace and short-search limitations still apply.

### Same position, two decisions

The position notebook can pair two first visits to the same canonical position in different games by the account. Both decisions must have comparable completed engine reviews, different SAN moves and opposite flag labels. For example, if Bb5 was flagged in game A and d4 was unflagged in game B, the notebook links both boards immediately before those moves. An unreviewed d4 cannot qualify. This is a retrieval rule over the existing quick-review labels, not a new strength estimate. Clock time, repetition history and later play can differ. The pair is an exercise for comparison, not evidence that switching moves would have changed either game's result.
