import time
import unittest

import support
from player import Player
from queue_rules import COPIED, FINAL, MANUAL, NOTE, PROGRESS, Item
from support import wait_for


class PlayerTests(unittest.TestCase):
    def make(self, **settings):
        self.engine, self.out = support.FakeEngine(), support.FakeSpeakers()
        self.settings = support.new_settings(**settings)
        self.player = Player(self.engine, self.settings, self.out)
        self.addCleanup(self.player.close)
        return self.player

    def say(self, text, chat="a", kind=FINAL, app="claude_code"):
        return self.player.submit(Item(text, app, chat, kind))

    def idle(self):
        return wait_for(lambda: not self.player.playing and not self.player.waiting)

    def test_plays_in_order(self):
        self.make()
        self.say("One.\n\nTwo.")
        self.say("Three.", "b")
        self.assertTrue(self.idle())
        self.assertEqual(self.engine.spoken, ["One.", "Two.", "Three."])
        self.assertEqual(self.out.heard, [80, 160, 240])  # volume is 0.8

    def test_filters(self):
        self.make(apps={"codex": False})
        self.assertFalse(self.say("x progress", kind=PROGRESS))
        self.assertFalse(self.say("From Codex.", app="codex"))
        self.assertFalse(self.say("```\ncode\n```"))
        self.settings["read_final"] = False
        self.assertFalse(self.say("Final."))
        self.assertTrue(self.say("Asked for.", app="", kind=MANUAL))

    def test_notes_have_their_own_switch(self):
        self.make(read_progress=True)
        self.assertFalse(self.say("Working note.", kind=NOTE))
        self.settings["read_progress"], self.settings["read_notes"] = False, True
        self.assertTrue(self.say("Working note.", kind=NOTE))
        self.assertFalse(self.say("Progress.", kind=PROGRESS))

    def test_progress_then_same_final_is_spoken_once(self):
        self.make(read_progress=True)
        self.out.pace = 0.01
        self.assertTrue(self.say("Working on it.", kind=PROGRESS))
        self.assertTrue(self.say("All done.", kind=PROGRESS))
        self.assertFalse(self.say("All  done."))
        self.assertTrue(self.say("All done.", "b"))
        self.assertTrue(self.idle())
        self.assertEqual(self.engine.spoken, ["Working on it.", "All done.", "All done."])

    def test_two_sources_and_copies(self):
        self.make()
        self.assertTrue(self.say("Same reply.", app="codex"))
        self.assertFalse(self.say("Same reply.", "w", app="chatgpt_chat"))
        self.assertFalse(self.say("Same reply.", "", COPIED, ""))
        self.assertTrue(self.say("Same reply.", app="codex"))  # a new turn may answer the same

    def test_newest_cuts(self):
        self.make(overlap="newest")
        self.out.pace = 0.02
        self.say("Long one.\n\nMore.\n\nEven more.")
        self.assertTrue(wait_for(lambda: self.out.heard))
        self.say("Newer.", "b")
        self.assertTrue(self.idle())
        self.assertNotIn("Even more.", [t for t in self.engine.spoken if self.engine.spoken.index(t) in self.out.heard])
        self.assertEqual(self.out.heard[0], 80)
        self.assertEqual(self.out.heard[-1], 80 * (self.engine.spoken.index("Newer.") + 1))
        self.assertLess(len(self.out.heard), 4)

    def test_open_chat_only(self):
        self.make(overlap="open")
        self.player.prompt("claude_code", "a")
        self.assertTrue(self.say("Mine."))
        self.assertFalse(self.say("Other.", "b"))

    def test_new_message_stops_only_that_chat(self):
        self.make()
        self.out.pace = 0.02
        self.say("First of a.\n\nSecond of a.")
        self.say("From b.", "b")
        self.assertTrue(wait_for(lambda: self.out.heard))
        self.player.prompt("claude_code", "a")
        self.assertTrue(self.idle())
        self.assertIn("From b.", self.engine.spoken)

    def test_pause_and_resume(self):
        self.make()
        self.out.pace = 0.01
        self.say("One.\n\nTwo.")
        self.assertTrue(wait_for(lambda: self.out.heard))
        self.player.pause()
        time.sleep(0.05)
        heard, job = list(self.out.heard), self.player.playing
        time.sleep(0.4)
        self.assertEqual(self.out.heard, heard)
        self.assertEqual(self.player.snapshot()["state"], "paused")
        self.assertIs(self.player.playing, job)
        self.player.pause()
        self.assertTrue(self.idle())
        self.assertEqual(self.out.heard[-1], 160)

    def test_pause_with_nothing_playing_does_not_stick(self):
        self.make()
        self.assertFalse(self.player.pause())

    def test_replay_last_uses_kept_audio(self):
        self.make()
        self.say("One.\n\nTwo.")
        self.assertTrue(self.idle())
        self.assertTrue(self.player.replay())
        self.assertTrue(wait_for(lambda: len(self.out.heard) == 4))
        self.assertEqual(self.out.heard, [80, 160, 80, 160])
        self.assertEqual(len(self.engine.spoken), 2)

    def test_replay_restarts_current(self):
        self.make()
        self.out.pace = 0.01
        self.say("One.\n\nTwo.")
        self.assertTrue(wait_for(lambda: 160 in self.out.heard))
        self.player.replay()
        self.assertTrue(self.idle())
        self.assertEqual(self.out.heard[-2:], [80, 160])
        self.assertEqual(len(self.engine.spoken), 2)

    def test_replay_after_stop_generates_the_rest(self):
        self.make()
        self.engine.delay = 0.05
        self.out.pace = 0.01
        self.say("One.\n\nTwo.\n\nThree.\n\nFour.\n\nFive.\n\nSix.")
        self.assertTrue(wait_for(lambda: self.out.heard))
        self.player.stop()
        self.assertTrue(self.player.replay())
        self.out.pace = 0.001
        self.assertTrue(self.idle())
        self.assertIn("Six.", self.engine.spoken)

    def test_nothing_to_replay(self):
        self.assertFalse(self.make().replay())

    def test_skip_stop_and_remove(self):
        self.make()
        self.out.pace = 0.02
        for chat in "abcd":
            self.say(f"Reply {chat}.", chat)
        self.assertTrue(wait_for(lambda: self.out.heard))
        self.player.remove(self.player.waiting[0])
        self.player.skip()
        self.assertTrue(wait_for(lambda: self.player.playing and self.player.playing.item.chat == "c"))
        self.player.stop()
        self.assertEqual((self.player.playing, self.player.waiting), (None, []))

    def test_mute_silences_the_sound_only(self):
        self.make()
        self.out.pace = 0.01
        self.say("One.\n\nTwo.\n\nThree.")
        self.assertTrue(wait_for(lambda: 80 in self.out.heard))
        self.player.mute()
        self.assertTrue(wait_for(lambda: self.out.heard[-1] == 0))
        self.assertTrue(self.say("Arrives while muted.", "b"))
        self.assertTrue(wait_for(lambda: self.player.playing.position == 1))
        self.assertEqual(self.player.snapshot()["state"], "speaking")
        self.player.mute()
        self.assertTrue(self.idle())
        self.assertEqual(self.out.heard[-2:], [240, 320])  # the same reply goes on, then the next one

    def test_stop_and_start(self):
        self.make()
        self.engine.delay = 0.05
        self.say("One.\n\nTwo.\n\nThree.\n\nFour.\n\nFive.")
        self.say("Waiting.", "b")
        self.assertTrue(wait_for(lambda: self.engine.spoken))
        self.player.turn_off()
        self.assertEqual((self.player.playing, self.player.waiting), (None, []))
        self.assertFalse(self.say("Ignored."))
        self.assertFalse(self.say("Ignored.", "", MANUAL, ""))
        self.assertFalse(self.player.replay())
        self.player.prompt("claude_code", "a")
        self.player.load_engine()
        self.player.restart_engine()
        time.sleep(0.2)
        self.assertEqual((self.engine.loaded, self.player.snapshot()["state"], self.player.error), (False, "stopped", None))
        self.player.turn_on()
        time.sleep(0.1)
        self.assertFalse(self.engine.loaded)  # starting alone does not load the model
        self.assertTrue(self.say("Back again."))
        self.assertTrue(wait_for(lambda: self.engine.spoken[-1] == "Back again."))
        self.assertNotIn("Ignored.", self.engine.spoken)

    def test_model_can_load_at_start(self):
        self.make(load_at_start=True)
        time.sleep(0.1)
        self.assertFalse(self.engine.loaded)
        self.player.turn_on()  # as when the app opens
        self.assertTrue(wait_for(lambda: self.engine.loaded))
        self.player.turn_off()
        self.assertFalse(self.engine.loaded)
        self.player.turn_on()  # the Start button
        self.assertTrue(wait_for(lambda: self.engine.loaded))

    def test_loading_by_hand(self):
        self.make()
        self.player.load_engine()
        self.assertTrue(wait_for(lambda: self.engine.loaded))

    def test_failed_piece_is_skipped_not_the_rest(self):
        self.make()
        with self.assertLogs("voice", "ERROR"):
            self.say("Start.\n\nThis will explode.\n\nEnd.")
            self.assertTrue(self.idle())
        self.assertEqual(self.engine.spoken, ["Start.", "End."])

    def test_announces_app(self):
        self.make(announce_app=True)
        self.say("Hello there.")
        self.assertTrue(self.idle())
        self.assertEqual(self.engine.spoken, ["Claude Code.", "Hello there."])

    def test_unloads_when_idle(self):
        self.make()
        self.say("Hello.")
        self.assertTrue(self.idle())
        self.player._used -= 601
        self.assertTrue(wait_for(lambda: not self.engine.loaded))

    def test_broken_speakers_do_not_block_the_queue(self):
        self.make()
        good, calls = self.player.speakers, []

        def flaky(rate):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("no device")
            return good

        self.player.speakers = flaky
        with self.assertLogs("voice", "ERROR"):
            self.say("Lost.")
            self.assertTrue(self.idle())
        self.assertIn("no device", self.player.error)
        self.say("Heard.")
        self.assertTrue(self.idle())
        self.assertTrue(self.out.heard)


if __name__ == "__main__":
    unittest.main()
