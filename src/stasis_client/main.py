import argparse
import asyncio
import logging
from pathlib import Path

from aethernet.link_loading import LinkConfigError, load_link_factory
from nicegui import app, ui

from stasis_client.config import ClientConfig
from stasis_client.logging_utils import BroadcastLogHandler
from stasis_client.page import register_pages
from stasis_client.session import AethernetSession

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Aethernet remote desktop client.")
    parser.add_argument(
        "--mode",
        choices=["window", "browser"],
        default=None,
        help="Run in a native window or as a regular web server (default: window, or $AETHERNET_UI_MODE).",
    )
    parser.add_argument(
        "--link-config",
        type=Path,
        default=None,
        help="Path to the link config file defining create_link(mode, logger) "
        "(default: ./aethernet_link.py, or $AETHERNET_LINK_CONFIG).",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default=None,
        help="Logging verbosity (default: DEBUG, or $AETHERNET_LOG_LEVEL).",
    )
    return parser.parse_args()


def build_config() -> ClientConfig:
    args = parse_args()
    config = ClientConfig.from_env()
    return config.with_overrides(
        link_config_path=args.link_config,
        native_window=None if args.mode is None else (args.mode == "window"),
        log_level=args.log_level,
    )


config = build_config()

# Broadcasts every log record (root logger, so this covers stasis_client,
# aethernet.link, and any library that logs through the standard logger)
# to in-memory history + async listeners, feeding the settings dialog's
# Logs tab.
log_handler = BroadcastLogHandler()
logging.basicConfig(
    level=config.log_level, handlers=[log_handler, logging.StreamHandler()]
)

# Serves assets/startup.mp3 (and anything else dropped in assets/) at
# /assets/... for the splash screen and any future static content.
app.add_static_files("/assets", str(ASSETS_DIR))

try:
    link_factory = load_link_factory(config.link_config_path)
except LinkConfigError as e:
    raise SystemExit(str(e))

session = AethernetSession(link_factory)

register_pages(session, log_handler)


@app.on_startup
async def on_startup() -> None:
    log_handler.bind_loop(asyncio.get_running_loop())
    await session.connect()

    from stasis_client.settings import Settings

    saved_settings = Settings.load()
    if saved_settings.stream_mode != session.stream_mode:
        interval_ms = (
            saved_settings.stream_interval_ms
            if saved_settings.stream_mode == "interval"
            else None
        )
        await session.set_stream_mode(saved_settings.stream_mode, interval_ms)


@app.on_shutdown
async def on_shutdown() -> None:
    await session.disconnect()


def run() -> None:
    ui.run(
        host=config.ui_host,
        port=config.ui_port,
        title=config.ui_title,
        native=config.native_window,
        window_size=(config.window_width, config.window_height)
        if config.native_window
        else None,
        storage_secret=config.storage_secret,
        dark=True,
        reload=False,
    )


if __name__ in {"__main__", "__mp_main__"}:
    run()
