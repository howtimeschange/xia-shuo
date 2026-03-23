from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol

from .clipboard import write_clipboard_text
from .mac_automation import accessibility_dump, activate_application
from .types import AppKind, AppSnapshot


class ChatAppAdapter(Protocol):
    app_key: str
    app_names: tuple[str, ...]

    def activate(self) -> None: ...
    def send_text(self, text: str, press_enter: bool = True) -> None: ...
    def read_snapshot(self) -> AppSnapshot: ...


COMMON_SHORT_REPLIES = {
    "嗯",
    "嗯嗯",
    "好",
    "好的",
    "行",
    "可以",
    "收到",
    "OK",
    "ok",
    "在",
    "是",
    "是的",
    "对",
}

TIME_LIKE_RE = re.compile(
    r"^(?:"
    r"\d{1,2}:\d{2}"
    r"|(?:\d{4}[-/年]\d{1,2}[-/月]\d{1,2}(?:日)?)"
    r"|(?:今天|昨天|前天|周一|周二|周三|周四|周五|周六|周日|星期一|星期二|星期三|星期四|星期五|星期六|星期日)"
    r")$"
)
SENDER_PREFIX_RE = re.compile(r"^[^:：\n]{1,16}[:：]\s*(.+)$")
MATCH_NORMALIZE_RE = re.compile(r"[^\w\u4e00-\u9fff]+", re.UNICODE)
UNREAD_RE = re.compile(r"^\d+\s*人未读$")
APP_SUFFIX_RE = re.compile(r"^(?:归属于|本群可查看/下载|添加到)\b")

COMPOSER_HINTS = (
    "请输入消息",
    "发送 /",
    "⌘↩︎",
    "按 Enter 发送",
    "按回车发送",
    "发送",
    "换行",
)


def _looks_like_chat_text(line: str) -> bool:
    if not line or len(line) < 1:
        return False
    if line in COMMON_SHORT_REPLIES:
        return True
    if len(line) >= 8:
        return True
    if any(mark in line for mark in ("。", "！", "？", "…", ":", "：", "；", "、")):
        return True
    if re.search(r"\d", line) and len(line) >= 4:
        return True
    if re.search(r"[A-Za-z]", line) and len(line) >= 4:
        return True
    return False


def _normalize_chat_line(line: str) -> str:
    stripped = line.strip()
    if not stripped:
        return ""
    if TIME_LIKE_RE.match(stripped):
        return ""
    match = SENDER_PREFIX_RE.match(stripped)
    if match:
        stripped = match.group(1).strip()
    stripped = re.sub(r"\s+", " ", stripped)
    return stripped


def _normalize_for_match(value: str) -> str:
    return MATCH_NORMALIZE_RE.sub("", value).lower()


def _line_matches_target(line: str, target: str) -> bool:
    left = _normalize_for_match(line)
    right = _normalize_for_match(target)
    if not left or not right:
        return False
    return left in right or right in left


def _clean_message_lines(
    raw_text: str,
    *,
    noisy_exact: set[str],
    noisy_contains: tuple[str, ...],
    tail_limit: int | None = None,
) -> tuple[str, ...]:
    source_lines = raw_text.splitlines()
    if tail_limit and len(source_lines) > tail_limit:
        source_lines = source_lines[-tail_limit:]
    lines: list[str] = []
    seen: set[str] = set()
    for raw_line in source_lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("WINDOW_TITLE:"):
            continue
        if line in noisy_exact:
            continue
        if any(fragment in line for fragment in noisy_contains):
            continue
        if any(fragment in line for fragment in COMPOSER_HINTS):
            continue
        if UNREAD_RE.match(line):
            continue
        if APP_SUFFIX_RE.match(line):
            continue
        line = _normalize_chat_line(line)
        if not line:
            continue
        if len(line) == 1:
            continue
        if line in seen:
            continue
        if not _looks_like_chat_text(line):
            continue
        seen.add(line)
        lines.append(line)
    return tuple(lines)


def _extract_window_title(raw_text: str, fallback: str) -> str:
    for line in raw_text.splitlines():
        if line.startswith("WINDOW_TITLE:"):
            return line.split("WINDOW_TITLE:", 1)[1].strip() or fallback
    return fallback


def _guess_short_title(lines: tuple[str, ...], fallback: str) -> str:
    for line in lines[:20]:
        candidate = line.strip()
        if not candidate:
            continue
        if candidate == fallback:
            continue
        if len(candidate) > 24:
            continue
        if any(ch in candidate for ch in ("。", "！", "？", ":", "：", "，", ",", ";", "；")):
            continue
        if re.search(r"\d", candidate):
            continue
        if candidate in COMMON_SHORT_REPLIES:
            continue
        return candidate
    return fallback


@dataclass(frozen=True)
class MacChatAppAdapter:
    app_key: str
    app_names: tuple[str, ...]
    noisy_exact: frozenset[str] = frozenset(
        {
            "发送",
            "搜索",
            "文件",
            "图片",
            "表情",
            "更多",
            "聊天信息",
            "消息",
            "联系人",
            "聊天",
            "会话",
        }
    )
    noisy_contains: tuple[str, ...] = ()
    tail_limit: int | None = 120

    def activate(self) -> None:
        last_error: Exception | None = None
        for app_name in self.app_names:
            try:
                activate_application(app_name)
                return
            except Exception as exc:  # pragma: no cover - depends on local mac setup
                last_error = exc
        if last_error:
            raise last_error

    def send_text(self, text: str, press_enter: bool = True) -> None:
        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError(
                "pyautogui is required for desktop sending. Install with `pip install -e \".[mac]\"`."
            ) from exc

        self.activate()
        write_clipboard_text(text)
        pyautogui.hotkey("command", "v")
        if press_enter:
            pyautogui.press("enter")

    def _focus_raw_lines(self, raw_lines: list[str], window_title: str) -> list[str]:
        if self.tail_limit and len(raw_lines) > self.tail_limit:
            return raw_lines[-self.tail_limit :]
        return raw_lines

    def _is_composer_hint(self, line: str) -> bool:
        return any(fragment in line for fragment in COMPOSER_HINTS)

    def pick_latest_message(self, snapshot: AppSnapshot) -> str:
        candidates = list(snapshot.message_lines)
        if not candidates and snapshot.raw_text:
            candidates = [
                _normalize_chat_line(line)
                for line in snapshot.raw_text.splitlines()
                if line.strip()
            ]
        normalized_window_title = _normalize_for_match(snapshot.window_title)
        normalized_app_name = _normalize_for_match(self.app_names[0])

        for raw_line in reversed(candidates):
            line = _normalize_chat_line(raw_line)
            if not line:
                continue
            if self._is_composer_hint(line):
                continue
            if UNREAD_RE.match(line):
                continue
            if APP_SUFFIX_RE.match(line):
                continue
            if normalized_window_title and _normalize_for_match(line) == normalized_window_title:
                continue
            if normalized_app_name and _normalize_for_match(line) == normalized_app_name:
                continue
            if not _looks_like_chat_text(line):
                continue
            return line
        return ""

    def read_snapshot(self) -> AppSnapshot:
        last_raw = ""
        for app_name in self.app_names:
            raw_text = accessibility_dump(app_name)
            if raw_text:
                last_raw = raw_text
                break
        if not last_raw:
            return AppSnapshot(app_name=self.app_names[0], window_title="", raw_text="", message_lines=())
        window_title = _extract_window_title(last_raw, fallback=self.app_names[0])
        focused_raw_lines = self._focus_raw_lines(last_raw.splitlines(), window_title)
        message_lines = _clean_message_lines(
            "\n".join(focused_raw_lines),
            noisy_exact=set(self.noisy_exact),
            noisy_contains=self.noisy_contains,
            tail_limit=self.tail_limit,
        )
        if window_title and window_title not in self.app_names:
            message_lines = tuple(
                line for line in message_lines if _normalize_for_match(line) != _normalize_for_match(window_title)
            )
        if window_title in self.app_names or window_title == self.app_names[0]:
            window_title = _guess_short_title(message_lines, fallback=window_title)
        return AppSnapshot(
            app_name=self.app_names[0],
            window_title=window_title,
            raw_text=last_raw,
            message_lines=message_lines,
        )


class WeChatAdapter(MacChatAppAdapter):
    def __init__(self) -> None:
        super().__init__(
            app_key="wechat",
            app_names=("WeChat",),
            noisy_contains=("微信", "通讯录", "收藏", "朋友圈", "视频号", "文件传输助手"),
            tail_limit=120,
        )


class DingTalkAdapter(MacChatAppAdapter):
    def __init__(self) -> None:
        super().__init__(
            app_key="dingtalk",
            app_names=("DingTalk", "钉钉"),
            noisy_exact=frozenset(
                {
                    "发送",
                    "搜索",
                    "文件",
                    "图片",
                    "表情",
                    "更多",
                    "聊天信息",
                    "消息",
                    "联系人",
                    "聊天",
                    "会话",
                    "工作台",
                    "待办",
                    "日历",
                    "文档",
                    "钉盘",
                    "会议",
                    "通讯录",
                    "DING",
                    "DING一下",
                    "打卡",
                    "审批",
                    "智能问答",
                    "公告",
                    "邮箱",
                    "视频会议",
                    "群直播",
                    "应用",
                    "发现",
                    "首页",
                    "协作",
                    "群聊",
                    "单聊",
                }
            ),
            noisy_contains=("钉钉", "工作台", "待办", "通讯录", "日历", "文档", "钉盘", "审批"),
            tail_limit=220,
        )

    def _focus_raw_lines(self, raw_lines: list[str], window_title: str) -> list[str]:
        if not raw_lines:
            return raw_lines

        start_index = 0
        if window_title:
            matches = [idx for idx, line in enumerate(raw_lines) if _line_matches_target(line, window_title)]
            if matches:
                start_index = matches[-1]

        composer_markers = ("请输入消息", "正文", "按 Enter 发送", "发送")
        end_index = len(raw_lines)
        for idx in range(start_index + 1, len(raw_lines)):
            if any(marker in raw_lines[idx] for marker in composer_markers):
                end_index = idx + 1
                break

        region = raw_lines[start_index:end_index]
        if self.tail_limit and len(region) > self.tail_limit:
            region = region[-self.tail_limit :]
        return region


class FeishuAdapter(MacChatAppAdapter):
    def __init__(self) -> None:
        super().__init__(
            app_key="feishu",
            app_names=("Feishu", "Lark", "飞书"),
            noisy_contains=("飞书", "日历", "文档", "群组", "工作台", "会议", "任务"),
            tail_limit=140,
        )


APP_ADAPTERS: dict[AppKind, type[MacChatAppAdapter]] = {
    "wechat": WeChatAdapter,
    "dingtalk": DingTalkAdapter,
    "feishu": FeishuAdapter,
}


def get_app_adapter(app_key: AppKind) -> MacChatAppAdapter:
    try:
        return APP_ADAPTERS[app_key]()
    except KeyError as exc:
        raise ValueError(f"Unsupported app: {app_key}") from exc
