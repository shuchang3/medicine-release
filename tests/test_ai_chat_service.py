"""Protocol/state tests: standard library only, no API key or network."""

import copy
import threading
import unittest
from unittest.mock import Mock

from utils.ai_chat_service import ChatService, Limits, ModelError, MAX_PAYLOAD_BYTES


def question(conversation="conv_a", request="req_1", content="问题", history=None):
    return {"protocol_version": 1, "type": "message", "conversation_id": conversation,
            "request_id": request, "content": content, "history": history or []}


def control(conversation="conv_a", request="req_1"):
    return {"protocol_version": 1, "conversation_id": conversation, "request_id": request}


class ManualTimer:
    def __init__(self, seconds, callback):
        self.seconds, self.callback = seconds, callback
        self.cancelled = False
        self.daemon = False

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.callback()


class ChatServiceTests(unittest.TestCase):
    def setUp(self):
        self.events, self.jobs, self.timers = [], [], []
        self.now = 100.0
        self.model = Mock(return_value="模型回复")
        self.service = ChatService(
            lambda sid, event, data: self.events.append((sid, event, copy.deepcopy(data))),
            self.model, "服务端系统提示", start_task=self.queue,
            timer_factory=self.timer, clock=lambda: self.now,
        )
        self.service.connect("client_a")
        self.events.clear()

    def queue(self, function, *args):
        self.jobs.append((function, args))

    def timer(self, seconds, callback):
        timer = ManualTimer(seconds, callback)
        self.timers.append(timer)
        return timer

    def run_jobs(self):
        while self.jobs:
            function, args = self.jobs.pop(0)
            function(*args)

    def send(self, payload=None):
        self.service.message("client_a", payload if payload is not None else question())
        return self.last()

    def last(self):
        return self.events[-1][2]

    def assert_error(self, code, affects=None):
        result = self.last()
        self.assertEqual((result["type"], result["code"]), ("error", code))
        self.assertIsInstance(result["retryable"], bool)
        self.assertIsInstance(result["affects_request"], bool)
        if affects is not None:
            self.assertEqual(result["affects_request"], affects)

    def test_handshake_reports_version_and_configuration(self):
        self.service.connect("client_b")
        self.assertEqual(self.last(), {
            "protocol_version": 1, "status": "connected", "model_ready": True})
        self.service.model = None
        self.service.connect("client_c")
        self.assertFalse(self.last()["model_ready"])

    def test_success_has_ack_identifiers_and_only_supplied_history(self):
        history = [{"role": "user", "content": "叫我小林"},
                   {"role": "assistant", "content": "好的"}]
        self.assertEqual(self.send(question(history=history))["type"], "accepted")
        self.run_jobs()
        self.assertEqual(self.last()["content"], "模型回复")
        self.assertEqual(self.last()["conversation_id"], "conv_a")
        self.assertEqual(self.last()["request_id"], "req_1")
        self.assertEqual(self.last()["protocol_version"], 1)
        self.assertTrue(self.last()["timestamp"].endswith("Z"))
        self.assertEqual(self.model.call_args.args[0], [
            {"role": "system", "content": "服务端系统提示"},
            *history, {"role": "user", "content": "问题"}])
        self.assertEqual(self.model.call_args.args[1], 60)

    def test_conversations_do_not_share_model_history(self):
        self.send(question(content="A 的问题"))
        self.run_jobs()
        self.send(question("conv_b", "req_2", "B 的问题"))
        self.run_jobs()
        self.assertEqual(self.model.call_args.args[0], [
            {"role": "system", "content": "服务端系统提示"},
            {"role": "user", "content": "B 的问题"}])

    def test_request_snapshot_cannot_be_mutated_after_acceptance(self):
        payload = question(history=[{"role": "user", "content": "原问题"},
                                    {"role": "assistant", "content": "原回复"}])
        self.send(payload)
        payload["history"][0]["content"] = "被修改"
        self.run_jobs()
        self.assertEqual(self.model.call_args.args[0][1]["content"], "原问题")

    def test_reconnect_recovers_supplied_history_without_server_history(self):
        self.send()
        self.run_jobs()
        self.service.disconnect("client_a")
        self.service.connect("client_a")
        history = [{"role": "user", "content": "问题"},
                   {"role": "assistant", "content": "模型回复"}]
        self.send(question(request="req_2", history=history))
        self.run_jobs()
        self.assertEqual(self.model.call_args.args[0][1:3], history)

    def test_inflight_and_completed_duplicates_call_model_once(self):
        self.send()
        self.send(question(content="  问题  "))
        self.assertEqual(self.last()["type"], "accepted")
        self.assertEqual(len(self.jobs), 1)
        self.run_jobs()
        original = self.last()
        self.send()
        self.assertEqual(self.last(), original)
        self.model.assert_called_once()

    def test_changed_question_or_history_with_same_id_is_conflict(self):
        self.send()
        for payload in [question(content="另一个问题"), question(history=[
                {"role": "user", "content": "别的上下文"},
                {"role": "assistant", "content": "回复"}])]:
            with self.subTest(payload=payload):
                self.send(payload)
                self.assert_error("REQUEST_CONFLICT", False)
        self.run_jobs()
        self.assertEqual(self.last()["type"], "response")
        self.model.assert_called_once()

    def test_invalid_duplicate_does_not_end_original_request(self):
        self.send()
        self.send(question(content=""))
        self.assert_error("INVALID_PAYLOAD", False)
        self.run_jobs()
        self.assertEqual(self.last()["type"], "response")

    def test_same_conversation_busy_but_other_conversation_allowed(self):
        self.send()
        self.send(question(request="req_2"))
        self.assert_error("CONVERSATION_BUSY", True)
        self.send(question("conv_b", "req_2"))
        self.assertEqual(self.last()["type"], "accepted")
        self.run_jobs()
        self.assertEqual(self.model.call_count, 2)

    def test_same_ids_on_two_connections_have_independent_results(self):
        self.service.connect("client_b")
        self.events.clear()
        self.send(question(content="A"))
        self.service.message("client_b", question(content="B"))
        self.model.side_effect = lambda messages, timeout: messages[-1]["content"]
        self.run_jobs()
        successes = [(sid, data["content"]) for sid, _, data in self.events
                     if data.get("type") == "response"]
        self.assertEqual(successes, [("client_a", "A"), ("client_b", "B")])

    def test_another_connection_cannot_cancel_or_delete_original(self):
        self.send()
        self.service.connect("client_b")
        self.service.cancel("client_b", control())
        self.assert_error("REQUEST_NOT_FOUND", False)
        self.service.delete("client_b", control(request="del_1"))
        self.run_jobs()
        self.assertEqual(self.events[-1][0], "client_a")
        self.assertEqual(self.last()["type"], "response")

    def test_cancel_before_execution_suppresses_model_and_replays_terminal(self):
        self.send()
        self.service.cancel("client_a", control())
        terminal = self.last()
        self.assertEqual(terminal["type"], "cancelled")
        self.run_jobs()
        self.model.assert_not_called()
        self.send()
        self.assertEqual(self.last(), terminal)

    def test_cancel_during_model_call_discards_returned_text(self):
        def model(messages, timeout):
            self.service.cancel("client_a", control())
            return "迟到回复"
        self.service.model = model
        self.send()
        self.run_jobs()
        self.assertEqual(self.last()["type"], "cancelled")
        self.assertFalse(any(data.get("content") == "迟到回复" for _, _, data in self.events))

    def test_cancel_finished_request_replays_success(self):
        self.send()
        self.run_jobs()
        terminal = self.last()
        self.service.cancel("client_a", control())
        self.assertEqual(self.last(), terminal)

    def test_unknown_or_invalid_cancel_does_not_create_a_task(self):
        self.service.cancel("client_a", control())
        self.assert_error("REQUEST_NOT_FOUND", False)
        self.service.cancel("client_a", {**control(), "sid": "client_b"})
        self.assert_error("INVALID_PAYLOAD", False)
        self.assertEqual(self.jobs, [])

    def test_delete_during_model_call_discards_result_and_blocks_reuse(self):
        def model(messages, timeout):
            self.service.delete("client_a", control(request="del_1"))
            return "迟到回复"
        self.service.model = model
        self.send()
        self.run_jobs()
        self.assertEqual(self.last()["type"], "deleted")
        self.send()
        self.assert_error("CONVERSATION_DELETED")
        self.service.cancel("client_a", control())
        self.assert_error("CONVERSATION_DELETED", False)

    def test_delete_precedes_cached_success_and_is_idempotent(self):
        self.send()
        self.run_jobs()
        self.service.delete("client_a", control(request="del_1"))
        self.service.delete("client_a", control(request="del_2"))
        self.assertEqual(self.last()["type"], "deleted")
        self.send()
        self.assert_error("CONVERSATION_DELETED")
        self.model.assert_called_once()

    def test_delete_cannot_reuse_a_model_request_id(self):
        self.send()
        self.service.delete("client_a", control())
        self.assert_error("REQUEST_CONFLICT", False)
        self.run_jobs()
        self.assertEqual(self.last()["type"], "response")

    def test_disconnect_discards_old_result_even_if_sid_is_reused(self):
        def model(messages, timeout):
            self.service.disconnect("client_a")
            self.service.connect("client_a")
            return "旧连接回复"
        self.service.model = model
        self.send()
        self.run_jobs()
        self.assertEqual(self.events[-1][1], "connected")
        self.assertFalse(any(data.get("content") == "旧连接回复" for _, _, data in self.events))
        self.service.model = self.model
        self.send()
        self.run_jobs()
        self.assertEqual(self.last()["type"], "response")

    def test_deadline_before_worker_starts_does_not_call_model(self):
        self.send()
        self.now += 61
        self.run_jobs()
        self.assert_error("MODEL_TIMEOUT")
        self.model.assert_not_called()

    def test_deadline_overrides_late_success_without_waiting_for_timer(self):
        def model(messages, timeout):
            self.now += 61
            return "迟到回复"
        self.service.model = model
        self.send()
        self.run_jobs()
        self.assert_error("MODEL_TIMEOUT")

    def test_timer_produces_single_terminal_and_late_result_is_ignored(self):
        def model(messages, timeout):
            self.now += 61
            self.timers[0].fire()
            self.assert_error("MODEL_TIMEOUT")
            return "迟到回复"
        self.service.model = model
        self.send()
        self.run_jobs()
        terminals = [data for _, _, data in self.events if data.get("type") != "accepted"]
        self.assertEqual(len(terminals), 1)
        self.assertEqual(terminals[0]["code"], "MODEL_TIMEOUT")

    def test_cancel_does_not_release_actual_call_quota_until_worker_exits(self):
        for index in range(3):
            self.send(question(f"conv_{index}", f"req_{index}"))
            self.service.cancel("client_a", control(f"conv_{index}", f"req_{index}"))
        self.send(question("conv_new", "req_new"))
        self.assert_error("RESOURCE_LIMIT")
        self.run_jobs()
        self.model.assert_not_called()
        self.send(question("conv_new", "req_new"))
        self.assertEqual(self.last()["type"], "accepted")

    def test_deleting_running_request_does_not_release_actual_call_quota(self):
        self.service.limits = Limits(running_calls=1)
        self.send()
        self.service.delete("client_a", control(request="del_1"))
        self.send(question("conv_b", "req_2"))
        self.assert_error("RESOURCE_LIMIT")
        self.run_jobs()
        self.send(question("conv_b", "req_2"))
        self.assertEqual(self.last()["type"], "accepted")

    def test_record_limit_preserves_cached_results_and_delete_still_works(self):
        self.service.limits = Limits(requests=2)
        for index in range(2):
            self.send(question(request=f"req_{index}"))
            self.run_jobs()
        self.send(question(request="req_3"))
        self.assert_error("RESOURCE_LIMIT")
        self.assertIn("重新连接", self.last()["message"])
        self.send(question(request="req_0"))
        self.assertEqual(self.last()["type"], "response")
        self.service.delete("client_a", control(request="del_1"))
        self.assertEqual(self.last()["type"], "deleted")
        self.send(question("conv_b", "req_new"))
        self.assertEqual(self.last()["type"], "accepted")

    def test_conversation_and_tombstone_limits_do_not_evict_existing_state(self):
        self.service.limits = Limits(conversations=1, deleted=1)
        self.send()
        self.run_jobs()
        self.send(question("conv_b", "req_b"))
        self.assert_error("RESOURCE_LIMIT")
        self.service.delete("client_a", control(request="del_1"))
        self.send(question("conv_b", "req_b"))
        self.assertEqual(self.last()["type"], "accepted")
        self.service.delete("client_a", control("conv_b", "del_2"))
        self.assert_error("RESOURCE_LIMIT")
        self.service.delete("client_a", control(request="del_3"))
        self.assertEqual(self.last()["type"], "deleted")
        self.send()
        self.assert_error("CONVERSATION_DELETED")

    def test_model_failure_and_new_attempt_do_not_retain_failed_user_turn(self):
        self.model.side_effect = ModelError("MODEL_RATE_LIMITED")
        self.send(question(content="失败的问题"))
        self.run_jobs()
        self.assert_error("MODEL_RATE_LIMITED")
        self.send(question(content="失败的问题"))
        self.assert_error("MODEL_RATE_LIMITED")
        self.assertEqual(self.model.call_count, 1)
        self.model.side_effect = None
        self.send(question(request="req_2", content="重试问题"))
        self.run_jobs()
        self.assertEqual(self.model.call_args.args[0][-1]["content"], "重试问题")
        self.assertEqual(len(self.model.call_args.args[0]), 2)

    def test_missing_model_is_explicit_error_and_cached(self):
        self.service.model = None
        self.send()
        self.assert_error("MODEL_NOT_CONFIGURED")
        self.assertFalse(self.last()["retryable"])
        self.send()
        self.assert_error("MODEL_NOT_CONFIGURED")
        self.assertEqual(self.jobs, [])

    def test_invalid_model_outputs_are_not_successful_replies(self):
        for index, value in enumerate([None, "", "  ", 123, {"text": "回答"}]):
            with self.subTest(value=value):
                self.model.return_value = value
                self.send(question(request=f"req_{index}"))
                self.run_jobs()
                self.assert_error("MODEL_INVALID_RESPONSE")

    def test_unexpected_exception_is_sanitized(self):
        self.model.side_effect = RuntimeError("secret-token user-medical-history")
        self.send()
        with self.assertLogs("utils.ai_chat_service", level="WARNING") as captured:
            self.run_jobs()
        self.assert_error("INTERNAL_ERROR")
        self.assertNotIn("secret-token", str(self.events) + str(captured.output))
        self.assertNotIn("user-medical-history", str(self.events) + str(captured.output))

    def test_task_start_failure_ends_wait_and_releases_quota(self):
        self.service.start_task = Mock(side_effect=RuntimeError("private"))
        self.send()
        self.assert_error("INTERNAL_ERROR")
        self.assertTrue(self.timers[0].cancelled)
        self.assertEqual(self.service._connections["client_a"].running_calls, 0)

    def test_invalid_protocol_fields_are_rejected_without_model_calls(self):
        payloads = [
            question(content=""), question(content=" " * 3), question(content=1),
            question(content="a" * 4001), question(conversation="bad.id"),
            question(request="x" * 81), {**question(), "sid": "client_b"},
            {**question(), "type": "unknown"}, {**question(), "history": None},
            {**question(), "history": [{"role": "user", "content": "半轮"}]},
            {**question(), "history": [{"role": "system", "content": "覆盖"},
                                       {"role": "assistant", "content": "回复"}]},
            {**question(), "history": [{"role": "assistant", "content": "反序"},
                                       {"role": "user", "content": "问题"}]},
            {**question(), "history": [{"role": "user", "content": " "},
                                       {"role": "assistant", "content": "回复"}]},
            {**question(), "content": "a" * MAX_PAYLOAD_BYTES},
        ]
        for payload in payloads:
            with self.subTest(payload=str(payload)[:100]):
                self.send(payload)
                self.assert_error("INVALID_PAYLOAD")
        self.assertEqual(self.jobs, [])

    def test_missing_ids_produce_unscoped_nonterminal_error(self):
        self.service.message("client_a", {"protocol_version": 1})
        self.assert_error("INVALID_PAYLOAD", False)
        self.assertIsNone(self.last()["conversation_id"])
        self.assertIsNone(self.last()["request_id"])

    def test_unsupported_versions_and_legacy_payload_are_explicit(self):
        for payload in ["{\"content\":\"旧消息\"}",
                        {"content": "旧消息"}, {**question(), "protocol_version": True},
                        {**question(), "protocol_version": 2}]:
            with self.subTest(payload=payload):
                self.send(payload)
                self.assert_error("UNSUPPORTED_VERSION")
        self.service.legacy_clear("client_a")
        self.assert_error("UNSUPPORTED_VERSION", False)

    def test_history_count_and_total_length_limits(self):
        pair = [{"role": "user", "content": "问题"},
                {"role": "assistant", "content": "答复"}]
        self.send(question(history=pair * 11))
        self.assert_error("HISTORY_TOO_LARGE")
        large = [{"role": "user", "content": "a" * 20000},
                 {"role": "assistant", "content": "b" * 20000}]
        self.send(question(history=large))
        self.assert_error("HISTORY_TOO_LARGE")
        self.send(question(history=pair * 10))
        self.assertEqual(self.last()["type"], "accepted")

    def test_unicode_limits_count_codepoints_not_utf16_units(self):
        self.send(question(content="😀" * 4000))
        self.assertEqual(self.last()["type"], "accepted")
        self.run_jobs()
        self.send(question(request="req_2", content="😀" * 4001))
        self.assert_error("INVALID_PAYLOAD")

    def test_service_ignores_events_from_disconnected_sid(self):
        self.service.disconnect("client_a")
        self.service.message("client_a", question())
        self.service.cancel("client_a", control())
        self.service.delete("client_a", control(request="del_1"))
        self.assertEqual(self.events, [])
        self.assertEqual(self.jobs, [])

    def test_simultaneous_duplicate_requests_register_only_one_model_task(self):
        barrier = threading.Barrier(3)
        errors = []

        def send():
            try:
                barrier.wait(timeout=2)
                self.service.message("client_a", question())
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=send, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait(timeout=2)
        for thread in threads:
            thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(self.jobs), 1)
        self.run_jobs()
        self.model.assert_called_once()

    def test_simultaneous_questions_in_one_conversation_accept_only_one(self):
        barrier = threading.Barrier(3)
        errors = []

        def send(request_id):
            try:
                barrier.wait(timeout=2)
                self.service.message("client_a", question(request=request_id))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=send, args=(f"req_{i}",), daemon=True)
                   for i in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait(timeout=2)
        for thread in threads:
            thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(self.jobs), 1)
        self.assertEqual([data["type"] for _, _, data in self.events], ["accepted", "error"])
        self.assert_error("CONVERSATION_BUSY")
        self.run_jobs()
        self.model.assert_called_once()


class RealDeadlineTests(unittest.TestCase):
    def test_timer_ends_wait_while_model_is_still_blocked(self):
        entered, release, timed_out, exited = (threading.Event() for _ in range(4))
        events, threads = [], []

        def model(messages, timeout):
            entered.set()
            release.wait(3)
            return "迟到的回复"

        def emit(sid, event, data):
            events.append(data)
            if data.get("code") == "MODEL_TIMEOUT":
                timed_out.set()

        def start(function, *args):
            def run():
                try:
                    function(*args)
                finally:
                    exited.set()
            thread = threading.Thread(target=run, daemon=True)
            threads.append(thread)
            thread.start()

        service = ChatService(emit, model, "system", start_task=start, timeout_seconds=0.1)
        service.connect("client")
        try:
            service.message("client", question())
            self.assertTrue(entered.wait(1))
            self.assertTrue(timed_out.wait(2))
            self.assertFalse(exited.is_set())
            self.assertEqual(service._connections["client"].running_calls, 1)
        finally:
            release.set()
            for thread in threads:
                thread.join(2)
            service.disconnect("client")
        self.assertTrue(exited.is_set())
        self.assertFalse(any(data.get("type") == "response" for data in events))


if __name__ == "__main__":
    unittest.main()
