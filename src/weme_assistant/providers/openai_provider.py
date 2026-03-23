from __future__ import annotations

import os

from ..prompt import build_chat_messages
from ..types import ReplyRequest


class OpenAICompatibleReplyProvider:
    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.4,
    ) -> None:
        self.model = model or os.getenv("WEME_MODEL", "gpt-5")
        self.api_key = api_key or os.getenv("WEME_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or os.getenv("WEME_BASE_URL") or os.getenv("OPENAI_BASE_URL")
        self.temperature = temperature

    def _client(self):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "openai package is not installed. Install with `pip install -e \".[openai]\"`."
            ) from exc

        kwargs: dict[str, object] = {}
        if self.api_key:
            kwargs["api_key"] = self.api_key
        if self.base_url:
            kwargs["base_url"] = self.base_url
        return OpenAI(**kwargs)

    def generate(self, request: ReplyRequest) -> str:
        if not self.api_key:
            raise RuntimeError("API key is not set. Provide OPENAI_API_KEY, DEEPSEEK_API_KEY, MINIMAX_API_KEY, or WEME_API_KEY depending on the provider.")

        client = self._client()
        response = client.chat.completions.create(
            model=self.model,
            messages=build_chat_messages(request),
            temperature=self.temperature,
        )

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise RuntimeError("Model response did not contain any choices.")
        content = getattr(choices[0].message, "content", "") or ""
        if not content:
            raise RuntimeError("Model response did not contain message content.")
        return content.strip()


OpenAIReplyProvider = OpenAICompatibleReplyProvider

