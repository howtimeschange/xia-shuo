from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path


def default_state_path() -> Path:
    return Path.home() / ".weme" / "state.json"


@dataclass
class ConversationState:
    snapshot_hash: str = ""
    last_sent_text: str = ""
    last_window_title: str = ""
    send_failure_count: int = 0
    high_risk_count: int = 0
    paused_until: str = ""


class StateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_state_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load_all(self) -> dict[str, ConversationState]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        result: dict[str, ConversationState] = {}
        for key, value in raw.items():
            if isinstance(value, dict):
                result[key] = ConversationState(
                    snapshot_hash=str(value.get("snapshot_hash", "")),
                    last_sent_text=str(value.get("last_sent_text", "")),
                    last_window_title=str(value.get("last_window_title", "")),
                    send_failure_count=int(value.get("send_failure_count", 0)),
                    high_risk_count=int(value.get("high_risk_count", 0)),
                    paused_until=str(value.get("paused_until", "")),
                )
        return result

    def load(self, key: str) -> ConversationState:
        return self.load_all().get(key, ConversationState())

    def save(self, key: str, state: ConversationState) -> None:
        all_states = self.load_all()
        all_states[key] = state
        payload = {item_key: asdict(item_value) for item_key, item_value in all_states.items()}
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
