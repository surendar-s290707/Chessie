// No browser/test framework dependency. Run the actual client functions in a
// small DOM/board double; Python and browser checks cover real chess legality.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('static/js/workspace.js', 'utf8').split('// Event wiring:')[0];
const nodes = new Map();
function node() {
    return {children: [], textContent: '', hidden: false, className: '', style: {}, dataset: {},
        classList: {add() {}, remove() {}, toggle() {}},
        append(...items) { this.children.push(...items); }, replaceChildren(...items) { this.children = items; },
        setAttribute(key, value) { this[key] = value; }, addEventListener() {}, scrollIntoView() {}, showModal() { this.open = true; }};
}
function getNode(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id); }
getNode('workspace-config').textContent = JSON.stringify({token: 'test', username: 'Alice', filters: {}});
class ChessDouble {
    constructor(fen = 'start') { this.start = fen; this.stack = []; }
    turn() { return this.stack.length % 2 ? 'b' : 'w'; }
    fen() { return this.start + ':' + this.stack.map(move => move.san).join(' '); }
    moves() { return [{from: 'e2', to: 'e4'}, {from: 'e7', to: 'e5'}, {from: 'a7', to: 'a8', promotion: 'q'}]; }
    move(move) {
        const san = typeof move === 'string' ? move : move.promotion ? 'a8=' + move.promotion.toUpperCase() : move.from === 'e2' ? 'e4' : 'e5';
        const result = {san, from: move.from || 'g1', to: move.to || 'f3'}; this.stack.push(result); return result;
    }
    history(options) { return options?.verbose ? this.stack : this.stack.map(move => move.san); }
}
const context = vm.createContext({console, Chess: ChessDouble, AbortController, URLSearchParams,
    document: {getElementById: getNode, createElement: node, createTextNode: text => ({textContent: text}), querySelectorAll: () => [], querySelector: () => node()},
    sessionStorage: {setItem() {}, getItem() { return null; }}});
vm.runInContext(source, context);
const run = code => vm.runInContext(code, context);
run(`
let draws = 0, requests = 0, orientation = 'white';
board = {position() { draws++; }, orientation(value) { if(value) orientation = value; return orientation; }};
updatePosition = async () => { requests++; };
function setup() {
 game = new Chess(); initialFen = null; line = []; cursor = 0; dropPending = false;
 pendingPromotion = null; collectionPending = false; draws = requests = 0;
 reviewedGame = explorerSnapshot = null; orientation = 'white';
}
setup();
`);
let passed = 0;
function test(name, action) { action(); passed++; console.log('PASS', name); }
(async () => {
    test('one drag commits once, without redrawing inside the vendor callback', () => {
        run("handleDrop('e2', 'e4')");
        assert.equal(run('line.join(" ")'), 'e4'); assert.equal(run('cursor'), 1);
        assert.equal(run('requests'), 1); assert.equal(run('draws'), 0);
        assert.equal(run("handleDrop('e2', 'e4')"), 'snapback');
        assert.equal(run('line.length'), 1); assert.equal(run('requests'), 1);
        run('handleSnapEnd()');
        assert.equal(run('draws'), 1); assert.equal(run('requests'), 1);
    });
    test('tree moves update the same board state and history', () => {
        run("setup(); play('Nf3')");
        assert.equal(run('cursor'), 1); assert.equal(run('line[0]'), 'Nf3');
        assert.equal(run('requests'), 1); assert.equal(run('draws'), 1);
        assert.equal(getNode('line').children.length, 1);
    });
    test('keyboard and on-screen navigation share cursor, history and requests', () => {
        run("setup(); play('e4'); play('e5');");
        run("handleKeyboard({key:'ArrowLeft',target:{closest:()=>null},preventDefault(){}})");
        assert.equal(run('cursor'), 1); assert.equal(run('game.history().join(" ")'), 'e4');
        run('navigate(cursor + 1)'); assert.equal(run('cursor'), 2);
        run("handleKeyboard({key:'Home',target:{closest:()=>null},preventDefault(){}})");
        assert.equal(run('cursor'), 0);
        run("handleKeyboard({key:'End',target:{closest:()=>null},preventDefault(){}})");
        assert.equal(run('cursor'), 2); assert.equal(run('requests'), 6);
        run('navigate(2)'); assert.equal(run('requests'), 6); // no-op is not a move
    });
    test('typing and pending drop do not navigate the board', () => {
        run("handleKeyboard({key:'Home',target:{closest:()=>({})},preventDefault(){}})");
        assert.equal(run('cursor'), 2);
        run('dropPending = true; navigate(0)'); assert.equal(run('cursor'), 2);
        run('dropPending = false');
    });
    test('promotion waits for the snapback and does not commit early', () => {
        run('setup()'); assert.equal(run("handleDrop('a7','a8')"), 'snapback');
        assert.equal(run('cursor'), 0); assert.equal(run('requests'), 0);
        run('handleSnapbackEnd()'); assert.equal(getNode('promotion').open, true);
        assert.equal(run('requests'), 0);
        run("pendingPromotion = null; play({from:'a7',to:'a8',promotion:'n'})");
        assert.equal(run('line[0]'), 'a8=N'); assert.equal(run('requests'), 1);
    });
    run(`setup(); play('e4'); api = async () => ({initial_fen:'start', moves:['d4','d5'], game:{id:'black-game',color:'black',players:{white:{username:'Bob',rating:1400},black:{username:'Alice',rating:1200}}}});`);
    await run("review('black-game')");
    test('review loads the record, orients to the analysed player and renders identities', () => {
        assert.equal(run('orientation'), 'black'); assert.equal(run('line.join(" ")'), 'd4 d5');
        const labels = getNode('players').children.map(child => child.textContent).join(' ');
        assert.match(labels, /Bob \(1400\)/); assert.match(labels, /Alice \(1200\).*you/);
    });
    test('return to explorer restores its earlier position and orientation', () => {
        run('returnToExplorer()'); assert.equal(run('orientation'), 'white');
        assert.equal(run('line.join(" ")'), 'e4'); assert.equal(run('cursor'), 1);
        assert.equal(run('reviewedGame'), null);
    });
    test('alternative paths keep the opening selection and use the shared navigation', () => {
        run("opening = 'Four Knights'; reviewedGame = {id:'old-review'}; usePath({initial_fen:'start',moves:['Nf3','Nf6']})");
        assert.equal(run('opening'), 'Four Knights'); assert.equal(run('cursor'), 2);
        assert.equal(run('game.history().join(" ")'), 'Nf3 Nf6');
        assert.equal(run('reviewedGame'), null);
    });
    test('perspective uses the shared color filter and one collection refresh', () => {
        getNode('filters').elements = {color: {value: 'all'}};
        context.history = {replaceState(){}};
        run("let summaries = 0; loadSummary = () => {summaries++;}; filters = {color:'all'}; setPerspective('black')");
        assert.equal(run('filters.color'), 'black');
        assert.equal(getNode('filters').elements.color.value, 'black');
        assert.equal(getNode('tree-perspective').value, 'black');
        assert.equal(run('summaries'), 1);
        run("collectionPending = true; setPerspective('white')");
        assert.equal(run('filters.color'), 'black');
        assert.equal(run('summaries'), 1);
    });
    console.log(`${passed} JavaScript regression tests passed`);
})().catch(error => { console.error(error); process.exitCode = 1; });
