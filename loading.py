"""Bounded in-process loading jobs. Progress is polled using ordinary Flask GETs."""
import secrets
import time
from threading import Event, Lock, Thread
from urllib.parse import urlencode

import requests
from workspace import load_workspace, get_workspace, summary, SAMPLE_LIMIT

JOBS = {}
LOCK = Lock()
MAX_ACTIVE = 2
MAX_JOBS = 16
JOB_LIFETIME = 1800


class LoadingCancelled(Exception):
    pass


def start_loading(username, filters):
    with LOCK:
        now = time.monotonic()
        for key in list(JOBS):
            if JOBS[key]['state'] != 'running' and now - JOBS[key]['created'] > JOB_LIFETIME:
                del JOBS[key]
        if sum(job['state'] == 'running' for job in JOBS.values()) >= MAX_ACTIVE:
            raise RuntimeError('The game loader is busy. Please try again shortly.')
        while len(JOBS) >= MAX_JOBS:
            finished = next((key for key, job in JOBS.items() if job['state'] != 'running'), None)
            if finished is None:
                raise RuntimeError('The game loader is busy.')
            del JOBS[finished]
        token = secrets.token_urlsafe(24)
        job = dict(state='running', stage='Starting game loader', username=username,
                   retrieved=0, processed=0, valid=0, unreadable=0, duplicates=0,
                   archive_excluded=0, downloaded=0, archives_done=0, archives_total=None,
                   sample_limit=SAMPLE_LIMIT, requested=filters['num_games'],
                   created=now, cancel=Event())
        JOBS[token] = job
    Thread(target=run_loading, args=(job, filters), daemon=True).start()
    return token


def run_loading(job, filters):
    def progress(**values):
        if job['cancel'].is_set():
            raise LoadingCancelled()
        with LOCK:
            job.update(values)
    try:
        token = load_workspace(job['username'], progress)
        progress(stage='Building opening statistics')
        result = summary(get_workspace(token), filters)
        progress(stage='Preparing workspace', selected=result['games_analyzed'])
        with LOCK:
            if job['cancel'].is_set():
                raise LoadingCancelled()
            job.update(state='done', stage='Workspace ready', url='/studio?' + urlencode(dict(workspace=token, **filters)))
    except LoadingCancelled:
        with LOCK:
            job.update(state='cancelled', stage='Loading cancelled')
    except (requests.RequestException, ValueError, LookupError):
        with LOCK:
            job.update(state='error', stage='Could not retrieve or process Chess.com games. Check the username and try again.')
    except Exception:
        # Never leave a job permanently "running" after an unexpected failure.
        import logging
        logging.getLogger(__name__).exception('Workspace loading failed')
        with LOCK:
            job.update(state='error', stage='Loading failed. Please try again.')


def loading_status(token, cancel=False):
    with LOCK:
        job = JOBS.get(token)
        if job is None or time.monotonic() - job['created'] > JOB_LIFETIME:
            raise LookupError('Loading session expired or server restarted. Please try again.')
        if cancel and job['state'] == 'running':
            job['cancel'].set()
            job['stage'] = 'Cancelling after the current request finishes…'
        return {key: value for key, value in job.items() if key not in ('cancel', 'created')}
