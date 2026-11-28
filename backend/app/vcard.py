# -*- coding: utf-8 -*-
"""vCard 3.0 生成与解析（iOS 兼容，FN/N/TEL 齐全）。"""
from __future__ import annotations

import re
from typing import Iterable

from .generator import Contact


def _esc(v: str) -> str:
    return (v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _line(name: str, value: str, params: str = "") -> str:
    p = f";{params}" if params else ""
    return f"{name}{p}:{value}"


def contact_to_vcard(c: Contact, index: int = 0) -> str:
    """单条联系人 -> vCard 3.0 文本块。"""
    uid = c.uid or f"UID-{index}"
    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        _line("PRODID", "-//iOS Contact Studio//CN"),
        _line("N", f"{_esc(c.last_name)};{_esc(c.first_name)};;;"),
        _line("FN", _esc(c.display_name or f"{c.first_name} {c.last_name}")),
        _line("UID", uid),
        _line("TEL", c.phone_raw, "type=CELL"),
        _line("TEL", c.e164, "type=CELL;type=VOICE"),
    ]
    if c.email:
        lines.append(_line("EMAIL", c.email, "type=INTERNET;type=HOME"))
    if c.company:
        lines.append(_line("ORG", _esc(c.company)))
    if c.title:
        lines.append(_line("TITLE", _esc(c.title)))
    if c.note:
        lines.append(_line("NOTE", _esc(c.note)))
    lines.append("END:VCARD")
    return "\r\n".join(lines)


def contacts_to_vcf(contacts: Iterable[Contact]) -> str:
    blocks = [contact_to_vcard(c, i) for i, c in enumerate(contacts)]
    return "\r\n".join(blocks) + "\r\n"


# --------------------------------------------------------------------------
# 解析（用于读取备份 / 导入去重）
# --------------------------------------------------------------------------
_FOLD_RE = re.compile(r"\r?\n[ \t]")


def parse_vcards(text: str) -> list[dict]:
    """宽松解析 vCard 2.1/3.0，返回 [{fn, n_first, n_last, tels:[...], uid, emails:[...]}]"""
    text = _FOLD_RE.sub("", text or "")
    cards: list[dict] = []
    for chunk in re.split(r"BEGIN:VCARD", text, flags=re.I)[1:]:
        body = chunk.split("END:VCARD")[0]
        item: dict = {"fn": "", "n_first": "", "n_last": "", "tels": [], "emails": [], "uid": ""}
        for raw in body.splitlines():
            line = raw.strip("\r\n\t ")
            if not line or ":" not in line:
                continue
            head, _, value = line.partition(":")
            key = head.split(";")[0].upper()
            if key == "FN":
                item["fn"] = value.strip()
            elif key == "N":
                parts = value.split(";")
                item["n_last"] = (parts[0] if len(parts) > 0 else "").strip()
                item["n_first"] = (parts[1] if len(parts) > 1 else "").strip()
            elif key == "TEL":
                tel = re.sub(r"[\s\-().]", "", value.strip())
                if tel:
                    item["tels"].append(tel)
            elif key == "EMAIL":
                item["emails"].append(value.strip())
            elif key == "UID":
                item["uid"] = value.strip()
        if item["fn"] or item["tels"] or item["n_first"] or item["n_last"]:
            cards.append(item)
    return cards


def normalized_phone(p: str) -> str:
    """统一成纯数字（保留前导 + 去掉），用于去重比对。"""
    s = re.sub(r"[^\d+]", "", p or "")
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("00"):
        s = s[2:]
    return s


def phone_compare_keys(p: str) -> set[str]:
    """一个号码可产生多个比对键，兼容 +86 / 0 前缀 / 纯国内号 三种写法。"""
    digits = normalized_phone(p)
    keys = {digits}
    if len(digits) > 11:
        keys.add(digits[-11:])
    if digits.startswith("86") and len(digits) > 11:
        keys.add(digits[2:])
    return {k for k in keys if len(k) >= 6}
