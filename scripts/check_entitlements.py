# -*- coding: utf-8 -*-
"""解析 Mach-O 里的 code signature，读出 entitlements"""
import plistlib
import struct
import sys
import zipfile


def load_binary(path_or_zip: str, member: str | None = None) -> bytes:
    if member:
        with zipfile.ZipFile(path_or_zip) as z:
            return z.read(member)
    with open(path_or_zip, "rb") as f:
        return f.read()


def find_signature(blob: bytes):
    """遍历 load commands 找 LC_CODE_SIGNATURE (0x1d)。"""
    # arm64 是 little-endian：0xFEEDFACF 在文件里读作 0xCFFAEDFE
    le = struct.unpack("<I", blob[:4])[0]
    be = struct.unpack(">I", blob[:4])[0]
    if le == 0xFEEDFACF:
        endian = "<"
    elif be == 0xFEEDFACF:
        endian = ">"
    else:
        raise SystemExit(f"不是 64 位 Mach-O: le=0x{le:08x} be=0x{be:08x}")
    print(f"  Mach-O 64-bit, endian={'little' if endian == '<' else 'big'}")

    ncmds, sizeofcmds = struct.unpack(f"{endian}II", blob[16:24])
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack(f"{endian}II", blob[off:off + 8])
        if cmd == 0x1D:
            dataoff, datasize = struct.unpack(f"{endian}II", blob[off + 8:off + 16])
            return dataoff, datasize
        off += cmdsize
    return None


def parse_superblob(sig: bytes):
    magic, length, count = struct.unpack(">III", sig[:12])
    if magic != 0xFADE0CC0:
        raise SystemExit(f"不是 code signature SuperBlob: 0x{magic:08x}")
    entries = []
    for i in range(count):
        typ, boff = struct.unpack(">II", sig[12 + i * 8: 20 + i * 8])
        entries.append((typ, boff))
    return entries


def main():
    tipa = r"D:\AI\ios通讯录工具\dist-ios\ContactStudioAgent.tipa"
    member = "Payload/ContactStudioAgent.app/ContactStudioAgent"
    blob = load_binary(tipa, member)
    print(f"二进制: {len(blob)} B")

    sig = find_signature(blob)
    if not sig:
        print("未找到 LC_CODE_SIGNATURE —— 签名未写入")
        return 1
    dataoff, datasize = sig
    print(f"LC_CODE_SIGNATURE: offset={dataoff} size={datasize}")

    entries = parse_superblob(blob[dataoff:dataoff + datasize])
    names = {
        0x00000: "CodeDirectory",
        0x00001: "Info.plist slot",
        0x00002: "Requirements",
        0x00003: "ResourceDirectory",
        0x00005: "Entitlements",
        0x00007: "Entitlements DER",
    }
    print("签名槽位:")
    for typ, boff in entries:
        print(f"  0x{typ:05x} {names.get(typ, '?'):22} @ {boff}")

    ent = [boff for typ, boff in entries if typ == 0x5]
    if not ent:
        print("\n没有 Entitlements 槽位 —— ldid 注入可能没生效")
        return 2

    boff = ent[0]
    magic, length = struct.unpack(">II", blob[dataoff + boff: dataoff + boff + 8])
    payload = blob[dataoff + boff + 8: dataoff + boff + length]
    ents = plistlib.loads(payload)
    print("\n=== Entitlements ===")
    for k in sorted(ents):
        v = ents[k]
        if isinstance(v, list):
            print(f"  {k}:")
            for x in v:
                print(f"      - {x}")
        else:
            print(f"  {k}: {v}")

    need = ["platform-application", "get-task-allow", "com.apple.private.tcc.allow"]
    print("\n=== 关键权限核对 ===")
    ok = True
    for n in need:
        hit = n in ents
        print(f"  {n}: {'✓' if hit else '✗'}")
        ok = ok and hit
    return 0 if ok else 3


sys.exit(main())
