from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from weme_assistant.config import load_config
from weme_assistant.memory_engine import MemoryEngine
from weme_assistant.types import AppSnapshot, ReplyRequest
from weme_assistant.workspace import WorkspacePaths


class MemoryEngineTests(unittest.TestCase):
    def test_append_raw_message_writes_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = WorkspacePaths(root=Path(tmpdir))
            workspace.ensure()
            engine = MemoryEngine(workspace)
            request = ReplyRequest(
                contact_name="张三",
                latest_inbound="今天有空吗",
                workspace_root=workspace.root,
                source_app="wechat",
                window_title="张三",
            )
            snapshot = AppSnapshot(app_name="WeChat", window_title="张三", raw_text="今天有空吗", message_lines=("今天有空吗",))
            path = engine.append_raw_message(request=request, snapshot=snapshot)
            self.assertTrue(path.exists())
            self.assertIn("今天有空吗", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
