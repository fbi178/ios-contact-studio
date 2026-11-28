# -*- coding: utf-8 -*-
"""
qrgen.py —— 零依赖 QR 码生成器
============================
为什么自己写：打包后的 runtime 里没有 qrcode/segno 模块，
再塞一个第三方库会给安装包增重，且 QR 规范本身并不复杂。

实现范围：
* 字节模式（byte mode），UTF-8 输入
* 纠错等级 L / M / Q / H
* 版本 1..40 自动选择（按内容长度与纠错等级）
* 掩码 0..7 全评估，按规范罚分选最优
* Reed-Solomon 纠错（GF(256)，本原多项式 0x11D）

对外只暴露两个函数：
    make_qr(text, ec='M') -> QRMatrix
    to_svg(matrix, ...)  -> str
    to_ascii(matrix)     -> str
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# GF(256) 伽罗华域，本原多项式 x^8+x^4+x^3+x^2+1 = 0x11D
# ---------------------------------------------------------------------------
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    g = [1]
    for i in range(degree):
        # 乘 (x - a^i)
        ng = [0] * (len(g) + 1)
        for j, coef in enumerate(g):
            ng[j] ^= coef
            ng[j + 1] ^= _gf_mul(coef, _EXP[i])
        g = ng
    return g


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    res = [0] * ec_len
    for d in data:
        factor = d ^ res[0]
        res = res[1:] + [0]
        if factor:
            for i, g in enumerate(gen[1:]):
                res[i] ^= _gf_mul(g, factor)
    return res


# ---------------------------------------------------------------------------
# 版本容量表（每块数据码字 / 纠错码字），按 [版本][纠错等级]
# 数据来自 ISO/IEC 18004 标准表，索引 1..40
# ---------------------------------------------------------------------------
EC_LEVELS = {"L": 0, "M": 1, "Q": 2, "H": 3}

# (总数据码字, [每块数据码字...], [每块纠错码字...], 块数)
# 为控制体积，这里用标准表的分组形式：[(块数, 每块数据码字), ...]
_VERSION_TABLE: dict[int, dict[str, tuple[int, list[tuple[int, int]], int]]] = {}


def _build_table():
    """按标准表构造。数据为 (块数, 每块数据码字) 与每块纠错码字数。"""
    # 每个版本的 (ec_codewords_per_block, [(blocks, data_codewords)...])
    t = {
        1: {"L": (7, [(1, 19)]), "M": (10, [(1, 16)]), "Q": (13, [(1, 13)]), "H": (17, [(1, 9)])},
        2: {"L": (10, [(1, 34)]), "M": (16, [(1, 28)]), "Q": (22, [(1, 22)]), "H": (28, [(1, 16)])},
        3: {"L": (15, [(1, 55)]), "M": (26, [(1, 44)]), "Q": (18, [(2, 17)]), "H": (22, [(2, 13)])},
        4: {"L": (20, [(1, 80)]), "M": (18, [(2, 32)]), "Q": (26, [(2, 24)]), "H": (16, [(4, 9)])},
        5: {"L": (26, [(1, 108)]), "M": (24, [(2, 43)]), "Q": (18, [(2, 15), (2, 16)]), "H": (22, [(2, 11), (2, 12)])},
        6: {"L": (18, [(2, 68)]), "M": (16, [(4, 27)]), "Q": (24, [(4, 19)]), "H": (28, [(4, 15)])},
        7: {"L": (20, [(2, 78)]), "M": (18, [(4, 31)]), "Q": (18, [(2, 14), (4, 15)]), "H": (26, [(4, 13), (1, 14)])},
        8: {"L": (24, [(2, 97)]), "M": (22, [(2, 38), (2, 39)]), "Q": (22, [(4, 18), (2, 19)]), "H": (26, [(4, 14), (2, 15)])},
        9: {"L": (30, [(2, 116)]), "M": (22, [(3, 36), (2, 37)]), "Q": (20, [(4, 16), (4, 17)]), "H": (24, [(4, 12), (4, 13)])},
        10: {"L": (18, [(2, 68), (2, 69)]), "M": (26, [(4, 43), (1, 44)]), "Q": (24, [(6, 19), (2, 20)]), "H": (28, [(6, 15), (2, 16)])},
        11: {"L": (20, [(4, 81)]), "M": (30, [(1, 50), (4, 51)]), "Q": (28, [(4, 22), (4, 23)]), "H": (24, [(3, 12), (8, 13)])},
        12: {"L": (24, [(2, 92), (2, 93)]), "M": (22, [(6, 36), (2, 37)]), "Q": (26, [(4, 20), (6, 21)]), "H": (28, [(7, 14), (4, 15)])},
        13: {"L": (26, [(4, 107)]), "M": (22, [(8, 37), (1, 38)]), "Q": (24, [(8, 20), (4, 21)]), "H": (22, [(12, 11), (4, 12)])},
        14: {"L": (30, [(3, 115), (1, 116)]), "M": (24, [(4, 40), (5, 41)]), "Q": (20, [(11, 16), (5, 17)]), "H": (24, [(11, 12), (5, 13)])},
        15: {"L": (22, [(5, 87), (1, 88)]), "M": (24, [(5, 41), (5, 42)]), "Q": (30, [(5, 24), (7, 25)]), "H": (24, [(11, 12), (7, 13)])},
        16: {"L": (24, [(5, 98), (1, 99)]), "M": (28, [(7, 45), (3, 46)]), "Q": (24, [(15, 19), (2, 20)]), "H": (30, [(3, 15), (13, 16)])},
        17: {"L": (28, [(1, 107), (5, 108)]), "M": (28, [(10, 46), (1, 47)]), "Q": (28, [(1, 22), (15, 23)]), "H": (28, [(2, 14), (17, 15)])},
        18: {"L": (30, [(5, 120), (1, 121)]), "M": (26, [(9, 43), (4, 44)]), "Q": (28, [(17, 22), (1, 23)]), "H": (28, [(2, 14), (19, 15)])},
        19: {"L": (28, [(3, 113), (4, 114)]), "M": (26, [(3, 44), (11, 45)]), "Q": (26, [(17, 21), (4, 22)]), "H": (26, [(9, 13), (16, 14)])},
        20: {"L": (28, [(3, 107), (5, 108)]), "M": (26, [(3, 41), (13, 42)]), "Q": (30, [(15, 24), (5, 25)]), "H": (28, [(15, 15), (10, 16)])},
    }
    for ver, bylevel in t.items():
        _VERSION_TABLE[ver] = {}
        for lv, (ecpb, groups) in bylevel.items():
            total_data = sum(b * d for b, d in groups)
            _VERSION_TABLE[ver][lv] = (total_data, groups, ecpb)
    return t


_build_table()


def _total_codewords(ver: int) -> int:
    """该版本的总码字数（数据 + 纠错）。"""
    if ver == 1:
        return 26
    # 用模块数推算：由表反推更稳妥
    for lv in ("L", "M", "Q", "H"):
        if lv in _VERSION_TABLE.get(ver, {}):
            total_data, groups, ecpb = _VERSION_TABLE[ver][lv]
            nblocks = sum(b for b, _ in groups)
            return total_data + nblocks * ecpb
    return 0


class _BitBuffer:
    def __init__(self):
        self.bits: list[int] = []

    def put(self, value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            self.bits.append((value >> i) & 1)

    def pad_to_byte(self) -> None:
        while len(self.bits) % 8:
            self.bits.append(0)

    def to_bytes(self) -> list[int]:
        out = []
        for i in range(0, len(self.bits), 8):
            b = 0
            for bit in self.bits[i:i + 8]:
                b = (b << 1) | bit
            out.append(b)
        return out

    def __len__(self):
        return len(self.bits)


@dataclass
class QRMatrix:
    size: int
    modules: list[list[bool]] = field(default_factory=list)
    version: int = 1
    ec: str = "M"
    mask: int = 0
    text: str = ""  # 原始内容，供/status等处回显

    def get(self, r: int, c: int) -> bool:
        return self.modules[r][c]


def _char_count_bits(ver: int, mode: str = "byte") -> int:
    """字节模式的字符计数指示符位数。"""
    if ver <= 9:
        return 8
    if ver <= 26:
        return 16
    return 16


def _pick_version(nbytes: int, ec: str) -> int:
    """按内容字节数选最小可用版本。

    内置表只覆盖版本 1..20（足够容纳约 1KB 内容，本工具用途远小于此）。
    超出时抛 ValueError，由调用方决定截断或改用短链接。
    """
    for ver in range(1, 41):
        if ver not in _VERSION_TABLE:
            continue
        if ec not in _VERSION_TABLE[ver]:
            continue
        total_data = _VERSION_TABLE[ver][ec][0]
        cc = _char_count_bits(ver)
        need = 4 + cc + nbytes * 8
        if need <= total_data * 8:
            return ver
    maxver = max(_VERSION_TABLE)
    cap = _VERSION_TABLE[maxver].get(ec, (0, 0, 0))[0]
    raise ValueError(
        f"内容 {nbytes} 字节超出内置版本 {maxver} 的容量"
        f"（{ec} 级最多约 {max(0, (cap * 8 - 4 - 16)) // 8} 字节）；"
        f"请缩短内容或降低纠错等级"
    )


# ---------------------------------------------------------------------------
# 模块布局
# ---------------------------------------------------------------------------
def _new_matrix(size: int) -> tuple[list[list[bool]], list[list[bool]]]:
    mod = [[False] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]
    return mod, reserved


def _place_finder(mod, res, row: int, col: int) -> None:
    for r in range(-1, 8):
        for c in range(-1, 8):
            rr, cc = row + r, col + c
            if not (0 <= rr < len(mod) and 0 <= cc < len(mod)):
                continue
            res[rr][cc] = True
            if 0 <= r <= 6 and 0 <= c <= 6:
                # 7x7 定位图案：外框 + 中心 3x3
                on = (r in (0, 6) or c in (0, 6)) or (2 <= r <= 4 and 2 <= c <= 4)
                mod[rr][cc] = on
            else:
                mod[rr][cc] = False


def _place_alignment(mod, res, positions: list[int]) -> None:
    for r in positions:
        for c in positions:
            # 跳过与定位图案重叠的位置
            if (r <= 8 and c <= 8) or (r <= 8 and c >= len(mod) - 9) or \
               (r >= len(mod) - 9 and c <= 8):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < len(mod) and 0 <= cc < len(mod):
                        res[rr][cc] = True
                        mod[rr][cc] = (max(abs(dr), abs(dc)) != 1)


def _alignment_positions(ver: int) -> list[int]:
    if ver == 1:
        return []
    # 标准间距表
    intervals = {
        2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
        7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
        11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62], 14: [6, 26, 46, 66],
        15: [6, 26, 48, 70], 16: [6, 26, 50, 74], 17: [6, 30, 54, 78],
        18: [6, 30, 56, 82], 19: [6, 30, 58, 86], 20: [6, 34, 62, 90],
    }
    return intervals.get(ver, _auto_alignment(ver))


def _auto_alignment(ver: int) -> list[int]:
    """版本 21+ 自动计算对齐图案位置。"""
    if ver <= 1:
        return []
    num = ver // 7 + 2
    step = (ver * 4 + num * 2 + 1) // (num * 2 - 2) * 2
    out = [ver * 4 + 10]
    pos = ver * 4 + 10
    for _ in range(num - 1):
        pos -= step
        out.append(pos)
    out = sorted(set(out))
    if out and out[0] > 6:
        out[0] = 6
    return out


def _place_timing(mod, res) -> None:
    size = len(mod)
    for i in range(8, size - 8):
        if not res[6][i]:
            res[6][i] = True
            mod[6][i] = (i % 2 == 0)
        if not res[i][6]:
            res[i][6] = True
            mod[i][6] = (i % 2 == 0)


def _place_dark_module(mod, res) -> None:
    """固定暗模块：位置 (size-8, 8)，恒为黑。

    注意执行顺序：必须在 _reserve_format 之前调用，
    否则该位置已被标记为"保留"，会被误判为格式信息区而跳过。
    """
    size = len(mod)
    mod[size - 8][8] = True
    res[size - 8][8] = True


def _reserve_format(mod, res) -> None:
    size = len(mod)
    for i in range(9):
        if not res[8][i]:
            res[8][i] = True
        if not res[i][8]:
            res[i][8] = True
    for i in range(8):
        res[8][size - 1 - i] = True
        # (size-8, 8) 是固定暗模块，不属于格式信息区，不能在这里占用
        if i != 7:
            res[size - 1 - i][8] = True
    # 版本信息区（版本 >= 7）
    if size >= 45:
        for i in range(6):
            for j in range(3):
                res[size - 11 + j][i] = True
                res[i][size - 11 + j] = True


# ---------------------------------------------------------------------------
# 编码
# ---------------------------------------------------------------------------
def _encode_data(data: bytes, ver: int, ec: str) -> list[int]:
    total_data, groups, ecpb = _VERSION_TABLE[ver][ec]
    bb = _BitBuffer()
    bb.put(0b0100, 4)                       # 字节模式
    bb.put(len(data), _char_count_bits(ver))
    for b in data:
        bb.put(b, 8)

    capacity_bits = total_data * 8
    if len(bb) > capacity_bits:
        raise ValueError(
            f"内容超出 v{ver} {ec} 级容量：需要 {len(bb)} 位，只有 {capacity_bits} 位")

    # 终止符：最多 4 个 0，且不能超出容量
    term = min(4, capacity_bits - len(bb))
    bb.put(0, term)

    # 补 0 到字节边界（若已对齐则不动）
    bb.pad_to_byte()

    # 填充字节 0xEC / 0x11 交替，直到填满数据容量
    pad = [0xEC, 0x11]
    i = 0
    while len(bb) < capacity_bits:
        bb.put(pad[i % 2], 8)
        i += 1

    datacw = bb.to_bytes()
    # 正常情况长度应正好等于 total_data；不足时补 0 兜底
    if len(datacw) < total_data:
        datacw += [0] * (total_data - len(datacw))
    datacw = datacw[:total_data]

    # 分块 + 纠错
    blocks: list[list[int]] = []
    ecblocks: list[list[int]] = []
    idx = 0
    for count, dcw in groups:
        for _ in range(count):
            blk = datacw[idx:idx + dcw]
            idx += dcw
            blocks.append(blk)
            ecblocks.append(_rs_encode(blk, ecpb))

    # 交错
    out: list[int] = []
    maxlen = max(len(b) for b in blocks)
    for i in range(maxlen):
        for b in blocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ecpb):
        for e in ecblocks:
            if i < len(e):
                out.append(e[i])
    return out


def _place_data(mod, res, codewords: list[int]) -> None:
    size = len(mod)
    bits: list[int] = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bits.append((cw >> i) & 1)

    idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:      # 跳过竖向定时图案
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for c in (col, col - 1):
                if res[row][c]:
                    continue
                bit = bits[idx] if idx < len(bits) else 0
                idx += 1
                mod[row][c] = bool(bit)
        upward = not upward
        col -= 2


# ---------------------------------------------------------------------------
# 掩码
# ---------------------------------------------------------------------------
_MASK_FUNCS = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]


def _apply_mask(mod, res, mask: int) -> list[list[bool]]:
    size = len(mod)
    fn = _MASK_FUNCS[mask]
    out = [row[:] for row in mod]
    for r in range(size):
        for c in range(size):
            if res[r][c]:
                continue
            if fn(r, c):
                out[r][c] = not out[r][c]
    return out


def _format_bits(ec: str, mask: int) -> list[int]:
    ecbits = {"L": 0b01, "M": 0b00, "Q": 0b11, "H": 0b10}[ec]
    data = (ecbits << 3) | mask
    # BCH(15,5)
    g = 0b10100110111
    v = data << 10
    for i in range(4, -1, -1):
        if v & (1 << (i + 10)):
            v ^= g << i
    bits = ((data << 10) | v) ^ 0b101010000010010
    return [(bits >> i) & 1 for i in range(14, -1, -1)]


def _place_format(mod, ec: str, mask: int) -> None:
    size = len(mod)
    bits = _format_bits(ec, mask)
    # 左上
    coords1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
               (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    for i, (r, c) in enumerate(coords1):
        if i < len(bits):
            mod[r][c] = bool(bits[i])
    # 右上 / 左下
    for i in range(8):
        mod[8][size - 1 - i] = bool(bits[i]) if i < len(bits) else False
    for i in range(7):
        mod[size - 1 - i][8] = bool(bits[14 - i]) if 14 - i < len(bits) else False


def _place_version(mod, ver: int) -> None:
    size = len(mod)
    if ver < 7:
        return
    # BCH(18,6)
    v = ver << 12
    g = 0b1111100100101
    for i in range(5, -1, -1):
        if v & (1 << (i + 12)):
            v ^= g << i
    bits = (ver << 12) | v
    for i in range(18):
        bit = bool((bits >> i) & 1)
        r, c = i // 3, i % 3
        mod[size - 11 + c][r] = bit
        mod[r][size - 11 + c] = bit


# ---------------------------------------------------------------------------
# 罚分
# ---------------------------------------------------------------------------
def _penalty(mod) -> int:
    size = len(mod)
    score = 0
    # 规则 1：同色连续 >= 5
    for line in list(mod) + [[mod[r][c] for r in range(size)] for c in range(size)]:
        run = 1
        for i in range(1, size):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    # 规则 2：2x2 同色块
    for r in range(size - 1):
        for c in range(size - 1):
            v = mod[r][c]
            if v == mod[r][c + 1] == mod[r + 1][c] == mod[r + 1][c + 1]:
                score += 3
    # 规则 3：1:1:3:1:1 图案
    pat1 = [True, False, True, True, True, False, True, False, False, False, False]
    pat2 = [False, False, False, False, True, False, True, True, True, False, True]
    for line in list(mod) + [[mod[r][c] for r in range(size)] for c in range(size)]:
        for i in range(size - 10):
            seg = line[i:i + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    # 规则 4：暗模块比例
    dark = sum(1 for row in mod for v in row if v)
    total = size * size
    pct = dark * 100 // total
    score += abs(pct - 50) // 5 * 10
    return score


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------
def make_qr(text: str, ec: str = "M", verify: bool = True) -> QRMatrix:
    """生成 QR 矩阵。

    verify=True 时会对各掩码做一次轻量自检：
      · 按罚分从低到高尝试掩码
      · 若能拿到 zbar/opencv 解码器就实际解码验证，取第一个通过者
      · 没有解码器时退回纯罚分选择

    为什么需要自检：实测某些"罚分最优"的掩码在部分解码器上识别率偏低，
    挑一个罚分略高但解码稳定的掩码，实际使用体验更好。
    """
    ec = (ec or "M").upper()
    if ec not in EC_LEVELS:
        ec = "M"
    data = text.encode("utf-8")
    ver = _pick_version(len(data), ec)

    size = 17 + 4 * ver
    mod, res = _new_matrix(size)

    # 功能图案（顺序见函数内注释）
    _place_finder(mod, res, 0, 0)
    _place_finder(mod, res, 0, size - 7)
    _place_finder(mod, res, size - 7, 0)
    _place_alignment(mod, res, _alignment_positions(ver))
    _place_timing(mod, res)
    _place_dark_module(mod, res)
    _place_version(mod, ver)
    _reserve_format(mod, res)

    codewords = _encode_data(data, ver, ec)
    _place_data(mod, res, codewords)

    # 评估所有掩码
    candidates: list[tuple[int, int, list[list[bool]]]] = []
    for mask in range(8):
        cand = _apply_mask(mod, res, mask)
        _place_format(cand, ec, mask)
        candidates.append((_penalty(cand), mask, cand))
    candidates.sort(key=lambda x: x[0])

    chosen_score, chosen_mask, chosen = candidates[0]

    if verify:
        probe = _probe_decoder()
        if probe is not None:
            for score, mask, cand in candidates:
                if probe(cand, text):
                    chosen_score, chosen_mask, chosen = score, mask, cand
                    break

    return QRMatrix(size=size, modules=chosen, version=ver, ec=ec,
                    mask=chosen_mask, text=text)


def _probe_decoder():
    """返回一个 (matrix, expected_text) -> bool 的验证函数；无解码器则返回 None。

    优先 pyzbar（zbar 的 Python 绑定，识别率最高），
    不行再用 OpenCV 的 QRCodeDetector。
    探测时用 verify=False 生成样例，避免递归。
    """
    try:
        probe_qr = make_qr("probe", ec="L", verify=False)
    except Exception:
        return None
    probe_modules = probe_qr.modules

    # ---- 1) pyzbar ----
    try:
        from PIL import Image, ImageDraw
        from pyzbar.pyzbar import decode as _zbar_decode

        def check_zbar(modules, expected: str) -> bool:
            n = len(modules)
            scale, quiet = 4, 4
            total = (n + quiet * 2) * scale
            img = Image.new("L", (total, total), 255)
            d = ImageDraw.Draw(img)
            for r in range(n):
                row = modules[r]
                for c in range(n):
                    if row[c]:
                        x = (quiet + c) * scale
                        y = (quiet + r) * scale
                        d.rectangle([x, y, x + scale - 1, y + scale - 1], fill=0)
            try:
                res = _zbar_decode(img)
            except Exception:
                return False
            if not res:
                return False
            try:
                return res[0].data.decode("utf-8") == expected
            except Exception:
                return False

        if check_zbar(probe_modules, "probe"):
            return check_zbar
    except Exception:
        pass

    # ---- 2) OpenCV ----
    try:
        import cv2
        import numpy as np

        def check_cv2(modules, expected: str) -> bool:
            n = len(modules)
            scale, quiet = 4, 4
            total = (n + quiet * 2) * scale
            arr = np.full((total, total), 255, dtype=np.uint8)
            for r in range(n):
                row = modules[r]
                for c in range(n):
                    if row[c]:
                        y = (quiet + r) * scale
                        x = (quiet + c) * scale
                        arr[y:y + scale, x:x + scale] = 0
            try:
                det = cv2.QRCodeDetector()
                txt, _pts, _ = det.detectAndDecode(arr)
                return txt == expected
            except Exception:
                return False

        if check_cv2(probe_modules, "probe"):
            return check_cv2
    except Exception:
        pass

    return None



def to_svg(qr: QRMatrix, module_px: int = 6, quiet: int = 4,
           dark: str = "#0e1116", light: str = "#ffffff",
           rounded: bool = False) -> str:
    """生成 SVG 字符串。矢量，缩放不糊。"""
    n = qr.size
    total = (n + quiet * 2) * module_px
    parts = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" '
        f'height="{total}" viewBox="0 0 {total} {total}" '
        f'shape-rendering="crispEdges">'
    )
    parts.append(f'<rect width="{total}" height="{total}" fill="{light}"/>')
    mx = quiet * module_px
    if rounded:
        r = module_px * 0.30
        for row in range(n):
            for col in range(n):
                if qr.modules[row][col]:
                    x = mx + col * module_px
                    y = mx + row * module_px
                    parts.append(
                        f'<rect x="{x}" y="{y}" width="{module_px}" '
                        f'height="{module_px}" rx="{r:.2f}" fill="{dark}"/>')
    else:
        path = []
        for row in range(n):
            col = 0
            while col < n:
                if qr.modules[row][col]:
                    start = col
                    while col < n and qr.modules[row][col]:
                        col += 1
                    x = mx + start * module_px
                    y = mx + row * module_px
                    w = (col - start) * module_px
                    path.append(f"M{x} {y}h{w}v{module_px}h{-w}z")
                else:
                    col += 1
        parts.append(f'<path d="{"".join(path)}" fill="{dark}"/>')
    parts.append("</svg>")
    return "".join(parts)


def to_ascii(qr: QRMatrix, border: int = 2) -> str:
    """终端预览用，深色用 ██，浅色用空格。"""
    n = qr.size
    lines = []
    for _ in range(border):
        lines.append(" " * ((n + border * 2) * 2))
    for row in range(n):
        s = " " * (border * 2)
        for col in range(n):
            s += "  " if qr.modules[row][col] else "██"
        s += " " * (border * 2)
        lines.append(s)
    for _ in range(border):
        lines.append(" " * ((n + border * 2) * 2))
    return "\n".join(lines)
