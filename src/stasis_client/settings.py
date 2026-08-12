"""Runtime, user-editable settings.

Unlike ClientConfig (launch-time, CLI/env, fixed for the process lifetime),
Settings can change while the app is running via the settings dialog, and
persist across restarts using NiceGUI's storage (a local file in native
mode, a server-side session store in browser mode).
"""

import dataclasses
from typing import Literal

from nicegui import app

Mode = Literal["live", "snap"]

STORAGE_KEY = "settings"


@dataclasses.dataclass
class Settings:
    mode: Mode = "live"

    # Screen streaming mode. Applied on connect and whenever changed via
    # the settings dialog (session.set_stream_mode is the actual trigger;
    # these fields just make the choice persist across restarts).
    stream_mode: Literal["on_request", "interval"] = "on_request"
    stream_interval_ms: int = 500

    # Hotkeys, formatted like "Ctrl+Shift+R" (see hotkeys.py for parsing).
    screen_request_hotkey: str = "F5"
    big_input_hotkey: str = "Ctrl+Shift+I"
    snap_start_hotkey: str = "Ctrl+Shift+R"
    snap_cancel_hotkey: str = "Ctrl+Shift+X"
    snap_send_hotkey: str = "Ctrl+Shift+Enter"

    # How long to wait after a click before deciding how many clicks it
    # was (single/double/...), so that fast repeated clicks are coalesced
    # into one ClickButton(clicks=n) instead of being sent one by one and
    # arriving too far apart (over a slow transport) to register as a
    # multi-click on the remote host.
    multi_click_window_ms: int = 350

    @classmethod
    def load(cls) -> "Settings":
        stored: dict = app.storage.general.get(STORAGE_KEY, {})
        field_names = {f.name for f in dataclasses.fields(cls)}
        clean = {k: v for k, v in stored.items() if k in field_names}
        return cls(**clean)

    def save(self) -> None:
        app.storage.general[STORAGE_KEY] = dataclasses.asdict(self)
