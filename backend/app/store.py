# -*- coding: utf-8 -*-
"""
store.py —— 本地数据存储与去重引擎
=================================
* 生成结果缓存（JSON）
* 已导入历史（用于跨批次去重）
* 备份档案（vCard 归档）
* 去重：号码键多形态归一 + 姓名归一
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Iterable

from .abdb import phone_keys


def _norm_name(name: str) -> str:
    return re.sub(r"[\s·・._-]+", "", (name or "").strip().lower())


class Store:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)
        self.batches = os.path.join(self.root, "batches")
        self.backups = os.path.join(self.root, "backups")
        self.work = os.path.join(self.root, "work")
        for d in (self.batches, self.backups, self.work):
            os.makedirs(d, exist_ok=True)
        self._lock = threading.RLock()
        self._history_phones: set[str] = set()
        self._history_names: set[str] = set()
        self._load_history()

    # ---------------- 历史 ----------------
    @property
    def history_path(self) -> str:
        return os.path.join(self.root, "history.json")

    def _load_history(self) -> None:
        if not os.path.exists(self.history_path):
            return
        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._history_phones = set(data.get("phones", []))
            self._history_names = set(data.get("names", []))
        except Exception:
            pass

    def _save_history(self) -> None:
        try:
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump({
                    "phones": sorted(self._history_phones),
                    "names": sorted(self._history_names),
                    "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                }, f, ensure_ascii=False)
        except Exception:
            pass

    def history_stats(self) -> dict:
        return {"phones": len(self._history_phones), "names": len(self._history_names)}

    def remember(self, contacts: Iterable[dict]) -> None:
        with self._lock:
            for c in contacts:
                for p in (c.get("phone_raw"), c.get("e164")):
                    if p:
                        self._history_phones.update(phone_keys(p))
                n = _norm_name(c.get("display_name") or "")
                if n:
                    self._history_names.add(n)
            self._save_history()

    def forget_all_history(self) -> None:
        with self._lock:
            self._history_phones.clear()
            self._history_names.clear()
            self._save_history()

    def known_phones(self) -> set[str]:
        with self._lock:
            return set(self._history_phones)

    def known_names(self) -> set[str]:
        with self._lock:
            return set(self._history_names)

    # ---------------- 去重 ----------------
    def dedupe(self, contacts: list[dict],
               device_phones: set[str] | None = None,
               device_names: set[str] | None = None,
               use_history: bool = True) -> dict:
        """对候选联系人做去重。

        判定策略（v1.1 调整）
        --------------------
        **号码是主判据，姓名只是辅助。**

        旧策略"姓名相同即丢弃"是错的：姓名池只有几十个名字，
        生成几百条必然重名（Ben Müller / Ben Müller 2 是正常的两个不同人）。
        实测导入 601 条只进了 458 条，143 条就是这样被误杀的。

        新规则：
        * 号码命中已有（设备/历史/本批）   -> 判重复，丢弃
        * 号码未命中、仅姓名相同           -> **保留**（同名不同人）
        * 号码与姓名同时命中               -> 判重复（同一条数据的另一种表述）

        返回 {kept, dropped, reasons}
        """
        dev_phones = set(device_phones or ())
        his_phones = self.known_phones() if use_history else set()
        # 姓名集合只用作"号码也命中"时的佐证，不再单独触发丢弃
        dev_names = {_norm_name(n) for n in (device_names or ())}

        kept: list[dict] = []
        seen_p: set[str] = set()
        dropped: list[dict] = []
        reasons = {
            "dup_phone_device": 0,
            "dup_phone_history": 0,
            "dup_in_batch": 0,
            "dup_name_and_phone": 0,
            "kept_same_name_only": 0,
        }

        for c in contacts:
            keys: set[str] = set()
            for p in (c.get("phone_raw"), c.get("e164")):
                if p:
                    keys |= phone_keys(p)
            nm = _norm_name(c.get("display_name") or "")

            reason = None
            if keys & dev_phones:
                reason = "dup_phone_device"
            elif keys & his_phones:
                reason = "dup_phone_history"
            elif keys & seen_p:
                reason = "dup_in_batch"

            if reason:
                if nm and nm in dev_names:
                    reasons["dup_name_and_phone"] += 1
                reasons[reason] += 1
                dropped.append({**c, "drop_reason": reason})
                continue

            # 关键改动：姓名相同但号码不同 -> 保留
            if nm and nm in dev_names:
                reasons["kept_same_name_only"] += 1

            kept.append(c)
            seen_p |= keys

        return {"kept": kept, "dropped": dropped, "reasons": reasons}

    # ---------------- 批次 ----------------
    def save_batch(self, contacts: list[dict], meta: dict | None = None) -> str:
        bid = f"batch_{time.strftime('%Y%m%d_%H%M%S')}_{len(contacts)}"
        path = os.path.join(self.batches, bid + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"id": bid, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "meta": meta or {}, "count": len(contacts),
                       "contacts": contacts}, f, ensure_ascii=False, indent=1)
        return bid

    def load_batch(self, bid: str) -> list[dict]:
        path = os.path.join(self.batches, bid + ".json")
        if not os.path.exists(path):
            raise FileNotFoundError(bid)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)["contacts"]

    def list_batches(self, limit: int = 50) -> list[dict]:
        out = []
        for fn in sorted(os.listdir(self.batches), reverse=True)[:limit]:
            if not fn.endswith(".json"):
                continue
            p = os.path.join(self.batches, fn)
            try:
                with open(p, "r", encoding="utf-8") as f:
                    d = json.load(f)
                out.append({"id": d.get("id"), "created": d.get("created"),
                            "count": d.get("count"), "meta": d.get("meta", {})})
            except Exception:
                continue
        return out

    # ---------------- 备份 ----------------
    def save_backup(self, contacts: list[dict], vcf_text: str, tag: str = "") -> dict:
        bid = f"backup_{time.strftime('%Y%m%d_%H%M%S')}"
        if tag:
            bid += "_" + re.sub(r"[^\w-]", "", tag)[:20]
        jpath = os.path.join(self.backups, bid + ".json")
        vpath = os.path.join(self.backups, bid + ".vcf")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump({"id": bid, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "count": len(contacts), "contacts": contacts},
                      f, ensure_ascii=False, indent=1)
        with open(vpath, "w", encoding="utf-8") as f:
            f.write(vcf_text)
        return {"id": bid, "count": len(contacts), "json": jpath, "vcf": vpath}

    def list_backups(self) -> list[dict]:
        out = []
        for fn in sorted(os.listdir(self.backups), reverse=True):
            if not fn.endswith(".json"):
                continue
            p = os.path.join(self.backups, fn)
            try:
                with open(p, "r", encoding="utf-8") as f:
                    d = json.load(f)
                out.append({"id": d.get("id"), "created": d.get("created"),
                            "count": d.get("count")})
            except Exception:
                continue
        return out

    def load_backup(self, bid: str) -> dict:
        p = os.path.join(self.backups, bid + ".json")
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def work_dir(self) -> str:
        d = os.path.join(self.work, time.strftime("%Y%m%d_%H%M%S") + "_" + uuid8())
        os.makedirs(d, exist_ok=True)
        return d


def uuid8() -> str:
    import uuid
    return uuid.uuid4().hex[:8]
