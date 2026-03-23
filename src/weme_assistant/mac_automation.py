from __future__ import annotations

import subprocess
from typing import Final

from .clipboard import write_clipboard_text

DEFAULT_APP_NAME: Final[str] = "WeChat"


def activate_application(app_name: str) -> None:
    subprocess.run(["open", "-a", app_name], check=True)


def activate_wechat() -> None:
    activate_application(DEFAULT_APP_NAME)


def _accessibility_dump_script(process_name: str) -> str:
    escaped = process_name.replace('"', '\\"')
    return f'''
tell application "System Events"
  if not (exists process "{escaped}") then return ""
  tell process "{escaped}"
    if not (exists window 1) then return ""
    set out to ""
    try
      set out to out & "WINDOW_TITLE: " & (value of attribute "AXTitle" of window 1) & linefeed
    end try
    try
      set elements to entire contents of window 1
      repeat with elementRef in elements
        try
          set theRole to role of elementRef
          if theRole is "AXStaticText" or theRole is "AXTextArea" or theRole is "AXTextField" then
            set theValue to value of elementRef
            if theValue is not missing value and theValue is not "" then
              set out to out & theValue & linefeed
            end if
          end if
        end try
      end repeat
    end try
    return out
  end tell
end tell
'''.strip()


def accessibility_dump(process_name: str) -> str:
    result = subprocess.run(
        ["osascript", "-e", _accessibility_dump_script(process_name)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def paste_text_to_frontmost_app(
    text: str,
    press_enter: bool = False,
    activate: bool = False,
    app_name: str | None = None,
) -> None:
    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError(
            "pyautogui is required for paste automation. Install with `pip install -e \".[mac]\"`."
        ) from exc

    write_clipboard_text(text)
    if activate:
        activate_application(app_name or DEFAULT_APP_NAME)
    pyautogui.hotkey("command", "v")
    if press_enter:
        pyautogui.press("enter")
