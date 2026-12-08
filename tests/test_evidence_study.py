from datetime import date, timedelta
from unittest import TestCase

from app import app
from evidence_study import top_study, move_page, supported_splits
import insights
from support import DatabaseTestCase
from test_workspace import record
import workspace


def observations(reverse_later=False):
    rows = []
    for day in range(12):
        for i in range(8):
            high = i % 2
            outcome = 1 - high if reverse_later and day >= 8 else high
            rows.append(dict(game_id=f'{day}-{i}', color='black', control='300',
                             date=str(date(2025, 1, 1) + timedelta(days=day)),
                             values=dict(outcome=outcome, queen_share=high)))
    return rows


class DiscoveryTests(TestCase):
    def test_date_holdout_changes_evidence_never_selection(self):
        match = top_study(observations())['lead']
        reversed_result = top_study(observations(True))['lead']
        self.assertEqual(match['earlier'], reversed_result['earlier'])
        self.assertEqual(match['threshold'], .5)
        self.assertEqual(match['cutoff'], '2025-01-09')
        self.assertEqual(match['status'], 'clearer')
        self.assertEqual(reversed_result['status'], 'did_not_repeat')

    def test_support_deduplication_missing_and_unknown(self):
        rows = observations()
        for row in rows[:24]:
            row['values']['queen_share'] = None
        extra = dict(rows[0], game_id='unknown', values={'outcome': None})
        study = top_study(rows + rows + [extra, dict(rows[0], date='?')])
        self.assertEqual(study['eligible'], 96)
        self.assertEqual(sum(a['n'] for a in study['lead']['earlier']), 40)
        self.assertIsNone(top_study(rows[:16])['lead'])

    def test_sparse_later_and_constant_outcomes(self):
        rows = observations()
        for row in rows[64:]:
            row['values']['queen_share'] = 0
        self.assertEqual(top_study(rows)['lead']['status'], 'insufficient')
        for row in rows:
            row['values']['outcome'] = .5
        self.assertIsNone(top_study(rows)['lead'])

    def test_group_is_fixed_and_unknown_control_excluded(self):
        rows = observations()
        extra = [dict(row, color='white', game_id='white-' + row['game_id'],
                      values=dict(row['values'], outcome=1)) for row in rows]
        extra.append(dict(rows[0], game_id='unknown-clock', control='?'))
        study = top_study(rows + extra)
        self.assertEqual(study['eligible'], 192)
        self.assertEqual(study['lead']['group'], ('black', '300'))
        self.assertEqual(sum(arm['n'] for arm in study['lead']['later']), 32)

    def test_final_move_sensitivity_uses_original_holdout(self):
        rows = observations()
        games = [dict(id=row['game_id'], _insight_facts=[{'piece':'pawn'}, {'piece':'queen'}])
                 for row in rows]
        lead = top_study(rows, games)['lead']
        self.assertEqual([a['n'] for a in lead['later']], [16,16])
        self.assertEqual([a['n'] for a in lead['without_last']], [32,0])

    def test_search_visits_multi_factor_intersections(self):
        # Three copies of each (habit, A, B) combination.
        masks = {}
        for field, bit in [('habit', 1), ('A', 2), ('B', 4)]:
            masks[field] = tuple(sum(1 << i for i in range(24) if bool(i//3 & bit) == high)
                                 for high in (False, True))
        splits = dict(supported_splits('habit', dict.fromkeys(masks, .5), masks))
        self.assertEqual(len(splits), 9)
        self.assertTrue(any(len(conditions) == 2 for conditions in splits.values()))


class MoveFinderTests(DatabaseTestCase):
    def test_api_uses_real_book_colour_filters_and_revision(self):
        token = workspace.create_workspace('Alice')
        records, _ = workspace.prepare_games([record('1. e4 e5 2. Nf3 Nc6 1-0', 'w'),
                                               record('1. d4 d5 1/2-1/2', 'b', 'black')], 'Alice')
        workspace.append_games(token, records, [r['id'] for r in records])
        client = app.test_client()
        args = dict(workspace=token, kind='book', color='black')
        response = client.get('/insights/moves', query_string=args).get_json()
        self.assertEqual([(r['ply'],r['san']) for r in response['rows']], [(2,'d5')])
        self.assertEqual(client.get('/insights/moves', query_string=dict(args,revision=-1)).status_code, 409)
        self.assertEqual(client.get('/insights/moves', query_string=dict(args,kind='bad')).status_code, 400)
        self.assertEqual(client.get('/insights', query_string=args).get_json()['selected']['study']['lead'], None)

    def test_sacrifice_candidate_and_evidence_gating(self):
        # The queen takes a pawn on e5 and Black's knight actually recaptures it.
        g = workspace.prepare_games([record('1. e4 e5 2. Qh5 Nc6 3. Qxe5+ Nxe5 0-1', 's')], 'Alice')[0][0]
        method = insights.method_key()
        def matches(kind):
            return move_page([g], kind, 'recent', 0, method)['total']
        self.assertEqual(matches('best'), 0)
        row = dict(san='Qxe5+', ply=5, best_move='Qxe5+', category='unflagged', forced=False, scores=[{'cp':10},{'cp':5}])
        # Synthetic PV checks the evidence rule, not the quality of this move.
        g['_move_sample'] = dict(complete=True,method=method,engine='Fixture',rows=[row])
        self.assertEqual(matches('brilliant'), 1)
        row['scores'][1]['cp'] = -8
        self.assertEqual(matches('brilliant'), 0)
        row['scores'][1]['cp'] = 5
        g['_insight'] = dict(g['_move_sample'])
        self.assertEqual(matches('best'), 1)
        row['best_move'] = 'Bc4'
        for kind in ('blunder','inaccuracy','mistake'):
            row['category'] = kind
            self.assertEqual(matches(kind), 1)
            self.assertEqual(matches('brilliant'), 0)
        row['forced'] = True
        self.assertEqual(matches('mistake'), 0)
        g['_insight']['method'] = g['_move_sample']['method'] = 'old'
        self.assertEqual(matches('best'), 0)

    def test_paging_sorting_and_scope(self):
        games = workspace.prepare_games([record('1. e4 e5 1-0', str(i)) for i in range(12)], 'Alice')[0]
        for i,g in enumerate(games):
            g['date'] = str(date(2025,1,i+1))
        recent = move_page(games,'book','recent',0,'method')
        rest = move_page(games,'book','recent',8,'method')
        self.assertEqual((recent['total'],len(rest['rows'])), (12,4))
        self.assertEqual(recent['rows'][0]['date'],'2025-01-12')
        self.assertEqual(move_page(games,'book','oldest',0,'method')['rows'][0]['date'], '2025-01-01')
