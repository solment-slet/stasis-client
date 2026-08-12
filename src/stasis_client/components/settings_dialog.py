from collections.abc import Callable

from nicegui import ui

from stasis_client.hotkeys import Hotkey, InvalidHotkeyError
from stasis_client.logging_utils import BroadcastLogHandler
from stasis_client.settings import Settings


def render_settings_dialog(
    *,
    settings: Settings,
    log_handler: BroadcastLogHandler,
    on_save: Callable[[Settings], None],
) -> ui.dialog:
    """Builds the settings dialog once; call .open() to show it."""

    draft = {
        "mode": settings.mode,
        "stream_mode": settings.stream_mode,
        "stream_interval_ms": settings.stream_interval_ms,
        "screen_request_hotkey": settings.screen_request_hotkey,
        "big_input_hotkey": settings.big_input_hotkey,
        "snap_start_hotkey": settings.snap_start_hotkey,
        "snap_cancel_hotkey": settings.snap_cancel_hotkey,
        "snap_send_hotkey": settings.snap_send_hotkey,
        "multi_click_window_ms": settings.multi_click_window_ms,
    }

    def _set_multi_click_window(value: str | int | None) -> None:
        if value is not None:
            draft["multi_click_window_ms"] = int(value)

    def _set_stream_interval_ms(value: str | int | None) -> None:
        if value is not None:
            draft["stream_interval_ms"] = int(value)

    with (
        ui.dialog() as dialog,
        ui.card().classes("w-[640px] max-w-full bg-neutral-900 text-neutral-200"),
    ):
        with ui.tabs().classes("w-full") as tabs:
            general_tab = ui.tab("General")
            hotkeys_tab = ui.tab("Hotkeys")
            logs_tab = ui.tab("Logs")

        with ui.tab_panels(tabs, value=general_tab).classes(
            "w-full max-h-[60vh] overflow-y-auto"
        ):
            with ui.tab_panel(general_tab):
                ui.select(
                    {
                        "live": "Live - send events immediately",
                        "snap": "Snap - record, then send",
                    },
                    label="Session mode",
                    value=draft["mode"],
                    on_change=lambda e: draft.__setitem__("mode", e.value),
                ).classes("w-full")

                ui.number(
                    "Multi-click window (ms)",
                    value=float(draft["multi_click_window_ms"]),
                    min=100,
                    max=1000,
                    step=50,
                    on_change=lambda e: _set_multi_click_window(e.value),
                ).classes("w-full").tooltip(
                    "How long to wait after a click to see if more follow, "
                    "before sending it as a single/double/... click."
                )

                ui.separator().classes("my-2")
                ui.label("Screen streaming").classes("text-neutral-400 text-sm")

                interval_input = ui.number(
                    "Interval (ms)",
                    value=float(draft["stream_interval_ms"]),
                    min=50,
                    max=10000,
                    step=50,
                    on_change=lambda e: _set_stream_interval_ms(e.value),
                ).classes("w-full")
                interval_input.set_visibility(draft["stream_mode"] == "interval")

                def on_stream_mode_change(e) -> None:
                    draft["stream_mode"] = e.value
                    interval_input.set_visibility(e.value == "interval")

                ui.select(
                    {
                        "on_request": "On request - frame sent when you press the hotkey",
                        "interval": "Interval - frames streamed continuously",
                    },
                    label="Stream mode",
                    value=draft["stream_mode"],
                    on_change=on_stream_mode_change,
                ).classes("w-full")

            with ui.tab_panel(hotkeys_tab):
                error_label = ui.label("").classes("text-red-400 text-sm")

                def hotkey_field(field_name: str, label: str) -> None:
                    def on_change(e) -> None:
                        try:
                            Hotkey.parse(e.value)
                        except InvalidHotkeyError as err:
                            error_label.text = str(err)
                            return
                        error_label.text = ""
                        draft[field_name] = e.value

                    ui.input(
                        label, value=str(draft[field_name]), on_change=on_change
                    ).classes("w-full")

                ui.label("Combos like Ctrl+Shift+R.").classes(
                    "text-neutral-500 text-xs"
                )
                hotkey_field(
                    "screen_request_hotkey", "Request screen frame (on_request mode)"
                )
                hotkey_field("big_input_hotkey", "Open big text input")
                hotkey_field("snap_start_hotkey", "Snap: start recording")
                hotkey_field("snap_cancel_hotkey", "Snap: cancel recording")
                hotkey_field("snap_send_hotkey", "Snap: send recording")

            with ui.tab_panel(logs_tab):
                log_view = ui.log(max_lines=500).classes(
                    "w-full h-64 bg-black text-emerald-300 font-mono text-xs"
                )
                for line in log_handler.history():
                    log_view.push(line)

                async def on_log_line(line: str) -> None:
                    log_view.push(line)

                log_handler.add_listener(on_log_line)
                # Each browser tab/reconnect re-runs render_settings_dialog(),
                # registering a fresh listener closed over this client's
                # log_view. Without unregistering it, a dead/disconnected
                # client's listener keeps firing on every future log line,
                # pushing into a UI element NiceGUI has already garbage
                # collected - hence "Client has been deleted but is still
                # being used". Tie the listener's lifetime to this client.
                ui.context.client.on_disconnect(
                    lambda: log_handler.remove_listener(on_log_line)
                )

        with ui.row().classes("w-full justify-end gap-2 pt-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat")

            def save() -> None:
                new_settings = Settings(**draft)  # type: ignore[arg-type]
                new_settings.save()
                on_save(new_settings)
                dialog.close()

            ui.button("Save", on_click=save).props("color=primary")

    return dialog
