# -*- coding: utf-8 -*-
"""
clean_deprecated.py —— 删除被 countries.py 取代的废弃代码
=======================================================
COUNTRY_META 曾定义在 segment_sampler.py，后迁移到 countries.py。
遗留的旧表里有损坏的国旗 emoji（U+FFFD），是仓库乱码的来源。

处理：
  1. 删除 segment_sampler.py 里的 COUNTRY_META 整段
  2. 删除 generator.py / server.py 的无效 import
  3. 校验全仓无 U+FFFD
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\AI\ios通讯录工具\backend\app"


def main() -> int:
    # ---------- 1. segment_sampler.py 删掉 COUNTRY_META ----------
    p = os.path.join(ROOT, "segment_sampler.py")
    src = io.open(p, encoding="utf-8").read()
    start = src.find("COUNTRY_META: dict[str, dict[str, str]] = {")
    if start < 0:
        print("COUNTRY_META 未找到（可能已删）")
    else:
        # 注释块也一起去掉
        head = src.rfind("# -----", 0, start)
        head2 = src.rfind("# 国家表", 0, start)
        cut = start
        if head2 > 0 and start - head2 < 200:
            # 往前找到那行上方的分隔线
            pre = src.rfind("# ------", 0, head2)
            if pre > 0:
                cut = pre
        # 找到 dict 结束的 }
        depth = 0
        i = start
        end = -1
        while i < len(src):
            ch = src[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
            i += 1
        if end > 0:
            src = src[:cut].rstrip() + "\n" + src[end:].lstrip("\n")
            io.open(p, "w", encoding="utf-8", newline="\n").write(src)
            print(f"✓ segment_sampler.py 已删除 COUNTRY_META（{end - cut} 字符）")
        else:
            print("× 无法定位 COUNTRY_META 结尾")
            return 1

    # ---------- 2. 清理 import ----------
    for fn, old, new in [
        ("generator.py",
         "from .segment_sampler import RegexSampler, COUNTRY_META",
         "from .segment_sampler import RegexSampler"),
        ("server.py",
         "from .segment_sampler import COUNTRY_META\n",
         ""),
    ]:
        fp = os.path.join(ROOT, fn)
        s = io.open(fp, encoding="utf-8").read()
        if old in s:
            s = s.replace(old, new, 1)
            io.open(fp, "w", encoding="utf-8", newline="\n").write(s)
            print(f"✓ {fn} 已清理 import")
        else:
            print(f"- {fn} import 已不存在")

    # ---------- 3. 全仓扫描 ----------
    print("\n=== 全仓 U+FFFD 扫描 ===")
    bad = 0
    exts = (".py", ".md", ".js", ".css", ".html", ".json", ".yml", ".m", ".h",
            ".plist", ".txt", ".bat", ".ps1", ".entitlements", ".pbxproj")
    for dirpath, dirnames, filenames in os.walk(r"D:\AI\ios通讯录工具"):
        dirnames[:] = [d for d in dirnames
                       if d not in ("node_modules", ".git", "dist", "runtime",
                                    "__pycache__", "build", "_crash", "_tmp_bk")]
        for fn in filenames:
            if not fn.endswith(exts):
                continue
            fp = os.path.join(dirpath, fn)
            try:
                s = io.open(fp, encoding="utf-8").read()
            except UnicodeDecodeError:
                print(f"  ✗ 非 UTF-8: {os.path.relpath(fp, r'D:\AI\ios通讯录工具')}")
                bad += 1
                continue
            n = s.count("\ufffd")
            if n:
                print(f"  ✗ {n} 个 U+FFFD: {os.path.relpath(fp, r'D:\AI\ios通讯录工具')}")
                bad += 1
    if not bad:
        print("  ✓ 全部干净")
    return 0 if not bad else 2


sys.exit(main())
