"""SQLite persistence for one Chessie instance. No engine or index objects on disk."""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

IDLE_SECONDS = int(os.environ.get('WORKSPACE_IDLE_SECONDS', 86400))
MAX_SECONDS = int(os.environ.get('WORKSPACE_MAX_SECONDS', 259200))
INITIALIZED = set()
INIT_LOCK = Lock()


def database_path():
    return os.environ.get('CHESSIE_DB_PATH', str(Path(__file__).parent / 'instance' / 'chessie.sqlite3'))


@contextmanager
def connection():
    path = database_path()
    with INIT_LOCK:
        if path not in INITIALIZED:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(path, timeout=5) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.executescript('''
                    CREATE TABLE IF NOT EXISTS workspaces (
                        token TEXT PRIMARY KEY, username TEXT NOT NULL,
                        created REAL NOT NULL, last_access REAL NOT NULL,
                        revision INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE IF NOT EXISTS games (
                        workspace TEXT NOT NULL REFERENCES workspaces(token) ON DELETE CASCADE,
                        id TEXT NOT NULL, record TEXT,
                        PRIMARY KEY (workspace, id)
                    );
                    CREATE TABLE IF NOT EXISTS jobs (
                        workspace TEXT PRIMARY KEY REFERENCES workspaces(token) ON DELETE CASCADE,
                        data TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 0,
                        lease_until REAL NOT NULL DEFAULT 0
                    );
                    CREATE INDEX IF NOT EXISTS workspace_expiration ON workspaces(last_access, created);
                ''')
            db.close()
            INITIALIZED.add(path)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with db:
            yield db
    finally:
        db.close()


def create_workspace(token, username):
    now = time.time()
    with connection() as db:
        db.execute('INSERT INTO workspaces(token, username, created, last_access) VALUES (?, ?, ?, ?)',
                   (token, username, now, now))


def metadata(token, touch=False):
    now = time.time()
    with connection() as db:
        row = db.execute('SELECT * FROM workspaces WHERE token=?', (token,)).fetchone()
        if row is None:
            raise LookupError('Workspace not found or expired. Enter the username to start again.')
        active = db.execute('SELECT 1 FROM jobs WHERE workspace=? AND active=1 AND lease_until>?',
                            (token, now)).fetchone()
        if not active and (now - row['last_access'] >= IDLE_SECONDS or now - row['created'] >= MAX_SECONDS):
            raise LookupError('This workspace expired. Enter the username again to reload games.')
        result = dict(row)
        if touch:
            db.execute('UPDATE workspaces SET last_access=? WHERE token=?', (now, token))
            result['last_access'] = now
        return result


def read_games(token):
    with connection() as db:
        return [json.loads(row['record']) for row in db.execute(
            'SELECT record FROM games WHERE workspace=? AND record IS NOT NULL ORDER BY rowid', (token,))]


def seen_ids(token):
    with connection() as db:
        return {row['id'] for row in db.execute('SELECT id FROM games WHERE workspace=?', (token,))}


def save_game_details(token, identity, fields):
    """Add derived metadata without changing source games or collection revision."""
    if not set(fields) <= {'_timing', '_insight', '_move_sample', '_opponent_review'}:
        raise ValueError('Unsupported game metadata field.')
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT record FROM games WHERE workspace=? AND id=?', (token, identity)).fetchone()
        if row is None or not row['record']:
            raise LookupError('Game is no longer available in this workspace.')
        record = json.loads(row['record'])
        record.update(fields)
        db.execute('UPDATE games SET record=? WHERE workspace=? AND id=?',
                   (json.dumps(record), token, identity))


def read_game_insight(token, identity, field='_insight'):
    with connection() as db:
        row = db.execute('SELECT record FROM games WHERE workspace=? AND id=?', (token, identity)).fetchone()
        if row is None or not row['record']:
            raise LookupError('Game is no longer available in this workspace.')
        return json.loads(row['record']).get(field)


def write_job(db, token, job):
    active = job['state'] == 'running'
    db.execute('''INSERT INTO jobs(workspace, data, active, lease_until) VALUES (?, ?, ?, ?)
                  ON CONFLICT(workspace) DO UPDATE SET data=excluded.data,
                      active=excluded.active, lease_until=excluded.lease_until''',
               (token, json.dumps(job), int(active), time.time() + 90 if active else 0))


def save_job(token, job):
    with connection() as db:
        write_job(db, token, job)


def read_job(token):
    with connection() as db:
        row = db.execute('SELECT data FROM jobs WHERE workspace=?', (token,)).fetchone()
        return json.loads(row['data']) if row else None


def save_batch(token, records, examined_ids, job=None):
    """Games and checkpoint commit together, so a retry cannot advance past lost games."""
    added = []
    by_id = {record['id']: record for record in records}
    with connection() as db:
        for identity in examined_ids:
            record = by_id.get(identity)
            # Reconstruct these cheap derived fields from saved SAN on recovery.
            stored = {key: value for key, value in record.items()
                      if key not in ('_positions', '_position_keys', '_path_openings')} if record else None
            inserted = db.execute('INSERT OR IGNORE INTO games(workspace, id, record) VALUES (?, ?, ?)',
                                  (token, identity, json.dumps(stored) if stored else None)).rowcount
            if inserted and record:
                added.append(record)
        if examined_ids:
            db.execute('UPDATE workspaces SET revision=revision+1 WHERE token=?', (token,))
        if job is not None:
            write_job(db, token, job)
    return added


def cleanup():
    now = time.time()
    with connection() as db:
        rows = db.execute('''SELECT token FROM workspaces WHERE (last_access<=? OR created<=?)
            AND NOT EXISTS (SELECT 1 FROM jobs WHERE workspace=token AND active=1 AND lease_until>?)''',
                          (now - IDLE_SECONDS, now - MAX_SECONDS, now)).fetchall()
        tokens = [row['token'] for row in rows]
        db.executemany('DELETE FROM workspaces WHERE token=?', [(token,) for token in tokens])
    return tokens


def health():
    with connection() as db:
        # Acquire a write transaction without changing rows: read-only disks must fail readiness.
        db.execute('UPDATE workspaces SET revision=revision WHERE 0')


def heartbeat(token):
    with connection() as db:
        db.execute('UPDATE jobs SET lease_until=? WHERE workspace=? AND active=1', (time.time() + 90, token))
