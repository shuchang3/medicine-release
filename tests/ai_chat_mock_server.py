"""Loopback-only protocol test server; never calls a real model.

Uses existing packages, without installing dependencies or changing the venv.
Default port 0 lets the OS choose an unused port.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "venv" / "Lib" / "site-packages"))

with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
    from websocket_chat import create_app
from utils.ai_chat_service import ModelError
from werkzeug.serving import make_server

attempts = {}
lock = threading.Lock()


def model(messages, timeout):
    content = messages[-1]["content"]
    if content.startswith("[slow]"):
        time.sleep(0.4)
    if content.startswith("[hold]"):
        time.sleep(12)
    if content.startswith("[fail-once]"):
        with lock:
            attempts[content] = attempts.get(content, 0) + 1
            first = attempts[content] == 1
        if first:
            raise ModelError("MODEL_UNAVAILABLE")
    if content.startswith("[inspect]"):
        return json.dumps(messages, ensure_ascii=False)
    return "模拟回复：" + content


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--ui-dir", type=Path)
    parser.add_argument("--model-timeout", type=float, default=60)
    parser.add_argument("--unconfigured", action="store_true")
    args = parser.parse_args()
    app, socketio, service = create_app(model=None if args.unconfigured else model,
                                       timeout_seconds=args.model_timeout)
    if args.ui_dir:
        from flask import send_from_directory
        ui_dir = args.ui_dir.resolve()
        if not ui_dir.is_relative_to((ROOT / "deploy" / ".run").resolve()):
            parser.error("acceptance UI must be built under deploy/.run")

        @app.route("/")
        def index():
            return send_from_directory(ui_dir, "index.html")

        @app.route("/<path:filename>")
        def assets(filename):
            return send_from_directory(ui_dir, filename)
    logging.getLogger("werkzeug").setLevel(logging.CRITICAL)
    http = make_server("127.0.0.1", args.port, app, threaded=True)
    print("AI_CHAT_TEST_READY:" + json.dumps({"port": http.server_port}), flush=True)
    http.serve_forever()
