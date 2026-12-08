"""AI chat protocol v1 and connection-scoped request lifecycle.

This module has no Flask or model SDK dependency. Browser-provided completed
turns are snapshots, never a shared mutable conversation history.
"""

import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone


PROTOCOL_VERSION = 1
MAX_PAYLOAD_BYTES = 256 * 1024
MODEL_TIMEOUT_SECONDS = 60
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
logger = logging.getLogger(__name__)

ERRORS = {
    "UNSUPPORTED_VERSION": ("请使用支持协议版本 1 的配套前后端。", False),
    "INVALID_PAYLOAD": ("消息格式、标识或内容不符合要求。", False),
    "HISTORY_TOO_LARGE": ("历史记录过长，请减少完整问答对后重试。", False),
    "REQUEST_CONFLICT": ("请求标识已被用于其他内容，请检查客户端。", False),
    "REQUEST_NOT_FOUND": ("当前连接中不存在该请求。", False),
    "CONVERSATION_DELETED": ("该对话已删除，请新建对话。", False),
    "CONVERSATION_BUSY": ("该对话仍有问题正在处理，请稍后重试。", True),
    "RESOURCE_LIMIT": ("正在运行的模型调用过多，请稍后重试。", True),
    "MODEL_NOT_CONFIGURED": ("模型服务尚未配置，请联系维护者。", False),
    "MODEL_AUTH_ERROR": ("模型服务凭证无效，请联系维护者。", False),
    "MODEL_RATE_LIMITED": ("模型服务繁忙，请稍后重试。", True),
    "MODEL_TIMEOUT": ("回复超时，请稍后重试。", True),
    "MODEL_UNAVAILABLE": ("模型服务暂时不可用，请稍后重试。", True),
    "MODEL_INVALID_RESPONSE": ("模型未返回有效文本，请稍后重试。", True),
    "INTERNAL_ERROR": ("服务处理失败，请联系维护者。", False),
}


class ModelError(Exception):
    """An SDK-independent, safe error classification from the model adapter."""

    def __init__(self, code):
        self.code = code if code in ERRORS else "INTERNAL_ERROR"
        super().__init__(self.code)


class ProtocolError(Exception):
    def __init__(self, code):
        self.code = code


@dataclass(frozen=True)
class Limits:
    conversations: int = 20
    requests: int = 200
    deleted: int = 200
    running_calls: int = 3


@dataclass
class RequestRecord:
    conversation_id: str
    request_id: str
    fingerprint: str
    deadline: float
    accepted: dict
    state: str = "pending"
    terminal: dict = None
    timer: object = None
    slot_held: bool = True


@dataclass
class Connection:
    requests: dict = field(default_factory=dict)
    conversations: set = field(default_factory=set)
    deleted: set = field(default_factory=set)
    active: dict = field(default_factory=dict)
    running_calls: int = 0


def envelope(kind, conversation_id=None, request_id=None, **fields):
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": kind,
        "conversation_id": conversation_id,
        "request_id": request_id,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **fields,
    }


def valid_id(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def _start_thread(target, *args):
    thread = threading.Thread(target=target, args=args, daemon=True)
    thread.start()
    return thread


class ChatService:
    """All lifecycle transitions and emissions are serialized under one lock.

    emit(sid, event, payload) must target that exact connection. model receives
    (messages, remaining_seconds) and returns text, or raises ModelError.
    """

    def __init__(self, emit, model, system_prompt, *, start_task=_start_thread,
                 timeout_seconds=MODEL_TIMEOUT_SECONDS, clock=time.monotonic,
                 timer_factory=threading.Timer, limits=None):
        self.emit = emit
        self.model = model
        self.system_prompt = system_prompt
        self.start_task = start_task
        self.timeout_seconds = timeout_seconds
        self.clock = clock
        self.timer_factory = timer_factory
        self.limits = limits or Limits()
        self._connections = {}
        self._lock = threading.RLock()

    def _send(self, sid, event, payload):
        try:
            self.emit(sid, event, payload)
        except Exception as exc:
            # Never log payloads, questions, credentials or SDK exception text.
            logger.warning("Chat delivery failed (%s)", type(exc).__name__)

    def connect(self, sid):
        with self._lock:
            self.disconnect(sid)
            self._connections[sid] = Connection()
            self._send(sid, "connected", {
                "protocol_version": PROTOCOL_VERSION,
                "status": "connected",
                "model_ready": self.model is not None,
            })

    def disconnect(self, sid):
        with self._lock:
            connection = self._connections.pop(sid, None)
            if connection is None:
                return
            for record in connection.requests.values():
                self._stop_timer(record)
                if record.state == "pending":
                    record.state = "interrupted"
            connection.requests.clear()
            connection.active.clear()
            connection.conversations.clear()
            connection.deleted.clear()

    @staticmethod
    def _error(code, conversation_id=None, request_id=None, *, affects=True,
               message=None):
        default_message, retryable = ERRORS[code]
        return envelope("error", conversation_id, request_id, code=code,
                        message=message or default_message, retryable=retryable,
                        affects_request=affects)

    def _reject(self, sid, connection, data, code, *, affects=None, message=None):
        conversation_id = data.get("conversation_id") if isinstance(data, dict) else None
        request_id = data.get("request_id") if isinstance(data, dict) else None
        conversation_id = conversation_id if valid_id(conversation_id) else None
        request_id = request_id if valid_id(request_id) else None
        key = (conversation_id, request_id)
        if affects is None:
            affects = bool(conversation_id and request_id
                           and key not in connection.requests)
        self._send(sid, "response", self._error(
            code, conversation_id, request_id, affects=affects, message=message))

    @staticmethod
    def _validate(data, event):
        # Engine.IO enforces the same byte limit before parsing transport data.
        try:
            size = len(json.dumps(data, ensure_ascii=False, allow_nan=False,
                                  separators=(",", ":")).encode("utf-8"))
        except (TypeError, ValueError, RecursionError, UnicodeError):
            raise ProtocolError("INVALID_PAYLOAD") from None
        if size > MAX_PAYLOAD_BYTES:
            raise ProtocolError("INVALID_PAYLOAD")
        if isinstance(data, str):
            raise ProtocolError("UNSUPPORTED_VERSION")
        if not isinstance(data, dict):
            raise ProtocolError("INVALID_PAYLOAD")
        if type(data.get("protocol_version")) is not int or data["protocol_version"] != 1:
            raise ProtocolError("UNSUPPORTED_VERSION")
        if not valid_id(data.get("conversation_id")) or not valid_id(data.get("request_id")):
            raise ProtocolError("INVALID_PAYLOAD")
        required = {"protocol_version", "conversation_id", "request_id"}
        if event == "message":
            required |= {"type", "content", "history"}
        if set(data) != required:
            raise ProtocolError("INVALID_PAYLOAD")
        if event != "message":
            return None
        content = data["content"]
        if data["type"] != "message" or not isinstance(content, str):
            raise ProtocolError("INVALID_PAYLOAD")
        content = content.strip()
        if not content or len(content) > 4000:
            raise ProtocolError("INVALID_PAYLOAD")
        history = data["history"]
        if not isinstance(history, list) or len(history) % 2:
            raise ProtocolError("INVALID_PAYLOAD")
        if len(history) > 20:
            raise ProtocolError("HISTORY_TOO_LARGE")
        normalized = []
        total = len(content)
        for index, item in enumerate(history):
            role = "user" if index % 2 == 0 else "assistant"
            if (not isinstance(item, dict) or set(item) != {"role", "content"}
                    or item["role"] != role or not isinstance(item["content"], str)
                    or not item["content"].strip()):
                raise ProtocolError("INVALID_PAYLOAD")
            normalized.append({"role": role, "content": item["content"]})
            total += len(item["content"])
        if total > 40000:
            raise ProtocolError("HISTORY_TOO_LARGE")
        snapshot = {"protocol_version": 1, "conversation_id": data["conversation_id"],
                    "content": content, "history": normalized}
        fingerprint = hashlib.sha256(json.dumps(
            snapshot, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        return content, normalized, fingerprint

    def message(self, sid, data):
        with self._lock:
            connection = self._connections.get(sid)
            if connection is None:
                return
            try:
                content, history, fingerprint = self._validate(data, "message")
            except ProtocolError as exc:
                self._reject(sid, connection, data, exc.code)
                return
            conversation_id, request_id = data["conversation_id"], data["request_id"]
            key = (conversation_id, request_id)
            if conversation_id in connection.deleted:
                self._reject(sid, connection, data, "CONVERSATION_DELETED")
                return
            previous = connection.requests.get(key)
            if previous:
                if previous.fingerprint != fingerprint:
                    self._reject(sid, connection, data, "REQUEST_CONFLICT", affects=False)
                else:
                    self._send(sid, "response", previous.terminal or previous.accepted)
                return
            if conversation_id in connection.active:
                self._reject(sid, connection, data, "CONVERSATION_BUSY")
                return
            if (len(connection.requests) >= self.limits.requests
                    or (conversation_id not in connection.conversations
                        and len(connection.conversations) >= self.limits.conversations)):
                self._reject(sid, connection, data, "RESOURCE_LIMIT", message=
                             "当前连接的对话或请求记录已达上限，请结束等待后重新连接。")
                return
            if connection.running_calls >= self.limits.running_calls:
                self._reject(sid, connection, data, "RESOURCE_LIMIT")
                return
            accepted = envelope("accepted", conversation_id, request_id)
            record = RequestRecord(conversation_id, request_id, fingerprint,
                                   self.clock() + self.timeout_seconds, accepted)
            connection.requests[key] = record
            connection.conversations.add(conversation_id)
            connection.active[conversation_id] = record
            connection.running_calls += 1
            self._send(sid, "response", accepted)
            if self.model is None:
                self._finish(sid, connection, record, "failed", self._error(
                    "MODEL_NOT_CONFIGURED", conversation_id, request_id))
                self._release_slot(connection, record)
                return
            messages = [{"role": "system", "content": self.system_prompt},
                        *history, {"role": "user", "content": content}]
            try:
                record.timer = self.timer_factory(
                    max(0, record.deadline - self.clock()),
                    lambda: self._timeout(sid, connection, record))
                record.timer.daemon = True
                record.timer.start()
                self.start_task(self._run_model, sid, connection, record, messages)
            except Exception as exc:
                logger.error("Chat task startup failed (%s)", type(exc).__name__)
                self._finish(sid, connection, record, "failed", self._error(
                    "INTERNAL_ERROR", conversation_id, request_id))
                self._release_slot(connection, record)

    @staticmethod
    def _stop_timer(record):
        if record.timer is not None:
            record.timer.cancel()
            record.timer = None

    @staticmethod
    def _release_slot(connection, record):
        if record.slot_held:
            record.slot_held = False
            connection.running_calls -= 1

    def _finish(self, sid, connection, record, state, payload):
        # Caller holds _lock, including delivery, so delete/disconnect cannot
        # race between checking state and emitting a supposedly valid result.
        if self._connections.get(sid) is not connection or record.state != "pending":
            return
        record.state = state
        record.terminal = payload
        self._stop_timer(record)
        if connection.active.get(record.conversation_id) is record:
            del connection.active[record.conversation_id]
        self._send(sid, "response", payload)

    def _timeout(self, sid, connection, record):
        with self._lock:
            self._finish(sid, connection, record, "failed", self._error(
                "MODEL_TIMEOUT", record.conversation_id, record.request_id))

    def _run_model(self, sid, connection, record, messages):
        try:
            with self._lock:
                if self._connections.get(sid) is not connection or record.state != "pending":
                    return
                remaining = record.deadline - self.clock()
                if remaining <= 0:
                    self._timeout(sid, connection, record)
                    return
            try:
                text = self.model(messages, remaining)
                if not isinstance(text, str) or not text.strip():
                    raise ModelError("MODEL_INVALID_RESPONSE")
                payload = envelope("response", record.conversation_id,
                                   record.request_id, content=text.strip())
                state = "succeeded"
            except Exception as exc:
                code = exc.code if isinstance(exc, ModelError) else "INTERNAL_ERROR"
                logger.warning("Chat model attempt failed (%s)", code)
                payload = self._error(code, record.conversation_id, record.request_id)
                state = "failed"
            with self._lock:
                if self.clock() >= record.deadline:
                    self._timeout(sid, connection, record)
                else:
                    self._finish(sid, connection, record, state, payload)
        finally:
            with self._lock:
                self._release_slot(connection, record)

    def cancel(self, sid, data):
        with self._lock:
            connection = self._connections.get(sid)
            if connection is None:
                return
            try:
                self._validate(data, "cancel_request")
            except ProtocolError as exc:
                self._reject(sid, connection, data, exc.code, affects=False)
                return
            conversation_id, request_id = data["conversation_id"], data["request_id"]
            if conversation_id in connection.deleted:
                self._reject(sid, connection, data, "CONVERSATION_DELETED", affects=False)
                return
            record = connection.requests.get((conversation_id, request_id))
            if record is None:
                self._reject(sid, connection, data, "REQUEST_NOT_FOUND", affects=False)
            elif record.state != "pending":
                self._send(sid, "response", record.terminal)
            else:
                self._finish(sid, connection, record, "cancelled",
                             envelope("cancelled", conversation_id, request_id))

    def delete(self, sid, data):
        with self._lock:
            connection = self._connections.get(sid)
            if connection is None:
                return
            try:
                self._validate(data, "delete_conversation")
            except ProtocolError as exc:
                self._reject(sid, connection, data, exc.code)
                return
            conversation_id, request_id = data["conversation_id"], data["request_id"]
            if conversation_id not in connection.deleted:
                if (conversation_id, request_id) in connection.requests:
                    self._reject(sid, connection, data, "REQUEST_CONFLICT", affects=False)
                    return
                if len(connection.deleted) >= self.limits.deleted:
                    self._reject(sid, connection, data, "RESOURCE_LIMIT", message=
                                 "删除标记已达上限，请结束等待后重新连接。")
                    return
                connection.deleted.add(conversation_id)
                connection.conversations.discard(conversation_id)
                connection.active.pop(conversation_id, None)
                for key, record in list(connection.requests.items()):
                    if record.conversation_id == conversation_id:
                        self._stop_timer(record)
                        record.state = "deleted"
                        del connection.requests[key]
            self._send(sid, "response", envelope("deleted", conversation_id, request_id))

    def legacy_clear(self, sid, data=None):
        with self._lock:
            connection = self._connections.get(sid)
            if connection is not None:
                self._reject(sid, connection, data, "UNSUPPORTED_VERSION", affects=False,
                             message="clear_history 已停用，请升级前端并使用 delete_conversation。")
