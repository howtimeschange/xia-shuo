from __future__ import annotations

from collections import Counter
import json
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Iterable

from .types import KnowledgeChunk

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".rst", ".jsonl"}
TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]")


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text)]


def _guess_title(path: Path, text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip() or path.stem
        if stripped:
            return stripped[:80]
    return path.stem


def _chunk_text(text: str, max_chars: int = 1000) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    if not blocks:
        return []
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for block in blocks:
        block_size = len(block)
        if current and size + block_size > max_chars:
            chunks.append("\n\n".join(current))
            current = [block]
            size = block_size
        else:
            current.append(block)
            size += block_size
    if current:
        chunks.append("\n\n".join(current))
    return chunks


@dataclass
class KnowledgeBase:
    chunks: tuple[KnowledgeChunk, ...]

    @classmethod
    def from_paths(cls, paths: Iterable[Path]) -> "KnowledgeBase":
        chunks: list[KnowledgeChunk] = []
        for path in paths:
            if path.is_dir():
                for file_path in sorted(path.rglob("*")):
                    if file_path.is_file():
                        chunks.extend(cls._load_file(file_path))
            elif path.is_file():
                chunks.extend(cls._load_file(path))
        return cls(chunks=tuple(chunks))

    @staticmethod
    def _load_file(path: Path) -> list[KnowledgeChunk]:
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            return []
        if suffix == ".jsonl":
            return KnowledgeBase._load_jsonl(path)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return []

        title = _guess_title(path, text)
        pieces = _chunk_text(text)
        if not pieces:
            return [KnowledgeChunk(source=str(path), title=title, content=text.strip())]
        return [
            KnowledgeChunk(source=str(path), title=title, content=piece.strip())
            for piece in pieces
            if piece.strip()
        ]

    @staticmethod
    def _load_jsonl(path: Path) -> list[KnowledgeChunk]:
        chunks: list[KnowledgeChunk] = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return []
        for index, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            content = str(payload.get("content", "")).strip()
            if not content:
                continue
            title = str(payload.get("window_title") or payload.get("chat_id") or path.stem)
            source = f"{path}:{index}"
            chunks.append(KnowledgeChunk(source=source, title=title, content=content))
        return chunks

    def search(self, query: str, limit: int = 3) -> tuple[KnowledgeChunk, ...]:
        if not self.chunks or not query.strip():
            return ()
        query_tokens = _tokenize(query)
        if not query_tokens:
            return ()
        query_counts = Counter(query_tokens)

        scored: list[KnowledgeChunk] = []
        for chunk in self.chunks:
            content_tokens = Counter(_tokenize(f"{chunk.title}\n{chunk.content}"))
            score = 0.0
            for token, count in query_counts.items():
                if token in content_tokens:
                    score += min(count, content_tokens[token]) * 2.0
            if chunk.title and any(token in chunk.title.lower() for token in query_tokens):
                score += 1.0
            if score > 0:
                scored.append(
                    KnowledgeChunk(
                        source=chunk.source,
                        title=chunk.title,
                        content=chunk.content,
                        score=score,
                    )
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return tuple(scored[:limit])


def load_knowledge_base(paths: Iterable[Path]) -> KnowledgeBase:
    return KnowledgeBase.from_paths(paths)
