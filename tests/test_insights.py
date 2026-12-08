"""Small, hand-checkable fixtures; no network or installed engine required."""
import copy
import io
import random
from unittest.mock import patch

import chess
import chess.pgn
import clock_data
import insights
import storage
import workspace
from app import app
from support import DatabaseTestCase
from test_workspace import record


def clock_game(identity='clock', color='white'):
    raw = record('1. e4 {[%clk 0:01:00]} e5 {[%clk 0:01:00]} '
                 '2. Nf3 {[%clk 0:00:57]} Nc6 {[%clk 0:00:58]} '
                 '3. Bb5 {[%clk 0:00:49]} a6 {[%clk 0:00:50]} '
                 '4. Ba4 {[%clk 0:00:48]} Nf6 {[%clk 0:00:49]} 1-0', identity, color)
    raw['time_control'] = '60+2'
    raw['pgn'] = '[TimeControl "60+2"]\n' + raw['pgn']
    return raw


def score(cp=0, mate=None, winner=None):
    return dict(cp=cp if mate is None else None, mate=mate, mate_winner=winner,
                engine='Fixture engine', depth=18, pv=[])


class InsightsTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.token = workspace.create_workspace('Alice')
        records, _ = workspace.prepare_games([clock_game()], 'Alice')
        workspace.append_games(self.token, records, [game['id'] for game in records])
        self.record = workspace.get_workspace(self.token)['records'][0]
        self.client = app.test_client()

    def test_increment_and_separate_colour_clocks(self):
        rows = self.record['_timing']['rows']
        self.assertEqual([row['seconds'] for row in rows], [None, None, 5, 4, 10, 10, 3, 3])
        self.assertEqual(rows[2]['remaining'], 60)
        self.assertEqual(rows[3]['color'], 'black')

    def test_missing_clock_breaks_chain_and_invalid_jump_is_not_zero(self):
        parsed = chess.pgn.read_game(io.StringIO('1. e4 {[%clk 0:01:00]} e5 2. Nf3 Nc6 3. Bb5 {[%clk 0:00:40]} a6 4. Ba4 {[%clk 0:00:50]} *'))
        rows = clock_data.extract_clocks(parsed, {'time_control': '60'})['rows']
        self.assertIsNone(rows[4]['seconds'])
        self.assertIsNone(rows[6]['seconds'])
        self.assertEqual(rows[6]['reason'], 'inconsistent_clock')

    def test_unsupported_and_conflicting_time_controls(self):
        parsed = chess.pgn.read_game(io.StringIO(clock_game()['pgn']))
        for control in ('1/86400', '40/7200:3600', '600d5', '?'):
            timing = clock_data.extract_clocks(parsed, {'time_control': control})
            self.assertEqual(timing['status'], 'unsupported_control')
            self.assertTrue(all(row['seconds'] is None for row in timing['rows']))
        self.assertEqual(clock_data.extract_clocks(parsed, {'time_control': '600'})['status'], 'conflicting_control')
        self.assertEqual(clock_data.extract_clocks(parsed, {'time_control': '60+2', 'time_class': 'daily'})['status'], 'unsupported_control')

    def test_black_to_move_fen_clocks_use_actual_turn(self):
        parsed = chess.pgn.read_game(io.StringIO('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/4K3 b - - 0 12"]\n\n12... Kf7 {[%clk 0:01:00]} 13. Kf2 {[%clk 0:01:00]} Kg6 {[%clk 0:00:55]} *'))
        rows = clock_data.extract_clocks(parsed, {'time_control': '60'})['rows']
        self.assertEqual(rows[0]['color'], 'black')
        self.assertEqual(rows[2]['seconds'], 5)

    def test_labeled_losses_are_account_perspective_and_sourced(self):
        self.assertEqual(insights.classify_move(score(0), score(-100), 'white')['category'], 'inaccuracy')
        self.assertEqual(insights.classify_move(score(0), score(-150), 'white')['category'], 'mistake')
        self.assertEqual(insights.classify_move(score(0), score(-200), 'white')['category'], 'blunder')
        white = insights.classify_move(score(80), score(20), 'white')
        black = insights.classify_move(score(-80), score(-20), 'black')
        self.assertEqual(white, black)
        self.assertEqual(white['cp_loss'], 60)
        self.assertEqual(insights.classify_move(score(0), score(20), 'white')['category'], 'search_inconsistent')
        self.assertEqual(insights.classify_move(score(0), score(-500), 'white', True)['category'], 'forced')
        self.assertEqual(insights.classify_move(score(10000), score(9999), 'white')['category'], 'unflagged')

    def test_mates_are_not_invented_centipawns(self):
        result = insights.classify_move(score(), score(mate=-2, winner='black'), 'white')
        self.assertEqual(result['category'], 'allows_mate')
        self.assertIsNone(result['cp_loss'])
        self.assertEqual(insights.classify_move(score(mate=3, winner='white'), score(100), 'white')['category'], 'loses_mate')
        self.assertEqual(insights.classify_move(score(), score(mate=0, winner='white'), 'black')['category'], 'allows_mate')

    def test_wilson_and_empty_outcomes(self):
        low, high = insights.wilson_interval(2, 4)
        self.assertAlmostEqual(low, .15003899, places=6)
        self.assertAlmostEqual(high, .84996101, places=6)
        self.assertIsNone(insights.wilson_interval(0, 0))
        self.assertIsNone(insights.result_summary([])['win_rate'])
        self.assertGreater(insights.wilson_interval(0, 4)[1], 0)

    def test_paired_comparison_weights_games_not_moves(self):
        def prepared(identity, pattern, repeats=1):
            game = copy.deepcopy(self.record); game['id'] = identity
            times, moves = [], []
            # Both paces exist above and below the remaining-clock median.
            for i, (seconds, remaining, flagged) in enumerate(pattern * repeats, 1):
                times.append(dict(ply=i, color='white', seconds=seconds, remaining=remaining))
                moves.append(dict(ply=i, category='blunder' if flagged else 'unflagged', forced=False))
            game['_timing']['rows'] = times
            game['_insight'] = dict(method=insights.method_key(), complete=True, rows=moves, engine='Fixture engine')
            return game
        short = prepared('short', [(1, 10, True), (9, 10, False), (1, 90, False), (9, 90, True)])
        long = prepared('long', [(1, 10, False), (9, 10, True), (1, 90, True), (9, 90, False)], 30)
        less, more = insights.paired_clock_comparison([short])
        self.assertEqual((less['quicker'], less['slower']), (1, 0))
        self.assertEqual((more['quicker'], more['slower']), (0, 1))
        for comparison in insights.paired_clock_comparison([short, long]):
            self.assertEqual(comparison['games'], 2)
            self.assertEqual(comparison['quicker'], .5)
            self.assertEqual(comparison['slower'], .5)
            self.assertEqual(comparison['difference_range'], [-1, 1])
        # All tied times must not fabricate a slower group.
        for row in short['_timing']['rows']:
            row['seconds'] = 1
        self.assertEqual(insights.paired_clock_comparison([short])[0]['games'], 0)

    def test_partial_batches_resume_without_repeating_engine_work(self):
        with patch.object(insights, 'BATCH_MOVES', 1), patch('insights.engine_analysis.evaluate_position', return_value=score()) as evaluate:
            first = insights.analyse_batch(self.token, self.record)
            self.assertFalse(first['complete'])
            self.assertEqual(len(first['rows']), 1)
            self.assertEqual(evaluate.call_count, 2)
            self.assertEqual(insights.build_report([self.record])['cohorts'][0]['reviewed_games'], 0)
            workspace.WORKSPACES.clear()
            recovered = workspace.get_workspace(self.token)['records'][0]
            while not insights.current_review(recovered).get('complete'):
                insights.analyse_batch(self.token, recovered)
            self.assertEqual(evaluate.call_count, 8)
            self.assertEqual([row['ply'] for row in recovered['_insight']['rows']], [1, 3, 5, 7])
            insights.analyse_batch(self.token, recovered)
            self.assertEqual(evaluate.call_count, 8)
            self.assertEqual(insights.build_report([recovered, recovered])['coverage']['games'], 1)

    def test_sample_to_map_practice_and_replay_survives_reload(self):
        args = dict(workspace=self.token, game_id=self.record['id'], mode='sample')
        with patch('insights.engine_analysis.evaluate_position', side_effect=[score(100), score(-200)] * 3) as engine:
            for _ in range(2):
                response = self.client.post('/insights/analyse', json=args)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json['complete'])
                workspace.WORKSPACES.clear()
            self.assertEqual(engine.call_count, 6)
        report = self.client.get('/insights', query_string={'workspace': self.token}).json
        cohort = report['selected']
        self.assertEqual(report['scan_queue'], [])
        self.assertEqual(len(report['pending']), 1)
        self.assertEqual((cohort['reviewed_games'], cohort['sample_moves']), (0, 3))
        self.assertIsNone(cohort['patterns']['relationship']['rows'][0]['values']['flag_rate'])
        example = cohort['examples'][0]
        self.assertEqual(example['scores'][1]['cp'], -200)
        self.assertEqual(len(cohort['notes']['moves']), 3)
        pieces = cohort['patterns']['pieces']
        self.assertEqual(sum(p['quality']['flagged'] for p in pieces), 3)
        for piece in pieces:
            for square, value in piece['destinations'].items():
                if value['flagged']:
                    ply = value['flagged_example']['ply']
                    board = chess.Board(self.record['initial_fen'])
                    for san in self.record['_moves'][:ply]:
                        board.push_san(san)
                    move = board.parse_san(self.record['_moves'][ply])
                    self.assertEqual(chess.square_name(move.to_square), square)
        with patch('insights.engine_analysis.evaluate_position', return_value=score()):
            self.client.post('/insights/analyse', json=dict(args, mode='full'))
        later = self.client.get('/insights', query_string={'workspace': self.token}).json['selected']
        self.assertEqual((later['reviewed_games'], later['sample_moves']), (1, 0))
        self.assertEqual(sum(p['quality']['flagged'] for p in later['patterns']['pieces']), 0)

    def test_mate_destinations_are_replayable_and_excluded_from_cp_rates(self):
        before = score(cp=-20)
        after = score(mate=-1, winner='black')
        with patch('insights.engine_analysis.evaluate_position', side_effect=[before, after] * 3):
            insights.analyse_batch(self.token, self.record, sample=True)
        selected = insights.build_report([self.record])['selected']
        pieces = selected['patterns']['pieces']
        self.assertEqual(sum(p['mate_events'] for p in pieces), 3)
        self.assertEqual(sum(p['quality']['moves'] for p in pieces), 0)
        cells = [cell for p in pieces for cell in p['destinations'].values() if cell.get('mate_example')]
        self.assertEqual(sum(cell['mate_events'] for cell in cells), 3)
        self.assertTrue(all(cell['mate_example']['game_id'] == self.record['id'] for cell in cells))

    def test_scan_is_bounded_repeatable_and_selection_order_independent(self):
        records = workspace.prepare_games([clock_game(str(i), 'black') for i in range(12)], 'Alice')[0]
        queue = insights.build_report(records)['scan_queue']
        self.assertEqual(queue, insights.build_report(list(reversed(records)))['scan_queue'])
        self.assertEqual(len(set(queue)), 8)
        for g in records:
            chosen = insights.sampled_plies(g)
            self.assertEqual(len(chosen), 3)
            self.assertTrue(chosen <= {2, 4, 6, 8})
        self.assertIsNotNone(insights.build_report(records)['selected']['patterns']['replay'])

    def test_failed_batch_preserves_last_commit_and_engine_changes_fail(self):
        with patch.object(insights, 'BATCH_MOVES', 1), patch('insights.engine_analysis.evaluate_position', return_value=score()):
            insights.analyse_batch(self.token, self.record)
        before = storage.read_game_insight(self.token, self.record['id'])
        failure = insights.engine_analysis.EngineFailure('engine_crashed', 'evaluation', 'Fixture crash')
        with patch('insights.engine_analysis.evaluate_position', side_effect=failure):
            with self.assertRaises(insights.engine_analysis.EngineFailure):
                insights.analyse_batch(self.token, self.record)
        self.assertEqual(storage.read_game_insight(self.token, self.record['id']), before)
        changed = dict(score(), engine='Different engine')
        with patch('insights.engine_analysis.evaluate_position', return_value=changed):
            with self.assertRaisesRegex(insights.engine_analysis.EngineFailure, 'Engine version changed'):
                insights.analyse_batch(self.token, self.record)
        self.assertEqual(storage.read_game_insight(self.token, self.record['id']), before)

    def test_shared_filters_scope_and_no_engine_work_on_get(self):
        args = {'workspace': self.token}
        with patch('insights.engine_analysis.evaluate_position') as engine:
            response = self.client.get('/insights', query_string=args)
            self.assertEqual(response.json['coverage']['games'], 1)
            engine.assert_not_called()
        self.assertEqual(self.client.get('/insights', query_string=dict(args, color='black')).json['coverage']['games'], 0)
        result = self.client.post('/insights/analyse', json=dict(args, color='black', game_id=self.record['id']))
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.post('/insights/analyse', json=dict(args, game_id=self.record['id'], restart='false')).status_code, 400)
        self.assertEqual(self.client.get('/insights?workspace=missing').status_code, 400)
        with patch('insights.engine_analysis.evaluate_position', return_value=score()):
            result = self.client.post('/insights/analyse', json=dict(args, game_id=self.record['id']))
            self.assertEqual(result.status_code, 200)
            self.assertTrue(result.json['complete'])

    def test_clock_backfill_persists_once_and_source_pgn_is_unchanged(self):
        original = self.record['pgn']
        self.record.pop('_timing')
        with patch('clock_data.chess.pgn.read_game', wraps=chess.pgn.read_game) as parse:
            insights.ensure_clocks(self.token, [self.record])
            workspace.WORKSPACES.clear()
            recovered = workspace.get_workspace(self.token)['records'][0]
            insights.ensure_clocks(self.token, [recovered])
            parse.assert_called_once()
        self.assertEqual(recovered['pgn'], original)
        self.assertEqual(recovered['_timing']['rows'][2]['seconds'], 5)

    def test_method_changes_exclude_old_derived_results(self):
        self.record['_insight'] = dict(method='obsolete', complete=True, rows=[])
        self.assertEqual(insights.build_report([self.record])['coverage']['complete'], 0)

    def test_clock_outcomes_give_games_equal_weight_and_match_rating_sample(self):
        short, long, missing = [copy.deepcopy(self.record) for _ in range(3)]
        for game, seconds, repeats in ((short, 2, 1), (long, 8, 50)):
            game['_timing']['rows'] = [dict(color='white', seconds=seconds)] * repeats
            game['players']['white']['rating'] = 1200
            game['players']['black']['rating'] = 1100
        missing['_timing']['rows'] = []
        missing['players']['white']['rating'] = 3000
        won = insights.outcome_times([short, long, missing])[0]
        self.assertEqual(won['seconds'], 5)
        self.assertEqual(won['games'], 2)
        self.assertEqual(won['rated_games'], 2)
        self.assertEqual(won['rating_difference'], 100)

    def test_engine_versions_and_partial_reviews_do_not_mix(self):
        games = []
        for identity, engine, complete in [('a', 'Engine A', True), ('b', 'Engine A', True),
                                            ('c', 'Engine B', True), ('d', 'Engine A', False)]:
            game = copy.deepcopy(self.record)
            game['id'] = identity
            game['_insight'] = dict(method=insights.method_key(), engine=engine, complete=complete, rows=[])
            games.append(game)
        report = insights.build_report(games)
        self.assertEqual(report['cohorts'][0]['reviewed_games'], 2)
        self.assertEqual(report['cohorts'][0]['excluded_engine_games'], 1)
        self.assertEqual(report['coverage']['partial'], 1)

    def test_concurrent_review_is_rejected_and_error_is_reported(self):
        insights.REVIEW_LOCK.acquire()
        try:
            response = self.client.post('/insights/analyse', json=dict(workspace=self.token, game_id=self.record['id']))
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json['code'], 'engine_busy')
            self.assertIsNone(storage.read_game_insight(self.token, self.record['id']))
        finally:
            insights.REVIEW_LOCK.release()

    def test_black_review_and_results_use_account_colour(self):
        records, _ = workspace.prepare_games([clock_game('black-clock', 'black')], 'Alice')
        workspace.append_games(self.token, records, [game['id'] for game in records])
        game = workspace.get_workspace(self.token)['records'][-1]
        with patch('insights.engine_analysis.evaluate_position', return_value=score()):
            result = insights.analyse_batch(self.token, game)
        self.assertEqual([row['ply'] for row in result['rows']], [2, 4, 6, 8])
        report = self.client.get('/insights', query_string=dict(workspace=self.token, color='black')).json
        self.assertEqual(report['coverage']['games'], 1)
        self.assertEqual(report['results']['wins'], int(game['result'] == 'win'))
        self.assertEqual(report['cohorts'][0]['color'], 'black')

    def test_wilson_simulation_is_a_sanity_check_not_chess_validation(self):
        rng = random.Random(17)
        covered = 0
        for _ in range(1000):
            wins = sum(rng.random() < .5 for _ in range(40))
            low, high = insights.wilson_interval(wins, 40)
            covered += low <= .5 <= high
        self.assertGreater(covered, 900)
        self.assertLess(covered, 995)

    def test_relationship_clocks_and_ratings_follow_account_colour(self):
        records, _ = workspace.prepare_games([clock_game('black', 'black')], 'Alice')
        game = records[0]
        game['players']['black']['rating'] = 1200
        game['players']['white']['rating'] = 1500
        values = insights.build_report([game])['selected']['patterns']['relationship']['rows'][0]['values']
        self.assertEqual(values['player_rating'], 1200)
        self.assertEqual(values['opponent_rating'], 1500)
        self.assertEqual(values['rating_gap'], -300)
        self.assertEqual(values['move_time'], 4)  # Median of black's 4, 10, 3 seconds.

    def test_studio_loads_comparison_dependencies_and_only_shared_filter_form(self):
        response = self.client.get('/studio', query_string=dict(workspace=self.token))
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn('insight-cohort', html)
        self.assertEqual(html.count('id="filters"'), 1)
        self.assertIn('data-insight-view="relationship"', html)
        self.assertLess(html.index('js/relationships.js'), html.index('js/insight_patterns.js'))
        self.assertLess(html.index('js/insight_patterns.js'), html.index('js/insights.js'))
        with self.client.get('/static/js/relationships.js') as script:
            self.assertEqual(script.status_code, 200)

    def test_shared_filters_apply_to_selected_summary_and_relationships(self):
        records, _ = workspace.prepare_games([clock_game('black', 'black')], 'Alice')
        workspace.append_games(self.token, records, [game['id'] for game in records])
        for color, expected in [('all', 2), ('white', 1), ('black', 1)]:
            with patch('insights.engine_analysis.evaluate_position') as engine, patch('chess.pgn.read_game') as parse:
                response = self.client.get('/insights', query_string=dict(workspace=self.token, color=color))
                engine.assert_not_called(); parse.assert_not_called()
            self.assertEqual(response.status_code, 200)
            selected = response.json['selected']
            self.assertEqual(selected['results']['games'], expected)
            rows = selected['patterns']['relationship']['rows']
            self.assertEqual(len(rows), expected)
            if color != 'all':
                self.assertTrue(all(row['color'] == color for row in rows))
