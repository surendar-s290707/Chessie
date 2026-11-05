import unittest
from unittest.mock import Mock, patch

import requests
import loading
import workspace
from app import app
from test_workspace import record


class LoadingTests(unittest.TestCase):
    def setUp(self):
        workspace.WORKSPACES.clear()
        loading.JOBS.clear()
        self.filters = workspace.filters_from({})

    def new_job(self):
        with patch('loading.Thread'):
            token = loading.start_loading('Alice', self.filters)
        return token, loading.JOBS[token]

    def test_archive_and_processing_counters_are_actual(self):
        good = record('1. e4 e5 1-0', 'good')
        empty = record('*', 'empty')
        unsupported = dict(rules='chess960', pgn='*')
        responses = [Mock(**{'json.return_value': {'archives': ['https://api.chess.com/pub/player/alice/games/2026/10']}}),
                     Mock(**{'json.return_value': {'games': [good, good, empty, unsupported]}})]
        snapshots = []
        values = {}
        def progress(**update):
            values.update(update); snapshots.append(dict(values))
        with patch('workspace.requests.get', side_effect=responses):
            token = workspace.load_workspace('Alice', progress)
        self.assertEqual(values['downloaded'], 4)
        self.assertEqual(values['retrieved'], 3)
        self.assertEqual(values['processed'], 3)
        self.assertEqual(values['valid'], 1)
        self.assertEqual(values['unreadable'], 1)
        self.assertEqual(values['duplicates'], 1)
        self.assertEqual(values['archive_excluded'], 1)
        self.assertEqual(values['archives_done'], 1)
        self.assertEqual(len(workspace.get_workspace(token)['records']), 1)
        self.assertEqual([s['processed'] for s in snapshots if 'processed' in s][:3], [0, 1, 2])

    def test_job_finishes_with_selected_filters_and_reuses_loaded_sample(self):
        token, job = self.new_job()
        with patch('workspace.fetch_sample', return_value=[record('1. e4 e5 1-0','a')]):
            loading.run_loading(job, self.filters)
        status = loading.loading_status(token)
        self.assertEqual(status['state'], 'done')
        self.assertIn('/studio?workspace=', status['url'])
        self.assertEqual(status['selected'], 1)
        _, other = self.new_job()
        with patch('workspace.fetch_sample', side_effect=AssertionError('re-download')):
            loading.run_loading(other, self.filters)
        self.assertTrue(other['reused'])
        self.assertEqual(other['processed'], 1)

    def test_failed_and_cancelled_jobs_never_publish_partial_workspace(self):
        token, job = self.new_job()
        with patch('workspace.fetch_sample', side_effect=requests.Timeout):
            loading.run_loading(job, self.filters)
        self.assertEqual(loading.loading_status(token)['state'], 'error')
        self.assertFalse(workspace.WORKSPACES)
        token, job = self.new_job()
        loading.loading_status(token, cancel=True)
        with patch('workspace.fetch_sample', side_effect=AssertionError('cancelled download')):
            loading.run_loading(job, self.filters)
        self.assertEqual(job['state'], 'cancelled')
        self.assertFalse(workspace.WORKSPACES)

    def test_cancellation_during_processing(self):
        raw = [record('1. e4 e5 1-0', str(i)) for i in range(3)]
        def progress(**values):
            if values.get('processed') == 1:
                raise loading.LoadingCancelled()
        with patch('workspace.fetch_sample', return_value=raw), self.assertRaises(loading.LoadingCancelled):
            workspace.load_workspace('Alice', progress)
        self.assertFalse(workspace.WORKSPACES)

    def test_route_validation_expiration_and_capacity(self):
        client = app.test_client()
        for data in [None, [], dict(username='bad/name'), dict(username='Alice', num_games=0)]:
            self.assertEqual(client.post('/load', json=data).status_code, 400)
        self.assertEqual(client.get('/load/missing').status_code, 404)
        with patch('loading.Thread'):
            self.assertEqual(client.post('/load', json=dict(username='Alice')).status_code, 202)
            self.assertEqual(client.post('/load', json=dict(username='Bob')).status_code, 202)
            self.assertEqual(client.post('/load', json=dict(username='Carol')).status_code, 503)


if __name__ == '__main__':
    unittest.main()
