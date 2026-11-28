# -*- coding: utf-8 -*-
"""
push_files.py —— 通过 GitHub Contents API 推送文件
==================================================
git push 在本机网络下不稳定（Connection reset），
用 API 逐个更新文件更可靠。

用法: python scripts/push_files.py [文件...]
     不带参数则推送仓库内所有已跟踪的源文件
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "fbi178/ios-contact-studio"
BRANCH = "main"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 需要同步到远端的路径（相对仓库根）
TARGETS = [
    ".github/workflows/build-agent.yml",
    ".gitignore",
    ".gitattributes",
    "README.md",
    "backend/app/__init__.py",
    "backend/app/abdb.py",
    "backend/app/compat.py",
    "backend/app/device.py",
    "backend/app/generator.py",
    "backend/app/segment_sampler.py",
    "backend/app/server.py",
    "backend/app/store.py",
    "backend/app/vcard.py",
    "backend/requirements.txt",
    "backend/run.py",
    "backend/web/app.js",
    "backend/web/index.html",
    "backend/web/style.css",
    "desktop/.npmrc",
    "desktop/main.js",
    "desktop/package.json",
    "desktop/preload.js",
    "ios-agent/ContactStudioAgent.xcodeproj/project.pbxproj",
    "ios-agent/ContactStudioAgent.xcodeproj/xcshareddata/xcschemes/ContactStudioAgent.xcscheme",
    "ios-agent/Sources/AppDelegate.h",
    "ios-agent/Sources/AppDelegate.m",
    "ios-agent/Sources/CSAddressBook.h",
    "ios-agent/Sources/CSAddressBook.m",
    "ios-agent/Sources/CSHTTPServer.h",
    "ios-agent/Sources/CSHTTPServer.m",
    "ios-agent/Sources/CSStatusViewController.h",
    "ios-agent/Sources/CSStatusViewController.m",
    "ios-agent/Sources/Info.plist",
    "ios-agent/Sources/agent.entitlements",
    "ios-agent/Sources/main.m",
    "run-dev.bat",
    "scripts/build_runtime.py",
    "scripts/_verify_runtime.py",
    "docs/preview.png",
]


def get_token() -> tuple[str, str]:
    """从 git credential helper 取账号与 token。"""
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, cwd=ROOT,
    )
    user = pwd = None
    for line in (p.stdout or "").splitlines():
        if line.startswith("username="):
            user = line.split("=", 1)[1]
        elif line.startswith("password="):
            pwd = line.split("=", 1)[1]
    if not user or not pwd:
        raise SystemExit("无法从 git credential 获取 token")
    return user, pwd


class GH:
    def __init__(self, user: str, token: str):
        self.auth = base64.b64encode(f"{user}:{token}".encode()).decode()

    def call(self, method: str, path: str, body: dict | None = None):
        url = f"https://api.github.com/repos/{REPO}{path}"
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Basic {self.auth}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "push-files-script",
            "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode() or "{}")

    def get_sha(self, path: str) -> str | None:
        try:
            return self.call("GET", f"/contents/{path}?ref={BRANCH}").get("sha")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def put(self, path: str, content: bytes, message: str) -> str:
        sha = self.get_sha(path)
        body = {
            "message": message,
            "content": base64.b64encode(content).decode(),
            "branch": BRANCH,
        }
        if sha:
            body["sha"] = sha
        r = self.call("PUT", f"/contents/{path}", body)
        return r.get("commit", {}).get("sha", "")


def main() -> int:
    user, token = get_token()
    gh = GH(user, token)
    targets = sys.argv[1:] or TARGETS

    ok = fail = skip = 0
    for rel in targets:
        src = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(src):
            print(f"  SKIP  {rel} (本地不存在)")
            skip += 1
            continue
        with open(src, "rb") as f:
            content = f.read()
        try:
            sha = gh.put(rel, content, f"sync: {rel}")
            print(f"  OK    {rel}  ({len(content)} B) -> {sha[:8]}")
            ok += 1
        except Exception as e:
            print(f"  FAIL  {rel}: {type(e).__name__} {e}")
            fail += 1

    print(f"\n完成: 成功 {ok}, 失败 {fail}, 跳过 {skip}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
