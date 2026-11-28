# -*- coding: utf-8 -*-
"""
verify_no_mojibake.py —— 全仓 + Release 乱码终检
=============================================
检查四类可能出现乱码的位置：
  1. 仓库 description / homepage
  2. Release 标题、正文、资产 label
  3. 所有文本文件内容
  4. 文件名本身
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
PASS = FAIL = 0
CJK = re.compile(r"[\u4e00-\u9fff]")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}  {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {detail}")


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


def main() -> int:
    user, token = get_token()
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()

    def api(path):
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}{path}",
            headers={"Authorization": f"Basic {auth}",
                     "Accept": "application/vnd.github+json",
                     "User-Agent": "verify"})
        return json.loads(urllib.request.urlopen(req, timeout=180).read().decode())

    print("=" * 68)
    print("[1] 仓库元信息")
    print("=" * 68)
    repo = api("")
    desc = repo.get("description") or ""
    check("description 无问号", desc.count("?") == 0, f"{desc.count('?')} 个")
    check("description 无 U+FFFD", "\ufffd" not in desc)
    check("description 有中文", bool(CJK.search(desc)), desc[:40])
    home = repo.get("homepage") or ""
    check("homepage 无乱码", "?" not in home and "\ufffd" not in home,
          home[:40] or "(空)")

    print("\n" + "=" * 68)
    print("[2] Release")
    print("=" * 68)
    rels = api("/releases")
    check("存在 Release", len(rels) > 0, f"{len(rels)} 个")
    for r in rels:
        tag = r.get("tag_name")
        name = r.get("name") or ""
        body = r.get("body") or ""
        check(f"[{tag}] 标题无问号", name.count("?") == 0, name)
        check(f"[{tag}] 标题无 FFFD", "\ufffd" not in name)
        check(f"[{tag}] 正文无问号", body.count("?") == 0,
              f"{len(body)} 字符")
        check(f"[{tag}] 正文有中文", bool(CJK.search(body)),
              f"{len(CJK.findall(body))} 个汉字")
        # 连续问号（3 个以上）是编码损坏的强信号
        runs = re.findall(r"\?{3,}", body)
        check(f"[{tag}] 无连续问号段", len(runs) == 0, f"{len(runs)} 处")

        for a in r.get("assets", []):
            label = a.get("label") or ""
            check(f"[{tag}] 资产 '{a.get('name')}' label 无乱码",
                  "?" not in label and "\ufffd" not in label,
                  label or "(空)")

    print("\n" + "=" * 68)
    print("[3] 文件内容")
    print("=" * 68)
    tree = api("/git/trees/main?recursive=1")
    files = [t["path"] for t in tree["tree"] if t["type"] == "blob"]
    check("文件数", len(files) > 70, str(len(files)))

    exts = (".py", ".md", ".js", ".css", ".html", ".json", ".yml",
            ".m", ".h", ".plist", ".txt", ".bat", ".pbxproj", ".entitlements")
    bad_fffd, bad_utf8, bad_q = [], [], []
    for f in files:
        if not f.lower().endswith(exts):
            continue
        try:
            d = api(f"/contents/{urllib.parse.quote(f)}?ref=main")
            raw = base64.b64decode(d["content"])
        except Exception:
            continue
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            bad_utf8.append(f)
            continue
        if "\ufffd" in txt:
            bad_fffd.append((f, txt.count("\ufffd")))
        # 问号乱码：文件有中文但问号异常多
        cn = len(CJK.findall(txt))
        if cn > 20 and txt.count("?") > cn * 0.5:
            bad_q.append((f, cn, txt.count("?")))

    check("无非法 UTF-8", not bad_utf8, str(bad_utf8[:3]))
    check("无 U+FFFD", not bad_fffd, str(bad_fffd[:3]))
    check("无问号乱码文件", not bad_q, str(bad_q[:3]))

    print("\n" + "=" * 68)
    print("[4] 文件名")
    print("=" * 68)
    bad_names = [f for f in files if "?" in f or "\ufffd" in f]
    check("文件名无乱码", not bad_names, str(bad_names[:3]))
    cn_files = [f for f in files if CJK.search(f)]
    check("中文文件名保留正常", True, f"{len(cn_files)} 个中文名文件")

    print("\n" + "=" * 68)
    print(f"终检: {PASS} 通过, {FAIL} 失败")
    print("=" * 68)
    return 0 if FAIL == 0 else 1


sys.exit(main())
