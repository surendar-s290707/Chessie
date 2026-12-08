'use strict';
let comparisonKey = '', compareMode = 'positions';

function strategyStats(counts) {
    const wins = counts.won || 0, losses = counts.lost || 0, draws = counts.draw || 0;
    const games = wins + losses + draws;
    return {wins, losses, draws, games, unknown: counts.unknown || 0,
        score: games ? (wins + draws / 2) / games : null};
}

function strategyPicker(root, terms, key, select, label) {
    const labels = Object.fromEntries(Object.entries(terms).sort((a,b) => a[1].name.localeCompare(b[1].name))
        .map(([id, row]) => [id, row.name]));
    root.append(patternSelect(label, labels, key, value => { select(value); renderInsights(); }));
}

function renderCompare(root, cohort) {
    const modes = element('div', '', 'insight-tabs');
    for (const [id, label] of [['positions','Position results'], ['axes','Two variables']]) {
        const tab = button(label, () => { compareMode = id; renderInsights(); });
        tab.setAttribute('aria-pressed', String(compareMode === id)); modes.append(tab);
    }
    root.append(modes);
    if (compareMode === 'axes' || !cohort.strategy) { renderRelationship(root, cohort); return; }
    const terms = Object.fromEntries(Object.entries(cohort.strategy.terms).filter(([,t]) => t.kind !== 'Study question'));
    // Start with balanced coverage, independent of which side scored better.
    const coverage = t => Math.min(strategyStats(t.counts.with).games, strategyStats(t.counts.without).games);
    const ranked = Object.keys(terms).sort((a,b) => coverage(terms[b]) - coverage(terms[a])
        || strategyStats(terms[b].counts.with).games - strategyStats(terms[a].counts.with).games
        || a.localeCompare(b));
    const key = comparisonKey || ranked[0];
    const term = terms[key];
    strategyPicker(root, terms, key, selected => { comparisonKey = selected; }, 'Compare a position feature');
    root.append(element('h3', 'How did you score with ' + term.name.toLowerCase() + '?'));
    patternNote(root, term.kind + ' · ' + term.description);
    const stats = {};
    for (const [side, label] of [['with','Present'], ['without','Absent']]) {
        const group = strategyStats(term.counts[side]); stats[side] = group;
        root.append(element('strong', label + ' · ' + group.games + ' known results'));
        if (group.games) {
            root.append(patternWdl(group));
            patternNote(root, group.wins + ' W · ' + group.draws + ' D · ' + group.losses + ' L · score ' + percentage(group.score));
        }
        if (group.unknown) patternNote(root, group.unknown + ' unknown results excluded');
        const sample = term.examples.find(e => e.group === side && e.outcome !== 'unknown');
        if (sample) root.append(button('Replay ' + sample.san + ' vs ' + sample.opponent,
            () => review(sample.game_id, sample.ply), 'pattern-link'));
    }
    if (stats.with.score === null || stats.without.score === null) {
        patternNote(root, 'A comparison needs known results in both groups. Try a different feature or broaden the shared filters.');
    } else {
        const points = gap => (gap > 0 ? '+' : '') + (100 * gap).toFixed(1) + ' percentage points';
        root.append(element('strong', 'Observed score difference · ' + points(stats.with.score - stats.without.score)));
        patternNote(root, term.overlap_gap === null ? 'No colour and time control has games on both sides.' :
            'Within the same colour and time control: ' + points(term.overlap_gap) + ' across ' + term.overlap_groups + ' comparable groups.');
    }
    patternNote(root, 'One middle-move checkpoint per game. Score counts a draw as half a point. Opponent strength and position quality can still differ.');
}
