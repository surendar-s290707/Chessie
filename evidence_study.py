"""Exploratory, game-level habit comparisons and a saved-evidence move finder.

See docs/evidence-study.md for denominators, selection bias and scope.
"""
from collections import defaultdict
from datetime import date
from math import log, sqrt
from statistics import median

import chess

from insight_patterns import game_facts
from openings import normalize_move
from workspace import opening_prefix_tree

# These describe choices a player can revisit. Ratings and forced replies can
# supply context but are poor coaching targets. Outcome is never a predictor.
HABITS = {
    'queen_share': ('queen moves', 'Identify what your queen move achieved. Compare a developing move.'),
    'repeat_share': ('consecutive moves by the same piece', 'Before moving that piece again, name one useful move by another piece.'),
    'capture_share': ('captures', 'Before exchanging, picture the recapture and compare one quiet move.'),
    'check_share': ('checks', 'Before checking, find the strongest reply and one alternative.'),
    'move_time': ('time per move', 'Replay one decision with the clock visible. Where was an extra calculation worth the time?'),
}
CONTEXTS = {**{key: label for key, (label, _) in HABITS.items()},
            'familiarity': 'previously seen positions', 'queenless': 'decisions without queens',
            'under_check': 'replies to check', 'rating_gap': 'rating advantage'}
MOVE_TYPES = ('best', 'book', 'brilliant', 'inaccuracy', 'mistake', 'blunder')


def partition(rows, habit, threshold, conditions):
    arms = ([], [])
    for row in rows:
        values = row['values']
        if any(values.get(field) is None or (values[field] > cutoff) != high
               for field, cutoff, high in conditions):
            continue
        value = values.get(habit)
        if value is not None:
            arms[value > threshold].append(row)
    return arms


def arm_summary(rows):
    outcomes = [r['values']['outcome'] for r in rows]
    return dict(n=len(rows), wins=outcomes.count(1), draws=outcomes.count(.5),
                losses=outcomes.count(0), score=sum(outcomes)/len(rows) if rows else None,
                game=rows[-1]['game_id'] if rows else None)


def membership(rows, predicate):
    """Bit i represents game i. Intersections need no copies of game records."""
    return sum(1 << i for i, row in enumerate(rows) if predicate(row['values']))


def count(mask):
    return bin(mask).count('1')  # Also works on the project's Python 3.9 setup.


def supported_splits(habit, thresholds, masks):
    """Enumerate all supported conjunctions. More restrictions can only remove games."""
    first = masks[habit]
    if min(map(count, first)) < 3:
        return
    # For identical evidence keep the explanation with the fewest conditions.
    splits = {first: ()}
    for field, threshold in thresholds.items():
        if field == habit:
            continue
        extended = dict(splits)
        for arms, conditions in splits.items():
            for high, mask in enumerate(masks[field]):
                restricted = (arms[0] & mask, arms[1] & mask)
                if min(map(count, restricted)) < 3:
                    continue
                candidate = conditions + ((field, threshold, bool(high)),)
                if restricted not in extended or len(candidate) < len(extended[restricted]):
                    extended[restricted] = candidate
        splits = extended
    yield from splits.items()


def top_study(rows, games=()):
    """Select one contrast on earlier dates, freeze its direction, then test it once."""
    dated = {}
    for row in rows:
        try:
            date.fromisoformat(row['date'])
        except (TypeError, ValueError):
            continue
        if row['color'] not in ('white', 'black') or row['control'] in (None, '', '?', '-'):
            continue
        if row['values']['outcome'] in (0, .5, 1):
            dated[row['game_id']] = row
    rows = sorted(dated.values(), key=lambda r: (r['date'], r['game_id']))
    dates = sorted({r['date'] for r in rows})
    result = dict(eligible=len(rows), tested=0, lead=None)
    if len(dates) < 4:
        return result
    cutoff = dates[min(len(dates)-2, len(dates)*2//3)]
    groups = defaultdict(list)
    for row in rows:
        if row['date'] < cutoff:
            groups[(row['color'], row['control'])].append(row)
    best_rank = 0
    winner = None
    for group, earlier in groups.items():
        thresholds = {}
        for field in CONTEXTS:
            values = [r['values'][field] for r in earlier if r['values'].get(field) is not None]
            if values and min(values) < max(values):
                thresholds[field] = median(values)
        masks = {}
        for field, threshold in thresholds.items():
            masks[field] = tuple(membership(earlier, lambda v: v.get(field) is not None
                                 and (v[field] > threshold) == high) for high in (False, True))
        wins = membership(earlier, lambda v: v['outcome'] == 1)
        draws = membership(earlier, lambda v: v['outcome'] == .5)
        for habit in HABITS:
            if habit not in masks:
                continue
            for (low, high), conditions in supported_splits(habit, thresholds, masks):
                result['tested'] += 1
                sizes = count(low), count(high)
                scores = [(count(arm & wins) + .5 * count(arm & draws)) / n
                          for arm, n in zip((low, high), sizes)]
                gap = scores[1] - scores[0]
                rank = abs(gap) / sqrt(1/sizes[0] + 1/sizes[1])
                simpler_tie = (winner is not None and rank == best_rank
                               and len(conditions) < len(winner[3]))
                if rank > best_rank or simpler_tie:
                    best_rank = rank
                    winner = group, habit, thresholds[habit], conditions, earlier, gap
    if not winner:
        return result
    group, habit, threshold, conditions, earlier, direction = winner
    earlier = [arm_summary(arm) for arm in partition(earlier, habit, threshold, conditions)]
    later = [r for r in rows if r['date'] >= cutoff and (r['color'], r['control']) == group]
    arms = [arm_summary(arm) for arm in partition(later, habit, threshold, conditions)]
    status, gap, margin = 'insufficient', None, None
    if min(arm['n'] for arm in arms) >= 3:
        gap = arms[1]['score'] - arms[0]['score']
        # One-sided Hoeffding bound for independent bounded game scores.
        margin = sqrt(log(20)/2 * sum(1/arm['n'] for arm in arms))
        if gap * direction <= 0:
            status = 'did_not_repeat'
        else:
            status = 'clearer' if abs(gap) > margin else 'tentative'
    result['lead'] = dict(habit=habit, label=HABITS[habit][0], question=HABITS[habit][1],
                          group=group, threshold=threshold, cutoff=cutoff, earlier=earlier, later=arms,
                          earlier_gap=direction, later_gap=gap, margin=margin, status=status,
                          contexts=[dict(field=f, label=CONTEXTS[f], threshold=t, high=h)
                                    for f, t, h in conditions])
    if games and habit != 'move_time':
        # A final check or capture can be a consequence of winning. Keep the
        # original thresholds and context, vary only the target habit.
        by_id = {g['id']: g for g in games}
        revised = []
        for row in later:
            facts = game_facts(by_id[row['game_id']])[:-1]
            if habit == 'queen_share':
                values = [f['piece'] == 'queen' for f in facts]
            else:
                field = {'repeat_share': 'repeat', 'capture_share': 'capture', 'check_share': 'check'}[habit]
                values = [f[field] for f in facts if f[field] is not None]
            revised.append(dict(row, values=dict(row['values'], **{habit: sum(values)/len(values) if values else None})))
        result['lead']['without_last'] = [arm_summary(arm) for arm in partition(revised, habit, threshold, conditions)]
    return result


def sacrifice_candidate(record, ply):
    """The top-line rook/queen trades down and the opponent immediately recaptures."""
    moves = record['_moves']
    if ply >= len(moves):
        return False
    board = chess.Board(record['_position_keys'][ply-1] + ' 0 1')
    move = board.parse_san(moves[ply-1])
    piece, target = board.piece_type_at(move.from_square), board.piece_type_at(move.to_square)
    cheaper = {chess.ROOK: (chess.PAWN, chess.KNIGHT, chess.BISHOP),
               chess.QUEEN: (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK)}
    if target not in cheaper.get(piece, ()):
        return False
    board.push(move)
    reply = board.parse_san(moves[ply])
    return reply.to_square == move.to_square and board.is_capture(reply)


def book_moves(game):
    """Exact standard-start theory, including both sides and unnamed trie prefixes."""
    if game['_position_keys'][0] != ' '.join(chess.STARTING_FEN.split()[:4]):
        return
    node = opening_prefix_tree()
    for ply, san in enumerate(game['_moves'], 1):
        node = node.get(normalize_move(san))
        if node is None:
            break
        yield ply, san


def review_tags(game, row, color):
    kind = row['category']
    if row.get('forced'):
        return ['forced']
    tags = [kind]
    if row['san'] == row.get('best_move'):
        tags.append('best')
        scores = row.get('scores', [])
        after = scores[1].get('cp') if len(scores) == 2 else None
        sign = 1 if color == 'white' else -1
        if kind == 'unflagged' and after is not None and sign * after >= 0 and sacrifice_candidate(game, row['ply']):
            tags.append('brilliant')
    return tags


def labelled_plies(game, kind, method):
    if kind == 'book':
        for ply, san in book_moves(game):
            if (ply % 2 == 1) == (game['color'] == 'white'):
                yield ply, san, 'Exact local book prefix'
        return
    # Prefer complete full-game coverage. Never count the overlapping sample twice.
    for field in ('_insight', '_move_sample'):
        review = game.get(field) or {}
        if review.get('method') != method or not review.get('complete'):
            continue
        for row in review.get('rows', []):
            if kind in review_tags(game, row, game['color']):
                yield row['ply'], row['san'], review['engine']
        break


def move_page(records, kind, order, offset, method):
    if kind not in MOVE_TYPES or order not in ('recent', 'oldest') or offset < 0:
        raise ValueError('Choose a listed move label, order and page.')
    # Undated games always follow dated ones. Order within each game is by ply.
    dated = sorted((g for g in records if g['date']), key=lambda g: (g['date'], g['id']),
                   reverse=order == 'recent')
    games = dated + sorted((g for g in records if not g['date']), key=lambda g: g['id'])
    matches, total = [], 0
    for game in games:
        for ply, san, evidence in labelled_plies(game, kind, method):
            if offset <= total < offset + 8:
                matches.append(dict(game=game['id'], opponent=game['opponent'], date=game['date'],
                                    ply=ply, san=san, evidence=evidence))
            total += 1
    return dict(rows=matches, total=total, offset=offset)
