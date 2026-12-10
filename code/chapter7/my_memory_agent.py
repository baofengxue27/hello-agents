"""
my_memory_agent.py —— 给 SimpleAgent 补上「跨会话持久化记忆」

问题根因：
    hello_agents 的 SimpleAgent 只把对话存在内存里（self._history），
    进程结束/重新 new 一个 Agent，历史就清零了；
    LLM 本身也是无状态的，不会自己记住上一轮。

本模块的修复思路（不依赖任何外部服务）：
    1. JSONMemoryStore  把某个 session_id 的消息列表落盘为 JSON（原子写 + 文件锁）
    2. MemoryAgent      继承 SimpleAgent，__init__ 时读盘加载历史，每轮 run 后写盘
    3. memory_window    送进 LLM 的上下文只保留最近 N 条，避免 token 无限膨胀；
                        完整历史仍保存在磁盘上（归档）

用法见文件末尾 __main__ 或 test_memory_agent.py
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from hello_agents import HelloAgentsLLM, SimpleAgent
from hello_agents.core.message import Message

# 默认存储目录（可用环境变量 AGENT_MEMORY_DIR 覆盖）
DEFAULT_MEMORY_DIR = os.getenv("AGENT_MEMORY_DIR", ".agent_memory")


# --------------------------------------------------------------------------- #
# 1. 持久化存储层
# --------------------------------------------------------------------------- #
class JSONMemoryStore:
    """按 session_id 存/取消息历史，一个会话一个 JSON 文件。"""

    def __init__(self, base_dir: str | Path = DEFAULT_MEMORY_DIR):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    # --- 内部工具 ---
    @staticmethod
    def _safe_name(session_id: str) -> str:
        """防止 '../' 之类的路径穿越，同时允许中文会话名。"""
        cleaned = re.sub(r"[^0-9A-Za-z_.\-\u4e00-\u9fff]", "_", session_id.strip())
        if not cleaned:
            raise ValueError("session_id 不能为空")
        return cleaned[:100]

    def _path(self, session_id: str) -> Path:
        return self.base_dir / f"{self._safe_name(session_id)}.json"

    @staticmethod
    @contextmanager
    def _lock(path: Path) -> Iterator[None]:
        """跨进程写锁（POSIX 的 flock；Windows 或无权限时自动降级为无锁）。

        用 ExitStack 托管锁文件句柄：整个 yield 期间持锁，退出时自动关闭。
        """
        lock_file = path.with_suffix(".lock")
        with ExitStack() as stack:
            try:
                fh = stack.enter_context(open(lock_file, "a+", encoding="utf-8"))
            except OSError:
                # 锁文件建不出来（只读目录等）时退化为无锁，别让保存失败
                yield
                return

            try:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            except (ImportError, OSError):
                fcntl = None  # type: ignore[assignment]

            try:
                yield
            finally:
                if fcntl is not None:
                    with suppress(OSError):
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    # --- 对外接口 ---
    def load(self, session_id: str) -> list[Message]:
        path = self._path(session_id)
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # 文件损坏时不要让 Agent 起不来，退化成空历史
            return []

        messages: list[Message] = []
        for item in raw.get("messages", []):
            try:
                ts = item.get("timestamp")
                messages.append(
                    Message(
                        content=item["content"],
                        role=item["role"],
                        timestamp=datetime.fromisoformat(ts) if ts else datetime.now(),
                        metadata=item.get("metadata") or {},
                    )
                )
            except (KeyError, ValueError, TypeError):
                continue  # 单条脏数据跳过，不影响其他记录
        return messages

    def save(self, session_id: str, messages: list[Message]) -> None:
        path = self._path(session_id)
        payload = {
            "session_id": session_id,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "count": len(messages),
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "timestamp": m.timestamp.isoformat() if m.timestamp else None,
                    "metadata": m.metadata or {},
                }
                for m in messages
            ],
        }
        with self._lock(path):
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)  # 原子替换，避免写一半被读到

    def clear(self, session_id: str) -> None:
        self._path(session_id).unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# 2. 带记忆的 Agent
# --------------------------------------------------------------------------- #
class MemoryAgent(SimpleAgent):
    """
    在 SimpleAgent 之上加：启动时加载历史 + 每轮写盘 + 上下文窗口裁剪。

    参数：
        session_id     会话标识，同一 id 即同一段记忆（可按用户/项目区分）
        store          自定义存储后端，默认 JSONMemoryStore
        memory_window  送给 LLM 的最近消息条数（0/None 表示不裁剪，慎用）
        reset          为 True 时先清空该会话历史再开始
    """

    def __init__(
        self,
        name: str,
        llm: HelloAgentsLLM,
        session_id: str = "default",
        store: JSONMemoryStore | None = None,
        memory_window: int = 20,
        system_prompt: str | None = None,
        config: Any = None,
        reset: bool = False,
    ):
        super().__init__(name=name, llm=llm, system_prompt=system_prompt, config=config)
        self.session_id = session_id
        self.store = store or JSONMemoryStore()
        self.memory_window = memory_window

        if reset:
            self.store.clear(session_id)

        self._archive: list[Message] = self.store.load(session_id)  # 磁盘上的完整历史
        self._history = self._window(self._archive)                 # 送给 LLM 的窗口
        if self._archive:
            print(f"[memory] 已加载会话 '{session_id}' 的 {len(self._archive)} 条历史记录")

    def _window(self, messages: list[Message]) -> list[Message]:
        if not self.memory_window or self.memory_window <= 0:
            return list(messages)
        return list(messages[-self.memory_window:])

    def run(self, input_text: str, **kwargs) -> str:
        response = super().run(input_text, **kwargs)  # 父类会把这一问一答追加进 _history

        # 只把本轮新增的 user/assistant 两条写进归档，避免重复
        self._archive.extend(self._history[-2:])
        self.store.save(self.session_id, self._archive)
        self._history = self._window(self._archive)
        return response

    def forget(self) -> None:
        """清空当前会话的记忆（内存 + 磁盘）。"""
        self.store.clear(self.session_id)
        self._archive.clear()
        self._history.clear()


# --------------------------------------------------------------------------- #
# 3. 自测：python my_memory_agent.py turn1 / turn2 / reset
# --------------------------------------------------------------------------- #
class _EchoLLM:
    """离线假模型：能“看见”传入的消息条数，用来验证记忆是否被带进来。"""

    provider = "echo"
    model = "echo"

    def invoke(self, messages, **kwargs) -> str:
        users = [m["content"] for m in messages if m["role"] == "user"]
        return f"（echo）我收到了 {len(messages)} 条消息，其中用户消息 {len(users)} 条：{users}"

    def stream_invoke(self, messages, **kwargs):
        yield self.invoke(messages)


if __name__ == "__main__":
    import sys

    stage = sys.argv[1] if len(sys.argv) > 1 else "turn1"
    store = JSONMemoryStore()
    if stage == "reset":
        store.clear("study")
        print("已清空会话 study")
        sys.exit(0)

    # 真实场景换成 HelloAgentsLLM()；这里用 echo 方便离线验证
    llm = HelloAgentsLLM() if os.getenv("USE_REAL_LLM") == "1" else cast(HelloAgentsLLM, _EchoLLM())

    agent = MemoryAgent(
        name="学习助手",
        llm=llm,
        session_id="study",
        memory_window=20,
        system_prompt="你是一个耐心的学习助手，优先记住用户已经说过的学习进度。",
    )

    if stage == "turn1":
        print(agent.run("我叫张三，正在学习Python，目前掌握了基础语法"))
    else:
        print(agent.run("你还记得我的学习进度吗？"))
