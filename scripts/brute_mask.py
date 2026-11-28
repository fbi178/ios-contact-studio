# -*- coding: utf-8 -*-
"""
brute_mask.py —— 强制各掩码，找出能解码的
=======================================
如果某个掩码能解，说明数据编码是对的，只是罚分选错了掩码。
如果全部掩码都不能解，说明数据编码/交错有 bug。
"""
import os
import sys
import tempfile

sys.path.insert(0, r"D:\AI\ios通讯录工具")
import backend.app.qrgen as q  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from pyzbar.pyzbar import decode  # noqa: E402

OUT = os.path.join(tempfile.gettempdir(), "qrbrute")
os.makedirs(OUT, exist_ok=True)

TARGET = ("https://down.wegoapi.ccwu.cc/"
          "%E9%80%9A%E8%AE%AF%E5%BD%95%E5%B7%A5%E5%9D%8A-1.0.0.ipa")


def build(text, ec, mask_forced=None):
    """复刻 make_qr，但可强制掩码。"""
    data = text.encode("utf-8")
    ver = q._pick_version(len(data), ec)
    size = 17 + 4 * ver
    mod, res = q._new_matrix(size)
    q._place_finder(mod, res, 0, 0)
    q._place_finder(mod, res, 0, size - 7)
    q._place_finder(mod, res, size - 7, 0)
    q._place_alignment(mod, res, q._alignment_positions(ver))
    q._place_timing(mod, res)
    q._place_dark_module(mod, res)
    q._place_version(mod, ver)
    q._reserve_format(mod, res)
    codewords = q._encode_data(data, ver, ec)
    q._place_data(mod, res, codewords)

    best = None
    best_score = None
    best_mask = 0
    masks = [mask_forced] if mask_forced is not None else range(8)
    for mask in masks:
        cand = q._apply_mask(mod, res, mask)
        q._place_format(cand, ec, mask)
        s = q._penalty(cand)
        if best_score is None or s < best_score:
            best_score, best, best_mask = s, cand, mask
    return q.QRMatrix(size=size, modules=best, version=ver, ec=ec,
                      mask=best_mask, text=text)


def save(qr, path, scale=8):
    quiet = 4
    total = (qr.size + quiet * 2) * scale
    img = Image.new("L", (total, total), 255)
    d = ImageDraw.Draw(img)
    for r in range(qr.size):
        for c in range(qr.size):
            if qr.modules[r][c]:
                x = (quiet + c) * scale
                y = (quiet + r) * scale
                d.rectangle([x, y, x + scale - 1, y + scale - 1], fill=0)
    img.save(path)


def dec(p):
    r = decode(Image.open(p))
    return r[0].data.decode("utf-8") if r else None


def main():
    print("=" * 68)
    for ec in ("H", "Q", "M", "L"):
        qr0 = build(TARGET, ec)
        print(f"\n--- ec={ec} version={qr0.version} size={qr0.size} "
              f"自动选掩码={qr0.mask}")
        good_masks = []
        for mask in range(8):
            qr = build(TARGET, ec, mask_forced=mask)
            p = os.path.join(OUT, f"m_{ec}_{mask}.png")
            save(qr, p)
            got = dec(p)
            ok = (got == TARGET)
            if ok:
                good_masks.append(mask)
            # 检查容量是否刚好填满（填充空间不足）
            data = TARGET.encode("utf-8")
            ver = qr.version
            total_data, groups, ecpb = q._VERSION_TABLE[ver][ec]
            cc = q._char_count_bits(ver)
            used = 4 + cc + len(data) * 8
            slack = total_data * 8 - used
            print(f"   mask={mask}: {'✓' if ok else '✗'}   剩余位={slack}")
        print(f"   可解码掩码: {good_masks}")


main()
