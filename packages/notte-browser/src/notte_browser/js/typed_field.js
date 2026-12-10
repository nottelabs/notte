// What a fill left in the field it filled (`_finish_typing` in execution.py):
// - connected: the field is still in its document. A page that replaced it (a component rendering a new input) has
//   another one in its place.
// - focused: the field still has the focus. A page that moved it (a one-time code form that goes on to its next box,
//   or a frame's handler focusing the page around it: the frame's document then has its body active) or replaced the
//   field already left it, as a person would have.
// - typed: Playwright typed the text into it as inserted text, without key events: a textarea or an input of a type
//   it types into. The types it sets the value of (date, time, color, range, ...) already got `input` and `change`
//   from it, and a contenteditable host has no `change`.
// - suggests: the field shows suggestions to pick from (an ARIA combobox or autocomplete, a popup it opens, a
//   datalist): leaving it would close the list the next action picks from.
(el) => {
    const TYPED = new Set(["text", "search", "email", "url", "tel", "password", "number"]);
    const typed = el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && TYPED.has(el.type));
    const focused = el.isConnected && el.getRootNode().activeElement === el;
    const attribute = (name) => (el.getAttribute(name) || "").trim().toLowerCase();
    const popup = attribute("aria-haspopup");
    const autocomplete = attribute("aria-autocomplete");
    const suggests =
        attribute("role") === "combobox" ||
        (popup !== "" && popup !== "false") ||
        (autocomplete !== "" && autocomplete !== "none") ||
        el.hasAttribute("aria-expanded") ||
        el.hasAttribute("list") ||
        // the ARIA 1.1 pattern: a combobox that holds the text field
        (el.parentElement !== null && el.parentElement.closest('[role="combobox" i]') !== null);
    return { connected: el.isConnected, focused, typed, suggests };
}
