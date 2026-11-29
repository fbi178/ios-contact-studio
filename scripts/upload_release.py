# -*- coding: utf-8 -*-
"""上传 Release 资产"""
import base64
import json
import os
import subprocess
import sys
import urllib.request

REPO = "fbi178/ios-contact-studio"
REL_ID = sys.argv[1] if len(sys.argv) > 1 else "461647151"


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


def upload(auth: str, path: str, name: str, label: str):
    size = os.path.getsize(path)
    print(f"上传 {name} ({size/1048576:.2f} MB) ...")
    url = (f"https://uploads.github.com/repos/{REPO}/releases/{REL_ID}/assets"
           f"?name={urllib.parse.quote(name)}&label={urllib.parse.quote(label)}")
    with open(path, "rb") as f:
        data = f.read()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Basic {auth}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/octet-stream",
        "Content-Length": str(size),
        "User-Agent": "upload-script",
    })
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read().decode())
        print(f"  OK -> {d.get('browser_download_url')}")
        return d


def main():
    import urllib.parse  # noqa
    user, token = get_token()
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()

    items = [
        (r"D:\AI\ios通讯录工具\dist-ios\ContactStudioAgent.ipa",
         "ContactStudioAgent.ipa", "iOS 安装包"),
        (r"D:\AI\ios通讯录工具\dist-ios\ContactStudioAgent.tipa",
         "ContactStudioAgent.tipa", "TrollStore 安装包（同内容）"),
        (r"D:\AI\ios通讯录工具\desktop\dist\iOS通讯录工坊-1.0.0-x64.exe",
         "iOS-Contact-Studio-1.0.0-x64.exe", "PC 安装包"),
    ]
    for path, name, label in items:
        if not os.path.exists(path):
            print(f"  跳过（不存在）: {path}")
            continue
        try:
            upload(auth, path, name, label)
        except Exception as e:
            print(f"  失败: {type(e).__name__} {e}")


main()
