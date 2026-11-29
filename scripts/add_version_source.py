# -*- coding: utf-8 -*-
"""
add_version_source.py —— 把 CSVersion.h/.m 加入 Xcode 工程
"""
from __future__ import annotations

import io
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\AI\ios通讯录工具\ios-agent\ContactStudioAgent.xcodeproj\project.pbxproj"
s = io.open(PATH, encoding="utf-8").read()

if "CSVersion.m" in s:
    print("已存在")
    sys.exit(0)

items = [
    ("CSVersion.h", "sourcecode.c.h", False, "E1"),
    ("CSVersion.m", "sourcecode.c.objc", True, "E2"),
]

refs, bfiles, group_items, src_items = [], [], [], []
for name, ftype, is_src, pre in items:
    ref = pre + "0" * 22
    bf = pre + "1" * 22
    refs.append(
        f'\t\t{ref} /* {name} */ = {{isa = PBXFileReference; '
        f'lastKnownFileType = {ftype}; path = {name}; sourceTree = "<group>"; }};')
    bfiles.append(
        f'\t\t{bf} /* {name} in Sources */ = {{isa = PBXBuildFile; '
        f'fileRef = {ref} /* {name} */; }};')
    group_items.append(f'\t\t\t\t{ref} /* {name} */,')
    if is_src:
        src_items.append(f'\t\t\t\t{bf} /* {name} in Sources */,')

s = s.replace("/* Begin PBXBuildFile section */\n",
              "/* Begin PBXBuildFile section */\n" + "\n".join(bfiles) + "\n", 1)
s = s.replace("/* Begin PBXFileReference section */\n",
              "/* Begin PBXFileReference section */\n" + "\n".join(refs) + "\n", 1)

# 加入 Sources group（在 CSGenerateViewController.m 之后）
anchor = '\t\t\t\tC6' + '0' * 22 + ' /* CSGenerateViewController.m */,'
if anchor in s:
    s = s.replace(anchor, anchor + "\n" + "\n".join(group_items), 1)
    print("✓ 已加入 Sources group")
else:
    print("× group 锚点未找到")

# 加入 Sources build phase
phase_anchor = '\t\t\t\tC6' + '1' * 22 + ' /* CSGenerateViewController.m in Sources */,'
if phase_anchor in s:
    s = s.replace(phase_anchor, phase_anchor + "\n" + "\n".join(src_items), 1)
    print("✓ 已加入 Sources phase")
else:
    print("× phase 锚点未找到")

io.open(PATH, "w", encoding="utf-8", newline="\n").write(s)
print(f"{{ 平衡: {s.count('{')==s.count('}')}  ( 平衡: {s.count('(')==s.count(')')}")
