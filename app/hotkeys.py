"""Shortcuts that work in any app."""
import ctypes
import logging
import threading
from ctypes import wintypes

log = logging.getLogger("voice")
MODIFIERS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
WM_HOTKEY, WM_APPLY = 0x0312, 0x8001


def parse(text):
    """'ctrl+shift+f7' as (modifier flags, key code). Raises ValueError."""
    *modifiers, key = text.lower().replace(" ", "").split("+")
    if len(key) == 1 and key.isascii() and key.isalnum():
        code = ord(key.upper())
    elif key[:1] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        code = 0x6F + int(key[1:])
    else:
        raise ValueError("Use a letter, digit or F key together with Ctrl, Alt, Shift or Win.")
    if not modifiers or any(m not in MODIFIERS for m in modifiers) or modifiers == ["shift"]:
        raise ValueError("Include Ctrl, Alt or Win in the shortcut.")
    return sum(MODIFIERS[m] for m in set(modifiers)), code


def label(text):
    return "+".join(part.capitalize() for part in text.split("+")) if text else "Not set"


def typed_letter(text):
    """The letter this shortcut would block. Right Alt counts as Ctrl+Alt on many keyboards."""
    flags, code = parse(text)
    if flags & 3 != 3:
        return ""
    user32 = ctypes.WinDLL("user32")
    keys = (ctypes.c_ubyte * 256)()
    for held in (0x11, 0x12) + ((0x10,) if flags & 4 else ()):
        keys[held] = 0x80
    buffer = ctypes.create_unicode_buffer(8)
    user32.GetKeyboardLayout.restype = ctypes.c_void_p
    count = user32.GetKeyboardLayoutList(0, None)
    layouts = (ctypes.c_void_p * count)()
    user32.GetKeyboardLayoutList(count, layouts)
    for layout in layouts:
        # Flag 4 leaves the keyboard's own state untouched.
        size = user32.ToUnicodeEx(code, 0, keys, buffer, 8, 4, ctypes.c_void_p(layout))
        if size and buffer[0].isprintable() and buffer[0] != "\0":
            return buffer[0]
    return ""


class Hotkeys:
    def __init__(self, actions, wanted):
        self.actions, self.wanted = actions, dict(wanted)
        self.failed = set()  # actions whose shortcut another program already uses
        self._applied = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def set(self, wanted):
        """Apply new shortcuts. Returns the actions that could not be registered."""
        self.wanted = dict(wanted)
        self._applied.clear()
        ctypes.windll.user32.PostThreadMessageW(self._thread.native_id, WM_APPLY, 0, 0)
        self._applied.wait(2)
        return self.failed

    def _register(self, user32):
        self.failed = set()
        for number, action in enumerate(self.actions, 1):
            user32.UnregisterHotKey(None, number)
            keys = self.wanted.get(action)
            if not keys:
                continue
            try:
                flags, code = parse(keys)
                if user32.RegisterHotKey(None, number, flags | 0x4000, code):
                    continue
                log.warning("Shortcut %s is used by another program", keys)
            except ValueError as error:
                log.warning("Shortcut %r: %s", keys, error)
            self.failed.add(action)
        self._applied.set()

    def _run(self):
        user32 = ctypes.WinDLL("user32")
        names = list(self.actions)
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # creates this thread's queue
        self._register(user32)
        user32.SetTimer(None, 0, 3000, None)  # retries, in case a closing copy still held a shortcut
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_APPLY or message.message == 0x0113 and self.failed:
                self._register(user32)
            elif message.message == WM_HOTKEY and 1 <= message.wParam <= len(names):
                try:
                    self.actions[names[message.wParam - 1]]()
                except Exception:
                    log.exception("Shortcut failed")
