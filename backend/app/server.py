# -*- coding: utf-8 -*-
"""
server.py —— FastAPI 后端
=========================
端点：
  GET  /api/health
  GET  /api/countries                 可选国家/地区列表
  POST /api/generate                  生成联系人
  POST /api/preview                   预览（不落盘）
  GET  /api/batches                   历史批次
  GET  /api/batches/{id}
  POST /api/export                    导出 vCard
  POST /api/backup                    备份设备通讯录（只读）
  GET  /api/backups
  POST /api/clear                     清空设备通讯录
  POST /api/import                    导入到设备
  POST /api/dedupe                    仅做重复比对
  GET  /api/device                    设备信息
  GET  /api/device/agent              探测 agent
  POST /api/device/restart
  WS   /ws/logs                       实时日志
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import threading
import time
import traceback
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import generator as G
from . import qrgen
from . import vcard as V
from .abdb import AddressBookDB, phone_keys
from .countries import (CONTINENTS, HOT_REGIONS, all_countries,
                        group_by_continent, hot_countries)
from .device import DeviceManager, DeviceError, AGENT_BUNDLE_ID, TASK_DIR
from .store import Store

# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(APP_DIR, "data")
WEB_DIR = os.path.join(APP_DIR, "web")

store = Store(DATA_DIR)

_log_subscribers: set[queue.Queue] = set()
_log_lock = threading.Lock()


def log(level: str, msg: str) -> None:
    line = {"t": time.strftime("%H:%M:%S"), "level": level, "msg": msg}
    with _log_lock:
        for q in list(_log_subscribers):
            try:
                q.put_nowait(line)
            except Exception:
                pass


device = DeviceManager(log=log)

app = FastAPI(title="iOS Contact Studio", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# 编码修复：所有 JSON 响应显式声明 charset=utf-8
#
# 不加这个，FastAPI 返回的 Content-Type 只有 "application/json"，
# 浏览器/Electron 会按系统本地编码猜测（中文 Windows 猜 GBK），
# 于是 Müller 被解成 MÃ¼ller —— 德国姓名"乱码"的真正原因。
# 数据本身一直是正确的 UTF-8，问题只在响应头。
# ---------------------------------------------------------------------------
@app.middleware("http")
async def force_utf8_charset(request: Request, call_next):
    response = await call_next(request)
    ct = response.headers.get("content-type", "")
    if ct.startswith("application/json") and "charset" not in ct.lower():
        response.headers["content-type"] = "application/json; charset=utf-8"
    elif ct.startswith("text/") and "charset" not in ct.lower():
        response.headers["content-type"] = ct + "; charset=utf-8"
    return response


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
class GenReq(BaseModel):
    regions: list[str] = Field(default_factory=lambda: ["CN"])
    count: int = 50
    count_mode: str = "total"          # total | per_region
    number_type: str = "mobile"
    carrier_prefix: str = ""
    with_email: bool = False
    with_company: bool = False
    with_note: bool = True
    seed: int | None = None
    unique: bool = True


class ExportReq(BaseModel):
    contacts: list[dict] | None = None
    batch_id: str | None = None


class DedupeReq(BaseModel):
    contacts: list[dict] | None = None
    batch_id: str | None = None
    use_history: bool = True
    use_device: bool = True
    udid: str | None = None


class ImportReq(BaseModel):
    contacts: list[dict] | None = None
    batch_id: str | None = None
    mode: str = "append"               # append | replace
    skip_duplicates: bool = True
    udid: str | None = None


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _resolve_contacts(req) -> list[dict]:
    if getattr(req, "contacts", None):
        return req.contacts
    bid = getattr(req, "batch_id", None)
    if bid:
        return store.load_batch(bid)
    raise HTTPException(400, "缺少 contacts 或 batch_id")


def _device_snapshot(udid: str | None = None) -> tuple[set[str], set[str], dict]:
    """读取设备通讯录，返回 (号码键集合, 姓名集合, 统计)。

    同样遵循 Agent 优先：Agent 快且稳，MobileBackup2 在 iOS 16.x 会超时。
    """
    log("info", "正在读取设备通讯录…")

    # ---- 1) Agent 优先 ----
    info = device.ping_agent(udid)
    if info and info.get("ok"):
        try:
            dump = device.agent_request("GET", "/contacts", timeout=300, udid=udid)
            raw = dump.get("contacts")
            if isinstance(raw, list):
                phone_idx: set[str] = set()
                names: set[str] = set()
                nphones = 0
                for c in raw:
                    for p in (c.get("phones") or []):
                        nphones += 1
                        phone_idx |= phone_keys(p)
                    first = (c.get("first") or "")
                    last = (c.get("last") or "")
                    disp = (c.get("display") or "")
                    org = (c.get("organization") or "")
                    for cand in (disp, first + last, last + first, org):
                        cand = (cand or "").strip().lower()
                        if cand:
                            names.add(cand)
                stats = {
                    "persons": len(raw),
                    "phones": nphones,
                    "emails": sum(1 for c in raw if c.get("emails")),
                    "source": "agent",
                }
                log("info", f"设备通讯录（Agent）：{stats['persons']} 位 / "
                            f"{stats['phones']} 个号码")
                return phone_idx, names, stats
        except Exception as e:
            log("warn", f"Agent 读取失败，退回备份: {e}")

    # ---- 2) MobileBackup2 兜底 ----
    work = store.work_dir()
    try:
        db_path = device.backup_contacts(work, udid=udid)
    except Exception as e:
        log("warn", f"MobileBackup2 不可用: {e}")
        return set(), set(), {"persons": 0, "phones": 0, "emails": 0,
                              "source": "none"}
    if not db_path:
        log("warn", "未取到通讯录数据库，按空通讯录处理")
        return set(), set(), {"persons": 0, "phones": 0, "emails": 0,
                              "source": "none"}
    with AddressBookDB(db_path) as ab:
        stats = ab.stats()
        idx = ab.phone_index()
        names = {n for n in ab.name_set() if n}
    stats["source"] = "backup2"
    log("info", f"设备通讯录（备份）：{stats['persons']} 位 / {stats['phones']} 个号码")
    return set(idx.keys()), names, stats


def _backup_to_local(contacts: list[dict], tag: str = "") -> dict:
    text = ""
    try:
        objs = [_dict_to_contact(c) for c in contacts]
        text = V.contacts_to_vcf(objs)
    except Exception:
        text = ""
    return store.save_backup(contacts, text, tag=tag)


def _dict_to_contact(c: dict) -> G.Contact:
    return G.Contact(
        uid=c.get("uid") or "",
        first_name=c.get("first_name") or "",
        last_name=c.get("last_name") or "",
        display_name=c.get("display_name") or "",
        region=c.get("region") or "",
        country_code=c.get("country_code") or "",
        national=c.get("national") or "",
        e164=c.get("e164") or "",
        international=c.get("international") or "",
        phone_raw=c.get("phone_raw") or c.get("e164") or "",
        email=c.get("email") or "",
        company=c.get("company") or "",
        title=c.get("title") or "",
        note=c.get("note") or "",
    )


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version, "time": time.strftime("%Y-%m-%d %H:%M:%S")}


@app.get("/api/hot")
def hot():
    """热门国家/地区（一键生成用）。"""
    hs = hot_countries()
    return {"regions": [c["region"] for c in hs], "countries": hs,
            "count": len(hs)}


@app.get("/api/countries")
def countries():
    """全部国家/地区，按七大洲分组。

    数据来源为 libphonenumber 的 245 个 region，
    国旗由 ISO 代码实时计算（不会出现半个字符）。
    """
    all_c = all_countries()
    groups = group_by_continent(all_c)
    return {
        "countries": all_c,
        "continents": groups,
        "count": len(all_c),
        "continent_count": len(groups),
        "continent_meta": [
            {"key": k, "name": v["name"], "en": v["en"], "icon": v["icon"]}
            for k, v in CONTINENTS.items()
        ],
    }


@app.post("/api/generate")
def generate(req: GenReq):
    if req.count <= 0 or req.count > 5000:
        raise HTTPException(400, "数量需在 1..5000 之间")
    opts = G.GenOptions(
        regions=req.regions or ["CN"],
        count=req.count,
        count_mode=req.count_mode,
        number_type=req.number_type,
        carrier_prefix=req.carrier_prefix,
        with_email=req.with_email,
        with_company=req.with_company,
        with_note=req.with_note,
        seed=req.seed,
        unique=req.unique,
    )
    gen = G.ContactGenerator(opts)
    contacts = [c.to_dict() for c in gen.generate()]
    if not contacts:
        raise HTTPException(500, "生成失败：该国家/地区无可用号段")
    bid = store.save_batch(contacts, meta={"regions": req.regions, "count": req.count})
    log("info", f"生成 {len(contacts)} 条联系人（{','.join(req.regions)}）批次 {bid}")
    return {"batch_id": bid, "count": len(contacts), "contacts": contacts}


@app.post("/api/preview")
def preview(req: GenReq):
    req.count = max(1, min(req.count, 200))
    opts = G.GenOptions(**req.model_dump())
    gen = G.ContactGenerator(opts)
    contacts = [c.to_dict() for c in gen.generate()]
    return {"count": len(contacts), "contacts": contacts}


@app.get("/api/batches")
def batches():
    return {"batches": store.list_batches()}


@app.get("/api/batches/{bid}")
def batch_detail(bid: str):
    try:
        contacts = store.load_batch(bid)
    except FileNotFoundError:
        raise HTTPException(404, "批次不存在")
    return {"batch_id": bid, "count": len(contacts), "contacts": contacts}


@app.post("/api/export")
def export_vcf(req: ExportReq):
    contacts = _resolve_contacts(req)
    objs = [_dict_to_contact(c) for c in contacts]
    text = V.contacts_to_vcf(objs)
    path = os.path.join(store.work_dir(), "contacts.vcf")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    log("info", f"导出 vCard {len(objs)} 条 -> {path}")
    return {"path": path, "count": len(objs), "text": text}


@app.post("/api/dedupe")
def dedupe(req: DedupeReq):
    contacts = _resolve_contacts(req)
    dev_p, dev_n, stats = (set(), set(), {"persons": 0})
    if req.use_device:
        try:
            dev_p, dev_n, stats = _device_snapshot(req.udid)
        except Exception as e:
            log("warn", f"读取设备通讯录失败，跳过设备去重: {e}")
    res = store.dedupe(contacts, dev_p, dev_n, use_history=req.use_history)
    return {
        "total": len(contacts),
        "unique": len(res["kept"]),
        "duplicates": len(contacts) - len(res["kept"]),
        "reasons": res["reasons"],
        "device": stats,
        "history": store.history_stats(),
        "dropped": res["dropped"][:200],
    }


def _agent_export(udid: str | None = None) -> list[dict] | None:
    """经 Agent 通道导出全部联系人。

    这是首选方案：
      · 实测 0.12 秒返回 745 条
      · 数据天然带 phones/emails/organization/note，无需解析数据库
      · 不受 MobileBackup2 在部分 iOS 版本上连接被中断的影响

    Agent 未运行时返回 None，由调用方决定是否退回 MobileBackup2。
    """
    info = device.ping_agent(udid)
    if not info or not info.get("ok"):
        return None
    try:
        dump = device.agent_request("GET", "/contacts", timeout=300, udid=udid)
    except Exception as e:
        log("warn", f"Agent 导出失败: {e}")
        return None
    raw = dump.get("contacts")
    if not isinstance(raw, list):
        return None
    return raw


def _agent_contacts_to_records(raw: list[dict]) -> list[dict]:
    """把 Agent 返回结构转成本项目的 contact 字典。"""
    out = []
    for c in raw:
        phones = c.get("phones") or []
        emails = c.get("emails") or []
        ph = phones[0] if phones else ""
        extra = phones[1] if len(phones) > 1 else ""
        out.append({
            # 主号码放 phone_raw，副号码放 national，与 vCard 生成保持一致
            "uid": "",
            "first_name": c.get("first") or "",
            "last_name": c.get("last") or "",
            "display_name": c.get("display") or "",
            "region": "",
            "country_code": "",
            "national": extra or ph,
            "e164": ph,
            "international": extra or ph,
            "phone_raw": ph,
            "email": emails[0] if emails else "",
            "company": c.get("organization") or "",
            "title": "",
            "note": c.get("note") or "",
            "record_id": c.get("record_id"),
        })
    return out


@app.post("/api/backup")
def backup_device(udid: str | None = None):
    """备份设备通讯录。

    策略：**Agent 优先，MobileBackup2 兜底。**
    原因：MobileBackup2 在 iOS 16.x 上实测会在 90 秒后抛
    ConnectionTerminatedError，而 Agent 通道 0.12 秒就能取回全量数据。
    """
    contacts: list[dict] = []
    source = ""

    raw = _agent_export(udid)
    if raw is not None:
        contacts = _agent_contacts_to_records(raw)
        source = "agent"
        log("info", f"经 Agent 备份 {len(contacts)} 条")
    else:
        log("warn", "Agent 不可用，退回 MobileBackup2")
        work = store.work_dir()
        try:
            db_path = device.backup_contacts(work, udid=udid)
        except Exception as e:
            raise HTTPException(
                500,
                f"备份失败：Agent 未运行，且 MobileBackup2 不可用（{e}）。"
                f"请先在 iPhone 上打开「通讯录工坊」App。",
            )
        if not db_path:
            raise HTTPException(
                500,
                "备份失败：Agent 未运行，且未取到通讯录数据库。"
                "请先在 iPhone 上打开「通讯录工坊」App。",
            )
        with AddressBookDB(db_path) as ab:
            rows = ab.list_contacts()
        for r in rows:
            ph = r["phones"][0] if r["phones"] else ""
            extra = r["phones"][1] if len(r["phones"]) > 1 else ""
            contacts.append({
                "uid": "", "first_name": r["first"], "last_name": r["last"],
                "display_name": r["name"], "region": "", "country_code": "",
                "national": extra or ph, "e164": ph, "international": ph,
                "phone_raw": ph, "email": r["emails"][0] if r["emails"] else "",
                "company": r["organization"], "title": "", "note": r["note"],
            })
        source = "backup2"

    # 生成 vCard
    blocks = []
    for c in contacts:
        blocks.append(V.contact_to_vcard(_dict_to_contact(c)))
    vcf = "\r\n".join(blocks) + "\r\n" if blocks else ""

    stats = {
        "persons": len(contacts),
        "phones": sum(1 for c in contacts if c.get("phone_raw")),
        "emails": sum(1 for c in contacts if c.get("email")),
        "companies": sum(1 for c in contacts if c.get("company")),
        "source": source,
    }
    rec = store.save_backup(contacts, vcf, tag="device")
    log("info", f"已备份设备通讯录 {len(contacts)} 条（来源 {source}）-> {rec['id']}")
    return {"backup_id": rec["id"], "count": len(contacts), "stats": stats,
            "vcf": rec["vcf"], "contacts": contacts, "source": source}


@app.get("/api/backups")
def list_backups():
    return {"backups": store.list_backups()}


@app.get("/api/backups/{bid}")
def get_backup(bid: str):
    try:
        d = store.load_backup(bid)
    except FileNotFoundError:
        raise HTTPException(404, "备份不存在")
    return d


@app.post("/api/clear")
def clear_device(udid: str | None = None):
    """清空设备通讯录 —— 交给设备端 Agent 执行。"""
    info = device.ping_agent(udid)
    if not info or not info.get("ok"):
        raise HTTPException(
            503,
            "设备端 Agent 未运行。请先在 iPhone 上打开「通讯录工坊」App 并保持前台。",
        )
    try:
        res = device.agent_request("POST", "/clear", {}, timeout=300, udid=udid)
    except Exception as e:
        raise HTTPException(500, f"清空失败: {e}")
    log("info", f"设备通讯录已清空: {res}")
    return res


@app.post("/api/import")
def import_contacts(req: ImportReq):
    contacts = _resolve_contacts(req)
    if not contacts:
        raise HTTPException(400, "没有可导入的联系人")

    dev_p, dev_n, dstats = (set(), set(), {"persons": 0, "phones": 0})
    try:
        dev_p, dev_n, dstats = _device_snapshot(req.udid)
    except Exception as e:
        log("warn", f"读取设备通讯录失败: {e}")

    res = store.dedupe(contacts, dev_p, dev_n, use_history=True) if req.skip_duplicates else {
        "kept": contacts, "dropped": [], "reasons": {}}
    kept = res["kept"]
    log("info", f"去重后待导入 {len(kept)} 条（丢弃 {len(contacts) - len(kept)} 条）")
    if not kept:
        return {"ok": True, "imported": 0, "skipped": len(contacts) - len(kept),
                "reasons": res["reasons"], "message": "全部重复，无需导入"}

    info = device.ping_agent(req.udid)
    if not info or not info.get("ok"):
        raise HTTPException(
            503,
            "设备端 Agent 未运行。请先在 iPhone 上打开「通讯录工坊」App 并保持前台。",
        )

    payload = {
        "mode": req.mode,
        "skip_duplicates": False,
        "contacts": [
            {
                "first": c.get("first_name", ""),
                "last": c.get("last_name", ""),
                "display": c.get("display_name", ""),
                "phone": c.get("phone_raw") or c.get("e164", ""),
                "phone_alt": c.get("e164", ""),
                "email": c.get("email", ""),
                "company": c.get("company", ""),
                "title": c.get("title", ""),
                "note": c.get("note", ""),
            } for c in kept
        ],
    }
    try:
        result = device.agent_request("POST", "/import", payload, timeout=900, udid=req.udid)
    except Exception as e:
        raise HTTPException(500, f"导入失败: {e}")

    if result.get("ok"):
        store.remember(kept)
        log("info", f"导入完成: {result}")
    else:
        log("error", f"导入出错: {result}")
    result["skipped"] = len(contacts) - len(kept)
    result["reasons"] = res["reasons"]
    return result


@app.get("/api/device")
def get_device(udid: str | None = None):
    try:
        devs = device.list_devices()
    except Exception as e:
        return {"connected": False, "error": str(e), "devices": []}
    if not devs:
        return {"connected": False, "devices": []}
    target = None
    if udid:
        target = next((d for d in devs if d["udid"] == udid), None)
    if target is None:
        target = device._pick(devs)
    if target is None:
        return {"connected": False, "devices": devs}
    agent = device.ping_agent(target["udid"])
    return {
        "connected": True,
        "device": target,
        "devices": devs,
        "agent": {
            "running": bool(agent and agent.get("ok")),
            "info": agent or {},
            "bundle_id": AGENT_BUNDLE_ID,
        },
    }


@app.get("/api/devices")
def list_devices():
    try:
        return {"devices": device.list_devices()}
    except Exception as e:
        return {"devices": [], "error": str(e)}


# ---------------------------------------------------------------------------
# 设备端安装包二维码
# ---------------------------------------------------------------------------
# 手机扫码即可下载 .ipa；集中在此便于以后换地址。
# 指向 GitHub Release 的最新构建（CI 每次都会覆盖这个文件）。
AGENT_IPA_URL = (
    "https://github.com/fbi178/ios-contact-studio/releases/download/"
    "v1.0.0/ContactStudioAgent.ipa"
)
AGENT_IPA_NAME = "ContactStudioAgent.ipa"


@app.get("/api/agent/qr")
def agent_qr(url: str | None = None, ec: str = "M", scale: int = 6,
             dark: str = "#0e1116", light: str = "#ffffff"):
    """生成设备端安装包二维码（SVG）。

    返回 SVG 便于前端直接内联，缩放不糊。
    """
    target = (url or AGENT_IPA_URL).strip()
    if not target:
        raise HTTPException(400, "二维码内容为空")
    if len(target.encode("utf-8")) > 1200:
        raise HTTPException(400, "内容过长，二维码无法容纳")
    ec = (ec or "M").upper()
    if ec not in ("L", "M", "Q", "H"):
        ec = "M"
    scale = max(2, min(int(scale or 6), 16))

    try:
        qr = qrgen.make_qr(target, ec=ec)
    except ValueError as e:
        raise HTTPException(400, f"生成失败: {e}")

    svg = qrgen.to_svg(qr, module_px=scale, dark=dark, light=light)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "no-store",
            "X-QR-Version": str(qr.version),
            "X-QR-Mask": str(qr.mask),
            "X-QR-Size": str(qr.size),
            "X-QR-EC": qr.ec,
        },
    )


@app.get("/api/agent/qr-info")
def agent_qr_info(url: str | None = None, ec: str = "M"):
    """二维码元信息（供界面展示版本、尺寸、内容）。"""
    target = (url or AGENT_IPA_URL).strip()
    try:
        qr = qrgen.make_qr(target, ec=ec)
    except Exception as e:
        raise HTTPException(400, f"生成失败: {e}")
    return {
        "url": target,
        "filename": target.rsplit("/", 1)[-1] or AGENT_IPA_NAME,
        "extension": (target.rsplit(".", 1)[-1] if "." in target else "").lower(),
        "version": qr.version,
        "size": qr.size,
        "mask": qr.mask,
        "ec": qr.ec,
        "chars": len(target),
        "bytes": len(target.encode("utf-8")),
    }


@app.post("/api/device/reset-tunnel")
def reset_tunnel(udid: str | None = None):
    """丢弃隧道与 devid 缓存，下次探测会重新向 usbmuxd 查询。

    拔插 USB 后 devid 会变，旧隧道指向失效设备 —— 用户点「重新探测」
    时先调这里，能立刻恢复。
    """
    try:
        device.drop_tunnel()
        device._devid_cache.clear()
        return {"ok": True, "cleared": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/device/agent")
def agent_probe(udid: str | None = None):
    info = device.ping_agent(udid)
    return {"running": bool(info and info.get("ok")), "info": info or {}}


@app.post("/api/device/restart")
def restart_device(udid: str | None = None):
    try:
        device.restart_device(udid)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(500, f"重启失败: {e}")


@app.get("/api/history")
def history():
    return store.history_stats()


@app.post("/api/history/clear")
def clear_history():
    store.forget_all_history()
    log("info", "已清空去重历史")
    return {"ok": True}


@app.get("/api/download")
def download(path: str):
    if not os.path.exists(path):
        raise HTTPException(404, "文件不存在")
    return FileResponse(path, filename=os.path.basename(path))


# ---------------------------------------------------------------------------
# WebSocket 日志
# ---------------------------------------------------------------------------
@app.websocket("/ws/logs")
async def ws_logs(ws: WebSocket):
    await ws.accept()
    q: queue.Queue = queue.Queue(maxsize=2000)
    with _log_lock:
        _log_subscribers.add(q)
    try:
        while True:
            try:
                item = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: q.get(timeout=1.0))
                await ws.send_text(json.dumps(item, ensure_ascii=False))
            except asyncio.TimeoutError:
                await ws.send_text(json.dumps({"t": "", "level": "ping", "msg": ""}))
            except Exception:
                await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        with _log_lock:
            _log_subscribers.discard(q)


# ---------------------------------------------------------------------------
# 静态前端
# ---------------------------------------------------------------------------
if os.path.isdir(WEB_DIR):
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


def main():
    import uvicorn
    port = int(os.environ.get("DSH_PORT", "8731"))
    log("info", f"后端启动于 http://127.0.0.1:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
