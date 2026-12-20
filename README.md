# TinyDu · Codex × 飞书

Codex 负责定位、整理和更新知识，飞书保存唯一正文，Git 分发可迁移的操作规则和工具。项目内通过 AGENTS.md 启动，其他仓库通过 `$tinydu` 调用。无需 Claude Code、后台钩子、全库镜像或 Python 第三方库。

## 换一台机器

适用于 macOS / Linux / WSL，准备 Git、Bash、Python 3.9+ 和 Codex。缺少 lark-cli 时需要 Node.js LTS 与 npm，脚本会调用飞书官方安装器。

```bash
git clone --branch tinydu-codex --single-branch https://github.com/dujiangsu/feishu-memory.git TinyDu
cd TinyDu
bash setup.sh --global
```

只在当前仓库用时省略 `--global`。全局安装在 `~/.agents/skills/tinydu` 建立符号链接，保留克隆目录，重新打开 Codex 会话。已有同名安装不会被覆盖。更新时在本仓库执行 `git pull --ff-only`。默认分支 main 仍为原工具。

### 首次登录

已登录同一飞书账号且检查通过即可使用。新设备需在自己的终端完成授权，Git 不携带登录态。优先复用已有飞书应用，按以下 Bash 示例输入应用信息。已配置应用时跳过前四行，若使用默认 profile 可省略第一行和后续 --profile 参数。

```bash
export TINYDU_PROFILE=tinydu
read -rp 'App ID: ' app_id
read -rsp 'App Secret: ' secret && echo
printf '%s' "$secret" | lark-cli config init --name "$TINYDU_PROFILE" --app-id "$app_id" --app-secret-stdin --brand feishu
unset secret
lark-cli --profile "$TINYDU_PROFILE" auth login --domain docs,drive,wiki
bash setup.sh --global
```

使用自定义 profile 时让启动 Codex 的环境也设置 TINYDU_PROFILE。没有应用时可通过 `lark-cli config init --name tinydu --new` 创建，按终端提示授权。论文表操作按 lark-base 提示另行授权。缺少官方飞书技能时执行 `npx @larksuite/cli@latest install`。

工具在当前账号下精确匹配私有知识库 TinyDu。同名空间可设置环境变量 TINYDU_SPACE_ID 指定数字 ID。检查只读，不会新建空间或移动文档。若连接其他空白私有库，先按下表建立四个同名根页面。

## 日常管理

| 模块 | 维护单位 | 对 Codex 说 |
| --- | --- | --- |
| 论文 | 每篇论文一条表记录，关联笔记和主题 | 查一下这篇论文是否已收录，按阅读笔记模板起草摘要 |
| 科研项目 | 每项目一个首页，实验按日期追加 | 把本次实验结论和证据写入对应项目，更新下一步 |
| 实验室管理 | 会议记录和长期流程分开 | 从组会纪要提取未完成事项，按负责人汇总 |
| 持久静态数据 | 稳定事实原地更新，保留核验日期 | 查询开发机用途和工具版本，列出需要核验的项 |

同一事实只维护一处。项目引用论文、节点或会议原链接。结题项目保留首页并标记状态。会后核对行动项，环境变化时更新静态数据。用户明确提出写入后，Codex 使用官方飞书技能修改并回读验证。旧版协作页面仅供参考。

## 手动检查

```bash
python3 .agents/skills/tinydu/wiki.py ls
python3 .agents/skills/tinydu/wiki.py ls 论文
python3 .agents/skills/tinydu/wiki.py outline 论文 阅读笔记 阅读笔记模板
python3 .agents/skills/tinydu/wiki.py read 科研项目
python3 -m unittest discover -s tests
```

脚本只读，输出可能含私人信息，请勿提交。空间结构检查与单页读取分开，检查成功不代表拥有全部文档的编辑权限。

## 飞书私聊机器人

在 Linux 用户会话中运行 `gateway.py`。网关通过 lark-cli 的 WebSocket 长连接接收事件，不开放入站端口。空闲时不调用模型。普通文字可选择使用官方 ChatGPT 登录的 Codex 问答。只有明确发送 `/tinydu 子命令` 时才查询飞书知识库，查询与模型上下文相互独立。桌面 Codex 仍可单独使用 TinyDu 技能。

### 安装和验证

1. 准备 systemd 用户服务、Python 3.9+ 和 lark-cli（已验证 1.0.101）。服务在 `~/.local/bin`、`/usr/local/bin` 和 `/usr/bin` 查找程序，使用 `/usr/bin/python3`。安装路径只接受英文字母、数字、斜线、点、下划线和短横线。
2. 登录一个专用飞书 profile，核对它绑定的本人账号可以读取唯一的私有 TinyDu 知识库。安装前先确认应用与账号。机器人可用范围建议仅本人。使用同一应用下的用户身份读知识库、机器人身份收发消息。
3. 在飞书开放平台启用机器人能力，授予应用身份 `im:message.p2p_msg:readonly` 和 `im:message:send_as_bot`。按需申请最小只读 Wiki、文档权限。仅在你授权机器人回复本人私聊且集群允许时，运行下面的安装命令。一个应用只保留一个接收实例。
4. 在应用的事件与回调配置选择长连接，添加接收消息事件 `im.message.receive_v1`，保存并发布生效。平台要求先建立连接时，在安装服务后完成订阅。
5. 用绑定的飞书账号私聊该应用，发送「/status」和「/tinydu 目录」。监听就绪只证明本机消费者已启动。收到这两条回复才能验证端到端收发。

```bash
export TINYDU_PROFILE=tinydu  # 改为已登录的 profile 名
# 新部署默认关闭普通问答。本人授权非敏感普通对话发给官方模型后再设为 1。
export TINYDU_CHAT=1
bash deploy/install.sh
systemctl --user is-active tinydu
journalctl --user -u tinydu -n 10 -o cat
lark-cli --profile "$TINYDU_PROFILE" event status --current --json
loginctl show-user "$USER" -p Linger
```

启用问答时，服务的 PATH 里需要有 `codex-official`，调用官方 Codex CLI（验证版本 0.177.4），支持 `login status` 和 `exec`。如果只有官方二进制，且已用 ChatGPT 登录，可在个人目录为它建立同名软链接。不要覆盖已有程序或链接到第三方网关。先执行 `codex-official login status` 检查身份。服务需要可用的 Linux tmpfs `/dev/shm` 和官方服务网络连接。变更部署时请显式指定 `TINYDU_CHAT=1`，指定 0 可恢复纯指令模式。

### 私聊操作

| 私聊内容 | 返回结果 |
| --- | --- |
| 普通问题 | 在当前会话中回答，回复带会话编号 |
| /menu 或 /help | 指令说明 |
| /new 论文讨论 | 新建并进入独立会话 |
| /list | 当前标记、编号、名称、轮数与归档状态 |
| /switch 1 | 切换或恢复已归档会话 |
| /status 或 /context | 当前会话及生成状态 |
| /compact | 将当前保留的历史替换为模型摘要，可能丢失细节 |
| /stop | 中止唯一正在生成的回答，不写入本轮，已发出的推理请求无法撤回 |
| /clear | 清空当前内存上下文，保留飞书原消息 |
| /archive | 归档当前会话并切到另一个可用会话 |
| /tinydu | 仅显示查询用法 |
| /tinydu 目录 | 查看四个模块 |
| /tinydu 目录 科研项目 | 查看子目录 |
| /tinydu 查找 科研项目/关键词 | 匹配当前层页面标题 |
| /tinydu 大纲 论文/阅读笔记/阅读笔记模板 | 查看文档章节 |
| /tinydu 阅读 科研项目/项目名 | 查看页面前段及链接，非文档类型只给链接 |

会话上限 16 个（含归档），每个最多保留最近 12 轮、合计 12000 个字符，超过时丢弃最早整轮。重启会清空所有会话。它们与桌面 Codex 的聊天列表独立。每次只能生成一个回答，超时 90 秒。生成期间可以切换会话，回答仍归原会话。旧版裸查询命令只显示用法。

路径按标题精确匹配，层级之间用斜杠分隔。总回复超过 2700 字符时截断。重名、跨库、快捷方式及无权限访问不会展开。仅接受绑定账号最近 5 分钟的私聊文本，每分钟最多处理 12 条，每条最多 512 字符。进程内按消息 ID 去重，回复使用幂等键。断线期间未收到的消息和重启时的在途查询不保证恢复，必要时重新发送。

### 运维与隐私

- 普通问答只发送当前非敏感问题和该会话必要的问答历史给官方 OpenAI。会话名称、管理命令和知识库查询结果不进入模型。仅凭规则无法识别所有敏感信息，尤其是未公开的研究数据，请勿粘贴。命中疑似凭据、联系方式、私有路径或飞书链接时拒绝处理。
- 模型通过固定参数的临时 Codex 进程运行，问题只经标准输入传递。关闭 shell、插件、技能发现、联网搜索和自动审批，工具权限限制到独立空目录只读，拒绝工具事件。模型输出仅用于文本回复。此设计不修复宿主机的沙箱，勿启用远程命令执行。临时日志和 SQLite 位置指向内存目录，正常结束后清理。官方登录凭据由 CLI 单独管理。

- 安装时将当前应用、本人和私有空间组合成不可直接还原的校验摘要，写入用户级服务配置。重装遇到不同绑定会拒绝修改。不得将服务文件、授权状态、真实聊天记录或个人配置提交到仓库。
- 临时处理消息和知识内容，不写正文日志或会话数据库。服务仅记录监听和回信状态。lark-cli 负责本机登录凭据与自身运行状态。请勿在私聊或知识库填写密钥。失效时在终端重新授权同一账号，重启服务。
- 看到监听就绪但未收到回复时，先查看 event status 的 received 和 dropped。没有事件时检查应用、订阅、版本发布和长连接实例。有事件时检查本人身份、消息类型和回信权限。诊断信息可能包含标识，请勿公开。
- 服务限制为一个 CPU 核的时间配额、512 MiB 内存，禁止提权并关闭核心转储。登录节点的常驻政策优先。Linger=no 时注销后可能停止，是否启用需由账号所有者和集群策略决定。
- 更新后重跑安装脚本。临时停止使用 `systemctl --user stop tinydu`，恢复使用 `systemctl --user start tinydu`，停用自启动并停止使用 `systemctl --user disable --now tinydu`。无需关闭其他应用共享的事件总线。
