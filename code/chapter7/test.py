# test.py
"""第七章 7.2 快速上手：框架自带 SimpleAgent 的最小示例

注意：文件名叫 test.py，PyCharm 默认会用 pytest 运行它，
所以这里把演示包成 test_ 开头的函数——既能被 pytest 收集，也能直接运行。

.env 里同时配了 OPENAI_API_KEY（ModelScope 的 ms- key）和 LLM_API_KEY（metarouter key），
不显式指定 provider 时框架会把 provider 判成 openai，拿 ms- key 去请求 metarouter
→ 401 invalid API key format。因此统一用 provider="auto"（走 LLM_* 那组配置）。
"""

import pathlib
import sys

# 兼容 PyCharm「AI Profiler」等用 runpy.run_path() 启动的场景
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dotenv import load_dotenv
from hello_agents import HelloAgentsLLM, SimpleAgent

# 加载环境变量
load_dotenv()


def test_simple_agent():
    """最小示例：创建 SimpleAgent → 两轮对话 → 查看历史"""
    # 创建LLM实例（provider="auto" = 使用 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_ID）
    llm = HelloAgentsLLM(provider="auto")

    # 也可以换用其他厂商（需在 .env 配好对应 KEY）：
    # llm = HelloAgentsLLM(provider="modelscope")   # ModelScope
    # llm = HelloAgentsLLM(provider="deepseek")     # DeepSeek 官方
    # llm = HelloAgentsLLM(provider="qwen")         # 阿里百炼 / DashScope

    agent = SimpleAgent(
        name="AI助手",
        llm=llm,
        system_prompt="你是一个有用的AI助手",
    )

    # 基础对话
    response = agent.run("你好！请介绍一下自己")
    print(f"回答1: {response}")

    # 第二轮（能记住上一轮上下文）
    response = agent.run("请帮我计算 2 + 3 * 4")
    print(f"回答2: {response}")

    history = agent.get_history()
    print(f"历史消息数: {len(history)}")

    assert response and isinstance(response, str)
    assert len(history) == 4, "两轮问答应产生 4 条历史消息"


if __name__ == "__main__":
    test_simple_agent()
