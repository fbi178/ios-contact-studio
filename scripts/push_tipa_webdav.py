# -*- coding: utf-8 -*-
"""
push_tipa_webdav.py —— 通过 WebDAV 把 tipa 推到 iPhone
=====================================================
目标：FilzaWebDAVServer（root 权限，整个文件系统可写）
落地：/var/mobile/Documents（Filza 与「文件」App 都能看到）

用法:
    python scripts/push_tipa_webdav.py [本地文件] [远端目录]
"""
from __future__ import annotations

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webdav_client as dav  # noqa: E402

LOCAL = (sys.argv[1] if len(sys.argv) > 1
         else r"D:\AI\ios通讯录工具\dist-ios\ContactStudioAgent.tipa")
REMOTE_DIR = (sys.argv[2] if len(sys.argv) > 2 else "/var/mobile/Documents")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not os.path.exists(LOCAL):
        print(f"本地文件不存在: {LOCAL}")
        return 1

    local_size = os.path.getsize(LOCAL)
    local_hash = sha256(LOCAL)
    name = os.path.basename(LOCAL)
    remote = REMOTE_DIR.rstrip("/") + "/" + name

    print("=" * 60)
    print(f"服务端   : {dav.BASE}  (FilzaWebDAVServer)")
    print(f"本地文件 : {LOCAL}")
    print(f"           {local_size} B  sha256={local_hash[:16]}…")
    print(f"远端路径 : {remote}")
    print("=" * 60)

    # 1. 确认目录存在
    print("\n[1/4] 检查目标目录")
    try:
        entries = dav.listdir(REMOTE_DIR)
        print(f"      OK，目录内有 {len(entries)} 项")
    except Exception as e:
        print(f"      目录不可用: {e}")
        return 2

    # 2. 上传
    print("\n[2/4] 上传中…")
    ok = dav.put_file(LOCAL, remote)
    if not ok:
        print("      上传失败")
        return 3

    # 3. 校验远端大小
    print("\n[3/4] 校验")
    info = dav.stat_remote(remote)
    if not info:
        print("      无法读取远端文件信息")
        return 4
    print(f"      远端大小: {info['size']} B")
    print(f"      远端时间: {info['modified']}")
    match = info["size"] == local_size
    print(f"      大小一致: {'✓' if match else '✗'}  "
          f"({info['size']} vs {local_size})")
    if not match:
        return 5

    # 4. 列目录确认
    print("\n[4/4] 目录确认")
    for n, is_dir, size in dav.listdir(REMOTE_DIR):
        if n == name:
            print(f"      找到: {n}  {size} B")
            break
    else:
        print("      目录里没找到刚上传的文件")
        return 6

    print("\n" + "=" * 60)
    print("推送成功")
    print("=" * 60)
    print(f"手机上打开 Filza，进入：\n  {REMOTE_DIR}\n")
    print("点开 ContactStudioAgent.tipa → 用 TrollStore 打开安装")
    return 0


if __name__ == "__main__":
    sys.exit(main())
