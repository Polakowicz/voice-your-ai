"""What happens when replies from several chats arrive close together."""
import threading
from dataclasses import dataclass, field
from time import monotonic

FINAL, PROGRESS, NOTE, QUESTION = "final", "progress", "note", "question"
UPDATES = (PROGRESS, NOTE)  # written while working, before the final answer
COPIED, MANUAL = "copied", "manual"  # read automatically on copy, or asked for


@dataclass
class Item:
    text: str
    app: str = ""       # a key of settings.APPS, or "" for copied text
    chat: str = ""
    kind: str = FINAL
    language: str = ""  # forces the language; used for voice tests
    voice: object = None  # forces the voice; used for voice tests
    arrived: float = field(default_factory=monotonic)

    @property
    def key(self):
        return self.app, self.chat


class OpenChat:
    """Which chat the person is using: the one on screen, or else the one last written in."""

    def __init__(self):
        self._lock = threading.Lock()
        self.last_written = None
        self.visible = {}

    def wrote(self, app, chat):
        with self._lock:
            self.last_written = (app, chat)

    def see(self, app, chat):
        """A desktop window's chat. None when it is closed, minimized or showing something else."""
        with self._lock:
            self.visible[app] = chat

    def includes(self, item):
        with self._lock:
            return (item.app == "" or item.key == self.last_written
                    or item.chat != "" and self.visible.get(item.app) == item.chat)


def arrange(rule, playing, waiting, new, is_open=lambda item: True):
    """Return (waiting items in order, whether to cut off what is playing).

    Rules only apply between chats: messages of one chat always play in order.
    """
    if new.kind == MANUAL:  # the person asked for this, so it goes first
        return [new, *waiting], True
    if rule == "open" and not is_open(new):
        return waiting, False
    if rule not in ("newest", "latest"):
        return [*waiting, new], False
    # A progress update may replace other progress updates, never a final answer.
    keep = [w for w in waiting if w.key == new.key or new.kind in UPDATES and w.kind not in UPDATES]
    cut = (rule == "newest" and playing is not None and playing.key != new.key
           and not (new.kind in UPDATES and playing.kind not in UPDATES))
    return [*keep, new], cut
