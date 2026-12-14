from pathlib import Path

from hello_agents.tools import TerminalTool

# 使用第九章自带的示例代码库；以脚本所在目录为基准，从任何目录运行都能找到它
chapter_dir = Path(__file__).resolve().parent
terminal = TerminalTool(workspace=str(chapter_dir / "codebase"))

# 每个命令的返回结果都用 print 输出，避免命令失败时没有任何提示

# 第一步:查看项目根目录
print(terminal.run({"command": "ls -la"}))

# 第二步:查看目录结构（tree 在 macOS 上默认没有安装，需先执行 brew install tree；这里用 find 代替）
print(terminal.run({"command": "find . -type f -name '*.py'"}))

# 第三步:搜索特定模式（grep 没有匹配到内容时返回码为 1，属于正常现象）
print(terminal.run({"command": "grep -r 'def process' ."}))
