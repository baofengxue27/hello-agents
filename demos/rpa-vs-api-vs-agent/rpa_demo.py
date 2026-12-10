#!/usr/bin/env python3
"""Demo A —— RPA 方式：像人一样在浏览器里点按钮。

RPA 的本质：它不知道系统内部怎么工作，只知道"界面上有什么、点哪里、读哪块文字"。
所以它必须：
  1. 打开页面（goto）
  2. 定位元素（选择器 #order-no / #btn-submit）
  3. 填表、点击
  4. 把页面上显示的文字抄回来当结果

特点（跑起来就能看到）：
  - 慢：每单都要等页面渲染 + 网络往返，三条订单要好几秒
  - 瞎：三条订单做的是同一套动作，它"不会"因为查到"已存在"就跳过
  - 脆：界面一改（选择器变了/按钮改名了），脚本当天就崩（试试 --break-ui）
  - 黑盒：结果只有一句话文字，没有错误码，下游想分支处理得靠解析文本
"""
from __future__ import annotations

import sys

import _common as C
from playwright.sync_api import Error as PlaywrightError, sync_playwright

TAG = "RPA"
# 正常的选择器；--break-ui 时故意用"改版后已不存在"的选择器
SELECTOR = {"no": "#order-no", "customer": "#customer", "amount": "#amount",
            "query": "#btn-query", "submit": "#btn-submit", "status": "#status",
            "result": "#result"}


def _launch(p, headless: bool):
    """优先用本机 Chrome，避免为了 demo 下载 ~150MB 的 Playwright 专用 chromium。"""
    try:
        return p.chromium.launch(channel="chrome", headless=headless)
    except PlaywrightError:
        C.step(TAG, "未找到本机 Chrome，改用 Playwright 自带 chromium（需先 playwright install chromium）")
        return p.chromium.launch(headless=headless)


def main() -> None:
    if "--break-ui" in sys.argv:
        # 模拟"老系统前端改版"：输入框 id 变了，RPA 脚本立刻失效
        SELECTOR["no"] = "#orderNumber"

    C.ensure_server()
    C.reset()
    C.step(TAG, "启动浏览器，人工流程被录制成固定脚本")

    with sync_playwright() as p:
        browser = _launch(p, headless="--show" not in sys.argv)
        page = browser.new_page()
        for order in C.ORDERS:
            page.goto(C.BASE + "/", wait_until="load")
            page.fill(SELECTOR["no"], order["no"])              # 点输入框、敲单号
            page.click(SELECTOR["query"])                        # 点"查询状态"
            page.wait_for_timeout(200)
            status = page.inner_text(SELECTOR["status"])         # 用眼睛读屏幕
            page.fill(SELECTOR["customer"], order["customer"])
            page.fill(SELECTOR["amount"], str(order["amount"]))
            page.click(SELECTOR["submit"])                       # 点"录入订单"
            page.wait_for_load_state("load")
            result = page.inner_text(SELECTOR["result"]).strip()  # 抄结果文字
            C.step(TAG, f"{order['no']} 屏幕显示[{status}] -> 提交后[{result}]")
        browser.close()

    C.step(TAG, "三条订单动作完全相同：查到'已存在'也照样提交，失败仅记录文字，无后续动作")


if __name__ == "__main__":
    main()
