"""Parsing and matching of hotkey combos like "Ctrl+Shift+R".

Combos are stored/edited as plain strings (Settings), parsed into a
Hotkey for matching against nicegui's KeyEventArguments, and can be
reformatted back into the canonical string for display/editing.
"""

from dataclasses import dataclass

from nicegui.events import KeyEventArguments

_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "shift": "shift",
    "alt": "alt",
    "option": "alt",
    "meta": "meta",
    "cmd": "meta",
    "command": "meta",
    "win": "meta",
}


class InvalidHotkeyError(ValueError):
    pass


@dataclass(frozen=True)
class Hotkey:
    key: str
    ctrl: bool = False
    shift: bool = False
    alt: bool = False
    meta: bool = False

    @classmethod
    def parse(cls, combo: str) -> "Hotkey":
        parts = [p.strip() for p in combo.split("+") if p.strip()]
        if not parts:
            raise InvalidHotkeyError(f"Empty hotkey: {combo!r}")

        *mod_parts, key = parts
        mods = {"ctrl": False, "shift": False, "alt": False, "meta": False}
        for part in mod_parts:
            normalized = _MODIFIER_ALIASES.get(part.lower())
            if normalized is None:
                raise InvalidHotkeyError(f"Unknown modifier {part!r} in {combo!r}")
            mods[normalized] = True

        if not key:
            raise InvalidHotkeyError(f"Missing key in {combo!r}")

        return cls(key=key, **mods)

    def format(self) -> str:
        parts = []
        if self.ctrl:
            parts.append("Ctrl")
        if self.shift:
            parts.append("Shift")
        if self.alt:
            parts.append("Alt")
        if self.meta:
            parts.append("Meta")
        parts.append(self.key)
        return "+".join(parts)

    def matches(self, e: KeyEventArguments) -> bool:
        if e.modifiers.ctrl != self.ctrl:
            return False
        if e.modifiers.shift != self.shift:
            return False
        if e.modifiers.alt != self.alt:
            return False
        if e.modifiers.meta != self.meta:
            return False
        return _key_name(e).lower() == self.key.lower()

    def matches_held(self, held_modifiers: set[str], key: str) -> bool:
        """Like matches(), but compares against modifier state we tracked
        ourselves from keydown/keyup pairs instead of the browser's
        e.modifiers flags.

        Browsers can fail to deliver a modifier's keyup event (most
        commonly when focus was on an <input>/<textarea> at the moment it
        was released, which NiceGUI's keyboard component ignores by
        default) - after that, e.modifiers.ctrl/shift can report stuck
        "true" for every subsequent keystroke, silently breaking any
        hotkey that requires those modifiers to be unpressed (e.g. a bare
        F5). Tracking modifier state ourselves from every keydown/keyup we
        actually observe (see page.py, which updates this regardless of
        where focus currently is) avoids depending on the browser's
        potentially desynced state.
        """
        if self.ctrl != ("ctrl" in held_modifiers):
            return False
        if self.shift != ("shift" in held_modifiers):
            return False
        if self.alt != ("alt" in held_modifiers):
            return False
        if self.meta != ("meta" in held_modifiers):
            return False
        return key.lower() == self.key.lower()


def _key_name(e: KeyEventArguments) -> str:
    # nicegui's KeyEventArguments.key wraps the JS event.key; str() gives
    # the raw value (e.g. "F5", "r", "Enter", "Escape").
    return str(e.key)
