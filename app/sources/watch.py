"""Watches the Claude and ChatGPT desktop windows. Runs as its own process, started by the app.

Windows can take long to answer, and this keeps such waits away from playback.
"""
import ctypes
import http.client
import json
import logging
import logging.handlers
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uiautomation as auto

import paths
from sources import chatgpt_chat, claude_chat, windows
from sources.processes import is_chatgpt, is_claude

POLL_SECONDS = 0.6
log = logging.getLogger("watcher")


def load_settings():
    try:
        return json.loads(paths.SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def send(**event):
    connection = http.client.HTTPConnection("127.0.0.1", load_settings().get("port", 8766), timeout=5)
    connection.request("POST", "/window", json.dumps(event),
                       {"X-Voice-Token": paths.TOKEN.read_text(encoding="utf-8").strip()})
    connection.getresponse().read()


class Watcher:
    def __init__(self, report=send):
        self.report = report
        self.claude, self.chatgpt = {}, {}
        self.visible = {}

    def poll(self, apps):
        seen = {"claude_chat": None, "chatgpt_chat": None}
        handles = set()
        for window, path in windows.app_windows():
            handle = window.NativeWindowHandle
            handles.add(handle)
            if windows.minimized(window):
                continue
            if is_claude(path) and apps.get("claude_chat", True):
                seen["claude_chat"] = self._claude(window, handle) or seen["claude_chat"]
            elif is_chatgpt(path) and apps.get("chatgpt_chat", True):
                seen["chatgpt_chat"] = self._chatgpt(window, handle) or seen["chatgpt_chat"]
        for turns in (self.claude, self.chatgpt):
            for handle in set(turns) - handles:
                del turns[handle]
        for app, chat in seen.items():
            if self.visible.get(app) != chat:
                self.visible[app] = chat
                self.report(event="visible", app=app, chat=chat)

    def _claude(self, window, handle):
        turns = self.claude.setdefault(handle, claude_chat.Turns())
        document, address = claude_chat.page(window)
        chat = address if document and claude_chat.is_regular_chat(document, address) else None
        was_busy = turns.generating
        finished = turns.update(chat, bool(chat) and claude_chat.is_generating(document))
        if turns.generating and not was_busy:
            self.report(event="prompt", app="claude_chat", chat=chat)
        if finished:
            text = claude_chat.read_finished_reply(document)
            log.info("Claude chat reply finished, %d characters", len(text))
            if text:
                self.report(event="reply", app="claude_chat", chat=chat, text=text)
        return chat

    def _chatgpt(self, window, handle):
        turn = self.chatgpt.setdefault(handle, chatgpt_chat.Turn())
        page = chatgpt_chat.Page(chatgpt_chat.nodes(windows.snapshot(window)))
        chat = f"window-{handle}"
        was_busy = turn.busy or turn.waiting
        text = turn.update(page)
        if (turn.busy or turn.waiting) and not was_busy:
            self.report(event="prompt", app="chatgpt_chat", chat=chat)
        if text:
            log.info("ChatGPT reply finished, %d characters", len(text))
            self.report(event="reply", app="chatgpt_chat", chat=chat, text=text)
        return chat


def diagnose():
    """Prints counts only, never message text, to help when an app update breaks reading."""
    for window, path in windows.app_windows():
        name = "Claude" if is_claude(path) else "ChatGPT" if is_chatgpt(path) else None
        if not name:
            continue
        started = time.monotonic()
        items = chatgpt_chat.nodes(windows.snapshot(window))
        page = chatgpt_chat.Page(items)
        print(f"{name}: minimized={windows.minimized(window)} texts={sum(not i.button for i in items)} "
              f"buttons={sum(i.button for i in items)} questions={page.questions} answers={page.answers} "
              f"generating={page.generating} read in {time.monotonic() - started:.2f}s")


def main():
    auto.SetGlobalSearchTimeout(1)
    if "--diagnose" in sys.argv:
        return diagnose()
    paths.LOGS.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        paths.LOGS / "watcher.log", maxBytes=200_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    parent = kernel32.OpenProcess(0x100000, False, int(sys.argv[1]))
    if not parent:
        return
    log.info("Watching desktop windows")
    watcher, failing = Watcher(), False
    while kernel32.WaitForSingleObject(parent, 0) != 0:  # stops together with the app
        try:
            watcher.poll(load_settings().get("apps", {}))
            failing = False
        except Exception:
            # Windows vanish mid-read all the time; log only the first in a row.
            if not failing:
                log.exception("Could not read a window, retrying")
            failing = True
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
