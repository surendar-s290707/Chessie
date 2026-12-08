import time
from unittest.mock import patch

import chess
import storage
import workspace
from position_tree import build_position_index
from support import DatabaseTestCase
from test_workspace import record


class PersistenceTests(DatabaseTestCase):
    def add(self, token, raw):
        games, _ = workspace.prepare_games(raw, 'Alice')
        return workspace.append_games(token, games, [workspace.game_identity(g) for g in raw])

    def test_recovery_without_network_or_pgn_parsing(self):
        token = workspace.create_workspace('Alice')
        self.add(token, [record('1. e4 e5 2. Nf3 Nc6 1-0', 'a')])
        before = workspace.get_workspace(token)
        workspace.WORKSPACES.clear()
        with patch('chess.pgn.read_game', side_effect=AssertionError('reparse')), patch('requests.get', side_effect=AssertionError('download')):
            after = workspace.get_workspace(token)
        self.assertEqual(before['records'], after['records'])
        self.assertEqual(before['position_index'], after['position_index'])

    def test_idle_access_refresh_and_maximum_lifetime(self):
        token = workspace.create_workspace('Alice')
        start = storage.metadata(token)['created']
        with patch('storage.time.time', return_value=start + storage.IDLE_SECONDS - 1):
            workspace.get_workspace(token)
        with patch('storage.time.time', return_value=start + storage.IDLE_SECONDS + 1):
            workspace.get_workspace(token)
        with patch('storage.time.time', return_value=start + storage.MAX_SECONDS + 1):
            with self.assertRaisesRegex(LookupError, 'expired'):
                workspace.get_workspace(token)

    def test_cleanup_cascades_but_respects_live_job_lease(self):
        token = workspace.create_workspace('Alice')
        self.add(token, [record('1. e4 e5 1-0', 'a')])
        with storage.connection() as db:
            db.execute('UPDATE workspaces SET last_access=?', (time.time() - storage.IDLE_SECONDS - 1,))
        storage.save_job(token, {'state': 'running'})
        self.assertEqual(storage.cleanup(), [])
        storage.save_job(token, {'state': 'paused'})
        self.assertEqual(storage.cleanup(), [token])
        self.assertEqual(storage.read_games(token), [])
        self.assertIsNone(storage.read_job(token))

    def test_incremental_index_equals_full_index_and_retries_are_idempotent(self):
        token = workspace.create_workspace('Alice')
        a = record('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 1-0', 'a')
        b = record('1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5 1-0', 'b', color='black')
        self.add(token, [a]); self.add(token, [b]); self.add(token, [a, b])
        data = workspace.get_workspace(token)
        self.assertEqual(len(data['records']), 2)
        self.assertEqual(data['position_index'], build_position_index(data['records']))
        board = chess.Board()
        for san in data['records'][0]['_moves']:
            board.push_san(san)
        result = workspace.position_history(data['records'], board, data['position_index'])
        self.assertEqual(len(result['games']), 2)
        self.assertEqual(len(result['paths']), 2)
        self.assertEqual(result['results'], {'won': 1, 'lost': 1})

    def test_memory_eviction_does_not_expire_persisted_workspace(self):
        first = workspace.create_workspace('Alice')
        workspace.get_workspace(first)
        for _ in range(workspace.MAX_WORKSPACES):
            workspace.get_workspace(workspace.create_workspace('Bob'))
        self.assertNotIn(first, workspace.WORKSPACES)
        self.assertEqual(workspace.get_workspace(first)['username'], 'Alice')

    def test_batch_rolls_back_games_if_checkpoint_write_fails(self):
        token = workspace.create_workspace('Alice')
        raw = record('1. e4 e5 1-0', 'a')
        games, _ = workspace.prepare_games([raw], 'Alice')
        with patch('storage.write_job', side_effect=RuntimeError('write failure')):
            with self.assertRaises(RuntimeError):
                workspace.append_games(token, games, [games[0]['id']], {'state': 'running'})
        self.assertEqual(storage.read_games(token), [])
        self.assertEqual(workspace.get_workspace(token)['revision'], 0)

    def test_abandoned_job_lease_does_not_prevent_expiry_forever(self):
        token = workspace.create_workspace('Alice')
        now = time.time()
        with storage.connection() as db:
            db.execute('UPDATE workspaces SET last_access=?', (now - storage.IDLE_SECONDS - 1,))
        storage.save_job(token, {'state': 'running'})
        with patch('storage.time.time', return_value=now + 100):
            self.assertEqual(storage.cleanup(), [token])
