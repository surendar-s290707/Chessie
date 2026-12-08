// Exercise the shipped panel functions with an offline DOM/API double.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node() {
    return {children: [], textContent: '', hidden: false, style: {}, dataset: {}, handlers: {},
        classList: {add() {}, remove() {}, toggle() {}},
        append(...items) { this.children.push(...items); },
        replaceChildren(...items) { this.children = items; },
        setAttribute(key, value) { this[key] = value; },
        addEventListener(event, callback) { this.handlers[event] = callback; }};
}
function getNode(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id); }
getNode('workspace-config').textContent = JSON.stringify({token: 'test', username: 'Alice', filters: {color: 'all'}});
const context = vm.createContext({console, AbortController, URLSearchParams, setTimeout, clearTimeout,
    document: {getElementById: getNode, createElement: node, querySelectorAll: () => [], querySelector: node},
    sessionStorage: {setItem() {}, getItem() { return null; }}});
const run = code => vm.runInContext(code, context);
run(fs.readFileSync('static/js/workspace.js', 'utf8').split('// Event wiring:')[0]);
let calls = [];
context.mockApi = async (url, options) => { calls.push({url, options}); return fixture(); };
run('api = mockApi');
run(fs.readFileSync('static/js/relationships.js', 'utf8'));
run(fs.readFileSync('static/js/insight_patterns.js', 'utf8'));
run(fs.readFileSync('static/js/concepts.js', 'utf8'));
run(fs.readFileSync('static/js/evidence_study.js', 'utf8'));
run(fs.readFileSync('static/js/insights.js', 'utf8'));
function fixture() {
    const report = {coverage: {games: 2, complete: 0, partial: 0, timed_moves: 8, account_moves: 12, unsupported_games: 0},
        scan_queue: ['game-a'], pending: [{id: 'game-a', cohort: '60+2|white'}],
        cohorts: [{key: '60+2|white', control: '60+2', color: 'white', reviewed_games: 0,
            excluded_engine_games: 0, engine: null, categories: {},
            results: {games: 2, wins: 1, draws: 0, losses: 1, unknown: 0, timeout_losses: 0, win_interval: [.1, .9]},
            outcome_times: [{outcome: 'won', games: 1, seconds: 3, rating_difference: 20},
                {outcome: 'lost', games: 1, seconds: 7, rating_difference: -20}],
            comparisons: [{clock: 'less', games: 0}, {clock: 'more', games: 0}], examples: []}]};
    report.selected = report.cohorts[0];
    return report;
}
function setApi(callback) { context.mockApi = callback; run('api = mockApi'); }
let passed = 0;
function check(name, assertions) { assertions(); passed++; console.log('PASS', name); }
(async () => {
    check('hidden panel performs no requests or engine work', () => assert.equal(calls.length, 0));
    await run('layout.insights.visible = true; refreshInsights()');
    await run('refreshInsights()');
    check('opening the panel reuses shared selection and avoids duplicate GETs', () => {
        assert.equal(calls.length, 1);
        assert.match(calls[0].url, /color=all/);
        assert.match(calls[0].url, /^\/insights\?/);
        assert.match(getNode('insight-selection').textContent, /2 games · shared filters/);
        assert.ok(!fs.readFileSync('templates/_insights.html', 'utf8').includes('insight-cohort'));
    });
    const pending = [];
    setApi(() => new Promise(resolve => pending.push(resolve)));
    const oldRequest = run('refreshInsights(true)');
    check('changing selection clears stale findings while loading', () => {
        assert.equal(run('insightData'), null);
        assert.equal(getNode('analyse-insights').disabled, true);
    });
    const newRequest = run("filters.color = 'black'; refreshInsights()");
    const newest = fixture(); newest.marker = 'newest';
    pending[1](newest); await newRequest;
    pending[0](fixture()); await oldRequest;
    check('older summary response cannot replace current findings', () => assert.equal(run('insightData.marker'), 'newest'));
    calls = [];
    setApi(async (url, options) => {
        calls.push({url, options});
        if (options?.method === 'POST') {
            const count = calls.filter(call => call.options?.method === 'POST').length;
            return {complete: count === 2, processed: count * 4, total: 8};
        }
        const report = fixture(); report.pending = []; report.scan_queue = []; return report;
    });
    await run('runInsightReview()');
    check('review advances saved batches and refreshes once after completion', () => {
        assert.equal(calls.length, 3);
        for (const call of calls.slice(0, 2)) {
            assert.equal(call.url, '/insights/analyse');
            const body = JSON.parse(call.options.body);
            assert.equal(body.game_id, 'game-a'); assert.equal(body.color, 'black');
        }
        assert.equal(run('insightBusy'), false);
        assert.equal(getNode('insight-progress').hidden, true);
        assert.equal(getNode('analyse-insights').disabled, true);
    });
    context.reportFixture = fixture(); run('insightData = reportFixture; renderInsights()');
    let finishBatch, posts = 0;
    setApi(() => { posts++; return new Promise(resolve => { finishBatch = resolve; }); });
    const reviewPending = run('runInsightReview()');
    getNode('pause-insights').onclick();
    finishBatch({complete: false, processed: 4, total: 8}); await reviewPending;
    check('pause stops further batches and ignores the in-flight response', () => {
        assert.equal(posts, 1); assert.equal(run('insightBusy'), false);
        assert.match(getNode('insight-status').textContent, /^Paused/);
    });
    setApi(async () => { throw new Error('Stockfish unavailable'); });
    await run('runInsightReview()');
    check('engine failure is visible with saved-progress recovery', () => {
        assert.match(getNode('insight-status').textContent, /Stockfish unavailable.*resumed/);
        assert.equal(getNode('restart-insight-review').hidden, false);
        assert.equal(run('insightBusy'), false);
    });
    const report = fixture();
    report.cohorts[0].examples = [{game_id: 'real-game', ply: 7, san: 'Ba4', category: 'mistake',
        opponent: 'Bob', outcome: 'lost', seconds: 3, remaining: 48, cp_loss: 150, best_move: 'Bxc6'}];
    context.reportFixture = report;
    run("let replayCall = null; review = (id, ply) => { replayCall = {id, ply}; }; insightData = reportFixture; insightView = 'practice'; renderInsights()");
    const section = getNode('insight-content').children.find(child => child.className === 'insight-example');
    section.children[0].handlers.click();
    check('practice action uses the existing board at the actual pre-move position', () => {
        assert.equal(run('replayCall.id'), 'real-game'); assert.equal(run('replayCall.ply'), 6);
    });
    run('insightData.cohorts[0].examples = []; insightData.cohorts[0].reviewed_games = 1; renderInsights()');
    check('completed reviews without flags do not invent a weakness or ask for a first review', () => {
        assert.match(getNode('insight-content').children[1].textContent, /^No flagged decisions/);
    });
    check('closing the panel stops work without hiding other panels', () => {
        run('layout.insights.visible = false; refreshInsights()');
        assert.equal(run('insightBusy'), false); assert.equal(run('layout.tree.visible'), true);
    });
    // Exercise the actual collection-refresh boundary, not only refreshInsights().
    context.history = {replaceState() {}};
    run(`layout.insights.visible = true; collectionPending = false;
        renderReport = () => {}; filterCaption = () => {}; updateOpeningSelection = () => {};
        rememberWorkspace = () => {}; updatePosition = async () => {};`);
    const requests = [];
    setApi(url => new Promise(resolve => requests.push({url, resolve})));
    const previousSelection = run('refreshInsights(true)');
    const changingCollection = run("filters.color = 'white'; loadSummary()");
    requests[0].resolve(fixture()); await previousSelection;
    check('filter submission invalidates old insights before collection loading finishes', () => {
        assert.equal(run('collectionPending'), true);
        assert.equal(run('insightData'), null);
        assert.equal(getNode('analyse-insights').disabled, true);
    });
    requests[1].resolve({revision: 1, opening: '', games: [], fetched: 2, skipped: 0});
    await changingCollection;
    check('completed filter change requests insights for the applied collection', () => {
        assert.equal(requests.length, 3);
        assert.match(requests[2].url, /^\/insights\?.*color=white/);
    });
    requests[2].resolve(fixture()); await Promise.resolve();
    setApi(async url => {
        if (url.startsWith('/workspace-data?')) throw new Error('Fixture connection failure');
        return fixture();
    });
    await run("filters.color = 'black'; loadSummary()");
    await Promise.resolve();
    check('failed filter change restores insights for the last applied collection', () => {
        assert.equal(run('filters.color'), 'white');
        assert.equal(run('collectionPending'), false);
        assert.equal(run('insightData.coverage.games'), 2);
    });
    context.reportFixture = fixture();
    run(`filters.color = 'all'; insightData = reportFixture;
        insightData.scan_queue = ['white-game','black-game']; insightData.pending = [{id:'white-game',cohort:'600|white'}, {id:'black-game',cohort:'60|black'}];`);
    const reviewed = [];
    setApi(async (url, options) => {
        if (options?.method === 'POST') {
            reviewed.push(JSON.parse(options.body));
            return {complete:true, processed:4, total:4};
        }
        const report = fixture(); report.pending = []; report.scan_queue = []; return report;
    });
    await run('runInsightReview()');
    check('review queue includes both colours and clocks from the universal selection', () => {
        assert.deepEqual(reviewed.map(body => body.game_id), ['white-game','black-game']);
        assert.ok(reviewed.every(body => body.color === 'all'));
    });
    const pages = [];
    setApi((url, options) => new Promise(resolve => pages.push({url, options, resolve})));
    run("config.concepts = {opening:{book:['Book move','Book','Bundled theory']}, behaviour:{complexity:['Complexity sensitivity','Cue','Legal choices']}}; insightView='phases'; renderInsights()");
    await Promise.resolve();
    const firstRequest = pages[0];
    run("insightView='behaviour'; renderInsights()");
    firstRequest.resolve({rows:[], occurrences:99,more:false,processed:2,total:2});
    await new Promise(setImmediate);
    check('switching chapters cancels the previous request and discards stale matches', () => {
        assert.equal(firstRequest.options.signal.aborted,true);
        assert.equal(run('conceptScan.occurrences'),0);
        assert.equal(getNode('engine-insight-actions').hidden,true);
        assert.match(pages[1].url,/chapter=behaviour/);
    });
    pages[1].resolve({rows:[],occurrences:0,more:true,processed:32,total:33});
    await new Promise(setImmediate);
    assert.match(pages[2].url,/offset=32/);
    pages[2].resolve({rows:[],occurrences:0,more:false,processed:33,total:33});
    await new Promise(setImmediate);
    check('automatic scan finishes all pages with shared filters and zero engine POSTs', () => {
        assert.equal(run('conceptScan.complete'),true);
        assert.ok(pages.every(p=>p.url.includes('color=all') && !p.options.method));
    });
    run("insightView='study'; renderInsights()");
    const finder = getNode('insight-content').children.find(node => node.ontoggle);
    const moveCalls = [];
    setApi(url => new Promise(resolve => moveCalls.push({url, resolve})));
    finder.isConnected = true; finder.open = true; finder.ontoggle();
    const [kind, order, output] = finder.children.slice(-3);
    kind.value = 'blunder'; order.value = 'oldest'; kind.onchange();
    moveCalls[1].resolve({total:1, rows:[{game:'exact-game',opponent:'Example',date:'2025-01-01',ply:6,san:'Nc6',evidence:'Engine'}]});
    await new Promise(setImmediate);
    moveCalls[0].resolve({total:0, rows:[]});
    await new Promise(setImmediate);
    check('study move finder uses shared selection and ignores outdated responses', () => {
        assert.match(moveCalls[1].url, /color=all/);
        assert.match(moveCalls[1].url, /kind=blunder/);
        assert.match(moveCalls[1].url, /order=oldest/);
        const entry = output.children.at(-1);
        entry.children[2].handlers.click();
        assert.equal(run('replayCall.ply'), 5);
        entry.children[3].handlers.click();
        assert.equal(run('replayCall.id'), 'exact-game');
        assert.equal(run('replayCall.ply'), 6);
    });
    console.log(`${passed} insights UI regression tests passed`);
})().catch(error => { console.error(error); process.exitCode = 1; });
