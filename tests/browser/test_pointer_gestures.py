from collections.abc import AsyncIterator
from typing import final

import pytest
import pytest_asyncio
from notte_browser.driver import Page, async_playwright
from notte_browser.execution import execute_browser_action
from notte_browser.window import BrowserWindow, BrowserWindowOptions
from notte_core.actions import BaseAction, MouseClickAction, MouseDragAction, MouseMoveAction
from notte_core.errors import ActionExecutionError
from notte_core.space import ActionSpace
from notte_core.types import LocalSessionStartRequest
from pydantic import ValidationError

# A full-viewport canvas, like a WebGL scene: nothing in the DOM to target, only pointer events to react to.
CANVAS_HTML = """
<style>body { margin: 0; overflow: hidden; } canvas { display: block; }</style>
<canvas id="scene" width="800" height="600"></canvas>
<script>
    // kept in the DOM: the driver evaluates in an isolated world, which does not see the page's globals
    const events = [];
    const scene = document.getElementById('scene');
    for (const type of ['pointerdown', 'pointermove', 'pointerup', 'click', 'dblclick', 'contextmenu']) {
        scene.addEventListener(type, event => {
            const {clientX: x, clientY: y, buttons, button, timeStamp: time} = event;
            events.push({type, x, y, buttons, button, time});
            document.body.dataset.events = JSON.stringify(events);
            if (type === 'contextmenu') event.preventDefault();
        });
    }
</script>
"""

Event = dict[str, float | int | str]
EVENTS = "JSON.parse(document.body.dataset.events || '[]')"


@pytest_asyncio.fixture(loop_scope="function")
async def page() -> AsyncIterator[Page]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 800, "height": 600})
            await page.set_content(CANVAS_HTML)
            yield page
        finally:
            await browser.close()


async def run(page: Page, action: BaseAction) -> list[Event]:
    window = BrowserWindow(page, BrowserWindowOptions.from_request(LocalSessionStartRequest()))
    assert await execute_browser_action(window, action)
    events: list[Event] = await page.evaluate(EVENTS)
    return events


def of_type(events: list[Event], type_: str) -> list[Event]:
    return [event for event in events if event["type"] == type_]


@pytest.mark.asyncio
async def test_mouse_drag_presses_moves_in_steps_and_releases(page: Page) -> None:
    events = await run(page, MouseDragAction(from_x=100, from_y=300, to_x=700, to_y=300, steps=10))

    [down] = of_type(events, "pointerdown")
    [up] = of_type(events, "pointerup")
    assert (down["x"], down["y"]) == (100, 300)
    assert (up["x"], up["y"]) == (700, 300)
    pressed_moves = [event for event in of_type(events, "pointermove") if event["buttons"] == 1]
    # the scene sees the swipe as it happens, not a jump from start to end
    assert len(pressed_moves) >= 10
    xs = [float(event["x"]) for event in pressed_moves]
    assert xs == sorted(xs) and xs[-1] == 700


@pytest.mark.asyncio
async def test_mouse_drag_holds_before_moving(page: Page) -> None:
    events = await run(page, MouseDragAction(from_x=100, from_y=100, to_x=200, to_y=100, steps=2, hold_ms=300))

    [down] = of_type(events, "pointerdown")
    first_pressed_move = next(event for event in of_type(events, "pointermove") if event["buttons"] == 1)
    assert float(first_pressed_move["time"]) - float(down["time"]) >= 250


@pytest.mark.asyncio
async def test_mouse_move_sweeps_without_pressing(page: Page) -> None:
    events = await run(page, MouseMoveAction(from_x=50, from_y=50, x=750, y=550, steps=20))

    moves = of_type(events, "pointermove")
    assert not of_type(events, "pointerdown")
    assert all(event["buttons"] == 0 for event in moves)
    assert len(moves) >= 20
    assert (moves[0]["x"], moves[0]["y"]) == (50, 50)
    assert (moves[-1]["x"], moves[-1]["y"]) == (750, 550)


@pytest.mark.asyncio
async def test_mouse_click_buttons_and_double_click(page: Page) -> None:
    events = await run(page, MouseClickAction(x=400, y=300))
    [click] = of_type(events, "click")
    assert (click["x"], click["y"]) == (400, 300)

    events = await run(page, MouseClickAction(x=10, y=20, click_count=2))
    assert len(of_type(events, "dblclick")) == 1

    events = await run(page, MouseClickAction(x=30, y=40, button="right"))
    assert of_type(events, "contextmenu")[-1]["button"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action",
    [
        MouseDragAction(from_x=100, from_y=100, to_x=1200, to_y=100),
        # the viewport ends before x == width and y == height
        MouseClickAction(x=800, y=300),
        MouseMoveAction(x=400, y=600),
    ],
)
async def test_point_outside_the_viewport_fails_with_guidance(page: Page, action: BaseAction) -> None:
    with pytest.raises(ActionExecutionError, match="outside the 800x600 viewport"):
        _ = await run(page, action)
    # nothing was pressed: a failed drag does not leave the button down
    events: list[Event] = await page.evaluate(EVENTS)
    assert not of_type(events, "pointerdown")


@pytest.mark.asyncio
async def test_last_pixel_of_the_viewport_is_reachable(page: Page) -> None:
    events = await run(page, MouseClickAction(x=799, y=599))
    [click] = of_type(events, "click")
    assert (click["x"], click["y"]) == (799, 599)


@final
class FailingMouse:
    """Presses, then fails on the move that follows, as a page closing mid-drag would."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def move(self, x: float, y: float, steps: int = 1) -> None:
        if "down left" in self.calls:
            raise RuntimeError("page closed")
        self.calls.append(f"move {x:g},{y:g}")

    async def down(self, button: str = "left") -> None:
        self.calls.append(f"down {button}")

    async def up(self, button: str = "left") -> None:
        self.calls.append(f"up {button}")


@pytest.mark.asyncio
async def test_failed_drag_releases_the_button(page: Page, monkeypatch: pytest.MonkeyPatch) -> None:
    mouse = FailingMouse()
    monkeypatch.setattr(type(page), "mouse", property(lambda _: mouse))
    with pytest.raises(RuntimeError, match="page closed"):
        _ = await run(page, MouseDragAction(from_x=10, from_y=10, to_x=20, to_y=20))
    assert mouse.calls == ["move 10,10", "down left", "up left"]


def test_action_space_shows_the_gesture_arguments() -> None:
    markdown = ActionSpace(interaction_actions=[], description="").markdown
    assert "`mouse_click(x: float, y: float)`" in markdown
    assert "`mouse_move(x: float, y: float, from_x: float | None, from_y: float | None)`" in markdown
    assert "`mouse_drag(from_x: float, from_y: float, to_x: float, to_y: float)`" in markdown


def test_actions_validate_and_parse_from_wire() -> None:
    action = BaseAction.ACTION_REGISTRY["mouse_drag"].model_validate(
        {"type": "mouse_drag", "from_x": 1, "from_y": 2, "to_x": 3.5, "to_y": 4}
    )
    assert action == MouseDragAction(from_x=1, from_y=2, to_x=3.5, to_y=4)
    assert action.model_dump(exclude={"category", "description"})["steps"] == 25

    with pytest.raises(ValidationError, match="from_x and from_y must be given together"):
        _ = MouseMoveAction(x=1, y=1, from_x=0)
    with pytest.raises(ValidationError):
        _ = MouseClickAction(x=-1, y=0)
    with pytest.raises(ValidationError):
        _ = MouseDragAction(from_x=0, from_y=0, to_x=1, to_y=1, steps=0)
