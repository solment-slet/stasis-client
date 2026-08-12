"""Logging infrastructure shared between the transport layer (via the
logger handed to create_link) and the UI.

BroadcastLogHandler keeps recent log lines in memory and can notify async
listeners as new records come in. The settings dialog's Logs tab reads
this handler's history and subscribes to live updates.
"""

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Coroutine
from typing import Any

LogListener = Callable[[str], Coroutine[Any, Any, None]]

DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


class BroadcastLogHandler(logging.Handler):
    """Keeps a bounded history of formatted log lines and forwards new
    ones to registered listeners.

    Logging calls can happen from arbitrary threads (e.g. transport code
    running inside asyncio.to_thread), so listeners are scheduled onto the
    event loop via run_coroutine_threadsafe rather than awaited directly.
    """

    def __init__(self, *, history_size: int = 1000) -> None:
        super().__init__()
        self.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT))
        self._history: deque[str] = deque(maxlen=history_size)
        self._listeners: list[LogListener] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Call once from the running event loop (e.g. in app.on_startup)
        before relying on listeners being notified."""
        self._loop = loop

    def add_listener(self, listener: LogListener) -> None:
        self._listeners.append(listener)

    def remove_listener(self, listener: LogListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def history(self) -> list[str]:
        return list(self._history)

    def emit(self, record: logging.LogRecord) -> None:
        line = self.format(record)
        self._history.append(line)
        if self._loop is None:
            return
        for listener in list(self._listeners):
            asyncio.run_coroutine_threadsafe(listener(line), self._loop)
