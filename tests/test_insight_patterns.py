"""Known positions and small arithmetic examples; no network or real engine."""
import copy
import unittest
from unittest.mock import patch

import chess
import insight_patterns as patterns
import insights
import workspace
from test_workspace import record


def prepared(moves, identity='a', color='white', fen=None):
    raw = record(moves, identity, color)
    if fen:
        raw['pgn'] = f'[SetUp "1"]\n[FEN "{fen}"]\n' + raw['pgn']
    games, skipped = workspace.prepare_games([raw], 'Alice')
    assert not skipped
    return games[0]


class PatternTests(unittest.TestCase):
    def test_midranks_and_hand_computed_spearman(self):
        self.assertEqual(patterns.average_ranks([1, 1, 2, 3]), [1.5, 1.5, 3, 4])
        pairs = [dict(x=x, y=y) for x, y in zip([1, 1, 2, 3], [0, 1, 1, 2])]
        self.assertAlmostEqual(patterns.spearman(pairs), 5 / 6)
        self.assertEqual(patterns.spearman([dict(x=x, y=-x) for x in range(4)]), -1)
        self.assertIsNone(patterns.spearman([dict(x=1, y=y) for y in range(4)]))
        self.assertIsNone(patterns.spearman([]))

    def test_piece_facts_use_account_colour_and_cache_san_replay(self):
        game = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *', color='black')
        with patch.object(chess.Board, 'parse_san', autospec=True, side_effect=chess.Board.parse_san) as parse:
            first = patterns.game_facts(game)
            calls = parse.call_count
            self.assertIs(patterns.game_facts(game), first)
            self.assertEqual(parse.call_count, calls)
        self.assertEqual([row['ply'] for row in first], [2, 4, 6])
        self.assertEqual([row['piece'] for row in first], ['pawn', 'knight', 'pawn'])

    def test_castling_is_one_king_move_and_repeat_is_same_piece(self):
        game = prepared('1. O-O O-O-O 2. Kf2 Kb8 *', fen='r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1')
        facts = patterns.game_facts(game)
        self.assertTrue(facts[0]['castle'])
        self.assertEqual(facts[0]['piece'], 'king')
        self.assertTrue(facts[1]['repeat'])
        self.assertIsNone(facts[0]['repeat'])

    def test_en_passant_is_a_capture_and_promotion_starts_as_pawn(self):
        ep = prepared('1. exd6 Kf7 2. d7 *', fen='4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
        self.assertTrue(patterns.game_facts(ep)[0]['capture'])
        promoted = prepared('1. a8=Q+ Kf7 2. Qa7+ *', fen='4k3/P7/8/8/8/8/8/4K3 w - - 0 1')
        facts = patterns.game_facts(promoted)
        self.assertEqual([row['piece'] for row in facts], ['pawn', 'queen'])
        self.assertTrue(facts[0]['check'])
        self.assertTrue(facts[1]['repeat'])

    def test_familiarity_excludes_future_same_day_and_start_position(self):
        first = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 *', 'first')
        peer = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 *', 'peer')
        later = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 *', 'later')
        later['date'] = '2026-10-02'
        unknown = prepared('1. d4 d5 2. c4 *', 'unknown'); unknown['date'] = ''
        result = patterns.familiarity([later, unknown, peer, first])
        self.assertEqual(result, {later['id']: 1})
        first_keys = {f['key'] for f in patterns.game_facts(first)} - {patterns.START_KEY}
        self.assertEqual(len(first_keys), 2)

    def test_four_knights_transpositions_share_one_decision(self):
        a = prepared('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 4. Bb5 *', 'a')
        b = prepared('1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5 4. d4 *', 'b')
        output = patterns.recurring_positions([a, b], [])
        target = a['_position_keys'][6]
        node = next(row for row in output['shown'] if row['key'] == target)
        self.assertEqual(node['games'], 2)
        self.assertEqual(node['paths'], 2)
        self.assertEqual({c['san'] for c in node['choices']}, {'Bb5', 'd4'})
        self.assertEqual(sum(c['games'] for c in node['choices']), 2)

    def test_decision_pair_requires_different_reviewed_choices_in_distinct_games(self):
        a = prepared('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 4. Bb5 *', 'a')
        b = prepared('1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5 4. d4 *', 'b')
        reviewed = [(a, [dict(ply=7, flagged=True)]), (b, [dict(ply=7, flagged=False)])]
        def pair(games, reviews):
            return patterns.recurring_positions(games, reviews)['shown'][0]['decision_pair']
        self.assertEqual(pair([a, b], reviewed), dict(
            flagged=dict(game_id=a['id'], ply=6, san='Bb5'),
            alternative=dict(game_id=b['id'], ply=6, san='d4')))
        self.assertIsNone(pair([a, b], reviewed[:1]))
        same = prepared('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 4. Bb5 *', 'c')
        self.assertIsNone(pair([a, same], [reviewed[0], (same, reviewed[1][1])]))
        repeat = prepared('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. e4 *')
        self.assertIsNone(pair([repeat], [(repeat, [dict(ply=3, flagged=True), dict(ply=7, flagged=False)])]))

    def test_repeated_occurrences_are_not_extra_games_or_decisions(self):
        moves = '1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. e4 e5 *'
        a, b = prepared(moves, 'a'), prepared(moves, 'b')
        node = patterns.recurring_positions([a, b], [])['shown'][0]
        self.assertEqual(node['games'], 2)
        self.assertEqual(node['occurrences'], 4)
        self.assertEqual(len(node['choices']), 1)
        self.assertEqual(node['choices'][0]['san'], 'Ng1')
        self.assertEqual(node['choices'][0]['games'], 2)

    def test_heatmap_and_game_weighted_quality_do_not_confuse_activity_with_errors(self):
        a = prepared('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 *')
        facts = patterns.game_facts(a)
        reviewed = [(a, [dict(facts[0], flagged=True), dict(facts[1], flagged=False)])]
        row = next(row for row in patterns.piece_patterns([a], reviewed) if row['piece'] == 'knight')
        self.assertEqual(row['moves'], 3)
        self.assertEqual(row['destinations']['f3']['moves'], 2)
        self.assertEqual(row['destinations']['f3']['flagged'], 1)
        self.assertEqual(row['quality']['rate'], .5)
        b = copy.deepcopy(a); b['id'] = 'b'
        combined = patterns.quality_group([(a, [dict(piece='knight', flagged=True, ply=1)]),
                                           (b, [dict(piece='knight', flagged=False)] * 8)], 'piece', 'knight')
        self.assertEqual(combined['rate'], .5)
        self.assertEqual(combined['moves'], 9)

    def test_outcome_score_rating_and_unknowns_remain_distinct(self):
        a = prepared('1. e4 e5 *', 'a', 'black')
        a['players']['black']['rating'] = 1200; a['players']['white']['rating'] = 1500
        b = copy.deepcopy(a); b['id'] = 'b'; b['result'] = 'agreed'
        c = copy.deepcopy(a); c['id'] = 'c'; c['result'] = 'unknown'
        summary = patterns.results([a, b, c])
        self.assertEqual((summary['losses'], summary['draws'], summary['unknown']), (1, 1, 1))
        self.assertEqual(summary['score'], .25)
        groups = patterns.result_groups([a, b, c], 'opponent')
        self.assertEqual(groups[0]['label'], 'Higher rated')
        points = patterns.associations([a, b, c])['rating_gap']['points']
        self.assertEqual([point['y'] for point in points], [0, .5])
        self.assertEqual(points[0]['x'], -300)

    def test_report_deduplicates_and_does_not_start_an_engine(self):
        game = prepared('1. e4 e5 2. Nf3 *')
        with patch('insights.engine_analysis.evaluate_position') as engine, patch('chess.pgn.read_game') as parse:
            report = insights.build_report([game, game])
            engine.assert_not_called(); parse.assert_not_called()
        piece_moves = sum(row['moves'] for row in report['cohorts'][0]['patterns']['pieces'])
        self.assertEqual(piece_moves, 2)
        self.assertTrue(all(row['quality']['rate'] is None for row in report['cohorts'][0]['patterns']['pieces']))

    def test_contexts_separate_forced_mate_and_search_noise(self):
        game = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 *')
        game['_insight'] = dict(rows=[dict(ply=1, category='forced', forced=True),
                                     dict(ply=3, category='allows_mate', forced=False),
                                     dict(ply=5, category='search_inconsistent', forced=False),
                                     dict(ply=7, category='mistake', forced=False)])
        rows = patterns.review_rows(game)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['piece'], 'bishop')
        self.assertTrue(rows[0]['flagged'])

    def test_missing_dates_and_ratings_do_not_become_zero(self):
        game = prepared('1. e4 e5 *'); game['date'] = ''
        report = patterns.associations([game])
        self.assertEqual(report['rating_gap']['games'], 0)
        self.assertEqual(report['familiarity']['games'], 0)
        self.assertIsNone(report['queen_share']['rho'])

    def test_relationship_vectors_keep_unknown_results_and_missing_data(self):
        game = prepared('1. e4 e5 2. Nf3 *'); game['result'] = 'unknown'
        data = patterns.relationship_data([game], [])
        self.assertEqual(len(data['columns']), 15)
        self.assertEqual(len(data['rows']), 1)
        values = data['rows'][0]['values']
        self.assertEqual(values['length'], 1.5)
        self.assertEqual(values['repeat_share'], 0)
        self.assertEqual(values['queen_share'], 0)
        for key in ('outcome', 'rating_gap', 'player_rating', 'opponent_rating',
                    'familiarity', 'move_time', 'flag_rate', 'cp_loss'):
            self.assertIsNone(values[key], key)

    def test_relationships_use_only_compatible_complete_engine_reviews(self):
        games = []
        for identity, complete in [('a', True), ('b', False)]:
            game = prepared('1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *', identity)
            game['_insight'] = dict(method=insights.method_key(), engine='Fixture', complete=complete,
                rows=[dict(ply=1, category='unflagged', forced=False, cp_loss=20, chance_loss=.01),
                      dict(ply=3, category='mistake', forced=False, cp_loss=180, chance_loss=.2),
                      dict(ply=5, category='allows_mate', forced=False, cp_loss=None, chance_loss=None)])
            games.append(game)
        data = insights.build_report(games)['selected']['patterns']['relationship']['rows']
        self.assertEqual(data[0]['values']['flag_rate'], .5)
        self.assertEqual(data[0]['values']['cp_loss'], 100)
        self.assertIsNone(data[1]['values']['cp_loss'])
        self.assertIsNone(data[1]['values']['flag_rate'])

    def test_selected_summary_uses_all_shared_games_not_largest_cohort(self):
        white = prepared('1. e4 e5 2. Nf3 *', 'white')
        black = prepared('1. d4 d5 2. c4 *', 'black', 'black')
        black['time_control'] = '60+2'
        report = insights.build_report([white, black, white])
        selected = report['selected']
        self.assertEqual(selected['results']['games'], 2)
        self.assertEqual(selected['colors'], ['black', 'white'])
        self.assertEqual(selected['color'], 'all')
        self.assertEqual(len(selected['controls']), 2)
        self.assertEqual(sum(row['moves'] for row in selected['patterns']['pieces']), 3)
        self.assertEqual({row['game_id'] for row in selected['patterns']['relationship']['rows']},
                         {white['id'], black['id']})
        self.assertEqual(len(report['pending']), 2)

    def test_empty_shared_selection_has_no_invented_relationship_data(self):
        report = insights.build_report([])
        self.assertEqual(report['selected']['results']['games'], 0)
        self.assertEqual(report['selected']['patterns']['relationship']['rows'], [])
