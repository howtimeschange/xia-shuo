from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from ..prompt import build_anthropic_messages, build_anthropic_system_prompt
from ..types import ReplyRequest


class AnthropicCompatibleReplyProvider:
    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.4,
    ) -> None:
        self.model = model or os.getenv("WEME_MODEL", "claude-sonnet-4-20250514")
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY") or os.getenv("WEME_API_KEY")
        self.base_url = base_url or os.getenv("ANTHROPIC_BASE_URL") or "https://api.anthropic.com/v1"
        self.max_tokens = max_tokens
        self.temperature = temperature

    def generate(self, request: ReplyRequest) -> str:
        if not self.api_key:
            raise RuntimeError(
                "Anthropic API key is not set. Provide ANTHROPIC_API_KEY or WEME_API_KEY."
            )

        url = urljoin(self.base_url.rstrip("/") + "/", "messages")
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": build_anthropic_system_prompt(request),
            "messages": build_anthropic_messages(request),
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "content-type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        req = Request(url, data=data, headers=headers, method="POST")

        try:
            with urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore") if exc.fp else str(exc)
            raise RuntimeError(f"Anthropic request failed: {exc.code} {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Anthropic request failed: {exc.reason}") from exc

        response = json.loads(raw)
        content = response.get("content") or []
        text_parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text", "")
                if text:
                    text_parts.append(text)
        text = "".join(text_parts).strip()
        if not text:
            raise RuntimeError("Anthropic response did not contain text content.")
        return text


AnthropicReplyProvider = AnthropicCompatibleReplyProvider

