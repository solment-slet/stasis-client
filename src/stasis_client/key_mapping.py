"""Translation of browser keyboard events into press_key/release_key
Actions for live-mode typing directly on the remote screen.

Printable single characters (letters, digits, punctuation) are sent as-is
(InputManager falls back to sending them straight to pynput). Everything
else (navigation, modifiers, function keys, ...) is mapped to the
protocol's Key enum so it matches what the server understands.

Bulk text entry (the big-input popup) does NOT go through this module -
it sends one TypeText action instead, see components/big_input_dialog.py.

Note: ui.keyboard ignores events while focus is on an input/textarea by
default, so keys typed into the settings/big-input dialogs never reach
this translation layer in the first place - no extra bookkeeping needed.
"""

from aethernet.stasis.actions import Key

# JS KeyboardEvent.key -> protocol Key. Only entries that need translating;
# single printable characters pass through untouched.
_JS_KEY_TO_KEY: dict[str, Key] = {
    "ArrowUp": Key.up,
    "ArrowDown": Key.down,
    "ArrowLeft": Key.left,
    "ArrowRight": Key.right,
    "Home": Key.home,
    "End": Key.end,
    "PageUp": Key.page_up,
    "PageDown": Key.page_down,
    "Enter": Key.enter,
    "Tab": Key.tab,
    " ": Key.space,
    "Spacebar": Key.space,
    "Backspace": Key.backspace,
    "Delete": Key.delete,
    "Insert": Key.insert,
    "Escape": Key.esc,
    "Shift": Key.shift,
    "Control": Key.ctrl,
    "Alt": Key.alt,
    "AltGraph": Key.alt_gr,
    "Meta": Key.cmd,
    "CapsLock": Key.caps_lock,
    "NumLock": Key.num_lock,
    "ScrollLock": Key.scroll_lock,
    "F1": Key.f1,
    "F2": Key.f2,
    "F3": Key.f3,
    "F4": Key.f4,
    "F5": Key.f5,
    "F6": Key.f6,
    "F7": Key.f7,
    "F8": Key.f8,
    "F9": Key.f9,
    "F10": Key.f10,
    "F11": Key.f11,
    "F12": Key.f12,
    "F13": Key.f13,
    "F14": Key.f14,
    "F15": Key.f15,
    "F16": Key.f16,
    "F17": Key.f17,
    "F18": Key.f18,
    "F19": Key.f19,
    "F20": Key.f20,
    "ContextMenu": Key.menu,
    "Pause": Key.pause,
    "PrintScreen": Key.print_screen,
    "MediaPlayPause": Key.media_play_pause,
    "MediaTrackNext": Key.media_next,
    "MediaTrackPrevious": Key.media_previous,
    "AudioVolumeUp": Key.media_volume_up,
    "AudioVolumeDown": Key.media_volume_down,
    "AudioVolumeMute": Key.media_volume_mute,
}


def to_protocol_key(js_key: str) -> str:
    """Returns either a Key enum value (as str) or the raw character to
    send to press_key/release_key."""
    mapped = _JS_KEY_TO_KEY.get(js_key)
    return str(mapped) if mapped is not None else js_key
