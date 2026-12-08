"""Search the selected personal database. A language model may translate a question
into these fields. Only the local, deterministic executor can return games.
"""
import json
import math
import os
import re
from collections import Counter

import chess
import requests

from evidence_study import MOVE_TYPES, labelled_plies
from insight_patterns import game_facts
from insights import method_key
from position_tree import canonical_position_key
from workspace import game_outcome, matches_verdict, VERDICT_OPTIONS

ENUMS = dict(time_class=('rapid', 'blitz', 'bullet', 'daily'), color=('white', 'black'),
             outcome=('won', 'draw', 'lost'), event=(*MOVE_TYPES, 'castle', 'check', 'capture'),
             position=('here', 'similar'),
             reason=tuple(sorted({val.partition('_')[2] for val,_ in VERDICT_OPTIONS if '_' in val})))
TEXT_FIELDS = ('opponent', 'opening', 'eco', 'year', 'line')
EXAMPLES = 'Try “rapid losses as Black”, “my blunders”, ‘opening "Sicilian"’, or “after e4 e5 Nf3”.'
ALIASES = dict(wins='won', win='won', losses='lost', loss='lost', draws='draw', drawn='draw', lose='lost', winning='won', losing='lost',
               checks='check', captures='capture', castled='castle', castling='castle',
               blunders='blunder', inaccuracies='inaccuracy', mistakes='mistake', blundered='blunder', resignation='resigned', checkmate='checkmated',
               agreement='agreed', abandonment='abandoned')


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) - set(ENUMS) - set(TEXT_FIELDS):
        raise ValueError('This question contains an unsupported condition. ' + EXAMPLES)
    for field, value in plan.items():
        if not isinstance(value, str) or not value.strip() or len(value) > 160:
            raise ValueError('Invalid search condition.')
        if field in ENUMS and value not in ENUMS[field]:
            raise ValueError('Unsupported search value for ' + field)
    for field, pattern in dict(eco=r'[A-E][0-9]{2}', year=r'[0-9]{4}', opponent=r'[\w-]{1,50}').items():
        if field in plan and not re.fullmatch(pattern, plan[field]):
            raise ValueError('Invalid ' + field)
    if 'position' in plan and 'line' in plan:
        raise ValueError('Choose one position reference per question.')
    return plan


def read_question(question):
    """Parse a small conjunction grammar. Unrecognised words must not broaden a query."""
    plan = {}
    def add(key, value):
        if key in plan and plan[key] != value:
            raise ValueError('Choose one ' + key + ' per question.')
        plan[key] = value

    def extract(pattern, field, text, transform=str):
        def replace(match):
            add(field, transform(match.group(1)))
            return ' '
        return re.sub(pattern, replace, text, flags=re.I)

    remaining = extract(r'\bopening\s+"([^"]+)"', 'opening', question)
    remaining = extract(r'\b(?:against|vs)\s+@?([\w-]+)', 'opponent', remaining)
    remaining = extract(r'\bafter\s+(.+)$', 'line', remaining)
    remaining = extract(r'\b([a-e][0-9]{2})\b', 'eco', remaining, str.upper)
    remaining = extract(r'\b([0-9]{4})\b', 'year', remaining)
    remaining = re.sub(r'\bon time\b','timeout',remaining, flags=re.I)
    remaining = re.sub(r'\b(?:this|current) position\b', 'here', remaining.lower())
    words = re.findall(r"[\w-]+|[^\w\s?,.]", remaining)
    ignored = set('all my the i me games game show list find count how many which what openings most common where was were do did make made by have played playing as in from with where a an move moves and please'.split())
    for word in words:
        word = ALIASES.get(word, word)
        if word in ignored:
            continue
        field = next((k for k, choices in ENUMS.items() if word in choices), None)
        if field is None:
            raise ValueError(EXAMPLES)
        add(field, word)
    if not plan and 'openings' not in words and not re.fullmatch(r'(?:all|my|games|show|list|\s)+', question.lower()):
        raise ValueError(EXAMPLES)
    return validate_plan(plan)


def model_plan(question):
    """Only explicit local-model mode contacts the loopback Ollama API."""
    model = os.environ.get('CHESSIE_OLLAMA_MODEL')
    if not model:
        raise ValueError('Local AI is not configured. Choose built-in search.')
    fields = {k: dict(type='string', enum=list(v)) for k,v in ENUMS.items()}
    fields.update({k: dict(type='string') for k in TEXT_FIELDS})
    fields['unsupported'] = dict(type='boolean')
    schema = dict(type='object', properties=fields, additionalProperties=False)
    instruction = ('Translate a personal chess game search into the supplied schema. Omit unspecified fields. '
                   'Outcome and colour are from the account perspective. Event describes an account move. '
                   'here means the current board. similar means games sharing positions with the reviewed game. '
                   'line is legal SAN from the starting position. If any condition is unsupported or ambiguous, return {"unsupported":true}.')
    try:
        response = requests.post('http://127.0.0.1:11434/api/chat', timeout=(2, 25), allow_redirects=False,
                                 json=dict(model=model, stream=False, format=schema, options=dict(temperature=0),
                                           messages=[dict(role='system', content=instruction), dict(role='user', content=question)]))
        response.raise_for_status()
        plan = json.loads(response.json()['message']['content'])
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        raise RuntimeError('Local AI could not translate the question. Try built-in search or check Ollama.') from error
    if not isinstance(plan, dict) or plan.pop('unsupported', False) or not plan:
        raise ValueError('This question could not be translated into supported search fields.')
    return validate_plan(plan)


def line_key(line):
    board = chess.Board()
    tokens = re.sub(r'\b\d+\.(?:\.\.)?', ' ', line.rstrip(' ?')).split()
    if not 1 <= len(tokens) <= 80:
        raise ValueError('Enter 1–80 legal SAN moves after “after”.')
    for token in tokens:
        board.push_san(token)
    return canonical_position_key(board)


def similar_positions(games, anchor):
    """Weighted Jaccard over distinct positions, excluding the common start.
    IDF downweights frequently reached boards. Return the strongest shared replay.
    """
    start = canonical_position_key(chess.Board())
    positions = {g['id']: set(g['_position_keys']) - {start} for g in games}
    frequencies = Counter(key for keys in positions.values() for key in keys)
    weights = {key: 1 + math.log((1+len(games))/(1+n)) for key,n in frequencies.items()}
    source = positions[anchor]
    result = {}
    for game in games:
        other = positions[game['id']]
        shared = source & other
        if game['id'] != anchor and shared:
            score = math.fsum(weights[k] for k in shared) / math.fsum(weights[k] for k in source | other)
            key = min(shared, key=lambda k: (frequencies[k], k))
            result[game['id']] = (score, len(shared), game['_position_keys'].index(key))
    return result


def search(games, plan, fen='', anchor=''):
    validate_plan(plan)
    position = plan.get('position')
    key = line_key(plan['line']) if 'line' in plan else None
    if position == 'here':
        if not isinstance(fen, str) or len(fen.split()) != 6:
            raise ValueError('A full current-board FEN is required.')
        board = chess.Board(fen)
        if not board.is_valid():
            raise ValueError('Invalid current-board position.')
        key = canonical_position_key(board)
    similar = {}
    if position == 'similar':
        if anchor not in {g['id'] for g in games}:
            raise ValueError('Review a game in this selection first.')
        similar = similar_positions(games, anchor)
    rows, outcomes, openings = [], Counter(), Counter()
    event = plan.get('event')
    coverage = 0
    for g in games:
        outcome = game_outcome(g)
        if any(plan[k] != value for k,value in [('outcome',outcome), ('color',g['color']),
                ('time_class',g.get('time_class')), ('year',g['date'][:4]), ('eco',g['eco'])] if k in plan):
            continue
        reason = plan.get('reason')
        if reason and not matches_verdict(g, outcome + '_' + reason):
            continue
        if plan.get('opponent',g['opponent']).lower() != g['opponent'].lower() or plan.get('opening','').lower() not in g['opening'].lower():
            continue
        ply, evidence, score = 0, g['opening'], None
        if position == 'similar':
            if g['id'] not in similar:
                continue
            score, count, ply = similar[g['id']]
            evidence = f'{count} shared positions · {score:.1%} weighted overlap'
        if key:
            if key not in g['_positions']:
                continue
            ply = g['_position_keys'].index(key)
            evidence = 'Reached the requested position'
        if event:
            if event in MOVE_TYPES:
                if event != 'book' and any((g.get(f) or {}).get('method') == method_key()
                        and (g.get(f) or {}).get('complete') for f in ('_insight', '_move_sample')):
                    coverage += 1
                decisions = labelled_plies(g, event, method_key())
            else:
                decisions = ((f['ply'], f['san'], 'Recorded move') for f in game_facts(g) if f[event])
            hit = next((row for row in decisions if key is None or g['_position_keys'][row[0]-1] == key), None)
            if not hit:
                continue
            ply, san, source = hit
            evidence += f' · {san} ({event}, {source})'
        outcomes[outcome] += 1
        openings[g['opening']] += 1
        rows.append(dict(id=g['id'], opponent=g['opponent'], date=g['date'], outcome=outcome, ply=ply,
                         evidence=evidence, score=score))
    if similar:
        rows.sort(key=lambda r: -r['score'])
    return dict(total=len(rows), rows=rows, outcomes=outcomes, openings=openings.most_common(3), plan=plan,
                reviewed=coverage if event in MOVE_TYPES and event != 'book' else None)
