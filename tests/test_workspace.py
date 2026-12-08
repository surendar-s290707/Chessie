import contextlib
import io
import unittest
from support import DatabaseTestCase
from unittest.mock import patch

import chess
import chessie
import workspace
from app import app


def record(moves, ident, color='white', time_class='rapid', rated=True):
    white, black = ('Alice', 'Bob') if color == 'white' else ('Bob', 'Alice')
    return dict(pgn=f'[Date "2026.10.01"]\n\n{moves}', uuid=ident,
                white=dict(username=white, result='win'), black=dict(username=black, result='resigned'),
                rules='chess', time_class=time_class, time_control='600', rated=rated,
                url=f'https://www.chess.com/game/live/{ident}')


class WorkspaceTests(DatabaseTestCase):
    def test_average_length_is_plies_with_hand_checkable_example(self):
        raw = [record('1. e4 e5 2. Nf3 1-0', 'short'),
               record('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 1-0', 'long')]
        token = workspace.create_workspace('Alice')
        records, _ = workspace.prepare_games(raw, 'Alice')
        workspace.append_games(token, records, [game['id'] for game in records])
        result = workspace.summary(workspace.get_workspace(token), workspace.filters_from({}))
        self.assertEqual(result['games_analyzed'], 2)
        self.assertEqual(result['avg_game_length'], 5.5)  # (3 + 8) / 2 plies

    def setUp(self):
        super().setUp()
        workspace.WORKSPACES.clear()
        self.raw = [record('1. e4 e5 2. Nf3 Nc6 3. Bb5 1-0', '1'),
                    record('1. Nf3 Nc6 2. e4 e5 3. Bb5 1-0', '2', 'black', 'blitz', False),
                    record('1. d4 d5 2. c4 1-0', '3', time_class='daily')]
        self.client = app.test_client()
        with patch('workspace.fetch_sample', return_value=self.raw):
            self.token = workspace.load_workspace('Alice')
        self.filters = workspace.filters_from({})

    def test_landing_submission_reuses_collection(self):
        with patch('workspace.fetch_sample') as fetch, patch('app.start_loading', return_value=self.token) as start:
            self.assertEqual(self.client.get('/').status_code, 200)
            response = self.client.get('/analyze?username=Alice&color=black&rated=unrated')
            self.assertEqual(response.status_code, 302)
            self.assertIn('color=black', response.location)
            page = self.client.get(response.location)
            self.assertIn(b'Opening Analysis', page.data)
            self.assertIn(b'Alice', page.data)
            fetch.assert_not_called()
        self.assertEqual(self.client.get('/analyze?username=<script>').status_code, 400)

    def test_supported_filters(self):
        data = workspace.get_workspace(self.token)
        cases = [({'color': 'black'}, ['2']), ({'rated': 'unrated'}, ['2']),
                 ({'rated': 'rated'}, ['1', '3']), ({'time_class': 'daily'}, ['3']),
                 ({'time_class': 'blitz'}, ['2']), ({'num_games': 1}, ['1']),
                 ({'time_class': 'bullet'}, [])]
        for values, expected in cases:
            with self.subTest(values=values):
                games = workspace.select_games(data, workspace.filters_from(values))
                self.assertEqual([g['uuid'] for g in games], expected)
        response = self.client.get('/workspace-data', query_string=dict(workspace=self.token, time_class='bullet'))
        self.assertIn('error', response.json)

    def test_metrics_match_existing_analyzer(self):
        data = workspace.get_workspace(self.token)
        with patch('chessie.get_games', return_value=self.raw), contextlib.redirect_stdout(io.StringIO()):
            original = chessie.analyze_openings('Alice')
        current = workspace.summary(data, self.filters)
        for key in original:
            if key not in ('tree', 'white_tree', 'black_tree'):
                self.assertEqual(original[key], current[key], key)

    def test_position_transpositions_terminal_and_opening(self):
        board = chess.Board()
        for move in ['e4', 'e5', 'Nf3', 'Nc6']:
            board.push_san(move)
        args = dict(workspace=self.token, fen=board.fen())
        result = self.client.post('/position', json=args).json
        self.assertEqual(len(result['games']), 2)
        self.assertEqual(result['moves'], [dict(move='Bb5', games=2, occurrences=2, wins=1, draws=0, losses=1, unknown=0, win_pct=50.0, draw_pct=0.0, loss_pct=50.0)])
        for game in result['games']:
            for field in ['opponent', 'date', 'color', 'result', 'time_control', 'opening', 'link']:
                self.assertTrue(game[field])
        args['opening'] = result['games'][0]['opening']
        filtered = self.client.post('/position', json=args).json
        self.assertTrue(all(g['opening'] == args['opening'] for g in filtered['games']))
        board.push_san('Bb5'); args.update(fen=board.fen(), opening='')
        self.assertEqual(len(self.client.post('/position', json=args).json['games']), 2)

    def test_position_identity(self):
        board = chess.Board(); board.push_san('e4')
        other = chess.Board(board.fen(en_passant='fen'))
        self.assertEqual(workspace.position_key(board), workspace.position_key(other))
        other.turn = not other.turn
        self.assertNotEqual(workspace.position_key(board), workspace.position_key(other))
        other = board.copy(); other.castling_rights = 0
        self.assertNotEqual(workspace.position_key(board), workspace.position_key(other))
        board = chess.Board('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
        other = board.copy(); other.ep_square = None
        self.assertNotEqual(workspace.position_key(board), workspace.position_key(other))

    def test_repetition_lists_game_once(self):
        games, _ = workspace.prepare_games([record('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 1-0', '4')], 'Alice')
        result = workspace.position_history(games, chess.Board())
        self.assertEqual(len(result['games']), 1)
        self.assertEqual(result['moves'], [dict(move='Nf3', games=1, occurrences=2, wins=1, draws=0, losses=0, unknown=0, win_pct=100.0, draw_pct=0.0, loss_pct=0.0)])

    def test_filters_position_and_review_use_same_games_without_reparse(self):
        with patch('chess.pgn.read_game', side_effect=AssertionError('Unexpected parse')), patch('workspace.fetch_sample', side_effect=AssertionError('Unexpected fetch')):
            query = dict(workspace=self.token, color='black')
            self.assertEqual(self.client.get('/workspace-data', query_string=query).json['games_analyzed'], 1)
            history = self.client.post('/position', json=query).json
            self.assertEqual([g['color'] for g in history['games']], ['black'])
            game = history['games'][0]
            replay = self.client.get('/game', query_string=dict(query, id=game['id'])).json
            board = chess.Board(replay['initial_fen'])
            for move in replay['moves']: board.push_san(move)
            self.assertEqual(len(board.move_stack), 5)
            self.assertEqual(self.client.get('/game', query_string=dict(query, id='0')).status_code, 400)

    def test_fetch_once_and_network_failure(self):
        class Response:
            def __init__(self, payload): self.payload = payload
            def raise_for_status(self): pass
            def json(self): return self.payload
        responses = [Response({'archives': ['https://api.chess.com/pub/player/alice/games/2026/10']}),
                     Response({'games': self.raw})]
        with patch('workspace.requests.get', side_effect=responses) as get:
            games = workspace.fetch_sample('Alice')
            self.assertEqual(games, list(reversed(self.raw)))
            self.assertEqual(get.call_count, 2)
            self.assertEqual(get.call_args.kwargs['timeout'], (5, 20))
        import requests
        with patch('workspace.fetch_sample', side_effect=requests.Timeout()):
            with patch('loading.Thread'):
                self.assertEqual(self.client.get('/analyze?username=Other').status_code, 302)

    def test_invalid_games_are_visible_as_exclusions(self):
        with patch('chess.pgn.LOGGER.error'):
            games, skipped = workspace.prepare_games([
                record('1. e4 e5 2. Bh6 1-0', 'bad'),
                record('[Result "1-0"]\n\n1-0', 'empty'), self.raw[0], self.raw[0]], 'Alice')
        self.assertEqual(len(games), 1)
        self.assertEqual(skipped, 2)

    def test_errors_and_expiry(self):
        self.assertEqual(self.client.post('/position', json=[]).status_code, 400)
        self.assertEqual(self.client.post('/position', json=dict(workspace=self.token, fen='bad')).status_code, 400)
        self.assertEqual(self.client.get('/workspace-data?workspace=missing').status_code, 400)
        import storage
        with storage.connection() as db:
            db.execute('UPDATE workspaces SET created=created-? WHERE token=?', (workspace.LIFETIME + 1, self.token))
        self.assertEqual(self.client.get('/studio', query_string=dict(workspace=self.token)).status_code, 400)


if __name__ == '__main__':
    unittest.main()
