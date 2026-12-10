# my_plan_solve_agent.py
"""Plan-and-Solve 智能体（自实现版）

第七章 7.x 练习：不用框架自带的 PlanAndSolveAgent，自己实现两个角色：

1. Planner（规划器）：把复杂问题拆成有序的子任务列表
2. Executor（执行器）：按计划逐步执行，每步都带着「原始问题 + 完整计划 + 已完成结果」

最后把各步结果汇总成最终答案。

依赖：hello_agents 的 HelloAgentsLLM（OpenAI 兼容接口）与 Message。
"""

import ast
import re

from hello_agents import HelloAgentsLLM, Message
from hello_agents.core.agent import Agent
from hello_agents.core.config import Config

# ---------------- 提示词模板 ----------------

DEFAULT_PLANNER_PROMPT = """你是一个顶级的AI规划专家。你的任务是将用户提出的复杂问题\
分解成一个由多个简单步骤组成的行动计划。
请确保计划中的每个步骤都是一个独立的、可执行的子任务，并且严格按照逻辑顺序排列。
你的输出必须是一个Python列表，其中每个元素都是一个描述子任务的字符串。

问题: {question}

请严格按照以下格式输出你的计划:
```python
["步骤1", "步骤2", "步骤3"]
```
"""

DEFAULT_EXECUTOR_PROMPT = """你是一位顶级的AI执行专家。你的任务是严格按照给定的计划，\
一步步地解决问题。
你将收到原始问题、完整的计划、以及到目前为止已经完成的步骤和结果。
请你专注于解决"当前步骤"，并仅输出该步骤的最终答案，不要输出任何额外的解释或对话。

# 原始问题:
{question}

# 完整计划:
{plan}

# 历史步骤与结果:
{history}

# 当前步骤:
{current_step}

请仅输出针对"当前步骤"的回答:
"""


def parse_plan(text: str) -> list[str]:
    """把 LLM 返回的文本解析成步骤列表。

    模型可能返回三种形态，依次兼容：
    1. ```python ["步骤1", "步骤2"] ``` —— markdown 代码块
    2. ["步骤1", "步骤2"]                —— 裸列表字面量
    3. 1. 步骤一\\n2. 步骤二             —— 纯文本编号列表
    """
    if not text:
        return []

    # 1) 优先找 markdown 代码块
    match = re.search(r"```(?:python)?\s*(.+?)```", text, re.S)
    candidate = match.group(1).strip() if match else text.strip()

    # 2) 尝试按 Python 字面量解析（ast.literal_eval 比 eval 安全，只认常量）
    match = re.search(r"\[.*\]", candidate, re.S)
    if match:
        try:
            plan = ast.literal_eval(match.group(0))
            if isinstance(plan, list) and plan:
                return [str(step).strip() for step in plan if str(step).strip()]
        except (ValueError, SyntaxError):
            pass  # 不是合法字面量，走下面的文本兜底

    # 3) 兜底：按行拆，去掉 "1." "-" 之类前缀
    steps = []
    for line in candidate.splitlines():
        line = re.sub(r"^\s*(?:\d+[.、)]|[-*])\s*", "", line).strip()
        if line:
            steps.append(line)
    return steps


class Planner:
    """规划器：把复杂问题分解为有序步骤列表"""

    def __init__(self, llm: HelloAgentsLLM, prompt_template: str | None = None):
        self.llm = llm
        self.prompt_template = prompt_template or DEFAULT_PLANNER_PROMPT

    def plan(self, question: str, **kwargs) -> list[str]:
        """生成执行计划"""
        print("🧭 [规划器] 正在拆解问题...")
        prompt = self.prompt_template.format(question=question)
        response = self.llm.invoke([{"role": "user", "content": prompt}], **kwargs)
        steps = parse_plan(response)

        if not steps:
            # 规划失败时退化为「一步到位」，保证流程不中断
            print("⚠️ [规划器] 未解析出有效步骤，退化为单步执行")
            return [question]

        for index, step in enumerate(steps, start=1):
            print(f"   {index}. {step}")
        print(f"✅ [规划器] 共 {len(steps)} 个步骤")
        return steps


class Executor:
    """执行器：按计划逐步执行，并累积上下文"""

    def __init__(self, llm: HelloAgentsLLM, prompt_template: str | None = None):
        self.llm = llm
        self.prompt_template = prompt_template or DEFAULT_EXECUTOR_PROMPT

    def run_steps(self, question: str, plan: list[str], **kwargs) -> str:
        """依次执行计划中的每一步，返回最后一步的结果"""
        history = ""
        last_result = ""

        for index, step in enumerate(plan, start=1):
            print(f"🔧 [执行器] 第 {index}/{len(plan)} 步: {step}")
            prompt = self.prompt_template.format(
                question=question,
                plan="\n".join(f"{i}. {s}" for i, s in enumerate(plan, start=1)),
                history=history or "（暂无）",
                current_step=step,
            )
            last_result = self.llm.invoke([{"role": "user", "content": prompt}], **kwargs)
            history += f"第{index}步 - {step}\n结果: {last_result}\n\n"

        return last_result

    @staticmethod
    def summarize(question: str, plan: list[str], history: str) -> str:
        """（可选）汇总各步结果，当前实现直接返回最后一步结果"""
        return history


class MyPlanAndSolveAgent(Agent):
    """自实现的 Plan-and-Solve 智能体

    用法：
        agent = MyPlanAndSolveAgent(name="我的规划执行助手", llm=llm)
        print(agent.run("一个水果店周一卖出了15个苹果..."))
    """

    def __init__(
        self,
        name: str,
        llm: HelloAgentsLLM,
        system_prompt: str | None = None,
        config: Config | None = None,
        planner_prompt: str | None = None,
        executor_prompt: str | None = None,
    ):
        super().__init__(name, llm, system_prompt, config)
        self.planner = Planner(llm, planner_prompt)
        self.executor = Executor(llm, executor_prompt)
        print(f"✅ {name} 初始化完成（Plan-and-Solve 模式）")

    def run(self, input_text: str, **kwargs) -> str:
        """先规划，再逐步执行，最后记录对话历史"""
        print(f"\n🤖 {self.name} 开始处理: {input_text}")

        # 第一步：规划
        plan = self.planner.plan(input_text, **kwargs)

        # 第二步：执行
        result = self.executor.run_steps(input_text, plan, **kwargs)

        # 第三步：写入历史（便于 get_history() 统计）
        self.add_message(Message(input_text, "user"))
        self.add_message(Message(str(plan), "assistant", metadata={"type": "plan"}))
        self.add_message(Message(result, "assistant"))

        print(f"✅ {self.name} 处理完成")
        return result


if __name__ == "__main__":
    # 直接运行本文件可做最小自测
    from dotenv import load_dotenv

    load_dotenv()
    demo_agent = MyPlanAndSolveAgent(name="规划执行助手", llm=HelloAgentsLLM(provider="auto"))
    print(demo_agent.run("一个水果店周一卖出了15个苹果。周二卖出的数量是周一的两倍。"
                         "周三卖出的数量比周二少了5个。请问这三天总共卖出了多少个苹果？"))
