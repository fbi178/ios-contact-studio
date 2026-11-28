# -*- coding: utf-8 -*-
"""
webdav_client.py —— 极简 WebDAV 客户端
=====================================
FilzaWebDAVServer 不支持 PowerShell 的 WebRequestMethod 枚举（没有 PROPFIND），
所以直接用 urllib 手写请求。

支持：OPTIONS / PROPFIND / MKCOL / PUT / GET / DELETE / MOVE
"""
from __future__ import annotations

import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOST = os.environ.get("DAV_HOST", "192.168.1.241")
PORT = os.environ.get("DAV_PORT", "11111")
USER = os.environ.get("DAV_USER", "")
PASSWORD = os.environ.get("DAV_PASS", "")
BASE = f"http://{HOST}:{PORT}"

NS = {"d": "DAV:"}


def _auth_header() -> dict:
    if not USER:
        return {}
    import base64
    raw = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


def _url(path: str) -> str:
    if not path.startswith("/"):
        path = "/" + path
    # 逐段编码，保留斜杠
    parts = [urllib.parse.quote(p) for p in path.split("/")]
    return BASE + "/".join(parts)


def request(method: str, path: str, body: bytes | None = None,
            headers: dict | None = None, timeout: int = 60):
    h = {"User-Agent": "dsh-webdav/1.0"}
    h.update(_auth_header())
    if headers:
        h.update(headers)
    req = urllib.request.Request(_url(path), data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


def options(path: str = "/"):
    return request("OPTIONS", path)


def listdir(path: str = "/"):
    """PROPFIND Depth:1，返回 [(name, is_dir, size)]"""
    body = (b'<?xml version="1.0" encoding="utf-8"?>'
            b'<d:propfind xmlns:d="DAV:"><d:prop>'
            b'<d:displayname/><d:resourcetype/><d:getcontentlength/>'
            b'</d:prop></d:propfind>')
    status, _h, data = request("PROPFIND", path, body,
                               {"Depth": "1", "Content-Type": "application/xml"})
    if status not in (207, 200):
        raise RuntimeError(f"PROPFIND {path} -> HTTP {status}: {data[:300]}")
    out = []
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return out
    for resp in root.findall("d:response", NS):
        href = resp.findtext("d:href", default="", namespaces=NS)
        rt = resp.find("d:propstat/d:prop/d:resourcetype", NS)
        is_dir = rt is not None and rt.find("d:collection", NS) is not None
        size = resp.findtext("d:propstat/d:prop/d:getcontentlength",
                             default="0", namespaces=NS)
        name = urllib.parse.unquote(href.rstrip("/").rsplit("/", 1)[-1])
        out.append((name, is_dir, int(size or 0)))
    return out


def mkcol(path: str):
    return request("MKCOL", path)


def ensure_dir(path: str) -> bool:
    """逐级创建目录，已存在则跳过。"""
    parts = [p for p in path.strip("/").split("/") if p]
    cur = ""
    for p in parts:
        cur += "/" + p
        status, _h, _d = mkcol(cur)
        if status not in (201, 301, 405, 409):
            # 405 = 已存在，201 = 已创建
            return False
    return True


def put_file(local: str, remote: str, chunk_mb: int = 4) -> bool:
    size = os.path.getsize(local)
    with open(local, "rb") as f:
        data = f.read()
    print(f"  PUT {remote}  ({size/1024:.1f} KB)")
    status, hdr, body = request("PUT", remote, data,
                                {"Content-Type": "application/octet-stream",
                                 "Content-Length": str(size)},
                                timeout=300)
    ok = status in (200, 201, 204)
    print(f"       -> HTTP {status} {'OK' if ok else body[:200]}")
    return ok


def stat_remote(remote: str):
    body = (b'<?xml version="1.0" encoding="utf-8"?>'
            b'<d:propfind xmlns:d="DAV:"><d:prop>'
            b'<d:getcontentlength/><d:getlastmodified/><d:resourcetype/>'
            b'</d:prop></d:propfind>')
    status, _h, data = request("PROPFIND", remote, body,
                               {"Depth": "0", "Content-Type": "application/xml"})
    if status not in (207, 200):
        return None
    try:
        root = ET.fromstring(data)
        resp = root.find("d:response", NS)
        if resp is None:
            return None
        size = resp.findtext("d:propstat/d:prop/d:getcontentlength",
                             default="0", namespaces=NS)
        mtime = resp.findtext("d:propstat/d:prop/d:getlastmodified",
                              default="", namespaces=NS)
        return {"size": int(size or 0), "modified": mtime}
    except Exception:
        return None


def walk(path="/", depth=0, maxdepth=2):
    try:
        entries = listdir(path)
    except Exception as e:
        print(f"{'  '*depth}[错误] {path}: {e}")
        return
    for name, is_dir, size in entries:
        if not name:
            continue
        mark = "DIR " if is_dir else f"{size:>9} B"
        print(f"{'  '*depth}{mark}  {name}")
        if is_dir and depth < maxdepth:
            sub = path.rstrip("/") + "/" + name
            walk(sub, depth + 1, maxdepth)


def main():
    if len(sys.argv) < 2:
        print("用法: python webdav_client.py <ls|walk|put|test> [参数]")
        return
    cmd = sys.argv[1]
    if cmd == "test":
        s, h, _ = options("/")
        print(f"OPTIONS -> {s}")
        print(f"Server: {h.get('Server')}")
        print(f"DAV: {h.get('DAV')}")
        print(f"Allow: {h.get('Allow')}")
    elif cmd == "ls":
        for name, is_dir, size in listdir(sys.argv[2] if len(sys.argv) > 2 else "/"):
            print(f"{'DIR ' if is_dir else f'{size:>9} B'}  {name}")
    elif cmd == "walk":
        walk(sys.argv[2] if len(sys.argv) > 2 else "/")
    elif cmd == "put":
        put_file(sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
