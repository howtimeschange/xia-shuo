from __future__ import annotations

from ..types import ReplyRequest


class MockReplyProvider:
    def generate(self, request: ReplyRequest) -> str:
        text = request.latest_inbound.strip()
        if not text:
            return "我看到了，晚点回你。"
        if len(text) <= 12:
            return f"嗯嗯，我知道了，{text[:12]}。"
        return "收到，我先消化一下，待会儿回你。"
