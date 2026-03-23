from __future__ import annotations

import subprocess
import sys


def read_clipboard_text() -> str:
    if sys.platform == "darwin":
        result = subprocess.run(["pbpaste"], check=True, capture_output=True, text=True)
        return result.stdout
    raise RuntimeError("Clipboard reading is only implemented for macOS in this prototype.")


def write_clipboard_text(text: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], check=True, input=text, text=True)
        return
    raise RuntimeError("Clipboard writing is only implemented for macOS in this prototype.")

