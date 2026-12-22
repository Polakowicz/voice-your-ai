"""Reading app windows through UI Automation, the interface screen readers use. Read-only."""
import ctypes

import uiautomation as auto

from sources.processes import process_path

NAME, CONTROL_TYPE, CLASS_NAME, ARIA_ROLE = 30005, 30003, 30012, 30101
SUBTREE, SUBSTRING = 4, 2


def _uia():
    return auto.uiautomation._AutomationClient.instance().IUIAutomation


def find_all(control, prop, value, substring=False):
    condition = _uia().CreatePropertyConditionEx(prop, value, SUBSTRING if substring else 0)
    found = control.Element.FindAll(SUBTREE, condition)
    return [auto.Control.CreateControlFromElement(found.GetElement(i)) for i in range(found.Length)]


def app_windows():
    """(window, process path) for every open window of a Chromium-based app."""
    return [(w, process_path(w.ProcessId)) for w in auto.GetRootControl().GetChildren()
            if w.ClassName == "Chrome_WidgetWin_1"]


def minimized(window):
    return bool(ctypes.windll.user32.IsIconic(window.NativeWindowHandle))


class Tree:
    """A copy of part of a window, fetched in one go because node-by-node reading is slow."""

    def __init__(self, element):
        self.kind = element.CachedControlType
        self.name = element.CachedName or ""
        self.role = element.GetCachedPropertyValue(ARIA_ROLE) or ""
        found = element.GetCachedChildren()
        self.children = [Tree(found.GetElement(i)) for i in range(found.Length)] if found else []


def snapshot(control):
    request = _uia().CreateCacheRequest()
    for prop in (NAME, CONTROL_TYPE, ARIA_ROLE):
        request.AddProperty(prop)
    request.TreeScope = SUBTREE | 1 | 2
    return Tree(control.Element.BuildUpdatedCache(request))
