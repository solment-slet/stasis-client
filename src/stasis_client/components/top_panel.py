from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from stasis_client.recorder import ActionRecorder
from stasis_client.session import AethernetSession
from stasis_client.settings import Settings


@dataclass
class TopPanelRefs:
    """Handles the page needs to push updates into the panel from
    outside (e.g. when a new error arrives, or recorded events change)."""

    refresh_errors: Callable[[list[str]], None]
    refresh_stream_mode: Callable[[str], None]
    refresh_recording: Callable[[], None]
    refresh_mode_badge: Callable[[str], None]


def render_top_panel(
    *,
    session: AethernetSession,
    recorder: ActionRecorder,
    settings: Settings,
    on_open_settings: Callable[[], None],
    on_disconnect: Callable[[], None],
) -> TopPanelRefs:
    event_index = {"i": 0}

    with ui.row().classes(
        "w-full items-center gap-4 px-4 py-2 bg-neutral-900 border-b border-neutral-800"
    ):
        ui.label("Aethernet Stasis").classes(
            "text-neutral-300 font-medium tracking-wide"
        )

        ui.separator().props("vertical").classes("bg-neutral-700")

        stream_mode_label = ui.label(f"Stream: {session.stream_mode}").classes(
            "text-neutral-400 text-sm font-mono"
        )

        mode_badge = ui.badge(settings.mode.upper()).classes(
            "text-xs "
            + ("bg-emerald-700" if settings.mode == "live" else "bg-amber-700")
        )

        recording_label = ui.label("").classes("text-red-400 text-sm font-mono")

        with ui.row().classes("items-center gap-1") as events_nav:
            prev_btn = ui.button(icon="chevron_left").props("flat dense size=sm")
            events_counter = ui.label("0 / 0").classes(
                "text-neutral-400 text-xs font-mono w-16 text-center"
            )
            next_btn = ui.button(icon="chevron_right").props("flat dense size=sm")
            event_label = ui.label("").classes(
                "text-neutral-300 text-xs max-w-xs truncate"
            )
        events_nav.set_visibility(recorder.recording)

        ui.space()

        with ui.button(icon="report_problem").props("flat dense round"):
            error_badge = ui.badge("0").props("color=red floating").classes("text-xs")
            with ui.menu():
                error_list_column = ui.column().classes("p-2 gap-1 max-w-md")

        ui.button(
            icon="content_paste_go", on_click=lambda: session.upload_clipboard()
        ).props("flat dense round").tooltip("Send local clipboard to remote host")
        ui.button(
            icon="content_paste", on_click=lambda: session.download_clipboard()
        ).props("flat dense round").tooltip("Pull remote clipboard to local")

        ui.button(icon="settings", on_click=on_open_settings).props(
            "flat dense round"
        ).tooltip("Settings")
        ui.button(icon="link_off", on_click=on_disconnect).props(
            "flat dense round color=red"
        ).tooltip("Disconnect")

    def update_events_view() -> None:
        events = recorder.events
        count = len(events)
        recording_label.text = "● REC" if recorder.recording else ""
        events_nav.set_visibility(recorder.recording)
        if count == 0:
            events_counter.text = "0 / 0"
            event_label.text = ""
            return
        event_index["i"] = min(event_index["i"], count - 1)
        events_counter.text = f"{event_index['i'] + 1} / {count}"
        event_label.text = events[event_index["i"]].label

    def go_prev() -> None:
        if recorder.events:
            event_index["i"] = (event_index["i"] - 1) % len(recorder.events)
            update_events_view()

    def go_next() -> None:
        if recorder.events:
            event_index["i"] = (event_index["i"] + 1) % len(recorder.events)
            update_events_view()

    prev_btn.on_click(go_prev)
    next_btn.on_click(go_next)

    def refresh_stream_mode(mode: str) -> None:
        stream_mode_label.text = f"Stream: {mode}"

    def refresh_recording() -> None:
        event_index["i"] = 0
        update_events_view()

    def refresh_errors(messages: list[str]) -> None:
        error_badge.text = str(len(messages))
        error_list_column.clear()
        with error_list_column:
            if not messages:
                ui.label("No errors.").classes("text-neutral-500 text-sm")
            for message in messages[-20:][::-1]:
                ui.label(message).classes(
                    "text-red-300 text-xs font-mono whitespace-pre-wrap"
                )

    def refresh_mode_badge(mode: str) -> None:
        mode_badge.text = mode.upper()
        mode_badge.classes(
            remove="bg-emerald-700 bg-amber-700",
            add="bg-emerald-700" if mode == "live" else "bg-amber-700",
        )

    update_events_view()

    return TopPanelRefs(
        refresh_errors=refresh_errors,
        refresh_stream_mode=refresh_stream_mode,
        refresh_recording=refresh_recording,
        refresh_mode_badge=refresh_mode_badge,
    )
