'use strict';
const homeNode = id => document.getElementById(id);
let loadingJob = '', pollTimer = null, cancelling = false, pollRunning = false;

function rememberJob() {
    try {
        if (loadingJob) sessionStorage.setItem('chessie-loading', loadingJob);
        else sessionStorage.removeItem('chessie-loading');
    } catch (error) { /* Loading still works when session storage is disabled. */ }
}
async function loadingRequest(url, options = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
        const response = await fetch(url, {...options, signal: controller.signal});
        const data = await response.json();
        if (!response.ok) { const error = new Error(data.error || 'Loading request failed.'); error.status = response.status; throw error; }
        return data;
    } finally { clearTimeout(timeout); }
}
function showLoading() {
    homeNode('loading-screen').hidden = false;
    homeNode('analyse-button').disabled = true;
    homeNode('resume-loading').hidden = true;
    homeNode('cancel-loading').hidden = !loadingJob;
    homeNode('cancel-loading').disabled = false;
    homeNode('loading-screen').scrollIntoView({block: 'center'});
}
function finishLoading() {
    loadingJob = ''; rememberJob();
    homeNode('analyse-button').disabled = false;
    homeNode('cancel-loading').hidden = true;
    homeNode('resume-loading').hidden = true;
}
function renderLoading(data) {
    homeNode('loading-stage').textContent = data.stage;
    homeNode('loading-account').textContent = `${data.username} · ${data.requested} selected-game limit`;
    for (const key of ['retrieved', 'processed', 'valid', 'unreadable', 'duplicates', 'archive_excluded']) {
        homeNode('count-' + key).textContent = data[key];
    }
    homeNode('archive-progress').textContent = data.reused ? 'Reusing this session’s loaded sample — no archive download.' :
        `${data.archives_done} archives retrieved${data.archives_total === null ? '' : ' of ' + data.archives_total} · ${data.downloaded} archive records received`;
    const progress = homeNode('processing-progress');
    progress.max = Math.max(1, data.retrieved);
    progress.value = data.processed;
    homeNode('processing-caption').textContent = `${data.processed} / ${data.retrieved} retrieved PGNs processed`;
}
async function pollLoading() {
    if (!loadingJob || pollRunning) return;
    clearTimeout(pollTimer);
    pollRunning = true;
    try {
        const data = await loadingRequest('/load/' + loadingJob);
        renderLoading(data);
        if (data.state === 'done') {
            const leave = !cancelling;
            finishLoading();
            if (leave) window.location.assign(data.url);
        } else if (data.state === 'error' || data.state === 'cancelled') {
            finishLoading();
        } else {
            if (cancelling) homeNode('loading-stage').textContent = 'Cancelling after the current request finishes…';
            pollTimer = setTimeout(pollLoading, 750);
        }
    } catch (error) {
        homeNode('loading-stage').textContent = `Progress connection interrupted. ${error.name === 'AbortError' ? 'The request timed out.' : error.message}`;
        if (error.status === 404) finishLoading();
        else {
            homeNode('resume-loading').hidden = false;
            homeNode('analyse-button').disabled = false;
        }
    } finally {
        pollRunning = false;
    }
}
homeNode('analyse-form').addEventListener('submit', async event => {
    event.preventDefault();
    if (loadingJob) { showLoading(); clearTimeout(pollTimer); pollLoading(); return; }
    cancelling = false;
    showLoading();
    homeNode('loading-stage').textContent = 'Connecting to the game loader…';
    homeNode('home-error').textContent = '';
    try {
        const data = await loadingRequest('/load', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(Object.fromEntries(new FormData(event.target)))});
        // The workspace now exists before its first batch; progress continues there.
        if (data.url) { finishLoading(); window.location.assign(data.url); }
        else { loadingJob = data.job; rememberJob(); showLoading(); pollLoading(); }
    } catch (error) {
        homeNode('loading-stage').textContent = error.name === 'AbortError' ? 'Connection timed out. Please try again.' : error.message;
        finishLoading();
    }
});
homeNode('resume-loading').onclick = () => { homeNode('resume-loading').hidden = true; pollLoading(); };
homeNode('cancel-loading').onclick = async () => {
    if (!loadingJob) return;
    cancelling = true;
    homeNode('cancel-loading').disabled = true;
    try {
        await loadingRequest('/load/' + loadingJob, {method: 'DELETE'});
        clearTimeout(pollTimer); pollLoading();
    } catch (error) {
        homeNode('loading-stage').textContent = 'Could not confirm cancellation. Resume progress to check the job.';
        homeNode('resume-loading').hidden = false;
        homeNode('cancel-loading').disabled = false;
    }
};
try { loadingJob = sessionStorage.getItem('chessie-loading') || ''; } catch (error) { /* Optional recovery. */ }
if (loadingJob) { showLoading(); pollLoading(); }
