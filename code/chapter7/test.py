"""记忆 + RAG 工具示例。

启动噪声与耗时治理集中在 _quiet_env 中（详见该模块注释），要点：
  * HF_HUB_OFFLINE=1：直接读本地模型缓存，避免每次运行因联网探测失败重试 1~2 分钟；
  * 分级日志：hello_agents 保持 INFO（保留 Qdrant/Neo4j 连接、健康状态等提示），
    第三方库压到 WARNING；
  * 提前导入 torch.distributed.elastic 并重定向 stderr：吞掉 macOS 专属 NOTE。

日志开关：
  HELLO_AGENTS_LOG=WARNING      连 hello_agents 的初始化提示一起静音
  HELLO_AGENTS_LOG=DEBUG        查看记忆/检索的详细过程
  HELLO_AGENTS_PKG_LOG=INFO     放开 sentence_transformers / httpx 等第三方库日志
"""

import os
import sys

# PyCharm 的 AI profiler 用 runpy.run_path() 执行脚本，不会把脚本目录加入 sys.path，
# 这里按 __file__ 显式补上，保证 `import _quiet_env` 在任何启动方式下都能找到同目录模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _quiet_env  # noqa: E402,F401  必须最先导入：环境变量与日志需早于第三方库生效
from hello_agents import HelloAgentsLLM, SimpleAgent, ToolRegistry  # noqa: E402
from hello_agents.tools import MemoryTool, RAGTool  # noqa: E402

# 创建LLM实例
llm = HelloAgentsLLM()

# 创建工具注册表
tool_registry = ToolRegistry()

# 添加记忆工具
memory_tool = MemoryTool(user_id="user123")
tool_registry.register_tool(memory_tool)

# 添加RAG工具
rag_tool = RAGTool(knowledge_base_path="./knowledge_base")
tool_registry.register_tool(rag_tool)

# 创建Agent并配置工具
agent = SimpleAgent(
    name="智能助手",
    llm=llm,
    system_prompt="你是一个有记忆和知识检索能力的AI助手",
    tool_registry=tool_registry
)

# 开始对话
response = agent.run("你好！请记住我叫张三，我是一名Python开发者")
print(response)
