from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .types import ReplyDecision, ReplyMode, ReplyRequest, RiskLevel

HIGH_KEYWORDS = (
    "转账",
    "借款",
    "借钱",
    "贷款",
    "投资",
    "收益",
    "赔偿",
    "合同",
    "协议",
    "保证",
    "一定",
    "承诺",
    "身份证",
    "银行卡",
    "手机号",
    "隐私",
    "医疗",
    "诊断",
    "法律",
    "起诉",
)

MEDIUM_KEYWORDS = (
    "开会",
    "安排",
    "时间",
    "进度",
    "确认",
    "审批",
    "交付",
    "对齐",
    "跟进",
    "上线",
    "报价",
)

RISK_PHRASES = {
    "保证": "contains guarantee-style language",
    "一定": "contains absolute language",
    "承诺": "contains promise language",
    "立刻": "contains absolute timing",
}


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _contains_any(text: str, keywords: Iterable[str]) -> list[str]:
    found: list[str] = []
    for keyword in keywords:
        if keyword and keyword in text:
            found.append(keyword)
    return found


def assess_risk(request: ReplyRequest, reply_text: str) -> RiskAssessment:
    text = _normalize("\n".join([request.latest_inbound, reply_text, request.contact_name, request.window_title]))
    reasons: list[str] = []
    high_hits = _contains_any(text, HIGH_KEYWORDS)
    if high_hits:
        reasons.extend(high_hits)
        return RiskAssessment(level="high", reasons=tuple(reasons))

    medium_hits = _contains_any(text, MEDIUM_KEYWORDS)
    if medium_hits:
        reasons.extend(medium_hits)

    for phrase, reason in RISK_PHRASES.items():
        if phrase in text:
            reasons.append(reason)
            return RiskAssessment(level="high", reasons=tuple(reasons))

    if reasons:
        return RiskAssessment(level="medium", reasons=tuple(reasons))
    return RiskAssessment(level="low", reasons=())


def decide_action(mode: ReplyMode, assessment: RiskAssessment) -> ReplyDecision:
    if mode == "suggest":
        return ReplyDecision(mode=mode, risk_level=assessment.level, action="suggest", reason="suggest mode")

    if assessment.level == "high":
        return ReplyDecision(mode=mode, risk_level="high", action="block", reason="high risk content")

    if assessment.level == "medium":
        if mode == "auto":
            return ReplyDecision(mode=mode, risk_level="medium", action="auto_send", reason="auto mode permits medium risk")
        return ReplyDecision(mode=mode, risk_level="medium", action="confirm", reason="needs manual confirmation")

    return ReplyDecision(mode=mode, risk_level="low", action="auto_send", reason="low risk")

