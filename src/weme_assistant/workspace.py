from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def resolve_workspace_root() -> Path:
    env_value = os.getenv("WEME_WORKSPACE_ROOT")
    if env_value:
        return Path(env_value).expanduser().resolve()
    cwd = Path.cwd().resolve()
    if os.access(cwd, os.W_OK):
        return cwd
    return (Path.home() / "Library" / "Application Support" / "Weme Assistant").expanduser().resolve()


@dataclass(frozen=True)
class WorkspacePaths:
    root: Path

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def profiles_dir(self) -> Path:
        return self.root / "profiles"

    @property
    def memory_dir(self) -> Path:
        return self.root / "memory"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    def ensure(self) -> None:
        for path in (
            self.config_dir,
            self.profiles_dir,
            self.profiles_dir / "contacts",
            self.profiles_dir / "personas",
            self.memory_dir,
            self.memory_dir / "summaries",
            self.memory_dir / "raw",
            self.memory_dir / "index",
            self.memory_dir / "checkpoints",
            self.memory_dir / "exports",
            self.data_dir,
            self.data_dir / "migrations",
            self.logs_dir,
            self.config_dir / "prompts",
        ):
            path.mkdir(parents=True, exist_ok=True)


def workspace_paths(root: Path | None = None) -> WorkspacePaths:
    return WorkspacePaths(root=root or resolve_workspace_root())


def slugify_key(value: str) -> str:
    if not value:
        return "unknown"
    translated = []
    for ch in value.strip().lower():
        if ch.isalnum() or ch in {"-", "_"}:
            translated.append(ch)
        elif ch.isspace():
            translated.append("_")
    slug = "".join(translated).strip("_")
    return slug or "unknown"
