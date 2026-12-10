# my_reflection_agent.py
"""Reflection 智能体（自实现版）

第七章练习：自己实现「生成 → 反思 → 优化」的迭代循环。

流程：
    1. initial：根据任务生成初版内容
    2. reflect：审查当前内容，给出改进意见（若已足够好则回答「无需改进」）
    3. refine ：结合改进意见重写内容，再回到第 2 步，最多迭代 max_iterations 轮

依赖：hello_agents 的 HelloAgentsLLM（OpenAI 兼容接口）与 Message。
"""

from hello_agents import HelloAgentsLLM, Message
from hello_agents.core.agent import Agent
from hello_agents.core.config import Config

# ---------------- 默认提示词 ----------------

DEFAULT_PROMPTS: dict[str, str] = {
    "initial": """请根据以下要求完成任务：

任务: {task}

请提供一个完整、准确的回答。
""",
    "reflect": """请仔细审查以下回答，并找出可能的问题或改进空间：

# 原始任务:
{task}

# 当前回答:
{content}

请分析这个回答的质量，指出不足之处，并提出具体的改进建议。
如果回答已经很好，请只回答「无需改进」。
""",
    "refine": """请根据反馈意见改进你的回答：

# 原始任务:
{task}

# 上一轮回答:
{last_attempt}

# 反馈意见:
{feedback}

请输出改进后的完整回答（不要解释你做了什么改动）。
""",
}

# 反思阶段判定「已达标」的关键词
_DONE_KEYWORDS = ("无需改进", "无需再改进", "没有需要改进", "已经很完善")


class MyReflectionAgent(Agent):
    """自实现的 Reflection 智能体

    用法：
        agent = MyReflectionAgent(name="我的反思助手", llm=llm)
        print(agent.run("写一篇关于人工智能发展历程的简短文章"))

        # 自定义三阶段提示词
        agent = MyReflectionAgent(name="代码助手", llm=llm, custom_prompts={
            "initial": "你是Python专家，请编写函数：{task}",
            "reflect": "请审查代码的算法效率：\\n任务：{task}\\n代码：{content}",
            "refine":  "请根据反馈优化代码：\\n任务：{task}\\n反馈：{feedback}",
        })
    """

    def __init__(
        self,
        name: str,
        llm: HelloAgentsLLM,
        system_prompt: str | None = None,
        config: Config | None = None,
        custom_prompts: dict[str, str] | None = None,
        max_iterations: int = 2,
    ):
        super().__init__(name, llm, system_prompt, config)
        self.prompts = {**DEFAULT_PROMPTS, **(custom_prompts or {})}
        self.max_iterations = max_iterations
        print(f"✅ {name} 初始化完成（Reflection 模式，最多迭代 {max_iterations} 轮）")

    # ---------------- 三个基本动作 ----------------

    def _initial(self, task: str) -> str:
        """生成初版内容"""
        print("✍️ [1/3] 生成初版内容...")
        prompt = self.prompts["initial"].format(task=task)
        return self.llm.invoke([{"role": "user", "content": prompt}])

    def _reflect(self, task: str, content: str) -> str:
        """审查内容并给出改进意见"""
        print("🔍 [2/3] 反思审查...")
        prompt = self.prompts["reflect"].format(task=task, content=content)
        return self.llm.invoke([{"role": "user", "content": prompt}])

    def _refine(self, task: str, last_attempt: str, feedback: str) -> str:
        """根据反馈重写内容"""
        print("🛠️ [3/3] 优化重写...")
        prompt = self.prompts["refine"].format(
            task=task,
            last_attempt=last_attempt,
            feedback=feedback,
        )
        return self.llm.invoke([{"role": "user", "content": prompt}])

    # ---------------- 主流程 ----------------

    def run(self, input_text: str, **kwargs) -> str:
        """生成 → （反思 → 优化）× N"""
        print(f"\n🤖 {self.name} 开始处理: {input_text}")

        content = self._initial(input_text)
        history_content = [content]

        for round_index in range(1, self.max_iterations + 1):
            feedback = self._reflect(input_text, content)

            if any(keyword in feedback for keyword in _DONE_KEYWORDS):
                print(f"✅ 第 {round_index} 轮反思判定：无需改进，提前结束")
                break

            content = self._refine(input_text, content, feedback)
            history_content.append(content)

        # 记录对话历史：用户任务 + 每轮产出
        self.add_message(Message(input_text, "user"))
        for round_index, item in enumerate(history_content, start=1):
            self.add_message(
                Message(item, "assistant", metadata={"round": round_index}),
            )

        print(f"✅ {self.name} 处理完成，共产生 {len(history_content)} 版内容")
        return content


if __name__ == "__main__":
    # 直接运行本文件可做最小自测
    from dotenv import load_dotenv

    load_dotenv()
    demo_agent = MyReflectionAgent(
        name="反思助手",
        llm=HelloAgentsLLM(provider="auto"),
        max_iterations=2,
    )
    print(demo_agent.run("用两句话解释什么是机器学习"))
