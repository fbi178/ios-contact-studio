# -*- coding: utf-8 -*-
"""
build_runtime.py —— 构建便携 Python 运行时
==========================================
把 embeddable Python 下载解压到 runtime/，依赖装进 runtime/Lib/site-packages，
让打包出来的 exe 不需要用户自己装 Python。

用法: python scripts/build_runtime.py [--force]
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYVER = "3.12.10"
ZIP = os.path.join(ROOT, f"python-{PYVER}-embed-amd64.zip")
URL = f"https://www.python.org/ftp/python/{PYVER}/python-{PYVER}-embed-amd64.zip"
RUNTIME = os.path.join(ROOT, "runtime")
SITE = os.path.join(RUNTIME, "Lib", "site-packages")
REQ = os.path.join(ROOT, "backend", "requirements.txt")
PY = os.path.join(RUNTIME, "python.exe")

MIRRORS = [
    URL,
    f"https://npmmirror.com/mirrors/python/{PYVER}/python-{PYVER}-embed-amd64.zip",
]

# 精简依赖集：只要后端真正用到的
PACKAGES = [
    "phonenumbers>=9.0.0",
    "pymobiledevice3>=9.16.0",
    "fastapi>=0.110.0",
    "uvicorn>=0.29.0",
    "pydantic>=2.6.0",
]


def log(msg: str) -> None:
    print(msg, flush=True)


def download() -> None:
    if os.path.exists(ZIP) and os.path.getsize(ZIP) > 5_000_000:
        log(f"[1/5] 使用已下载的 {os.path.basename(ZIP)} "
            f"({os.path.getsize(ZIP)/1048576:.1f} MB)")
        return
    last = None
    for url in MIRRORS:
        try:
            log(f"[1/5] 下载 {url}")
            urllib.request.urlretrieve(url, ZIP)
            log(f"      完成 {os.path.getsize(ZIP)/1048576:.1f} MB")
            return
        except Exception as e:
            last = e
            log(f"      失败: {e}")
    raise RuntimeError(f"下载失败: {last}")


def extract(force: bool) -> None:
    if os.path.exists(PY) and not force:
        log(f"[2/5] runtime 已存在，跳过解压")
        return
    log(f"[2/5] 解压到 {RUNTIME}")
    if os.path.isdir(RUNTIME):
        shutil.rmtree(RUNTIME)
    os.makedirs(RUNTIME, exist_ok=True)
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(RUNTIME)


def patch_pth() -> None:
    log("[3/5] 启用 site-packages")
    pths = [f for f in os.listdir(RUNTIME) if f.endswith("._pth")]
    if not pths:
        raise RuntimeError("找不到 ._pth 文件")
    p = os.path.join(RUNTIME, pths[0])
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read().splitlines()
    out: list[str] = ["Lib\\site-packages", "."]
    for l in raw:
        s = l.strip()
        if s.startswith("."):
            continue
        if s.startswith("#import site") or s == "# import site":
            out.append("import site")
        elif s and not s.startswith("#"):
            out.append(l)
    if "import site" not in out:
        out.append("import site")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    log(f"      {pths[0]}: " + " | ".join(out))


def install(force: bool) -> None:
    if os.path.isdir(SITE) and not force:
        probe = subprocess.run([PY, "-c", "import fastapi, phonenumbers, pymobiledevice3"],
                               capture_output=True)
        if probe.returncode == 0:
            log("[4/5] 依赖已就绪，跳过安装")
            return
    os.makedirs(SITE, exist_ok=True)

    log("[4/5] 安装 pip（--target 模式）")
    getpip = os.path.join(RUNTIME, "_get-pip.py")
    if not os.path.exists(getpip):
        urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", getpip)
    run([PY, getpip, "--no-warn-script-location", "--target", SITE, "--no-cache-dir"])

    log("[4/5] 安装后端依赖")
    run([PY, "-m", "pip", "install", "--no-warn-script-location",
         "--disable-pip-version-check", "--no-cache-dir",
         "--target", SITE] + PACKAGES)


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = (p.stdout or "")[-3000:] + (p.stderr or "")[-3000:]
        raise RuntimeError(f"命令失败: {' '.join(cmd)}\n{tail}")
    log("      ok")


def verify() -> None:
    log("[5/5] 自检")
    probe = os.path.join(ROOT, "scripts", "_verify_runtime.py")
    p = subprocess.run([PY, probe], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=ROOT)
    if p.returncode != 0:
        raise RuntimeError("自检失败:\n" + (p.stdout or "") + (p.stderr or ""))
    log("      " + (p.stdout or "").strip())
    total = sum(os.path.getsize(os.path.join(r, f))
                for r, _, fs in os.walk(RUNTIME) for f in fs)
    log("\n完成: " + RUNTIME + "\n总大小 %.1f MB" % (total / 1048576))


def main() -> int:
    force = "--force" in sys.argv
    try:
        download()
        extract(force)
        patch_pth()
        install(force)
        verify()
        return 0
    except Exception as e:
        log(f"\n[错误] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
