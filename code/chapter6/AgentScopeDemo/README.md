# AgentScope 三国狼人杀案例

本目录包含第六章 AgentScope 框架的完整实战案例，展示了如何使用 AgentScope 构建一个融合中国古典文化元素的多智能体在线游戏。

## 📁 文件说明

- `main_cn.py` - 主要游戏逻辑和控制器
- `prompt_cn.py` - 中文提示词管理
- `game_roles.py` - 游戏角色定义和配置
- `structured_output_cn.py` - 结构化输出模型定义
- `utils_cn.py` - 游戏工具函数和辅助方法
- `README.md` - 本说明文档

## 🎮 案例特点

- **消息驱动架构**：展示 AgentScope 的核心消息传递机制
- **并发协作**：演示多智能体同时在线的实时交互
- **角色扮演**：每个智能体具备双重身份（游戏角色+三国人物）
- **结构化输出**：通过 Pydantic 模型约束智能体行为
- **容错机制**：单个智能体异常不影响整体游戏流程

## 🛠️ 环境准备

### 1. 安装依赖（AgentScope 1.x 独立环境）

本案例使用 AgentScope **1.x** API（`ReActAgent` / `MsgHub`），与仓库根目录
`agentscope>=2.0.12` 不兼容，必须使用独立虚拟环境：

```bash
cd code/chapter6/AgentScopeDemo
uv venv --python 3.12 .venv-as1
uv pip install --python .venv-as1/bin/python -r requirements.txt
```

> 不用手动执行也行：`main_cn.py` 内置了 `bootstrap_as1.py` 引导器，检测到
> 当前解释器不是 1.x 时会**自动创建 `.venv-as1` 并安装依赖**，然后切换过去运行。
>
> 注意：`agentscope==1.0.21` 需要 `mcp<2`，否则 `agentscope` 导入时会把
> `mcp 2.x` 的不兼容 API 带进来直接报 ImportError。
> 另外它还会在包导入时 `import tqdm`（`agentscope.evaluate`），
> 所以 `requirements.txt` 里显式列了 `tqdm`。

### 2. 配置模型（OpenAI 兼容，无需 DashScope）

模型配置由 `model_config.py` 自动从**项目根目录 `.env`** 读取，按优先级：

| 优先级 | 变量 |
|---|---|
| 1 | `AGENT_API_KEY` / `AGENT_BASE_URL` / `AGENT_MODEL_NAME` |
| 2 | `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL_ID` |
| 3 | `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `MODEL_NAME` |

自检当前生效模型：

```bash
.venv-as1/bin/python model_config.py
```

> 模型默认使用非流式（`stream=False`）：agentscope 1.0.21 的流式解析在
> OpenAI 兼容网关返回 `audio: null` 时会抛 `TypeError`。

### 3. 运行游戏

三种方式任选，都无需手动切换解释器：

```bash
# 方式 1：一键脚本（环境不存在会自动创建）
./run.sh

# 方式 2：显式指定 1.x 解释器
.venv-as1/bin/python main_cn.py

# 方式 3：IDE 里直接 Run main_cn.py（用仓库根 .venv 也行）
uv run .venv/bin/python main_cn.py
```

> 💡 方式 3 能跑通是因为 `main_cn.py` 顶部调用了
> `bootstrap_as1.ensure_agentscope_1x()`：检测到根 `.venv` 是
> `agentscope 2.x` 时，会自动切换到 `.venv-as1` 重新执行脚本，
> 因此不会再报 `ImportError: cannot import name 'ReActAgent' from 'agentscope.agent'`。
> 若想强制报错而不是自动切换，可设置 `AGENTSCOPE_AS1_BOOTSTRAPPED=1`。

## 🎭 游戏角色说明

### 游戏角色
- **狼人**：夜晚击杀好人，白天隐藏身份
- **预言家**：每晚查验一名玩家身份
- **女巫**：拥有解药和毒药各一瓶
- **猎人**：被投票出局时可开枪带走一名玩家
- **村民**：通过推理和投票找出狼人

### 三国人物
- **刘备**：仁德宽厚，善于团结众人
- **关羽**：忠义刚烈，言辞直接
- **张飞**：性格豪爽，容易冲动
- **诸葛亮**：智慧超群，分析透彻
- **曹操**：雄才大略，善于权谋
- **司马懿**：深谋远虑，城府极深

## 🏗️ 架构设计

### 分层架构
```
游戏控制层 (ThreeKingdomsWerewolfGame)
    ├── 游戏状态管理
    ├── 流程控制
    └── 胜负判定

智能体交互层 (MsgHub)
    ├── 消息路由
    ├── 并发处理
    └── 状态同步

角色建模层 (DialogAgent)
    ├── 角色提示词
    ├── 结构化输出
    └── 行为约束
```

### 核心组件

**1. 消息中心 (MsgHub)**
```python
async with MsgHub(
    participants=self.werewolves,
    enable_auto_broadcast=True
) as hub:
    # 狼人夜晚讨论
    for wolf in self.werewolves:
        await wolf(structured_model=DiscussionModelCN)
```

**2. 结构化输出**
```python
class VoteModelCN(BaseModel):
    vote: str = Field(description="投票目标玩家姓名")
    reason: str = Field(description="投票理由")
    confidence: int = Field(ge=1, le=10, description="信心程度")
```

**3. 并发管道**
```python
vote_msgs = await fanout_pipeline(
    self.alive_players,
    msg=vote_announcement,
    structured_model=get_vote_model_cn(self.alive_players),
    enable_gather=False,
)
```

## 🎯 游戏流程

### 夜晚阶段
1. **狼人讨论**：狼人通过 MsgHub 协商击杀目标
2. **预言家查验**：预言家选择查验对象
3. **女巫行动**：女巫决定是否使用解药/毒药

### 白天阶段
1. **死亡公布**：公布夜晚死亡玩家
2. **自由讨论**：所有存活玩家参与讨论
3. **投票淘汰**：投票选择淘汰对象
4. **猎人技能**：被淘汰的猎人可开枪

## 🔧 自定义配置

### 修改游戏人数
```python
# 在 main_cn.py 中修改
await game.setup_game(player_count=8)  # 支持 6-12 人
```

### 添加新角色
```python
# 在 game_roles.py 中添加
ROLES["守护者"] = {
    "description": "守护者",
    "ability": "每晚可以守护一名玩家",
    "team": "好人阵营"
}
```

### 自定义提示词
```python
# 在 prompt_cn.py 中修改
def get_role_prompt(role: str, character: str) -> str:
    # 自定义角色提示词逻辑
    pass
```

## 🐛 常见问题

### Q: 游戏无法启动？
A: 检查以下几点：
- 确认 DASHSCOPE_API_KEY 环境变量已设置
- 验证 API Key 是否有效
- 检查网络连接是否正常

### Q: 智能体输出格式错误？
A: 可能原因：
- 模型理解能力限制
- 提示词设计不够清晰
- 结构化输出约束过于复杂

### Q: 游戏流程卡住？
A: 建议：
- 检查 MsgHub 的消息传递
- 验证并发管道的执行状态
- 查看控制台错误日志

## 📚 技术亮点

### 1. 消息驱动架构
- 智能体间完全通过消息交互
- 支持异步并发处理
- 天然的分布式能力

### 2. 结构化输出约束
- 游戏规则转化为代码约束
- 提升系统稳定性和可预测性
- 便于调试和监控

### 3. 双重角色建模
- 游戏角色 + 三国人物的创新设计
- 展现不同人格的策略差异
- 增强游戏的趣味性和真实感

## 🚀 扩展方向

- **增加游戏模式**：支持更多狼人杀变体
- **优化 AI 策略**：提升智能体的游戏水平
- **可视化界面**：开发 Web 或桌面客户端
- **实时观战**：支持人类玩家观战和互动
- **数据分析**：统计游戏数据和智能体表现

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request：
- 报告游戏 Bug 或异常
- 提出新功能建议
- 优化代码实现
- 完善文档说明

---

*本案例是 Hello-Agents 教程第六章的核心实战项目，展示了 AgentScope 框架在构建复杂多智能体应用方面的强大能力。*