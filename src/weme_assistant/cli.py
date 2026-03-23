from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .apps import get_app_adapter
from .clipboard import read_clipboard_text, write_clipboard_text
from .config import AssistantConfig, load_config, resolve_provider_config
from .daemon import AutoReplyDaemon
from .knowledge import KnowledgeBase
from .mac_automation import paste_text_to_frontmost_app
from .memory_engine import MemoryEngine
from .providers import (
    AnthropicCompatibleReplyProvider,
    MockReplyProvider,
    OpenAICompatibleReplyProvider,
    ReplyProvider,
)
from .state import StateStore
from .types import AppSnapshot, ChatTurn, ReplyRequest
from .workspace import workspace_paths
from .work_mode import apply_dingtalk_work_profile


def parse_history(entries: Iterable[str]) -> tuple[ChatTurn, ...]:
    turns: list[ChatTurn] = []
    for entry in entries:
        if ":" not in entry:
            raise ValueError(f"Invalid history entry: {entry!r}. Use role: content.")
        role, content = entry.split(":", 1)
        role = role.strip().lower()
        if role not in {"system", "user", "assistant"}:
            raise ValueError(f"Unsupported role in history entry: {role!r}")
        turns.append(ChatTurn(role=role, content=content.strip()))
    return tuple(turns)


def parse_paths(entries: Iterable[str] | None) -> tuple[Path, ...]:
    if not entries:
        return ()
    return tuple(Path(entry).expanduser() for entry in entries if entry.strip())


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_provider(config: AssistantConfig, override_provider: str | None = None) -> ReplyProvider:
    resolved = resolve_provider_config(config, override_provider)
    if resolved.provider == "mock":
        return MockReplyProvider()
    if resolved.provider in {"anthropic", "anthropic-compatible", "claude"}:
        return AnthropicCompatibleReplyProvider(
            model=resolved.model,
            api_key=resolved.api_key,
            base_url=resolved.base_url,
            temperature=resolved.temperature,
        )
    return OpenAICompatibleReplyProvider(
        model=resolved.model,
        api_key=resolved.api_key,
        base_url=resolved.base_url,
        temperature=resolved.temperature,
    )


def resolve_runtime_config(config: AssistantConfig, args: argparse.Namespace) -> AssistantConfig:
    resolved = resolve_provider_config(config, args.provider)
    combined_whitelist = tuple(
        dict.fromkeys(
            [
                *(item for item in resolved.dingtalk_whitelist if item.strip()),
                *(item for item in getattr(args, "dingtalk_whitelist", []) if item.strip()),
            ]
        )
    )
    return AssistantConfig(
        workspace_root=resolved.workspace_root,
        provider=resolved.provider,
        model=args.model or resolved.model,
        api_key=args.api_key or resolved.api_key,
        base_url=args.base_url or resolved.base_url,
        temperature=args.temperature if args.temperature is not None else resolved.temperature,
        profile=resolved.profile,
        kb_paths=resolved.kb_paths,
        poll_interval=args.interval if getattr(args, "interval", None) is not None else resolved.poll_interval,
        context_window=resolved.context_window,
        summary_window_days=resolved.summary_window_days,
        history_window=resolved.history_window,
        dingtalk_work_mode=bool(getattr(args, "dingtalk_work_mode", False) or resolved.dingtalk_work_mode),
        dingtalk_whitelist=combined_whitelist,
        default_mode=getattr(args, "mode", None) or resolved.default_mode,
        max_reply_chars=resolved.max_reply_chars,
        timeout_ms=resolved.timeout_ms,
        whitelist_chats=resolved.whitelist_chats,
        blacklist_chats=resolved.blacklist_chats,
        active_hours_start=resolved.active_hours_start,
        active_hours_end=resolved.active_hours_end,
        sensitive_keywords=resolved.sensitive_keywords,
        max_auto_replies_per_hour=resolved.max_auto_replies_per_hour,
    )


def build_request(args: argparse.Namespace, inbound_text: str, config: AssistantConfig) -> ReplyRequest:
    profile = config.profile
    if args.tone or args.relationship or args.language:
        profile = type(profile)(
            name=profile.name,
            tone=args.tone or profile.tone,
            relationship=args.relationship or profile.relationship,
            language=args.language or profile.language,
            style_notes=profile.style_notes,
            avoid=profile.avoid,
        )
    profile = apply_dingtalk_work_profile(profile, config.dingtalk_work_mode and args.app == "dingtalk")

    conversation = parse_history(args.history or [])
    knowledge_context = ()
    kb_paths = config.kb_paths + parse_paths(args.kb)
    if kb_paths:
        kb = KnowledgeBase.from_paths(kb_paths)
        knowledge_context = kb.search(inbound_text, limit=args.kb_top_k)

    return ReplyRequest(
        contact_name=args.contact,
        latest_inbound=inbound_text.strip(),
        contact_id=getattr(args, "contact_id", "") or args.window_title or args.contact,
        chat_id=getattr(args, "chat_id", "") or args.window_title or args.contact,
        workspace_root=config.workspace_root,
        conversation=conversation,
        profile=profile,
        mode=getattr(args, "mode", None) or config.default_mode,
        max_reply_chars=config.max_reply_chars,
        source_app=args.app or "",
        window_title=args.window_title or "",
        knowledge_context=knowledge_context,
    )


def generate_reply(config: AssistantConfig, args: argparse.Namespace, inbound_text: str) -> str:
    runtime_config = resolve_runtime_config(config, args)
    provider = build_provider(runtime_config)
    request = build_request(args, inbound_text, runtime_config)
    reply = provider.generate(request).strip()
    if len(reply) > request.max_reply_chars:
        reply = reply[: request.max_reply_chars].rstrip()
    return reply


def cmd_reply(args: argparse.Namespace) -> int:
    config = load_config()
    reply = generate_reply(config, args, args.message)
    print(reply)
    if args.copy:
        write_clipboard_text(reply)
    if args.paste:
        paste_text_to_frontmost_app(
            reply,
            press_enter=args.enter,
            activate=args.activate,
            app_name=args.app or None,
        )
    return 0


def cmd_clipboard(args: argparse.Namespace) -> int:
    config = load_config()
    inbound_text = read_clipboard_text()
    reply = generate_reply(config, args, inbound_text)
    print(reply)
    write_clipboard_text(reply)
    if args.paste:
        paste_text_to_frontmost_app(
            reply,
            press_enter=args.enter,
            activate=args.activate,
            app_name=args.app or None,
        )
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    config = load_config()
    reply = generate_reply(config, args, args.message)
    adapter = get_app_adapter(args.app)
    adapter.send_text(reply, press_enter=args.enter)
    print(reply)
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    config = resolve_runtime_config(load_config(), args)
    kb_paths = config.kb_paths + parse_paths(args.kb)
    daemon = AutoReplyDaemon(
        app=args.app,
        config=config,
        auto_send=args.auto_send,
        poll_interval=args.interval,
        kb_paths=kb_paths,
        state_store=StateStore(Path(args.state_file).expanduser()) if args.state_file else None,
    )
    try:
        daemon.run()
    except KeyboardInterrupt:
        return 130


def cmd_inspect(args: argparse.Namespace) -> int:
    adapter = get_app_adapter(args.app)
    snapshot = adapter.read_snapshot()
    print(f"app={snapshot.app_name}")
    print(f"window_title={snapshot.window_title}")
    print(f"message_count={len(snapshot.message_lines)}")
    latest = adapter.pick_latest_message(snapshot)
    print(f"latest_candidate={latest}")
    print("message_lines:")
    for idx, line in enumerate(snapshot.message_lines[-40:], start=max(1, len(snapshot.message_lines) - 39)):
        print(f"  {idx}: {line}")
    if args.raw:
        print("raw_text:")
        print(snapshot.raw_text)
    return 0


def cmd_gui(_: argparse.Namespace) -> int:
    from .gui import main as gui_main

    return gui_main()


def _iter_bootstrap_records(sources: Iterable[Path]) -> Iterable[dict[str, str]]:
    for source in sources:
        if source.is_dir():
            for file_path in sorted(source.rglob("*")):
                yield from _iter_bootstrap_records((file_path,))
            continue
        if not source.is_file():
            continue
        suffix = source.suffix.lower()
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = source.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if suffix == ".jsonl":
            for line in text.splitlines():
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
                yield {
                    "content": content,
                    "sender_id": str(payload.get("sender_id", "")).strip(),
                    "timestamp": str(payload.get("timestamp", "")).strip(),
                    "chat_id": str(payload.get("chat_id", source.stem)).strip(),
                }
            continue
        for line in text.splitlines():
            content = line.strip()
            if not content:
                continue
            yield {
                "content": content,
                "sender_id": "",
                "timestamp": "",
                "chat_id": source.stem,
            }


def cmd_bootstrap(args: argparse.Namespace) -> int:
    config = load_config()
    workspace = workspace_paths(config.workspace_root)
    workspace.ensure()
    memory_engine = MemoryEngine(workspace)
    sources = parse_paths(args.source)
    if not sources:
        raise RuntimeError("bootstrap requires at least one --source path")

    chat_id = args.chat_id or args.window_title or args.contact or sources[0].stem
    contact_name = args.contact or chat_id
    processed_count = 0
    failed_count = 0
    last_message_time = ""
    records: list[dict[str, str]] = []

    for record in _iter_bootstrap_records(sources):
        content = record.get("content", "").strip()
        if not content:
            failed_count += 1
            continue
        timestamp = record.get("timestamp", "").strip() or _utc_now_iso()
        last_message_time = timestamp
        snapshot = AppSnapshot(
            app_name=args.app,
            window_title=chat_id,
            raw_text=content,
            message_lines=(content,),
        )
        request = ReplyRequest(
            contact_name=contact_name,
            latest_inbound=content,
            contact_id=record.get("sender_id", "") or contact_name,
            chat_id=record.get("chat_id", "") or chat_id,
            workspace_root=config.workspace_root,
            source_app=args.app,
            window_title=chat_id,
            max_reply_chars=config.max_reply_chars,
        )
        memory_engine.append_raw_message(
            request=request,
            snapshot=snapshot,
            mode="suggest",
            sent_status="bootstrapped",
        )
        records.append(record)
        processed_count += 1

    summary_lines = [
        f"# Bootstrap Summary for {chat_id}",
        "",
        f"- processed_count: {processed_count}",
        f"- failed_count: {failed_count}",
        f"- source_count: {len(sources)}",
        f"- updated_at: {_utc_now_iso()}",
        "",
        "## Recent Records",
    ]
    for record in records[-10:]:
        summary_lines.append(f"- {record.get('sender_id') or 'unknown'}: {record.get('content', '')}")
    memory_engine.write_daily_summary(
        ReplyRequest(
            contact_name=contact_name,
            latest_inbound=records[-1]["content"] if records else "",
            contact_id=chat_id,
            chat_id=chat_id,
            workspace_root=config.workspace_root,
            source_app=args.app,
            window_title=chat_id,
            max_reply_chars=config.max_reply_chars,
        ),
        "\n".join(summary_lines),
    )

    checkpoint = {
        "last_chat_id": chat_id,
        "last_message_time": last_message_time,
        "processed_count": processed_count,
        "failed_count": failed_count,
        "updated_at": _utc_now_iso(),
    }
    checkpoint_path = workspace.memory_dir / "checkpoints" / "bootstrap_state.json"
    checkpoint_path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checkpoint, ensure_ascii=False, indent=2))
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="weme", description="AI reply assistant for macOS.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_common_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--contact", default="朋友", help="联系人名称")
        p.add_argument("--history", action="append", default=[], help="历史消息，格式 role: content")
        p.add_argument("--tone", default=None, help="回复风格")
        p.add_argument("--relationship", default=None, help="关系设定")
        p.add_argument("--language", default=None, help="回复语言")
        p.add_argument(
            "--provider",
            default=None,
            choices=[
                "mock",
                "openai",
                "openai-compatible",
                "custom_openai_compatible",
                "deepseek",
                "minimax",
                "claude",
                "anthropic",
                "anthropic-compatible",
            ],
            help="回复引擎",
        )
        p.add_argument("--model", default=None, help="模型名")
        p.add_argument("--api-key", default=None, help="API Key")
        p.add_argument("--base-url", default=None, help="兼容接口 Base URL")
        p.add_argument("--temperature", type=float, default=None, help="采样温度")
        p.add_argument("--kb", action="append", default=[], help="知识库文件或目录，可重复指定")
        p.add_argument("--kb-top-k", type=int, default=3, help="检索返回的知识库片段数量")
        p.add_argument("--window-title", default="", help="聊天窗口标题")
        p.add_argument("--mode", default=None, choices=["suggest", "auto", "hybrid"], help="回复模式")
        p.add_argument("--dingtalk-work-mode", action="store_true", help="启用钉钉工作模式")
        p.add_argument("--dingtalk-whitelist", action="append", default=[], help="钉钉白名单联系人，可重复指定")

    reply = subparsers.add_parser("reply", help="Generate a reply from a message.")
    add_common_options(reply)
    reply.add_argument("--message", required=True, help="当前需要回复的消息")
    reply.add_argument("--app", default="", help="当前聊天应用，例如 wechat / dingtalk / feishu")
    reply.add_argument("--copy", action="store_true", help="把回复复制到剪贴板")
    reply.add_argument("--paste", action="store_true", help="把回复粘贴到当前前台应用")
    reply.add_argument("--enter", action="store_true", help="粘贴后回车")
    reply.add_argument("--activate", action="store_true", help="粘贴前激活 WeChat")
    reply.set_defaults(func=cmd_reply)

    clipboard = subparsers.add_parser("clipboard", help="Generate a reply from clipboard text.")
    add_common_options(clipboard)
    clipboard.add_argument("--app", default="", help="当前聊天应用，例如 wechat / dingtalk / feishu")
    clipboard.add_argument("--paste", action="store_true", help="把回复粘贴到当前前台应用")
    clipboard.add_argument("--enter", action="store_true", help="粘贴后回车")
    clipboard.add_argument("--activate", action="store_true", help="粘贴前激活 WeChat")
    clipboard.set_defaults(func=cmd_clipboard)

    send = subparsers.add_parser("send", help="Generate a reply and send it to the selected app.")
    add_common_options(send)
    send.add_argument("--app", default="wechat", choices=["wechat", "dingtalk", "feishu"], help="目标聊天应用")
    send.add_argument("--message", required=True, help="当前需要回复的消息")
    send.add_argument("--enter", action="store_true", help="发送后回车")
    send.set_defaults(func=cmd_send)

    watch = subparsers.add_parser("watch", help="Watch a chat app and auto-reply to new messages.")
    add_common_options(watch)
    watch.add_argument("--app", default="wechat", choices=["wechat", "dingtalk", "feishu"], help="监听的聊天应用")
    watch.add_argument("--interval", type=float, default=None, help="轮询间隔秒数")
    watch.add_argument("--state-file", default="", help="状态文件路径")
    watch.add_argument("--auto-send", action="store_true", help="自动发送生成的回复")
    watch.set_defaults(func=cmd_watch)

    inspect = subparsers.add_parser("inspect", help="Inspect the active chat window snapshot.")
    inspect.add_argument("--app", default="dingtalk", choices=["wechat", "dingtalk", "feishu"], help="要检查的聊天应用")
    inspect.add_argument("--raw", action="store_true", help="打印原始 accessibility 文本")
    inspect.set_defaults(func=cmd_inspect)

    gui = subparsers.add_parser("gui", help="Open the desktop assistant window.")
    gui.set_defaults(func=cmd_gui)

    bootstrap = subparsers.add_parser("bootstrap", help="Bootstrap memory from exported chat history.")
    bootstrap.add_argument("--app", default="wechat", choices=["wechat", "dingtalk", "feishu"], help="历史来源应用")
    bootstrap.add_argument("--source", action="append", default=[], help="导出的历史文件或目录，可重复指定")
    bootstrap.add_argument("--contact", default="联系人", help="联系人或会话名称")
    bootstrap.add_argument("--chat-id", default="", help="会话 ID")
    bootstrap.add_argument("--window-title", default="", help="会话标题")
    bootstrap.set_defaults(func=cmd_bootstrap)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
