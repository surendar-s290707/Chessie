'use strict';

function studyCutoff(field, value) {
    if (field === 'move_time') return value.toFixed(1) + ' s';
    if (field === 'rating_gap') return value.toFixed(1) + ' rating points';
    return percentage(value);
}

function renderStudyLab(root, study) {
    const lead = study?.lead;
    root.append(element('h3', 'One habit to investigate'));
    if (!lead) {
        root.append(element('p', 'No supported comparison yet. The search needs dated wins, draws or losses on both sides of a habit, at the same colour and time control.', 'insight-empty'));
    } else {
        const messages = {
            clearer: 'The difference held up in later games.',
            tentative: 'Same direction later. The difference is still uncertain.',
            did_not_repeat: 'The earlier pattern did not repeat.',
            insufficient: 'Too few comparable later games to check this pattern.'
        };
        const [color, control] = lead.group;
        const unit = studyCutoff(lead.habit, lead.threshold);
        root.append(element('strong', messages[lead.status]),
            element('p', 'Comparing ' + lead.label + ' above and at/below ' + unit + ' · ' + color + ' · ' + insightClockLabel(control)));
        const contextBox = lead.contexts.length > 1 ? element('details') : root;
        if (contextBox !== root) {
            contextBox.append(element('summary', lead.contexts.length + ' matching conditions'));
            root.append(contextBox);
        }
        for (const c of lead.contexts) {
            if (c.field === 'queenless' && c.threshold === 0 && !c.high) {
                contextBox.append(element('p', 'At least one queen remained at every account decision.', 'muted'));
                continue;
            }
            contextBox.append(element('p', 'Within games with ' + c.label + (c.high ? ' above ' : ' at/below ') + studyCutoff(c.field, c.threshold), 'muted'));
        }
        const details = element('details');
        details.append(element('summary', 'Earlier games and selection method'));
        for (const [index, arm] of lead.earlier.entries()) {
            details.append(element('p', (index ? 'Above' : 'At/below') + ' · ' + percentage(arm.score) + ' score in ' + arm.n + ' games'));
        }
        details.append(element('p', study.tested + ' comparisons searched before ' + lead.cutoff +
            '. One was checked on later dates. Score counts a draw as half. Opponents and playing sessions can still differ.'));
        for (const [index, arm] of lead.later.entries()) {
            const line = element('div', '', 'study-arm');
            const meter = element('meter');
            meter.min = 0; meter.max = 1; meter.value = arm.score ?? 0;
            const caption = (index ? 'Above' : 'At/below') + ' · ' + percentage(arm.score) + ' later score';
            meter.setAttribute('aria-label', caption);
            line.append(element('span', caption));
            if (arm.n) line.append(meter);
            line.append(element('small', arm.wins + 'W · ' + arm.draws + 'D · ' + arm.losses + 'L'));
            if (arm.game) line.append(button('Replay game', () => review(arm.game), 'pattern-link'));
            root.append(line);
        }
        if (lead.without_last?.every(arm => arm.n)) {
            const [low, high] = lead.without_last;
            details.append(element('p', 'Excluding your final turn from the habit measurement: ' +
                percentage(high.score) + ' above (' + high.n + ' games), ' + percentage(low.score) + ' at/below (' + low.n + ').'));
        }
        details.append(element('p', 'A winning position can change which moves are available. Changing the frequency alone may achieve nothing.'));
        root.append(details);
        if (['tentative', 'clearer'].includes(lead.status)) {
            root.append(element('p', 'Practice question · ' + lead.question));
        }
    }
    const moves = element('details');
    moves.append(element('summary', 'Find a move in my games'));
    root.append(moves);
    let opened = false;
    moves.ontoggle = () => {
        if (moves.open && !opened) {
            opened = true;
            renderMoveFinder(moves);
        }
    };
}

function renderMoveFinder(root) {
    const labels = {book: 'Book move', best: 'Engine best', brilliant: 'Brilliant candidate',
        inaccuracy: 'Inaccuracy', mistake: 'Mistake', blunder: 'Blunder'};
    const kind = element('select'), order = element('select'), output = element('div');
    kind.setAttribute('aria-label', 'Move label'); order.setAttribute('aria-label', 'Date order');
    output.setAttribute('aria-live', 'polite');
    for (const [select, choices] of [[kind, labels], [order, {recent:'Newest games first', oldest:'Oldest games first'}]]) {
        for (const [value, label] of Object.entries(choices)) {
            const option = element('option', label); option.value = value; select.append(option);
        }
    }
    root.append(kind, order, output);
    let sequence = 0;
    async function load(offset) {
        const ticket = ++sequence;
        output.replaceChildren(element('p', 'Finding moves…', 'muted'));
        try {
            const query = params({kind: kind.value, order: order.value, offset, revision: collectionRevision});
            const page = await api('/insights/moves?' + new URLSearchParams(query));
            if (ticket !== sequence || !root.isConnected) return;
            const hint = kind.value === 'book' ? 'Exact prefix in the local book.' :
                kind.value === 'brilliant' ? 'Quick engine first choice, with a queen or rook traded down and immediately recaptured. The quick score stayed level or better for the mover.' :
                'From completed quick reviews or sampled decisions. Engine best means first saved line.';
            output.replaceChildren(element('p', hint, 'muted'));
            if (!page.total) {
                output.append(element('p', kind.value === 'book' ? 'No matching book moves.' : 'No matching saved moves. Use Scan decisions to review more positions.'));
                return;
            }
            output.append(element('p', (offset + 1) + '–' + (offset + page.rows.length) + ' of ' + page.total));
            for (const row of page.rows) {
                const entry = element('details');
                entry.append(element('summary', row.opponent + ' · ' + (row.date || 'Undated') + ' · ply ' + row.ply));
                const reveal = button('Reveal move', () => {
                    reveal.textContent = row.san + ' · replay';
                    review(row.game, row.ply);
                }, 'pattern-link');
                entry.append(element('small', row.evidence), button('Try position', () => review(row.game, row.ply - 1), 'pattern-link'), reveal);
                output.append(entry);
            }
            if (offset) output.append(button('Previous', () => load(Math.max(0, offset - 8))));
            if (offset + page.rows.length < page.total) output.append(button('Next', () => load(offset + 8)));
        } catch (error) {
            if (ticket === sequence && root.isConnected) output.replaceChildren(element('p', error.message), button('Retry', () => load(offset)));
        }
    }
    kind.onchange = order.onchange = () => load(0);
    load(0);
}
