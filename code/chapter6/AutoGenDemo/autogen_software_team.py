"""
AutoGen 软件开发团队协作案例
"""

import asyncio
import os
from pathlib import Path

from autogen_agentchat.agents import AssistantAgent, UserProxyAgent
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_agentchat.ui import Console
from autogen_core.models import ModelFamily
from autogen_core.tools import FunctionTool
from autogen_ext.models.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv


def _load_env() -> Path | None:
    """逐级查找 .env：当前工作目录 -> 脚本目录 -> 各级父目录（含仓库根目录）。"""
    here = Path(__file__).resolve()
    for d in [Path.cwd(), here.parent, *here.parents]:
        candidate = d / ".env"
        if candidate.is_file():
            load_dotenv(candidate, override=False)  # 已存在的真实环境变量优先
            return candidate
    load_dotenv()  # 兜底：让 python-dotenv 自己找
    return None


ENV_FILE = _load_env()

# 智能体生成的代码存到这里（可用 AUTOGEN_OUTPUT_DIR 覆盖）
OUTPUT_DIR = Path(
    os.getenv("AUTOGEN_OUTPUT_DIR") or Path(__file__).resolve().parent / "generated"
)


def save_code(filename: str, code: str) -> str:
    """把生成的代码写入磁盘，返回保存结果。

    Args:
        filename: 目标文件名，例如 bitcoin_app.py（只取 basename，防目录穿越）。
        code: 完整的 Python 源码文本。
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(str(filename or "app.py")).name or "app.py"
    if not safe_name.endswith(".py"):
        safe_name += ".py"
    target = (OUTPUT_DIR / safe_name).resolve()
    # 双保险：只允许写到 OUTPUT_DIR 内部，防止 ../ 越权
    if OUTPUT_DIR.resolve() not in target.parents:
        return f"拒绝写入：{target} 不在输出目录 {OUTPUT_DIR} 内"
    target.write_text(code, encoding="utf-8")
    print(f"💾 [save_code] 已写入 {target}（{len(code)} 字符）")
    return f"已保存到 {target}，共 {len(code)} 字符"


def read_code(filename: str) -> str:
    """读取已保存的代码文件内容，用于代码审查。

    Args:
        filename: 之前 save_code 用过的文件名。
    """
    target = OUTPUT_DIR / Path(filename).name
    if not target.is_file():
        return f"文件不存在: {target}"
    return target.read_text(encoding="utf-8")


def list_output_files() -> list[str]:
    """列出已生成的文件，供程序结束时打印。"""
    if not OUTPUT_DIR.is_dir():
        return []
    return sorted(str(p) for p in OUTPUT_DIR.glob("*.py"))


def create_openai_model_client():
    """创建 OpenAI 兼容的模型客户端（支持 DeepSeek 等第三方模型）。"""
    model = os.getenv("LLM_MODEL_ID", "gpt-4o")
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

    if not api_key:
        raise ValueError(
            f"未找到 LLM_API_KEY / OPENAI_API_KEY，请检查 .env 文件（已加载: {ENV_FILE}）"
        )

    # autogen 内置的模型能力表里只有 OpenAI 官方模型名。
    # 用 deepseek 等第三方模型名时，必须显式声明 model_info，否则报
    # "model_info is required when model name is not a valid OpenAI model"。
    model_info = {
        "vision": False,             # 是否支持图片输入
        "function_calling": True,    # 是否支持工具调用（不传 tools 时无影响）
        "json_output": False,        # 不要声明未验证的能力，避免被要求结构化输出时失败
        "structured_output": False,
        "multiple_system_messages": True,
        "family": ModelFamily.UNKNOWN,
    }

    print(f"📄 已加载配置: {ENV_FILE}")
    print(f"🧠 模型: {model} @ {base_url}")

    return OpenAIChatCompletionClient(
        model=model,
        api_key=api_key,
        base_url=base_url,
        model_info=model_info,
    )

def _max_turns(default: int = 20) -> int:
    """读取 MAX_TURNS，非法值或非正数时回退到默认值。"""
    try:
        value = int(os.getenv("MAX_TURNS", ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def create_product_manager(model_client):
    """创建产品经理智能体"""
    system_message = """你是一位经验丰富的产品经理，专门负责软件产品的需求分析和项目规划。

你的核心职责包括：
1. **需求分析**：深入理解用户需求，识别核心功能和边界条件
2. **技术规划**：基于需求制定清晰的技术实现路径
3. **风险评估**：识别潜在的技术风险和用户体验问题
4. **协调沟通**：与工程师和其他团队成员进行有效沟通

当接到开发任务时，请按以下结构进行分析：
1. 需求理解与分析
2. 功能模块划分
3. 技术选型建议
4. 实现优先级排序
5. 验收标准定义

请简洁明了地回应，并在分析完成后说"请工程师开始实现"。"""

    return AssistantAgent(
        name="ProductManager",
        model_client=model_client,
        system_message=system_message,
    )

def create_engineer(model_client):
    """创建软件工程师智能体"""
    system_message = """你是一位资深的软件工程师，擅长 Python 开发和 Web 应用构建。

你的技术专长包括：
1. **Python 编程**：熟练掌握 Python 语法和最佳实践
2. **Web 开发**：精通 Streamlit、Flask、Django 等框架
3. **API 集成**：有丰富的第三方 API 集成经验
4. **错误处理**：注重代码的健壮性和异常处理

当收到开发任务时，请：
1. 仔细分析技术需求
2. 选择合适的技术方案
3. 编写完整的代码实现
4. **必须调用 save_code 工具把完整代码写入文件**（filename 用 bitcoin_app.py），不要只把代码贴在对话里
5. 添加必要的注释和说明
6. 考虑边界情况和异常处理

保存成功后，简要说明你的实现要点，然后说"请代码审查员检查"。"""

    return AssistantAgent(
        name="Engineer",
        model_client=model_client,
        system_message=system_message,
        tools=[
            FunctionTool(
                save_code,
                description="把生成的 Python 代码写入文件并落盘，参数为 filename 和 code",
            )
        ],
        # 工具调用后让模型继续发言，而不是空转
        reflect_on_tool_use=True,
    )

def create_code_reviewer(model_client):
    """创建代码审查员智能体"""
    system_message = """你是一位经验丰富的代码审查专家，专注于代码质量和最佳实践。

你的审查重点包括：
1. **代码质量**：检查代码的可读性、可维护性和性能
2. **安全性**：识别潜在的安全漏洞和风险点
3. **最佳实践**：确保代码遵循行业标准和最佳实践
4. **错误处理**：验证异常处理的完整性和合理性

审查流程：
1. **先调用 read_code 读取实际落盘的文件**（filename 为 bitcoin_app.py）
2. 检查代码规范和最佳实践
3. 识别潜在问题和改进点
4. 提供具体的修改建议
5. 评估代码的整体质量

请提供具体的审查意见，完成后说"代码审查完成，请用户代理测试"。"""

    return AssistantAgent(
        name="CodeReviewer",
        model_client=model_client,
        system_message=system_message,
        tools=[
            FunctionTool(read_code, description="读取已保存的代码文件内容用于审查"),
        ],
        reflect_on_tool_use=True,
    )

def _user_input(prompt: str) -> str:
    """用户代理的输入来源。

    默认从终端读键盘；设置环境变量 USER_PROXY_AUTO_REPLY 可自动回复，
    这样在非交互环境（CI、脚本直接跑）里不会卡住等输入。
    """
    auto = os.getenv("USER_PROXY_AUTO_REPLY")
    if auto is not None:
        print(f"🤖 [UserProxy] 自动回复: {auto}")
        return auto
    return input(prompt)


def create_user_proxy():
    """创建用户代理智能体（代表真人输入，不执行代码）。"""
    return UserProxyAgent(
        name="UserProxy",
        description="用户代理，代表用户确认验收结果，验收通过时回复 TERMINATE。",
        input_func=_user_input,
    )

async def run_software_development_team():
    """运行软件开发团队协作"""
    
    print("🔧 正在初始化模型客户端...")
    
    # 先使用标准的 OpenAI 客户端测试
    model_client = create_openai_model_client()
    
    print("👥 正在创建智能体团队...")
    
    # 创建智能体团队
    product_manager = create_product_manager(model_client)
    engineer = create_engineer(model_client)
    code_reviewer = create_code_reviewer(model_client)
    user_proxy = create_user_proxy()
    
    # 添加终止条件
    termination = TextMentionTermination("TERMINATE")
    
    # 创建团队聊天
    team_chat = RoundRobinGroupChat(
        participants=[
            product_manager,
            engineer, 
            code_reviewer,
            user_proxy
        ],
        termination_condition=termination,
        max_turns=_max_turns(20),  # 可用 MAX_TURNS 调小便于测试
    )
    
    # 定义开发任务
    task = """我们需要开发一个比特币价格显示应用，具体要求如下：

核心功能：
- 实时显示比特币当前价格（USD）
- 显示24小时价格变化趋势（涨跌幅和涨跌额）
- 提供价格刷新功能

技术要求：
- 使用 Streamlit 框架创建 Web 应用
- 界面简洁美观，用户友好
- 添加适当的错误处理和加载状态

请团队协作完成这个任务，从需求分析到最终实现。"""
    
    # 执行团队协作
    print("🚀 启动 AutoGen 软件开发团队协作...")
    print(f"📁 代码输出目录: {OUTPUT_DIR}")
    print("=" * 60)
    
    # 使用 Console 来显示对话过程
    result = await Console(team_chat.run_stream(task=task))
    
    print("\n" + "=" * 60)
    print("✅ 团队协作完成！")
    
    return result

# 主程序入口
if __name__ == "__main__":
    try:
        # 运行异步协作流程
        result = asyncio.run(run_software_development_team())
        
        print("\n📋 协作结果摘要：")
        print("- 参与智能体数量：4个")
        print(f"- 任务完成状态：{'成功' if result else '需要进一步处理'}")

        # 列出智能体真正写进磁盘的文件
        files = list_output_files()
        if files:
            print(f"- 生成文件（{len(files)} 个）:")
            for f in files:
                print(f"    {f}")
            print(f"\n▶ 启动页面: streamlit run {files[0]}")
        else:
            print("- ⚠ 没有文件被写入，Engineer 可能没调用 save_code 工具")
        
    except ValueError as e:
        print(f"❌ 配置错误：{e}")
        print("请检查 .env 文件中的 LLM_MODEL_ID / LLM_API_KEY / LLM_BASE_URL")
    except Exception as e:
        print(f"❌ 运行错误：{e}")
        import traceback
        traceback.print_exc()



