"""Starts VoiceYourAI: the local server, sources, shortcuts, window and tray icon."""
import http.client
import logging
import logging.handlers
import os
import subprocess
import sys
from pathlib import Path

if sys.stdout is None or sys.stderr is None:  # there is no console; printing would crash
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QLocale, QObject, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

import paths
import theme
from engine_client import Engine
from hotkeys import Hotkeys
from languages import LANGUAGES
from player import Player
from server import bind, load_token, make_handler
from settings import Settings
from sources import claude_notes, clipboard, codex
from sources.claude_code import Messages
from tray import Tray
from voices import Voices
from window import Window

log = logging.getLogger("voice")


def ask_running_copy(port, token, path):
    """True when another copy of this app answered."""
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        connection.request("POST", path, "{}", {"X-Voice-Token": token})
        return connection.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False


def person_languages():
    """English plus the languages Windows is set to, where the voice supports them."""
    system = QLocale.system()
    codes = {name.replace("_", "-").split("-")[0] for name in [*system.uiLanguages(), system.name()]}
    return [code for code in LANGUAGES if code == "en" or code in codes]


class App(QObject):
    show_window, leave = Signal(), Signal()  # let other threads reach the window safely

    def __init__(self, qt, settings):
        super().__init__()
        self.qt, self.settings = qt, settings
        self.voices = Voices(settings)
        self.engine = Engine(self.voices, settings)
        self.player = Player(self.engine, settings)
        self.hotkeys = Hotkeys({
            "replay": self.player.replay, "pause": self.player.pause, "stop": self.player.stop,
            "mute": self.toggle_mute,
            "turn_off": self.toggle_stopped, "read_copied": self.read_copied, "next_voice": self.next_voice,
        }, settings["hotkeys"])
        self.window, self.tray = Window(self), None
        self.tray = Tray(self)
        self.show_window.connect(self.window.reveal)
        self.leave.connect(self.quit)
        self.told_about_tray = False
        self.server = None

    def toggle_mute(self):
        if not self.player.stopped:
            self.player.mute()

    def toggle_stopped(self):
        if self.player.stopped:
            self.player.turn_on()
        else:
            self.player.turn_off()

    def read_copied(self):
        clipboard.read(self.player)

    def next_voice(self):
        """Switches the voice of the language heard last, and lets it introduce itself."""
        last = self.player.playing or self.player.last
        language = last.pieces[-1][0] if last else self.settings["languages"][0]
        voice = self.voices.next(language)
        if voice and not self.player.stopped:
            self.window._test(language, voice.id)

    def closed_to_tray(self):
        if not self.told_about_tray:
            self.told_about_tray = True
            self.tray.showMessage("VoiceYourAI is still running", "Replies are still read aloud. To quit, right-click "
                                  "the icon beside the clock.", theme.app_icon(), 5000)

    def quit(self):
        self.tray.hide()
        self.player.close()
        self.qt.quit()


def open_port(settings, handler):
    """The chosen port, or the next free one. The hooks read the port from the settings."""
    for port in range(settings["port"], min(settings["port"] + 20, 65535)):
        server = bind(port, handler)
        if server:
            settings["port"] = port
            return server
    return None


def main():
    paths.LOGS.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        paths.LOGS / "voice.log", maxBytes=500_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    settings, token = Settings(), load_token()
    if "--quit" in sys.argv:
        return 0 if ask_running_copy(settings["port"], token, "/quit") else 1
    if ask_running_copy(settings["port"], token, "/show"):
        return 0
    qt = QApplication(sys.argv)
    qt.setApplicationName("VoiceYourAI")
    qt.setStyle("Fusion")
    qt.setQuitOnLastWindowClosed(False)
    if settings.is_new:
        settings["languages"] = person_languages()
    app = App(qt, settings)
    app.server = open_port(settings, make_handler(app.player, token, Messages(app.player),
                                                  app.show_window.emit, app.leave.emit))
    if app.server is None:
        QMessageBox.critical(None, "VoiceYourAI", "No free network port was found on this PC, so apps can't connect.")
        return 1
    settings._save()  # the hooks and the watcher read this file
    codex.start(app.player, settings)
    claude_notes.start(app.player, settings)
    clipboard.start(app.player, settings)
    watcher = subprocess.Popen([sys.executable, str(paths.APP / "sources" / "watch.py"), str(os.getpid())],
                               creationflags=subprocess.CREATE_NO_WINDOW)
    log.info("Ready on port %s", settings["port"])
    app.player.turn_on()
    app.tray.show()
    if "--hidden" not in sys.argv:
        app.window.reveal()
    try:
        return qt.exec()
    finally:
        watcher.terminate()
        app.server.shutdown()
        app.server.server_close()
        log.info("Stopped")


if __name__ == "__main__":
    sys.exit(main())
