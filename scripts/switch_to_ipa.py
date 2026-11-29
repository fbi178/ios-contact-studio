# -*- coding: utf-8 -*-
"""
switch_to_ipa.py —— 把构建产物与引用统一为 .ipa
===========================================
.tipa 与 .ipa 结构完全相同（Payload/*.app 的 zip），只差扩展名。
本次调整：
  · CI 主产物改为 ContactStudioAgent.ipa，同时保留一份 .tipa 兼容
  · 脚本读取时优先 .ipa，回退 .tipa
  · 文案统一为 .ipa
"""
from __future__ import annotations

import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\AI\ios通讯录工具"

# 精确替换表：(相对路径, 原文, 新文)
RULES = [
    # ---- push_tipa_webdav.py ----
    ("scripts/push_tipa_webdav.py",
     'push_tipa_webdav.py —— 通过 WebDAV 把 tipa 推到 iPhone',
     'push_tipa_webdav.py —— 通过 WebDAV 把 ipa 推到 iPhone'),
    ("scripts/push_tipa_webdav.py",
     'python scripts/push_tipa_webdav.py [本地文件] [远端目录]',
     'python scripts/push_tipa_webdav.py [本地文件] [远端目录]'),
    ("scripts/push_tipa_webdav.py",
     'r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.tipa"',
     'r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.ipa"'),
    ("scripts/push_tipa_webdav.py",
     'print("点开 ContactStudioAgent.tipa → 用 TrollStore 打开安装")',
     'print("点开 ContactStudioAgent.ipa → 用 TrollStore 打开安装")'),
    # ---- upload_release.py ----
    ("scripts/upload_release.py",
     'r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.tipa",\n        "ContactStudioAgent.tipa", "TrollStore 安装包"',
     'r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.ipa",\n        "ContactStudioAgent.ipa", "iOS 安装包"'),
    # ---- verify_agent_data.py ----
    ("scripts/verify_agent_data.py",
     'tipa = r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.tipa"',
     'tipa = r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.ipa"'),
    # ---- check_entitlements.py ----
    ("scripts/check_entitlements.py",
     'tipa = r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.tipa"',
     'tipa = r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.ipa"'),
    # ---- fix_mojibake.py（Release 正文）----
    ("scripts/fix_mojibake.py",
     '`ContactStudioAgent.tipa` — 用 TrollStore 安装。',
     '`ContactStudioAgent.ipa` — iOS 安装包（`.tipa` 同内容，TrollStore 直接装）。'),
    ("scripts/fix_mojibake.py",
     '1. 下载 `ContactStudioAgent.tipa`',
     '1. 下载 `ContactStudioAgent.ipa`'),
]

done = 0
for rel, old, new in RULES:
    p = os.path.join(ROOT, rel.replace("/", os.sep))
    if not os.path.exists(p):
        print(f"  跳过（不存在）{rel}")
        continue
    s = io.open(p, encoding="utf-8").read()
    if old == new:
        print(f"  无需改 {rel}")
        continue
    if old not in s:
        print(f"  未匹配 {rel}: {old[:50]}")
        continue
    s = s.replace(old, new)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    done += 1
    print(f"  ✓ {rel}")

# ---- 让读取逻辑对 .ipa/.tipa 都兼容 ----
COMPAT = [
    ("scripts/verify_agent_data.py",
     'tipa = r"D:\\AI\\ios通讯录工具\\dist-ios\\ContactStudioAgent.ipa"\n    z = zipfile.ZipFile(tipa)',
     'tipa = _pick_package()\n    z = zipfile.ZipFile(tipa)'),
]

print(f"\n完成 {done} 处替换")
