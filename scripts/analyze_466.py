# -*- coding: utf-8 -*-
"""
analyze_466.py —— 深挖 601→466 的缺口构成
========================================
结论导向：把 466 条按"姓名归一"分组，看真实的不同人数，
进而判断缺口是「重复覆盖」还是「写入丢失」。
"""
from __future__ import annotations

import collections
import re
import sys

sys.path.insert(0, r"D:\AI\ios通讯录工具")
from backend.app.device import DeviceManager  # noqa: E402


def norm_name(s: str) -> str:
    return re.sub(r"[\s·・._\-]+", "", (s or "").strip().lower())


def main():
    dm = DeviceManager()
    dump = dm.agent_request("GET", "/contacts", timeout=180)
    cs = dump.get("contacts") or []
    print(f"设备端 {len(cs)} 条\n")

    # 按 姓名归一 分组
    groups = collections.defaultdict(list)
    for c in cs:
        first = (c.get("first") or "").strip()
        last = (c.get("last") or "").strip()
        org = (c.get("organization") or "").strip()
        key = norm_name(last + first) or norm_name(org)
        groups[key].append(c)

    print(f"不同姓名组数: {len(groups)}")
    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    dup_extra = sum(len(v) - 1 for v in dup_groups.values())
    print(f"重复组 {len(dup_groups)} 个，多余 {dup_extra} 条")
    print(f"唯一人数 = {len(cs)} - {dup_extra} = {len(cs) - dup_extra}\n")

    # record_id 连续性 —— 判断是否有写入失败留下的空洞
    ids = sorted(c.get("record_id") for c in cs if isinstance(c.get("record_id"), int))
    print(f"record_id 范围: {ids[0]} .. {ids[-1]}  共 {len(ids)} 个")
    full = set(range(ids[0], ids[-1] + 1))
    holes = sorted(full - set(ids))
    print(f"中间空洞: {len(holes)} 个")
    if holes:
        print(f"  空洞区间前 20: {holes[:20]}")
        # 连续区间压缩
        spans = []
        s = p = holes[0]
        for h in holes[1:]:
            if h == p + 1:
                p = h
            else:
                spans.append((s, p))
                s = p = h
        spans.append((s, p))
        print(f"  区间数 {len(spans)}，前 10 个: {spans[:10]}")

    # 无电话的 5 条
    nophone = [c for c in cs if not (c.get("phones") or [])]
    print(f"\n无电话 {len(nophone)} 条:")
    for c in nophone[:8]:
        print(f"  record_id={c.get('record_id')} "
              f"name={c.get('last','')}{c.get('first','')} "
              f"org={c.get('organization','')} "
              f"emails={c.get('emails')}")

    # 电话格式抽样
    print("\n电话格式抽样（前 10 条）:")
    for c in cs[:10]:
        print(f"  id={c.get('record_id'):>3} {c.get('phones')}")

    # 按国家前缀统计
    pref = collections.Counter()
    for c in cs:
        for p in (c.get("phones") or []):
            d = re.sub(r"\D", "", p)
            if d:
                if d.startswith("86"):
                    pref["CN"] += 1
                elif d.startswith("1"):
                    pref["US/CA"] += 1
                elif d.startswith("44"):
                    pref["GB"] += 1
                elif d.startswith("81"):
                    pref["JP"] += 1
                elif d.startswith("7"):
                    pref["RU"] += 1
                else:
                    pref["other"] += 1
                break
    print(f"\n按区号分布: {dict(pref)}")


main()
