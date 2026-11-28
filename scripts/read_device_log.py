# -*- coding: utf-8 -*-
"""
read_device_log.py —— 经 WebDAV 读取设备端日志
============================================
用法:
    python scripts/read_device_log.py [主机] [端口] [行数]
默认 192.168.1.105:11111，显示最后 60 行。
"""
from __future__ import annotations

import os
import sys

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.105"
PORT = sys.argv[2] if len(sys.argv) > 2 else "11111"
TAIL = int(sys.argv[3]) if len(sys.argv) > 3 else 60

os.environ["DAV_HOST"] = HOST
os.environ["DAV_PORT"] = PORT
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webdav_client as dav  # noqa: E402

LOG_CANDIDATES = [
    "/var/mobile/Documents/ContactStudioAgent.log",
    "/var/mobile/Documents/contactstudio.log",
    "/var/mobile/Media/ContactStudioAgent.log",
]


def main() -> int:
    print(f"服务端: {dav.BASE}")
    print(f"Server: {dav.options('/')[1].get('Server')}\n")

    # 先看 Documents 目录里有什么
    print("=== /var/mobile/Documents ===")
    try:
        for name, is_dir, size in dav.listdir("/var/mobile/Documents"):
            if not name:
                continue
            print(f"  {'DIR ' if is_dir else f'{size:>9} B'}  {name}")
    except Exception as e:
        print(f"  目录读取失败: {e}")
        return 1

    # 找日志文件
    found = None
    for p in LOG_CANDIDATES:
        s, _h, data = dav.request("GET", p, timeout=30)
        if s == 200:
            found = (p, data)
            print(f"\n=== 日志: {p} ===")
            break

    if not found:
        print("\n未找到日志文件。尝试的路径:")
        for p in LOG_CANDIDATES:
            print(f"  {p}")
        return 2

    path, raw = found
    text = raw.decode("utf-8", "replace")
    lines = [l for l in text.splitlines() if l.strip()]
    print(f"共 {len(lines)} 行，{len(raw)} 字节\n")
    print(f"--- 最后 {TAIL} 行 ---")
    for l in lines[-TAIL:]:
        print(l)

    # 关键事件提取
    print("\n=== 关键事件 ===")
    keys = ("import", "导入", "clear", "清空", "start", "启动",
            "bind", "listen", "error", "失败", "crash", "launch")
    hits = [l for l in lines if any(k in l.lower() for k in keys)]
    for l in hits[-30:]:
        print(" ", l)

    return 0


sys.exit(main())
