const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = new Map();
function node(id) {
    if (!nodes.has(id)) nodes.set(id,{textContent:'',hidden:false,disabled:false,addEventListener(name,handler){this[name]=handler;},scrollIntoView(){}});
    return nodes.get(id);
}
let nextResponse, redirected = '', calls = 0, lastOptions;
const context = vm.createContext({document:{getElementById:node},AbortController,
    FormData:class {constructor(form){return new Map(Object.entries(form));}},
    sessionStorage:{getItem(){return null},setItem(){},removeItem(){}},
    window:{location:{assign(url){redirected=url}}},
    setTimeout(){return 1},clearTimeout(){},
    fetch:async(url,options)=>{calls++;lastOptions=options;if(nextResponse instanceof Error) throw nextResponse;return nextResponse;}});
vm.runInContext(fs.readFileSync('static/js/home.js','utf8'),context);
const run=code=>vm.runInContext(code,context);
const status={state:'running',stage:'Processing PGNs',username:'Alice',requested:1000,retrieved:5,processed:3,valid:2,unreadable:1,duplicates:0,archive_excluded:4,archives_done:1,archives_total:3,downloaded:9};
const response=data=>({ok:true,json:async()=>data});
(async()=>{
    run('showLoading()');
    assert.equal(node('cancel-loading').hidden, true);
    run("loadingJob='active';showLoading()");
    assert.equal(node('cancel-loading').hidden, false);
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
    nextResponse=response({job:'new-job',url:'/studio?workspace=new-job'});
    await node('analyse-form').submit({preventDefault(){},target:{username:'Alice',num_games:'200'}});
    assert.equal(redirected,'/studio?workspace=new-job');
    assert.deepEqual(JSON.parse(lastOptions.body),{username:'Alice',num_games:'200'});
    console.log('PASS username submission redirects immediately; actual counters, connection recovery, cancellation and expiration');
})().catch(error=>{console.error(error);process.exitCode=1;});
