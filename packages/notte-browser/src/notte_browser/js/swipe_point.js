// Where a swipe scrolls the scroll container `el` itself, in its frame's viewport: the center of the visible part of
// its box, when the element hit there is inside it and no other scroll container between the two can take the swipe
// (scroll by `delta`) first. Null when there is no such point. `rect` is the element's bounding box, to place the
// point in the page from the driver's bounding box; null for the top document's scrolling element, whose viewport is
// the page's. The scrolling element of a frame's document is not swiped (null).
(el, delta) => {
    const view = el.ownerDocument.defaultView;
    const whole = el === el.ownerDocument.scrollingElement;
    if (whole && view !== view.top) return null;
    const box = whole ? { left: 0, top: 0, right: view.innerWidth, bottom: view.innerHeight } : el.getBoundingClientRect();
    const left = Math.max(box.left, 0);
    const top = Math.max(box.top, 0);
    const right = Math.min(box.right, view.innerWidth);
    const bottom = Math.min(box.bottom, view.innerHeight);
    if (right <= left || bottom <= top) return null;
    const x = (left + right) / 2;
    const y = (top + bottom) / 2;
    let hit = el.ownerDocument.elementFromPoint(x, y);
    while (hit && hit.shadowRoot) {
        const inner = hit.shadowRoot.elementFromPoint(x, y);
        if (!inner || inner === hit) break;
        hit = inner;
    }
    const takes = (node) => {
        const style = view.getComputedStyle(node);
        if (!/^(auto|scroll|overlay)$/.test(style.overflowY)) return false;
        const max = node.scrollHeight - node.clientHeight;
        if (max <= 1) return false;
        const reversed = /^(flex|inline-flex)$/.test(style.display) && style.flexDirection === "column-reverse";
        const lower = reversed ? -max : 0;
        const upper = reversed ? 0 : max;
        return delta > 0 ? node.scrollTop < upper - 1 : node.scrollTop > lower + 1;
    };
    for (let node = hit; node; node = node.assignedSlot || node.parentElement || (node.parentNode && node.parentNode.host) || null) {
        if (node === el) {
            if (whole) return { x, y, rect: null };
            const rect = el.getBoundingClientRect();
            return { x, y, rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } };
        }
        if (takes(node)) return null;
    }
    // the element hit is not inside it: something covers it
    return null;
}
