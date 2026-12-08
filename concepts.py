"""Game evidence for Insights. All positions refer to the original PGN ply.

A cue identifies its stated board condition. A prompt identifies an opportunity
to study a question, never the player's intention or a psychological diagnosis.
"""
from collections import Counter, defaultdict
from statistics import median

import chess

from openings import normalize_move
from strategy import TERMS, QUESTIONS, position_features
from workspace import opening_prefix_tree, game_outcome

# Display name / evidence type / exact observation or study instruction.
OPENING = {
    'prep': ('Opening preparation', 'Prompt', 'Revisit the last matched book prefix. Which reply would you prepare?'),
    'repertoire': ('Opening repertoire', 'Book', 'The deepest named line matched by the actual move sequence in the bundled book.'),
    'theory': ('Opening theory', 'Book', 'The played sequence reaches a named line in the bundled opening book.'),
    'book': ('Book move', 'Book', 'The move extends an exact opening-book prefix from the standard starting board.'),
    'novelty': ('Novelty', 'Cue', 'First move outside a matched book prefix. A database departure alone cannot establish a historical novelty.'),
    'transposition': ('Transposition', 'Position', 'Different games in this selection reached the same canonical position by different move sequences.'),
    'gambit': ('Gambit', 'Book', 'The exact book line is named Gambit. Its name supplies the label.'),
    'countergambit': ('Countergambit', 'Book', 'The exact book line is named Countergambit or Counter-Gambit.'),
    'fianchetto': ('Fianchetto', 'Move', 'Your bishop develops from its original square to the adjacent long-diagonal square.'),
    'castle': ('Castling', 'Move', 'Your king castles legally in the game.'),
    'queen': ('Early queen development', 'Cue', 'Your original queen leaves its home square while at least one original minor piece has yet to leave home.'),
    'lead': ('Development lead', 'Cue', 'More of your original knights and bishops have moved from home than your opponent’s. Captured undeveloped pieces receive no credit.'),
    'order': ('Move order', 'Move', 'Your first move in the game. Use replay to explore the exact continuation.'),
    'deviation': ('Repertoire deviation', 'History', 'You played a different move from this position than all of your choices on earlier dates in these filtered games.'),
    'draw': ('Theoretical draw', 'Prompt', 'Study a named opening line from a drawn game. The result cannot establish a forced draw.'),
    'novel_prep': ('Novelty preparation', 'Prompt', 'Try an alternative at the first departure from the local book. Preparation before play is unknown.'),
}
MIDDLE = {
    'safety': ('King safety', 'Cue', 'After your move, a friendly pawn shields your king on the three squares immediately ahead.'),
    'exposure': ('King exposure', 'Cue', 'After your move, your king has no friendly pawn on those three forward squares.'),
    'attack': ('Attack', 'Cue', 'Your moved piece attacks an enemy rook or queen. Check whether the threat is sound.'),
    'counter': ('Counterattack', 'Cue', 'Your previously attacked piece moves and gives check.'),
    'initiative': ('Initiative', 'Cue', 'You give check on consecutive turns, forcing legal replies.'),
    'exchange': ('Exchange', 'Move', 'Your capture is followed immediately by a recapture on its destination.'),
    'exchange_sac': ('Exchange sacrifice', 'Cue', 'Your rook captures a bishop or knight and is immediately recaptured. Inspect compensation.'),
    'sac': ('Sacrifice', 'Cue', 'Your queen or rook captures a lower-valued piece and is immediately recaptured. Intent requires inspection.'),
    'pos_sac': ('Positional sacrifice', 'Prompt', 'At a material concession, look for long-term compensation in files, squares or pawn structure.'),
    'clearance': ('Clearance sacrifice', 'Prompt', 'At a material concession, inspect whether vacating the origin opens a square or line.'),
    'simplify': ('Simplification', 'Cue', 'A non-pawn piece captures another non-pawn and is immediately recaptured.'),
    'liquidate': ('Liquidation', 'Cue', 'Your move completes a sequence of at least three consecutive captures.'),
    'centre': ('Centralisation', 'Move', 'Your non-pawn piece moves closer to the nearest of d4, e4, d5 and e5.'),
    'manoeuvre': ('Manoeuvring', 'Cue', 'The same non-pawn piece makes quiet moves on consecutive account turns.'),
    'prophylaxis': ('Prophylactic move', 'Prompt', 'After an opponent’s attack on your queen or rook, examine the reply and the threats it prevents.'),
    'critical': ('Critical position', 'Prompt', 'A decision in check with multiple legal replies. Compare candidates before continuing.'),
    'dynamic': ('Dynamic play', 'Cue', 'Your capture gives check. Examine activity and the resulting material balance.'),
    'static': ('Static advantage', 'Prompt', 'You have the bishop pair against an opponent without both bishop colours. Assess whether the structure favours them.'),
    'pressure': ('Initiative attack', 'Cue', 'Two consecutive checks by your pieces. Can the defender break the sequence?'),
    'defence': ('Defensive resource', 'Move', 'You evade check with a legal move that also gives check.'),
}
END = {
    'opposition': ('Opposition', 'Position', 'In a kings-and-pawns ending the kings face each other on a file or rank with one intervening square.'),
    'key': ('Key square', 'Prompt', 'Study the attacking king’s route in king and pawn versus king. A key square depends on pawn rank and file.'),
    'square': ('Rule of the square', 'Geometry', 'In king and pawn versus king, compare the defending king’s distance to promotion with pawn moves remaining and whose turn it is. King interference and blockers still matter.'),
    'triangle': ('Triangulation', 'Cue', 'In a pawn ending a king returns to its square after three consecutive king moves by its side. Check what changed.'),
    'lucena': ('Lucena position', 'Candidate', 'Rook and non-rook pawn versus rook: the pawn is on its seventh rank and its king occupies its promotion square. Check the defending king cutoff and bridge.'),
    'philidor': ('Philidor position', 'Candidate', 'Rook and pawn versus rook: defending king on the promotion square, defending rook on its third rank, attacking king and pawn behind that barrier.'),
    'fortress': ('Fortresses', 'Prompt', 'Examine a drawn ending with unequal material. Can the stronger side make progress?'),
    'outside': ('Outside passed pawn', 'Candidate', 'A passer lies outside all other pawns, separated by at least one empty file.'),
    'connected': ('Connected passed pawns', 'Position', 'Two passers of one colour on adjacent files, level or one rank apart.'),
    'zug': ('Zugzwang', 'Prompt', 'Try changing the move in a pawn ending. The game alone does not prove that every legal move worsens the position.'),
    'stale': ('Stalemate', 'Position', 'The side to move has no legal move and is not in check.'),
    'promotion': ('Promotion', 'Move', 'A pawn promotes in the recorded game.'),
    'under': ('Underpromotion', 'Move', 'A pawn promotes to a rook, bishop or knight.'),
    'correspond': ('Corresponding squares', 'Prompt', 'In a pawn ending, which king square must answer the opposing king’s approach?'),
    'draw': ('Theoretical draw', 'Rule', 'A provable draw by insufficient material or stalemate. Other drawn endings require further evidence.'),
    'tablebase': ('Tablebase', 'Eligibility', 'At most seven pieces and no castling rights. Replay to inspect; this scan does not probe an endgame database.'),
}
BEHAVIOUR = {
    'practical': ('Practical chess', 'Clock', 'Your fastest timed decision in the game. Inspect the position and the clock together.'),
    'risk': ('Risk appetite', 'Prompt', 'Study a material concession. One move cannot reveal your tolerance for risk.'),
    'fatigue': ('Decision fatigue', 'Prompt', 'Compare your last timed decision with earlier play. Fatigue cannot be inferred from move number.'),
    'recognition': ('Pattern recognition', 'History', 'An exact non-starting position you had already faced on an earlier date in this selection. Recognition itself is unobserved.'),
    'accuracy': ('Calculation accuracy', 'Review', 'Recalculate an avoidable mate in one played in the game, or a previously saved engine flag. Your mental calculation is unobserved.'),
    'candidates': ('Candidate moves', 'Prompt', 'You faced check and had multiple legal replies. Which candidates would you consider?'),
    'threat': ('Threat awareness', 'Prompt', 'An opponent attacked your rook or queen before your move. Did your reply address it?'),
    'defensive': ('Defensive awareness', 'Prompt', 'You had to respond to check. Inspect the actual reply and its alternatives.'),
    'clock_error': ('Time pressure error', 'Review + clock', 'An avoidable mate in one or saved engine flag coincides with less than your median observed pre-move clock. This is relative clock pressure.'),
    'consistency': ('Consistency', 'Clock', 'Your decision closest to the median move time. Compare the middle time and range across games; this measures pace only.'),
    'tilt': ('Tilt', 'Prompt', 'First decision after your previous dated game ended in a loss. Sequence is observable; emotional state is unknown.'),
    'confidence': ('Overconfidence', 'Prompt', 'At an avoidable mate in one or saved engine flag, ask what you expected. Your confidence was not measured.'),
    'bias': ('Cognitive bias', 'Prompt', 'Revisit a familiar position. Was your earlier move still appropriate? The board does not diagnose bias.'),
    'complexity': ('Complexity sensitivity', 'Cue', 'Your decision with the most legal choices in this game. Branch count is one aspect of difficulty.'),
}
SECTIONS = {'opening': OPENING, 'middlegame': MIDDLE, 'endgame': END, 'behaviour': BEHAVIOUR,
            'strategy': {k: (v[0], v[1], v[2] + ' ' + QUESTIONS[k]) for k, v in TERMS.items()}}
CROSS = {'transposition', 'deviation', 'recognition', 'tilt', 'bias'}
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)


def end_events(board, move, ply, add, king_trail, drawn):
    # Endgame events may belong to either player. Promotions can occur with any material.
    if move and move.promotion:
        add('promotion', ply, chess.piece_name(move.promotion))
        if move.promotion != chess.QUEEN:
            add('under', ply, chess.piece_name(move.promotion))
    if board.is_stalemate():
        add('stale', ply)
        add('draw', ply, 'Stalemate')
    elif board.is_insufficient_material():
        add('draw', ply, 'Insufficient material')
    if chess.popcount(board.occupied) <= 7 and not board.castling_rights:
        add('tablebase', ply)
    kings_pawns = board.occupied == (board.kings | board.pawns)
    if kings_pawns and board.pawns:
        w, b = board.king(chess.WHITE), board.king(chess.BLACK)
        if chess.square_distance(w, b) == 2 and (w % 8 == b % 8 or w // 8 == b // 8):
            add('opposition', ply, 'White to move' if board.turn else 'Black to move')
        for key in ('zug', 'correspond'):
            add(key, ply)
        if len(king_trail) == 4 and king_trail[0] == king_trail[-1] and len(set(king_trail)) == 3:
            add('triangle', ply)
    bare_pawn = chess.popcount(board.pawns) == 1
    if bare_pawn:
        p = chess.msb(board.pawns)
        side = board.color_at(p)
        rank = chess.square_rank(p) if side else 7-chess.square_rank(p)
        goal = chess.square(chess.square_file(p), 7 if side else 0)
        if kings_pawns:
            add('key', ply)
            steps = 7-rank - int(rank == 1)
            dist = chess.square_distance(board.king(not side), goal)
            # A king may capture on the promotion square immediately AFTER promotion.
            inside = dist <= steps + int(board.turn != side)
            add('square', ply, f"King distance {dist}; pawn needs {steps} advances. Geometrically {'inside' if inside else 'outside'} the square.")
        if board.occupied == board.kings | board.rooks | board.pawns and all(
                len(board.pieces(chess.ROOK, c)) == 1 for c in (True, False)):
            if rank == 6 and p % 8 not in (0, 7) and board.king(side) == goal:
                add('lucena', ply)
            defender = next(iter(board.pieces(chess.ROOK, not side)))
            rel = lambda s: chess.square_rank(s) if side else 7-chess.square_rank(s)
            if board.king(not side) == goal and rel(defender) == 5 and rank < 5 and rel(board.king(side)) < 5:
                add('philidor', ply)
    if drawn and chess.popcount(board.occupied) <= 7 and any(
            len(board.pieces(t, True)) != len(board.pieces(t, False)) for t in range(1, 6)):
        add('fortress', ply)
    for side in (True, False):
        own, enemy = board.pieces(chess.PAWN, side), board.pieces(chess.PAWN, not side)
        passed = [p for p in own if not any(abs(e%8-p%8) <= 1 and
                  ((e//8 > p//8) if side else (e//8 < p//8)) for e in enemy)]
        for p in passed:
            others = [q%8 for q in own | enemy if q != p]
            if others and (p%8 < min(others)-1 or p%8 > max(others)+1):
                add('outside', ply, chess.square_name(p))
            if any(abs(p%8-q%8) == 1 and abs(p//8-q//8) <= 1 for q in passed):
                add('connected', ply, chess.square_name(p))


def saved_rows(record):
    # A complete review supersedes a sample. Obsolete engine settings do not qualify.
    from insights import current_review, method_key
    review = current_review(record)
    if not review.get('complete'):
        review = record.get('_move_sample') or {}
    return review.get('rows', []) if review.get('complete') and review.get('method') == method_key() else []


def avoidable_mate(record):
    """Verify a one-ply tactical alternative only when the account was actually mated."""
    moves = record['_moves']
    if len(moves) < 2 or not moves[-1].endswith('#'):
        return None
    ply = len(moves) - 1
    board = chess.Board(record['_position_keys'][ply-1] + ' 0 1')
    if board.turn != (record['color'] == 'white'):
        return None
    played = board.parse_san(moves[-2])
    for alternative in board.legal_moves:
        if alternative == played:
            continue
        after = board.copy(stack=False)
        after.push(alternative)
        for reply in after.legal_moves:
            if after.gives_check(reply):
                after.push(reply)
                mate = after.is_checkmate()
                after.pop()
                if mate:
                    break
        else:
            return ply, f"{moves[-2]} allowed {moves[-1]}; {board.san(alternative)} avoids immediate mate."
    return None


def scan_game(record, section):
    """Index one chapter per game; memoize source-only facts in the workspace cache."""
    cache = record.setdefault('_concept_events', {})
    if section != 'behaviour' and section in cache:
        return cache[section]
    events = {}
    def add(key, ply, note=''):
        row = events.setdefault(key, {'plies': [], 'note': note})
        if not row['plies'] or row['plies'][-1] != ply:
            row['plies'].append(ply)

    own = record['color'] == 'white'
    board = chess.Board(record['initial_fen'])
    standard = board.fen() == chess.STARTING_FEN
    prefix = opening_prefix_tree() if section == 'opening' and standard else {}
    originals = set(chess.SquareSet(chess.BB_BACKRANKS)) if standard else set()
    last_book = last_named = None
    visited_home = {True: set(), False: set()}
    drawn = game_outcome(record) == 'draw'
    prev_capture = None
    capture_run = 0
    prev_own = None
    checked_last = False
    trails = {True: [], False: []}
    max_choices = 0
    if section == 'endgame':
        end_events(board, None, 0, add, [], drawn)
    for ply, san in enumerate(record['_moves'], 1):
        side = board.turn
        move = board.parse_san(san)
        src, dst = move.from_square, move.to_square
        piece = board.piece_type_at(src)
        victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(dst)
        capture = board.is_capture(move)
        in_check = board.is_check()
        before = board.copy(stack=False) if section == 'strategy' and own == side else None
        if section == 'opening':
            next_prefix = prefix.get(normalize_move(san), {})
            labels = next_prefix.get('_labels', [])
            if labels:
                last_named = (ply, labels[0]['name'])
                add('theory', *last_named)
                for label in labels:
                    name = label['name']
                    if 'gambit' in name.lower():
                        add('gambit', ply, name)
                    if 'countergambit' in name.lower().replace('-', '').replace(' ', ''):
                        add('countergambit', ply, name)
            if next_prefix:
                last_book = (ply, san)
                add('book', ply)
            elif prefix and last_book:
                add('novelty', ply)
                add('novel_prep', ply)
            prefix = next_prefix
            if standard:
                back = 0 if side else 7
                if src in originals and src//8 == back and ((piece == chess.KNIGHT and src%8 in (1,6)) or
                                       (piece == chess.BISHOP and src%8 in (2,5))):
                    visited_home[side].add(src)
                if own == side and src in originals and piece == chess.QUEEN and src == chess.square(3, back) and len(visited_home[side]) < 4:
                    add('queen', ply)
                if own == side and len(visited_home[own]) > len(visited_home[not own]):
                    add('lead', ply)
            originals.discard(src)
            originals.discard(dst)
            if side == own:
                if 'order' not in events:
                    add('order', ply)
                if board.is_castling(move):
                    add('castle', ply)
                homes = {(chess.C1,chess.B2), (chess.F1,chess.G2)} if side else {(chess.C8,chess.B7), (chess.F8,chess.G7)}
                if piece == chess.BISHOP and (src,dst) in homes:
                    add('fianchetto', ply)

        if section in ('middlegame','behaviour') and side == own:
            threatened = any(board.is_attacked_by(not own, s) for s in board.pieces(chess.ROOK, own) | board.pieces(chess.QUEEN, own))
            if section == 'behaviour':
                choices = board.legal_moves.count()
                if choices > max_choices:
                    max_choices = choices
                    events.pop('complexity', None)
                    add('complexity', ply-1, f'{choices} legal moves before {san}')
                if threatened:
                    add('threat', ply-1)
                if in_check:
                    add('defensive', ply-1)
                    if choices > 1:
                        add('candidates', ply-1)
            else:
                checks = board.gives_check(move)
                if threatened:
                    add('prophylaxis', ply-1)
                if in_check and board.legal_moves.count() > 1:
                    add('critical', ply-1)
                if in_check and checks:
                    add('defence', ply)
                if checks and board.is_attacked_by(not own, src):
                    add('counter', ply)
                if capture and checks:
                    add('dynamic', ply)
                if checks and checked_last:
                    add('initiative', ply)
                    add('pressure', ply)
                checked_last = checks
                if piece != chess.PAWN and min(chess.square_distance(dst,c) for c in CENTRE) < min(chess.square_distance(src,c) for c in CENTRE):
                    add('centre', ply)
                if not capture and not checks and piece != chess.PAWN:
                    if prev_own == src:
                        add('manoeuvre', ply)
                    prev_own = dst
                else:
                    prev_own = None
        if section in ('middlegame','behaviour') and capture and prev_capture and side != own:
            old_dst, attacker, target = prev_capture
            if dst == old_dst:
                concession = (attacker == chess.ROOK and target in (chess.BISHOP,chess.KNIGHT,chess.PAWN)
                              or attacker == chess.QUEEN and target in (chess.ROOK,chess.BISHOP,chess.KNIGHT,chess.PAWN))
                if section == 'behaviour' and concession:
                    add('risk', ply-1)
                elif section == 'middlegame':
                    add('exchange', ply-1)
                    if attacker != chess.PAWN and target != chess.PAWN:
                        add('simplify', ply-1)
                    if concession:
                        for k in ('sac','pos_sac','clearance'):
                            add(k, ply-1)
                        if attacker == chess.ROOK and target in (chess.KNIGHT,chess.BISHOP):
                            add('exchange_sac', ply-1)
        capture_run = capture_run+1 if capture else 0
        prev_capture = (dst,piece,victim) if capture else None
        board.push(move)
        if section == 'strategy' and own == side:
            for k, squares in position_features(board, own, before, move).items():
                add(k, ply, ', '.join(squares))
            add('prophylaxis', ply)
        elif section == 'middlegame' and own == side:
            king = board.king(own)
            direction = 1 if own else -1
            shield = [s for s in board.pieces(chess.PAWN, own) if abs(s%8-king%8) <= 1 and s//8-king//8 == direction]
            add('safety' if shield else 'exposure', ply)
            if board.attacks(dst) & (board.pieces(chess.ROOK, not own) | board.pieces(chess.QUEEN, not own)):
                add('attack', ply)
            if capture_run >= 3:
                add('liquidate', ply)
            pair = lambda c: len({(s%8+s//8)%2 for s in board.pieces(chess.BISHOP,c)}) == 2
            if pair(own) and not pair(not own):
                add('static', ply)
        elif section == 'endgame':
            trail = trails[side]
            if piece == chess.KING and not capture:
                if not trail:
                    trail.append(src)
                trail.append(dst)
                del trail[:-4]
            else:
                trail.clear()
            end_events(board, move, ply, add, trail, drawn)
    if section == 'opening':
        if last_book:
            add('prep', *last_book)
        if last_named:
            add('repertoire', *last_named)
            if drawn:
                add('draw', *last_named)
    if section == 'behaviour':
        timings = [r for r in record.get('_timing', {}).get('rows', []) if r['color'] == record['color'] and r['seconds'] is not None]
        if timings:
            mid = median(r['seconds'] for r in timings)
            for key, row in [('practical',min(timings,key=lambda r:r['seconds'])), ('fatigue',timings[-1]),
                             ('consistency',min(timings,key=lambda r:abs(r['seconds']-mid)))]:
                note = f"{row['seconds']:g}s used; game median {mid:g}s"
                add(key,row['ply']-1,note)
        clocks = {r['ply']: r['remaining'] for r in timings if r['remaining'] is not None}
        clock_mid = median(clocks.values()) if clocks else None
        flags = {r['ply']: r['category'] for r in saved_rows(record)
                 if r['category'] in ('inaccuracy', 'mistake', 'blunder', 'allows_mate', 'loses_mate')}
        mate = avoidable_mate(record)
        if mate:
            flags[mate[0]] = mate[1]
        for ply, reason in sorted(flags.items()):
            for key in ('confidence', 'accuracy'):
                add(key, ply-1, reason)
            if ply in clocks and clocks[ply] < clock_mid:
                add('clock_error', ply-1, f"{reason} · {clocks[ply]:g}s remaining")
    else:
        cache[section] = events
    return events


def collection_hits(records, term):
    """Relational concepts depend on other games in this exact selection."""
    result = defaultdict(list)
    if term == 'transposition':
        paths, visits = {}, defaultdict(list)
        for game in records:
            keys = game['_position_keys']
            path = paths.setdefault((None, keys[0]), len(paths))
            for ply, san in enumerate(game['_moves'], 1):
                path = paths.setdefault((path, san), len(paths))
                visits[keys[ply]].append((game['id'], path, ply))
        for group in visits.values():
            if len(group) < 2:
                continue
            by_game = Counter(g for g, _, _ in group)
            by_path = Counter(path for _, path, _ in group)
            both = Counter((g,path) for g,path,_ in group)
            for g, path, ply in group:
                if len(group) - by_game[g] - by_path[path] + both[g,path] > 0:
                    result[g].append(ply)
        return result
    if term == 'tilt':
        # Unordered or simultaneous finishes cannot establish an immediate predecessor.
        finishes = defaultdict(list)
        for game in records:
            if isinstance(game.get('end_time'), (int,float)):
                finishes[game['end_time']].append(game)
        previous = []
        for stamp in sorted(finishes):
            current = finishes[stamp]
            if len(current) == len(previous) == 1 and game_outcome(previous[0]) == 'lost':
                g = current[0]
                first = int((g['color'] == 'white') != chess.Board(g['initial_fen']).turn)
                if first < len(g['_moves']):
                    result[g['id']].append(first)
            previous = current
        return result
    days = defaultdict(list)
    for game in records:
        if game.get('date'):
            days[game['date']].append(game)
    earlier = defaultdict(set)
    for date in sorted(days):
        today = defaultdict(set)
        for game in days[date]:
            side = game['color']
            for index, (key, san) in enumerate(zip(game['_position_keys'], game['_moves'])):
                if (key.split()[1] == 'w') != (side == 'white'):
                    continue
                prior = earlier.get(key)
                if prior and term == 'deviation' and san not in prior:
                    result[game['id']].append(index+1)
                elif prior and term in ('recognition','bias') and key != chess.STARTING_FEN.rsplit(' ',2)[0]:
                    result[game['id']].append(index)
                today[key].add(san)
        for key, moves in today.items():
            earlier[key].update(moves)
    return result


def chapter_page(records, section, term, offset, revision):
    """Small automatic pages bound request time; dynamic joins use all selected games."""
    if section not in SECTIONS or term not in SECTIONS[section] or offset < 0:
        raise ValueError('Unknown chapter, concept or page.')
    cross = term in CROSS and section in ('opening','behaviour')
    size = len(records) if cross else 32
    page = records[offset:offset+size]
    together = collection_hits(records, term) if cross else {}
    rows = []
    count = 0
    for g in page:
        if cross:
            event = dict(plies=sorted(together.get(g['id'], [])), note='')
        else:
            event = scan_game(g, section).get(term)
        if not event or not event['plies']:
            continue
        plies = event['plies']
        first = plies[0]
        rows.append(dict(id=g['id'], opponent=g['opponent'], color=g['color'], date=g['date'],
                         plies=plies, key=g['_position_keys'][first], note=event['note'],
                         first_san=g['_moves'][first-1] if first else None))
        count += len(plies)
    done = offset+len(page)
    return dict(rows=rows, occurrences=count, processed=done, total=len(records),
                more=done<len(records), revision=revision)
