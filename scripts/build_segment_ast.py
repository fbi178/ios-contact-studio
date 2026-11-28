# -*- coding: utf-8 -*-
"""
build_segment_ast.py —— 把号段正则编译成 AST 树（给 iOS 用）
==========================================================
前缀表方案失败的原因：采样聚合会丢分支、错配长度。
正确做法是把正则解析成语法树，App 端按树采样 —— 分布与 libphonenumber 完全一致。

AST 节点格式（紧凑）：
  {"t":"c","v":"1"}                    字面字符
  {"t":"s","v":["0","3","8"]}          字符集（已展开）
  {"t":"d"}                            任意数字
  {"t":"r","a":n,"b":m,"s":node}       重复 n..m 次
  {"t":"q","v":[node,...]}             连接
  {"t":"o","v":[node,...]}             择一
"""
from __future__ import annotations

import json
import os
import sys

import phonenumbers
from phonenumbers import PhoneMetadata

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

try:
    import re._parser as sre_parse      # Python 3.11+
    import re._constants as sre_c
except Exception:
    import sre_parse as sre_parse       # type: ignore
    import sre_constants as sre_c       # type: ignore

from backend.app.countries import all_countries  # noqa: E402

DIGITS = "0123456789"


def _spans_from(pool: list[str]) -> dict:
    """把字符集合压缩成区间表示。全集返回 "d"，单值返回 "c"。"""
    pool = sorted(set(c for c in pool if c in DIGITS))
    if not pool:
        return {"t": "d"}
    if len(pool) == 10:
        return {"t": "d"}
    nums = [int(c) for c in pool]
    spans = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        spans.append([nums[i], nums[j]])
        i = j + 1
    if len(spans) == 1 and spans[0][0] == spans[0][1]:
        return {"t": "c", "v": str(spans[0][0])}
    return {"t": "g", "v": spans}


def conv_seq(seq) -> dict:
    """把 sre 的序列转成 AST 的 cat 节点。"""
    parts = []
    for op, av in seq:
        node = conv_one(op, av)
        if node is not None:
            parts.append(node)
    if len(parts) == 1:
        return parts[0]
    return {"t": "q", "v": parts}


def conv_one(op, av):
    C = sre_c
    if op is C.LITERAL:
        ch = chr(av)
        return {"t": "c", "v": ch}
    if op is C.NOT_LITERAL:
        pool = [c for c in DIGITS if c != chr(av)]
        return _spans_from(pool)
    if op is C.ANY:
        return {"t": "d"}
    if op is C.IN:
        return conv_in(av)
    if op in (C.MAX_REPEAT, C.MIN_REPEAT):
        lo, hi, sub = av
        if hi is C.MAXREPEAT or hi == C.MAXREPEAT:
            hi = lo + 8
        return {"t": "r", "a": int(lo), "b": int(hi), "s": conv_seq(sub)}
    if op is C.SUBPATTERN:
        _g, _a, _d, sub = av
        return conv_seq(sub)
    if op is C.BRANCH:
        _none, branches = av
        return {"t": "o", "v": [conv_seq(b) for b in branches]}
    if op is C.CATEGORY:
        if av is C.CATEGORY_DIGIT:
            return {"t": "d"}
        return {"t": "d"}
    if op in (C.AT, C.ASSERT, C.ASSERT_NOT, C.NEGATE):
        return None
    return None


def conv_in(av) -> dict:
    C = sre_c
    negate = False
    pool: list[str] = []
    for op, item in av:
        if op is C.NEGATE:
            negate = True
        elif op is C.LITERAL:
            pool.append(chr(item))
        elif op is C.RANGE:
            lo, hi = item
            pool.extend(chr(x) for x in range(lo, hi + 1))
        elif op is C.CATEGORY:
            pool.extend(DIGITS)
    if negate:
        pool = [c for c in DIGITS if c not in pool]
    if not pool:
        pool = list(DIGITS)
    # 只保留数字字符（手机号只含数字）
    pool = sorted(set(c for c in pool if c in DIGITS))
    if not pool:
        pool = list(DIGITS)
    return _spans_from(pool)


def get_pattern(region: str) -> tuple[str | None, int]:
    try:
        md = PhoneMetadata.metadata_for_region(region)
    except Exception:
        return None, 0
    if md is None:
        return None, 0
    pat = getattr(md.mobile, "national_number_pattern", None)
    if not pat:
        return None, 0
    cc = phonenumbers.country_code_for_region(region) or 0
    return pat, cc


def main():
    countries = all_countries()
    out = {}
    total_nodes = 0
    fail = []

    for c in countries:
        region = c["region"]
        pat, cc = get_pattern(region)
        if not pat or not cc:
            continue
        try:
            tree = sre_parse.parse(pat)
            ast = conv_seq(tree)
        except Exception as e:
            fail.append((region, str(e)[:50]))
            continue
        out[region] = {"cc": cc, "a": ast}
        total_nodes += 1

    blob = {
        "v": 2,
        "built": "2026-11-29",
        "src": "libphonenumber 9.0.44",
        "n": len(out),
        "seg": out,
    }
    text = json.dumps(blob, ensure_ascii=False, separators=(",", ":"))

    path = r"D:\AI\ios通讯录工具\ios-agent\Resources\segments.json"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

    print(f"国家数: {len(out)}")
    print(f"JSON 体积: {len(text)/1024:.1f} KB")
    print(f"输出: {path}")
    if fail:
        print(f"解析失败 {len(fail)}: {fail[:8]}")

    # 展示 CN 的 AST 结构
    print("\nCN 的 AST（前 400 字符）:")
    cn = json.dumps(out["CN"]["a"], ensure_ascii=False, separators=(",", ":"))
    print(" ", cn[:400])
    return 0


sys.exit(main())
