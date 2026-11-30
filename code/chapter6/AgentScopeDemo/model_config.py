"""模型配置模块

不再依赖 DASHSCOPE_API_KEY，改为读取项目 .env 中的 OpenAI 兼容配置。

支持的配置来源（按优先级）：
1. 显式覆盖：AGENT_API_KEY / AGENT_BASE_URL / AGENT_MODEL_NAME
2. metarouter：LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_ID
3. modelscope：OPENAI_API_KEY / OPENAI_BASE_URL / MODEL_NAME

用法：
    from model_config import build_model, describe_model
    model = build_model()
"""
from __future__ import annotations

import os
from pathlib import Path

from agentscope.model import OpenAIChatModel

# 向上查找 .env 的最大层数，避免误读系统其他目录的 .env
_MAX_PARENT_LEVELS = 4

# (名称, api_key 变量, base_url 变量, model 变量)
PROVIDER_CANDIDATES: tuple[tuple[str, str, str, str], ...] = (
    ("metarouter", "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL_ID"),
    ("modelscope", "OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL_NAME"),
)

_ENV_LOADED = False


def load_env() -> None:
    """从当前目录向上查找 .env 并加载。

    使用 override=False，已存在的真实环境变量优先级更高，
    因此可以用 shell 变量临时覆盖 .env 中的配置。
    """
    global _ENV_LOADED
    if _ENV_LOADED:
        return

    try:
        from dotenv import load_dotenv
    except ImportError:  # 没装 python-dotenv 时退化为直接读系统环境变量
        _ENV_LOADED = True
        return

    for level, directory in enumerate([Path.cwd(), *Path.cwd().parents]):
        if level > _MAX_PARENT_LEVELS:
            break
        env_file = directory / ".env"
        if env_file.is_file():
            load_dotenv(env_file, override=False)
            break

    _ENV_LOADED = True


def _clean(value: str | None) -> str:
    """去掉首尾空白（.env 中存在行首带空格的写法）"""
    return (value or "").strip()


def resolve_model_config() -> tuple[str, str, str, str]:
    """解析模型配置。

    Returns:
        (provider_name, api_key, base_url, model_name)

    Raises:
        RuntimeError: 三组配置均不完整时抛出。
    """
    load_env()

    # 1. 显式覆盖，便于临时切换模型
    api_key = _clean(os.getenv("AGENT_API_KEY"))
    base_url = _clean(os.getenv("AGENT_BASE_URL"))
    model_name = _clean(os.getenv("AGENT_MODEL_NAME"))
    if api_key and base_url and model_name:
        return "AGENT_*", api_key, base_url, model_name

    # 2. 按候选列表顺序匹配第一组完整配置
    for name, key_var, base_var, model_var in PROVIDER_CANDIDATES:
        api_key = _clean(os.getenv(key_var))
        base_url = _clean(os.getenv(base_var))
        model_name = _clean(os.getenv(model_var))
        if api_key and base_url and model_name:
            return name, api_key, base_url, model_name

    raise RuntimeError(
        "未找到可用的模型配置，请在 .env 中配置以下任意一组：\n"
        "  LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_ID\n"
        "  OPENAI_API_KEY / OPENAI_BASE_URL / MODEL_NAME\n"
        "  或显式覆盖：AGENT_API_KEY / AGENT_BASE_URL / AGENT_MODEL_NAME",
    )


def describe_model() -> str:
    """返回人类可读的模型信息（不泄露 api_key）"""
    provider, _, base_url, model_name = resolve_model_config()
    return f"{provider} | {model_name} @ {base_url}"


def build_model(stream: bool = False) -> OpenAIChatModel:
    """构建 OpenAI 兼容的对话模型实例。

    Args:
        stream: 是否流式输出。
            默认 False：agentscope 1.0.21 的流式解析在 OpenAI 兼容网关
            返回 `audio: null` 时会抛 TypeError，非流式稳定。
    """
    _, api_key, base_url, model_name = resolve_model_config()
    return OpenAIChatModel(
        model_name=model_name,
        api_key=api_key,
        stream=stream,
        client_kwargs={"base_url": base_url},
    )


def env_summary() -> dict[str, str]:
    """调试用：返回当前生效的配置摘要（api_key 已脱敏）"""
    provider, api_key, base_url, model_name = resolve_model_config()
    masked = f"{api_key[:6]}***{api_key[-4:]}" if len(api_key) > 12 else "***"
    return {
        "provider": provider,
        "api_key": masked,
        "base_url": base_url,
        "model_name": model_name,
    }


if __name__ == "__main__":
    # 直接运行本文件可自检配置是否正确
    import json

    print(json.dumps(env_summary(), ensure_ascii=False, indent=2))
