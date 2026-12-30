import contextlib
import re
from collections.abc import Callable, MutableSet
from enum import Enum
from typing import ClassVar, Literal, TypeVar, cast
from urllib.parse import urlparse

# Base errors and message modes


class ErrorMessageMode(Enum):
    DEVELOPER = "developer"
    USER = "user"
    AGENT = "agent"


ErrorMode = Literal["developer", "user", "agent"]


class ErrorConfig:
    _message_mode: ClassVar[ErrorMessageMode] = ErrorMessageMode.DEVELOPER
    _mode_stack: ClassVar[list[ErrorMode]] = []

    @classmethod
    def set_message_mode(cls, mode: ErrorMode) -> None:
        if mode not in [mode.value for mode in ErrorMessageMode]:
            raise ValueError(f"Invalid message mode: {mode}. Valid modes are: {list(ErrorMessageMode)}")
        cls._message_mode = ErrorMessageMode(mode)

    @classmethod
    @contextlib.contextmanager
    def message_mode(cls, mode: ErrorMode):
        cls._mode_stack.append(cls._message_mode.value)
        cls.set_message_mode(mode)
        try:
            yield
        finally:
            cls.set_message_mode(cls._mode_stack.pop())

    @classmethod
    def get_message_mode(cls) -> ErrorMessageMode:
        return cls._message_mode


class NotteBaseError(ValueError):
    """Base exception class for all package errors."""

    TRY_AGAIN_LATER_MESSAGE: str = " Please try again later."
    NOTTE_TEAM_NOTIFIED_MESSAGE: str = "Our team has been notified of the issue. We will fix it as soon as possible."

    def __init__(
        self,
        dev_message: str,
        user_message: str,
        agent_message: str | None,
        should_retry_later: bool = False,
        should_notify_team: bool = False,
    ) -> None:
        self.dev_message: str = dev_message
        self.user_message: str = user_message
        self.agent_message: str = agent_message or user_message
        self.should_retry_later: bool = should_retry_later
        self.should_notify_team: bool = should_notify_team
        # Use the appropriate message based on the mode

        match ErrorConfig.get_message_mode():
            case ErrorMessageMode.DEVELOPER:
                message = self.dev_message
            case ErrorMessageMode.USER:
                message = self.user_message
                if self.should_notify_team:
                    message += f" {self.NOTTE_TEAM_NOTIFIED_MESSAGE}"
                if self.should_retry_later:
                    message += f" {self.TRY_AGAIN_LATER_MESSAGE}"
            case ErrorMessageMode.AGENT:
                message = self.agent_message

        super().__init__(message)


_Error = TypeVar("_Error", bound=BaseException)


def mask_error(
    error: _Error, mask: Callable[[str], str], masked: MutableSet[BaseException] | None = None
) -> "_Error | NotteBaseError":
    """`error` with `mask` applied to every text it carries (its messages, arguments, notes and other text
    attributes) and to the errors it was raised from or during, so that it can be returned, logged or raised again
    without what `mask` hides. Masked in place, each error once: `masked` holds the errors already masked (and gets
    the ones masked here), which are left as they are.

    An error whose text `mask` changes but that writes its message itself, not from the texts masked here (pydantic's
    `ValidationError`), is not kept. Below `error`, every link to it is cut; `error` itself is replaced by a
    `NotteBaseError` with its masked messages, raised from the rest of its (masked) chain."""
    if _mask_chain(error, mask, {}, masked if masked is not None else set()):
        return error
    if isinstance(error, NotteBaseError):
        messages = (error.dev_message, error.user_message, error.agent_message)
    else:
        messages = (mask(_text(error)),) * 3
    replacement = NotteBaseError(
        dev_message=messages[0],
        user_message=messages[1],
        agent_message=messages[2],
        should_retry_later=getattr(error, "should_retry_later", False),
        should_notify_team=getattr(error, "should_notify_team", False),
    )
    replacement.__cause__ = error.__cause__
    replacement.__suppress_context__ = True
    if masked is not None:
        _add(masked, replacement)
    return replacement


def _text(error: BaseException) -> str:
    try:
        return str(error)
    except Exception:
        return type(error).__name__


def _mask_chain(
    error: BaseException, mask: Callable[[str], str], clean: dict[int, bool], masked: MutableSet[BaseException]
) -> bool:
    """Mask `error` and the errors it was raised from or during (`mask_error`); whether `error`'s text is clean.
    `clean` holds that answer for each error seen in this chain (an error is often both the cause and the context)."""
    if _in(masked, error):
        clean[id(error)] = True
        return True
    # (true while its own chain is masked: a chain that loops back to it is not masked twice)
    clean[id(error)] = True
    shown = _text(error)
    attributes = error.__dict__
    for name, value in list(attributes.items()):
        if isinstance(value, str):
            attributes[name] = mask(value)
        elif name == "__notes__" and isinstance(value, list):
            error.__notes__ = [mask(note) for note in cast(list[str], value)]
    error.args = tuple(mask(arg) if isinstance(arg, str) else arg for arg in error.args)
    _add(masked, error)
    for link in ("__cause__", "__context__"):
        linked = cast(BaseException | None, getattr(error, link))
        if linked is None:
            continue
        linked_clean = clean[id(linked)] if id(linked) in clean else _mask_chain(linked, mask, clean, masked)
        if not linked_clean:
            setattr(error, link, None)
            if link == "__context__":
                error.__suppress_context__ = True
    # what it shows now is what masking it showed would: written from the texts masked above (its type's name, which
    # holds no page text, is never compared)
    clean[id(error)] = _text(error) == mask(shown)
    if not clean[id(error)]:
        _discard(masked, error)
    return clean[id(error)]


# (an error type that compares by value without a hash cannot be remembered: it is masked each time)
def _in(masked: MutableSet[BaseException], error: BaseException) -> bool:
    try:
        return error in masked
    except TypeError:
        return False


def _add(masked: MutableSet[BaseException], error: BaseException) -> None:
    try:
        masked.add(error)
    except TypeError:
        pass


def _discard(masked: MutableSet[BaseException], error: BaseException) -> None:
    try:
        masked.discard(error)
    except TypeError:
        pass


class NotteTimeoutError(NotteBaseError):
    def __init__(self, message: str) -> None:
        super().__init__(dev_message=message, user_message=message, agent_message=message, should_retry_later=True)


# Actions errors


class ActionError(NotteBaseError):
    """Base class for Action related errors."""

    pass


class EvaluateJsResultLimitError(ActionError):
    def __init__(self, max_bytes: int, reason: str) -> None:
        message = (
            f"JavaScript result exceeds conversion limits ({reason}; output limit {max_bytes} bytes). "
            "Return fewer fields, a summary, or retrieve the result in smaller batches."
        )
        super().__init__(dev_message=message, user_message=message, agent_message=message)


class ActionExecutionError(ActionError):
    """An action that failed on the page. With a `reason` (a field that kept no text, a disabled element, an
    exception the caller's script threw), the user sees it: it names what the page did, so retrying later or
    waiting for a fix would not help. Without one, the user gets the generic message."""

    def __init__(self, action_id: str, url: str, reason: str | None = None) -> None:
        message = f"Failed to execute action: {action_id} on {url}. Reason: {reason or 'unknown'}"
        super().__init__(
            dev_message=message,
            user_message=message if reason else "Sorry, this action cannot be executed at the moment.",
            agent_message=(
                f"{message}. Hint: check if the action is valid and try again. Otherwise, try another action."
            ),
            should_retry_later=reason is None,
            should_notify_team=reason is None,
        )


class TextNotKeptError(ActionExecutionError):
    """A fill whose field did not keep the text, set at once or typed key by key: it rejects that value (a phone
    number in a format the field refuses), and another form of it can be kept."""

    def __init__(self, url: str, reason: str) -> None:
        super().__init__("fill", url, reason=reason)


class FileChooserOpenedError(ActionError):
    def __init__(self) -> None:
        message = "The click opened a file chooser, which was closed with no file chosen: a click cannot choose files."
        super().__init__(
            dev_message=message,
            user_message=message,
            agent_message=f"{message} Hint: use the upload_file action on this element to upload a file.",
            should_retry_later=False,
        )


class EvaluateJsNoDataError(ActionError):
    def __init__(self) -> None:
        message = "evaluate_js reported success but returned no data"
        super().__init__(
            dev_message=message,
            user_message=f"{message}.",
            agent_message=message,
            should_notify_team=True,
        )


class FetchResponseDecodeError(ActionError):
    def __init__(self, reason: str) -> None:
        message = f"fetch script returned an unreadable response envelope: {reason}"
        super().__init__(
            dev_message=message,
            user_message=f"{message}.",
            agent_message=message,
            should_notify_team=True,
        )


class InvalidActionError(ActionError):
    def __init__(self, action_id: str, reason: str) -> None:
        super().__init__(
            dev_message=f"Action with id '{action_id}' is invalid: {reason}.",
            user_message=f"Action with id '{action_id}' is invalid. Please provide a valid action and try again.",
            agent_message=(
                f"Action with id '{action_id}' is invalid. Hint: provide a valid action and try again. "
                "Otherwise, try another action."
            ),
        )


class NoCredentialsFoundError(ActionError):
    """Raised when a credential placeholder is used on a site the vault holds no credentials for.

    The action fails and nothing is typed into the page.
    """

    def __init__(self, url: str) -> None:
        # Only name the site: the full URL can carry tokens in its path or query
        site = urlparse(url).hostname or "the current page"
        msg = (
            f"No vault credentials for {site}, so the credential placeholder was not filled. "
            "Credentials for this site must be added to the vault before they can be used."
        )
        super().__init__(
            dev_message=msg,
            user_message=msg,
            agent_message=msg,
        )


# Llm errors


class LLMParsingError(NotteBaseError):
    def __init__(self, context: str) -> None:
        super().__init__(
            dev_message=f"Failed to parse LLM response. {context}",
            user_message="Sorry, Notte failed to generate a valid response for your request this time.",
            agent_message="Failed to parse LLM response. Hint: simply retry the same action.",
            should_retry_later=True,
        )


class InvalidPromptTemplateError(NotteBaseError):
    def __init__(self, prompt_id: str, message: str) -> None:
        super().__init__(
            dev_message=(
                f"Invalid prompt template: {prompt_id}. {message}. This should not happen in production environment."
            ),
            user_message="Sorry, Notte failed to generate a valid response for your request this time.",
            should_retry_later=False,
            # should not happen in production environment
            agent_message=None,
        )


class LLmModelOverloadedError(NotteBaseError):
    def __init__(self, model_name: str) -> None:
        super().__init__(
            dev_message=f"Model {model_name} is overloaded. Please try another model or try again later.",
            user_message=f"Model {model_name} is overloaded. Please try another model or try again later.",
            agent_message=f"Model {model_name} is overloaded. Please try another model or try again later.",
            should_retry_later=True,
        )


# Processing errors


class SnapshotProcessingError(NotteBaseError):
    """
    Error raised when there is an issue processing a snapshot.
    All of these issues should, in theory, not occur but, in practice,
    since Notte is still in development, they are likely to happen.

    Most of them should be fixed by updating the preprocessing pipeline.
    """

    def __init__(self, url: str | None, dev_message: str) -> None:
        url_str = f": {url}" if url else ""
        super().__init__(
            dev_message=dev_message,
            user_message=f"Sorry, Notte is not yet able to process this website{url_str}.",
            agent_message="Sorry, this action is not yet supported. Hint: try another action.",
            should_notify_team=True,
        )


class InvalidInternalCheckError(SnapshotProcessingError):
    """
    Multiple internal checks are performed when the snapshot is processed.
    This error is raised when one of the internal checks fails.

    To fix this error, developers should:
    - Undersand with the internal check failed
    - Decide wether the internal check is simply not relevant for the given snapshot
    - Or if custom processing need to be handled by the developer for the given snapshot
    """

    def __init__(self, url: str | None, check: str, dev_advice: str) -> None:
        super().__init__(
            dev_message=f"Internal check '{check}' failed during snapshot processing. Advice to resolve: {dev_advice}",
            url=url,
        )


class CredentialReplacementError(NotteBaseError):
    """Base class for errors raised while replacing credential placeholders with vault values.

    The action carrying the placeholder must fail instead of typing the literal placeholder into the page.
    Messages must never include credential values: only refer to the credential by field type.
    """

    pass


class InvalidPlaceholderError(CredentialReplacementError):
    """Raised when an action value contains a credential placeholder but is not exactly a known placeholder."""

    def __init__(self, field_name: str | None = None) -> None:
        field_str = f" for field {field_name!r}" if field_name else ""
        dev_message = (
            f"The credential value{field_str} is not an exact vault placeholder. "
            "Use one of the vault placeholders as the whole value, without any other text."
        )
        agent_message = (
            f"Could not fill the credential{field_str}: the value must be exactly one of the vault placeholders, "
            "without any other text. Retry with the exact placeholder."
        )
        user_message = "Unexpected error while requesting credentials from vault"

        super().__init__(
            agent_message=agent_message,
            user_message=user_message,
            dev_message=dev_message,
        )


class MissingCredentialFieldError(CredentialReplacementError):
    """Raised when the vault holds credentials for the page, but not the requested field."""

    def __init__(self, cred_key: str) -> None:
        message = f"No credential of type {cred_key!r} found in the vault."
        super().__init__(
            dev_message=f"{message} Add it to the vault and try again.",
            user_message=message,
            agent_message=f"{message} Do not use the {cred_key!r} placeholder: try another login method or field.",
        )


class VaultLookupError(CredentialReplacementError):
    """Raised when the vault could not be queried for a credential."""

    def __init__(self, cred_key: str, error_type: str) -> None:
        message = f"Could not retrieve credential of type {cred_key!r} from the vault ({error_type})."
        super().__init__(
            dev_message=message,
            user_message=message,
            agent_message=message,
            should_retry_later=True,
        )


class CredentialFieldValidationError(CredentialReplacementError):
    """Raised when a credential placeholder targets an element that is not a valid input for that
    credential (e.g. a password placeholder targeted at a <label> instead of the password input).
    Without this error the literal placeholder string would be typed into the page."""

    def __init__(self, placeholder: str, cred_key: str, element_type: str | None, outer_html: str | None) -> None:
        # Only report the tag name: the element's HTML can carry sensitive attribute values
        tag_match = re.match(r"\s*<\s*([a-zA-Z][a-zA-Z0-9-]*)", outer_html or "")
        tag_name = tag_match.group(1).lower() if tag_match else None
        dev_message = (
            f"Credential placeholder {placeholder!r} for field {cred_key!r} targeted an element that is not a "
            f"valid {cred_key!r} input (tag={tag_name!r}, type={element_type!r}). "
            "Common cause: the action targeted a wrapper (e.g. <label>) instead of the actual <input>. "
            "Target the input element directly."
        )
        agent_message = (
            f"Could not fill credential {cred_key!r}: the targeted element is not a valid {cred_key!r} input. "
            "Target the actual input field and retry."
        )
        user_message = "Credential placeholder used on an element that is not a valid target for that field."
        super().__init__(
            agent_message=agent_message,
            user_message=user_message,
            dev_message=dev_message,
        )


class NonWebCredentialPageError(CredentialReplacementError):
    """Raised when a login credential placeholder is used on a page that is not an http(s) page (`file:`, `data:`,
    `about:`, a browser extension page, ...).

    Login credentials are keyed by the site of an http(s) page: any other page has no site the credential belongs
    to, so the vault is not queried. Messages only report the scheme, never the URL or credential values.
    """

    def __init__(self, cred_key: str, scheme: str) -> None:
        self.cred_key: str = cred_key
        self.scheme: str = scheme
        shown = f"{scheme}:" if scheme else "a URL without a scheme"
        super().__init__(
            dev_message=(
                f"Refused to fill vault credential {cred_key!r} on a {shown} page. Login credentials are only "
                "filled on http(s) pages: open the site's login page in the main tab."
            ),
            user_message=f"Refused to fill vault credential {cred_key!r} on a {shown} page (not an http(s) page).",
            agent_message=(
                f"Blocked filling credential {cred_key!r}: the current page is not a website (http or https). "
                "Navigate to the site's login page and retry."
            ),
        )


class InsecurePageCredentialError(CredentialReplacementError):
    """Raised when a vault placeholder (login or card) is used on a plain `http://` page or in an `http://` frame.

    Vault values are only filled over HTTPS, so they are never sent in clear text. `http://` documents on
    localhost, a loopback address or a literal IP address are exempt. `host` is the http host refused, or None
    for an opaque (sandboxed) frame, whose transport cannot be checked. Messages only name the
    host, never credential values or URL paths.
    """

    def __init__(self, cred_key: str, host: str | None, *, in_iframe: bool = False) -> None:
        self.cred_key: str = cred_key
        self.host: str | None = host
        self.in_iframe: bool = in_iframe
        # an opaque frame is not known to be http: its connection can't be checked, so it isn't known to be https
        if not in_iframe:
            where, problem = f"the page (http://{host})", "isn't https"
        elif host is None:
            where, problem = "an opaque (sandboxed) iframe", "can't be checked for https"
        else:
            where, problem = f"an iframe from http://{host}", "isn't https"
        dev_message = (
            f"Refused to fill vault credential {cred_key!r} into {where}: it {problem}, so the "
            "credentials weren't filled. Vault credentials and cards are only filled into https pages and frames "
            "(or http ones served from localhost, a loopback address or an IP address)."
        )
        agent_message = (
            f"Blocked filling credential {cred_key!r}: {where} {problem}, so the vault "
            "credentials weren't filled. Navigate to the site's https:// page and retry."
        )
        user_message = f"Vault credential {cred_key!r} was not filled because {where} {problem}."
        super().__init__(
            agent_message=agent_message,
            user_message=user_message,
            dev_message=dev_message,
        )


class CrossOriginCredentialError(CredentialReplacementError):
    """Raised when a login credential placeholder targets an element inside a cross-origin or opaque iframe,
    or when the top-level page origin no longer matches the site the credential was resolved for.

    Login credentials are keyed by the top-level page URL and must not be substituted into an untrusted
    cross-origin frame. Messages only report the field type and origins, never credential values or URL paths.
    """

    def __init__(
        self,
        cred_key: str,
        page_origin: str,
        frame_origin: str,
        *,
        in_iframe: bool = True,
    ) -> None:
        self.cred_key: str = cred_key
        self.page_origin: str = page_origin
        self.frame_origin: str = frame_origin
        self.in_iframe: bool = in_iframe

        if not in_iframe:
            dev_message = (
                f"Refused to fill vault credential {cred_key!r} resolved for {page_origin} into top-level page "
                f"{frame_origin}. Re-observe the current page and resolve credentials for it instead of reusing a "
                "credential resolved for another origin."
            )
            agent_message = (
                f"Blocked filling credential {cred_key!r}: the current page ({frame_origin}) does not match the "
                f"origin the credential was resolved for ({page_origin}). Observe the current page and retry."
            )
            user_message = (
                f"Refused to fill vault credential {cred_key!r}: the page origin ({frame_origin}) does not match "
                f"the site it was resolved for ({page_origin})."
            )
        elif frame_origin == "null":
            dev_message = (
                f"Refused to fill vault credential {cred_key!r} for {page_origin} into an opaque or sandboxed iframe. "
                "Login credentials cannot be substituted into sandboxed or data: iframes; open the login page "
                "directly in the main tab."
            )
            agent_message = (
                f"Blocked filling credential {cred_key!r}: the targeted input is inside an opaque or sandboxed iframe "
                f"that does not share the origin of {page_origin}. Do not retry this iframe; use the login form on "
                "the main page or navigate directly to the site's login page."
            )
            user_message = f"Refused to fill vault credential {cred_key!r} into an opaque or sandboxed iframe."
        else:
            dev_message = (
                f"Refused to fill vault credential {cred_key!r} for {page_origin} into cross-origin iframe "
                f"{frame_origin}. Login credentials are only substituted into the top-level document or "
                "same-origin/same-site HTTPS iframes. If you trust this iframe, explicitly allow it on your vault "
                f"with `vault.allow_iframe_origin({frame_origin!r})` (or open the login page directly in the main tab)."
            )
            agent_message = (
                f"Blocked filling credential {cred_key!r}: the targeted input is inside a cross-origin iframe "
                f"({frame_origin}) that does not match {page_origin}. Do not retry this iframe; use the login form "
                "on the main page or navigate directly to the site's login page."
            )
            user_message = f"Refused to fill vault credential {cred_key!r} into cross-origin iframe ({frame_origin})."

        super().__init__(
            agent_message=agent_message,
            user_message=user_message,
            dev_message=dev_message,
        )


# Structured extraction reads the page's text (as markdown), so values that only live in HTML
# attributes never reach the model.
SCRAPE_ATTRIBUTES_HINT = (
    "Note: extraction reads the page's text as markdown, which keeps link URLs with scrape_links=True (and "
    "image src/alt with scrape_images=True) but drops other HTML attributes, so values that only appear in attributes such as "
    "aria-label or data-* (e.g. a star rating) cannot be extracted. Read those with "
    "session.evaluate_js(), e.g. session.evaluate_js(\"JSON.stringify([...document.querySelectorAll('[aria-label]')]"
    ".map(e => e.getAttribute('aria-label')))\")."
)


class ScrapeFailedError(NotteBaseError):
    def __init__(self, error_message: str) -> None:
        super().__init__(
            dev_message=f"Structured data extraction failed: {error_message}. {SCRAPE_ATTRIBUTES_HINT}",
            user_message=f"Failed to extract structured data: {error_message}",
            agent_message=f"Structured data extraction failed: {error_message}. Hint: verify the page contains the expected data or adjust your instructions. {SCRAPE_ATTRIBUTES_HINT}",
            should_retry_later=True,
        )


# Provider errors


class LLMProviderError(NotteBaseError):
    """Base class for LLM provider related errors."""

    pass


class ModelNotFoundError(LLMProviderError):
    def __init__(self, model: str) -> None:
        super().__init__(
            dev_message=f"Model {model} not found",
            user_message=f"The model '{model}' is not available. Please try a different model.",
            agent_message=None,
            should_retry_later=False,
        )


class RateLimitError(LLMProviderError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            dev_message=f"Rate limit exceeded for provider {provider}",
            user_message=(
                "Service is temporarily unavailable due to high traffic. "
                "Please try another model or wait a few minutes."
            ),
            should_retry_later=True,
            agent_message="Rate limit exceeded. Cannot proceed with the request. Please wait 30s before retrying.",
        )


class InvalidAPIKeyError(LLMProviderError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            dev_message=f"Invalid API key for {provider}",
            user_message="Authentication failed. Please check your credentials or upgrade your plan.",
            should_retry_later=False,
            agent_message="Invalid API key. Hint: terminate the current session with a failure status immediately.",
        )


class ContentFilterError(LLMProviderError):
    """The provider refused the request on content-policy grounds (not an authentication failure)."""

    def __init__(self, model: str, detail: str | None = None) -> None:
        reason = f": {detail}" if detail else ""
        super().__init__(
            dev_message=f"The provider of {model} refused the request on content-policy grounds{reason}",
            user_message=f"The LLM provider of {model} refused the request on content-policy grounds.",
            agent_message=None,
            should_retry_later=False,
        )
        self.model: str = model


class ContextWindowExceededError(LLMProviderError):
    def __init__(self, provider: str, current_size: int | None = None, max_size: int | None = None) -> None:
        size_info = ""
        if current_size is not None and max_size is not None:
            size_info = f" Current size: {current_size}, Maximum size: {max_size}."
        super().__init__(
            dev_message=f"Context window exceeded for provider {provider}.{size_info}",
            user_message="The input is too long for this model to process. Please reduce the length of your input.",
            should_retry_later=False,
            agent_message=(
                "Context window exceeded, there is too much information to process. Go back or try another URL."
            ),
        )


class InsufficentCreditsError(LLMProviderError):
    def __init__(self) -> None:
        super().__init__(
            dev_message="Insufficient credits for LLM provider. Please check your account and top up your credits.",
            user_message="Sorry, Notte failed to generate a valid response for your request this time.",
            should_retry_later=True,
            agent_message=(
                "Insufficient credits. Hint: terminate the current session with a failure status immediately."
            ),
        )


class ModelDoesNotSupportImageError(LLMProviderError):
    def __init__(self, model: str) -> None:
        super().__init__(
            dev_message=(
                f"Model {model} does not support vision / image as input. "
                "Please set `use_vision=False` in the `Agent` constructor."
                " or use a model that supports vision (e.g. openai/gpt-4o)"
            ),
            user_message="The model does not support images.",
            agent_message=None,
        )


class MissingAPIKeyForModel(LLMProviderError):
    def __init__(self, model: str, api_key_variables: str = "NOTTE_LLM_API_KEY or OPENROUTER_API_KEY") -> None:
        super().__init__(
            dev_message=(f"The LLM {model} does not have an associated API key. Set {api_key_variables}."),
            user_message="The selected model does not have an associated API key",
            agent_message=None,
        )


class InvalidJsonResponseForStructuredOutput(LLMProviderError):
    def __init__(self, model: str, error_msg: str) -> None:
        super().__init__(
            dev_message=f"Invalid JSON response for structured output for model {model}. Error message: {error_msg}",
            user_message=f"The model returned an invalid JSON response for structured output. Error message: {error_msg}",
            agent_message=None,
        )


class UnsupportedResponseSchemaError(LLMProviderError):
    def __init__(self, model: str, error_msg: str) -> None:
        super().__init__(
            dev_message=f"Provider for model {model} rejected the structured output schema. Error message: {error_msg}",
            user_message="The model provider does not support this structured output schema.",
            agent_message=None,
        )
