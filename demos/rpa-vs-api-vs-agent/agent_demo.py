#!/usr/bin/env python3
"""Demo C —— Agent 方式：给它工具和业务口径，让它自己决定怎么做。

和 API 方式的区别不在"怎么通信"（Agent 也是调接口），
而在于"谁做判断"：
  - API 方式：判断规则由程序员写死（if 409 -> skip; if 400 -> 转人工）
  - Agent 方式：只把工具 + 业务口径交给大模型，由模型看现场情况自己决定
                先查状态？要不要提交？遇到超限怎么办？最后怎么汇报？

特点（跑起来就能看到）：
  - 灵活：没有 if-else 硬编码，规则用自然语言描述，改口径不用改代码
  - 自主：重复的单它会先查再跳过；超限的单它会转人工并说明理由
  - 可解释：最后用中文写一段带归纳的总结，而不是三行日志
  - 代价：慢（每单一次 LLM 往返）、有不确定性、要花钱、需要可观测与边界约束
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
from typing import Any

import _common as C
from dotenv import load_dotenv
from openai import OpenAI

TAG = "AGENT"
ESCALATION_FILE = pathlib.Path(tempfile.gettempdir()) / "agent_escalations.json"
ROOT = pathlib.Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

SYSTEM_PROMPT = f"""你是订单录入助手，负责把待录入订单登记到 CRM 系统。

业务口径（不是 if-else，是给你的判断依据）：
1. 先查这单是否已存在：已存在就不要重复提交，记为"重复跳过"。
2. 金额 > 5000 的订单不能直接录入，必须调用 escalate_to_human 转人工，并写明原因。
3. 其余正常提交。
4. 每单处理完继续下一单，不要停下来问我。
5. 全部处理完后，用中文给一份简短总结（成功几单、跳过几单、转人工几单、下一步建议）。

CRM 系统地址：{C.BASE}"""

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "查询订单在 CRM 中是否已存在及其状态",
            "parameters": {
                "type": "object",
                "properties": {"no": {"type": "string", "description": "订单号"}},
                "required": ["no"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_order",
            "description": "在 CRM 中创建一条订单记录",
            "parameters": {
                "type": "object",
                "properties": {
                    "no": {"type": "string", "description": "订单号"},
                    "customer": {"type": "string", "description": "客户名"},
                    "amount": {"type": "number", "description": "订单金额"},
                },
                "required": ["no", "customer", "amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "把订单转交人工处理（金额超限或数据存疑时使用）",
            "parameters": {
                "type": "object",
                "properties": {
                    "no": {"type": "string", "description": "订单号"},
                    "reason": {"type": "string", "description": "转人工的原因"},
                },
                "required": ["no", "reason"],
            },
        },
    },
]


def call_tool(name: str, args: dict) -> dict:
    """Agent 的工具层：这里就是普通 HTTP 调用，和 Demo B 没有本质区别。"""
    import requests  # 延迟导入，保持顶部 import 块干净

    if name == "get_order":
        resp = requests.get(f"{C.BASE}/api/orders/{args['no']}", timeout=5)
        return {"found": resp.status_code == 200, "data": resp.json()}
    if name == "create_order":
        resp = requests.post(
            f"{C.BASE}/api/orders",
            json={"no": args["no"], "customer": args["customer"], "amount": args["amount"]},
            timeout=5,
        )
        return {"http_status": resp.status_code, "data": resp.json()}
    if name == "escalate_to_human":
        try:
            done: list[dict[str, Any]] = (
                json.loads(ESCALATION_FILE.read_text(encoding="utf-8"))
                if ESCALATION_FILE.exists()
                else []
            )
        except json.JSONDecodeError:
            done = []
        done.append({"no": args["no"], "reason": args["reason"]})
        ESCALATION_FILE.write_text(json.dumps(done, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "queued": args["no"]}
    return {"error": f"未知工具 {name}"}


def main() -> None:
    if not os.environ.get("LLM_API_KEY"):
        raise SystemExit("缺少 LLM_API_KEY，请先配置 .env")

    ESCALATION_FILE.unlink(missing_ok=True)
    C.ensure_server()
    C.reset()

    client = OpenAI(
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.environ.get("LLM_BASE_URL") or None,
    )
    model = os.environ.get("LLM_MODEL_ID", "gpt-4o-mini")

    task = "待录入订单：\n" + "\n".join(
        f"- {o['no']} / {o['customer']} / 金额 {o['amount']}" for o in C.ORDERS
    )
    # openai SDK 的 Param 类型是 TypedDict 联合，这里用 Any 保持 demo 可读
    messages: list[Any] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]

    for turn in range(1, 12):
        resp = client.chat.completions.create(
            model=model, messages=messages, tools=TOOLS, temperature=0
        )
        msg = resp.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            C.step(TAG, f"模型第 {turn} 轮结束，最终回答：")
            print("\n" + (msg.content or "").strip() + "\n")
            break

        for call in msg.tool_calls:
            fn = getattr(call, "function", None)  # 兼容 custom tool call 分支
            if fn is None:
                continue
            try:
                args = json.loads(fn.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            C.step(TAG, f"模型决定调用 {fn.name}({json.dumps(args, ensure_ascii=False)})")
            result = call_tool(fn.name, args)
            C.step(TAG, f"  工具返回 {json.dumps(result, ensure_ascii=False)[:160]}")
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    else:
        C.step(TAG, "达到轮次上限仍未结束，说明需要给 Agent 加边界/兜底策略")

    if ESCALATION_FILE.exists():
        C.step(TAG, f"人工队列：{ESCALATION_FILE.read_text(encoding='utf-8')}")


if __name__ == "__main__":
    main()
