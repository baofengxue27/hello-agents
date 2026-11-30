"""AgentScope 1.x 运行环境自动引导模块。

背景
----
仓库根目录的 ``pyproject.toml`` 依赖 ``agentscope>=2.0.12``，而本案例使用的是
AgentScope **1.x** API（``ReActAgent`` / ``MsgHub`` / ``fanout_pipeline``），
2.x 已移除这些符号，直接用根 ``.venv`` 运行会抛::

    ImportError: cannot import name 'ReActAgent' from 'agentscope.agent'

作用
----
在 ``main_cn.py`` 导入 agentscope **之前**调用 :func:`ensure_agentscope_1x`：

1. 当前解释器的 agentscope 已是 1.x → 什么都不做；
2. 否则定位（缺失则自动创建）同目录下的独立环境 ``.venv-as1``，
   并用它重新执行当前脚本（``os.execv``，进程原地替换，无额外开销）。

这样无论 IDE / 命令行用哪个解释器启动，都能正常跑起来。

环境变量
--------
``AGENTSCOPE_AS1_BOOTSTRAPPED=1``
    由本模块在切换解释器前设置，用于防止无限重启（切过去仍然不对时直接报错）。
"""
from __future__ import annotations

import importlib.metadata as importlib_metadata
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

# 独立虚拟环境目录名（与本目录 README 保持一致）
VENV_NAME = ".venv-as1"

# 期望的 agentscope 主版本号
EXPECTED_MAJOR = "1"

# 防递归标记
_GUARD_ENV = "AGENTSCOPE_AS1_BOOTSTRAPPED"

# 本文件所在目录，即案例目录 code/chapter6/AgentScopeDemo
_CASE_DIR = Path(__file__).resolve().parent

# 依赖清单
_REQUIREMENTS = _CASE_DIR / "requirements.txt"


def _current_agentscope_version() -> str | None:
    """返回当前解释器中 agentscope 的版本号；未安装时返回 None。

    使用 importlib.metadata 读取元数据，不真正 import 包，避免触发副作用。
    """
    try:
        return importlib_metadata.version("agentscope")
    except importlib_metadata.PackageNotFoundError:
        return None


def _is_agentscope_1x(version: str | None) -> bool:
    """判断版本号是否属于 1.x 系列。"""
    return bool(version) and version.split(".", 1)[0] == EXPECTED_MAJOR


def _venv_python() -> Path:
    """返回独立环境中的 python 可执行文件路径。"""
    if os.name == "nt":  # Windows
        return _CASE_DIR / VENV_NAME / "Scripts" / "python.exe"
    return _CASE_DIR / VENV_NAME / "bin" / "python"


def _venv_agentscope_version(python: Path) -> str | None:
    """用子进程探测目标环境里的 agentscope 版本，探测失败返回 None。"""
    try:
        result = subprocess.run(
            [str(python), "-c", "import importlib.metadata as m; print(m.version('agentscope'))"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None

    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _require_uv() -> str:
    """确保 uv 可用，返回其可执行文件路径。"""
    uv = shutil.which("uv")
    if uv:
        return uv
    # 常见安装位置兜底（uv 官方脚本默认装到 ~/.local/bin）
    fallback = Path.home() / ".local" / "bin" / "uv"
    if fallback.is_file():
        return str(fallback)
    raise SystemExit(
        "❌ 需要 uv 来创建 AgentScope 1.x 独立环境，但未找到 uv 命令。\n"
        "   安装方式：curl -LsSf https://astral.sh/uv/install.sh | sh\n"
        "   或手动执行：\n"
        f"     python -m venv {_CASE_DIR / VENV_NAME}\n"
        f"     {_venv_python()} -m pip install -r {_REQUIREMENTS}",
    )


def _bootstrap_venv() -> Path:
    """创建/补全 ``.venv-as1`` 环境，返回其中的 python 路径。"""
    uv = _require_uv()
    python = _venv_python()

    # 1. 虚拟环境不存在 → 创建（uv venv 幂等，已存在时不会破坏）
    if not python.is_file():
        print(f"🔧 未找到 {VENV_NAME}，正在创建 AgentScope 1.x 独立环境（Python 3.12）...")
        subprocess.run(
            [uv, "venv", "--python", "3.12", str(_CASE_DIR / VENV_NAME)],
            check=True,
        )

    # 2. 依赖缺失或版本不对 → 安装
    version = _venv_agentscope_version(python)
    if not _is_agentscope_1x(version):
        print(f"📦 正在安装 AgentScope 1.x 依赖（当前：{version or '未安装'}）...")
        subprocess.run(
            [uv, "pip", "install", "--python", str(python), "-r", str(_REQUIREMENTS)],
            check=True,
        )
        version = _venv_agentscope_version(python)
        if not _is_agentscope_1x(version):
            raise SystemExit(
                f"❌ {VENV_NAME} 中的 agentscope 版本异常：{version!r}\n"
                f"   请手动执行：{uv} pip install --python {python} -r {_REQUIREMENTS}",
            )

    return python


def _reexec(python: Path) -> NoReturn:
    """用目标解释器重新执行当前脚本，并以子进程退出码结束本进程。"""
    os.environ[_GUARD_ENV] = "1"
    script = str(Path(sys.argv[0]).resolve())
    print(
        f"🔄 检测到当前解释器的 agentscope 为 "
        f"{_current_agentscope_version() or '未安装'}（非 1.x），"
        f"已自动切换到 {VENV_NAME} 运行。",
    )
    sys.stdout.flush()
    sys.stderr.flush()

    # 子进程继承当前 cwd / stdio，交互体验与直接运行一致
    exit_code = subprocess.call([str(python), script, *sys.argv[1:]])  # noqa: S603
    raise SystemExit(exit_code)


def ensure_agentscope_1x() -> None:
    """确保当前进程运行在 AgentScope 1.x 环境，否则切换解释器后重启。"""
    # 已经正确 → 直接放行
    if _is_agentscope_1x(_current_agentscope_version()):
        return

    # 已经切换过一次仍然不对 → 明确报错，避免无限循环
    if os.environ.get(_GUARD_ENV) == "1":
        raise SystemExit(
            "❌ 已切换到独立环境，但 agentscope 仍不是 1.x，请检查 "
            f"{_CASE_DIR / VENV_NAME} 是否损坏：\n"
            f"     rm -rf {_CASE_DIR / VENV_NAME} && {sys.executable} {Path(sys.argv[0]).name}",
        )

    _reexec(_bootstrap_venv())


if __name__ == "__main__":
    # 自检：打印当前解析结果
    print(f"当前解释器：{sys.executable}")
    print(f"当前 agentscope：{_current_agentscope_version()}")
    print(f"目标环境 python：{_venv_python()}（存在：{_venv_python().is_file()}）")
    ensure_agentscope_1x()
    print("✅ 环境检查通过")
