'use strict';
let evaluationFen = '', evaluationRunning = false;
const evaluationCache = new Map();
const evalNode = id => document.getElementById(id);

function renderEvaluation(data) {
    const mate = data.mate !== null;
    const score = mate ? `${data.mate_winner === 'white' ? '+' : '−'}M${Math.abs(data.mate)}` :
        `${data.cp >= 0 ? '+' : '−'}${(Math.abs(data.cp) / 100).toFixed(2)}`;
    // This visual scale is bounded advantage, not a predicted win probability.
    const white = mate ? (data.mate_winner === 'white' ? 100 : 0) : 50 + 50 * Math.tanh(data.cp / 400);
    evalNode('eval-bar').classList.remove('unavailable');
    evalNode('eval-bar').classList.remove('loading');
    evalNode('eval-white').style.height = `${white}%`;
    evalNode('eval-number').textContent = score;
    evalNode('eval-bar').setAttribute('aria-label', `White perspective evaluation ${score}`);
    evalNode('engine-status').textContent = `${data.engine} · depth ${data.depth ?? '—'} · quick evaluation`;
    evalNode('engine-status').title = `White perspective · ${data.seconds}s / depth ${data.depth_limit} limit · ${data.threads ?? 1} thread · ${data.hash_mb ?? '—'} MB hash`;
    evalNode('engine-pv').textContent = data.pv.join(' ') || 'No continuation (terminal position or unavailable line).';
}
function evaluationWaiting(message, loading = false) {
    evalNode('eval-bar').classList.add('unavailable');
    evalNode('eval-bar').classList[loading ? 'add' : 'remove']('loading');
    evalNode('eval-number').textContent = '—';
    evalNode('eval-bar').setAttribute('aria-label', message);
    evalNode('engine-status').textContent = message;
    evalNode('engine-status').title = message;
    evalNode('engine-pv').textContent = '';
}
function updateEvaluation(fen, retry = false) {
    if (fen === evaluationFen && !retry) return;
    evaluationFen = fen;
    if (evaluationCache.has(fen)) { renderEvaluation(evaluationCache.get(fen)); return; }
    evaluationWaiting('Stockfish analysing…', true);
    if (!evaluationRunning) requestEvaluation();
}
async function requestEvaluation() {
    const fen = evaluationFen;
    evaluationRunning = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
        const response = await fetch('/evaluate', {method: 'POST', signal: controller.signal, headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({workspace: JSON.parse(evalNode('workspace-config').textContent).token, fen})});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Stockfish unavailable.');
        evaluationCache.set(fen, data);
        if (evaluationCache.size > 64) evaluationCache.delete(evaluationCache.keys().next().value);
        if (fen === evaluationFen) renderEvaluation(data);
    } catch (error) {
        if (fen === evaluationFen) evaluationWaiting(error.name === 'AbortError' ? 'Stockfish request timed out. Retry evaluation.' : error.message || 'Stockfish unavailable.');
    } finally {
        evaluationRunning = false;
        clearTimeout(timeout);
        // Coalesce rapid navigation into the newest position, with no delay and
        // no queue of obsolete evaluations. Never redraw from an older response.
        if (fen !== evaluationFen && !evaluationCache.has(evaluationFen)) requestEvaluation();
    }
}
document.getElementById('retry-engine').onclick = () => updateEvaluation(evaluationFen, true);
