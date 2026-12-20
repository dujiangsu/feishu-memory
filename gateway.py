"""Owner-only Feishu event gateway. Separate general chat from explicit, read-only Wiki requests."""

import argparse
import collections
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / ".agents/skills/tinydu"))
import wiki

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dialog

EVENT = "im.message.receive_v1"
HELP = """TinyDu · 知识库只读查询
/tinydu 目录
/tinydu 目录 科研项目
/tinydu 大纲 论文/阅读笔记/阅读笔记模板
/tinydu 阅读 科研项目/项目名
/tinydu 查找 科研项目/关键词
使用完整标题，以 / 分隔层级。查询结果不会进入模型对话。"""
ERROR = "未能完成查询。请检查标题、飞书授权和访问范围。"


def cli(*args):
    return ["lark-cli", "--profile", os.environ["TINYDU_PROFILE"], *args]


def identity():
    raw = subprocess.check_output(
        cli("auth", "status", "--json"), timeout=20, stderr=subprocess.DEVNULL
    )
    data = json.loads(raw)
    user = data["identities"]["user"]
    if not (
        user["available"]
        and data["identities"]["bot"]["available"]
        and re.fullmatch(r"ou_[A-Za-z0-9_-]+", user["openId"])
        and data["appId"]
    ):
        raise RuntimeError("identity unavailable")
    return data["appId"], user["openId"]


def fingerprint(app, owner, space):
    return hashlib.sha256(json.dumps([app, owner, space]).encode()).hexdigest()


def validated(item, sid):
    return (
        item["space_id"] == sid
        and item["node_type"] == "origin"
        and re.fullmatch(r"[a-zA-Z0-9]+", item["node_token"])
    )


def query(text, sid):
    if text in ("帮助", "你好", "/help", "help"):
        return HELP
    if text in ("状态", "/status", "ping"):
        return "TinyDu 在线 · 本人私聊 · 飞书只读查询"
    if text in wiki.MODULES:
        text = "目录 " + text
    action, _, path = text.partition(" ")
    if action not in ("目录", "大纲", "阅读", "查找"):
        return HELP
    parts = [s.strip() for s in path.split("/")] if path else []
    if len(parts) > 8 or "" in parts:
        return HELP
    term = ""
    if action == "查找":
        if not parts:
            return HELP
        term = parts.pop().casefold()
    if parts and parts[0] not in wiki.MODULES:
        return HELP
    node = None
    for part in parts:
        node = wiki.unique(wiki.children(sid, node), "title", part)
        if not validated(node, sid):
            return ERROR
    if action in ("目录", "查找"):
        rows = [
            x["title"]
            for x in wiki.children(sid, node)
            if validated(x, sid)
            and term in x["title"].casefold()
            and (node or x["title"] in wiki.MODULES)
        ]
        return "\n".join("· " + s for s in rows) or "没有匹配的子页。"
    if not node:
        return HELP
    url = "https://www.feishu.cn/wiki/" + node["node_token"]
    if node["obj_type"] != "docx":
        return url
    scope = ["--scope", "outline"] if action == "大纲" else []
    doc = wiki.call(
        "docs", "+fetch", "--doc", node["obj_token"], "--doc-format", "markdown", *scope
    )["document"]
    content = re.sub(r"</?(?:title|fragment)(?: [^>]*)?>", "", doc["content"]).strip()
    return url + "\n" + content


class Gateway:
    def __init__(self, pin, owner_pin, chat=False):
        self.app, self.owner = identity()
        self.pin = pin
        self.dialog = dialog.Dialog(chat)
        if fingerprint(self.app, self.owner, "") != owner_pin:
            raise RuntimeError("binding mismatch")
        self.seen = collections.OrderedDict()
        self.recent = collections.deque()

    def accept(self, e, now):
        if not isinstance(e, dict) or (
            e.get("type") != EVENT
            or e.get("sender_type") != "user"
            or e.get("sender_id") != self.owner
            or e.get("chat_type") != "p2p"
            or e.get("message_type") != "text"
        ):
            return False
        mid, sent, text = (e.get(k) for k in ("message_id", "create_time", "content"))
        if not all(isinstance(s, str) for s in (mid, sent, text)):
            return False
        if not re.fullmatch(r"om_[A-Za-z0-9_-]{1,100}", mid) or mid in self.seen:
            return False
        if (
            not re.fullmatch(r"[0-9]{13}", sent)
            or not -30 <= now - int(sent) / 1000 <= 300
        ):
            return False
        if not 0 < len(text.strip()) <= 512:
            return False
        while self.recent and now - self.recent[0] >= 60:
            self.recent.popleft()
        if len(self.recent) >= 12:
            return False
        self.recent.append(now)
        self.seen[mid] = now
        while self.seen and now - next(iter(self.seen.values())) > 360:
            self.seen.popitem(last=False)
        return True

    def handle(self, event):
        if not self.accept(event, time.time()):
            return
        if identity() != (self.app, self.owner):
            raise RuntimeError("binding changed")
        text = event["content"].strip()
        parts = text.split(maxsplit=1)
        command = parts[0].casefold()
        if command == "/tinydu":
            if len(parts) == 1:
                answer = HELP
            else:
                try:
                    sid = wiki.space_id()
                    if fingerprint(self.app, self.owner, sid) != self.pin:
                        raise RuntimeError("space binding changed")
                    answer = query(parts[1], sid)
                    if wiki.space_id() != sid:
                        raise RuntimeError("space changed")
                except (
                    KeyError,
                    ValueError,
                    OSError,
                    RuntimeError,
                    subprocess.SubprocessError,
                ):
                    answer = ERROR
        elif (
            command in ("目录", "阅读", "查找", "大纲", "tinydu", "$tinydu")
            or text in wiki.MODULES
        ):
            # Old private commands must never fall through to the model.
            answer = HELP
        else:
            mid = event["message_id"]
            answer = self.dialog.handle(text, lambda result: self.reply(mid, result))
        if answer is not None:
            self.reply(event["message_id"], answer)

    def reply(self, mid, answer):
        try:
            if identity() != (self.app, self.owner):
                return
            self._send(mid, answer)
        except (
            KeyError,
            ValueError,
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
        ):
            print("reply failed", flush=True)

    def _send(self, mid, answer):
        if len(answer) > 2700:
            answer = answer[:2700] + "\n…已截断，请打开原页查看。"
        key = hashlib.sha256(mid.encode()).hexdigest()[:40]
        sent = subprocess.run(
            cli(
                "im",
                "+messages-reply",
                "--as",
                "bot",
                "--message-id",
                mid,
                "--idempotency-key",
                key,
                "--text",
                "-",
            ),
            check=False,
            input=answer.encode(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        print("reply failed" if sent.returncode else "reply accepted", flush=True)


def watch(stream, ready):
    for line in stream:
        if line.strip() == f"[event] ready event_key={EVENT}".encode():
            ready.set()


def serve(gateway):
    # Keep stdin open. lark-cli interprets EOF as a graceful shutdown.
    proc = subprocess.Popen(
        cli("event", "consume", EVENT, "--as", "bot"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    ready = threading.Event()
    threading.Thread(target=watch, args=(proc.stderr, ready), daemon=True).start()
    try:
        for _ in range(45):
            if ready.wait(1):
                break
            if proc.poll() is not None:
                raise RuntimeError("listener exited")
        else:
            raise RuntimeError("listener timeout")
        print("event listener ready", flush=True)
        for line in proc.stdout:
            if len(line) > 65536:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            gateway.handle(event)
        raise RuntimeError("event stream closed")
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--enroll", action="store_true")
    args = parser.parse_args()
    if not os.getenv("TINYDU_PROFILE"):
        parser.error("请指定 TINYDU_PROFILE")
    if args.enroll:
        app, owner = identity()
        print(fingerprint(app, owner, wiki.space_id()), fingerprint(app, owner, ""))
        return
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    serve(
        Gateway(
            os.environ["TINYDU_BINDING"],
            os.environ["TINYDU_OWNER_BINDING"],
            os.getenv("TINYDU_CHAT") == "1",
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - never log private exception details
        sys.exit("Gateway stopped. Check identity, private space and event connection.")
