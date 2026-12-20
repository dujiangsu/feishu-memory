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
