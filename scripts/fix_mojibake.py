# -*- coding: utf-8 -*-
"""
fix_mojibake.py —— 修复仓库 description 与 Release 的中文乱码
===========================================================
根因：创建/更新时中文被按 ASCII 编码处理，每个汉字变成 `?`。
     这是单字节编码转换的典型症状，与文件内容无关。

修法：显式 UTF-8 编码请求体 + 正确 Content-Type。
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

REPO = "fbi178/ios-contact-studio"

REPO_DESC = ("iOS 通讯录工坊 — USB 直连 iPhone，批量生成真实号段联系人并写入通讯录。"
             "设备端 App 内置 244 国号段与 49 语种姓名池，可离线生成。")

RELEASE_NAME = "v1.0.0 — 通讯录工坊"

RELEASE_BODY = """## 设备端 App

`ContactStudioAgent.ipa` — iOS 安装包（`.tipa` 同内容，TrollStore 直接装）。

### 安装步骤
1. 下载 `ContactStudioAgent.ipa`
2. 传到 iPhone（微信 / 邮件 / AirDrop）
3. 用 **TrollStore** 打开安装
4. 打开「通讯录工坊」App，保持运行
5. PC 端工具即可通过 USB 调用

### 已注入的 entitlements
- `platform-application` — 平台权限
- `get-task-allow` — 可调试
- `com.apple.private.tcc.allow` — 跳过通讯录授权弹窗
  - kTCCServiceAddressBook / ContactsLimited / ContactsFull

### 技术说明
写入通讯录走 `AddressBook.framework` 公开 API，等价手工点「新建联系人」。

不使用 MobileBackup2 还原方案 —— 那会被 `addressbookd` 内存回写覆盖，
且 `restore` 会破坏 SpringBoard 状态导致触屏失灵。

### v1.2 新增
- 内置 244 国号段（AST 采样，实测有效号率 100%）
- 49 语种姓名池，邮箱组合 7.6 万、公司组合 42 万
- 国家名中英双语显示（中国/CN）
- 一键生成热门 20 国，数量自动均分
- 立体按钮与 App 图标
"""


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
    if not user or not pwd:
        raise SystemExit("无法获取凭据")
    return user, pwd


def call(method, url, auth, body=None):
    """关键：body 必须显式按 UTF-8 编码，Content-Type 带 charset。"""
    data = None
    headers = {
        "Authorization": f"Basic {auth}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "fix-mojibake",
    }
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
        headers["Content-Length"] = str(len(data))
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def main() -> int:
    user, token = get_token()
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()

    # ---------- 1. 仓库 description ----------
    print("=" * 66)
    print("[1] 修复仓库 description")
    print("=" * 66)
    print(f"  新值: {REPO_DESC}")
    r = call("PATCH", f"https://api.github.com/repos/{REPO}", auth,
             {"description": REPO_DESC})
    got = r.get("description") or ""
    ok1 = (got == REPO_DESC)
    print(f"  回读: {got!r}")
    print(f"  {'✓ 一致' if ok1 else '× 不一致，问号数 ' + str(got.count('?'))}")

    # ---------- 2. Release ----------
    print("\n" + "=" * 66)
    print("[2] 修复 Release 标题与正文")
    print("=" * 66)
    rels = call("GET", f"https://api.github.com/repos/{REPO}/releases", auth)
    target = next((x for x in rels if x.get("tag_name") == "v1.0.0"), None)
    if not target:
        print("  × 未找到 v1.0.0")
        return 1

    rel_id = target["id"]
    print(f"  当前 name: {target.get('name')!r}")
    print(f"  当前 body 问号数: {(target.get('body') or '').count('?')}")

    r2 = call("PATCH",
              f"https://api.github.com/repos/{REPO}/releases/{rel_id}", auth,
              {"name": RELEASE_NAME, "body": RELEASE_BODY})
    name2 = r2.get("name") or ""
    body2 = r2.get("body") or ""
    ok2 = (name2 == RELEASE_NAME and body2.count("?") == 0)
    print(f"  新 name: {name2!r}")
    print(f"  新 body 问号数: {body2.count('?')}")
    print(f"  {'✓ 已修复' if ok2 else '× 仍有问题'}")

    # ---------- 3. 最终校验 ----------
    print("\n" + "=" * 66)
    print("[3] 最终校验")
    print("=" * 66)
    repo2 = call("GET", f"https://api.github.com/repos/{REPO}", auth)
    desc2 = repo2.get("description") or ""
    rels2 = call("GET", f"https://api.github.com/repos/{REPO}/releases", auth)
    rel2 = next((x for x in rels2 if x.get("tag_name") == "v1.0.0"), {})

    checks = [
        ("仓库 description 无问号", desc2.count("?") == 0),
        ("仓库 description 含中文", any("\u4e00" <= ch <= "\u9fff" for ch in desc2)),
        ("Release 标题无问号", (rel2.get("name") or "").count("?") == 0),
        ("Release 正文无问号", (rel2.get("body") or "").count("?") == 0),
        ("Release 正文含中文",
         any("\u4e00" <= ch <= "\u9fff" for ch in (rel2.get("body") or ""))),
    ]
    allok = True
    for name, cond in checks:
        print(f"  {'✓' if cond else '×'} {name}")
        allok = allok and cond

    print(f"\n  description: {desc2}")
    print(f"  release name: {rel2.get('name')}")
    print(f"  release body 前 100 字: {(rel2.get('body') or '')[:100]}")
    return 0 if allok else 2


sys.exit(main())
