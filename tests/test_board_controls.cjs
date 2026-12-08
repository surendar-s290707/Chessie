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
    load(fen) { this.start = fen; this.stack = []; this.loaded = true; return true; }
    turn() { return this.stack.length % 2 ? 'b' : 'w'; }
    fen() { return this.loaded && !this.stack.length ? this.start : this.start + ':' + this.stack.map(move => move.san).join(' '); }
    moves() { return [{from: 'e2', to: 'e4'}, {from: 'e7', to: 'e5'}, {from: 'a7', to: 'a8', promotion: 'q'}]; }
    move(move) {
        const san = typeof move === 'string' ? move : move.promotion ? 'a8=' + move.promotion.toUpperCase() : move.from === 'e2' ? 'e4' : 'e5';
        const result = {san, from: move.from || 'g1', to: move.to || 'f3'}; this.stack.push(result); return result;
    }
    history(options) { return options?.verbose ? this.stack : this.stack.map(move => move.san); }
}
const context = vm.createContext({console, Chess: ChessDouble, AbortController, URLSearchParams, setTimeout, clearTimeout,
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
 reviewedGame = explorerSnapshot = manualSnapshot = null; orientation = 'white';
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
    run('draws = requests = 0');
    await run("review('black-game', 1)");
    test('insight replay reaches the requested ply with one board update', () => {
        assert.equal(run('cursor'), 1);
        assert.equal(run('game.history().join(" ")'), 'd4');
        assert.equal(run('orientation'), 'black');
        assert.equal(run('draws'), 1); assert.equal(run('requests'), 1);
    });
    test('alternative paths keep the opening selection and use the shared navigation', () => {
        run("opening = 'Four Knights'; reviewedGame = {id:'old-review'}; usePath({initial_fen:'start',moves:['Nf3','Nf6']})");
        assert.equal(run('opening'), 'Four Knights'); assert.equal(run('cursor'), 2);
        assert.equal(run('game.history().join(" ")'), 'Nf3 Nf6');
        assert.equal(run('reviewedGame'), null);
    });
    test('session recovery restores the reviewed game, cursor and black orientation', () => {
        let saved;
        context.sessionStorage.setItem = (key, value) => { saved = value; };
        context.sessionStorage.getItem = () => saved;
        run(`setup(); filters={}; line=['e4','e5']; cursor=1; game.move('e4');
            reviewedGame={id:'saved',color:'black',players:{white:{username:'Bob',rating:1400},black:{username:'Alice',rating:1200}}};
            board.orientation('black'); rememberWorkspace(); setup(); restoreWorkspace();`);
        assert.equal(run('line.join(" ")'),'e4 e5');
        assert.equal(run('game.history().join(" ")'),'e4');
        assert.equal(run('cursor'),1);assert.equal(run('orientation'),'black');
        assert.equal(run('reviewedGame.id'),'saved');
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
    // Optional integration run with the exact chess.js 0.10.3 already used by
    // the page. Ordinary CI remains offline and uses the state-flow double.
    if (process.env.CHESSIE_TEST_CHESS_JS) context.Chess = require(process.env.CHESSIE_TEST_CHESS_JS).Chess;
    const fenA = '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 10';
    const fenB = 'r3k2r/8/8/8/8/8/8/R3K2R b Kq - 7 12';
    context.fenA = fenA; context.fenB = fenB;
    run(`setup(); play('e4'); board.orientation('black');
        let originalFen = game.fen();
        reviewedGame={id:'saved',color:'black',players:{white:{username:'Bob',rating:1400},black:{username:'Alice',rating:1200}}};
        api=async () => ({fen:fenA});`);
    getNode('fen-input').value = fenA;
    await run('submitFen({preventDefault(){}})');
    test('FEN replaces one authoritative position and clears invented game history', () => {
        assert.equal(run('initialFen'), fenA); assert.equal(run('line.length'), 0);
        assert.equal(run('reviewedGame'), null); assert.equal(run('cursor'), 0);
        assert.equal(getNode('restore-position').hidden, false);
        assert.match(getNode('position-origin').textContent, /Manual FEN/);
        if (process.env.CHESSIE_TEST_CHESS_JS) assert.equal(run('game.fen()'), fenA);
    });
    test('restore recovers exact original review, cursor and orientation', () => {
        run('restoreOriginalPosition()');
        assert.equal(run('game.fen()'), run('originalFen')); assert.equal(run('orientation'), 'black');
        assert.equal(run('reviewedGame.id'), 'saved'); assert.equal(run('cursor'), 1);
    });
    run("api=async()=>{throw new Error('Invalid chess position.');}");
    await run('submitFen({preventDefault(){}})');
    test('invalid FEN leaves board and review intact with an inline error', () => {
        assert.equal(run('game.fen()'), run('originalFen'));
        assert.match(getNode('fen-error').textContent, /Invalid/);
    });
    run('let pendingFen=[]; api=()=>new Promise(resolve=>pendingFen.push(resolve));');
    const first = run('submitFen({preventDefault(){}})');
    const second = run('submitFen({preventDefault(){}})');
    run('pendingFen[1]({fen:fenB})'); await second;
    run('pendingFen[0]({fen:fenA})'); await first;
    test('rapid submissions cannot overwrite the latest accepted FEN', () => {
        assert.equal(run('initialFen'), fenB);
        if (process.env.CHESSIE_TEST_CHESS_JS) assert.equal(run('game.fen()'), fenB);
    });
    run('restoreOriginalPosition(); pendingFen=[];');
    const delayed = run('submitFen({preventDefault(){}})');
    run('navigate(0); pendingFen[0]({fen:fenA})'); await delayed;
    test('navigation invalidates pending FEN validation', () => {
        assert.equal(run('cursor'), 0); assert.equal(run('manualSnapshot'), null);
    });
    test('continuation is one row with percentages and hover game counts',()=>{
        run(`renderPosition({moves:[{move:'e4',games:10,wins:5,draws:2,losses:3,win_pct:50,draw_pct:20,loss_pct:30,occurrences:11}],
            insights:{turn:'white',check:false,legal_moves:20},openings:[],paths:[],games:[],results:{},colors:{},occurrences:0})`);
        const row=getNode('continuations').children[0];
        assert.equal(row.children.length,3);
        assert.equal(row.children[0].textContent,'e4');
        assert.equal(row.children[1].textContent,'10');
        assert.equal(row.children[2].children[0].textContent,'50%');
        assert.match(row.children[2].children[0].title,/win: 5/);
        assert.match(row.title,/11 occurrences/);
    });
    test('opening history steps back through family, variation and all games', () => {
        run("setup(); loadSummary = () => {}; opening = ''; openingTrail = []; chooseOpening('Family','group'); chooseOpening('Family: Variation'); goBackOpening()");
        assert.equal(run('opening'), 'Family'); assert.equal(run('openingScope'), 'group');
        run('goBackOpening()'); assert.equal(run('opening'), '');
        assert.equal(getNode('opening-back').hidden,true);
    });
    run(fs.readFileSync('static/js/game_review.js','utf8'));
    test('review labels follow recorded moves only, including after branching', () => {
        run("setup(); reviewedGame = {originalMoves:['e4','e5'],quality:{complete:{player:true,opponent:true},moves:{1:{tags:['book']},2:{tags:['blunder']}}}}; line=['e4','e5']; cursor=2; renderMoveLine()");
        assert.equal(getNode('line').children[1].title,'Blunder');
        run("line=['d4','e5']; renderMoveLine()");
        assert.equal(getNode('line').children[1].title,undefined);
        assert.match(getNode('quality-detail').textContent,/alternative line/);
    });
    const sides = [];
    context.reviewCalls = sides;
    run(`setup(); line=['e4','e5']; reviewedGame={id:'case',originalMoves:line,quality:{complete:{player:false,opponent:false},moves:{}}};
        api=async (url,opts)=>{const side=JSON.parse(opts.body).review_side; reviewCalls.push(side);
            return {quality:{complete:{player:true,opponent:side==='opponent'},moves:{}}};};`);
    await run('Promise.all([startMoveReview(),startMoveReview()])');
    test('selecting review queues each side once and leaves the board position alone', () => {
        assert.deepEqual(sides,['player','opponent']);
        assert.equal(run('cursor'),0); assert.equal(run('draws'),0);
        assert.equal(getNode('quality-control').hidden,true);
    });
    run(fs.readFileSync('static/js/database.js','utf8'));
    run("setup(); filters={color:'all'}; layout.database.visible=true; const dbRequests=[]; api=(url,opts)=>new Promise(resolve=>dbRequests.push({url,opts,resolve}));");
    const oldSearch=run("searchDatabase('rapid')");
    run("filters.color='black'; syncDatabase(); dbRequests[0].resolve({revision:collectionRevision,plan:{},rows:[]})");
    await oldSearch;
    test('an older database response cannot repopulate a changed selection',()=>{
        assert.match(getNode('database-status').textContent,/Selection changed/);
        assert.equal(run('databaseResult'),null);
    });
    console.log(`${passed} JavaScript regression tests passed`);
})().catch(error => { console.error(error); process.exitCode = 1; });
