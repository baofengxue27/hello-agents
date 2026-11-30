# --- mcp 2.x 兼容补丁（必须在导入 camel 之前执行）---
# camel-ai 0.2.x 仍按 mcp v1 的 API 写：from mcp.server.fastmcp import FastMCP；
# 而共享 venv 里的 mcp 2.x 已把 FastMCP 改名为 MCPServer，旧模块导入会直接报错。
# 这里只把旧模块名指向新类，不改 mcp 2.x 自身行为。
import importlib
import sys
import types
from typing import Any

try:
    importlib.import_module("mcp.server.fastmcp")
except ModuleNotFoundError:
    _mcpserver: Any = importlib.import_module("mcp.server.mcpserver")
    _mcp_server: Any = importlib.import_module("mcp.server")
    _mcp_legacy: Any = types.ModuleType("mcp.server.fastmcp")
    _mcp_legacy.FastMCP = _mcpserver.MCPServer
    sys.modules["mcp.server.fastmcp"] = _mcp_legacy
    # camel 还有 from mcp.server import FastMCP 的写法，补上包级属性
    if not hasattr(_mcp_server, "FastMCP"):
        _mcp_server.FastMCP = _mcpserver.MCPServer

from colorama import Fore
from camel.societies import RolePlaying
from camel.utils import print_text_animated
from camel.models import ModelFactory
from camel.types import ModelPlatformType
from dotenv import load_dotenv
import os

load_dotenv()
LLM_API_KEY = os.getenv("LLM_API_KEY") or ""
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or ""
# 兼容 .env 中键名为 LLM_MODEL / LLM_MODEL_ID 两种写法
LLM_MODEL = os.getenv("LLM_MODEL") or os.getenv("LLM_MODEL_ID") or ""

if not (LLM_API_KEY and LLM_BASE_URL and LLM_MODEL):
    raise SystemExit("缺少 LLM 配置，请检查 .env 中的 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL(_ID)")

#创建模型,在这里以Qwen为例,调用的百炼大模型平台API
model = ModelFactory.create(
    model_platform=ModelPlatformType.QWEN,
    model_type=LLM_MODEL,
    url=LLM_BASE_URL,
    api_key=LLM_API_KEY
)

# 定义协作任务
task_prompt = """
创作一本关于"拖延症心理学"的短篇电子书，目标读者是对心理学感兴趣的普通大众。
要求：
1. 内容科学严谨，基于实证研究
2. 语言通俗易懂，避免过多专业术语
3. 包含实用的改善建议和案例分析
4. 篇幅控制在8000-10000字
5. 结构清晰，包含引言、核心章节和总结
"""

print(Fore.YELLOW + f"协作任务:\n{task_prompt}\n")

# 初始化角色扮演会话
role_play_session = RolePlaying(
    assistant_role_name="心理学家",
    user_role_name="作家",
    task_prompt=task_prompt,
    model=model
)

print(Fore.CYAN + f"具体任务描述:\n{role_play_session.task_prompt}\n")

# 开始协作对话
chat_turn_limit, n = 30, 0
input_msg = role_play_session.init_chat()
if input_msg is None:
    raise SystemExit("对话初始化失败：未获取到初始消息")

while n < chat_turn_limit:
    n += 1
    assistant_response, user_response = role_play_session.step(input_msg)
    if assistant_response is None or user_response is None:
        print(Fore.RED + "⚠️ 本轮未获取到模型响应，提前结束")
        break

    user_msg = user_response.msg
    assistant_msg = assistant_response.msg
    if user_msg is None or assistant_msg is None:
        print(Fore.RED + "⚠️ 本轮响应缺少消息体，提前结束")
        break

    user_content = user_msg.content or ""
    assistant_content = assistant_msg.content or ""

    print_text_animated(Fore.BLUE + f"作家:\n\n{user_content}\n")
    print_text_animated(Fore.GREEN + f"心理学家:\n\n{assistant_content}\n")

    # 检查任务完成标志
    if "CAMEL_TASK_DONE" in user_content:
        print(Fore.MAGENTA + "✅ 电子书创作完成！")
        break

    input_msg = assistant_msg

print(Fore.YELLOW + f"总共进行了 {n} 轮协作对话")
