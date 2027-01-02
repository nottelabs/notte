# The guards of `run_act` (freshness check right before acting, a decision used at most once, the
# written text reused when a stale page forces a new decision, the last 10 actions as history) are
# adapted from jev-ultrafast (`jev_ultrafast/agent.py`), Copyright (c) 2026 Browser Use, MIT License
# (see `LICENSE-jev-ultrafast`).
"""The `act()` / `choose()` / `check()` flow, independent of how a session is driven.

A session plugs in through an `ActDriver` (observe, re-check, execute); the decider answers.

`act(instruction)`:
1. observe the page (or use the given observation);
2. ask the decider the operation + target questions, validate the answers strictly;
3. DONE / BLOCKED / low confidence: return (BLOCKED raises `NoActionFoundError` by default);
4. TYPE_TEXT: ask the writer for the text, then substitute the caller's `{{variables}}`;
5. `dry_run`: return the action as `proposed`;
6. re-check the page: if the target changed since the observation, decide again once (reusing the
   written text for the same field), then give up with `stale`; the decision is never reused;
7. execute, and record the action in the session's history (last 10, sent as `recent_actions`), with the
   error class when it failed. A WAIT waits for the page to change, up to `WAIT_MS`.

An invalid answer (decision or field value) is asked again once; a second invalid answer blocks.
"""

import asyncio
import hashlib
import json
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

import notte_core.act.prompts as prompts
from notte_core.act.errors import InvalidDecisionError, NoActionFoundError
from notte_core.act.privacy import ActPrivacy
from notte_core.act.space import (
    WAIT_MS,
    ActSpace,
    Decision,
    LabelMode,
    ObservedPage,
    Readback,
    Target,
    TypedValue,
    accessible_names,
    act_questions,
    build_act_space,
    changed_beyond,
    compact,
    covered_by_dialog,
    field_context,
    field_errors,
    find_field,
    interpret,
    label_mode,
    needs_text,
    optional_field,
    page_state,
    page_text,
    readback,
    same_typed_value,
    shown_value,
    substitute_variables,
    target_action,
    undeclared_variables,
    validate_answer,
)
from notte_core.act.types import (
    ActResult,
    ActTimings,
    Answer,
    Answers,
    Choice,
    Decider,
    DecisionState,
    PageState,
    Question,
    WriteContext,
)
from notte_core.actions import BaseAction, CheckAction, FillAction, InteractionAction
from notte_core.credentials.base import (
    CardCVVField,
    CardFullExpirationField,
    CardHolderField,
    CardNumberField,
    CredentialField,
    EmailField,
    MFAField,
    PasswordField,
    UserNameField,
)
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import ContentFilterError, FileChooserOpenedError, TextNotKeptError
from notte_core.observation import ExecutionResult, Observation

HISTORY_SIZE = 10
# the letters and digits of a protected value in a row that a field's value must not show in the history (`field_value`)
PROTECTED_RUN = 4
# how long act() takes to answer a dialog its action opened (one decision, and a prompt's text): the page waits
DIALOG_ANSWER_S = 30
WRITER_HISTORY_SIZE = 6
WRITER_PAGE_TEXT_LENGTH = 6_000
# the other fields with a value sent to the writer (`page.fields`), the closest to the target
WRITER_FIELDS = 12
# the elements right after the target sent to the writer (`page.next_controls`)
WRITER_NEXT_CONTROLS = 4
# the `error` of a history entry for a field the writer had no value for (nothing was typed)
NO_VALUE = "NoValueFromInstruction"
# the fields one act() call skips because the writer had no value for them, before it gives up (blocked)
MAX_SKIPPED_FIELDS = 4
# the observations a skip lasts (more than one call can make): then the field is offered again, as the writer's "no
# value" can be wrong (an "Address finder" the goal's address goes in)
SKIP_OBSERVATIONS = MAX_SKIPPED_FIELDS + 2
# the times a field rejects one value (the same digits or text in any layout) before act takes it as refused by the
# page (`ActHistory.refused`): one rejection is retried in another form (a national phone format), as the page can
# want one
REJECTION_LIMIT = 2


@dataclass(frozen=True)
class JsDialog:
    """A JavaScript dialog an action opened: `alert`, `confirm`, `prompt` or `beforeunload` (leaving the page)."""

    kind: str
    message: str
    # the text a prompt shows in its field
    default: str = ""


# accept the dialog or dismiss it, and the text a prompt is accepted with (None: its default)
DialogAnswer = tuple[bool, str | None]


class ActDriver(Protocol):
    """How `run_act` reads and drives one session."""

    @property
    def has_vault(self) -> bool:
        """A vault is attached: credential fields get vault placeholders, swapped for secrets at execution."""
        ...

    def secret_replacements(self) -> Mapping[str, str]:
        """Credential values the vault already typed in this session, mapped to their placeholders: they are
        masked in every model request (the live state reads field values back)."""
        ...

    async def observe(self, observation: Observation | None) -> ObservedPage:
        """Observe the page (or wrap `observation`, already taken on the current page), and record
        what `is_fresh` will compare against."""
        ...

    async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:
        """Right before acting: the page still matches `page` (same URL and, for an element target,
        the same element under the same id; with `focus`, the same focused element). As cheap as the
        session allows."""
        ...

    async def execute(
        self,
        action: BaseAction,
        raise_on_failure: bool,
        *,
        dialogs: Callable[[JsDialog], Awaitable[DialogAnswer]] | None = None,
    ) -> ExecutionResult:
        """Execute `action`. A JavaScript dialog it opens is answered by `dialogs` (dismissed without, as by
        `execute()`)."""
        ...

    async def wait_for_change(self, timeout_ms: int, raise_on_failure: bool) -> ExecutionResult:
        """Wait until the page changes (DOM change or navigation), at most `timeout_ms` (`notte_core.act.wait`).
        A failed wait raises, like `execute`, with `raise_on_failure`."""
        ...


@dataclass
class TypedText:
    """Text a TYPE_TEXT put in a field, while nothing submitted it (see `ActHistory`)."""

    # the field's accessible name and the text typed (variables substituted): how the field is found again
    name: str
    value: str
    url: str
    # the page typed on, until the next observation tells whether typing alone changed the page (a live filter)
    before: ObservedPage | None
    # the field's id on the page typed on, then on the last observed page
    element_id: str
    selectors: NodeSelectors | None = None


@dataclass(frozen=True)
class SkippedField:
    """A field the writer had no value for (an optional "Address line 2", a "County" the goal does not give, a field
    already holding what the goal gives): not offered to TYPE_TEXT again while it holds the same value on the same
    URL, in this act() call and the next ones with the same instruction."""

    name: str
    url: str
    element_id: str
    # the instruction the writer had no value from: another one can give the field a value
    instruction: str = ""
    selectors: NodeSelectors | None = None
    # the field's value when it was skipped ("" when empty): a field whose value changed since is offered again
    value: str = ""
    # `ActHistory.observations` when it was skipped (see `SKIP_OBSERVATIONS`)
    at: int = 0


@dataclass(frozen=True)
class RefusedField:
    """A field that kept its error for one value typed `REJECTION_LIMIT` times, in any layout: the page refuses that
    value (`value`, unmasked, never sent). On the same URL, for the same instruction and variables, that value is not
    typed in it again in any layout; a required field stays offered for another value the goal gives (a backup phone
    number), an optional one is left empty (offered only to empty it while it still holds text)."""

    field_key: str
    url: str
    instruction: str | None
    bindings: str | None
    value: str = field(default="", repr=False)


@dataclass
class ActHistoryEntry:
    action: str
    kind: str
    text: str | None
    fingerprint: str
    page_changed: bool | None = None
    # filled in by the next observation; False when it cannot be known (see `ActHistory`)
    pending: bool = True
    # the error class of a failed execution (never its message: it can quote page content or values)
    error: str | None = None
    # a TYPE_TEXT whose text is not submitted yet
    typed: TypedText | None = None
    # The page read before this action, exposed in history only after leaving it.
    page: PageState | None = None
    left_page: bool = False
    # raw URL used only to detect navigation; `page` is masked for model requests
    source_url: str | None = field(default=None, repr=False)
    # the JavaScript dialogs the action opened, and how act() answered them (masked)
    dialogs: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    # the field a TYPE_TEXT typed in (`_typed_field`): the writer is told what was typed there before
    field_key: str | None = None
    # the fields the page marked invalid or showed an error for once the action ran (`field_errors`, unmasked):
    # why a Continue did not go on
    field_errors: list[str] = field(default_factory=list[str])
    # the value the browser got (`text` with the variables substituted, unmasked): compared, never sent
    typed_value: str | None = field(default=None, repr=False)
    # what that field held at the next observation (unmasked; None when not found) and how it compares with what was
    # typed (`readback`): the page can reformat, cut, replace or clear it ("11000" for "110 00", a phone mask)
    holds: str | None = field(default=None, repr=False)
    readback: Readback | None = None
    # the target key of the action (`B1`, `I2:3`), None for a control
    target: str | None = None
    # the instruction the action ran for: another instruction is offered it again (see `ActHistory.no_effect`)
    instruction: str | None = field(default=None, repr=False)
    # the tab's position in its history when the action ran (`ObservedPage.history_index`): a GO_BACK that moved it
    # did something, though the page can look the same
    history_index: int | None = field(default=None, repr=False)
    # a dialog covered the page the action ran on (`covered_by_dialog`)
    dialog_before: bool = field(default=False, repr=False)
    # none did, and one covers the page observed next on the same URL: the action opened it, and the dialog is its
    # result (an "Added to cart" holding "Checkout"), filled in by that observation
    opened_dialog: bool = False
    # a TYPE_TEXT not run: the field already held exactly the text to type (`_already_filled`)
    already_filled: bool = False
    # the variables that text was compared with (`_bindings`, a digest): the same instruction with other values types
    # in the field again (`no_effect`)
    bindings: str | None = field(default=None, repr=False)
    # a TYPE_TEXT whose field still showed an error when act typed in it again: the page rejected this text
    rejected: bool = False
    # an action that can submit typed text (`ActHistory.acted`) ran after this TYPE_TEXT: the page checked the field
    submitted: bool = False


# operations that are expected to leave the fingerprint unchanged (it ignores the scroll position)
_UNTRACKED = ("WAIT", "SCROLL_DOWN", "SCROLL_UP")
# keys pressed in the focused field: what they do depends on the focus, which the fingerprint ignores
_FOCUSED_KEYS = ("PRESS_ENTER", "CLOSE_SUGGESTIONS")
# an action that failed this many times with the same error on one page is not offered again there (`no_effect`):
# once can be bad luck (a click that timed out), twice the same way is how the element answers (typing into a
# dropdown that is not a text field)
FAILURE_LIMIT = 2
# both click a button: one that changed nothing is not offered as the other either
_CLICKS = ("CLICK", "CLOSE_DIALOG")

# clicking these does not submit what was typed in a field
_FORM_ROLES = ("textbox", "combobox", "checkbox", "radio", "select")


@dataclass
class ActHistory:
    """The last `act()` actions of a session, sent to the decider as `recent_actions`.

    `page_changed` is filled in by the next observation (comparing page fingerprints), so it costs no
    extra observation. A fill on a driver without live state leaves it unknown.

    Text typed in a field is `submitted: false` (in the history and on the field) while nothing submitted it: no
    PRESS_ENTER, GO_BACK or click on anything but a form field since, the URL is the same and the field still holds
    the text. A field that applies its text as it is typed (a live filter changing the URL or the page) is not.
    """

    entries: deque[ActHistoryEntry] = field(default_factory=lambda: deque(maxlen=HISTORY_SIZE))
    privacy: ActPrivacy = field(default_factory=ActPrivacy, repr=False)
    skipped: list[SkippedField] = field(default_factory=list[SkippedField])
    refused_fields: list[RefusedField] = field(default_factory=list[RefusedField])
    observations: int = 0

    def observed(self, page: ObservedPage) -> None:
        self.observations += 1
        # a field skipped on another page is forgotten (a field of the same name there is another field), and a skip
        # lasts `SKIP_OBSERVATIONS`
        self.skipped = [
            skipped
            for skipped in self.skipped
            if skipped.url == page.url and self.observations - skipped.at <= SKIP_OBSERVATIONS
        ]
        self.refused_fields = [refused for refused in self.refused_fields if refused.url == page.url]
        if len(self.entries) > 0 and self.entries[-1].pending:
            self.entries[-1].page_changed = page.fingerprint != self.entries[-1].fingerprint
            self.entries[-1].pending = False
            # masked here, before names and messages are cut to their display length (a protected value across the
            # cut would keep its start); a message the browser cut can end with a protected value's start, which only
            # `cut_text` masks. Kept in the history, sent again while the page no longer shows it: read from the
            # states as the models are told them, a vault secret the message reformatted masked too
            self.entries[-1].field_errors = field_errors(
                page,
                display_text=self.privacy.text,
                display_cut=self.privacy.cut_text,
                shown_states=self.privacy.states(page.states),
            )
            source_url = self.entries[-1].source_url
            self.entries[-1].left_page = source_url is not None and source_url != page.url
            self._read_back(self.entries[-1], page)
        # On every observation, one after a skipped field too: only the last action is said to have opened the dialog
        # now over the page, an earlier one's dialog was closed or replaced since (a protection upsell declined, then
        # the confirmation). A dialog that shows during WAITs is the result of the action before them (a click whose
        # request answered late), not of a WAIT, nor of a field skipped without typing (`NO_VALUE`, `already_filled`:
        # nothing ran).
        entries = list(self.entries)
        waits = 0
        while waits < len(entries) and (
            entries[-1 - waits].kind == "WAIT"
            or entries[-1 - waits].error == NO_VALUE
            or entries[-1 - waits].already_filled
        ):
            waits += 1
        opener = entries[-1 - waits] if waits < len(entries) else None
        for entry in entries:
            entry.opened_dialog = False
        if opener is not None:
            opener.opened_dialog = (
                not opener.dialog_before
                and not any(e.left_page for e in entries[len(entries) - 1 - waits :])
                # still on the page the action ran on: a click whose navigation ended later opened another page
                and (opener.source_url is None or opener.source_url == page.url)
                and covered_by_dialog(page.description)
            )
        for entry in self.entries:
            if entry.typed is not None:
                entry.typed = _still_typed(entry.typed, page)
        self._find_refused(page)

    def retyping(self, page: ObservedPage, field_key: str) -> None:
        """act types in the field `field_key` of `page` again: the text typed there before was rejected if the field
        still shows an error (the decider saw it and typed again)."""
        previous = [a for a in _attempts(self.entries, field_key) if a.error is None]
        if previous and _shows_error(page, _find_field(page, field_key)):
            previous[-1].rejected = True

    def _find_refused(self, page: ObservedPage) -> None:
        """Records the fields of `page` that rejected one value `REJECTION_LIMIT` times (`RefusedField`): the last text
        typed in the field, rejected earlier in the same or another layout (`same_typed_value`), while the field still
        shows an error. The last text counts once an action that can submit it ran after it with the error still shown:
        a form checked on submit keeps the error of an earlier text until then, though typing in another field or
        scrolling ran in between. Every value typed in the field is counted, not only the last one (rejected twice,
        then another value typed), and only fills that ran: one that failed typed nothing the page could reject."""
        entries = list(self.entries)
        for field_key in {e.field_key for e in entries if e.field_key is not None}:
            attempts = [a for a in _attempts(entries, field_key) if a.error is None and a.typed_value]
            if not attempts:
                continue
            last = attempts[-1]
            showing = _shows_error(page, _find_field(page, field_key))
            values: list[str] = []
            for attempt in attempts:
                assert attempt.typed_value is not None
                if not any(same_typed_value(attempt.typed_value, value) for value in values):
                    values.append(attempt.typed_value)
            for value in values:
                if not same_typed_value(value, value):
                    # no letters or digits left to compare ("0", "--"): never counted as one value typed again
                    continue
                group = [a for a in attempts if same_typed_value(a.typed_value or "", value)]
                newest = group[-1]
                record = RefusedField(
                    field_key=field_key,
                    url=page.url,
                    instruction=newest.instruction,
                    bindings=newest.bindings,
                    value=value,
                )
                if any(
                    r.field_key == field_key
                    and r.url == record.url
                    and r.instruction == record.instruction
                    and r.bindings == record.bindings
                    and same_typed_value(r.value, record.value)
                    for r in self.refused_fields
                ):
                    continue
                rejected = [
                    attempt
                    for attempt in group
                    if (attempt.rejected or (attempt is last and last.submitted and showing))
                    and attempt.instruction == newest.instruction
                    and attempt.bindings == newest.bindings
                ]
                if len(rejected) >= REJECTION_LIMIT:
                    self.refused_fields.append(record)

    def refused(self, page: ObservedPage, instruction: str, variables: Mapping[str, str]) -> dict[str, str]:
        """The fields of `page` whose page refused the goal's value for `instruction` and `variables` (`RefusedField`),
        by id, with what the decider is told about them: an optional one is left empty (emptied first while it still
        holds text, `prompts.REFUSED_CLEAR`), a required one cannot take the goal's value."""
        bindings = _bindings(variables)
        refused: dict[str, str] = {}
        for record in self.refused_fields:
            action = _find_field(page, record.field_key)
            if action is None or record.instruction != instruction or record.bindings != bindings:
                continue
            state = page.states.get(action.id)
            if (
                state is not None
                and state.value
                and not same_typed_value(state.value, record.value)
                and not _shows_error(page, action)
            ):
                # the field took another value (the goal's backup): it no longer refuses anything
                continue
            if not optional_field(page, action.id):
                refused[action.id] = prompts.REFUSED_REQUIRED
                continue
            holds = state is not None and bool(state.value or state.filled)
            refused[action.id] = prompts.REFUSED_CLEAR if holds else prompts.REFUSED_OPTIONAL
        return refused

    def refused_values(
        self, page: ObservedPage, instruction: str, variables: Mapping[str, str]
    ) -> dict[str, list[str]]:
        """The values the fields of `page` refused for `instruction` and `variables` (`RefusedField`), by element id."""
        bindings = _bindings(variables)
        values: dict[str, list[str]] = {}
        for record in self.refused_fields:
            action = _find_field(page, record.field_key)
            if action is not None and record.instruction == instruction and record.bindings == bindings:
                values.setdefault(action.id, []).append(record.value)
        return values

    def acted(self, operation: str, target: Target | None) -> None:
        """After `operation` ran successfully: one that can submit typed text ends the tracking of every typed field."""
        click = operation in ("CLICK", "CLOSE_DIALOG") and (target is None or target.role not in _FORM_ROLES)
        if click or operation in ("PRESS_ENTER", "GO_BACK"):
            for entry in self.entries:
                entry.typed = None
                # a fill that failed typed nothing: nothing of it was submitted
                entry.submitted = entry.submitted or entry.error is None

    def typed(self, typed: TypedText) -> None:
        """`typed` was just typed: it replaces what was typed earlier in the same field."""
        for entry in self.entries:
            previous = entry.typed
            if previous is None or previous.url != typed.url:
                continue
            same = (
                previous.selectors == typed.selectors
                if typed.selectors is not None
                else (previous.element_id, previous.name) == (typed.element_id, typed.name)
            )
            if same:
                entry.typed = None

    def skip(self, page: ObservedPage, target: Target, instruction: str) -> None:
        """The writer had no value for the field `target` of `page` from `instruction`."""
        action = next((action for action in page.actions if action.id == target.element_id), None)
        name = accessible_names(page).get(target.element_id, target.label)
        selectors = None if action is None else action.selectors
        self.skipped.append(
            SkippedField(
                name=name,
                url=page.url,
                element_id=target.element_id,
                instruction=instruction,
                selectors=selectors,
                value=_field_value(page, target.element_id),
                at=self.observations,
            )
        )

    def no_text(self, page: ObservedPage, instruction: str) -> set[str]:
        """The ids, on `page`, of the fields skipped for `instruction` that still hold the value they held when skipped
        (a field whose value changed since is offered again)."""
        return {element_id for skipped, element_id in self._skipped_on(page) if skipped.instruction == instruction}

    def unskip(self, page: ObservedPage, element_id: str) -> None:
        """The decider clicked the field `element_id` of `page`: it takes it for the next step, so a skip of it (the
        writer's "no value" can be wrong) ends."""
        dropped = [skipped for skipped, id in self._skipped_on(page, any_value=True) if id == element_id]
        self.skipped = [skipped for skipped in self.skipped if skipped not in dropped]

    def _skipped_on(self, page: ObservedPage, *, any_value: bool = False) -> list[tuple[SkippedField, str]]:
        """The skipped fields found on `page` with the value they held when skipped (with `any_value`, whatever they
        hold now), with their ids there."""
        if not self.skipped:
            return []
        names = accessible_names(page)
        found: list[tuple[SkippedField, str]] = []
        for skipped in self.skipped:
            if skipped.url != page.url:
                continue
            for action in page.actions:
                if skipped.selectors is not None:
                    if action.selectors != skipped.selectors:
                        continue
                elif action.id != skipped.element_id:
                    continue
                if names.get(action.id, skipped.name) != skipped.name:
                    continue
                if any_value or _field_value(page, action.id) == skipped.value:
                    found.append((skipped, action.id))
        return found

    def _read_back(self, entry: ActHistoryEntry, page: ObservedPage) -> None:
        """What the field a TYPE_TEXT typed in holds on the page observed next, compared there (with the field's
        options, as the element is): the element and the history entry say the same."""
        typed = _typed_value(entry)
        action = None if typed is None else _find_field(page, entry.field_key)
        if typed is None or action is None:
            return
        state = page.states.get(action.id)
        # shown to the model: a part of a vault secret the page spread over several fields is masked
        entry.holds = shown_value(self.privacy.states(page.states).get(action.id))
        entry.readback = readback(typed, state, self.privacy.text)

    def _field_value(self, entry: ActHistoryEntry) -> dict[str, Any]:
        """What the field of a TYPE_TEXT holds when it is not what was typed (`field_value`), and whether that is the
        same value in the page's own format (`reformatted`)."""
        if entry.holds is None or entry.readback not in ("reformatted", "changed"):
            return {}
        if entry.readback == "reformatted":
            typed = _typed_value(entry)
            if typed is not None and self._protected(typed):
                # the page's format of a protected value (a card number with spaces) is not the literal the masking
                # knows: the value is shown as what was typed, a variable or a vault placeholder
                return {"field_value": self.privacy.text(typed.text), "reformatted": True}
            return {"field_value": self.privacy.text(entry.holds), "reformatted": True}
        typed = _typed_value(entry)
        if typed is not None and self._protected(typed):
            # a protected value the page cut keeps its start: masked as a cut value is. One the page also formatted
            # ("4111 1111 1111 1111" of a card number) is not a literal the masking knows: the placeholder is shown
            masked = self.privacy.cut_text(entry.holds)
            if self._shows_protected(masked):
                return {"field_value": self.privacy.text(typed.text)}
            return {"field_value": masked}
        return {"field_value": self.privacy.text(entry.holds)}

    def _shows_protected(self, text: str) -> bool:
        """`text` still shows part of a protected value: `PROTECTED_RUN` of its letters and digits in a row, whatever
        the page put between them."""
        shown = compact(text)
        for literal in self.privacy.replacements:
            key = compact(literal)
            if any(key[i : i + PROTECTED_RUN] in shown for i in range(len(key) - PROTECTED_RUN + 1)):
                return True
        return False

    def _protected(self, typed: TypedValue) -> bool:
        """`typed` holds a protected value: a variable the browser got substituted, or a vault placeholder."""
        placeholders = set(self.privacy.replacements.values())
        return typed.text != typed.value or any(placeholder in typed.text for placeholder in placeholders)

    def typed_values(self, page: ObservedPage) -> dict[str, TypedValue]:
        """What act last typed in each field of `page`, by id (see `typed_before`)."""
        typed: dict[str, TypedValue] = {}
        for action in page.actions:
            if action.selectors is None:
                continue
            key = _field_key(page.url, action.selectors.model_dump_json())
            # a clear ("" typed) counts: a page that puts a value back changed what act did. So does a fill that
            # failed because the field did not keep the text: what it holds is what to write differently
            entry = next((e for e in reversed(self.entries) if e.field_key == key and e.text is not None), None)
            value = None if entry is None else _typed_value(entry)
            if value is not None:
                typed[action.id] = replace(value, protected=self._protected(value))
        return typed

    def typed_before(self, field_key: str) -> str | None:
        """The text act last typed in the field `field_key` (`_typed_field`), if any, a fill that failed included: a
        field that did not keep the text rejected it, and the writer is told not to write it again."""
        return next((e.text for e in reversed(self.entries) if e.field_key == field_key and e.text), None)

    def no_effect(
        self, page: ObservedPage, instruction: str, variables: Mapping[str, str] | None = None
    ) -> set[tuple[str, str | None]]:
        """The (operation, target key) of the recent actions for `instruction` that ran on the very page state of
        `page` (same fingerprint) and left it unchanged: offered again, the decider picked them again and again (a
        click on a focused field, a button a form error keeps from submitting, a value the field already holds).
        Scrolls and WAIT are left out: the fingerprint ignores the scroll position, and a wait is expected to change
        nothing. So is a key pressed in the focused field (Enter, Escape) followed by an action that can move the
        focus, which the fingerprint ignores (a click, not a scroll or another key), and a GO_BACK that moved the tab
        back in its history (`history_index`). So is an action that failed (a click that timed out can work when tried
        again), unless it opened a file chooser, which it opens again; one that failed twice the same way is in
        `repeated_failures`. So is a field skipped as already filled with other `variables`: their new values are typed
        in it."""
        entries = list(self.entries)
        bindings = _bindings(variables or {})
        return {
            (kind, e.target)
            for i, e in enumerate(entries)
            if e.page_changed is False
            and (e.error is None or e.error == FileChooserOpenedError.__name__)
            and e.instruction == instruction
            and e.fingerprint == page.fingerprint
            and e.kind not in _UNTRACKED
            and not (e.already_filled and e.bindings != bindings)
            # a GO_BACK that moved the tab back in its history did something: an app can push entries for one URL
            # and page, and the page it opened before is further back
            and not (e.kind == "GO_BACK" and e.history_index != page.history_index)
            and (
                e.kind not in _FOCUSED_KEYS
                or all(later.kind in _UNTRACKED or later.kind in _FOCUSED_KEYS for later in entries[i + 1 :])
            )
            for kind in (_CLICKS if e.kind in _CLICKS else (e.kind,))
        }

    def repeated_failures(self, page: ObservedPage, instruction: str) -> set[tuple[str, str | None]]:
        """The (operation, target key) of the actions for `instruction` that failed `FAILURE_LIMIT` times with the
        same error on the very page state of `page`: trying again fails again (typing "03" and "12" into a dropdown
        that is not a text field). One failure can be bad luck (a click that timed out): it is offered again. So is a
        field that did not keep the text (`TextNotKeptError`): it rejected that value, and the writer writes it in
        another form (`RETRY_TYPED`)."""
        entries = list(self.entries)
        # a click and a dialog close on one element are one click (as in `no_effect`)
        failures = Counter(
            ("CLICK" if e.kind in _CLICKS else e.kind, e.target, e.error)
            for i, e in enumerate(entries)
            if e.error is not None
            and e.error != TextNotKeptError.__name__
            and e.instruction == instruction
            and e.fingerprint == page.fingerprint
            and e.kind not in _UNTRACKED
            # a key pressed in the focused field, followed by an action that can move the focus (as in `no_effect`)
            and (
                e.kind not in _FOCUSED_KEYS
                or all(later.kind in _UNTRACKED or later.kind in _FOCUSED_KEYS for later in entries[i + 1 :])
            )
        )
        return {
            (kind, target)
            for (operation, target, _), count in failures.items()
            if count >= FAILURE_LIMIT
            for kind in (_CLICKS if operation in _CLICKS else (operation,))
        }

    def acted_since_observed(self) -> bool:
        """An action other than a WAIT ran since the last observation (the next one tells what it changed)."""
        return len(self.entries) > 0 and self.entries[-1].pending and self.entries[-1].kind != "WAIT"

    def failed_scrolls(self, page: ObservedPage) -> set[str]:
        """The scroll directions that failed on `page` as its newest actions (WAITs aside): the page cannot scroll
        that way, and trying again fails again. Any other action may have moved the page (a scroll that worked, a
        click that scrolled an element into view), which the fingerprint does not show, so the directions that failed
        before it may work again."""
        failed: set[str] = set()
        for entry in reversed(self.entries):
            if entry.kind == "WAIT":
                continue
            if entry.fingerprint != page.fingerprint or entry.kind not in ("SCROLL_DOWN", "SCROLL_UP"):
                break
            if entry.error is None:
                break
            failed.add(entry.kind)
        return failed

    def unsubmitted(self) -> set[str]:
        """The ids, on the last observed page, of the fields holding typed text not submitted yet."""
        return {e.typed.element_id for e in self.entries if e.typed is not None and e.typed.before is None}

    def recent(self, limit: int = HISTORY_SIZE) -> list[dict[str, Any]]:
        # The page an action left is `previous_page`: under `page`, deciders read it as the page the action led to
        # and doubt the current one (a goal page opened by a click looked unopened).
        return [
            {"action": e.action, "kind": e.kind, "text": e.text, "page_changed": e.page_changed}
            | ({} if e.error is None else {"error": e.error})
            | ({} if not e.field_errors else {"field_errors": list(e.field_errors)})
            | self._field_value(e)
            | ({} if e.typed is None or e.typed.before is not None else {"submitted": False})
            | ({} if not e.left_page or e.page is None else {"previous_page": e.page.model_dump()})
            | ({} if not e.dialogs else {"dialogs": list(e.dialogs)})
            | ({} if not e.opened_dialog else {"opened_dialog": True})
            | ({} if not e.already_filled else {"already_filled": prompts.ALREADY_FILLED})
            for e in list(self.entries)[-limit:]
        ]


def _attempts(entries: Sequence[ActHistoryEntry], field_key: str) -> list[ActHistoryEntry]:
    """The TYPE_TEXT actions that typed in the field `field_key`, a clear and a failed fill included, oldest first."""
    return [e for e in entries if e.field_key == field_key and e.typed_value is not None]


def _shows_error(page: ObservedPage, action: InteractionAction | None) -> bool:
    """The page marks the field `action` invalid or shows an error for it (`ElementState.invalid` / `error`)."""
    state = None if action is None else page.states.get(action.id)
    return state is not None and bool(state.invalid or state.error)


def _typed_value(entry: ActHistoryEntry) -> TypedValue | None:
    """What a TYPE_TEXT typed, a clear ("") and a failed fill included (None for any other entry): a fill fails when
    the field does not keep the text, and what the field holds then tells why."""
    if entry.field_key is None or entry.text is None or entry.typed_value is None:
        return None
    return TypedValue(text=entry.text, value=entry.typed_value)


def _find_field(page: ObservedPage, field_key: str | None) -> InteractionAction | None:
    """The field `field_key` (`_typed_field`) on `page`, found by its selectors. A field without selectors is not
    found: its id and label are a position, which can be another field once the page re-rendered."""
    if field_key is None:
        return None
    return next(
        (
            action
            for action in page.actions
            if action.selectors is not None and _field_key(page.url, action.selectors.model_dump_json()) == field_key
        ),
        None,
    )


def _still_typed(typed: TypedText, page: ObservedPage) -> TypedText | None:
    """`typed` on the newly observed `page`, or None once it is submitted or applied: the URL changed, the field no
    longer holds the text, or (on the first observation after typing) typing changed the page beyond the field."""
    if page.url != typed.url:
        return None
    element_id = find_field(page, typed.name, typed.value, selectors=typed.selectors)
    if element_id is None:
        return None
    if typed.before is not None:
        before = typed.before.states.get(typed.element_id)
        values = [typed.value, "" if before is None or before.value is None else before.value]
        if changed_beyond(typed.before, page, typed.element_id, values):
            return None
    return replace(typed, before=None, element_id=element_id)


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


# the vault placeholders the field writer answers for credential fields, by field kind
_CREDENTIAL_FIELDS: dict[str, type[CredentialField]] = {
    "an email": EmailField,
    "a username": UserNameField,
    "a password": PasswordField,
    "a 2FA code": MFAField,
    "a card holder name": CardHolderField,
    "a card number": CardNumberField,
    "a card CVV": CardCVVField,
    "a card expiration date": CardFullExpirationField,
}


def _credentials(has_vault: bool) -> list[str]:
    if not has_vault:
        return []
    return [
        f"To fill in {kind}, use the value '{field.placeholder_value}'" for kind, field in _CREDENTIAL_FIELDS.items()
    ]


@dataclass
class _Run:
    instruction: str
    started: float = field(default_factory=time.perf_counter)
    timings: ActTimings = field(default_factory=ActTimings)
    model: str | None = None

    def result(self, **fields: Any) -> ActResult:
        self.timings.total_ms = _ms(self.started)
        return ActResult(instruction=self.instruction, model=self.model, timings=self.timings, **fields)


async def run_act(
    driver: ActDriver,
    decider: Decider,
    history: ActHistory,
    instruction: str,
    *,
    variables: Mapping[str, str] | None = None,
    dry_run: bool = False,
    min_confidence: float = 0.0,
    observation: Observation | None = None,
    raise_on_failure: bool = True,
) -> ActResult:
    run = _Run(instruction=instruction)
    variables = dict(variables or {})
    history.privacy.remember(variables)
    labels = label_mode()
    # text written for a field, reused if a stale page forces a new decision on the same field (`_field_identity`)
    written: dict[tuple[str, ...], str] = {}
    # a decision taken again after a stale page (once), and the fields skipped for want of a value
    stale_retries = 0
    skipped = 0

    while True:
        step = time.perf_counter()
        page = await driver.observe(observation if stale_retries + skipped == 0 else None)
        run.timings.observe_ms += _ms(step)
        # the secrets the vault typed so far, the last action's included, before `observed`, which masks what the
        # page shows after it (`field_errors`) and compares a field with what the vault typed in it
        history.privacy.remember_secrets(driver.secret_replacements())
        history.observed(page)
        # the fields that refused the goal's value: an optional one is left empty (offered only to empty it), a
        # required one stays offered for another value the goal gives, never the refused one (checked once written)
        refused = history.refused(page, instruction, variables)
        clear = {element_id for element_id, told in refused.items() if told == prompts.REFUSED_CLEAR}
        left_empty = {element_id for element_id, told in refused.items() if told == prompts.REFUSED_OPTIONAL}

        space = build_act_space(
            page,
            display_text=history.privacy.text,
            labels=labels,
            display_cut=history.privacy.cut_text,
            # the titles around an element, read from the page's DOM: its own text
            display_context=history.privacy.shown,
            # a select's options are the page's own text too
            display_option=history.privacy.shown,
            shown_states=history.privacy.states(page.states),
            # the fields the writer had no value for (in this call or an earlier one), not offered to TYPE_TEXT
            no_text=history.no_text(page, instruction) | left_empty,
            refused=refused,
            unsubmitted=history.unsubmitted(),
            # what act typed in the fields: a field holding another form of it shows what was typed
            typed=history.typed_values(page),
            no_effect=history.no_effect(page, instruction, variables),
            # what failed twice the same way on this page: not offered again, checkboxes included
            failed=history.repeated_failures(page, instruction),
        )
        # a scroll that failed on this very page fails again: not offered until the page changes
        for operation in history.failed_scrolls(page):
            _ = space.controls.pop(operation, None)
        model_page = history.privacy.page(page)
        state = DecisionState(
            page=page_state(model_page, labels, history.privacy.shown_masked, viewport_only=True),
            elements=space.elements,
            recent_actions=history.privacy.payload(history.recent()),
        )
        step = time.perf_counter()
        questions = act_questions(space, history.privacy.text(instruction))
        try:
            decision = await _decide(decider, state, questions, space, run)
        except InvalidDecisionError as e:
            run.timings.decide_ms += _ms(step)
            return _invalid(run, e, raise_on_failure, page.fingerprint)
        run.timings.decide_ms += _ms(step)
        common: dict[str, Any] = dict(
            fingerprint=page.fingerprint,
            operation=decision.operation,
            target=None if decision.target is None else decision.target.key,
            confidence=decision.confidence,
            probabilities=decision.probabilities,
            operation_probabilities=dict(decision.operation_answer.probabilities),
        )

        if decision.operation == "DONE":
            return run.result(status="done", message="The decider found the instruction satisfied.", **common)
        if decision.operation == "BLOCKED" or decision.confidence < min_confidence:
            reason = (
                "the decider found no operation that can make progress"
                if decision.operation == "BLOCKED"
                else f"confidence {decision.confidence:.2f} is below min_confidence={min_confidence}"
            )
            if space.file_input:
                reason += f" ({prompts.FILE_UPLOAD_UNSUPPORTED})"
            return _blocked(run, reason, raise_on_failure, common)

        target = decision.target
        text: str | None = None
        if target is not None and needs_text(target):
            key = _field_identity(page, target)
            refused_here = history.refused_values(page, instruction, variables).get(target.element_id, [])
            # an optional field that refused the goal's value is only emptied
            text = "" if target.element_id in clear else written.get(key)
            if text and any(same_typed_value(substitute_variables(text, variables), v) for v in refused_here):
                # the page refused the text written for this field since it was written (the page changed before it
                # was typed): written again, with what the field refused (`field.refused`)
                del written[key]
                text = None
            if text is None:
                step = time.perf_counter()
                # what act typed in this field before, found by the page's own URL (the model's can be masked)
                before = history.typed_before(_typed_field(page, target))
                context = _write_context(
                    instruction,
                    target,
                    space,
                    model_page,
                    history,
                    variables,
                    driver,
                    labels,
                    typed_before=before,
                    refused=refused_here,
                )
                try:
                    text = await _write(decider, context)
                except ContentFilterError as e:
                    run.timings.write_ms += _ms(step)
                    return _blocked(run, f"the field writer refused: {e.dev_message}", raise_on_failure, common, e)
                except InvalidDecisionError as e:
                    run.timings.write_ms += _ms(step)
                    return _invalid(run, e, raise_on_failure, page.fingerprint, common)
                run.timings.write_ms += _ms(step)
                # "" clears a field, but names no option of a dropdown and clears nothing in an empty field
                empty = not target.value and not target.filled
                if text is None or (text == "" and (target.kind == "select_text" or empty)):
                    if skipped < MAX_SKIPPED_FIELDS:
                        # the field is not the next step (a vague label, an optional field the goal gives no value
                        # for): skipped, and decided again without it, the decider told through the history
                        skipped += 1
                        history.skip(page, target, instruction)
                        history.entries.append(
                            ActHistoryEntry(
                                action=target.label,
                                kind="TYPE_TEXT",
                                text=None,
                                fingerprint=page.fingerprint,
                                page_changed=False,
                                pending=False,
                                error=NO_VALUE,
                            )
                        )
                        continue
                    return _blocked(
                        run, f"no value to type in {target.label!r} from the instruction", raise_on_failure, common
                    )
                written[key] = text
            typed_value = substitute_variables(text, variables)
            if text and any(same_typed_value(typed_value, value) for value in refused_here):
                # the page refused this value already, in this or another layout: not typed again, the field left for
                # the rest of this page, and the decider (told through the field's note) goes on or stops
                if skipped < MAX_SKIPPED_FIELDS:
                    skipped += 1
                    history.skip(page, target, instruction)
                    history.entries.append(
                        ActHistoryEntry(
                            action=target.label,
                            kind="TYPE_TEXT",
                            text=None,
                            fingerprint=page.fingerprint,
                            page_changed=False,
                            pending=False,
                            error=NO_VALUE,
                        )
                    )
                    continue
                return _blocked(
                    run,
                    f"{target.label!r} refuses the goal's value, and the goal gives no other",
                    raise_on_failure,
                    common,
                )
            if skipped < MAX_SKIPPED_FIELDS and _already_filled(page, target, text, variables, driver.has_vault):
                # typing the same text again changes nothing: not typed, and decided again, the decider told through
                # the history (the entry also keeps the field from being offered again on this page, `no_effect`)
                skipped += 1
                history.entries.append(
                    ActHistoryEntry(
                        action=target.label,
                        kind="TYPE_TEXT",
                        text=text,
                        fingerprint=page.fingerprint,
                        page_changed=False,
                        pending=False,
                        target=target.key,
                        instruction=instruction,
                        already_filled=True,
                        bindings=_bindings(variables),
                    )
                )
                continue
        common["value"] = text

        if target is not None:
            action: BaseAction = target_action(target, None if text is None else substitute_variables(text, variables))
            # which of two same-named elements ran ("Add to cart" of the product, not of the accessory)
            label = target.label if target.context is None else f"{target.label} (in: {target.context})"
            if isinstance(action, CheckAction):
                # "CLICK <checkbox>" alone reads as checking it: say which way it went
                label = f"{'Check' if action.value else 'Uncheck'} {label}"
        else:
            assert decision.control is not None
            action = decision.control.action.model_copy()
            label = decision.control.label

        if dry_run:
            return run.result(status="proposed", action=action, **common)

        step = time.perf_counter()
        # Enter and Escape go to the focused element: it must still be the one the decision saw
        fresh = await driver.is_fresh(
            page,
            None if target is None else target.element_id,
            focus=decision.operation in ("PRESS_ENTER", "CLOSE_SUGGESTIONS"),
        )
        run.timings.fresh_ms += _ms(step)
        if not fresh:
            if stale_retries == 0:
                stale_retries += 1
                continue
            return run.result(
                status="stale", message="The page kept changing between decision and execution.", **common
            )

        # without live state a typed value does not change the fingerprint
        unknown = decision.operation == "TYPE_TEXT" and len(page.states) == 0
        entry = ActHistoryEntry(
            action=label,
            kind=decision.operation,
            text=text,
            fingerprint=page.fingerprint,
            pending=not unknown,
            page=state.page,
            source_url=page.url,
            field_key=None if target is None or decision.operation != "TYPE_TEXT" else _typed_field(page, target),
            typed_value=None if text is None else substitute_variables(text, variables),
            target=None if target is None else target.key,
            instruction=instruction,
            history_index=page.history_index,
            dialog_before=covered_by_dialog(page.description),
        )
        if target is not None and decision.operation == "CLICK":
            history.unskip(page, target.element_id)
        if entry.field_key is not None:
            history.retyping(page, entry.field_key)
            entry.bindings = _bindings(variables)

        async def answer_dialog(dialog: JsDialog, entry: ActHistoryEntry = entry) -> DialogAnswer:
            # a credential the action typed before the dialog opened is masked in what the decider reads of it
            history.privacy.remember_secrets(driver.secret_replacements())
            try:
                async with asyncio.timeout(DIALOG_ANSWER_S):
                    return await _answer_dialog(decider, state, instruction, dialog, history, variables, entry)
            except Exception as e:
                # no answer: dismissed, as `execute()` does, and the next decision is told
                entry.dialogs.append(
                    {"kind": dialog.kind, "message": _dialog_message(dialog, history), "answer": "dismissed"}
                    | {"error": type(e).__name__}
                )
                return False, None

        step = time.perf_counter()
        try:
            if decision.operation == "WAIT":
                execution = await driver.wait_for_change(WAIT_MS, raise_on_failure)
            else:
                execution = await driver.execute(action, raise_on_failure, dialogs=answer_dialog)
        except Exception as e:
            entry.error = type(e).__name__
            history.entries.append(entry)
            if isinstance(e, FileChooserOpenedError):
                return _blocked(run, _FILE_CHOOSER_OPENED, raise_on_failure, common, e)
            raise
        run.timings.execute_ms += _ms(step)
        if not execution.success:
            entry.error = "ExecutionFailed" if execution.exception is None else type(execution.exception).__name__
            if isinstance(execution.exception, FileChooserOpenedError):
                # the page asks for a file, which act cannot give: clicking again would open the chooser again
                history.entries.append(entry)
                return _blocked(run, _FILE_CHOOSER_OPENED, raise_on_failure, common, execution.exception)
        else:
            # a submit that failed (or raised) submitted nothing: the typed text stays unsubmitted
            history.acted(decision.operation, target)
        if unknown:
            # The loop must not mistake unobservable fills for lack of progress.
            common["fingerprint"] = None
        elif isinstance(action, FillAction) and isinstance(action.value, str) and action.value and execution.success:
            assert target is not None
            entry.typed = _typed(page, target.element_id, action.value)
            if entry.typed is not None:
                history.typed(entry.typed)
        history.entries.append(entry)
        return run.result(status="executed", action=action, execution=execution, message=execution.message, **common)


def _typed(page: ObservedPage, element_id: str, value: str) -> TypedText | None:
    """What was typed in the field `element_id` of `page`, to tell later whether it was submitted (None for a field
    without a name, which cannot be found again)."""
    name = accessible_names(page).get(element_id)
    if not name:
        return None
    action = next(action for action in page.actions if action.id == element_id)
    return TypedText(
        name=name, value=value, url=page.url, before=page, element_id=element_id, selectors=action.selectors
    )


async def _decide(
    decider: Decider, state: DecisionState, questions: dict[str, Question], space: ActSpace, run: _Run
) -> Decision:
    """The decision, asked again once if the answer is invalid (raises the second `InvalidDecisionError`)."""
    for attempt in range(2):
        try:
            answers = await decider.choose(state, questions)
            run.model = answers.model
            return interpret(answers, space)
        except InvalidDecisionError:
            if attempt == 1:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


async def _answer(
    decider: Decider, state: DecisionState, questions: dict[str, Question], keys: Mapping[str, Any]
) -> tuple[Answers, Answer]:
    """The answer to a page question, asked again once if it is invalid (raises the second `InvalidDecisionError`)."""
    for attempt in range(2):
        answers = await decider.choose(state, questions)
        try:
            return answers, validate_answer(answers, "answer", keys)
        except InvalidDecisionError:
            if attempt == 1:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def _field_value(page: ObservedPage, element_id: str) -> str:
    """The live value of the field `element_id` of `page`, to tell whether it changed ("" when unknown): a cut
    value adds its digest, a password (no value read) whether it holds one."""
    state = page.states.get(element_id)
    if state is None:
        return ""
    return "\0".join((state.value or "", state.value_digest or "", "filled" if state.filled else ""))


def _bindings(variables: Mapping[str, str]) -> str:
    """A digest of `variables`: which values a field skipped as already filled was compared with, without keeping
    them in the history."""
    return hashlib.sha256(json.dumps(sorted(variables.items())).encode()).hexdigest()


def _already_filled(
    page: ObservedPage, target: Target, text: str, variables: Mapping[str, str], has_vault: bool
) -> bool:
    """The text field `target` of `page` already holds exactly `text` (variables substituted): typing it again changes
    nothing. A plain comparison of the live value, never with a value the browser cut. A vault placeholder is never
    compared, including one a variable turns into: the vault puts its secret in the field at execution."""
    if target.kind != "fill":
        return False
    typed = substitute_variables(text, variables)
    if has_vault and CredentialField.from_placeholder(typed) is not None:
        return False
    state = page.states.get(target.element_id)
    if state is None or state.value_truncated or state.options is not None or not state.value:
        return False
    return state.value == typed


def _typed_field(page: ObservedPage, target: Target) -> str:
    """Which field a TYPE_TEXT typed in, across observations of the same URL: its selectors (its label can change, an
    error message added to it), else its id and label."""
    selectors = next((action.selectors for action in page.actions if action.id == target.element_id), None)
    who = f"{target.element_id}|{target.label}" if selectors is None else selectors.model_dump_json()
    return _field_key(page.url, who)


def _field_key(url: str, who: str) -> str:
    return f"{url}|{who}"


def _field_identity(page: ObservedPage, target: Target) -> tuple[str, ...]:
    """Which field written text belongs to. Ids and XPaths are positions: once the page re-rendered, the same id can be
    another field with the same label (a shipping "Name" where the billing one was), told apart by its section
    context and selectors (with their iframe and shadow-root path)."""
    selectors = next((action.selectors for action in page.actions if action.id == target.element_id), None)
    return (
        target.element_id,
        target.label,
        target.context or "",
        "" if selectors is None else selectors.model_dump_json(),
        page.url,
    )


async def _answer_dialog(
    decider: Decider,
    state: DecisionState,
    instruction: str,
    dialog: JsDialog,
    history: ActHistory,
    variables: Mapping[str, str],
    entry: ActHistoryEntry,
) -> DialogAnswer:
    """How to answer a dialog the action opened: the decider accepts or dismisses it, the writer writes what a
    prompt is accepted with. An alert has only OK. An invalid answer dismisses it, as `execute()` does."""
    message = _dialog_message(dialog, history)
    accept, text = True, None
    if dialog.kind != "alert":
        criteria = {"ACCEPT": "OK: accept the dialog", "DISMISS": "Cancel: dismiss the dialog"}
        questions = {
            "dialog": Question(
                criteria=criteria,
                instructions={
                    "goal": history.privacy.text(instruction),
                    "dialog": {"kind": dialog.kind, "message": message},
                    "rules": prompts.JS_DIALOG,
                },
            )
        }
        try:
            answer = validate_answer(await decider.choose(state, questions), "dialog", criteria)
        except InvalidDecisionError:
            accept = False
        else:
            accept = answer.choice == "ACCEPT"
    if accept and dialog.kind == "prompt":
        context = WriteContext(
            goal=history.privacy.text(instruction),
            # the text the page put in the prompt: its own text, masked as its message is (a vault secret reformatted)
            field={"label": message, "kind": "dialog prompt", "value": history.privacy.shown(dialog.default)},
            page=state.page.model_dump(),
            recent_actions=state.recent_actions,
            variables=sorted(variables),
        )
        try:
            written = await _write(decider, context)
        except (InvalidDecisionError, ContentFilterError):
            written = None
        if written is None:
            # no text from the goal: dismissed rather than accepted with whatever the page put in the field
            accept = False
        else:
            text = substitute_variables(written, variables)
    entry.dialogs.append(
        {"kind": dialog.kind, "message": message, "answer": "accepted" if accept else "dismissed"}
        | ({} if text is None else {"text": history.privacy.text(text)})
    )
    return accept, text


def _dialog_message(dialog: JsDialog, history: ActHistory) -> str:
    return history.privacy.shown(dialog.message) or (
        "Leave this page? Changes you made may not be saved." if dialog.kind == "beforeunload" else ""
    )


async def _write(decider: Decider, context: WriteContext) -> str | None:
    """The field value, asked again once if the writer's answer is invalid."""
    try:
        return _declared(await decider.write(context), context.variables)
    except InvalidDecisionError:
        return _declared(await decider.write(context), context.variables)


def _declared(text: str | None, variables: Sequence[str]) -> str | None:
    """`text`, unless it holds a `{{name}}` of no variable the caller passed: nothing would replace it, and the
    placeholder itself would be typed in the field."""
    names = [] if text is None else undeclared_variables(text, variables)
    if names:
        listed = ", ".join("{{" + name + "}}" for name in names)
        raise InvalidDecisionError(f"the field writer answered {listed}, which names no passed variable; nothing typed")
    return text


def _invalid(
    run: _Run,
    error: InvalidDecisionError,
    raise_on_failure: bool,
    fingerprint: str,
    common: dict[str, Any] | None = None,
) -> ActResult:
    """Two invalid answers in a row: nothing ran. Raises `error` unless `raise_on_failure=False`."""
    if raise_on_failure:
        raise error
    fields = common if common is not None else {"fingerprint": fingerprint}
    return run.result(status="blocked", message=f"the decider answered invalidly twice: {error.dev_message}", **fields)


_FILE_CHOOSER_OPENED = f"the click opened a file chooser ({prompts.FILE_UPLOAD_UNSUPPORTED})"


def _blocked(
    run: _Run, reason: str, raise_on_failure: bool, common: dict[str, Any], cause: Exception | None = None
) -> ActResult:
    result = run.result(status="blocked", message=reason, **common)
    if raise_on_failure:
        raise NoActionFoundError(run.instruction, reason, result) from cause
    return result


def same_target(page: ObservedPage, current: ObservedPage, element_id: str | None) -> bool:
    """`current` (a new observation) still matches the decision taken on `page`: same URL and, for an
    element target, the same element (type, label, selector, live state) under the same id."""
    if current.url != page.url:
        return False
    if element_id is None:
        return True
    before = page.signature(element_id)
    return before is not None and current.signature(element_id) == before


def _write_context(
    instruction: str,
    target: Target,
    space: ActSpace,
    page: ObservedPage,
    history: ActHistory,
    variables: Mapping[str, str],
    driver: ActDriver,
    labels: LabelMode,
    *,
    typed_before: str | None = None,
    refused: Sequence[str] = (),
) -> WriteContext:
    """The field (with its id, as in the page text's `[I1]` markers, and its placeholder and the text before it
    when they say more than its label), the page text around it, and the values of the other fields: a short or
    vague label ("Departure") is read with the rest of the form."""
    field: dict[str, Any] = {
        "index": target.element_id,
        "label": target.label,
        "role": target.role,
        "value": target.value or "",
    }
    field.update(field_context(page, target.element_id, labels, history.privacy.text, exclude=target.label))
    # the field's state as the models are told it (`ActPrivacy.states`): its error can repeat a vault secret reformatted
    state = history.privacy.states(page.states).get(target.element_id)
    if state is not None and state.invalid:
        field["invalid"] = True
    if state is not None and state.error:
        # the error the page shows for the field: what to write differently
        privacy = history.privacy
        field["error"] = (privacy.cut_text if state.error_truncated else privacy.text)(state.error)
    if typed_before is not None:
        # what act typed in this field before: the field changed it (a length limit, a mask) or the page rejected it
        field["retry"] = prompts.RETRY_TYPED.format(text=history.privacy.text(typed_before))
    if refused:
        # the values this field refused in every layout (looked up on the unmasked page, `run_act`): another value
        # the goal gives (a backup number), or none
        field["refused"] = prompts.REFUSED_WRITE.format(
            values=", ".join(repr(history.privacy.text(value)) for value in refused)
        )
    if target.input_type is not None:
        field["type"] = target.input_type
    if target.value_format is not None:
        field["format"] = target.value_format
    if target.context is not None:
        field["context"] = target.context
    # `page` is the masked model page: its names hold vault placeholders, kept as they are
    text = page_text(page, labels, history.privacy.shown_masked, WRITER_PAGE_TEXT_LENGTH, focus=target.element_id)
    return WriteContext(
        goal=history.privacy.text(instruction),
        field=field,
        page={
            "title": page.title,
            "text": text,
            "fields": _other_fields(space, target.element_id),
            "next_controls": _next_controls(space, target.element_id),
        },
        recent_actions=history.privacy.payload(
            [
                {"action": e["action"], "text": e["text"]}
                | ({} if "previous_page" not in e else {"previous_page": e["previous_page"]})
                for e in history.recent(WRITER_HISTORY_SIZE)
            ]
        ),
        variables=sorted(variables),
        credentials=_credentials(driver.has_vault),
    )


def _next_controls(space: ActSpace, element_id: str) -> list[str]:
    """The labels of the elements right after the target (`WRITER_NEXT_CONTROLS`): the form's other controls (a
    date picker, a guests selector) take their part of the goal, not a free-text field before them."""
    position = next((i for i, e in enumerate(space.elements) if e["index"] == element_id), len(space.elements))
    return [e["label"] for e in space.elements[position + 1 : position + 1 + WRITER_NEXT_CONTROLS]]


def _other_fields(space: ActSpace, element_id: str) -> list[dict[str, str]]:
    """The other fields of the page that hold a value (label and value), the `WRITER_FIELDS` closest to the target."""
    fields = [e for e in space.elements if e.get("role") in ("textbox", "combobox", "select")]
    position = next((i for i, e in enumerate(fields) if e["index"] == element_id), 0)
    filled = [(i, e) for i, e in enumerate(fields) if e["index"] != element_id and e.get("value")]
    closest = sorted(filled, key=lambda pair: abs(pair[0] - position))[:WRITER_FIELDS]
    return [
        {"index": e["index"], "label": e["label"], "value": e["value"]} for _, e in sorted(closest, key=lambda p: p[0])
    ]


async def run_choose(
    driver: ActDriver,
    decider: Decider,
    history: ActHistory,
    question: str,
    options: Sequence[str] | Mapping[str, str],
    *,
    observation: Observation | None = None,
    rules: str = prompts.CHOOSE,
) -> Choice:
    """Ask the decider to pick one of `options` about the current page."""
    criteria: dict[str, Any] = dict(options) if isinstance(options, Mapping) else {o: o for o in options}
    if len(criteria) < 2:
        raise ValueError("choose() needs at least two options")
    labels = label_mode()
    page = await driver.observe(observation)
    # as in `run_act`: the secrets the last act() typed are known before `observed` records what the page showed
    history.privacy.remember_secrets(driver.secret_replacements())
    history.observed(page)
    model_page = history.privacy.page(page)
    state = DecisionState(
        page=page_state(model_page, labels, history.privacy.shown_masked),
        elements=build_act_space(
            page,
            display_text=history.privacy.text,
            labels=labels,
            display_cut=history.privacy.cut_text,
            # the titles around an element, read from the page's DOM: its own text
            display_context=history.privacy.shown,
            # a select's options are the page's own text too
            display_option=history.privacy.shown,
            shown_states=history.privacy.states(page.states),
        ).elements,
        recent_actions=history.privacy.payload(history.recent()),
    )
    # Option keys reach the model too: send them masked and map the answer back.
    keys = _model_keys(list(criteria), history.privacy.text)
    sent = {keys[option]: description for option, description in criteria.items()}
    questions = {
        "answer": Question(
            criteria=history.privacy.payload(sent),
            instructions=history.privacy.payload({"goal": question, "rules": rules}),
        )
    }
    answers, answer = await _answer(decider, state, questions, sent)
    option = {key: option for option, key in keys.items()}
    return Choice(
        choice=option[answer.choice],
        probabilities={option[key]: p for key, p in answer.probabilities.items()},
        confidence=answer.confidence,
        model=answers.model,
    )


def _model_keys(options: list[str], mask: Callable[[str], str]) -> dict[str, str]:
    """Each option's key in the model request: masked, or numbered when masking makes two keys equal."""
    masked = [mask(option) for option in options]
    if len(set(masked)) == len(masked):
        return dict(zip(options, masked))
    return {option: f"option {i}" for i, option in enumerate(options, 1)}


CHECK_OPTIONS = {
    "YES": "Yes: the statement holds / the answer is yes for the current page.",
    "NO": "No: the statement does not hold / the answer is no for the current page.",
}


async def run_check(
    driver: ActDriver,
    decider: Decider,
    history: ActHistory,
    question: str,
    *,
    observation: Observation | None = None,
) -> float:
    """The probability that `question` holds on the current page."""
    choice = await run_choose(
        driver, decider, history, question, CHECK_OPTIONS, observation=observation, rules=prompts.CHECK
    )
    return choice.probabilities["YES"]
