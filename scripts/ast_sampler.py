# -*- coding: utf-8 -*-
"""
ast_sampler.py —— AST 采样器（Python 参考实现）
============================================
这份实现是 ObjC 版的对照标准：
两边的采样结果必须一致，所以逻辑要一一对应。

节点类型：
  c  字面字符      {"t":"c","v":"1"}
  d  任意数字      {"t":"d"}
  g  区间集合      {"t":"g","v":[[0,5],[8,8]]}
  r  重复          {"t":"r","a":6,"b":6,"s":node}
  q  连接          {"t":"q","v":[node,...]}
  o  择一          {"t":"o","v":[node,...]}
"""
from __future__ import annotations

import random


def sample(node: dict, rng: random.Random) -> str:
    t = node.get("t")
    if t == "c":
        return node["v"]
    if t == "d":
        return str(rng.randint(0, 9))
    if t == "g":
        spans = node.get("v") or []
        # 按区间内数字个数加权，与正则引擎的字符集语义一致
        total = sum(hi - lo + 1 for lo, hi in spans)
        r = rng.randrange(total)
        for lo, hi in spans:
            w = hi - lo + 1
            if r < w:
                return str(lo + r)
            r -= w
        lo, hi = spans[-1]
        return str(rng.randint(lo, hi))
    if t == "r":
        lo = node.get("a", 0)
        hi = node.get("b", lo)
        n = rng.randint(lo, hi)
        sub = node["s"]
        return "".join(sample(sub, rng) for _ in range(n))
    if t == "q":
        return "".join(sample(x, rng) for x in node.get("v") or [])
    if t == "o":
        branches = node.get("v") or []
        return sample(rng.choice(branches), rng)
    return ""


def sample_many(ast: dict, n: int, seed: int = 0) -> list[str]:
    rng = random.Random(seed)
    return [sample(ast, rng) for _ in range(n)]
