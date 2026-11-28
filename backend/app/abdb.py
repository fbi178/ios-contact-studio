# -*- coding: utf-8 -*-
"""
AddressBook.sqlitedb 读写引擎
=============================
直接操作 iOS 通讯录 SQLite 数据库。实测要点（iOS 15.8.4 / iPhone9,1）：

* ABStore.ROWID = 0（本地存储），ABPerson.StoreID 必须指向它
* 触发器依赖 Apple 私有函数，主机侧必须注册：
    - ab_generate_guid()
    - ab_update_value_from_trigger(cond, field, rowid)
* ABMultiValue.property: 3=电话, 4=邮件, 5=地址, 7=日期, 8=URL, 9=IM
* ABMultiValue.label: 3=手机(mobile), 1=住宅, 2=公司
* ABPerson.guid 为 NOT NULL，需自行生成大写 UUID
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import time
import uuid
from contextlib import closing
from typing import Iterable

PROP_PHONE = 3
PROP_EMAIL = 4
LABEL_MOBILE = 3

_KNOWN_FUNCS = ("ab_generate_guid", "ab_update_value_from_trigger", "ab_cf_tokenizer")


def _ab_update_value_from_trigger(cond, field, rowid):
    """模拟 Apple 触发器函数：cond 为真返回 1，否则 0。"""
    try:
        return 1 if cond else 0
    except Exception:
        return 0


def new_guid() -> str:
    return str(uuid.uuid4()).upper()


def norm_phone(p: str) -> str:
    s = re.sub(r"[^\d+]", "", p or "")
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("00"):
        s = s[2:]
    return s


def phone_keys(p: str) -> set[str]:
    """一个号码生成多个比对键，兼容 +86 / 86 / 0 前缀 / 纯国内号。"""
    d = norm_phone(p)
    keys = {d}
    if len(d) >= 11:
        keys.add(d[-11:])
    if len(d) > 11 and d.startswith("86"):
        keys.add(d[2:])
    return {k for k in keys if len(k) >= 7}


class AddressBookDB:
    """一个 AddressBook.sqlitedb 文件的读写封装。"""

    def __init__(self, path: str):
        self.path = path
        self._con: sqlite3.Connection | None = None

    # ---------------- 生命周期 ----------------
    def __enter__(self) -> "AddressBookDB":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def open(self) -> "AddressBookDB":
        if self._con is not None:
            return self
        self._con = sqlite3.connect(self.path)
        self._con.row_factory = sqlite3.Row
        for fn, nargs, impl in (
            ("ab_generate_guid", 0, lambda: new_guid()),
            ("ab_update_value_from_trigger", 3, _ab_update_value_from_trigger),
            ("ab_cf_tokenizer", -1, lambda *a: None),
        ):
            try:
                self._con.create_function(fn, nargs, impl)
            except Exception:
                pass
        return self

    def close(self) -> None:
        if self._con is None:
            return
        try:
            self._con.commit()
        except Exception:
            pass
        try:
            self._con.close()
        except Exception:
            pass
        self._con = None

    # ---------------- 基础信息 ----------------
    @property
    def con(self) -> sqlite3.Connection:
        if self._con is None:
            self.open()
        assert self._con is not None
        return self._con

    def store_id(self) -> int:
        try:
            row = self.con.execute("SELECT ROWID FROM ABStore ORDER BY ROWID LIMIT 1").fetchone()
            if row:
                return int(row[0])
        except Exception:
            pass
        return 0

    def stats(self) -> dict:
        con = self.con
        out = {"persons": 0, "phones": 0, "emails": 0, "size": os.path.getsize(self.path)}
        try:
            out["persons"] = con.execute("SELECT count(*) FROM ABPerson").fetchone()[0]
            out["phones"] = con.execute(
                "SELECT count(*) FROM ABMultiValue WHERE property=?", (PROP_PHONE,)
            ).fetchone()[0]
            out["emails"] = con.execute(
                "SELECT count(*) FROM ABMultiValue WHERE property=?", (PROP_EMAIL,)
            ).fetchone()[0]
        except Exception:
            pass
        return out

    # ---------------- 读取 ----------------
    def list_contacts(self, limit: int | None = None) -> list[dict]:
        con = self.con
        sql = ("SELECT ROWID, First, Last, Middle, Organization, Department, Note, JobTitle, "
               "Nickname, DisplayName, Kind, StoreID FROM ABPerson ORDER BY ROWID")
        if limit:
            sql += f" LIMIT {int(limit)}"
        people = [dict(r) for r in con.execute(sql)]
        if not people:
            return []
        by_id: dict[int, dict] = {p["ROWID"]: p for p in people}
        for p in people:
            p["phones"] = []
            p["emails"] = []
        ids = list(by_id)
        # 分批查询避免 SQL 变量上限
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            q = ",".join("?" * len(chunk))
            for r in con.execute(
                f"SELECT record_id, property, label, value FROM ABMultiValue "
                f"WHERE record_id IN ({q}) ORDER BY record_id, UID", chunk
            ):
                p = by_id.get(r["record_id"])
                if not p:
                    continue
                if r["property"] == PROP_PHONE:
                    p["phones"].append(r["value"])
                elif r["property"] == PROP_EMAIL:
                    p["emails"].append(r["value"])
        out = []
        for p in people:
            name = p.get("DisplayName") or " ".join(x for x in (p.get("First"), p.get("Last")) if x) or "(无姓名)"
            out.append({
                "rowid": p["ROWID"],
                "name": name,
                "first": p.get("First") or "",
                "last": p.get("Last") or "",
                "organization": p.get("Organization") or "",
                "note": p.get("Note") or "",
                "phones": p["phones"],
                "emails": p["emails"],
                "kind": p.get("Kind") or 0,
            })
        return out

    def phone_index(self) -> dict[str, int]:
        """返回 {规范化号码键: ABPerson.ROWID} 用于导入前去重。"""
        idx: dict[str, int] = {}
        for r in self.con.execute(
            "SELECT record_id, value FROM ABMultiValue WHERE property=?", (PROP_PHONE,)
        ):
            for k in phone_keys(r["value"] or ""):
                idx.setdefault(k, r["record_id"])
        return idx

    def name_set(self) -> set[str]:
        s: set[str] = set()
        for r in self.con.execute("SELECT First, Last, DisplayName FROM ABPerson"):
            for cand in (r["DisplayName"],
                         " ".join(x for x in (r["First"], r["Last"]) if x),
                         "".join(x for x in (r["Last"], r["First"]) if x)):
                if cand:
                    s.add(cand.strip().lower())
        return s

    # ---------------- 写入 ----------------
    def _insert_person(self, c: dict, store_id: int, now: int) -> int:
        con = self.con
        first = c.get("first_name") or ""
        last = c.get("last_name") or ""
        display = c.get("display_name") or " ".join(x for x in (first, last) if x)
        sort_first = display
        sort_last = last or display
        guid = (c.get("uid") or new_guid()).upper()
        con.execute(
            "INSERT INTO ABPerson (First, Last, Middle, Organization, Department, Note, JobTitle, "
            "Nickname, DisplayName, Kind, CreationDate, ModificationDate, StoreID, guid, "
            "FirstSort, LastSort, CompositeNameFallback, IsPreferredName, PersonLink, "
            "FirstSortSection, LastSortSection) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,-1,?,?)",
            (first, last, "", c.get("company") or "", "", c.get("note") or "",
             c.get("title") or "", "", display, 0, now, now, store_id, guid,
             sort_first, sort_last, display,
             (sort_first[:1] or "#").upper(), (sort_last[:1] or "#").upper()),
        )
        rowid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        ident = 0
        phone = c.get("phone_raw") or c.get("e164") or ""
        if phone:
            con.execute(
                "INSERT INTO ABMultiValue (record_id, property, identifier, label, value, guid) "
                "VALUES (?,?,?,?,?,?)",
                (rowid, PROP_PHONE, ident, LABEL_MOBILE, phone, new_guid()),
            )
            ident += 1
            # 第二个号（国际格式），与 vCard 一致
            e164 = c.get("e164")
            if e164 and e164 != phone:
                con.execute(
                    "INSERT INTO ABMultiValue (record_id, property, identifier, label, value, guid) "
                    "VALUES (?,?,?,?,?,?)",
                    (rowid, PROP_PHONE, ident, LABEL_MOBILE, e164, new_guid()),
                )
                ident += 1
        email = c.get("email") or ""
        if email:
            con.execute(
                "INSERT INTO ABMultiValue (record_id, property, identifier, label, value, guid) "
                "VALUES (?,?,?,?,?,?)",
                (rowid, PROP_EMAIL, 0, 1, email, new_guid()),
            )
        return rowid

    def _rebuild_fts(self, rowids: Iterable[int]) -> int:
        """尽力维护全文索引；私有分词器不可用时静默跳过。"""
        con = self.con
        ok = 0
        rows = list(rowids)
        for i in range(0, len(rows), 200):
            chunk = rows[i:i + 200]
            q = ",".join("?" * len(chunk))
            data = con.execute(
                f"SELECT ROWID, First, Last, Middle, Organization, Note, JobTitle, Nickname, DisplayName "
                f"FROM ABPerson WHERE ROWID IN ({q})", chunk
            ).fetchall()
            for r in data:
                phones = " ".join(
                    x[0] for x in con.execute(
                        "SELECT value FROM ABMultiValue WHERE record_id=? AND property=?",
                        (r["ROWID"], PROP_PHONE))
                )
                emails = " ".join(
                    x[0] for x in con.execute(
                        "SELECT value FROM ABMultiValue WHERE record_id=? AND property=?",
                        (r["ROWID"], PROP_EMAIL))
                )
                try:
                    con.execute("DELETE FROM ABPersonFullTextSearch WHERE docid=?", (r["ROWID"],))
                    con.execute(
                        "INSERT INTO ABPersonFullTextSearch (docid, First, Last, Middle, Organization, "
                        "Note, JobTitle, Nickname, DisplayName, Phone, Email) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (r["ROWID"], r["First"] or "", r["Last"] or "", r["Middle"] or "",
                         r["Organization"] or "", r["Note"] or "", r["JobTitle"] or "",
                         r["Nickname"] or "", r["DisplayName"] or "", phones, emails),
                    )
                    ok += 1
                except Exception:
                    return ok
        return ok

    def add_contacts(self, contacts: list[dict], skip_duplicates: bool = True) -> dict:
        """批量插入联系人。返回统计。"""
        con = self.con
        store_id = self.store_id()
        now = int(time.time())
        existing = self.phone_index() if skip_duplicates else {}
        existing_names = self.name_set() if skip_duplicates else set()
        stats = {"total": len(contacts), "inserted": 0, "skipped_phone": 0,
                 "skipped_name": 0, "failed": 0, "errors": []}
        new_ids: list[int] = []
        for c in contacts:
            if skip_duplicates:
                dup = False
                for p in (c.get("phone_raw"), c.get("e164")):
                    if not p:
                        continue
                    for k in phone_keys(p):
                        if k in existing:
                            dup = True
                            break
                    if dup:
                        break
                if dup:
                    stats["skipped_phone"] += 1
                    continue
                nm = (c.get("display_name") or "").strip().lower()
                key = nm.replace(" ", "")
                if nm and (nm in existing_names or key in {x.replace(" ", "") for x in existing_names}):
                    stats["skipped_name"] += 1
                    continue
            try:
                rid = self._insert_person(c, store_id, now)
                new_ids.append(rid)
                stats["inserted"] += 1
                for p in (c.get("phone_raw"), c.get("e164")):
                    if p:
                        for k in phone_keys(p):
                            existing.setdefault(k, rid)
                nm = (c.get("display_name") or "").strip().lower()
                if nm:
                    existing_names.add(nm)
            except Exception as e:
                stats["failed"] += 1
                if len(stats["errors"]) < 10:
                    stats["errors"].append(f"{c.get('display_name')}: {e}")
        con.commit()
        if new_ids:
            try:
                con.execute("UPDATE _SqliteDatabaseProperties SET value=? WHERE key='__CPRecordSequenceNumber'",
                            (str(con.execute("SELECT count(*) FROM ABPerson").fetchone()[0] + 10),))
            except Exception:
                pass
        stats["fts_indexed"] = self._rebuild_fts(new_ids)
        con.commit()
        return stats

    def clear_all(self) -> dict:
        """一键清空通讯录。"""
        con = self.con
        before = {"persons": 0, "phones": 0}
        try:
            before["persons"] = con.execute("SELECT count(*) FROM ABPerson").fetchone()[0]
            before["phones"] = con.execute(
                "SELECT count(*) FROM ABMultiValue WHERE property=?", (PROP_PHONE,)).fetchone()[0]
        except Exception:
            pass
        for sql in (
            "DELETE FROM ABMultiValue",
            "DELETE FROM ABMultiValueEntry",
            "DELETE FROM ABPersonSearchKey",
            "DELETE FROM ABPhoneLastFour",
            "DELETE FROM ABGroupMembers",
            "DELETE FROM ABPersonFullTextSearch",
            "DELETE FROM ABPerson",
            "DELETE FROM ABPersonChanges",
            "DELETE FROM ABGroupChanges",
            "DELETE FROM FirstSortSectionCount",
            "DELETE FROM LastSortSectionCount",
            "DELETE FROM FirstSortSectionCountTotal",
            "DELETE FROM LastSortSectionCountTotal",
            "DELETE FROM sqlite_sequence WHERE name IN ('ABPerson','ABMultiValue','ABGroup')",
        ):
            try:
                con.execute(sql)
            except Exception:
                pass
        con.commit()
        return {"removed_persons": before["persons"], "removed_phones": before["phones"],
                "remaining": con.execute("SELECT count(*) FROM ABPerson").fetchone()[0]}

    def remove_rows(self, rowids: list[int]) -> int:
        con = self.con
        n = 0
        for rid in rowids:
            try:
                con.execute("DELETE FROM ABMultiValue WHERE record_id=?", (rid,))
                con.execute("DELETE FROM ABPersonFullTextSearch WHERE docid=?", (rid,))
                con.execute("DELETE FROM ABPerson WHERE ROWID=?", (rid,))
                n += 1
            except Exception:
                pass
        con.commit()
        return n

    # ---------------- 收尾 ----------------
    def finalize(self) -> None:
        """提交、切回 DELETE 模式、清掉 WAL/SHM，保证单文件可回传。"""
        con = self.con
        try:
            con.commit()
        except Exception:
            pass
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
        try:
            con.execute("PRAGMA journal_mode=DELETE")
        except Exception:
            pass
        self.close()
        for ext in ("-wal", "-shm", "-journal"):
            p = self.path + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def copy_db(src: str, dst: str) -> str:
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    shutil.copy2(src, dst)
    return dst
