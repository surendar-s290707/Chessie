"""Reproducible synthetic benchmark; never downloads games or writes the user's DB."""
import gc
import io
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chess
import chess.pgn
import storage
import workspace


def fixtures(count):
    rng = random.Random(19)
    games = []
    for number in range(count):
        board = chess.Board()
        game = chess.pgn.Game()
        node = game
        for _ in range(80):
            moves = list(board.legal_moves)
            if not moves or board.is_game_over():
                break
            move = rng.choice(moves)
            node = node.add_variation(move)
            board.push(move)
        games.append(dict(uuid='benchmark-' + str(number), pgn=str(game), rules='chess',
                          white=dict(username='Benchmark', result='unknown'),
                          black=dict(username='Fixture', result='unknown')))
    return games


def measure(count):
    raw = fixtures(count)
    started = time.perf_counter()
    for game in raw:
        chess.pgn.read_game(io.StringIO(game['pgn']))
    parsing = time.perf_counter() - started
    started = time.perf_counter()
    records, _ = workspace.prepare_games(raw, 'Benchmark')
    preparing = time.perf_counter() - started
    started = time.perf_counter()
    index = workspace.build_position_index(records)
    indexing = time.perf_counter() - started
    del records, index
    gc.collect()
    tracemalloc.start()
    records, _ = workspace.prepare_games(raw, 'Benchmark')
    index = workspace.build_position_index(records)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    token = workspace.create_workspace('Benchmark')
    started = time.perf_counter()
    storage.save_batch(token, records, [g['id'] for g in records])
    writing = time.perf_counter() - started
    started = time.perf_counter()
    storage.read_games(token)
    reading = time.perf_counter() - started
    started = time.perf_counter()
    duplicates = storage.save_batch(token, records, [g['id'] for g in records])
    duplicate_time = time.perf_counter() - started
    assert not duplicates
    with storage.connection() as db:
        db.execute('UPDATE workspaces SET created=0, last_access=0 WHERE token=?', (token,))
    started = time.perf_counter()
    storage.cleanup()
    cleaning = time.perf_counter() - started
    print(json.dumps(dict(games=count, positions=len(index), pgn_parse_s=round(parsing, 3),
        prepare_s=round(preparing, 3), index_s=round(indexing, 4),
        retained_MiB=round(current / 1048576, 2), peak_MiB=round(peak / 1048576, 2),
        sqlite_write_s=round(writing, 4), sqlite_read_s=round(reading, 4),
        duplicate_batch_s=round(duplicate_time, 4), cleanup_s=round(cleaning, 4))), flush=True)


if __name__ == '__main__':
    workspace.opening_prefix_tree()  # Exclude the shared, one-time book/trie allocation.
    original = os.environ.get('CHESSIE_DB_PATH')
    try:
        with tempfile.TemporaryDirectory() as folder:
            os.environ['CHESSIE_DB_PATH'] = str(Path(folder) / 'benchmark.sqlite3')
            for count in (50, 100, 200):
                measure(count)
    finally:
        if original is None:
            os.environ.pop('CHESSIE_DB_PATH', None)
        else:
            os.environ['CHESSIE_DB_PATH'] = original
