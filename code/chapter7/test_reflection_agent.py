# test_reflection_agent.py
"""MyReflectionAgent 的测试（同时可直接运行看演示输出）

pytest 收集规则：函数名必须以 test_ 开头。
"""

import pathlib
import sys

# 兼容 PyCharm「AI Profiler」等用 runpy.run_path() 启动的场景：
# runpy 不会把脚本所在目录加入 sys.path，导致 import 同级模块失败。
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dotenv import load_dotenv
from hello_agents import HelloAgentsLLM
from my_reflection_agent import MyReflectionAgent

# 加载环境变量
load_dotenv()

# 自定义代码生成提示词（类似第四章）
CODE_PROMPTS = {
    "initial": "你是Python专家，请编写函数：{task}",
    "reflect": "请审查代码的算法效率：\n任务：{task}\n代码：{content}",
    "refine": "请根据反馈优化代码：\n任务：{task}\n反馈：{feedback}",
}


def test_general_reflection():
    """测试：使用默认通用提示词的反思流程"""
    llm = HelloAgentsLLM(provider="auto")
    agent = MyReflectionAgent(name="我的反思助手", llm=llm)

    result = agent.run("写一篇关于人工智能发展历程的简短文章")
    print(f"\n最终结果: {result}")

    assert isinstance(result, str) and result.strip(), "应返回非空内容"
    assert len(agent.get_history()) >= 2, "应至少记录用户任务 + 最终产出"


def test_code_reflection():
    """测试：自定义三阶段提示词（代码生成场景）"""
    llm = HelloAgentsLLM(provider="auto")
    agent = MyReflectionAgent(
        name="我的代码生成助手",
        llm=llm,
        custom_prompts=CODE_PROMPTS,
    )

    result = agent.run("判断一个整数是否为质数")
    print(f"\n最终结果: {result}")

    assert isinstance(result, str) and result.strip(), "应返回非空代码"


if __name__ == "__main__":
    test_general_reflection()
    test_code_reflection()
