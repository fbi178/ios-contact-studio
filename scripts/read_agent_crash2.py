# -*- coding: utf-8 -*-
"""
read_agent_crash2.py —— 拉取并解析 Agent 崩溃（正确签名）
"""
from __future__ import annotations

import asyncio
import glob
import json
import os
import sys

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

from pymobiledevice3.lockdown import create_using_usbmux  # noqa: E402

OUT = r"D:\AI\ios通讯录工具\_crash"


async def main():
    import pymobiledevice3.usbmux as U
    devs = await U.list_devices()
    lock = await create_using_usbmux(serial=devs[0].serial, autopair=False)

    from pymobiledevice3.services.crash_reports import CrashReportsManager
    mgr = CrashReportsManager(lock)

    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, "*")):
        try:
            os.remove(f)
        except Exception:
            pass

    print("=== 拉取 ContactStudioAgent 崩溃日志 ===")
    try:
        await mgr.pull(OUT, entry="/", match="ContactStudioAgent",
                       progress_bar=False)
    except Exception as e:
        print(f"  pull 失败: {type(e).__name__} {e}")

    files = sorted(glob.glob(os.path.join(OUT, "**", "*ContactStudioAgent*"),
                             recursive=True))
    print(f"  拉到 {len(files)} 个:")
    for f in files:
        print(f"    {os.path.basename(f)}  {os.path.getsize(f)} B")

    if not files:
        await lock.close()
        return 1

    # 取最新的
    target = files[-1]
    print(f"\n=== 解析 {os.path.basename(target)} ===")
    txt = open(target, encoding="utf-8", errors="replace").read()
    nl = txt.find("\n")
    head, body = txt[:nl], txt[nl + 1:]
    print(f"  头部: {head[:200]}")

    try:
        j = json.loads(body)
    except Exception as e:
        print(f"  体解析失败: {e}")
        for line in txt.splitlines():
            if any(k in line for k in ("Exception Type", "Termination",
                                       "Triggered by", "Application Specific")):
                print(f"  {line.strip()}")
        await lock.close()
        return 0

    exc = j.get("exception", {})
    term = j.get("termination", {})
    print(f"\n  进程: {j.get('procName')}  pid={j.get('pid')}")
    print(f"  异常类型: {exc.get('type')}")
    print(f"  信号: {exc.get('signal')}   码: {exc.get('codes')}")
    print(f"  终止原因: {term.get('indicator')}")
    if term.get("reasons"):
        print(f"  终止详情: {term['reasons'][:3]}")
    print(f"  bug_type: {j.get('bug_type')}  版本: {j.get('bundleInfo',{}).get('CFBundleShortVersionString')}")

    imgs = j.get("usedImages", [])
    for t in j.get("threads", []):
        if not t.get("triggered"):
            continue
        print(f"\n  崩溃线程: {t.get('name') or t.get('id')}")
        for i, fr in enumerate(t.get("frames", [])[:26]):
            idx = fr.get("imageIndex", 0)
            img = imgs[idx].get("name", "?") if idx < len(imgs) else "?"
            sym = fr.get("symbol") or f"0x{fr.get('imageOffset', 0):x}"
            print(f"    {i:2} {img:24} {sym:44} +{fr.get('imageOffset',0)}")
        break

    if "asi" in j:
        print("\n  === 应用特定信息（关键）===")
        print("  " + json.dumps(j["asi"], ensure_ascii=False)[:1200])

    if "lastExceptionBacktrace" in j:
        print("\n  === NSException 回溯 ===")
        for i, fr in enumerate(j["lastExceptionBacktrace"][:18]):
            idx = fr.get("imageIndex", 0)
            img = imgs[idx].get("name", "?") if idx < len(imgs) else "?"
            print(f"    {i:2} {img:24} {fr.get('symbol','?'):44} +{fr.get('imageOffset',0)}")

    await lock.close()
    return 0


sys.exit(asyncio.run(main()))
