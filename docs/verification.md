# Milestone verification — 12 November 2026

For the subsequent Personal Insights implementation and current regression counts, see [17 November verification](insights-verification.md). The results below remain the earlier milestone's snapshot.

## Outcome

The verified **local** Stockfish discovery failure is fixed. The installed compatible binary now resolves through a verified, ignored local path file, and real Flask evaluations succeeded. Production remains unverified: no Render logs/service access or Docker runtime were available. This is not a claim that Render Stockfish has been repaired.

The implementation adds FEN input, typed engine errors/diagnostics, visible engine status, a separate Render Free profile and bounded archive reads. It preserves the modular monolith, existing board model, progressive workspace state, canonical position index and account-perspective results. No dependencies, commits, pushes or deployments were made.

## Tests executed

| Check | Result / scope |
|---|---|
| `python -m unittest discover -s tests -q` | **61 passed**; deterministic temporary databases and mocked remote services/engines |
| `node tests/test_board_controls.cjs` | **15 passed**; actual workspace functions with small DOM/board doubles |
| Same board test with `CHESSIE_TEST_CHESS_JS=/tmp/chessie-chess-0.10.3.js` | **15 passed**; new FEN scenarios use the exact chess.js 0.10.3 version served by the existing page |
| `node tests/test_evaluation.cjs` | Passed: coalescing, stale responses, genuine cache, signed/zero mates, timeout recovery, unavailable state |
| `node tests/test_loading_ui.cjs` | Passed: username submission, immediate redirect, counters, failure/recovery, cancellation and expiry |
| `node tests/test_progress.cjs` | Passed: revisions, filters, completion/failure, state preservation and stale-response guards |
| Python AST parsing; Node syntax checks | Passed |
| `git diff --check` | Passed |
| Real local diagnostic, explicit path then saved-path discovery | Passed; Stockfish 18, real CP score/PV, successful health check and explicit shutdown |
| Real Flask `/validate-fen` → `/evaluate` → `/health/engine` | Passed for start position, checkmate and legal en passant; exact six-field FEN retained; same engine PID reused |
| `python scripts/benchmark.py` | Completed 50/100/200-game synthetic benchmarks; measurements in deployment document |
| Docker/Render integration | **Not executed locally**: Docker and production access unavailable; CI configuration added/updated, not claimed to have run |
| Browser visual/responsive inspection | **Not verified** in this environment; DOM/state tests and template rendering are not substitutes for a browser review |

FEN tests cover standard positions, Black to move, castling rights, en-passant targets with/without captures, promotion-ready positions, check/checkmate, missing/invalid kings and rights, malformed input and invalid counters. Client tests cover invalid-input preservation, rapid submissions, navigation superseding pending validation and exact original review/cursor/orientation restoration. Manual positions have no fabricated preceding history. History panels still show only actual matching records from the shared collection.

Engine tests distinguish discovery/permissions, OS startup failure, UCI timeout, evaluation timeout/crash, lock contention, malformed score serialization, invalid positions and HTTP errors. Health cannot report ready merely because `popen_uci` returned. Peak local engine RSS was 371.38 MiB; this is an explicit warning against claiming 512 MB compatibility from Hash size alone.

Existing tests cover Four Knights transpositions, legal en-passant normalization, castling/turn distinctions, counter-independent explorer identity, unique game/occurrence counts, account-colour results, all filters, opening/variation selection, loading/persistence/expiry and incremental-index consistency. The retained mean-length metric has a hand-checkable new regression: 3 and 8 plies average **5.5 plies**. Existing W/D/L tests check actual expected counts/percentages, including unknown results.

No statistical model was implemented, so no fitted-model or synthetic statistical-validation results are claimed. The future synthetic-data protocol is documented separately. No live Chess.com download was necessary for deterministic regression tests.

## Files changed in this milestone

Prior uncommitted work was retained; the entire Git diff includes earlier milestones too.

- Engine: `engine_analysis.py`, new `scripts/engine_diagnostic.py`, `app.py`; local-only `instance/stockfish-path.txt` is ignored and excluded from Docker.
- FEN/UI: `static/js/workspace.js`, `static/js/evaluation.js`, `static/css/workspace.css`, `templates/analysis_studio.html`, `templates/home.html`.
- Free resource bounds: `loading.py`, `workspace.py`, `Dockerfile`, new `render-free.yaml`, `.github/workflows/tests.yml`.
- Tests: `tests/test_engine.py`, `tests/test_board_controls.cjs`, `tests/test_loading.py`, `tests/test_workspace.py`, new `tests/test_fen.py`, new `tests/test_free_limits.py`.
- Documentation: `README.md`, `docs/research-review.md`, `docs/correlation-proposal.md`, `docs/engine-and-render.md`, this report.

The old paid `render.yaml` was not changed or applied: deleting/changing an existing disk-backed deployment could risk data loss. The new Free service is separately configured without a disk. No existing user data or tracked assets were deleted.

## UI changes and rationale

- A single compact FEN row below the board uses the existing `game` state. Backend python-chess validates first; the client refuses a position it cannot preserve exactly. Only the latest still-relevant submission can apply. A snapshot stores the prior context for Restore, not a competing live board.
- A manual-position label distinguishes supplied FENs from actual game reviews. No invented players, moves or opening identities are attached to a standalone FEN.
- Engine status is visible outside collapsed details, so loading/errors remain visible. Search configuration is in a tooltip; PV is under “Best line.” White score orientation is unchanged.
- Unsupported behavioural heuristics are removed from Studio presentation; mean length retains the explicit ply unit. Legacy formulas/API outputs remain unchanged for compatibility.
- Homepage retains the existing design/loading animation; its subtitle now describes implemented capabilities. Free-mode count options respect the server limit and a concise notice explains temporary storage.
- Existing independent panels, board navigation, filters and progressive refresh are retained. No correlation panel was added.

## Research and deliberately deferred work

[Metric review](research-review.md): verified reference library, retain/replace/reject decisions, assumptions, definitions and worked examples. Current thresholds are not defensible scientific findings. No new arbitrary behaviour or weighted player score was substituted.

[Correlation proposal](correlation-proposal.md): 13 ranked analytical directions, data/methods/visuals/evidence requirements/confounders/limitations/feasibility, panel design and separate experimental protocol. Association, prediction and causation remain distinct.

Phase 2 experiments, including `review_game.py` and unfinished move-classification work, were not edited or completed. Legacy `chessie.py`/`explorer.py` calculations and their compatibility paths remain. Known experimental absolute-CP/mate-conversion issues are documented rather than silently repaired.

## Remaining limitations / handoff

1. Obtain the exact production evidence listed in [engine diagnostics](engine-and-render.md#production-evidence-still-required) before claiming a Render root cause or fix.
2. Run the Linux image with a 512 MB / 0.1 CPU cap and realistic concurrent loading/evaluation; assess RSS beyond the Hash allocation. CI readiness alone is not a load test. No paid dependency is required or assumed.
3. Render Free cannot guarantee durable workspaces or background jobs. SQLite and checkpoints survive only while the filesystem does. Reload the account after instance loss; export/import or durable external storage would need a future decision.
4. Review the UI in an actual desktop/mobile browser. Existing external board/chess/chart/piece hosts remain dependencies.
5. Local Python 3.9.6 emitted urllib3's existing LibreSSL compatibility warning. Docker uses Python 3.12; local environment dependencies were not replaced.
6. Archive responses larger than the configured 8 MiB bound fail clearly, retaining previously committed games. Partial parsing of an oversized month is not implemented. Long games and concurrent workspace recovery can still challenge the memory target.
7. Advanced move-quality models, fingerprints, coaching and the correlation panel remain research proposals, not advertised capabilities.

Exact deployment environment, diagnostic commands and resource budget: [engine-and-render.md](engine-and-render.md). No production configuration was applied.
