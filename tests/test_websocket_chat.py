"""Socket.IO test-client integration and SDK adapter tests; no real API calls."""

import io
import json
import os
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_ai_chat_service import ManualTimer, control, question
from utils.ai_chat_service import MAX_PAYLOAD_BYTES, ModelError

# Do not initialize a model from the user's real credentials while importing.
try:
    with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
        import websocket_chat as server
except ModuleNotFoundError as exc:
    if exc.name not in {"flask", "flask_cors", "flask_socketio", "openai", "dotenv"}:
        raise
    server = None


def capture_preencoded_packets(socketio):
    # Flask-SocketIO 5.3's test client intercepts _send_packet only. Newer
    # python-socketio also sends pre-encoded Engine.IO packets. Forward that
    # test-only path through the existing capture hook; no package changes.
    socketio.server._send_eio_packet = lambda sid, packet: (
        socketio.server._send_packet(
            sid, socketio.server.packet_class(encoded_packet=packet.data)))


@unittest.skipIf(server is None, "Existing Flask/Socket.IO/SDK packages are not on this interpreter's path")
class SocketIOBackendTests(unittest.TestCase):
    def setUp(self):
        self.jobs = []
        self.model = Mock(return_value="模拟模型答复")
        self.app, self.socketio, self.service = server.create_app(
            model=self.model, timer_factory=ManualTimer,
            start_task=lambda function, *args: self.jobs.append((function, args)))
        capture_preencoded_packets(self.socketio)
        self.clients = []
        self.client = self.connect()

    def connect(self):
        client = self.socketio.test_client(self.app, namespace=server.NAMESPACE)
        self.clients.append(client)
        return client

    def tearDown(self):
        for client in self.clients:
            if client.is_connected(namespace=server.NAMESPACE):
                client.disconnect(namespace=server.NAMESPACE)
        self.run_jobs()

    def run_jobs(self):
        while self.jobs:
            function, args = self.jobs.pop(0)
            function(*args)

    def responses(self, client=None):
        return [item["args"][0] for item in (client or self.client).get_received(
            namespace=server.NAMESPACE) if item["name"] == "response"]

    def emit(self, event, payload=None, client=None):
        (client or self.client).emit(event, payload, namespace=server.NAMESPACE)

    def test_handshake_and_full_question_response_flow(self):
        received = self.client.get_received(namespace=server.NAMESPACE)
        self.assertEqual(received[0]["name"], "connected")
        self.assertEqual(received[0]["args"][0], {
            "protocol_version": 1, "status": "connected", "model_ready": True})
        self.emit("message", question())
        self.assertEqual(self.responses()[0]["type"], "accepted")
        self.run_jobs()
        result = self.responses()[0]
        self.assertEqual((result["conversation_id"], result["request_id"]), ("conv_a", "req_1"))
        self.assertEqual(result["content"], "模拟模型答复")

    def test_wire_duplicate_is_replayed_without_model_reexecution(self):
        self.emit("message", question())
        self.emit("message", question())
        self.run_jobs()
        self.responses()
        self.emit("message", question())
        self.assertEqual(self.responses()[0]["type"], "response")
        self.model.assert_called_once()

    def test_same_ids_are_unicast_to_their_original_clients(self):
        other = self.connect()
        self.responses()
        self.responses(other)
        self.model.side_effect = lambda messages, timeout: messages[-1]["content"]
        self.emit("message", question(content="A 的问题"))
        self.emit("message", question(content="B 的问题"), other)
        self.run_jobs()
        a = [item["content"] for item in self.responses() if item["type"] == "response"]
        b = [item["content"] for item in self.responses(other) if item["type"] == "response"]
        self.assertEqual(a, ["A 的问题"])
        self.assertEqual(b, ["B 的问题"])

    def test_other_client_cannot_cancel_original_request(self):
        other = self.connect()
        self.emit("message", question())
        self.emit("cancel_request", control(), other)
        error = self.responses(other)[0]
        self.assertEqual(error["code"], "REQUEST_NOT_FOUND")
        self.assertFalse(error["affects_request"])
        self.run_jobs()
        self.assertEqual(self.responses()[-1]["type"], "response")

    def test_cancel_handler_prevents_pending_model_call(self):
        self.emit("message", question())
        self.emit("cancel_request", control())
        self.assertEqual(self.responses()[-1]["type"], "cancelled")
        self.run_jobs()
        self.model.assert_not_called()
        self.assertEqual(self.responses(), [])

    def test_delete_handler_suppresses_result_and_blocks_old_request(self):
        self.emit("message", question())
        self.emit("delete_conversation", control(request="del_1"))
        self.assertEqual(self.responses()[-1]["type"], "deleted")
        self.run_jobs()
        self.model.assert_not_called()
        self.emit("message", question())
        self.assertEqual(self.responses()[0]["code"], "CONVERSATION_DELETED")

    def test_disconnect_cleans_connection_and_drops_queued_work(self):
        self.emit("message", question())
        self.client.disconnect(namespace=server.NAMESPACE)
        self.assertEqual(self.service._connections, {})
        self.run_jobs()
        self.model.assert_not_called()

    def test_old_frontend_and_clear_history_get_explicit_upgrade_error(self):
        self.emit("message", json.dumps({"type": "message", "content": "旧消息"}))
        self.assertEqual(self.responses()[0]["code"], "UNSUPPORTED_VERSION")
        self.emit("clear_history")
        error = self.responses()[0]
        self.assertEqual(error["code"], "UNSUPPORTED_VERSION")
        self.assertIn("delete_conversation", error["message"])
        self.model.assert_not_called()

    def test_missing_event_payload_is_an_error_not_an_exception(self):
        self.client.emit("message", namespace=server.NAMESPACE)
        error = self.responses()[0]
        self.assertEqual(error["code"], "INVALID_PAYLOAD")
        self.assertIsNone(error["request_id"])

    def test_model_error_is_serialized_with_safe_code(self):
        self.model.side_effect = ModelError("MODEL_AUTH_ERROR")
        self.emit("message", question())
        self.run_jobs()
        result = self.responses()[-1]
        self.assertEqual(result["code"], "MODEL_AUTH_ERROR")
        self.assertFalse(result["retryable"])
        self.assertTrue(result["affects_request"])

    def test_engineio_parser_rejects_oversized_polling_body(self):
        # Exercise the real transport parser without a network polling session
        # whose close would require a separate consumer to drain its queue.
        from engineio.socket import Socket
        from engineio.exceptions import ContentTooLongError
        transport = Socket(self.socketio.server.eio, "size-test")
        with self.assertRaises(ContentTooLongError):
            transport.handle_post_request({
                "CONTENT_LENGTH": str(MAX_PAYLOAD_BYTES + 1),
                "wsgi.input": io.BytesIO(b"4" + b"x" * MAX_PAYLOAD_BYTES),
            })
        self.model.assert_not_called()

    def test_default_background_task_delivers_result(self):
        app, socketio, service = server.create_app(model=lambda messages, timeout: "后台线程回复")
        capture_preencoded_packets(socketio)
        completed = threading.Event()
        deliver = service.emit

        def observed(sid, event, data):
            deliver(sid, event, data)
            if data.get("type") == "response":
                completed.set()

        service.emit = observed
        client = socketio.test_client(app, namespace=server.NAMESPACE)
        try:
            client.emit("message", question(), namespace=server.NAMESPACE)
            self.assertTrue(completed.wait(2))
            results = [item["args"][0] for item in client.get_received(namespace=server.NAMESPACE)
                       if item["name"] == "response"]
            self.assertEqual([item["type"] for item in results], ["accepted", "response"])
            self.assertEqual(results[-1]["content"], "后台线程回复")
        finally:
            client.disconnect(namespace=server.NAMESPACE)


@unittest.skipIf(server is None, "Existing model SDK and backend packages are not available")
class ModelAdapterTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.model = server.DeepSeekModel(self.client)
        self.messages = [{"role": "user", "content": "问题"}]

    def test_complete_text_and_remaining_deadline_reach_model_sdk(self):
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="答复"))])
        self.assertEqual(self.model(self.messages, 12.5), "答复")
        options = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(options["messages"], self.messages)
        self.assertEqual(options["timeout"], 12.5)
        self.assertFalse(options["stream"])

    def test_missing_empty_or_placeholder_key_does_not_initialize_client(self):
        for key in ["", "  ", "your-deepseek-api-key-here"]:
            with self.subTest(key=key), patch.dict(os.environ, {"DEEPSEEK_API_KEY": key}), \
                    patch.object(server.openai, "OpenAI") as factory:
                self.assertIsNone(server.configured_model())
                factory.assert_not_called()

    def test_client_has_no_automatic_retries_and_bounded_timeout(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only-dummy-key"}), \
                patch.object(server.openai, "OpenAI") as factory:
            self.assertIsInstance(server.configured_model(), server.DeepSeekModel)
            self.assertEqual(factory.call_args.kwargs["max_retries"], 0)
            self.assertEqual(factory.call_args.kwargs["timeout"], 60)

    def test_initialization_failure_does_not_leak_exception_text(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only-dummy-key"}), \
                patch.object(server.openai, "OpenAI", side_effect=RuntimeError("secret-key")), \
                self.assertLogs(server.logger, level="ERROR") as captured:
            self.assertIsNone(server.configured_model())
        self.assertNotIn("secret-key", str(captured.output))

    def test_http_sdk_errors_are_mapped_to_safe_protocol_errors(self):
        import httpx
        request = httpx.Request("POST", "https://example.invalid/chat")
        cases = [
            (server.openai.APITimeoutError(request=request), "MODEL_TIMEOUT"),
            (server.openai.APIConnectionError(request=request), "MODEL_UNAVAILABLE"),
        ]
        for status, expected in [(401, "MODEL_AUTH_ERROR"), (403, "MODEL_AUTH_ERROR"),
                                 (429, "MODEL_RATE_LIMITED"), (503, "MODEL_UNAVAILABLE"),
                                 (400, "INTERNAL_ERROR")]:
            error = server.openai.APIStatusError(
                "secret-key", response=httpx.Response(status, request=request),
                body={"error": "secret-key"})
            cases.append((error, expected))
        for error, expected in cases:
            with self.subTest(expected=expected):
                self.client.chat.completions.create.side_effect = error
                with self.assertRaises(ModelError) as caught:
                    self.model(self.messages, 30)
                self.assertEqual(caught.exception.code, expected)
                self.assertNotIn("secret-key", str(caught.exception))

    def test_missing_response_choices_is_invalid_model_response(self):
        for result in [None, SimpleNamespace(choices=[]), SimpleNamespace(choices=[None])]:
            with self.subTest(result=result):
                self.client.chat.completions.create.return_value = result
                with self.assertRaises(ModelError) as caught:
                    self.model(self.messages, 30)
                self.assertEqual(caught.exception.code, "MODEL_INVALID_RESPONSE")


if __name__ == "__main__":
    unittest.main()
