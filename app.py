import re

import chess
import requests
from engine_analysis import evaluate_position
from loading import start_loading, loading_status
from flask import Flask, jsonify, redirect, render_template, request, url_for
from workspace import (load_workspace, get_workspace, filters_from, select_games,
                       summary, position_history, public_game, SAMPLE_LIMIT, VERDICT_OPTIONS)

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 128 * 1024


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
        token = start_loading(username, filters_from(values))
        return jsonify(job=token), 202
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


@app.route('/load/<token>', methods=['GET', 'DELETE'])
def load_status(token):
    try:
        return jsonify(loading_status(token, cancel=request.method == 'DELETE'))
    except LookupError as error:
        return jsonify(error=str(error)), 404


@app.get('/analyze')
def analyze():
    username = request.args.get('username', '').strip()
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,50}', username):
            raise ValueError('Enter a valid Chess.com username.')
        filters = filters_from(request.args)
        token = load_workspace(username)
    except ValueError as error:
        return render_template('home.html', error=str(error), username=username), 400
    except requests.RequestException:
        return render_template('home.html', error='Could not retrieve games from Chess.com. Please try again.', username=username), 502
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
                           verdict_options=VERDICT_OPTIONS)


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
        if opening and not selected:
            opening, selected = '', filtered
        result = dict(summary(data, filters, opening, scope))
        result.update(games=[public_game(g) for g in selected], opening=opening,
                      filtered_count=len(filtered), skipped=data['skipped'])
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
        games = select_games(data, filters, values.get('opening', ''), values.get('opening_scope', 'exact'))
        board = chess.Board(values.get('fen', chess.STARTING_FEN))
        if not board.is_valid():
            raise ValueError('Invalid chess position.')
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
        return jsonify(moves=record['_moves'], initial_fen=record['initial_fen'], game=public_game(record))
    except (ValueError, LookupError) as error:
        return jsonify(error=str(error)), 400


@app.post('/evaluate')
def evaluate():
    values = request.get_json(silent=True)
    if not isinstance(values, dict):
        return jsonify(error='Expected a JSON object.'), 400
    try:
        get_workspace(values.get('workspace', ''))
        board = chess.Board(values.get('fen', ''))
        if not board.is_valid():
            raise ValueError('Invalid chess position.')
        return jsonify(evaluate_position(board))
    except (ValueError, TypeError, LookupError) as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 503


if __name__ == '__main__':
    app.run(debug=True, port=5001)
