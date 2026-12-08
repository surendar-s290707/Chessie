"""Move-by-move evidence for both players and a personal opening-history comparison."""
from evidence_study import book_moves, review_tags
from insights import method_key


def quality(game):
    moves = {ply: dict(tags=['book']) for ply, _ in book_moves(game)}
    complete = {}
    for side in ('player', 'opponent'):
        color = game['color']
        fields = ['_move_sample', '_insight']
        if side == 'opponent':
            fields = ['_opponent_review']
            color = 'black' if color == 'white' else 'white'
        complete[side] = False
        for field in fields:
            review = game.get(field) or {}
            if review.get('method') != method_key():
                continue
            if field != '_move_sample':
                complete[side] = review['complete']
            for row in review['rows']:
                ply = row['ply']
                theory = 'book' in moves.get(ply, {}).get('tags', [])
                tags = review_tags(game, row, color)
                moves[ply] = dict(tags=tags + (['book'] if theory else []), engine=review['engine'],
                                  best=row.get('best_move'), cp_loss=row.get('cp_loss'), depth=row.get('before_depth'))
    return dict(moves=moves, complete=complete)


def personal_departure(game, selected, index):
    """Find an actual new choice at the most frequently encountered earlier position."""
    earlier = {g['id'] for g in selected if g['color'] == game['color'] and g['date'] and g['date'] < game['date']}
    result = None
    for ply, san in enumerate(game['_moves'], 1):
        key = game['_position_keys'][ply-1]
        if key.split()[1] != game['color'][0]:
            continue
        edges = index[key]['moves']
        if earlier.intersection(edges.get(san, ())):
            continue
        replies = {}
        for move, ids in edges.items():
            support = earlier.intersection(ids)
            if support:
                replies[move] = support
        if replies:
            count = len(set.union(*replies.values()))
            if not result or count > result['games']:
                usual = max(sorted(replies), key=lambda move: len(replies[move]))
                result = dict(ply=ply, played=san, games=count, usual=usual, usual_games=len(replies[usual]))
    return result
