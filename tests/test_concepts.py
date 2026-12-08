import unittest
from unittest.mock import patch

import chess
import concepts
import workspace
from app import app
from support import DatabaseTestCase
from test_insight_patterns import prepared


class ConceptTests(unittest.TestCase):
    def test_catalog_and_real_move_offsets(self):
        self.assertEqual({k: len(v) for k, v in concepts.SECTIONS.items()},
                         dict(opening=16, middlegame=20, endgame=16, behaviour=14, strategy=29))
        g = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Bxc6 dxc6 5. O-O *')
        for chapter in concepts.SECTIONS:
            rows = concepts.scan_game(g, chapter)
            self.assertLessEqual(rows.keys(), concepts.SECTIONS[chapter].keys())
            for row in rows.values():
                self.assertEqual(row['plies'], sorted(set(row['plies'])))
                self.assertTrue(all(0 <= p <= len(g['_moves']) for p in row['plies']))
        self.assertEqual(concepts.scan_game(g, 'opening')['castle']['plies'], [9])
        self.assertEqual(concepts.scan_game(g, 'middlegame')['exchange']['plies'], [7])
        self.assertEqual(concepts.scan_game(g, 'strategy')['bishop_pair']['plies'], [1, 3, 5, 7])
        self.assertIs(concepts.scan_game(g, 'strategy'), concepts.scan_game(g, 'strategy'))

    def test_transpositions_and_prior_dates_use_only_selected_games(self):
        a = prepared('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 4. Bb5 *','a')
        b = prepared('1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5 4. d4 *','b')
        b['date'] = a['date']
        self.assertEqual(concepts.collection_hits([a,b], 'deviation'), {})
        b['date'] = '2026-11-01'
        self.assertIn(6, concepts.collection_hits([a,b], 'transposition')[a['id']])
        self.assertIn(6, concepts.collection_hits([b,a], 'recognition')[b['id']])
        self.assertIn(7, concepts.collection_hits([b,a], 'deviation')[b['id']])
        self.assertFalse(concepts.collection_hits([b], 'transposition'))

    def test_setup_opposition_promotion_and_stalemate(self):
        g = prepared('1. Kd3 *', fen='8/8/8/4k3/8/4K3/P7/8 w - - 0 1')
        facts = concepts.scan_game(g,'endgame')
        self.assertIn(0, facts['opposition']['plies'])
        self.assertIn(0, facts['square']['plies'])
        g = prepared('1... a1=N *', color='black', fen='7k/8/8/8/8/8/p7/7K b - - 0 1')
        facts = concepts.scan_game(g,'endgame')
        self.assertEqual(facts['under']['plies'],[1])
        self.assertEqual(facts['draw']['plies'],[1])
        self.assertNotIn('book', concepts.scan_game(g,'opening'))
        g = prepared('1. Qg6 *', fen='7k/5K2/8/6Q1/8/8/8/8 w - - 0 1')
        self.assertEqual(concepts.scan_game(g,'endgame')['stale']['plies'], [1])

    def test_mate_error_and_clock_require_actual_evidence(self):
        g = prepared('1. f3 e5 2. g4 Qh4# 0-1')
        with patch('engine_analysis.evaluate_position') as engine:
            result = concepts.scan_game(g, 'behaviour')
            self.assertEqual(result['accuracy']['plies'], [2])
            self.assertIn('Qh4#', result['accuracy']['note'])
            self.assertNotIn('clock_error', result)
            g['_timing'] = {'rows':[dict(ply=1,color='white',seconds=1,remaining=15),
                                     dict(ply=3,color='white',seconds=2,remaining=3)]}
            self.assertEqual(concepts.scan_game(g,'behaviour')['clock_error']['plies'],[2])
            engine.assert_not_called()

    def test_endgame_named_candidates_require_the_geometry(self):
        for key, fen, san in [
            ('lucena','3K4/3P1k2/8/8/8/8/r7/4R3 w - - 0 1','1. Re4'),
            ('philidor','4k3/8/r7/4K3/4P3/8/8/R7 w - - 0 1','1. Rb1')]:
            g = prepared(san+' *',fen=fen)
            self.assertIn(0,concepts.scan_game(g,'endgame')[key]['plies'])


class ConceptRouteTests(DatabaseTestCase):
    def test_route_uses_shared_selection_and_revision_across_pages(self):
        rows = [prepared('1. e4 e5 *',str(i),'white' if i < 32 else 'black') for i in range(33)]
        token = workspace.create_workspace('Alice')
        workspace.append_games(token, rows, [g['id'] for g in rows])
        client = app.test_client()
        page = client.get('/studio',query_string={'workspace':token})
        self.assertIn(b'data-insight-view="behaviour"',page.data)
        self.assertIn(b'js/concepts.js',page.data)
        args = dict(workspace=token,chapter='opening',term='book')
        with patch('engine_analysis.evaluate_position') as engine, patch('chess.pgn.read_game') as parse:
            first = client.get('/insights/concepts',query_string=args).json
            self.assertEqual((first['processed'], first['total'], first['more']), (32,33,True))
            second = client.get('/insights/concepts',query_string=dict(args,offset=32,revision=first['revision'])).json
            self.assertEqual(len(second['rows']),1)
            self.assertFalse(second['more'])
            black = client.get('/insights/concepts',query_string=dict(args,color='black')).json
            self.assertEqual([r['id'] for r in black['rows']], [rows[-1]['id']])
            empty = client.get('/insights/concepts',query_string=dict(args,opening='unknown-fixture')).json
            self.assertEqual(empty['total'],0)
            self.assertEqual(client.get('/insights/concepts',query_string=dict(args,revision=-9)).status_code,409)
            self.assertEqual(client.get('/insights/concepts',query_string=dict(args,chapter='bad')).status_code,400)
            parse.assert_not_called()
            engine.assert_not_called()
