from __future__ import annotations

from typing import Protocol

from ..types import ReplyRequest


class ReplyProvider(Protocol):
    def generate(self, request: ReplyRequest) -> str: ...

