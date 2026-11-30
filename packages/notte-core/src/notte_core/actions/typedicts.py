"""
TypedDict definitions for all action types.

This module provides TypedDict definitions for each action type to enable
type-safe keyword argument passing to execute methods.
"""

import datetime as dt
from typing import TYPE_CHECKING, Any, Literal, NotRequired, Required, TypedDict

from pydantic import ValidationError
from pydantic_core import InitErrorDetails, PydanticCustomError

from notte_core.actions.actions import ActionUnion
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors

if TYPE_CHECKING:
    from notte_core.actions.actions import BaseAction


class NodeSelectorsDict(TypedDict, total=False):
    """
    TypedDict for NodeSelectors that can be passed to interaction actions.

    Only css_selector, xpath_selector, playwright_selector, or notte_selector
    are typically needed. The other fields default to sensible values:
    - in_iframe: False
    - in_shadow_root: False
    - iframe_parent_css_selectors: []
    """

    css_selector: str
    xpath_selector: str
    notte_selector: str | None
    playwright_selector: str | None
    python_selector: str | None
    # These have defaults applied automatically if not provided
    in_iframe: bool
    in_shadow_root: bool
    iframe_parent_css_selectors: list[str]


# Type alias for selector parameter - can be a string, full NodeSelectors, or partial dict
NodeSelector = str | NodeSelectors | NodeSelectorsDict

# All action types as a Literal union for catch-all overloads
ActionType = Literal[
    "form_fill",
    "goto",
    "goto_new_tab",
    "close_tab",
    "switch_tab",
    "go_back",
    "go_forward",
    "reload",
    "wait",
    "press_key",
    "scroll_up",
    "scroll_down",
    "mouse_click",
    "mouse_move",
    "mouse_drag",
    "captcha_solve",
    "help",
    "completion",
    "scrape",
    "email_read",
    "email_verification_read",
    "sms_read",
    "evaluate_js",
    "click",
    "fill",
    "multi_factor_fill",
    "fallback_fill",
    "check",
    "select_dropdown_option",
    "upload_file",
    "download_file",
]

# Browser Actions TypedDicts


class FormFillActionDict(TypedDict, total=False):
    type: Required[Literal["form_fill"]]
    value: Required[
        dict[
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
        ]
    ]


class GotoActionDict(TypedDict):
    type: Literal["goto"]
    url: str
    wait_until: NotRequired[Literal["commit", "domcontentloaded", "load", "networkidle"]]


class GotoNewTabActionDict(TypedDict):
    type: Literal["goto_new_tab"]
    url: str


class CloseTabActionDict(TypedDict):
    type: Literal["close_tab"]


class SwitchTabActionDict(TypedDict):
    type: Literal["switch_tab"]
    tab_index: int


class GoBackActionDict(TypedDict):
    type: Literal["go_back"]


class GoForwardActionDict(TypedDict):
    type: Literal["go_forward"]


class ReloadActionDict(TypedDict):
    type: Literal["reload"]


class WaitActionDict(TypedDict):
    type: Literal["wait"]
    time_ms: int


class PressKeyActionDict(TypedDict):
    type: Literal["press_key"]
    key: str


class ScrollUpActionDict(TypedDict, total=False):
    type: Required[Literal["scroll_up"]]
    amount: NotRequired[int | None]
    selector: NotRequired[str | None]


class ScrollDownActionDict(TypedDict, total=False):
    type: Required[Literal["scroll_down"]]
    amount: NotRequired[int | None]
    selector: NotRequired[str | None]


class MouseClickActionDict(TypedDict, total=False):
    type: Required[Literal["mouse_click"]]
    x: Required[float]
    y: Required[float]
    button: NotRequired[Literal["left", "right", "middle"]]
    click_count: NotRequired[int]


class MouseMoveActionDict(TypedDict, total=False):
    type: Required[Literal["mouse_move"]]
    x: Required[float]
    y: Required[float]
    from_x: NotRequired[float | None]
    from_y: NotRequired[float | None]
    steps: NotRequired[int]


class MouseDragActionDict(TypedDict, total=False):
    type: Required[Literal["mouse_drag"]]
    from_x: Required[float]
    from_y: Required[float]
    to_x: Required[float]
    to_y: Required[float]
    steps: NotRequired[int]
    button: NotRequired[Literal["left", "right", "middle"]]
    hold_ms: NotRequired[int]


class CaptchaSolveActionDict(TypedDict, total=False):
    type: Required[Literal["captcha_solve"]]
    captcha_type: NotRequired[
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
    ]


class HelpActionDict(TypedDict):
    type: Literal["help"]
    reason: str


class CompletionActionDict(TypedDict):
    type: Literal["completion"]
    success: bool
    answer: str


class ScrapeActionDict(TypedDict, total=False):
    type: Required[Literal["scrape"]]
    instructions: NotRequired[str | None]
    only_main_content: NotRequired[bool]
    selector: NotRequired[str | None]
    scrape_links: NotRequired[bool]
    scrape_images: NotRequired[bool]
    ignored_tags: NotRequired[list[str] | None]
    response_format: NotRequired[dict[str, Any] | None]


class EmailReadActionDict(TypedDict, total=False):
    type: Required[Literal["email_read"]]
    limit: NotRequired[int]
    timedelta: NotRequired[dt.timedelta | None]
    only_unread: NotRequired[bool]


class EmailVerificationReadActionDict(TypedDict, total=False):
    type: Required[Literal["email_verification_read"]]
    mailbox_id: Required[str]
    sender_domain: Required[str]
    max_age_seconds: NotRequired[int]


class SmsReadActionDict(TypedDict, total=False):
    type: Required[Literal["sms_read"]]
    limit: NotRequired[int]
    timedelta: NotRequired[dt.timedelta | None]
    only_unread: NotRequired[bool]


class EvaluateJsActionDict(TypedDict, total=False):
    type: Required[Literal["evaluate_js"]]
    code: Required[str]


# Interaction Actions TypedDicts


class ClickActionDict(TypedDict, total=False):
    type: Required[Literal["click"]]
    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    timeout: NotRequired[int]


class _FillActionFields(TypedDict, total=False):
    """Fields shared by the fill actions (`fill`, `multi_factor_fill`, `fallback_fill`)."""

    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    value: Required[str | ValueWithPlaceholder]
    clear_before_fill: NotRequired[bool]
    timeout: NotRequired[int]


class FillActionDict(_FillActionFields, total=False):
    type: Required[Literal["fill"]]


class MultiFactorFillActionDict(_FillActionFields, total=False):
    type: Required[Literal["multi_factor_fill"]]


class FallbackFillActionDict(_FillActionFields, total=False):
    type: Required[Literal["fallback_fill"]]


class CheckActionDict(TypedDict, total=False):
    type: Required[Literal["check"]]
    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    value: Required[bool]
    timeout: NotRequired[int]


class SelectDropdownOptionActionDict(TypedDict, total=False):
    type: Required[Literal["select_dropdown_option"]]
    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    value: Required[str | ValueWithPlaceholder]
    timeout: NotRequired[int]


class UploadFileActionDict(TypedDict, total=False):
    """Attach a storage file; cloud sessions also accept HTTP(S) URLs in file_path."""

    type: Required[Literal["upload_file"]]
    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    file_path: Required[str]
    timeout: NotRequired[int]


class DownloadFileActionDict(TypedDict, total=False):
    type: Required[Literal["download_file"]]
    id: NotRequired[str]
    selector: NotRequired[NodeSelector]
    timeout: NotRequired[int]


# Union type for all action TypedDicts
ActionDict = (
    FormFillActionDict
    | GotoActionDict
    | GotoNewTabActionDict
    | CloseTabActionDict
    | SwitchTabActionDict
    | GoBackActionDict
    | GoForwardActionDict
    | ReloadActionDict
    | WaitActionDict
    | PressKeyActionDict
    | ScrollUpActionDict
    | ScrollDownActionDict
    | MouseClickActionDict
    | MouseMoveActionDict
    | MouseDragActionDict
    | CaptchaSolveActionDict
    | HelpActionDict
    | CompletionActionDict
    | ScrapeActionDict
    | EmailReadActionDict
    | EmailVerificationReadActionDict
    | SmsReadActionDict
    | EvaluateJsActionDict
    | ClickActionDict
    | FillActionDict
    | MultiFactorFillActionDict
    | FallbackFillActionDict
    | CheckActionDict
    | SelectDropdownOptionActionDict
    | UploadFileActionDict
    | DownloadFileActionDict
)


def _removed_value_parameter_error(action_type: str, value: Any, replacement: str) -> ValidationError:
    error = PydanticCustomError(
        "removed_parameter",
        "The 'value' parameter was removed for '{action_type}' actions: use '{replacement}' instead, "
        + "e.g. execute(type='{action_type}', {replacement}=...)",
        {"action_type": action_type, "replacement": replacement},
    )
    return ValidationError.from_exception_data(
        title=action_type, line_errors=[InitErrorDetails(type=error, loc=("value",), input=value)]
    )


def action_dict_to_base_action(data: ActionDict) -> "BaseAction":
    """
    Fast mapping from action TypedDict to BaseAction instance.

    This function uses the ACTION_REGISTRY to quickly map keyword arguments
    to the appropriate BaseAction subclass without going through Pydantic
    validation overhead where possible.

    Browser actions take a named parameter (e.g. `url` for goto): passing the
    removed generic `value` parameter fails validation and names the parameter to use.
    """
    from notte_core.actions.actions import (
        ActionValidation,
        BaseAction,
        BrowserAction,
    )

    try:
        action_type = data["type"]
    except KeyError as e:
        raise ValueError("Missing required action field: 'type'") from e

    # Fast path: use registry to get the action class
    if action_type in BaseAction.ACTION_REGISTRY:
        action_cls = BaseAction.ACTION_REGISTRY[action_type]
        if "value" in data and issubclass(action_cls, BrowserAction):
            param = action_cls.example().param
            if param is not None and param.name != "value":
                raise _removed_value_parameter_error(action_type, data["value"], param.name)
        return action_cls.model_validate(data)

    # Fallback: use ActionValidation for validation
    return ActionValidation.model_validate({"action": data}).action


def parse_action(action: "BaseAction | None" = None, **kwargs: Any) -> "BaseAction | ActionUnion":
    from notte_core.actions.actions import (
        ActionValidation,
        BaseAction,
    )

    # Fast path: if action is already a BaseAction, use it directly
    if isinstance(action, BaseAction):
        step_action = action
    elif kwargs:
        if "type" not in kwargs:
            raise ValueError("Missing required action field: 'type'")
        # Convert kwargs to BaseAction using fast mapping
        step_action = action_dict_to_base_action(kwargs)  # type: ignore[arg-type]
    elif action is None:
        raise ValueError("No action provided")
    else:
        # Fallback for dict (shouldn't happen with new API, but kept for compatibility)
        # Handle selector without id case
        if isinstance(action, dict):  # pyright: ignore[reportUnreachable]
            if "selector" in action and "id" not in action:  # pyright: ignore[reportUnreachable]
                action["id"] = ""  # pyright: ignore[reportUnreachable]
            step_action = ActionValidation.model_validate({"action": action}).action
        else:
            raise ValueError(f"Invalid action type: {type(action)}")  # pyright: ignore[reportUnreachable]

    return step_action
