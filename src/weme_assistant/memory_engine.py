from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .knowledge import KnowledgeBase
from .types import AppSnapshot, MemoryChunk, MemoryContext, ReplyRequest
from .workspace import WorkspacePaths, slugify_key


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_read_text(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _latest_file(paths: Iterable[Path]) -> Path | None:
    existing = [path for path in paths if path.exists() and path.is_file()]
    if not existing:
        return None
    existing.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return existing[0]


@dataclass
class MemoryEngine:
    workspace: WorkspacePaths
    summary_limit: int = 3
    raw_top_k: int = 3

    @property
    def user_profile_path(self) -> Path:
        return self.workspace.profiles_dir / "USER.md"

    def contact_card_path(self, contact_key: str) -> Path:
        return self.workspace.profiles_dir / "contacts" / f"{slugify_key(contact_key)}.md"

    def contact_summary_dir(self, contact_key: str) -> Path:
        return self.workspace.memory_dir / "summaries" / slugify_key(contact_key)

    def contact_raw_dir(self, contact_key: str) -> Path:
        return self.workspace.memory_dir / "raw" / slugify_key(contact_key)

    def load_user_profile_text(self) -> str:
        text = _safe_read_text(self.user_profile_path)
        return text or "# USER\n\n- name: unknown\n- role: unknown\n- company: unknown\n"

    def load_contact_card_text(self, contact_key: str) -> str:
        return _safe_read_text(self.contact_card_path(contact_key))

    def load_recent_summary_text(self, contact_key: str) -> str:
        summary_dir = self.contact_summary_dir(contact_key)
        files = sorted(summary_dir.glob("*.md"), reverse=True)
        if files:
            texts: list[str] = []
            for path in files[: self.summary_limit]:
                text = _safe_read_text(path)
                if text:
                    texts.append(text)
            if texts:
                return "\n\n".join(texts)
        return ""

    def _evidence_paths(self, contact_key: str) -> tuple[Path, ...]:
        summary_dir = self.contact_summary_dir(contact_key)
        raw_dir = self.contact_raw_dir(contact_key)
        paths = [
            self.user_profile_path,
            self.contact_card_path(contact_key),
            *_latest_summary_candidates(summary_dir, self.summary_limit),
            raw_dir,
        ]
        return tuple(path for path in paths if path.exists())

    def build_memory_context(self, request: ReplyRequest) -> MemoryContext:
        contact_key = request.chat_id or request.window_title or request.contact_name
        user_profile_text = self.load_user_profile_text()
        contact_card_text = self.load_contact_card_text(contact_key)
        recent_summary_text = self.load_recent_summary_text(contact_key)
        evidence_paths = self._evidence_paths(contact_key)
        evidence_kb = KnowledgeBase.from_paths(evidence_paths) if evidence_paths else KnowledgeBase(chunks=())
        query = "\n".join(
            [
                request.contact_name,
                request.window_title,
                request.latest_inbound,
                contact_card_text,
                recent_summary_text,
            ]
        )
        raw_evidence = tuple(
            MemoryChunk(
                source=item.source,
                title=item.title,
                content=item.content,
                score=item.score,
            )
            for item in evidence_kb.search(query, limit=self.raw_top_k)
        )
        return MemoryContext(
            user_profile_text=user_profile_text,
            contact_card_text=contact_card_text,
            recent_summary_text=recent_summary_text,
            raw_evidence=raw_evidence,
            sources=tuple(str(path) for path in evidence_paths),
        )

    def append_raw_message(
        self,
        request: ReplyRequest,
        snapshot: AppSnapshot,
        reply_text: str = "",
        provider: str = "",
        model: str = "",
        risk_level: str = "",
        mode: str = "",
        sent_status: str = "",
        action: str = "",
    ) -> Path:
        contact_key = request.chat_id or request.window_title or request.contact_name
        raw_dir = self.contact_raw_dir(contact_key)
        raw_dir.mkdir(parents=True, exist_ok=True)
        file_path = raw_dir / f"{datetime.now().date().isoformat()}.jsonl"
        payload = {
            "message_id": f"{slugify_key(contact_key)}-{datetime.now(timezone.utc).timestamp():.0f}",
            "chat_id": contact_key,
            "window_title": snapshot.window_title,
            "source_app": snapshot.app_name,
            "sender_id": request.contact_id or "unknown",
            "content": request.latest_inbound,
            "reply_text": reply_text,
            "mode": mode,
            "risk_level": risk_level,
            "sent_status": sent_status,
            "action": action,
            "provider": provider,
            "model": model,
            "timestamp": _utc_now_iso(),
        }
        with file_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return file_path

    def write_daily_summary(self, request: ReplyRequest, summary_text: str) -> Path:
        contact_key = request.chat_id or request.window_title or request.contact_name
        summary_dir = self.contact_summary_dir(contact_key)
        summary_dir.mkdir(parents=True, exist_ok=True)
        file_path = summary_dir / f"{datetime.now().date().isoformat()}.md"
        existing = _safe_read_text(file_path)
        content = summary_text.strip()
        if not content:
            content = "（空摘要）"
        block = f"## {datetime.now().date().isoformat()}\n\n{content}\n"
        if existing:
            block = existing.rstrip() + "\n\n" + block
        file_path.write_text(block, encoding="utf-8")
        return file_path


def _latest_summary_candidates(summary_dir: Path, limit: int) -> list[Path]:
    if not summary_dir.exists():
        return []
    files = sorted(summary_dir.glob("*.md"), reverse=True)
    return files[:limit]
