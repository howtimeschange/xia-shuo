from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weme_assistant.config import load_config
from weme_assistant.workspace import workspace_paths


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in text.replace("\n", " ").split() if token.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a lightweight inverted index from raw memory.")
    parser.add_argument("--chat-id", default="")
    args = parser.parse_args()

    config = load_config()
    workspace = workspace_paths(config.workspace_root)
    workspace.ensure()
    target_root = workspace.memory_dir / "raw"
    if args.chat_id:
        target_root = target_root / args.chat_id

    inverted: dict[str, list[dict[str, str]]] = defaultdict(list)
    if target_root.exists():
        for file_path in sorted(target_root.rglob("*.jsonl")):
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
                if not content:
                    continue
                tokens = Counter(_tokenize(content))
                for token, count in tokens.items():
                    inverted[token].append(
                        {
                            "chat_id": str(payload.get("chat_id", "")),
                            "timestamp": str(payload.get("timestamp", "")),
                            "score": str(count),
                        }
                    )

    index_path = workspace.memory_dir / "index" / "lexical_index.json"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(inverted, ensure_ascii=False, indent=2), encoding="utf-8")
    print(index_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
