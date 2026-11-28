# -*- coding: utf-8 -*-
"""
verify_repo.py —— 校验 GitHub 仓库内容：乱码、文件完整性
=======================================================
逐文件下载并检查：
  1. 能否按 UTF-8 解码
  2. 是否含 U+FFFD 替换字符
  3. 关键内容是否为新版（大洲、生成器、AST 等）
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

REPO = "fbi178/ios-contact-studio"
TEXT_EXTS = (".py", ".md", ".js", ".css", ".html", ".json", ".yml",
             ".m", ".h", ".plist", ".txt", ".bat", ".entitlements",
             ".pbxproj", ".xcscheme")
PASS = FAIL = 0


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
                     "User-Agent": "verify-repo"})
        return json.loads(urllib.request.urlopen(req, timeout=120).read().decode())

    tree = api("/git/trees/main?recursive=1")
    files = [t["path"] for t in tree["tree"] if t["type"] == "blob"]

    print("=" * 66)
    print(f"[1] 仓库文件扫描（{len(files)} 个）")
    print("=" * 66)

    bad_fffd = []
    bad_utf8 = []
    contents = {}

    for f in files:
        if not f.lower().endswith(TEXT_EXTS):
            continue
        try:
            d = api(f"/contents/{urllib.parse.quote(f)}?ref=main")
            raw = base64.b64decode(d["content"])
        except Exception as e:
            print(f"  读取失败 {f}: {type(e).__name__}")
            continue
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            bad_utf8.append(f)
            continue
        n = txt.count("\ufffd")
        if n:
            bad_fffd.append((f, n))
        contents[f] = txt

    check("无非法 UTF-8 文件", not bad_utf8, str(bad_utf8[:3]))
    check("无 U+FFFD 乱码字符", not bad_fffd, str(bad_fffd[:3]))

    print("\n" + "=" * 66)
    print("[2] 关键内容版本确认")
    print("=" * 66)

    # 废弃代码已移除
    ss = contents.get("backend/app/segment_sampler.py", "")
    check("segment_sampler 已无 COUNTRY_META",
          "COUNTRY_META" not in ss, "已迁移到 countries.py")
    check("segment_sampler 保留 RegexSampler",
          "class RegexSampler" in ss)

    # countries.py 存在且完整
    co = contents.get("backend/app/countries.py", "")
    check("countries.py 存在", bool(co), f"{len(co)} B")
    check("含七大洲定义", co.count('"AS"') > 0 and "CONTINENTS" in co)
    check("国旗由代码计算", "0x1F1E6" in co or "0x1f1e6" in co.lower())
    check("无硬编码 emoji 国旗", "🇩🇪" not in co)

    # 去重逻辑
    st = contents.get("backend/app/store.py", "")
    check("去重已改号码为主判据",
          "dup_name_and_phone" in st and "kept_same_name_only" in st)
    check("旧姓名判据已移除", "dup_name_device" not in st)

    # generator
    ge = contents.get("backend/app/generator.py", "")
    check("generator 无 user 前缀模板", 'or "user"' not in ge)
    check("generator 含公司生成", "_make_company" in ge)
    check("generator 含 49 语种池", "NAME_POOLS.update" in ge)

    # server
    se = contents.get("backend/app/server.py", "")
    check("server 备份 Agent 优先", "_agent_export" in se)
    check("server 有 utf8 中间件", "force_utf8_charset" in se)
    check("server 有二维码接口", "/api/agent/qr" in se)
    check("server 已无 COUNTRY_META import",
          "from .segment_sampler import COUNTRY_META" not in se)

    # iOS Agent 新文件
    for f in ("ios-agent/Sources/CSSegmentDB.m",
              "ios-agent/Sources/CSContactGenerator.m",
              "ios-agent/Sources/CSGenerateViewController.m"):
        check(f"{f.split('/')[-1]} 已上传", f in contents, 
              f"{len(contents.get(f, ''))} B")

    seg = contents.get("ios-agent/Resources/segments.json", "")
    nm = contents.get("ios-agent/Resources/names.json", "")
    check("segments.json 已上传", len(seg) > 100000, f"{len(seg)/1024:.0f} KB")
    check("names.json 已上传", len(nm) > 20000, f"{len(nm)/1024:.0f} KB")

    if seg:
        d = json.loads(seg)
        check("号段库 244 国", d.get("n") == 244, str(d.get("n")))
    if nm:
        d = json.loads(nm)
        check("姓名库 49 语种", len(d.get("pools", {})) == 49,
              str(len(d.get("pools", {}))))
        check("公司含地名构件", len(d["company"].get("place", [])) > 30,
              str(len(d["company"].get("place", []))))

    # 前端
    js = contents.get("backend/web/app.js", "")
    check("前端有 flagBadge", "flagBadge" in js)
    check("前端有大洲标签", "renderContinentTabs" in js)
    check("前端备份显示耗时", "secs}s" in js or "耗时" in js)

    print("\n" + "=" * 66)
    print(f"仓库验收: {PASS} 通过, {FAIL} 失败")
    print("=" * 66)
    return 0 if FAIL == 0 else 1


sys.exit(main())
