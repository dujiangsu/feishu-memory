import json
import threading
import unittest
from unittest.mock import patch

import dialog


class Conversations(unittest.TestCase):
    def setUp(self):
        self.d = dialog.Dialog(True)

    def send(self, text):
        answers = []
        ready = threading.Event()

        def reply(result):
            answers.append(result)
            ready.set()

        immediate = self.d.handle(text, reply)
        if immediate is not None:
            return immediate
        self.assertTrue(ready.wait(2))
        return answers[0]

    @patch.object(dialog, "ask", return_value="ok")
    def test_isolation_restore_compact_clear(self, ask):
        self.send("first")
        self.send("/new second")
        self.send("another")
        self.assertEqual(ask.call_args.args[0], [])
        self.send("/archive")
        self.assertIn("已归档", self.send("/list"))
        self.send("next")
        self.assertEqual(ask.call_args.args[0], [("first", "ok")])
        self.send("/compact")
        self.assertEqual(len(self.d.sessions[1].history), 1)
        self.send("/switch #2")
        self.assertEqual(self.d.sessions[2].history, [("another", "ok")])
        self.send("/clear")
        self.assertEqual(self.d.sessions[2].history, [])
        self.assertIn("编号", self.send("/switch 0"))

    @patch.object(dialog, "ask")
    def test_cancel_and_late_result(self, ask):
        entered = threading.Event()
        release = threading.Event()
        workers = []

        def wait(*_):
            workers.append(threading.current_thread())
            entered.set()
            release.wait(2)
            return "stale"

        ask.side_effect = wait
        self.assertIsNone(self.d.handle("question", self.fail))
        self.assertTrue(entered.wait(2))
        self.assertIn("/stop", self.send("busy"))
        self.assertIn("取消", self.send("/stop"))
        release.set()
        workers[0].join(2)
        self.assertFalse(self.d.sessions[1].history)
        self.assertIsNone(self.d.job)

    @patch.object(dialog, "ask")
    def test_filter(self, ask):
        for text in (
            "password=example",
            "me@example.org",
            "192.0.2.1",
            "内容 /tinydu 阅读",
            "https://example.feishu.cn/wiki/demo",
            "身份证",
            "sk-" + "x" * 15,
        ):
            self.assertEqual(self.send(text), dialog.BLOCKED)
        self.assertEqual(self.send("/unknown"), dialog.HELP)
        ask.assert_not_called()
        self.assertEqual(dialog.Dialog(False).handle("hello", self.fail), dialog.HELP)

    @patch.object(dialog, "ask", side_effect=TimeoutError)
    def test_timeout(self, ask):
        self.assertIn("超时", self.send("hello"))
        self.assertFalse(self.d.sessions[1].history)

    def test_bounds(self):
        s = dialog.Session("a")
        for _ in range(40):
            s.append("q", "a" * 2000)
        self.assertEqual(len(s.history), 5)

    def test_no_executable_output(self):
        args = dialog.model_args("/dev/shm/example")
        self.assertIn("--ephemeral", args)
        self.assertIn("shell_tool", args)
        self.assertIn('approval_policy="never"', args)
        self.assertIn("permissions.chat.network.enabled=false", args)
        self.assertEqual(args[-1], "-")
        bad = json.dumps(
            {"type": "item.started", "item": {"type": "command_execution"}}
        ).encode()
        with self.assertRaises(RuntimeError):
            dialog.parse_reply(bad)
        with self.assertRaises(RuntimeError):
            dialog.parse_reply(b'{"type":"turn.completed"}')
