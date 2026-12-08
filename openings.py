from functools import lru_cache
import logging

import chess
from position_tree import canonical_position_key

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

    )


def clean_pgn_moves(pgn):
    # This cleans opening-book move text, not a complete game PGN.
    cleaned = re.sub(r"\d+\.", "", pgn)
    return " ".join(cleaned.split())


@lru_cache(maxsize=1)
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


class OpeningIndex:
    """Exact SAN prefixes for book moves and named legal positions for transpositions."""

    def __init__(self, book):
        self.trie = {}
        self.positions = {}
        for entry in book:
            node = self.trie
            tokens = entry['moves'].split()
            for token in tokens:
                node = node.setdefault(normalize_move(token), {})
            label = dict(name=entry['name'], eco=entry['eco'], matched_ply=len(tokens))
            if tokens and label not in node.setdefault('_labels', []):
                node['_labels'].append(label)
        self._index_positions(self.trie, chess.Board())

    def _index_positions(self, node, board):
        if '_labels' in node:
            key = canonical_position_key(board)
            self.positions.setdefault(key, []).extend(node['_labels'])
        for san in list(node):
            if san == '_labels':
                continue
            try:
                board.push_san(san)
            except ValueError:
                logging.getLogger(__name__).warning('Ignoring invalid book continuation %s at %s', san, board.fen())
                del node[san]
                continue
            self._index_positions(node[san], board)
            board.pop()

    def match(self, moves, keys):
        """Last named position reached. An exact played line resolves an ambiguous board."""
        if not keys or keys[0] != canonical_position_key(chess.Board()):
            return None
        node, last = self.trie, None
        for ply, (san, key) in enumerate(zip(moves, keys[1:]), 1):
            node = node.get(normalize_move(san), {})
            candidates = self.positions.get(key)
            if candidates:
                exact = node.get('_labels')
                choices = exact or candidates
                chosen = min(choices, key=lambda entry: (entry['matched_ply'], entry['name'], entry['eco']))
                last = dict(name=chosen['name'], eco=chosen['eco'], match_depth=ply, match_percentage=100.,
                            method='book line' if exact else 'book position',
                            alternatives=sorted({entry['name'] for entry in candidates} - {chosen['name']}))
        return last


@lru_cache(maxsize=1)
def default_index():
    return OpeningIndex(load_openings())


def index_for(book):
    return default_index() if book is load_openings() else OpeningIndex(book)


def find_opening(moves, opening_book, initial_fen=chess.STARTING_FEN):
    """Compatibility entry point for callers with SAN rather than indexed positions."""
    board = chess.Board(initial_fen)
    keys = [canonical_position_key(board)]
    for san in moves:
        board.push_san(san)
        keys.append(canonical_position_key(board))
    return index_for(opening_book).match(moves, keys)
