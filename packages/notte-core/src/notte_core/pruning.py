import functools
import re
from collections import deque
from typing import Any, Callable, TypeVar, cast

import pydantic_core
from pydantic import BaseModel

from notte_core.logging import logger

T = TypeVar("T")
TBaseModel = TypeVar("TBaseModel", bound=BaseModel)


class MaskedDocument(BaseModel):
    content: str
    links: dict[str, str]
    images: dict[str, str]

    def with_content(self, content: str) -> "MaskedDocument":
        return MaskedDocument(content=content, links=self.links, images=self.images)


def compose(*functions: Callable[[T], T]) -> Callable[[T], T]:
    """Compose multiple functions from left to right."""
    return functools.reduce(lambda f, g: lambda x: g(f(x)), functions)


# TODO: think about using markdown-it to handle nested images
# First handle images - using non-greedy match for content between parentheses
IMAGE_PATTERN: str = r"!\[([^\]]*)\]\s*\(([^)]*?)\)"

# Then handle links - using a pattern that can contain nested images
LINK_PATTERN: str = r"\[((?:[^\[\]]|\[(?:[^\[\]]|\[[^\[\]]*\])*\])*)\]\s*\(([^)]*?)\)"


def _mask_image(match: re.Match[str], images: dict[str, str]) -> str:
    alt_text, url = match.groups()
    # Skip empty URLs
    if not url.strip():
        return f"![{alt_text}]()"

    if url in images.values():
        # already masked => reuse the same placeholder
        placeholder = next(k for k, v in images.items() if v == url)
    else:
        placeholder = f"img{len(images) + 1}.png"
        images[placeholder] = url
    return f"![{alt_text}]({placeholder})"


def _mask_link(match: re.Match[str], links: dict[str, str]) -> str:
    text, url = match.groups()
    # Skip if the URL is already a placeholder reference
    if url.startswith("img"):
        return match.group(0)

    if url in links.values():
        # already masked => reuse the same placeholder
        placeholder = next(k for k, v in links.items() if v == url)
    else:
        placeholder = f"link{len(links) + 1}"
        links[placeholder] = url
    return f"[{text}]({placeholder})"


def mask_markdown(markdown_content: str) -> MaskedDocument:
    """
    Process markdown content to replace links and images with placeholders.
    Returns a Document with the processed content and mappings.
    """
    # Initialize storage for links and images
    links: dict[str, str] = {}
    images: dict[str, str] = {}

    def replace_images(content: str) -> str:
        """Replace image markdown with placeholders."""
        return re.sub(IMAGE_PATTERN, lambda match: _mask_image(match, images), content)

    def replace_links(content: str) -> str:
        """Replace regular markdown links with placeholders."""
        return re.sub(LINK_PATTERN, lambda match: _mask_link(match, links), content)

    # Apply transformations in sequence
    process = compose(replace_images, replace_links)
    processed_content = process(markdown_content)

    return MaskedDocument(content=processed_content, links=links, images=images)


def _unmask_text(content: str, links: dict[str, str], images: dict[str, str]) -> str:
    """`content` with its markdown link and image placeholders replaced by their URLs."""

    def unmask_links(content: str) -> str:
        """Replace link placeholders with their original URLs."""

        def replacement(match: re.Match[str]) -> str:
            text, placeholder = match.groups()
            return f"[{text}]({links.get(placeholder, placeholder)})"

        return re.sub(LINK_PATTERN, replacement, content)

    def unmask_images(content: str) -> str:
        """Replace image placeholders with their original URLs."""

        def replacement(match: re.Match[str]) -> str:
            alt_text, placeholder = match.groups()
            return f"![{alt_text}]({images.get(placeholder, placeholder)})"

        return re.sub(IMAGE_PATTERN, replacement, content)

    # Apply transformations in sequence
    return compose(unmask_images, unmask_links)(content)


def unmask_markdown(masked_document: MaskedDocument) -> str:
    """
    Unmask the links and images from the document using regex pattern matching.
    Replaces inline-style placeholders with their original URLs.

    The URLs are the page's, inserted as they are: use it on markdown text only, never on serialized data
    (JSON, ...) that is parsed afterwards, where a URL could close a string and add fields (`unmask_pydantic`).
    """
    return _unmask_text(masked_document.content, masked_document.links, masked_document.images)


def unmask_pydantic(document: MaskedDocument, data: TBaseModel) -> TBaseModel:
    """
    Unmask the links and images of `data`, a model extracted from `document`'s masked content.

    Works on the parsed values, never on serialized text: each string that is exactly a placeholder becomes its URL,
    and the markdown links and images inside any other string are unmasked within that string alone. The values are
    then encoded as JSON again and validated from it, as `data` was, so every field type that round trips through
    JSON keeps working. The URLs come from the page: encoded, a URL holding quotes or escapes stays text in its own
    field; it cannot add or replace fields. When the unmasked text does not fit the model (a URL longer than a field
    allows), only whole placeholder values are unmasked, as before; a model that does not round trip through JSON
    gets its whole placeholder values unmasked on its Python dump.
    """
    links, images = document.links, document.images

    def unmask_value(value: Any, *, in_text: bool) -> Any:
        if isinstance(value, str):
            if value in links:
                return links[value]
            if value in images:
                return images[value]
            return _unmask_text(value, links, images) if in_text else value
        if isinstance(value, dict):
            items = [(key, unmask_value(item, in_text=in_text)) for key, item in cast(dict[Any, Any], value).items()]
            # keys are text too (a `dict[str, ...]` field), but never a whole placeholder value
            keys = [_unmask_text(key, links, images) if in_text and isinstance(key, str) else key for key, _ in items]
            if len(set(keys)) < len(keys):
                # two keys unmask to the same text: keep them masked rather than drop an entry
                keys = [key for key, _ in items]
            return {key: item for key, (_, item) in zip(keys, items)}
        if isinstance(value, list):
            return [unmask_value(item, in_text=in_text) for item in cast(list[Any], value)]
        # the other containers a Python dump keeps (the last resort below), each rebuilt as its own type
        if isinstance(value, tuple):
            return tuple(unmask_value(item, in_text=in_text) for item in cast(tuple[Any, ...], value))
        if isinstance(value, frozenset):
            return frozenset(unmask_value(item, in_text=in_text) for item in cast(frozenset[Any], value))
        if isinstance(value, set):
            return {unmask_value(item, in_text=in_text) for item in cast(set[Any], value)}
        if isinstance(value, deque):
            items = cast(deque[Any], value)
            return deque((unmask_value(item, in_text=in_text) for item in items), maxlen=items.maxlen)
        return value

    def unmask_through_json(*, in_text: bool) -> TBaseModel:
        # a JSON dump holds only dicts, lists and scalars; `to_json` encodes each unmasked string
        unmasked = unmask_value(data.model_dump(mode="json", by_alias=True), in_text=in_text)
        return data.__class__.model_validate_json(pydantic_core.to_json(unmasked, inf_nan_mode="constants"))

    for in_text in (True, False):
        try:
            return unmask_through_json(in_text=in_text)
        except Exception as e:
            # a model that does not round trip through JSON: bytes that are not UTF-8, a custom validator that
            # expects the Python value (any exception it raises, as the JSON text pass caught any too)
            logger.debug(f"Failed to unmask links and images through JSON ({in_text=}): {e}")
    # as before: whole placeholder values only, on the Python dump
    return data.__class__.model_validate(unmask_value(data.model_dump(by_alias=True), in_text=False))
