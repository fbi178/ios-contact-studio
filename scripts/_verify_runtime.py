# -*- coding: utf-8 -*-
"""
_verify_runtime.py —— 便携运行时自检
===================================
在 runtime/python.exe 下跑，验证后端所有关键模块可导入、能真正工作。
任何一步失败都会以非 0 退出码返回，让 build_runtime.py 中止。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

ok = []

# 1. 三方依赖
import phonenumbers  # noqa: E402
import pymobiledevice3  # noqa: E402
import fastapi  # noqa: E402
import uvicorn  # noqa: E402
import pydantic  # noqa: E402
ok.append("deps")

# 2. 后端模块
import backend.app.server  # noqa: E402,F401
import backend.app.device  # noqa: E402,F401
from backend.app.generator import ContactGenerator, GenOptions  # noqa: E402
from backend.app import vcard as V  # noqa: E402
from backend.app.abdb import phone_keys  # noqa: E402
ok.append("backend")

# 3. 真实号段生成
g = ContactGenerator(GenOptions(regions=["CN", "US", "JP", "DE"], count=8))
contacts = g.generate()
assert len(contacts) == 8, f"生成数量不对: {len(contacts)}"
for c in contacts:
    n = phonenumbers.parse(c.e164, None)
    assert phonenumbers.is_valid_number(n), f"号码无效: {c.e164}"
ok.append("generate")

# 4. vCard
text = V.contacts_to_vcf(contacts)
parsed = V.parse_vcards(text)
assert len(parsed) == 8, f"vCard 解析数量不对: {len(parsed)}"
ok.append("vcard")

# 5. 去重键
assert "13800138000" in phone_keys("+8613800138000")
assert "13800138000" in phone_keys("013800138000")
ok.append("dedupe")

# 6. pymobiledevice3 关键 API 存在
from pymobiledevice3.services import mobilebackup2 as MB2  # noqa: E402
assert "contacts" in MB2.BACKUP_SELECTIONS, "缺少通讯录备份选择规则"
from pymobiledevice3.services.afc import AfcService  # noqa: E402,F401
from pymobiledevice3.services.house_arrest import HouseArrestService  # noqa: E402,F401
ok.append("pmd3-api")

print("runtime OK: " + ", ".join(ok) + f" | {len(contacts)} contacts")
