"""`upload_file` on an observed element that is not itself the file input (a label, a clickable box) puts the file
into a file input of the element's own document, never into one of another frame.

A label names an element of its own document (`for`), and a box holds the elements of its own document: an embedded
frame of another site (an ad, a widget) can hold an input with the same id, or come before the page's input, and must
not receive the file. Every response is served by `page.route`, other requests are aborted.
"""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from notte_browser.driver import Frame
from notte_browser.session import NotteSession
from notte_core.actions import UploadFileAction
from notte_core.storage import BaseStorage, FileInfo
from patchright.async_api import Route
from typing_extensions import override

import notte

MAIN = "http://golden.test/"
AD = "http://other.test/ad"
WIDGET = "http://other.test/widget"
COVER = "http://other.test/cover"

# the input of a frame of another site, with the id of the page's input
AD_FRAME = '<body style="margin:0"><input type="file" id="resume" style="display:none"></body>'
# a frame of another site with its own upload control
WIDGET_FRAME = """<body style="margin:0">
    <label for="avatar" style="cursor:pointer;display:inline-block;padding:8px">Upload avatar</label>
    <input type="file" id="avatar" style="display:none">
</body>"""


def _page(body: str) -> str:
    return f'<body style="margin:0">{body}</body>'


LABEL_AFTER_FRAME = _page(
    f"""<iframe src="{AD}" width="1" height="1" style="border:0"></iframe>
    <label for="resume" style="cursor:pointer;display:inline-block;padding:8px">Upload resume</label>
    <input type="file" id="resume" style="display:none">"""
)
BOX_AFTER_FRAME = _page(
    f"""<div onclick="this.dataset.clicked = 1" style="cursor:pointer;padding:8px">Upload resume
      <iframe src="{AD}" width="1" height="1" style="border:0"></iframe>
      <input type="file" id="resume" style="display:none">
    </div>"""
)
# a frame of another site over the point of the label the bounding-box fallback clicks (54% across, 35% down),
# not over its center: the click lands on the frame's input
COVER_FRAME = '<body style="margin:0"><input type="file" id="resume" style="width:100%;height:100%;opacity:0"></body>'
LABEL_UNDER_FRAME = _page(
    f"""<label for="missing" style="cursor:pointer;position:absolute;left:0;top:0;width:200px;height:40px">Upload resume</label>
    <iframe src="{COVER}" style="border:0;position:absolute;left:104px;top:4px;width:10px;height:12px"></iframe>"""
)
# a link that holds a frame of another site over its center, where its click lands
LINK_OVER_FRAME = _page(
    f"""<a href="#" style="display:inline-block;position:relative;width:200px;height:40px">Upload resume
      <iframe src="{COVER}" style="border:0;position:absolute;left:80px;top:10px;width:40px;height:20px"></iframe>
    </a>"""
)
# controls of the page that open its file input from a script: the chooser is of the element's own frame
SCRIPT_OPENED = _page(
    """<div><input type="file" id="resume" style="display:none"></div>
    <section>
      <div onclick="document.getElementById('resume').click()" style="cursor:pointer;padding:8px">Choose file</div>
      <button onclick="document.getElementById('resume').click()">Pick file</button>
    </section>"""
)
LABEL_IN_FRAME = _page(
    f"""<iframe src="{WIDGET}" style="border:0;width:300px;height:60px"></iframe>
    <input type="file" id="avatar" style="display:none">"""
)


class _Uploads(BaseStorage):
    def __init__(self, directory: Path) -> None:
        super().__init__(upload_dir=str(directory))
        self.path: Path = directory / "resume.txt"
        _ = self.path.write_text("private")

    @override
    async def get_file(self, name: str) -> str | None:
        return str(self.path) if name == self.path.name else None

    @override
    async def set_file(self, path: str) -> bool:
        return False

    @override
    async def alist_uploaded_files(self) -> list[FileInfo]:
        return [FileInfo(name=self.path.name, size=self.path.stat().st_size, file_ext="txt")]

    @override
    async def alist_downloaded_files(self) -> list[FileInfo]:
        return []


@pytest_asyncio.fixture(loop_scope="function")
async def session(tmp_path: Path) -> AsyncIterator[NotteSession]:
    async with notte.Session(headless=True, storage=_Uploads(tmp_path)) as session:
        yield session


async def _open(session: NotteSession, main: str) -> None:
    pages = {MAIN: main, AD: AD_FRAME, WIDGET: WIDGET_FRAME, COVER: COVER_FRAME}

    async def serve(route: Route) -> None:
        body = pages.get(route.request.url)
        if body is None:
            await route.abort()
        else:
            await route.fulfill(body=body, content_type="text/html")

    await session.window.page.route("**/*", serve)
    _ = await session.window.page.goto(MAIN, wait_until="load")


def _frame(session: NotteSession, url: str) -> Frame:
    return next(frame for frame in session.window.page.frames if frame.url == url)


async def _files(frame: Frame, element_id: str) -> list[str]:
    names: list[str] = await frame.evaluate(
        "(id) => Array.from(document.getElementById(id).files, (file) => file.name)", element_id
    )
    return names


async def _upload(session: NotteSession, text: str) -> None:
    obs = await session.aobserve()
    action = next(a for a in obs.space.interaction_actions if (a.text_label or "").strip() == text)
    result = await session.aexecute(UploadFileAction(id=action.id, file_path="resume.txt"), raise_on_failure=False)
    assert result.success, result.message


@pytest.mark.asyncio
async def test_label_names_the_input_of_its_own_document(session: NotteSession) -> None:
    await _open(session, LABEL_AFTER_FRAME)

    await _upload(session, "Upload resume")

    assert await _files(_frame(session, AD), "resume") == []
    assert await _files(session.window.page.main_frame, "resume") == ["resume.txt"]


@pytest.mark.asyncio
async def test_box_holds_the_input_of_its_own_document(session: NotteSession) -> None:
    await _open(session, BOX_AFTER_FRAME)

    await _upload(session, "Upload resume")

    assert await _files(_frame(session, AD), "resume") == []
    assert await _files(session.window.page.main_frame, "resume") == ["resume.txt"]


@pytest.mark.asyncio
async def test_label_in_a_frame_names_the_input_of_the_frame(session: NotteSession) -> None:
    # the observed label's document is the frame: the page's input with the same id is another document's
    await _open(session, LABEL_IN_FRAME)

    await _upload(session, "Upload avatar")

    assert await _files(session.window.page.main_frame, "avatar") == []
    assert await _files(_frame(session, WIDGET), "avatar") == ["resume.txt"]


@pytest.mark.asyncio
async def test_click_fallback_refuses_a_file_chooser_of_another_frame(session: NotteSession) -> None:
    await _open(session, LABEL_UNDER_FRAME)
    obs = await session.aobserve()
    action = next(a for a in obs.space.interaction_actions if (a.text_label or "").strip() == "Upload resume")

    result = await session.aexecute(UploadFileAction(id=action.id, file_path="resume.txt"), raise_on_failure=False)

    assert await _files(_frame(session, COVER), "resume") == []
    assert not result.success


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["Choose file", "Pick file"])
async def test_file_chooser_of_the_elements_frame_gets_the_file(session: NotteSession, text: str) -> None:
    # a box (set_input_files fails, the bounding-box fallback clicks it) and a button (clicked for its chooser)
    await _open(session, SCRIPT_OPENED)

    await _upload(session, text)

    assert await _files(session.window.page.main_frame, "resume") == ["resume.txt"]


@pytest.mark.asyncio
async def test_click_refuses_a_file_chooser_of_a_frame_the_element_holds(session: NotteSession) -> None:
    await _open(session, LINK_OVER_FRAME)
    obs = await session.aobserve()
    action = next(a for a in obs.space.interaction_actions if (a.text_label or "").strip() == "Upload resume")

    result = await session.aexecute(UploadFileAction(id=action.id, file_path="resume.txt"), raise_on_failure=False)

    assert await _files(_frame(session, COVER), "resume") == []
    assert not result.success
