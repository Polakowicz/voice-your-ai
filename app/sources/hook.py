"""Claude Code hook: passes replies to the app.

Always silent and always exits 0, so voice problems never disturb Claude.
"""
import http.client
import json
import os
import sys
from pathlib import Path

FIELDS = ("hook_event_name", "session_id", "last_assistant_message", "message_id", "index", "final", "delta",
          "tool_name", "tool_input")


def main():
    data = Path(os.environ.get("VOICEYOURAI_DATA") or Path(__file__).resolve().parents[2] / "data")
    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if event.get("agent_id"):
        return  # a helper agent talking to Claude, not to the person
    settings = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    if event.get("hook_event_name") == "MessageDisplay" and not settings.get("read_progress"):
        return
    if event.get("hook_event_name") == "PostToolUse":
        event.pop("tool_input", None)
    connection = http.client.HTTPConnection("127.0.0.1", settings.get("port", 8766), timeout=2)
    connection.request("POST", "/claude-code", json.dumps({f: event[f] for f in FIELDS if f in event}),
                       {"X-Voice-Token": (data / "token").read_text(encoding="utf-8").strip()})
    connection.getresponse().read()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
