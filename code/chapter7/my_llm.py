"""自定义 LLM 客户端（继承 HelloAgentsLLM），演示如何扩展 provider。

注意：ModelScope 的凭证在本仓库 .env 里存的是 OPENAI_API_KEY（ms- 开头），
并没有单独的 MODELSCOPE_API_KEY，所以下面做了兼容兜底；模型名同理，
ModelScope 需要 "deepseek-ai/DeepSeek-V4.1-Flash-1017" 这种写法（MODEL_NAME）。
"""
import os

from hello_agents import HelloAgentsLLM
from hello_agents.core.llm import SUPPORTED_PROVIDERS
from openai import OpenAI


class MyLLM(HelloAgentsLLM):
    def __init__(
            self,
            model: str | None = None,
            api_key: str | None = None,
            base_url: str | None = None,
            provider: SUPPORTED_PROVIDERS | None = "auto",
            **kwargs
    ):
        # 检查provider是否为我们想处理的'modelscope'
        if provider == "modelscope":
            print("正在使用自定义的 ModelScope Provider")
            self.provider = "modelscope"

            # 解析 ModelScope 的凭证（MODELSCOPE_API_KEY 不存在时用 OPENAI_API_KEY 兜底）
            self.api_key = (
                    api_key
                    or os.getenv("MODELSCOPE_API_KEY")
                    or os.getenv("OPENAI_API_KEY")
            )
            self.base_url = base_url or os.getenv("OPENAI_BASE_URL") or "https://api-inference.modelscope.cn/v1/"

            # 验证凭证是否存在
            if not self.api_key:
                raise ValueError("ModelScope API key not found. Please set MODELSCOPE_API_KEY environment variable.")

            # 设置默认模型和其他参数（ModelScope 用 MODEL_NAME 这种带斜杠的模型 ID）
            self.model = model or os.getenv("MODEL_NAME") or "Qwen/Qwen2.5-VL-72B-Instruct"
            self.temperature = kwargs.get('temperature', 0.7)
            self.max_tokens = kwargs.get('max_tokens')
            self.timeout = kwargs.get('timeout', 60)

            # 使用获取的参数创建OpenAI客户端实例
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout)

        else:
            # 如果不是 modelscope, 则完全使用父类的原始逻辑来处理
            super().__init__(model=model, api_key=api_key, base_url=base_url, provider=provider, **kwargs)
