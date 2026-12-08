import copy
import unittest

from player_intelligence import cluster_games, build_intelligence
from test_insight_patterns import prepared
import insight_patterns as patterns
import insights


def vector(i, value):
    return dict(game_id=str(i), date=f'2026-01-{i+1:02}', values=dict(
        queen_share=value, repeat_share=value, capture_share=value, familiarity=None,
        move_time=None, flag_rate=None, cp_loss=None, outcome=i % 2))


class IntelligenceTests(unittest.TestCase):
    def test_clusters_separate_known_groups_without_using_outcomes(self):
        rows=[vector(i,v) for i,v in enumerate([0,0,.01,.99,1,1])]
        result=cluster_games(rows)
        self.assertEqual(sorted(g['games'] for g in result['groups']),[3,3])
        self.assertGreater(result['silhouette'],.9)
        changed=copy.deepcopy(rows)
        for row in changed: row['values']['outcome']=None
        self.assertEqual([g['ids'] for g in result['groups']], [g['ids'] for g in cluster_games(changed)['groups']])

    def test_constant_profiles_do_not_invent_groups(self):
        self.assertEqual(cluster_games([vector(i,.5) for i in range(8)])['groups'],[])

    def test_profile_quantiles_and_monthly_denominators(self):
        rows=[vector(i,v) for i,v in enumerate([0,.25,.75,1])]
        rows[0]['date']=''; rows[1]['values']['outcome']=None
        report=build_intelligence(rows,{})
        row=report['profile'][0]
        self.assertEqual(row['median'],.5)
        self.assertEqual(row['low'],.1875)
        self.assertEqual(row['high'],.8125)
        self.assertEqual(report['timeline'][0]['games'],3)
        self.assertEqual(report['timeline'][0]['known'],2)
        self.assertIsNone(report['timeline'][0]['flag_rate'])

    def test_destination_review_denominator_excludes_unreviewed_activity(self):
        a=prepared('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 *')
        facts=patterns.game_facts(a)
        row=next(p for p in patterns.piece_patterns([a],[(a,[dict(facts[0],flagged=True)])]) if p['piece']=='knight')
        square=row['destinations']['f3']
        self.assertEqual((square['moves'],square['reviewed'],square['flagged']),(2,1,1))

    def test_unique_flagged_position_is_available_for_review(self):
        a=prepared('1. e4 e5 2. Nf3 *')
        fact=patterns.game_facts(a)[1]
        result=patterns.recurring_positions([a],[(a,[dict(fact,flagged=True)])])
        node=result['shown'][0]
        self.assertEqual(node['games'],1)
        self.assertEqual(node['flagged_games'],1)
        self.assertTrue(node['visits'][0]['flagged'])
        self.assertEqual(node['visits'][0]['ply'],2)

    def test_later_flagged_visit_is_replayable_without_double_counting_game(self):
        game=prepared('1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 *')
        fact=patterns.game_facts(game)[3]
        report=patterns.recurring_positions([game],[(game,[dict(fact,flagged=True)])])
        node=next(row for row in report['shown'] if row['key']==fact['key'])
        self.assertEqual(node['games'],1)
        self.assertEqual(node['occurrences'],2)
        self.assertEqual([(row['ply'],row['flagged']) for row in node['visits']],[(2,False),(6,True)])
