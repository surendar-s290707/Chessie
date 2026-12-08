"""Full FEN validation uses python-chess, never string-based chess rules."""
import unittest
from unittest.mock import patch

import chess
from app import app, validated_board
from position_tree import canonical_position_key


class FenTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        workspace = patch('app.get_workspace', return_value={})
        workspace.start()
        self.addCleanup(workspace.stop)

    def test_positions_preserve_all_six_fields(self):
        positions = [
            chess.STARTING_FEN,
            'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 12 23',
            'r3k2r/8/8/8/8/8/8/R3K2R w Kq - 7 12',
            '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 10',
            '4k3/P7/8/8/8/8/8/4K3 w - - 0 10',
            '4k3/8/8/8/8/8/4r3/4K3 w - - 7 30',
            '7k/6Q1/5K2/8/8/8/8/8 b - - 0 40',
            # A legal double push target is retained even without a legal capture.
            'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1',
        ]
        for fen in positions:
            with self.subTest(fen=fen):
                response = self.client.post('/validate-fen', json={'fen': fen})
                self.assertEqual(response.status_code, 200, response.json)
                self.assertEqual(response.json['fen'], fen)
                with patch('app.evaluate_position', return_value={'cp': 0}) as evaluate:
                    self.assertEqual(self.client.post('/evaluate', json={'fen': fen}).status_code, 200)
                    self.assertEqual(evaluate.call_args.args[0].fen(en_passant='fen'), fen)

    def test_invalid_fen_never_reaches_engine(self):
        for fen in ['bad', '', None, 5, '8/8/8/8/8/8/8/8 w - - 0 1',
                    '4k3/8/8/8/8/8/8/4K3 w - - 0 0',
                    '4k3/8/8/8/8/8/8/4K3 w KQ - 0 1',
                    '4k3/8/8/8/8/8/8/4K3 w - d6 0 1']:
            with self.subTest(fen=fen), patch('app.evaluate_position') as engine:
                self.assertEqual(self.client.post('/validate-fen', json={'fen': fen}).status_code, 400)
                self.assertEqual(self.client.post('/position', json={'fen': fen}).status_code, 400)
                response = self.client.post('/evaluate', json={'fen': fen})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json['code'], 'invalid_fen')
                engine.assert_not_called()

    def test_validation_does_not_invent_game_history(self):
        response = self.client.post('/validate-fen', json={'fen': chess.STARTING_FEN})
        self.assertEqual(set(response.json), {'fen'})
        board = validated_board('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 10')
        self.assertTrue(board.has_legal_en_passant())
        self.assertEqual(board.move_stack, [])
        other = board.copy(); other.ep_square = None
        self.assertNotEqual(canonical_position_key(board), canonical_position_key(other))
