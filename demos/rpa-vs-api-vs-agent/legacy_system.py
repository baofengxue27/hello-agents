#!/usr/bin/env python3
"""模拟的"老 CRM 系统"——三个 demo 共同的作业对象。

它故意同时暴露两个入口：
1. 页面层（HTML 表单 + 按钮）——RPA 只能走这层，靠"看页面、点按钮"干活
2. 接口层（REST API）——API 集成和 Agent 走这层，靠"发数据、看状态码"干活

业务规则（写死在系统里，不因调用方式改变）：
- 订单已存在        -> 页面层提示"已存在"，接口层返回 409
- 金额 > 5000       -> 页面层提示"需人工审批"，接口层返回 400
- 其余              -> 录入成功

启动：uvicorn legacy_system:app --port 8801
"""
from __future__ import annotations

import json
import pathlib
import tempfile
import threading

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

DB_FILE = pathlib.Path(tempfile.gettempdir()) / "legacy_crm_db.json"
LOCK = threading.Lock()
AMOUNT_LIMIT = 5000

# 系统里"本来就存在"的订单：用来演示重复提交
SEED = {
    "ORD-1001": {
        "no": "ORD-1001",
        "customer": "张三",
        "amount": 800,
        "status": "已录入",
    }
}


def _load() -> dict:
    try:
        return json.loads(DB_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {k: dict(v) for k, v in SEED.items()}
    except json.JSONDecodeError:
        # 数据文件被写坏时回退到初始数据，避免 demo 直接崩
        return {k: dict(v) for k, v in SEED.items()}


def _save(data: dict) -> None:
    DB_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


app = FastAPI(title="老CRM（模拟）")


# ---------------------------------------------------------------- 接口层
@app.post("/api/reset")
def api_reset():
    """把系统恢复成初始状态，方便反复跑 demo。"""
    with LOCK:
        data = {k: dict(v) for k, v in SEED.items()}
        _save(data)
        return {"ok": True, "orders": data}


@app.get("/api/orders/{no}")
def api_get_order(no: str):
    data = _load()
    if no not in data:
        return JSONResponse({"error": "not_found", "no": no}, status_code=404)
    return data[no]


class OrderIn(BaseModel):
    no: str
    customer: str
    amount: float


@app.post("/api/orders")
def api_create_order(order: OrderIn):
    with LOCK:
        data = _load()
        if order.no in data:
            return JSONResponse(
                {"error": "duplicate", "message": f"订单 {order.no} 已存在"},
                status_code=409,
            )
        if order.amount > AMOUNT_LIMIT:
            return JSONResponse(
                {
                    "error": "over_limit",
                    "message": f"金额 {order.amount} 超过 {AMOUNT_LIMIT} 上限，需人工审批",
                },
                status_code=400,
            )
        data[order.no] = {
            "no": order.no,
            "customer": order.customer,
            "amount": order.amount,
            "status": "已录入",
        }
        _save(data)
        return {"ok": True, "order": data[order.no]}


# ---------------------------------------------------------------- 页面层
INDEX_HTML = """<!doctype html>
<html lang="zh"><meta charset="utf-8"><title>老CRM v0.9</title>
<style>
 body{font-family:-apple-system,sans-serif;margin:40px;max-width:640px}
 input,button{font-size:14px;padding:6px 10px;margin:4px 4px 4px 0}
 #status,#result{margin-top:14px;padding:10px;background:#f5f5f5;border-radius:6px}
</style>
<h2>老 CRM 系统 <small>v0.9</small></h2>
<form method="post" action="/ui/submit">
  <input id="order-no" name="no" placeholder="订单号">
  <input id="customer" name="customer" placeholder="客户名">
  <input id="amount" name="amount" placeholder="金额">
  <div>
    <button id="btn-query" type="button">查询状态</button>
    <button id="btn-submit" type="submit">录入订单</button>
  </div>
</form>
<div id="status">（尚未查询）</div>
<div id="result"></div>
<script>
document.getElementById('btn-query').addEventListener('click', async () => {
  const no = document.getElementById('order-no').value;
  const r = await fetch('/api/orders/' + encodeURIComponent(no));
  const box = document.getElementById('status');
  if (r.ok) { box.textContent = '系统状态：' + (await r.json()).status; }
  else      { box.textContent = '系统状态：该订单不存在'; }
});
</script>
</html>"""

RESULT_HTML = """<!doctype html>
<html lang="zh"><meta charset="utf-8"><title>老CRM 结果</title>
<style>
 body{font-family:-apple-system,sans-serif;margin:40px;max-width:640px}
 #result{margin-top:14px;padding:10px;background:#f5f5f5;border-radius:6px}
</style>
<h2>提交结果</h2>
<p><a href="/">返回</a></p>
<div id="result">__MSG__</div>
</html>"""


@app.get("/", response_class=HTMLResponse)
def page_index():
    return HTMLResponse(INDEX_HTML)


@app.post("/ui/submit", response_class=HTMLResponse)
def page_submit(no: str = Form(), customer: str = Form(""), amount: str = Form("0")):
    """页面上的"录入订单"按钮提交到这里（RPA 点按钮后落到的就是它）。"""
    with LOCK:
        data = _load()
        if no in data:
            return HTMLResponse(RESULT_HTML.replace("__MSG__", f"录入失败：订单 {no} 已存在"))
        try:
            value = float(amount or 0)
        except ValueError:
            return HTMLResponse(RESULT_HTML.replace("__MSG__", "录入失败：金额格式不正确"))
        if value > AMOUNT_LIMIT:
            return HTMLResponse(
                RESULT_HTML.replace("__MSG__", f"录入失败：金额 {value} 需人工审批（上限 {AMOUNT_LIMIT}）")
            )
        data[no] = {"no": no, "customer": customer, "amount": value, "status": "已录入"}
        _save(data)
        return HTMLResponse(RESULT_HTML.replace("__MSG__", f"录入成功：{no} / {customer} / {value}"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8801, log_level="warning")
