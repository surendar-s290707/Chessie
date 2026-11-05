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
const context = vm.createContext({document: {getElementById: node}, fetch: (url, options) =>
    new Promise(resolve => pending.push({fen: JSON.parse(options.body).fen, resolve}))});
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
    console.log('PASS evaluation coalescing, stale responses, cache, signed scores, mate and unavailable state');
})().catch(error=>{console.error(error);process.exitCode=1;});
