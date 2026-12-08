"""Inspectable game patterns, not causes of wins/losses.

Uses parsed SAN and existing canonical position keys. No PGN downloads, engine
calls or fitted predictive model. Definitions: docs/patterns-methodology.md.
"""
import math
from collections import Counter, defaultdict
from statistics import mean, median

import chess
from player_intelligence import build_intelligence

from position_tree import canonical_position_key
from workspace import game_outcome

FLAGGED = {'inaccuracy', 'mistake', 'blunder'}
START_KEY = canonical_position_key(chess.Board())
PIECES = ('pawn', 'knight', 'bishop', 'rook', 'queen', 'king')


def game_facts(record):
    """Cache board facts in the existing workspace; replay SAN only once.

    Piece type is measured BEFORE a move (a promotion is a pawn move).
    Repeat means moving the same piece on consecutive account turns, not a
    judgement about development. Castling is one king move, never two moves.
    """
    if '_insight_facts' in record:
        return record['_insight_facts']
    board = chess.Board(record['initial_fen'])
    own = record['color'] == 'white'
    facts, previous_destination = [], None
    keys = record.get('_position_keys', [])
    for index, san in enumerate(record['_moves']):
        move = board.parse_san(san)
        if move and board.turn == own:
            facts.append(dict(ply=index + 1, san=san,
                key=keys[index] if index < len(keys) else canonical_position_key(board),
                piece=chess.piece_name(board.piece_type_at(move.from_square)),
                destination=chess.square_name(move.to_square),
                capture=board.is_capture(move), castle=board.is_castling(move),
                check=board.gives_check(move), in_check=board.is_check(),
                queens=bool(board.pieces(chess.QUEEN, chess.WHITE) | board.pieces(chess.QUEEN, chess.BLACK)),
                repeat=None if previous_destination is None else move.from_square == previous_destination))
            previous_destination = move.to_square
        board.push(move)
    record['_insight_facts'] = facts
    return facts


def results(records):
    counts = Counter(game_outcome(record) for record in records)
    known = sum(counts[outcome] for outcome in ('won', 'draw', 'lost'))
    return dict(games=len(records), wins=counts['won'], draws=counts['draw'], losses=counts['lost'],
                unknown=counts['unknown'], score=(counts['won'] + .5 * counts['draw']) / known if known else None)


def rating_gap(record):
    own = record['players'][record['color']]['rating']
    other = record['players']['black' if record['color'] == 'white' else 'white']['rating']
    return own - other if own is not None and other is not None else None


def result_groups(records, field):
    grouped = defaultdict(list)
    for record in records:
        if field == 'opponent':
            gap = rating_gap(record)
            label = 'Rating missing' if gap is None else 'Higher rated' if gap < 0 else 'Lower rated' if gap > 0 else 'Equal rating'
        elif field == 'month':
            label = record['date'][:7] or 'Date missing'
        elif field == 'rated':
            label = {True: 'Rated', False: 'Unrated'}.get(record.get('rated'), 'Status missing')
        elif field == 'finish':
            opponent = 'black' if record['color'] == 'white' else 'white'
            label = record.get(opponent, {}).get('result', 'unknown') if game_outcome(record) == 'won' else record['result']
        else:
            label = record['opening']
        grouped[label].append(record)
    rows = [dict(label=label, **results(games), example=dict(game_id=games[0]['id'], ply=0))
            for label, games in grouped.items()]
    return sorted(rows, key=lambda row: row['label'] if field == 'month' else (-row['games'], row['label']))


def average_ranks(values):
    """One-based midranks: ties receive their mean rank (NIST convention)."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.] * len(values)
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and values[order[end]] == values[order[start]]:
            end += 1
        for index in order[start:end]:
            ranks[index] = (start + 1 + end) / 2
        start = end
    return ranks


def spearman(points):
    """Descriptive rank association, with no p-value or causal interpretation."""
    if len(points) < 2:
        return None
    x, y = average_ranks([p['x'] for p in points]), average_ranks([p['y'] for p in points])
    mx, my = mean(x), mean(y)
    denominator = math.sqrt(sum((v - mx) ** 2 for v in x) * sum((v - my) ** 2 for v in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / denominator if denominator else None


def familiarity(records):
    """Prior-date exposure within this sample; never use later/same-date games.

    Exact canonical positions only. Each position counts once per game. The
    normal starting position is excluded. Unknown dates/first date have no
    exposure estimate, rather than being labelled 'unfamiliar'.
    """
    dates = defaultdict(list)
    for record in records:
        if record['date']:
            dates[record['date']].append(record)
    seen, estimates = set(), {}
    for day in sorted(dates):
        today = set()
        for record in dates[day]:
            positions = {fact['key'] for fact in game_facts(record)} - {START_KEY}
            if seen and positions:
                estimates[record['id']] = len(positions & seen) / len(positions)
            today.update(positions)
        seen.update(today)
    return estimates


def associations(records):
    known_before = familiarity(records)
    series = {key: [] for key in ('rating_gap', 'familiarity', 'queen_share', 'repeat_share', 'capture_share', 'length')}
    for record in records:
        outcome = {'won': 1., 'draw': .5, 'lost': 0.}.get(game_outcome(record))
        if outcome is None:
            continue
        facts = game_facts(record)
        repeats = [fact for fact in facts if fact['repeat'] is not None]
        values = dict(rating_gap=rating_gap(record), familiarity=known_before.get(record['id']),
                      queen_share=mean(f['piece'] == 'queen' for f in facts) if facts else None,
                      repeat_share=mean(f['repeat'] for f in repeats) if repeats else None,
                      capture_share=mean(f['capture'] for f in facts) if facts else None,
                      length=len(record['_moves']) / 2)
        for key, value in values.items():
            if value is not None:
                series[key].append(dict(x=value, y=outcome, game_id=record['id'], opponent=record['opponent'], date=record['date']))
    return {key: dict(points=points, rho=spearman(points), games=len(points)) for key, points in series.items()}


def relationship_data(records, comparable):
    """One complete feature vector per game; missing observations remain null.

    The client chooses two axes without refetching or changing the shared game
    collection. Engine-derived fields require a complete compatible review.
    """
    columns = {
        'rating_gap': dict(label='Your rating − opponent rating', unit='rating'),
        'player_rating': dict(label='Your rating', unit='rating'),
        'opponent_rating': dict(label='Opponent rating', unit='rating'),
        'familiarity': dict(label='Previously encountered positions', unit='percent'),
        'queen_share': dict(label='Queen-move share', unit='percent'),
        'repeat_share': dict(label='Same-piece repeat share', unit='percent'),
        'capture_share': dict(label='Capture share', unit='percent'),
        'check_share': dict(label='Moves giving check', unit='percent'),
        'under_check': dict(label='Decisions while in check', unit='percent'),
        'queenless': dict(label='Decisions with both queens off', unit='percent'),
        'length': dict(label='Game length', unit='moves'),
        'move_time': dict(label='Median time per move', unit='seconds'),
        'flag_rate': dict(label='Flagged-move rate', unit='percent'),
        'cp_loss': dict(label='Mean evaluation loss', unit='cp'),
        'outcome': dict(label='Game result', unit='outcome'),
    }
    exposure = familiarity(records)
    reviews = {record['id']: record for record in comparable}
    rows = []
    for record in records:
        facts = game_facts(record)
        repeated = [fact['repeat'] for fact in facts if fact['repeat'] is not None]
        times = [row['seconds'] for row in record.get('_timing', {}).get('rows', [])
                 if row['color'] == record['color'] and row['seconds'] is not None]
        eligible = review_rows(reviews[record['id']]) if record['id'] in reviews else []
        eligible_plies = {move['ply'] for move in eligible}
        losses = [row['cp_loss'] for row in record.get('_insight', {}).get('rows', [])
                  if row['ply'] in eligible_plies and row.get('cp_loss') is not None]
        own = record['color']; other = 'black' if own == 'white' else 'white'
        values = dict(rating_gap=rating_gap(record), player_rating=record['players'][own]['rating'],
            opponent_rating=record['players'][other]['rating'], familiarity=exposure.get(record['id']),
            queen_share=mean(f['piece'] == 'queen' for f in facts) if facts else None,
            repeat_share=mean(repeated) if repeated else None,
            capture_share=mean(f['capture'] for f in facts) if facts else None,
            check_share=mean(f['check'] for f in facts) if facts else None,
            under_check=mean(f['in_check'] for f in facts) if facts else None,
            queenless=mean(not f['queens'] for f in facts) if facts else None,
            length=len(record['_moves']) / 2, move_time=median(times) if times else None,
            flag_rate=mean(move['flagged'] for move in eligible) if eligible else None,
            cp_loss=mean(losses) if losses else None,
            outcome={'won': 1., 'draw': .5, 'lost': 0.}.get(game_outcome(record)))
        rows.append(dict(game_id=record['id'], opponent=record['opponent'], date=record['date'],
                         color=own, control=record['time_control'], values=values))
    return dict(columns=columns, rows=rows)


def review_rows(record):
    # Caller supplies complete reviews from one method and one engine version.
    moves = {row['ply']: row for row in record['_insight']['rows']}
    return [dict(fact, flagged=moves[fact['ply']]['category'] in FLAGGED)
            for fact in game_facts(record) if fact['ply'] in moves
            and moves[fact['ply']]['category'] in FLAGGED | {'unflagged'}
            and not moves[fact['ply']]['forced']]


def quality_group(reviewed, field, value):
    rates, moves, flagged, example = [], 0, 0, None
    for record, rows in reviewed:
        selected = [row for row in rows if row[field] == value]
        if not selected:
            continue
        rates.append(mean(row['flagged'] for row in selected))
        moves += len(selected)
        flagged += sum(row['flagged'] for row in selected)
        if example is None:
            match = next((row for row in selected if row['flagged']), None)
            if match:
                example = dict(game_id=record['id'], ply=match['ply'] - 1)
    return dict(rate=mean(rates) if rates else None, games=len(rates), moves=moves, flagged=flagged, example=example)


def piece_patterns(records, reviewed, decision_games=()):
    mate_events = defaultdict(list)
    for game in decision_games:
        mate_plies = {row['ply'] for row in game['_insight']['rows']
                      if row['category'] in ('allows_mate', 'loses_mate')}
        for fact in game_facts(game):
            if fact['ply'] in mate_plies:
                mate_events[fact['piece']].append((game['id'], fact))
    pieces = []
    for piece in PIECES:
        destinations = {}
        games, total = set(), 0
        for record in records:
            for fact in game_facts(record):
                if fact['piece'] != piece:
                    continue
                total += 1; games.add(record['id'])
                square = destinations.setdefault(fact['destination'], dict(moves=0, flagged=0, reviewed=0,
                    example=dict(game_id=record['id'], ply=fact['ply'] - 1)))
                square['moves'] += 1
        for record, rows in reviewed:
            for row in rows:
                if row['piece'] == piece:
                    square = destinations[row['destination']]
                    square['reviewed'] += 1
                    if row['flagged']:
                        square['flagged'] += 1
                        square['flagged_example'] = dict(game_id=record['id'], ply=row['ply'] - 1)
        for game_id, fact in mate_events[piece]:
            square = destinations[fact['destination']]
            square['mate_events'] = square.get('mate_events', 0) + 1
            square['mate_example'] = dict(game_id=game_id, ply=fact['ply'] - 1)
        pieces.append(dict(piece=piece, mate_events=len(mate_events[piece]), moves=total, games=len(games), destinations=destinations,
                           quality=quality_group(reviewed, 'piece', piece)))
    return pieces


def decision_pair(first_visits, reviews):
    """Match different first choices across games with comparable engine labels."""
    examples = {True: {}, False: {}}
    for game, fact in first_visits:
        label = reviews.get((game['id'], fact['ply']))
        if label is not None:
            examples[label].setdefault(fact['san'], dict(game_id=game['id'], ply=fact['ply'] - 1, san=fact['san']))
    for san, flagged in examples[True].items():
        for alternative_san, alternative in examples[False].items():
            if alternative_san != san:
                return dict(flagged=flagged, alternative=alternative)
    return None


def recurring_positions(records, reviewed):
    """First decision per game/node partitions continuation results without repeats."""
    nodes = {}
    reviews = {(record['id'], row['ply']): row['flagged'] for record, rows in reviewed for row in rows}
    for record in records:
        for fact in game_facts(record):
            key = fact['key']
            if key == START_KEY:
                continue
            node = nodes.setdefault(key, dict(key=key, games={}, occurrences=0, flagged_games=set(), flagged_visits=[]))
            node['occurrences'] += 1
            if reviews.get((record['id'], fact['ply'])):
                node['flagged_games'].add(record['id'])
                node['flagged_visits'].append((record, fact))
            node['games'].setdefault(record['id'], (record, fact))
    candidates = [node for node in nodes.values() if len(node['games']) >= 2 or node['flagged_games']]
    for node in candidates:
        node['choices_count'] = len({f['san'] for _, f in node['games'].values()})
        node['pair'] = decision_pair(node['games'].values(), reviews) if node['flagged_games'] else None
    candidates.sort(key=lambda node: (node['pair'] is None, -len(node['flagged_games']), node['choices_count'] == 1, -len(node['games']), node['key']))
    output, signatures = [], set()
    for node in candidates:
        grouped, paths = defaultdict(list), set()
        for record, fact in node['games'].values():
            grouped[fact['san']].append((record, fact))
            paths.add((record['initial_fen'], tuple(record['_moves'][:fact['ply'] - 1])))
        # Avoid filling the sidebar with adjacent positions from the same games.
        signature = (frozenset(node['games']), frozenset(node['flagged_games']))
        if signature in signatures:
            continue
        signatures.add(signature)
        choices = [dict(san=san, **results([g for g, _ in pairs]),
                        example=dict(game_id=pairs[0][0]['id'], ply=pairs[0][1]['ply']))
                   for san, pairs in grouped.items()]
        record, fact = next(iter(node['games'].values()))
        visit_pairs = {(g['id'], f['ply']):(g,f) for g,f in [*node['games'].values(), *node['flagged_visits']]}
        visits = [dict(game_id=g['id'], ply=f['ply']-1, date=g['date'], san=f['san'],
                       outcome=game_outcome(g), flagged=reviews.get((g['id'], f['ply']), False))
                  for g, f in visit_pairs.values()]
        visits.sort(key=lambda visit: (visit['date'], visit['game_id'], visit['ply']))
        output.append(dict(key=node['key'], **results([g for g, _ in node['games'].values()]),
            occurrences=node['occurrences'], paths=len(paths), flagged_games=len(node['flagged_games']),
            visits=visits, decision_pair=node['pair'],
            example=dict(game_id=record['id'], ply=fact['ply'] - 1),
            choices=sorted(choices, key=lambda row: (-row['games'], row['san']))))
        if len(output) == 3:
            break
    return dict(total=len(candidates), shown=output)


def replay_decision(records):
    """Find a real decision even in a one-game collection without engine coverage."""
    for record in records:
        facts = game_facts(record)
        if not facts:
            continue
        fact = next((f for f in facts if f['in_check']), None)
        if fact is None:
            fact = next((f for f in facts if f['capture']), facts[len(facts) // 2])
        question = ('How would you answer the check?' if fact['in_check'] else
                    'Would you make this capture?' if fact['capture'] else 'What would you play here?')
        return dict(game_id=record['id'], opponent=record['opponent'], ply=fact['ply'] - 1,
                    key=fact['key'], san=fact['san'], color=record['color'], question=question)
    return None


def build_patterns(records, comparable, decisions=None):
    reviewed = [(record, review_rows(record)) for record in comparable]
    decision_rows = reviewed if decisions is None else [(g, review_rows(g)) for g in decisions]
    contexts = {}
    for field, labels in [('capture', ('Non-captures', 'Captures')), ('in_check', ('Not in check', 'Replies to check')),
                          ('queens', ('Queens off', 'Queen(s) on')), ('repeat', ('Different piece', 'Same piece again')),
                          ('check', ('No check given', 'Checks given')), ('castle', ('Other moves', 'Castling'))]:
        contexts[field] = [dict(label=label, **quality_group(reviewed, field, value)) for value, label in enumerate(labels)]
    relationship = relationship_data(records, comparable)
    return dict(intelligence=build_intelligence(relationship['rows'], contexts),
                groups={field: result_groups(records, field) for field in ('opening', 'opponent', 'month', 'rated', 'finish')},
                associations=associations(records), pieces=piece_patterns(records, decision_rows, comparable if decisions is None else decisions), replay=replay_decision(records),
                contexts=contexts, positions=recurring_positions(records, decision_rows),
                relationship=relationship)
