"""Give the mounted data directory to the app user, then run Gunicorn without root."""
import os
from pathlib import Path


if __name__ == '__main__':
    directory = Path(os.environ.get('CHESSIE_DB_PATH', '/var/data/chessie.sqlite3')).parent
    directory.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        # Render mounts the persistent disk at runtime, after image build permissions.
        os.chown(directory, 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    os.execvp('gunicorn', ['gunicorn', '--config', 'gunicorn.conf.py', 'app:app'])
