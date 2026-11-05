# ♟ Chessie

> **Chess Improvement Engine**

Chessie is an AI-powered chess analysis platform focused on helping players improve through **personalized insights**, **opening analytics**, and an upcoming **interactive analysis studio**.

Unlike traditional chess analysis tools that only evaluate moves, Chessie aims to understand **how you play**, identify recurring patterns, and recommend improvements based on your own games.

---

# 🚀 Current Features

## 📊 Opening Analysis

- Opening distribution
- Opening win/draw/loss percentages
- Opening grouping (e.g. Sicilian → Najdorf)
- Variation statistics
- Most played openings
- Opening success rates

---

## 🎯 Player Metrics

- Early Queen Development Rate
- Development Delay Rate
- Castling Delay Rate
- Early Loss Rate
- Average Game Length

---

## 🎮 Game Filters

Analyze games by

- Time Control
    - Bullet
    - Blitz
    - Rapid
    - Daily
    - All

- Rated Status
    - Rated
    - Unrated
    - All

- Played As
    - White
    - Black
    - All

- Number of Games

---

## 📈 Interactive Charts

- Opening Distribution
- Win / Draw / Loss Graphs
- Opening Performance Comparison

---

## 🔗 Shareable Reports

Generate report links that can be shared with other players.

---

# 🛠 Current Architecture

```
Chess.com API
        │
        ▼
get_games()
        │
        ├──────────────┐
        ▼              ▼
Opening Analysis   Position Tree
        │              │
        ▼              ▼
 Report Page     Analysis Studio
```

---

# 🚧 Currently Under Development

## ♟ Analysis Studio

An interactive chess workspace inspired by professional chess software.

Planned layout:

```
Explorer │ Chess Board │ Position Statistics

────────────────────────────────────────

Games Reaching Current Position
```

Features:

- Interactive Board
- Personal Opening Explorer
- Position Statistics
- Engine Evaluation
- Best Move
- ACPL
- Example Games
- Opening Tree

---

## 🌳 Position Tree

A custom database built from your own games.

Instead of showing what Masters play, Chessie will show:

- Your most common moves
- Your win rate
- Your average ACPL
- Your preferred continuations
- Your example games

---

# 🔬 Planned Features

## Analysis

- Average Centipawn Loss (ACPL)
- Blunder Density
- Tactical Miss Detection
- Fork Detection
- Pin Detection
- Skewer Detection
- Hanging Piece Detection
- Open File Detection
- Candidate Move Analysis
- Move Classification
- Brilliant Move Finder

---

## Machine Learning

Future ML-powered features include

- Playing Style Classification
- Weakness Prediction
- Personalized Training Recommendations
- Rating Prediction
- Opening Recommendation Engine
- Opponent Style Matching
- Automatic Game Clustering

---

## Personal Opening Explorer

Build your own opening database.

Example:

```
After e4

e5      37 games
Win Rate: 62%

d6      20 games
Win Rate: 49%

c5       3 games
Win Rate: 67%
```

Navigate your entire repertoire using an interactive board.

---

# 🏗 Tech Stack

Backend

- Python
- Flask

Libraries

- python-chess
- Requests
- Chart.js

Data Source

- Chess.com Public API

---

# Vision

Chessie is being built as a personal chess improvement platform—not just another analysis website.

The goal is to combine:

- Report Generation
- Interactive Analysis
- Personal Opening Explorer
- Engine Analysis
- Machine Learning
- Training Tools

into one seamless experience.

---

# Roadmap

## ✅ Phase 1

- Opening Analysis
- Player Metrics
- Filtering
- Charts
- Shareable Reports

## 🚧 Phase 2

- Analysis Studio
- Position Tree
- Interactive Board
- Opening Explorer

## 🔜 Phase 3

- Stockfish Integration
- ACPL
- Move Classification
- Brilliant Move Detection

## 🔮 Phase 4

- Machine Learning
- Personalized Coaching
- Training System
- Opening Recommendation Engine

---

# Author

**Surya Surendar**

Building Chessie one move at a time.

## Unified Analysis Studio

Run `python app.py` using the existing environment, then open
`http://127.0.0.1:5001`. Enter a Chess.com username to open Studio with an
Opening Analysis sidebar, central board, and a separate Position Inspector. Compact
filters are at the top of the left sidebar in a collapsible section. `/analyze` now redirects into `/studio`; there is
no separate report page.

- Filters select up to the requested count from the latest **1,000 fetched
  standard-chess games**, rather than searching unlimited older archives.
  The loaded sample size is visible in the sidebar. Count, time control, colour,
  rated status and Verdict filters are supported. Verdict reasons use the
  player result for losses/draws and the opponent result for wins; unknown
  result codes remain visible under Any Result, without an invented reason.
- The sidebar and position history use the same collection. Selecting an opening
  narrows the board's game context. Applying filters preserves the selected
  opening when it still has games, and preserves the current board position.
  Otherwise a notice explains the return to All openings.
- Click a continuation, drag a piece, or review a matching game and use the replay
  controls. Promotion supports all four pieces. Both sidebars collapse independently;
  the left sidebar can widen on desktop. The inspector becomes a drawer below
  1400px, and both become drawers below 900px.
- Opening Distribution uses the existing Chart.js library: count-scaled stacked
  W/D/L bars, sorted by game count, with hover percentages and click selection.
  The breakdown provides accessible selection controls and the same values if
  the CDN chart cannot load. Expand an entry for variations, ECO and actual games.
- History includes terminal positions and transpositions. Keys retain piece
  placement, side to move, castling rights, and **legal** en passant availability;
  move counters are excluded. Each game appears once, even after repetition.
- `workspace.py` fetches and parses the sample once. Up to eight workspaces live
  in process memory for 30 minutes; restart or eviction requires reloading.
  Use a single server worker for this initial implementation. Multiple workers
  would need shared storage or routing affinity, which is not implemented here.
- Existing opening classification and metric formulas are reused through
  `analyze_openings(..., prepared_games=...)`. Malformed and zero-move games are
  excluded from the workspace and the excluded count is shown. Legacy CLI and
  experimental explorer functions remain available with their prior behavior.
  They are not used for the Studio position index.
- Engine evaluation is not wired into the browser. `review_game.py` remains the
  existing standalone experiment; its labels are not used as workspace evidence.
- Copy report link preserves username and filters; it rebuilds a current sample
  when necessary, rather than freezing a historical report.

Edit layout in `templates/analysis_studio.html`, appearance in
`static/css/workspace.css`, interactions in `static/js/workspace.js`, and shared
game selection/history in `workspace.py`. Routes live in `app.py`.

### Canonical position index

`position_tree.canonical_position_key(board)` uses the first four fields of
`board.fen(en_passant="legal")`. `build_position_index(records)` consumes position
keys saved during the initial PGN parse. Each node stores game IDs with ply
offsets and outgoing SAN moves with sets of game IDs. Terminal positions are
indexed too. There is no archive download, PGN parse, or index rebuild on board
interaction. Filtering intersects the shared index with the selected game IDs.

The index is a graph (transpositions merge and repetitions can form cycles),
represented by ordinary dictionaries and sets. Full moves remain in each game;
paths are reconstructed from offsets only when a position is requested. Identical
paths aggregate distinct game IDs. Repeated visits retain their different move
histories and contribute to an explicit occurrence count, while position and
continuation game counts count each game once. A repeating game can take more
than one continuation, so continuation counts need not sum to the position count.

The inspector lists paths, game results/colours, continuations and matching game
records. Use this path swaps replay history without restricting the node to that
path. The two Four Knights examples therefore keep both games and both histories
visible. Ordinary Review game starts that game from its initial position.

Opening identity is separate: the existing report classifier is unchanged and
can assign partial-match labels. For inspector path context, an exact book-prefix
lookup retains all labels for the deepest fully matched book line on that path,
with its matched ply. No match is shown as uncertain; later unrecognised moves
retain the last known prefix, not a claim that the current position is an exact
book endpoint. Transposed paths can retain different labels. Nonstandard starting
positions have no prefix label unless they use the canonical standard start.

This explorer key intentionally does **not** establish draw-claim equivalence:
50/75-move counters and repetition histories are still game-specific. Large
samples with many long paths can produce large position responses; sample and
workspace limits bound this initial in-memory implementation.

Verification for the three-column/transposition integration: 18 offline tests
cover identity, both Four Knights paths, pinned/legal en passant, repetitions,
terminal positions, opening-label uncertainty, Verdict options from both colours,
shared filtering, and reuse without parsing or fetching. Browser checks use local
test games rather than claim a live Chess.com archive validation.

Offline regression checks (no extra dependencies):

```sh
python -B -m unittest discover -s tests -v
node --check static/js/workspace.js
```
