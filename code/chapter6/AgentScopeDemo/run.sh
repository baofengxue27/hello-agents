#!/usr/bin/env bash
#
# 一键运行「三国狼人杀」案例
#
# 背景：仓库根目录 .venv 安装的是 agentscope 2.x，而本案例使用的是
#       AgentScope 1.x API（ReActAgent / MsgHub / fanout_pipeline），
#       两者不兼容，因此这里固定使用目录内的独立环境 .venv-as1。
#
# 用法：
#   ./run.sh            # 环境不存在时自动创建，然后启动游戏
#
set -euo pipefail

cd "$(dirname "$0")"

VENV=".venv-as1"
PYTHON="${VENV}/bin/python"

# 1. 首次运行自动创建 Python 3.12 独立环境并安装依赖
if [[ ! -x "${PYTHON}" ]]; then
    echo "🔧 未找到 ${VENV}，正在创建 AgentScope 1.x 独立环境..."
    uv venv --python 3.12 "${VENV}"
    uv pip install --python "${PYTHON}" -r requirements.txt
    echo "✅ 环境准备完成"
fi

# 2. 启动游戏（所有参数透传给 main_cn.py）
exec "${PYTHON}" main_cn.py "$@"
