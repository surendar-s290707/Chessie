import re
import sqlite3
import storage
import logging
import os

import chess
import requests
from engine_analysis import evaluate_position, engine_health, EngineFailure, close_engine
from loading import start_loading, loading_status, resume_loading
from flask import Flask, jsonify, redirect, render_template, request, url_for
from workspace import (get_workspace, filters_from, select_games,
                       summary, position_history, public_game, SAMPLE_LIMIT, VERDICT_OPTIONS)
import insights
import game_review
import game_database
import concepts
from evidence_study import move_page

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 128 * 1024
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')


@app.context_processor
def hosting_context():
    return dict(local_model=bool(os.environ.get('CHESSIE_OLLAMA_MODEL')), verdict_options=VERDICT_OPTIONS, ephemeral=os.environ.get('CHESSIE_EPHEMERAL') == '1', limit=SAMPLE_LIMIT,
                game_limits=sorted({n for n in (100, 500, SAMPLE_LIMIT) if n <= SAMPLE_LIMIT}))


def validated_board(fen):
    """Validate a complete standard-chess FEN; retain all six supplied fields."""
    if not isinstance(fen, str) or len(fen.split()) != 6:
        raise ValueError('Enter a complete six-field FEN.')
    board = chess.Board(fen)
    if int(fen.split()[-1]) < 1:
        raise ValueError('The FEN fullmove number must be at least 1.')
    if not board.is_valid():
        raise ValueError('Invalid chess position: check kings, checks, pawns and castling rights.')
    return board


@app.post('/validate-fen')
def validate_fen():
    values = request.get_json(silent=True)
    if not isinstance(values, dict):
        return jsonify(error='Expected a JSON object.', code='invalid_fen'), 400
    try:
        get_workspace(values.get('workspace', ''))
        board = validated_board(values.get('fen'))
        return jsonify(fen=board.fen(en_passant='fen'))
    except (ValueError, TypeError) as error:
        return jsonify(error=str(error), code='invalid_fen'), 400
    except LookupError as error:
        return jsonify(error=str(error), code='workspace_unavailable'), 404


@app.after_request
def prevent_stale_workspace_responses(response):
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@app.get('/healthz')
def health():
    try:
        storage.health()
    except (sqlite3.Error, OSError):
        app.logger.exception('Workspace storage health check failed')
        return jsonify(ok=False, storage='unavailable'), 503
    result = engine_health()
    return jsonify(ok=result['ok'], storage='ok', engine=result), 200 if result['ok'] else 503


@app.get('/health/engine')
def health_engine():
    result = engine_health()
    return jsonify(result), 200 if result['ok'] else 503


@app.get('/')
def home():
    return render_template('home.html')


@app.post('/load')
def load():
    values = request.get_json(silent=True)
    if not isinstance(values, dict) or not isinstance(values.get('username'), str):
        return jsonify(error='Enter a Chess.com username.'), 400
    username = values['username'].strip()
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,50}', username):
            raise ValueError('Enter a valid Chess.com username.')
        filters = filters_from(values)
        token = start_loading(username, filters)
        return jsonify(job=token, workspace=token, url=url_for('studio', workspace=token, **filters)), 202
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


@app.route('/load/<token>', methods=['GET', 'DELETE', 'POST'])
def load_status(token):
    try:
        if request.method == 'POST':
            values = request.get_json(silent=True)
            if not isinstance(values, dict):
                raise ValueError('Expected a JSON object.')
            requested = filters_from(values)['num_games'] if 'num_games' in values else None
            resume_loading(token, requested)
        return jsonify(loading_status(token, cancel=request.method == 'DELETE'))
    except LookupError as error:
        return jsonify(error=str(error)), 404
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


@app.get('/analyze')
def analyze():
    username = request.args.get('username', '').strip()
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,50}', username):
            raise ValueError('Enter a valid Chess.com username.')
        filters = filters_from(request.args)
        token = start_loading(username, filters)
    except ValueError as error:
        return render_template('home.html', error=str(error), username=username), 400
    except requests.RequestException:
        return render_template('home.html', error='Could not retrieve games from Chess.com. Please try again.', username=username), 502
    except RuntimeError as error:
        return render_template('home.html', error=str(error), username=username), 503
    return redirect(url_for('studio', workspace=token, **filters))


@app.get('/studio')
def studio():
    if not request.args.get('workspace'):
        return redirect(url_for('analyze', **request.args)) if request.args.get('username') else redirect(url_for('home'))
    try:
        data = get_workspace(request.args['workspace'])
        filters = filters_from(request.args)
    except (LookupError, ValueError) as error:
        return render_template('home.html', error=str(error)), 400
    return render_template('analysis_studio.html', username=data['username'],
                           token=request.args['workspace'], filters=filters,
                           fetched=data['fetched'], skipped=data['skipped'], limit=SAMPLE_LIMIT,
                           verdict_options=VERDICT_OPTIONS, concept_catalog=concepts.SECTIONS)


def context(values):
    data = get_workspace(values.get('workspace', ''))
    filters = filters_from(values)
    return data, filters


@app.get('/workspace-data')
def workspace_data():
    try:
        data, filters = context(request.args)
        opening = request.args.get('opening', '')
        scope = request.args.get('opening_scope', 'exact')
        filtered = select_games(data, filters)
        selected = select_games(data, filters, opening, scope)
        if opening and not selected and request.args.get('preserve_opening') != '1':
            opening, selected = '', filtered
        result = dict(summary(data, filters, opening, scope))
        result.update(games=[public_game(g) for g in selected], opening=opening,
                      filtered_count=len(filtered), skipped=data['skipped'],
                      fetched=data['fetched'], revision=data['revision'])
        result['options'] = dict(
            opponents=sorted({g['opponent'] for g in data['records']}, key=str.lower),
            years=sorted({g['date'][:4] for g in data['records'] if g['date']}, reverse=True),
            eco=[dict(code=code, names=sorted({g['pgn_opening'] for g in data['records']
                                             if g['eco'] == code and g['pgn_opening']}))
                 for code in sorted({g['eco'] for g in data['records'] if g['eco']})])
        return jsonify(result)
    except (ValueError, LookupError) as error:
        return jsonify(error=str(error)), 400


@app.post('/position')
def position():
    values = request.get_json(silent=True)
    if not isinstance(values, dict):
        return jsonify(error='Expected a JSON object.'), 400
    try:
        data, filters = context(values)
        board = validated_board(values.get('fen', chess.STARTING_FEN))
        games = select_games(data, filters, values.get('opening', ''), values.get('opening_scope', 'exact'))
        return jsonify(position_history(games, board, data['position_index']))
    except (ValueError, TypeError, LookupError) as error:
        return jsonify(error=str(error)), 400


@app.get('/game')
def game():
    try:
        data, filters = context(request.args)
        games = select_games(data, filters, request.args.get('opening', ''), request.args.get('opening_scope', 'exact'))
        record = next((g for g in games if g['id'] == request.args.get('id')), None)
        if record is None:
            raise ValueError('Game is not in the selected collection.')
        return jsonify(moves=record['_moves'], initial_fen=record['initial_fen'], game=public_game(record),
                       quality=game_review.quality(record), departure=game_review.personal_departure(record, games, data['position_index']))
    except (ValueError, LookupError) as error:
        return jsonify(error=str(error)), 400


@app.post('/evaluate')
def evaluate():
    values = request.get_json(silent=True)
    if not isinstance(values, dict):
        return jsonify(error='Expected a JSON object.'), 400
    try:
        get_workspace(values.get('workspace', ''))
        board = validated_board(values.get('fen', ''))
        return jsonify(evaluate_position(board))
    except (ValueError, TypeError) as error:
        return jsonify(error=str(error), code='invalid_fen'), 400
    except LookupError as error:
        return jsonify(error=str(error), code='workspace_unavailable'), 404
    except EngineFailure as error:
        return jsonify(error=str(error), code=error.code, stage=error.stage), 504 if error.code == 'engine_timeout' else 503
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


@app.get('/insights')
def personal_insights():
    try:
        data, filters = context(request.args)
        games = select_games(data, filters, request.args.get('opening', ''), request.args.get('opening_scope', 'exact'))
        insights.ensure_clocks(request.args.get('workspace', ''), games)
        return jsonify(insights.build_report(games))
    except (ValueError, LookupError) as error:
        return jsonify(error=str(error)), 400
    except sqlite3.Error:
        app.logger.exception('Could not load insight data')
        return jsonify(error='Could not read saved insights. Please retry.'), 503


@app.get('/insights/concepts')
def concept_evidence():
    try:
        data, filters = context(request.args)
        revision = data['revision']
        if request.args.get('revision', str(revision)) != str(revision):
            return jsonify(error='The game collection changed. Refresh the selection.'), 409
        records = select_games(data, filters, request.args.get('opening', ''), request.args.get('opening_scope', 'exact'))
        return jsonify(concepts.chapter_page(records, request.args.get('chapter'), request.args.get('term'),
                                             int(request.args.get('offset', 0)), revision))
    except (LookupError, ValueError) as error:
        return jsonify(error=str(error)), 400


@app.post('/database/search')
def database_search():
    values = request.get_json(silent=True)
    if not isinstance(values, dict):
        return jsonify(error='Expected a search question.'), 400
    try:
        data, filters = context(values)
        question = values.get('question')
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 300:
            raise ValueError('Enter a question of up to 300 characters.')
        mode = values.get('mode', 'builtin')
        if mode not in ('builtin', 'local'):
            raise ValueError('Unknown search mode.')
        games = select_games(data, filters, values.get('opening',''), values.get('opening_scope','exact'))
        plan = game_database.model_plan(question) if mode == 'local' else game_database.read_question(question.strip())
        result = game_database.search(games, plan, values.get('fen',''), values.get('anchor',''))
        return jsonify(**result, revision=data['revision'], selected=len(games))
    except (ValueError, TypeError, LookupError) as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


@app.get('/insights/moves')
def insight_moves():
    try:
        data, filters = context(request.args)
        if str(data['revision']) != request.args.get('revision', str(data['revision'])):
            return jsonify(error='The game collection changed. Reopen the move list.'), 409
        games = select_games(data, filters, request.args.get('opening', ''), request.args.get('opening_scope', 'exact'))
        return jsonify(move_page(games, request.args.get('kind', 'book'), request.args.get('order', 'recent'),
                                 int(request.args.get('offset', '0')), insights.method_key()))
    except (LookupError, ValueError) as error:
        return jsonify(error=str(error)), 400


@app.post('/insights/analyse')
def analyse_insights():
    values = request.get_json(silent=True)
    if not isinstance(values, dict) or not isinstance(values.get('restart', False), bool):
        return jsonify(error='Expected game selection and an optional boolean restart.'), 400
    try:
        data, filters = context(values)
        games = select_games(data, filters, values.get('opening', ''), values.get('opening_scope', 'exact'))
        record = next((game for game in games if game['id'] == values.get('game_id')), None)
        if record is None:
            raise ValueError('Game is not in the selected collection.')
        insights.ensure_clocks(values.get('workspace', ''), [record])
        mode = values.get('mode', 'full')
        if mode not in ('sample', 'full'):
            raise ValueError('Choose a sample or a full review.')
        side = values.get('review_side')
        if side is not None and (side not in ('player', 'opponent') or mode != 'full'):
            raise ValueError('Choose a player or opponent full-game review.')
        if side:
            result = insights.analyse_batch(values['workspace'], record, values.get('restart', False),
                                            opponent=side == 'opponent')
            # The workspace cache may be evicted while an engine batch runs.
            updated = dict(record)
            updated['_opponent_review' if side == 'opponent' else '_insight'] = result
            return jsonify(quality=game_review.quality(updated))
        result = insights.analyse_batch(values['workspace'], record, values.get('restart', False), sample=mode == 'sample')
        return jsonify(game_id=record['id'], complete=result['complete'],
                       processed=result['next_ply'], total=len(record['_moves']), engine=result['engine'])
    except (ValueError, LookupError) as error:
        return jsonify(error=str(error)), 400
    except EngineFailure as error:
        return jsonify(error=str(error), code=error.code, stage=error.stage), 504 if error.code == 'engine_timeout' else 503
    except sqlite3.Error:
        app.logger.exception('Could not save insight review checkpoint')
        return jsonify(error='Could not save this batch. Retry to resume the last saved checkpoint.'), 503


if __name__ == '__main__':
    try:
        app.run(debug=True, port=5001)
    finally:
        close_engine()
