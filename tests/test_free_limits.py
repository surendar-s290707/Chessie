import os
import unittest
from unittest.mock import patch

from app import app
from workspace import filters_from


class FreeLimitTests(unittest.TestCase):
    def test_free_limits_are_visible_and_enforced(self):
        with patch('app.SAMPLE_LIMIT', 200), patch('workspace.SAMPLE_LIMIT', 200), patch.dict(os.environ, {'CHESSIE_EPHEMERAL': '1'}):
            page = app.test_client().get('/').get_data(as_text=True)
            self.assertIn('200 games', page)
            self.assertNotIn('500 games', page)
            self.assertIn('restarts clear loaded games', page)
            self.assertEqual(filters_from({'num_games': 200})['num_games'], 200)
            response = app.test_client().post('/load', json={'username': 'Alice', 'num_games': 201})
            self.assertEqual(response.status_code, 400)
            self.assertIn('200', response.json['error'])

    def test_studio_has_manual_position_controls_and_temporary_notice(self):
        with patch('app.get_workspace', return_value={'username':'Alice', 'fetched':0, 'skipped':0}), patch.dict(os.environ, {'CHESSIE_EPHEMERAL': '1'}):
            response = app.test_client().get('/studio?workspace=test')
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('id="fen-form"', page)
        self.assertIn('id="restore-position"', page)
        self.assertIn('Temporary workspace', page)
        self.assertNotIn('Behavior rates', page)
