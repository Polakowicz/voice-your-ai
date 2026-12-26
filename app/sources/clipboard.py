"""Copied text: read on request, or by itself when it was copied in a Claude or ChatGPT app."""
import ctypes
import threading
import time
from ctypes import wintypes

from queue_rules import COPIED, MANUAL, Item
from sources.processes import is_chatgpt, is_claude, process_path

user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
user32.GetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardOwner.restype = wintypes.HWND
kernel32.GlobalLock.argtypes = kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p


def text():
    for _ in range(10):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        handle = user32.GetClipboardData(13)  # Unicode text
        pointer = kernel32.GlobalLock(handle) if handle else None
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def copied_in_chat_app():
    """Checks only who copied, without looking at the content."""
    owner, pid = user32.GetClipboardOwner(), wintypes.DWORD()
    if not owner:
        return False
    user32.GetWindowThreadProcessId(owner, ctypes.byref(pid))
    path = process_path(pid.value) if pid.value else ""
    return is_claude(path) or is_chatgpt(path)


def read(player):
    copied = text()
    return bool(copied.strip()) and player.submit(Item(copied, kind=MANUAL))


def start(player, settings):
    def follow():
        last = user32.GetClipboardSequenceNumber()
        while True:
            time.sleep(0.4)
            now = user32.GetClipboardSequenceNumber()
            if now != last and settings["read_on_copy"] and not player.stopped and copied_in_chat_app():
                copied = text()
                if copied.strip():
                    player.submit(Item(copied, kind=COPIED))
            last = now

    threading.Thread(target=follow, daemon=True).start()
