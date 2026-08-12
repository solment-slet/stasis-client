import asyncio
import base64
import logging
from dataclasses import dataclass, field

from aethernet.stasis.actions import (
    ClickButton,
    MoveMouse,
    PressKey,
    ReleaseKey,
    Scroll,
)
from nicegui import ui
from nicegui.events import KeyEventArguments

from stasis_client.components.big_input_dialog import render_big_input_dialog
from stasis_client.components.settings_dialog import render_settings_dialog
from stasis_client.components.splash import render_splash
from stasis_client.components.top_panel import render_top_panel
from stasis_client.hotkeys import Hotkey
from stasis_client.key_mapping import to_protocol_key
from stasis_client.logging_utils import BroadcastLogHandler
from stasis_client.recorder import ActionRecorder
from stasis_client.session import AethernetSession
from stasis_client.settings import Settings

logger = logging.getLogger(__name__)

_MODIFIER_KEYS = {"Control": "ctrl", "Shift": "shift", "Alt": "alt", "Meta": "meta"}

# Global browser refresh is disabled unconditionally (not just when F5 is
# the configured hotkey) - reloading the page mid-session always loses
# the connection, so it's never something we want to let through.
_BLOCK_REFRESH_JS = """
document.addEventListener('keydown', function (e) {
    if (e.key === 'F5' || (e.ctrlKey && e.key.toLowerCase() === 'r')) {
        e.preventDefault();
    }
}, { capture: true });
"""


@dataclass
class KeyState:
    held_modifiers: set[str] = field(default_factory=set)
    pending_modifiers: dict[str, PressKey] = field(default_factory=dict)
    swallowed_keys: set[str] = field(default_factory=set)


def register_pages(session: AethernetSession, log_handler: BroadcastLogHandler) -> None:
    @ui.page("/")
    async def main_page() -> None:
        ui.dark_mode().enable()
        ui.add_head_html(f"<script>{_BLOCK_REFRESH_JS}</script>")
        ui.query("body").classes("bg-black").style("overflow: hidden")
        ui.query(".nicegui-content").classes("p-0 gap-0 h-screen")

        settings = Settings.load()
        recorder = ActionRecorder()

        errors: list[str] = []

        root = ui.column().classes("w-screen h-screen overflow-hidden gap-0 p-0")
        root.__enter__()

        # --- Top panel -----------------------------------------------------

        def apply_settings(new_settings: Settings) -> None:
            mode_changed = (
                new_settings.stream_mode != settings.stream_mode
                or new_settings.stream_interval_ms != settings.stream_interval_ms
            )
            settings.__dict__.update(new_settings.__dict__)
            top_refs.refresh_mode_badge(settings.mode)
            if settings.mode != "snap" and recorder.recording:
                recorder.cancel()
                top_refs.refresh_recording()
            if mode_changed:
                interval_ms = (
                    settings.stream_interval_ms
                    if settings.stream_mode == "interval"
                    else None
                )
                asyncio.create_task(
                    session.set_stream_mode(settings.stream_mode, interval_ms)
                )

        def on_disconnect_click() -> None:
            client = ui.context.client

            async def _do_disconnect() -> None:
                await session.disconnect()
                with client:
                    ui.notify("Disconnected.", type="warning")

            asyncio.create_task(_do_disconnect())

        def open_settings() -> None:
            settings_dialog.open()

        top_refs = render_top_panel(
            session=session,
            recorder=recorder,
            settings=settings,
            on_open_settings=open_settings,
            on_disconnect=on_disconnect_click,
        )

        # --- Screen -----------------------------------------------------

        with ui.column().classes(
            "flex-1 min-h-0 w-full items-center justify-center p-2 gap-0"
        ):
            image = ui.interactive_image(
                source="", cross=False, events=["click"]
            ).classes(
                "max-h-full max-w-full w-auto h-auto object-contain rounded border border-neutral-800"
            )
        image.on(
            "wheel",
            lambda e: asyncio.create_task(on_wheel(e)),
            args=["deltaX", "deltaY"],
        )

        has_frame = {"value": False}

        async def on_screen_update(png_bytes: bytes) -> None:
            has_frame["value"] = True
            b64 = base64.b64encode(png_bytes).decode("ascii")
            image.set_source(f"data:image/png;base64,{b64}")

        session.add_screen_listener(on_screen_update)

        async def on_error(error: Exception) -> None:
            errors.append(f"{type(error).__name__}: {error}")
            top_refs.refresh_errors(errors)

        session.add_error_listener(on_error)

        async def on_stream_mode(mode: str) -> None:
            top_refs.refresh_stream_mode(mode)

        session.add_stream_mode_listener(on_stream_mode)
        top_refs.refresh_stream_mode(session.stream_mode)

        def cleanup() -> None:
            session.remove_screen_listener(on_screen_update)
            session.remove_error_listener(on_error)
            session.remove_stream_mode_listener(on_stream_mode)

        ui.context.client.on_disconnect(cleanup)

        # --- Dialogs -----------------------------------------------------

        settings_dialog = render_settings_dialog(
            settings=settings, log_handler=log_handler, on_save=apply_settings
        )

        def submit_text(action) -> None:
            if settings.mode == "live":
                asyncio.create_task(session.send_actions([action]))
            else:
                recorder.add(action)
                top_refs.refresh_recording()

        big_input_dialog = render_big_input_dialog(on_submit=submit_text)

        # --- Mouse: click coalescing (single/double/triple/... clicks) ---
        #
        # We debounce clicks ourselves instead of relying on the browser's
        # native dblclick event, so this scales to any click count and
        # stays correct over a slow transport: without coalescing, two
        # fast local clicks sent as two separate ClickButton actions can
        # arrive too far apart on the remote host to register as a double
        # click there.

        click_state = {"count": 0, "x": 0.0, "y": 0.0}
        click_task: asyncio.Task | None = None

        def record_if_active(action) -> None:
            """Only buffers into the recorder while a snap recording is
            actually running - otherwise (mode is snap but the user
            hasn't pressed the start hotkey yet, or just sent/cancelled
            one) events are simply dropped rather than silently
            accumulating into the next recording."""
            if recorder.recording:
                recorder.add(action)
                top_refs.refresh_recording()

        async def finalize_click() -> None:
            count = click_state["count"]
            x, y = click_state["x"], click_state["y"]
            click_state["count"] = 0
            if settings.mode == "live":
                await session.move_and_click(x, y, clicks=int(count))
            elif recorder.recording:
                try:
                    host_x, host_y = session._scale_to_host(x, y)
                except RuntimeError:
                    return
                recorder.add(MoveMouse(host_x, host_y))
                recorder.add(ClickButton("left", count))
                top_refs.refresh_recording()

        async def debounce_click() -> None:
            await asyncio.sleep(settings.multi_click_window_ms / 1000)
            await finalize_click()

        async def on_image_click(e) -> None:
            nonlocal click_task
            if e.type != "click" or not has_frame["value"]:
                return
            if click_task is not None:
                click_task.cancel()
            click_state["count"] += 1
            if click_state["count"] == 1:
                click_state["x"] = e.image_x
                click_state["y"] = e.image_y
            click_task = asyncio.create_task(debounce_click())

        image.on_mouse(on_image_click)

        # --- Mouse: wheel scroll ------------------------------------------
        # Note: scroll happens wherever the mouse already is on the remote
        # host; we don't continuously forward mouse position on hover, so
        # this relies on the last click/move having placed the cursor.

        async def on_wheel(e) -> None:
            if not has_frame["value"]:
                return
            dx = round(e.args.get("deltaX", 0))
            dy = round(e.args.get("deltaY", 0))
            if dx == 0 and dy == 0:
                return
            if settings.mode == "live":
                await session.scroll(dx, dy)
            else:
                record_if_active(Scroll(dx, dy))

        # --- Keyboard: hotkeys + live/snap keystrokes ----------------------
        #
        # All modifier/hotkey bookkeeping lives in a single dict
        # (key_state) rather than separate bare variables. handle_key,
        # try_hotkeys and flush_pending_modifiers are nested closures that
        # both read AND mutate this state; if any of them ever assigns a
        # bare name like `held_modifiers = ...` instead of mutating
        # key_state.held_modifiers, Python treats that name as local
        # to the whole enclosing function and every earlier read of it
        # raises "free variable" - keeping it all behind one dict makes
        # that class of bug impossible.
        #
        # key_state.held_modifiers is tracked from our own observed
        # keydown/keyup of Control/Shift/Alt/Meta, rather than trusting
        # the browser's e.modifiers flags. Browsers can fail to deliver a
        # modifier's keyup (typically when it was released while focus sat
        # on an <input>/<textarea>, which NiceGUI's keyboard component
        # ignores by default) - after that, e.modifiers can report a
        # modifier as permanently "held" for every future keystroke,
        # silently breaking any modifier-free hotkey (like a bare F5). We
        # update held_modifiers unconditionally, even while a dialog has
        # focus, so our own tracking can't desync the same way.
        #
        # key_state.pending_modifiers holds modifier keydowns we have
        # NOT yet forwarded/recorded, because at the moment they're
        # pressed we don't yet know whether they're about to become part
        # of a hotkey combo (e.g. Ctrl+Shift+Enter). They're either
        # discarded (hotkey matched) or flushed - forwarded/recorded in
        # order - once the next key tells us they weren't part of one.

        key_state = KeyState()
        _MODIFIER_JS_KEYS = {name: js for js, name in _MODIFIER_KEYS.items()}

        def dialog_has_focus() -> bool:
            return settings_dialog.value or big_input_dialog.value

        async def flush_pending_modifiers() -> None:
            """Forwards/records modifier presses we'd been holding back,
            once we know they did NOT end up completing a hotkey."""
            pending = key_state.pending_modifiers
            for name in list(pending):
                action = pending.pop(name)
                if settings.mode == "live":
                    await session.send_actions([action])
                elif recorder.recording:
                    recorder.add(action)
                    top_refs.refresh_recording()

        async def try_hotkeys(js_key: str) -> bool:
            held = key_state.held_modifiers
            if Hotkey.parse(settings.screen_request_hotkey).matches_held(held, js_key):
                await session.request_screen()
                return True
            if Hotkey.parse(settings.big_input_hotkey).matches_held(held, js_key):
                big_input_dialog.open()
                return True
            if settings.mode == "snap":
                if Hotkey.parse(settings.snap_start_hotkey).matches_held(held, js_key):
                    recorder.start()
                    top_refs.refresh_recording()
                    ui.notify("Snap recording started.", type="info")
                    return True
                if Hotkey.parse(settings.snap_cancel_hotkey).matches_held(held, js_key):
                    recorder.cancel()
                    top_refs.refresh_recording()
                    ui.notify("Snap recording cancelled.", type="warning")
                    return True
                if Hotkey.parse(settings.snap_send_hotkey).matches_held(held, js_key):
                    actions = recorder.take()
                    top_refs.refresh_recording()
                    if actions:
                        await session.send_actions(actions)
                        ui.notify(f"Sent {len(actions)} actions.", type="positive")
                    return True
            return False

        async def handle_key(e: KeyEventArguments) -> None:
            js_key = str(e.key)
            modifier_name = _MODIFIER_KEYS.get(js_key)
            held = key_state.held_modifiers
            pending = key_state.pending_modifiers
            swallowed = key_state.swallowed_keys

            if dialog_has_focus():
                # Modifier tracking above still runs so it can't desync
                # while a dialog has focus, but nothing typed into a
                # dialog should reach hotkeys or the remote host.
                if modifier_name is not None:
                    if e.action.keydown:
                        held.add(modifier_name)
                    elif e.action.keyup:
                        held.discard(modifier_name)
                        pending.pop(modifier_name, None)
                return

            if modifier_name is not None:
                if e.action.keydown:
                    if e.action.repeat:
                        return
                    held.add(modifier_name)
                    swallowed.discard(js_key)
                    if has_frame["value"]:
                        # Don't forward/record yet - hold it back until we
                        # see what comes next (see comment above).
                        pending[modifier_name] = PressKey(to_protocol_key(js_key))
                    return
                elif e.action.keyup:
                    held.discard(modifier_name)
                    if modifier_name in pending:
                        # Its press was never forwarded (became part of a
                        # swallowed hotkey combo, or the user just tapped
                        # and released it before anything else happened) -
                        # drop the release too, or it gets forwarded on
                        # its own with nothing to pair with.
                        pending.pop(modifier_name)
                        return
                    if js_key in swallowed:
                        swallowed.discard(js_key)
                        return
                    # Otherwise fall through below - the release is
                    # forwarded normally, same as any other key.
                else:
                    return

            if e.action.keyup and js_key in swallowed:
                swallowed.discard(js_key)
                return

            if e.action.keydown and not e.action.repeat:
                if await try_hotkeys(js_key):
                    swallowed.add(js_key)
                    # Hotkey matched - any modifier presses we were
                    # holding back as part of this combo are discarded
                    # entirely (never forwarded), and their eventual
                    # keyup is swallowed too so it doesn't get forwarded
                    # on its own.
                    for name in list(pending):
                        pending.pop(name)
                        swallowed.add(_MODIFIER_JS_KEYS[name])
                    return
                else:
                    # Combo didn't match - whatever modifiers we were
                    # holding back were just ordinary input, send them
                    # now before this key.
                    await flush_pending_modifiers()

            if not has_frame["value"]:
                return

            protocol_key = to_protocol_key(js_key)
            if e.action.keydown:
                if e.action.repeat:
                    return
                action = PressKey(protocol_key)
            elif e.action.keyup:
                action = ReleaseKey(protocol_key)
            else:
                return

            if settings.mode == "live":
                await session.send_actions([action])
            else:
                if recorder.recording:
                    recorder.add(action)
                    top_refs.refresh_recording()

        # ignore=[] so we keep seeing key events (crucially, keyups) even
        # while focus is on the dialogs' own input/textarea elements -
        # see held_modifiers tracking above for why that matters.
        ui.keyboard(on_key=handle_key, ignore=[])

        # --- Splash ---------------------------------------------------------

        render_splash()
