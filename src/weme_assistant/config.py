from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .types import ReplyProfile
from .defaults import materialize_workspace_defaults
from .workspace import WorkspacePaths, resolve_workspace_root


def _normalize_provider_name(provider: str) -> str:
    normalized = provider.strip().lower()
    aliases = {
        "openai_compatible": "openai-compatible",
        "custom_openai_compatible": "openai-compatible",
        "anthropic_compatible": "anthropic-compatible",
        "claude": "anthropic",
    }
    return aliases.get(normalized, normalized)


@dataclass(frozen=True)
class AssistantConfig:
    workspace_root: Path = field(default_factory=resolve_workspace_root)
    provider: str = "mock"
    model: str = "gpt-5"
    api_key: str | None = None
    base_url: str | None = None
    temperature: float = 0.4
    default_mode: str = "hybrid"
    context_window: int = 12
    summary_window_days: int = 7
    max_reply_chars: int = 120
    timeout_ms: int = 12000
    profile: ReplyProfile = field(default_factory=ReplyProfile)
    kb_paths: tuple[Path, ...] = field(default_factory=tuple)
    poll_interval: float = 1.5
    history_window: int = 12
    dingtalk_work_mode: bool = False
    dingtalk_whitelist: tuple[str, ...] = field(default_factory=tuple)
    whitelist_chats: tuple[str, ...] = field(default_factory=tuple)
    blacklist_chats: tuple[str, ...] = field(default_factory=tuple)
    active_hours_start: str = "08:00"
    active_hours_end: str = "23:30"
    sensitive_keywords: tuple[str, ...] = field(default_factory=tuple)
    max_auto_replies_per_hour: int = 30


def _load_json_file(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _split_csv_paths(value: str | None) -> tuple[Path, ...]:
    if not value:
        return ()
    paths: list[Path] = []
    for raw in value.split(","):
        raw = raw.strip()
        if raw:
            paths.append(Path(raw).expanduser())
    return tuple(paths)


def _split_csv_text(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    items: list[str] = []
    for raw in value.split(","):
        raw = raw.strip()
        if raw:
            items.append(raw)
    return tuple(items)


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    value = value.strip().lower()
    if value in {"1", "true", "yes", "y", "on"}:
        return True
    if value in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _default_model(provider: str) -> str:
    provider = _normalize_provider_name(provider)
    return {
        "deepseek": "deepseek-chat",
        "minimax": "MiniMax-M2.5",
        "anthropic": "claude-sonnet-4-20250514",
        "anthropic-compatible": "claude-sonnet-4-20250514",
        "openai": "gpt-5",
        "openai-compatible": "gpt-5",
        "mock": "mock",
    }.get(provider, "gpt-5")


def _default_base_url(provider: str) -> str | None:
    provider = _normalize_provider_name(provider)
    return {
        "deepseek": "https://api.deepseek.com",
        "minimax": "https://api.minimax.io/v1",
        "anthropic": "https://api.anthropic.com/v1",
        "anthropic-compatible": "https://api.anthropic.com/v1",
    }.get(provider)


def _resolve_api_key(provider: str) -> str | None:
    provider = _normalize_provider_name(provider)
    if provider == "deepseek":
        return os.getenv("DEEPSEEK_API_KEY") or os.getenv("WEME_API_KEY")
    if provider == "minimax":
        return os.getenv("MINIMAX_API_KEY") or os.getenv("WEME_API_KEY")
    if provider in {"anthropic", "anthropic-compatible"}:
        return os.getenv("ANTHROPIC_API_KEY") or os.getenv("WEME_API_KEY")
    if provider in {"openai", "openai-compatible"}:
        return os.getenv("OPENAI_API_KEY") or os.getenv("WEME_API_KEY")
    return os.getenv("WEME_API_KEY")


def _resolve_base_url(provider: str) -> str | None:
    provider = _normalize_provider_name(provider)
    if provider in {"anthropic", "anthropic-compatible"}:
        env_value = os.getenv("ANTHROPIC_BASE_URL") or os.getenv("WEME_BASE_URL")
    elif provider in {"openai", "openai-compatible", "deepseek", "minimax"}:
        env_value = os.getenv("WEME_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    else:
        env_value = os.getenv("WEME_BASE_URL")
    if env_value:
        return env_value.strip() or None
    return _default_base_url(provider)


def load_config() -> AssistantConfig:
    workspace_root = resolve_workspace_root()
    workspace = WorkspacePaths(root=workspace_root)
    workspace.ensure()
    materialize_workspace_defaults(workspace)

    app_config = _load_json_file(workspace.config_dir / "app.yaml")
    providers_config = _load_json_file(workspace.config_dir / "providers.yaml")
    rules_config = _load_json_file(workspace.config_dir / "rules.yaml")
    provider = _normalize_provider_name(
        os.getenv("WEME_PROVIDER", str(app_config.get("provider", "mock")))
    )
    provider_map = providers_config.get("providers", {})
    provider_settings = provider_map.get(provider, {}) if isinstance(provider_map, dict) else {}
    if not isinstance(provider_settings, dict):
        provider_settings = {}
    default_models = provider_settings.get("models", [])
    provider_default_model = str(default_models[0]) if isinstance(default_models, list) and default_models else _default_model(provider)
    model = os.getenv("WEME_MODEL", provider_default_model).strip()
    tone = os.getenv("WEME_TONE", "自然、简洁、像真人")
    relationship = os.getenv("WEME_RELATIONSHIP", "朋友")
    language = os.getenv("WEME_LANGUAGE", "中文")
    temperature = float(os.getenv("WEME_TEMPERATURE", "0.4"))
    kb_paths = _split_csv_paths(os.getenv("WEME_KB_PATHS"))
    poll_interval = float(os.getenv("WEME_POLL_INTERVAL", "1.5"))
    context_window = int(app_config.get("context_window", 12))
    history_window = int(os.getenv("WEME_HISTORY_WINDOW", str(context_window)))
    summary_window_days = int(app_config.get("summary_window_days", 7))
    dingtalk_work_mode = _parse_bool(os.getenv("WEME_DINGTALK_WORK_MODE"), default=False)
    dingtalk_whitelist = _split_csv_text(os.getenv("WEME_DINGTALK_WHITELIST"))
    default_mode = str(app_config.get("default_mode", "hybrid"))
    max_reply_chars = int(app_config.get("max_reply_chars", 120))
    timeout_ms = int(app_config.get("timeout_ms", 12000))
    whitelist_chats = tuple(str(item) for item in rules_config.get("whitelist_chats", []) if str(item).strip())
    blacklist_chats = tuple(str(item) for item in rules_config.get("blacklist_chats", []) if str(item).strip())
    active_hours = rules_config.get("active_hours", {})
    active_hours_start = str(active_hours.get("start", "08:00")) if isinstance(active_hours, dict) else "08:00"
    active_hours_end = str(active_hours.get("end", "23:30")) if isinstance(active_hours, dict) else "23:30"
    sensitive_keywords = tuple(
        str(item) for item in rules_config.get("sensitive_keywords", []) if str(item).strip()
    )
    max_auto_replies_per_hour = int(rules_config.get("max_auto_replies_per_hour", 30))
    provider_base_url = provider_settings.get("base_url")
    if isinstance(provider_base_url, str):
        provider_base_url = provider_base_url.strip() or None
    else:
        provider_base_url = None

    api_key_env = str(provider_settings.get("api_key_env", "")).strip()
    provider_api_key = os.getenv(api_key_env) if api_key_env else None

    return AssistantConfig(
        workspace_root=workspace_root,
        provider=provider,
        model=model,
        api_key=provider_api_key or _resolve_api_key(provider),
        base_url=provider_base_url or _resolve_base_url(provider),
        temperature=temperature,
        default_mode=default_mode,
        context_window=context_window,
        summary_window_days=summary_window_days,
        max_reply_chars=max_reply_chars,
        timeout_ms=timeout_ms,
        profile=ReplyProfile(
            tone=tone,
            relationship=relationship,
            language=language,
        ),
        kb_paths=kb_paths,
        poll_interval=poll_interval,
        history_window=history_window,
        dingtalk_work_mode=dingtalk_work_mode,
        dingtalk_whitelist=dingtalk_whitelist,
        whitelist_chats=whitelist_chats,
        blacklist_chats=blacklist_chats,
        active_hours_start=active_hours_start,
        active_hours_end=active_hours_end,
        sensitive_keywords=sensitive_keywords,
        max_auto_replies_per_hour=max_auto_replies_per_hour,
    )


def resolve_provider_config(config: AssistantConfig, provider: str | None) -> AssistantConfig:
    if not provider:
        return config

    provider = _normalize_provider_name(provider)
    if provider == config.provider:
        return config

    model = os.getenv("WEME_MODEL", _default_model(provider)).strip()
    api_key = _resolve_api_key(provider)
    base_url = _resolve_base_url(provider)
    return AssistantConfig(
        workspace_root=config.workspace_root,
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=config.temperature,
        default_mode=config.default_mode,
        context_window=config.context_window,
        summary_window_days=config.summary_window_days,
        max_reply_chars=config.max_reply_chars,
        timeout_ms=config.timeout_ms,
        profile=config.profile,
        kb_paths=config.kb_paths,
        poll_interval=config.poll_interval,
        history_window=config.history_window,
        dingtalk_work_mode=config.dingtalk_work_mode,
        dingtalk_whitelist=config.dingtalk_whitelist,
        whitelist_chats=config.whitelist_chats,
        blacklist_chats=config.blacklist_chats,
        active_hours_start=config.active_hours_start,
        active_hours_end=config.active_hours_end,
        sensitive_keywords=config.sensitive_keywords,
        max_auto_replies_per_hour=config.max_auto_replies_per_hour,
    )
