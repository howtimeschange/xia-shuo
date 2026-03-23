from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from weme_assistant.config import load_config
from weme_assistant.prompt import build_chat_messages
from weme_assistant.types import ReplyRequest


class ConfigAndPromptTests(unittest.TestCase):
    def test_load_config_materializes_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = os.environ.get("WEME_WORKSPACE_ROOT")
            os.environ["WEME_WORKSPACE_ROOT"] = tmpdir
            try:
                config = load_config()
                root = Path(tmpdir).resolve()
                self.assertEqual(config.workspace_root, root)
                self.assertTrue((root / "config" / "app.yaml").exists())
                self.assertTrue((root / "profiles" / "USER.md").exists())
                self.assertTrue((root / "config" / "prompts" / "system.md").exists())
            finally:
                if old is None:
                    os.environ.pop("WEME_WORKSPACE_ROOT", None)
                else:
                    os.environ["WEME_WORKSPACE_ROOT"] = old

    def test_prompt_uses_workspace_customization(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "config" / "prompts").mkdir(parents=True, exist_ok=True)
            (root / "config" / "prompts" / "system.md").write_text("CUSTOM SYSTEM", encoding="utf-8")
            request = ReplyRequest(
                contact_name="张三",
                latest_inbound="今天有空吗",
                workspace_root=root,
                source_app="wechat",
                window_title="张三",
            )
            messages = build_chat_messages(request)
            self.assertIn("CUSTOM SYSTEM", messages[0]["content"])


if __name__ == "__main__":
    unittest.main()
