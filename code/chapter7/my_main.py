# my_main.py
import pathlib
import sys

# 兼容 PyCharm「AI Profiler」等用 runpy.run_path() 启动的场景：
# runpy 不会把脚本所在目录加入 sys.path，导致 import 同级模块（如 my_llm）失败。
# 等价于 `python my_main.py` 时 sys.path[0] 的默认行为。
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dotenv import load_dotenv
from my_llm import MyLLM  # 注意：这里导入我们自己的类

# 加载环境变量
load_dotenv()

# 实例化我们重写的客户端，并指定provider
# llm = MyLLM(provider="modelscope")
llm = MyLLM(provider="modelscope")
# ollama
# llm = HelloAgentsLLM(
#     provider="ollama",
#     model="deepseek-r1:1.5b", # 需与 `ollama run` 指定的模型一致
#     base_url="http://localhost:11434/v1",
#     # 本地 ollama 服务无需真实 Key，框架会自动用占位值
# )
# 准备消息
messages = [{"role": "user", "content": "你好，请介绍一下你自己。"}]

# 发起调用，think等方法都已从父类继承，无需重写
response_stream = llm.think(messages)

# 打印响应
print("ModelScope Response:")
for chunk in response_stream:
    # chunk在my_llm库中已经打印过一遍，这里只需要pass即可
    # print(chunk, end="", flush=True)
    pass