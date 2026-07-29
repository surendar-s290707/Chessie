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

```text
Chess.com Public API
          │
          ▼
      Game Fetching
          │
          ▼
       PGN Parsing
          │
     ┌────┴────┐
     ▼         ▼
  Opening    Player
  Analysis    Metrics
     │         │
     └────┬────┘
          ▼
      Web Report
