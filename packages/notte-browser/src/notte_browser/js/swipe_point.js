// Where a swipe can scroll the scroll container `el` itself, in its frame's viewport: the points of the visible part
// of its box (the center first, then a grid around it, starting on the side the finger moves away from) where the
// element hit is inside it and no other scroll container between the two can take the swipe (scroll by `delta`)
// first, in that order. The caller picks the first that leaves the finger room in the page and checks the frames
// above the element's. None for the scrolling element of a frame's document, which is not swiped (empty).
(el, delta) => {
    const view = el.ownerDocument.defaultView;
    const whole = el === el.ownerDocument.scrollingElement;
    if (whole && view !== view.top) return [];
    const box = whole ? { left: 0, top: 0, right: view.innerWidth, bottom: view.innerHeight } : el.getBoundingClientRect();
    const left = Math.max(box.left, 0);
    const top = Math.max(box.top, 0);
    const right = Math.min(box.right, view.innerWidth);
    const bottom = Math.min(box.bottom, view.innerHeight);
    if (right <= left || bottom <= top) return [];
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
    const swipes = (x, y) => {
        let hit = el.ownerDocument.elementFromPoint(x, y);
        while (hit && hit.shadowRoot) {
            const inner = hit.shadowRoot.elementFromPoint(x, y);
            if (!inner || inner === hit) break;
            hit = inner;
        }
        for (let node = hit; node; node = node.assignedSlot || node.parentElement || (node.parentNode && node.parentNode.host) || null) {
            if (node === el) return true;
            if (takes(node)) return false;
        }
        // the element hit is not inside it: something covers it
        return false;
    };
    const across = [0.5, 0.25, 0.75, 0.1, 0.9];
    // the finger moves up to scroll down: the points lower in the box leave it room first
    const along = delta > 0 ? [0.5, 0.75, 0.9, 0.25, 0.1] : [0.5, 0.25, 0.1, 0.75, 0.9];
    const points = [];
    for (const fy of along) {
        for (const fx of across) {
            const x = left + (right - left) * fx;
            const y = top + (bottom - top) * fy;
            if (swipes(x, y)) points.push({ x, y });
        }
    }
    return points;
}
