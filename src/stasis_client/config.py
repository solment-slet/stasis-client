import os
from dataclasses import dataclass
from pathlib import Path

from aethernet.link_loading import DEFAULT_LINK_CONFIG_FILENAME


@dataclass(frozen=True)
class ClientConfig:
    """Launch-time configuration for the client application. Fixed for
    the process lifetime - see settings.py for the user-editable,
    persisted counterpart."""

    ui_host: str
    ui_port: int
    ui_title: str
    native_window: bool
    window_width: int
    window_height: int
    link_config_path: Path
    log_level: str
    storage_secret: str

    @classmethod
    def from_env(cls) -> "ClientConfig":
        return cls(
            ui_host=os.environ.get("AETHERNET_UI_HOST", "127.0.0.1"),
            ui_port=int(os.environ.get("AETHERNET_UI_PORT", "8222")),
            ui_title=os.environ.get("AETHERNET_UI_TITLE", "Aethernet Stasis"),
            native_window=os.environ.get("AETHERNET_UI_MODE", "window") == "window",
            window_width=int(os.environ.get("AETHERNET_UI_WIDTH", "1280")),
            window_height=int(os.environ.get("AETHERNET_UI_HEIGHT", "800")),
            link_config_path=Path(
                os.environ.get("AETHERNET_LINK_CONFIG", DEFAULT_LINK_CONFIG_FILENAME)
            )
            .expanduser()
            .resolve(),
            # DEBUG by default: this is a local desktop tool, not a busy
            # server, so the verbosity cost is low and it keeps the
            # in-app log viewer useful without extra setup.
            log_level=os.environ.get("AETHERNET_LOG_LEVEL", "DEBUG").upper(),
            # Required by NiceGUI's storage (used to persist Settings).
            # Change this for any real deployment; a fixed dev default is
            # fine for a local single-user tool.
            storage_secret=os.environ.get(
                "AETHERNET_STORAGE_SECRET", "aethernet-dev-secret"
            ),
        )

    def with_overrides(
        self,
        *,
        link_config_path: Path | None = None,
        native_window: bool | None = None,
        log_level: str | None = None,
    ) -> "ClientConfig":
        """Returns a copy with CLI-supplied values taking priority over env/defaults."""
        return ClientConfig(
            ui_host=self.ui_host,
            ui_port=self.ui_port,
            ui_title=self.ui_title,
            native_window=self.native_window
            if native_window is None
            else native_window,
            window_width=self.window_width,
            window_height=self.window_height,
            link_config_path=(
                self.link_config_path
                if link_config_path is None
                else link_config_path.expanduser().resolve()
            ),
            log_level=self.log_level if log_level is None else log_level.upper(),
            storage_secret=self.storage_secret,
        )
