'use strict';
// Small data visuals in the existing panel. Every action uses the existing board.
let patternMode = 'dna', relationshipX = 'capture_share', relationshipY = 'outcome', contextMetric = 'capture';
let relationshipModel = 'linear';
let selectedInsightPiece = 'knight', heatmapMode = 'moves';
const insightPieceSymbols = {pawn: '♟', knight: '♞', bishop: '♝', rook: '♜', queen: '♛', king: '♚'};


function patternSelect(label, options, value, change) {
    const select = element('select'); select.setAttribute('aria-label', label);
    for (const [key, text] of Object.entries(options)) {
        const option = element('option', text); option.value = key; select.append(option);
    }
    select.value = value; select.onchange = event => change(event.target.value);
    return select;
}
function patternNote(root, text) { root.append(element('p', text, 'insight-context-note')); }
function patternWdl(stats) {
    return distributionBar({games: stats.games, win: stats.wins, draw: stats.draws, loss: stats.losses,
        win_pct: (100 * stats.wins / stats.games).toFixed(1), draw_pct: (100 * stats.draws / stats.games).toFixed(1),
        loss_pct: (100 * stats.losses / stats.games).toFixed(1)});
}
function renderPatternOverview(root, cohort) {
    if (!cohort.patterns) { renderInsightResults(root, cohort); return; }
    const stats = cohort.results;
    root.append(element('h3', `${stats.wins} W · ${stats.draws} D · ${stats.losses} L`));
    if (stats.games) root.append(patternWdl(stats));
    if (stats.unknown) patternNote(root, `${stats.unknown} unknown results`);
    root.append(patternSelect('Pattern to explore', {dna: 'Chess DNA', timeline: 'Over time', weaknesses: 'Recurring decision contexts', clusters: 'Game styles · experimental', opening: 'Opening results', opponent: 'Opponent strength', month: 'Recent months',
        rated: 'Rated / unrated', finish: 'How games ended', context: 'Decision types', association: 'Habits & results', clock: 'Clock & errors', pace: 'Pace by result'},
        patternMode, value => { patternMode = value; renderInsights(); }));
    if (['dna','timeline','weaknesses','clusters'].includes(patternMode)) { renderIntelligence(root, cohort); return; }
    if (patternMode === 'association') { renderRelationship(root, cohort); return; }
    if (patternMode === 'context') { renderDecisionContexts(root, cohort); return; }
    if (patternMode === 'clock') { renderInsightTime(root, cohort); return; }
    if (patternMode === 'pace') { renderInsightResults(root, cohort); return; }
    const rows = cohort.patterns.groups[patternMode] || [];
    const ordered = patternMode === 'month' ? [...rows].reverse() : rows;
    const more = element('details'); more.append(element('summary', `More groups (${Math.max(0, rows.length - 6)})`));
    ordered.forEach((row, index) => {
        const section = element('div', '', 'pattern-result');
        const action = patternMode === 'opening' ? () => chooseOpening(row.label) : () => review(row.example.game_id, 0);
        const label = button(`${row.label.replaceAll('_', ' ')} · ${row.games}`, action, 'pattern-link');
        label.title = patternMode === 'opening' ? 'Select this opening' : 'Review an example game';
        section.append(label, patternWdl(row));
        patternNote(section, `${row.wins} W · ${row.draws} D · ${row.losses} L${row.unknown ? ` · ${row.unknown} unknown` : ''}`);
        (index < 6 ? root : more).append(section);
    });
    if (rows.length > 6) root.append(more);
    patternNote(root, patternMode === 'finish' ? 'Finish codes describe the result; they do not explain its cause.' : 'Observed results · current workspace filters');
}
function renderIntelligence(root, cohort) {
    const data=cohort.patterns.intelligence;
    if(!data) { patternNote(root,'No player profile available yet.'); return; }
    const columns=cohort.patterns.relationship.columns;
    if(patternMode==='dna') {
        root.append(element('h3','Your decision fingerprint'));
        for(const row of data.profile) {
            const column=columns[row.key], percent=column.unit==='percent';
            const factor=percent?100:1, unit=percent?'%':column.unit==='seconds'?'s':' cp';
            root.append(insightBar(column.label,row.median*factor,percent?100:Math.max(row.high*factor,1),unit));
            patternNote(root,`${row.games} games · middle half ${(row.low*factor).toFixed(1)}–${(row.high*factor).toFixed(1)}${unit}`);
        }
        patternNote(root,'Typical game and its variation. A descriptive profile, not a skill score or personality label.');
        const differences=element('details'); differences.append(element('summary','Same habits in wins and losses'));
        for(const row of data.profile) {
            const column=columns[row.key], factor=column.unit==='percent'?100:1;
            patternNote(differences,column.label);
            for(const outcome of row.outcomes||[]) if(outcome.median!==null) patternNote(differences,`${outcome.label}: ${(outcome.median*factor).toFixed(1)}${column.unit==='percent'?'%':' '+column.unit} · ${outcome.games} games`);
        }
        patternNote(differences,'These groups can differ in opponents, colour, clock and position difficulty. Differences are review questions, not effects.');
        root.append(differences);
    } else if(patternMode==='timeline') {
        root.append(element('h3','Your games over time'));
        for(const row of data.timeline) {
            root.append(element('strong',`${row.month} · ${row.games} games`));
            if(row.score!==null) root.append(insightBar('Game score',row.score*100,100,'%'));
            if(row.flag_rate!==null) root.append(insightBar('Flagged',row.flag_rate*100,100,'%'));
            patternNote(root,`${row.known} known outcomes · ${row.reviewed} reviewed games`);
        }
        patternNote(root,'Game score = wins + half of draws. Opponent, colour and clock changes can explain trends. Undated games excluded.');
    } else if(patternMode==='weaknesses') {
        root.append(element('h3','Decisions worth revisiting'));
        for(const row of data.weaknesses) {
            root.append(insightBar(row.label,row.rate*100,100,'%'));
            patternNote(root,`${row.flagged}/${row.moves} flagged decisions · ${row.games} contributing games`);
            root.append(button('Inspect an example',()=>review(row.example.game_id,row.example.ply),'pattern-link'));
        }
        patternNote(root,data.weaknesses.length?'Contexts overlap. Rates weight games equally; compare actual decisions before calling this a weakness.':'Complete engine reviews to find recurring decision contexts.');
    } else {
        root.append(element('h3','Different games, different habits'));
        for(const [i,group] of data.clusters.groups.entries()) {
            root.append(element('strong',`Group ${i+1} · ${group.games} games`),patternWdl(group));
            for(const [key,value] of Object.entries(group.profile)) root.append(insightBar(columns[key].label,value*100,100,'%'));
            const details=element('details'); details.append(element('summary','Inspect games'));
            for(const id of group.ids) {
                const game=cohort.patterns.relationship.rows.find(row=>row.game_id===id);
                details.append(button(`${game?.date || 'Undated'} · vs ${game?.opponent || 'Unknown'}`,()=>review(id,0),'pattern-link'));
            }
            root.append(details);
        }
        if(data.clusters.silhouette!==undefined) patternNote(root,`Separation (silhouette): ${data.clusters.silhouette.toFixed(2)} · −1 to 1; near 0 means overlap.`);
        patternNote(root,data.clusters.reason);
    }
}
function renderDecisionContexts(root, cohort) {
    root.append(patternSelect('Decision context', {capture: 'Captures', in_check: 'Responding to check', queens: 'Queens on / off',
        repeat: 'Moving the same piece again', check: 'Giving check', castle: 'Castling'}, contextMetric,
        value => { contextMetric = value; renderInsights(); }));
    root.append(element('h3', 'Flagged decisions'));
    for (const row of cohort.patterns.contexts[contextMetric]) {
        if (row.rate === null) { patternNote(root, `${row.label}: no eligible reviewed moves`); continue; }
        root.append(insightBar(row.label, row.rate * 100, 100, '%'));
        patternNote(root, `${row.flagged}/${row.moves} flagged moves · ${row.games} games`);
        if (row.example) root.append(button('Inspect a decision', () => review(row.example.game_id, row.example.ply), 'pattern-link'));
    }
    patternNote(root, 'Rates give each game equal weight. Groups may contain different games; this is not an adjusted comparison.');
}
function svgNode(tag, attributes = {}, text = '') {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
    node.textContent = text; return node;
}
function renderRelationship(root, cohort) {
    const data = cohort.patterns?.relationship;
    if (!data) { patternNote(root, 'Relationship data unavailable.'); return; }
    const labels = Object.fromEntries(Object.entries(data.columns).map(([key, value]) => [key, value.label]));
    const axes = element('div', '', 'relationship-axes');
    for (const [axis, value] of [['X', relationshipX], ['Y', relationshipY]]) {
        const label = element('label', axis);
        const selector = patternSelect(axis + ' parameter', labels, value, selected => {
            if (axis === 'X') relationshipX = selected; else relationshipY = selected;
            renderInsights();
        });
        selector.title = labels[value];
        label.append(selector); axes.append(label);
    }
    root.append(axes);
    if (relationshipX === relationshipY) { patternNote(root, 'Choose two different parameters.'); return; }
    const xColumn = data.columns[relationshipX], yColumn = data.columns[relationshipY];
    patternNote(root, `X: ${xColumn.label} · Y: ${yColumn.label}`);
    // Coefficients use the units displayed on the axes (percent means points).
    const scaled = (value, column) => typeof value === 'number' ? value * (column.unit === 'percent' ? 100 : 1) : null;
    const points = data.rows.map(row => ({...row, x: scaled(row.values[relationshipX], xColumn), y: scaled(row.values[relationshipY], yColumn)}));
    const summary = summarizeRelationship(points, xColumn.unit !== 'outcome' && yColumn.unit !== 'outcome');
    const numeric=xColumn.unit!=='outcome'&&yColumn.unit!=='outcome';
    if(numeric) root.append(patternSelect('Curve', {linear:'Linear',quadratic:'Quadratic · experimental',local:'Local average'},relationshipModel,value=>{relationshipModel=value;renderInsights();}));
    let curve = null;
    if (numeric && relationshipModel === 'quadratic') curve = fitPolynomial(summary.points, 2);
    if (numeric && relationshipModel === 'local') {
        curve = fitLocalMean(summary.points);
        if (!curve) patternNote(root, 'Local average needs four games and three distinct X values.');
    }
    if(numeric&&relationshipModel==='quadratic'&&!curve) patternNote(root,'Quadratic unavailable: need three distinct X values. Showing the available linear summary.');
    const format = (value, column) => column.unit === 'outcome' ? ({0:'Loss', .5:'Draw', 1:'Win'}[value] || value.toFixed(2)) :
        value.toFixed(1) + (column.unit === 'percent' ? '%' : column.unit === 'seconds' ? 's' : column.unit === 'cp' ? ' cp' : '');
    patternNote(root, `${summary.n} paired games · ${summary.excluded} missing either value`);
    if (!summary.n) { patternNote(root, 'No paired data yet. Clock fields need PGN clocks; error fields need completed engine reviews.'); return; }
    const xValues = summary.points.map(p => p.x), yValues = summary.points.map(p => p.y);
    const xLow = Math.min(...xValues), xHigh = Math.max(...xValues);
    const curvePoints=curve?Array.from({length:41},(_,i)=>{const x=xLow+(xHigh-xLow)*i/40;return {x,y:curve.predict(x)};}):[];
    yValues.push(...curvePoints.map(p=>p.y));
    if (summary.fit) yValues.push(summary.fit.intercept + summary.fit.slope * xLow, summary.fit.intercept + summary.fit.slope * xHigh);
    const yLow = Math.min(...yValues), yHigh = Math.max(...yValues);
    const px = value => xLow === xHigh ? 175 : 48 + (value - xLow) / (xHigh - xLow) * 254;
    const py = value => yLow === yHigh ? 86 : 146 - (value - yLow) / (yHigh - yLow) * 124;
    const plot = svgNode('svg', {viewBox:'0 0 330 195', role:'group', 'aria-label': `${xColumn.label} versus ${yColumn.label}`});
    const yTicks = yColumn.unit === 'outcome' ? [0, .5, 1].filter(v => v >= yLow && v <= yHigh) : yLow === yHigh ? [yLow] : [yLow, (yLow + yHigh) / 2, yHigh];
    for (const value of yTicks) plot.append(svgNode('line', {x1:48, y1:py(value), x2:302, y2:py(value), class:'pattern-gridline'}),
        svgNode('text', {x:2, y:py(value)+4}, format(value, yColumn)));
    plot.append(svgNode('text', {x:48,y:171},format(xLow,xColumn)), svgNode('text',{x:302,y:171,'text-anchor':'end'},format(xHigh,xColumn)));
    if(curve) plot.append(svgNode('polyline',{points:curvePoints.map(p=>`${px(p.x)},${py(p.y)}`).join(' '),fill:'none',class:'relationship-fit'}));
    else if (summary.fit) plot.append(svgNode('line', {x1:px(xLow), y1:py(summary.fit.intercept + summary.fit.slope*xLow),
        x2:px(xHigh), y2:py(summary.fit.intercept + summary.fit.slope*xHigh), class:'relationship-fit'}));
    const grouped = new Map();
    for (const point of summary.points) {
        const key = `${point.x}|${point.y}`;
        if (!grouped.has(key)) grouped.set(key, []);
        grouped.get(key).push(point);
    }
    for (const games of grouped.values()) {
        const point = games[0];
        const description = `${games.length} game(s) · X ${format(point.x,xColumn)} · Y ${format(point.y,yColumn)} · example vs ${point.opponent}`;
        const dot = svgNode('circle', {cx:px(point.x),cy:py(point.y),r:Math.min(10,3+Math.sqrt(games.length)),
            class:'pattern-dot',tabindex:0,role:'button','aria-label':description});
        dot.append(svgNode('title',{},description));
        dot.addEventListener('click',()=>review(point.game_id,0));
        dot.addEventListener('keydown',event=>{ if(event.key==='Enter'||event.key===' ') {event.preventDefault();review(point.game_id,0);} });
        plot.append(dot);
    }
    root.append(plot);
    if (numeric) {
        const ranges = relationshipRanges(summary.points);
        if (ranges.length > 1) {
            const panel = element('details'); panel.open = true;
            panel.append(element('summary', 'Typical result across X ranges'));
            for (const row of ranges) {
                const label = format(row.low, xColumn) + '–' + format(row.high, xColumn)
                    + ' · median ' + format(row.median, yColumn) + ' · ' + row.n + ' games';
                panel.append(button(label, () => review(row.example.game_id, 0), 'pattern-link'));
            }
            patternNote(panel, 'Select a range to replay a game near its median Y. Small groups can change with one game.');
            root.append(panel);
        }
    }
    const metric = value => value === null ? '—' : value.toFixed(3);
    const coefficients = element('p', `Pearson r ${metric(summary.pearson)} · Spearman ρ ${metric(summary.spearman)}`, 'relationship-coefficients');
    coefficients.title = 'Pearson: linear association. Spearman: ranked association with tied ranks. Neither establishes causation.';
    root.append(coefficients);
    if (summary.fit) {
        const fit=summary.fit;
        patternNote(root, `${curve?'Linear reference: ':''}Y = ${fit.intercept.toPrecision(4)} ${fit.slope < 0 ? '−' : '+'} ${Math.abs(fit.slope).toPrecision(4)}X · R² ${metric(fit.r2)}`);
    }
    patternNote(root, summary.reason);
    if(numeric) {
        const validation=validateRelationship(summary.points);
        const experiment=element('details'); experiment.append(element('summary','Does the curve generalise?'));
        if(validation.models.length) patternNote(experiment,`${validation.train} earlier games → ${validation.test} later games, from ${validation.boundary}`);
        for(const model of validation.models) patternNote(experiment,`${model.name} · later-game RMSE ${Math.sqrt(model.mse).toFixed(3)}`);
        patternNote(experiment,validation.reason);
        if(curve?.coefficients) patternNote(experiment,`Displayed quadratic uses all pairs: coefficients ${curve.coefficients.map(v=>v.toPrecision(4)).join(', ')} in z=(X−${curve.center.toPrecision(4)})/${curve.scale.toPrecision(4)}. Validation fits only earlier games.`);
        root.append(experiment);
    }
    if (yColumn.unit === 'outcome') {
        const bands = outcomeBands(summary.points);
        if (bands.length) {
            root.append(element('h3', 'Observed results by X range'));
            for (const band of bands) {
                patternNote(root, `${format(band.low,xColumn)}–${format(band.high,xColumn)} · ${band.games} games · ${percentage(band.wins/band.games)} wins`);
                root.append(patternWdl(band));
            }
            patternNote(root, 'Split at the sample median. Opponents and time controls may differ.');
        }
    }
    const details=element('details'); details.append(element('summary','Games & interpretation'));
    patternNote(details, 'One point per game. Shared filters apply; mixed colours and clocks are pooled, not adjusted. No significance test, confidence band or causal claim. The fit uses only the displayed X range.');
    if (relationshipX === 'familiarity' || relationshipY === 'familiarity') patternNote(details, 'Familiarity uses earlier dated games in this selection; same-date games are excluded.');
    for(const point of summary.points) details.append(button(`${point.date || 'Date unavailable'} · ${point.opponent} · ${format(point.x,xColumn)} / ${format(point.y,yColumn)}`,()=>review(point.game_id,0),'pattern-link'));
    root.append(details);
}
function renderPiecePatterns(root, cohort) {
    if (!cohort.patterns) { patternNote(root, 'Piece data unavailable.'); return; }
    const pieces = cohort.patterns.pieces;
    const total = pieces.reduce((sum, row) => sum + row.moves, 0);
    root.append(element('h3', 'Your piece moves'));
    for (const row of pieces) {
        const item = element('div', '', 'pattern-piece');
        const select = button(`${insightPieceSymbols[row.piece]} ${row.piece}`, () => { selectedInsightPiece = row.piece; renderInsights(); });
        select.setAttribute('aria-pressed', String(row.piece === selectedInsightPiece));
        item.append(select, element('span', `${row.moves} · ${total ? (row.moves / total * 100).toFixed(0) : 0}%`));
        item.title = `${row.games} games containing this piece's moves`;
        root.append(item);
    }
    const markedMoves = p => p.quality.flagged + (p.mate_events || 0);
    const piece = pieces.find(row => row.piece === selectedInsightPiece);
    root.append(patternSelect('Destination map', {moves: 'All move destinations', flagged: 'Flagged move destinations'}, heatmapMode,
        value => {
            heatmapMode = value;
            if (value === 'flagged' && !markedMoves(piece)) {
                const strongest = [...pieces].sort((a, b) => markedMoves(b) - markedMoves(a))[0];
                if (strongest && markedMoves(strongest)) selectedInsightPiece = strongest.piece;
            }
            renderInsights();
        }));
    if (heatmapMode === 'flagged') {
        patternNote(root, markedMoves(piece) ? `${piece.piece} · ${piece.quality.flagged} CP flags · ${piece.mate_events || 0} mate events` :
            piece.quality.moves ? 'No flags among the eligible reviewed moves for this piece.' :
            'No eligible engine-reviewed moves for this piece yet. Scan decisions below.');
    }
    const map = element('div', '', 'pattern-board pattern-heatmap');
    map.setAttribute('aria-label', `${piece.piece} destination counts, ${cohort.color === 'black' ? 'black' : 'white'} coordinates`);
    const squares = boardSquareOrder(cohort.color);
    const displayedCount = square => heatmapMode === 'flagged' ?
        (square?.flagged || 0) + (square?.mate_events || 0) : square?.moves || 0;
    const maximum = Math.max(1, ...Object.values(piece.destinations).map(displayedCount));
    for (const square of squares) {
        const value = piece.destinations[square], count = displayedCount(value);
        const example = heatmapMode === 'flagged' ? (value?.mate_example || value?.flagged_example) : value?.example;
        const cell = button(count ? String(count) : '', () => { if (example) review(example.game_id, example.ply); }, 'pattern-square');
        cell.disabled = !example;
        cell.style.backgroundColor = count ? `rgba(${heatmapMode === 'flagged' ? '188,99,83' : '118,150,86'},${.2 + .8 * count / maximum})` : '#30332e';
        cell.title = heatmapMode === 'moves' ? `${square}: ${count} moves` :
            `${square}: ${value?.flagged || 0} CP flags / ${value?.reviewed || 0} eligible moves · ${value?.mate_events || 0} mate events`;
        cell.setAttribute('aria-label', cell.title);
        cell.append(element('small', square)); map.append(cell);
    }
    root.append(map);
    const quality = piece.quality;
    if (quality.rate !== null) {
        root.append(insightBar('Flagged', quality.rate * 100, 100, '%'));
        patternNote(root, `${quality.flagged}/${quality.moves} eligible moves · ${quality.games} reviewed games · game-weighted rate`);
    } else patternNote(root, 'Review games for piece-specific errors. Activity alone is not a weakness.');
    patternNote(root, 'Map shows counts, not risk. Select a square to replay a move.' + (cohort.color === 'all' ? ' Both colours; white coordinates.' : ''));
}
function boardSquareOrder(color) {
    const squares = [];
    for (let rank = 8; rank >= 1; rank--) for (const file of 'abcdefgh') squares.push(file + rank);
    return color === 'black' ? squares.reverse() : squares;
}
function positionMiniature(key, color, action, label = 'Inspect this position', highlights = []) {
    // Rendering only; backend python-chess owns validation and position identity.
    const pieces = {}, symbols = {K:'♔',Q:'♕',R:'♖',B:'♗',N:'♘',P:'♙',k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟'};
    key.split(' ')[0].split('/').forEach((rank, index) => {
        let file = 0;
        for (const symbol of rank) {
            if (/\d/.test(symbol)) file += Number(symbol);
            else { pieces['abcdefgh'[file] + (8 - index)] = symbol; file++; }
        }
    });
    const board = button('', action, 'pattern-board pattern-miniature'); board.setAttribute('aria-label', label);
    for (const square of boardSquareOrder(color)) {
        const dark = (square.charCodeAt(0) - 97 + Number(square[1]) - 1) % 2 === 0;
        const cell = element('span', symbols[pieces[square]] || '', 'pattern-mini-square ' + (dark ? 'dark' : 'light'));
        if (highlights.includes(square)) cell.classList.add('strategy-highlight');
        cell.setAttribute('aria-hidden', 'true'); board.append(cell);
    }
    return board;
}
function renderRecurringPositions(root, cohort) {
    const notes = cohort.notes;
    if (notes) {
        const details = element('details');
        details.open = true;
        details.append(element('summary', 'Stockfish decisions · vs ' + notes.opponent));
        patternNote(details, notes.engine + ' · White evaluation before → after · ' + notes.moves.length + ' of ' + notes.count);
        for (const move of notes.moves) {
            const label = move.san + ' · ' + move.scores.map(formatInsightScore).join(' → ');
            const link = button(label, () => review(notes.game_id, move.ply - 1), 'pattern-link');
            link.title = move.category.replaceAll('_', ' ');
            details.append(link);
        }
        root.append(details);
    }
    const positions = cohort.patterns?.positions;
    if (!positions?.shown.length) { patternNote(root, 'No repeated or flagged position yet. Explore a decision from this selection.');
        renderReplayPrompt(root, cohort.patterns?.replay); return; }
    root.append(element('h3', 'Your position notebook'));
    patternNote(root, `${positions.total} repeated or flagged positions · showing up to 3 game groups`);
    for (const position of positions.shown) {
        const section = element('section', '', 'pattern-position');
        section.append(positionMiniature(position.key, position.key.split(' ')[1] === 'b' ? 'black' : 'white', () => review(position.example.game_id, position.example.ply)));
        patternNote(section, `${position.games} games · ${position.paths} first-visit paths${position.occurrences !== position.games ? ` · ${position.occurrences} occurrences` : ''}`);
        if (position.flagged_games) patternNote(section, `Flagged decisions here in ${position.flagged_games} reviewed games`);
        if(position.flagged_games>=2) section.append(element('strong','Repeated flagged decisions'));
        section.append(patternWdl(position));
        for (const choice of position.choices) {
            section.append(button(`${choice.san} · ${choice.games} games · ${choice.wins}W ${choice.draws}D ${choice.losses}L`,
                () => review(choice.example.game_id, choice.example.ply), 'pattern-link'), patternWdl(choice));
        }
        const pair = position.decision_pair;
        if (pair) {
            const comparison = element('details');
            comparison.append(element('summary', 'Same position, two decisions'));
            for (const [label, visit] of [['Flagged', pair.flagged], ['Unflagged', pair.alternative]]) {
                comparison.append(button(label + ' · ' + visit.san, () => review(visit.game_id, visit.ply), 'pattern-link'));
            }
            section.append(comparison);
        }
        const trail=element('details'); trail.append(element('summary','How your choices changed'));
        for(const visit of position.visits||[]) trail.append(button(`${visit.date || 'Undated'} · ${visit.san} · ${visit.outcome}${visit.flagged?' · flagged':''}`,()=>review(visit.game_id,visit.ply),'pattern-link'));
        section.append(trail);
        root.append(section);
    }
    patternNote(root, 'Exact positions across move orders. Each game’s first decision counts once. Compare choices; the best historical result is not necessarily the best move.');
}
