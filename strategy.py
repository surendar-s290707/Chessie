"""Player-perspective strategy at one reproducible post-move checkpoint per game."""
from collections import Counter, defaultdict

import chess

from workspace import game_outcome

# The test is visible beside the name. A cue is a reason to inspect the board.
TERMS = {
    'isolated': ('Isolated pawn', 'Structure', 'A pawn with no friendly pawn anywhere on either adjacent file.'),
    'doubled': ('Doubled pawns', 'Structure', 'Two or more friendly pawns share a file.'),
    'passed': ('Passed pawn', 'Structure', 'No enemy pawn ahead on the same or adjacent files. Pieces can still stop it.'),
    'protected': ('Protected passed pawn', 'Structure', 'A passed pawn defended by a friendly pawn.'),
    'connected': ('Connected passed pawns', 'Structure', 'Passers on adjacent files, level or one rank apart.'),
    'majority': ('Pawn majority', 'Structure', 'More friendly than enemy pawns on a wing: a–d or e–h.'),
    'minority': ('Pawn minority', 'Structure', 'Fewer friendly than enemy pawns on a wing: a–d or e–h.'),
    'islands': ('Pawn island', 'Structure', 'Each uninterrupted run of occupied friendly pawn files is one island. The comparison tracks two or more islands.'),
    'chain': ('Pawn chain', 'Structure', 'At least one pair of friendly pawns linked by diagonal pawn defence.'),
    'backward': ('Backward pawn', 'Candidate', 'Adjacent friendly pawns are all further advanced and an enemy pawn attacks the empty advance square.'),
    'weak_pawn': ('Weak pawn', 'Candidate', 'An attacked pawn lacks a friendly pawn defender. Other pieces may defend it adequately.'),
    'break': ('Pawn break', 'Candidate', 'The played non-capturing pawn push immediately attacks an enemy pawn.'),
    'blockade': ('Blockade', 'Candidate', 'A friendly non-pawn piece sits directly in front of an enemy passer.'),
    'outpost': ('Outpost', 'Candidate', 'A minor piece on the enemy half has pawn support and no adjacent enemy pawn ahead that could challenge it by advancing.'),
    'knight_outpost': ('Knight outpost', 'Candidate', 'A knight meets the outpost test. Check whether the opponent can trade it off.'),
    'weak_square': ('Weak square', 'Candidate', 'An enemy minor piece on your half cannot be challenged by an adjacent friendly pawn advancing on its file.'),
    'strong_square': ('Strong square', 'Candidate', 'Your minor piece occupies a pawn-supported square on the enemy half. Check the exchanges available.'),
    'space': ('Space advantage', 'Candidate', 'Your pawns occupy more squares on the enemy half than enemy pawns occupy on yours. This measures pawn footholds only.'),
    'activity': ('Piece activity', 'Candidate', 'A friendly minor or major piece attacks an enemy non-pawn piece other than the king. Inspect its mobility and safety.'),
    'coordination': ('Piece coordination', 'Candidate', 'Two or more friendly non-pawn pieces attack the same enemy non-king piece.'),
    'restriction': ('Restriction', 'Candidate', 'A friendly pawn covers a potential landing square of an enemy knight. Other escapes may exist.'),
    'prophylaxis': ('Prophylaxis', 'Study question', 'What was the opponent threatening before your move? Replay both positions and check which replies it prevented.'),
    'good_bishop': ('Good bishop', 'Candidate', 'A bishop has no friendly pawn on its square colour. Inspect its diagonals and targets.'),
    'bad_bishop': ('Bad bishop', 'Candidate', 'A bishop has a friendly pawn immediately on one of its forward diagonals. Its other diagonal may still be useful.'),
    'bishop_pair': ('Bishop pair', 'Structure', 'You have a bishop on each square colour, including promoted bishops.'),
    'open': ('Open file', 'Structure', 'A file contains no pawn of either colour.'),
    'semi_open': ('Semi-open file', 'Structure', 'A file contains enemy pawns and no friendly pawns.'),
    'lift': ('Rook lift', 'Candidate', 'The played rook move went forward from its back rank to at least its third rank.'),
    'rook_activity': ('Rook activity', 'Candidate', 'A friendly rook occupies an open or friendly semi-open file. Check for targets and entry squares.'),
}


QUESTIONS = {
    'isolated': 'Can the pawn advance with tempo, or can the opponent fix it on this square?',
    'doubled': 'What open file or central control did you gain for these doubled pawns?',
    'passed': 'Which piece can stop the passer if it advances one square?',
    'protected': 'Can the opponent undermine the pawn that supports your passer?',
    'connected': 'Which passer can advance while its neighbour still supports the promotion plan?',
    'majority': 'Which pawn exchange on this wing could leave you a passer?',
    'minority': 'Can a pawn exchange leave the opponent a fixed target?',
    'islands': 'Which island has a pawn that needs piece support?',
    'chain': 'Can the opponent attack the base of your chain?',
    'backward': 'Can this pawn advance safely with piece support?',
    'weak_pawn': 'Count the defenders and attackers before committing a piece to defence.',
    'break': 'After the pawn exchange, which file or diagonal opens?',
    'blockade': 'Can the passer dislodge your blockading piece?',
    'outpost': 'Which enemy piece could exchange your outpost occupant?',
    'knight_outpost': 'Which targets can the knight reach, and can the opponent trade it?',
    'weak_square': 'Can you exchange the intruder or prevent another piece from using its square?',
    'strong_square': 'Can your piece stay on this square long enough to threaten something?',
    'space': 'Which of your pieces can safely use the space behind your pawns?',
    'activity': 'Can the attacking piece improve its position if the target moves?',
    'coordination': 'What happens to the joint attack if either attacking piece is exchanged?',
    'restriction': 'Trace the knight’s remaining safe routes.',
    'prophylaxis': 'Try the opponent’s intended continuation against your move on the board.',
    'good_bishop': 'Which useful diagonal can the bishop actually enter?',
    'bad_bishop': 'Can a pawn break free this bishop, or does it have another useful diagonal?',
    'bishop_pair': 'Which pawn break would open lines for both bishops?',
    'open': 'Which rook can occupy the file and find an entry square?',
    'semi_open': 'Can a rook pressure the first enemy pawn on this file?',
    'lift': 'Can the rook now swing sideways toward a target?',
    'rook_activity': 'Is there a safe entry square on this file?',
}


def position_features(board, color, before=None, move=None):
    """Return square evidence by term. Attacks are geometric, including pinned pieces."""
    found = {}
    own = board.pieces(chess.PAWN, color)
    enemy = board.pieces(chess.PAWN, not color)
    file_of, rank = chess.square_file, chess.square_rank
    files = {file_of(s) for s in own}
    enemy_files = {file_of(s) for s in enemy}
    step = 1 if color else -1

    def mark(key, *squares):
        found.setdefault(key, set()).update(squares)

    def ahead(pawn, other, direction):
        return direction * (rank(other) - rank(pawn)) > 0

    def passers(pawns, opponents, direction):
        return [p for p in pawns if not any(abs(file_of(p)-file_of(e)) <= 1
                                            and ahead(p, e, direction) for e in opponents)]

    own_passers = passers(own, enemy, step)
    for p in own:
        neighbours = [s for s in own if abs(file_of(s)-file_of(p)) == 1]
        defenders = board.attackers(color, p) & own
        if not neighbours:
            mark('isolated', p)
        if sum(file_of(s) == file_of(p) for s in own) >= 2:
            mark('doubled', p)
        if defenders:
            mark('chain', p, *defenders)
        elif board.is_attacked_by(not color, p):
            mark('weak_pawn', p)
        if p in own_passers:
            mark('passed', p)
            if defenders:
                mark('protected', p, *defenders)
            for q in own_passers:
                if abs(file_of(q)-file_of(p)) == 1 and abs(rank(q)-rank(p)) <= 1:
                    mark('connected', p, q)
        front = p + 8 * step
        if (neighbours and all(ahead(p, q, step) for q in neighbours) and board.piece_at(front) is None
                and board.attackers(not color, front) & enemy):
            mark('backward', p)
    islands = sum(f - 1 not in files for f in files)
    if islands >= 2:
        mark('islands', *own)
    for wing in (range(4), range(4, 8)):
        ours = [s for s in own if file_of(s) in wing]
        theirs = [s for s in enemy if file_of(s) in wing]
        if len(ours) != len(theirs):
            mark('majority' if len(ours) > len(theirs) else 'minority', *ours, *theirs)
    for p in passers(enemy, own, -step):
        blocker = p - 8 * step
        if board.color_at(blocker) == color and board.piece_type_at(blocker) != chess.PAWN:
            mark('blockade', p, blocker)

    def advanced(square, white):
        return rank(square) >= 4 if white else rank(square) <= 3

    footholds = [s for s in own if advanced(s, color)]
    if len(footholds) > sum(advanced(s, not color) for s in enemy):
        mark('space', *footholds)
    for side, opposing in ((color, enemy), (not color, own)):
        direction = 1 if side else -1
        for s in board.pieces(chess.KNIGHT, side) | board.pieces(chess.BISHOP, side):
            if not advanced(s, side):
                continue
            challenge = any(abs(file_of(p)-file_of(s)) == 1 and ahead(s, p, direction) for p in opposing)
            if side != color:
                if not challenge:
                    mark('weak_square', s)
            elif board.attackers(side, s) & own:
                mark('strong_square', s)
                if not challenge:
                    mark('outpost', s)
                    if board.piece_type_at(s) == chess.KNIGHT:
                        mark('knight_outpost', s)
    for s in chess.scan_forward(board.occupied_co[not color] & ~board.kings):
        attackers = board.attackers(color, s) - own - board.pieces(chess.KING, color)
        if attackers and board.piece_type_at(s) != chess.PAWN:
            mark('activity', s, *attackers)
        if len(attackers) >= 2:
            mark('coordination', s, *attackers)
    for knight in board.pieces(chess.KNIGHT, not color):
        for s in board.attacks(knight):
            if board.color_at(s) != (not color) and board.attackers(color, s) & own:
                mark('restriction', knight, s)
    bishops = board.pieces(chess.BISHOP, color)
    def shade(s):
        return (rank(s) + file_of(s)) % 2
    if len({shade(s) for s in bishops}) == 2:
        mark('bishop_pair', *bishops)
    for s in bishops:
        if all(shade(p) != shade(s) for p in own):
            mark('good_bishop', s)
        if any(rank(p)-rank(s) == step and abs(file_of(p)-file_of(s)) == 1 for p in own):
            mark('bad_bishop', s)
    for f in range(8):
        if f not in files:
            mark('semi_open' if f in enemy_files else 'open', *[chess.square(f, r) for r in range(8)])
    for s in board.pieces(chess.ROOK, color):
        if file_of(s) not in files:
            mark('rook_activity', s)
    if before is not None and move is not None:
        p = move.to_square
        kind = before.piece_type_at(move.from_square)
        if kind == chess.PAWN and board.piece_type_at(p) == chess.PAWN and not before.is_capture(move) and board.attacks(p) & enemy:
            mark('break', p)
        if kind == chess.ROOK and rank(move.from_square) == (0 if color else 7) and step*(rank(p)-rank(move.from_square)) >= 2:
            mark('lift', p)
    return {key: [chess.square_name(s) for s in sorted(squares)] for key, squares in found.items()}


def game_snapshot(record):
    """Later middle account move for even lengths. Use existing canonical keys for replay."""
    if '_strategy_snapshot' not in record:
        own = record['color'] == 'white'
        first = 0 if chess.Board(record['initial_fen']).turn == own else 1
        indices = range(first, len(record['_moves']), 2)
        snapshot = None
        if indices:
            index = indices[len(indices)//2]
            before = chess.Board(record['_position_keys'][index] + ' 0 1')
            move = before.parse_san(record['_moves'][index])
            after = before.copy(stack=False)
            after.push(move)
            snapshot = dict(key=record['_position_keys'][index+1], ply=index+1, game_id=record['id'],
                            color=record['color'], control=record['time_control'], opponent=record['opponent'], san=record['_moves'][index],
                            motifs=position_features(after, own, before, move))
        record['_strategy_snapshot'] = snapshot
    return record['_strategy_snapshot']


def strategy_report(records):
    """One outcome per eligible game. Keep one replay per group and outcome."""
    snapshots = []
    for record in records:
        snap = game_snapshot(record)
        if snap:
            snapshots.append((snap, game_outcome(record)))
    rows = {}
    for key, (name, kind, description) in TERMS.items():
        study = kind == 'Study question'
        counts = {'with': Counter(), 'without': Counter()}
        examples = {}
        strata = defaultdict(lambda: {'with': [], 'without': []})
        for snap, outcome in snapshots:
            group = 'with' if study or key in snap['motifs'] else 'without'
            counts[group][outcome] += 1
            score = {'won': 1, 'draw': .5, 'lost': 0}.get(outcome)
            if score is not None:
                strata[snap['color'], snap['control']][group].append(score)
            bucket = group + '-' + outcome
            if bucket not in examples:
                examples[bucket] = {k: v for k, v in snap.items() if k != 'motifs'}
                examples[bucket].update(outcome=outcome, group=group, squares=snap['motifs'].get(key, []))
        # Weight each comparable clock/colour group by its smaller arm.
        # The two means in a group always receive the same weight.
        weight = matched_groups = 0
        difference = 0
        for arms in strata.values():
            yes, no = arms['with'], arms['without']
            n = min(len(yes), len(no))
            if n:
                weight += n
                matched_groups += 1
                difference += n * (sum(yes)/len(yes) - sum(no)/len(no))
        rows[key] = dict(overlap_groups=matched_groups, overlap_weight=weight,
                         overlap_gap=difference/weight if weight else None, name=name, kind=kind, description=description, question=QUESTIONS[key], counts=counts, examples=list(examples.values()))
    return dict(terms=rows, games=len(snapshots), excluded=len(records)-len(snapshots))
