from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class AuditRecord:
    event: str
    timestamp: str
    payload: dict[str, Any]


class AuditLogger:
    def __init__(self, logs_dir: Path) -> None:
        self.logs_dir = logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.reply_audit_path = self.logs_dir / "reply_audit.log"
        self.risk_events_path = self.logs_dir / "risk_events.log"
        self.app_log_path = self.logs_dir / "app.log"

    def _write_jsonl(self, path: Path, payload: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def log_event(self, event: str, payload: dict[str, Any]) -> None:
        record = AuditRecord(event=event, timestamp=_utc_now_iso(), payload=payload)
        self._write_jsonl(self.app_log_path, asdict(record))

    def log_reply(self, payload: dict[str, Any]) -> None:
        self._write_jsonl(self.reply_audit_path, {"timestamp": _utc_now_iso(), **payload})

    def log_risk(self, payload: dict[str, Any]) -> None:
        self._write_jsonl(self.risk_events_path, {"timestamp": _utc_now_iso(), **payload})

