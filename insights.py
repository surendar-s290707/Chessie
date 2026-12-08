"""Personal, descriptive insights; no causal or predictive player score.

Clock preparation lives in clock_data.py. Existing workspace selection is the
only game filter. Engine review is opt-in, resumable, and uses short requests.
Definitions, sources and worked examples: docs/insights-methodology.md.
"""
import copy
import hashlib
import math
from collections import Counter, defaultdict
from statistics import mean, median
from threading import Lock

import chess
import clock_data
import engine_analysis
import storage
import insight_patterns
from evidence_study import top_study
from strategy import strategy_report
from workspace import game_outcome, save_game_details

METHOD = 'clock-review-v1'
BATCH_MOVES = 4  # Operational bound: at most eight quick engine calls/request.
REVIEW_LOCK = Lock()
FLAGGED = {'inaccuracy', 'mistake', 'blunder'}


def method_key():
    return f'{METHOD}:{engine_analysis.SEARCH_SECONDS}:{engine_analysis.SEARCH_DEPTH}:{engine_analysis.HASH_MB}'


def current_review(record):
    review = record.get('_insight') or {}
    return review if review.get('method') == method_key() else {}


def ensure_clocks(token, records):
    for record in records:
        if record.get('_timing', {}).get('version') != clock_data.VERSION:
            timing = clock_data.backfill_clocks(record)
            save_game_details(token, record['id'], {'_timing': timing})
            record['_timing'] = timing


def classify_move(before, after, color, forced=False):
    """Lichess-style finite-CP convention, with explicit mate/search exclusions.

    C(cp)=tanh(.00368208*cp/2) is the algebraically equivalent, overflow-safe
    [-1,1] transform. Thresholds .1/.2/.3 come from Lichess Advice.scala;
    they are not newly invented scientific error boundaries or human win odds.
    """
    direction = 1 if color == 'white' else -1
    result = dict(category='unflagged', cp_loss=None, chance_loss=None, forced=forced)
    if forced:
        result['category'] = 'forced'
        return result
    if before.get('mate') is not None or after.get('mate') is not None:
        result['category'] = 'mate_line_changed'
        if after.get('mate') is not None and after.get('mate_winner') != color and before.get('mate') is None:
            result['category'] = 'allows_mate'
        elif before.get('mate') is not None and before.get('mate_winner') == color and after.get('mate_winner') != color:
            result['category'] = 'loses_mate'
        elif before.get('mate_winner') == after.get('mate_winner'):
            result['category'] = 'mate_continues'
        return result
    first, second = direction * before['cp'], direction * after['cp']
    loss = first - second
    if loss < 0:
        result['category'] = 'search_inconsistent'
        return result
    delta = math.tanh(.00368208 * first / 2) - math.tanh(.00368208 * second / 2)
    result.update(cp_loss=loss, chance_loss=delta)
    for threshold, label in ((.3, 'blunder'), (.2, 'mistake'), (.1, 'inaccuracy')):
        if delta >= threshold:
            result['category'] = label
            break
    return result


def sampled_plies(record):
    """Choose one account decision per third, reproducibly and before looking at scores."""
    plies = [fact['ply'] for fact in insight_patterns.game_facts(record)]
    count = min(3, len(plies))
    chosen = set()
    for i in range(count):
        segment = plies[i * len(plies) // count:(i + 1) * len(plies) // count]
        seed = hashlib.sha256(f"{record['id']}:{i}".encode()).digest()
        chosen.add(segment[int.from_bytes(seed[:8], 'big') % len(segment)])
    return chosen


def analyse_batch(token, record, restart=False, sample=False, opponent=False):
    """Commit a bounded batch atomically; no background engine or new process.

    Saved next_fen/next_ply avoids replaying all earlier SAN at every request.
    Incomplete games never enter aggregate comparisons. A failed batch preserves
    the last committed checkpoint, so retry cannot double-count its moves.
    """
    if not REVIEW_LOCK.acquire(blocking=False):
        raise engine_analysis.EngineFailure('engine_busy', 'review', 'Another game review is running. Retry shortly.')
    try:
        field = '_opponent_review' if opponent else ('_move_sample' if sample else '_insight')
        color = record['color']
        if opponent:
            color = 'black' if color == 'white' else 'white'
        saved = storage.read_game_insight(token, record['id'], field) or {}
        if restart or saved.get('method') != method_key():
            saved = dict(method=method_key(), rows=[], next_ply=0,
                         next_fen=record['initial_fen'], complete=False, engine=None)
        review = copy.deepcopy(saved)
        if review['complete']:
            return review
        board = chess.Board(review['next_fen'])
        selected = sampled_plies(record) if sample else None
        processed = 0
        for index in range(review['next_ply'], len(record['_moves'])):
            san = record['_moves'][index]
            own_move = board.turn == (color == 'white')
            own_move = own_move and (selected is None or index + 1 in selected)
            if own_move and processed >= BATCH_MOVES:
                break
            if own_move:
                forced = board.legal_moves.count() == 1
                before = engine_analysis.evaluate_position(board.copy(stack=False))
            board.push_san(san)
            if own_move:
                after = engine_analysis.evaluate_position(board.copy(stack=False))
                if before['engine'] != after['engine'] or review['engine'] not in (None, before['engine']):
                    raise engine_analysis.EngineFailure('engine_changed', 'review', 'Engine version changed. Restart this game’s review.')
                review['engine'] = before['engine']
                result = classify_move(before, after, color, forced)
                result.update(ply=index + 1, san=san, best_move=next(iter(before.get('pv', [])), None),
                              before_depth=before.get('depth'), after_depth=after.get('depth'))
                result['scores'] = [{key: score.get(key) for key in ('cp', 'mate', 'mate_winner')}
                                    for score in (before, after)]
                result['reply_line'] = after.get('pv', [])[:4]
                review['rows'].append(result)
                processed += 1
            review['next_ply'] = index + 1
            review['next_fen'] = board.fen(en_passant='fen')
        review['complete'] = review['next_ply'] == len(record['_moves'])
        save_game_details(token, record['id'], {field: review})
        return review
    finally:
        REVIEW_LOCK.release()


def wilson_interval(wins, total):
    """95% binomial score interval; not a clustered or causal confidence claim."""
    if not total:
        return None
    z = 1.959963984540054
    p = wins / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [max(0, centre - radius), min(1, centre + radius)]


def result_summary(records):
    counts = Counter(game_outcome(record) for record in records)
    known = sum(counts[key] for key in ('won', 'draw', 'lost'))
    return dict(games=len(records), wins=counts['won'], draws=counts['draw'], losses=counts['lost'],
                unknown=counts['unknown'], win_rate=counts['won'] / known if known else None,
                win_interval=wilson_interval(counts['won'], known),
                timeout_losses=sum(record['result'] == 'timeout' for record in records))


def own_clocks(record):
    return [row for row in record.get('_timing', {}).get('rows', []) if row['color'] == record['color']]


def outcome_times(records):
    """Each game contributes one median; ratings describe those same games."""
    groups = defaultdict(list)
    differences = defaultdict(list)
    for record in records:
        outcome = game_outcome(record)
        values = [row['seconds'] for row in own_clocks(record) if row['seconds'] is not None]
        if not values:
            continue
        groups[outcome].append(median(values))
        own = record['players'][record['color']]['rating']
        other = record['players']['black' if record['color'] == 'white' else 'white']['rating']
        if own is not None and other is not None:
            differences[outcome].append(own - other)
    return [dict(outcome=outcome, games=len(groups[outcome]),
                 seconds=median(groups[outcome]) if groups[outcome] else None,
                 rating_difference=median(differences[outcome]) if differences[outcome] else None,
                 rated_games=len(differences[outcome])) for outcome in ('won', 'draw', 'lost')]


def eligible_moves(record):
    timings = {row['ply']: row for row in own_clocks(record) if row['seconds'] is not None}
    if not timings:
        return []
    elapsed_mid = median(row['seconds'] for row in timings.values())
    clock_mid = median(row['remaining'] for row in timings.values())
    rows = []
    for move in current_review(record).get('rows', []):
        timing = timings.get(move['ply'])
        if timing and move['category'] in FLAGGED | {'unflagged'} and not move['forced']:
            rows.append(dict(move, seconds=timing['seconds'], remaining=timing['remaining'],
                             pace='quicker' if timing['seconds'] <= elapsed_mid else 'slower',
                             clock='less' if timing['remaining'] <= clock_mid else 'more'))
    return rows


def paired_clock_comparison(records):
    """Equal-weight, within-game comparisons; no independent-move inference."""
    pairs = {'less': [], 'more': []}
    for record in records:
        rows = eligible_moves(record)
        for clock in pairs:
            grouped = {pace: [row for row in rows if row['clock'] == clock and row['pace'] == pace]
                       for pace in ('quicker', 'slower')}
            if not all(grouped.values()):
                continue
            pairs[clock].append(dict(
                game_id=record['id'], moves=sum(len(group) for group in grouped.values()),
                **{pace: mean(row['category'] in FLAGGED for row in group) for pace, group in grouped.items()}))
    comparisons = []
    for clock, games in pairs.items():
        differences = [game['quicker'] - game['slower'] for game in games]
        comparisons.append(dict(clock=clock, games=len(games), moves=sum(game['moves'] for game in games),
                                quicker=mean(game['quicker'] for game in games) if games else None,
                                slower=mean(game['slower'] for game in games) if games else None,
                                difference_range=[min(differences), max(differences)] if games else None))
    return comparisons


def review_examples(records):
    candidates = []
    for record in records:
        clocks = {row['ply']: row for row in own_clocks(record)}
        facts = {row['ply']: row for row in insight_patterns.game_facts(record)}
        for move in current_review(record).get('rows', []):
            if move['category'] not in FLAGGED | {'allows_mate', 'loses_mate'}:
                continue
            timing = clocks.get(move['ply'], {})
            fact = facts.get(move['ply'], {})
            if fact.get('in_check'):
                prompt = 'Compare the legal replies to this check.'
            elif fact.get('capture'):
                prompt = 'Before capturing, inspect the opponent’s recapture.'
            elif fact.get('check'):
                prompt = 'Find the opponent’s best reply to your check.'
            elif fact.get('repeat'):
                prompt = 'Compare moving this piece again with another legal choice.'
            else:
                prompt = 'Find the opponent’s forcing reply before choosing a move.'
            candidates.append(dict(move, game_id=record['id'], opponent=record['opponent'],
                                   date=record['date'], outcome=game_outcome(record),
                                   position_key=fact.get('key'), piece=fact.get('piece'), prompt=prompt, color=record['color'],
                                   seconds=timing.get('seconds'), remaining=timing.get('remaining')))
    candidates.sort(key=lambda row: (row['category'] in ('allows_mate', 'loses_mate'), row['chance_loss'] or 0), reverse=True)
    # Prefer different games before a second example from the same game.
    selected, seen = [], set()
    for row in candidates:
        if row['game_id'] not in seen:
            selected.append(row)
            seen.add(row['game_id'])
        if len(selected) == 3:
            break
    return selected


def evaluation_notes(games):
    """One game's scored decisions for the notebook, sampled evenly for display."""
    for game in games:
        rows = [row for row in current_review(game)['rows'] if row.get('scores')]
        if not rows:
            continue
        count = min(4, len(rows))
        shown = [rows[(2*i+1)*len(rows)//(2*count)] for i in range(count)]
        return dict(game_id=game['id'], opponent=game['opponent'], engine=current_review(game)['engine'],
                    count=len(rows), moves=[{key: row[key] for key in ('ply', 'san', 'scores', 'category')}
                                            for row in shown])
    return None


def cohort_summary(records):
    complete = [record for record in records if current_review(record).get('complete')]
    engines = Counter(current_review(record)['engine'] for record in complete)
    engine = engines.most_common(1)[0][0] if engines else None
    # A configuration change must not silently mix engine versions in a chart.
    comparable = [record for record in complete if current_review(record)['engine'] == engine]
    # Whole-game statistics keep their original denominator. Sampled rows only
    # supply individual decisions and the destination map, once per game.
    samples = []
    for game in records:
        sample = game.get('_move_sample') or {}
        if (not current_review(game).get('complete') and sample.get('method') == method_key()
                and sample.get('complete') and sample.get('rows')):
            samples.append(dict(game, _insight=sample))
    decision_engine = engine or next((g['_insight']['engine'] for g in samples), None)
    samples = [g for g in samples if g['_insight']['engine'] == decision_engine]
    decisions = comparable + samples
    labels = Counter(move['category'] for record in comparable for move in current_review(record)['rows'])
    return dict(results=result_summary(records), outcome_times=outcome_times(records),
                reviewed_games=len(comparable), excluded_engine_games=len(complete) - len(comparable),
                engine=engine, categories=dict(labels), comparisons=paired_clock_comparison(comparable),
                notes=evaluation_notes(decisions), sample_games=len(samples), decision_engine=decision_engine,
                sample_moves=sum(len(g['_insight']['rows']) for g in samples),
                examples=review_examples(decisions), patterns=insight_patterns.build_patterns(records, comparable, decisions))


def build_report(records):
    # Defensive distinct-game identity even if a caller supplies repeated rows.
    records = list({record['id']: record for record in records}.values())
    groups = defaultdict(list)
    for record in records:
        groups[(record['time_control'], record['color'])].append(record)
    cohorts = []
    for (control, color), games in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        cohorts.append(dict(key=f'{control}|{color}', control=control, color=color, **cohort_summary(games)))
    # Compatibility summaries remain available, but the UI uses the entire
    # shared selection, never silently the first colour/time-control subgroup.
    colors = sorted({record['color'] for record in records})
    controls = sorted({record['time_control'] for record in records})
    selected = dict(cohorts[0]) if len(cohorts) == 1 else cohort_summary(records)
    selected.update(color=colors[0] if len(colors) == 1 else 'all', colors=colors, controls=controls)
    selected['strategy'] = strategy_report(records)
    selected['study'] = top_study(selected['patterns']['relationship']['rows'], records)
    reviews = [current_review(record) for record in records]
    clocks = [row for record in records for row in own_clocks(record)]
    account_moves = 0
    for record in records:
        starts = chess.Board(record['initial_fen']).turn == (record['color'] == 'white')
        account_moves += (len(record['_moves']) + int(starts)) // 2
    pending = [dict(id=record['id'], opponent=record['opponent'], date=record['date'],
                    cohort=f"{record['time_control']}|{record['color']}")
               for record in records if not current_review(record).get('complete')]
    unscanned = [r for r in records if not current_review(r).get('complete')
                 and not ((r.get('_move_sample') or {}).get('method') == method_key()
                          and r.get('_move_sample', {}).get('complete')) and insight_patterns.game_facts(r)]
    # Spread each pass across the dates currently available. First pass costs
    # at most 8 games × 3 decisions × 2 evaluations. Subsequent passes resume.
    unscanned.sort(key=lambda r: (r['date'], r['id']))
    size = min(8, len(unscanned))
    scan_queue = [unscanned[(2*i+1)*len(unscanned)//(2*size)]['id'] for i in range(size)]
    return dict(results=result_summary(records), selected=selected, cohorts=cohorts, pending=pending, scan_queue=scan_queue,
                coverage=dict(games=len(records), complete=sum(bool(review.get('complete')) for review in reviews),
                              partial=sum(bool(review) and not review.get('complete', False) for review in reviews),
                              reviewed_moves=sum(len(review.get('rows', [])) for review in reviews),
                              timed_moves=sum(row['seconds'] is not None for row in clocks),
                              account_moves=account_moves,
                              unsupported_games=sum(record.get('_timing', {}).get('status') != 'supported' for record in records)),
                method=method_key())
