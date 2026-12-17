// The dialog a site opened over the page that blocks an action on `target`, and that dialog's own dismiss controls.
//
// Blocked means: the target is inside an `inert` subtree or outside the modal `<dialog>` on top (a modal made the rest
// of the page inert), or the point at its center belongs to another element (a backdrop, the dialog itself). The dialog
// is found as `in_the_way.js` finds it: a visible open `<dialog>`, `role=dialog`, `role=alertdialog` or
// `aria-modal=true` element that does not contain the target and is over it (the element covering the target is in it,
// is a wrapper that holds it and its backdrop, or is a viewport-wide backdrop beside its modal panel), or, for an inert
// target, the modal one beside the inert part (inside the inert element's parent, where a modal that made its siblings
// inert sits). A banner or a header over the target and another dialog that happens to be shown (a chat panel, a dialog
// away from a part of the page the page itself made inert) are not dialogs that block it.
//
// Returns null when the target is not blocked that way. Otherwise an object with the dialog element, why the target
// is blocked, a label for the dialog, all its text (what a quoted name is checked against), and its dismiss controls by
// preference: `close0`, `close1`... (close, dismiss or decline controls, with `closeKinds` saying which of the two)
// and `accept` (an accept, agree or acknowledge control). Links that lead somewhere, controls that sign in, register,
// subscribe or open settings, controls that act on something of the user's ("Close account", "Cancel subscription"),
// and controls that consent to something but are not a plain accept ("Accept selected and close", "Save and close")
// are never candidates. Ancestry is followed across shadow roots (slots, then hosts).
(target) => {
    const DIALOGS = 'dialog[open], [role="dialog"], [role="alertdialog"], [aria-modal="true"]';
    const CONTROLS = 'button, [role="button"], a[href], input[type="button"], input[type="submit"], input[type="reset"]';
    const CLOSE_START = /^(close|dismiss|cancel|skip|no,? thanks|no thanks|not now|maybe later|later|decline|reject|refuse|deny)\b/;
    const CLOSE_WORD = /\b(close|dismiss)\b/;
    const DECLINE_START = /^(skip|no,? thanks|no thanks|not now|maybe later|later|decline|reject|refuse|deny)\b/;
    const CLOSE_GLYPHS = new Set(['×', '✕', '✖', '⨯', 'x', '⤫']);
    const ACCEPT = /^(accept( all)?( cookies)?|i accept|agree|i agree|yes,? i agree|got it|ok|okay|allow( all)?( cookies)?|i understand|understood)( (and|&) (close|continue))?[.!]?$/;
    // what a name goes on to after a joining word ("Close and sign in" goes on to sign in; "Close Terms and
    // Conditions" does not go on to anything that is never pressed)
    const goesOnTo = (name) => name.split(/\b(?:and|then)\b|[&+]/).slice(1).join(' ');
    // the most close and decline controls tried on one dialog
    const MAX_CLOSES = 3;
    const NEVER = /\b(sign|log ?in|login|register|subscribe|account|settings|preferences|customi[sz]e|manage|policy|terms|learn more|more info)\b/;
    // a choice that is saved or agreed to: never a close, whatever else the name says ("Accept selected and close")
    const CONSENTS = /\b(accept|agree|allow|consent|save|confirm|submit)\b/;
    // a close named for accepting ("Close (accept all cookies)", "Close (consent to all cookies)") accepts; so does a
    // decline that goes on to accepting ("Skip and accept all"), but not one that names consent ("Decline consent")
    const ACCEPTING = /\b(accept|agree|allow|consent to)\b/;
    // an operation on something of the user's, whatever verb starts its name ("Close account", "Cancel subscription")
    const OPERATION = /\b(account|subscription|membership|order|plan|booking|reservation|payment|purchase)s?\b/;

    const visible = (el) =>
        el instanceof Element &&
        el.getClientRects().length > 0 &&
        (typeof el.checkVisibility !== 'function' || el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }));
    const text = (value) => (value || '').replace(/\s+/g, ' ').trim();
    const accessibleName = (el) => {
        const labelled = el.getAttribute('aria-labelledby');
        if (labelled) {
            const parts = labelled.split(/\s+/).map((id) => text(document.getElementById(id)?.textContent)).filter(Boolean);
            if (parts.length) return parts.join(' ');
        }
        const own = text(el.getAttribute('aria-label'));
        if (own) return own;
        const inner = text(el.innerText);
        if (inner) return inner;
        const value = text(el.value);
        if (value && el.tagName === 'INPUT') return value;
        const alt = el.querySelector('img[alt], svg title, [aria-label]');
        if (alt) return text(alt.getAttribute('alt') || alt.getAttribute('aria-label') || alt.textContent);
        return text(el.title);
    };
    const normalized = (name) => name.toLowerCase().replace(/[.!…]+$/, '').trim();
    const looksLikeClose = (el) =>
        /close|dismiss/i.test(
            `${el.id} ${el.getAttribute('class') || ''} ${el.getAttribute('data-dismiss') || ''} ${el.getAttribute('data-bs-dismiss') || ''}`
        );
    const disabled = (el) => el.disabled === true || el.getAttribute('aria-disabled') === 'true';
    // a link that leads somewhere, or a control inside one: only an `<a>` with no address (`#`, `javascript:void(0)`)
    // acts as a button
    const leads = (el) => {
        const link = el.closest('a[href]');
        return link !== null && !/^(#|javascript:(void\(0\))?;?)?$/i.test((link.getAttribute('href') || '').replace(/\s+/g, ''));
    };

    // ancestry across shadow roots: a slotted element's parent is its slot, a shadow root's top element's is its host
    const parentOf = (node) => {
        if (node.assignedSlot) return node.assignedSlot;
        if (node.parentElement) return node.parentElement;
        const root = node.getRootNode();
        return root instanceof ShadowRoot ? root.host : null;
    };
    const closestUp = (el, selector) => {
        for (let node = el; node; node = parentOf(node)) if (node.matches(selector)) return node;
        return null;
    };
    const holds = (outer, el) => {
        for (let node = el; node; node = parentOf(node)) if (node === outer) return true;
        return false;
    };

    // how the target is blocked
    let reason = null;
    let covering = null;
    // a modal `<dialog>` (`showModal`) makes the rest of the page inert without the attribute
    // (none when the target is in a modal itself: which modal is on top is left to the hit test)
    const modals = [...document.querySelectorAll('dialog')].filter((el) => el.matches(':modal'));
    const nativeModal = modals.some((el) => holds(el, target)) ? null : modals.at(-1) || null;
    if (closestUp(target, '[inert]') || nativeModal) reason = 'inert';
    const box = target.getBoundingClientRect();
    if (box.width > 0 && box.height > 0) {
        const x = Math.min(Math.max(box.left + box.width / 2, 0), window.innerWidth - 1);
        const y = Math.min(Math.max(box.top + box.height / 2, 0), window.innerHeight - 1);
        const top = document.elementFromPoint(x, y);
        // the hit test of the document returns a shadow host for what is in its shadow root
        if (top && top !== target && !holds(target, top) && !holds(top, target)) {
            covering = top;
            if (reason === null) reason = 'covered';
            // a newer modal `<dialog>` over a target in an older one: the older one is inert
            const over = closestUp(covering, 'dialog');
            if (over !== null && over.matches(':modal') && !holds(over, target)) reason = 'inert';
        }
    }
    if (reason === null) return null;

    // the dialog over the target, or the modal one that made the target's part of the page inert
    const targetDialog = closestUp(target, DIALOGS);
    const blocks = (el) => el.matches(DIALOGS) && visible(el) && !holds(el, target);
    let dialog = null;
    for (let node = covering; node && dialog === null; node = parentOf(node)) {
        if (blocks(node)) dialog = node;
    }
    if (dialog === null && covering) dialog = [...covering.querySelectorAll(DIALOGS)].find(blocks) || null;
    if (dialog === null && covering && covering.parentElement) {
        // a backdrop over the whole viewport beside its modal panel, both in one overlay ("<div overlay>
        // <div backdrop/><div role=dialog aria-modal>")
        const box = covering.getBoundingClientRect();
        const backdrop = box.width >= window.innerWidth * 0.9 && box.height >= window.innerHeight * 0.9;
        if (backdrop) {
            dialog =
                [...covering.parentElement.children].find(
                    (el) => el !== covering && blocks(el) && (el.matches(':modal') || el.getAttribute('aria-modal') === 'true')
                ) || null;
        }
    }
    if (dialog === null && nativeModal !== null && visible(nativeModal)) dialog = nativeModal;
    if (dialog === null && closestUp(target, '[inert]')) {
        // a modal makes the parts of the page beside it inert: the dialog sits in the inert element's parent
        const inert = closestUp(target, '[inert]');
        const beside = inert.parentElement;
        dialog =
            [...document.querySelectorAll(DIALOGS)].find(
                (el) =>
                    blocks(el) &&
                    !holds(inert, el) &&
                    beside !== null &&
                    holds(beside, el) &&
                    (el.matches(':modal') || el.getAttribute('aria-modal') === 'true')
            ) || null;
    }
    if (dialog === null) return null;

    // the dialog's own dismiss controls
    const closesExact = [];
    const closesLoose = [];
    let accept = null;
    for (const el of dialog.querySelectorAll(CONTROLS)) {
        if (!visible(el) || disabled(el) || leads(el)) continue;
        const name = normalized(accessibleName(el));
        // a control whose name starts with closing closes ("Dismiss sign-in info." closes, whatever else it names)
        if (CLOSE_GLYPHS.has(name) || CLOSE_START.test(name)) {
            // "Close and sign in" signs in, "Close and accept all" and "Close (accept all cookies)" accept; a decline
            // stays one whatever it saves ("Decline consent", "Reject all and save"), unless it goes on to accepting
            const next = goesOnTo(name);
            const kept = DECLINE_START.test(name)
                ? !ACCEPTING.test(next)
                : !CONSENTS.test(next) && !ACCEPTING.test(name);
            if (!NEVER.test(next) && !OPERATION.test(name) && kept) closesExact.push(el);
        } else if (ACCEPT.test(name)) {
            // before the looser close match: "Accept and close" accepts
            if (accept === null) accept = el;
        } else if (NEVER.test(name) || CONSENTS.test(name) || OPERATION.test(name)) {
            // before the looser close match: "Sign in to close" signs in, "Accept selected and close" saves a choice
            continue;
        } else if (CLOSE_WORD.test(name)) {
            closesLoose.push(el);
        } else if (name === '' && el.tagName !== 'A' && looksLikeClose(el)) {
            closesLoose.push(el);
        }
    }
    const candidates = [...closesExact, ...closesLoose];
    const closes = candidates.slice(0, MAX_CLOSES);
    // a close or decline control left untried by the limit comes before accepting: then nothing is accepted
    if (candidates.length > MAX_CLOSES) accept = null;
    const label =
        text(dialog.getAttribute('aria-label')) ||
        text(dialog.querySelector('h1, h2, h3, h4, [role="heading"]')?.innerText) ||
        text(dialog.innerText).slice(0, 60);
    const describe = (el) => `<${el.tagName.toLowerCase()}${el.id ? ` id="${el.id}"` : ''} class="${el.getAttribute('class') || ''}">`;
    return {
        dialog,
        reason,
        label,
        // all the dialog's text, uncut: a label cut to a few words could still show the start of a typed value
        text: text(dialog.innerText),
        // A popover the caller opened that holds the target (a currency picker whose search box is the target) closes
        // on Escape and on a pointer press outside it, as the dialog's controls are: the dismissal then avoids both.
        // A combobox is not one: its input sits in the page (a search box wrapped in `role=combobox`).
        // A native popover (`popover="auto"`) closes the same way.
        targetInPopover:
            targetDialog !== null ||
            closestUp(target, '[role="menu"], [role="listbox"]') !== null ||
            (CSS.supports('selector(:popover-open)') && closestUp(target, ':popover-open') !== null),
        close0: closes[0] || null,
        close1: closes[1] || null,
        close2: closes[2] || null,
        closeNames: closes.map((el) => accessibleName(el) || describe(el)),
        closeKinds: closes.map((el) => (DECLINE_START.test(normalized(accessibleName(el))) ? 'decline' : 'close')),
        accept,
        acceptName: accept ? accessibleName(accept) : null,
    };
}
