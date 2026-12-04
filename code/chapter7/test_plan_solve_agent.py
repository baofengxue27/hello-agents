# test_plan_solve_agent.py
"""MyPlanAndSolveAgent 的测试（同时可直接运行看演示输出）"""

import pathlib
import sys

# 兼容 PyCharm「AI Profiler」等用 runpy.run_path() 启动的场景：
# runpy 不会把脚本所在目录加入 sys.path，导致 import 同级模块失败。
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dotenv import load_dotenv
from hello_agents import HelloAgentsLLM
from my_plan_solve_agent import MyPlanAndSolveAgent

# 加载环境变量
load_dotenv()

# 测试用的复合问题（需要先拆步骤再计算）
QUESTION = (
    "一个水果店周一卖出了15个苹果。周二卖出的苹果数量是周一的两倍。"
    "周三卖出的数量比周二少了5个。请问这三天总共卖出了多少个苹果？"
)


def test_plan_and_solve():
    """测试：规划 → 逐步执行 → 输出最终答案"""
    llm = HelloAgentsLLM(provider="auto")
    agent = MyPlanAndSolveAgent(name="我的规划执行助手", llm=llm)

    result = agent.run(QUESTION)
    print(f"\n最终结果: {result}")

    assert isinstance(result, str) and result.strip(), "应返回非空结果"
    # 正确结果 15 + 30 + 25 = 70
    assert "70" in result, f"答案应包含 70，实际：{result}"

    # 历史里有：用户问题 + 计划 + 最终结果
    assert len(agent.get_history()) >= 2


if __name__ == "__main__":
    test_plan_and_solve()
    print("对话历史: 已写入")
