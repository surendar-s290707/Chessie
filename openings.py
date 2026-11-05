import csv
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def normalize_move(move):
    # Replace queenside castling first so the shorter pattern cannot split it.
    return (
        move.replace("0-0-0", "O-O-O")
        .replace("0-0", "O-O")
        .replace("+", "")
        .replace("#", "")
        .replace("!", "")
        .replace("?", "")
        .lower()
    )


def clean_pgn_moves(pgn):
    # This cleans opening-book move text, not a complete game PGN.
    cleaned = re.sub(r"\d+\.", "", pgn)
    return " ".join(cleaned.split())


def load_openings():
    # A list preserves separate opening names with identical move sequences.
    opening_book = []
    files = ["a.tsv", "a_2.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv"]

    for filename in files:
        path = os.path.join(BASE_DIR, filename)

        if not os.path.exists(path):
            continue

        with open(path, encoding="utf-8") as opening_file:
            reader = csv.reader(opening_file, delimiter="\t")
            next(reader, None)

            for row in reader:
                if len(row) < 3:
                    continue

                eco = row[0]
                full_name = row[1].strip()
                pgn_moves = row[2]

                cleaned_moves = clean_pgn_moves(pgn_moves)

                opening_book.append({
                    "moves": cleaned_moves,
                    "eco": eco,
                    "name": full_name
                })

    return opening_book


def find_opening(moves, opening_book):
    candidates = []

    for entry in opening_book:
        opening_list = entry["moves"].split()
        opening_length = len(opening_list)

        if opening_length == 0:
            continue

        depth = 0
        for game_move, opening_move in zip(moves, opening_list):
            if normalize_move(game_move) == normalize_move(opening_move):
                depth += 1
            else:
                break

        if depth == 0:
            continue

        match_percentage = (depth / opening_length) * 100.0

        candidates.append({
            "eco": entry["eco"],
            "name": entry["name"],
            "match_depth": depth,
            "match_percentage": match_percentage
        })

    if not candidates:
        return None

    # Prefer deeper prefixes, then a larger fraction of the book line.
    # Partial matches remain eligible; exact ties retain book order.
    candidates.sort(
        key=lambda candidate: (
            candidate["match_depth"],
            candidate["match_percentage"]
        ),
        reverse=True
    )

    best_match = candidates[0]

    return {
        "eco": best_match["eco"],
        "name": best_match["name"],
        "match_depth": best_match["match_depth"],
        "match_percentage": round(best_match["match_percentage"], 1)
    }
