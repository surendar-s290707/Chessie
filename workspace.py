"""Shared parsed games, a bounded memory cache, and recoverable SQLite workspaces."""
import io
import secrets
import re
import hashlib
import os
import storage
from datetime import date, datetime, timezone
from collections import OrderedDict, Counter
from functools import lru_cache
from threading import RLock, Lock
from urllib.parse import urlparse

import chess
import chess.pgn
import requests
from chessie import HEADERS, OPENING_BOOK, analyze_openings
from openings import index_for, normalize_move
from position_tree import canonical_position_key, build_position_index, extend_position_index
from clock_data import extract_clocks

SAMPLE_LIMIT = max(1, min(1000, int(os.environ.get('CHESSIE_MAX_GAMES', '1000'))))
MAX_WORKSPACES = max(1, int(os.environ.get('WORKSPACE_CACHE_SIZE', '2')))
LIFETIME = storage.MAX_SECONDS
WORKSPACES = OrderedDict()
LOCK = RLock()
LOAD_LOCK = Lock()

DRAW_RESULTS = ('agreed', 'repetition', 'stalemate', 'insufficient', 'timevsinsufficient', '50move')
LOSS_RESULTS = ('timeout', 'checkmated', 'resigned', 'abandoned', 'lose')
VERDICT_OPTIONS = [('all', 'Any Result'), ('won', 'Won')]
for code, label in [('timeout', 'timeout'), ('checkmated', 'checkmate'),
                    ('resigned', 'resignation'), ('abandoned', 'abandonment')]:
    VERDICT_OPTIONS.append((f'won_{code}', f'— Won by {label}'))
VERDICT_OPTIONS.append(('lost', 'Lost'))
for code, label in [('timeout', 'timeout'), ('checkmated', 'checkmate'),
                    ('resigned', 'resignation'), ('abandoned', 'abandonment')]:
    VERDICT_OPTIONS.append((f'lost_{code}', f'— Lost by {label}'))
VERDICT_OPTIONS.append(('draw', 'Draw'))
for code, label in zip(DRAW_RESULTS, ['Agreement', 'Repetition', 'Stalemate',
                                     'Insufficient Material', 'Timeout vs Insufficient Material', '50 Move Rule']):
    VERDICT_OPTIONS.append((f'draw_{code}', f'— Draw by {label}'))


def position_key(board):
    # Keep the existing helper available to callers.
    return canonical_position_key(board)


@lru_cache(maxsize=1)
def opening_prefix_tree():
    """Exact book prefixes for path context; never promote a partial match."""
    return index_for(OPENING_BOOK).trie


def game_outcome(game):
    result = game['result']
    if result == 'win':
        return 'won'
    if result in DRAW_RESULTS:
        return 'draw'
    if result in LOSS_RESULTS:
        return 'lost'
    return 'unknown'


def matches_verdict(game, verdict):
    if verdict == 'all':
        return True
    outcome, _, reason = verdict.partition('_')
    if game_outcome(game) != outcome:
        return False
    if not reason:
        return True
    # Winners are tagged "win"; the opponent carries the termination reason.
    result = game['result']
    if outcome == 'won':
        opponent = 'black' if game['color'] == 'white' else 'white'
        result = game[opponent].get('result')
    return result == reason


def game_date(headers, raw):
    for value in [headers.get('UTCDate'), headers.get('Date')]:
        try:
            return date.fromisoformat(value.replace('.', '-')).isoformat()
        except (ValueError, AttributeError):
            pass
    try:
        return datetime.fromtimestamp(raw['end_time'], timezone.utc).date().isoformat()
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return ''


def player_details(raw, headers, color):
    player = raw.get(color, {})
    rating = player.get('rating', headers.get(color.capitalize() + 'Elo'))
    try:
        rating = int(rating)
        if rating < 0:
            rating = None
    except (ValueError, TypeError):
        rating = None
    return dict(username=player.get('username') or headers.get(color.capitalize(), '?'), rating=rating)


def report_progress(progress, **values):
    if progress:
        progress(**values)


def fetch_sample(username, progress=None):
    def fetch(url):
        response = requests.get(url, headers=HEADERS, timeout=(5, 20))
        response.raise_for_status()
        return response.json()
    report_progress(progress, stage='Connecting to Chess.com')
    archives = fetch(f'https://api.chess.com/pub/player/{username}/games/archives').get('archives', [])
    games = []
    downloaded = excluded = 0
    for number, url in enumerate(reversed(archives), 1):
        if urlparse(url).hostname != 'api.chess.com' or urlparse(url).scheme != 'https':
            raise ValueError('Unexpected archive URL')
        report_progress(progress, stage='Retrieving game archives', archives_total=len(archives))
        batch = fetch(url).get('games', [])
        downloaded += len(batch)
        for game in reversed(batch):
            if game.get('rules') == 'chess' and game.get('pgn'):
                games.append(game)
                if len(games) == SAMPLE_LIMIT:
                    report_progress(progress, retrieved=len(games), downloaded=downloaded,
                                    archive_excluded=excluded, archives_done=number)
                    return games
            else:
                excluded += 1
        report_progress(progress, retrieved=len(games), downloaded=downloaded,
                        archive_excluded=excluded, archives_done=number)
    return games


def prepare_games(games, username, progress=None):
    records, seen = [], set()
    skipped = duplicates = 0
    for processed, raw in enumerate(games):
        report_progress(progress, stage='Processing PGNs', processed=processed,
                        valid=len(records), unreadable=skipped, duplicates=duplicates)
        identity = game_identity(raw)
        if identity in seen:
            duplicates += 1
            continue
        seen.add(identity)
        try:
            color = next(c for c in ('white', 'black')
                         if raw[c]['username'].lower() == username.lower())
            parsed = chess.pgn.read_game(io.StringIO(raw['pgn']))
            if parsed is None or parsed.errors or not parsed.board().is_valid():
                raise ValueError('Invalid PGN')
            board = parsed.board()
            initial_fen = board.fen()
            moves, positions = [], {position_key(board): []}
            position_keys = [position_key(board)]
            path_openings, labels = [[]], []
            prefix = opening_prefix_tree() if position_key(board) == position_key(chess.Board()) else {}
            for move in parsed.mainline_moves():
                san = board.san(move)
                positions.setdefault(position_key(board), []).append(san)
                moves.append(san)
                board.push(move)
                positions.setdefault(position_key(board), [])
                position_keys.append(position_key(board))
                prefix = prefix.get(normalize_move(san), {})
                labels = prefix.get('_labels', labels)
                path_openings.append(labels)
            if not moves:
                raise ValueError('No moves')
            opening = index_for(OPENING_BOOK).match(moves, position_keys)
            name = opening['name'] if opening else 'Unknown'
            link = raw.get('url') or parsed.headers.get('Link', '')
            if urlparse(link).scheme not in ('http', 'https'):
                link = ''
            record = dict(raw)
            eco = parsed.headers.get('ECO', '').upper().strip()
            if not re.fullmatch(r'[A-E][0-9]{2}', eco):
                eco = ''
            record.update(_moves=moves, _opening=opening, _positions=positions,
                          _timing=extract_clocks(parsed, raw),
                          _position_keys=position_keys, _path_openings=path_openings,
                          id=identity, initial_fen=initial_fen,
                          opening=name, color=color,
                          opponent=raw['black' if color == 'white' else 'white']['username'],
                          date=game_date(parsed.headers, raw), eco=eco,
                          pgn_opening=parsed.headers.get('Opening', ''),
                          players={c: player_details(raw, parsed.headers, c) for c in ('white', 'black')},
                          result=raw[color]['result'], link=link,
                          time_control=raw.get('time_control', parsed.headers.get('TimeControl', '?')))
            records.append(record)
        except (ValueError, KeyError, TypeError, StopIteration):
            skipped += 1
    report_progress(progress, processed=len(games), valid=len(records), unreadable=skipped, duplicates=duplicates)
    return records, skipped


def game_identity(raw):
    # Source identifiers remain stable across batches, retries and process restarts.
    source = raw.get('uuid') or raw.get('url') or raw.get('pgn') or ''
    return hashlib.sha256(str(source).encode('utf-8')).hexdigest()


def restore_game(record):
    """Replay saved SAN to rebuild the index inputs; never reparse saved PGNs."""
    board = chess.Board(record['initial_fen'])
    keys = [position_key(board)]
    positions = {keys[0]: []}
    path_openings, labels = [[]], []
    prefix = opening_prefix_tree() if keys[0] == position_key(chess.Board()) else {}
    for san in record['_moves']:
        positions.setdefault(position_key(board), []).append(san)
        board.push_san(san)
        keys.append(position_key(board))
        positions.setdefault(keys[-1], [])
        prefix = prefix.get(normalize_move(san), {})
        labels = prefix.get('_labels', labels)
        path_openings.append(labels)
    # Old SQLite records can contain the former partial-prefix classification.
    match = index_for(OPENING_BOOK).match(record['_moves'], keys)
    record.update(_opening=match, opening=match['name'] if match else 'Unknown')
    record.update(_position_keys=keys, _positions=positions, _path_openings=path_openings)
    return record


def cleanup_workspaces():
    with LOCK:
        for token in storage.cleanup():
            WORKSPACES.pop(token, None)


def save_game_details(token, identity, fields):
    """Persist derived insight metadata and update the currently cached record."""
    with LOCK:
        storage.save_game_details(token, identity, fields)
        cached = WORKSPACES.get(token)
        if cached:
            for record in cached['records']:
                if record['id'] == identity:
                    record.update(fields)
                    break


def create_workspace(username):
    cleanup_workspaces()
    token = secrets.token_urlsafe(24)
    storage.create_workspace(token, username)
    return token


def append_games(token, records, examined_ids, job=None):
    # Readers see either the old or the new complete batch, never half an index.
    with LOCK:
        data = get_workspace(token, touch=False)
        added = storage.save_batch(token, records, examined_ids, job)
        cached = WORKSPACES[token]
        extend_position_index(cached['position_index'], added)
        cached['records'] = data['records'] + added
        cached['summaries'] = {}
        cached['revision'] = storage.metadata(token)['revision']
        return added


def load_workspace(username, progress=None):
    """Compatibility helper for direct Python callers; web loading is progressive."""
    with LOAD_LOCK:
        with LOCK:
            for token, data in list(WORKSPACES.items()):
                if data['username'].lower() == username.lower():
                    try:
                        current = get_workspace(token)
                    except LookupError:
                        continue
                    report_progress(progress, stage='Reusing loaded games', retrieved=current['fetched'],
                                    processed=current['fetched'], valid=len(current['records']),
                                    unreadable=current['skipped'], duplicates=0, reused=True)
                    return token
        games = fetch_sample(username, progress) if progress else fetch_sample(username)
        records, skipped = prepare_games(games, username, progress)
        report_progress(progress, stage='Building position tree')
        token = create_workspace(username)
        job = dict(state='done', retrieved=len(games), processed=len(games),
                   valid=len(records), unreadable=skipped, requested=len(games))
        append_games(token, records, [game_identity(g) for g in games], job)
        return token


def get_workspace(token, touch=True):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', token):
        raise LookupError('Invalid workspace link. Enter a username to start again.')
    with LOCK:
        meta = storage.metadata(token, touch=touch)
        data = WORKSPACES.get(token)
        if data is None or data['revision'] != meta['revision']:
            records = [restore_game(record) for record in storage.read_games(token)]
            data = dict(**meta, records=records, position_index=build_position_index(records), summaries={})
            WORKSPACES[token] = data
        data.update(meta)
        job = storage.read_job(token) or {}
        data.update(fetched=job.get('retrieved', len(data['records'])), skipped=job.get('unreadable', 0))
        WORKSPACES.move_to_end(token)
        while len(WORKSPACES) > MAX_WORKSPACES:
            WORKSPACES.popitem(last=False)
        # Lists are replaced on publication; this snapshot keeps a reader's collection stable.
        return dict(data)


def filters_from(values):
    try:
        count = int(values.get('num_games', 100))
    except (TypeError, ValueError):
        raise ValueError('Game count must be a whole number.')
    if not 1 <= count <= SAMPLE_LIMIT:
        raise ValueError(f'Game count must be between 1 and {SAMPLE_LIMIT}.')
    filters = dict(num_games=count)
    for key, allowed in [('time_class', ('all', 'bullet', 'blitz', 'rapid', 'daily')),
                         ('color', ('all', 'white', 'black')),
                         ('rated', ('all', 'rated', 'unrated')),
                         ('verdict', tuple(value for value, label in VERDICT_OPTIONS)),
                         ('sort', ('newest', 'oldest'))]:
        value = values.get(key, 'newest' if key == 'sort' else 'all')
        if value not in allowed:
            raise ValueError(f'Invalid {key} filter.')
        filters[key] = value
    if not isinstance(values.get('opponents', ''), str) or not isinstance(values.get('eco', ''), str):
        raise ValueError('Opponent usernames and ECO must be text.')
    opponents = values.get('opponents', '').strip().lower()
    names = tuple(dict.fromkeys(name.strip() for name in opponents.split(',') if name.strip()))
    if len(names) > 20 or any(not re.fullmatch(r'[a-z0-9_-]{1,50}', name) for name in names):
        raise ValueError('Enter up to 20 opponent usernames, separated by commas.')
    filters['opponents'] = ','.join(names)
    eco = values.get('eco', '').strip().upper()
    if eco and not re.fullmatch(r'[A-E][0-9]{2}', eco):
        raise ValueError('Enter an ECO code from A00 to E99.')
    filters['eco'] = eco
    for key in ('start_date', 'end_date'):
        value = values.get(key, '')
        if value:
            try:
                value = date.fromisoformat(value).isoformat()
            except (ValueError, TypeError):
                raise ValueError('Enter a valid date in YYYY-MM-DD format.')
        filters[key] = value
    if filters['start_date'] and filters['end_date'] and filters['start_date'] > filters['end_date']:
        raise ValueError('Start date must not be after end date.')
    year = str(values.get('year', '')).strip()
    if year and (not re.fullmatch(r'[0-9]{4}', year) or not 1 <= int(year) <= 9999):
        raise ValueError('Enter a four-digit year.')
    filters['year'] = year
    return filters


def matches_metadata(game, filters):
    """Fields available directly from an archive or the corresponding saved record."""
    return ((filters['time_class'] == 'all' or game.get('time_class') == filters['time_class'])
            and (filters['rated'] == 'all' or game.get('rated') is (filters['rated'] == 'rated'))
            and (filters['color'] == 'all' or game['color'] == filters['color'])
            and (not filters.get('opponents') or game['opponent'].lower() in filters['opponents'].split(','))
            and matches_verdict(game, filters.get('verdict', 'all')))


def matches_game_filters(game, filters):
    return (matches_metadata(game, filters)
            and (not filters.get('eco') or game['eco'] == filters['eco'])
            and (not filters.get('year') or game['date'][:4] == filters['year'])
            and (not filters.get('start_date') or game['date'] >= filters['start_date'])
            and (not filters.get('end_date') or (game['date'] and game['date'] <= filters['end_date'])))


def select_games(data, filters, opening='', opening_scope='exact'):
    if opening_scope not in ('exact', 'group'):
        raise ValueError('Invalid opening scope.')
    games = [g for g in data['records'] if matches_game_filters(g, filters)]
    # Unknown dates remain last in either direction; sort before the count limit.
    dated = sorted((g for g in games if g['date']), key=lambda g: (g['date'], g.get('end_time') or 0),
                   reverse=filters.get('sort', 'newest') == 'newest')
    games = dated + [g for g in games if not g['date']]
    games = games[:filters['num_games']]
    return [g for g in games if not opening or
            (g['opening'].split(':')[0].strip() if opening_scope == 'group' else g['opening']) == opening]


def summary(data, filters, opening='', opening_scope='exact'):
    key = (data.get('revision', 0), tuple(filters.items()), opening, opening_scope)
    with LOCK:
        if key not in data['summaries']:
            result = analyze_openings(data['username'], prepared_games=select_games(data, filters, opening, opening_scope))
            data['summaries'][key] = {k: v for k, v in result.items()
                                      if k not in ('tree', 'white_tree', 'black_tree')}
            if len(data['summaries']) > 64:
                data['summaries'].pop(next(iter(data['summaries'])))
        return data['summaries'][key]


def public_game(game):
    record = {key: game.get(key) for key in ('id', 'opponent', 'date', 'color', 'result',
                                          'time_class', 'time_control', 'opening', 'link')}
    record['eco'] = game.get('eco') or None
    record['players'] = game['players']
    record['player'] = game['players'][game['color']]['username']
    record['player_rating'] = game['players'][game['color']]['rating']
    record['opponent_rating'] = game['players']['black' if game['color'] == 'white' else 'white']['rating']
    record['opening_evidence'] = game.get('_opening') or None
    record['opening_match_percentage'] = (game.get('_opening') or {}).get('match_percentage')
    return record


def position_history(games, board, index=None):
    key = position_key(board)
    if index is None:
        index = build_position_index(games)
    with LOCK:
        current = index.get(key, {'games': {}, 'moves': {}})
        node = dict(games={ident: list(plies) for ident, plies in current['games'].items()},
                    moves={san: set(ids) for san, ids in current['moves'].items()})
    # A set also protects callers that accidentally supply a record twice.
    matching = {g['id']: g for g in games if g['id'] in node['games']}
    ids = set(matching)
    moves = []
    for move, game_ids in node['moves'].items():
        selected_ids = game_ids & ids
        if not selected_ids:
            continue
        outcomes = Counter(game_outcome(matching[game_id]) for game_id in selected_ids)
        total = len(selected_ids)
        occurrences = sum(1 for game_id in selected_ids for ply in node['games'][game_id]
                          if ply < len(matching[game_id]['_moves']) and matching[game_id]['_moves'][ply] == move)
        moves.append(dict(move=move, games=total, occurrences=occurrences, wins=outcomes['won'], draws=outcomes['draw'],
                          losses=outcomes['lost'], unknown=outcomes['unknown'],
                          win_pct=round(100 * outcomes['won'] / total, 1),
                          draw_pct=round(100 * outcomes['draw'] / total, 1),
                          loss_pct=round(100 * outcomes['lost'] / total, 1)))
    moves.sort(key=lambda entry: (-entry['games'], entry['move']))
    paths = {}
    labels = {}
    for game_id, game in matching.items():
        for ply in node['games'][game_id]:
            sequence = tuple(game['_moves'][:ply])
            path_key = (game['_position_keys'][0], sequence)
            path = paths.setdefault(path_key, dict(moves=list(sequence), initial_fen=game['initial_fen'],
                                                   game_ids=set(), openings=game['_path_openings'][ply]))
            path['game_ids'].add(game_id)
            for label in game['_path_openings'][ply]:
                label_key = (label['name'], label['eco'], label['matched_ply'])
                item = labels.setdefault(label_key, dict(**label, game_ids=set()))
                item['game_ids'].add(game_id)
    for path in paths.values():
        path['game_ids'] = sorted(path['game_ids'])
        path['games'] = len(path['game_ids'])
    for label in labels.values():
        label['games'] = len(label.pop('game_ids'))
    return dict(key=key, fen=board.fen(), games=[public_game(g) for g in matching.values()],
                moves=moves, paths=sorted(paths.values(), key=lambda path: (-path['games'], len(path['moves']))),
                openings=list(labels.values()),
                results=dict(Counter(game_outcome(g) for g in matching.values())),
                colors=dict(Counter(g['color'] for g in matching.values())),
                occurrences=sum(len(node['games'][game_id]) for game_id in ids),
                insights=dict(turn='White' if board.turn else 'Black', check=board.is_check(),
                              legal_moves=board.legal_moves.count()))
