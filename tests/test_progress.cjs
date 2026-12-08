// Run the real polling and collection-refresh functions without browser dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node(id) {
    if (!nodes.has(id)) nodes.set(id, {textContent:'',hidden:false,addEventListener(){}});
    return nodes.get(id);
}
let refreshed = 0, next, requests = [], timer;
const state = {state:'running',stage:'Loading additional games',valid:50,requested:100,
    retrieved:52,processed:52,unreadable:1,duplicates:1,archive_excluded:2,revision:1};
const context = vm.createContext({AbortController,config:{token:'test'},filters:{num_games:100},
    $id:node,collectionPending:false,collectionRevision:0,
    setTimeout(fn){timer=fn;return 1;},clearTimeout(){},
    fetch:async(url,options)=>{requests.push(options);if(next instanceof Error) throw next;return {ok:true,json:async()=>next};},
    loadSummary:async(background)=>{assert.equal(background,true);refreshed++;context.collectionRevision=next.revision;}
});
const source = fs.readFileSync('static/js/progress.js','utf8');
vm.runInContext(source.slice(0,source.lastIndexOf('pollWorkspaceProgress();')),context);
const run=code=>vm.runInContext(code,context);
(async()=>{
    next=state;await run('pollWorkspaceProgress()');
    assert.equal(node('load-progress').value,50);
    assert.equal(node('load-progress').max,100);
    assert.match(node('load-details').textContent,/52 processed.*1 unreadable.*1 duplicates/);
    assert.equal(refreshed,1);
    await run('pollWorkspaceProgress()');assert.equal(refreshed,1); // unchanged revision
    context.collectionPending=true;next={...state,revision:2,valid:75};
    await run('pollWorkspaceProgress()');assert.equal(refreshed,1); // no conflict with filter request
    context.collectionPending=false;await run('pollWorkspaceProgress()');assert.equal(refreshed,2);
    next=new Error('offline');await run('pollWorkspaceProgress()');
    assert.equal(node('load-progress').value,75);assert.equal(node('resume-workspace-load').hidden,false);
    next={...state,state:'error',stage:'Timeout; loaded games are safe',revision:2};
    await run('pollWorkspaceProgress()');assert.equal(node('pause-workspace-load').hidden,true);
    assert.equal(node('resume-workspace-load').hidden,false);
    next={...state,state:'done',valid:100,revision:3};
    await run('pollWorkspaceProgress()');assert.equal(node('resume-workspace-load').hidden,true);
    console.log('PASS progressive counters, revision refresh, filter coordination, failures and completion');

    // A background summary must preserve a black-oriented review while rejecting old responses.
    const workspaceSource=fs.readFileSync('static/js/workspace.js','utf8').split('// Event wiring:')[0];
    node('workspace-config').textContent=JSON.stringify({token:'test',filters:{color:'black'},username:'Alice'});
    const pending=[];
    const boardContext=vm.createContext({URLSearchParams,document:{getElementById:node},sessionStorage:{setItem(){}}});
    vm.runInContext(workspaceSource,boardContext);
    boardContext.fetchSummary=()=>new Promise(resolve=>pending.push(resolve));
    const boardRun=code=>vm.runInContext(code,boardContext);
    boardRun(`api=fetchSummary; renderReport=()=>{}; updateOpeningSelection=()=>{}; filterCaption=()=>{};
        updatePosition=async()=>{}; rememberWorkspace=()=>{};
        reviewedGame={id:'review'}; line=['e4','e5']; cursor=1; opening='Four Knights';
        board={orientation:()=> 'black'};`);
    const a=boardRun('loadSummary(true)');
    assert.equal(boardRun('collectionPending'),false);
    const b=boardRun('loadSummary(true)');
    pending[1]({revision:2,opening:'Four Knights',games:[],fetched:100,skipped:0});await b;
    pending[0]({revision:1,opening:'',games:[],fetched:50,skipped:0});await a;
    assert.equal(boardRun('collectionRevision'),2);
    assert.equal(boardRun('reviewedGame.id'),'review');
    assert.equal(boardRun('cursor'),1);assert.equal(boardRun('line.join(" ")'),'e4 e5');
    assert.equal(boardRun('opening'),'Four Knights');assert.equal(boardRun('filters.color'),'black');
    assert.equal(boardRun('board.orientation()'),'black');
    console.log('PASS background refresh preserves review, board, perspective and opening; stale responses ignored');
})().catch(error=>{console.error(error);process.exitCode=1;});
