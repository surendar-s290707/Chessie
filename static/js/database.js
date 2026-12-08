'use strict';
let databaseRequest = 0, databaseContext = '', databaseResult = null, databasePage = 0;
let databasePositionMode = '';
function databaseKey() {
    return JSON.stringify([params(), collectionRevision,
        databasePositionMode === 'here' || databasePositionMode === 'pending' ? game?.fen() : '',
        databasePositionMode === 'similar' || databasePositionMode === 'pending' ? reviewedGame?.id : '']);
}
function syncDatabase() {
    if (databaseContext && (!layout.database.visible || databaseContext !== databaseKey())) {
        databaseRequest++; databaseResult = null; databaseContext = '';
        $id('database-results').replaceChildren();
        $id('database-status').textContent = 'Selection changed. Search these games again.';
    }
}
function displayMatches() {
    const root = $id('database-results');
    root.replaceChildren();
    const data = databaseResult;
    $id('database-status').textContent = data.total + ' of ' + data.selected + ' games · ' +
        Object.entries(data.plan).map(([key,val]) => key + ' = ' + val).join(' · ');
    if (data.reviewed !== null) root.append(element('small', data.reviewed + ' games with compatible completed reviews or samples in this search.'));
    if (!data.total) return;
    const o = data.outcomes;
    root.append(element('p', (o.won || 0) + 'W · ' + (o.draw || 0) + 'D · ' + (o.lost || 0) + 'L' + (o.unknown ? ' · ' + o.unknown + ' unknown' : '')));
    if (data.openings.length) root.append(element('p', 'Top openings · ' + data.openings.map(([name,n]) => name+' ('+n+')').join(' · '), 'muted'));
    for (const row of data.rows.slice(databasePage,databasePage+8)) {
        const item = element('div', '', 'db-hit');
        item.append(button(row.opponent + ' · ' + (row.date || 'Undated') + ' · ' + row.outcome, () => review(row.id, row.ply)),
            element('small', row.evidence));
        root.append(item);
    }
    if (databasePage) root.append(button('Previous', () => { databasePage -= 8; displayMatches(); }));
    if (databasePage+8 < data.total) root.append(button('Next', () => { databasePage += 8; displayMatches(); }));
}
async function searchDatabase(question) {
    if (collectionPending) { $id('database-status').textContent = 'Wait for the selection to finish loading.'; return; }
    const id = ++databaseRequest;
    databasePositionMode = 'pending'; databaseContext = databaseKey();
    $id('database-results').replaceChildren();
    $id('database-status').textContent = 'Searching selected games…';
    const mode = $id('database-mode')?.value || 'builtin';
    try {
        const data = await api('/database/search', {method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify(params({question, mode, fen:game?.fen(), anchor:reviewedGame?.id}))}, mode === 'local' ? 32000 : 15000);
        if (id !== databaseRequest || databaseContext !== databaseKey()) return;
        if (data.revision !== collectionRevision) throw new Error('More games arrived. Run the search again.');
        databasePositionMode = data.plan.position || '';
        databaseContext = databaseKey(); databaseResult = data; databasePage = 0; displayMatches();
    } catch (error) {
        if (id === databaseRequest) $id('database-status').textContent = error.message;
    }
}
$id('database-form').onsubmit = event => { event.preventDefault(); searchDatabase($id('database-question').value.trim()); };
for (const example of document.querySelectorAll('[data-question]')) {
    example.onclick = () => { $id('database-question').value = example.dataset.question; searchDatabase(example.dataset.question); };
}
