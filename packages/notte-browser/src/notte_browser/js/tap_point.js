// Where a tap on `el` goes, in its frame's viewport: the center of the visible part of its first box in the viewport,
// once that box has held still for an animation frame and the element is what is hit there (the checks the driver
// makes before a click). A reason instead when it cannot be tapped now: "detached", "hidden", "outside", "moving" or
// "covered". `rect` is the element's bounding box, to place the point in the page from the driver's bounding box.
async (el) => {
    if (!el.isConnected) return "detached";
    const view = el.ownerDocument.defaultView;
    const visible = () => {
        let shown = false;
        for (const rect of el.getClientRects()) {
            if (rect.width <= 0 || rect.height <= 0) continue;
            shown = true;
            const left = Math.max(rect.left, 0);
            const top = Math.max(rect.top, 0);
            const right = Math.min(rect.right, view.innerWidth);
            const bottom = Math.min(rect.bottom, view.innerHeight);
            if (right > left && bottom > top) return { x: (left + right) / 2, y: (top + bottom) / 2 };
        }
        return shown ? "outside" : "hidden";
    };
    const first = visible();
    if (typeof first === "string") return first;
    // a hidden tab can hold animation frames back: the timer bounds the wait
    await new Promise((resolve) => {
        view.requestAnimationFrame(() => resolve());
        view.setTimeout(resolve, 100);
    });
    const point = visible();
    if (typeof point === "string") return point;
    if (point.x !== first.x || point.y !== first.y) return "moving";
    // what a click on the element must reach: its button or link, as for the driver's clicks
    let target = el;
    if (!target.matches("input, textarea, select") && !target.isContentEditable) {
        target = target.closest("button, [role=button], a, [role=link]") || target;
    }
    // the element hit in the innermost shadow root on the way to the target
    let root = target.getRootNode();
    const roots = [];
    while (root) {
        roots.unshift(root);
        root = root.host ? root.host.getRootNode() : null;
    }
    let hit = null;
    for (const scope of roots) {
        const found = scope.elementFromPoint(point.x, point.y);
        if (!found) break;
        hit = found;
        if (!found.shadowRoot || !roots.includes(found.shadowRoot)) break;
    }
    while (hit && hit !== target) {
        hit = hit.assignedSlot || hit.parentElement || (hit.parentNode && hit.parentNode.host) || null;
    }
    if (hit !== target) return "covered";
    const rect = el.getBoundingClientRect();
    return { x: point.x, y: point.y, rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } };
}
