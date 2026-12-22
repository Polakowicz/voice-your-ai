"""Which program a window or copied text belongs to."""
import ctypes
import os
from ctypes import wintypes


def process_path(pid):
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buffer, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value.lower()
    finally:
        kernel32.CloseHandle(handle)


def is_claude(path):
    return os.path.basename(path) == "claude.exe"


def is_chatgpt(path):
    return (os.path.basename(path) in ("chatgpt.exe", "codex.exe") and "\\resources\\" not in path
            and any(p in path for p in ("\\openai.codex_", "\\openai.chatgpt-", "\\openai.chatgpt_")))
