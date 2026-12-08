'use strict';
const config = JSON.parse(document.getElementById('workspace-config').textContent);
const $id = id => document.getElementById(id);
let filters = {...config.filters}, opening = '', openingScope = 'exact';
let openingTrail = [];
let appliedFilters = {...config.filters};
let initialFen = null, line = [], cursor = 0;
let positionRequest = 0, collectionRequest = 0, collectionPending = false;
let collectionRevision = -1;
let selectionVersion = 0;
let game, board, openingChart, report, positionData;
let dropPending = false, pendingPromotion = null, positionController = null;
let reviewedGame = null, explorerSnapshot = null, reviewRequest = 0;
let manualSnapshot = null, fenRequest = 0;
const defaultLayout = {
    filters: {visible: false, side: 'left'}, openings: {visible: true, side: 'left'},
    tree: {visible: true, side: 'right'}, inspector: {visible: false, side: 'right'},
    database: {visible: false, side: 'right'}, history: {visible: true, side: 'bottom'}, insights: {visible: false, side: 'right'}
};
const panelNames = {database: 'Game database', filters: 'Filters', openings: 'Opening Analysis', tree: 'Move Explorer', inspector: 'Position Inspector', history: 'Game History', insights: 'Personal Insights'};
let layout = JSON.parse(JSON.stringify(defaultLayout));

function status(message) { $id('status').textContent = message; }
function params(extra = {}) {
    return {workspace: config.token, ...filters, opening, opening_scope: openingScope, ...extra};
}
async function api(url, options = {}, timeoutMs = 15000) {
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (options.signal?.aborted) abort();
    options.signal?.addEventListener('abort', abort, {once: true});
    const timeout = setTimeout(abort, timeoutMs);
    try {
        const response = await fetch(url, {...options, signal: controller.signal});
        const data = await response.json();
        if (!response.ok) {
            const error = new Error(data.error || 'Request failed. Please try again.');
            error.code = data.code;
            throw error;
        }
        return data;
    } finally {
        clearTimeout(timeout);
        options.signal?.removeEventListener('abort', abort);
    }
}
function element(tag, text = '', className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
}
function button(text, action, className = '') {
    const node = element('button', text, className);
    node.type = 'button';
    node.addEventListener('click', action);
    return node;
}
function applyLayout() {
    for (const [name, placement] of Object.entries(layout)) {
        const panel = $id(name + '-panel');
        panel.hidden = !placement.visible;
        if (name !== 'history') $id(placement.side + '-dock').append(panel);
    }
    for (const side of ['left', 'right']) {
        const occupied = Object.values(layout).some(panel => panel.visible && panel.side === side);
        $id(side + '-dock').hidden = !occupied;
        document.querySelector('.workspace').classList.toggle('no-' + side, !occupied);
    }
    $id('show-database').setAttribute('aria-expanded', String(layout.database.visible));
    if (typeof syncDatabase === 'function') syncDatabase();
    $id('show-filters').setAttribute('aria-expanded', String(layout.filters.visible));
    try { sessionStorage.setItem('chessie-layout-' + config.token, JSON.stringify(layout)); } catch (error) { /* Layout still works without storage. */ }
    if (openingChart) openingChart.resize();
    if (typeof refreshInsights === 'function') refreshInsights();
}
function renderPanelOptions() {
    $id('panel-options').replaceChildren();
    for (const [name, label] of Object.entries(panelNames)) {
        const row = element('div', '', 'panel-option');
        const checkbox = element('input'); checkbox.type = 'checkbox'; checkbox.checked = layout[name].visible;
        checkbox.onchange = () => { layout[name].visible = checkbox.checked; applyLayout(); };
        const caption = element('label'); caption.append(checkbox, document.createTextNode(label)); row.append(caption);
        if (name !== 'history') {
            const select = element('select'); select.setAttribute('aria-label', label + ' placement');
            for (const side of ['left', 'right']) { const option = element('option', side === 'left' ? 'Left' : 'Right'); option.value = side; select.append(option); }
            select.value = layout[name].side;
            select.onchange = () => { layout[name].side = select.value; applyLayout(); };
            row.append(select);
        } else row.append(element('span', 'Below board', 'muted'));
        $id('panel-options').append(row);
    }
}
function setPanelVisible(name, visible) {
    layout[name].visible = visible; applyLayout(); renderPanelOptions();
}
function loadLayout() {
    try {
        const saved = JSON.parse(sessionStorage.getItem('chessie-layout-' + config.token));
        for (const name of Object.keys(defaultLayout)) {
            if (saved?.[name] && typeof saved[name].visible === 'boolean') {
                layout[name].visible = saved[name].visible;
                if (name !== 'history' && ['left', 'right'].includes(saved[name].side)) layout[name].side = saved[name].side;
            }
        }
    } catch (error) { /* A missing or invalid saved layout uses the defaults. */ }
    applyLayout(); renderPanelOptions();
}
function filterCaption() {
    $id('tree-perspective').value = filters.color;
    $id('filters').elements.color.value = filters.color;
    const active = Object.entries(filters).filter(([key, value]) => key !== 'num_games' && key !== 'sort' && value && value !== 'all');
    $id('filter-summary').textContent = `${filters.num_games} game limit · ${active.length} active filters`;
}
function populateFilterOptions(options) {
    for (const [id, values] of [['opponent-options', options.opponents], ['year-options', options.years]]) {
        $id(id).replaceChildren();
        for (const value of values) { const option = element('option'); option.value = value; $id(id).append(option); }
    }
    $id('eco-options').replaceChildren();
    for (const item of options.eco) {
        const option = element('option', item.names.join(' / ') || 'Opening name unavailable');
        option.value = item.code; $id('eco-options').append(option);
    }
}
function resultText(stats) {
    return `${stats.games} games · W ${stats.win_pct}% · D ${stats.draw_pct}% · L ${stats.loss_pct}%`;
}
function distributionBar(stats) {
    const bar = element('div', '', 'wdl-bar');
    bar.setAttribute('aria-label', resultText(stats));
    for (const key of ['win', 'draw', 'loss']) {
        const segment = element('span');
        segment.style.width = `${stats[key] / stats.games * 100}%`;
        segment.title = `${key}: ${stats[key]} (${stats[key + '_pct']}%)`;
        bar.append(segment);
    }
    return bar;
}
function openingButton(name, scope, text = name) {
    const node = button(text, () => chooseOpening(name, scope), 'opening-button');
    node.dataset.opening = name;
    node.dataset.scope = scope;
    node.setAttribute('aria-pressed', String(opening === name && openingScope === scope));
    return node;
}
function gameRow(record) {
    const row = element('tr');
    const rating = value => value ?? '—';
    for (const value of [
        `${record.opponent} (${rating(record.opponent_rating)})`,
        `${record.player} (${rating(record.player_rating)})`, record.date || 'Unavailable',
        `${record.color} · ${record.result}`, `${record.time_class || '?'} · ${record.time_control}`,
        record.opening
    ]) row.append(element('td', value));
    const actions = element('td'); actions.append(button('Review', () => review(record.id)));
    if (record.link) {
        const link = element('a', 'Original ↗'); link.href = record.link; link.target = '_blank'; link.rel = 'noopener noreferrer'; actions.append(link);
    }
    row.append(actions); return row;
}
function wrapLabel(label) {
    const lines = [''];
    for (const word of label.split(' ')) {
        const last = lines.length - 1;
        if (lines[last] && lines[last].length + word.length > 23) lines.push(word);
        else lines[last] += (lines[last] ? ' ' : '') + word;
    }
    return lines;
}
function drawChart(entries) {
    if (openingChart) openingChart.destroy();
    openingChart = null;
    $id('chart-message').textContent = '';
    $id('chart-wrap').hidden = !entries.length || typeof Chart === 'undefined';
    if (!entries.length) return;
    if (typeof Chart === 'undefined') {
        $id('chart-message').textContent = 'Chart could not load. All values and opening controls are available in the breakdown below.';
        return;
    }
    const labels = entries.map(([name, stats]) => wrapLabel(`${name} · ${stats.games}`));
    $id('chart-wrap').style.height = `${labels.reduce((height, parts) => height + Math.max(48, parts.length * 15 + 18), 35)}px`;
    openingChart = new Chart($id('opening-chart'), {
        type: 'bar',
        data: {
            labels,
            datasets: [['win', 'Wins', '#7fa45d'], ['draw', 'Draws', '#969b9e'], ['loss', 'Losses', '#cc6d65']].map(([key, label, color]) => ({
                label, data: entries.map(([, stats]) => stats[key]), backgroundColor: color, barThickness: 14
            }))
        },
        options: {
            indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
            interaction: {mode: 'index', intersect: false},
            scales: {
                x: {stacked: true, beginAtZero: true, ticks: {precision: 0, color: '#aaa69e'}, grid: {color: '#ffffff09'}},
                y: {stacked: true, ticks: {autoSkip: false, color: '#eee9df', font: {size: 11}}, grid: {display: false}}
            },
            plugins: {
                legend: {display: false},
                tooltip: {callbacks: {
                    title: items => `${entries[items[0].dataIndex][0]} · ${entries[items[0].dataIndex][1].games} games`,
                    label: item => `${item.dataset.label}: ${item.raw} (${(item.raw / entries[item.dataIndex][1].games * 100).toFixed(1)}%)`
                }}
            },
            onClick: (event, items, chart) => {
                const index = items.length ? items[0].index : chart.scales.y.getValueForPixel(event.y);
                if (entries[index]) chooseOpening(entries[index][0], 'group');
            }
        }
    });
}
function renderReport(data) {
    $id('sample-count').textContent = `${data.games_analyzed || 0} active games / ${data.filtered_count} filtered games`;
    populateFilterOptions(data.options);
    $id('openings').replaceChildren();
    $id('metrics').replaceChildren();
    const entries = Object.entries(data.grouped_openings || {}).sort((a, b) => b[1].games - a[1].games);
    drawChart(entries);
    for (const [name, stats] of entries) {
        const row = element('section', '', 'opening-row');
        row.dataset.search = [name, ...Object.keys(data.opening_summary || {}).filter(fullName => fullName.split(':')[0].trim() === name)].join(' ').toLowerCase();
        row.append(openingButton(name, 'group'), element('p', resultText(stats), 'opening-results'), distributionBar(stats));
        const details = element('details');
        details.append(element('summary', 'Variations & ECO'));
        // Build the larger game lists only when requested.
        details.addEventListener('toggle', () => {
            if (!details.open || details.dataset.loaded) return;
            details.dataset.loaded = 'true';
            const records = data.games.filter(record => record.opening.split(':')[0].trim() === name);
            const codes = [...new Set(records.map(record => record.eco).filter(Boolean))];
            details.append(element('p', `PGN ECO: ${codes.join(', ') || 'Unavailable'}`, 'muted'));
            for (const [fullName, values] of Object.entries(data.opening_summary || {}).filter(([fullName]) => fullName.split(':')[0].trim() === name).sort((a, b) => b[1].games - a[1].games)) {
                const variation = element('div', '', 'variation');
                variation.append(openingButton(fullName, 'exact'), element('p', resultText(values), 'opening-results'));
                const variationCodes = [...new Set(records.filter(record => record.opening === fullName).map(record => record.eco).filter(Boolean))];
                variation.append(element('p', `PGN ECO: ${variationCodes.join(', ') || 'Unavailable'}`, 'muted'));
                details.append(variation);
            }

        });
        row.append(details);
        $id('openings').append(row);
    }
    // Unsupported early-move heuristics remain in the legacy API, not the report.
    for (const [key, label] of [['avg_game_length', 'Average game length (plies)']]) {
        $id('metrics').append(element('dt', label), element('dd', data[key] ?? '—'));
    }
    if (!entries.length) $id('openings').textContent = 'No games match these filters.';
    filterOpeningList();
}
function filterOpeningList() {
    const query = $id('opening-search').value.trim().toLowerCase();
    document.querySelectorAll('.opening-row').forEach(row => { row.hidden = !row.dataset.search.includes(query); });
}
function updateOpeningSelection() {
    $id('opening-back').hidden = !opening;
    $id('opening-back').textContent = '← Back to ' + (openingTrail.at(-1)?.name || 'all openings');
    $id('context-title').textContent = opening || 'All openings';
    document.querySelectorAll('.opening-button').forEach(node => {
        node.setAttribute('aria-pressed', String(node.dataset.opening === opening && node.dataset.scope === openingScope));
    });
    $id('all-openings').setAttribute('aria-pressed', String(!opening));
}
async function loadSummary(background = false) {
    const request = ++collectionRequest;
    if (typeof syncDatabase === 'function') syncDatabase();
    if (!background) {
        collectionPending = true; selectionVersion++;
        if (typeof refreshInsights === 'function') refreshInsights();
    }
    positionRequest++;
    if (!background) status('Loading opening statistics…');
    try {
        const data = await api('/workspace-data?' + new URLSearchParams(params(background ? {preserve_opening: '1'} : {})));
        if (request !== collectionRequest) return;
        if (data.revision < collectionRevision) return;
        collectionRevision = data.revision;
        report = data;
        if (typeof syncDatabase === 'function') syncDatabase();
        appliedFilters = {...filters};
        let notice = '';
        if (opening && data.opening !== opening) {
            opening = '';
            notice = 'The selected opening has no games under these filters. Showing all openings.';
        }
        // A reviewed game that leaves the selection must not remain an active review.
        if (!background && reviewedGame && !data.games.some(record => record.id === reviewedGame.id)) returnToExplorer(false);
        renderReport(data);
        $id('sample-note').textContent = `${data.fetched} game records retrieved · ${data.skipped} unreadable or empty games excluded. Filters search the loaded collection.`;
        updateOpeningSelection();
        filterCaption();
        collectionPending = false;
        if (!background) status(notice);
        if (typeof refreshInsights === 'function') refreshInsights();
        rememberWorkspace();
        await updatePosition();
    } catch (error) {
        if (request === collectionRequest) {
            collectionPending = false;
            if (background) { status('Could not refresh the collection. Loaded games remain available.'); return; }
            filters = {...appliedFilters};
            filterCaption();
            opening = report?.opening || '';
            updateOpeningSelection();
            history.replaceState(null, '', '/studio?' + new URLSearchParams(params()));
            status('Selection not applied. ' + error.message);
            if (typeof refreshInsights === 'function') refreshInsights();
        }
    }
}
function chooseOpening(name, scope = 'exact', remember = true) {
    if (busyMove()) return;
    if (remember && name && (opening !== name || scope !== openingScope)) openingTrail.push({name: opening, scope: openingScope});
    if (!name) openingTrail = [];
    opening = name;
    openingScope = scope;
    updateOpeningSelection();
    reviewRequest++;
    loadSummary();
}
function goBackOpening() {
    if (busyMove()) return;
    const previous = openingTrail.pop();
    chooseOpening(previous?.name || '', previous?.scope || 'exact', false);
}
function setPerspective(color) {
    if (busyMove() || collectionPending) { $id('tree-perspective').value = filters.color; return; }
    filters = {...filters, color};
    filterCaption();
    reviewRequest++;
    history.replaceState(null, '', '/studio?' + new URLSearchParams(params()));
    loadSummary();
}
function highlightBoard() {
    document.querySelectorAll('#board .square-55d63').forEach(square => square.classList.remove('last-move', 'selected-square'));
    const last = game.history({verbose: true}).at(-1);
    if (last) for (const square of [last.from, last.to]) document.querySelector(`#board [data-square="${square}"]`)?.classList.add('last-move');
}
function renderMoveLine() {
    $id('line').replaceChildren();
    let recorded = Boolean(reviewedGame?.originalMoves);
    for (let i = 0; i < line.length; i++) {
        const move = button(line[i], () => navigate(i + 1), i + 1 === cursor ? 'current-move' : '');
        recorded = recorded && line[i] === reviewedGame.originalMoves[i];
        if (recorded && typeof decorateReviewMove === 'function') decorateReviewMove(move, reviewedGame.quality?.moves[i + 1]);
        move.setAttribute('aria-label', `Ply ${i + 1}: ${move.textContent}`);
        move.setAttribute('aria-current', String(i + 1 === cursor));
        $id('line').append(move);
    }
    if (typeof renderReviewQuality === 'function') renderReviewQuality();
}
function renderBoard(draw = true, refresh = true) {
    if (draw) board.position(game.fen(), false);
    $id('fen').textContent = game.fen();
    if (document.activeElement !== $id('fen-input')) $id('fen-input').value = game.fen();
    $id('restore-position').hidden = !manualSnapshot;
    $id('position-origin').textContent = manualSnapshot ? 'Manual FEN · no preceding move history' : '';
    $id('ply-label').textContent = cursor ? `Ply ${cursor} / ${line.length}` : 'Starting position';
    $id('previous').disabled = $id('start').disabled = cursor === 0;
    $id('next').disabled = $id('end').disabled = cursor === line.length;
    renderMoveLine();
    if (typeof syncDatabase === 'function') syncDatabase();
    highlightBoard();
    if (typeof updateEvaluation === 'function') updateEvaluation(game.fen());
    if (refresh) updatePosition();
    rememberWorkspace();
}

function rememberWorkspace() {
    if (!board || !game) return;
    try {
        sessionStorage.setItem('chessie-position-' + config.token, JSON.stringify({
            initialFen, line, cursor, orientation: board.orientation(), reviewedGame, explorerSnapshot, manualSnapshot,
            filters, opening, openingScope, openingTrail
        }));
    } catch (error) { /* The URL and server workspace still work without browser storage. */ }
}

function restoreWorkspace() {
    try {
        const saved = JSON.parse(sessionStorage.getItem('chessie-position-' + config.token));
        if (!saved || !Array.isArray(saved.line) || saved.line.length > 10000 || !Number.isInteger(saved.cursor) || saved.cursor < 0 || saved.cursor > saved.line.length) return;
        const restored = saved.initialFen ? new Chess(saved.initialFen) : new Chess();
        for (const move of saved.line.slice(0, saved.cursor)) if (!restored.move(move)) return;
        // An explicitly changed filter URL takes priority over the previous tab state.
        if (!saved.filters || Object.keys(config.filters).some(key => String(saved.filters[key]) !== String(config.filters[key]))) return;
        initialFen = saved.initialFen; line = saved.line; cursor = saved.cursor; game = restored;
        reviewedGame = saved.reviewedGame; explorerSnapshot = saved.explorerSnapshot;
        manualSnapshot = saved.manualSnapshot || null;
        openingTrail = Array.isArray(saved.openingTrail) ? saved.openingTrail : [];
        opening = saved.opening || ''; openingScope = saved.openingScope || 'exact';
        board.orientation(saved.orientation === 'black' ? 'black' : 'white');
        renderPlayers();
    } catch (error) { /* A damaged saved state falls back to the starting position. */ }
}
function busyMove() { return dropPending || pendingPromotion !== null; }
function navigate(ply) {
    if (busyMove()) return;
    const target = Math.max(0, Math.min(ply, line.length));
    if (target === cursor) return;
    reviewRequest++;
    game = initialFen ? new Chess(initialFen) : new Chess();
    cursor = target;
    for (let i = 0; i < cursor; i++) game.move(line[i]);
    renderBoard();
}
function resetBoard() {
    if (busyMove()) return;
    manualSnapshot = null; fenRequest++; $id('fen-error').textContent = '';
    reviewedGame = null; explorerSnapshot = null; initialFen = null; line = []; cursor = 0;
    game = new Chess(); reviewRequest++; renderPlayers(); renderBoard();
}
function play(move, fromDrop = false) {
    if (busyMove() || collectionPending) return false;
    const result = game.move(move);
    if (!result) return false;
    reviewRequest++;
    line = line.slice(0, cursor); line.push(result.san); cursor++;
    // During onDrop chessboard.js still owns the dragged piece and its animation.
    // Commit the chess state once; synchronize the visual board only at snap end.
    if (fromDrop) dropPending = true;
    renderBoard(!fromDrop);
    return true;
}
function handleDragStart(source, piece) {
    if (busyMove() || collectionPending || !game.moves().length) return false;
    if (piece[0] !== game.turn()) return false;
    document.querySelector(`#board [data-square="${source}"]`)?.classList.add('selected-square');
}
function handleDrop(from, to) {
    if (busyMove() || collectionPending) return 'snapback';
    const choices = game.moves({verbose: true}).filter(move => move.from === from && move.to === to);
    if (!choices.length) { highlightBoard(); return 'snapback'; }
    if (choices.some(move => move.promotion)) {
        pendingPromotion = {from, to};
        return 'snapback';
    }
    if (!play({from, to}, true)) return 'snapback';
}
function handleSnapEnd() {
    dropPending = false;
    board.position(game.fen(), false); highlightBoard();
}
function handleSnapbackEnd() {
    highlightBoard();
    if (pendingPromotion) {
        const dialog = $id('promotion'); dialog.returnValue = 'cancel'; dialog.showModal();
    }
}
function renderPlayers() {
    $id('players').replaceChildren();
    $id('return-explorer').hidden = !reviewedGame;
    if (manualSnapshot) { $id('players').append(element('span', 'Manual position')); return; }
    if (!reviewedGame) { $id('players').append(element('span', `Exploring ${config.username}’s games`)); return; }
    for (const color of ['white', 'black']) {
        const player = reviewedGame.players[color];
        const label = `${color === 'white' ? '♔ White' : '♚ Black'}: ${player.username} (${player.rating ?? 'rating unavailable'})${color === reviewedGame.color ? ' · you' : ''}`;
        $id('players').append(element('span', label, color === reviewedGame.color ? 'analysed-player' : ''));
    }
}
async function review(id, selectedPly = 0) {
    if (busyMove() || collectionPending) return;
    const request = ++reviewRequest, version = selectionVersion;
    try {
        const record = await api('/game?' + new URLSearchParams(params({id})));
        if (request !== reviewRequest || version !== selectionVersion || busyMove()) return;
        if (!reviewedGame) explorerSnapshot = {initialFen, line: [...line], cursor, orientation: board.orientation(), manualSnapshot};
        manualSnapshot = null; fenRequest++;
        reviewedGame = {...record.game, quality: record.quality, departure: record.departure, originalMoves: record.moves}; initialFen = record.initial_fen; line = record.moves; cursor = 0;
        game = new Chess(initialFen); board.orientation(reviewedGame.color);
        cursor = Number.isInteger(selectedPly) ? Math.max(0, Math.min(selectedPly, line.length)) : 0;
        for (const move of line.slice(0, cursor)) game.move(move);
        renderPlayers(); renderBoard();
        if (record.quality && typeof startMoveReview === 'function') startMoveReview();
        document.querySelector('.board-area').scrollIntoView({block: 'start'});
    } catch (error) { if (request === reviewRequest) status(error.message); }
}
function returnToExplorer(refresh = true) {
    if (busyMove()) return;
    if (explorerSnapshot) {
        initialFen = explorerSnapshot.initialFen; line = explorerSnapshot.line; cursor = explorerSnapshot.cursor;
        game = initialFen ? new Chess(initialFen) : new Chess();
        for (const move of line.slice(0, cursor)) game.move(move);
        board.orientation(explorerSnapshot.orientation);
        manualSnapshot = explorerSnapshot.manualSnapshot || null;
    }
    reviewedGame = null; explorerSnapshot = null; reviewRequest++; renderPlayers();
    renderBoard(true, refresh);
}
function usePath(path) {
    if (busyMove() || collectionPending) return;
    manualSnapshot = null; fenRequest++;
    // A shared path can belong to several games; it is no longer one review.
    reviewedGame = null; explorerSnapshot = null; renderPlayers();
    initialFen = path.initial_fen; line = [...path.moves]; cursor = -1;
    navigate(line.length);
}
async function submitFen(event) {
    event.preventDefault();
    if (busyMove()) return;
    const request = ++fenRequest, revision = reviewRequest;
    $id('fen-error').textContent = '';
    $id('fen-state').textContent = 'Validating…';
    try {
        const result = await api('/validate-fen', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({workspace: config.token, fen: $id('fen-input').value.trim()})});
        if (request !== fenRequest || revision !== reviewRequest || busyMove()) return;
        const position = new Chess();
        if (!position.load(result.fen)) throw new Error('This position cannot be loaded by the board.');
        if (position.fen() !== result.fen) throw new Error('The board cannot preserve this FEN exactly. Check its move counters.');
        if (!manualSnapshot) manualSnapshot = {initialFen, line: [...line], cursor,
            orientation: board.orientation(), reviewedGame, explorerSnapshot};
        initialFen = result.fen; game = position; line = []; cursor = 0;
        reviewedGame = null; explorerSnapshot = null; reviewRequest++;
        renderPlayers(); renderBoard();
    } catch (error) {
        if (request === fenRequest && revision === reviewRequest) $id('fen-error').textContent = error.message;
    } finally {
        if (request === fenRequest) $id('fen-state').textContent = '';
    }
}

function restoreOriginalPosition() {
    if (!manualSnapshot || busyMove()) return;
    const saved = manualSnapshot;
    const restored = saved.initialFen ? new Chess(saved.initialFen) : new Chess();
    for (const move of saved.line.slice(0, saved.cursor)) {
        if (!restored.move(move)) { $id('fen-error').textContent = 'Saved position could not be restored.'; return; }
    }
    game = restored; initialFen = saved.initialFen; line = saved.line; cursor = saved.cursor;
    reviewedGame = saved.reviewedGame; explorerSnapshot = saved.explorerSnapshot;
    board.orientation(saved.orientation);
    manualSnapshot = null; fenRequest++; reviewRequest++;
    $id('fen-error').textContent = ''; $id('fen-state').textContent = '';
    renderPlayers(); renderBoard();
}

function handleKeyboard(event) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.target.closest('input, select, textarea, summary, [contenteditable="true"], dialog')) return;
    const targets = {ArrowLeft: cursor - 1, ArrowRight: cursor + 1, Home: 0, End: line.length};
    if (event.key in targets) { event.preventDefault(); navigate(targets[event.key]); }
}
function renderPosition(data) {
    positionData = data;
    $id('continuations').replaceChildren();
    for (const entry of data.moves) {
        const row = button('', () => play(entry.move), 'continuation');
        row.setAttribute('aria-label', `${entry.move} · ${entry.games} games`);
        row.append(element('strong', entry.move), element('span', String(entry.games), 'continuation-count'));
        const bar = distributionBar({games: entry.games, win: entry.wins, draw: entry.draws, loss: entry.losses,
            win_pct: entry.win_pct, draw_pct: entry.draw_pct, loss_pct: entry.loss_pct});
        [entry.win_pct, entry.draw_pct, entry.loss_pct].forEach((pct, i) => {
            bar.children[i].textContent = pct >= 12 ? `${Math.round(pct)}%` : '';
        });
        row.append(bar);
        row.title = `${entry.games} distinct games · W ${entry.wins} / D ${entry.draws} / L ${entry.losses} · ${entry.unknown || 0} unknown · ${entry.occurrences} occurrences`;
        $id('continuations').append(row);
    }
    if (!data.moves.length) $id('continuations').textContent = 'No recorded continuations.';
    $id('position-insights').textContent = `${data.insights.turn} to move${data.insights.check ? ' · in check' : ''} · ${data.insights.legal_moves} legal moves`;
    $id('position-openings').replaceChildren();
    for (const label of data.openings) {
        $id('position-openings').append(element('p', `${label.name} (${label.eco}) · book match at ply ${label.matched_ply} · ${label.games} games`, 'position-label'));
    }
    if (!data.openings.length) $id('position-openings').textContent = 'No exact book prefix identified for the recorded paths at this position.';
    $id('paths').replaceChildren();
    for (const path of data.paths) {
        const selected = JSON.stringify(path.moves) === JSON.stringify(line.slice(0, cursor)) &&
            new Chess(path.initial_fen).fen().split(' ').slice(0, 4).join(' ') === new Chess(initialFen || undefined).fen().split(' ').slice(0, 4).join(' ');
        const entry = element('div', '', `path-entry${selected ? ' selected' : ''}`);
        entry.append(element('p', path.moves.join(' ') || 'Starting position'));
        entry.append(element('p', `${path.games} games · ${path.openings.map(label => label.name).join(' / ') || 'Opening uncertain'}`, 'muted'));
        const use = button(selected ? 'Current path' : 'Use this path', () => usePath(path));
        use.disabled = selected;
        entry.append(use);
        $id('paths').append(entry);
    }
    $id('path-count').textContent = `· ${data.paths.length}`;
    renderHistory();
    $id('position-results').textContent = `${data.games.length} distinct games · ${data.results.won || 0} won / ${data.results.draw || 0} drawn / ${data.results.lost || 0} lost${data.results.unknown ? ` / ${data.results.unknown} unknown` : ''} · White ${data.colors.white || 0} / Black ${data.colors.black || 0}${data.occurrences !== data.games.length ? ` · ${data.occurrences} total occurrences` : ''}.`;
}
function renderHistory() {
    if (collectionPending) return;
    const all = $id('history-mode').value === 'all';
    const records = (all ? report?.games : positionData?.games) || [];
    $id('history-title').textContent = all ? 'Games in Selected Collection' : 'Games Reaching This Position';
    $id('position-results').hidden = all;
    $id('games').replaceChildren();
    for (const record of records) $id('games').append(gameRow(record));
    $id('history-count').textContent = `· ${records.length}`;
    $id('history-empty').textContent = records.length ? '' : all ? 'No games match the selection.' : 'No selected games reached this position. Choose All selected games to browse the collection.';
}
async function updatePosition() {
    if (!game || collectionPending) return;
    const request = ++positionRequest;
    if (positionController) positionController.abort();
    positionController = new AbortController();
    $id('continuations').replaceChildren(); $id('paths').replaceChildren();
    $id('games').replaceChildren(); $id('history-empty').textContent = 'Loading position…';
    try {
        const data = await api('/position', {signal: positionController.signal, method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(params({fen: game.fen()}))});
        if (request === positionRequest) renderPosition(data);
    } catch (error) { if (request === positionRequest && error.name !== 'AbortError') status(error.message); }
}
// Event wiring: one board instance and one listener per control.
$id('filters').addEventListener('submit', event => {
    event.preventDefault();
    if (busyMove()) return;
    filters = Object.fromEntries(new FormData(event.target)); reviewRequest++;
    history.replaceState(null, '', '/studio?' + new URLSearchParams(params())); loadSummary();
});
$id('clear-filters').onclick = () => {
    const defaults = {num_games: 100, time_class: 'all', color: 'all', rated: 'all', verdict: 'all', opponents: '', eco: '', year: '', start_date: '', end_date: '', sort: 'newest'};
    for (const [key, value] of Object.entries(defaults)) $id('filters').elements[key].value = value;
    $id('filters').requestSubmit();
};
$id('opening-back').onclick = goBackOpening;
$id('all-openings').onclick = () => chooseOpening('');
$id('history-mode').onchange = renderHistory;
$id('tree-perspective').onchange = event => setPerspective(event.target.value);
$id('opening-search').oninput = filterOpeningList;
for (const node of document.querySelectorAll('[data-close-panel]')) node.onclick = () => setPanelVisible(node.dataset.closePanel, false);
$id('show-database').onclick = () => setPanelVisible('database', !layout.database.visible);
$id('show-filters').onclick = () => setPanelVisible('filters', !layout.filters.visible);
$id('reset-layout').onclick = () => { layout = JSON.parse(JSON.stringify(defaultLayout)); applyLayout(); renderPanelOptions(); };
document.addEventListener('keydown', handleKeyboard);
$id('return-explorer').onclick = () => returnToExplorer();
$id('fen-form').addEventListener('submit', submitFen);
$id('restore-position').onclick = restoreOriginalPosition;
$id('promotion').onclose = () => {
    const move = pendingPromotion; pendingPromotion = null;
    const piece = $id('promotion').returnValue;
    if (move && ['q', 'r', 'b', 'n'].includes(piece)) play({...move, promotion: piece});
};
$id('share').onclick = async () => {
    try { await navigator.clipboard.writeText(location.origin + '/analyze?' + new URLSearchParams({username: config.username, ...filters})); status('Report link copied.'); }
    catch (error) { status('Clipboard unavailable. Copy the address from your browser.'); }
};
loadLayout();
try {
    game = new Chess();
    board = Chessboard('board', {
        position: 'start', draggable: true,
        pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{piece}.png',
        onDragStart: handleDragStart, onDrop: handleDrop, onSnapEnd: handleSnapEnd, onSnapbackEnd: handleSnapbackEnd
    });
    $id('flip').onclick = () => { if (!busyMove()) { board.flip(); highlightBoard(); rememberWorkspace(); } };
    $id('reset').onclick = resetBoard;
    $id('start').onclick = () => navigate(0); $id('previous').onclick = () => navigate(cursor - 1);
    $id('next').onclick = () => navigate(cursor + 1); $id('end').onclick = () => navigate(line.length);
    let boardWidth = 0;
    new ResizeObserver(entries => {
        const width = Math.floor(entries[0].contentRect.width);
        if (width !== boardWidth && !busyMove()) { boardWidth = width; board.resize(); highlightBoard(); }
    }).observe(document.querySelector('.board-area'));
    restoreWorkspace();
    collectionPending = true; renderBoard(); loadSummary(true);
} catch (error) { status('Board libraries could not load. Check your connection and reload.'); }
