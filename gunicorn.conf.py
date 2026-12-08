import os

# Jobs, indexes and the one Stockfish process belong to this single worker.
workers = 1
worker_class = 'gthread'
threads = 4
bind = '0.0.0.0:' + os.environ.get('PORT', '10000')
timeout = 120
graceful_timeout = 30
preload_app = False
accesslog = '-'
# Workspace tokens are bearer links, including in /load/<token>; omit URLs.
access_log_format = '%(h)s %(t)s "%(m)s %(H)s" %(s)s %(L)s'
errorlog = '-'


def worker_exit(server, worker):
    from engine_analysis import close_engine
    close_engine()
