"""hello_agents 示例脚本的「降噪启动」模块。

用法（必须作为脚本的第一条 import）：

    import _quiet_env  # noqa: F401
    from hello_agents import SimpleAgent, HelloAgentsLLM, ToolRegistry

它解决三类启动噪声：

1. HuggingFace Hub 联网探测（最耗时）
   本地嵌入模型 sentence-transformers/all-MiniLM-L6-v2 已缓存在 ~/.cache/huggingface，
   但 huggingface_hub 默认会联网查询 commit hash 等元数据；网络不通时按 1/2/4/8/8 秒
   重试 5 次，单次运行白等 1~2 分钟并刷出大量 timeout 警告。
   设置 HF_HUB_OFFLINE=1 / TRANSFORMERS_OFFLINE=1 后直接读本地缓存（约 3 秒）。
2. 第三方库 INFO 日志与进度条
   hello_agents 内部调用 logging.basicConfig(level=INFO) 且会打印「加载中文spaCy模型」等
   过程信息；本模块先把根 logger 配置成 WARNING，使库内 basicConfig 失效，
   同时关闭 huggingface_hub 的 "Could not reach the Hub" 提示与权重加载进度条。
3. torch 在 macOS 上的 NOTE
   import torch.distributed.elastic 时会直接往 stderr 打
   "NOTE: Redirects are currently not supported in MacOs."，它不走 logging，
   只能在首次导入时重定向 stderr 静音。

调试时：HELLO_AGENTS_LOG=INFO（或 DEBUG）python test.py 可恢复详细日志。
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
from typing import Final

# 需要压到 WARNING 以上的第三方 logger（hello_agents 自身只压了其中一部分）
NOISY_LOGGERS: Final = (
    "sentence_transformers",
    "transformers",
    "huggingface_hub",
    "tokenizers",
    "httpx",
    "httpx2",
    "httpcore",
    "urllib3",
    "qdrant_client",
    "neo4j",
    "neo4j.notifications",
    "spacy",
)

# 离线相关环境变量：键 -> 默认值（setdefault 语义，用户显式设置优先）
OFFLINE_ENV_DEFAULTS: Final = {
    "HF_HUB_OFFLINE": "1",             # 只用本地模型缓存，不联网探测
    "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_VERBOSITY": "error",       # 屏蔽 "Could not reach the Hub" 提示
    "HF_HUB_DISABLE_PROGRESS_BARS": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "TOKENIZERS_PARALLELISM": "false",
    "ANONYMIZED_TELEMETRY": "False",   # Qdrant 客户端遥测
}


def _apply_env_defaults() -> None:
    """写入离线相关环境变量（必须早于 torch/transformers/huggingface_hub 导入生效）。"""
    for key, value in OFFLINE_ENV_DEFAULTS.items():
        os.environ.setdefault(key, value)


def _mute_torch_macos_note() -> None:
    """提前导入 torch.distributed.elastic，并在重定向 stderr 的情况下吞掉 macOS NOTE。

    该提示由第三方库在 import 时直接写 stderr，不走 logging，因此只能重定向。
    静音失败不影响任何功能，全部异常在此吞掉。
    """
    if os.getenv("QUIET_ENV_SKIP_TORCH", "").lower() in ("1", "true", "yes"):
        return
    try:
        with open(os.devnull, "w", encoding="utf-8") as devnull, contextlib.redirect_stderr(devnull):
            import torch.distributed.elastic.multiprocessing.redirects  # noqa: F401
    except (OSError, ImportError) as exc:  # 静音失败无需中断程序
        print(f"[quiet_env] 跳过 torch NOTE 静音: {exc}", file=sys.stderr)


def _resolve_level(level: str | int) -> int:
    """把 'INFO' / 'debug' / 20 之类的输入统一转成 logging 数值级别。"""
    if isinstance(level, int):
        return level
    return getattr(logging, str(level).strip().upper(), logging.WARNING)


def setup(
    root_level: str | int | None = None,
    agent_level: str | int | None = None,
    pkg_level: str | int | None = None,
) -> tuple[int, int, int]:
    """配置离线环境与日志级别，返回 (根级别, hello_agents 级别, 第三方库级别)。

    分三级控制，避免“一刀切”把有用的连接/初始化提示也吞掉：

    | 作用域 | 环境变量 | 默认 | 说明 |
    |---|---|---|---|
    | 根 logger | HELLO_AGENTS_ROOT_LOG | WARNING | 未单独配置的库（基本等于第三方库） |
    | hello_agents.* | HELLO_AGENTS_LOG | INFO | 保留 ✅ 连接 Qdrant/Neo4j、健康状态、模型就绪等提示 |
    | 噪声库 | HELLO_AGENTS_PKG_LOG | WARNING | sentence_transformers/httpx 等 |

    Args:
        root_level: 根日志级别（名字或数值），默认读 HELLO_AGENTS_ROOT_LOG。
        agent_level: hello_agents 包级别，默认读 HELLO_AGENTS_LOG。
        pkg_level: 第三方噪声库级别，默认读 HELLO_AGENTS_PKG_LOG。
    """
    _apply_env_defaults()
    _mute_torch_macos_note()

    resolved_root = _resolve_level(
        root_level if root_level is not None else os.getenv("HELLO_AGENTS_ROOT_LOG", "WARNING")
    )
    resolved_agent = _resolve_level(
        agent_level if agent_level is not None else os.getenv("HELLO_AGENTS_LOG", "INFO")
    )
    resolved_pkg = _resolve_level(
        pkg_level if pkg_level is not None else os.getenv("HELLO_AGENTS_PKG_LOG", "WARNING")
    )

    # 先配置根 logger，库内 logging.basicConfig(level=INFO) 就不再生效
    logging.basicConfig(
        level=resolved_root,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # hello_agents 自己的 logger 单独放开到 INFO，保留连接/初始化提示
    logging.getLogger("hello_agents").setLevel(resolved_agent)
    # 第三方库噪声：至少 WARNING，除非显式要求更详细
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(max(resolved_pkg, logging.WARNING))
    return resolved_root, resolved_agent, resolved_pkg


ROOT_LEVEL, AGENT_LEVEL, PKG_LEVEL = setup()
