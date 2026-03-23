# Weme Assistant

一个面向 macOS 的桌面聊天助手原型。

它把三件事拆开：

1. 大模型接入
2. 知识库检索
3. 桌面聊天软件自动发送和监听

当前代码支持：

- DeepSeek
- MiniMax
- OpenAI 兼容接口
- Anthropic 兼容接口
- 微信
- 钉钉
- 飞书

桌面应用已经可以通过 `pywebview` 启动，并且可以打包成 macOS `.app`。

工作区默认包含这些目录：

- `config/`：应用、模型、规则、提示词
- `profiles/`：`USER.md`、联系人名片、默认 persona
- `memory/`：原始记录、摘要、回灌 checkpoint
- `logs/`：回复审计、风险事件、运行日志

## 快速开始

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[openai,mac,bundle]"
```

## 配置模型

### DeepSeek

```bash
export WEME_PROVIDER=deepseek
export DEEPSEEK_API_KEY=你的key
export WEME_MODEL=deepseek-chat
```

### MiniMax

```bash
export WEME_PROVIDER=minimax
export MINIMAX_API_KEY=你的key
export WEME_MODEL=MiniMax-M2.5
```

### OpenAI 兼容接口

```bash
export WEME_PROVIDER=openai-compatible
export WEME_API_KEY=你的key
export WEME_BASE_URL=https://你的兼容接口地址
export WEME_MODEL=你的模型名
```

### Anthropic 兼容接口

```bash
export WEME_PROVIDER=anthropic
export ANTHROPIC_API_KEY=你的key
export ANTHROPIC_BASE_URL=https://api.anthropic.com/v1
export WEME_MODEL=claude-sonnet-4-20250514
```

## 用法

### 1. 生成回复

```bash
weme reply --contact "陈abc" --message "今天有空吗？"
```

### 1.1 打开桌面应用

```bash
weme gui
```

### 2. 直接发送到聊天软件

```bash
weme send --app wechat --message "今天有空吗？" --enter
```

支持的 `--app`：

- `wechat`
- `dingtalk`
- `feishu`

钉钉是当前最优先打磨的工作场景，建议先从下面这条链路开始试：

```bash
weme watch --app dingtalk --auto-send --dingtalk-work-mode --dingtalk-whitelist "张三" --interval 1.5
```

如果要帮我继续把钉钉 UI 适配得更准，先跑：

```bash
weme inspect --app dingtalk --raw
```

### 3. 监听新消息并自动回复

```bash
weme watch --app wechat --auto-send --interval 1.5
```

你也可以先不自动发送，只生成回复：

```bash
weme watch --app dingtalk --interval 1.5
```

### 4. 从历史记录回灌记忆

把导出的聊天记录放到一个目录里，然后执行：

```bash
weme bootstrap --app wechat --source ./exports --contact "陈abc" --chat-id "chat_oc_xxx"
```

支持输入：

- `.jsonl`，每行一个消息对象
- `.txt` / `.md`，默认按行解析为消息

## 知识库

把你的资料放到一个目录里，然后传给 `--kb`，或者设置环境变量 `WEME_KB_PATHS`。

```bash
weme watch --app feishu --auto-send --kb ./kb
```

支持的文件类型：

- `.md`
- `.markdown`
- `.txt`
- `.rst`

## macOS 权限

自动发送和监听需要：

- 开启“辅助功能”权限
- 允许脚本控制聊天软件
- 如果你是通过 GUI 使用，第一次启动时系统可能要求授权 webview / 辅助功能

如果 `osascript` 或 `pyautogui` 被系统拦截，先去系统设置里放行。

## 实现说明

- 大模型调用走 OpenAI Python SDK
- DeepSeek 通过 OpenAI 兼容接口接入，官方 base URL 是 `https://api.deepseek.com`
- MiniMax 通过 OpenAI 兼容接口接入，官方示例使用 `OPENAI_BASE_URL=https://api.minimax.io/v1`
- Anthropic 通过 Messages API 兼容格式接入
- 聊天软件发送走剪贴板 + 粘贴 + 回车
- 监听走 macOS Accessibility 的轮询读取
- 知识库走本地文件检索，先做轻量可用版本
- 钉钉工作模式支持白名单联系人，默认只对命中的会话自动发送
- 可以先用 `weme inspect` 查看当前窗口抽取结果，再继续收紧规则
- 首次运行会自动生成工作区模板文件，包括 `config/`、`profiles/`、`memory/`

## 打包成 .app

如果你想把当前代码打成 macOS 应用程序，直接运行：

```bash
python3 scripts/build_macos_app.py
```

生成结果在：

```bash
dist/Weme Assistant.app
```

双击这个 `.app` 就能打开桌面界面。

官方文档：

- DeepSeek: https://api-docs.deepseek.com/
- MiniMax: https://platform.minimax.io/docs/api-reference/text-openai-api
- Anthropic: https://docs.anthropic.com/

## 注意

macOS 上三款聊天软件的 UI 结构不完全一致，所以“监听”是最佳努力实现。最稳的使用方式是先打开目标会话窗口，再运行 `watch`。

如果你要继续往 spec 里的“记忆优先”方向推进，下一步最值得补的是：

1. 给 `bootstrap` 加联系人事实提取和日/周摘要切分
2. 把 `config/prompts/*.md` 真正接入到 prompt 组装流程
3. 给 `rules.yaml` 加更细的黑白名单和时段策略
