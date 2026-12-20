#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
skill="$PWD/.agents/skills/tinydu"
command -v python3 >/dev/null || { echo '请安装 Python 3.9+'; exit 1; }
if ! command -v lark-cli >/dev/null; then
    command -v npx >/dev/null || { echo '请安装 Node.js LTS 和 npm'; exit 1; }
    npx --yes @larksuite/cli@latest install
fi
if [[ ${1:-} == --global ]]; then
    dest="$HOME/.agents/skills/tinydu"
    mkdir -p "$(dirname "$dest")"
    if [[ ! -e "$dest" && ! -L "$dest" ]]; then
        ln -s "$skill" "$dest"
    elif [[ ! "$dest" -ef "$skill" ]]; then
        echo "已有其他安装，保留 $dest"
        exit 1
    fi
fi
lark-cli --version
python3 "$skill/wiki.py" check || {
    echo '首次登录见 README.md。已登录时可运行 python3 .agents/skills/tinydu/wiki.py ls 核对根目录。'
    exit 1
}
