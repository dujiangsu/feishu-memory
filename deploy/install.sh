#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export TINYDU_PROFILE="${TINYDU_PROFILE:?请指定已经登录的飞书 profile}"
[[ "$TINYDU_PROFILE" =~ ^[a-zA-Z0-9._-]+$ && "$PWD" =~ ^/[a-zA-Z0-9_./-]+$ ]] || {
    echo '安装路径或 profile 含不支持的字符'; exit 1;
}
[[ -z "${TINYDU_SPACE_ID:-}" ]] || { echo '常驻服务仅支持名称唯一的 TinyDu 私有库'; exit 1; }
command -v lark-cli >/dev/null
python3 -B .agents/skills/tinydu/wiki.py check
chat=${TINYDU_CHAT:-0}
[[ "$chat" == 0 || "$chat" == 1 ]]
if [[ "$chat" == 1 ]]; then
    command -v codex-official >/dev/null
    codex-official login status 2>&1 | grep -q 'Logged in using ChatGPT'
fi
read -r binding owner_binding < <(python3 -B gateway.py --enroll)
[[ "$owner_binding" =~ ^[a-f0-9]{64}$ ]]
[[ "$binding" =~ ^[a-f0-9]{64}$ ]]
unit="$HOME/.config/systemd/user/tinydu.service"
mkdir -p "$(dirname "$unit")"
if [[ -e "$unit" ]] && ! grep -Fxq "Environment=TINYDU_BINDING=$binding" "$unit"; then
    echo '已存在其他绑定或服务。请先核实，拒绝自动改绑。'
    exit 1
fi
temp=$(mktemp "$unit.XXXXXX")
trap 'rm -f -- "$temp"' EXIT
cat > "$temp" <<EOF
[Unit]
Description=TinyDu private Feishu gateway
StartLimitIntervalSec=0

[Service]
Type=simple
WorkingDirectory=$PWD
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
Environment=GOMAXPROCS=2
Environment=TINYDU_PROFILE=$TINYDU_PROFILE
Environment=TINYDU_CHAT=$chat
Environment=TINYDU_OWNER_BINDING=$owner_binding
Environment=TINYDU_BINDING=$binding
UnsetEnvironment=TINYDU_SPACE_ID
ExecStart=/usr/bin/python3 -IB $PWD/gateway.py
Restart=on-failure
RestartSec=30
TimeoutStopSec=20
UMask=0077
NoNewPrivileges=yes
LimitCORE=0
CPUQuota=100%
MemoryMax=512M
TasksMax=192

[Install]
WantedBy=default.target
EOF
mv "$temp" "$unit"
trap - EXIT
systemctl --user daemon-reload
systemctl --user enable tinydu.service
systemctl --user restart tinydu.service
for _ in {1..55}; do
    id=$(systemctl --user show tinydu.service -p InvocationID --value)
    if [[ -n "$id" ]] && journalctl --user "_SYSTEMD_INVOCATION_ID=$id" -o cat --no-pager | grep -Fxq 'event listener ready'; then
        echo 'TinyDu 已监听，仍需本人私聊验证事件订阅与回信。'
        exit 0
    fi
    sleep 1
done
echo '未检测到就绪信号，请检查用户服务日志。'
exit 1
