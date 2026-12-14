"""
ContextBuilder 与 Agent 集成示例

展示如何将 ContextBuilder 集成到 Agent 中，实现：
1. 上下文感知的 Agent
2. 自动构建优化的上下文
3. 记忆管理与上下文构建的协同
"""
import os
from datetime import datetime

from dotenv import load_dotenv

# 与示例 01 的写法保持一致：先加载 .env，再导入 hello_agents，因此下面几行导入会有 E402 提示
load_dotenv()

from hello_agents import HelloAgentsLLM, SimpleAgent  # noqa: E402
from hello_agents.context import ContextBuilder, ContextConfig  # noqa: E402
from hello_agents.core.message import Message  # noqa: E402
from hello_agents.tools import MemoryTool, RAGTool  # noqa: E402

# 知识库目录与参考文档（每次运行都会执行入库，重复运行不会产生重复分块，见 main 中的说明）
KNOWLEDGE_BASE_PATH = "./knowledge_base"
KNOWLEDGE_DOC = os.path.join(KNOWLEDGE_BASE_PATH, "pandas_memory_optimization.md")


class ContextAwareAgent(SimpleAgent):
    """具有上下文感知能力的 Agent

    Args:
        name: Agent 名称
        llm: LLM 实例
        memory_tool: 记忆工具（可选）。传入后，构建上下文时会检索相关记忆，
                     并在每轮对话结束后把问答摘要写入记忆系统。
        rag_tool: RAG 工具（可选）。传入后，构建上下文时会检索知识库，作为事实证据。
        verbose: 是否打印每轮构建出的上下文，便于观察 [State]、[Evidence]、[Context] 段的内容。
    """

    def __init__(
        self,
        name: str,
        llm: HelloAgentsLLM,
        memory_tool: MemoryTool | None = None,
        rag_tool: RAGTool | None = None,
        verbose: bool = False,
        **kwargs
    ):
        super().__init__(name=name, llm=llm, **kwargs)
        self.memory_tool = memory_tool
        self.rag_tool = rag_tool
        self.verbose = verbose

        # 初始化上下文构建器
        self.context_builder = ContextBuilder(
            memory_tool=memory_tool,
            rag_tool=rag_tool,
            # min_relevance 必须设为 0：
            # Select 阶段按“空格分词后的交集”计算相关性，中文没有空格，得分恒为 0，
            # 默认阈值 0.3 会把记忆、RAG 结果和对话历史全部过滤掉，第二轮对话就会丢失上下文。
            config=ContextConfig(max_tokens=4000, min_relevance=0)
        )

        self.conversation_history = []

    def run(self, user_input: str) -> str:
        """运行 Agent,自动构建优化的上下文"""

        # 1. 使用 ContextBuilder 构建优化的上下文
        optimized_context = self.context_builder.build(
            user_query=user_input,
            conversation_history=self.conversation_history,
            system_instructions=self.system_prompt
        )
        if self.verbose:
            print("-" * 80)
            print("本轮构建的上下文:")
            print("-" * 80)
            print(optimized_context)

        # 2. 使用优化后的上下文调用 LLM
        #    HelloAgentsLLM.invoke() 直接返回字符串，不是响应对象，不能再取 .content
        messages = [
            {"role": "system", "content": optimized_context},
            {"role": "user", "content": user_input}
        ]
        response = self.llm.invoke(messages)

        # 3. 更新对话历史
        self.conversation_history.append(
            Message(content=user_input, role="user", timestamp=datetime.now())
        )
        self.conversation_history.append(
            Message(content=response, role="assistant", timestamp=datetime.now())
        )

        # 4. 将本轮交互记录到记忆系统（下一轮构建上下文时即可被检索到）
        if self.memory_tool:
            summary = response if len(response) <= 200 else response[:200] + "..."
            self.memory_tool.run({
                "action": "add",
                "content": f"Q: {user_input}\nA: {summary}",  # 摘要
                "memory_type": "episodic",
                "importance": 0.6
            })

        return response


def main():
    print("=" * 80)
    print("ContextBuilder 与 Agent 集成示例")
    print("=" * 80 + "\n")

    # 配置 LLM
    llm = HelloAgentsLLM()

    # 初始化记忆与 RAG 工具（依赖本地的 Qdrant、Neo4j 服务）
    # 不想启用它们时，把对应的变量改为 None 即可，Agent 仍可仅凭对话历史工作
    memory_tool = MemoryTool(user_id="user123")
    rag_tool = RAGTool(knowledge_base_path=KNOWLEDGE_BASE_PATH)

    # 给知识库灌入参考文档，否则 RAG 检索不到任何内容，[Evidence] 段里就不会有知识库来源的依据。
    # 分块大小取 400：默认的 800 会把整篇文档合并成一个分块，无论问什么都只能检索到同一小段开头；拆成两块后检索结果更聚焦。
    # 分块 ID 由“文件路径 + 分块内容”哈希得到，所以重复运行只是覆盖同一条数据，不会越积越多。
    print(rag_tool.run({
        "action": "add_document",
        "file_path": KNOWLEDGE_DOC,
        "chunk_size": 400,
        "chunk_overlap": 50
    }))
    print()

    # 使用示例
    agent = ContextAwareAgent(
        name="数据分析顾问",
        llm=llm,
        system_prompt="你是一位资深的Python数据工程顾问。",
        memory_tool=memory_tool,
        rag_tool=rag_tool,
        verbose=True
    )

    # 进行对话
    response = agent.run("如何优化Pandas的内存占用?")
    print(f"\n助手回答:\n{response}\n")

    # 继续对话。这个问题本身没有主语，Agent 必须依靠上下文里的对话历史才能理解它指什么
    response = agent.run("能给出具体的代码示例吗?")
    print(f"\n助手回答:\n{response}\n")

    print("=" * 80)


if __name__ == "__main__":
    main()
