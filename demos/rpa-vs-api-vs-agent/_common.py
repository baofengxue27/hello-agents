#!/usr/bin/env python3
"""三个 demo 共用的工具：起服务、重置数据、打印步骤。"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8801"
PORT = 8801

# 同一批待录入订单，三个 demo 处理的数据完全一样
ORDERS = [
    {"no": "ORD-1001", "customer": "张三", "amount": 800},   # 系统里已存在 -> 重复
    {"no": "ORD-2001", "customer": "李四", "amount": 1200},  # 正常 -> 应成功
    {"no": "ORD-2003", "customer": "王五", "amount": 6800},  # 超 5000 上限 -> 需人工
]


def _port_open(port: int = PORT) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def ensure_server() -> None:
    """老系统没起来就后台拉起来（demo 不用手动开两个终端）。"""
    if _port_open():
        return
    subprocess.Popen(
        [sys.executable, str(HERE / "legacy_system.py")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(HERE),
    )
    for _ in range(60):
        if _port_open():
            return
        time.sleep(0.2)
    raise RuntimeError("mock 老系统启动失败，端口 8801 未监听")


def reset() -> None:
    """重置成初始数据，保证每次跑 demo 结果一致。"""
    requests.post(f"{BASE}/api/reset", timeout=5).raise_for_status()


def step(tag: str, msg: str) -> None:
    print(f"[{tag:5s}] {msg}")
