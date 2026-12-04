# test_simple_agent.py
"""MySimpleAgent 的单元测试（同时可直接运行看演示输出）

pytest 只会收集「函数名以 test_ 开头」的函数；
原来的写法是脚本（顶层直接跑代码），所以 pytest 收集到 0 个用例 → 退出码 5。
这里把四段演示各自封装成 test_xxx()，两种运行方式都支持：

    pytest test_simple_agent.py     # 跑测试
    python test_simple_agent.py     # 看演示输出
"""

import pathlib
import sys

# 兼容 PyCharm「AI Profiler」等用 runpy.run_path() 启动的场景：
# runpy 不会把脚本所在目录加入 sys.path，导致 import 同级模块失败。
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dotenv import load_dotenv
from hello_agents import HelloAgentsLLM, ToolRegistry
from hello_agents.tools import CalculatorTool
from my_simple_agent import MySimpleAgent

# 加载环境变量
load_dotenv()


def _llm() -> HelloAgentsLLM:
    """统一构造 LLM：provider="auto" 表示走 .env 里的 LLM_* 配置。"""
    return HelloAgentsLLM(provider="auto")


def test_basic_chat():
    """测试1：基础对话（不挂工具）"""
    print("=== 测试1：基础对话 ===")
    agent = MySimpleAgent(
        name="基础助手",
        llm=_llm(),
        system_prompt="你是一个友好的AI助手，请用简洁明了的方式回答问题。",
    )

    response = agent.run("你好，请介绍一下自己")
    print(f"基础对话响应: {response}\n")

    assert isinstance(response, str) and response.strip(), "模型应返回非空文本"
    # 一轮问答 = 用户消息 + 助手消息
    assert len(agent.get_history()) == 2


def test_with_tools():
    """测试2：工具增强对话（注册了计算器工具）"""
    print("=== 测试2：工具增强对话 ===")
    tool_registry = ToolRegistry()
    tool_registry.register_tool(CalculatorTool())

    agent = MySimpleAgent(
        name="增强助手",
        llm=_llm(),
        system_prompt="你是一个智能助手，可以使用工具来帮助用户。",
        tool_registry=tool_registry,
        enable_tool_calling=True,
    )

    response = agent.run("请帮我计算 15 * 8 + 32")
    print(f"工具增强响应: {response}\n")

    assert agent.has_tools() is True
    assert isinstance(response, str) and response.strip()


def test_stream_run():
    """测试3：流式响应（应逐片段产出，且最终写入历史）"""
    print("=== 测试3：流式响应 ===")
    agent = MySimpleAgent(
        name="流式助手",
        llm=_llm(),
        system_prompt="你是一个友好的AI助手，请简洁回答。",
    )

    chunks = list(agent.stream_run("请解释什么是人工智能"))
    print()

    assert chunks, "流式响应不应为空"
    assert len(agent.get_history()) == 2


def test_dynamic_tools():
    """测试4：动态添加工具 / 查看工具列表"""
    print("=== 测试4：动态工具管理 ===")
    agent = MySimpleAgent(name="工具助手", llm=_llm())

    print(f"添加工具前: {agent.has_tools()}")
    assert agent.has_tools() is False

    agent.add_tool(CalculatorTool())
    print(f"添加工具后: {agent.has_tools()}，可用工具: {agent.list_tools()}")

    assert agent.has_tools() is True
    assert agent.list_tools()


if __name__ == "__main__":
    # 直接运行本文件 = 依次跑完四段演示
    test_basic_chat()
    test_with_tools()
    test_stream_run()
    test_dynamic_tools()
    print("\n✅ 全部演示完成")
