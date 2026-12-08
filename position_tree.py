import chess
import chess.pgn
import io


def canonical_position_key(board):
    """Explorer identity, independent of clocks and move order.

    python-chess includes an en passant square only if a legal capture exists.
    This is not a complete identity for draw claims (which depend on history).
    """
    return ' '.join(board.fen(en_passant='legal').split()[:4])


def build_position_index(games):
    """Index already parsed records without replaying moves or parsing PGNs.

    Nodes retain game IDs and ply offsets. Full paths stay in each game's move
    list, avoiding a copy of every move prefix at every position. A node may
    contain several occurrences of one game, but game/move counts use sets.
    The legacy experimental tree below remains available to its existing callers.
    """
    index = {}
    extend_position_index(index, games)
    return index


def extend_position_index(index, games):
    """Append only new games. Callers serialize publication with the workspace lock."""
    for game in games:
        game_id = game['id']
        first = index.get(game['_position_keys'][0], {})
        if game_id in first.get('games', {}):
            continue
        for ply, key in enumerate(game['_position_keys']):
            node = index.setdefault(key, {'games': {}, 'moves': {}})
            node['games'].setdefault(game_id, []).append(ply)
            if ply < len(game['_moves']):
                move = game['_moves'][ply]
                node['moves'].setdefault(move, set()).add(game_id)
    return index

def build_position_tree(games):
    processed_games = 0
    skipped_games = 0

    for game in games:
        try:
            # existing PGN parsing / processing

            processed_games += 1

        except Exception as e:
            skipped_games += 1
            print("SKIPPED GAME:", e)
    
    tree = {}

    for game in games:

        try:
            game_obj = chess.pgn.read_game(
                io.StringIO(game["pgn"])
            )

            if game_obj is None:
                continue

        except:
            continue

        board = game_obj.board()

        for move in game_obj.mainline_moves():

            # Position BEFORE move
            position = board.fen()

            # Move in SAN
            move_san = board.san(move)
                                                                
            if position not in tree:
                tree[position] = {}

            if move_san not in tree[position]:

                tree[position][move_san] = {

                    "games": 0,
                    "wins": 0,
                    "losses": 0,
                    "draws": 0

                }

            tree[position][move_san]["games"] += 1

            board.push(move)
    # print("Positions:", len(tree))
    print("Games received:", len(games))
    print("Games processed:", processed_games)
    print("Games skipped:", skipped_games)
    print("GAMES RECEIVED:", len(games))
    return tree

def get_position_moves(tree, fen):

    if fen not in tree:
        return []

    moves = []

    for move, stats in tree[fen].items():

        moves.append({

            "move": move,

            "games": stats["games"]

        })

    moves.sort(
        key=lambda x: x["games"],
        reverse=True
    )

    return moves
