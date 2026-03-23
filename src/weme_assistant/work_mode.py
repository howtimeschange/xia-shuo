from __future__ import annotations

from dataclasses import dataclass
import re

from .types import ReplyProfile, ReplyRequest

NORMALIZE_RE = re.compile(r"[\s\W_]+", re.UNICODE)
IGNORE_PHRASES = (
    "撤回了一条消息",
    "加入了群聊",
    "邀请你加入",
    "群公告",
    "系统消息",
    "修改群名称",
    "修改了群公告",
    "你撤回了一条消息",
    "对方撤回了一条消息",
    "打开了钉钉",
    "已读",
    "未读",
    "表情回复",
)


def normalize_contact_name(value: str) -> str:
    return NORMALIZE_RE.sub("", value).lower()


@dataclass(frozen=True)
class DingTalkWorkModePolicy:
    enabled: bool = False
    whitelist_contacts: tuple[str, ...] = ()

    def has_whitelist(self) -> bool:
        return bool(self.whitelist_contacts)

    def matches_whitelist(self, request: ReplyRequest) -> bool:
        if not self.enabled:
            return True
        if not self.whitelist_contacts:
            return False
        target_values = (
            request.contact_name,
            request.window_title,
            request.source_app,
        )
        targets = [normalize_contact_name(value) for value in target_values if value]
        allowed = [normalize_contact_name(item) for item in self.whitelist_contacts if item]
        for target in targets:
            if not target:
                continue
            for item in allowed:
                if item and (item in target or target in item):
                    return True
        return False

    def should_skip(self, request: ReplyRequest) -> bool:
        if not self.enabled:
            return False
        text = normalize_contact_name(
            "\n".join(
                [
                    request.contact_name,
                    request.window_title,
                    request.latest_inbound,
                ]
            )
        )
        if not text:
            return True
        for phrase in IGNORE_PHRASES:
            if normalize_contact_name(phrase) in text:
                return True
        return False

    def allows_auto_send(self, request: ReplyRequest) -> bool:
        if not self.enabled:
            return True
        if self.should_skip(request):
            return False
        return self.matches_whitelist(request)


def apply_dingtalk_work_profile(profile: ReplyProfile, enabled: bool) -> ReplyProfile:
    if not enabled:
        return profile
    notes = tuple(
        dict.fromkeys(
            [
                *profile.style_notes,
                "优先给出工作结论、下一步动作和必要提醒",
                "语气要专业、简洁、明确，少寒暄",
                "涉及时间、责任人、交付物时要主动补齐",
            ]
        )
    )
    avoid = tuple(
        dict.fromkeys(
            [
                *profile.avoid,
                "过度口语化",
                "暧昧表达",
                "长篇闲聊",
            ]
        )
    )
    return ReplyProfile(
        name=profile.name,
        tone="专业、简洁、明确",
        relationship=profile.relationship,
        language=profile.language,
        style_notes=notes,
        avoid=avoid,
    )
