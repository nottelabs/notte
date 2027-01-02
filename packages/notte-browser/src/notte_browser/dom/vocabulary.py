"""The words HTML and ARIA give an element's tag name, `type` and `role`.

The page description and the selectors an observation returns say what an element is with them, and a vault secret
the page echoes there is masked (`notte_browser.action_space`): a value from these lists is what the element is, not
a secret the page copied, and is left as it is even when a secret happens to read the same (a password `button`).
"""

# the elements of HTML, SVG and MathML (lowercase, as the DOM script gives tag names)
HTML_TAG_NAMES: frozenset[str] = frozenset(
    """
    a abbr acronym address area article aside audio b base bdi bdo big blink blockquote body br button canvas caption
    center cite code col colgroup data datalist dd del details dfn dialog dir div dl dt em embed fieldset figcaption
    figure font footer form frame frameset h1 h2 h3 h4 h5 h6 head header hgroup hr html i iframe img input ins kbd
    label legend li link main map mark marquee menu menuitem meta meter nav nobr noembed noframes noscript object ol
    optgroup option output p param picture plaintext portal pre progress q rb rp rt rtc ruby s samp script search
    section select selectedcontent slot small source span strike strong style sub summary sup table tbody td template
    textarea tfoot th thead time title tr track tt u ul var video wbr xmp
    svg animate animatemotion animatetransform circle clippath defs desc ellipse feblend fecolormatrix
    fecomponenttransfer fecomposite feconvolvematrix fediffuselighting fedisplacementmap fedistantlight fedropshadow
    feflood fefunca fefuncb fefuncg fefuncr fegaussianblur feimage femerge femergenode femorphology feoffset
    fepointlight fespecularlighting fespotlight fetile feturbulence filter foreignobject g image line lineargradient
    marker mask metadata mpath path pattern polygon polyline radialgradient rect set stop switch symbol text textpath
    tspan use view
    math annotation maction menclose merror mfrac mi mmultiscripts mn mo mover mpadded mphantom mprescripts mroot
    mrow ms mspace msqrt mstyle msub msubsup msup mtable mtd mtext mtr munder munderover semantics
    """.split()
)

# the `type` of an `<input>`, a `<button>`, an `<ol>` and a `<li>`
TYPE_VALUES: frozenset[str] = frozenset(
    """
    button checkbox color date datetime datetime-local email file hidden image month number password radio range
    reset search submit tel text time url week 1 a i disc circle square
    """.split()
)

# the roles of WAI-ARIA 1.2, of its DPUB and Graphics modules, and the `none` / `presentation` roles
ARIA_ROLES: frozenset[str] = frozenset(
    """
    alert alertdialog application article banner blockquote button caption cell checkbox code columnheader combobox
    comment complementary contentinfo definition deletion dialog directory document emphasis feed figure form generic
    grid gridcell group heading img image insertion link list listbox listitem log main mark marquee math menu menubar
    menuitem menuitemcheckbox menuitemradio meter navigation none note option paragraph presentation progressbar
    radio radiogroup region row rowgroup rowheader scrollbar search searchbox separator slider spinbutton status
    strong subscript suggestion superscript switch tab table tablist tabpanel term textbox time timer toolbar tooltip
    tree treegrid treeitem
    doc-abstract doc-acknowledgments doc-afterword doc-appendix doc-backlink doc-biblioentry doc-bibliography
    doc-biblioref doc-chapter doc-colophon doc-conclusion doc-cover doc-credit doc-credits doc-dedication doc-endnote
    doc-endnotes doc-epigraph doc-epilogue doc-errata doc-example doc-footnote doc-foreword doc-glossary doc-glossref
    doc-index doc-introduction doc-noteref doc-notice doc-pagebreak doc-pagefooter doc-pageheader doc-pagelist
    doc-part doc-preface doc-prologue doc-pullquote doc-qna doc-subtitle doc-tip doc-toc
    graphics-document graphics-object graphics-symbol
    """.split()
)

# the values of `aria-expanded`
EXPANDED_VALUES: frozenset[str] = frozenset(["true", "false", "undefined"])


def is_tag_name(tag_name: str) -> bool:
    """`tag_name` is the name of an element of HTML, SVG or MathML, in any letter case."""
    return tag_name.lower() in HTML_TAG_NAMES


def is_vocabulary(attribute: str, value: str) -> bool:
    """`value` of `attribute` (`type`, `role`, `aria_expanded`, as the description names them) is a word of its own
    vocabulary, in any letter case: a `role` of such words (`switch button`), an input `type`. A `tabindex` has none:
    any number in it can be a code the page echoed."""
    words = value.strip().lower().split()
    if attribute == "role":
        return len(words) > 0 and all(word in ARIA_ROLES for word in words)
    if attribute == "type":
        return len(words) == 1 and words[0] in TYPE_VALUES
    if attribute in ("aria_expanded", "aria-expanded"):
        return len(words) == 1 and words[0] in EXPANDED_VALUES
    return False
