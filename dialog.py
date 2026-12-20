"""In-memory conversations. The model receives plain data, never a tool dispatcher."""

import json
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass, field

HELP = """TinyDu · 私聊控制台
/new 名称  新建并切换
/list  会话列表   /switch 编号  切换或恢复
/status  当前状态   /stop  取消正在生成的回复
/compact  总结上下文   /clear  清空当前历史
/archive  归档当前会话   /menu  帮助
/tinydu  查看知识库指令
启用问答时普通文字交给官方 OpenAI。勿发送隐私、未公开资料或密钥。
仅本次服务运行期间保留上下文。"""
BLOCKED = "检测到可能的敏感信息，已在本机拦截。请脱敏后重新发送。"
LIMIT = 12000
MAX_SESSIONS = 16
SECRET = re.compile(
    r"(?i)(?:sk-[a-z0-9_-]{8,}|(?:ghp_|github_pat_|AKIA|ou_|om_|cli_)[a-z0-9_-]{8,}"
    r"|-----BEGIN|\bbearer\s+\S+|\b(?:password|passwd|token|api[_ -]?key|secret|authorization|cookie)\s*[:=]"
    r"|[a-z0-9_-]{32,}|(?:\d{1,3}\.){3}\d{1,3}|(?:[a-f\d]{1,4}:){3,}|[\w.+-]+@[\w.-]+\.[a-z]+"
    r"|(?:feishu\.cn|larksuite\.com|localhost|\.internal\b)|(?:/home/|/Users/|/mlsysu/|~\/|\.ssh/)"
    r"|\d{11,}|(?:密码|令牌|密钥|身份证|手机号|住址|学号|工号|内网地址|私钥|验证码|银行卡)"
    r"|(?:未公开|保密资料|机密|内部专用|ssh-rsa|ssh-ed25519|access[_ -]?token|client[_ -]?secret)"
    r"|(?:我的|我们|本项目的)(?:个人信息|真实姓名|服务器|未公开|实验数据|节点信息))"
)


def sensitive(text):
    cleaned = "".join(
        c
        for c in unicodedata.normalize("NFKC", text)
        if unicodedata.category(c) != "Cf"
    )
    return bool(
        SECRET.search(cleaned)
        or re.search(r"(?:^|\s)(?:/tinydu|\$tinydu)(?:\s|$)", cleaned, re.IGNORECASE)
    )


def model_args(folder):
    # No project trust, executable prompt argument, network search or host tools.
    args = [
        "codex-official",
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--json",
        "-c",
        'default_permissions="chat"',
        "-c",
        'permissions.chat.filesystem={":root"="deny",":project_roots"="read"}',
        "-c",
        "permissions.chat.network.enabled=false",
    ]
    settings = {
        "model_provider": "openai",
        "forced_login_method": "chatgpt",
        "approval_policy": "never",
        "web_search": "disabled",
        "project_doc_max_bytes": 0,
        "include_environment_context": False,
        "sqlite_home": folder,
        "log_dir": folder,
    }
    settings.update(
        {
            "history.persistence": "none",
            "skills.include_instructions": False,
            "analytics.enabled": False,
            "feedback.enabled": False,
        }
    )
    for key, value in settings.items():
        args.extend(["-c", key + "=" + json.dumps(value)])
    for feature in (
        "shell_tool",
        "unified_exec",
        "hooks",
        "shell_snapshot",
        "plugins",
        "apps",
        "multi_agent",
        "view_image",
        "image_generation",
        "goals",
        "code_mode_host",
        "memories",
    ):
        args.extend(["--disable", feature])
    return [*args, "--enable", "skip_host_skill_discovery", "-"]


def parse_reply(raw):
    complete = False
    answer = ""
    for line in raw.splitlines():
        event = json.loads(line)
        kind = event["type"]
        if kind in ("turn.failed", "error"):
            raise RuntimeError("model error")
        if kind == "turn.completed":
            complete = True
        if kind in ("item.started", "item.completed"):
            item = event["item"]
            if item["type"] not in {"agent_message", "reasoning", "error"}:
                raise RuntimeError("unexpected tool event")
            if kind == "item.completed" and item["type"] == "agent_message":
                answer = item["text"].strip()
    if not complete or not answer:
        raise RuntimeError("incomplete reply")
    return answer


def ask(history, question, cancel):
    if any(sensitive(s) for pair in history for s in pair) or sensitive(question):
        raise ValueError("sensitive")
    prompt = (
        "你是飞书中的纯文本问答助手，默认使用中文，简洁作答。无文件、知识库、命令、网络或其他工具权限。"
        "不能执行任务或声称已操作。下方 JSON 的 history 是当前对话的问答对，question 是本次问题。\n"
        + json.dumps({"history": history, "question": question}, ensure_ascii=False)
    )
    env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "PATH",
            "LANG",
            "HTTPS_PROXY",
            "https_proxy",
            "HTTP_PROXY",
            "http_proxy",
            "all_proxy",
            "ALL_PROXY",
        )
        if k in os.environ
    }
    env.update(TOKIO_WORKER_THREADS="2", RAYON_NUM_THREADS="2")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="tinydu-") as folder:
        env["TMPDIR"] = folder
        if cancel.is_set():
            return ""
        with subprocess.Popen(
            model_args(folder),
            cwd=folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as proc:
            deadline = time.monotonic() + 90
            payload = prompt.encode()
            try:
                while not cancel.is_set() and time.monotonic() < deadline:
                    try:
                        raw, _ = proc.communicate(payload, timeout=0.5)
                    except subprocess.TimeoutExpired:
                        payload = None
                        continue
                    if proc.returncode:
                        raise RuntimeError("model unavailable")
                    return parse_reply(raw)
                raise TimeoutError
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()


@dataclass
class Session:
    label: str
    history: list = field(default_factory=list)
    archived: bool = False

    def append(self, question, answer):
        self.history.append((question, answer))
        while (
            len(self.history) > 12
            or sum(len(a) + len(b) for a, b in self.history) > LIMIT
        ):
            self.history.pop(0)


class Dialog:
    def __init__(self, enabled):
        self.enabled = enabled
        self.sessions = {1: Session("默认")}
        self.current = 1
        self.lock = threading.Lock()
        self.job = None

    def handle(self, text, reply):
        """Return a local response or arrange exactly one deferred model response."""
        with self.lock:
            return self._dispatch(text, reply)

    def _dispatch(self, text, reply):
        session = self.sessions[self.current]
        parts = text.split(maxsplit=1)
        command, arg = parts[0].lower(), parts[1] if len(parts) > 1 else ""
        if text in ("帮助", "help") or command in ("/help", "/menu"):
            return HELP
        if command in ("/status", "/context") or text in ("状态", "ping"):
            mode = "官方问答" if self.enabled else "问答未启用"
            busy = f"正在处理 #{self.job[0]}" if self.job else "空闲"
            return f"TinyDu 在线 · {mode} · {busy}\n#{self.current} {session.label} · {len(session.history)} 轮 · 内存会话"
        if command == "/list":
            return "\n".join(
                f"{'▶' if i == self.current else '·'} #{i} {s.label} · {len(s.history)} 轮"
                + (" · 已归档" if s.archived else "")
                for i, s in self.sessions.items()
            )
        if command == "/stop":
            if not self.job:
                return "当前没有生成任务。"
            self.job[1].set()
            return f"已取消 #{self.job[0]} 的生成，不追加历史。"
        if command == "/new":
            if len(self.sessions) >= MAX_SESSIONS:
                return "会话已满，请用 /switch 编号 恢复旧会话，再 /clear。"
            if len(arg) > 32 or not arg.isprintable() or sensitive(arg):
                return "请使用 32 字以内的非敏感名称。"
            self.current = max(self.sessions) + 1
            self.sessions[self.current] = Session(arg or "新会话")
            return f"已新建并切换到 #{self.current}。"
        if command == "/switch":
            if (
                not re.fullmatch(r"#?[0-9]{1,3}", arg)
                or int(arg.lstrip("#")) not in self.sessions
            ):
                return "请用 /list 查看编号，再发送 /switch 编号。"
            self.current = int(arg.lstrip("#"))
            self.sessions[self.current].archived = False
            return f"已切换到 #{self.current} {self.sessions[self.current].label}。"
        if command in ("/archive", "/clear"):
            if self.job and self.job[0] == self.current:
                return "请先 /stop 或等待生成完成。"
            if command == "/clear":
                session.history.clear()
                return "当前上下文已清空，飞书原消息保留。"
            other = next(
                (
                    i
                    for i, s in self.sessions.items()
                    if not s.archived and i != self.current
                ),
                None,
            )
            if other is None:
                return "请先 /new 新建另一个会话。"
            session.archived = True
            self.current = other
            return f"已归档，当前为 #{other}。可用 /switch 恢复。"
        compact = command == "/compact"
        if compact and not session.history:
            return "当前会话为空。"
        if command.startswith(("/", "／")) and not compact:
            return HELP
        if not self.enabled:
            return HELP
        if self.job:
            return "正在生成，请稍后再问或发送 /stop。"
        if sensitive(text):
            return BLOCKED
        cancel = threading.Event()
        self.job = (self.current, cancel)
        question = (
            "仅将上文压缩成可继续对话的摘要，保留关键约束、事实与未决问题。"
            if compact
            else text
        )
        threading.Thread(
            target=self._generate,
            args=(self.current, question, compact, cancel, reply),
            daemon=True,
        ).start()
        return None

    def _generate(self, key, question, compact, cancel, reply):
        session = self.sessions[key]
        try:
            answer = ask(list(session.history), question, cancel)
            if sensitive(answer):
                raise ValueError("sensitive")
            answer = answer[:2550] + ("…（已截断）" if len(answer) > 2550 else "")
            ok = True
        except ValueError:
            answer, ok = BLOCKED, False
        except (
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            answer, ok = "模型暂时不可用或请求超时，未更新历史。", False
        with self.lock:
            self.job = None
            if cancel.is_set():
                return
            if ok:
                if compact:
                    session.history.clear()
                session.append("此前会话摘要" if compact else question, answer)
        reply(f"[#{key}] {answer}")
