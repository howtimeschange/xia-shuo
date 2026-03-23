from __future__ import annotations

import hashlib
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
import threading

from .audit import AuditLogger
from .apps import get_app_adapter
from .config import AssistantConfig
from .knowledge import KnowledgeBase, load_knowledge_base
from .memory_engine import MemoryEngine
from .providers import AnthropicCompatibleReplyProvider, MockReplyProvider, OpenAICompatibleReplyProvider, ReplyProvider
from .state import ConversationState, StateStore
from .risk import RiskAssessment, assess_risk, decide_action
from .workspace import workspace_paths
from .work_mode import DingTalkWorkModePolicy, apply_dingtalk_work_profile
from .types import AppKind, AppSnapshot, ChatTurn, ReplyRequest


def _snapshot_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def _snapshot_signature(snapshot: AppSnapshot) -> str:
    payload = "\n".join(
        [
            snapshot.app_name,
            snapshot.window_title,
            *snapshot.message_lines[-30:],
        ]
    )
    return _snapshot_hash(payload)


def _turns_from_lines(lines: Iterable[str], last_sent_text: str | None = None) -> tuple[ChatTurn, ...]:
    turns: list[ChatTurn] = []
    for line in lines:
        role = "assistant" if last_sent_text and line.strip() == last_sent_text.strip() else "user"
        turns.append(ChatTurn(role=role, content=line.strip()))
    return tuple(turns)


def build_reply_provider(config: AssistantConfig) -> ReplyProvider:
    if config.provider == "mock":
        return MockReplyProvider()
    if config.provider in {"anthropic", "anthropic-compatible", "claude"}:
        return AnthropicCompatibleReplyProvider(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            temperature=config.temperature,
        )
    return OpenAICompatibleReplyProvider(
        model=config.model,
        api_key=config.api_key,
        base_url=config.base_url,
        temperature=config.temperature,
    )


def build_knowledge_base(paths: Iterable[Path]) -> KnowledgeBase:
    return load_knowledge_base(paths)


def build_request(
    snapshot: AppSnapshot,
    config: AssistantConfig,
    knowledge_base: KnowledgeBase | None,
    last_sent_text: str = "",
    latest_inbound: str | None = None,
) -> ReplyRequest:
    message_lines = snapshot.message_lines or tuple(
        line.strip() for line in snapshot.raw_text.splitlines() if line.strip()
    )
    selected_latest = latest_inbound or (message_lines[-1] if message_lines else snapshot.raw_text.strip())
    latest_index = -1
    if message_lines and selected_latest:
        for idx in range(len(message_lines) - 1, -1, -1):
            if message_lines[idx].strip() == selected_latest.strip():
                latest_index = idx
                break
    prior_lines = message_lines[:latest_index] if latest_index > 0 else (message_lines[:-1] if len(message_lines) > 1 else ())
    knowledge_context = ()
    if knowledge_base is not None:
        knowledge_context = knowledge_base.search(
            query=f"{snapshot.window_title}\n{selected_latest}\n" + "\n".join(prior_lines[-config.history_window:]),
            limit=3,
        )
    contact_key = snapshot.window_title or snapshot.app_name
    return ReplyRequest(
        contact_name=contact_key,
        latest_inbound=selected_latest,
        contact_id=contact_key,
        chat_id=contact_key,
        workspace_root=config.workspace_root,
        conversation=_turns_from_lines(prior_lines[-config.history_window :], last_sent_text=last_sent_text),
        profile=apply_dingtalk_work_profile(
            config.profile,
            config.dingtalk_work_mode and snapshot.app_name.lower() in {"dingtalk", "钉钉"},
        ),
        max_reply_chars=config.max_reply_chars,
        source_app=snapshot.app_name,
        window_title=snapshot.window_title,
        knowledge_context=knowledge_context,
    )


@dataclass
class AutoReplyDaemon:
    app: AppKind
    config: AssistantConfig
    auto_send: bool = False
    poll_interval: float | None = None
    kb_paths: tuple[Path, ...] = ()
    state_store: StateStore | None = None

    def __post_init__(self) -> None:
        self.adapter = get_app_adapter(self.app)
        self.provider = build_reply_provider(self.config)
        self.state_store = self.state_store or StateStore()
        self.workspace = workspace_paths(self.config.workspace_root)
        self.workspace.ensure()
        self.memory_engine = MemoryEngine(self.workspace)
        self.audit_logger = AuditLogger(self.workspace.logs_dir)
        kb_paths = self.kb_paths or self.config.kb_paths
        self.knowledge_base = build_knowledge_base(kb_paths) if kb_paths else None
        self.poll_interval = self.poll_interval or self.config.poll_interval
        self.work_policy = DingTalkWorkModePolicy(
            enabled=self.config.dingtalk_work_mode and self.app == "dingtalk",
            whitelist_contacts=self.config.dingtalk_whitelist,
        )
        whitelist_signature = ",".join(sorted(self.work_policy.whitelist_contacts))
        self.policy_signature = f"{int(self.work_policy.enabled)}:{whitelist_signature}"
        self.mode = self.config.default_mode

    def _paused_until(self, value: str) -> bool:
        if not value:
            return False
        try:
            paused_until = datetime.fromisoformat(value)
        except ValueError:
            return False
        return paused_until > datetime.now(timezone.utc)

    def _set_pause(self, state: ConversationState, hours: int) -> ConversationState:
        paused_until = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
        return ConversationState(
            snapshot_hash=state.snapshot_hash,
            last_sent_text=state.last_sent_text,
            last_window_title=state.last_window_title,
            send_failure_count=state.send_failure_count,
            high_risk_count=state.high_risk_count,
            paused_until=paused_until,
        )

    def step(self) -> str | None:
        snapshot = self.adapter.read_snapshot()
        raw_text = snapshot.raw_text or "\n".join(snapshot.message_lines)
        if not raw_text:
            return None

        state_key = f"{self.app}:{snapshot.window_title or self.adapter.app_names[0]}:{self.policy_signature}"
        state = self.state_store.load(state_key)
        if self._paused_until(state.paused_until):
            return None
        current_hash = _snapshot_signature(snapshot)
        if state.snapshot_hash == current_hash:
            return None

        latest_inbound = self.adapter.pick_latest_message(snapshot)
        if not latest_inbound:
            return None

        base_request = build_request(
            snapshot=snapshot,
            config=self.config,
            knowledge_base=self.knowledge_base,
            last_sent_text=state.last_sent_text,
            latest_inbound=latest_inbound,
        )
        memory_context = self.memory_engine.build_memory_context(base_request)
        request = replace(
            base_request,
            memory=memory_context,
            knowledge_context=memory_context.raw_evidence or base_request.knowledge_context,
            mode=self.mode,
        )
        self.memory_engine.append_raw_message(
            request=request,
            snapshot=snapshot,
            mode=request.mode,
        )

        reply = self.provider.generate(request).strip()
        if not reply:
            return None
        if len(reply) > request.max_reply_chars:
            reply = reply[: request.max_reply_chars].rstrip()

        assessment = assess_risk(request, reply)
        decision = decide_action(request.mode, assessment)
        self.audit_logger.log_reply(
            {
                "incoming_message": request.latest_inbound,
                "contact_name": request.contact_name,
                "chat_id": request.chat_id,
                "provider": self.config.provider,
                "model": self.config.model,
                "mode": request.mode,
                "risk_level": assessment.level,
                "risk_reasons": list(assessment.reasons),
                "decision": decision.action,
                "reply_text": reply,
                "window_title": snapshot.window_title,
                "source_app": snapshot.app_name,
                "knowledge_sources": list(request.memory.sources),
            }
        )

        if decision.action == "block":
            next_state = ConversationState(
                snapshot_hash=current_hash,
                last_sent_text=state.last_sent_text,
                last_window_title=snapshot.window_title,
                send_failure_count=state.send_failure_count,
                high_risk_count=state.high_risk_count + 1,
                paused_until=state.paused_until,
            )
            if next_state.high_risk_count >= 5:
                next_state = self._set_pause(next_state, hours=8)
            self.state_store.save(state_key, next_state)
            self.audit_logger.log_risk(
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "risk_level": assessment.level,
                    "reasons": list(assessment.reasons),
                    "decision": decision.action,
                }
            )
            self.audit_logger.log_event(
                "reply_blocked",
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "reply_text": reply,
                },
            )
            return reply

        if decision.action == "confirm":
            next_state = ConversationState(
                snapshot_hash=current_hash,
                last_sent_text=state.last_sent_text,
                last_window_title=snapshot.window_title,
                send_failure_count=state.send_failure_count,
                high_risk_count=state.high_risk_count + 1,
                paused_until=state.paused_until,
            )
            if next_state.high_risk_count >= 5:
                next_state = self._set_pause(next_state, hours=8)
            self.state_store.save(state_key, next_state)
            self.audit_logger.log_risk(
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "risk_level": assessment.level,
                    "reasons": list(assessment.reasons),
                    "decision": decision.action,
                }
            )
            self.audit_logger.log_event(
                "reply_requires_confirmation",
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "reply_text": reply,
                },
            )
            return reply

        policy_allows_send = self.work_policy.allows_auto_send(request)
        should_send = self.auto_send and decision.action == "auto_send" and policy_allows_send
        if self.auto_send and decision.action == "auto_send" and not policy_allows_send:
            self.audit_logger.log_risk(
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "risk_level": assessment.level,
                    "reasons": list(assessment.reasons),
                    "decision": "policy_block",
                }
            )

        if should_send:
            try:
                self.adapter.send_text(reply, press_enter=True)
            except Exception as exc:  # pragma: no cover - depends on mac UI
                failed_state = ConversationState(
                    snapshot_hash=current_hash,
                    last_sent_text=state.last_sent_text,
                    last_window_title=snapshot.window_title,
                    send_failure_count=state.send_failure_count + 1,
                    high_risk_count=state.high_risk_count,
                    paused_until=state.paused_until,
                )
                if failed_state.send_failure_count >= 3:
                    failed_state = self._set_pause(failed_state, hours=2)
                self.state_store.save(state_key, failed_state)
                self.audit_logger.log_event(
                    "send_failure",
                    {
                        "chat_id": request.chat_id,
                        "contact_name": request.contact_name,
                        "error": str(exc),
                    },
                )
                return reply

        next_state = ConversationState(
            snapshot_hash=current_hash,
            last_sent_text=reply if should_send else state.last_sent_text,
            last_window_title=snapshot.window_title,
            send_failure_count=0 if should_send else state.send_failure_count,
            high_risk_count=0 if assessment.level == "low" else state.high_risk_count,
            paused_until=state.paused_until,
        )
        self.state_store.save(state_key, next_state)
        if should_send:
            self.audit_logger.log_event(
                "reply_auto_sent",
                {
                    "chat_id": request.chat_id,
                    "contact_name": request.contact_name,
                    "reply_text": reply,
                },
            )
            return None

        self.audit_logger.log_event(
            "reply_suggested",
            {
                "chat_id": request.chat_id,
                "contact_name": request.contact_name,
                "risk_level": assessment.level,
                "decision": decision.action,
                "reply_text": reply,
            },
        )
        return reply

    def run(self, stop_event: threading.Event | None = None) -> None:
        stop_event = stop_event or threading.Event()
        while not stop_event.is_set():
            reply = self.step()
            if reply:
                print(reply)
            stop_event.wait(self.poll_interval)
