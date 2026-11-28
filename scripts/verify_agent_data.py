# -*- coding: utf-8 -*-
"""
verify_agent_data.py —— 验证打包进 App 的数据完整性
================================================
ObjC 端的采样逻辑我无法直接执行，但可以用同一份数据
跑 Python 参考实现，确认：
  1. 两个 JSON 都能解析
  2. AST 能采样出有效号码
  3. 姓名/邮箱/公司能生成且唯一
"""
import json
import sys
import zipfile
import random

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}  {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {detail}")


def main():
    tipa = r"D:\AI\ios通讯录工具\dist-ios\ContactStudioAgent.tipa"
    z = zipfile.ZipFile(tipa)
    names = z.namelist()

    print("=" * 64)
    print("[1] 数据文件已打包")
    print("=" * 64)
    seg_path = "Payload/ContactStudioAgent.app/segments.json"
    nm_path = "Payload/ContactStudioAgent.app/names.json"
    check("segments.json 在包内", seg_path in names)
    check("names.json 在包内", nm_path in names)

    seg = json.loads(z.read(seg_path).decode("utf-8"))
    nm = json.loads(z.read(nm_path).decode("utf-8"))

    print("\n" + "=" * 64)
    print("[2] 号段库")
    print("=" * 64)
    check("国家数 244", seg["n"] == 244, f"{seg['n']}")
    check("含 AST 节点", all("a" in v for v in seg["seg"].values()))
    check("版本号存在", seg.get("v") == 2, str(seg.get("v")))

    print("\n" + "=" * 64)
    print("[3] 姓名库")
    print("=" * 64)
    pools = nm["pools"]
    nlang = len(pools)
    ng = sum(len(p["g"]) for p in pools.values())
    nf = sum(len(p["f"]) for p in pools.values())
    check("语种 >= 45", nlang >= 45, f"{nlang} 种")
    check("姓名总数 > 1200", ng + nf > 1200, f"名 {ng} + 姓 {nf}")
    ec = nm["email"]
    cc = nm["company"]
    combo_e = len(ec["g"]) * len(ec["f"])
    # 公司名有 5 种结构，按加权估算不同组合数
    nb, ni = len(cc["brand"]), len(cc["industry"])
    ns = len(cc.get("suffix", []))
    np_ = len(cc.get("place", []))
    combo_c = (nb * ni * 40 + nb * ni * ns * 20 + nb * ns * 15
               + np_ * nb * ni * 15 + nb * np_ * 10) // 100
    check("邮箱组合 > 5 万", combo_e > 50000, f"{combo_e:,}")
    check("公司组合 > 5 万", combo_c > 50000, f"{combo_c:,}")
    check("公司含地名构件", np_ > 0, f"{np_} 个")
    check("地区语种映射 244", len(nm["regionLang"]) == 244,
          str(len(nm["regionLang"])))
    check("职位 >= 30", len(nm["titles"]) >= 30, f"{len(nm['titles'])} 个")

    print("\n" + "=" * 64)
    print("[4] 用包内数据实测生成")
    print("=" * 64)
    sys.path.insert(0, r"D:\AI\ios通讯录工具\scripts")
    from ast_sampler import sample_many
    import phonenumbers

    # 抽 20 国 × 5 条
    regions = sorted(seg["seg"].keys())[::12][:20]
    rng = random.Random(42)
    total = ok = 0
    for r in regions:
        info = seg["seg"][r]
        for s in sample_many(info["a"], 5, seed=rng.randint(0, 99999)):
            total += 1
            try:
                n = phonenumbers.parse(f"+{info['cc']}{s}", None)
                if phonenumbers.is_valid_number(n):
                    ok += 1
            except Exception:
                pass
    check(f"{len(regions)} 国 {total} 条号码有效", ok == total,
          f"{ok}/{total}")

    # 姓名/邮箱/公司
    def gen_name(region):
        lang = nm["regionLang"].get(region, "en")
        pool = pools.get(lang) or pools["en"]
        g = rng.choice(pool["g"])
        f = rng.choice(pool["f"])
        return g, f

    def gen_email():
        g = rng.choice(ec["g"])
        f = rng.choice(ec["f"])
        sep = rng.choice([".", "_", ""])
        base = g + sep + f
        if rng.random() < 0.6:
            base += str(rng.randint(1, 9999))
        return base + "@" + rng.choice(ec["domains"])

    def gen_company():
        b = rng.choice(cc["brand"])
        i = rng.choice(cc["industry"])
        s = rng.choice(cc.get("suffix", ["Inc."]))
        p = rng.choice(cc.get("place", ["North"]))
        r = rng.randint(0, 99)
        if r < 40:
            return f"{b} {i}"
        if r < 60:
            return f"{b} {i} {s}"
        if r < 75:
            return f"{b} {s}"
        if r < 90:
            return f"{p} {b} {i}"
        return f"{b} {p}"

    emails = set()
    companies = set()
    people = set()
    for _ in range(3000):
        emails.add(gen_email())
        companies.add(gen_company())
        r = rng.choice(list(nm["regionLang"].keys()))
        g, f = gen_name(r)
        people.add((g, f))

    check("邮箱唯一性 > 95%", len(emails) / 3000 > 0.95,
          f"{len(emails)}/3000")
    check("公司唯一性 > 80%", len(companies) / 3000 > 0.80,
          f"{len(companies)}/3000")
    check("姓名组合 > 2000", len(people) > 2000, f"{len(people)}")

    # 邮箱格式
    import re
    pat = re.compile(r"^[a-z]+\.[a-z]+@|\b[a-z]+_[a-z]+@|^[a-z]+[a-z]+@")
    sample_emails = list(emails)[:8]
    print("     邮箱样例:", sample_emails[:4])
    print("     公司样例:", list(companies)[:4])

    print("\n" + "=" * 64)
    print(f"验收: {PASS} 通过, {FAIL} 失败")
    print("=" * 64)
    return 0 if FAIL == 0 else 1


sys.exit(main())
