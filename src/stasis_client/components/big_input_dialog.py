from collections.abc import Callable

from aethernet.stasis.actions import TypeText
from nicegui import ui


def render_big_input_dialog(*, on_submit: Callable[[TypeText], None]) -> ui.dialog:
    """Builds the big-input dialog once; call .open() to show it.

    Submits on the Submit button or Shift+Enter. Esc closes without
    submitting (native <textarea> behavior via NiceGUI's dialog, which
    already closes on Esc).
    """
    with (
        ui.dialog() as dialog,
        ui.card().classes("w-[640px] max-w-full bg-neutral-900 text-neutral-200"),
    ):
        ui.label("Send text").classes("text-neutral-300 font-medium")
        textarea = (
            ui.textarea(placeholder="Type text to send to the remote host...")
            .classes("w-full")
            .props("rows=10 autofocus outlined dark")
        )

        def submit() -> None:
            text = textarea.value or ""
            if not text:
                dialog.close()
                return
            on_submit(TypeText(text))
            textarea.value = ""
            dialog.close()

        def on_keydown(e) -> None:
            if e.args.get("key") == "Enter" and e.args.get("shiftKey"):
                submit()

        textarea.on("keydown", on_keydown)

        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat")
            ui.button("Send (Shift+Enter)", on_click=submit).props("color=primary")

    return dialog
