const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node(id) {
    if (!nodes.has(id)) nodes.set(id, {textContent: '', style: {}, classList: {add(){},remove(){}}, setAttribute(){}});
    return nodes.get(id);
}
node('workspace-config').textContent = '{"token":"test"}';
const pending = [];
const timers = new Map(); let timerId = 0;
const context = vm.createContext({AbortController,
    setTimeout(fn){timers.set(++timerId,fn);return timerId;},clearTimeout(id){timers.delete(id);},
    document: {getElementById: node}, fetch: (url, options) => new Promise((resolve,reject) => {
        pending.push({fen: JSON.parse(options.body).fen, resolve});
        options.signal.addEventListener('abort',()=>{const error=new Error('timeout');error.name='AbortError';reject(error);});
    })});
vm.runInContext(fs.readFileSync('static/js/evaluation.js','utf8'), context);
const run = code => vm.runInContext(code, context);
const tick = () => new Promise(resolve => setImmediate(resolve));
const answer = (cp, mate = null, mate_winner = null) => ({ok:true, json:async()=>({cp,mate,mate_winner,pv:['e4'],engine:'Test',depth:12,depth_limit:18,seconds:.25})});
(async()=>{
    run("updateEvaluation('A'); updateEvaluation('A'); updateEvaluation('B'); updateEvaluation('C')");
    assert.equal(pending.length,1);
    pending[0].resolve(answer(500)); await tick();
    assert.equal(node('eval-number').textContent, '—');
    assert.equal(pending.length,2); assert.equal(pending[1].fen,'C');
    pending[1].resolve(answer(-125)); await tick();
    assert.equal(node('eval-number').textContent, '−1.25');
    run("updateEvaluation('A')"); assert.equal(node('eval-number').textContent,'+5.00');
    assert.equal(pending.length,2);
    run("updateEvaluation('mate')"); pending[2].resolve(answer(null,-3,'black')); await tick();
    assert.equal(node('eval-number').textContent,'−M3'); assert.equal(node('eval-white').style.height,'0%');
    run("updateEvaluation('error')"); pending[3].resolve({ok:false,json:async()=>({error:'Unavailable'})}); await tick();
    assert.equal(node('eval-number').textContent,'—'); assert.equal(node('engine-status').textContent,'Unavailable');
    run("updateEvaluation('stalled')");
    [...timers.values()][0](); await tick();
    assert.match(node('engine-status').textContent,/timed out/);
    assert.equal(run('evaluationRunning'),false);
    run("updateEvaluation('fresh')");pending[5].resolve(answer(null,0,'white'));await tick();
    assert.equal(node('eval-number').textContent,'+M0');
    console.log('PASS evaluation coalescing, stale responses, cache, signed mate scores, timeout recovery and unavailable state');
})().catch(error=>{console.error(error);process.exitCode=1;});
