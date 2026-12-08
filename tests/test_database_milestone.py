import os
from unittest.mock import patch, Mock
from unittest import TestCase

import chess
import game_database as database
import game_review
import insights
import loading
import workspace
from app import app
from openings import OpeningIndex, normalize_move
from position_tree import canonical_position_key
from support import DatabaseTestCase
from test_workspace import record
from test_loading import ARCHIVES, OLD, NEW

FOUR = '1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6'
OTHER = '1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5'


def parsed(raw):
    return workspace.prepare_games(raw, 'Alice')[0]


class BookTests(TestCase):
    def test_evidence_requires_reached_position_and_keeps_ties(self):
        index = OpeningIndex([dict(moves='e4',eco='B00',name='King pawn'),
                              dict(moves='e4 e5 Nf3 Nc6 Nc3 Nf6',eco='C47',name='Four Knights'),
                              dict(moves='e4 e5 Nf3 Nc6 Nc3 Nf6',eco='C47',name='Other name'),
                              dict(moves='e4 e5 Nf3 Nc6 Bb5 a6',eco='C70',name='Unplayed Spanish')])
        a,b,c = parsed([record(FOUR, 'A'), record(OTHER, 'B'), record('1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6','C')])
        def match(game):
            return index.match(game['_moves'], game['_position_keys'])
        self.assertEqual((match(a)['name'], match(a)['method']), ('Four Knights','book line'))
        self.assertIn('Other name', match(a)['alternatives'])
        self.assertEqual((match(b)['name'], match(b)['method']), ('Four Knights','book position'))
        self.assertEqual(match(c)['name'],'King pawn')
        self.assertNotEqual(normalize_move('Bxc4'),normalize_move('bxc4'))
        self.assertIsNone(index.match(['e4'],['custom',a['_position_keys'][1]]))

    def test_saved_legacy_label_is_reclassified_on_recovery(self):
        g, = parsed([record(FOUR,'A')])
        original = g['opening']
        g.update(opening='Unreached variation',_opening=None)
        workspace.restore_game(g)
        self.assertEqual(g['opening'],original)
        self.assertEqual(g['_opening']['method'],'book line')


class ArchiveSearchTests(DatabaseTestCase):
    def run_search(self, archives, filters):
        with patch('loading.Thread'):
            token = loading.start_loading('Alice', workspace.filters_from(filters))
        def fetch(url):
            return {'archives':list(archives)} if url == ARCHIVES else {'games':archives[url]}
        with patch('loading.fetch_json',side_effect=fetch) as req:
            loading.run_loading(token)
        return workspace.get_workspace(token)['records'], loading.loading_status(token), req.call_count

    def test_one_thousand_rapid_games_beyond_the_first_thousand(self):
        old = [record('1. e4 e5',str(i)) for i in range(1000)]
        recent = [record('1. d4 d5','b'+str(i),time_class='blitz') for i in range(1000)]
        if workspace.SAMPLE_LIMIT < 1000:
            self.skipTest('Local 1000-game profile')
        games,job,calls = self.run_search({OLD:old,NEW:recent},{'num_games':1000,'time_class':'rapid'})
        self.assertEqual((len(games), job['filter_excluded'],job['valid'], job['downloaded'],calls),(1000,1000,1000,2000,3))
        self.assertTrue(all(g['time_class']=='rapid' for g in games))

    def test_header_filters_verdict_oldest_and_exhaustion(self):
        old = record('1. e4 e5','old','black')
        old['pgn'] = '[ECO "C20"]\n'+old['pgn']
        late = dict(old,uuid='late')
        bad = dict(old,uuid='bad',pgn=old['pgn'].replace('C20','B01'))
        criteria = dict(num_games=1,sort='oldest',time_class='rapid',year='2026',end_date='2026-10-01',
                        start_date='2026-09-01',color='black',opponents='Bob',rated='rated',verdict='lost_resigned',eco='C20')
        games,_,calls=self.run_search({OLD:[bad,old],NEW:[late]},criteria)
        self.assertEqual(([g['uuid'] for g in games],calls),(['old'],2))
        games,job,_=self.run_search({OLD:[bad]},criteria)
        self.assertEqual((games,job['filter_excluded'],job['exhausted']),([],1,True))

    def test_home_has_collapsed_form_and_nonempty_verdict_choices(self):
        html=app.test_client().get('/').get_data(as_text=True)
        self.assertIn('<details class="home-search"><summary>Advanced search',html)
        self.assertIn('name="time_class"',html)
        self.assertIn('value="won_checkmated"',html)


class SearchReviewTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.games=parsed([record(FOUR,'A'),record(OTHER,'B'),record('1. f3 e5 2. g4 Qh4#','C','black','blitz')])
        self.token=workspace.create_workspace('Alice')
        workspace.append_games(self.token,self.games,[g['id'] for g in self.games])
        self.client=app.test_client()

    def query(self,question,**params):
        return self.client.post('/database/search',json=dict(workspace=self.token,question=question,**params))

    def test_local_queries_return_replay_and_counts_for_shared_selection(self):
        result=self.query('show my blitz losses as black against Bob in 2026').json
        self.assertEqual((result['total'],result['outcomes'],result['rows'][0]['id']),(1,{'lost':1},self.games[2]['id']))
        self.assertEqual(self.query('my rapid wins',color='black').json['total'],0)
        self.assertEqual(self.query('which games did I lose by resignation').json['total'],1)
        self.assertEqual(self.query('rapid or blitz').status_code,400)
        self.assertEqual(self.query('my brilliant moves').json['reviewed'],0)
        result=self.query('after e4 e5 Nf3 Nc6 Nc3 Nf6').json
        self.assertEqual([r['ply'] for r in result['rows']],[6,6])
        self.assertEqual(self.query('here',fen='bad').status_code,400)
        self.assertEqual(self.query('here',fen=self.games[0]['_position_keys'][-1]+' 0 12').json['total'],2)
        self.assertEqual(self.query('after e4 e4').status_code,400)
        # Black checked later in game C, but never from the requested starting board.
        self.assertEqual(self.query('my checks').json['total'],1)
        self.assertEqual(self.query('my checks here',fen=chess.STARTING_FEN).json['total'],0)

    def test_similarity_excludes_self_and_saves_real_matching_position(self):
        anchor=self.games[0]
        result=self.query('similar',anchor=anchor['id']).json
        self.assertEqual(result['rows'][0]['id'],self.games[1]['id'])
        row=result['rows'][0]
        self.assertTrue(0 < row['score'] <= 1)
        self.assertIn(self.games[1]['_position_keys'][row['ply']],anchor['_position_keys'])
        self.assertEqual(self.query('similar').status_code,400)

    def test_local_model_translates_only_and_schema_is_enforced(self):
        reply=Mock()
        with patch.dict(os.environ,{'CHESSIE_OLLAMA_MODEL':'fixture'}), patch('game_database.requests.post',return_value=reply) as send:
            reply.json.return_value={'message':{'content':'{"color":"black","outcome":"lost"}'}}
            self.assertEqual(self.query('Which games did I lose with the dark pieces?',mode='local').json['total'],1)
            payload=send.call_args.kwargs['json']
            self.assertNotIn(self.token,str(payload))
            self.assertNotIn('pgn',str(payload).lower())
            reply.json.return_value={'message':{'content':'{"unrecognised":42}'}}
            self.assertEqual(self.query('query',mode='local').status_code,400)
            reply.json.return_value={'message':{'content':'{"unsupported":true}'}}
            self.assertEqual(self.query('query',mode='local').status_code,400)

    def test_quality_for_opponent_is_separate_and_correct_for_black(self):
        g=self.games[0]
        scores=[dict(cp=0,mate=None,engine='Fixture',pv=['e5'],depth=9),
                dict(cp=300,mate=None,engine='Fixture',pv=[],depth=9)]
        with patch('insights.engine_analysis.evaluate_position',side_effect=scores*3):
            response=self.client.post('/insights/analyse',json=dict(workspace=self.token,game_id=g['id'],review_side='opponent'))
        self.assertEqual(response.status_code,200)
        q=response.json['quality']
        self.assertTrue(q['complete']['opponent'])
        self.assertFalse(q['complete']['player'])
        self.assertEqual(q['moves']['2']['cp_loss'],300)
        self.assertIn('blunder',q['moves']['2']['tags'])
        self.assertIn('book',q['moves']['1']['tags'])
        saved=self.client.get('/game',query_string=dict(workspace=self.token,id=g['id'])).json
        self.assertEqual(saved['quality'],q)

    def test_personal_departure_excludes_later_same_day_and_other_colour(self):
        old,current=self.games[:2]
        old['date']='2024-01-01';current['date']='2024-01-02'
        index=workspace.build_position_index(self.games)
        hit=game_review.personal_departure(current,self.games,index)
        self.assertEqual((hit['ply'],hit['games'],hit['usual']),(1,1,'e4'))
        old['date']=current['date']
        self.assertIsNone(game_review.personal_departure(current,self.games,index))
