"""Position identity and Studio integration regressions, using legal small games."""
import unittest
from support import DatabaseTestCase
from unittest.mock import patch

import chess
import workspace
from app import app
from position_tree import canonical_position_key, build_position_index
from test_workspace import record

PATH_A = ['e4', 'e5', 'Nf3', 'Nc6', 'Nc3', 'Nf6']
PATH_B = ['Nf3', 'Nf6', 'Nc3', 'Nc6', 'e4', 'e5']


def board_after(moves):
    board = chess.Board()
    for move in moves:
        board.push_san(move)
    return board


class PositionIndexTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.raw = [record(' '.join(PATH_A + ['Bb5', 'Bb4']) + ' 1-0', 'a'),
                    record(' '.join(PATH_B + ['Bb5', 'Bc5']) + ' 1-0', 'b', color='black')]
        self.games, skipped = workspace.prepare_games(self.raw, 'Alice')
        self.assertEqual(skipped, 0)
        self.index = build_position_index(self.games)

    def test_four_knights_share_node_but_keep_both_paths(self):
        first, second = board_after(PATH_A), board_after(PATH_B)
        # Halfmove counters differ naturally in the two examples.
        self.assertNotEqual(first.fen(), second.fen())
        key = canonical_position_key(first)
        self.assertEqual(key, canonical_position_key(second))
        node = self.index[key]
        self.assertEqual(set(node['games']), {g['id'] for g in self.games})
        self.assertEqual(node['moves']['Bb5'], {g['id'] for g in self.games})
        result = workspace.position_history(self.games, second, self.index)
        self.assertEqual({tuple(path['moves']) for path in result['paths']}, {tuple(PATH_A), tuple(PATH_B)})
        self.assertEqual(result['results'], {'won': 1, 'lost': 1})
        self.assertEqual(result['colors'], {'white': 1, 'black': 1})
        for path in result['paths']:
            self.assertEqual(canonical_position_key(board_after(path['moves'])), key)
            self.assertEqual(path['games'], 1)
            self.assertEqual(len(path['game_ids']), 1)

    def test_identity_preserves_chess_state_and_ignores_counters(self):
        original = chess.Board()
        counters = original.copy()
        counters.halfmove_clock, counters.fullmove_number = 73, 104
        self.assertEqual(canonical_position_key(original), canonical_position_key(counters))
        for rights in [chess.BB_A1, chess.BB_H1, chess.BB_A8, chess.BB_H8]:
            changed = original.copy()
            changed.castling_rights &= ~rights
            self.assertNotEqual(canonical_position_key(original), canonical_position_key(changed))
        changed = original.copy()
        changed.turn = not changed.turn
        self.assertNotEqual(canonical_position_key(original), canonical_position_key(changed))
        changed = original.copy()
        changed.remove_piece_at(chess.A2)
        self.assertNotEqual(canonical_position_key(original), canonical_position_key(changed))

    def test_legal_illegal_and_pinned_en_passant(self):
        for fen, legal in [
            ('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', True),
            ('4k3/8/8/3p4/8/8/8/4K3 w - d6 0 1', False),
            # e5 pawn is pinned by the rook: pseudo-legal EP is not legal EP.
            ('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', False),
            ('4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 1', True),
        ]:
            with self.subTest(fen=fen):
                board = chess.Board(fen)
                self.assertTrue(board.is_valid())
                self.assertEqual(board.has_legal_en_passant(), legal)
                without = board.copy()
                without.ep_square = None
                self.assertEqual(canonical_position_key(board) != canonical_position_key(without), legal)

    def test_repetitions_and_duplicate_records_do_not_inflate_games(self):
        games, _ = workspace.prepare_games([record('1. Nf3 Nf6 2. Ng1 Ng8 3. e4 e5 1-0', 'repeat')], 'Alice')
        index = build_position_index(games + games)
        result = workspace.position_history(games + games, chess.Board(), index)
        self.assertEqual(len(result['games']), 1)
        self.assertEqual(result['occurrences'], 2)
        self.assertEqual(len(result['paths']), 2)
        self.assertEqual({entry['move']: entry['games'] for entry in result['moves']}, {'Nf3': 1, 'e4': 1})
        self.assertEqual(result['results'], {'won': 1})
        terminal = workspace.position_history(games, board_after(['Nf3', 'Nf6', 'Ng1', 'Ng8', 'e4', 'e5']), index)
        self.assertEqual(len(terminal['games']), 1)
        self.assertEqual(terminal['moves'], [])

    def test_opening_labels_belong_to_paths_not_canonical_identity(self):
        book = [dict(name='Four Knights path A', eco='C47', moves=' '.join(PATH_A)),
                dict(name='Four Knights path B', eco='C46', moves=' '.join(PATH_B)),
                dict(name='Unreached line', eco='C49', moves=' '.join(PATH_A + ['Bb5', 'Nd4']))]
        workspace.opening_prefix_tree.cache_clear()
        try:
            with patch('workspace.OPENING_BOOK', book):
                games, _ = workspace.prepare_games(self.raw, 'Alice')
            result = workspace.position_history(games, board_after(PATH_A))
            self.assertEqual({label['name'] for label in result['openings']}, {'Four Knights path A', 'Four Knights path B'})
            for path in result['paths']:
                expected = 'Four Knights path A' if path['moves'] == PATH_A else 'Four Knights path B'
                self.assertEqual([label['name'] for label in path['openings']], [expected])
            earlier = workspace.position_history(games, board_after(PATH_A[:4]))
            self.assertEqual(earlier['openings'], [])
            self.assertTrue(all(path['openings'] == [] for path in earlier['paths']))
        finally:
            workspace.opening_prefix_tree.cache_clear()

    def test_routes_reuse_index_and_filter_all_paths(self):
        workspace.WORKSPACES.clear()
        with patch('workspace.fetch_sample', return_value=self.raw):
            token = workspace.load_workspace('Alice')
        client = app.test_client()
        args = dict(workspace=token, fen=board_after(PATH_A).fen())
        with patch('chess.pgn.read_game', side_effect=AssertionError('PGN reparsed')), \
             patch('workspace.fetch_sample', side_effect=AssertionError('Archive fetched')), \
             patch('workspace.build_position_index', side_effect=AssertionError('Index rebuilt')):
            data = client.post('/position', json=args).json
            self.assertEqual(len(data['games']), 2)
            self.assertEqual(len(data['paths']), 2)
            selected = client.post('/position', json=dict(args, verdict='lost')).json
            self.assertEqual(len(selected['games']), 1)
            self.assertEqual(selected['paths'][0]['moves'], PATH_B)
            self.assertEqual(selected['moves'], [dict(move='Bb5', games=1, occurrences=1, wins=0, draws=0, losses=1, unknown=0, win_pct=0.0, draw_pct=0.0, loss_pct=100.0)])
            self.assertEqual(client.get('/workspace-data', query_string=dict(workspace=token, verdict='won')).json['games_analyzed'], 1)


class VerdictTests(DatabaseTestCase):
    def test_all_verdict_options_for_both_player_colors(self):
        for color in ['white', 'black']:
            raw = []
            for code in workspace.LOSS_RESULTS:
                for outcome in ['won', 'lost']:
                    item = record('1. e4 e5 1-0', outcome + code, color=color)
                    opponent = 'black' if color == 'white' else 'white'
                    item[color]['result'] = 'win' if outcome == 'won' else code
                    item[opponent]['result'] = code if outcome == 'won' else 'win'
                    raw.append(item)
            for code in workspace.DRAW_RESULTS:
                item = record('1. e4 e5 1/2-1/2', 'draw' + code, color=color)
                item['white']['result'] = item['black']['result'] = code
                raw.append(item)
            games, _ = workspace.prepare_games(raw, 'Alice')
            for option, _ in workspace.VERDICT_OPTIONS:
                with self.subTest(color=color, option=option):
                    filtered = workspace.select_games(dict(records=games), workspace.filters_from(dict(verdict=option)))
                    expected = 16 if option == 'all' else 5 if option in ('won', 'lost') else 6 if option == 'draw' else 1
                    self.assertEqual(len(filtered), expected)
            with self.assertRaises(ValueError):
                workspace.filters_from(dict(verdict='invented'))

    def test_group_and_exact_opening_selection_after_shared_filters(self):
        raw = [record('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0', 'a'),
               record('1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6 1-0', 'b')]
        games, _ = workspace.prepare_games(raw, 'Alice')
        self.assertEqual(len(workspace.select_games(dict(records=games), workspace.filters_from({}), 'Ruy Lopez', 'group')), 2)
        name = games[0]['opening']
        self.assertEqual(len(workspace.select_games(dict(records=games), workspace.filters_from({}), name)), 1)
        self.assertEqual(len(workspace.select_games(dict(records=games), workspace.filters_from(dict(num_games=1)), 'Ruy Lopez', 'group')), 1)
        with self.assertRaises(ValueError):
            workspace.select_games(dict(records=games), workspace.filters_from({}), '', 'invalid')


if __name__ == '__main__':
    unittest.main()
