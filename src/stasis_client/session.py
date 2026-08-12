import asyncio
import logging
from collections.abc import Awaitable, Callable
from io import BytesIO

from aethernet.link_loading import LinkFactory
from aethernet.stasis.actions import (
    Action,
    ClickButton,
    GetClipboard,
    MoveMouse,
    PressKey,
    ReleaseKey,
    Scroll,
    SetClipboard,
    TypeText,
)
from aethernet.stasis.client import AethernetStasisClient
from PIL import Image

logger = logging.getLogger(__name__)
link_logger = logging.getLogger("aethernet.link")

ScreenListener = Callable[[bytes], Awaitable[None]]
ErrorListener = Callable[[Exception], Awaitable[None]]
StreamModeListener = Callable[[str], Awaitable[None]]


class AethernetSession:
    """Owns a single connection to a remote host and exposes a small,
    UI-friendly API on top of AethernetStasisClient.

    Responsible for:
      - connecting/disconnecting the underlying client
      - continuously pulling screen frames and forwarding them to whoever
        is currently listening (the active page)
      - forwarding errors reported by the server to listeners
      - translating UI-level events (mouse/keyboard/clipboard) into
        Action batches
      - tracking the current stream mode (set by us; the server never
        changes it on its own)
    """

    def __init__(self, link_factory: LinkFactory) -> None:
        self._link_factory = link_factory
        self._client: AethernetStasisClient | None = None
        self._screen_task: asyncio.Task[None] | None = None
        self._error_task: asyncio.Task[None] | None = None
        self._screen_listeners: list[ScreenListener] = []
        self._error_listeners: list[ErrorListener] = []
        self._stream_mode_listeners: list[StreamModeListener] = []
        self._last_screen_size: tuple[int, int] | None = None
        self.stream_mode: str = "on_request"

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.connected

    async def connect(self) -> None:
        if self._client is not None:
            return
        link = await self._link_factory("client", link_logger)
        client = AethernetStasisClient(link)
        metadata = await client.connect()
        self._client = client
        self.stream_mode = metadata.stream_mode.mode
        self._screen_task = asyncio.create_task(
            self._screen_loop(), name="AethernetSession.screen_loop"
        )
        self._error_task = asyncio.create_task(
            self._error_loop(), name="AethernetSession.error_loop"
        )
        logger.info("Session connected.")

    async def disconnect(self) -> None:
        for task_attr in ("_screen_task", "_error_task"):
            task: asyncio.Task | None = getattr(self, task_attr)
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                setattr(self, task_attr, None)

        if self._client is not None:
            # `disconnect()` notifies the server so it releases the session
            # and can accept a new connection; `close()` alone only tears
            # down local state and leaves the server thinking we're still
            # connected until it times out (if it ever does).
            await self._client.disconnect()
            self._client = None

        logger.info("Session disconnected.")

    # --- Listeners -----------------------------------------------------

    def add_screen_listener(self, listener: ScreenListener) -> None:
        self._screen_listeners.append(listener)

    def remove_screen_listener(self, listener: ScreenListener) -> None:
        if listener in self._screen_listeners:
            self._screen_listeners.remove(listener)

    def add_error_listener(self, listener: ErrorListener) -> None:
        self._error_listeners.append(listener)

    def remove_error_listener(self, listener: ErrorListener) -> None:
        if listener in self._error_listeners:
            self._error_listeners.remove(listener)

    def add_stream_mode_listener(self, listener: StreamModeListener) -> None:
        self._stream_mode_listeners.append(listener)

    def remove_stream_mode_listener(self, listener: StreamModeListener) -> None:
        if listener in self._stream_mode_listeners:
            self._stream_mode_listeners.remove(listener)

    # --- Actions ---------------------------------------------------------

    async def send_actions(self, actions: list[Action]) -> None:
        if self._client is None:
            logger.warning("Attempted to send actions while disconnected.")
            return
        await self._client.execute_actions(actions)

    async def move_and_click(
        self, image_x: float, image_y: float, button: str = "left", clicks: int = 1
    ) -> None:
        x, y = self._scale_to_host(image_x, image_y)
        await self.send_actions([MoveMouse(x, y), ClickButton(button, clicks)])

    async def move(self, image_x: float, image_y: float) -> None:
        x, y = self._scale_to_host(image_x, image_y)
        await self.send_actions([MoveMouse(x, y)])

    async def scroll(self, dx: int, dy: int) -> None:
        await self.send_actions([Scroll(dx, dy)])

    async def type_text(self, text: str) -> None:
        await self.send_actions([TypeText(text)])

    async def press_key(self, key: str) -> None:
        await self.send_actions([PressKey(key)])

    async def release_key(self, key: str) -> None:
        await self.send_actions([ReleaseKey(key)])

    async def upload_clipboard(self) -> None:
        """Sends the local clipboard's text content to the remote host."""
        if self._client is None:
            return
        text = await asyncio.to_thread(self._client.clipboard.get)
        await self.send_actions([SetClipboard(text)])

    async def download_clipboard(self) -> None:
        """Requests the remote clipboard; AethernetStasisClient writes the
        result into the local clipboard automatically once it arrives."""
        await self.send_actions([GetClipboard()])

    async def request_screen(self) -> None:
        if self._client is None:
            return
        await self._client.send_screen_request()

    async def set_stream_mode(self, mode: str, interval_ms: int | None = None) -> None:
        if self._client is None:
            return
        await self._client.set_stream_mode(mode=mode, interval_ms=interval_ms)
        self.stream_mode = mode
        for listener in list(self._stream_mode_listeners):
            await listener(mode)

    # --- Internal --------------------------------------------------------

    def _scale_to_host(self, image_x: float, image_y: float) -> tuple[int, int]:
        """Converts a click position on the received screenshot into the
        remote host's own coordinate space.

        The screenshot is captured at the host's physical pixel resolution,
        which can differ from the logical resolution pynput moves the
        mouse in (e.g. Retina/DPI scaling). We always scale by the ratio
        between the last screenshot's size and the resolution the server
        reported at connect time, rather than assuming a 1:1 mapping.
        """
        if self._client is None or self._client.server_metadata is None:
            raise RuntimeError("Cannot translate coordinates: not connected.")
        if self._last_screen_size is None:
            raise RuntimeError(
                "Cannot translate coordinates: no screen frame received yet."
            )

        screen_w, screen_h = self._last_screen_size
        host = self._client.server_metadata.remote_host
        x = round(image_x * host.width / screen_w)
        y = round(image_y * host.height / screen_h)
        return x, y

    async def _screen_loop(self) -> None:
        assert self._client is not None
        while True:
            try:
                image = await self._client.get_screen()
                self._last_screen_size = image.size
                payload = _encode_png(image)
                for listener in list(self._screen_listeners):
                    await listener(payload)
            except asyncio.CancelledError:
                return
            except Exception:
                logger.exception("Screen loop error.")
                await asyncio.sleep(1)

    async def _error_loop(self) -> None:
        assert self._client is not None
        while True:
            try:
                error = await self._client.get_error()
                logger.warning(f"Remote error: {error}")
                for listener in list(self._error_listeners):
                    await listener(error)
            except asyncio.CancelledError:
                return
            except Exception:
                logger.exception("Error loop crashed.")
                await asyncio.sleep(1)


def _encode_png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()
