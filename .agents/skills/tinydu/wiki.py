"""Read-only navigation for a private Feishu Wiki."""
import argparse
import json
import os
import subprocess
import sys

MODULES = ("论文", "科研项目", "实验室管理", "持久静态数据")


def call(*args):
    cmd = ["lark-cli"]
    if os.getenv("TINYDU_PROFILE"):
        cmd.extend(["--profile", os.environ["TINYDU_PROFILE"]])
    result = subprocess.run([*cmd, *args, "--as", "user", "--format", "json"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", timeout=90)
    if result.returncode:
        raise RuntimeError("飞书调用失败，请检查当前 profile、登录状态及权限")
    data = json.loads(result.stdout)
    if data.get("ok") is not True or data.get("identity") != "user":
        raise RuntimeError("无法验证飞书用户身份或请求结果")
    return data["data"]


def listing(kind, *args):
    key = "spaces" if kind == "space" else "nodes"
    data = call("wiki", f"+{kind}-list", *args, "--page-all", "--page-limit", "0")
    if data.get("has_more"):
        raise RuntimeError("目录分页未完成")
    return data[key]


def unique(items, field, name):
    matches = [item for item in items if item[field] == name]
    if len(matches) != 1:
        raise RuntimeError(f"{name} 匹配到 {len(matches)} 项，请核对空间、路径或重名")
    return matches[0]


def space_id():
    spaces = listing("space")
    sid = os.getenv("TINYDU_SPACE_ID")
    space = unique(spaces, "space_id", sid) if sid else unique(spaces, "name", "TinyDu")
    if space["visibility"] != "private":
        raise RuntimeError("仅连接私有知识库")
    return space["space_id"]


def children(sid, node=None):
    args = ["--space-id", sid]
    if node:
        if node["node_type"] != "origin" or node["space_id"] != sid:
            raise RuntimeError("停止跨空间或快捷方式访问")
        if not node["has_child"]:
            return []
        args.extend(["--parent-node-token", node["node_token"]])
    return listing("node", *args)


def show(nodes):
    for node in nodes:
        print(f'{node["title"]}  [{node["obj_type"]}]  https://www.feishu.cn/wiki/{node["node_token"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "ls", "outline", "read"])
    parser.add_argument("path", nargs="*", help="每一级标题作为一个参数，含空格时加引号")
    args = parser.parse_args()
    if args.action == "check" and args.path:
        parser.error("check 无需指定路径")
    if args.action in ("read", "outline") and not args.path:
        parser.error("请指定文档路径")
    sid = space_id()
    node = None
    for title in args.path:
        node = unique(children(sid, node), "title", title)
    if args.action == "ls":
        show(children(sid, node))
    elif args.action == "check":
        roots = children(sid)
        for title in MODULES:
            item = unique(roots, "title", title)
            if item["node_type"] != "origin" or item["space_id"] != sid:
                raise RuntimeError(f"请核对 {title} 的来源")
        if len(roots) != len(MODULES):
            raise RuntimeError("存在额外的根节点，请运行 ls 核对")
        print("已连接私有知识库，四个模块检查通过")
    else:
        if (node["obj_type"] != "docx" or node["node_type"] != "origin"
                or node["space_id"] != sid):
            raise RuntimeError("仅支持本空间原生 docx，其他类型请用对应飞书技能")
        scope = ["--scope", "outline"] if args.action == "outline" else []
        doc = call("docs", "+fetch", "--doc", node["obj_token"],
                   "--doc-format", "markdown", *scope)["document"]
        print(doc["content"])


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.TimeoutExpired, KeyError, ValueError) as err:
        sys.exit(f"TinyDu 连接或读取失败，请检查 lark-cli 和路径。{err}")
