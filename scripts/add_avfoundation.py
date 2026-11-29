# -*- coding: utf-8 -*-
"""
add_avfoundation.py —— 给工程加 AVFoundation 与 AudioToolbox 链接
=============================================================
保活音频需要这两个框架。用 OTHER_LDFLAGS 直接加最简单，
避免手工构造 PBXFileReference 出错。
"""
from __future__ import annotations

import io
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\AI\ios通讯录工具\ios-agent\ContactStudioAgent.xcodeproj\project.pbxproj"
s = io.open(PATH, encoding="utf-8").read()

OLD = """				OTHER_LDFLAGS = (
					"-framework",
					AddressBook,
				);"""

NEW = """				OTHER_LDFLAGS = (
					"-framework",
					AddressBook,
					"-framework",
					AVFoundation,
					"-framework",
					AudioToolbox,
					"-framework",
					CoreGraphics,
					"-framework",
					QuartzCore,
				);"""

n = s.count(OLD)
s = s.replace(OLD, NEW)
io.open(PATH, "w", encoding="utf-8", newline="\n").write(s)

print(f"已更新 {n} 处 OTHER_LDFLAGS")
print("新增: AVFoundation, AudioToolbox, CoreGraphics, QuartzCore")

# 校验
print("\n=== 当前配置 ===")
import re
for m in re.finditer(r'OTHER_LDFLAGS = \((.*?)\);', s, re.S):
    flags = [x.strip().strip(',').strip('"')
             for x in m.group(1).splitlines() if x.strip()]
    fw = [f for f in flags if f != "-framework"]
    print(f"  {fw}")
