import io
import threading
import unittest
from unittest.mock import patch

import gateway as bot

NOW = 1800000000
EVENT = {
    "type": bot.EVENT,
    "sender_type": "user",
    "sender_id": "owner",
    "chat_type": "p2p",
    "message_type": "text",
    "content": "状态",
    "message_id": "om_test",
    "create_time": str(NOW * 1000),
}
NODE = {
    "space_id": "s",
    "node_token": "abc",
    "obj_token": "xyz",
    "node_type": "origin",
    "title": "论文",
    "obj_type": "docx",
    "has_child": False,
}


class GatewayTests(unittest.TestCase):
    def setUp(self):
        for obj, name, value in [
            (bot, "identity", ("app", "owner")),
            (bot.wiki, "space_id", "s"),
            (bot.time, "time", NOW),
        ]:
            mock = patch.object(obj, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        self.g = bot.Gateway(
            bot.fingerprint("app", "owner", "s"), bot.fingerprint("app", "owner", "")
        )

    def test_deny(self):
        for field, bad in {
            "sender_id": "other",
            "sender_type": "bot",
            "type": "other",
            "chat_type": "group",
            "message_type": "post",
            "message_id": "--flag",
            "content": "x" * 513,
            "create_time": "0",
        }.items():
            self.assertFalse(self.g.accept({**EVENT, field: bad}, NOW))
        for item in (None, [], {}, dict(EVENT, sender_id=None)):
            self.assertFalse(self.g.accept(item, NOW))
        self.assertFalse(self.g.accept(EVENT, NOW + 301))

    def test_binding(self):
        with self.assertRaises(RuntimeError):
            bot.Gateway("pin", "wrong")
        with (
            patch.object(bot, "identity", return_value=("app", "another")),
            self.assertRaises(RuntimeError),
        ):
            self.g.handle(EVENT)

    @patch.dict("os.environ", TINYDU_PROFILE="test")
    @patch.object(bot.subprocess, "run")
    @patch.object(bot, "query", return_value="@private")
    def test_reply_once(self, query, run):
        run.return_value.returncode = 0
        with patch("builtins.print") as log:
            self.g.handle(dict(EVENT, content="/tinydu 目录"))
            self.g.handle(dict(EVENT, content="/tinydu 目录"))
        run.assert_called_once()
        args = run.call_args.args[0]
        self.assertIn("bot", args)
        self.assertIn("om_test", args)
        self.assertNotIn("@private", args)
        self.assertEqual(run.call_args.kwargs["input"], b"@private")
        log.assert_called_once_with("reply accepted", flush=True)

    def test_limit(self):
        for i in range(13):
            self.assertEqual(
                self.g.accept(dict(EVENT, message_id="om_" + str(i)), NOW), i < 12
            )
        self.assertTrue(self.g.accept(EVENT, NOW + 61))

    @patch.object(bot.wiki, "children", return_value=[NODE])
    @patch.object(bot.wiki, "call")
    def test_only_local_origin(self, fetch, children):
        self.assertEqual(bot.query("目录", "s"), "· 论文")
        self.assertEqual(bot.query("$(id)", "s"), bot.HELP)
        self.assertEqual(bot.query("阅读 其他", "s"), bot.HELP)
        for other in [dict(NODE, space_id="other"), dict(NODE, node_type="shortcut")]:
            children.return_value = [other]
            self.assertEqual(bot.query("阅读 论文", "s"), bot.ERROR)
        fetch.assert_not_called()
        children.return_value = [NODE]
        fetch.return_value = {"document": {"content": "示例"}}
        self.assertIn("示例", bot.query("大纲 论文", "s"))
        self.assertEqual(fetch.call_args.args[-2:], ("--scope", "outline"))

    def test_ready(self):
        ready = threading.Event()
        bot.watch(io.BytesIO(b"unrelated\n"), ready)
        self.assertFalse(ready.is_set())
        bot.watch(io.BytesIO(f"[event] ready event_key={bot.EVENT}\n".encode()), ready)
        self.assertTrue(ready.is_set())

    @patch.dict("os.environ", TINYDU_PROFILE="test")
    @patch.object(bot.subprocess, "run")
    @patch.object(bot.subprocess, "Popen")
    def test_event_stream(self, start, send):
        proc = start.return_value
        proc.stderr = io.BytesIO(f"[event] ready event_key={bot.EVENT}\n".encode())
        items = [dict(EVENT, sender_id="other"), EVENT, EVENT]
        proc.stdout = io.BytesIO(
            b"invalid\n" + b"".join(bot.json.dumps(x).encode() + b"\n" for x in items)
        )
        send.return_value.returncode = 0
        with (
            patch("builtins.print"),
            self.assertRaisesRegex(RuntimeError, "stream closed"),
        ):
            bot.serve(self.g)
        proc.stdin.close.assert_called_once()
        send.assert_called_once()
        self.assertIn("TinyDu 在线", send.call_args.kwargs["input"].decode())

    @patch.object(bot.subprocess, "run")
    @patch.object(bot.wiki, "space_id", side_effect=["s", "another"])
    def test_change_before_reply(self, space, send):
        with (
            patch.object(bot, "query", return_value="private"),
            patch.object(self.g, "reply") as reply,
        ):
            self.g.handle(dict(EVENT, content="/tinydu 目录"))
            reply.assert_called_once_with("om_test", bot.ERROR)
        send.assert_not_called()

    def test_chat_never_accesses_wiki(self):
        self.g.dialog.enabled = True
        with (
            patch.object(bot.wiki, "space_id", side_effect=AssertionError) as space,
            patch.object(bot, "query") as wiki_query,
            patch.object(bot.dialog, "ask", return_value="answer") as ask,
            patch.object(self.g, "reply") as reply,
        ):
            done = threading.Event()
            reply.side_effect = lambda *_: done.set()
            for i, text in enumerate(
                ["/new demo", "/status", "/list", "阅读 论文", "/typo", "/tinydu"]
            ):
                self.g.handle(dict(EVENT, content=text, message_id=f"om_cmd{i}"))
            ask.assert_not_called()
            done.clear()
            self.g.handle(dict(EVENT, content="hello"))
            self.assertTrue(done.wait(2))
            self.assertEqual(ask.call_args.args[:2], ([], "hello"))
            space.assert_not_called()
            wiki_query.assert_not_called()

    def test_wiki_never_calls_model_or_saves(self):
        self.g.dialog.enabled = True
        with (
            patch.object(bot, "query", return_value="private") as query,
            patch.object(bot.dialog, "ask") as ask,
            patch.object(self.g, "reply") as reply,
        ):
            self.g.handle(dict(EVENT, content="/TinyDu 目录 论文"))
            query.assert_called_once_with("目录 论文", "s")
            reply.assert_called_once_with("om_test", "private")
            self.assertFalse(self.g.dialog.sessions[1].history)
            ask.assert_not_called()
