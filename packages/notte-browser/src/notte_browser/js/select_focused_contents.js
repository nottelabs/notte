// Select all the text of the field that has the focus in the document of `el`, without a select-all shortcut (a
// phone's keyboard has none): a text field's value, or the contents of the editing host it is in. The key typed next
// replaces it. Focus inside open shadow roots is followed.
(el) => {
    let active = el.ownerDocument.activeElement;
    while (active && active.shadowRoot && active.shadowRoot.activeElement) active = active.shadowRoot.activeElement;
    if (!active) return;
    if (active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement) {
        active.select();
        return;
    }
    if (!active.isContentEditable) return;
    let host = active;
    while (host.parentElement !== null && host.parentElement.isContentEditable) host = host.parentElement;
    const selection = (host.getRootNode().getSelection ? host.getRootNode() : el.ownerDocument).getSelection();
    if (selection === null) return;
    const range = el.ownerDocument.createRange();
    range.selectNodeContents(host);
    selection.removeAllRanges();
    selection.addRange(range);
}
