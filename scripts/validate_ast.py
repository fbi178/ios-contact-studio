# -*- coding: utf-8 -*-
"""
validate_ast.py —— 验证 AST 采样器的号码有效性与分布
==================================================
判定标准：
  1. 每个国家抽样 80 条，is_valid_number 通过率必须 ≥ 99%
  2. 号段分布不应出现单一前缀垄断（>40%）
"""
import json
import sys
from collections import Counter

import phonenumbers

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, r"D:\AI\ios通讯录工具\scripts")
from ast_sampler import sample_many  # noqa: E402

PER = 80


def main():
    path = r"D:\AI\ios通讯录工具\ios-agent\Resources\segments.json"
    blob = json.load(open(path, encoding="utf-8"))
    seg = blob["seg"]
    print(f"国家 {len(seg)}，样本 {PER}/国\n")

    total_ok = total_bad = 0
    bad_countries = []
    skew = []

    for region, info in sorted(seg.items()):
        cc = info["cc"]
        samples = sample_many(info["a"], PER, seed=hash(region) & 0xFFFF)
        ok = bad = 0
        prefixes = Counter()
        for s in samples:
            if not s:
                bad += 1
                continue
            prefixes[s[:3]] += 1
            try:
                num = phonenumbers.parse(f"+{cc}{s}", None)
            except Exception:
                bad += 1
                continue
            if phonenumbers.is_valid_number(num):
                ok += 1
            else:
                bad += 1
        total_ok += ok
        total_bad += bad
        rate = ok / (ok + bad) if (ok + bad) else 0
        if rate < 0.99:
            bad_countries.append((region, cc, ok, bad, round(rate, 3)))
        if prefixes:
            top, cnt = prefixes.most_common(1)[0]
            if cnt / len(samples) > 0.40:
                skew.append((region, top, round(cnt / len(samples), 2)))

    print("=" * 60)
    print(f"总样本: {total_ok + total_bad}")
    print(f"有效: {total_ok}  无效: {total_bad}")
    print(f"总体准确率: {total_ok/(total_ok+total_bad)*100:.2f}%")

    if bad_countries:
        print(f"\n准确率 <99% 的国家 ({len(bad_countries)}):")
        for r, cc, ok, bad, rate in bad_countries[:25]:
            print(f"  {r:<4} +{cc:<5} {ok}/{ok+bad}  {rate*100:.1f}%")
    else:
        print("\n✓ 所有国家准确率 ≥ 99%")

    if skew:
        print(f"\n号段分布偏斜 ({len(skew)}):")
        for r, p, ratio in skew[:15]:
            print(f"  {r:<4} 前缀 {p} 占 {ratio*100:.0f}%")

    return 0 if not bad_countries else 1


sys.exit(main())
