'use strict';
// Descriptive, game-level Pearson / Spearman / ordinary least squares.
// No p-values, causal effects, confidence bands or out-of-sample predictions.
function relationshipRanks(values) {
    const order = values.map((value, index) => index).sort((a, b) => values[a] - values[b]);
    const ranks = Array(values.length);
    for (let start = 0; start < order.length;) {
        let end = start + 1;
        while (end < order.length && values[order[end]] === values[order[start]]) end++;
        for (let i = start; i < end; i++) ranks[order[i]] = (start + 1 + end) / 2;
        start = end;
    }
    return ranks;
}
function relationshipMoments(x, y) {
    const meanX = x.reduce((sum, value) => sum + value, 0) / x.length;
    const meanY = y.reduce((sum, value) => sum + value, 0) / y.length;
    let xx = 0, yy = 0, xy = 0;
    x.forEach((value, index) => {
        xx += (value - meanX) ** 2; yy += (y[index] - meanY) ** 2;
        xy += (value - meanX) * (y[index] - meanY);
    });
    return {meanX, meanY, xx, yy, xy};
}
function summarizeRelationship(points, fitAllowed = true) {
    const valid = points.filter(p => typeof p.x === 'number' && Number.isFinite(p.x) && typeof p.y === 'number' && Number.isFinite(p.y));
    const result = {points: valid, n: valid.length, excluded: points.length - valid.length, pearson: null, spearman: null, fit: null};
    if (valid.length < 2) return {...result, reason: 'At least two complete games are needed.'};
    const x = valid.map(p => p.x), y = valid.map(p => p.y);
    const raw = relationshipMoments(x, y);
    const ranked = relationshipMoments(relationshipRanks(x), relationshipRanks(y));
    const coefficient = m => m.xx && m.yy ? Math.max(-1, Math.min(1, m.xy / Math.sqrt(m.xx * m.yy))) : null;
    result.pearson = coefficient(raw); result.spearman = coefficient(ranked);
    if (!fitAllowed) return {...result, reason: 'Result categories: correlation only; no linear win-probability model.'};
    if (!raw.xx) return {...result, reason: 'X is constant; a slope cannot be estimated.'};
    const slope = raw.xy / raw.xx, intercept = raw.meanY - slope * raw.meanX;
    const squaredError = valid.reduce((sum, p) => sum + ((p.y - raw.meanY) - slope * (p.x - raw.meanX)) ** 2, 0);
    result.fit = {slope, intercept, r2: raw.yy ? Math.max(0, Math.min(1, 1 - squaredError / raw.yy)) : null,
        rmse: Math.sqrt(squaredError / valid.length)};
    result.reason = raw.yy ? 'Descriptive fit to these games, not a validated prediction.' : 'Y is constant; correlation and R² are undefined.';
    return result;
}

// Small least-squares solver for degree 1/2 only, with centered/scaled X.
function fitPolynomial(points, degree) {
    if (new Set(points.map(p => p.x)).size <= degree) return null;
    const center = points.reduce((s,p) => s+p.x,0)/points.length;
    const scale = Math.max(...points.map(p => Math.abs(p.x-center))) || 1;
    const size = degree+1, matrix = Array.from({length:size}, () => Array(size+1).fill(0));
    for (const p of points) {
        const x = (p.x-center)/scale;
        for (let i=0;i<size;i++) {
            for (let j=0;j<size;j++) matrix[i][j] += x**(i+j);
            matrix[i][size] += x**i*p.y;
        }
    }
    for (let i=0;i<size;i++) {
        let pivot=i;
        for(let j=i+1;j<size;j++) if(Math.abs(matrix[j][i])>Math.abs(matrix[pivot][i])) pivot=j;
        [matrix[i],matrix[pivot]]=[matrix[pivot],matrix[i]];
        if(Math.abs(matrix[i][i])<1e-12) return null;
        const divisor=matrix[i][i]; matrix[i]=matrix[i].map(v=>v/divisor);
        for(let j=0;j<size;j++) if(j!==i) {
            const factor=matrix[j][i]; matrix[j]=matrix[j].map((v,k)=>v-factor*matrix[i][k]);
        }
    }
    const coefficients=matrix.map(row=>row[size]);
    return {coefficients, center, scale, predict:x=>coefficients.reduce((s,c,i)=>s+c*((x-center)/scale)**i,0)};
}
// Degree-zero local regression. Two thirds of the training games determine
// bandwidth. Equal X values always receive equal weight, including ties.
function fitLocalMean(points) {
    if (points.length < 4 || new Set(points.map(p => p.x)).size < 3) return null;
    const k = Math.ceil(points.length * 2 / 3);
    return {predict(x) {
        const distances = points.map(p => Math.abs(p.x - x));
        const radius = [...distances].sort((a, b) => a - b)[k - 1];
        let sum = 0, weights = 0;
        distances.forEach((d, i) => {
            const w = radius ? Math.max(0, 1 - (d / radius) ** 3) ** 3 : Number(d === 0);
            sum += w * points[i].y;
            weights += w;
        });
        if (weights) return sum / weights;
        // All neighbours on the bandwidth boundary, e.g. a midpoint of two tied groups.
        const nearest = Math.min(...distances);
        const tied = points.filter((p, i) => distances[i] === nearest);
        return tied.reduce((total, p) => total + p.y, 0) / tied.length;
    }};
}

// Observed outcomes either side of the median; never split a group of tied Xs.
function outcomeBands(points) {
    if (points.length < 2) return [];
    const xs = points.map(p => p.x).sort((a, b) => a - b);
    const middle = (xs[Math.floor((xs.length - 1) / 2)] + xs[Math.floor(xs.length / 2)]) / 2;
    const bands = [points.filter(p => p.x <= middle), points.filter(p => p.x > middle)];
    if (bands.some(group => !group.length)) return [];
    return bands.map(group => ({
        low: Math.min(...group.map(p => p.x)), high: Math.max(...group.map(p => p.x)),
        games: group.length, wins: group.filter(p => p.y === 1).length,
        draws: group.filter(p => p.y === .5).length, losses: group.filter(p => p.y === 0).length
    }));
}
function validateRelationship(points) {
    const dated=points.filter(p=>/^\d{4}-\d{2}-\d{2}$/.test(p.date||'')).sort((a,b)=>a.date.localeCompare(b.date));
    const dates=[...new Set(dated.map(p=>p.date))];
    if(dates.length<4) return {models:[], reason:'Need at least four distinct dates for a chronological experiment.'};
    const boundary=dates[Math.floor(dates.length*.7)];
    const train=dated.filter(p=>p.date<boundary), test=dated.filter(p=>p.date>=boundary);
    if(train.length<6||test.length<3) return {models:[],reason:'Need six earlier and three later paired games. This is a fit safeguard, not statistical confidence.'};
    const average=train.reduce((s,p)=>s+p.y,0)/train.length;
    const error=predict=>test.reduce((s,p)=>s+(p.y-predict(p.x))**2,0)/test.length;
    const models=[{name:'Mean baseline',mse:error(()=>average)}];
    for(const degree of [1,2]) {
        const fit=fitPolynomial(train,degree);
        if(fit) models.push({name:degree===1?'Linear':'Quadratic',mse:error(fit.predict)});
    }
    const local = fitLocalMean(train);
    if (local) models.push({name:'Local average', mse:error(local.predict)});
    return {models, train:train.length,test:test.length,boundary,
        reason:'Later-game errors; lower is better. One split, no causal or validated win forecast.'};
}

// Describe lower, middle and upper X values without separating tied games.
// The replay represents the middle observed Y in its range, never a fitted point.
function relationshipRanges(points) {
    const ordered = [...points].sort((a,b) => a.x - b.x);
    if (ordered.length < 3) return [];
    const cut1 = ordered[Math.ceil(ordered.length / 3) - 1].x;
    const cut2 = ordered[Math.ceil(2 * ordered.length / 3) - 1].x;
    const bins = [[], [], []];
    for (const p of ordered) bins[p.x <= cut1 ? 0 : p.x <= cut2 ? 1 : 2].push(p);
    return bins.filter(group => group.length).map(group => {
        const ys = [...group].sort((a,b) => a.y - b.y);
        const middle = Math.floor(ys.length / 2);
        return {low:group[0].x, high:group[group.length-1].x, n:group.length,
            median:(ys[middle].y + ys[Math.floor((ys.length-1)/2)].y)/2, example:ys[middle]};
    });
}
