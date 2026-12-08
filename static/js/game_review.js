'use strict';
let queuedReview = null, reviewWorker = false;
const reviewNames = {book:'Book', best:'Engine best', brilliant:'Brilliant candidate', inaccuracy:'Inaccuracy',
    mistake:'Mistake', blunder:'Blunder', unflagged:'Unflagged', forced:'Forced', allows_mate:'Allows mate',
    loses_mate:'Loses mate', mate_continues:'Mate continues', mate_line_changed:'Mate line changed', search_inconsistent:'Uncertain search'};
function decorateReviewMove(move, evidence) {
    if (!evidence) return;
    const tag = ['blunder','mistake','inaccuracy','allows_mate','loses_mate','brilliant','best','book'].find(t => evidence.tags.includes(t));
    if (tag) {
        const mark = element('small', {blunder:'??',mistake:'?',inaccuracy:'?!',brilliant:'‼',best:'★',book:'Bk',allows_mate:'#?',loses_mate:'#?'}[tag]);
        mark.className = 'move-quality tag-' + tag;
        move.append(mark);
    }
    move.title = evidence.tags.map(t => reviewNames[t]).join(' · ');
}
function renderReviewQuality() {
    const g = reviewedGame;
    $id('review-quality').hidden = !g?.quality;
    if (!g?.quality) return;
    const done = g.quality.complete.player && g.quality.complete.opponent;
    const running = queuedReview === g && !done;
    const analysed = Object.values(g.quality.moves).filter(move => move.engine).length;
    $id('quality-status').textContent = g.qualityError || (done ? 'Quick review complete' : running ? 'Reviewing moves · ' + analysed + '/' + g.originalMoves.length : 'Quick review paused');
    const control = $id('quality-control');
    control.hidden = done; control.textContent = running ? 'Pause' : g.restartSide ? 'Restart this side' : 'Resume';
    control.onclick = running ? () => { queuedReview = null; renderReviewQuality(); } : startMoveReview;
    const original = line.slice(0,cursor).every((san,i) => san === g.originalMoves[i]);
    const row = original && g.quality.moves[cursor];
    $id('quality-detail').textContent = row ? [row.tags.map(t => reviewNames[t]).join(' · '),row.engine,
        row.best && 'First choice ' + row.best, Number.isFinite(row.cp_loss) && row.cp_loss + ' cp loss'].filter(Boolean).join(' · ') :
        !original ? 'Exploring an alternative line' : cursor ? 'No saved evaluation for this move yet.' : g.opening_evidence ? g.opening + ' · ' + g.opening_evidence.method + ' at ply ' + g.opening_evidence.match_depth : 'Select a move to inspect it.';
    $id('quality-detail').title = (g.opening_evidence?.alternatives || []).join(' / ');
    const d = g.departure, jump = $id('personal-departure');
    jump.hidden = !d || !g.originalMoves.every((san,i) => line[i] === san);
    if (d) {
        jump.textContent = d.played + ' was new here · ' + d.usual + ' in ' + d.usual_games + '/' + d.games + ' earlier selected games';
        jump.onclick = () => navigate(d.ply);
    }
}
async function startMoveReview() {
    if (!reviewedGame?.quality) return;
    queuedReview = reviewedGame; delete queuedReview.qualityError;
    renderReviewQuality();
    if (reviewWorker) return;
    reviewWorker = true;
    try {
        while (queuedReview && queuedReview === reviewedGame) {
            const target = queuedReview;
            const side = ['player','opponent'].find(key => !target.quality.complete[key]);
            if (!side) break;
            try {
                const response = await api('/insights/analyse', {method:'POST', headers:{'Content-Type':'application/json'},
                    body:JSON.stringify(params({game_id:target.id, review_side:side, restart:target.restartSide === side}))});
                target.quality = response.quality; delete target.restartSide;
                if (target === reviewedGame) { renderMoveLine(); rememberWorkspace(); }
            } catch (error) {
                target.qualityError = error.message;
                if (error.code === 'engine_changed') target.restartSide = side;
                if (target === queuedReview) break;
            }
        }
    } finally {
        queuedReview = null; reviewWorker = false; renderReviewQuality();
    }
}
