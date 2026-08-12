import asyncio
import logging
from pathlib import Path

from nicegui import ui

logger = logging.getLogger(__name__)

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_STARTUP_SOUND_PATH = _ASSETS_DIR / "startup.mp3"

# Matches the length of assets/startup.mp3 (~3s). The overlay stays fully
# opaque briefly, then fades out over the rest of the clip so the visual
# and the sound finish together.
_HOLD_SECONDS = 0.5
_FADE_SECONDS = 2.5


def render_splash() -> None:
    overlay = (
        ui.element("div")
        .classes("fixed inset-0 z-[9999] bg-black flex items-center justify-center")
        .style(f"transition: opacity {_FADE_SECONDS}s ease-out; opacity: 1;")
    )

    with overlay:
        ui.label("AETHERNET STASIS").classes(
            "text-white text-4xl tracking-[0.35em] font-light select-none"
        )

    asyncio.create_task(asyncio.to_thread(_play_startup_sound))

    def start_fade() -> None:
        overlay.style("opacity: 0;")

    def remove_overlay() -> None:
        overlay.delete()

    ui.timer(_HOLD_SECONDS, start_fade, once=True)
    ui.timer(_HOLD_SECONDS + _FADE_SECONDS, remove_overlay, once=True)


def _play_startup_sound() -> None:
    """Plays the startup sound through the local machine's audio output
    directly from this process, bypassing the browser entirely.

    This sidesteps browser autoplay restrictions (which block sound
    without a prior user gesture) because the sound never goes through
    the page's media engine at all. It only makes sense because this
    process and the UI run on the same machine (the default
    127.0.0.1-only setup) - if the UI is ever exposed to a *different*
    machine over the network (--mode browser with a non-local host), this
    plays on the wrong computer. That's not our setup, but worth knowing
    if this ever changes.

    Runs in a worker thread since pygame.mixer.init()/load() can block
    briefly on some platforms (opening the audio device).
    """
    if not _STARTUP_SOUND_PATH.is_file():
        logger.warning(f"Startup sound not found at {_STARTUP_SOUND_PATH}, skipping.")
        return
    try:
        import pygame

        pygame.mixer.init()
        pygame.mixer.music.load(str(_STARTUP_SOUND_PATH))
        pygame.mixer.music.play()
    except Exception:
        logger.exception("Could not play startup sound.")
