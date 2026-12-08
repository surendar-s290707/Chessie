// Actual Python report -> shipped JS renderers -> DOM interactions, offline.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const fixture = JSON.parse(execFileSync(python, ['-B', '-c', `
import sys, json
sys.path.insert(0, 'tests')
from test_insight_patterns import prepared
import insights, concepts
a = prepared('1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6 4. Bb5 a6 *', 'a')
b = prepared('1. Nf3 Nf6 2. Nc3 Nc6 3. e4 e5 4. d4 d5 *', 'b')
b['date'] = '2026-10-02'; b['result'] = 'resigned'
for game, rating in ((a, 1500), (b, 1200)):
    game['players']['white']['rating'] = rating
    game['players']['black']['rating'] = 1400
    game['_insight'] = dict(method=insights.method_key(), complete=True, engine='Fixture engine', rows=[
        dict(ply=i+1, san=game['_moves'][i], category='mistake' if i == 6 and game is a else 'unflagged',
             forced=False, cp_loss=150 if i == 6 else 0, chance_loss=.25 if i == 6 else 0, best_move=None)
        for i in range(0, 8, 2)])
report = insights.build_report([a,b])
report['chapter_fixture'] = concepts.chapter_page([a,b], 'strategy', 'bishop_pair', 0, 1)
report['catalog'] = concepts.SECTIONS
print(json.dumps(report))
`], {encoding: 'utf8'}));
const nodes = new Map();
function node(tag = 'div') {
    return {tag, children: [], textContent: '', hidden: false, style: {}, dataset: {}, handlers: {}, attributes: {},
        classList: {add() {}, remove() {}, toggle() {}},
        append(...children) { this.children.push(...children); }, replaceChildren(...children) { this.children = children; },
        setAttribute(key, value) { this.attributes[key] = value; },
        addEventListener(event, handler) { this.handlers[event] = handler; }};
}
function getNode(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id); }
getNode('workspace-config').textContent = JSON.stringify({token: 'fixture', username: 'Alice', filters: {color:'white'}, concepts:fixture.catalog});
const context = vm.createContext({console, AbortController, URLSearchParams, setTimeout, clearTimeout, fixture,
    document: {getElementById:getNode, createElement:node, createElementNS:(ns, tag) => node(tag), querySelectorAll:()=>[]},
    sessionStorage: {setItem() {}, getItem() { return null; }}});
const run = source => vm.runInContext(source, context);
run(fs.readFileSync('static/js/workspace.js', 'utf8').split('// Event wiring:')[0]);
run(fs.readFileSync('static/js/relationships.js', 'utf8'));
run(fs.readFileSync('static/js/insight_patterns.js', 'utf8'));
run(fs.readFileSync('static/js/concepts.js', 'utf8'));
run(fs.readFileSync('static/js/strategy.js', 'utf8'));
run(fs.readFileSync('static/js/insights.js', 'utf8'));
run(`let replay = null, chosenOpening = null;
    review = (id, ply) => { replay = {id, ply}; };
    chooseOpening = name => { chosenOpening = name; };
    insightData = fixture; renderInsights();`);
function descendants(root) { return [root, ...root.children.flatMap(descendants)]; }
const content = () => descendants(getNode('insight-content'));
let passed = 0;
function test(name, action) { action(); passed++; console.log('PASS', name); }
test('default view shows DNA and opening results remain selectable', () => {
    assert.equal(run('insightView'), 'patterns');
    assert.equal(run('patternMode'), 'dna');
    assert.ok(content().some(n=>n.textContent==='Your decision fingerprint'));
    run("patternMode='opening';renderInsights()");
    const opening = content().find(n => n.title === 'Select this opening');
    opening.handlers.click();
    assert.equal(typeof run('chosenOpening'), 'string');
    assert.ok(!content().some(n => n.textContent === 'Your pace in wins and losses'));
});
test('piece heatmap has 64 squares and replays a real destination example', () => {
    run("insightView = 'pieces'; renderInsights()");
    const squares = content().filter(n => n.className === 'pattern-square');
    assert.equal(squares.length, 64);
    assert.match(squares[0].title, /^a8:/);
    const target = squares.find(n => n.title.startsWith('f3:'));
    assert.equal(target.disabled, false); target.handlers.click();
    assert.ok(fixture.pending.length === 0);
    assert.ok(run('replay.id')); assert.ok(run('replay.ply') >= 0);
});
test('black orientation reverses the destination map without changing counts', () => {
    run("insightData.selected.color = 'black'; renderInsights()");
    assert.match(content().find(n => n.className === 'pattern-square').title, /^h1:/);
    run("insightData.selected.color = 'white'");
});
test('flagged destination view does not mistake activity counts for error counts', () => {
    run("heatmapMode = 'flagged'; selectedInsightPiece = 'knight'; renderInsights()");
    const squares = content().filter(n => n.className === 'pattern-square');
    assert.ok(squares.every(n => n.disabled));
});
test('switching to flags selects a piece with evidence and replays the pre-move position', () => {
    run("heatmapMode='moves'; selectedInsightPiece='knight'; renderInsights()");
    content().find(n => n.attributes['aria-label'] === 'Destination map').onchange({target:{value:'flagged'}});
    assert.equal(run('selectedInsightPiece'), 'bishop');
    const target = content().find(n => n.title?.startsWith('b5: 1 CP flags'));
    target.handlers.click();
    assert.equal(run('replay.ply'), 6);
});
test('transposition miniature and continuation use actual game plies', () => {
    run("insightView = 'positions'; renderInsights()");
    const miniature = content().find(n => n.className === 'pattern-board pattern-miniature');
    assert.equal(miniature.children.length, 64);
    miniature.handlers.click(); const before = run('replay.ply');
    const choice = content().find(n => n.className === 'pattern-link');
    choice.handlers.click(); assert.equal(run('replay.ply'), before + 1);
    assert.ok(content().some(n => /2 games · 2 first-visit paths/.test(n.textContent)));
    const pair = fixture.cohorts[0].patterns.positions.shown[0].decision_pair;
    for (const [label, visit] of [['Flagged', pair.flagged], ['Unflagged', pair.alternative]]) {
        content().find(n => n.textContent === label + ' · ' + visit.san).handlers.click();
        assert.equal(run('replay.id'), visit.game_id);
        assert.equal(run('replay.ply'), visit.ply);
    }
});
test('scatter plot has exact game outcomes and keyboard replay', () => {
    run("insightView = 'patterns'; patternMode = 'association'; relationshipX = 'rating_gap'; relationshipY = 'outcome'; renderInsights()");
    const dots = content().filter(n => n.tag === 'circle');
    assert.equal(dots.length, 2);
    assert.deepEqual(dots.map(n => Number(n.attributes.cy)).sort((a,b)=>a-b), [22, 146]);
    dots[0].handlers.keydown({key:'Enter', preventDefault(){}});
    assert.equal(run('replay.ply'), 0);
    assert.ok(content().some(n => /Spearman ρ 1.000/.test(n.textContent)));
});
test('single-point familiarity plot stays finite and discloses limited evidence', () => {
    run("relationshipX = 'familiarity'; renderInsights()");
    const dots = content().filter(n => n.tag === 'circle');
    assert.equal(dots.length, 1); assert.equal(Number(dots[0].attributes.cx), 175);
    assert.ok(content().some(n => /1 paired games/.test(n.textContent)));
});
test('decision context and coaching show real reviewed data and a position preview', () => {
    run("patternMode = 'context'; contextMetric = 'repeat'; renderInsights()");
    assert.ok(content().some(n => n.textContent === 'Flagged decisions'));
    run("insightView = 'practice'; renderInsights()");
    assert.ok(content().some(n => n.className === 'pattern-board pattern-miniature'));
    assert.ok(content().some(n => n.textContent.includes('forcing reply')));
});
test('strategy automatically requests the filtered term and replays matching plies', () => {
    run("let conceptUrl; api=url=>{conceptUrl=url; return new Promise(()=>{});}; insightView='strategy'; chosenTerms.strategy='bishop_pair'; renderInsights()");
    assert.match(run('conceptUrl'), /chapter=strategy/);
    assert.match(run('conceptUrl'), /color=white/);
    assert.equal(getNode('engine-insight-actions').hidden, true);
    run("Object.assign(conceptScan, fixture.chapter_fixture, {complete:true}); renderInsights()");
    assert.ok(content().some(n=>n.textContent.includes('2 / 2 games')));
    const board = content().find(n => n.className === 'pattern-board pattern-miniature');
    board.handlers.click(); assert.equal(run('replay.ply'), 1);
    content().find(n=>n.attributes['aria-label']==='Jump to occurrence').onchange({target:{value:'7'}});
    assert.equal(run('replay.ply'), 7);
});
test('Compare opens on observed results and explains missing reference games', () => {
    run("insightView='relationship'; comparisonKey='bishop_pair'; renderInsights()");
    assert.ok(content().some(n=>n.textContent.startsWith('How did you score')));
    assert.ok(content().some(n=>n.textContent.includes('known results in both groups')));
    content().find(n=>n.textContent==='Two variables').handlers.click();
    assert.equal(run('compareMode'),'axes');
});
test('two graph fields choose among fifteen parameters without changing shared filters', () => {
    run("insightView = 'relationship'; compareMode = 'axes'; relationshipX = 'player_rating'; relationshipY = 'rating_gap'; renderInsights()");
    const before = run('JSON.stringify(params())');
    const selectors = content().filter(n => n.tag === 'select');
    assert.equal(selectors.length, 3);
    assert.ok(selectors.slice(0,2).every(n => n.children.length === 15));
    assert.ok(content().some(n => n.attributes.class === 'relationship-fit'));
    assert.ok(content().some(n => /R² 1.000/.test(n.textContent)));
    selectors[0].onchange({target:{value:'opponent_rating'}});
    assert.equal(run('relationshipX'), 'opponent_rating');
    assert.equal(run('JSON.stringify(params())'), before);
    assert.ok(content().some(n => /X is constant/.test(n.textContent)));
    assert.ok(!content().some(n => n.attributes.class === 'relationship-fit'));
});
test('same-axis choice is explained and missing clock data does not draw fake dots', () => {
    run("relationshipX = 'length'; relationshipY = 'length'; renderInsights()");
    assert.ok(content().some(n => /Choose two different/.test(n.textContent)));
    run("relationshipX = 'move_time'; relationshipY = 'flag_rate'; renderInsights()");
    assert.ok(content().some(n => /0 paired games · 2 missing/.test(n.textContent)));
    assert.equal(content().filter(n => n.tag === 'circle').length, 0);
});
test('game-result comparison shows coefficients but no linear probability line', () => {
    run("relationshipX = 'rating_gap'; relationshipY = 'outcome'; renderInsights()");
    assert.ok(content().some(n => /Pearson r 1.000/.test(n.textContent)));
    assert.ok(!content().some(n => n.attributes.class === 'relationship-fit'));
    assert.ok(content().some(n => /no linear win-probability model/.test(n.textContent)));
});
test('longitudinal and clustering views expose coverage without extra filters',()=>{
    run("insightView='patterns';patternMode='timeline';renderInsights()");
    assert.ok(content().some(n=>n.textContent==='Your games over time'));
    assert.ok(content().some(n=>/reviewed games/.test(n.textContent)));
    run("patternMode='clusters';renderInsights()");
    assert.ok(content().some(n=>/at least four/.test(n.textContent)));
});
test('quadratic uses a curve and exposes chronological validation',()=>{
    run(`insightView='relationship';relationshipX='player_rating';relationshipY='cp_loss';relationshipModel='quadratic';
        insightData.selected.patterns.relationship.rows=Array.from({length:20},(_,i)=>({game_id:'g'+i,opponent:'Fixture',date:'2026-01-'+String(i+1).padStart(2,'0'),values:{player_rating:i,cp_loss:i*i}}));renderInsights()`);
    assert.ok(content().some(n=>n.tag==='polyline'));
    assert.ok(content().some(n=>/Mean baseline/.test(n.textContent)));
    assert.ok(content().some(n=>/Quadratic · later-game RMSE 0.000/.test(n.textContent)));
});
console.log(`${passed} visual-data interaction tests passed (DOM double, not browser layout)`);
