"""Uses the real window without showing it. Claude Code, sign-in and shortcuts are stand-ins."""
import unittest
from unittest import mock

import numpy as np

import support

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton

import main
import window
from queue_rules import FINAL, Item
from settings import Settings
from sources.claude_code import ConnectError
from support import wait_for
from voices import RATE

qt = QApplication.instance() or QApplication([])
SOUND = (np.sin(np.arange(RATE * 15) / 20) * 0.5).astype("float32")


class QuietHotkeys:
    """Real shortcuts would take over the keys of whoever runs the tests."""

    def __init__(self, actions, wanted):
        self.actions, self.failed = actions, set()

    def set(self, wanted):
        self.wanted = wanted
        return self.failed


class FakeClaudeCode:
    """Stands in for the connection, so no Claude settings file is opened."""
    ConnectError = ConnectError

    def __init__(self):
        self.on = self.broken = False

    def connected(self):
        return self.on

    def connect(self):
        if self.broken:
            raise ConnectError("Couldn't be read")
        self.on = True

    def disconnect(self):
        self.on = False


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.claude, self.sign_in = FakeClaudeCode(), mock.Mock()
        self.sign_in.enabled.return_value = False
        for patch in (mock.patch.object(main, "Hotkeys", QuietHotkeys),
                      mock.patch.object(window, "claude_code", self.claude),
                      mock.patch.object(window, "autostart", self.sign_in)):
            patch.start()
            self.addCleanup(patch.stop)
        self.settings = support.new_settings(languages=["en", "pl"])
        self.app = main.App(qt, self.settings)
        self.app.voices.root = self.settings.path.parent / "voices"
        self.engine, self.out = support.FakeEngine(), support.FakeSpeakers()
        self.engine.design = lambda look, text, language: (SOUND[:RATE * 5] * 32767).astype("int16")
        self.player, self.window = self.app.player, self.app.window
        self.app.engine = self.player.engine = self.window.editor.engine = self.engine
        self.player.speakers = self.out
        self.addCleanup(self.player.close)

    def buttons(self, name):
        return [b for b in self.window.findChildren(QPushButton) if b.accessibleName() == name and not b.isHidden()]

    def add(self, name, language="en"):
        return self.app.voices.save(name, language, "Some words.", SOUND[:RATE * 5])

    def test_home_shows_and_controls_the_queue(self):
        self.out.pace = 0.05
        for chat, app in (("a", "claude_code"), ("b", "codex"), ("c", "claude_chat")):
            self.player.submit(Item(f"Reply {chat} is here.", app, chat, FINAL))
        self.assertTrue(wait_for(lambda: self.player.snapshot()["state"] == "speaking"))
        w = self.window
        w.refresh()
        self.assertEqual((w.state.text(), w.count.text()), ("Speaking · Claude Code", "2 waiting"))
        w.pause.click()
        w.refresh()
        self.assertEqual((w.state.text(), w.pause.accessibleName()), ("Paused · Claude Code", "Resume"))
        self.buttons("Remove from queue")[0].click()
        w.refresh()
        self.assertEqual([j.item.chat for j in self.player.waiting], ["c"])
        w.mute.click()
        w.refresh()
        self.assertEqual((w.state.text(), w.mute.accessibleName(), w.count.text()), ("Paused · Claude Code · Muted", "Unmute", "1 waiting"))
        self.buttons("Skip all")[0].click()
        w.refresh()
        self.assertEqual((w.state.text(), w.count.text()), ("Ready · Muted", ""))

    def test_every_simple_setting_is_saved(self):
        for page in ("reading", "apps", "settings"):
            area = self.window.pages[page][1]
            for box in area.findChildren(QComboBox):
                box.setCurrentIndex(box.count() - 1)
            for switch in area.findChildren(window.Switch):
                if switch.accessibleName() != "Claude Code":
                    switch.click()
        saved = Settings(self.settings.path)
        expected = {"code": "read", "tables": "read", "links": "read", "length": "minute", "overlap": "open",
                    "quality": "fast", "unload_minutes": 0, "read_final": False, "read_progress": True, "read_questions": False,
                    "announce_app": True, "read_on_copy": True, "appearance": "dark",
                    "load_at_start": True, "read_notes": True}
        self.assertEqual({name: saved[name] for name in expected}, expected)
        self.assertFalse(saved["apps"]["codex"])
        self.sign_in.enable.assert_called_once_with(True)

    def test_appearance_is_applied_at_once_and_at_start(self):
        wanted, hints = Qt.ColorScheme, mock.Mock()
        with mock.patch.object(window.theme.QApplication, "styleHints", return_value=hints):
            for value, scheme in (("dark", wanted.Dark), ("light", wanted.Light), ("system", wanted.Unknown)):
                self.settings["appearance"] = value
                hints.setColorScheme.assert_called_with(scheme)
            self.settings["appearance"] = "dark"
            hints.setColorScheme.reset_mock()
            another = window.Window(self.app)
            hints.setColorScheme.assert_called_once_with(wanted.Dark)
            another.deleteLater()

    def test_connecting_claude_code(self):
        self.window.go("apps")
        line, switch = self.window.app_rows["claude_code"]
        self.assertFalse(switch.isChecked())
        switch.click()
        self.assertTrue(self.claude.on and switch.isChecked())
        self.assertEqual(line.hint.text(), "Connected")
        switch.click()
        self.assertFalse(self.claude.on or switch.isChecked())
        self.claude.broken = True
        with mock.patch.object(QMessageBox, "warning") as warning:
            switch.click()
        warning.assert_called_once()
        self.assertFalse(switch.isChecked())

    def test_switching_voices(self):
        a, b = self.add("A"), self.add("B")
        self.window.go("voices")
        find = lambda name: [x for x in self.window.findChildren(QComboBox) if x.accessibleName() == name][-1]
        find("English voice").setCurrentIndex(1)
        self.assertEqual(self.settings["voices"]["en"], b.id)
        self.settings["voice_per_app"] = True
        self.window.go("voices")
        find("English voice for ChatGPT").setCurrentIndex(1)
        self.assertEqual(self.app.voices.chosen("en", "codex").id, a.id)
        self.assertEqual(self.app.voices.chosen("en", "claude_chat").id, b.id)

    def test_voice_test_is_not_a_reply(self):
        self.player.submit(Item("A real reply.", "codex", "a"))
        self.assertTrue(wait_for(lambda: self.player.last))
        self.window._test("pl")
        self.assertTrue(wait_for(lambda: len(self.engine.spoken) > 1 and not self.player.playing
                                 and not self.player.waiting))
        self.assertEqual(self.player.last.item.text, "A real reply.")

    def test_adding_and_editing_a_voice(self):
        self.window.edit_voice(language="pl")
        editor = self.window.editor
        editor.save.click()
        self.assertIn("Confirm", editor.problem.text())
        editor._take(SOUND)
        self.assertAlmostEqual(editor.trimmer.end, 10)
        editor.trimmer.move("start", 0, 10, 4)
        editor.trimmer.move("end", 4, 10, 30)
        self.assertAlmostEqual(editor.trimmer.end, 14)
        editor.trimmer.move("start", 4, 14, 30)
        self.assertAlmostEqual(editor.trimmer.start, 11)
        editor.agree.setChecked(True)
        editor.name.setText("Głos")
        editor.save.click()
        self.assertIn("exact words", editor.problem.text())
        editor.words.setPlainText("Dzień dobry.")
        editor.save.click()
        voice = self.app.voices.chosen("pl")
        self.assertEqual((voice.name, voice.words, voice.kind), ("Głos", "Dzień dobry.", "recording"))
        self.window.edit_voice(voice)
        self.assertAlmostEqual(editor.trimmer.seconds, 3, places=1)
        editor.words.setPlainText("Inne słowa.")
        editor.save.click()
        self.assertEqual(self.app.voices.get(voice.id).words, "Inne słowa.")

    def test_generating_a_voice(self):
        self.window.edit_voice(language="en")
        editor = self.window.editor
        editor.make.click()
        self.assertTrue(wait_for(lambda: qt.processEvents() or editor.kind == "generated"))
        self.assertTrue(editor.agree.isHidden())
        editor.save.click()
        made = self.app.voices.chosen("en")
        self.assertEqual((made.kind, made.name), ("generated", "Female, medium pitch"))

    def test_generated_voice_arriving_after_cancel_is_dropped(self):
        self.window.edit_voice(language="en")
        editor = self.window.editor
        number = editor.request
        editor.leave()
        self.window.edit_voice(language="en")
        editor._made(SOUND, "x", "", number)
        self.assertIsNone(editor.trimmer.samples)

    def test_microphone_problem_is_explained(self):
        self.window.edit_voice()
        editor = self.window.editor
        with mock.patch.object(editor.recorder, "start", side_effect=OSError):
            editor.record.click()
        self.assertIn("microphone", editor.problem.text())
        self.assertFalse(self.player.held)

    def test_choosing_a_shortcut(self):
        dialog = window.KeyDialog(self.window, "pause", "ctrl+shift+f8")
        press = lambda key, held, code: dialog.keyPressEvent(QKeyEvent(QEvent.KeyPress, key, held, 0, code, 0))
        press(Qt.Key_F5, Qt.ControlModifier | Qt.AltModifier, 0x74)
        self.assertEqual((dialog.keys, dialog.ok.isEnabled()), ("ctrl+alt+f5", True))
        press(Qt.Key_A, Qt.NoModifier, 0x41)
        self.assertFalse(dialog.ok.isEnabled())
        with mock.patch.object(window.hotkeys, "typed_letter", return_value="ś"):
            dialog.offer("ctrl+alt+s")
        self.assertIn("ś", dialog.note.text())

    def test_same_shortcut_moves(self):
        chosen = mock.Mock(keys="ctrl+shift+f7")
        chosen.exec.return_value = True
        with mock.patch.object(window, "KeyDialog", return_value=chosen):
            self.window._change_key("next_voice")
        self.assertEqual((self.settings["hotkeys"]["next_voice"], self.settings["hotkeys"]["replay"]),
                         ("ctrl+shift+f7", ""))
        self.assertEqual(self.app.hotkeys.wanted, self.settings["hotkeys"])

    def test_stop_start_and_load(self):
        w, player = self.window, self.player
        w.go("voices")
        w.model.click()
        self.assertTrue(wait_for(lambda: self.engine.loaded))
        w.refresh()
        self.assertEqual((w.facts[0].text(), w.model.isEnabled()), ("Loaded", False))
        w.power.click()
        self.assertEqual((w.state.text(), w.power.accessibleName(), self.engine.loaded), ("Stopped", "Start", False))
        self.assertEqual(len(w.need_model), 2)
        for b in (*w.controls, w.model, w.restart, *w.need_model):
            self.assertFalse(b.isEnabled(), b.accessibleName())
        self.app.toggle_mute()  # the shortcut
        self.assertFalse(player.muted)
        self.app.tray.fill()
        usable = [a.text() for a in self.app.tray.menu.actions() if a.text() and a.isEnabled()]
        self.assertEqual(usable, ["Open VoiceYourAI", "Start", "Quit"])
        w.power.click()
        self.assertEqual((w.state.text(), w.power.accessibleName(), w.facts[0].text()), ("Ready", "Stop", "Not loaded"))
        for b in (*w.controls, w.model, w.restart, *w.need_model):
            self.assertTrue(b.isEnabled(), b.accessibleName())

    def test_stop_shortcut(self):
        self.assertEqual(self.settings["hotkeys"]["turn_off"], "ctrl+shift+f6")
        self.app.hotkeys.actions["turn_off"]()
        self.assertTrue(self.player.stopped)
        self.app.hotkeys.actions["turn_off"]()
        self.assertFalse(self.player.stopped)

    def test_home_rearranges_in_a_narrow_window(self):
        w = self.window
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        self.addCleanup(w.hide)
        engine, memory, _ = (fact.parentWidget() for fact in w.facts)
        for width, wrapped in ((w.minimumWidth(), True), (1400, False), (w.minimumWidth(), True)):
            w.resize(width, 640)
            qt.processEvents()
            self.assertEqual((w.power.y() > w.pause.y(), memory.y() > engine.y()), (wrapped, wrapped), width)
            self.assertGreater(w.count.y(), w.power.geometry().bottom())  # nothing overlaps

    def test_update_button(self):
        for version, usable, words in ((None, False, "Git"), ("0.1.0", True, "version 0.1.0"), ("unfinished", True, "not finished")):
            with mock.patch.object(window.updates, "version", return_value=version), \
                    mock.patch.object(window.updates, "start") as start:
                page = self.window._settings_page()
                button = self.window.update_button
                self.assertEqual(button.isEnabled(), usable)
                self.assertTrue(any(words in label.text() for label in page.findChildren(window.QLabel)), words)
                button.click()
                self.assertEqual(start.called, usable)

    def test_tray_menu(self):
        self.add("A"), self.add("B")
        self.app.tray.fill()
        names = [a.text() for a in self.app.tray.menu.actions() if a.text()]
        self.assertIn("English voice", names)
        self.assertIn("Replay last reply", names)


if __name__ == "__main__":
    unittest.main()
