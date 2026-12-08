"""Clock deductions, not thinking time. See docs/insights-methodology.md."""
import io
import math
import re

import chess.pgn

VERSION = 1


def extract_clocks(parsed, raw):
    """Read clocks once from the already parsed mainline, retaining missingness.

    Supported: whole-game base seconds with optional Fischer increment. A player's
    first observation is not inferred from the initial time. Missing clocks break
    that player's chain; clock jumps are never silently clamped to zero.
    """
    control = str(raw.get('time_control') or parsed.headers.get('TimeControl', '?'))
    header = parsed.headers.get('TimeControl', '?')
    match = re.fullmatch(r'([1-9]\d*)(?:\+(\d+))?', control)
    status = 'supported'
    if not match or raw.get('time_class') == 'daily':
        status = 'unsupported_control'
    elif header not in ('?', '-', control):
        status = 'conflicting_control'
    increment = int(match.group(2) or 0) if match else 0
    previous = {True: None, False: None}
    turn = parsed.board().turn
    rows = []
    for ply, node in enumerate(parsed.mainline(), 1):
        after = node.clock()
        if after is not None and (not math.isfinite(after) or after < 0):
            after = None
        before = previous[turn]
        elapsed = None
        reason = status if status != 'supported' else 'missing_clock'
        if status == 'supported' and before is not None and after is not None:
            value = before + increment - after
            if 0 <= value <= before:
                elapsed, reason = round(value, 6), None
            else:
                reason = 'inconsistent_clock'
        rows.append(dict(ply=ply, color='white' if turn else 'black',
                         seconds=elapsed, remaining=before, reason=reason))
        previous[turn] = after
        turn = not turn
    return dict(version=VERSION, status=status, rows=rows)


def backfill_clocks(record):
    """Compatibility for older saved records; callers persist the result once."""
    parsed = chess.pgn.read_game(io.StringIO(record.get('pgn', '')))
    if parsed is None or parsed.errors:
        return dict(version=VERSION, status='unreadable', rows=[])
    clocks = extract_clocks(parsed, record)
    if len(clocks['rows']) != len(record['_moves']):
        return dict(version=VERSION, status='mismatched_moves', rows=[])
    return clocks
