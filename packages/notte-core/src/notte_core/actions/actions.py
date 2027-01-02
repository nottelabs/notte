import datetime as dt
import hashlib
import inspect
import json
import operator
import re
import warnings
from abc import ABCMeta, abstractmethod
from functools import reduce
from typing import Annotated, Any, ClassVar, Literal, get_args

from pydantic import BaseModel, Field, PrivateAttr, field_validator, model_validator
from typing_extensions import override

from notte_core.config import config
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors

warnings.filterwarnings(
    "ignore", message='Field name "id" in "InteractionAction" shadows an attribute', category=UserWarning
)

warnings.filterwarnings(
    "ignore",
    message=r"Default value <property object at 0x[0-9a-f]+> is not JSON serializable; excluding default from JSON schema \[non-serializable-default\]",
    category=UserWarning,
)

# ############################################################
# Action enums
# ############################################################

EXCLUDED_ACTIONS = {"fallback_observe"}

typeAlias = type


class ActionParameter(BaseModel):
    name: str
    type: str
    default: str | None = None
    values: list[str] = Field(default_factory=list)

    def description(self) -> str:
        base = f"{self.name}: {self.type}"
        if len(self.values) > 0:
            base += f" = [{', '.join(self.values)}]"
        return base


# ############################################################
# Browser actions models
# ############################################################


class BaseAction(BaseModel, metaclass=ABCMeta):
    """Base model for all actions."""

    type: str
    category: Annotated[str, Field(exclude=True, description="Category of the action", min_length=1)]
    description: Annotated[str, Field(exclude=True, description="Description of the action", min_length=1)]

    @field_validator("type", mode="after")
    @classmethod
    def verify_type_equals_name(cls, value: Any) -> Any:
        """Validator necessary to ignore typing issues with ValueWithPlaceholder"""
        # assert type == cls.name()

        if value != cls.name():
            raise ValueError(f"Action type {value} does not match class name: {cls.name()}")
        return value

    ACTION_REGISTRY: ClassVar[dict[str, typeAlias["BaseAction"]]] = {}

    def __init_subclass__(cls, **kwargs: dict[Any, Any]):
        super().__init_subclass__(**kwargs)  # type: ignore

        if not inspect.isabstract(cls):
            name = cls.name()
            if name in EXCLUDED_ACTIONS:
                return
            if name in {"browser", "interaction", "step", "action", "fallback_observe"}:
                return
            if name in cls.ACTION_REGISTRY:
                raise ValueError(f"Base Action {name} is duplicated")
            cls.ACTION_REGISTRY[name] = cls

    @classmethod
    def name(cls) -> str:
        """Convert a CamelCase string to snake_case"""
        pattern = re.compile(r"(?<!^)(?=[A-Z])")
        return pattern.sub("_", cls.__name__).lower().replace("_action", "")

    @abstractmethod
    def execution_message(self) -> str:
        """Return the message to be displayed when the action is executed."""
        return f"🚀 Successfully executed action: {self.description}"


class BrowserAction(BaseAction, metaclass=ABCMeta):
    """Base model for special actions that are always available and not related to the current page."""

    category: str = "Special Browser Actions"

    BROWSER_ACTION_REGISTRY: ClassVar[dict[str, typeAlias["BrowserAction"]]] = {}
    # Actions of the legacy agent loop. They stay registered so that steps recorded by agents still
    # parse, but they are not offered as available actions anymore.
    LEGACY_AGENT_ACTION_TYPES: ClassVar[frozenset[str]] = frozenset({"help", "completion"})
    # Persona inbox reads don't act on the browser: use `persona.emails()` / `persona.sms()` instead.
    # They stay registered so that recorded steps still parse.
    PERSONA_INBOX_ACTION_TYPES: ClassVar[frozenset[str]] = frozenset({"email_read", "sms_read"})
    # Executed by the Notte API only: cloud sessions accept them, local sessions cannot run them.
    REMOTE_ONLY_ACTION_TYPES: ClassVar[frozenset[str]] = frozenset({"email_verification_read"})
    # Recorded in the trajectory when `session.scrape()` runs, but not executable: call the method instead.
    RECORD_ONLY_ACTION_TYPES: ClassVar[frozenset[str]] = frozenset({"scrape"})

    def __init_subclass__(cls, **kwargs: dict[Any, Any]):
        super().__init_subclass__(**kwargs)

        if not inspect.isabstract(cls):
            name = cls.name()
            if name in cls.BROWSER_ACTION_REGISTRY:
                raise ValueError(f"Base Action {name} is duplicated")
            cls.BROWSER_ACTION_REGISTRY[name] = cls

    @staticmethod
    def is_browser_action(action_type: str) -> bool:
        return action_type in BrowserAction.BROWSER_ACTION_REGISTRY

    @staticmethod
    @abstractmethod
    def example() -> "BrowserAction":
        raise NotImplementedError("This method should be implemented by the subclass")

    @staticmethod
    def list() -> list["BrowserAction"]:
        return [
            action.example()
            for name, action in BrowserAction.BROWSER_ACTION_REGISTRY.items()
            if name not in BrowserAction.unlisted_action_types()
        ]

    @staticmethod
    def unlisted_action_types() -> frozenset[str]:
        """Registered action types that are not offered as available browser actions."""
        return (
            BrowserAction.LEGACY_AGENT_ACTION_TYPES
            | BrowserAction.PERSONA_INBOX_ACTION_TYPES
            | BrowserAction.REMOTE_ONLY_ACTION_TYPES
            | BrowserAction.RECORD_ONLY_ACTION_TYPES
        )

    @property
    @abstractmethod
    def param(self) -> ActionParameter | None:
        raise NotImplementedError("This method should be implemented by the subclass")

    @property
    def signature(self) -> tuple[ActionParameter, ...]:
        """The arguments `ActionSpace.render_actions` shows: `param`, or all of them for actions that take several."""
        return () if self.param is None else (self.param,)

    @staticmethod
    def from_param(action_type: str, value: str | int | None = None) -> "BrowserAction":
        if action_type not in BrowserAction.BROWSER_ACTION_REGISTRY:
            raise ValueError(f"Invalid action type: {action_type}")
        action_cls = BrowserAction.BROWSER_ACTION_REGISTRY[action_type]
        param = action_cls.example().param
        action_params = {}
        if param is not None and value is not None:
            action_params[param.name] = value
        return action_cls.model_validate(action_params)


class FormFillAction(BrowserAction):
    """
    Fill a form with multiple values. Critical: If you detect a form on a page, try to use this action at first, and otherwise use the regular fill action.

    The `form_fill` action requires field keys that match the page's actual field mapping.
    Do not guess keys from labels or HTML alone; use live observation or generated function
    code to confirm the field mapping first.

    **Example:**
    ```python
    # Field keys must come from the observed form mapping, not guesses.
    session.execute(type="form_fill", value={"email": "user@example.com", "first_name": "John", "last_name": "Doe"})
    ```
    """

    type: Literal["form_fill"] = "form_fill"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Fill a form with multiple values. Important: If you detect a form requesting personal information, try to use this action at first, and otherwise use the regular fill action. CRITICAL: If this action fails once, use the regular form fill instead."
    value: dict[
        Literal[
            "title",
            "first_name",
            "middle_name",
            "last_name",
            "full_name",
            "email",
            "company",
            "address1",
            "address2",
            "address3",
            "city",
            "state",
            "postal_code",
            "country",
            "phone",
            "cc_name",
            "cc_number",
            "cc_exp_month",
            "cc_exp_year",
            "cc_exp",
            "cc_cvv",
            "username",
            "password",  # alias for current_password (normalized by validator)
            "current_password",
            "new_password",
            "totp",
        ],
        str | ValueWithPlaceholder,
    ] = Field(min_length=1)

    @field_validator("value", mode="before")
    @classmethod
    def verify_value(cls, value: Any) -> Any:
        """Validator necessary to ignore typing issues with ValueWithPlaceholder.
        Also normalizes 'password' key to 'current_password' for compatibility.
        """
        if value is None:
            allowed_keys = get_args(get_args(cls.model_fields["value"].annotation)[0])
            raise ValueError(
                f"'value' key in form fill action has to be an object with at least one key among {allowed_keys}, but got {value}. CRITICAL: fall back to the regular fill action"
            )
        # Strip null values — Gemini fills all expanded properties with null for unused fields
        if isinstance(value, dict):
            value = {k: v for k, v in value.items() if v is not None}  # pyright: ignore[reportUnknownVariableType]
        # Normalize "password" to "current_password" for LLM compatibility
        if isinstance(value, dict) and "password" in value:
            if "current_password" in value:
                raise ValueError(
                    "Cannot specify both 'password' and 'current_password' in form_fill. Use only 'current_password'."
                )
            value = {("current_password" if k == "password" else k): v for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
        return value  # pyright: ignore[reportUnknownVariableType]

    @override
    def execution_message(self) -> str:
        return f"Filled the form with the value(s): '{self.value}'"

    @override
    @staticmethod
    def example() -> "FormFillAction":
        return FormFillAction(value={"email": "hello@example.com", "first_name": "Johnny", "last_name": "Smith"})

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="value", type="dict")


class GotoAction(BrowserAction):
    """
    Goto to a URL (in current tab).

    `wait_until` picks the navigation event to wait for, as in Playwright: `load`
    (the default) waits for the page and its subresources, `domcontentloaded` for
    the HTML to be parsed, `commit` for the first response bytes, `networkidle`
    for the network to go quiet. `commit` and `domcontentloaded` also skip the
    settle wait that follows a load, which makes them the cheap choice when the
    page is only needed as an origin for `session.fetch()`.

    **Example:**
    ```python
    session.execute(type="goto", url="https://www.google.com")
    session.execute(type="goto", url="https://www.google.com", wait_until="commit")
    ```
    """

    type: Literal["goto"] = "goto"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Goto to a URL (in current tab)"
    url: str
    wait_until: Literal["commit", "domcontentloaded", "load", "networkidle"] | None = None

    # Allow 'id' to be a field name
    model_config = {"extra": "forbid", "protected_namespaces": ()}  # type: ignore[reportUnknownMemberType]

    __pydantic_fields_set__ = {"url"}  # type: ignore[reportUnknownMemberType]

    @override
    def execution_message(self) -> str:
        return f"Navigated to '{self.url}' in current tab"

    @override
    @staticmethod
    def example() -> "GotoAction":
        return GotoAction(url="<some_url>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="url", type="str")


class GotoNewTabAction(BrowserAction):
    """
    Goto to a URL (in new tab).

    **Example:**
    ```python
    session.execute(type="goto_new_tab", url="https://www.example.com")
    ```
    """

    type: Literal["goto_new_tab"] = "goto_new_tab"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Goto to a URL (in new tab)"
    url: str

    @override
    def execution_message(self) -> str:
        return f"Navigated to '{self.url}' in new tab"

    @override
    @staticmethod
    def example() -> "GotoNewTabAction":
        return GotoNewTabAction(url="<some_url>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="url", type="str")


class CloseTabAction(BrowserAction):
    """
    Close the current tab.
    """

    type: Literal["close_tab"] = "close_tab"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Close the current tab"

    @override
    def execution_message(self) -> str:
        return "Closed the current tab"

    @override
    @staticmethod
    def example() -> "CloseTabAction":
        return CloseTabAction()

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None


class SwitchTabAction(BrowserAction):
    """
    Switch to a tab (identified by its index).

    **Example:**
    ```python
    session.execute(type="switch_tab", tab_index=1)
    ```
    """

    type: Literal["switch_tab"] = "switch_tab"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Switch to a tab (identified by its index)"
    tab_index: int

    @override
    def execution_message(self) -> str:
        return f"Switched to tab {self.tab_index}"

    @override
    @staticmethod
    def example() -> "SwitchTabAction":
        return SwitchTabAction(tab_index=0)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="tab_index", type="int")


class GoBackAction(BrowserAction):
    """
    Go back to the previous page (in current tab).

    **Example:**
    ```python
    session.execute(type="go_back")
    ```
    """

    type: Literal["go_back"] = "go_back"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Go back to the previous page (in current tab)"

    @override
    def execution_message(self) -> str:
        return "Navigated back to the previous page"

    @override
    @staticmethod
    def example() -> "GoBackAction":
        return GoBackAction()

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None


class GoForwardAction(BrowserAction):
    """
    Go forward to the next page (in current tab).

    **Example:**
    ```python
    session.execute(type="go_forward")
    ```
    """

    type: Literal["go_forward"] = "go_forward"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Go forward to the next page (in current tab)"

    @override
    def execution_message(self) -> str:
        return "Navigated forward to the next page"

    @override
    @staticmethod
    def example() -> "GoForwardAction":
        return GoForwardAction()

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None


class ReloadAction(BrowserAction):
    """
    Reload the current page.

    **Example:**
    ```python
    session.execute(type="reload")
    ```
    """

    type: Literal["reload"] = "reload"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Reload the current page"

    @override
    def execution_message(self) -> str:
        return "Reloaded the current page"

    @override
    @staticmethod
    def example() -> "ReloadAction":
        return ReloadAction()

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None


class WaitAction(BrowserAction):
    """
    Wait for a given amount of time (in milliseconds).

    **Example:**
    ```python
    session.execute(type="wait", time_ms=2000)
    ```
    """

    type: Literal["wait"] = "wait"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Wait for a given amount of time (in milliseconds)"
    time_ms: Annotated[
        int, Field(ge=0, le=30000, description="The amount of time to wait in milliseconds (max 30 seconds)")
    ]

    @override
    def execution_message(self) -> str:
        return f"Waited for {self.time_ms} milliseconds"

    @override
    @staticmethod
    def example() -> "WaitAction":
        return WaitAction(time_ms=1000)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="time_ms", type="int")


class PressKeyAction(BrowserAction):
    """
    Press a keyboard key: e.g. 'Enter', 'Backspace', 'Insert', 'Delete', etc.

    **Example:**
    ```python
    session.execute(type="press_key", key="Enter")
    ```
    """

    type: Literal["press_key"] = "press_key"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Press a keyboard key: e.g. 'Enter', 'Backspace', 'Insert', 'Delete', etc."
    key: str

    @override
    def execution_message(self) -> str:
        return f"Pressed the keyboard key: {self.key}"

    @override
    @staticmethod
    def example() -> "PressKeyAction":
        return PressKeyAction(key="<some_key>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="key", type="str")


class ScrollUpAction(BrowserAction):
    """
    Scroll up by a given amount of pixels. Use `None` for scrolling up one page.

    **Example:**
    ```python
    session.execute(type="scroll_up", amount=500)  # Scroll up 500 pixels
    session.execute(type="scroll_up")  # Scroll up one page
    session.execute(type="scroll_up", selector="#results", amount=500)  # Scroll a container
    ```
    """

    type: Literal["scroll_up"] = "scroll_up"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Scroll up by a given amount of pixels. Use `null` for scrolling up one page"
    # amount of pixels to scroll. None for scrolling up one page
    amount: int | None = None
    selector: str | None = Field(
        default=None, min_length=1, description="Optional selector for the scroll container, including iframe paths."
    )

    @override
    def execution_message(self) -> str:
        return f"Scrolled up by {str(self.amount) + ' pixels' if self.amount is not None else 'one page'}"

    @override
    @staticmethod
    def example() -> "ScrollUpAction":
        return ScrollUpAction(amount=None)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="amount", type="int")


class ScrollDownAction(BrowserAction):
    """
    Scroll down by a given amount of pixels. Use `null` for scrolling down one page.

    **Example:**
    ```python
    session.execute(type="scroll_down", amount=500)  # Scroll down 500 pixels
    session.execute(type="scroll_down")  # Scroll down one page
    session.execute(type="scroll_down", selector="#results", amount=500)  # Scroll a container
    ```
    """

    type: Literal["scroll_down"] = "scroll_down"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Scroll down by a given amount of pixels. Use `null` for scrolling down one page"
    # amount of pixels to scroll. None for scrolling down one page
    amount: int | None = None
    selector: str | None = Field(
        default=None, min_length=1, description="Optional selector for the scroll container, including iframe paths."
    )

    @override
    def execution_message(self) -> str:
        return f"Scrolled down by {str(self.amount) + ' pixels' if self.amount is not None else 'one page'}"

    @override
    @staticmethod
    def example() -> "ScrollDownAction":
        return ScrollDownAction(amount=None)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="amount", type="int")


MouseButton = Literal["left", "right", "middle"]

_COORDINATE_DESCRIPTION = "CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1"
_STEPS_DESCRIPTION = "Number of intermediate pointer moves: more steps make a smoother, slower gesture"


class MouseClickAction(BrowserAction):
    """
    Click at a point of the viewport, for content without element ids: canvas, WebGL or 3D scenes, maps.

    **Example:**
    ```python
    session.execute(type="mouse_click", x=640, y=360)
    session.execute(type="mouse_click", x=640, y=360, click_count=2)  # double click
    ```
    """

    type: Literal["mouse_click"] = "mouse_click"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Click at viewport coordinates (x, y), read from a screenshot. Use it for canvas, WebGL or 3D content "
        + "that has no element id"
    )
    x: Annotated[float, Field(ge=0, description=f"Horizontal coordinate in {_COORDINATE_DESCRIPTION}")]
    y: Annotated[float, Field(ge=0, description=f"Vertical coordinate in {_COORDINATE_DESCRIPTION}")]
    button: MouseButton = "left"
    click_count: Annotated[int, Field(ge=1, le=3, description="1 for a click, 2 for a double click")] = 1

    @override
    def execution_message(self) -> str:
        return f"Clicked at ({self.x:g}, {self.y:g})"

    @override
    @staticmethod
    def example() -> "MouseClickAction":
        return MouseClickAction(x=0, y=0)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None

    @property
    @override
    def signature(self) -> tuple[ActionParameter, ...]:
        return (
            ActionParameter(name="x", type="float"),
            ActionParameter(name="y", type="float"),
        )


class MouseMoveAction(BrowserAction):
    """
    Move the pointer without pressing a button, to trigger hover effects. With `from_x`/`from_y`, the pointer
    first jumps to that point, then sweeps to (x, y): a hover trail across canvas or WebGL objects.

    **Example:**
    ```python
    session.execute(type="mouse_move", x=640, y=360)  # hover a point
    session.execute(type="mouse_move", from_x=200, from_y=360, x=1000, y=360, steps=40)  # sweep across
    ```
    """

    type: Literal["mouse_move"] = "mouse_move"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Move the pointer to viewport coordinates (x, y) without pressing, optionally sweeping from "
        + "(from_x, from_y): hover effects on canvas, WebGL or 3D content"
    )
    x: Annotated[float, Field(ge=0, description=f"Horizontal coordinate in {_COORDINATE_DESCRIPTION}")]
    y: Annotated[float, Field(ge=0, description=f"Vertical coordinate in {_COORDINATE_DESCRIPTION}")]
    from_x: Annotated[
        float | None,
        Field(ge=0, description="Start of the sweep (horizontal); omit to move from the current pointer position"),
    ] = None
    from_y: Annotated[
        float | None,
        Field(ge=0, description="Start of the sweep (vertical); omit to move from the current pointer position"),
    ] = None
    steps: Annotated[int, Field(ge=1, le=200, description=_STEPS_DESCRIPTION)] = 25

    @model_validator(mode="after")
    def _start_point(self) -> "MouseMoveAction":
        if (self.from_x is None) != (self.from_y is None):
            raise ValueError("from_x and from_y must be given together")
        return self

    @override
    def execution_message(self) -> str:
        if self.from_x is not None and self.from_y is not None:
            return f"Moved the pointer from ({self.from_x:g}, {self.from_y:g}) to ({self.x:g}, {self.y:g})"
        return f"Moved the pointer to ({self.x:g}, {self.y:g})"

    @override
    @staticmethod
    def example() -> "MouseMoveAction":
        return MouseMoveAction(x=0, y=0)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None

    @property
    @override
    def signature(self) -> tuple[ActionParameter, ...]:
        return (
            ActionParameter(name="x", type="float"),
            ActionParameter(name="y", type="float"),
            ActionParameter(name="from_x", type="float | None"),
            ActionParameter(name="from_y", type="float | None"),
        )


class MouseDragAction(BrowserAction):
    """
    Press at (from_x, from_y), move to (to_x, to_y) in `steps` moves, and release: drag, swipe or rotate
    canvas, WebGL or 3D objects, sliders and drag-and-drop targets.

    **Example:**
    ```python
    session.execute(type="mouse_drag", from_x=300, from_y=400, to_x=900, to_y=400)  # swipe right
    session.execute(type="mouse_drag", from_x=640, from_y=500, to_x=640, to_y=200, steps=50, hold_ms=200)
    ```
    """

    type: Literal["mouse_drag"] = "mouse_drag"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Press at viewport coordinates (from_x, from_y), move to (to_x, to_y) and release: swipe, drag or rotate "
        + "canvas, WebGL or 3D objects and sliders"
    )
    from_x: Annotated[float, Field(ge=0, description=f"Horizontal start coordinate in {_COORDINATE_DESCRIPTION}")]
    from_y: Annotated[float, Field(ge=0, description=f"Vertical start coordinate in {_COORDINATE_DESCRIPTION}")]
    to_x: Annotated[float, Field(ge=0, description=f"Horizontal end coordinate in {_COORDINATE_DESCRIPTION}")]
    to_y: Annotated[float, Field(ge=0, description=f"Vertical end coordinate in {_COORDINATE_DESCRIPTION}")]
    steps: Annotated[int, Field(ge=1, le=200, description=_STEPS_DESCRIPTION)] = 25
    button: MouseButton = "left"
    hold_ms: Annotated[
        int, Field(ge=0, le=5000, description="Time to hold the button down before moving, in milliseconds")
    ] = 0

    @override
    def execution_message(self) -> str:
        return f"Dragged from ({self.from_x:g}, {self.from_y:g}) to ({self.to_x:g}, {self.to_y:g})"

    @override
    @staticmethod
    def example() -> "MouseDragAction":
        return MouseDragAction(from_x=0, from_y=0, to_x=0, to_y=0)

    @property
    @override
    def param(self) -> ActionParameter | None:
        return None

    @property
    @override
    def signature(self) -> tuple[ActionParameter, ...]:
        return (
            ActionParameter(name="from_x", type="float"),
            ActionParameter(name="from_y", type="float"),
            ActionParameter(name="to_x", type="float"),
            ActionParameter(name="to_y", type="float"),
        )


class CaptchaSolveAction(BrowserAction):
    """
    Solve a CAPTCHA challenge on the current page. CRITICAL: Use this action as soon as you notice a captcha.

    **Example:**
    ```python
    session.execute(type="captcha_solve", captcha_type="recaptcha")
    session.execute(type="captcha_solve")  # Auto-detect captcha type
    ```
    """

    type: Literal["captcha_solve"] = "captcha_solve"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Solve a CAPTCHA challenge on the current page. CRITICAL: Use this action as soon as you notice a captcha"
    )
    captcha_type: (
        Literal[
            "recaptcha",
            "hcaptcha",
            "image",
            "text",
            "auth0",
            "cloudflare",
            "datadome",
            "arkose labs",
            "geetest",
            "press&hold",
            "unknown",
        ]
        | None
    ) = None  # Optional field to specify the type of CAPTCHA (e.g., 'recaptcha', 'hcaptcha', etc.)

    @override
    def execution_message(self) -> str:
        captcha_desc = f" ({self.captcha_type})" if self.captcha_type else ""
        return f"Solved CAPTCHA challenge{captcha_desc} on the current page"

    @override
    @staticmethod
    def example() -> "CaptchaSolveAction":
        return CaptchaSolveAction(captcha_type="recaptcha")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(
            name="captcha_type",
            type="str",
            values=[
                "recaptcha",
                "hcaptcha",
                "image",
                "text",
                "auth0",
                "cloudflare",
                "datadome",
                "arkose labs",
                "geetest",
                "press&hold",
                "unknown",
            ],
        )


# ############################################################
# Special action models
# ############################################################


class HelpAction(BrowserAction):
    """
    Ask for clarification.

    Legacy agent-loop action: kept so that recorded agent steps still parse.

    **Example:**
    ```python
    session.execute(type="help", reason="The page layout is unclear")
    ```
    """

    type: Literal["help"] = "help"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Ask for clarification"
    reason: str

    @override
    def execution_message(self) -> str:
        return f"Required help for task: {self.reason}"

    @override
    @staticmethod
    def example() -> "HelpAction":
        return HelpAction(reason="<some_reason>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="reason", type="str")


class CompletionAction(BrowserAction):
    """
    Complete the task by returning the answer and terminate the browser session.

    Legacy agent-loop action: kept so that recorded agent steps still parse.

    **Example:**
    ```python
    session.execute(type="completion", success=True, answer="Task completed successfully")
    session.execute(type="completion", success=False, answer="Could not complete task")
    ```
    """

    type: Literal["completion"] = "completion"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Complete the task by returning the answer and terminate the browser session"
    success: bool
    answer: str

    # useful because models like to output as dict when giving expected basemodel
    @field_validator("answer", mode="before")
    @classmethod
    def convert_dict_to_json(cls, value: Any) -> str:
        if isinstance(value, dict):
            return json.dumps(value)
        return value

    @override
    def execution_message(self) -> str:
        return f"Completed the task with success: {self.success} and answer: {self.answer}"

    @override
    @staticmethod
    def example() -> "CompletionAction":
        return CompletionAction(success=True, answer="<some_answer>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="answer", type="str")


# ############################################################
# Data action models
# ############################################################


class ToolAction(BrowserAction, metaclass=ABCMeta):
    """Inbox reads (persona emails / SMS, workspace mailboxes): they don't act on the browser itself."""

    type: Literal["data"] = "data"  # pyright: ignore [reportIncompatibleVariableOverride]


class ScrapeAction(BrowserAction):
    """
    Record of a `session.scrape()` call in the session trajectory. Not executable: scrape with the method.

    **Example:**
    ```python
    markdown = session.scrape()
    markdown = session.scrape(only_main_content=True)
    data = session.scrape(instructions="Extract product title and price")
    ```
    """

    type: Literal["scrape"] = "scrape"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Scrape the current page data in text format. "
        "If `instructions` is null then the whole page will be scraped. "
        "Otherwise, only the data that matches the instructions will be scraped. "
        "Instructions should be given as natural language, e.g. 'Extract the title and the price of the product'"
    )
    instructions: str | None = None
    only_main_content: Annotated[
        bool,
        Field(
            description="Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded."
        ),
    ] = False
    selector: Annotated[
        str | None,
        Field(
            description="Playwright selector to scope the scrape to. Only content inside this selector will be scraped."
        ),
    ] = None
    scrape_links: Annotated[
        bool,
        Field(description="Whether to scrape links from the page. Links are scraped by default."),
    ] = True
    scrape_images: Annotated[
        bool,
        Field(description="Whether to scrape images from the page."),
    ] = False
    ignored_tags: Annotated[
        list[str] | None,
        Field(description="HTML tags to ignore from the page."),
    ] = None
    response_format: Annotated[
        dict[str, Any] | None,
        Field(
            description="JSON schema dict for structured output. Agent can provide a schema to extract structured data."
        ),
    ] = None

    @override
    def execution_message(self) -> str:
        if self.selector:
            content = f"content within selector '{self.selector}'"
        elif self.only_main_content:
            content = "main content of the current page"
        else:
            content = "current page"

        if self.instructions:
            instructions = f" with instructions '{self.instructions}'"
        else:
            instructions = ""

        format_info = ""
        if self.response_format:
            format_info = " with structured output"

        return f"Scraped the {content} in text format{instructions}{format_info}"

    @override
    @staticmethod
    def example() -> "ScrapeAction":
        return ScrapeAction(instructions="<some_instructions>")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="instructions", type="str")


# #########################################################
# ################### PERSONA ACTIONS #####################
# #########################################################
class EmailReadAction(ToolAction):
    """
    Read recent emails from the mailbox.

    Not a browser action: read the persona inbox directly instead.

    **Example:**
    ```python
    import datetime as dt

    emails = persona.emails(limit=5, only_unread=True)
    emails = persona.wait_for_emails(timedelta=dt.timedelta(minutes=5), timeout=120)
    ```
    """

    type: Literal["email_read"] = "email_read"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Read recent emails from the mailbox."
    limit: Annotated[int, Field(description="Max number of emails to return")] = 10
    timedelta: Annotated[
        dt.timedelta | None, Field(description="Return only emails that are not older than `timedelta`")
    ] = dt.timedelta(minutes=5)
    only_unread: Annotated[bool, Field(description="Return only previously unread emails")] = True

    @override
    def execution_message(self) -> str:
        if self.timedelta is None:
            return "Successfully read emails from the inbox"
        else:
            return f"Successfully read emails from the inbox in the last {self.timedelta}"

    @override
    @staticmethod
    def example() -> "EmailReadAction":
        return EmailReadAction(
            timedelta=dt.timedelta(minutes=5),
            only_unread=True,
        )

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="timedelta", type="datetime")


class EmailVerificationReadAction(ToolAction):
    """
    Read a recent verification code or link from a workspace mailbox.

    **Example:**
    ```python
    session.execute(type="email_verification_read", mailbox_id="mbx_123", sender_domain="example.com")
    ```
    """

    type: Literal["email_verification_read"] = "email_verification_read"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Read a recent verification code or link from an approved sender domain."
    mailbox_id: Annotated[
        str, Field(description="Workspace mailbox connection to read the verification email from", min_length=1)
    ]
    sender_domain: Annotated[str, Field(description="Sender domain to search, such as example.com", min_length=1)]
    max_age_seconds: Annotated[
        int, Field(description="Maximum age of the verification email in seconds", ge=30, le=900)
    ] = 300

    @override
    def execution_message(self) -> str:
        return f"Successfully read email verification from {self.sender_domain}"

    @override
    @staticmethod
    def example() -> "EmailVerificationReadAction":
        return EmailVerificationReadAction(mailbox_id="mbx_123", sender_domain="example.com")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="sender_domain", type="str")


class SmsReadAction(ToolAction):
    """
    Read sms messages received recently.

    Not a browser action: read the persona inbox directly instead.

    **Example:**
    ```python
    import datetime as dt

    sms = persona.sms(limit=10, only_unread=True)
    sms = persona.wait_for_sms(timedelta=dt.timedelta(minutes=5), timeout=120)
    ```
    """

    type: Literal["sms_read"] = "sms_read"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Read sms messages received recently."
    limit: Annotated[int, Field(description="Max number of sms to return")] = 10
    timedelta: Annotated[
        dt.timedelta | None, Field(description="Return only sms that are not older than `timedelta`")
    ] = dt.timedelta(minutes=5)
    only_unread: Annotated[bool, Field(description="Return only previously unread sms")] = True

    @override
    def execution_message(self) -> str:
        if self.timedelta is None:
            return "Successfully read sms messages from the inbox"
        else:
            return f"Successfully read sms messages from the inbox in the last {self.timedelta}"

    @override
    @staticmethod
    def example() -> "SmsReadAction":
        return SmsReadAction(
            timedelta=dt.timedelta(minutes=5),
            only_unread=True,
        )

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="timedelta", type="datetime")


class EvaluateJsAction(BrowserAction):
    """
    Evaluate JavaScript code on the current page and return the result.
    Useful for extracting structured data from a page without LLM processing.

    The code is evaluated as a JavaScript expression. For simple cases use a single expression.
    For multi-statement logic, use an IIFE (Immediately Invoked Function Expression):
    ``(() => { /* statements */ return result; })()``

    You will not get any output from console.log(), so simply use the return value if your goal is to gather information

    **Example:**
    ```python
    title = session.evaluate_js("document.title")
    links = session.evaluate_js("Array.from(document.querySelectorAll('a')).map(a => a.href)")
    count = session.evaluate_js("(() => { const els = document.querySelectorAll('a'); return els.length; })()")
    ```

    `session.evaluate_js(code)` returns the evaluated string directly (objects and
    arrays as JSON, a JS `null` as the string `"null"`) and raises on failure with
    the actual JavaScript error. The action form
    `session.execute(type="evaluate_js", code=...)` returns the `ExecutionResult`
    envelope instead.
    """

    type: Literal["evaluate_js"] = "evaluate_js"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Evaluate JavaScript code on the current page and return the result. "
        "For simple cases, provide a single expression (e.g. `document.title`). "
        "For multi-statement code, wrap in an IIFE: `(() => { ...; return result; })()`"
    )
    code: Annotated[
        str,
        Field(
            description="The JavaScript code to evaluate on the page. Use a single expression or an IIFE for multi-statement code."
        ),
    ]

    @override
    def execution_message(self) -> str:
        # Truncate code for display if it's too long
        code_preview = self.code[:50] + "..." if len(self.code) > 50 else self.code
        return f"Evaluated JavaScript code: {code_preview}"

    @override
    @staticmethod
    def example() -> "EvaluateJsAction":
        return EvaluateJsAction(code="document.title")

    @property
    @override
    def param(self) -> ActionParameter | None:
        return ActionParameter(name="code", type="str")


# ############################################################
# Interaction actions models
# ############################################################


class InteractionAction(BaseAction, metaclass=ABCMeta):
    id: str = Field(default="")
    selector: str | NodeSelectors | None = Field(default=None)
    category: str = Field(default="Interaction Actions", min_length=1)
    press_enter: bool | None = Field(default=None)
    text_label: str | None = Field(default=None)
    # the element's accessible name (`DomNode.accessible_name`), e.g. the text of an input's `<label>`
    accessible_name: str | None = Field(default=None)
    param: ActionParameter | None = Field(default=None, exclude=True)
    timeout: int = Field(default=config.timeout_action_ms, ge=0, description="Action timeout in milliseconds")
    # a digest of the label and accessible name the page showed, when masking vault secrets changed them: never
    # serialized, so freshness checks can tell apart two elements whose masked labels read the same
    _label_identity: str | None = PrivateAttr(default=None)
    # the selectors an observation returned masked (vault secrets the page echoed left out) and the selectors they
    # stand for: never serialized, so the action is executed on the element it was observed on
    _observed_selectors: tuple[NodeSelectors, NodeSelectors] | None = PrivateAttr(default=None)

    INTERACTION_ACTION_REGISTRY: ClassVar[dict[str, typeAlias["InteractionAction"]]] = {}

    @property
    def label_identity(self) -> str | None:
        return self._label_identity

    def set_label_identity(self, label: str, accessible_name: str | None) -> None:
        self._label_identity = hashlib.sha256(f"{label}\0{accessible_name or ''}".encode()).hexdigest()

    @property
    def observed_selectors(self) -> tuple[NodeSelectors, NodeSelectors] | None:
        return self._observed_selectors

    def set_observed_selectors(self, selectors: tuple[NodeSelectors, NodeSelectors] | None) -> None:
        self._observed_selectors = selectors

    @field_validator("id", mode="before")
    @classmethod
    def cleanup_id(cls, value: str) -> str:
        if value.endswith("[:]"):
            return value[:-3]
        return value

    @field_validator("timeout")
    @classmethod
    def use_default_timeout_when_zero(cls, value: int) -> int:
        # Playwright treats timeout=0 as infinite; keep LLM-provided zero bounded.
        if value == 0:
            return config.timeout_action_ms
        return value

    @model_validator(mode="before")
    @classmethod
    def validate_id_and_selector(cls, data: Any) -> Any:
        id = data.get("id")
        selector = data.get("selector")
        if id is None and selector is None:
            raise ValueError(
                f"{data.get('type') or 'interaction'} action need to provide either an action id or a selector"
            )
        if id is None and selector is not None:
            data["id"] = ""
        return data

    @property
    def selectors(self) -> NodeSelectors | None:
        sel = self.selector
        if isinstance(sel, str):
            raise ValueError("Action selector should be coerced to type NodeSelectors but got str")

        return sel

    def __init_subclass__(cls, **kwargs: dict[Any, Any]):
        super().__init_subclass__(**kwargs)

        if not inspect.isabstract(cls):
            name = cls.name()
            if name in cls.INTERACTION_ACTION_REGISTRY:
                raise ValueError(f"Base Action {name} is duplicated")
            cls.INTERACTION_ACTION_REGISTRY[name] = cls

    # @field_serializer("selector")
    # def serialize_selector(self, selector: NodeSelectors | None, _info: Any) -> str | None:
    #     if selector is None:
    #         return None
    #     return selector.selectors()[0]

    @field_validator("selector", mode="before")
    @classmethod
    def validate_selector(cls, value: str | NodeSelectors | dict[str, Any] | None) -> NodeSelectors | None:
        if isinstance(value, str):
            return NodeSelectors.from_unique_selector(value)
        elif isinstance(value, dict):
            # Validate that at least one selector field has a non-empty value
            selector_fields = {"css_selector", "xpath_selector", "playwright_selector", "notte_selector"}
            has_valid_selector = any(value.get(k) for k in selector_fields)
            if not has_valid_selector:
                raise ValueError(
                    f"selector dict must contain at least one non-empty selector field from: {selector_fields}. Got: {value}"
                )
            # Copy to avoid mutating caller's dict
            normalized = dict(value)
            # Fill in missing required fields with defaults
            normalized.setdefault("in_iframe", False)
            normalized.setdefault("in_shadow_root", False)
            normalized.setdefault("iframe_parent_css_selectors", [])
            normalized.setdefault("css_selector", "")
            normalized.setdefault("xpath_selector", "")
            return NodeSelectors.model_validate(normalized)
        return value

    @staticmethod
    def from_param(
        action_type: str,
        value: bool | str | int | None = None,
        id: str | None = None,
        selector: str | NodeSelectors | None = None,
        timeout: int = config.timeout_action_ms,
    ) -> "InteractionAction":
        action_cls = InteractionAction.INTERACTION_ACTION_REGISTRY.get(action_type)
        if action_cls is None:
            raise ValueError(f"Invalid action type: {action_type}")

        action_params: dict[str, Any] = {"id": id or "", "timeout": timeout}
        if value is not None:
            action_params["value"] = value

        action = action_cls.model_validate(action_params)

        # have to assume simple playwright selector in this case
        # could maybe dispatch?
        if selector is not None:
            if isinstance(selector, str):
                action.selector = NodeSelectors.from_unique_selector(selector)
            elif isinstance(selector, NodeSelectors):  # pyright: ignore [reportUnnecessaryIsInstance]
                action.selector = selector
            else:
                raise ValueError(f"Invalid selector type: {type(selector)}")  # pyright: ignore [reportUnreachable]
        return action


class ClickAction(InteractionAction):
    """
    Click on an element of the current page.

    **Example:**
    ```python
    session.execute(type="click", id="submit-button")
    ```
    """

    type: Literal["click"] = "click"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Click on an element of the current page"

    @override
    def execution_message(self) -> str:
        if self.text_label is None or len(self.text_label) == 0:
            return "Clicked on element"
        return f"Clicked on the element with text label: {self.text_label}"


class BaseFillAction(InteractionAction, metaclass=ABCMeta):
    """Fields shared by the fill actions: the value to type and whether to clear the field first.

    `fill`, `multi_factor_fill` and `fallback_fill` differ only in how they type the value.
    """

    value: str | ValueWithPlaceholder
    clear_before_fill: bool = True
    param: ActionParameter | None = Field(default=ActionParameter(name="value", type="str"), exclude=True)

    @field_validator("value", mode="before")
    @classmethod
    def verify_value(cls, value: Any) -> Any:
        """Validator necessary to ignore typing issues with ValueWithPlaceholder"""
        return value


class FillAction(BaseFillAction):
    """
    Fill an input field with a value.

    **Example:**
    ```python
    session.execute(type="fill", id="email-input", value="user@example.com")
    session.execute(type="fill", id="name-input", value="John Doe", clear_before_fill=False)
    ```
    """

    type: Literal["fill"] = "fill"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Fill an input field with a value"

    @override
    def execution_message(self) -> str:
        text_label = f" '{self.text_label}' " if self.text_label else " "
        return f"Filled input field{text_label}with the value: '{self.value}'"


class MultiFactorFillAction(BaseFillAction):
    """
    Fill an MFA input field with a value. CRITICAL: Only use it when filling in an OTP.

    **Example:**
    ```python
    session.execute(type="multi_factor_fill", id="otp-input", value="123456")
    ```
    """

    type: Literal["multi_factor_fill"] = "multi_factor_fill"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Fill an MFA input field with a value. CRITICAL: Only use it when filling in an OTP."

    @override
    def execution_message(self) -> str:
        return f"Filled the MFA input field with the value: '{self.value}'"


class FallbackFillAction(BaseFillAction):
    """
    Fill an input field with a value. Only use if explicitly asked, or you failed to input with the normal fill action.

    **Example:**
    ```python
    session.execute(type="fallback_fill", id="difficult-input", value="fallback text")
    ```
    """

    type: Literal["fallback_fill"] = "fallback_fill"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Fill an input field with a value. Only use if explicitly asked, or you failed to input with the normal fill action"

    @override
    def execution_message(self) -> str:
        return f"Filled (fallback) the input field '{self.text_label}' with the value: '{self.value}'"


class CheckAction(InteractionAction):
    """
    Check a checkbox. Use `True` to check, `False` to uncheck.

    **Example:**
    ```python
    session.execute(type="check", id="terms-checkbox", value=True)
    session.execute(type="check", id="newsletter-checkbox", value=False)
    ```
    """

    type: Literal["check"] = "check"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = "Check a checkbox. Use `True` to check, `False` to uncheck"
    value: bool
    param: ActionParameter | None = Field(default=ActionParameter(name="value", type="bool"), exclude=True)

    @override
    def execution_message(self) -> str:
        verb = "Checked" if self.value else "Unchecked"
        return f"{verb} the checkbox '{self.text_label}'" if self.text_label is not None else f"{verb} the checkbox"


# class ListDropdownOptionsAction(InteractionAction):
#     id: str
#     description: str = "List all options of a dropdown"
#
#     @override
#     def execution_message(self) -> str:
#         return (
#             f"Listed all options of the dropdown '{self.text_label}'"
#             if self.text_label is not None
#             else "Listed all options of the dropdown"
#         )


class SelectDropdownOptionAction(InteractionAction):
    """
    Select an option from a dropdown. The `id` field should be set to the select element's id. Then you can either set the `value` field to the option's text or the `option_id` field to the option's `id`.

    **Example:**
    ```python
    session.execute(type="select_dropdown_option", id="country-select", value="United States")
    session.execute(type="select_dropdown_option", id="size-select", value="Large")
    ```
    """

    type: Literal["select_dropdown_option"] = "select_dropdown_option"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Select an option from a dropdown. The `id` field should be set to the select element's id. "
        "Then you can either set the `value` field to the option's text or the `option_id` field to the option's `id`."
    )
    value: str | ValueWithPlaceholder
    param: ActionParameter | None = Field(default=ActionParameter(name="value", type="str"), exclude=True)

    @field_validator("value", mode="before")
    @classmethod
    def verify_value(cls, value: Any) -> Any:
        """Validator necessary to ignore typing issues with ValueWithPlaceholder"""
        return value

    @override
    def execution_message(self) -> str:
        return (
            f"Selected the option '{self.value}' from the dropdown '{self.text_label}'"
            if self.text_label is not None and self.text_label != ""
            else f"Selected the option '{self.value}' from the dropdown '{self.id}'"
        )


class UploadFileAction(InteractionAction):
    """
    Upload file to interactive element with file path. Use with any upload file element, including button, input, a, span, div. CRITICAL: Use only this for file upload, do not use click.

    In cloud sessions, `file_path` accepts a session file's filename or a public HTTP(S)
    file URL, including signed URLs. URL files are downloaded on the API server and
    attached without navigating away from the form. Downloads do not use browser
    cookies, browser proxy settings, or custom authentication headers. They are
    temporary and are not added to the session's persistent file catalog.

    URL support requires the cloud backend feature; it does not require an SDK update.
    Standalone local sessions retain their existing storage/path behavior and do not
    gain URL downloading. To use a local file with a cloud session, first upload it
    with `session.storage.upload()` and pass the returned filename.

    **Example:**
    ```python
    # Cloud session: attach an existing session file by filename.
    session.execute(type="upload_file", selector='input[type="file"]', file_path="document.pdf")
    # Cloud session: download and attach a public or signed HTTP(S) URL.
    session.execute(
        type="upload_file",
        selector='input[type="file"]',
        file_path="https://example.com/document.pdf",
    )
    ```
    """

    type: Literal["upload_file"] = "upload_file"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Upload file to interactive element with file path. "
        "Use with any upload file element, including button, input, a, span, div. "
        "CRITICAL: Use only this for file upload, do not use click."
    )
    file_path: str
    param: ActionParameter | None = Field(default=ActionParameter(name="file_path", type="str"), exclude=True)

    @override
    def execution_message(self) -> str:
        return f"Uploaded the file '{self.file_path}' to the current page"


class DownloadFileAction(InteractionAction):
    """
    Download files from interactive elements. Use with any clickable download file element, including button, a, span, div. CRITICAL: Use only this for file download, do not use click.

    **Example:**
    ```python
    session.execute(type="download_file", id="download-button")
    session.execute(type="download_file", id="report-link")
    # Use the following selection if you want to download a raw PDF, DOCX, file.
    session.execute(type="download_file", id="html")
    ```
    """

    type: Literal["download_file"] = "download_file"  # pyright: ignore [reportIncompatibleVariableOverride]
    description: str = (
        "Download files from interactive elements. "
        "Use with any clickable element which triggers a download, including button, a, div. "
        "This action can also be used to download pages which are raw files (ex. PDF viewer). "
        "CRITICAL: Use only this for file download, DO NOT use click."
    )

    @override
    def execution_message(self) -> str:
        return f"Downloaded the file from element with text label: {self.text_label}"


# ############################################################
# Action Union Models
# ############################################################


BrowserActionUnion = Annotated[
    reduce(operator.or_, BrowserAction.BROWSER_ACTION_REGISTRY.values()), Field(discriminator="type")
]
InteractionActionUnion = Annotated[
    reduce(operator.or_, InteractionAction.INTERACTION_ACTION_REGISTRY.values()), Field(discriminator="type")
]
ActionUnion = Annotated[reduce(operator.or_, BaseAction.ACTION_REGISTRY.values()), Field(discriminator="type")]


class ActionValidation(BaseModel):
    action: ActionUnion


class ActionList(BaseModel):
    actions: list[ActionUnion]
