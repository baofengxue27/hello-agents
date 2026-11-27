#!/usr/bin/env python3
"""流式展示推理模型（DeepSeek-R1 / deepseek-v4.1-flash 等）的「思维链」。

背景
----
`deepseek-v4.1-flash` 这类推理模型的流式响应里有两路文本：

- ``delta.reasoning_content`` —— 思维链（思考过程），先吐完
- ``delta.content``           —— 正式回答，思维链结束后才开始

`llm_client.py` 里的 ``think()`` 只拼接 ``content``，所以会出现「先静默很久、
再一次性输出答案」的现象。本文件把两路分开**实时**打印，并统计首字延迟、
字数与 token 用量。

用法
----
    uv run python code/chapter4/llm_client_reasoning.py
    uv run python code/chapter4/llm_client_reasoning.py "写一个快速排序" --max-tokens 2000
    uv run python code/chapter4/llm_client_reasoning.py --no-reasoning    # 只看答案
    uv run python code/chapter4/llm_client_reasoning.py --json            # 结束时输出 JSON
    uv run python code/chapter4/llm_client_reasoning.py --model deepseek-chat   # 非推理模型
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI
from openai.types.chat import ChatCompletionMessageParam

# --------------------------------------------------------------------------- #
# 终端配色（重定向到文件/管道时自动关闭，避免日志里混入 ANSI 转义）
# --------------------------------------------------------------------------- #
_COLOR_ENABLED = sys.stdout.isatty()


def paint(text: str, code: str) -> str:
    """给文本包上 ANSI 颜色；非 TTY 环境原样返回。"""
    if not _COLOR_ENABLED:
        return text
    return f"{code}{text}\033[0m"


DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"

DEFAULT_PROMPT = (
    "一个农夫要把狼、羊、白菜运过河，船每次只能带一样东西，"
    "农夫不在时狼会吃羊、羊会吃白菜。请给出完整的过河步骤。"
)


# --------------------------------------------------------------------------- #
# 配置加载
# --------------------------------------------------------------------------- #
def load_env() -> Path | None:
    """按「脚本目录 → code → 仓库根目录」顺序查找 .env。

    比裸 ``load_dotenv()`` 可靠：Jupyter / IDE / 任意 cwd 下启动都能读到配置。
    """
    here = Path(__file__).resolve()
    for candidate in (here.parent, *here.parents[1:3]):
        env_file = candidate / ".env"
        if env_file.is_file():
            load_dotenv(env_file, override=False)
            return env_file
    load_dotenv()  # 兜底：交给 python-dotenv 自己找
    return None


def require_env(name: str) -> str:
    """读取必需的环境变量，缺失时给出可读提示而不是抛 SDK 堆栈。"""
    value = os.getenv(name)
    if not value:
        raise SystemExit(
            f"缺少环境变量 {name}。\n"
            "请在项目根目录 .env 中配置 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_ID 后重试。"
        )
    return value


# --------------------------------------------------------------------------- #
# 结果数据结构
# --------------------------------------------------------------------------- #
@dataclass
class StreamResult:
    """一次流式调用的完整结果与耗时统计。"""

    reasoning: str = ""
    content: str = ""
    usage: dict[str, Any] | None = None
    finish_reason: str | None = None
    ttft_reasoning_ms: float | None = None  # 思维链首字延迟
    ttft_content_ms: float | None = None  # 正式回答首字延迟
    duration_ms: float = 0.0

    # 字数在流式结束后才能确定，所以用 property 计算，避免 __post_init__ 时拿到 0
    @property
    def reasoning_chars(self) -> int:
        return len(self.reasoning)

    @property
    def content_chars(self) -> int:
        return len(self.content)


def delta_field(delta: Any, name: str) -> Any:
    """从流式 delta 中取字段。

    OpenAI SDK 用 pydantic ``extra="allow"`` 承接厂商私有字段，
    有些版本能直接 getattr，有些只在 ``model_extra`` 里，这里两种都兼容。
    """
    value = getattr(delta, name, None)
    if value is None:
        extra = getattr(delta, "model_extra", None) or {}
        value = extra.get(name)
    return value


# --------------------------------------------------------------------------- #
# 流式调用
# --------------------------------------------------------------------------- #
def open_stream(
    client: OpenAI,
    model: str,
    messages: list[ChatCompletionMessageParam],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> Any:
    """创建流；``stream_options.include_usage`` 不被支持时自动降级重试。"""
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature

    try:
        return client.chat.completions.create(**payload)
    except APIStatusError as exc:
        # 少数网关不认 stream_options，去掉后再试一次
        print(paint(f"（提示：该网关不支持 stream_options，已降级重试：{exc.status_code}）", YELLOW))
        payload.pop("stream_options", None)
        return client.chat.completions.create(**payload)


def stream_chat(
    client: OpenAI,
    model: str,
    messages: list[ChatCompletionMessageParam],
    *,
    show_reasoning: bool = True,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> StreamResult:
    """流式调用并**实时**打印思维链与正式回答，返回完整结果。"""
    result = StreamResult()
    started = time.perf_counter()
    reasoning_open = False
    content_open = False

    response = open_stream(
        client, model, messages, max_tokens=max_tokens, temperature=temperature
    )

    for chunk in response:
        # usage 可能只出现在最后一个 chunk 上；不同网关位置不一，
        # 有的单独发一个 choices 为空的 chunk，有的直接挂在带 choices 的 chunk 上，
        # 所以不依赖 choices 是否存在，见到就收。
        chunk_usage = getattr(chunk, "usage", None)
        if chunk_usage:
            result.usage = chunk_usage.model_dump()

        if not chunk.choices:  # 收尾/心跳 chunk
            continue

        choice = chunk.choices[0]
        if choice.finish_reason:
            result.finish_reason = choice.finish_reason

        delta = choice.delta
        # ---- 1. 思维链：reasoning_content ---------------------------------- #
        reasoning_piece = delta_field(delta, "reasoning_content")
        if reasoning_piece:
            if show_reasoning:
                if not reasoning_open:
                    print(
                        paint("\n💭 思维链（reasoning_content）", BOLD + CYAN),
                        paint("— 实时流式输出", DIM),
                    )
                    reasoning_open = True
                print(paint(reasoning_piece, DIM), end="", flush=True)
            result.reasoning += reasoning_piece
            if result.ttft_reasoning_ms is None:
                result.ttft_reasoning_ms = (time.perf_counter() - started) * 1000

        # ---- 2. 正式回答：content ------------------------------------------ #
        if delta.content:
            if not content_open:
                if result.reasoning and show_reasoning:
                    print()  # 思维链结束后换行
                print(paint("\n✅ 正式回答（content）", BOLD + GREEN))
                content_open = True
            print(delta.content, end="", flush=True)
            result.content += delta.content
            if result.ttft_content_ms is None:
                result.ttft_content_ms = (time.perf_counter() - started) * 1000

    print()
    result.duration_ms = (time.perf_counter() - started) * 1000

    # ---- 3. 兜底提示 ------------------------------------------------------- #
    if not result.reasoning:
        print(paint("（该模型/该请求未返回 reasoning_content，可能是非推理模型）", YELLOW))
    if not result.content:
        print(
            paint(
                "（正式回答为空：推理模型的思维链可能耗尽了 max_tokens，"
                "请调大 --max-tokens 后重试）",
                RED,
            )
        )
    return result


# --------------------------------------------------------------------------- #
# 统计与展示
# --------------------------------------------------------------------------- #
def print_stats(result: StreamResult) -> None:
    """打印耗时与字数/token 统计。"""
    def ms(value: float | None) -> str:
        return f"{value:.0f} ms" if value is not None else "-"

    print()
    print(paint("─" * 58, DIM))
    print(paint("📊 本次调用统计", BOLD))
    print(f"  思维链首字 : {ms(result.ttft_reasoning_ms):>10}   字符数: {result.reasoning_chars}")
    print(f"  回答首字   : {ms(result.ttft_content_ms):>10}   字符数: {result.content_chars}")
    print(f"  端到端总耗时: {result.duration_ms:.0f} ms   finish_reason: {result.finish_reason}")
    if result.usage:
        usage = result.usage
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = details.get("reasoning_tokens")
        line = f"  token 用量  : prompt={prompt_tokens} completion={completion_tokens} total={total_tokens}"
        if reasoning_tokens:
            line += f"（其中 reasoning_tokens={reasoning_tokens}）"
        print(line)
    print(paint("─" * 58, DIM))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="流式展示推理模型的思维链（reasoning_content）与正式回答",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT, help="用户问题")
    parser.add_argument("--model", default=None, help="模型 ID，默认读 LLM_MODEL_ID")
    parser.add_argument("--max-tokens", type=int, default=2048, help="最大生成 token 数，默认 2048")
    parser.add_argument("--temperature", type=float, default=None, help="采样温度，默认不传（用服务端默认值）")
    parser.add_argument("--timeout", type=float, default=120.0, help="请求超时秒数，默认 120")
    parser.add_argument("--no-reasoning", action="store_true", help="不打印思维链，只显示正式回答")
    parser.add_argument("--json", action="store_true", help="结束时额外输出 JSON 结果（便于脚本处理）")
    parser.add_argument("--system", default="你是一个严谨的中文助手。", help="system 提示词")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    env_path = load_env()
    if env_path:
        print(paint(f"已加载配置: {env_path}", DIM))

    model = args.model or require_env("LLM_MODEL_ID")
    client = OpenAI(
        api_key=require_env("LLM_API_KEY"),
        base_url=require_env("LLM_BASE_URL"),
        timeout=args.timeout,
    )

    messages: list[ChatCompletionMessageParam] = [
        {"role": "system", "content": args.system},
        {"role": "user", "content": args.prompt},
    ]

    print(f"🤖 模型: {paint(model, BOLD)}")
    print(f"👤 问题: {args.prompt}")
    print("=" * 58)

    try:
        result = stream_chat(
            client,
            model,
            messages,
            show_reasoning=not args.no_reasoning,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
        )
    except KeyboardInterrupt:
        print(paint("\n已中断（Ctrl+C）", YELLOW))
        return 130
    except Exception as exc:  # 网络/SDK 异常统一兜底，避免抛一屏堆栈
        print(paint(f"❌ 调用失败: {type(exc).__name__}: {exc}", RED))
        return 1

    print_stats(result)

    if args.json:
        payload = asdict(result)
        # property 不在 dataclass 字段里，手动补上便于脚本处理
        payload["reasoning_chars"] = result.reasoning_chars
        payload["content_chars"] = result.content_chars
        payload["model"] = model
        print(json.dumps(payload, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
