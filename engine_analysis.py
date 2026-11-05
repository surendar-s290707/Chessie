"""Small, serialized Stockfish adapter for interactive position evaluations."""
import atexit
import os
import shutil
from collections import OrderedDict
from threading import Lock

import chess
import chess.engine

SEARCH_SECONDS = 0.25
SEARCH_DEPTH = 18
CACHE_LIMIT = 256
ENGINE = None
LOCK = Lock()
CACHE = OrderedDict()


def engine_path():
    configured = os.environ.get('STOCKFISH_PATH')
    if configured:
        return configured
    # Preserve the existing local installation as a fallback, without importing
    # review_game.py (importing that experiment runs its entire PGN analysis).
    return shutil.which('stockfish') or os.path.expanduser(
        '~/Downloads/stockfish/stockfish-macos-m1-apple-silicon')


def close_engine():
    global ENGINE
    if ENGINE is not None:
        try:
            ENGINE.quit()
        except (chess.engine.EngineError, TimeoutError):
            pass
        ENGINE = None


atexit.register(close_engine)


def evaluate_position(board):
    global ENGINE
    # Keep counters for engine draw rules, unlike the explorer's position key.
    key = board.fen()
    if not LOCK.acquire(timeout=0.5):
        raise RuntimeError('Stockfish is busy. Retry this position shortly.')
    try:
        if key in CACHE:
            CACHE.move_to_end(key)
            return CACHE[key]
        if ENGINE is None:
            ENGINE = chess.engine.SimpleEngine.popen_uci(engine_path(), timeout=3)
            ENGINE.configure({'Threads': 1, 'Hash': 32})
        info = ENGINE.analyse(board, chess.engine.Limit(time=SEARCH_SECONDS, depth=SEARCH_DEPTH))
        score = info['score'].white()
        pv_board, pv = board.copy(), []
        for move in info.get('pv', []):
            pv.append(pv_board.san(move))
            pv_board.push(move)
        result = dict(fen=key, engine=ENGINE.id.get('name', 'Stockfish'),
                      cp=score.score(), mate=score.mate(),
                      mate_winner=('white' if score > chess.engine.Cp(0) else 'black') if score.is_mate() else None,
                      pv=pv, depth=info.get('depth'), seconds=SEARCH_SECONDS,
                      depth_limit=SEARCH_DEPTH, threads=1, hash_mb=32, perspective='white')
        CACHE[key] = result
        if len(CACHE) > CACHE_LIMIT:
            CACHE.popitem(last=False)
        return result
    except (OSError, chess.engine.EngineError, TimeoutError, KeyError) as error:
        close_engine()
        raise RuntimeError('Stockfish unavailable. Check STOCKFISH_PATH and the engine installation.') from error
    finally:
        LOCK.release()
