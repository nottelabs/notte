// Leave a field a fill typed into as a person leaves it, then come back to it (`_finish_typing` in execution.py).
// The blur makes the browser fire the field's own `change` (when its value changed since it got the focus), `blur`
// and `focusout`, which a page that enables its submit button from them waits for. The focus then goes back to the
// field, unless a handler moved it elsewhere, so that a key pressed next (Enter to submit) still reaches it. A handler
// in a frame that moves the focus to the page around it leaves the frame's document on its body, as a plain blur
// does: only that document losing the focus tells them apart (a document without it to begin with, as a background
// tab's, cannot).
(el) => {
    if (!el.isConnected || el.getRootNode().activeElement !== el) {
        return false;
    }
    const doc = el.ownerDocument;
    const hadFocus = doc.hasFocus();
    el.blur();
    const now = doc.activeElement;
    const movedOut = hadFocus && !doc.hasFocus();
    if (el.isConnected && !movedOut && (now === null || now === doc.body || now === doc.documentElement)) {
        el.focus({ preventScroll: true });
    }
    return true;
}
