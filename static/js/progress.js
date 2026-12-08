'use strict';
let progressTimer = null, progressRunning = false, latestLoading = null;
let progressGeneration = 0;

async function progressRequest(method = 'GET', values = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
        const response = await fetch('/load/' + config.token, {
            method, signal: controller.signal,
            ...(method === 'POST' ? {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(values)} : {})
        });
        const data = await response.json();
        if (!response.ok) { const error = new Error(data.error || 'Loading request failed.'); error.status = response.status; throw error; }
        return data;
    } finally { clearTimeout(timeout); }
}

function renderProgress(data) {
    latestLoading = data;
    $id('load-stage').textContent = data.stage;
    $id('load-count').textContent = `${data.valid} / ${data.requested} games`;
    $id('load-progress').max = Math.max(1, data.requested);
    $id('load-progress').value = data.valid;
    $id('load-details').textContent = `${data.retrieved} retrieved · ${data.processed} processed · ${data.valid} valid · ${data.unreadable} unreadable · ${data.duplicates} duplicates · ${data.archive_excluded} other exclusions · ${data.filter_excluded || 0} outside search criteria. ${Math.max(0, data.requested - data.valid)} requested games remaining${data.exhausted ? ' — available archives exhausted' : ''}.`;
    const search = Object.entries(data.search_filters || {}).filter(([key,value]) =>
        !['sort','num_games'].includes(key) && value && value !== 'all').map(([key,value]) => key.replace('_',' ') + ' ' + value);
    if (search.length) $id('load-details').textContent += ' Archive search: ' + search.join(' · ') + '. Studio filters narrow these games.';
    $id('load-error').textContent = data.state === 'error' ? data.stage : '';
    $id('pause-workspace-load').hidden = data.state !== 'running';
    $id('resume-workspace-load').hidden = !['paused', 'error'].includes(data.state);
    $id('more-workspace-games').hidden = data.state === 'running' || data.exhausted || Number(filters.num_games) <= data.requested;
}

async function pollWorkspaceProgress() {
    if (progressRunning) return;
    clearTimeout(progressTimer);
    progressRunning = true;
    const generation = progressGeneration;
    try {
        const data = await progressRequest();
        if (generation !== progressGeneration) return;
        renderProgress(data);
        // Collection refreshes never reset the board or lock out a user's moves.
        if (!collectionPending && data.revision > collectionRevision) await loadSummary(true);
        if (data.state === 'running' || data.revision > collectionRevision) {
            progressTimer = setTimeout(pollWorkspaceProgress, 1000);
        }
    } catch (error) {
        if (generation !== progressGeneration) return;
        $id('load-error').textContent = error.name === 'AbortError' ? 'Progress request timed out. Loaded games remain available.' : error.message;
        $id('load-stage').textContent = error.status === 404 ? 'Workspace expired or unavailable' : 'Progress connection interrupted';
        $id('resume-workspace-load').hidden = error.status === 404;
    } finally { progressRunning = false; }
}

async function controlLoading(method, values = {}) {
    const generation = ++progressGeneration;
    $id('load-error').textContent = '';
    try {
        const data = await progressRequest(method, values);
        if (generation !== progressGeneration) return;
        renderProgress(data);
        clearTimeout(progressTimer);
        // A currently running poll will schedule its successor.
        if (progressRunning) progressTimer = setTimeout(pollWorkspaceProgress, 1000);
        else pollWorkspaceProgress();
    } catch (error) { if (generation === progressGeneration) $id('load-error').textContent = error.message; }
}

$id('pause-workspace-load').onclick = () => controlLoading('DELETE');
$id('resume-workspace-load').onclick = () => controlLoading('POST');
$id('more-workspace-games').onclick = () => controlLoading('POST', {num_games: Number(filters.num_games)});
$id('filters').addEventListener('submit', () => {
    if (latestLoading) renderProgress(latestLoading);
});
pollWorkspaceProgress();
