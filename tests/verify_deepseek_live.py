"""Explicit upstream connectivity check, excluded from automatic test discovery.

Uses the existing key through configured_model; never prints the key. One short
synthetic request, automatic SDK retries disabled by the production adapter.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "venv" / "Lib" / "site-packages"))

from websocket_chat import configured_model

started = time.monotonic()
report = {
    "checked_at": datetime.now(timezone.utc).isoformat(),
    "provider": "DeepSeek",
    "endpoint": "https://api.deepseek.com",
    "requested_model": "deepseek-chat",
    "status": "failed",
}
try:
    model = configured_model()
    if model is None:
        report["error"] = "MODEL_NOT_CONFIGURED"
    else:
        result = model.client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": "这是软件连通性测试。请只回复：连接成功。"}],
            max_tokens=16, stream=False, timeout=20,
        )
        reply = result.choices[0].message.content or ""
        report["model"] = result.model
        report["expected_reply_received"] = "连接成功" in reply
        report["status"] = "passed" if report["expected_reply_received"] else "failed"
except Exception as exc:
    # Exception text can contain request details, so record only classification.
    report["error"] = type(exc).__name__
    if isinstance(getattr(exc, "status_code", None), int):
        report["http_status"] = exc.status_code

report["elapsed_ms"] = round((time.monotonic() - started) * 1000)
output = ROOT / "docs" / "ai对话功能补充说明，时序图和验收材料" / "ai-chat-acceptance" / "deepseek-live.json"
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, ensure_ascii=True, indent=2))
sys.exit(0 if report["status"] == "passed" else 1)
