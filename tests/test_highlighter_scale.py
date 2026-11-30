import pytest
from notte_core.highlighter import BoundingBox, transform_bbox


def _bbox(viewport_width: float, viewport_height: float) -> BoundingBox:
    return BoundingBox(
        x=100,
        y=200,
        width=40,
        height=20,
        scroll_x=0,
        scroll_y=0,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
    )


@pytest.mark.parametrize("ratio", [1, 1.25, 1.5, 2, 2.625, 2.75, 2.8125, 3])
def test_transform_bbox_keeps_the_device_pixel_ratio(ratio: float) -> None:
    viewport_width, viewport_height = 384, 832
    rect = transform_bbox(
        _bbox(viewport_width, viewport_height),
        img_width=round(viewport_width * ratio),
        img_height=round(viewport_height * ratio),
        viewport_width=viewport_width,
        viewport_height=viewport_height,
    )
    assert (rect.x1, rect.y1, rect.x2, rect.y2) == (100 * ratio, 200 * ratio, 140 * ratio, 220 * ratio)


def test_transform_bbox_absorbs_a_small_size_difference() -> None:
    # A screenshot a scrollbar wider than the reported viewport still maps at 1x.
    rect = transform_bbox(_bbox(1265, 1080), img_width=1280, img_height=1080, viewport_width=1265, viewport_height=1080)
    assert (rect.x1, rect.y1, rect.x2, rect.y2) == (100, 200, 140, 220)
