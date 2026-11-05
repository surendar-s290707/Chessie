# ♟️ Chessie

> Chess Improvement Engine

**Chessie** is a personal chess analytics project that turns a player's Chess.com game history into insights about their openings, results, and recurring playing patterns.

I started Chessie after playing 3,500+ games on Chess.com and wondering what I could learn from my games collectively, rather than analysing them one at a time.

Chessie is currently in **Phase 1** and is actively being developed.

## Live Demo

Try Chessie:

https://chessie.up.railway.app/

## What Chessie Does

Enter a Chess.com username and Chessie retrieves the player's games through the Chess.com Public API.

It currently analyses:

- Opening usage and frequency
- Opening variations
- Win / draw / loss performance
- Player-side and time-control filters
- Gameplay behavior metrics
- Game history across multiple matches

The results are presented through an interactive web report with charts and opening breakdowns.

## Opening Analysis

Chessie parses PGN game data and identifies the openings and variations played across a player's game history.

For each opening, it can calculate statistics such as:

- Games played
- Win percentage
- Draw percentage
- Loss percentage
- Most frequently played openings
- Performance across variations

This makes it possible to explore a player's personal repertoire instead of looking only at individual games.

## Player Metrics

Chessie currently experiments with behavioral metrics including:

- Early queen development
- Development delay
- Castling delay
- Early losses
- Average game length

These metrics are experimental.

A major direction of the project is moving from fixed behavioral statistics toward metrics that consider a player's own game history and produce more useful improvement insights.

## Game Filtering

Analysis can be filtered by:

**Time control**
- Bullet
- Blitz
- Rapid
- Daily
- All games

**Color**
- White
- Black
- All

**Rated status**
- Rated
- Unrated
- All

The number of games included in an analysis can also be selected.

## Architecture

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
