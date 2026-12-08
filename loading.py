"""Progressive loading with durable checkpoints and two bounded in-process jobs."""
import io
import chess.pgn
import logging
import json
import os
import time
from threading import Event, Lock, Thread
from urllib.parse import urlencode, urlparse

import requests
import storage
from chessie import HEADERS
from workspace import (create_workspace, get_workspace, append_games, prepare_games,
                       game_identity, game_date, matches_metadata, matches_game_filters, SAMPLE_LIMIT)

JOBS = {}  # Only live cancellation events; progress and checkpoints live in SQLite.
LOCK = Lock()
MAX_ACTIVE = max(1, min(2, int(os.environ.get('LOADING_MAX_ACTIVE', '2'))))
MAX_ARCHIVE_BYTES = int(os.environ.get('CHESSIE_MAX_ARCHIVE_BYTES', str(8 * 1024 * 1024)))
BATCH_SIZE = max(1, min(100, int(os.environ.get('LOADING_BATCH_SIZE', '50'))))
JOB_TIMEOUT = 1800
LOGGER = logging.getLogger(__name__)


class LoadingCancelled(Exception):
    pass


def launch(token, job):
    """Caller holds LOCK. Reserve capacity before starting the thread."""
    if len(JOBS) >= MAX_ACTIVE:
        raise RuntimeError('The game loader is busy. Please try again shortly.')
    job.update(state='running')
    storage.save_job(token, job)
    JOBS[token] = Event()
    try:
        Thread(target=run_loading, args=(token,), daemon=True).start()
    except Exception as error:
        JOBS.pop(token, None)
        job.update(state='paused', stage='Loading could not start. Resume to retry.')
        storage.save_job(token, job)
        raise RuntimeError('Loading could not start. Please retry.') from error


def start_loading(username, filters):
    with LOCK:
        if len(JOBS) >= MAX_ACTIVE:
            raise RuntimeError('The game loader is busy. Please try again shortly.')
        token = create_workspace(username)
        job = dict(state='running', stage='Loading first batch', username=username,
                   retrieved=0, processed=0, valid=0, unreadable=0, duplicates=0,
                   archive_excluded=0, downloaded=0, archives_done=0, archives_total=None,
                   requested=filters['num_games'], exhausted=False, search_filters=dict(filters), filter_excluded=0,
                   url='/studio?' + urlencode(dict(workspace=token, **filters)),
                   _archives=None, _archive_index=0, _pending=[], _offset=0)
        launch(token, job)
        return token


def resume_loading(token, requested=None):
    get_workspace(token)  # Validates expiry and records explicit user activity.
    with LOCK:
        job = storage.read_job(token)
        if job is None:
            raise LookupError('This workspace has no resumable loading job.')
        if token in JOBS:
            if requested and requested > job['requested']:
                raise RuntimeError('Wait for the current loading job before requesting more games.')
            return token
        if requested is not None:
            if not isinstance(requested, int) or isinstance(requested, bool) or not 1 <= requested <= SAMPLE_LIMIT:
                raise ValueError(f'Requested games must be between 1 and {SAMPLE_LIMIT}.')
            job['requested'] = max(requested, job['requested'])
        if job.get('exhausted') or job['valid'] >= job['requested']:
            return token
        job.update(stage='Resuming loading')
        launch(token, job)
    return token


def fetch_json(url):
    if urlparse(url).hostname != 'api.chess.com' or urlparse(url).scheme != 'https':
        raise ValueError('Unexpected archive URL')
    # Bound the decoded payload as well as the socket wait. An oversized month
    # fails clearly; already committed batches remain available in the workspace.
    with requests.get(url, headers=HEADERS, timeout=(5, 20), stream=True) as response:
        response.raise_for_status()
        payload = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            if len(payload) + len(chunk) > MAX_ARCHIVE_BYTES:
                raise ValueError('Chess.com archive exceeds this server’s memory safety limit. Already loaded games remain available.')
            payload.extend(chunk)
        return json.loads(payload)


def archive_candidates(games, job, criteria, check_cancel):
    """Reject nonmatches before reading move trees. Only header filters need a PGN header."""
    candidates = []
    need_header = criteria and any(criteria.get(k) for k in ('eco', 'year', 'start_date', 'end_date'))
    for raw in games:
        check_cancel()
        if not isinstance(raw, dict) or raw.get('rules') != 'chess' or not isinstance(raw.get('pgn'), str) or not raw['pgn']:
            job['archive_excluded'] += 1
            continue
        if criteria:
            if any(not isinstance(raw.get(c),dict) or not isinstance(raw[c].get('username'),str)
                   for c in ('white','black')):
                job['archive_excluded'] += 1
                continue
            side = next((c for c in ('white','black') if raw[c]['username'].lower() == job['username'].lower()), None)
            if side is None:
                job['archive_excluded'] += 1
                continue
            opponent = raw['black' if side == 'white' else 'white']['username']
            view = dict(raw, color=side, opponent=opponent, result=raw[side].get('result'))
            if not matches_metadata(view, criteria):
                job['filter_excluded'] += 1
                continue
            if need_header:
                headers = chess.pgn.read_headers(io.StringIO(raw['pgn'])) or {}
                view.update(date=game_date(headers, raw), eco=headers.get('ECO', '').upper().strip())
                if not matches_game_filters(view, criteria):
                    job['filter_excluded'] += 1
                    continue
        candidates.append(raw)
    return candidates


def run_loading(token):
    with LOCK:
        cancel = JOBS[token]
    started = time.monotonic()
    last_heartbeat = started

    def check_cancel(**unused):
        nonlocal last_heartbeat
        if cancel.is_set():
            raise LoadingCancelled()
        if time.monotonic() - started > JOB_TIMEOUT:
            raise TimeoutError('Loading time limit reached. Resume to continue.')
        if time.monotonic() - last_heartbeat >= 15:
            storage.heartbeat(token)
            last_heartbeat = time.monotonic()

    try:
        job = storage.read_job(token)
        if job is None:
            raise LookupError('Loading job no longer exists')
        criteria = job.get('search_filters')  # Older jobs loaded the unfiltered recent sample.
        oldest = criteria and criteria.get('sort') == 'oldest'
        seen = storage.seen_ids(token)
        while job['valid'] < job['requested']:
            check_cancel()
            if job['_archives'] is None:
                job['stage'] = 'Connecting to Chess.com'
                storage.save_job(token, job)
                response = fetch_json(f"https://api.chess.com/pub/player/{job['username']}/games/archives")
                archives = response.get('archives', [])
                if not isinstance(archives, list) or not all(isinstance(url, str) for url in archives):
                    raise ValueError('Invalid archive list')
                job.update(_archives=archives if oldest else list(reversed(archives)), archives_total=len(archives))
                storage.save_job(token, job)
            if job['_offset'] >= len(job['_pending']):
                if job['_archive_index'] >= len(job['_archives']):
                    job['exhausted'] = True
                    break
                check_cancel()
                job['stage'] = 'Retrieving game archives'
                storage.save_job(token, job)
                response = fetch_json(job['_archives'][job['_archive_index']])
                games = response.get('games', [])
                if not isinstance(games, list):
                    raise ValueError('Invalid game archive')
                candidates = archive_candidates(games, job, criteria, check_cancel)
                job.update(_pending=candidates if oldest else list(reversed(candidates)), _offset=0,
                           _archive_index=job['_archive_index'] + 1,
                           archives_done=job['archives_done'] + 1,
                           downloaded=job['downloaded'] + len(games))
                # Save the unprocessed remainder too: a refresh/retry needs no archive download.
                storage.save_job(token, job)
                if not candidates:
                    continue
            check_cancel()
            batch_start = time.perf_counter()
            count = min(BATCH_SIZE, job['requested'] - job['valid'])
            batch = job['_pending'][job['_offset']:job['_offset'] + count]
            job['_offset'] += len(batch)
            new_games, examined = [], []
            for raw in batch:
                if not isinstance(raw, dict) or raw.get('rules') != 'chess' or not raw.get('pgn'):
                    job['archive_excluded'] += 1
                    continue
                job['retrieved'] += 1
                job['processed'] += 1
                identity = game_identity(raw)
                if identity in seen:
                    job['duplicates'] += 1
                    continue
                seen.add(identity)
                examined.append(identity)
                new_games.append(raw)
            records, skipped = prepare_games(new_games, job['username'], check_cancel)
            if criteria:
                accepted = [g for g in records if matches_game_filters(g, criteria)]
                job['filter_excluded'] += len(records) - len(accepted)
                records = accepted
            job['valid'] += len(records)
            job['unreadable'] += skipped
            job['stage'] = 'Loading additional games' if job['valid'] else 'Loading first batch'
            # Completed raw records already live in games; retain only the archive remainder.
            job['_pending'] = job['_pending'][job['_offset']:]
            job['_offset'] = 0
            append_games(token, records, examined, job)
            LOGGER.info('Loading batch: processed=%d valid=%d duration=%.3fs',
                        len(batch), len(records), time.perf_counter() - batch_start)
        job.update(state='done', stage='All available games loaded' if job['exhausted'] else 'All requested games loaded')
        storage.save_job(token, job)
    except LoadingCancelled:
        # Reload the last committed checkpoint: a cancelled partial batch is retried safely.
        job = storage.read_job(token)
        if job is None:
            return
        job.update(state='paused', stage='Loading paused. Your loaded games are available.')
        storage.save_job(token, job)
    except Exception as error:
        LOGGER.exception('Game loading failed')
        job = storage.read_job(token)
        if job is None:
            return
        message = 'Loading failed. Loaded games are safe; resume to retry.'
        if isinstance(error, requests.Timeout):
            message = 'Chess.com timed out. Loaded games are safe; resume to retry.'
        elif isinstance(error, requests.HTTPError) and error.response is not None and error.response.status_code == 404:
            message = 'Chess.com account or archive not found. Check the username.'
        elif isinstance(error, TimeoutError):
            message = str(error)
        job.update(state='error', stage=message)
        storage.save_job(token, job)
    finally:
        with LOCK:
            JOBS.pop(token, None)


def loading_status(token, cancel=False):
    storage.metadata(token)  # Polling does not extend the workspace's idle lifetime.
    with LOCK:
        job = storage.read_job(token)
        if job is None:
            raise LookupError('Loading job not found.')
        if job['state'] == 'running' and token not in JOBS:
            job.update(state='paused', stage='Loading was interrupted or the server restarted. Resume to continue.')
            storage.save_job(token, job)
        if cancel and token in JOBS:
            JOBS[token].set()
            job['stage'] = 'Pausing after the current request finishes…'
        result = {key: value for key, value in job.items() if not key.startswith('_')}
    result.update(workspace=token, revision=storage.metadata(token)['revision'], ready=job['valid'] > 0)
    return result
