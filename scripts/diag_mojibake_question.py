# -*- coding: utf-8 -*-
"""
diag_mojibake_question.py —— 诊断问号型乱码
==========================================
U+FFFD（替换字符）与 ASCII 问号 `?` 是两种不同的乱码：
  · U+FFFD  : UTF-8 解码失败
  · `?`     : 编码转换时目标字符集不支持，被替换成问号（典型 GBK/ASCII 转换）

检查三处：
  1. 仓库 description
  2. Release 标题与正文
  3. 所有文本文件里的「中文被问号替代」模式
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

REPO = "fbi178/ios-contact-studio"


def get_token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    user = pwd = None
    for line in (p.stdout or "").splitlines():
        if line.startswith("username="):
            user = line.split("=", 1)[1]
        elif line.startswith("password="):
            pwd = line.split("=", 1)[1]
    return user, pwd


def main():
    user, token = get_token()
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()

    def api(path, method="GET", body=None):
        url = f"https://api.github.com/repos/{REPO}{path}"
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Basic {auth}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "diag",
            "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "{}")

    print("=" * 66)
    print("[1] 仓库 description")
    print("=" * 66)
    repo = api("")
    desc = repo.get("description") or ""
    print(f"  原文: {desc!r}")
    print(f"  问号数: {desc.count('?')}  长度: {len(desc)}")
    if "?" in desc:
        print("  ★ 含问号 → 中文被替换")

    print("\n" + "=" * 66)
    print("[2] Release 标题与正文")
    print("=" * 66)
    rels = api("/releases")
    for r in rels:
        name = r.get("name") or ""
        body = r.get("body") or ""
        print(f"  tag={r.get('tag_name')}")
        print(f"    name: {name!r}  (问号 {name.count('?')})")
        print(f"    body 长度 {len(body)}，问号 {body.count('?')}")
        # 检测「连续问号」模式
        runs = re.findall(r"\?{2,}", body)
        print(f"    连续问号段: {len(runs)} 个 {runs[:5]}")
        print(f"    body 前 200 字符:")
        print("      " + body[:200].replace("\n", "\n      "))

    print("\n" + "=" * 66)
    print("[3] 文本文件中的问号乱码模式")
    print("=" * 66)
    tree = api("/git/trees/main?recursive=1")
    files = [t["path"] for t in tree["tree"] if t["type"] == "blob"]
    exts = (".py", ".md", ".js", ".css", ".html", ".json", ".yml",
            ".m", ".h", ".plist", ".txt", ".bat", ".pbxproj")

    bad = []
    for f in files:
        if not f.lower().endswith(exts):
            continue
        try:
            d = api(f"/contents/{urllib.parse.quote(f)}?ref=main")
            raw = base64.b64decode(d["content"])
            txt = raw.decode("utf-8")
        except Exception:
            continue
        # 中文文件里出现「连续问号」或「感叹号+问号」通常是编码损坏
        runs = re.findall(r"[\u4e00-\u9fff]?\?{3,}", txt)
        if "中文" in f or True:
            # 更可靠的判定：文件含中文，且问号数量异常多
            cn = len(re.findall(r"[\u4e00-\u9fff]", txt))
            if cn > 20 and txt.count("?") > cn * 0.3:
                bad.append((f, cn, txt.count("?")))
    print(f"  可疑文件: {len(bad)}")
    for f, cn, qm in bad:
        print(f"    {f}  中文 {cn} 字符, 问号 {qm} 个")

    return 0


sys.exit(main())
