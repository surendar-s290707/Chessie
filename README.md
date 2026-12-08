# Chessie

Chessie turns a Chess.com player's public standard-chess games into an opening report and an interactive position explorer. It uses Python, Flask, Requests, python-chess and plain JavaScript, with Chart.js for opening distributions.

[Final project report, verification and roadmap](docs/final-project-report.md)

## What works

- One Analysis Studio with selectable panels, opening families/variations, game review and position history.
- Shared filters for game limit, time class, player colour, rated status, result, opponents, PGN ECO code, dates/year and ordering.
- Transposition-aware positions: piece placement, side to move, castling rights and **legal** en-passant availability. Move counters do not split explorer nodes. Different paths and opening labels are retained.
- Distinct-game continuation counts and W/D/L from the analysed player's perspective; occurrences are reported separately.
- Keyboard and on-screen navigation, promotion, board orientation and both players' supplied ratings.
- One managed Stockfish process for quick position evaluations and a principal variation.
- Progressive loading: the Studio opens immediately; completed batches become usable while older games load. Pause, resume, retry and refresh preserve committed games.
- SQLite checkpoints and a bounded memory cache. On Render Free this storage is temporary and is lost when the instance is replaced.
- Manual FEN input with legal-position validation, synchronized evaluation and restore-to-game controls.
- Optional visual Personal Insights: result patterns, piece destinations, recurring positions, game-level associations, opt-in quick engine review and real decisions to replay.

## Run locally

Use Python 3.12 for parity with the Docker image. Create your own virtual environment and install the listed dependencies:

```sh
git clone https://github.com/surendar-s290707/Chessie.git
cd Chessie
python3 -m venv ../chessie-env
source ../chessie-env/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows, use `py -3.12 -m venv ../chessie-env` and run `../chessie-env/Scripts/python.exe` in place of `python` for installation and startup. The external environment avoids inheriting machine-specific files in older checkouts. To enable engine features, install Stockfish for your machine and run `python scripts/engine_diagnostic.py --engine "/path/to/stockfish" --save-local` with that environment.

Open `http://127.0.0.1:5001`. Internet access is needed for Chess.com downloads and the Studio’s CDN-hosted JavaScript. Without a working Stockfish executable, game exploration still works and evaluation displays an unavailable state. `review_game.py` is an independent experiment; do not import it into the application.

The local database defaults to `instance/chessie.sqlite3`. Never put it or `.env` in Git. Set `CHESSIE_DB_PATH` to choose another location. No Chess.com password is required.

## Loading, filters and recovery

Homepage **Advanced search** counts valid, distinct matches towards the target. Select Rapid and 1,000 games locally to search successive archives until 1,000 rapid games are loaded or the archives run out. The Free profile caps requests at 200. Homepage date order chooses which end of the archives to start from. Studio filters and sorting operate on the resulting collection. Resuming a job preserves its original search criteria.

The default batch size is 50 archive records. Invalid records or duplicates can make a batch contain fewer than 50 valid games. Monthly archives are downloaded as whole responses, so downloaded records can exceed the requested count. Counters distinguish downloaded archive records, retrieved PGNs, processed PGNs, valid games, unreadable games, duplicates and other exclusions. There are no simulated progress percentages.

Increasing the game limit exposes **Load more games** in the header's progress details when loading is idle. Other filter changes cause no archive downloads. The Free profile permits one loading job; the local default permits two. Each run has a 30-minute limit and can be resumed. The most recently downloaded archive remainder is checkpointed along with batch results; an interrupted download itself may need to be repeated.

Workspaces expire after **24 hours without meaningful activity**, or **72 hours total**. Progress polling alone does not keep them alive. Active loading jobs have renewable leases that protect their work from cleanup. Expired workspaces and their dependent rows are removed when a new workspace is created. In-memory cache eviction does not remove saved games.

If the database filesystem survives a worker restart, saved games recover on access; a job that was running is shown as paused and can be resumed. Completed games are not downloaded or PGN-parsed again. Index inputs are reconstructed by replaying saved SAN. A batch interrupted before its transaction commits is retried from its last checkpoint. Panel placement and board/review state are saved in the browser session, while filters also travel in the URL. Keep the workspace URL to return to it; it is a bearer link, not an authenticated user account.

## Database and game review

Open **Database** to search selected games by a question, move sequence, exact position or game similarity. A local Ollama interpreter is optional. Game review shows book evidence immediately, then quick Stockfish labels for both players. See the [guide, matcher measurements and research reading list](docs/database-and-opening-review.md).

## Personal Insights

Open **Insights** in the Studio header or enable **Personal Insights** in the panel selector. It starts hidden and can use either existing side dock. All workspace filters and the selected opening apply. There is no separate Insights filter. Mixed colours and clocks are pooled and disclosed; narrow them using the universal Filters when needed:

- **Patterns:** Chess DNA profiles, monthly performance, recurring decision contexts and experimental game-style clusters. Opening, opponent and clock views remain available in the selector.
- **Pieces:** piece activity and destination heatmaps, with separate engine-reviewed error counts and rates.
- **Positions:** repeated or flagged decision boards, distinct games, first-visit results and a dated trail of choices to replay. **Same position, two decisions** lets you revisit a flagged move and a different unflagged move you played from the same board in another reviewed game.
- **Strategy:** study 29 positional concepts on a highlighted board from your own games. Each term gives the board test or study question and links to the actual move. [Definitions and sampling](docs/strategy.md).
- **Game phases:** choose Opening, Middlegame or Endgame and a term to find matching positions in the filtered games. Strategy now also scans every account move. Pick a game or occurrence to replay the exact ply.
- **Behaviour:** inspect clock observations, previously seen positions, legal choices and game sequences. Psychological concepts are reflection prompts. These views open automatically without starting Stockfish.
- **Compare:** start with position results to compare your W/D/L with and without a selected structure, including a comparison within common colour and time-control groups. Under **Two variables**, choose X and Y from 15 game-level parameters; clickable scatter plot, Pearson r, Spearman ρ and a descriptive regression line/R² for eligible numeric pairs. Missing pairs and sample size stay visible.
- **Study lab (beta)** searches earlier games for supported combinations of personal habits and checks one finding against later dates. Inspect both denominators, replay the games, or browse book moves and saved engine labels. [Method and limitations](docs/evidence-study.md).
- **Try next:** inspect actual decisions, record a candidate, reveal the engine suggestion and mark reviewed for this page session. This is self-review, not automatic puzzle grading.

Compare also offers local-average and experimental quadratic curves with later-game errors against linear and mean baselines. A low correlation remains visible. See [player intelligence definitions, experimental assumptions and research](docs/player-intelligence.md). These initial learning experiments are not calibrated predictors or causal explanations.

Methods draw on the supplied BAMAT207 statistics syllabus: conditional frequencies, descriptive graphics, Pearson/tied-rank Spearman association and simple least-squares regression. Familiarity uses strictly earlier dates in the selected sample; it is not a lifetime-memory measure. Counts and associations are not proof that a habit causes wins. See [pattern definitions](docs/patterns-methodology.md) and [comparison formulas, exclusions and worked examples](docs/relationships-methodology.md).

Choose **Scan decisions** to examine up to three account moves per game across up to eight games spread through the selected dates. A second pass covers additional games. **Review full selected games** runs complete reviews until finished or paused. Sampled positions feed the destination map, notebook and practice. The notebook displays actual White-perspective evaluations, and mate events are identified separately. See [sampling, Compare models and worked examples](docs/insights-methodology.md#decision-sampling-and-compare). Opening the panel alone does not start engine analysis. Pause, retry or reopen to continue saved work. Only fully reviewed games enter the clock/error comparison. Closing the page stops further requests; a batch already running can finish. These checkpoints survive only as long as the workspace storage does.

Clock comments are required for timing insights; unsupported controls and missing observations remain explicitly missing. Labels follow a documented Lichess-style convention applied to quick engine searches. They are provisional review leads, not calibrated Chess.com accuracy or proven reasons for losses. See [methodology and references](docs/insights-methodology.md) and [verification](docs/insights-verification.md).

Hosting review: [current alternatives and resource trade-offs](docs/hosting-options.md). Railway Hobby is the managed candidate if a paid budget is acceptable; Oracle Always Free is conditional on capacity and VM maintenance. No provider migration or production configuration change has been made.

## Stockfish settings and health

`STOCKFISH_PATH` must identify an executable compatible with the host OS/architecture. Local development also supports the verified path saved by the diagnostic command in ignored `instance/stockfish-path.txt`; otherwise discovery uses PATH. Render ignores the local path file. See [engine diagnostics](docs/engine-and-render.md).

Exploratory evaluations use **0.25 seconds with a depth ceiling of 18**, **one engine thread**, and **16 MB hash by default**. These are limits, not a promise to reach depth 18. Scores are always from White's perspective; centipawns and signed mate distances are separate. The advantage bar is a display scale, not a win probability. Engine requests use the full FEN, including clocks, but do not supply the played repetition history. This is not deep analysis or full-game accuracy scoring.

One process and one lock serialize UCI requests. There are bounded Python/browser caches, client request timeouts and protection against stale responses. Errors are logged on the server and surfaced in the interface.

- `GET /healthz`: writable SQLite storage and engine readiness; returns 503 if either fails.
- `GET /health/engine`: a basic evaluation using the managed engine. Successful readiness is reused for up to 30 seconds; checks do not create a new engine per request.

## Render Free deployment

The target is a **Render Free Docker Web Service**, one instance, one Gunicorn worker, four request threads, **no persistent disk**. Use `render-free.yaml`, or the [exact dashboard/environment instructions and capped Docker verification](docs/engine-and-render.md). Do not apply the legacy `render.yaml`: it is retained to avoid inadvertently removing a previously configured paid disk. No deployment has been performed.

Free services have 512 MB RAM, a fractional CPU, cold starts and an ephemeral filesystem. Local SQLite and in-process jobs are **not durable on Free**. Refresh/resume works only while the instance's data survives; otherwise re-enter the account to reload games. Neither a paid dependency nor an external database has been added. See [official Free limits](https://render.com/docs/free).

The Free profile limits loading to 200 games, one cached workspace, one background loader, batches of 50 and an 8 MiB decoded archive payload. It uses `/usr/games/stockfish` installed inside the Linux Docker image. The Docker build checks actual UCI evaluation through the production adapter. Engine version and total memory must be verified, not inferred from Hash size: local Stockfish 18 alone peaked at about 371 MiB despite Hash=16. Linux Docker/resource verification remains outstanding because Docker is unavailable in the development environment.

## Code map

| File | Responsibility |
|---|---|
| `app.py` | Flask routes, validation and health endpoints |
| `loading.py` | Bounded loader threads, real counters, pause/resume and checkpoints |
| `storage.py` | Three SQLite tables, transactions, expiry and cleanup |
| `workspace.py` | Parse/restore games, shared filtering, summaries and history |
| `position_tree.py` | Canonical identity and incremental position index |
| `chessie.py`, `openings.py` | Existing opening classification and report calculations |
| `engine_analysis.py` | Managed UCI engine, caching and readiness |
| `clock_data.py` | Clock extraction and conservative missing-data handling |
| `insights.py` | Bounded engine-review checkpoints and descriptive comparisons |
| `insight_patterns.py` | Cached board facts, piece/context patterns, chronological familiarity and rank association |
| `static/js/workspace.js` | Board, filters, panels and review state |
| `static/js/insights.js`, `templates/_insights.html` | Optional results, time/errors and replay panel |
| `static/js/insight_patterns.js` | Compact heatmaps, position miniatures, result bars and SVG scatter plots |
| `static/js/progress.js` | Compact Studio loading progress and revision refresh |
| `static/js/evaluation.js` | Evaluation bar and stale-response protection |
| `templates/base.html` | Shared document head and SVG favicon |

The older direct analysis path (`chessie.py` → `explorer.py` / legacy `build_position_tree`) remains for compatibility and metric comparison tests. Studio uses the shared parsed collection and canonical index. `review_game.py` and unfinished move-classification work remain separate experiments.

## Tests and measurements

See [current verification and known limitations](docs/verification.md).

```sh
python -B -m unittest discover -s tests -v
node tests/test_board_controls.cjs
node tests/test_evaluation.cjs
node tests/test_loading_ui.cjs
node tests/test_progress.cjs
node tests/test_insights_ui.cjs
node tests/test_insight_visuals.cjs
node tests/test_relationships.cjs
python -B scripts/benchmark.py
python -B scripts/benchmark_patterns.py
```

Tests use temporary databases and deterministic game fixtures, with mocked Chess.com requests and engines. They do not require a production Stockfish installation. The GitHub Actions workflow also builds the Linux image and probes its readiness under Free-sized resource limits and ephemeral storage; that integration check does require Docker and package-download access.

The benchmark uses seeded **synthetic legal games**, not player analysis data. It reports parsing/preparation/index times, incremental memory allocations and SQLite write/read/duplicate/cleanup times for 50, 100 and 200 games. It excludes network latency, shared opening-book allocation, total process RSS and engine memory. Loading logs include actual batch processing durations. Production access logs omit URLs to avoid recording bearer workspace tokens. Measure real deployment resource usage before changing the service plan.

Initial local measurements (macOS, Python 3.9.6; synthetic 80-ply maximum games, warm opening trie):

| Games | Preparation | Index | Retained allocations | SQLite write / read |
|---:|---:|---:|---:|---:|
| 50 | 0.85 s | 12 ms | 6.13 MiB | 4.6 / 1.2 ms |
| 100 | 1.90 s | 14 ms | 11.23 MiB | 6.1 / 1.7 ms |
| 200 | 3.39 s | 27 ms | 22.12 MiB | 7.5 / 3.0 ms |

These results are not a Render capacity guarantee. The Linux image uses Python 3.12 and must be measured separately.

## Current limitations and experiments

- Opening classification uses named legal book positions, including transpositions. Exact recorded book lines remain separate. Independent expert-label validation is still outstanding.
- Unsupported early queen, development, castling and early-loss labels are removed from the Studio. Legacy API calculations remain unchanged for compatibility; see the [metric audit and verified references](docs/research-review.md).
- The [correlation research roadmap](docs/correlation-proposal.md) extends beyond the implemented descriptive Insights panel. Opponent-adjusted models, phase models, ML and causal coaching claims remain unimplemented.
- Deep whole-game analysis, validated Chess.com blunder labels, player fingerprints and generated tactical exercises remain unavailable. The panel's quick review labels and replay prompts do not establish those capabilities.
- Browser board/chess/chart libraries and piece images still rely on their existing external hosts.
- Memory use varies with game length and position diversity. The memory cache defaults to two workspaces (`WORKSPACE_CACHE_SIZE`); evicted workspaces remain recoverable only while SQLite survives. Free caps this to one cached workspace and 200 games; this is not a guarantee that every PGN collection fits 512 MB.
- There is no login/account system, cross-device UI-state sync or distributed job queue.
- `game.pgn` contains identifiable game metadata and remains untouched pending a separate decision about its public inclusion.

Git ignore rules do not untrack already committed files. To remove the existing environment and Finder metadata from Git while retaining local files:

```sh
git rm -r --cached -- .venv .DS_Store static/.DS_Store
```

Review the staged changes before any separately approved commit. Do not delete the local environment or game data.
