# -*- coding: utf-8 -*-
"""
diag_agent_ping.py —— 诊断 Agent 通信细节
======================================
直接走隧道发 HTTP 请求，打印原始响应，定位是连接问题还是协议问题。
"""
from __future__ import annotations

import socket
import sys
import time

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

from backend.app.device import DeviceManager  # noqa: E402


def raw_http(port: int, path: str = "/ping", timeout: float = 8.0) -> str:
    """发一个最简 HTTP 请求，返回原始字节的 repr。"""
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        req = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
        s.sendall(req.encode())
        chunks = []
        while True:
            try:
                d = s.recv(4096)
            except socket.timeout:
                break
            if not d:
                break
            chunks.append(d)
        return b"".join(chunks).decode("utf-8", "replace")
    finally:
        s.close()


def main():
    dm = DeviceManager(log=lambda lv, m: print(f"  [{lv}] {m}"))

    print("=" * 62)
    print("[1] 设备与隧道")
    print("=" * 62)
    devs = dm.list_devices()
    if not devs:
        print("  无设备")
        return 1
    d = devs[0]
    print(f"  {d['name']} / {d['product_type']} / iOS {d['ios_version']}")
    print(f"  agent_installed={d['agent_installed']} version={d['agent_version']}")

    try:
        port = dm.ensure_tunnel()
        print(f"  隧道端口: {port}")
    except Exception as e:
        print(f"  隧道失败: {e}")
        return 2

    print("\n" + "=" * 62)
    print("[2] 原始 HTTP 请求 /ping")
    print("=" * 62)
    t0 = time.time()
    try:
        raw = raw_http(port, "/ping")
        dt = time.time() - t0
        print(f"  耗时 {dt*1000:.0f}ms，收到 {len(raw)} 字节")
        if raw:
            print("  响应:")
            for line in raw.splitlines()[:14]:
                print(f"    {line}")
        else:
            print("  ★ 收到空响应 —— 连接建立但服务端没回数据")
    except Exception as e:
        print(f"  ★ 失败: {type(e).__name__} {e}")

    print("\n" + "=" * 62)
    print("[3] Agent 高层接口")
    print("=" * 62)
    for path in ("/ping", "/gen/info", "/status"):
        t0 = time.time()
        try:
            r = dm.agent_request("GET", path, timeout=15, retry=False)
            dt = time.time() - t0
            print(f"  {path}: {dt*1000:.0f}ms  {str(r)[:180]}")
        except Exception as e:
            print(f"  {path}: 失败 {type(e).__name__} {str(e)[:100]}")

    return 0


sys.exit(main())
