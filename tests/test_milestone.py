import unittest
from support import DatabaseTestCase
from unittest.mock import patch

import chess
import workspace
from app import app
from test_workspace import record


def dated_game(ident, day, opponent='Bob', eco='', color='white'):
    game = record('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0', ident, color=color)
    game['pgn'] = game['pgn'].replace('2026.10.01', day)
    if eco:
        game['pgn'] = f'[ECO "{eco}"]\n[Opening "Ruy Lopez"]\n' + game['pgn']
    other = 'black' if color == 'white' else 'white'
    game[other]['username'] = opponent
    game[color]['rating'] = 1200
    game[other]['rating'] = 1350
    return game


class MilestoneTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        workspace.WORKSPACES.clear()
        self.raw = [dated_game('a', '2026.10.01', 'Bob', 'C50'),
                    dated_game('b', '2025.06.20', 'Carol', 'B90', color='black'),
                    dated_game('c', '2024.01.01', 'BOB'),
                    dated_game('d', '????.??.??', 'Dave')]
        with patch('workspace.fetch_sample', return_value=self.raw):
            self.token = workspace.load_workspace('Alice')
        self.data = workspace.get_workspace(self.token)
        self.client = app.test_client()

    def test_each_new_filter_and_combination(self):
        cases = [({'opponents': 'bOb'}, ['a', 'c']), ({'opponents': 'BOB, carol, bob'}, ['a', 'b', 'c']),
                 ({'eco': 'c50'}, ['a']), ({'eco': 'B90'}, ['b']), ({'eco': 'A00'}, []),
                 ({'start_date': '2025-06-20'}, ['a', 'b']), ({'end_date': '2025-06-20'}, ['b', 'c']),
                 ({'start_date': '2025-06-20', 'end_date': '2025-06-20'}, ['b']),
                 ({'year': '2024'}, ['c']), ({'sort': 'oldest'}, ['c', 'b', 'a', 'd']),
                 ({'sort': 'oldest', 'num_games': 1}, ['c']),
                 ({'opponents': 'Carol', 'eco': 'B90', 'year': '2025', 'color': 'black', 'verdict': 'lost'}, ['b'])]
        for filters, expected in cases:
            with self.subTest(filters=filters):
                games = workspace.select_games(self.data, workspace.filters_from(filters))
                self.assertEqual([game['uuid'] for game in games], expected)

    def test_metadata_is_sourced_and_missing_values_not_invented(self):
        record_b = workspace.public_game(self.data['records'][1])
        self.assertEqual(record_b['players'], {'white': {'username': 'Carol', 'rating': 1350}, 'black': {'username': 'Alice', 'rating': 1200}})
        self.assertEqual(record_b['player_rating'], 1200)
        self.assertEqual(record_b['opponent_rating'], 1350)
        self.assertEqual(record_b['eco'], 'B90')
        # The report has a book classification, but absent PGN ECO stays absent.
        self.assertTrue(self.data['records'][2]['_opening'])
        self.assertIsNone(workspace.public_game(self.data['records'][2])['eco'])
        raw = record('1. e4 e5 1-0', 'missing')
        raw['pgn'] = '[WhiteElo "?"]\n[BlackElo "1560"]\n' + raw['pgn']
        games, _ = workspace.prepare_games([raw], 'Alice')
        self.assertIsNone(games[0]['players']['white']['rating'])
        self.assertEqual(games[0]['players']['black']['rating'], 1560)

    def test_filtered_summary_tree_history_and_review_agree(self):
        args = dict(workspace=self.token, opponents='Carol', eco='B90', year='2025')
        with patch('workspace.fetch_sample', side_effect=AssertionError('download')), patch('chess.pgn.read_game', side_effect=AssertionError('parse')):
            report = self.client.get('/workspace-data', query_string=args).json
            position = self.client.post('/position', json=args).json
            self.assertEqual(report['games_analyzed'], 1)
            self.assertEqual([g['id'] for g in report['games']], [g['id'] for g in position['games']])
            replay = self.client.get('/game', query_string=dict(args, id=report['games'][0]['id'])).json
            self.assertEqual(replay['moves'], self.data['records'][1]['_moves'])
            self.assertEqual(replay['game']['color'], 'black')
            self.assertEqual(replay['game']['players']['black']['username'], 'Alice')
            self.assertEqual(position['moves'][0]['losses'], 1)
            self.assertEqual(report['skipped'], 0)

    def test_opening_selection_recomputes_report_and_filters_every_panel(self):
        other = dated_game('other', '2026.11.01')
        other['pgn'] = '[Date "2026.11.01"]\n\n1. d4 d5 2. c4 1-0'
        with patch('workspace.fetch_sample', return_value=self.raw + [other]):
            workspace.WORKSPACES.clear()
            token = workspace.load_workspace('Alice')
        args = dict(workspace=token, opening='Ruy Lopez', opening_scope='group')
        report = self.client.get('/workspace-data', query_string=args).json
        position = self.client.post('/position', json=args).json
        self.assertEqual(report['games_analyzed'], 4)
        self.assertEqual(report['filtered_count'], 5)
        self.assertEqual(len(position['games']), 4)
        self.assertEqual(list(report['grouped_openings']), ['Ruy Lopez'])
        args['opening'] = report['games'][0]['opening']; args['opening_scope'] = 'exact'
        self.assertEqual(self.client.get('/workspace-data', query_string=args).json['games_analyzed'], 4)
        args['opponents'] = 'Nobody'
        self.assertEqual(self.client.get('/workspace-data', query_string=args).json['opening'], '')

    def test_continuation_results_count_each_game_once(self):
        raw = [record('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 1-0', str(i)) for i in range(4)]
        for item, result in zip(raw, ['win', 'agreed', 'resigned', 'unrecognised']):
            item['white']['result'] = result
        games, _ = workspace.prepare_games(raw, 'Alice')
        result = workspace.position_history(games + games, chess.Board())
        self.assertEqual(result['occurrences'], 8)
        self.assertEqual(len(result['games']), 4)
        self.assertEqual(result['moves'], [dict(move='Nf3', games=4, occurrences=8, wins=1, draws=1, losses=1, unknown=1,
                                              win_pct=25.0, draw_pct=25.0, loss_pct=25.0)])

    def test_invalid_filters_are_rejected(self):
        for values in [dict(eco='Z90'), dict(year='twenty'), dict(start_date='2026-02-30'),
                       dict(start_date='2026-10-01', end_date='2025-01-01'), dict(opponents='bob/<script>'), dict(sort='random')]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                workspace.filters_from(values)


if __name__ == '__main__':
    unittest.main()
