# -*- coding: utf-8 -*-
"""
push_all.py —— 一次性推送全仓库更新到 GitHub
==========================================
用 Contents API 逐文件上传（git push 在网络波动时不稳定）。

每个文件提交时带上语义化 message，便于追溯。
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

REPO = "fbi178/ios-contact-studio"
BRANCH = "main"
ROOT = r"D:\AI\ios通讯录工具"

sys.path.insert(0, os.path.join(ROOT, "scripts"))


def _collect_targets() -> list[str]:
    """收集需要推送的文件（按目录遍历，排除构建产物）。"""
    skip_dirs = {"node_modules", ".git", "dist", "runtime", "__pycache__",
                 "build", "_crash", "_tmp_bk", "data", "dist-ios"}
    skip_exts = (".pyc", ".bak", ".zip", ".exe", ".log")
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fn in filenames:
            if fn.endswith(skip_exts):
                continue
            if fn.startswith("_") and fn.endswith((".py", ".json", ".log")):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            # 只推源码、配置、文档
            if (rel.startswith(("backend/", "desktop/", "ios-agent/",
                                "scripts/", "docs/", ".github/"))
                    or rel in ("README.md", "logo.png", "run-dev.bat",
                               ".gitignore", ".gitattributes")):
                out.append(rel)
    return sorted(out)


TARGETS = _collect_targets()
DOCS: list[str] = []

# 按模块分组，生成有意义的提交信息
GROUPS = {
    "backend/app/countries.py": "feat(countries): 全球 244 国元数据，国旗由 ISO 码计算",
    "backend/app/qrgen.py": "feat(qrgen): 零依赖 QR 生成器，含 AST 采样与掩码自检",
    "backend/app/segment_sampler.py": "refactor: 移除废弃 COUNTRY_META（含损坏国旗），转由 countries.py 提供",
    "backend/app/generator.py": "feat(generator): 邮箱前缀真实化 + 公司名英文标准 + 49 语种姓名池",
    "backend/app/server.py": "feat(server): 备份改 Agent 优先 / utf8 charset / 二维码接口",
    "backend/app/store.py": "fix(dedupe): 号码为主判据，姓名相同号码不同不再丢弃",
    "backend/app/device.py": "fix(device): MobileBackup2 超时降到 45s",
    "backend/web/index.html": "feat(web): 大洲分组 / logo / 二维码区块 / 文案更新",
    "backend/web/style.css": "feat(web): 大洲标签与国旗徽章样式",
    "backend/web/app.js": "feat(web): 七大洲筛选 / 徽章渲染 / 备份进度显示",
    "desktop/package.json": "feat(desktop): 应用图标",
    "ios-agent/Sources/CSSegmentDB.m": "feat(agent): 内置 244 国号段 AST 采样器",
    "ios-agent/Sources/CSContactGenerator.m": "feat(agent): 设备端离线生成姓名/邮箱/公司",
    "ios-agent/Sources/CSGenerateViewController.m": "feat(agent): 设备端生成界面",
    "ios-agent/Resources/segments.json": "data: 号段 AST（244 国，167KB）",
    "ios-agent/Resources/names.json": "data: 姓名邮箱公司池（49 语种，27KB）",
    "ios-agent/ContactStudioAgent.xcodeproj/project.pbxproj": "build: 加入生成器与资源文件",
    "README.md": "docs: 更新架构与实测数据",
}


def get_token() -> tuple[str, str]:
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, cwd=ROOT)
    user = pwd = None
    for line in (p.stdout or "").splitlines():
        if line.startswith("username="):
            user = line.split("=", 1)[1]
        elif line.startswith("password="):
            pwd = line.split("=", 1)[1]
    if not user or not pwd:
        raise SystemExit("无法获取 GitHub 凭据")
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
            "User-Agent": "push-all",
            "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "{}")

    def get_sha(self, path: str) -> str | None:
        try:
            return self.call("GET", f"/contents/{path}?ref={BRANCH}").get("sha")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def put(self, path: str, content: bytes, message: str) -> bool:
        sha = self.get_sha(path)
        body = {
            "message": message,
            "content": base64.b64encode(content).decode(),
            "branch": BRANCH,
        }
        if sha:
            body["sha"] = sha
        try:
            self.call("PUT", f"/contents/{path}", body)
            return True
        except Exception as e:
            print(f"    FAIL {path}: {type(e).__name__} {str(e)[:80]}")
            return False


def main() -> int:
    user, token = get_token()
    gh = GH(user, token)

    all_files = TARGETS + DOCS
    ok = fail = 0
    failed = []

    print(f"推送 {len(all_files)} 个文件到 {REPO}\n")
    for i, rel in enumerate(all_files, 1):
        src = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(src):
            continue
        with open(src, "rb") as f:
            content = f.read()
        msg = GROUPS.get(rel, f"chore: 同步 {rel}")
        if gh.put(rel, content, msg):
            ok += 1
            print(f"  [{i:>2}/{len(all_files)}] OK  {rel}  ({len(content)} B)")
        else:
            fail += 1
            failed.append(rel)

    print(f"\n成功 {ok}, 失败 {fail}")
    if failed:
        print("失败列表:")
        for f in failed:
            print("  ", f)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
