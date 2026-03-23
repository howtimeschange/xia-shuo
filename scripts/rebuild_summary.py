from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weme_assistant.config import load_config
from weme_assistant.memory_engine import MemoryEngine
from weme_assistant.types import ReplyRequest
from weme_assistant.workspace import workspace_paths


def _load_recent_raw_messages(raw_dir: Path, limit: int = 20) -> list[str]:
    if not raw_dir.exists():
        return []
    files = sorted(raw_dir.glob("*.jsonl"), reverse=True)
    items: list[str] = []
    for file_path in files:
        try:
            lines = file_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            content = str(payload.get("content", "")).strip()
            if content:
                items.append(content)
        if len(items) >= limit:
            break
    return items[-limit:]


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild a simple summary from raw memory.")
    parser.add_argument("--contact", required=True)
    parser.add_argument("--chat-id", default="")
    args = parser.parse_args()

    config = load_config()
    workspace = workspace_paths(config.workspace_root)
    workspace.ensure()
    memory = MemoryEngine(workspace)
    contact_key = args.chat_id or args.contact
    recent_messages = _load_recent_raw_messages(memory.contact_raw_dir(contact_key))
    summary = "\n".join(f"- {line}" for line in recent_messages) or "（无可用历史）"
    request = ReplyRequest(
        contact_name=args.contact,
        latest_inbound=recent_messages[-1] if recent_messages else "",
        chat_id=contact_key,
        contact_id=contact_key,
        workspace_root=workspace.root,
        source_app="bootstrap",
        window_title=contact_key,
    )
    path = memory.write_daily_summary(request, f"# Summary\n\n{summary}\n")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
