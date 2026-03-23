# 🦐 虾说 (Xia Shuo)

<p align="center">
  <img src="https://img.shields.io/badge/macOS-14%2B-blue?logo=apple&style=flat-square" alt="macOS 14+">
  <img src="https://img.shields.io/badge/Python-3.10%2B-yellow?logo=python&style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License: MIT">
  <img src="https://img.shields.io/badge/Platform-macOS-lightgrey?logo=apple&style=flat-square" alt="Platform: macOS">
</p>

<p align="center">
  <b>AI 智能聊天助手 - 让每一次对话都有记忆</b>
</p>

虾说是一款面向 macOS 的桌面 AI 聊天助手，支持微信、钉钉、飞书的智能自动回复。它不只是简单的自动回复工具，而是拥有**长期记忆**的 AI 伙伴，能记住你和每个联系人的聊天历史、个人偏好，让回复更自然、更懂你。

---

## ✨ 核心特性

| 特性 | 说明 |
|------|------|
| 🤖 **多模型支持** | DeepSeek、MiniMax、Claude、OpenAI 兼容接口 |
| 💬 **多平台覆盖** | 微信、钉钉、飞书一键接入 |
| 🧠 **长期记忆** | 联系人画像、对话摘要、历史检索 |
| 🛡️ **风险控制** | 敏感词过滤、黑白名单、审计日志 |
| 🎯 **三种模式** | 建议回复、自动回复、混合模式 |
| 🖥️ **桌面应用** | 现代化 GUI，支持打包为 macOS App |

---

## 🚀 快速开始

### 环境要求

- macOS 14+ (Apple Silicon / Intel)
- Python 3.10+
- 微信 / 钉钉 / 飞书 macOS 客户端

### 安装步骤

```bash
# 1. 克隆仓库
git clone https://github.com/howtimeschange/xia-shuo.git
cd xia-shuo

# 2. 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 3. 安装依赖
pip install -e ".[openai,mac,bundle]"
```

### macOS 权限设置

首次使用需要授权：

1. **辅助功能权限**: 系统设置 → 隐私与安全性 → 辅助功能 → 添加「终端」或「虾说」
2. **屏幕录制权限**（如需监听消息）: 系统设置 → 隐私与安全性 → 屏幕录制

---

## 🔧 配置模型

### DeepSeek

```bash
export WEME_PROVIDER=deepseek
export DEEPSEEK_API_KEY=sk-你的API密钥
export WEME_MODEL=deepseek-chat
```

### MiniMax

```bash
export WEME_PROVIDER=minimax
export MINIMAX_API_KEY=sk-你的API密钥
export WEME_MODEL=MiniMax-M2.5
```

### Claude (Anthropic)

```bash
export WEME_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-你的API密钥
export WEME_MODEL=claude-sonnet-4-20250514
```

### OpenAI 兼容接口

```bash
export WEME_PROVIDER=openai-compatible
export WEME_API_KEY=你的API密钥
export WEME_BASE_URL=https://你的兼容接口地址
export WEME_MODEL=gpt-4
```

---

## 📖 使用指南

### 1. 启动桌面应用

```bash
weme gui
```

或直接运行打包好的 App：

```bash
open "dist/Weme Assistant.app"
```

### 2. 生成智能回复

```bash
weme reply --contact "张三" --message "今天有空吗？"
```

### 3. 监听并自动回复

**微信模式：**
```bash
weme watch --app wechat --auto-send --interval 1.5
```

**钉钉工作模式：**（推荐，支持白名单）
```bash
weme watch --app dingtalk \
  --auto-send \
  --dingtalk-work-mode \
  --dingtalk-whitelist "张三,李四" \
  --interval 1.5
```

**飞书模式：**
```bash
weme watch --app feishu --auto-send --interval 1.5
```

### 4. 历史记录导入

将聊天记录导出为 `.jsonl`、`.txt` 或 `.md` 格式，放入目录后执行：

```bash
weme bootstrap --app wechat \
  --source ./exports \
  --contact "张三" \
  --chat-id "chat_oc_xxx"
```

### 5. 调试窗口信息

```bash
weme inspect --app dingtalk --raw
```

---

## 🧠 记忆系统

虾说的核心竞争力是**记忆优先架构**：

### 三级记忆

| 层级 | 存储位置 | 用途 |
|------|----------|------|
| **用户画像** | `profiles/USER.md` | 你的身份、风格、偏好 |
| **联系人卡片** | `profiles/contacts/*.md` | 每个联系人的背景信息 |
| **对话摘要** | `memory/summaries/` | 近期对话要点 |
| **原始记录** | `memory/raw/` | 完整聊天历史 |

### 知识库

将文档放入知识库目录，AI 回复时会参考：

```bash
weme watch --app wechat --auto-send --kb ./kb
```

支持格式：`.md`、`.txt`、`.rst`

---

## 🛡️ 风险控制

配置文件：`config/rules.yaml`

- **敏感词过滤**: 自动阻断高风险内容
- **黑白名单**: 只回复指定联系人
- **时段控制**: 工作时间外自动暂停
- **审计日志**: 完整记录每次回复

---

## 📦 打包 macOS App

```bash
python3 scripts/build_macos_app.py
```

输出位置：`dist/Weme Assistant.app`

双击即可运行，无需命令行。

---

## 📁 项目结构

```
xia-shuo/
├── src/weme_assistant/      # 核心代码
│   ├── gui.py              # 桌面界面
│   ├── daemon.py           # 守护进程
│   ├── memory_engine.py    # 记忆系统
│   └── providers/          # 模型适配器
├── config/                  # 配置目录
│   ├── app.yaml            # 应用配置
│   ├── providers.yaml      # 模型配置
│   ├── rules.yaml          # 规则配置
│   └── prompts/            # 提示词模板
├── profiles/                # 用户画像
├── memory/                  # 记忆数据
├── tests/                   # 单元测试
└── scripts/                 # 工具脚本
```

---

## 🔗 相关链接

- DeepSeek API: https://api-docs.deepseek.com/
- MiniMax 文档: https://platform.minimax.io/docs
- Anthropic 文档: https://docs.anthropic.com/

---

## 📝 许可证

MIT License © 2024 虾说团队

---

<p align="center">
  <b>让 AI 记住每一次对话，让沟通更有温度 ❤️</b>
</p>
