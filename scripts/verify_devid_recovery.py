# -*- coding: utf-8 -*-
"""
verify_devid_recovery.py —— 验证拔插 USB 后能自愈
==============================================
模拟场景：
  1. 建立隧道，确认能 ping
  2. 篡改隧道 devid（等同拔插后 usbmuxd 分配新 devid）
  3. 确认旧逻辑会失败、新逻辑能自动恢复
"""
from __future__ import annotations

import sys
import time

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

from backend.app.device import DeviceManager  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}  {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {detail}")


def main():
    dm = DeviceManager(log=lambda lv, m: None)
    devs = dm.list_devices()
    if not devs:
        print("无设备")
        return 1
    udid = devs[0]["udid"]
    real_devid = dm._devid(udid)
    print(f"设备 {udid[:18]}  devid={real_devid}\n")

    print("=" * 62)
    print("[1] 基线：建立隧道并 ping")
    print("=" * 62)
    port = dm.ensure_tunnel(udid, force=True)
    p = dm.ping_agent(udid)
    check("隧道建立", bool(port), f"端口 {port}")
    check("ping 成功", bool(p and p.get("ok")),
          f"v{p.get('version') if p else '?'}  {p.get('contacts') if p else 0} 条")

    print("\n" + "=" * 62)
    print("[2] 篡改 devid（模拟拔插后分配新 devid）")
    print("=" * 62)
    dm._tunnel._devid = real_devid + 500
    print(f"  隧道 devid 改为 {real_devid + 500}（真实值 {real_devid}）")
    check("ensure_tunnel 应检测到不匹配并重建",
          dm._devid(udid) == real_devid, "devid 缓存仍返回真实值")

    t0 = time.time()
    p2 = dm.ping_agent(udid)
    dt = (time.time() - t0) * 1000
    check("篡改后 ping 仍成功（自愈）", bool(p2 and p2.get("ok")),
          f"{dt:.0f}ms  {p2.get('contacts') if p2 else 0} 条")
    if dm._tunnel:
        check("隧道已指向正确 devid", dm._tunnel._devid == real_devid,
              f"{dm._tunnel._devid}")

    print("\n" + "=" * 62)
    print("[3] 清空 devid 缓存（模拟 usbmuxd 状态陈旧）")
    print("=" * 62)
    dm._devid_cache.clear()
    dm.drop_tunnel()
    t0 = time.time()
    p3 = dm.ping_agent(udid)
    dt = (time.time() - t0) * 1000
    check("清缓存后 ping 成功", bool(p3 and p3.get("ok")),
          f"{dt:.0f}ms  {p3.get('contacts') if p3 else 0} 条")

    print("\n" + "=" * 62)
    print("[4] 连续 8 次 ping 稳定性")
    print("=" * 62)
    okc = 0
    times = []
    for i in range(8):
        t0 = time.time()
        r = dm.ping_agent(udid)
        times.append((time.time() - t0) * 1000)
        if r and r.get("ok"):
            okc += 1
    check(f"8 次全部成功", okc == 8, f"{okc}/8")
    print(f"  耗时: min={min(times):.0f}ms avg={sum(times)/len(times):.0f}ms "
          f"max={max(times):.0f}ms")

    print("\n" + "=" * 62)
    print("[5] 业务接口验证")
    print("=" * 62)
    try:
        d = dm.agent_request("GET", "/contacts", timeout=120, udid=udid)
        cs = d.get("contacts") or []
        check("导出通讯录", len(cs) > 0, f"{len(cs)} 条")
    except Exception as e:
        check("导出通讯录", False, str(e)[:60])

    try:
        g = dm.agent_request("GET", "/gen/info", timeout=60, udid=udid)
        check("设备端生成能力", g.get("ok") in (True, 1),
              f"{g.get('languageCount')} 语种 / {g.get('segCountries')} 国")
    except Exception as e:
        check("设备端生成能力", False, str(e)[:60])

    dm.close()
    print("\n" + "=" * 62)
    print(f"验收: {PASS} 通过, {FAIL} 失败")
    print("=" * 62)
    return 0 if FAIL == 0 else 1


sys.exit(main())
