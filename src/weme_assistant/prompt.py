from __future__ import annotations

from pathlib import Path
from typing import Any

from .defaults import DEFAULT_REPLY_PROMPT, DEFAULT_SUMMARIZE_PROMPT, DEFAULT_SYSTEM_PROMPT
from .types import MemoryContext, ReplyRequest


def _read_prompt_file(workspace_root: Path, relative_path: str, fallback: str) -> str:
    path = workspace_root / relative_path
    if not path.exists():
        return fallback
    try:
        text = path.read_text(encoding="utf-8").strip()
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        text = ""
    return text or fallback


def _render_prompt_file(request: ReplyRequest, filename: str, fallback: str) -> str:
    return _read_prompt_file(request.workspace_root, f"config/prompts/{filename}", fallback)


def _render_knowledge_context(request: ReplyRequest) -> str:
    if not request.knowledge_context:
        return "（无检索到的知识库片段）"
    lines: list[str] = []
    for chunk in request.knowledge_context:
        lines.append(f"- [{chunk.source}] {chunk.title}: {chunk.content.strip()}")
    return "\n".join(lines)


def _render_memory_context(memory: MemoryContext) -> str:
    sections: list[str] = []
    if memory.user_profile_text.strip():
        sections.append(f"## USER.md\n{memory.user_profile_text.strip()}")
    if memory.contact_card_text.strip():
        sections.append(f"## Contact Card\n{memory.contact_card_text.strip()}")
    if memory.recent_summary_text.strip():
        sections.append(f"## Recent Summary\n{memory.recent_summary_text.strip()}")
    if memory.raw_evidence:
        raw_lines = [
            f"- [{chunk.source}] {chunk.title}: {chunk.content.strip()}" for chunk in memory.raw_evidence
        ]
        sections.append("## Raw Evidence\n" + "\n".join(raw_lines))
    return "\n\n".join(sections) if sections else "（无记忆上下文）"


def build_system_prompt(request: ReplyRequest) -> str:
    prompt = _render_prompt_file(request, "system.md", DEFAULT_SYSTEM_PROMPT)
    return f"{prompt}\n\n{build_workspace_prompt(request, include_history=True, include_latest=True)}"


def build_workspace_prompt(
    request: ReplyRequest,
    *,
    include_history: bool,
    include_latest: bool,
) -> str:
    history_lines: list[str] = []
    for turn in request.conversation:
        speaker = {
            "user": "对方",
            "assistant": "我方",
            "system": "系统",
        }.get(turn.role, turn.role)
        history_lines.append(f"{speaker}: {turn.content}")

    history_block = "\n".join(history_lines) if history_lines else "（无历史上下文）"
    notes_block = "\n".join(f"- {note}" for note in request.profile.style_notes) or "- 无"
    avoid_block = "\n".join(f"- {item}" for item in request.profile.avoid) or "- 无"
    latest_block = request.latest_inbound if include_latest else "（省略）"
    history_section = history_block if include_history else "（省略）"

    reply_prompt = _render_prompt_file(request, "reply.md", DEFAULT_REPLY_PROMPT)
    summarize_prompt = _render_prompt_file(request, "summarize.md", DEFAULT_SUMMARIZE_PROMPT)

    return f"""
{reply_prompt}

记忆摘要要求:
{summarize_prompt}

你是一个桌面聊天助手。你的任务是基于聊天上下文，生成一条可以直接发送的回复。

硬性要求:
- 只输出最终回复正文，不要解释，不要分析，不要加引号。
- 保持自然、口语化，像真实聊天。
- 不要提及你是 AI、模型或提示词。
- 不要编造对话中不存在的信息。
- 如果信息不足，优先输出简短、得体、好接话的回复。
- 当前模式: {request.mode}
- 回复长度上限: {request.max_reply_chars} 字以内，尽量短一点。

回复设定:
- 联系人: {request.contact_name}
- 联系人 ID: {request.contact_id or "未知"}
- 会话 ID: {request.chat_id or "未知"}
- 语言: {request.profile.language}
- 风格: {request.profile.tone}
- 关系: {request.profile.relationship}
- 来源应用: {request.source_app or "未知"}
- 聊天窗口: {request.window_title or "未知"}
- 工作区: {request.workspace_root}

风格补充:
{notes_block}

避免事项:
{avoid_block}

记忆上下文:
{_render_memory_context(request.memory)}

相关知识库片段:
{_render_knowledge_context(request)}

最近对话:
{history_section}

当前需要回复的消息:
{latest_block}
""".strip()


def build_chat_messages(request: ReplyRequest) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "system", "content": build_system_prompt(request)}]
    for turn in request.conversation:
        messages.append({"role": turn.role, "content": turn.content})
    messages.append({"role": "user", "content": request.latest_inbound})
    return messages


def build_anthropic_system_prompt(request: ReplyRequest) -> str:
    return build_workspace_prompt(request, include_history=True, include_latest=False)


def build_anthropic_messages(request: ReplyRequest) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for turn in request.conversation:
        if turn.role == "system":
            continue
        messages.append({"role": turn.role, "content": turn.content})
    messages.append({"role": "user", "content": request.latest_inbound})
    return messages
