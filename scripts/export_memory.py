from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weme_assistant.config import load_config
from weme_assistant.workspace import workspace_paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Export workspace memory and profiles to a zip archive.")
    parser.add_argument("--output", default="", help="输出 zip 路径")
    args = parser.parse_args()

    config = load_config()
    workspace = workspace_paths(config.workspace_root)
    workspace.ensure()
    output = Path(args.output).expanduser() if args.output else workspace.memory_dir / "exports" / "memory_export"
    output.parent.mkdir(parents=True, exist_ok=True)
    archive = shutil.make_archive(str(output), "zip", root_dir=workspace.root, base_dir="memory")
    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
