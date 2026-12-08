"""Reproduce the Study lab null experiment. Uses no private records or engine."""
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evidence_study import CONTEXTS, top_study


def main():
    statuses = Counter()
    for seed in range(100):
        random_source = random.Random(seed)
        rows = []
        for index in range(120):
            values = {key: random_source.randrange(8) for key in CONTEXTS}
            values['outcome'] = random_source.choice([0., .5, 1.])
            rows.append(dict(game_id=str(index), date=str(date(2026, 1, 1) + timedelta(days=index//3)),
                             color='white', control='300', values=values))
        statuses[top_study(rows)['lead']['status']] += 1
    print(dict(statuses))


if __name__ == '__main__':
    main()
