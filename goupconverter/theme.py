"""Light or dark colours, following the computer's appearance when the app starts."""
import os
import subprocess
import sys


def dark():
    if os.environ.get("GOUP_THEME") in ("light", "dark"):     # previews
        return os.environ["GOUP_THEME"] == "dark"
    try:
        if sys.platform == "darwin":
            r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True,
                               timeout=3)
            return r.stdout.strip().lower() == "dark"
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:
        pass
    return False


DARK = dark()
if DARK:
    BG, FG, FIELD, MUTED = "#262626", "#e6e6e6", "#1b1b1b", "#9a9a9a"
    HINT_BG, SELECT, RED, BUTTON = "#3a3a3a", "#2c4a78", "#ff6b6b", "#3c3c3c"
else:
    BG, FG, FIELD, MUTED = "#f2f2f2", "#1a1a1a", "#ffffff", "#808080"
    HINT_BG, SELECT, RED, BUTTON = "#ffffe6", "#cfe3ff", "#d00000", "#e6e6e6"


def apply(root):
    """Defaults for every window: no frame around buttons; on Windows, whose buttons
    don't follow the appearance by themselves, button colours too."""
    root.option_add("*Button.highlightBackground", BG)
    if sys.platform == "win32":
        root.option_add("*Button.background", BUTTON)
        root.option_add("*Button.foreground", FG)
        root.option_add("*Button.activeBackground", SELECT)
        root.option_add("*Button.activeForeground", FG)
