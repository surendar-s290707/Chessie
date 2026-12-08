// Hand-checkable game-level examples. No browser, server or dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync('static/js/relationships.js', 'utf8'), context);
const summarize = vm.runInContext('summarizeRelationship', context);
const pairs = (x, y) => x.map((value, i) => ({x:value, y:y[i], game_id:String(i)}));
const close = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-10, `${actual} != ${expected}`);
let passed = 0;
function test(name, action) { action(); passed++; console.log('PASS', name); }
test('exact line has expected coefficients, slope and intercept', () => {
    const result = summarize(pairs([1,2,3], [3,5,7]));
    close(result.pearson, 1); close(result.spearman, 1);
    close(result.fit.slope, 2); close(result.fit.intercept, 1);
    close(result.fit.r2, 1); close(result.fit.rmse, 0);
});
test('negative relationship preserves sign', () => {
    const result = summarize(pairs([1,2,3], [7,5,3]));
    close(result.pearson, -1); close(result.spearman, -1);
    close(result.fit.slope, -2); close(result.fit.intercept, 9);
});
test('ties use average ranks', () => {
    close(summarize(pairs([1,1,2,3], [0,1,1,2])).spearman, 5/6);
});
test('noisy example matches hand-calculated residuals', () => {
    const result = summarize(pairs([1,2,3], [2,1,3]));
    close(result.pearson, .5); close(result.fit.slope, .5);
    close(result.fit.intercept, 1); close(result.fit.r2, .25);
    close(result.fit.rmse, Math.sqrt(.5));
});
test('constant X has no fitted slope or correlation', () => {
    const result = summarize(pairs([2,2,2], [1,2,3]));
    assert.equal(result.fit, null); assert.equal(result.pearson, null); assert.equal(result.spearman, null);
});
test('constant Y permits horizontal line but not correlation or R squared', () => {
    const result = summarize(pairs([1,2,3], [4,4,4]));
    close(result.fit.slope, 0); close(result.fit.intercept, 4);
    assert.equal(result.pearson, null); assert.equal(result.spearman, null); assert.equal(result.fit.r2, null);
});
test('missing and non-finite pairs are excluded rather than replaced with zero', () => {
    const result = summarize([...pairs([0,1], [0,1]), ...pairs([null,NaN,Infinity,'2',2], [1,2,3,4,undefined])]);
    assert.equal(result.n, 2); assert.equal(result.excluded, 5); close(result.pearson, 1);
    assert.equal(result.points[0].game_id, '0');
});
test('zero or one observation has no estimated relationship', () => {
    for (const points of [[], [{x:3, y:4}]]) {
        const result = summarize(points);
        assert.equal(result.fit, null); assert.equal(result.pearson, null); assert.equal(result.spearman, null);
    }
});
test('categorical results are not fitted with a linear win model', () => {
    const result = summarize(pairs([1,2,3], [0,.5,1]), false);
    close(result.pearson, 1); assert.equal(result.fit, null);
});
test('zero correlation can coexist with a deterministic nonlinear relationship', () => {
    const result = summarize(pairs([-2,-1,0,1,2], [4,1,0,1,4]));
    close(result.pearson, 0); close(result.spearman, 0); close(result.fit.r2, 0);
});
test('centering avoids cancellation at large offsets', () => {
    const result = summarize(pairs([1e9+1,1e9+2,1e9+3], [3,5,7]));
    close(result.pearson, 1); close(result.fit.slope, 2); close(result.fit.rmse, 0);
});
const polynomial=vm.runInContext('fitPolynomial',context);
const validate=vm.runInContext('validateRelationship',context);
test('quadratic recovers a U shape with zero linear correlation',()=>{
    const points=pairs([-2,-1,0,1,2],[4,1,0,1,4]);
    const curve=polynomial(points,2);
    close(curve.predict(1.5),2.25); close(summarize(points).pearson,0);
});
test('singular quadratic returns no invented curve',()=>{
    assert.equal(polynomial(pairs([1,1,2],[1,2,3]),2),null);
});
test('chronological experiment compares later games with training mean',()=>{
    const points=Array.from({length:20},(_,i)=>({x:i,y:i*i,date:`2026-01-${String(i+1).padStart(2,'0')}`}));
    const result=validate(points);
    assert.equal(result.train,14); assert.equal(result.test,6);
    close(result.models.find(m=>m.name==='Quadratic').mse,0);
    assert.ok(result.models.find(m=>m.name==='Linear').mse>0);
    const changed=points.map((p,i)=>({...p,y:i>=14?p.y+100:p.y}));
    close(validate(changed).models.find(m=>m.name==='Quadratic').mse,10000);
});
test('same-date or missing chronology cannot claim predictive validation',()=>{
    const points=Array.from({length:20},(_,i)=>({x:i,y:i,date:'2026-01-01'}));
    assert.equal(validate(points).models.length,0);
});
test('local mean handles ties, midpoint bandwidth and nonlinear data', () => {
    const fit = vm.runInContext('fitLocalMean',context);
    assert.equal(fit(pairs([1,1,1,2],[2,2,2,3])), null);
    const curve = fit(pairs([-2,-1,0,1,2],[4,1,0,1,4]));
    assert.ok(curve.predict(0) < curve.predict(2));
    close(curve.predict(-1.5), curve.predict(1.5));
    close(fit(pairs([0,0,0,0,1,2],[1,2,3,4,5,6])).predict(0), 2.5);
    const tied = fit(pairs([0,0,2,2,4],[0,0,2,2,4]));
    close(tied.predict(1), 1);
});
test('empirical WDL bands keep ties together and use actual denominators', () => {
    const bins = vm.runInContext('outcomeBands',context);
    const bands = bins(pairs([1,1,1,3,4],[1,.5,0,.5,1]));
    assert.deepEqual(Array.from(bands,b=>[b.games,b.wins,b.draws,b.losses]), [[3,1,1,1],[2,1,1,0]]);
    assert.equal(bins(pairs([3,3],[1,0])).length,0);
});
test('range medians expose a U shape even with zero correlation and keep ties together', () => {
    const ranges = vm.runInContext('relationshipRanges', context);
    const points = pairs([-1,-1,0,0,1,1],[2,4,0,0,4,2]);
    close(summarize(points).pearson, 0);
    const rows = ranges(points);
    assert.deepEqual(Array.from(rows,r=>r.median),[3,0,3]);
    assert.deepEqual(Array.from(rows,r=>r.n),[2,2,2]);
    assert.ok(rows.every(row=>points.includes(row.example)));
    assert.equal(ranges(pairs([1,1,1],[1,2,3])).length,1);
});
console.log(`${passed} relationship calculation tests passed`);
