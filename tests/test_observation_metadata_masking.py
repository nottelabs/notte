"""`Observation.from_snapshot` masks the vault secrets a page put in its title, its URL or its tabs, in every spelling."""

import pytest
from notte_core.act.privacy import mask_action_selectors, mask_metadata
from notte_core.actions import ClickAction
from notte_core.dom_tree import NodeSelectors
from notte_core.observation import FilledTimedSpan, Observation
from notte_core.snapshot import TabsData
from notte_core.space import ActionSpace

from tests.mock.snapshot_factory import make_snapshot

EMAIL = "real+user@example.com"  # pragma: allowlist secret
CARD = "4111111111111111"  # pragma: allowlist secret
SECRETS = {EMAIL: "{{email}}", CARD: "{{card_number}}"}


def _selectors(notte_selector: str | None = None) -> NodeSelectors:
    return NodeSelectors(
        css_selector="#go",
        xpath_selector="//button",
        notte_selector=notte_selector,
        in_iframe=False,
        in_shadow_root=False,
        iframe_parent_css_selectors=[],
    )


URL = "https://shop.test/review?email=real%2Buser%40example.com#real+user@example.com"


@pytest.mark.parametrize(
    "shown",
    [
        EMAIL,
        "real%2Buser%40example.com",
        "real%2buser%40example.com",
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "\uff14\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11",
    ],
)
def test_every_spelling_of_a_secret_in_the_title_url_and_tabs_is_masked(shown: str) -> None:
    snapshot = make_snapshot(f"https://shop.test/review?v={shown}")
    metadata = snapshot.metadata.model_copy(
        update={
            "title": f"Review {shown}",
            "tabs": [
                TabsData(tab_id=0, title=f"Review {shown}", url=f"https://shop.test/review?v={shown}"),
                TabsData(tab_id=1, title=f"Signed in as {shown}", url=f"https://other.test/#{shown}"),
            ],
        }
    )

    masked = mask_metadata(metadata, SECRETS)

    serialized = masked.model_dump_json()
    assert shown not in serialized
    assert EMAIL not in serialized and CARD not in serialized
    assert masked.viewport == metadata.viewport and masked.timestamp == metadata.timestamp
    assert [tab.tab_id for tab in masked.tabs] == [0, 1]


def test_from_snapshot_masks_metadata_selectors_and_fingerprint() -> None:
    snapshot = make_snapshot(URL)
    snapshot.metadata.title = f"Review {EMAIL}"
    snapshot.metadata.tabs = [TabsData(tab_id=0, title=f"Review {EMAIL}", url=URL)]
    selectors = _selectors(notte_selector=f"{URL}:12:-34:56:78")
    action = ClickAction(id="B1", text_label="Go", selector=selectors)
    space = ActionSpace(description="B1[:]<button>Go</button>", interaction_actions=[action])
    span = FilledTimedSpan(started_at=snapshot.metadata.timestamp, ended_at=snapshot.metadata.timestamp)

    observation = Observation.from_snapshot(snapshot, space=space, span=span, secrets=SECRETS)

    serialized = observation.model_dump_json()
    assert EMAIL not in serialized and "real%2Buser%40example.com" not in serialized
    assert observation.metadata.title == "Review {{email}}"
    masked_selector = observation.space.interaction_actions[0].selector
    assert masked_selector is not None and masked_selector.notte_selector is not None
    assert masked_selector.notte_selector.endswith(":12:-34:56:78")
    # the snapshot (and the DOM node the selector belongs to) keep the page as it is
    assert snapshot.metadata.url == URL and selectors.notte_selector == f"{URL}:12:-34:56:78"
    # the fingerprint hashes the masked URL, as the masked states
    assert observation.fingerprint == snapshot.fingerprint(observation.element_states, url=observation.metadata.url)
    assert observation.fingerprint != snapshot.fingerprint(observation.element_states)


def test_nothing_to_mask_keeps_the_objects() -> None:
    snapshot = make_snapshot("https://shop.test/")
    action = ClickAction(id="B1", text_label="Go", selector=_selectors())
    space = ActionSpace(description="B1[:]<button>Go</button>", interaction_actions=[action])

    assert mask_metadata(snapshot.metadata, SECRETS) is snapshot.metadata
    assert mask_metadata(snapshot.metadata, {}) is snapshot.metadata
    assert mask_action_selectors(space, SECRETS, url=snapshot.metadata.url) is space
    assert mask_action_selectors(space, {}, url=snapshot.metadata.url) is space


def test_a_page_url_ending_like_selector_hashes_is_masked_whole() -> None:
    # the page puts a code in its fragment followed by digits: its URL reads like a selector suffix
    code = "84729911"  # pragma: allowlist secret
    url = f"https://shop.test/#code:{code}:0"
    action = ClickAction(id="B1", text_label="Go", selector=_selectors(notte_selector=f"{url}:12:-34"))
    space = ActionSpace(description="B1[:]<button>Go</button>", interaction_actions=[action])

    masked = mask_action_selectors(space, {code: "{{code}}"}, url=url)

    selector = masked.interaction_actions[0].selector
    assert selector is not None and selector.notte_selector == "https://shop.test/#code:{{code}}:0:12:-34"


def test_a_selector_read_from_another_url_is_masked_whole() -> None:
    action = ClickAction(id="B1", text_label="Go", selector=_selectors(notte_selector=f"https://a.test/?e={EMAIL}:1:2"))
    space = ActionSpace(description="B1[:]<button>Go</button>", interaction_actions=[action])

    masked = mask_action_selectors(space, SECRETS, url="https://b.test/")

    selector = masked.interaction_actions[0].selector
    assert selector is not None and selector.notte_selector is not None and EMAIL not in selector.notte_selector
