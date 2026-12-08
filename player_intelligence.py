"""Descriptive player profiles and deterministic exploratory game clusters.

No engine calls or inferred causes. See docs/player-intelligence.md for units,
denominators, algorithm choices and limits. All inputs are already parsed.
"""
from collections import defaultdict
from math import sqrt
from statistics import mean, median


FEATURES = ('queen_share', 'repeat_share', 'capture_share')


def cluster_games(rows):
    """Two standardized Lloyd clusters; labels/results never enter the fit.

    Deterministic farthest-pair initialization, at most 50 iterations. Two
    groups are a visualization choice, not an estimated number of personalities.
    """
    usable = [row for row in rows if all(row['values'].get(k) is not None for k in FEATURES)]
    if len(usable) < 4:
        return dict(groups=[], reason='Need at least four games with piece-activity data.')
    centers = [mean(row['values'][k] for row in usable) for k in FEATURES]
    scales = [sqrt(mean((row['values'][k] - centers[i]) ** 2 for row in usable)) or 1
              for i, k in enumerate(FEATURES)]
    points = [[(row['values'][k] - centers[i]) / scales[i] for i, k in enumerate(FEATURES)] for row in usable]
    distance = lambda a, b: sum((x-y)**2 for x, y in zip(a, b))
    # Bound initialization and silhouette work for large local collections.
    first = max(range(len(points)), key=lambda i: distance(points[i], [0]*len(FEATURES)))
    second = max(range(len(points)), key=lambda i: distance(points[first], points[i]))
    if distance(points[first], points[second]) == 0:
        return dict(groups=[], reason='These activity profiles are identical; no clusters.')
    centroids = [points[first], points[second]]
    labels = None
    for _ in range(50):
        assigned = [min(range(2), key=lambda j: distance(p, centroids[j])) for p in points]
        if assigned == labels:
            break
        labels = assigned
        for j in range(2):
            members = [p for p, label in zip(points, labels) if label == j]
            if members:
                centroids[j] = [mean(p[i] for p in members) for i in range(len(FEATURES))]
    silhouettes = []
    # Deterministic evenly spaced sample; score distances against all members.
    for i in range(0, len(points), max(1, len(points)//100)):
        own = [sqrt(distance(points[i], p)) for n, p in enumerate(points) if labels[n] == labels[i] and n != i]
        other = [sqrt(distance(points[i], p)) for n, p in enumerate(points) if labels[n] != labels[i]]
        a, b = mean(own) if own else 0, mean(other) if other else 0
        silhouettes.append((b-a)/max(a,b) if own and other and max(a,b) else 0)
    groups = []
    for j in range(2):
        members = [r for r, label in zip(usable, labels) if label == j]
        if not members:
            continue
        groups.append(dict(games=len(members), ids=[r['game_id'] for r in members],
            profile={k: mean(r['values'][k] for r in members) for k in FEATURES},
            wins=sum(r['values']['outcome'] == 1 for r in members),
            draws=sum(r['values']['outcome'] == .5 for r in members),
            losses=sum(r['values']['outcome'] == 0 for r in members)))
    return dict(groups=groups, silhouette=mean(silhouettes), games=len(usable),
                reason='Exploratory activity groups; pooled colours/clocks, not skill types.')


def build_intelligence(rows, contexts):
    """Median and interquartile range describe games, not move-weighted totals."""
    profile = []
    for key in (*FEATURES, 'familiarity', 'move_time', 'flag_rate', 'cp_loss'):
        values = sorted(r['values'][key] for r in rows if r['values'][key] is not None)
        if not values:
            continue
        def quantile(p):
            position = (len(values)-1)*p
            low = int(position); fraction = position-low
            return values[low]*(1-fraction) + values[min(low+1,len(values)-1)]*fraction
        outcomes = []
        for score, label in [(1,'Wins'),(.5,'Draws'),(0,'Losses')]:
            sample = [r['values'][key] for r in rows if r['values']['outcome'] == score and r['values'][key] is not None]
            outcomes.append(dict(label=label, games=len(sample), median=median(sample) if sample else None))
        profile.append(dict(key=key, games=len(values), median=median(values), low=quantile(.25), high=quantile(.75), outcomes=outcomes))
    months = defaultdict(list)
    for row in rows:
        if row['date']:
            months[row['date'][:7]].append(row)
    timeline = []
    for month, games in sorted(months.items()):
        known = [r['values']['outcome'] for r in games if r['values']['outcome'] is not None]
        flags = [r['values']['flag_rate'] for r in games if r['values']['flag_rate'] is not None]
        timeline.append(dict(month=month, games=len(games), known=len(known), reviewed=len(flags),
                             score=mean(known) if known else None, flag_rate=mean(flags) if flags else None))
    weaknesses = [dict(field=field, **group) for field, groups in contexts.items() for group in groups
                  if group['flagged'] and group['example']]
    weaknesses.sort(key=lambda r: (-r['games'], -r['flagged'], r['field'], r['label']))
    return dict(profile=profile, timeline=timeline, weaknesses=weaknesses[:4], clusters=cluster_games(rows))
