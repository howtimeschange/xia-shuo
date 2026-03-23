from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(ROOT / ".pyinstaller"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a macOS .app bundle for Weme Assistant.")
    parser.add_argument("--distpath", default="dist")
    parser.add_argument("--workpath", default="build")
    args = parser.parse_args()

    try:
        import PyInstaller.__main__  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "PyInstaller is not installed. Install with `pip install -e \".[bundle]\"`."
        ) from exc

    spec_name = Path("weme.spec")
    if not spec_name.exists():
        raise RuntimeError("weme.spec is missing.")

    PyInstaller.__main__.run(
        [
            "--noconfirm",
            "--clean",
            str(spec_name),
            "--distpath",
            args.distpath,
            "--workpath",
            args.workpath,
        ]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
