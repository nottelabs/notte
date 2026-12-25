import functools
import re
from typing import Any, Callable, TypeVar, cast

from pydantic import BaseModel, ValidationError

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


def unmask_markdown(masked_document: MaskedDocument) -> str:
    """
    Unmask the links and images from the document using regex pattern matching.
    Replaces inline-style placeholders with their original URLs.

    The URLs are the page's, inserted as they are: use it on markdown text only, never on serialized data
    (JSON, ...) that is parsed afterwards, where a URL could close a string and add fields (`unmask_pydantic`).
    """

    def unmask_links(content: str) -> str:
        """Replace link placeholders with their original URLs."""
        pattern = LINK_PATTERN

        def replacement(match: re.Match[str]) -> str:
            text, placeholder = match.groups()
            return f"[{text}]({masked_document.links.get(placeholder, placeholder)})"

        return re.sub(pattern, replacement, content)

    def unmask_images(content: str) -> str:
        """Replace image placeholders with their original URLs."""
        pattern = IMAGE_PATTERN

        def replacement(match: re.Match[str]) -> str:
            alt_text, placeholder = match.groups()
            return f"![{alt_text}]({masked_document.images.get(placeholder, placeholder)})"

        return re.sub(pattern, replacement, content)

    # Apply transformations in sequence
    process = compose(unmask_images, unmask_links)
    return process(masked_document.content)


def unmask_pydantic(document: MaskedDocument, data: TBaseModel) -> TBaseModel:
    """
    Unmask the links and images of `data`, a model extracted from `document`'s masked content.

    Works on the parsed values, never on serialized text: each string that is exactly a placeholder becomes its URL,
    and the markdown links and images inside any other string are unmasked within that string alone. The URLs come
    from the page, so a URL holding quotes or escapes stays text in its own field; it cannot add or replace fields.
    When the unmasked text does not fit the model (a URL longer than a field allows), only whole placeholder values
    are unmasked, as before.
    """

    def unmask_text(text: str) -> str:
        return unmask_markdown(document.with_content(text))

    def unmask_value(value: Any, *, in_text: bool) -> Any:
        if isinstance(value, str):
            if value in document.links:
                return document.links[value]
            if value in document.images:
                return document.images[value]
            return unmask_text(value) if in_text else value
        if isinstance(value, dict):
            items = [(key, unmask_value(item, in_text=in_text)) for key, item in cast(dict[Any, Any], value).items()]
            # keys are text too (a `dict[str, ...]` field), but never a whole placeholder value
            keys = [unmask_text(key) if in_text and isinstance(key, str) else key for key, _ in items]
            if len(set(keys)) < len(keys):
                # two keys unmask to the same text: keep them masked rather than drop an entry
                keys = [key for key, _ in items]
            return {key: item for key, (_, item) in zip(keys, items)}
        # the container types `model_dump` keeps: a strict model accepts only its own
        if isinstance(value, list):
            return [unmask_value(item, in_text=in_text) for item in cast(list[Any], value)]
        if isinstance(value, tuple):
            return tuple(unmask_value(item, in_text=in_text) for item in cast(tuple[Any, ...], value))
        if isinstance(value, frozenset):
            return frozenset(unmask_value(item, in_text=in_text) for item in cast(frozenset[Any], value))
        if isinstance(value, set):
            return {unmask_value(item, in_text=in_text) for item in cast(set[Any], value)}
        return value

    dumped = data.model_dump(by_alias=True)
    try:
        return data.__class__.model_validate(unmask_value(dumped, in_text=True))
    except ValidationError as e:
        logger.debug(f"Failed to unmask links and images inside text fields: {e}")
    return data.__class__.model_validate(unmask_value(dumped, in_text=False))
