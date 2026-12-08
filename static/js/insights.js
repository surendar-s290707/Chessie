'use strict';
// One optional view over the existing collection; no second board or filter store.
let insightData = null, insightKey = '', insightGeneration = 0;
let insightBusy = false, insightController = null, insightView = 'patterns';
let interruptedInsightGame = null, insightReviewMode = 'sample';
const practisedDecisions = new Set();
const practiceCandidates = new Map();
const percentage = value => value === null ? '—' : `${(100 * value).toFixed(1)}%`;

function insightClockLabel(control) {
    const match = /^(\d+)(?:\+(\d+))?$/.exec(control);
    if (!match) return control;
    const base = Number(match[1]);
    return `${base % 60 === 0 ? base / 60 + ' min' : base + ' sec'}${match[2] ? ' + ' + match[2] + 's' : ''}`;
}

function insightBar(label, value, maximum, suffix, className = '') {
    const row = element('div', '', 'insight-row');
    const track = element('div', '', 'insight-track');
    const fill = element('span', '', 'insight-fill ' + className);
    fill.style.width = `${maximum > 0 ? Math.max(0, Math.min(100, value / maximum * 100)) : 0}%`;
    track.append(fill);
    row.append(element('span', label), track, element('span', `${value.toFixed(1)}${suffix}`));
    return row;
}
function renderInsightResults(root, cohort) {
    const stats = cohort.results;
    root.append(element('h3', `${stats.wins} wins · ${stats.draws} draws · ${stats.losses} losses`));
    if (stats.games) root.append(distributionBar({games: stats.games, win: stats.wins, draw: stats.draws, loss: stats.losses,
        win_pct: (stats.wins / stats.games * 100).toFixed(1), draw_pct: (stats.draws / stats.games * 100).toFixed(1), loss_pct: (stats.losses / stats.games * 100).toFixed(1)}));
    root.append(element('p', `${stats.games} games${stats.unknown ? ` · ${stats.unknown} unknown results` : ''}`, 'insight-context-note'));
    if (stats.timeout_losses) root.append(element('p', `${stats.timeout_losses} of ${stats.losses} losses ended on time. Those finishes are worth reviewing before changing your opening.`));
    root.append(element('h3', 'Your pace in wins and losses'));
    const names = {won: 'Wins', draw: 'Draws', lost: 'Losses'};
    const maximum = Math.max(1, ...cohort.outcome_times.map(row => row.seconds || 0));
    let available = 0;
    for (const row of cohort.outcome_times) {
        if (row.seconds === null) continue;
        available++;
        root.append(insightBar(names[row.outcome], row.seconds, maximum, 's'));
        root.append(element('p', `${row.games} games with clocks${row.rating_difference !== null ? ` · median rating gap ${row.rating_difference >= 0 ? '+' : ''}${row.rating_difference}` : ' · ratings unavailable'}`, 'insight-context-note'));
    }
    root.append(element('p', available ? 'Median of each game’s move times. Different opponents and harder positions can explain differences; this does not tell you to play faster or slower.' : 'No usable clock observations in this group. Game results still remain available.', 'insight-context-note'));
}
function renderInsightTime(root, cohort) {
    root.append(element('h3', 'Same pace. Different clock context.'));
    root.append(element('p', 'Inaccuracies, mistakes and blunders in quicker versus slower moves. Each game has equal weight.', 'insight-context-note'));
    let pairs = 0;
    for (const row of cohort.comparisons) {
        root.append(element('h3', row.clock === 'less' ? 'With less clock remaining' : 'With more clock remaining'));
        if (!row.games) {
            root.append(element('p', 'No complete reviewed games with both paces in this context yet.', 'insight-empty'));
            continue;
        }
        pairs += row.games;
        root.append(insightBar('Quicker', row.quicker * 100, 100, '%'));
        root.append(insightBar('Slower', row.slower * 100, 100, '%', 'slower'));
        root.append(element('p', `${row.games} paired games · ${row.moves} eligible decisions`, 'insight-context-note'));
    }
    root.append(element('p', pairs ? 'Inspect the decisions before changing your pace. “Less clock” is relative to each game, not a fixed time-pressure threshold.' : 'Review games to build this comparison. Equal move times or missing clocks can leave one side empty.', 'insight-context-note'));
}
function renderReplayPrompt(root, decision) {
    if (!decision) return;
    root.append(element('h3', decision.question));
    root.append(positionMiniature(decision.key, decision.color, () => review(decision.game_id, decision.ply)));
    root.append(button('Explore before the move · vs ' + decision.opponent, () => review(decision.game_id, decision.ply)));
    const reveal = element('details');
    reveal.append(element('summary', 'Reveal your move'), button('You played ' + decision.san,
        () => review(decision.game_id, decision.ply + 1), 'pattern-link'));
    root.append(reveal);
}
function formatInsightScore(score) {
    if (score.mate !== null && score.mate !== undefined) return 'Mate · ' + score.mate_winner + ' (' + Math.abs(score.mate) + ')';
    return Number.isFinite(score.cp) ? (score.cp > 0 ? '+' : '') + (score.cp / 100).toFixed(2) : 'Unavailable';
}
function renderInsightPractice(root, cohort) {
    root.append(element('h3', 'Your next review session'));
    let guidance = 'Review games to find real decisions to revisit.';
    if (cohort.examples.length) guidance = 'Replay first. Reveal the engine move after choosing yours.';
    else if (cohort.reviewed_games) guidance = 'No flagged decisions in this group’s completed reviews. You can review more games; quick search does not establish that a game was error-free.';
    root.append(element('p', guidance));
    for (const example of cohort.examples) {
        const section = element('section', '', 'insight-example');
        const label = example.category.replaceAll('_', ' ');
        const practiceKey=example.game_id+':'+example.ply;
        section.append(button(`Decision vs ${example.opponent}`, () => review(example.game_id, example.ply - 1)));
        section.append(element('p', `${example.piece ? insightPieceSymbols[example.piece] + ' ' : ''}${label} · ${example.outcome}`, 'insight-context-note'));
        if (example.position_key) {
            const position = element('details'); position.open = example === cohort.examples[0];
            position.append(element('summary', 'Your decision'));
            position.append(positionMiniature(example.position_key, example.color || cohort.color, () => review(example.game_id, example.ply - 1)));
            position.append(element('p', example.prompt)); section.append(position);
        }
        const reveal = element('details');
        const candidate=element('input'); candidate.placeholder='Your candidate move (SAN)'; candidate.setAttribute('aria-label','Your candidate move');
        candidate.value=practiceCandidates.get(practiceKey)||'';
        candidate.oninput=()=>practiceCandidates.set(practiceKey,candidate.value);
        section.append(candidate);
        reveal.append(element('summary', 'Compare with the engine'));
        const reflection=element('p','Write your candidate before revealing. This is self-review; moves are not automatically graded.','insight-context-note');
        const compareCandidate = () => {
            if (!candidate.value.trim() || !example.position_key) {
                reflection.textContent = 'Enter a candidate to check it against the saved line.';
                return;
            }
            const position = new Chess(example.position_key + ' 0 1');
            const move = position.move(candidate.value.trim());
            if (!move) reflection.textContent = 'That move is not legal here. Use SAN, for example Nf3.';
            else if (move.san === example.best_move) reflection.textContent = move.san + ' matches the quick engine suggestion.';
            else if (move.san === example.san) reflection.textContent = move.san + ' was your game move.';
            else reflection.textContent = move.san + ' is legal. Explore it on the board for a fresh evaluation.';
        };
        reveal.addEventListener('toggle', compareCandidate);
        candidate.addEventListener('input', () => { if (reveal.open) compareCandidate(); });
        reveal.append(reflection);
        reveal.append(element('p', `You played ${example.san}. Quick search suggested ${example.best_move || 'no available line'}.${example.cp_loss !== null ? ` Evaluation loss: ${example.cp_loss} cp.` : ' Mate event; no centipawn conversion.'}`));
        if (example.scores) reveal.append(element('p', 'White evaluation: ' + example.scores.map(formatInsightScore).join(' → ')));
        if (example.reply_line?.length) reveal.append(element('p', 'After your move: ' + example.reply_line.join(' ')));
        if (example.seconds !== null) reveal.append(element('p', `${example.seconds.toFixed(1)}s used · ${example.remaining.toFixed(1)}s on the clock`, 'insight-context-note'));
        section.append(reveal);
        section.append(button(practisedDecisions.has(practiceKey)?'Reviewed this session ✓':'Mark reviewed',()=>{practisedDecisions.add(practiceKey);renderInsights();},'pattern-link'));
        root.append(section);
    }
    if(!cohort.examples.length) {
        const branches = (cohort.patterns?.positions?.shown || []).filter(p => p.choices.length > 1).slice(0, 2);
        if (!branches.length) renderReplayPrompt(root, cohort.patterns?.replay);
        for(const position of branches) {
            root.append(positionMiniature(position.key,position.key.split(' ')[1]==='b'?'black':'white',()=>review(position.example.game_id,position.example.ply)));
            patternNote(root,'You chose different moves here. Pick a candidate, then compare the games. Results alone do not identify the best move.');
            for(const choice of position.choices) root.append(button(`Compare ${choice.san} · ${choice.games} games`,()=>review(choice.example.game_id,choice.example.ply),'pattern-link'));
        }
    }
    root.append(element('p', 'These are review leads, not proven causes of a result. Recheck important positions with more analysis.', 'insight-context-note'));
}
function renderInsights() {
    const root = $id('insight-content'); root.replaceChildren();
    const conceptView = ['strategy', 'phases', 'behaviour'].includes(insightView);
    $id('engine-insight-actions').hidden = conceptView && !insightBusy;
    $id('insight-coverage').hidden = conceptView;
    $id('engine-insight-evidence').hidden = conceptView;
    if (!conceptView || !insightData) stopConceptScan();
    const cohort = insightData?.selected;
    if (!cohort || !cohort.results.games) {
        root.append(element('p', 'No games match the current filters.', 'insight-empty'));
        $id('insight-selection').textContent = '';
        $id('insight-coverage').textContent = ''; $id('insight-evidence-data').textContent = '';
        $id('analyse-insights').disabled = true; return;
    }
    const colors = cohort.colors || [cohort.color];
    const controls = cohort.controls || [cohort.control];
    $id('insight-selection').textContent = `${cohort.results.games} games · shared filters · ${colors.join(' + ')} · ${controls.length} time control(s)`;
    $id('insight-selection').title = controls.map(insightClockLabel).join(', ') + '. Mixed groups are unadjusted; narrow them in Filters when comparing habits.';
    if (insightView === 'patterns') renderPatternOverview(root, cohort);
    else if (insightView === 'study') renderStudyLab(root, cohort.study);
    else if (conceptView) renderConceptChapter(root);
    else if (insightView === 'relationship') renderCompare(root, cohort);
    else if (insightView === 'pieces') renderPiecePatterns(root, cohort);
    else if (insightView === 'positions') renderRecurringPositions(root, cohort);
    else if (insightView === 'time') renderInsightTime(root, cohort);
    else if (insightView === 'practice') renderInsightPractice(root, cohort);
    else renderInsightResults(root, cohort);
    const coverage = insightData.coverage;
    $id('insight-coverage').textContent = `${cohort.results.games} selected games · ${cohort.reviewed_games} fully reviewed · ${cohort.sample_moves || 0} sampled decisions in ${cohort.sample_games || 0} games`;
    const categories = Object.entries(cohort.categories).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ');
    const interval = cohort.results.win_interval;
    const ranges = cohort.comparisons.filter(row => row.difference_range).map(row => `${row.clock} clock: observed quicker-minus-slower difference ${(row.difference_range[0] * 100).toFixed(1)} to ${(row.difference_range[1] * 100).toFixed(1)} points across games (not a confidence interval).`).join(' ');
    $id('insight-evidence-data').textContent = `${cohort.engine || 'Engine review not run'}${categories ? ' · ' + categories : ''}. ${interval ? `Approximate 95% win interval: ${percentage(interval[0])}–${percentage(interval[1])}; assumes independent games. ` : ''}${coverage.partial} partial games excluded from comparisons. ${coverage.unsupported_games} games lack supported clock metadata. ${cohort.excluded_engine_games} games excluded for another engine version. ${ranges}`;
    const sample = insightReviewMode === 'sample';
    const count = sample ? insightData.scan_queue.length : insightData.pending.length;
    $id('analyse-insights').textContent = sample ? 'Scan decisions · ' + count + ' games' : 'Review ' + count + ' full games';
    $id('analyse-insights').disabled = insightBusy || !count;
    $id('insight-review-mode').disabled = insightBusy;
    $id('pause-insights').hidden = !insightBusy;
    $id('restart-insight-review').hidden = !interruptedInsightGame;
}
function pauseInsightReview(message = 'Paused. Completed batches are saved.') {
    insightGeneration++; insightController?.abort(); insightController = null;
    insightBusy = false;
    $id('pause-insights').hidden = true; $id('insight-progress').hidden = true;
    if (message) $id('insight-status').textContent = message;
}
async function refreshInsights(force = false) {
    $id('show-insights').setAttribute('aria-expanded', String(layout.insights.visible));
    if (!layout.insights.visible) {
        stopConceptScan(); pauseInsightReview(''); insightKey = ''; return;
    }
    if (collectionPending) {
        pauseInsightReview('Updating the game selection…');
        insightKey = ''; insightData = null; renderInsights();
        $id('insight-content').replaceChildren(element('p', 'Waiting for the current selection…', 'insight-empty'));
        return;
    }
    const key = JSON.stringify(params()) + '|' + collectionRevision;
    if (!force && key === insightKey) return;
    pauseInsightReview('Loading your patterns…');
    insightKey = key;
    insightData = null; renderInsights();
    $id('insight-content').replaceChildren(element('p', 'Loading the current selection…', 'insight-empty'));
    const generation = insightGeneration;
    insightController = new AbortController();
    try {
        const data = await api('/insights?' + new URLSearchParams(params()), {signal: insightController.signal});
        if (generation !== insightGeneration || !layout.insights.visible) return;
        insightData = data; interruptedInsightGame = null;
        $id('insight-status').textContent = 'Your games · observed patterns';
        $id('retry-insights').hidden = true;
        renderInsights();
    } catch (error) {
        if (generation !== insightGeneration) return;
        insightKey = ''; $id('insight-status').textContent = error.message;
        $id('retry-insights').hidden = false;
    }
}
async function runInsightReview(restart = false) {
    if (insightBusy || collectionPending || !insightData) return;
    const selection = params();
    const key = JSON.stringify(selection);
    const targets = restart && interruptedInsightGame ? [{id: interruptedInsightGame}] :
        insightReviewMode === 'sample' ? insightData.scan_queue.map(id => ({id})) : insightData.pending;
    if (!targets.length) return;
    const generation = ++insightGeneration;
    insightController = new AbortController(); insightBusy = true;
    renderInsights(); $id('insight-progress').hidden = false;
    try {
        for (let index = 0; index < targets.length; index++) {
            $id('insight-status').textContent = `Stockfish · game ${index + 1} of ${targets.length}`;
            let previous = -1;
            interruptedInsightGame = targets[index].id;
            while (true) {
                if (generation !== insightGeneration) return;
                if (collectionPending || key !== JSON.stringify(params())) {
                    pauseInsightReview('Selection changed. Resume review for the new selection.'); return;
                }
                const result = await api('/insights/analyse', {method: 'POST', signal: insightController.signal,
                    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({...selection,
                        game_id: targets[index].id, mode: insightReviewMode, restart: restart && previous === -1})});
                if (generation !== insightGeneration) return;
                $id('insight-status').textContent = `Reviewing game ${index + 1} of ${targets.length}`;
                $id('insight-progress').max = result.total; $id('insight-progress').value = result.processed;
                if (result.complete) break;
                if (result.processed <= previous) throw new Error('Review did not advance. Pause and retry.');
                previous = result.processed;
            }
            if (index === 0 && targets.length > 1) {
                const updated = await api('/insights?' + new URLSearchParams(selection), {signal: insightController.signal});
                if (generation !== insightGeneration) return;
                insightData = updated; renderInsights();
            }
        }
        insightBusy = false; interruptedInsightGame = null;
        await refreshInsights(true);
    } catch (error) {
        if (generation !== insightGeneration) return;
        $id('insight-status').textContent = `${error.message} Saved batches can be resumed.`;
        $id('retry-insights').hidden = false;
    } finally {
        if (generation === insightGeneration) {
            insightBusy = false; $id('insight-progress').hidden = true; renderInsights();
        }
    }
}
$id('show-insights').onclick = () => setPanelVisible('insights', !layout.insights.visible);
for (const tab of document.querySelectorAll('[data-insight-view]')) tab.onclick = () => {
    insightView = tab.dataset.insightView;
    for (const node of document.querySelectorAll('[data-insight-view]')) node.setAttribute('aria-pressed', String(node === tab));
    renderInsights();
};
$id('insight-review-mode').onchange = event => {
    insightReviewMode = event.target.value; interruptedInsightGame = null; renderInsights();
};
$id('analyse-insights').onclick = () => runInsightReview();
$id('pause-insights').onclick = () => { pauseInsightReview(); renderInsights(); };
$id('retry-insights').onclick = () => refreshInsights(true);
$id('restart-insight-review').onclick = () => runInsightReview(true);
refreshInsights();
