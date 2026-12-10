#!/usr/bin/env python3
"""Demo B —— API 集成方式：直接发数据给系统，看状态码。

和 RPA 的根本区别：不模拟人，走系统给机器的入口（HTTP 接口）。
所以它拿到的是结构化结果 —— 200 / 409 / 400 + JSON 错误原因，
可以直接写 if 分支，也可以并发批量处理。

特点（跑起来就能看到）：
  - 快：三条订单几十毫秒；再并发提 50 单也是亚秒级
  - 稳：不依赖界面，前端改版对它没影响
  - 明确：状态码就是契约，重复(409)/超限(400) 能精确分支
  - 死板：业务规则（多少钱算超限、什么算异常）必须写死在代码里，
          规则一变就要改代码发版
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import _common as C
import requests

TAG = "API"


def submit_one(order: dict) -> tuple[str, str, float]:
    """提交一单，按 HTTP 状态码分支处理（这就是 API 方式的核心优势）。"""
    started = time.perf_counter()
    resp = requests.post(f"{C.BASE}/api/orders", json=order, timeout=5)
    cost = (time.perf_counter() - started) * 1000
    if resp.status_code == 200:
        action = "录入成功"
    elif resp.status_code == 409:
        action = f"重复 -> 跳过（{resp.json()['message']}）"
    elif resp.status_code == 400:
        action = f"业务拒绝 -> 转人工审批（{resp.json()['message']}）"
    else:
        action = f"未知错误 {resp.status_code}"
    return order["no"], action, cost


def main() -> None:
    C.ensure_server()
    C.reset()

    # ---- 1. 常规批量：三条订单 ----
    began = time.perf_counter()
    for order in C.ORDERS:
        no, action, cost = submit_one(order)
        C.step(TAG, f"{no} {action}（{cost:.1f}ms）")
    C.step(TAG, f"三条串行耗时 {(time.perf_counter() - began):.3f}s")

    # ---- 2. 并发压测：RPA 做不到的事 ----
    bulk = [
        {"no": f"BULK-{i:04d}", "customer": f"客户{i}", "amount": 100 + i}
        for i in range(50)
    ]
    began = time.perf_counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(submit_one, bulk))
    ok = sum(1 for _, action, _ in results if action == "录入成功")
    C.step(TAG, f"并发提交 50 单：成功 {ok} 单，耗时 {(time.perf_counter() - began):.3f}s")

    C.step(TAG, "结论：快、稳、错误可编程，但'什么情况该转人工'这类判断要人提前写死在代码里")


if __name__ == "__main__":
    main()
