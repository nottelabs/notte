// Capture the wheel target's ancestors before the browser performs its default
// scroll. Keeping element references avoids mistaking DOM replacement for motion,
// and composedPath includes scroll containers inside open shadow roots.
// With `touch` (a touch page, scrolled by swipes), the touch target's ancestors too:
// a touch scrolls nothing before it moves.
(touch) => {
    const initialY = window.scrollY;
    const positions = new Map();
    const onWheel = (event) => {
        for (const node of event.composedPath()) {
            if (node instanceof Element && !positions.has(node)) {
                positions.set(node, node.scrollTop);
            }
        }
    };
    // A passive listener can run after compositor scrolling has already happened.
    // This listener never cancels the event, but must snapshot before its default action.
    window.addEventListener('wheel', onWheel, {capture: true, passive: false});
    if (touch) window.addEventListener('touchstart', onWheel, {capture: true, passive: true});
    return {
        hasScrolled: () => window.scrollY !== initialY ||
            Array.from(positions).some(([node, top]) => node.isConnected && node.scrollTop !== top),
        // where the page and the wheel target's scrollers are now: unchanged between two reads once the scroll ended
        position: () => [window.scrollY, ...Array.from(positions.keys(), (node) => node.isConnected ? node.scrollTop : null)],
        dispose: () => {
            window.removeEventListener('wheel', onWheel, true);
            if (touch) window.removeEventListener('touchstart', onWheel, true);
            positions.clear();
        },
    };
}
