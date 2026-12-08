import unittest
import os
import tempfile
from unittest.mock import Mock, patch

import chess
import chess.engine
import engine_analysis as engine
from app import app


class EngineTests(unittest.TestCase):
    def setUp(self):
        engine.CACHE.clear()
        engine.HEALTH.clear()

    def test_executable_discovery_and_permissions(self):
        with tempfile.NamedTemporaryFile() as binary:
            with patch.dict(os.environ, {'STOCKFISH_PATH': binary.name}):
                with self.assertRaises(RuntimeError):
                    engine.engine_path()
                os.chmod(binary.name, 0o700)
                self.assertEqual(engine.engine_path(), binary.name)
            with patch.dict(os.environ, {'STOCKFISH_PATH': '', 'RENDER': 'true'}), patch('engine_analysis.shutil.which', return_value=binary.name):
                self.assertEqual(engine.engine_path(), binary.name)

    def test_health_reuses_one_engine_and_checks_real_score(self):
        fake = Mock(id={'name': 'Test engine'})
        fake.analyse.return_value = dict(score=chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE))
        with patch.object(engine, 'ENGINE', None), patch.object(engine, 'engine_path', return_value='/test/stockfish'), patch('chess.engine.SimpleEngine.popen_uci', return_value=fake) as start:
            self.assertTrue(engine.engine_health()['ok'])
            self.assertTrue(engine.engine_health()['ok'])
            start.assert_called_once()
            fake.analyse.assert_called_once()
            fake.configure.assert_called_once_with({'Threads': 1, 'Hash': engine.HASH_MB})

    def test_health_startup_failure_is_unavailable(self):
        with patch.object(engine, 'ENGINE', None), patch.object(engine, 'engine_path', return_value='/test/stockfish'), patch('chess.engine.SimpleEngine.popen_uci', side_effect=OSError('cannot execute')), self.assertLogs('engine_analysis', level='ERROR'):
            response = app.test_client().get('/health/engine')
            self.assertEqual(response.status_code, 503)
            self.assertFalse(response.json['ok'])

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
        with patch.object(engine, 'ENGINE', None), patch.object(engine, 'engine_path', return_value='/test/missing'), patch('chess.engine.SimpleEngine.popen_uci', side_effect=FileNotFoundError):
            with self.assertRaises(engine.EngineFailure) as caught:
                engine.evaluate_position(chess.Board())
            self.assertEqual((caught.exception.code, caught.exception.stage), ('engine_unavailable', 'process_startup'))
        with patch('app.get_workspace'), patch('app.evaluate_position', side_effect=RuntimeError('Stockfish unavailable')):
            client = app.test_client()
            self.assertEqual(client.post('/evaluate', json=dict(fen=chess.STARTING_FEN)).status_code, 503)
            self.assertEqual(client.post('/evaluate', json=dict(fen='bad')).status_code, 400)

    def test_timeout_crash_protocol_and_lock_are_distinct(self):
        for exception, code in [(TimeoutError(), 'engine_timeout'),
                                (chess.engine.EngineTerminatedError('exit -9'), 'engine_crashed'),
                                (KeyError('score'), 'engine_protocol')]:
            fake = Mock(id={'name': 'Test'})
            fake.analyse.side_effect = exception
            with self.subTest(code=code), patch.object(engine, 'ENGINE', fake), self.assertLogs('engine_analysis', level='ERROR'):
                with self.assertRaises(engine.EngineFailure) as caught:
                    engine.evaluate_position(chess.Board())
                self.assertEqual(caught.exception.code, code)
                fake.quit.assert_called_once()
                self.assertFalse(engine.HEALTH)
        lock = Mock()
        lock.acquire.return_value = False
        with patch.object(engine, 'LOCK', lock):
            with self.assertRaises(engine.EngineFailure) as caught:
                engine.evaluate_position(chess.Board())
            self.assertEqual(caught.exception.code, 'engine_busy')

    def test_uci_timeout_stage_and_no_false_ready_health(self):
        with patch.object(engine, 'ENGINE', None), patch.object(engine, 'engine_path', return_value='/test/engine'), patch('chess.engine.SimpleEngine.popen_uci', side_effect=TimeoutError), self.assertLogs('engine_analysis', level='ERROR'):
            result = engine.engine_health()
        self.assertEqual((result['ok'], result['stage'], result['code']), (False, 'uci_handshake', 'engine_timeout'))
        fake = Mock(id={'name': 'No score'})
        fake.analyse.return_value = {}
        with patch.object(engine, 'ENGINE', fake), self.assertLogs('engine_analysis', level='ERROR'):
            result = engine.engine_health()
        self.assertFalse(result['ok'])
        self.assertEqual(result['stage'], 'serialization')

    def test_evaluation_route_preserves_error_code(self):
        with patch('app.get_workspace'), patch('app.evaluate_position', side_effect=engine.EngineFailure('engine_timeout', 'evaluation', 'Timed out')):
            response = app.test_client().post('/evaluate', json={'fen': chess.STARTING_FEN})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json['code'], 'engine_timeout')

    def test_serialization_failure_and_invalid_board_are_not_silent(self):
        fake = Mock(id={'name': 'Malformed'})
        fake.analyse.return_value = {'score': None}
        with patch.object(engine, 'ENGINE', fake), self.assertLogs('engine_analysis', level='ERROR'):
            with self.assertRaises(engine.EngineFailure) as caught:
                engine.evaluate_position(chess.Board())
        self.assertEqual(caught.exception.stage, 'serialization')
        with patch.object(engine, 'start_engine') as start:
            with self.assertRaises(ValueError):
                engine.evaluate_position(chess.Board.empty())
            start.assert_not_called()
