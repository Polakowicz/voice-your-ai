"""Finished replies from regular chats in the Claude desktop app."""
import re
import time

import uiautomation as auto

from sources.windows import ARIA_ROLE, CLASS_NAME, CONTROL_TYPE, NAME, find_all

DOCUMENT = 50030
ROW_CLASS, TEXT_CLASS = "group/message-row", "prose"
STOP_NAMES = ("Stop response", "Stop generating", "Stop Claude")
SKIP_TYPES = {"ButtonControl", "TableControl", "DataGridControl", "ToolBarControl",
              "StatusBarControl", "ImageControl", "EditControl", "MenuControl"}
CODE_BLOCK = re.compile(r"code-?block|code-?fence", re.I)
CODE_NAME = re.compile(r"(?:[\w+#.-]+ )?code", re.I)
MARKER = re.compile(r"\s*(?:\d+[.)]|[•◦▪‣-])\s*")


class Turns:
    """Decides when a reply has just finished. Kept free of UI code for testing."""

    def __init__(self):
        self.chat, self.generating, self.quiet = None, False, 0

    def update(self, chat, generating):
        """chat is the page address, or None outside regular chat."""
        if chat != self.chat:
            started_new = self.generating and self.chat and chat and \
                "/chat/" not in self.chat and "/chat/" in chat
            self.chat = chat
            if not started_new:
                self.generating, self.quiet = False, 0
        if chat is None:
            return False
        if generating:
            self.generating, self.quiet = True, 0
            return False
        if self.generating:
            self.quiet += 1
            if self.quiet >= 2:  # ignore a brief flicker between tool steps
                self.generating, self.quiet = False, 0
                return True
        return False


def page(window):
    """The main web page in a window, as (document, address)."""
    for document in find_all(window, CONTROL_TYPE, DOCUMENT):
        if document.AutomationId == "RootWebArea":
            pattern = document.GetPattern(auto.PatternId.ValuePattern)
            address = (pattern.Value if pattern else "") or ""
            if document.Name:
                return document, address.split("?")[0].split("#")[0]
    return None, ""


def is_regular_chat(document, address):
    if "Claude Code" in document.Name or "/code" in address or "/epitaxy" in address:
        return False
    return True


def is_generating(document):
    return any(find_all(document, NAME, name) for name in STOP_NAMES)


def reply_markdown(control):
    """Rebuild simple Markdown, so speech_text can drop code the usual way."""
    out = []

    def walk(node):
        kind, role = node.ControlTypeName, node.GetPropertyValue(ARIA_ROLE) or ""
        classes = node.ClassName or ""
        if kind in SKIP_TYPES or "sr-only" in classes or CODE_BLOCK.search(classes) or (
                kind == "GroupControl" and CODE_NAME.fullmatch(node.Name or "")):
            return
        children = node.GetChildren()
        if role == "code":
            text = "".join(c.Name for c in children) or node.Name
            if "\n" not in text:
                out.append(f"`{text}`")
            return
        if kind == "TextControl" and not children:
            out.append(node.Name)
            return
        block = kind in ("GroupControl", "ListItemControl") or role == "heading"
        if block:
            out.append("\n\n")
        if kind == "ListItemControl" and children and MARKER.fullmatch(children[0].Name or ""):
            children = children[1:]
        content = [c for c in children if c.ControlTypeName not in SKIP_TYPES]
        if kind == "GroupControl" and len(content) == 1 and \
                content[0].GetPropertyValue(ARIA_ROLE) == "code":
            return  # code standing alone is a code block, not part of a sentence
        for child in children:
            walk(child)
        if block:
            out.append("\n\n")

    walk(control)
    return "".join(out).strip()


def last_reply(document):
    rows = find_all(document, CLASS_NAME, ROW_CLASS, substring=True)
    if not rows:
        return ""
    parts = [p for p in find_all(rows[-1], CLASS_NAME, TEXT_CLASS, substring=True)
             if "prose" in p.ClassName.split()]
    return "\n\n".join(filter(None, map(reply_markdown, parts)))


def read_finished_reply(document, attempts=5):
    """The page may still be redrawing, so retry instead of losing the reply."""
    for attempt in range(attempts):
        try:
            text = last_reply(document)
            if text:
                return text
        except Exception:
            if attempt == attempts - 1:
                raise
        time.sleep(0.3)
    return ""
