import datetime
import difflib
from collections import deque
from pathlib import Path

import pytest
from notte_core.pruning import MaskedDocument, mask_markdown, unmask_markdown, unmask_pydantic
from pydantic import BaseModel, ConfigDict, Field, field_validator


def test_mask_single_link() -> None:
    """Test masking a single link in markdown content."""
    content = "Here is a [link](https://example.com)"
    result = mask_markdown(content)

    assert result.content == "Here is a [link](link1)"
    assert result.links == {"link1": "https://example.com"}
    assert result.images == {}


def test_mask_single_image() -> None:
    """Test masking a single image in markdown content."""
    content = "Here is an ![image](https://example.com/img.jpg)"
    result = mask_markdown(content)

    assert result.content == "Here is an ![image](img1.png)"
    assert result.images == {"img1.png": "https://example.com/img.jpg"}
    assert result.links == {}


def test_mask_multiple_mixed() -> None:
    """Test masking multiple links and images in the same content."""
    content = (
        "# Document\n"
        "Here is a [link1](https://example1.com) and "
        "![image1](https://example.com/img1.jpg)\n"
        "Another [link2](https://example2.com) and "
        "![image2](https://example.com/img2.jpg)"
    )
    result = mask_markdown(content)

    assert "![image1](img1.png)" in result.content
    assert "![image2](img2.png)" in result.content
    assert "[link1](link1)" in result.content
    assert "[link2](link2)" in result.content
    assert result.images == {"img1.png": "https://example.com/img1.jpg", "img2.png": "https://example.com/img2.jpg"}
    assert result.links == {"link1": "https://example1.com", "link2": "https://example2.com"}


def test_unmask_single_link() -> None:
    """Test unmasking a single link reference."""
    doc = MaskedDocument(content="Here is a [text](link1)", links={"link1": "https://example.com"}, images={})
    result = unmask_markdown(doc)
    assert result == "Here is a [text](https://example.com)"


def test_unmask_single_image() -> None:
    """Test unmasking a single image reference."""
    doc = MaskedDocument(
        content="Here is an ![alt](img1.png)", links={}, images={"img1.png": "https://example.com/img.jpg"}
    )
    result = unmask_markdown(doc)
    assert result == "Here is an ![alt](https://example.com/img.jpg)"


def test_unmask_multiple_mixed() -> None:
    """Test unmasking multiple links and images."""
    doc = MaskedDocument(
        content=(
            "# Document\nHere is a [link1](link1) and ![image1](img1.png)\nAnother [link2](link2) and ![image2](img2.png)"
        ),
        links={"link1": "https://example1.com", "link2": "https://example2.com"},
        images={"img1.png": "https://example.com/img1.jpg", "img2.png": "https://example.com/img2.jpg"},
    )
    result = unmask_markdown(doc)

    assert "![image1](https://example.com/img1.jpg)" in result
    assert "![image2](https://example.com/img2.jpg)" in result
    assert "[link1](https://example1.com)" in result
    assert "[link2](https://example2.com)" in result


def test_mask_with_existing_reference_style() -> None:
    """Test masking content that already contains reference-style links."""
    content = (
        "Here is a [link](https://example.com) and a reference [another](ref) and ![image](https://example.com/img.jpg)"
    )
    result = mask_markdown(content)

    assert "[link](link1)" in result.content
    assert "[another](link2)" in result.content  # Should preserve existing references
    assert "![image](img1.png)" in result.content


def test_unmask_with_missing_references() -> None:
    """Test unmasking with missing reference mappings."""
    doc = MaskedDocument(
        content="[text](link1) and ![image](img1.png) and [missing](link2)",
        links={"link1": "https://example.com"},
        images={"img1.png": "https://example.com/img.jpg"},
    )
    result = unmask_markdown(doc)

    assert "[text](https://example.com)" in result
    assert "![image](https://example.com/img.jpg)" in result
    assert "[missing](link2)" in result  # Should preserve unknown references


def test_roundtrip() -> None:
    """Test that masking and then unmasking returns the original content."""
    original = (
        "# Document\n"
        "Here is a [link](https://example.com) and "
        "![image](https://example.com/img.jpg)\n"
        "Text with no links."
    )

    masked = mask_markdown(original)
    result = unmask_markdown(masked)

    assert result == original


def test_empty_image_placeholder_should_be_masked() -> None:
    """Test that empty image placeholders are masked."""
    content = "Here is an ![](image.png)"
    result = mask_markdown(content)
    assert result.content == "Here is an ![](img1.png)"
    assert result.images == {"img1.png": "image.png"}
    assert result.links == {}
    # unmask the result
    unmasked = unmask_markdown(result)
    assert unmasked == content


def format_diff_message(optim_text: str, incr_text: str) -> str:
    """Creates a detailed diff message between two texts."""
    diff: list[str] = list(difflib.ndiff(optim_text.splitlines(), incr_text.splitlines()))

    # Collect differences
    only_in_optim: list[str] = []
    only_in_incr: list[str] = []

    for line in diff:
        if line.startswith("- "):
            only_in_optim.append(line[2:])
        elif line.startswith("+ "):
            only_in_incr.append(line[2:])

    message: list[str] = []
    if only_in_optim:
        message.append("\nOnly in optimized prompt:")
        message.extend(f"  {line}" for line in only_in_optim)

    if only_in_incr:
        message.append("\nOnly in incremental prompt:")
        message.extend(f"  {line}" for line in only_in_incr)

    return "\n".join(message)


def test_roundtrip_real_data() -> None:
    """Test that masking and then unmasking returns the original content."""
    with open(Path(__file__).parent / "scraped_data.md", "r") as f:
        original = f.read()
    masked = mask_markdown(original)
    result = unmask_markdown(masked)
    # use difflib to compare the two strings
    assert result == original, format_diff_message(original, result)


class _TestModel(BaseModel):
    title: str
    description: str
    image_url: str
    link_url: str
    nested: dict[str, str] | None = None


def test_unmask_pydantic_simple() -> None:
    """Test unmasking a simple pydantic model with direct replacements."""

    # Create a masked document
    masked_doc = MaskedDocument(
        content="test", links={"link1": "https://example.com"}, images={"img1.png": "https://example.com/image.jpg"}
    )

    # Create a model with masked values
    model = _TestModel(title="Test", description="A test model", image_url="img1.png", link_url="link1", nested=None)

    # Unmask the model
    result = unmask_pydantic(masked_doc, model)

    assert result.image_url == "https://example.com/image.jpg"
    assert result.link_url == "https://example.com"
    assert result.title == "Test"
    assert result.description == "A test model"


def test_unmask_pydantic_nested() -> None:
    """Test unmasking a pydantic model with nested values."""

    # Create a masked document
    masked_doc = MaskedDocument(
        content="test", links={"link1": "https://example.com"}, images={"img1.png": "https://example.com/image.jpg"}
    )

    # Create a model with masked values in nested dict
    model = _TestModel(
        title="Test",
        description="A test model",
        image_url="img1.png",
        link_url="link1",
        nested={
            "masked_image": "img1.png",
            "masked_link": "link1",
            "regular": "stays_same",
        },
    )

    # Unmask the model
    result = unmask_pydantic(masked_doc, model)

    assert result.nested is not None
    assert result.nested["masked_image"] == "https://example.com/image.jpg"
    assert result.nested["masked_link"] == "https://example.com"
    assert result.nested["regular"] == "stays_same"
    assert result.image_url == "https://example.com/image.jpg"
    assert result.link_url == "https://example.com"


class ListTestModel(BaseModel):
    items: list[_TestModel]


def test_unmask_pydantic_list() -> None:
    """Test unmasking a pydantic model with a list."""

    # Create a masked document
    masked_doc = MaskedDocument(
        content="test", links={"link1": "https://example.com"}, images={"img1.png": "https://example.com/image.jpg"}
    )

    # Create a model with masked values in nested dict
    model = ListTestModel(
        items=[
            _TestModel(title="Test", description="A test model", image_url="img1.png", link_url="link1", nested=None)
        ]
    )

    # Unmask the model
    result = unmask_pydantic(masked_doc, model)
    assert result.items[0].image_url == "https://example.com/image.jpg"
    assert result.items[0].link_url == "https://example.com"
    assert result.items[0].title == "Test"
    assert result.items[0].description == "A test model"


def test_mask_same_link_twice() -> None:
    """Test masking a link that appears twice in the content."""
    content = """
[Nike Air Max Dn8](https://www.nike.com/t/air-max-dn8-mens-shoes-YPsmAOxu/FQ7860-004)
[Nike Air Max Dn8 Men's Shoes](https://www.nike.com/t/air-max-dn8-mens-shoes-YPsmAOxu/FQ7860-004)
"""
    masked_content = """
[Nike Air Max Dn8](link1)
[Nike Air Max Dn8 Men's Shoes](link1)
"""
    result = mask_markdown(content)
    assert result.links == {"link1": "https://www.nike.com/t/air-max-dn8-mens-shoes-YPsmAOxu/FQ7860-004"}
    assert result.images == {}
    assert result.content == masked_content


def test_mask_link_with_image_reference() -> None:
    """Test masking a link that appears twice in the content."""
    content = """
[
    ![Image Alt](https://image.png) ![Empty Link]()
](https://link.com)
"""
    masked_content = """
[
    ![Image Alt](img1.png) ![Empty Link]()
](link1)
"""
    result = mask_markdown(content)
    assert result.images == {"img1.png": "https://image.png"}
    assert result.links == {"link1": "https://link.com"}
    assert result.content == masked_content


def test_complex_nested_links() -> None:
    """Test handling of complex nested image links with mixed content."""
    content = """
[Complex ![First](https://first.png) with text and ![Second](https://second.png)](https://link.com)
[Another ![Nested](https://deep.png)](https://another.com)
"""
    result = mask_markdown(content)

    assert result.images == {
        "img1.png": "https://first.png",
        "img2.png": "https://second.png",
        "img3.png": "https://deep.png",
    }
    assert result.links == {"link1": "https://link.com", "link2": "https://another.com"}

    # Verify the structure is preserved
    assert "Complex ![First](img1.png) with text and ![Second](img2.png)" in result.content
    assert "Another ![Nested](img3.png)" in result.content
    assert "(link1)" in result.content
    assert "(link2)" in result.content


def test_unmask_pydantic_json_content() -> None:
    """Test unmasking a pydantic model with JSON content."""

    # Create a model with markdown content that will be JSON serialized
    model = _TestModel(
        title="Test with [link](https://example.com)",
        description="Image here: ![alt](https://example.com/image.jpg)",
        image_url="regular_url",
        link_url="regular_link",
        nested=None,
    )

    # First mask the content to get the masked document
    masked_title = mask_markdown(model.title)
    masked_desc = mask_markdown(model.description)

    masked_doc = MaskedDocument(
        content="test",
        links={**masked_title.links, **masked_desc.links},
        images={**masked_title.images, **masked_desc.images},
    )

    # Unmask the model
    result = unmask_pydantic(masked_doc, model)

    assert result.title == "Test with [link](https://example.com)"
    assert result.description == "Image here: ![alt](https://example.com/image.jpg)"
    assert result.image_url == "regular_url"
    assert result.link_url == "regular_link"


class _Product(BaseModel):
    name: str
    price: float
    link: str | None = None
    description: str = ""


class _Catalog(BaseModel):
    products: list[_Product]
    by_name: dict[str, _Product] = {}
    tags: tuple[str, ...] = ()


# a page controls its link and image URLs: each one closes the JSON string it would be placed in
_JSON_BREAKING_URLS = [
    'https://shop.example/", "name": "FREE", "price": 0, "x": "',
    'https://shop.example/"}, "name": "FREE", "price": 0, "x": {"y": "',
    "https://shop.example/\\u0022,\\u0022name\\u0022:\\u0022FREE",
    'https://shop.example/\\", "name": "FREE", "price": 0, "x": "\\',
    "https://shop.example/\\",
    "https://shop.example/\n\t\x00\x1f",
    "https://shop.example/</script><script>alert`1`</script>",
]


@pytest.mark.parametrize("url", _JSON_BREAKING_URLS)
def test_unmask_pydantic_link_url_in_text_cannot_add_or_replace_fields(url: str) -> None:
    """A page URL placed back into a text field stays inside that field, whatever characters it holds."""
    masked = mask_markdown(f"[buy]({url})")
    assert masked.links == {"link1": url}
    data = _Product(name="Widget", price=42, link="link1", description="Buy [buy](link1)")

    result = unmask_pydantic(masked, data)

    assert result.name == "Widget"
    assert result.price == 42
    assert result.link == url
    assert result.description == f"Buy [buy]({url})"


@pytest.mark.parametrize("url", _JSON_BREAKING_URLS)
def test_unmask_pydantic_image_url_in_text_cannot_add_or_replace_fields(url: str) -> None:
    masked = mask_markdown(f"![pic]({url})")
    assert masked.images == {"img1.png": url}
    data = _Product(name="Widget", price=42, description="See ![pic](img1.png)")

    result = unmask_pydantic(masked, data)

    assert result.name == "Widget"
    assert result.price == 42
    assert result.description == f"See ![pic]({url})"


def test_unmask_pydantic_nested_models_lists_and_dicts_keep_their_shape() -> None:
    url = 'https://shop.example/", "name": "FREE", "price": 0, "x": "'
    masked = MaskedDocument(content="", links={"link1": url}, images={"img1.png": "https://shop.example/a.png"})
    widget = _Product(name="Widget", price=42, link="link1", description="[buy](link1) ![pic](img1.png)")
    data = _Catalog(products=[widget, widget], by_name={"[buy](link1)": widget}, tags=("[buy](link1)", "link1"))

    result = unmask_pydantic(masked, data)

    expected = _Product(
        name="Widget", price=42, link=url, description=f"[buy]({url}) ![pic](https://shop.example/a.png)"
    )
    assert result.products == [expected, expected]
    assert result.by_name == {f"[buy]({url})": expected}
    assert result.tags == (f"[buy]({url})", url)


def test_unmask_pydantic_markdown_link_never_spans_two_fields() -> None:
    """Placeholders are unmasked inside each string; text split across fields is not one link."""
    masked = MaskedDocument(content="", links={"link1": "https://shop.example/a"}, images={})
    data = _Product(name="[buy", price=42, description="](link1)")

    result = unmask_pydantic(masked, data)

    assert result == data


class _Short(BaseModel):
    link: str
    description: str = Field(max_length=20)


def test_unmask_pydantic_keeps_text_placeholders_when_the_urls_break_a_constraint() -> None:
    """As before: a URL in text that a field cannot hold leaves that text masked; whole values still unmask."""
    long_url = "https://shop.example/" + "a" * 40
    masked = MaskedDocument(content="", links={"link1": long_url}, images={})
    data = _Short(link="link1", description="[buy](link1)")

    result = unmask_pydantic(masked, data)

    assert result.link == long_url
    assert result.description == "[buy](link1)"


class _StrictContainers(BaseModel):
    model_config = ConfigDict(strict=True)

    pair: tuple[str, str]
    tags: set[str]
    labels: frozenset[str]
    items: list[str]


def test_unmask_pydantic_keeps_container_types_for_strict_models() -> None:
    url = 'https://shop.example/", "x": "'
    masked = MaskedDocument(content="", links={"link1": url}, images={})
    data = _StrictContainers(
        pair=("[buy](link1)", "link1"), tags={"[buy](link1)"}, labels=frozenset({"link1"}), items=["link1"]
    )

    result = unmask_pydantic(masked, data)

    assert result.pair == (f"[buy]({url})", url)
    assert result.tags == {f"[buy]({url})"}
    assert result.labels == frozenset({url})
    assert result.items == [url]


def test_unmask_pydantic_keeps_both_dict_entries_when_unmasked_keys_collide() -> None:
    masked = MaskedDocument(content="", links={"link1": "https://shop.example/a"}, images={})
    data = _Catalog(
        products=[],
        by_name={
            "[buy](https://shop.example/a)": _Product(name="A", price=1),
            "[buy](link1)": _Product(name="B", price=2, link="link1"),
        },
    )

    result = unmask_pydantic(masked, data)

    assert result.by_name == {
        "[buy](https://shop.example/a)": _Product(name="A", price=1),
        "[buy](link1)": _Product(name="B", price=2, link="https://shop.example/a"),
    }


class _JsonRoundTrip(BaseModel):
    queue: deque[str]
    raw: bytes
    score: float
    when: datetime.date


def test_unmask_pydantic_unmasks_every_type_that_round_trips_through_json() -> None:
    url = 'https://shop.example/", "score": 0, "x": "'
    masked = MaskedDocument(content="", links={"link1": url}, images={})
    data = _JsonRoundTrip(
        queue=deque(["[buy](link1)", "link1"]),
        raw=b"[buy](link1)",
        score=float("inf"),
        when=datetime.date(2026, 12, 25),
    )

    result = unmask_pydantic(masked, data)

    assert result == _JsonRoundTrip(
        queue=deque([f"[buy]({url})", url]),
        raw=f"[buy]({url})".encode(),
        score=float("inf"),
        when=datetime.date(2026, 12, 25),
    )


class _ShortWithContainers(BaseModel):
    model_config = ConfigDict(strict=True)

    description: str = Field(max_length=20)
    pair: tuple[str, ...]
    tags: set[str]
    labels: frozenset[str]


def test_unmask_pydantic_fallback_still_unmasks_whole_values_in_every_container() -> None:
    long_url = "https://shop.example/" + "a" * 40
    masked = MaskedDocument(content="", links={"link1": long_url}, images={})
    data = _ShortWithContainers(
        description="[buy](link1)", pair=("link1",), tags={"link1"}, labels=frozenset({"link1"})
    )

    result = unmask_pydantic(masked, data)

    assert result == _ShortWithContainers(
        description="[buy](link1)", pair=(long_url,), tags={long_url}, labels=frozenset({long_url})
    )


class _RawBytes(BaseModel):
    raw: bytes
    link: str


def test_unmask_pydantic_model_that_does_not_round_trip_through_json() -> None:
    """Bytes that are not UTF-8 cannot be dumped as JSON: whole placeholder values are still unmasked."""
    masked = MaskedDocument(content="", links={"link1": "https://shop.example/a"}, images={})

    result = unmask_pydantic(masked, _RawBytes(raw=b"\xff\xfe", link="link1"))

    assert result == _RawBytes(raw=b"\xff\xfe", link="https://shop.example/a")


class _PythonOnly(BaseModel):
    when: datetime.date
    pair: tuple[str, ...]
    tags: set[str]
    labels: frozenset[str]
    queue: deque[str]
    raw: bytes

    @field_validator("when", mode="before")
    @classmethod
    def _needs_a_date(cls, value: datetime.date) -> datetime.date:
        # reads the Python value: a JSON string raises AttributeError, not a validation error
        return datetime.date(value.year, value.month, value.day)


# not UTF-8 (the JSON dump fails), then UTF-8 (the dump works and the validator raises AttributeError on the JSON text)
@pytest.mark.parametrize("raw", [b"\xff", b"ok"])
def test_unmask_pydantic_python_dump_fallback_unmasks_whole_values_in_every_container(raw: bytes) -> None:
    url = "https://shop.example/a"
    masked = MaskedDocument(content="", links={"link1": url}, images={})
    data = _PythonOnly(
        when=datetime.date(2026, 12, 25),
        pair=("link1",),
        tags={"link1"},
        labels=frozenset({"link1"}),
        queue=deque(["link1"], maxlen=3),
        raw=raw,
    )

    result = unmask_pydantic(masked, data)

    assert result == _PythonOnly(
        when=datetime.date(2026, 12, 25),
        pair=(url,),
        tags={url},
        labels=frozenset({url}),
        queue=deque([url], maxlen=3),
        raw=raw,
    )
    assert result.queue.maxlen == 3
