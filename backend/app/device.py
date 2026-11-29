# -*- coding: utf-8 -*-
"""
device.py —— iOS 设备通道层
===========================

实测结论（iPhone9,1 / iOS 15.8.4 / TrollStore）：
* usbmuxd 可用，lockdown 可读设备信息
* AFC /PublicStaging 可读写（PC -> 设备投放）
* house_arrest /Documents 可读写（app 沙盒交换）
* MobileBackup2 backup 可读通讯录数据库（只读，用于查重/备份）
* MobileBackup2 restore **弃用**：设备端 addressbookd 内存回写会覆盖，
  且 restore 会破坏 SpringBoard 状态（实测导致触屏失灵）
* SSH 不可用（TrollStore 原生不带 SSH）

写入通讯录由设备端 App 通过 AddressBook.framework 完成，
本模块负责：设备发现、AFC 投放、Agent 探测、只读备份。

所有 pymobiledevice3 调用都经 compat.maybe_await，
以兼容 9.x / 11.x 的同步异步差异。
"""
from __future__ import annotations

import asyncio
import json
import os
import plistlib
import socket
import struct
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.afc import AfcService
from pymobiledevice3.services.house_arrest import HouseArrestService
from pymobiledevice3.services import mobilebackup2 as MB2
from pymobiledevice3.services.installation_proxy import InstallationProxyService

from .compat import maybe_await, safe_close

# ---------------------------------------------------------------------------
AGENT_BUNDLE_ID = "com.dsh.contactstudio.agent"
AGENT_HTTP_PORT = 8899
STAGING_DIR = "/PublicStaging"
TASK_DIR = f"{STAGING_DIR}/ContactStudio"

DOMAIN = "HomeDomain"
REL_DB = "Library/AddressBook/AddressBook.sqlitedb"


class DeviceError(RuntimeError):
    pass


@dataclass
class DeviceInfo:
    udid: str
    name: str = ""
    product_type: str = ""
    ios_version: str = ""
    build: str = ""
    connection: str = "USB"
    paired: bool = False
    trollstore: bool = False
    agent_installed: bool = False
    agent_version: str = ""

    def to_dict(self) -> dict:
        return {
            "udid": self.udid, "name": self.name,
            "product_type": self.product_type, "ios_version": self.ios_version,
            "build": self.build, "connection": self.connection,
            "paired": self.paired, "trollstore": self.trollstore,
            "agent_installed": self.agent_installed,
            "agent_version": self.agent_version,
        }


LogFn = Callable[[str, str], None]


def _noop_log(level: str, msg: str) -> None:
    pass


# ---------------------------------------------------------------------------
# usbmux 端口转发
# ---------------------------------------------------------------------------
class UsbmuxTunnel:
    """127.0.0.1:local_port  <->  设备 devid:device_port 的 TCP 隧道。

    设备端 Agent 的 HTTP 服务只监听设备本地回环，
    经 usbmuxd 的 Connect 请求即可从 PC 直接访问。
    """

    def __init__(self, udid: str, device_port: int, local_port: int = 0):
        self.udid = udid
        self.device_port = device_port
        self.local_port = local_port or device_port
        self._devid: int = -1
        self._srv: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # ---- usbmux 协议 ----
    def _open_device_socket(self) -> socket.socket:
        s = socket.create_connection(("127.0.0.1", 27015), timeout=8)
        req = {
            "MessageType": "Connect",
            "DeviceID": self._devid,
            "PortNumber": socket.htons(self.device_port),
        }
        body = plistlib.dumps(req, fmt=plistlib.FMT_XML)
        s.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, 1) + body)
        head = self._recv_exact(s, 16)
        length, _ver, mtype, _tag = struct.unpack("<IIII", head)
        payload = self._recv_exact(s, max(0, length - 16)) if length > 16 else b""
        if mtype == 8 and payload:
            try:
                resp = plistlib.loads(payload)
                if resp.get("MessageType") == "Result" and resp.get("Number") != 0:
                    s.close()
                    raise DeviceError(f"usbmux connect 失败: {resp}")
            except DeviceError:
                raise
            except Exception:
                pass
        return s

    @staticmethod
    def _recv_exact(s: socket.socket, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = s.recv(n - len(buf))
            if not chunk:
                raise DeviceError("usbmux 连接被关闭")
            buf += chunk
        return buf

    @staticmethod
    def _pump(a: socket.socket, b: socket.socket) -> None:
        import select
        socks = [a, b]
        try:
            while True:
                r, _, x = select.select(socks, [], socks, 5)
                if x:
                    return
                if not r:
                    continue
                for s in r:
                    other = b if s is a else a
                    data = s.recv(65536)
                    if not data:
                        return
                    other.sendall(data)
        except Exception:
            return
        finally:
            for s in socks:
                try:
                    s.close()
                except Exception:
                    pass

    def _accept_loop(self) -> None:
        assert self._srv is not None
        self._srv.settimeout(1.0)
        while not self._stop.is_set():
            try:
                client, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                remote = self._open_device_socket()
            except Exception:
                try:
                    client.close()
                except Exception:
                    pass
                continue
            threading.Thread(target=self._pump, args=(client, remote), daemon=True).start()

    # ---- 公开 ----
    def start(self, devid: int) -> int:
        self._devid = devid
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", self.local_port))
        self._srv.listen(16)
        self.local_port = self._srv.getsockname()[1]
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        return self.local_port

    def stop(self) -> None:
        self._stop.set()
        if self._srv:
            try:
                self._srv.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# 设备管理
# ---------------------------------------------------------------------------
class DeviceManager:
    """所有 async 操作在独立事件循环线程中串行执行。

    原因：pymobiledevice3 的服务连接一旦跨事件循环使用就会出问题，
    用专用 loop 可以保证同一时刻只有一个连接在跑，也便于从同步 HTTP
    接口调用（FastAPI 的 def 端点跑在线程池里）。
    """

    def __init__(self, log: LogFn | None = None):
        self.log = log or _noop_log
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._tunnel: UsbmuxTunnel | None = None
        self._udid: str | None = None
        self._cache_udid: str | None = None
        self._devid_cache: dict[str, int] = {}

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def run(self, coro, timeout: float = 180.0):
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    # ---------------- 底层 ----------------
    @staticmethod
    async def _lockdown(udid: str | None = None):
        kw = {"autopair": True}
        if udid:
            kw["serial"] = udid
        return await maybe_await(create_using_usbmux(**kw))

    @staticmethod
    async def _list():
        import pymobiledevice3.usbmux as U
        return await maybe_await(U.list_devices())

    # ---------------- 枚举 ----------------
    def list_devices(self) -> list[dict]:
        return self.run(self._list_devices(), timeout=90)

    async def _list_devices(self) -> list[dict]:
        try:
            devs = await self._list()
        except Exception as e:
            self.log("warn", f"usbmux 枚举失败: {e}")
            return []
        out: list[dict] = []
        for d in devs:
            info = DeviceInfo(udid=d.serial, connection=str(d.connection_type))
            self._devid_cache[d.serial] = d.devid
            lock = None
            try:
                lock = await self._lockdown(d.serial)
                av = dict(getattr(lock, "all_values", {}) or {})
                if not av:
                    for k in ("DeviceName", "ProductType", "ProductVersion", "BuildVersion"):
                        try:
                            av[k] = await maybe_await(lock.get_value(k))
                        except Exception:
                            pass
                info.name = av.get("DeviceName") or ""
                info.product_type = av.get("ProductType") or ""
                info.ios_version = av.get("ProductVersion") or ""
                info.build = av.get("BuildVersion") or ""
                info.paired = True
                try:
                    ip = InstallationProxyService(lock)
                    apps = await maybe_await(ip.get_apps(application_type="Any"))
                    info.trollstore = "com.opa334.TrollStore" in apps
                    info.agent_installed = AGENT_BUNDLE_ID in apps
                    if info.agent_installed:
                        info.agent_version = (apps[AGENT_BUNDLE_ID].get(
                            "CFBundleShortVersionString") or "")
                    await safe_close(ip)
                except Exception:
                    pass
            except Exception as e:
                self.log("warn", f"读取 {d.serial[:12]} 失败: {type(e).__name__}")
            finally:
                await safe_close(lock)
            out.append(info.to_dict())
        # 缓存优先设备，供后续无 udid 的调用使用
        best = self._pick(out)
        self._cache_udid = best["udid"] if best else None
        return out

    def device_info(self, udid: str | None = None) -> dict | None:
        devs = self.list_devices()
        if not devs:
            return None
        if udid:
            for d in devs:
                if d["udid"] == udid:
                    return d
            return None
        return devs[0]

    @staticmethod
    def _pick(devs: list[dict]) -> dict | None:
        """优先选 USB 且装了 TrollStore 的设备。

        同一台 iPhone 可能同时以 USB 和 Network 两种方式出现；
        也可能同时插着多台设备。USB + TrollStore 才是本工具能用的目标。
        """
        if not devs:
            return None
        def score(d: dict) -> tuple:
            return (
                0 if str(d.get("connection", "")).upper() == "USB" else 1,
                0 if d.get("trollstore") else 1,
                0 if d.get("agent_installed") else 1,
            )
        return sorted(devs, key=score)[0]

    def _resolve(self, udid: str | None) -> str:
        udid = udid or self._cache_udid or self._udid
        if not udid:
            devs = self.list_devices()
            best = self._pick(devs)
            if not best:
                raise DeviceError("未检测到 iOS 设备，请检查 USB 连接")
            udid = best["udid"]
        self._udid = udid
        return udid

    def _devid(self, udid: str) -> int:
        if udid in self._devid_cache:
            return self._devid_cache[udid]
        import pymobiledevice3.usbmux as U
        devs = self.run(U.list_devices(), timeout=30)
        for d in devs:
            if d.serial == udid:
                self._devid_cache[udid] = d.devid
                return d.devid
        raise DeviceError(f"设备 {udid[:12]} 不在线")

    # ---------------- AFC ----------------
    def push_bytes(self, data: bytes, remote_path: str, udid: str | None = None) -> None:
        self.run(self._push_bytes(data, remote_path, udid))

    def push_file(self, local_path: str, remote_path: str, udid: str | None = None) -> None:
        with open(local_path, "rb") as f:
            self.push_bytes(f.read(), remote_path, udid)

    async def _push_bytes(self, data: bytes, remote_path: str, udid: str | None = None) -> None:
        udid = self._resolve(udid)
        lock = await self._lockdown(udid)
        afc = None
        try:
            afc = AfcService(lock)
            for p in self._ancestors(os.path.dirname(remote_path)):
                try:
                    await maybe_await(afc.makedirs(p))
                except Exception:
                    pass
            await maybe_await(afc.set_file_contents(remote_path, data))
            self.log("info", f"投放 {os.path.basename(remote_path)} ({len(data)} B)")
        finally:
            await safe_close(afc)
            await safe_close(lock)

    def pull_bytes(self, remote_path: str, udid: str | None = None) -> bytes:
        return self.run(self._pull_bytes(remote_path, udid))

    async def _pull_bytes(self, remote_path: str, udid: str | None = None) -> bytes:
        udid = self._resolve(udid)
        lock = await self._lockdown(udid)
        afc = None
        try:
            afc = AfcService(lock)
            data = await maybe_await(afc.get_file_contents(remote_path))
            return data if isinstance(data, bytes) else bytes(data)
        finally:
            await safe_close(afc)
            await safe_close(lock)

    def list_remote(self, remote_dir: str, udid: str | None = None) -> list[str]:
        try:
            return self.run(self._list_remote(remote_dir, udid))
        except Exception:
            return []

    async def _list_remote(self, remote_dir: str, udid: str | None = None) -> list[str]:
        udid = self._resolve(udid)
        lock = await self._lockdown(udid)
        afc = None
        try:
            afc = AfcService(lock)
            items = await maybe_await(afc.listdir(remote_dir))
            return [str(i) for i in (items or [])]
        finally:
            await safe_close(afc)
            await safe_close(lock)

    def delete_remote(self, remote_path: str, udid: str | None = None) -> None:
        try:
            self.run(self._delete_remote(remote_path, udid))
        except Exception:
            pass

    async def _delete_remote(self, remote_path: str, udid: str | None = None) -> None:
        udid = self._resolve(udid)
        lock = await self._lockdown(udid)
        afc = None
        try:
            afc = AfcService(lock)
            await maybe_await(afc.rm(remote_path))
        finally:
            await safe_close(afc)
            await safe_close(lock)

    @staticmethod
    def _ancestors(path: str) -> list[str]:
        parts = [p for p in (path or "").strip("/").split("/") if p]
        out, cur = [], ""
        for p in parts:
            cur += "/" + p
            out.append(cur)
        return out

    # ---------------- 只读备份 ----------------
    def backup_contacts(self, work_dir: str, udid: str | None = None,
                        timeout: float = 45.0) -> str | None:
        """仅备份通讯录数据库，返回拉回后的 db 路径。

        超时默认 45 秒：实测 iOS 16.3.1 上 MobileBackup2 会挂在
        90 秒后抛 ConnectionTerminatedError，没必要让用户等那么久。
        真正稳的路径是 Agent 的 /contacts，见 server._agent_export。
        """
        return self.run(self._backup_contacts(work_dir, udid), timeout=timeout)

    async def _backup_contacts(self, work_dir: str, udid: str | None = None) -> str | None:
        udid = self._resolve(udid)
        os.makedirs(work_dir, exist_ok=True)
        lock = await self._lockdown(udid)
        svc = None
        try:
            svc = MB2.Mobilebackup2Service(lock)
            cb = MB2.Mobilebackup2Service.selection_filter_callback(
                MB2.BACKUP_SELECTIONS["contacts"])
            await maybe_await(svc.backup(
                full=False, backup_directory=work_dir, filter_callback=cb))
        finally:
            await safe_close(svc)
            await safe_close(lock)

        base = os.path.join(work_dir, udid)
        import sqlite3
        mpath = os.path.join(base, "Manifest.db")
        if not os.path.exists(mpath):
            self.log("warn", "备份里没有 Manifest.db")
            return None
        con = sqlite3.connect(mpath)
        try:
            row = con.execute(
                "select fileID from Files where domain=? and relativePath=?",
                (DOMAIN, REL_DB)).fetchone()
        finally:
            con.close()
        if not row:
            self.log("warn", "备份里没有 AddressBook.sqlitedb")
            return None
        fid = row[0]
        db = os.path.join(base, fid[:2], fid)
        if not os.path.exists(db):
            self.log("warn", "数据库文件未落盘")
            return None
        self.log("info", f"通讯录数据库已备份 ({os.path.getsize(db)} B)")
        return db

    def drop_tunnel(self) -> None:
        """丢弃当前隧道（下次访问会重新建立）。

        拔插 USB 后必须调用：否则 ensure_tunnel 会复用指向旧 devid 的对象。
        """
        if self._tunnel:
            try:
                self._tunnel.stop()
            except Exception:
                pass
            self._tunnel = None

    # ---------------- Agent HTTP ----------------
    def ensure_tunnel(self, udid: str | None = None, force: bool = False) -> int:
        """确保隧道指向当前有效的设备。

        拔插 USB 后 usbmuxd 会分配**新的 devid**，但 udid 不变。
        旧实现只比对 udid，于是复用了指向失效 devid 的隧道 ——
        表现为「连接成功但设备端立即 RST」，GUI 误报 Agent 未运行。
        这里必须同时比对 devid。
        """
        udid = self._resolve(udid)
        devid = self._devid(udid)

        if (not force and self._tunnel
                and self._tunnel.udid == udid
                and self._tunnel._srv is not None
                and self._tunnel._devid == devid):
            return self._tunnel.local_port

        old_devid = self._tunnel._devid if self._tunnel else None
        if self._tunnel:
            self._tunnel.stop()
            self._tunnel = None

        t = UsbmuxTunnel(udid, AGENT_HTTP_PORT, AGENT_HTTP_PORT)
        port = t.start(devid)
        self._tunnel = t
        if old_devid is not None and old_devid != devid:
            self.log("info", f"隧道已重建：devid {old_devid} -> {devid}")
        else:
            self.log("info", f"Agent 隧道 127.0.0.1:{port} -> 设备:{AGENT_HTTP_PORT}")
        return port

    def agent_request(self, method: str, path: str, body: dict | None = None,
                      timeout: float = 60.0, udid: str | None = None,
                      retry: bool = True) -> Any:
        """向 Agent 发请求。

        重试策略：第 1 次用现有隧道；失败则清 devid 缓存并强制重建再试两次。
        """
        import urllib.error
        import urllib.request

        attempts = 3 if retry else 1
        last_err: Exception | None = None
        for i in range(attempts):
            try:
                port = self.ensure_tunnel(udid, force=(i > 0))
            except Exception as e:
                last_err = e
                if i < attempts - 1:
                    time.sleep(0.4)
                continue

            url = f"http://127.0.0.1:{port}{path}"
            data = None
            if body is not None:
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                url, data=data, method=method,
                headers={"Content-Type": "application/json; charset=utf-8"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
            except Exception as e:
                last_err = e
                # 第二次失败：清 devid 缓存，下次会重新向 usbmuxd 查询
                if i == 1:
                    self._devid_cache.clear()
                if i < attempts - 1:
                    time.sleep(0.3)
                continue
            if not raw:
                return {"ok": True}
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {"ok": True, "raw": raw.decode("utf-8", "replace")}
        raise DeviceError(f"Agent 通信失败: {type(last_err).__name__} {last_err}")

    def ping_agent(self, udid: str | None = None) -> dict | None:
        """探测 Agent。第一次失败会主动重建隧道再试一次。"""
        for attempt in range(2):
            try:
                r = self.agent_request("GET", "/ping", timeout=8,
                                       udid=udid, retry=False)
                if isinstance(r, dict) and r.get("ok"):
                    return r
            except Exception:
                pass
            if attempt == 0:
                try:
                    self._devid_cache.clear()
                    self.ensure_tunnel(udid, force=True)
                except Exception:
                    pass
                time.sleep(0.2)
        return None

    # ---------------- 设备动作 ----------------
    def restart_device(self, udid: str | None = None) -> None:
        self.run(self._restart(udid), timeout=180)

    async def _restart(self, udid: str | None) -> None:
        udid = self._resolve(udid)
        from pymobiledevice3.services.diagnostics import DiagnosticsService
        lock = await self._lockdown(udid)
        d = None
        try:
            d = DiagnosticsService(lock)
            await maybe_await(d.restart())
            self.log("info", "已发送重启指令")
        finally:
            await safe_close(d)
            await safe_close(lock)

    def close(self) -> None:
        if self._tunnel:
            self._tunnel.stop()
            self._tunnel = None
