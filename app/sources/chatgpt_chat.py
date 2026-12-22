"""Finished replies from regular chats in the ChatGPT desktop app.

The window has no marker for "this is the reply", so the text between the labels and
buttons around each message is used. Labels are known in English and Polish.
"""
import re
from collections import namedtuple

BUTTONS = {50000, 50031}
TEXT = 50020
SKIP = {50004, 50009, 50010, 50011, 50036, 50028}  # input boxes, menus, tables
BLOCKS = {50026, 50007, 50008}                     # groups and lists
Node = namedtuple("Node", "text button", defaults=(False,))
BREAK = Node("\n\n")


def _any(*labels):
    return re.compile(rf"(?:{'|'.join(labels)})[:\s]*", re.I)


STOP = _any("Stop", "Stop generating", "Stop response", "Stop streaming", "Zatrzymaj",
            "Zatrzymaj generowanie", "Przerwij generowanie")
EDIT = _any("Edit message", "Edit prompt", "Edytuj wiadomość", "Edytuj polecenie")
COPY_CODE = _any("Copy code", "Kopiuj kod")
COPY = _any("Copy", "Copy message", "Copy response", "Copy answer", "Kopiuj", "Kopiuj odpowiedź",
            "Kopiuj wiadomość", "Skopiuj")
RATE = _any("Good response", "Bad response", "Good answer", "Bad answer", "Dobra odpowiedź", "Zła odpowiedź",
            "Słaba odpowiedź", "Read aloud", "Przeczytaj na głos")
USER = _any("You said", "You wrote", "Powiedziałeś", "Powiedziałaś", "Ty", "Użytkownik")
ASSISTANT = _any("ChatGPT said", "ChatGPT says", "ChatGPT powiedział", "ChatGPT odpowiedział", "Odpowiedź ChatGPT")


def _text(tree):
    return "".join(map(_text, tree.children)) if tree.children else tree.name


def nodes(tree):
    """Flatten a window into text and buttons in reading order. Code becomes Markdown code."""
    out = []

    def walk(node):
        if node.kind in SKIP:
            return
        if node.kind in BUTTONS:
            if node.name.strip():
                out.append(Node(node.name.strip(), True))
            return
        if node.role == "code":
            code = _text(node)
            alone = "\n" in code or out and out[-1].button and COPY_CODE.fullmatch(out[-1].text)
            out.append(Node(f"\n\n```\n{code}\n```\n\n" if alone else f"`{code}`"))
            return
        if node.kind == TEXT and not node.children:
            if node.name:
                out.append(Node(node.name))
            return
        block = node.kind in BLOCKS or node.role == "heading"
        if block:
            out.append(BREAK)
        for child in node.children:
            walk(child)
        if block:
            out.append(BREAK)

    walk(tree)
    return out


class Page:
    """What the conversation on screen looks like at one moment."""

    def __init__(self, items=()):
        self.generating = False
        self.complete = self.partial = self.prior = ""
        self.questions = self.answers = 0
        self.prompt = None
        body, who, copied = [], None, False

        def finish():
            text = "".join(body).strip()
            if text:
                self.prior, self.complete = self.complete, text
                self.answers += 1

        for item in items:
            label = item.text.strip()
            if item.button:
                if STOP.fullmatch(label):
                    self.generating = True
                elif EDIT.fullmatch(label):
                    who, copied, body = "after user", False, []
                elif COPY_CODE.fullmatch(label):
                    # The language name above a code block is not part of the answer.
                    while body and not body[-1].strip():
                        body.pop()
                    if body and re.fullmatch(r"[\w+#.-]{1,20}", body[-1].strip()):
                        body.pop()
                    body.append("\n\n")
                elif COPY.fullmatch(label):
                    if who == "assistant" and not copied:
                        finish()
                    copied = True
                elif RATE.fullmatch(label):
                    if who == "after user" and copied:
                        finish()
                    who, copied, body = None, False, []
            elif USER.fullmatch(label):
                self.questions += 1
                self.prompt, who, copied, body = None, "user", False, []
            elif ASSISTANT.fullmatch(label):
                who, copied, body = "assistant", False, []
            elif who == "user":
                if label and self.prompt is None:
                    self.prompt = hash(label)  # only to notice a new question
            elif who and not copied:
                body.append(item.text)
        if who == "assistant" and not copied:
            self.partial = "".join(body).strip()


class Turn:
    """Decides when a new reply has finished. Replies already on screen are never returned."""

    def __init__(self):
        self.page = None
        self._idle()

    def _idle(self):
        self.busy = self.grew = self.waiting = False
        self.partial = self.candidate = ""
        self.stable = 0

    def update(self, now):
        if self.page is None:
            self.page, self.busy, self.partial = now, now.generating, now.partial
            return ""
        before = self.page
        if now.prompt != before.prompt:
            self._idle()
            self.waiting = (now.prompt is not None and now.questions > now.answers
                            and now.complete == before.complete)
            before.prompt = now.prompt
        appended = now.answers == before.answers + 1 and before.complete and now.prior == before.complete
        if now.partial:
            if len(now.partial) > len(self.partial) > 4 and now.partial.startswith(self.partial):
                self.grew = True
            self.partial = now.partial
        if now.generating:
            self.busy, self.candidate, self.stable = True, "", 0
            return ""
        self.stable = self.stable + 1 if now.complete == self.candidate else 1
        self.candidate = now.complete
        if self.stable < 2:
            return ""
        if now.complete == before.complete and now.answers == before.answers and (now.partial or self.waiting):
            return ""
        new = (self.busy or self.grew or appended or self.waiting and now.answers > before.answers) \
            and now.complete and (now.complete != before.complete or appended) \
            and (self.busy or appended or not self.partial or now.complete.startswith(self.partial))
        self._idle()
        self.page = now
        return now.complete if new else ""
