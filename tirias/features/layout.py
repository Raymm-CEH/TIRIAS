"""Window layout: minimize, maximize, fullscreen, show desktop, switch workspace (X11)."""

from tirias.features.base import NO_ARGS, NUM, Feature, FeatureSkill, int_schema, to_int

_MAX = "maximized_vert,maximized_horz"


class LayoutSkill(FeatureSkill):
    SKILL_ID = "window_layout"
    NAME = "Window Layout"
    DESCRIPTION = "Minimize, maximize and full-screen the active window, show the desktop, switch workspace."
    PERMISSION = "windows.control"
    SCHEMAS = {name: NO_ARGS for name in (
        "minimize_window", "maximize_window", "restore_window",
        "fullscreen_on", "fullscreen_off", "show_desktop", "hide_desktop")}
    SCHEMAS["go_to_workspace"] = int_schema("number", 1, 9)

    def _active_id(self):
        try:
            return int(self._run(["xdotool", "getactivewindow"]).strip())
        except ValueError as error:
            raise OSError("No active window was reported.") from error

    def _flag(self, change):
        self._run(["wmctrl", "-i", "-r", f"0x{self._active_id():08x}", "-b", change])

    def _do_minimize_window(self):
        self._run(["xdotool", "windowminimize", str(self._active_id())])
        return "Window minimized."

    def _do_maximize_window(self):
        self._flag(f"add,{_MAX}")
        return "Window maximized."

    def _do_restore_window(self):
        self._flag(f"remove,{_MAX}")
        return "Window restored."

    def _do_fullscreen_on(self):
        self._flag("add,fullscreen")
        return "Fullscreen on."

    def _do_fullscreen_off(self):
        self._flag("remove,fullscreen")
        return "Fullscreen off."

    def _do_show_desktop(self):
        self._run(["wmctrl", "-k", "on"])
        return "Showing the desktop."

    def _do_hide_desktop(self):
        self._run(["wmctrl", "-k", "off"])
        return "Windows are back."

    def _do_go_to_workspace(self, number):
        self._run(["wmctrl", "-s", str(number - 1)])
        return f"Switched to workspace {number}."


def _fixed(action):
    return lambda m: ("window_layout", action, {})


def _workspace(match):
    number = to_int(match.group("n"))
    return None if number is None else ("window_layout", "go_to_workspace", {"number": number})


_THIS = r"(?: (?:this|the|my|current|active))*(?: window)?"
RULES = [
    (r"minimi[sz]e" + _THIS, _fixed("minimize_window")),
    (r"maximi[sz]e" + _THIS, _fixed("maximize_window")),
    (r"(?:restore|unmaximi[sz]e)" + _THIS, _fixed("restore_window")),
    (r"(?:enter |go |make (?:this|it|the window) )?full[- ]?screen", _fixed("fullscreen_on")),
    (r"(?:exit|leave|stop|quit)(?: the)? full[- ]?screen", _fixed("fullscreen_off")),
    (r"show(?: me)?(?: the)? desktop|minimi[sz]e (?:all|everything)(?: windows)?", _fixed("show_desktop")),
    (r"(?:hide|restore)(?: the)? desktop|bring (?:my |the )?windows back", _fixed("hide_desktop")),
    (r"go to (?:workspace|desktop) (?P<n>" + NUM + r")", _workspace),
]


def build(core):
    return Feature(skills=[LayoutSkill()], rules=RULES)
