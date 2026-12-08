# Personal Insights — implementation and verification

The subsequent [visual-pattern expansion](patterns-methodology.md) records the current 91 Python tests and 8 additional visual-data interaction checks. This document retains the earlier clock-panel verification snapshot.

17 November 2026. This continues the existing workspace; it does not replace the board, filters, opening report, engine adapter or position index.

## What the user sees

Open **Insights** in the Studio header. The optional panel can be hidden or placed in either existing dock. Existing panel visibility is retained. Its three views are:

1. **Results:** account-perspective outcomes and typical clock-derived pace by outcome.
2. **Time & errors:** quicker/slower decisions in two remaining-clock contexts. Compare one time control and player colour at a time.
3. **Try next:** at most three real decisions to replay before revealing the engine suggestion.

The focus is “the same habit in different circumstances,” not a universal player score. Bars show numeric values and sample sizes. Exclusions, approximate win uncertainty and methodology sit behind **Evidence & limits**. Opening the panel does not start Stockfish work. **Scan decisions** and **Review full selected games** are explicit and can be paused.

## Data flow and editing map

| Files | Responsibility / change |
|---|---|
| `clock_data.py` | Extract clock observations during existing PGN preparation; preserve missingness and unsupported controls |
| `workspace.py` | Attach timing metadata; update saved/cached derived details without rebuilding the position index |
| `insights.py` | Bounded review batches, account-perspective classifications, distinct-game summaries, paired comparisons and example selection |
| `storage.py` | Save `_timing` and `_insight` inside existing game JSON; no schema or infrastructure change |
| `app.py` | Shared-filter `GET /insights` and selected-game `POST /insights/analyse`; visible errors |
| `static/js/insights.js` | Panel rendering, request generation guards, review/pause/retry and existing-board replay |
| `static/css/insights.css`, `templates/_insights.html` | Scoped panel presentation; no replacement of existing styling |
| `static/js/workspace.js`, `templates/analysis_studio.html` | Panel registration, collection refresh hook and optional selected-ply argument to existing `review()` |
| `tests/test_insights.py`, `tests/test_insights_ui.cjs`, `tests/test_board_controls.cjs` | Analytical, storage, endpoint, asynchronous UI and replay regression tests |
| `.github/workflows/tests.yml` | Run the new offline JavaScript regression suite |
| `README.md`, research/verification documents | Usage, implementation status, definitions, sources and limitations |

The existing `select_games()` is the sole filter implementation. GET reads that collection and calculates descriptive summaries; it never starts engine evaluation. Legacy saved games missing timing metadata are parsed once and then saved. Newly retrieved games reuse their already parsed PGN.

POST reviews at most four account moves per batch through the existing serialized engine. A nonblocking review lock prevents concurrent game-review batches. SQLite commits the complete batch; a failure retains the previous checkpoint. Saved next-FEN/ply avoids replaying the whole game on every batch. A repeated completed request performs no new engine work. Game JSON retains the original PGN and source data.

Only complete, compatible-method and same-engine-version games enter pace/error comparisons. Browser generation checks reject old responses after selection changes or cancellation. Invalidation starts when filters are submitted, before the collection request finishes; a failed filter request reloads insights for the restored selection. Replay uses the existing board, move history and account orientation. No second board or independent filter state was added.

## Verification actually performed

| Check | Result |
|---|---|
| `.venv/bin/python -B -m unittest discover -s tests -q` | **79 passed**, including 18 Insights tests; 3.005 seconds locally |
| `node tests/test_insights_ui.cjs` | **13 passed**: hidden/no-work default, shared selection, deduped requests, stale results, batched review, pause, failure recovery, replay, no-flagged-decision state, panel isolation and filter-request success/failure races |
| `node tests/test_board_controls.cjs` | **16 passed**, including replay at the requested ply with one board update |
| Board tests with the page's exact chess.js 0.10.3 downloaded to a temporary path | **16 passed**; FEN scenarios exercise the real chess library |
| `node tests/test_evaluation.cjs` | Passed: coalescing, stale responses, cache, mates, timeout and unavailable state |
| `node tests/test_loading_ui.cjs` | Passed: submission, counters, recovery, cancellation and expiry |
| `node tests/test_progress.cjs` | Passed: progressive refresh, filters, failures and preserved board/review state |
| Python AST / Node syntax; `git diff --check` | Passed |
| Real local Stockfish 18 via Flask `/insights/analyse` | Passed: four account moves, complete eight-ply fixture, 2.58 seconds including startup |
| Real-review storage/cache recovery and repeated POST | Passed: saved results recovered after clearing the workspace cache; existing engine instance reused |
| Flask Studio template | HTTP 200; one Insights panel and its script included |

The actual engine smoke produced two unflagged and two negative-loss/search-inconsistent comparisons. The latter were excluded, as designed; they were not relabelled as improvements or mistakes. This is execution evidence, not validation of short-search analytical accuracy.

Follow-up regression: a delayed Insights response could render the previous selection while the collection's filter request was pending. The new test reproduced that failure before the correction. The fix clears and invalidates Insights at the actual `loadSummary()` boundary and refreshes it after rollback as well as success; all 13 panel tests now pass. No analytical definitions changed.

Analytical tests include hand-checkable increment arithmetic, first/missing-clock exclusions, black-to-move FEN, colour-correct CP loss, sourced label boundaries, mate separation, paired-context reversal, unequal game lengths, tied times, mixed engine versions and partial-review exclusion. The Wilson 2/4 example matches approximately [0.150, 0.850]; a seeded independent-binomial simulation checks implementation behaviour, not calibration on chess players.

## Measurements and resource limits

Local Python 3.9.6, warm opening trie, deterministic synthetic legal games from the existing benchmark generator (seed 19, at most 80 plies). Synthetic clock comments and mocked review rows exercise report construction without spending engine time. These are benchmark fixtures, never presented as player data.

| Games | Account moves | Preparation | Report construction | Report peak allocations | Serialized derived metadata |
|---:|---:|---:|---:|---:|---:|
| 50 | 1,995 | 0.889 s | 0.015 s | 1.38 MiB | 0.59 MiB |
| 100 | 3,995 | 1.826 s | 0.028 s | 2.66 MiB | 1.18 MiB |
| 200 | 7,950 | 3.712 s | 0.056 s | 5.35 MiB | 2.35 MiB |

Report peak allocations exclude the existing game/index objects, engine, opening book and total process RSS. Metadata size is JSON byte length, not in-memory object size. These measurements do not prove a 512-MB Render deployment fits. Local Stockfish 18 previously peaked around 371 MiB alone; Linux container measurements remain required.

Each review batch has at most eight 0.25-second/depth-18-ceiling evaluations. Actual depth varies. The existing engine lock still serializes exploratory evaluation; temporary busy responses are possible while reviewing. Board state and controls do not wait for this asynchronous review, but a visual latency benchmark has not been completed.

## Limitations and preserved work

- Full browser/responsive visual verification is outstanding. Installed headless Chrome exited with code 134 even for `about:blank`. DOM/API tests do not establish pixel layout or accessibility across browsers.
- Render logs, deployment and Linux Docker verification remain unavailable. No production success is claimed.
- The local environment emits the existing urllib3/LibreSSL warning. Python 3.12 remains the documented Docker/local parity target; no dependencies were changed for this feature.
- Clock deductions are not exact thinking time. Difficulty, move order, fatigue, opponent strength and selective review remain confounders. There is no causal conclusion or promised win-rate gain.
- Labels are a documented Lichess-style convention transferred to quick Stockfish results. They are provisional, not independently validated Chess.com labels. Search inconsistencies and missing data can bias the eligible sample.
- No fitted correlation coefficient, opponent-adjusted regression, phase classifier, calibrated human win probability, ML model or automated tactical puzzle generator is implemented. The research roadmap distinguishes these from the delivered descriptive slice.
- Review requests are browser-driven. Closing the page stops later batches; an in-flight batch may still finish safely. Saved progress survives only while the workspace/SQLite file survives. Render Free storage remains ephemeral.
- Existing unrelated changes, data, opening calculations and Phase 2 experiments were preserved. This feature did not alter `review_game.py`, `chessie.py`, `explorer.py`, `position_tree.py` or the engine adapter. No new dependency, commit, push or deployment was made.

See [definitions, worked examples and verified references](insights-methodology.md) and the [broader research roadmap](correlation-proposal.md).
