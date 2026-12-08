'use strict';
let phaseChapter = 'opening', conceptScan = null;
const chosenTerms = {opening:'book', middlegame:'exchange', endgame:'opposition', behaviour:'complexity', strategy:'isolated'};

function stopConceptScan() {
    conceptScan?.controller.abort();
    conceptScan = null;
}

async function loadConceptPages(state, selection, chapter, term) {
    try {
        do {
            const query = new URLSearchParams({...selection, chapter, term, offset:state.processed, revision:state.revision});
            const page = await api('/insights/concepts?' + query, {signal:state.controller.signal});
            if (conceptScan !== state || insightData !== state.report) return;
            if (page.more && page.processed <= state.processed) throw new Error('Position scan did not advance.');
            state.rows.push(...page.rows);
            state.occurrences += page.occurrences;
            state.processed = page.processed;
            state.total = page.total;
            state.complete = !page.more;
            renderInsights();
        } while (!state.complete && conceptScan === state);
    } catch (error) {
        if (conceptScan === state && insightData === state.report) {
            state.error = error.message;
            renderInsights();
        }
    }
}

function renderConceptChapter(root) {
    const section = insightView === 'phases' ? phaseChapter : insightView;
    if (insightView === 'phases') root.append(patternSelect('Chapter', {
        opening:'Opening', middlegame:'Middlegame', endgame:'Endgame'
    }, section, value => { phaseChapter = value; renderInsights(); }));
    const terms = config.concepts[section];
    const term = chosenTerms[section];
    const [name, kind, meaning] = terms[term];
    const choices = Object.entries(terms).sort((a,b)=>a[1][0].localeCompare(b[1][0]));
    root.append(patternSelect('Concept', Object.fromEntries(choices.map(([k,v])=>[k,v[0]])), term,
        value => { chosenTerms[section] = value; renderInsights(); }));
    root.append(element('h3', name));
    patternNote(root, kind + ' · ' + meaning);
    const selection = params();
    const key = JSON.stringify([section, term, selection, collectionRevision]);
    if (conceptScan?.key !== key || conceptScan.report !== insightData) {
        stopConceptScan();
        conceptScan = {key, report:insightData, controller:new AbortController(), revision:collectionRevision,
            rows:[], occurrences:0, processed:0, total:insightData.selected.results.games, complete:false, gameIndex:0};
        loadConceptPages(conceptScan, selection, section, term);
    }
    const scan = conceptScan;
    if (!scan.complete) patternNote(root, scan.error || `Checking ${scan.processed} / ${scan.total} games…`);
    if (scan.error) root.append(button('Retry', () => { stopConceptScan(); renderInsights(); }, 'pattern-link'));
    if (!scan.rows.length) {
        if (scan.complete) patternNote(root, 'No matching evidence in these ' + scan.total + ' games.');
        return;
    }
    patternNote(root, scan.rows.length + ' / ' + scan.total + ' games · ' + scan.occurrences +
        (kind.includes('Prompt') || kind === 'Study question' ? ' study positions' : ' matching positions'));
    if (scan.rows.length > 1) root.append(patternSelect('Game', Object.fromEntries(scan.rows.map((g,i) =>
        [i, (g.date || 'Undated') + ' · vs ' + g.opponent])), scan.gameIndex, i => {
        scan.gameIndex = Number(i); renderInsights();
    }));
    const row = scan.rows[scan.gameIndex];
    const first = row.plies[0];
    const squares = section === 'strategy' ? row.note.split(', ').filter(s => /^[a-h][1-8]$/.test(s)) : [];
    const label = 'First match vs ' + row.opponent + (first ? ' · after ' + row.first_san : ' · starting position');
    const go = ply => review(row.id, ply);
    root.append(positionMiniature(row.key, row.color, () => go(first), label, squares));
    root.append(button(label, () => go(first), 'pattern-link'));
    if (row.note) patternNote(root, row.note);
    if (first && (kind === 'Prompt' || kind === 'Study question')) {
        root.append(button('Previous position', () => go(first - 1), 'pattern-link'));
    }
    if (row.plies.length > 1) root.append(patternSelect('Jump to occurrence',
        Object.fromEntries(row.plies.map((ply,i) => [ply, 'Occurrence ' + (i+1) + ' · ply ' + ply])),
        first, value => go(Number(value))));
    if (section === 'strategy' && kind !== 'Study question') root.append(button('Compare midpoint results', () => {
        comparisonKey = term; compareMode = 'positions';
        document.querySelector('[data-insight-view="relationship"]').click();
    }, 'pattern-link'));
}
