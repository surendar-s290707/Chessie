"""Synthetic full-panel benchmark; never reads user games or runs Stockfish."""
import json
from pathlib import Path
import sys
import time
import tracemalloc
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.benchmark import fixtures
import insights
import workspace


def main():
    workspace.opening_prefix_tree()
    raw = fixtures(200)  # Existing seed-19 legal games, at most 80 plies.
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index, game in enumerate(raw):
        game['end_time'] = int((start + timedelta(days=index // 3)).timestamp())
        game['time_control'] = '600'
        game['rated'] = index % 2 == 0
        game['white'].update(rating=1200 + index, result=('win', 'resigned', 'agreed')[index % 3])
        game['black'].update(rating=1300, result=('resigned', 'win', 'agreed')[index % 3])
    records, _ = workspace.prepare_games(raw, 'Benchmark')
    for game in records:
        # Deliberately synthetic review labels test report cost, not accuracy.
        game['_insight'] = dict(method=insights.method_key(), complete=True, engine='Synthetic fixture', rows=[
            dict(ply=i + 1, san=game['_moves'][i], category='mistake' if i % 8 == 0 else 'unflagged',
                 forced=False, cp_loss=150 if i % 8 == 0 else 0, chance_loss=.25 if i % 8 == 0 else 0, best_move=None)
            for i in range(0, len(game['_moves']), 2)])
    for count in (50, 100, 200):
        sample = records[:count]
        for game in sample:
            game.pop('_insight_facts', None)
        tracemalloc.start()
        started = time.perf_counter()
        report = insights.build_report(sample)
        cold = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        started = time.perf_counter()
        insights.build_report(sample)
        warm = time.perf_counter() - started
        print(json.dumps(dict(games=count, cold_seconds=round(cold, 3), cached_seconds=round(warm, 3),
            peak_MiB=round(peak / 1048576, 2), response_KiB=round(len(json.dumps(report)) / 1024, 1))), flush=True)


if __name__ == '__main__':
    main()
