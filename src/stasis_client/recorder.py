"""Snap-mode recording: buffer of Actions built up locally, later either
discarded or sent to the remote host as a single batch.
"""

from dataclasses import dataclass

from aethernet.stasis.actions import (
    Action,
    ClickButton,
    MoveMouse,
    PressKey,
    ReleaseKey,
    Scroll,
    TypeText,
)


@dataclass
class RecordedEvent:
    action: Action
    label: str


class ActionRecorder:
    """Holds pending actions while snap mode is recording."""

    def __init__(self) -> None:
        self._events: list[RecordedEvent] = []
        self.recording: bool = False

    @property
    def events(self) -> list[RecordedEvent]:
        return list(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def start(self) -> None:
        self._events.clear()
        self.recording = True

    def cancel(self) -> None:
        self._events.clear()
        self.recording = False

    def take(self) -> list[Action]:
        """Stops recording and returns the buffered actions, clearing the buffer."""
        actions = [e.action for e in self._events]
        self._events.clear()
        self.recording = False
        return actions

    def add(self, action: Action) -> None:
        self._events.append(RecordedEvent(action=action, label=_describe(action)))


def _describe(action: Action) -> str:
    if isinstance(action, MoveMouse):
        return f"Move to ({action.x}, {action.y})"
    if isinstance(action, ClickButton):
        suffix = f" x{action.clicks}" if action.clicks > 1 else ""
        return f"Click {action.button}{suffix}"
    if isinstance(action, Scroll):
        return f"Scroll ({action.dx}, {action.dy})"
    if isinstance(action, TypeText):
        preview = action.text if len(action.text) <= 24 else action.text[:24] + "…"
        return f"Type: {preview!r}"
    if isinstance(action, PressKey):
        return f"Key down: {action.key}"
    if isinstance(action, ReleaseKey):
        return f"Key up: {action.key}"
    return action.type
