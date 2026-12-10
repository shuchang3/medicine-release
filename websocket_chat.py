# -*- coding: utf-8 -*-
# 中文 Windows 控制台默认使用 GBK，统一日志编码。
import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import logging
import os

from flask import Flask, request
from flask_cors import CORS
from flask_socketio import SocketIO
from dotenv import load_dotenv
import openai

from utils.ai_chat_service import (
    ChatService, MAX_PAYLOAD_BYTES, MODEL_TIMEOUT_SECONDS, ModelError,
)

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
NAMESPACE = "/ws/chat"
_DEFAULT_MODEL = object()

SYSTEM_PROMPT = """你是一位专业的AI医疗助手，专门为用户提供医疗健康相关的咨询和建议。
你的职责是：
1. 提供准确、专业的医疗健康信息
2. 解答用户关于疾病、症状、治疗方法的问题
3. 给出健康生活方式的建议
4. 解读基本的医疗检查报告
5. 提供用药指导和注意事项

请注意：
- 你的建议仅供参考，不能替代专业医生的诊断
- 对于紧急或严重的健康问题，建议用户及时就医
- 回答要专业、准确、易懂
- 保持友好、耐心的态度"""


class DeepSeekModel:
    """Keep SDK exceptions and credentials outside the protocol service."""

    def __init__(self, client):
        self.client = client

    def __call__(self, messages, timeout):
        try:
            result = self.client.chat.completions.create(
                model="deepseek-chat", messages=messages, temperature=0.7,
                max_tokens=1000, stream=False, timeout=timeout,
            )
        except openai.APITimeoutError:
            raise ModelError("MODEL_TIMEOUT") from None
        except openai.APIConnectionError:
            raise ModelError("MODEL_UNAVAILABLE") from None
        except openai.APIStatusError as exc:
            if exc.status_code in (401, 403):
                code = "MODEL_AUTH_ERROR"
            elif exc.status_code == 429:
                code = "MODEL_RATE_LIMITED"
            elif exc.status_code >= 500:
                code = "MODEL_UNAVAILABLE"
            else:
                code = "INTERNAL_ERROR"
            raise ModelError(code) from None
        try:
            return result.choices[0].message.content
        except (AttributeError, IndexError, TypeError):
            raise ModelError("MODEL_INVALID_RESPONSE") from None


def configured_model():
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key or key.lower() in {
        "your-deepseek-api-key-here", "your-deepseek-api-key",
        "your-api-key-here", "your_api_key",
    }:
        return None
    try:
        return DeepSeekModel(openai.OpenAI(
            api_key=key, base_url=DEEPSEEK_BASE_URL,
            timeout=MODEL_TIMEOUT_SECONDS, max_retries=0,
        ))
    except Exception as exc:
        logger.error("Model client initialization failed (%s)", type(exc).__name__)
        return None


def create_app(model=_DEFAULT_MODEL, **service_options):
    """Create an isolated backend; injected models allow tests without API calls."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "your-secret-key-here")
    CORS(app, origins="*")
    socketio = SocketIO(
        app, cors_allowed_origins="*", async_mode="threading",
        max_http_buffer_size=MAX_PAYLOAD_BYTES,
    )
    if model is _DEFAULT_MODEL:
        model = configured_model()
    service_options.setdefault("start_task", socketio.start_background_task)
    service = ChatService(
        emit=lambda sid, event, payload: socketio.emit(
            event, payload, to=sid, namespace=NAMESPACE),
        model=model, system_prompt=SYSTEM_PROMPT, **service_options,
    )

    @socketio.on("connect", namespace=NAMESPACE)
    def handle_connect(auth=None):
        service.connect(request.sid)

    @socketio.on("disconnect", namespace=NAMESPACE)
    def handle_disconnect(reason=None):
        service.disconnect(request.sid)

    @socketio.on("message", namespace=NAMESPACE)
    def handle_message(data=None):
        service.message(request.sid, data)

    @socketio.on("cancel_request", namespace=NAMESPACE)
    def handle_cancel(data=None):
        service.cancel(request.sid, data)

    @socketio.on("delete_conversation", namespace=NAMESPACE)
    def handle_delete(data=None):
        service.delete(request.sid, data)

    @socketio.on("clear_history", namespace=NAMESPACE)
    def handle_legacy_clear(data=None):
        service.legacy_clear(request.sid, data)

    return app, socketio, service


app, socketio, chat_service = create_app()

if __name__ == "__main__":
    print("Starting WebSocket server on port 5001 (chat protocol v1)...")
    socketio.run(app, host="0.0.0.0", port=5001, debug=True, allow_unsafe_werkzeug=True)
