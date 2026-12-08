import unittest
from support import DatabaseTestCase
from unittest.mock import patch

import workspace
from app import app
from test_workspace import record
from test_position_index import PATH_A, PATH_B, board_after


class PerspectiveTests(DatabaseTestCase):
    def test_player_color_controls_every_path_and_history_without_reparsing(self):
        raw = []
        for color in ('white', 'black'):
            for i, result in enumerate(('win', 'agreed', 'resigned')):
                path = PATH_A if i % 2 else PATH_B
                item = record(' '.join(path + ['Bb5']) + ' *', color + str(i), color=color)
                item[color]['result'] = result
                raw.append(item)
        workspace.WORKSPACES.clear()
        with patch('workspace.fetch_sample', return_value=raw):
            token = workspace.load_workspace('Alice')
        client = app.test_client()
        with patch('workspace.fetch_sample', side_effect=AssertionError('download')), \
             patch('chess.pgn.read_game', side_effect=AssertionError('parse')):
            for color, total in [('all', 6), ('white', 3), ('black', 3)]:
                args = dict(workspace=token, color=color)
                data = client.post('/position', json=dict(args, fen=board_after(PATH_A).fen())).json
                self.assertEqual(len(data['games']), total)
                self.assertEqual(len(data['paths']), 2)
                self.assertEqual(data['moves'][0]['games'], total)
                self.assertEqual(data['moves'][0]['occurrences'], total)
                for key in ('wins', 'draws', 'losses'):
                    self.assertEqual(data['moves'][0][key], total // 3)
                self.assertEqual(data['moves'][0]['win_pct'], 33.3)
                if color != 'all':
                    self.assertEqual({g['color'] for g in data['games']}, {color})
                report = client.get('/workspace-data', query_string=args).json
                self.assertEqual({g['id'] for g in report['games']}, {g['id'] for g in data['games']})

    def test_nontext_filters_fail_cleanly(self):
        for values in [dict(eco=None), dict(opponents=[]), dict(opponents=4)]:
            with self.assertRaises(ValueError):
                workspace.filters_from(values)
