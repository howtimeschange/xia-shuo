from __future__ import annotations

import json
import os
import threading
from dataclasses import replace
from pathlib import Path
from queue import Empty, Queue
from types import SimpleNamespace
from typing import Any

import webview

from .apps import get_app_adapter
from .cli import cmd_bootstrap, generate_reply
from .config import load_config
from .daemon import AutoReplyDaemon
from .memory_engine import MemoryEngine
from .state import StateStore
from .workspace import workspace_paths


APP_CHOICES = ["wechat", "dingtalk", "feishu"]
MODE_CHOICES = ["suggest", "auto", "hybrid"]
PROVIDER_CHOICES = [
    "mock",
    "openai-compatible",
    "custom_openai_compatible",
    "deepseek",
    "minimax",
    "claude",
    "anthropic",
    "anthropic-compatible",
]

HTML = r"""
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Weme Assistant</title>
  <style>
    :root {
      --bg: #0f172a;
      --panel: rgba(15, 23, 42, 0.78);
      --panel-2: rgba(30, 41, 59, 0.9);
      --border: rgba(148, 163, 184, 0.22);
      --text: #e2e8f0;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-2: #22c55e;
      --danger: #f87171;
      --shadow: 0 24px 70px rgba(2, 6, 23, 0.45);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at top left, rgba(56, 189, 248, 0.18), transparent 30%),
        radial-gradient(circle at top right, rgba(34, 197, 94, 0.14), transparent 28%),
        linear-gradient(180deg, #0f172a 0%, #111827 100%);
      min-height: 100vh;
    }
    .shell {
      display: grid;
      grid-template-columns: 380px 1fr;
      gap: 18px;
      padding: 18px;
      min-height: 100vh;
    }
    .card {
      border: 1px solid var(--border);
      border-radius: 20px;
      background: var(--panel);
      box-shadow: var(--shadow);
      backdrop-filter: blur(18px);
      overflow: hidden;
    }
    .sidebar {
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .main {
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      min-width: 0;
    }
    .brand {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .brand h1 {
      margin: 0;
      font-size: 22px;
      letter-spacing: 0.4px;
    }
    .badge {
      color: #06131f;
      background: linear-gradient(135deg, var(--accent), #c4b5fd);
      border-radius: 999px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 700;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    label {
      font-size: 12px;
      color: var(--muted);
      letter-spacing: .02em;
    }
    input, select, textarea {
      width: 100%;
      color: var(--text);
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      outline: none;
    }
    textarea { min-height: 110px; resize: vertical; }
    input:focus, select:focus, textarea:focus {
      border-color: rgba(56, 189, 248, 0.7);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.12);
    }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; }
    button {
      appearance: none;
      border: 0;
      border-radius: 12px;
      padding: 10px 14px;
      font-weight: 700;
      cursor: pointer;
      color: #04111d;
      background: linear-gradient(135deg, #7dd3fc, #34d399);
    }
    button.secondary {
      color: var(--text);
      background: var(--panel-2);
      border: 1px solid var(--border);
    }
    button.danger {
      color: white;
      background: linear-gradient(135deg, #f97316, #ef4444);
    }
    button:disabled { opacity: .55; cursor: not-allowed; }
    .section-title {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
    }
    .section-title h2 {
      margin: 0;
      font-size: 15px;
    }
    .log {
      white-space: pre-wrap;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      background: rgba(2, 6, 23, 0.42);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px;
      min-height: 240px;
      max-height: 520px;
      overflow: auto;
    }
    .muted { color: var(--muted); font-size: 12px; line-height: 1.4; }
    .status {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: var(--muted);
      font-size: 12px;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: var(--accent-2);
      box-shadow: 0 0 0 4px rgba(34, 197, 94, 0.12);
    }
    .small { font-size: 12px; }
  </style>
</head>
<body>
  <div class="shell">
    <div class="card sidebar">
      <div class="brand">
        <h1>Weme Assistant</h1>
        <span class="badge">macOS</span>
      </div>
      <div class="status"><span class="dot"></span><span id="workspace">Loading workspace...</span></div>

      <div class="grid-2">
        <div class="field">
          <label>App</label>
          <select id="app"></select>
        </div>
        <div class="field">
          <label>Mode</label>
          <select id="mode"></select>
        </div>
      </div>

      <div class="field">
        <label>Provider</label>
        <select id="provider"></select>
      </div>
      <div class="grid-2">
        <div class="field">
          <label>Model</label>
          <input id="model" />
        </div>
        <div class="field">
          <label>Temperature</label>
          <input id="temperature" type="number" step="0.1" min="0" max="2" />
        </div>
      </div>
      <div class="field">
        <label>API Key</label>
        <input id="api_key" type="password" placeholder="optional" />
      </div>
      <div class="field">
        <label>Base URL</label>
        <input id="base_url" placeholder="optional" />
      </div>
      <div class="grid-2">
        <div class="field">
          <label>Contact</label>
          <input id="contact" />
        </div>
        <div class="field">
          <label>Window Title</label>
          <input id="window_title" />
        </div>
      </div>
      <div class="field">
        <label>Knowledge Base Paths, comma separated</label>
        <input id="kb_paths" placeholder="./kb,/path/to/docs" />
      </div>
      <div class="grid-2">
        <div class="field">
          <label>Interval (seconds)</label>
          <input id="interval" type="number" step="0.1" min="0.5" />
        </div>
        <div class="field">
          <label>Whitelist</label>
          <input id="whitelist" placeholder="张三,李四" />
        </div>
      </div>
      <div class="row small">
        <label><input type="checkbox" id="auto_send" /> Auto send</label>
        <label><input type="checkbox" id="work_mode" /> DingTalk work mode</label>
      </div>
      <div class="field">
        <label>Message</label>
        <textarea id="message" placeholder="输入要生成回复的消息"></textarea>
      </div>
      <div class="row">
        <button onclick="doGenerate()">Generate</button>
        <button onclick="doSend()">Send</button>
        <button class="secondary" onclick="doInspect()">Inspect</button>
        <button class="secondary" onclick="doBootstrap()">Bootstrap</button>
        <button class="secondary" onclick="doStartWatch()">Start Watch</button>
        <button class="danger" onclick="doStopWatch()">Stop Watch</button>
      </div>
      <div class="muted">
        先点击 Inspect 查看当前聊天窗口，再用 Generate / Send 测试回复链路。
      </div>
    </div>

    <div class="card main">
      <div class="section-title">
        <h2>Output</h2>
        <div class="row">
          <button class="secondary" onclick="refreshLogs()">Refresh Logs</button>
          <button class="secondary" onclick="clearLog()">Clear</button>
        </div>
      </div>
      <div id="log" class="log"></div>
    </div>
  </div>

  <script>
    const logEl = document.getElementById('log');

    function appendLog(text) {
      logEl.textContent += text.endsWith('\n') ? text : text + '\n';
      logEl.scrollTop = logEl.scrollHeight;
    }

    function clearLog() {
      logEl.textContent = '';
    }

    function collectPayload() {
      return {
        app: document.getElementById('app').value,
        mode: document.getElementById('mode').value,
        provider: document.getElementById('provider').value,
        model: document.getElementById('model').value,
        api_key: document.getElementById('api_key').value,
        base_url: document.getElementById('base_url').value,
        contact: document.getElementById('contact').value,
        window_title: document.getElementById('window_title').value,
        kb_paths: document.getElementById('kb_paths').value,
        interval: document.getElementById('interval').value,
        whitelist: document.getElementById('whitelist').value,
        temperature: document.getElementById('temperature').value,
        auto_send: document.getElementById('auto_send').checked,
        work_mode: document.getElementById('work_mode').checked,
        message: document.getElementById('message').value,
      };
    }

    async function loadDefaults() {
      const defaults = await window.pywebview.api.get_defaults();
      document.getElementById('workspace').textContent = `Workspace: ${defaults.workspace_root}`;
      document.getElementById('app').innerHTML = defaults.apps.map(v => `<option value="${v}">${v}</option>`).join('');
      document.getElementById('mode').innerHTML = defaults.modes.map(v => `<option value="${v}">${v}</option>`).join('');
      document.getElementById('provider').innerHTML = defaults.providers.map(v => `<option value="${v}">${v}</option>`).join('');
      document.getElementById('app').value = defaults.app;
      document.getElementById('mode').value = defaults.mode;
      document.getElementById('provider').value = defaults.provider;
      document.getElementById('model').value = defaults.model;
      document.getElementById('api_key').value = defaults.api_key || '';
      document.getElementById('base_url').value = defaults.base_url || '';
      document.getElementById('contact').value = defaults.contact;
      document.getElementById('window_title').value = defaults.window_title || '';
      document.getElementById('kb_paths').value = defaults.kb_paths || '';
      document.getElementById('interval').value = defaults.interval;
      document.getElementById('whitelist').value = defaults.whitelist || '';
      document.getElementById('temperature').value = defaults.temperature;
      document.getElementById('auto_send').checked = defaults.auto_send;
      document.getElementById('work_mode').checked = defaults.work_mode;
    }

    async function doGenerate() {
      const result = await window.pywebview.api.generate_reply(collectPayload());
      appendLog(`[reply]\n${result.reply}\n`);
    }

    async function doSend() {
      const result = await window.pywebview.api.send_reply(collectPayload());
      appendLog(`[sent]\n${result.reply}\n`);
    }

    async function doInspect() {
      const result = await window.pywebview.api.inspect_window(collectPayload());
      appendLog(`[inspect]\napp=${result.app}\nwindow_title=${result.window_title}\nlatest_candidate=${result.latest_candidate}\nmessage_count=${result.message_count}\n`);
    }

    async function doBootstrap() {
      const result = await window.pywebview.api.bootstrap_history(collectPayload());
      appendLog(`[bootstrap]\n${JSON.stringify(result, null, 2)}\n`);
    }

    async function doStartWatch() {
      const result = await window.pywebview.api.start_watch(collectPayload());
      appendLog(`[watch]\n${result.status}\n`);
    }

    async function doStopWatch() {
      const result = await window.pywebview.api.stop_watch();
      appendLog(`[watch]\n${result.status}\n`);
    }

    async function refreshLogs() {
      const logs = await window.pywebview.api.drain_logs();
      for (const line of logs) {
        appendLog(line);
      }
    }

    window.addEventListener('pywebviewready', async () => {
      await loadDefaults();
      setInterval(refreshLogs, 1000);
      refreshLogs();
    });
  </script>
</body>
</html>
"""


def _split_list(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _namespace_from_payload(payload: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        contact=payload.get("contact", "朋友"),
        history=[],
        tone=None,
        relationship=None,
        language=None,
        provider=payload.get("provider"),
        model=payload.get("model"),
        api_key=payload.get("api_key"),
        base_url=payload.get("base_url"),
        temperature=float(payload.get("temperature") or 0.4),
        kb=_split_list(payload.get("kb_paths", "")),
        kb_top_k=3,
        window_title=payload.get("window_title", ""),
        mode=payload.get("mode"),
        dingtalk_work_mode=bool(payload.get("work_mode")),
        dingtalk_whitelist=_split_list(payload.get("whitelist", "")),
        app=payload.get("app", "wechat"),
        interval=float(payload.get("interval") or 1.5),
        state_file="",
        auto_send=bool(payload.get("auto_send")),
        message=payload.get("message", ""),
    )


class AssistantAPI:
    def __init__(self) -> None:
        self.base_config = load_config()
        self.workspace = workspace_paths(self.base_config.workspace_root)
        self.workspace.ensure()
        self.memory_engine = MemoryEngine(self.workspace)
        self.log_queue: Queue[str] = Queue()
        self.watch_thread: threading.Thread | None = None
        self.stop_event: threading.Event | None = None
        self.last_watch_status = "stopped"

    def _log(self, text: str) -> None:
        self.log_queue.put(text.rstrip() + "\n")

    def drain_logs(self) -> list[str]:
        logs: list[str] = []
        while True:
            try:
                logs.append(self.log_queue.get_nowait())
            except Empty:
                break
        return logs

    def get_defaults(self) -> dict[str, Any]:
        return {
            "workspace_root": str(self.workspace.root),
            "apps": APP_CHOICES,
            "modes": MODE_CHOICES,
            "providers": PROVIDER_CHOICES,
            "app": "dingtalk",
            "mode": self.base_config.default_mode,
            "provider": self.base_config.provider,
            "model": self.base_config.model,
            "api_key": self.base_config.api_key or "",
            "base_url": self.base_config.base_url or "",
            "contact": "朋友",
            "window_title": "",
            "kb_paths": ",".join(str(path) for path in self.base_config.kb_paths),
            "interval": self.base_config.poll_interval,
            "whitelist": ",".join(self.base_config.dingtalk_whitelist),
            "temperature": self.base_config.temperature,
            "auto_send": False,
            "work_mode": self.base_config.dingtalk_work_mode,
        }

    def _runtime_config(self, payload: dict[str, Any]):
        kb_paths = tuple(Path(item).expanduser() for item in _split_list(payload.get("kb_paths", "")))
        config = replace(
            self.base_config,
            provider=str(payload.get("provider") or self.base_config.provider),
            model=str(payload.get("model") or self.base_config.model),
            api_key=str(payload.get("api_key") or "") or None,
            base_url=str(payload.get("base_url") or "") or None,
            temperature=float(payload.get("temperature") or self.base_config.temperature),
            default_mode=str(payload.get("mode") or self.base_config.default_mode),
            poll_interval=float(payload.get("interval") or self.base_config.poll_interval),
            dingtalk_work_mode=bool(payload.get("work_mode")),
            dingtalk_whitelist=_split_list(payload.get("whitelist", "")),
            kb_paths=kb_paths or self.base_config.kb_paths,
        )
        return config

    def generate_reply(self, payload: dict[str, Any]) -> dict[str, Any]:
        config = self._runtime_config(payload)
        args = _namespace_from_payload(payload)
        reply = generate_reply(config, args, args.message)
        self._log(f"[reply] {reply}")
        return {"ok": True, "reply": reply}

    def send_reply(self, payload: dict[str, Any]) -> dict[str, Any]:
        config = self._runtime_config(payload)
        args = _namespace_from_payload(payload)
        reply = generate_reply(config, args, args.message)
        adapter = get_app_adapter(args.app)
        adapter.send_text(reply, press_enter=True)
        self._log(f"[sent] {reply}")
        return {"ok": True, "reply": reply}

    def inspect_window(self, payload: dict[str, Any]) -> dict[str, Any]:
        app = str(payload.get("app") or "wechat")
        adapter = get_app_adapter(app)
        snapshot = adapter.read_snapshot()
        latest = adapter.pick_latest_message(snapshot)
        result = {
            "ok": True,
            "app": snapshot.app_name,
            "window_title": snapshot.window_title,
            "latest_candidate": latest,
            "message_count": len(snapshot.message_lines),
        }
        self._log(
            f"[inspect] app={snapshot.app_name} window_title={snapshot.window_title} latest_candidate={latest}"
        )
        return result

    def bootstrap_history(self, payload: dict[str, Any]) -> dict[str, Any]:
        runtime_config = self._runtime_config(payload)
        sources = _split_list(payload.get("bootstrap_sources", ""))
        if not sources:
            default_source = self.workspace.memory_dir / "raw"
            sources = (str(default_source),)
        args = SimpleNamespace(
            app=payload.get("app", "wechat"),
            source=[str(Path(item).expanduser()) for item in sources],
            contact=payload.get("contact", "联系人"),
            chat_id=payload.get("window_title") or payload.get("contact", "联系人"),
            window_title=payload.get("window_title", ""),
        )
        old_root = os.environ.get("WEME_WORKSPACE_ROOT")
        os.environ["WEME_WORKSPACE_ROOT"] = str(runtime_config.workspace_root)
        try:
            cmd_bootstrap(args)
        finally:
            if old_root is None:
                os.environ.pop("WEME_WORKSPACE_ROOT", None)
            else:
                os.environ["WEME_WORKSPACE_ROOT"] = old_root
        result = {
            "ok": True,
            "last_chat_id": args.chat_id,
            "source_count": len(args.source),
        }
        self._log(f"[bootstrap] {json.dumps(result, ensure_ascii=False)}")
        return result

    def start_watch(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.watch_thread and self.watch_thread.is_alive():
            return {"ok": True, "status": "watch already running"}

        runtime_config = self._runtime_config(payload)
        args = _namespace_from_payload(payload)
        kb_paths = runtime_config.kb_paths + tuple(Path(item).expanduser() for item in _split_list(payload.get("kb_paths", "")))
        daemon = AutoReplyDaemon(
            app=args.app,
            config=runtime_config,
            auto_send=args.auto_send,
            poll_interval=args.interval,
            kb_paths=kb_paths,
            state_store=StateStore(self.workspace.root / "data" / "app.state.json"),
        )
        self.stop_event = threading.Event()
        self.last_watch_status = "running"
        self.watch_thread = threading.Thread(
            target=self._run_watch_loop,
            args=(daemon, self.stop_event),
            daemon=True,
        )
        self.watch_thread.start()
        self._log("[watch] started")
        return {"ok": True, "status": "watch started"}

    def _run_watch_loop(self, daemon: AutoReplyDaemon, stop_event: threading.Event) -> None:
        try:
            while not stop_event.is_set():
                reply = daemon.step()
                if reply:
                    self._log(reply)
                stop_event.wait(daemon.poll_interval)
        except Exception as exc:
            self._log(f"[watch-error] {exc}")
        finally:
            self.last_watch_status = "stopped"
            self._log("[watch] stopped")

    def stop_watch(self) -> dict[str, Any]:
        if self.stop_event:
            self.stop_event.set()
        self.last_watch_status = "stopping"
        self._log("[watch] stop requested")
        return {"ok": True, "status": "watch stop requested"}

    def get_status(self) -> dict[str, Any]:
        running = bool(self.watch_thread and self.watch_thread.is_alive())
        return {
            "ok": True,
            "watching": running,
            "workspace_root": str(self.workspace.root),
            "status": self.last_watch_status,
        }


def main() -> int:
    api = AssistantAPI()
    window = webview.create_window(
        "Weme Assistant",
        html=HTML,
        js_api=api,
        width=1440,
        height=920,
        resizable=True,
    )
    webview.start(debug=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
