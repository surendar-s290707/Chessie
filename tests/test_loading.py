from unittest.mock import Mock, patch

import requests
import sqlite3
import chess
import loading
import storage
import workspace
from app import app
from support import DatabaseTestCase
from test_workspace import record

ARCHIVES = 'https://api.chess.com/pub/player/Alice/games/archives'
OLD = 'https://api.chess.com/pub/player/alice/games/2026/09'
NEW = 'https://api.chess.com/pub/player/alice/games/2026/10'


class LoadingTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        loading.JOBS.clear()
        self.client = app.test_client()

    def new_job(self, count=100):
        with patch('loading.Thread'):
            return loading.start_loading('Alice', workspace.filters_from({'num_games': count}))

    def fetcher(self, games):
        def fetch(url):
            return {'archives': [NEW]} if url == ARCHIVES else {'games': list(reversed(games))}
        return fetch

    def test_submission_returns_usable_empty_workspace_immediately(self):
        with patch('loading.Thread'), patch('loading.fetch_json', side_effect=AssertionError('blocking fetch')):
            response = self.client.post('/load', json={'username': 'Alice', 'num_games': 100})
            self.assertEqual(response.status_code, 202)
            self.assertEqual(self.client.get(response.json['url']).status_code, 200)
            token = response.json['workspace']
            self.assertEqual(len(workspace.get_workspace(token)['records']), 0)
            status = self.client.get('/load/' + token).json
            self.assertEqual((status['state'], status['valid']), ('running', 0))
            self.assertNotIn('_pending', status)
            self.assertNotIn('_archives', status)

    def test_first_50_games_available_before_older_archive_download(self):
        token = self.new_job(100)
        first = [record('1. e4 e5 1-0', str(i)) for i in range(50)]
        second = [record('1. d4 d5 1-0', str(i + 50)) for i in range(50)]
        def fetch(url):
            if url == ARCHIVES:
                return {'archives': [OLD, NEW]}
            if url == NEW:
                return {'games': first}
            data = workspace.get_workspace(token)
            self.assertEqual(len(data['records']), 50)
            self.assertEqual(self.client.get('/workspace-data', query_string={'workspace': token}).json['games_analyzed'], 50)
            self.assertEqual(len(self.client.post('/position', json={'workspace': token, 'fen': chess.STARTING_FEN}).json['games']), 50)
            return {'games': second}
        with patch('loading.fetch_json', side_effect=fetch):
            loading.run_loading(token)
        status = loading.loading_status(token)
        self.assertEqual((status['state'], status['valid'], status['processed']), ('done', 100, 100))
        self.assertEqual(len(workspace.get_workspace(token)['records']), 100)

    def test_duplicates_unreadable_and_exclusions_have_real_counters(self):
        token = self.new_job(100)
        good = record('1. e4 e5 1-0', 'good')
        bad = record('*', 'empty')
        games = [good, bad, good, dict(rules='chess960', pgn='*')]
        with patch('loading.BATCH_SIZE', 2), patch('loading.fetch_json', side_effect=self.fetcher(games)), patch('workspace.chess.pgn.read_game', wraps=chess.pgn.read_game) as parse:
            loading.run_loading(token)
        self.assertEqual(parse.call_count, 2)
        status = loading.loading_status(token)
        self.assertEqual([status[k] for k in ('downloaded', 'retrieved', 'processed', 'valid', 'unreadable', 'duplicates', 'archive_excluded')], [4, 3, 3, 1, 1, 1, 1])
        self.assertTrue(status['exhausted'])

    def test_later_failure_keeps_batch_and_retry_fetches_only_unfinished_archive(self):
        token = self.new_job(2)
        def fetch(url):
            if url == ARCHIVES:
                return {'archives': [OLD, NEW]}
            if url == NEW:
                return {'games': [record('1. e4 e5 1-0', 'a')]}
            raise requests.Timeout('network timeout')
        with patch('loading.fetch_json', side_effect=fetch), self.assertLogs('loading', level='ERROR'):
            loading.run_loading(token)
        self.assertEqual(len(workspace.get_workspace(token)['records']), 1)
        self.assertEqual(loading.loading_status(token)['state'], 'error')
        with patch('loading.Thread'):
            loading.resume_loading(token)
        with patch('loading.fetch_json', return_value={'games': [record('1. d4 d5 1-0', 'b')]}) as fetch, patch('workspace.chess.pgn.read_game', wraps=chess.pgn.read_game) as parse:
            loading.run_loading(token)
        fetch.assert_called_once_with(OLD)
        self.assertEqual(parse.call_count, 1)
        self.assertEqual(loading.loading_status(token)['valid'], 2)

    def test_restart_pauses_job_and_recovers_saved_archive_remainder(self):
        token = self.new_job(3)
        games = [record('1. e4 e5 1-0', str(i)) for i in range(3)]
        original_append = workspace.append_games
        def append(*args):
            result = original_append(*args)
            loading.JOBS[token].set()
            return result
        with patch('loading.BATCH_SIZE', 1), patch('loading.fetch_json', side_effect=self.fetcher(games)), patch('loading.append_games', side_effect=append):
            loading.run_loading(token)
        self.assertEqual(loading.loading_status(token)['valid'], 1)
        # Simulate a process dying while its durable job still says running.
        job = storage.read_job(token); job['state'] = 'running'; storage.save_job(token, job)
        workspace.WORKSPACES.clear(); loading.JOBS.clear()
        self.assertEqual(loading.loading_status(token)['state'], 'paused')
        with patch('loading.Thread'):
            loading.resume_loading(token)
        with patch('loading.fetch_json', side_effect=AssertionError('download repeated')):
            loading.run_loading(token)
        self.assertEqual(loading.loading_status(token)['valid'], 3)

    def test_cancel_before_download_retains_empty_workspace(self):
        token = self.new_job()
        loading.loading_status(token, cancel=True)
        with patch('loading.fetch_json', side_effect=AssertionError('cancelled download')):
            loading.run_loading(token)
        self.assertEqual(loading.loading_status(token)['state'], 'paused')
        self.assertEqual(len(workspace.get_workspace(token)['records']), 0)

    def test_increase_requested_count_reuses_pending_archive(self):
        token = self.new_job(1)
        games = [record('1. e4 e5 1-0', str(i)) for i in range(3)]
        with patch('loading.fetch_json', side_effect=self.fetcher(games)):
            loading.run_loading(token)
        with patch('loading.Thread'):
            self.assertEqual(self.client.post('/load/' + token, json={'num_games': 3}).status_code, 200)
        with patch('loading.fetch_json', side_effect=AssertionError('download repeated')):
            loading.run_loading(token)
        self.assertEqual(loading.loading_status(token)['valid'], 3)

    def test_route_validation_capacity_and_polling_does_not_touch_last_access(self):
        for data in [None, [], dict(username='bad/name'), dict(username='Alice', num_games=0)]:
            self.assertEqual(self.client.post('/load', json=data).status_code, 400)
        self.assertEqual(self.client.get('/load/missing').status_code, 404)
        with patch('loading.Thread'):
            first = self.client.post('/load', json=dict(username='Alice')).json['job']
            self.assertEqual(self.client.post('/load', json=dict(username='Bob')).status_code, 202)
            self.assertEqual(self.client.post('/load', json=dict(username='Carol')).status_code, 503)
        accessed = storage.metadata(first)['last_access']
        self.client.get('/load/' + first)
        self.assertEqual(storage.metadata(first)['last_access'], accessed)
        self.assertEqual(self.client.post('/load/' + first, json={'num_games': 0}).status_code, 400)

    def test_archive_url_and_http_failure_are_checked(self):
        with self.assertRaises(ValueError):
            loading.fetch_json('http://example.com/private')
        with patch('loading.requests.get', side_effect=requests.Timeout):
            with self.assertRaises(requests.Timeout):
                loading.fetch_json(NEW)

    def test_archive_stream_has_a_decoded_size_limit(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = [b'{"games":', b'[]}']
        with patch('loading.requests.get', return_value=response):
            self.assertEqual(loading.fetch_json(NEW), {'games': []})
        response.iter_content.return_value = [b'12345']
        with patch('loading.requests.get', return_value=response), patch('loading.MAX_ARCHIVE_BYTES', 4):
            with self.assertRaisesRegex(ValueError, 'memory safety'):
                loading.fetch_json(NEW)

    def test_initial_storage_failure_releases_loader_capacity(self):
        token = self.new_job()
        with patch('loading.storage.read_job', side_effect=[sqlite3.OperationalError('busy'), None]), self.assertLogs('loading', level='ERROR'):
            loading.run_loading(token)
        self.assertNotIn(token, loading.JOBS)
        self.assertEqual(loading.loading_status(token)['state'], 'paused')

    def test_cancelled_partial_batch_does_not_advance_checkpoint(self):
        token = self.new_job(3)
        games = [record('1. e4 e5 1-0', str(i)) for i in range(3)]
        original = workspace.prepare_games
        def prepare(raw, username, callback):
            def progress(**values):
                if values.get('processed') == 1:
                    loading.JOBS[token].set()
                callback(**values)
            return original(raw, username, progress)
        with patch('loading.fetch_json', side_effect=self.fetcher(games)), patch('loading.prepare_games', side_effect=prepare):
            loading.run_loading(token)
        status = loading.loading_status(token)
        self.assertEqual((status['valid'], status['processed'], status['state']), (0, 0, 'paused'))
        self.assertEqual(storage.seen_ids(token), set())
        with patch('loading.Thread'):
            loading.resume_loading(token)
        with patch('loading.fetch_json', side_effect=AssertionError('archive fetched again')):
            loading.run_loading(token)
        self.assertEqual(loading.loading_status(token)['valid'], 3)
