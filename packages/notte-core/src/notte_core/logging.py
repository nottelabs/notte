from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, TypeVar

import loguru
from loguru import logger as _loguru_logger

from notte_core.terminal import strip_terminal_controls


class _LoggerProxy:
    def __getattr__(self, name: str):
        current_logger = get_logger()
        return getattr(current_logger, name)


def _strip_message(record: loguru.Record) -> None:
    # Log messages quote text from the API, pages and function output. A
    # terminal escape sequence in it must not reach the terminal the logs go to.
    record["message"] = strip_terminal_controls(record["message"])


def get_logger() -> loguru.Logger:
    # `patch` applies only to records logged through this logger, so the
    # application's own loguru logger is left as it is.
    return _loguru_logger.bind(package="notte").patch(_strip_message)


logger: loguru.Logger = _LoggerProxy()  # pyright: ignore [reportAssignmentType]

F = TypeVar("F", bound=Callable[..., Any])


def timeit(name: str) -> Callable[[F], F]:
    def _timeit(func: F) -> F:
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            start_time = time.time()
            result = await func(*args, **kwargs)
            end_time = time.time()
            logger.debug(f"function {name} took {end_time - start_time:.4f} seconds")
            return result

        return wrapper  # type: ignore

    return _timeit
