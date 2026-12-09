// Leave a field a fill typed into as a person leaves it, then come back to it (`_finish_typing` in execution.py).
// The blur makes the browser fire the field's own `change` (when its value changed since it got the focus), `blur`
// and `focusout`, which a page that enables its submit button from them waits for. The focus then goes back to the
// field, unless a handler moved it elsewhere, so that a key pressed next (Enter to submit) still reaches it.
(el) => {
    if (!el.isConnected || el.getRootNode().activeElement !== el) {
        return false;
    }
    el.blur();
    const doc = el.ownerDocument;
    const now = doc.activeElement;
    if (el.isConnected && (now === null || now === doc.body || now === doc.documentElement)) {
        el.focus({ preventScroll: true });
    }
    return true;
}
