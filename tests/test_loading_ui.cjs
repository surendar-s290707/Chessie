const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node(id) {
    if (!nodes.has(id)) nodes.set(id,{textContent:'',hidden:false,disabled:false,addEventListener(){},scrollIntoView(){}});
    return nodes.get(id);
}
let nextResponse, redirected = '', calls = 0;
const context = vm.createContext({document:{getElementById:node},AbortController,
    sessionStorage:{getItem(){return null},setItem(){},removeItem(){}},
    window:{location:{assign(url){redirected=url}}},
    setTimeout(){return 1},clearTimeout(){},
    fetch:async()=>{calls++;if(nextResponse instanceof Error) throw nextResponse;return nextResponse;}});
vm.runInContext(fs.readFileSync('static/js/home.js','utf8'),context);
const run=code=>vm.runInContext(code,context);
const status={state:'running',stage:'Processing PGNs',username:'Alice',requested:1000,retrieved:5,processed:3,valid:2,unreadable:1,duplicates:0,archive_excluded:4,archives_done:1,archives_total:3,downloaded:9};
const response=data=>({ok:true,json:async()=>data});
(async()=>{
    nextResponse=response(status);run("loadingJob='test'");await run('pollLoading()');
    assert.equal(node('count-retrieved').textContent,5);
    assert.equal(node('count-processed').textContent,3);
    assert.equal(node('count-valid').textContent,2);
    assert.equal(node('processing-progress').value,3);
    assert.equal(node('processing-progress').max,5);
    nextResponse=new Error('offline');await run('pollLoading()');
    assert.equal(node('count-processed').textContent,3); // no fabricated timer increments
    assert.equal(node('resume-loading').hidden,false);
    assert.equal(run('loadingJob'),'test');
    nextResponse=response({...status,state:'done',url:'/studio?workspace=test'});await run('pollLoading()');
    assert.equal(redirected,'/studio?workspace=test');assert.equal(run('loadingJob'),'');
    redirected='';run("loadingJob='cancel';cancelling=true");await run('pollLoading()');
    assert.equal(redirected,'');assert.equal(run('loadingJob'),'');
    run("loadingJob='expired'");nextResponse={ok:false,status:404,json:async()=>({error:'Session expired'})};await run('pollLoading()');
    assert.equal(run('loadingJob'),'');assert.equal(node('analyse-button').disabled,false);
    assert.equal(node('resume-loading').hidden,true);
    console.log('PASS actual progress counters, interrupted connection, recovery, completion, cancellation and expiration');
})().catch(error=>{console.error(error);process.exitCode=1;});
