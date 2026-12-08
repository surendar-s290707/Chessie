# Chessie | Final project report

**22 November 2026 · Local working tree on main, based on ab4487f · Software, chess methodology and release assessment**

**Subsequent milestone.** Homepage archive search, opening classification, two-sided move review and the Database panel have since changed. The [database and opening-review supplement](database-and-opening-review.md) records their current behavior, measurements and reading list. The verification below describes the original report snapshot.

## 1. Executive finding

Chessie lets a player follow a question from a personal statistic all the way to the moves behind it. A player can select an opening, explore a position reached through several move orders, see the actual opponents and results, and replay a decision with Stockfish. The experimental Study lab adds a second route into the same board. It searches earlier games for a habit worth examining and checks that one finding against later games.

**Current verdict.** The working tree supports a credible local demonstration of chess software engineering and exploratory data science. Local regression tests and a real Stockfish evaluation passed. A fresh clone of the current committed revision omits substantial implementation. Linux deployment under load and lasting coaching benefit remain unverified. The most valuable next investment is a reproducible release and prospective validation of one coaching workflow.

| Product question | What Chessie can answer today | Evidence still needed |
|---|---|---|
| Where does my repertoire lead? | Opening-family W/D/L, exact recorded paths and continuations by distinct game | More reliable family labels for short book matches |
| Have I faced this exact position? | Prior games, side to move, legal rights, alternative paths and played replies | Similar positions with a different pawn or piece arrangement need a separate similarity model |
| What might be worth practising? | A saved engine disagreement, recurring decision, structural cue or later-game habit comparison with replay | Coach validation, deeper-search agreement and evidence that practice transfers |
| What caused my losses? | The app can locate positions, clock readings, outcomes and associations | Opponent strength, existing advantage, selection and game length complicate attribution. An intervention needs prospective evaluation. |

## 2. The player's workflow

1. Enter a public Chess.com username and choose a game target. The Studio can open while its first batch loads. Header counters show the work actually completed.
2. Use the universal filters for game count, time class, account colour, rated status, verdict and available termination reasons, opponents, PGN ECO, year/date range and order. An opening family or variation further narrows the workspace. Filter changes reuse the loaded collection. Oldest-first sorts the recent sample already retrieved.
3. Use the left opening distribution and expandable breakdown to choose a repertoire branch. Navigate the board by move, arrow keys or buttons. Move Explorer displays played continuations and account-perspective W/D/L. Both White and Black perspective refer to the analysed player's colour.
4. Open a previous game beneath the board to see the supplied usernames, ratings, result and original link. Review orients the board to the account's side. A manually supplied FEN can be validated, analysed and restored to the original context.
5. Open Personal Insights when studying patterns. Panels are independently selectable, with side placement where supported. Game History sits beneath the board. Session state, URL filters and workspace records have different lifetimes.

## 3. Architecture and data lifecycle

Chessie is a Flask modular monolith with one SQLite database, a bounded background loader and one managed UCI engine. Core dependencies are Flask 3.1.3, Requests 2.32.5, python-chess 1.999 with chess 1.11.2, and Gunicorn 23.0.0. The browser uses Jinja-rendered pages, plain JavaScript, chessboard.js, chess.js, jQuery and Chart.js. Some browser libraries and imagery depend on external hosts. There is no separate ML service or distributed job queue.

```mermaid
flowchart TD
    A["Chess.com monthly archives"] --> B["Load and parse a batch"]
    B --> C["SQLite games and job checkpoint"]
    B --> D["Canonical position index"]
    C --> E["Shared filtered games"]
    D --> F["Position history and continuations"]
    E --> F
    E --> G["Opening report and Insights"]
    F --> H["Studio board and review"]
    G --> H
    H --> I["Quick Stockfish evaluation"]
    I --> H
```

| Responsibility | Implementation and maintenance entry point |
|---|---|
| HTTP and presentation | [Flask routes](../app.py), [Studio template](../templates/analysis_studio.html), [Insights panel](../templates/_insights.html), [workspace controls](../static/js/workspace.js) |
| Retrieval, state and recovery | [Archive loader](../loading.py), [SQLite operations](../storage.py), [parsing, filters and workspace summaries](../workspace.py) |
| Chess rules and openings | [Canonical explorer](../position_tree.py), [book matching](../openings.py), [existing opening analysis](../chessie.py), bundled A–E TSV opening files |
| Individual decisions | [UCI process and cache](../engine_analysis.py), [browser evaluation](../static/js/evaluation.js), [clock extraction](../clock_data.py), [review checkpoints and summaries](../insights.py) |
| Player-level analysis | [Board facts and feature vectors](../insight_patterns.py), [profiles and clusters](../player_intelligence.py), [strategy](../strategy.py), [topic evidence](../concepts.py), [beta search and move finder](../evidence_study.py) |
| Tests and operations | [Tests](../tests/), [diagnostics and benchmarks](../scripts/), [CI](../.github/workflows/tests.yml), [Docker image](../Dockerfile), [Free service configuration](../render-free.yaml) |

**Storage.** SQLite holds workspace metadata, game records and job checkpoints. Game identity prefers a source UUID, then URL, then PGN text, and hashes that identity. A uniqueness constraint prevents a retry from inserting the same identity twice. Source records without stable identifiers can evade deduplication if their text changes. A transaction publishes each batch. Cached indexes can be evicted and reconstructed by replaying saved SAN. Previously committed PGNs survive a later batch failure if the database survives.

**Loading and expiry.** The default batch is 50 archive records. Unreadable or duplicate records can reduce the valid count. Downloaded archive records, processed PGNs and valid games measure different stages. A whole monthly response can exceed the target or the configured archive-size limit. Pause/resume continues from a checkpoint. Active job leases protect loading work. The default idle expiry is 24 hours and the maximum lifetime is 72 hours. Progress polling alone does not prolong a workspace. Cleanup on workspace creation and expiry checks on access have different purposes.

**API map.** The Studio uses lightweight HTTP and polling. The workspace token identifies the collection.

| Routes | Use |
|---|---|
| `GET /`, `POST /load`, `GET /studio`, `GET /analyze` | Landing, progressive job creation, Studio and alternate entry |
| `GET/POST/DELETE /load/<token>` | Progress, resume/extend or pause |
| `GET /workspace-data`, `POST /position`, `GET /game` | Shared filtered summary, position lookup and recorded game |
| `POST /validate-fen`, `POST /evaluate` | Six-field FEN validation and quick engine evaluation |
| `GET /insights`, `GET /insights/concepts`, `GET /insights/moves` | Descriptive report including the study, concept occurrences and paged move evidence |
| `POST /insights/analyse` | An explicit, resumable sample or full-game review |
| `GET /healthz`, `GET /health/engine` | Readiness and cached real-evaluation health check |

## 4. Chess correctness and classification

**A position is different from its history.** The explorer uses piece placement, side to move, castling rights and a legally capturable en-passant square. It excludes both move counters. For example, 1.e4 e5 2.Nf3 Nc6 3.Nc3 Nf6 and 1.Nf3 Nf6 2.Nc3 Nc6 3.e4 e5 converge at one node. Each original path remains replayable. Revisiting the node three times in one game gives three occurrences and one contributing game. Outgoing counts use distinct games for each move. One game can play different moves on different visits. Summing the rows can therefore exceed the number of games at the node. This four-field key cannot decide a repetition or fifty-move claim from history. [Position index](../position_tree.py) · [python-chess rules](https://python-chess.readthedocs.io/en/latest/core.html)

**Opening names have different provenance.** The opening report ranks normalised prefixes by matched depth and then fraction of the book line matched. Incomplete lines remain eligible and tied candidates depend on book order. Exact book labels along a recorded path and the ECO header supplied with a PGN answer different questions. A transposition can legitimately keep several opening names. A departure from this book is interesting for study, but cannot establish a worldwide novelty.

**FEN and engine.** Manual input preserves the six FEN fields through validation and uses the existing board. Historical games can be matched to the canonical position while the standalone FEN supplies no past moves. Evaluation uses a full FEN, reports White-perspective centipawns or a separate signed mate result, and exposes the principal variation. Bounds are 0.25 seconds and depth 18, with one engine thread and 16 MB hash by default. Actual search depth varies. The single locked engine, caches and stale-response checks protect interactive navigation. The bar's scale differs from a calibrated player win probability.

**Review quality.** For finite scores compare the evaluation before and after from the mover's perspective. A drop from +80 to +20 costs 60 cp. If Black's position changes from White −80 to White −20, Black also loses 60 cp. Forced decisions, mate transitions and search inconsistencies receive separate treatment. The existing review convention transforms cp with tanh(0.00368208 × cp / 2) and labels downward changes of at least 0.1, 0.2 or 0.3 as inaccuracy, mistake or blunder. These provisional thresholds come from a Lichess convention. They do not estimate this player's future win rate. Sampling selects up to three decisions in each of up to eight games per pass. Only complete compatible full reviews enter game-level quality comparisons. [Formulas, examples and sources](insights-methodology.md)

## 5. Personal Insights and statistical learning

| View | What the player sees | Main caveat |
|---|---|---|
| Patterns / Chess DNA | Medians and middle-half ranges for activity, familiarity, time and covered quality measures. Monthly score, repeated contexts and two experimental clusters of games | Features depend on the selected sample. Cluster separation does not establish a skill level or stable playing personality. |
| Pieces | Activity and destination heatmaps. Reviewed flagged destinations have eligible-move denominators | A heavily used square can accumulate many flags despite a low flag rate. Missing reviews supply no quality evidence. |
| Positions | Repeated canonical decisions, distinct games, actual alternatives, date trail and replay | Rare positions have few comparable decisions. A better result in a different game says little about the objective value of its move. |
| Strategy and Game phases | 29 strategy topics, 16 opening, 20 middlegame and 16 endgame entries with actual occurrences or study prompts | Section names group chess concepts. The implementation does not assign a validated phase boundary to every move. |
| Behaviour | 14 entries covering clocks, familiarity, branching and situations for reflection | A PGN cannot reveal candidate moves considered, confidence, intent, fatigue or tilt. |
| Compare | 15 game-level axes, clickable scatter points, ranked and linear associations, result bands, local and quadratic fits where eligible, and chronological error comparisons | A low coefficient can be the right answer. Nonlinear patterns require later-game checks. Rating differences have algebraic links to rating inputs. |
| Try next | Replay an actual decision, propose a candidate and inspect saved engine guidance or contrasting recorded choices | A replay prompt has no proof of a unique solution. Session completion gives no evidence of later improvement. |
| Study lab | One habit comparison selected on earlier games and checked on later dates, with replay and an optional move finder | An exploratory observation. Repeated filtering, opponent differences and prior board advantage can affect it. |

**How to interpret the numbers.** Win rate divides wins by known outcomes. Game score gives a draw half credit. Two wins, one draw and one loss produce 50% wins and 62.5% score. Clock deductions use the previous eligible same-player reading plus increment minus the new reading. Missing clocks and unsupported controls stay missing. Clock comparisons can compare quicker and slower decisions within the same game and give each contributing game equal weight. Familiarity uses exact positions observed on strictly earlier dates in the selected collection. A game can be familiar in one filter scope and unseen in another.

**What the learning component does.** Game-style clustering standardises queen-move, same-piece-repeat and capture shares and fits two groups. The app provides profiles, outcomes and a silhouette summary. Compare includes ordinary least squares, rank correlation, a local mean and an optional quadratic curve. Later-date error versus simple baselines is more informative than an impressive in-sample curve. A player-aware calibrated forecast, latent psychological profile and automatically validated universal score remain future research. [Player intelligence](player-intelligence.md) · [Compare](relationships-methodology.md)

**Legacy measures.** The old report still calculates queen activity in the first six account turns, development delay from fewer than three knight/bishop SAN moves in eight turns, castling delay from no matching castle in ten turns, and an early-loss shortcut. Moving one knight three times can satisfy that development count. A short win may end before castling is sensible. The main Studio withdraws those weakness labels. The newer opening chapter can show an observable queen departure while original minor pieces remain at home. Its purpose is replay. The standalone review experiment uses an absolute evaluation difference and a large mate substitution. Preserve legacy callers while moving users toward the documented review path. [Legacy audit and research bibliography](research-review.md)

## 6. A worked study on saved chess data

**Selection and provenance.** This audit read the largest saved collection in the local database. It used all 1,000 distinct games in that collection with known results and dates. No account name, token, raw PGN or opponent identifier is included here. The search covered combinations of measured habits within account-colour and time-control groups. It examined 23,205 eligible earlier contrasts, froze one and inspected that contrast on later dates. A comparison with or without a feature is possible only where both sides have data.

The selected habit was the fraction of the player's moves that gave check, in White five-minute games where at least one queen remained on the board at every recorded account decision. The earlier median cutoff was approximately 4.44% of account moves. The outcome is the player's game score.

| Period and measurement | Above cutoff | At or below cutoff | Observed score difference |
|---|---:|---:|---:|
| Earlier discovery games | 33W, 0D, 4L · 89.2% | 13W, 0D, 36L · 26.5% | +62.7 pp |
| Later games, from 15 September 2026 | 18W, 0D, 5L · 78.3% | 5W, 0D, 13L · 27.8% | +50.5 pp |
| Same later games, final account turn removed from check share | 15W, 0D, 5L · 75.0% | 8W, 0D, 13L · 38.1% | +36.9 pp |

The two groups re-form when the final turn is removed. The same 41 later games remain eligible. Existing attacking advantages can produce both checking moves and wins, and the end-of-game sensitivity check shows that the measurement itself matters. **A reasonable practice question is “What is the strongest reply to my check, and what quiet move also deserves calculation?”** The observed score gap would be a misleading estimate of the improvement from checking more often.

The same collection supplied 2,201 exact-prefix account book moves. Its saved compatible evidence produced zero engine-labelled finder results. The absence of saved reviews gives no information about the number of mistakes in those games. On this machine the read-only reconstruction and feature preparation took about 6.3 seconds. The combination search and sensitivity calculation then took about 0.11 seconds. This is one warm-machine workload, not a service latency target. [Search, uncertainty, sources and label definitions](evidence-study.md)

## 7. Verification and performance

| Check on the working tree | Result and scope |
|---|---|
| Python regression suite | 129 tests passed. Includes position identity, player perspective, filters, FEN, SQLite recovery, incremental loading, engine failures, clock data, concepts, evidence search, move labels and endpoint scope. Most external behavior uses deterministic fixtures. |
| JavaScript regression suites | All seven Node suites passed. They exercise shared board/navigation state, evaluation responses, loading, progress, insights, visual calculations and relationships. DOM doubles cover stale move-finder results and replay before/after the exact ply. |
| Native engine | The local ARM64 Mac returned a real Stockfish 18 evaluation and healthy response. A fresh diagnostic including startup and readiness took about 1.54 s and reported 371.86 MiB peak child RSS. Engine Hash is only one component of memory use. |
| Studio-to-engine integration | A temporary SQLite workspace with a four-ply Fool’s Mate fixture completed a real Stockfish 18 review through Flask. The move finder returned two book moves and one mistake under that search. The Studio served the beta script and tab. Mate events remain separate from finite-score blunders. |
| Statistical controls | Deterministic tests cover repeated, reversed and unsupported later effects, same-date boundaries, duplicates, missing data and multifactor intersections. In 100 seeded null datasets, 0 received the strongest label and 20 repeated direction weakly. No measured false-positive guarantee for personal games follows. |
| Deployment and field evidence | No live Render verification, Linux Docker run, fresh-clone multi-OS test or longitudinal training trial was performed for this report. A headless Chrome attempt produced no rendered DOM. Live Chess.com availability and full desktop/mobile visual behavior remain unverified. The local Python runtime also reported an existing urllib3/LibreSSL warning. |

**Local ingestion benchmark.** Seeded synthetic legal games, up to 80 plies, warm book. Preparation includes parsing work. Retained allocations come from the Python measurement and exclude the complete service, SQLite process overhead and Stockfish. These timings should not be added to the real-data study timings above.

| Games | Positions | PGN parse | Prepare | Index | Retained allocations | SQLite write / read |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 3,956 | 69 ms | 1.12 s | 9.9 ms | 7.06 MiB | 8.7 / 4.0 ms |
| 100 | 7,899 | 130 ms | 1.72 s | 13.9 ms | 13.10 MiB | 12.8 / 7.3 ms |
| 200 | 15,667 | 265 ms | 3.27 s | 21.0 ms | 25.94 MiB | 29.6 / 32.5 ms |

Preparation dominated incremental indexing in these runs. Before replacing SQLite or adding services, measure long-game parsing, optional Insights payload size, simultaneous review/loading and process-level RSS on the target hardware. Full report generation also computes legacy cohort summaries. Repeated paginated move searches currently rescan the selected records.

## 8. Local operation, deployment and release risks

From the **complete working tree** use a fresh external virtual environment. The pinned runtime requirements work independently of the historically tracked environment. Python 3.12 matches the image. Local verification here used Python 3.9.6 and Node 24.

```sh
python3 -m venv ../chessie-env
source ../chessie-env/bin/activate
python -m pip install -r requirements.txt
python scripts/engine_diagnostic.py --engine /absolute/path/to/stockfish --save-local
python app.py
```

Open `http://127.0.0.1:5001`. Stockfish is optional for archive exploration. An engine-enabled install needs an executable matching the host OS and CPU. The adapter checks explicit environment configuration, the verified local setting where supported, and PATH. The reproduced local historical issue was executable discovery. The real production cause would require build output, runtime error code/stage, logs/exit status, engine probe and memory events from the failing instance.

| Release concern | Effect | Required next action |
|---|---|---|
| Working tree differs substantially from main | A clone at ab4487f misses essential backend, UI, tests and configuration | Review the intended release manifest and run a clean-checkout smoke test after an authorised release. |
| Render Free is ephemeral | Workspace recovery needs the SQLite file to survive. Background loading cannot be assumed to continue during sleep. | Use local hosting for full-fidelity use. For a disposable preview choose the Free blueprint explicitly and show expiry. Consider user-controlled export/import if durable continuity becomes essential. |
| Linux engine and resource ceiling | One local engine used ~372 MiB before adding the rest of the application. Linux binary, network files and resource behavior may differ. | Rehearse the full Linux image at 512 MB / 0.1 CPU with concurrent loading, evaluation and Insights. Capture readiness, peak RSS, failure stages and recovery. |
| Tokens and distribution hygiene | A workspace URL grants access to its games. The tracked tree includes 1,078 virtual-environment files, Finder metadata and a PGN with identifiable metadata. | Review public artifacts and asset licences, keep runtime DBs private, avoid logging tokens, and obtain approval before removing tracked data. |
| External dependencies | Chess.com throttling/outages, large monthly archives, CDN availability and missing clock fields can degrade the experience | Exercise offline assets, slow requests, archive caps and retry messaging. Pin or vendor browser assets where licensing permits. |
| Human use and analytical credibility | Dense optional panels, sparse reviews and subjective labels can confuse beginners. No controlled learning-outcome evidence exists. | Observe novice sessions and publish label agreement and stability results with coverage and denominators. |

**Deployment configuration.** The Free-target profile is a single Render Docker web service using `render-free.yaml`, one Gunicorn worker, four threads, one engine, one loader, one cached workspace, 50-record batches, a 200-game limit and an 8 MiB decoded archive cap. The Debian image installs Stockfish at `/usr/games/stockfish`. Docker builds exercise UCI and the Python adapter. Point readiness at `/healthz`. Leave the disk unmounted on Free. The older `render.yaml` requests a paid Starter service and disk. Exact environment variables, capped local Docker commands and diagnostic instructions are in the runbook. [Deployment runbook](engine-and-render.md) · [Official Render Free limits](https://render.com/docs/free)

## 9. Future development in priority order

| Priority | Deliverable and dependencies | Acceptance evidence |
|---|---|---|
| 1 · Foundation | Review the release tree, sample-data permission, source attribution, licenses and dependency setup. Confirm browser/network requirements. | An independent user clones the intended revision, starts Studio, loads a fixture, replays a move and diagnoses an unavailable engine from the README. |
| 2 · Chess analysis | Compare quick review labels with longer fixed-budget analysis and human annotation. Audit short-prefix openings, mate transitions and custom starts. | Publish label agreement, reversals by search depth, time per reviewed move and opening disagreement examples. |
| 3 · Player intelligence | Freeze Study lab rules and test across different players, rating bands and months. Account for existing board evaluation, opponent strength and ending conditions. | Report later-period replication, unsupported cases, session-blocked uncertainty and performance against simple baselines. |
| 4 · Personal coaching | Select a single practical question from two contrasting personal positions. Add user-controlled delayed practice with balanced, independently checked alternatives. | A user can explain the alternatives and revisit an unseen related position. Measure transfer separately from remembering the original answer. |
| 5 · Statistical research | Explore calibrated outcome models, structured position similarity and hierarchical player effects only after enough consenting data is available. Compare against outcome baselines with time- and player-separated evaluation. | Publish per-player coverage, calibration, leakage checks and a negative result when complexity adds no value. |
| 6 · Product maturity | Test cross-platform setup, keyboard and mobile accessibility, concurrent-load limits, restore/export, user privacy and hosted recovery. | Reproducible deployment and restart drill with measured constraints, plus several independent usability sessions. |

**Decisions for the maintainer.** Choose which anonymised fixtures can ship, whether continuity outside the local machine is a release requirement, and whether the first research target is reproducibility of quick move labels or measurable learning from replay. These decisions determine what can reasonably be promised in an internship demonstration or public release.

**Suggested demonstration.** Start with a personal opening, reach a transposition by two paths and show the distinct-game count. Replay a decision as the correct colour. Open Study lab, show one later-game denominator and its final-turn sensitivity, then inspect one saved move. A reviewer can follow each assertion from statistic to board and see where the evidence ends.

## 10. Reproduction and further reading

```sh
python -B -m unittest discover -s tests
for suite in tests/*.cjs; do node "$suite" || exit 1; done
python scripts/engine_diagnostic.py
python scripts/benchmark.py
python scripts/benchmark_patterns.py
python scripts/check_study_null.py
```

The benchmark and null experiment use deterministic synthetic data. Real collection measurements depend on the locally saved games, review coverage and machine. Earlier milestone notes are historical snapshots. For current behavior start with the source and the later method documents.

- [Installation and user guide](../README.md) · [Engine and Render diagnostics](engine-and-render.md)
- [Metric audit and annotated research references](research-review.md) · [Clock and engine methodology](insights-methodology.md)
- [Piece and position patterns](patterns-methodology.md) · [Strategy and phase evidence](strategy.md) · [Player intelligence](player-intelligence.md)
- [Compare methods](relationships-methodology.md) · [Study lab methods and evidence](evidence-study.md) · [Research directions](correlation-proposal.md)
