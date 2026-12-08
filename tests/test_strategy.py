"""Small chess structures, mirrored positions, and game-level cohort arithmetic."""
import unittest
from unittest.mock import patch

import chess

from strategy import TERMS, QUESTIONS, position_features, game_snapshot, strategy_report
from test_insight_patterns import prepared


def features(fen):
    board = chess.Board(fen)
    assert board.is_valid()
    return position_features(board, chess.WHITE)


class StrategyTests(unittest.TestCase):
    def test_pawn_structure_and_colours(self):
        board = chess.Board('7k/7p/8/P7/1P6/5P2/5P2/6K1 w - - 0 1')
        self.assertTrue(board.is_valid())
        facts = position_features(board, chess.WHITE)
        self.assertEqual(set(facts['doubled']), {'f2', 'f3'})
        self.assertEqual(set(facts['isolated']), {'f2', 'f3'})
        self.assertEqual(set(facts['protected']), {'a5', 'b4'})
        self.assertEqual(set(facts['connected']), {'a5', 'b4'})
        self.assertIn('islands', facts)
        self.assertIn('semi_open', facts)
        mirrored = position_features(board.mirror(), chess.BLACK)
        for key, squares in facts.items():
            expected = {chess.square_name(chess.square_mirror(chess.parse_square(s))) for s in squares}
            self.assertEqual(set(mirrored[key]), expected, key)

    def test_outpost_challenger_and_geometric_blockade(self):
        facts = features('7k/7p/8/3N4/2P5/8/8/K7 w - - 0 1')
        self.assertIn('d5', facts['knight_outpost'])
        self.assertNotIn('knight_outpost', features('7k/4p3/8/3N4/2P5/8/8/K7 w - - 0 1'))
        self.assertEqual(set(features('7k/8/8/8/3p4/3N4/8/K7 w - - 0 1')['blockade']), {'d4','d3'})

    def test_bishops_and_files(self):
        start = position_features(chess.Board(), chess.WHITE)
        self.assertIn('bishop_pair', start)
        self.assertIn('bad_bishop', start)
        self.assertNotIn('open', start)
        self.assertNotIn('islands', start)
        same_shade = features('7k/8/8/8/8/4B3/8/K1B5 w - - 0 1')
        self.assertNotIn('bishop_pair', same_shade)
        self.assertIn('good_bishop', same_shade)

    def test_move_evidence_and_replay_checkpoint(self):
        r = prepared('1. Ra3 *', fen='7k/8/8/8/8/8/8/R5K1 w - - 0 1')
        self.assertEqual(game_snapshot(r)['motifs']['lift'], ['a3'])
        r = prepared('1... d5 *', color='black', fen='7k/3p4/8/8/4P3/8/8/K7 b - - 0 12')
        snap = game_snapshot(r)
        self.assertEqual((snap['ply'], snap['san'], snap['motifs']['break']), (1, 'd5', ['d5']))
        self.assertEqual(snap['key'], r['_position_keys'][1])
        self.assertIs(snap, game_snapshot(r))
        other = dict(r, color='white')
        other.pop('_strategy_snapshot')
        self.assertIsNone(game_snapshot(other))

    def test_term_coverage_and_missing_observations(self):
        self.assertEqual(len(TERMS), 29)
        self.assertEqual(set(TERMS), set(QUESTIONS))
        report = strategy_report([prepared('1. e4 *', color='black')])
        self.assertEqual((report['games'], report['excluded']), (0,1))
        self.assertTrue(all(not term['examples'] for term in report['terms'].values()))

    def test_common_colour_and_clock_gap_excludes_unmatched_and_unknown(self):
        snapshots, games = [], []
        def add(control, present, result):
            identity = str(len(games))
            snapshots.append(dict(control=control, color='white', motifs={'isolated':['e4']} if present else {},
                                  game_id=identity, ply=1, san='e4', opponent='B', key='fixture'))
            games.append(dict(result=result))
        add('600',True,'win'); add('600',False,'agreed')
        add('60',True,'resigned'); add('60',False,'win')
        add('300',True,'win'); add('600',False,'unknown')
        with patch('strategy.game_snapshot', side_effect=snapshots):
            row = strategy_report(games)['terms']['isolated']
        self.assertEqual(row['overlap_groups'],2)
        self.assertEqual(row['counts']['without']['unknown'],1)
        self.assertAlmostEqual(row['overlap_gap'], -.25)
