from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .workspace import resolve_workspace_root

Role = Literal["system", "user", "assistant"]
AppKind = Literal["wechat", "dingtalk", "feishu"]
ReplyMode = Literal["suggest", "auto", "hybrid"]
RiskLevel = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class ChatTurn:
    role: Role
    content: str


@dataclass(frozen=True)
class ReplyProfile:
    name: str = ""
    tone: str = "自然、简洁、像真人"
    relationship: str = "朋友"
    language: str = "中文"
    style_notes: tuple[str, ...] = field(default_factory=tuple)
    avoid: tuple[str, ...] = field(default_factory=lambda: ("过度油腻", "长篇大论", "像机器"))


@dataclass(frozen=True)
class ReplyRequest:
    contact_name: str
    latest_inbound: str
    contact_id: str = ""
    chat_id: str = ""
    workspace_root: Path = field(default_factory=resolve_workspace_root)
    conversation: tuple[ChatTurn, ...] = field(default_factory=tuple)
    profile: ReplyProfile = field(default_factory=ReplyProfile)
    mode: ReplyMode = "hybrid"
    max_reply_chars: int = 120
    source_app: str = ""
    window_title: str = ""
    memory: "MemoryContext" = field(default_factory=lambda: MemoryContext())
    knowledge_context: tuple["KnowledgeChunk", ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class KnowledgeChunk:
    source: str
    title: str
    content: str
    score: float = 0.0


@dataclass(frozen=True)
class MemoryChunk:
    source: str
    title: str
    content: str
    score: float = 0.0


@dataclass(frozen=True)
class MemoryContext:
    user_profile_text: str = ""
    contact_card_text: str = ""
    recent_summary_text: str = ""
    raw_evidence: tuple[MemoryChunk, ...] = field(default_factory=tuple)
    sources: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ReplyDecision:
    mode: ReplyMode
    risk_level: RiskLevel
    action: Literal["suggest", "auto_send", "confirm", "block"]
    reason: str = ""


@dataclass(frozen=True)
class AppSnapshot:
    app_name: str
    window_title: str
    raw_text: str
    message_lines: tuple[str, ...] = field(default_factory=tuple)
