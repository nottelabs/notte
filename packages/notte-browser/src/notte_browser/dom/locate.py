import asyncio

from notte_core.dom_tree import DomNode, NodeSelectors
from notte_core.logging import logger

from notte_browser.dom.csspaths import xpath_step_name
from notte_browser.driver import FrameLocator, Locator, Page
from notte_browser.errors import AmbiguousSelectorError, InvalidLocatorRuntimeError
from notte_browser.js import script

_SHADOW_CHAIN_INDEX = script("shadow_chain_index.js")
# how often a selector that matches nothing yet is looked up again
_WAIT_POLL_S = 0.1


async def locale_element_in_iframes(page: Page, selectors: NodeSelectors) -> FrameLocator | Page:
    if not selectors.in_iframe:
        raise ValueError("Node is not in an iframe")

    iframes_css_paths = selectors.iframe_parent_css_selectors
    if len(iframes_css_paths) == 0:
        raise ValueError("Node is not in an iframe")

    current_frame: FrameLocator | Page = page
    for css_path in iframes_css_paths:
        current_frame = current_frame.frame_locator(css_path)

    return current_frame


async def locate_element(page: Page, selectors: NodeSelectors, *, wait_ms: float | None = None) -> Locator:
    """The locator of the one element `selectors` lead to.

    `wait_ms` is for CSS and XPath selectors a caller wrote: an element that is not on the page yet (the page is
    still rendering) is waited for that long, as a Playwright selector is, and a selector that matches several
    elements is refused as ambiguous. Without it the element has to be there: the selectors of an observed
    element were computed from the page."""
    frame: Page | FrameLocator = page

    if selectors.playwright_selector:
        return page.locator(selectors.playwright_selector)

    if selectors.in_iframe:
        frame = await locale_element_in_iframes(page, selectors)
    candidate_selectors = selectors.selectors()
    if len(candidate_selectors) == 0:
        raise InvalidLocatorRuntimeError("No valid selector available", selector="")

    steps = _shadow_steps(selectors) if selectors.in_shadow_root else []
    loop = asyncio.get_running_loop()
    deadline = None if wait_ms is None else loop.time() + wait_ms / 1000
    while True:
        several: tuple[str, int] | None = None
        for selector in candidate_selectors:
            if selector.startswith("xpath=") and any(not step.startswith("/") for step in steps[1:]):
                # Playwright's XPath engine does not enter shadow roots: the chain would find a light child of the host
                continue
            locator = frame.locator(selector)
            count = await locator.count()
            if count > 0 and len(steps) > 1 and selector.startswith("css="):
                # Playwright's CSS engine enters shadow roots, and its `>` goes from a host to both its light children
                # and the top elements of its shadow root: the observed element is the one the XPath chain leads to. A
                # match the chain does not lead to is another element (the light child, when the shadow child is gone)
                index = await locator.evaluate_all(_SHADOW_CHAIN_INDEX, steps)
                if index >= 0:
                    return locator.nth(index)
                continue
            if count > 1:
                logger.debug(f"Found {count} elements for '{selector}'. Check out the dom tree for more details.")
                several = several or (selector, count)
            elif count == 1:
                return locator
        if deadline is None:
            break
        if several is not None:
            # more elements will not make the selector unique: waiting cannot help
            selector, count = several
            raise AmbiguousSelectorError(
                selector=selector, count=count, detail=f"{selector} resolved to {count} elements"
            )
        left_s = deadline - loop.time()
        if left_s <= 0:
            break
        await asyncio.sleep(min(_WAIT_POLL_S, left_s))
    raise InvalidLocatorRuntimeError("count=0 for selector", selector=candidate_selectors[0])


def _shadow_steps(selectors: NodeSelectors) -> list[str]:
    """The XPaths of a chain through shadow roots (see `selectors_through_shadow_dom`): the first from the document,
    the others from the element before, in its light tree when they start with "/", else in its shadow root.

    The chain of a shadow host ends with an empty step (its own XPath taken out): the host is the element before."""
    steps = [step.strip().removeprefix("xpath=") for step in selectors.xpath_selector.split(" >> ")]
    return [step for step in steps if step]


def _is_frame_root(node: DomNode) -> bool:
    """Whether a node is the root of a frame's document: the child of its iframe element."""
    return (
        node.parent is not None and node.parent.attributes is not None and node.parent.attributes.tag_name == "iframe"
    )


def selectors_through_shadow_dom(node: DomNode) -> NodeSelectors:
    root_selectors = node.computed_attributes.selectors
    if root_selectors is None:
        raise ValueError(f"Node id={node.id} has no selectors")
    xpaths = [f"xpath={root_selectors.xpath_selector}"]
    # the element below `node` on the way to the target
    child: DomNode | None = None
    # the chain starts at the target's document: an element is located in the frame of its document
    while node.parent is not None and not _is_frame_root(node):
        selectors = node.computed_attributes.selectors
        if selectors is None:
            raise ValueError("Is this a valid dom tree?")
        elif node.computed_attributes.shadow_root:
            if len(selectors.xpath_selector) == 0:
                if node.attributes is None:
                    raise ValueError(f"Node id={node.id} has no attributes")
                logger.debug(
                    (
                        f"Unexpected case during shadow root xpath resolution for node '{node.id}'. "
                        f"Empty xpath. Using tag_name = {node.attributes.tag_name} instead."
                    )
                )
                # the tag name is the page's: an XPath step that names it by value when it is not a plain name
                step = xpath_step_name(node.attributes.tag_name.lower())
                xpaths.append(step if node.parent.parent is None or _is_frame_root(node.parent) else f"xpath={step}")
            else:
                # The step below the host is in its light tree when the host's child on the way extends the host's
                # XPath: the host's XPath is taken out of it ("/rest"), and the target, when it is the host, is left
                # an empty step. A top element of the host's shadow root has a one-step XPath, which can be the
                # host's own (an `x-box` in an `x-box`), and the step below can then start with the host's XPath too
                child_selectors = None if child is None else child.computed_attributes.selectors
                if child_selectors is None or child_selectors.xpath_selector.startswith(f"{selectors.xpath_selector}/"):
                    step = xpaths[-1].removeprefix("xpath=")
                    xpaths[-1] = f"xpath={step.removeprefix(selectors.xpath_selector)}"
                if node.parent.parent is None or _is_frame_root(node.parent):
                    xpaths.append(selectors.xpath_selector)
                else:
                    xpaths.append(f"xpath={selectors.xpath_selector}")
        child = node
        node = node.parent

    shadow_locator = " >> ".join(xpaths[::-1])
    # shadow_locator_css = " >> css=".join(css[::-1])
    return NodeSelectors(
        # override xpath and css selectors to include the shadow dom
        xpath_selector=shadow_locator,
        css_selector=root_selectors.css_selector,
        # keep the rest of the selectors
        in_iframe=root_selectors.in_iframe,
        iframe_parent_css_selectors=root_selectors.iframe_parent_css_selectors,
        notte_selector=root_selectors.notte_selector,
        playwright_selector=root_selectors.playwright_selector,
        in_shadow_root=root_selectors.in_shadow_root,
        python_selector=root_selectors.python_selector,
    )


def document_root(node: DomNode) -> DomNode:
    """The root of the document `node` is in: the root of its frame, or of the whole tree for the main page."""
    while node.parent is not None and not _is_frame_root(node):
        node = node.parent
    return node


def _in_document(node: DomNode) -> list[DomNode]:
    """The children of `node` in its own document: a frame grafted under an iframe element is another document."""
    return [child for child in node.children if not _is_frame_root(child)]


def locate_file_upload_element(node: DomNode) -> DomNode | None:
    """The file input an upload to `node` goes to: `node` itself, the input its `<label for>` names, one it holds,
    or a sibling. Only elements of `node`'s own document count: a label names an element of its document, and an
    embedded frame (of another site, an ad or a widget) is another document, whose input must not get the file."""
    candidate = _find_file_input(node)
    if candidate is None or document_root(candidate) is not document_root(node):
        return None
    return candidate


def _find_file_input(node: DomNode) -> DomNode | None:
    def is_file_input(node: DomNode) -> bool:
        attr = node.attributes
        if attr is None:
            return False
        return attr.tag_name == "input" and attr.type == "file"

    def find_element_by_id(node: DomNode, element_id: str) -> DomNode | None:
        if node.attributes is not None and node.attributes.id_name == element_id:
            return node
        for child in _in_document(node):
            result = find_element_by_id(child, element_id)
            if result:
                return result
        return None

    # Recursively search for file input in node and its children
    def find_file_input_recursive(node: DomNode, max_depth: int = 3, current_depth: int = 0) -> DomNode | None:
        if current_depth > max_depth:
            return None

        # Check current element
        if is_file_input(node):
            return node

        # Recursively check children
        if node.children and current_depth < max_depth:
            for child in _in_document(node):
                result = find_file_input_recursive(child, max_depth, current_depth + 1)
                if result:
                    return result
        return None

    # Check if current element is a file input
    if is_file_input(node):
        return node

    # Check if it's a label pointing to a file input
    if node.attributes is not None and node.attributes.tag_name == "label" and node.attributes.label_for:
        input_id = node.attributes.label_for
        # the id is looked up in the label's document only, as the browser does
        target_input = find_element_by_id(document_root(node), input_id)
        if target_input and is_file_input(target_input):
            return target_input

    # Recursively check children
    child_result = find_file_input_recursive(node)
    if child_result:
        return child_result

    # Check siblings
    if node.parent:
        for sibling in _in_document(node.parent):
            if sibling.attributes is not None:
                if is_file_input(sibling):
                    return sibling
    return None
