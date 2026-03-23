# WeChat Auto-Reply Assistant - Product & Engineering Spec

**Version:** v1.0  
**Date:** 2026-03-23  
**Audience:** Product, backend, desktop automation, QA

## 1. Overview

This document defines the product and engineering spec for a WeChat AI reply assistant built around a memory-first architecture, multi-model support, and auditable risk control.

The implementation target is a single-machine, single-account desktop assistant that can:

- Listen to new messages from WeChat
- Generate reply suggestions or send auto-replies
- Use short-term and long-term memory for better personalization
- Support multiple model providers
- Provide risk controls, auditing, and replayability

## 2. Background and Goals

### 2.1 Background

Traditional auto-reply systems only look at the current message. They fail to keep continuity about a person, a group, or a long-running conversation. The result is robotic and inconsistent replies.

This project aims to make replies feel more human by combining:

- Current message context
- Contact profile memory
- Conversation summaries
- Raw history retrieval
- Rule-based risk control

### 2.2 Core Goals

1. Automatically listen to WeChat conversation updates and trigger reply flow.
2. Support three reply modes:
   - Suggest reply
   - Auto reply
   - Hybrid mode
3. Support multiple model providers:
   - MiniMax
   - DeepSeek
   - Claude / Anthropic compatible
   - Custom OpenAI-compatible models
4. Build a memory system:
   - `USER.md`
   - contact cards
   - summaries
   - raw record retrieval
5. Support first-time historical backfill for selected chats.
6. Provide risk control, audit, and replay for traceability and safe shutdown.

### 2.3 Non-Goals

1. No protocol reverse-engineering or gray-market WeChat capabilities.
2. No multi-tenant SaaS platform in the MVP.
3. No automatic sending in high-risk situations without confirmation.

## 3. User Scenarios

### 3.1 Core Scenarios

- While busy, generate a high-quality draft reply and let the user send it with one click.
- Automatically reply to low-risk common questions.
- Escalate high-risk content to human confirmation.
- Personalize replies based on conversation history, contact identity, and the user's own style.

### 3.2 Pain Points

- Repetitive replies waste time.
- Tone is inconsistent across contacts.
- The assistant forgets commitments and long-term context.

## 4. System Architecture

```text
Message Ingestion
  -> Memory Engine (profiles, summaries, logs, retrieval)
  -> Policy Engine (rules, time windows, allow/deny lists)
  -> LLM Gateway (multi-model routing and fallback)
  -> Reply Generator (generation, post-processing, send)
  -> Risk & Audit (blocking, logs, replay)
  -> Console (model switches, rules, toggles, observability)
```

## 5. Repository Layout

The intended structure is:

```text
wechat-ai-assistant/
├─ README.md
├─ SPEC.md
├─ .env.example
├─ config/
│  ├─ app.yaml
│  ├─ providers.yaml
│  ├─ rules.yaml
│  └─ prompts/
│     ├─ system.md
│     ├─ reply.md
│     └─ summarize.md
├─ profiles/
│  ├─ USER.md
│  ├─ contacts/
│  └─ personas/
├─ memory/
│  ├─ summaries/
│  ├─ raw/
│  ├─ index/
│  ├─ checkpoints/
│  └─ exports/
├─ data/
│  ├─ app.db
│  └─ migrations/
├─ logs/
│  ├─ app.log
│  ├─ reply_audit.log
│  ├─ risk_events.log
│  └─ bootstrap.log
├─ src/
│  ├─ main.ts
│  ├─ ingestion/
│  ├─ memory/
│  ├─ llm/
│  ├─ reply/
│  ├─ risk/
│  ├─ api/
│  └─ utils/
├─ scripts/
│  ├─ bootstrap_history.ts
│  ├─ rebuild_summary.ts
│  ├─ reindex_embeddings.ts
│  └─ export_memory.ts
└─ tests/
   ├─ unit/
   ├─ integration/
   └─ e2e/
```

Note: the current implementation in this workspace is a Python/macOS prototype. This spec describes the target product structure and can be mapped onto the current codebase incrementally.

## 6. Memory-First Design

### 6.1 Memory Layers

1. **L0 Instant Context**: recent N messages.
2. **L1 Contact Card**: identity, relationship, tone preferences, taboo topics.
3. **L2 Conversation Summary**: daily or weekly key facts and open loops.
4. **L3 Raw History**: full conversation logs, searchable.
5. **L4 User Profile**: global constraints in `USER.md`.

### 6.2 `USER.md`

`profiles/USER.md` should include:

- Basic identity: name, role, company
- Tone preferences: concise, direct, formal level
- High-risk boundaries: cannot promise, cannot disclose
- Reply strategy: what can be auto-replied vs. must confirm

### 6.3 Contact Card

Each contact gets a markdown card recording:

- Relation type: client, friend, colleague, family
- Trust level: 1-5
- Preferred tone
- Stable facts
- Sensitive topics

### 6.4 Retrieval Strategy

Before generating a reply, the system must retrieve:

1. `USER.md`
2. Current contact card
3. Recent summary
4. Raw top-K semantically relevant history

## 7. Bootstrap / Historical Backfill

### 7.1 Supported Modes

- `all`: all chats
- `chat`: a specific group chat
- `p2p`: a specific person-to-person chat

### 7.2 Bootstrap Flow

1. Fetch historical messages in pages.
2. Normalize and clean the records.
3. Write raw logs.
4. Create chunked summaries.
5. Extract stable contact facts.
6. Write embeddings / searchable index.
7. Save checkpoint for resume.

### 7.3 Checkpoint File

`memory/checkpoints/bootstrap_state.json` should contain:

- `last_chat_id`
- `last_message_time`
- `processed_count`
- `failed_count`
- `updated_at`

## 8. Multi-Model Gateway

### 8.1 Supported Providers

- `minimax`
- `deepseek`
- `claude`
- `custom_openai_compatible`

### 8.2 Unified Interface

```ts
interface LLMProvider {
  generate(req: GenerateRequest): Promise<GenerateResponse>;
  stream?(req: GenerateRequest): AsyncIterable<GenerateChunk>;
  healthCheck(): Promise<HealthStatus>;
  normalizeError(err: unknown): LLMError;
}
```

### 8.3 Routing Strategy

1. Manual routing by chat or task.
2. Automatic routing by task complexity and risk.
3. Fallback routing on timeout or rate limit.
4. Cost-aware routing to lower-cost models when needed.

### 8.4 Response Standard

```json
{
  "text": "reply content",
  "provider": "claude",
  "model": "claude-sonnet-4-6",
  "latency_ms": 1820,
  "input_tokens": 520,
  "output_tokens": 95,
  "cost_estimate": 0.0121,
  "finish_reason": "stop"
}
```

## 9. Reply Flow

1. Listen for a new message.
2. Policy engine checks trigger conditions.
3. Load memory: user profile, contact card, summary, retrieval.
4. Assemble prompt.
5. Call the selected LLM.
6. Run risk checks.
7. Suggest or auto-send.
8. Write audit logs and metrics.

## 10. Risk Control

### 10.1 High-Risk Triggers

- Money, transfer, lending, or return promises
- Legal or medical certainty
- Sensitive personal data
- Risk-heavy phrases like “guarantee”, “definitely”, “promise”

### 10.2 Risk Actions

- High risk: block auto-send, convert to suggestion
- Medium risk: require confirmation
- Low risk: allow auto-send if policy permits

### 10.3 Circuit Breakers

- If send failures >= 3, pause automatically.
- If high-risk hits >= 5 consecutively, enter manual mode.

## 11. MVP Data Model

### `user_profile`

- `user_id` (PK)
- `name`
- `role_title`
- `speaking_style`
- `boundaries_json`
- `updated_at`

### `contact_card`

- `contact_id` (PK)
- `chat_id`
- `display_name`
- `relation_type`
- `trust_level`
- `preferred_tone`
- `facts_json`
- `updated_at`

### `message_log`

- `message_id` (PK)
- `chat_id`
- `sender_id`
- `content`
- `msg_type`
- `timestamp`
- `embedding_id` (nullable)

### `conversation_summary`

- `id` (PK)
- `chat_id`
- `period_start`
- `period_end`
- `summary_text`
- `commitments_json`
- `open_loops_json`
- `created_at`

### `reply_log`

- `id` (PK)
- `incoming_message_id`
- `provider`
- `model`
- `reply_text`
- `mode` (`suggest` / `auto` / `hybrid`)
- `risk_level`
- `sent_status`
- `latency_ms`
- `token_usage_json`
- `cost_estimate`
- `created_at`

## 12. Configuration

### 12.1 `app.yaml`

```yaml
default_mode: hybrid
context_window: 10
summary_window_days: 7
max_reply_chars: 120
timeout_ms: 12000
```

### 12.2 `providers.yaml`

Should include per-provider configuration:

- `enabled`
- `base_url`
- `api_key_env`
- `models`
- `timeout`
- `retry`

### 12.3 `rules.yaml`

Should include:

- `whitelist_chats`
- `blacklist_chats`
- `active_hours`
- `sensitive_keywords`
- `max_auto_replies_per_hour`

## 13. API Design Draft

- `POST /memory/bootstrap`
- `GET /memory/search`
- `POST /memory/summarize`
- `GET /contacts/{id}`
- `POST /reply/generate`
- `POST /reply/send`
- `POST /settings/model/switch`
- `GET /audit/reply/{id}`

## 14. Observability and Audit

### 14.1 Metrics

- Reply latency P50 / P95
- Auto-send success rate
- Risk block rate
- Model cost by provider and model
- Memory hit rate

### 14.2 Audit Logs

Each reply should preserve:

- Sanitized input summary
- Retrieved evidence IDs
- Routing reason
- Risk hit details
- Final send result

## 15. Acceptance Criteria

### Functional

- [ ] Message listening is stable
- [ ] Suggest / Auto / Hybrid modes are switchable
- [ ] Four model categories can connect
- [ ] Historical backfill can run with resume
- [ ] Memory retrieval is used effectively in replies

### Quality

- [ ] Reply acceptance rate > 80%
- [ ] Historical fact citation accuracy > 85%
- [ ] High-risk auto-send errors = 0

### Performance

- [ ] P50 end-to-end reply latency < 5s
- [ ] 8-hour continuous run without crash

## 16. Next Iterations

- Multi-role modeling for group chats
- Voice message transcription and reply
- Task / reminder extraction
- Memory lifecycle management
- Personalized style learning from feedback

## 17. Current Workspace Alignment

The current prototype in this repo already maps to part of the spec:

- Provider layer: DeepSeek, MiniMax, Anthropic-compatible, OpenAI-compatible
- Desktop layer: macOS WeChat / DingTalk / Feishu adapter
- Reply flow: `reply`, `send`, `watch`
- Memory layer: lightweight local knowledge retrieval
- Risk layer: initial work-mode rules and whitelist logic

The next step is to turn this spec into a full module layout and data model under the current Python workspace.

