"""Uses a small stand-in process, so no model or graphics card is needed."""
import sys
import threading
import time
import unittest

import support
from engine_client import Engine, EngineError, Unloaded
from support import wait_for

PROCESS = """
import json, sys, time
time.sleep(float(sys.argv[1]))
if sys.argv[2] == "broken":
    print(json.dumps({"fatal": "No card"}), flush=True)
    sys.exit()
print(json.dumps({"rate": 24000, "memory": {"used": 1, "total": 2}}), flush=True)
for line in sys.stdin:
    text = json.loads(line)["text"]
    if text == "crash":
        sys.exit()
    if text == "slow":
        time.sleep(30)
    print(json.dumps({"audio": "AAA=", "memory": {"used": 1, "total": 2}}), flush=True)
"""


class EngineClientTests(unittest.TestCase):
    def make(self, delay=0, kind="good"):
        engine = Engine(None, support.new_settings(), [sys.executable, "-c", PROCESS, str(delay), kind])
        self.addCleanup(engine.unload)
        return engine

    def in_background(self, work):
        caught = []

        def run():
            try:
                work()
            except EngineError as error:
                caught.append(error)
        thread = threading.Thread(target=run)
        thread.start()
        self.addCleanup(thread.join, 10)
        return thread, caught

    def test_unload_frees_the_process_and_the_next_job_loads_again(self):
        engine = self.make()
        engine.load()
        process = engine.process
        self.assertEqual(engine.state, "loaded")
        engine.unload()
        self.assertIsNotNone(process.poll())
        self.assertEqual((engine.state, engine.memory, engine.loaded), ("unloaded", None, False))
        self.assertEqual(len(engine.design("low pitch", "hello", "en")), 1)
        self.assertEqual(engine.state, "loaded")

    def test_unload_while_loading_is_not_a_failure(self):
        engine = self.make(delay=30)
        thread, caught = self.in_background(engine.load)
        self.assertTrue(wait_for(lambda: engine.process))
        engine.unload()
        thread.join(10)
        self.assertIsInstance(caught[0], Unloaded)
        self.assertEqual(engine.state, "unloaded")

    def test_unload_while_working_is_not_a_failure(self):
        engine = self.make()
        engine.load()
        thread, caught = self.in_background(lambda: engine.design("low pitch", "slow", "en"))
        self.assertTrue(wait_for(engine._busy.locked))
        time.sleep(0.2)  # so that the job has reached the process
        engine.unload()
        thread.join(10)
        self.assertIsInstance(caught[0], Unloaded)
        self.assertEqual((engine.state, engine.memory), ("unloaded", None))

    def test_unload_just_before_a_job_starts(self):
        engine = self.make()
        engine.load()

        def poll():
            engine.unload()
        engine.process.poll = poll  # unloads right after the job found the process running
        with self.assertRaises(Unloaded):
            engine.design("low pitch", "hello", "en")
        self.assertEqual((engine.process, engine.state), (None, "unloaded"))

    def test_nothing_loads_while_blocked(self):
        engine = self.make()
        engine.blocked = True
        for work in (engine.load, lambda: engine.design("low pitch", "hello", "en")):
            with self.assertRaisesRegex(Unloaded, "Choose Start"):
                work()
        self.assertEqual((engine.process, engine.state), (None, "unloaded"))

    def test_real_problems_are_still_reported(self):
        engine = self.make(kind="broken")
        with self.assertLogs("voice", "ERROR"), self.assertRaisesRegex(EngineError, "No card"):
            engine.load()
        self.assertEqual(engine.state, "failed")
        engine = self.make()
        with self.assertRaisesRegex(EngineError, "stopped") as caught:
            engine.design("low pitch", "crash", "en")
        self.assertNotIsInstance(caught.exception, Unloaded)
        engine.load()
        engine.process.kill()
        engine.process.wait(5)
        engine.command = ["C:/no/such/program.exe"]
        with self.assertLogs("voice", "ERROR"), self.assertRaises(EngineError):
            engine.load()
        self.assertEqual(engine.state, "failed")


if __name__ == "__main__":
    unittest.main()
