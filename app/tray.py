"""The icon and menu beside the clock."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

import theme
from languages import LANGUAGES


class Tray(QSystemTrayIcon):
    def __init__(self, app):
        super().__init__(theme.app_icon())
        self.app, self.quiet, self.menu = app, False, QMenu()
        self.menu.aboutToShow.connect(self.fill)
        self.setContextMenu(self.menu)
        self.fill()
        self.activated.connect(lambda why: app.window.reveal() if why == QSystemTrayIcon.Trigger else None)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.refresh)
        self.clock.start()
        self.refresh()

    def fill(self):
        app, menu, now = self.app, self.menu, self.app.player.snapshot()
        menu.clear()
        menu.setDefaultAction(menu.addAction("Open VoiceYourAI", app.window.reveal))
        menu.addSeparator()
        stopped = now["state"] == "stopped"
        for text, action in (("Read copied text", app.read_copied), ("Replay last reply", app.player.replay),
                             ("Resume" if now["state"] == "paused" else "Pause", app.player.pause),
                             ("Skip all", app.player.stop), ("Unmute" if now["muted"] else "Mute", app.toggle_mute)):
            menu.addAction(text, action).setEnabled(not stopped)
        menu.addAction("Start" if stopped else "Stop", app.toggle_stopped)
        menu.addSeparator()
        for code in app.settings["languages"]:
            ready = [v for v in app.voices.of(code) if v.ready]
            if len(ready) < 2:
                continue
            choices = menu.addMenu(f"{LANGUAGES[code].name} voice")
            for voice in ready:
                action = choices.addAction(voice.name)
                action.setCheckable(True)
                action.setChecked(app.settings["voices"].get(code) == voice.id)
                action.triggered.connect(lambda _, c=code, v=voice.id: app.settings.put("voices", c, v))
        menu.addSeparator()
        menu.addAction("Load voice model", app.player.load_engine).setEnabled(
            not stopped and now["engine"] in ("unloaded", "failed"))
        menu.addAction("Quit", app.quit)

    def refresh(self):
        now = self.app.player.snapshot()
        if self.quiet != (now["muted"] or now["state"] == "stopped"):
            self.quiet = not self.quiet
            self.setIcon(theme.app_icon(self.quiet))
        waiting = len(now["waiting"])
        self.setToolTip(f"VoiceYourAI: {now['state']}" + (", muted" if now["muted"] else "") + (f", {waiting} waiting" if waiting else ""))
