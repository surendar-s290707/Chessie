"""Small, serialized Stockfish adapter for interactive position evaluations."""
import atexit
import os
import shutil
import logging
import time
from pathlib import Path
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
HEALTH = {}
LOGGER = logging.getLogger(__name__)
LOCAL_PATH_FILE = Path(__file__).resolve().parent / 'instance' / 'stockfish-path.txt'
HASH_MB = max(1, min(128, int(os.environ.get('STOCKFISH_HASH_MB', '16'))))


class EngineFailure(RuntimeError):
    """A public error code and stage; detailed OS/protocol errors stay in logs."""
    def __init__(self, code, stage, message):
        super().__init__(message)
        self.code = code
        self.stage = stage


def failure(error, stage):
    if isinstance(error, EngineFailure):
        return error
    if isinstance(error, TimeoutError):
        return EngineFailure('engine_timeout', stage, f'Stockfish timed out during {stage}. Retry evaluation.')
    if isinstance(error, chess.engine.EngineTerminatedError):
        return EngineFailure('engine_crashed', stage, 'Stockfish exited unexpectedly. Check runtime logs and memory limits.')
    if isinstance(error, OSError):
        return EngineFailure('engine_unavailable', stage, 'Stockfish could not execute. Check its architecture, permissions and path.')
    return EngineFailure('engine_protocol', stage, f'Stockfish returned an invalid response during {stage}. Check server logs.')


def engine_path():
    configured = os.environ.get('STOCKFISH_PATH')
    # Optional local setup, excluded from Git and Docker. Render uses the env var.
    if not configured and not os.environ.get('RENDER') and LOCAL_PATH_FILE.is_file():
        configured = LOCAL_PATH_FILE.read_text().strip()
    path = os.path.expanduser(configured) if configured else shutil.which('stockfish')
    if not path or not os.path.isfile(path) or not os.access(path, os.X_OK):
        LOGGER.error('Stockfish discovery failed: path=%r exists=%s executable=%s',
                     path, bool(path and os.path.isfile(path)), bool(path and os.access(path, os.X_OK)))
        raise EngineFailure('engine_unavailable', 'discovery', 'Stockfish unavailable. Set STOCKFISH_PATH to an executable Stockfish binary.')
    return path


def start_engine():
    """Called only while LOCK is held; never start an engine in the Gunicorn master."""
    global ENGINE
    if ENGINE is None:
        path = engine_path()
        LOGGER.info('Starting UCI handshake: executable=%s', path)
        try:
            ENGINE = chess.engine.SimpleEngine.popen_uci(path, timeout=3)
        except (OSError, chess.engine.EngineError, TimeoutError) as error:
            stage = 'process_startup' if isinstance(error, OSError) and not isinstance(error, TimeoutError) else 'uci_handshake'
            raise failure(error, stage) from error
        try:
            ENGINE.configure({'Threads': 1, 'Hash': HASH_MB})
        except (chess.engine.EngineError, TimeoutError) as error:
            raise failure(error, 'configuration') from error
    return ENGINE


def close_engine():
    global ENGINE
    if ENGINE is not None:
        try:
            ENGINE.quit()
        except (OSError, chess.engine.EngineError, TimeoutError):
            LOGGER.exception('Stockfish did not shut down cleanly')
            ENGINE.close()
        ENGINE = None
    HEALTH.clear()


atexit.register(close_engine)


def evaluate_position(board):
    global ENGINE
    if not isinstance(board, chess.Board) or not board.is_valid():
        raise ValueError('Invalid chess position.')
    # Keep counters for engine draw rules, unlike the explorer's position key.
    key = board.fen(en_passant='fen')
    if not LOCK.acquire(timeout=0.5):
        raise EngineFailure('engine_busy', 'lock', 'Stockfish is busy. Retry this position shortly.')
    stage = 'discovery'
    try:
        if key in CACHE:
            CACHE.move_to_end(key)
            return CACHE[key]
        start_engine()
        stage = 'evaluation'
        info = ENGINE.analyse(board, chess.engine.Limit(time=SEARCH_SECONDS, depth=SEARCH_DEPTH))
        stage = 'serialization'
        score = info['score'].white()
        pv_board, pv = board.copy(), []
        for move in info.get('pv', []):
            if move not in pv_board.legal_moves:
                raise ValueError('Engine returned an illegal principal variation.')
            pv.append(pv_board.san(move))
            pv_board.push(move)
        result = dict(fen=key, engine=ENGINE.id.get('name', 'Stockfish'),
                      cp=score.score(), mate=score.mate(),
                      mate_winner=('white' if score > chess.engine.Cp(0) else 'black') if score.is_mate() else None,
                      pv=pv, depth=info.get('depth'), seconds=SEARCH_SECONDS,
                      depth_limit=SEARCH_DEPTH, threads=1, hash_mb=HASH_MB, perspective='white')
        CACHE[key] = result
        if not HEALTH.get('ok'):
            LOGGER.info('Stockfish ready after real evaluation: %s, Threads=1 Hash=%s MB', result['engine'], HASH_MB)
        HEALTH.update(ok=True, checked=time.monotonic(), engine=result['engine'])
        if len(CACHE) > CACHE_LIMIT:
            CACHE.popitem(last=False)
        return result
    except (OSError, chess.engine.EngineError, TimeoutError, KeyError, RuntimeError, ValueError, TypeError, AttributeError) as error:
        problem = failure(error, stage)
        LOGGER.exception('Stockfish failure stage=%s code=%s', problem.stage, problem.code)
        close_engine()
        raise problem from error
    finally:
        LOCK.release()


def engine_health():
    """Verify UCI evaluation on the same process; reuse a successful check for 30s."""
    if not LOCK.acquire(timeout=0.5):
        return dict(ok=bool(HEALTH.get('ok')), busy=True)
    stage = 'discovery'
    try:
        if ENGINE is not None and HEALTH.get('ok') and time.monotonic() - HEALTH['checked'] < 30:
            return dict(ok=True, engine=HEALTH['engine'])
        engine = start_engine()
        stage = 'evaluation'
        info = engine.analyse(chess.Board(), chess.engine.Limit(time=0.05, depth=4))
        stage = 'serialization'
        info['score'].white()
        LOGGER.info('Stockfish health evaluation succeeded: %s', engine.id.get('name', 'Stockfish'))
        HEALTH.update(ok=True, checked=time.monotonic(), engine=engine.id.get('name', 'Stockfish'))
        return dict(ok=True, engine=HEALTH['engine'])
    except (OSError, chess.engine.EngineError, TimeoutError, KeyError, RuntimeError, ValueError, TypeError, AttributeError) as error:
        problem = failure(error, stage)
        LOGGER.exception('Stockfish health failure stage=%s code=%s', problem.stage, problem.code)
        close_engine()
        return dict(ok=False, error=str(problem), code=problem.code, stage=problem.stage)
    finally:
        LOCK.release()
