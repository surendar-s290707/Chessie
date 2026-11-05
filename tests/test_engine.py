import unittest
from unittest.mock import Mock, patch

import chess
import chess.engine
import engine_analysis as engine
from app import app


class EngineTests(unittest.TestCase):
    def setUp(self):
        engine.CACHE.clear()

    def test_white_perspective_cache_and_principal_variation(self):
        fake = Mock(id={'name': 'Test engine'})
        fake.analyse.return_value = dict(score=chess.engine.PovScore(chess.engine.Cp(-125), chess.BLACK),
                                        pv=[chess.Move.from_uci('e7e5')], depth=12)
        board = chess.Board(); board.push_san('e4')
        with patch.object(engine, 'ENGINE', fake):
            result = engine.evaluate_position(board)
            self.assertEqual(result['cp'], 125)
            self.assertIsNone(result['mate'])
            self.assertEqual(result['pv'], ['e5'])
            self.assertEqual(engine.evaluate_position(board), result)
            fake.analyse.assert_called_once()
            board.halfmove_clock = 20
            engine.evaluate_position(board)
            self.assertEqual(fake.analyse.call_count, 2)

    def test_signed_mates_and_checkmate_zero(self):
        for score, winner, distance in [(chess.engine.Mate(3), 'white', 3),
                                         (chess.engine.Mate(-2), 'black', -2),
                                         (chess.engine.Mate(0), 'black', 0),
                                         (chess.engine.MateGiven, 'white', 0)]:
            engine.CACHE.clear()
            fake = Mock(id={'name': 'Test engine'})
            fake.analyse.return_value = dict(score=chess.engine.PovScore(score, chess.WHITE))
            with patch.object(engine, 'ENGINE', fake):
                result = engine.evaluate_position(chess.Board())
            self.assertIsNone(result['cp'])
            self.assertEqual((result['mate_winner'], result['mate']), (winner, distance))

    def test_unavailable_engine_and_invalid_route(self):
        with patch.object(engine, 'ENGINE', None), patch('chess.engine.SimpleEngine.popen_uci', side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                engine.evaluate_position(chess.Board())
        with patch('app.get_workspace'), patch('app.evaluate_position', side_effect=RuntimeError('Stockfish unavailable')):
            client = app.test_client()
            self.assertEqual(client.post('/evaluate', json=dict(fen=chess.STARTING_FEN)).status_code, 503)
            self.assertEqual(client.post('/evaluate', json=dict(fen='bad')).status_code, 400)
