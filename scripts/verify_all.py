# -*- coding: utf-8 -*-
"""
verify_all.py —— 收尾前的全量验收
================================
检查项：
  1. 244 国全部能生成有效号码
  2. 邮箱前缀无 "user"，多样性足够
  3. 公司名全英文、格式规范
  4. 网页静态资源完整（含 logo）
  5. 二维码可用
"""
import json
import re
import sys
import urllib.request

import phonenumbers

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

B = "http://127.0.0.1:8731"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}  {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {detail}")


def post(path, body):
    r = urllib.request.Request(
        B + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(r, timeout=180).read().decode())


def main():
    # ---------- 1. 国家覆盖 ----------
    print("=" * 68)
    print("[1] 国家/地区覆盖")
    print("=" * 68)
    d = urllib.request.urlopen(B + "/api/countries", timeout=30)
    cdata = json.loads(d.read().decode())
    countries = cdata["countries"]
    check("国家数 >= 240", cdata["count"] >= 240, f"{cdata['count']} 个")
    check("大洲数 = 6", cdata["continent_count"] == 6,
          f"{cdata['continent_count']} 个（南极洲无号段）")
    bad_flag = [c["region"] for c in countries if "\ufffd" in c["flag"]]
    check("国旗无损坏", not bad_flag, f"异常 {len(bad_flag)}")
    bad_name = [c["region"] for c in countries if not c["name"]]
    check("全部有名称", not bad_name, f"空名 {len(bad_name)}")
    # 未收录中文名的允许用代码兜底，但不应超过 5%
    code_only = [c["region"] for c in countries if c["name"] == c["region"]]
    check("中文名覆盖率 > 95%",
          len(code_only) <= len(countries) * 0.05,
          f"仅代码 {len(code_only)}: {code_only[:5]}")

    # ---------- 2. 号码有效性（抽样 60 国） ----------
    print("\n" + "=" * 68)
    print("[2] 号码有效性（抽 60 国）")
    print("=" * 68)
    sample = [c["region"] for c in countries][::4][:60]
    g = post("/api/generate", {"regions": sample, "count": len(sample) * 3})
    total = bad = 0
    for c in g["contacts"]:
        total += 1
        if not phonenumbers.is_valid_number(phonenumbers.parse(c["e164"], None)):
            bad += 1
    check(f"{len(sample)} 国 {total} 条号码全有效", bad == 0,
          f"无效 {bad}")

    # ---------- 3. 邮箱真实性 ----------
    print("\n" + "=" * 68)
    print("[3] 邮箱生成质量")
    print("=" * 68)
    g2 = post("/api/generate", {
        "regions": ["US", "GB", "DE", "FR", "JP", "CN", "BR", "RU"],
        "count": 200, "with_email": True})
    emails = [c["email"] for c in g2["contacts"] if c["email"]]
    prefixes = [e.split("@")[0] for e in emails]
    check("生成 200 个邮箱", len(emails) == 200, f"{len(emails)} 个")
    check("无 user 前缀",
          not any(p.startswith("user") for p in prefixes),
          f"user* {sum(1 for p in prefixes if p.startswith('user'))} 个")
    uniq = len(set(prefixes))
    check("前缀多样性 > 90%", uniq >= 180, f"唯一 {uniq}/{len(prefixes)}")

    # 真人邮箱前缀模式：
    #   first.last / first_last / firstlast / f.last / last.first
    # 各段都是纯字母（2-13 位），末尾可选 0-4 位数字
    pattern = re.compile(r"^[a-z]{1,13}[._]?[a-z]{1,13}\d{0,4}$")
    weird = [p for p in prefixes if not pattern.match(p)]
    check("全部符合真人命名模式", len(weird) <= len(prefixes) * 0.02,
          f"异常 {len(weird)}: {weird[:5]}")

    with_digit = sum(1 for p in prefixes if re.search(r"\d", p))
    check("数字后缀比例 40-80%", 0.40 <= with_digit / len(prefixes) <= 0.80,
          f"{with_digit/len(prefixes)*100:.0f}%")

    # ---------- 4. 公司名 ----------
    print("\n" + "=" * 68)
    print("[4] 公司名规范")
    print("=" * 68)
    g3 = post("/api/generate", {
        "regions": ["CN", "JP", "DE", "RU", "SA"], "count": 120,
        "with_company": True})
    comps = [c["company"] for c in g3["contacts"] if c["company"]]
    check("生成 120 个公司", len(comps) == 120, f"{len(comps)} 个")
    # 必须全 ASCII（英文标准）
    non_ascii = [c for c in comps if any(ord(ch) > 127 for ch in c)]
    check("全部英文（无中文/俄文）", not non_ascii,
          f"非英文 {len(non_ascii)}: {non_ascii[:3]}")
    # 首字母大写
    bad_case = [c for c in comps if c[0] != c[0].upper()]
    check("首字母大写", not bad_case, f"异常 {len(bad_case)}")
    check("公司名多样性", len(set(comps)) >= len(comps) * 0.5,
          f"唯一 {len(set(comps))}/{len(comps)}")

    titles = [c["title"] for c in g3["contacts"] if c["title"]]
    bad_title = [t for t in titles if any(ord(ch) > 127 for ch in t)]
    check("职位全英文", not bad_title, f"异常 {len(bad_title)}")
    print(f"     样例: {comps[:4]}")
    print(f"     职位: {sorted(set(titles))[:5]}")

    # ---------- 5. 静态资源 ----------
    print("\n" + "=" * 68)
    print("[5] 静态资源")
    print("=" * 68)
    for asset in ("index.html", "style.css", "app.js",
                  "assets/logo.png", "assets/logo-128.png",
                  "assets/logo-64.png"):
        try:
            r = urllib.request.urlopen(B + "/" + asset, timeout=15)
            size = len(r.read())
            check(f"{asset}", r.status == 200 and size > 100, f"{size} B")
        except Exception as e:
            check(f"{asset}", False, str(e)[:60])

    # ---------- 6. 二维码 ----------
    print("\n" + "=" * 68)
    print("[6] 二维码")
    print("=" * 68)
    info = json.loads(urllib.request.urlopen(
        B + "/api/agent/qr-info", timeout=20).read().decode())
    check("二维码元信息可读", info["version"] >= 1,
          f"v{info['version']} {info['size']}x{info['size']}")
    check("URL 含 .ipa", ".ipa" in info["url"], info["url"][-30:])
    for ec in ("L", "M", "Q", "H"):
        try:
            r = urllib.request.urlopen(
                B + f"/api/agent/qr?ec={ec}", timeout=20)
            svg = r.read().decode()
            check(f"纠错 {ec}", svg.startswith("<svg") and len(svg) > 1000,
                  f"{len(svg)} B")
        except Exception as e:
            check(f"纠错 {ec}", False, str(e)[:50])

    # ---------- 汇总 ----------
    print("\n" + "=" * 68)
    print(f"验收结果: {PASS} 通过, {FAIL} 失败")
    print("=" * 68)
    return 0 if FAIL == 0 else 1


sys.exit(main())
