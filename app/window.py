"""The app window: Home, Voices, Reading, Apps and chats, Shortcuts and Settings."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QSlider, QStackedWidget, QVBoxLayout, QWidget)

import autostart
import hotkeys
import theme
import updates
from languages import LANGUAGES
from queue_rules import MANUAL, Item
from settings import APPS, HOTKEYS
from sources import claude_code, codex
from theme import Switch, Wrap
from voice_page import VoicePage

PAGES = [("home", "Home"), ("voices", "Voices"), ("reading", "Reading"), ("apps", "Apps and chats"),
         ("keys", "Shortcuts"), ("settings", "Settings")]
OVERLAP = [("Add to queue", "queue", "Replies play one after another"),
           ("Play newest now", "newest", "A reply from another chat cuts off the current one"),
           ("Keep only newest", "latest", "The current reply finishes, then only the newest plays"),
           ("Open chat only", "open", "Only the chat on screen, or the one you last wrote in, is read")]
SHORTCUTS = {"replay": "Replay last reply", "pause": "Pause or resume", "stop": "Skip all",
             "mute": "Mute or unmute", "turn_off": "Stop or start", "read_copied": "Read copied text", "next_voice": "Next voice"}
STATES = {"ready": "Ready", "speaking": "Speaking", "preparing": "Preparing speech", "paused": "Paused", "stopped": "Stopped"}
ENGINE = {"unloaded": "Not loaded", "loading": "Loading…", "loaded": "Loaded", "failed": "Failed to start"}


def soft(text=""):
    return QLabel(text, objectName="soft", wordWrap=True)


def row(text, hint="", *controls, label_for=None):
    """A line with a name on the left and its controls on the right."""
    frame = QFrame(objectName="row")
    line = QHBoxLayout(frame)
    line.setContentsMargins(0, 10, 0, 10)
    line.setSpacing(8)
    words = QVBoxLayout()
    words.setSpacing(1)
    name = QLabel(text, wordWrap=True)
    words.addWidget(name)
    frame.hint = soft(hint)
    frame.hint.setVisible(bool(hint))
    words.addWidget(frame.hint)
    line.addLayout(words, 1)
    for control in controls:
        line.addWidget(control, 0, Qt.AlignVCenter)
        if not control.accessibleName():
            control.setAccessibleName(text)
    return frame


def small_button(icon, name, action):
    button = QPushButton(toolTip=name)
    button.setAccessibleName(name)
    button.icon_name = icon
    button.setIcon(theme.icon(icon))
    button.clicked.connect(lambda: action())
    return button


def button(icon, text, action):
    made = QPushButton(f" {text}")  # the space keeps the icon and words apart
    made.setAccessibleName(text)
    made.icon_name = icon
    made.setIcon(theme.icon(icon))
    made.clicked.connect(lambda: action())
    return made


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()


class KeyDialog(QDialog):
    """Asks for a new shortcut by pressing it."""

    def __init__(self, parent, action, now):
        super().__init__(parent)
        self.setWindowTitle(SHORTCUTS[action])
        self.keys = now
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Press the new shortcut, for example Ctrl+Shift+F7"))
        self.shown = QLabel(hotkeys.label(now), objectName="heading", alignment=Qt.AlignCenter)
        self.shown.setMinimumHeight(48)
        box.addWidget(self.shown)
        self.note = QLabel(objectName="bad", wordWrap=True)
        self.note.setMinimumSize(320, 40)
        box.addWidget(self.note)
        buttons = QDialogButtonBox()
        self.ok = buttons.addButton("Use shortcut", QDialogButtonBox.AcceptRole)
        turn_off = buttons.addButton("Turn off", QDialogButtonBox.ResetRole)
        cancel = buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        for b in (self.ok, turn_off, cancel):
            b.setFocusPolicy(Qt.NoFocus)  # so that Space and Enter can be part of the pressed keys
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        turn_off.clicked.connect(self._turn_off)
        box.addWidget(buttons)
        self.setFocusPolicy(Qt.StrongFocus)

    def _turn_off(self):
        self.keys = ""
        self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.reject()
        if event.key() in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
            return
        held = event.modifiers()
        parts = [n for n, m in (("ctrl", Qt.ControlModifier), ("alt", Qt.AltModifier), ("shift", Qt.ShiftModifier),
                                ("win", Qt.MetaModifier)) if held & m]
        code = event.nativeVirtualKey()
        key = f"f{code - 0x6F}" if 0x70 <= code <= 0x87 else chr(code).lower() if 0x30 <= code <= 0x5A else "?"
        self.offer("+".join([*parts, key]))

    def offer(self, keys):
        try:
            hotkeys.parse(keys)
            letter = hotkeys.typed_letter(keys)
            if letter:
                raise ValueError(f"This would stop you from typing “{letter}”. Choose another shortcut.")
        except ValueError as error:
            self.note.setText(str(error))
            self.ok.setEnabled(False)
            return
        self.keys = keys
        self.shown.setText(hotkeys.label(keys))
        self.note.clear()
        self.ok.setEnabled(True)


class Window(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.settings, self.player, self.voices = app, app.settings, app.player, app.voices
        self.setWindowTitle("VoiceYourAI")
        self.setWindowIcon(theme.app_icon())
        self.resize(840, 640)
        self.setMinimumSize(560, 480)
        across = QHBoxLayout(self)
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(0)
        side = QFrame(objectName="side")
        side.setFixedWidth(176)
        menu = QVBoxLayout(side)
        menu.setContentsMargins(8, 14, 8, 10)
        menu.setSpacing(3)
        self.need_model = []  # buttons on the Voices page that work only while the app isn't stopped
        self.stack, self.nav, self.pages = QStackedWidget(), QButtonGroup(self), {}
        for name, text in PAGES:
            entry = QPushButton(f"  {text}", checkable=True)
            entry.icon_name = name
            entry.clicked.connect(lambda _, n=name: self.go(n))
            self.nav.addButton(entry)
            menu.addWidget(entry)
            self.pages[name] = (entry, self._page(getattr(self, f"_{name}_page")()))
        menu.addStretch()
        self.pin = QPushButton("  Keep on top", checkable=True, checked=self.settings["pinned"])
        self.pin.icon_name = "pin"
        self.pin.toggled.connect(self._pin)
        menu.addWidget(self.pin)
        self.editor = VoicePage(self.voices, app.engine, self.player)
        self.editor.closed.connect(lambda: self.go("voices"))
        self.editor_page = self._page(self.editor)
        across.addWidget(side)
        across.addWidget(self.stack, 1)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.settings["pinned"])
        self._shown = None
        self.clock = QTimer(self, interval=200)
        self.clock.timeout.connect(self.refresh)
        QApplication.styleHints().colorSchemeChanged.connect(lambda _: self.recolor())
        self.settings.watch(lambda name, value: theme.choose(value) if name == "appearance" else None)
        theme.choose(self.settings["appearance"])
        self.recolor()
        self.go("home")

    def _page(self, content):
        area = QScrollArea(widgetResizable=True)
        area.setWidget(content)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.stack.addWidget(area)
        return area

    @staticmethod
    def _column(title, text=""):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(24, 20, 24, 20)
        box.setSpacing(0)
        if title:
            box.addWidget(QLabel(title, objectName="title"))
        if text:
            box.addWidget(soft(text))
            box.addSpacing(12)
        return page, box

    def recolor(self):
        theme.apply(QApplication.instance())
        for b in self.findChildren(QPushButton):
            if getattr(b, "icon_name", None):
                b.setIcon(theme.icon(b.icon_name))
                b.setIconSize(QSize(16, 16))

    def go(self, name):
        if self.editor.recorder.stream:
            self.editor._stop_recording()
        entry, page = self.pages[name]
        entry.setChecked(True)
        if name == "voices":
            self._fill_voices()
        elif name == "apps":
            self._sync_apps()
        elif name == "keys":
            self._sync_keys()
        self.stack.setCurrentWidget(page)
        self.refresh()

    def edit_voice(self, voice=None, language=None):
        self.pages["voices"][0].setChecked(True)
        self.editor.open(voice, language)
        self.stack.setCurrentWidget(self.editor_page)

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def showEvent(self, event):
        self.clock.start()
        self.refresh()

    def hideEvent(self, event):
        self.clock.stop()

    def closeEvent(self, event):
        event.ignore()
        if self.editor.recorder.stream:
            self.editor._stop_recording()
        self.hide()
        self.app.closed_to_tray()

    def _pin(self, on):
        self.settings["pinned"] = on
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.reveal()

    # Home

    def _home_page(self):
        page, box = self._column("")
        card = QFrame(objectName="card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(16, 14, 16, 16)
        self.state = soft()
        self.now = QLabel(wordWrap=True, objectName="heading", textFormat=Qt.PlainText)
        self.now.setMinimumHeight(48)
        self.now.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.progress = QProgressBar(textVisible=False, maximum=1000)
        self.progress.setAccessibleName("Progress of this reply")
        for widget in (self.state, self.now, self.progress):
            inside.addWidget(widget)
        box.addWidget(card)
        box.addSpacing(12)
        self.pause = button("pause", "Pause", self.player.pause)
        self.mute = button("mute", "Mute", self.app.toggle_mute)
        self.controls = [self.pause, button("skip", "Skip", self.player.skip),
                         button("skip_all", "Skip all", self.player.stop),
                         button("replay", "Replay last", self.player.replay), self.mute]
        self.power = button("stop", "Stop", self._stop_or_start)
        box.addLayout(Wrap(*self.controls, self.power))
        self.problem = QLabel(objectName="bad", wordWrap=True)
        box.addWidget(self.problem)
        box.addSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("Queue", objectName="heading"))
        heading.addStretch()
        self.count = soft()
        heading.addWidget(self.count)
        box.addLayout(heading)
        box.addSpacing(6)
        self.queue = QVBoxLayout()
        self.queue.setSpacing(0)
        box.addLayout(self.queue)
        box.addStretch()
        self.tiles, self.facts = QGridLayout(), []
        self.tiles.setSpacing(8)
        for i, text in enumerate(("Voice engine", "Graphics memory", "Time to start")):
            tile = QFrame(objectName="card")
            column = QVBoxLayout(tile)
            column.addWidget(soft(text))
            value = QLabel(objectName="heading")
            value.setMinimumHeight(32)  # as high as the button, so that the tiles line up
            column.addWidget(value)
            self.facts.append(value)
            self.tiles.addWidget(tile, 0, i)
            if i == 0:  # wider, with room for its button
                self.model = QPushButton("Load", toolTip="Gets ready now, so the next reply starts sooner")
                self.model.setAccessibleName("Load voice model")
                self.model.clicked.connect(self._load)
                across = QHBoxLayout()
                across.addWidget(value, 1)
                across.addWidget(self.model)
                column.addLayout(across)
        box.addSpacing(12)
        box.addLayout(self.tiles)
        self.narrow = None
        return page

    def resizeEvent(self, event):
        """The voice engine gets a line of its own when the three facts don't fit beside each other."""
        narrow = self.width() < 680
        if narrow == self.narrow:
            return
        self.narrow = narrow
        engine, memory, delay = (fact.parentWidget() for fact in self.facts)
        if narrow:
            places, stretches = ((engine, 0, 0, 1, 2), (memory, 1, 0), (delay, 1, 1)), (1, 1, 0)
        else:
            places, stretches = ((engine, 0, 0), (memory, 0, 1), (delay, 0, 2)), (3, 2, 2)
        for place in places:
            self.tiles.addWidget(*place)
        for column, stretch in enumerate(stretches):
            self.tiles.setColumnStretch(column, stretch)

    def refresh(self):
        now = self.player.snapshot()
        job, state = now["playing"], STATES[now["state"]]
        if job:
            state += f" · {APPS.get(job.item.app) or 'Copied text'}" if not job.test else " · Voice test"
        stopped = now["state"] == "stopped"
        self.state.setText(state + (" · Muted" if now["muted"] and not stopped else ""))
        self.now.setText(now["text"] or ("Choose Start to hear new replies" if stopped else
                                         "Unmute to hear new replies" if now["muted"] else "New replies will be read aloud"))
        self.progress.setValue(int(now["progress"] * 1000))
        self._relabel(self.pause, "Resume" if now["state"] == "paused" else "Pause",
                      "play" if now["state"] == "paused" else "pause")
        self._relabel(self.mute, "Unmute" if now["muted"] else "Mute", "sound" if now["muted"] else "mute")
        self._relabel(self.power, "Start" if stopped else "Stop", "play" if stopped else "stop")
        self.power.setToolTip("Reads new replies again" if stopped else
                              "Stops reading, ignores new replies and frees graphics memory")
        for b in (*self.controls, self.restart, *self.need_model):
            b.setEnabled(not stopped)
        self.problem.setText(now["error"] or "")
        self.problem.setVisible(bool(now["error"]))
        self.facts[0].setText(ENGINE[now["engine"]])
        self.model.setEnabled(not stopped and now["engine"] in ("unloaded", "failed"))
        memory = now["memory"]
        self.facts[1].setText(f"{memory['used'] / 2**30:.1f} of {memory['total'] / 2**30:.0f} GB" if memory else "Not in use")
        self.facts[2].setText(f"{now['start_delay']:.1f} s" if now["start_delay"] is not None else "–")
        waiting = now["waiting"]
        if waiting != self._shown:
            self._shown = waiting
            self.count.setText(f"{len(waiting)} waiting" if waiting else "")
            clear(self.queue)
            if not waiting:
                self.queue.addWidget(row("Nothing is waiting"))
            for entry in waiting[:20]:
                line = row("", APPS.get(entry.item.app) or "Copied text",
                           small_button("close", "Remove from queue", lambda e=entry: self.player.remove(e)))
                name = line.findChild(QLabel)
                name.setTextFormat(Qt.PlainText)
                name.setText(entry.preview())
                self.queue.addWidget(line)

    def _stop_or_start(self):
        self.app.toggle_stopped()
        self.refresh()

    def _load(self):
        self.model.setEnabled(False)  # at once, so that a second click does nothing
        self.player.load_engine()

    @staticmethod
    def _relabel(b, text, icon):
        if b.accessibleName() != text:
            b.setText(f" {text}")
            b.setAccessibleName(text)
            b.icon_name = icon
            b.setIcon(theme.icon(icon))

    # Voices

    def _voices_page(self):
        page, box = self._column("Voices", "Add several voices for each language and switch at any time.")
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("add", "Add voice", self.edit_voice))
        self.pick = button("language", "Languages", lambda: None)
        self.pick.setMenu(QMenu(self.pick))
        self.pick.menu().aboutToShow.connect(self._language_menu)
        actions.addWidget(self.pick)
        actions.addStretch()
        box.addLayout(actions)
        box.addSpacing(12)
        self.voice_rows = QVBoxLayout()
        self.voice_rows.setSpacing(0)
        box.addLayout(self.voice_rows)
        per_app = Switch(self.settings["voice_per_app"])
        per_app.toggled.connect(lambda on: (self.settings.__setitem__("voice_per_app", on), self._fill_voices()))
        box.addWidget(row("Use a different voice for ChatGPT", "Hear whether Claude or ChatGPT is speaking", per_app))
        box.addStretch()
        return page

    def _language_menu(self):
        menu, chosen = self.pick.menu(), self.settings["languages"]
        menu.clear()
        for code, language in LANGUAGES.items():
            action = menu.addAction(language.name)
            action.setCheckable(True)
            action.setChecked(code in chosen)
            action.setEnabled(chosen != [code])  # one always stays
            action.toggled.connect(lambda on, c=code: self._use_language(c, on))

    def _use_language(self, code, on):
        self.settings["languages"] = [c for c in self.settings["languages"] if c != code] + ([code] if on else [])
        self._fill_voices()

    def _fill_voices(self):
        clear(self.voice_rows)
        self.need_model = []
        voices, per_app = self.voices.all(), self.settings["voice_per_app"]
        for code in self.settings["languages"]:
            name, own = LANGUAGES[code].name, [v for v in voices if v.language == code]
            if not own:
                fallback = self.voices.chosen(code)
                hint = f"Uses “{fallback.name}”, with an accent" if fallback else "Uses a temporary voice"
                add = QPushButton("Add voice")
                add.clicked.connect(lambda _, c=code: self.edit_voice(language=c))
                play = small_button("play", f"Play {name} voice", lambda c=code: self._test(c))
                self.need_model.append(play)
                self.voice_rows.addWidget(row(name, hint, play, add))
                continue
            for voice in own:
                if not voice.ready:
                    fix = QPushButton("Add words")
                    fix.clicked.connect(lambda _, v=voice: self.edit_voice(v))
                    self.voice_rows.addWidget(row(f"{name}: {voice.name}", "Not used until you enter its exact words", fix))
            ready = [v for v in own if v.ready]
            if not ready:
                continue
            box = QComboBox(minimumWidth=150)
            box.setAccessibleName(f"{name} voice")
            for voice in ready:
                box.addItem(voice.name, voice.id)
            box.setCurrentIndex(max(0, box.findData(self.settings["voices"].get(code))))
            box.currentIndexChanged.connect(lambda _, b=box, c=code: self.settings.put("voices", c, b.currentData()))
            play = small_button("play", f"Play {name} voice", lambda b=box, c=code: self._test(c, b.currentData()))
            self.need_model.append(play)
            self.voice_rows.addWidget(row(
                name, "Claude and other text" if per_app else f"{len(ready)} voices" if len(ready) > 1 else "", box, play,
                small_button("edit", f"Edit {name} voice", lambda b=box: self.edit_voice(self.voices.get(b.currentData())))))
            if per_app:
                other = QComboBox(minimumWidth=150)
                other.setAccessibleName(f"{name} voice for ChatGPT")
                other.addItem("Same as Claude", "")
                for voice in ready:
                    other.addItem(voice.name, voice.id)
                other.setCurrentIndex(max(0, other.findData(self.settings["app_voices"]["chatgpt"].get(code, ""))))
                other.currentIndexChanged.connect(lambda _, b=other, c=code: self.settings.put(
                    "app_voices", "chatgpt", {**self.settings["app_voices"]["chatgpt"], c: b.currentData()}))
                self.voice_rows.addWidget(row(f"{name} for ChatGPT", "", other))

    def _test(self, language, voice_id=None):
        if self.player.muted:
            self.app.toggle_mute()
        voice = self.voices.get(voice_id) if voice_id else self.voices.chosen(language)
        self.player.submit(Item(LANGUAGES[language].sample, kind=MANUAL, language=language, voice=voice or False))

    # Simple settings

    def _switch(self, name):
        control = Switch(self.settings[name])
        control.toggled.connect(lambda on: self.settings.__setitem__(name, on))
        return control

    def _choice(self, name, options):
        control = QComboBox(minimumWidth=170)
        for option in options:
            control.addItem(option[0], option[1])
        control.setCurrentIndex(max(0, control.findData(self.settings[name])))
        control.currentIndexChanged.connect(lambda _: self.settings.__setitem__(name, control.currentData()))
        return control

    def _slider(self, name, low, high, step, show):
        slider, value = QSlider(Qt.Horizontal, minimum=low, maximum=high, singleStep=step, pageStep=step * 2), QLabel()
        slider.setFixedWidth(160)
        value.setFixedWidth(48)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def change(number):
            self.settings[name] = number / 100
            value.setText(show(number))

        slider.setValue(round(self.settings[name] * 100))
        value.setText(show(slider.value()))
        slider.valueChanged.connect(change)
        return slider, value

    def _reading_page(self):
        page, box = self._column("Reading", "Choose what is spoken. Changes apply to the next reply.")
        said = [("Skip", "skip"), ("Announce", "announce"), ("Read aloud", "read")]
        for line in (
            row("Final answers", "", self._switch("read_final")),
            row("Progress updates", "Messages that Claude Code or Codex writes while it works", self._switch("read_progress")),
            row("Claude Code's working notes", "Notes it saves as thinking. Some may be longer reasoning", self._switch("read_notes")),
            row("Questions", "Choices and plans that Claude Code needs your answer to", self._switch("read_questions")),
            row("Code blocks", "Announce says “code block” in the reply's language", self._choice("code", said)),
            row("Tables", "", self._choice("tables", said)),
            row("Links and file paths", "", self._choice("links", [said[0], said[2]])),
            row("Long replies", "", self._choice("length", [("Read everything", "full"), ("First paragraph", "paragraph"),
                                                           ("About the first minute", "minute")])),
            row("Say which app is speaking", "", self._switch("announce_app")),
        ):
            box.addWidget(line)
        box.addStretch()
        return page

    def _apps_page(self):
        page, box = self._column("Apps and chats", "Choose which apps speak and what happens when replies overlap.")
        self.app_rows = {}
        for app, name in APPS.items():
            control = Switch()
            control.clicked.connect(lambda on, a=app: self._use_app(a, on))
            self.app_rows[app] = (row(name, " ", control), control)
            box.addWidget(self.app_rows[app][0])
        overlap = self._choice("overlap", OVERLAP)
        line = row("When another reply arrives", " ", overlap)
        explain = lambda: line.hint.setText(OVERLAP[overlap.currentIndex()][2])
        overlap.currentIndexChanged.connect(explain)
        explain()
        box.addWidget(line)
        box.addWidget(row("Read text when I copy it", "Only for text copied in a Claude or ChatGPT app. Turn it off before "
                          "copying anything private.", self._switch("read_on_copy")))
        box.addStretch()
        return page

    def _sync_apps(self):
        on = self.settings["apps"]
        linked = claude_code.connected()
        hints = {
            "claude_code": "Connected" if linked else "Not connected. Turn on to add this app to Claude Code's settings.",
            "claude_chat": "Reads the chat that is open. An update to the Claude app may break this.",
            "codex": "Follows Codex on this PC" if codex.available() else "Codex hasn't been used on this PC yet",
            "chatgpt_chat": "Reads the chat that is open. An update to the ChatGPT app may break this.",
        }
        for app, (line, control) in self.app_rows.items():
            control.setChecked(on[app] and (linked or app != "claude_code"))
            line.hint.setText(hints[app])

    def _use_app(self, app, on):
        if app == "claude_code":
            try:
                claude_code.connect() if on else claude_code.disconnect()
            except (claude_code.ConnectError, OSError) as error:
                QMessageBox.warning(self, "Claude Code", str(error))
                return self._sync_apps()
        self.settings.put("apps", app, on)
        self._sync_apps()

    def _keys_page(self):
        page, box = self._column("Shortcuts", "These work in any app. Select one to change it.")
        self.key_rows = {}
        for action in HOTKEYS:
            control = QPushButton(minimumWidth=150)
            control.setAccessibleName(f"Shortcut for {SHORTCUTS[action]}")
            control.clicked.connect(lambda _, a=action: self._change_key(a))
            self.key_rows[action] = (row(SHORTCUTS[action], " ", control), control)
            box.addWidget(self.key_rows[action][0])
        box.addStretch()
        return page

    def _sync_keys(self):
        for action, (line, control) in self.key_rows.items():
            control.setText(hotkeys.label(self.settings["hotkeys"][action]))
            taken = action in self.app.hotkeys.failed
            line.hint.setText("Another program uses this shortcut. Choose a different one." if taken else "")
            line.hint.setVisible(taken)

    def _change_key(self, action):
        dialog = KeyDialog(self, action, self.settings["hotkeys"][action])
        self.app.hotkeys.set({})  # so that pressing a current shortcut here does not trigger it
        accepted = dialog.exec()
        if accepted:
            keys = {a: "" if k == dialog.keys else k for a, k in self.settings["hotkeys"].items()}
            self.settings["hotkeys"] = {**keys, action: dialog.keys}
        self.app.hotkeys.set(self.settings["hotkeys"])
        self._sync_keys()

    def _settings_page(self):
        page, box = self._column("Settings", "Changes save automatically.")
        start = Switch(autostart.enabled())
        start.toggled.connect(autostart.enable)
        self.restart = QPushButton("Restart engine")
        self.restart.clicked.connect(self.player.restart_engine)
        self.update_button = QPushButton("Check for updates")
        self.update_button.clicked.connect(updates.start)
        version = updates.version()
        self.update_button.setEnabled(version is not None)
        about = ("This copy runs from the source code, so use Git to update it" if version is None else
                 "The last update was not finished" if version == "unfinished" else f"You have version {version}")
        for line in (
            row("Volume", "", *self._slider("volume", 0, 100, 5, lambda n: f"{n}%")),
            row("Speed", "Applies to newly generated speech", *self._slider("speed", 70, 150, 5, lambda n: f"{n / 100:.2f}×")),
            row("Appearance", "", self._choice("appearance", [
                ("Match Windows", "system"), ("Light", "light"), ("Dark", "dark")])),
            row("Quality", "Faster takes about half the time", self._choice("quality", [("Best", "best"), ("Faster", "fast")])),
            row("Free graphics memory", "The next reply then starts later", self._choice("unload_minutes", [
                ("After 2 minutes", 2), ("After 10 minutes", 10), ("After 30 minutes", 30), ("Never", 0)])),
            row("Load the voice model at start", "When the app opens and when you choose Start, so the first reply starts sooner",
                self._switch("load_at_start")),
            row("Start when I sign in", "Runs quietly beside the clock", start),
            row("Voice engine", "Try this if speech stops working", self.restart),
            row("Updates", about, self.update_button),
        ):
            box.addWidget(line)
        box.addStretch()
        return page
