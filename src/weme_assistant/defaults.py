from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .workspace import WorkspacePaths


DEFAULT_APP_YAML = """{
  "provider": "mock",
  "default_mode": "hybrid",
  "context_window": 10,
  "summary_window_days": 7,
  "max_reply_chars": 120,
  "timeout_ms": 12000
}
"""

DEFAULT_PROVIDERS_YAML = """{
  "providers": {
    "mock": {
      "enabled": true,
      "models": ["mock"],
      "timeout_ms": 3000,
      "retry": 0
    },
    "deepseek": {
      "enabled": true,
      "base_url": "https://api.deepseek.com",
      "api_key_env": "DEEPSEEK_API_KEY",
      "models": ["deepseek-chat", "deepseek-reasoner"],
      "timeout_ms": 12000,
      "retry": 2
    },
    "minimax": {
      "enabled": true,
      "base_url": "https://api.minimax.io/v1",
      "api_key_env": "MINIMAX_API_KEY",
      "models": ["MiniMax-M2.5", "MiniMax-M1"],
      "timeout_ms": 12000,
      "retry": 2
    },
    "anthropic": {
      "enabled": true,
      "base_url": "https://api.anthropic.com/v1",
      "api_key_env": "ANTHROPIC_API_KEY",
      "models": ["claude-sonnet-4-20250514", "claude-haiku-4-20250514"],
      "timeout_ms": 12000,
      "retry": 2
    },
    "anthropic-compatible": {
      "enabled": true,
      "base_url": "https://api.anthropic.com/v1",
      "api_key_env": "ANTHROPIC_API_KEY",
      "models": ["claude-sonnet-4-20250514"],
      "timeout_ms": 12000,
      "retry": 2
    },
    "openai-compatible": {
      "enabled": true,
      "api_key_env": "OPENAI_API_KEY",
      "models": ["gpt-5"],
      "timeout_ms": 12000,
      "retry": 2
    },
    "custom_openai_compatible": {
      "enabled": true,
      "api_key_env": "OPENAI_API_KEY",
      "models": ["gpt-5"],
      "timeout_ms": 12000,
      "retry": 2
    }
  }
}
"""

DEFAULT_RULES_YAML = """{
  "whitelist_chats": [],
  "blacklist_chats": [],
  "active_hours": {
    "start": "08:00",
    "end": "23:30"
  },
  "sensitive_keywords": [
    "转账",
    "借钱",
    "合同",
    "承诺",
    "身份证",
    "银行卡",
    "手机号",
    "法律",
    "医疗"
  ],
  "max_auto_replies_per_hour": 30
}
"""

DEFAULT_SYSTEM_PROMPT = """你是一个桌面聊天助手，目标是基于上下文生成自然、简洁、像真人的回复。

要求：
- 只输出最终回复正文。
- 不要解释，不要分析，不要输出多余前缀。
- 不要编造不存在的事实。
- 风险内容必须降低为建议回复或人工确认。
"""

DEFAULT_REPLY_PROMPT = """输入：
- 联系人画像
- 会话摘要
- 原始聊天记录
- 当前消息

输出：
- 一条可直接发送的回复
- 尽量短
- 语气贴近主人风格
"""

DEFAULT_SUMMARIZE_PROMPT = """请把最近一段会话总结成可复用的记忆：

- 当前人物关系
- 已确认事实
- 待办/未完成事项
- 需要记住的语气偏好
- 需要回避的话题
"""

DEFAULT_USER_PROFILE = """# USER

- name: 未配置
- role: 未配置
- company: 未配置
- speaking_style: 简洁、直接、自然
- boundaries:
  - 不承诺无法兑现的事情
  - 不泄露敏感隐私
  - 高风险内容必须人工确认
"""

DEFAULT_DEFAULT_PERSONA = """# Default Persona

- tone: 自然、简洁、像真人
- relationship: 朋友
- language: 中文
- style_notes:
  - 先回应对方的重点
  - 语气尽量轻
  - 不要过度解释
- avoid:
  - 过度油腻
  - 长篇大论
  - 像机器
"""

DEFAULT_SAMPLE_CONTACT = """# sample_contact

- relation_type: 同事
- trust_level: 3
- preferred_tone: 专业、简洁
- stable_facts:
  - 用于测试联系人名片加载
- sensitive_topics:
  - 金额
  - 承诺
  - 法务
"""

DEFAULT_BOOTSTRAP_STATE = """{
  "last_chat_id": "",
  "last_message_time": "",
  "processed_count": 0,
  "failed_count": 0,
  "updated_at": ""
}
"""

DEFAULT_FILES: dict[str, str] = {
    "config/app.yaml": DEFAULT_APP_YAML,
    "config/providers.yaml": DEFAULT_PROVIDERS_YAML,
    "config/rules.yaml": DEFAULT_RULES_YAML,
    "config/prompts/system.md": DEFAULT_SYSTEM_PROMPT,
    "config/prompts/reply.md": DEFAULT_REPLY_PROMPT,
    "config/prompts/summarize.md": DEFAULT_SUMMARIZE_PROMPT,
    "profiles/USER.md": DEFAULT_USER_PROFILE,
    "profiles/personas/default_persona.md": DEFAULT_DEFAULT_PERSONA,
    "profiles/contacts/sample_contact.md": DEFAULT_SAMPLE_CONTACT,
    "memory/checkpoints/bootstrap_state.json": DEFAULT_BOOTSTRAP_STATE,
}


def materialize_workspace_defaults(workspace: WorkspacePaths) -> None:
    for relative_path, content in DEFAULT_FILES.items():
        path = workspace.root / relative_path
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
