// Clicks `el` from a script as a pointer does: the pointer and mouse events of a click at its center, in their
// order, the focus a mousedown gives, then `click()` for the click event and the element's activation (a link
// followed, a form submitted). A plain `el.click()` fires the click event alone: a widget that opens on mousedown
// or pointerdown (a select, a menu, a combobox) does not react to it.
// With `touch` (a touch page), the events of a tap: touch pointer events and touch events, then the compatibility
// mouse events a browser sends after a tap.
(el, touch) => {
    const rect = el.getBoundingClientRect();
    const x = rect.left + rect.width / 2;
    const y = rect.top + rect.height / 2;
    const init = {
        bubbles: true,
        cancelable: true,
        composed: true,
        view: window,
        clientX: x,
        clientY: y,
        screenX: x,
        screenY: y,
        button: 0,
        pointerId: 1,
        pointerType: touch ? "touch" : "mouse",
        isPrimary: true,
    };
    if (touch && typeof InputDeviceCapabilities === "function") {
        init.sourceCapabilities = new InputDeviceCapabilities({ firesTouchEvents: true });
    }
    const fire = (type, Event, buttons) => el.dispatchEvent(new Event(type, { ...init, buttons }));
    // whether the touch event was not canceled (true without touch events)
    const fireTouch = (type) => {
        if (typeof Touch !== "function" || typeof TouchEvent !== "function") return true;
        try {
            const point = new Touch({ identifier: 1, target: el, clientX: x, clientY: y, screenX: x, screenY: y });
            const touches = type === "touchstart" ? [point] : [];
            return el.dispatchEvent(
                new TouchEvent(type, {
                    bubbles: true,
                    cancelable: true,
                    composed: true,
                    view: window,
                    touches,
                    targetTouches: touches,
                    changedTouches: [point],
                }),
            );
        } catch {
            // a browser without touch events: the pointer events stand for the tap
            return true;
        }
    };
    // the default action of a mousedown: the nearest focusable element takes the focus. That is an element in
    // the Tab order (a `summary`, a control), or one with a tabindex of any value: -1 keeps it out of the Tab
    // order, not out of a click's reach
    const focus = () => {
        let node = el;
        while (node && !(node.tabIndex >= 0 || node.hasAttribute("tabindex") || node.matches("input, select, textarea, button, a[href], [contenteditable]"))) {
            node = node.parentElement;
        }
        if (node && node !== document.activeElement) node.focus({ preventScroll: true });
    };
    fire("pointerover", PointerEvent, 0);
    if (touch) {
        // a canceled pointerdown suppresses the compatibility mouse events, not the pointerup or the click; a
        // canceled touchstart or touchend suppresses both (a widget that acts on the touch prevents its click)
        const pointerdown = fire("pointerdown", PointerEvent, 1);
        const touchstart = fireTouch("touchstart");
        fire("pointerup", PointerEvent, 0);
        const touchend = fireTouch("touchend");
        if (!touchstart || !touchend) return;
        if (pointerdown) {
            fire("mouseover", MouseEvent, 0);
            fire("mousemove", MouseEvent, 0);
            if (fire("mousedown", MouseEvent, 1)) focus();
            fire("mouseup", MouseEvent, 0);
        }
        el.click();
        return;
    }
    fire("mouseover", MouseEvent, 0);
    // a canceled pointerdown suppresses the compatibility mousedown and mouseup, not the pointerup or the click
    const pointerdown = fire("pointerdown", PointerEvent, 1);
    const mousedown = pointerdown && fire("mousedown", MouseEvent, 1);
    if (mousedown) focus();
    fire("pointerup", PointerEvent, 0);
    if (pointerdown) fire("mouseup", MouseEvent, 0);
    el.click();
}
