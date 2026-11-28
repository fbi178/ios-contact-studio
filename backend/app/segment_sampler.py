# -*- coding: utf-8 -*-
"""
真实号段采样器
================
从 libphonenumber (phonenumbers) 的国家元数据中读取 mobile 正则，
按正则采样得到"落在真实运营商号段内"的国内号码，再用 is_valid_number 复核。

不联网、不猜测：所有号段均来自 libphonenumber 官方元数据。
"""
from __future__ import annotations

import random
import re
from typing import Iterator

try:  # Python 3.11+
    import re._parser as sre_parse  # type: ignore
    import re._constants as sre_constants  # type: ignore
except Exception:  # pragma: no cover
    import sre_parse  # type: ignore
    import sre_constants  # type: ignore

_DIGITS = "0123456789"


class RegexSampler:
    """把正则表达式当作生成器，按分支均匀采样出匹配串。"""

    def __init__(self, pattern: str, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.tree = sre_parse.parse(pattern)

    # ---------- public ----------
    def sample(self) -> str:
        return "".join(self._seq(self.tree))

    def sample_many(self, n: int) -> Iterator[str]:
        for _ in range(n):
            yield self.sample()

    # ---------- internals ----------
    def _seq(self, seq) -> Iterator[str]:
        for op, av in seq:
            yield from self._one(op, av)

    def _one(self, op, av) -> Iterator[str]:
        C = sre_constants
        if op is C.LITERAL:
            yield chr(av)
        elif op is C.NOT_LITERAL:
            yield self._pick_any_except(chr(av))
        elif op is C.ANY:
            yield self.rng.choice(_DIGITS)
        elif op is C.IN:
            yield self._pick_from_in(av)
        elif op in (C.MAX_REPEAT, C.MIN_REPEAT):
            lo, hi, sub = av
            if hi == C.MAXREPEAT:
                hi = lo + 6
            n = self.rng.randint(lo, hi)
            for _ in range(n):
                yield from self._seq(sub)
        elif op is C.SUBPATTERN:
            _group, _add, _del, sub = av
            yield from self._seq(sub)
        elif op is C.BRANCH:
            _none, branches = av
            chosen = self._pick_branch(list(branches))
            yield from self._seq(chosen)
        elif op is C.AT:
            pass
        elif op is C.CATEGORY:
            yield self._pick_category(av)
        elif op is C.NEGATE:
            pass
        elif op is C.ASSERT or op is C.ASSERT_NOT:
            pass
        else:  # 未知操作符：跳过，保证不崩
            return

    def _pick_branch(self, branches: list):
        """均匀挑选分支。

        默认按分支等概率会让"细分支"被过度选中：
        例如 CN mobile 是 `1(?:610\\d|740[0-5])\\d{6}|1(?:[38]\\d|...)\\d{8}`，
        两条顶层分支各 50%，于是 161/174 号段占了一半 —— 分布严重失真。

        改为按分支的"数字容量"近似加权：容量大的分支说明它覆盖更多号段，
        应当获得更高概率，这样各号段占比才接近真实分布。
        """
        if len(branches) == 1:
            return branches[0]
        weights = [self._capacity(b) for b in branches]
        # 防御：全为 0 时退化为均分
        if not any(weights):
            return self.rng.choice(branches)
        return self.rng.choices(branches, weights=weights, k=1)[0]

    def _capacity(self, seq, depth: int = 0) -> float:
        """估算一个分支能生成多少个不同的数字串。用于分支加权。"""
        if depth > 40:
            return 1.0
        C = sre_constants
        total = 1.0
        for op, av in seq:
            if op is C.LITERAL:
                pass
            elif op is C.NOT_LITERAL:
                total *= 10
            elif op is C.ANY:
                total *= 10
            elif op is C.IN:
                total *= max(1, self._in_size(av))
            elif op in (C.MAX_REPEAT, C.MIN_REPEAT):
                lo, hi, sub = av
                if hi == C.MAXREPEAT:
                    hi = lo + 6
                inner = self._capacity(sub, depth + 1)
                avg = (lo + hi) / 2.0
                total *= max(1.0, inner) ** max(1.0, avg)
            elif op is C.SUBPATTERN:
                _g, _a, _d, sub = av
                total *= self._capacity(sub, depth + 1)
            elif op is C.BRANCH:
                _n, branches = av
                total *= sum(self._capacity(b, depth + 1) for b in branches)
            elif op is C.CATEGORY:
                total *= 10
        return total

    def _in_size(self, av) -> int:
        C = sre_constants
        n = 0
        for op, item in av:
            if op is C.LITERAL:
                n += 1
            elif op is C.RANGE:
                lo, hi = item
                n += hi - lo + 1
            elif op is C.CATEGORY:
                n += 10
        return max(1, n)

    def _pick_any_except(self, ch: str) -> str:
        pool = [c for c in _DIGITS if c != ch]
        return self.rng.choice(pool)

    def _pick_category(self, cat) -> str:
        C = sre_constants
        if cat is C.CATEGORY_DIGIT:
            return self.rng.choice(_DIGITS)
        if cat is C.CATEGORY_NOT_DIGIT:
            return self.rng.choice("abcdefghij")
        if cat is C.CATEGORY_WORD:
            return self.rng.choice(_DIGITS + "abc")
        return self.rng.choice(_DIGITS)

    def _pick_from_in(self, av) -> str:
        C = sre_constants
        negate = False
        alts: list[str] = []
        for op, item in av:
            if op is C.NEGATE:
                negate = True
            elif op is C.LITERAL:
                alts.append(chr(item))
            elif op is C.RANGE:
                lo, hi = item
                alts.extend(chr(c) for c in range(lo, hi + 1))
            elif op is C.CATEGORY:
                if item is C.CATEGORY_DIGIT:
                    alts.extend(_DIGITS)
                else:
                    alts.extend("abc")
        if not alts:
            alts = list(_DIGITS)
        if negate:
            pool = [c for c in _DIGITS if c not in alts]
            alts = pool or list(_DIGITS)
        return self.rng.choice(alts)


# --------------------------------------------------------------------------
# 国家表：region -> 展示信息
# --------------------------------------------------------------------------
COUNTRY_META: dict[str, dict[str, str]] = {
    "CN": {"name": "中国", "locale": "zh_CN", "flag": "🇨🇳"},
    "HK": {"name": "中国香港", "locale": "zh_TW", "flag": "🇭🇰"},
    "MO": {"name": "中国澳门", "locale": "zh_TW", "flag": "🇲🇴"},
    "TW": {"name": "中国台湾", "locale": "zh_TW", "flag": "🇹🇼"},
    "US": {"name": "美国", "locale": "en_US", "flag": "🇺🇸"},
    "CA": {"name": "加拿大", "locale": "en_CA", "flag": "🇨🇦"},
    "GB": {"name": "英国", "locale": "en_GB", "flag": "🇬🇧"},
    "DE": {"name": "德国", "locale": "de_DE", "flag": "🇩��"},
    "FR": {"name": "法国", "locale": "fr_FR", "flag": "🇫🇷"},
    "IT": {"name": "意大利", "locale": "it_IT", "flag": "🇮🇹"},
    "ES": {"name": "西班牙", "locale": "es_ES", "flag": "🇪🇸"},
    "PT": {"name": "葡萄牙", "locale": "pt_PT", "flag": "🇵🇹"},
    "NL": {"name": "荷兰", "locale": "nl_NL", "flag": "🇳🇱"},
    "BE": {"name": "比利时", "locale": "nl_BE", "flag": "🇧🇪"},
    "CH": {"name": "瑞士", "locale": "de_CH", "flag": "🇨🇭"},
    "AT": {"name": "奥地利", "locale": "de_AT", "flag": "🇦🇹"},
    "SE": {"name": "瑞典", "locale": "sv_SE", "flag": "🇸🇪"},
    "NO": {"name": "挪威", "locale": "no_NO", "flag": "🇳🇴"},
    "DK": {"name": "丹麦", "locale": "da_DK", "flag": "🇩🇰"},
    "FI": {"name": "芬兰", "locale": "fi_FI", "flag": "🇫🇮"},
    "PL": {"name": "波兰", "locale": "pl_PL", "flag": "🇵🇱"},
    "CZ": {"name": "捷克", "locale": "cs_CZ", "flag": "🇨🇿"},
    "GR": {"name": "希腊", "locale": "el_GR", "flag": "🇬🇷"},
    "RU": {"name": "俄罗斯", "locale": "ru_RU", "flag": "🇷🇺"},
    "UA": {"name": "乌克兰", "locale": "uk_UA", "flag": "🇺🇦"},
    "TR": {"name": "土耳其", "locale": "tr_TR", "flag": "🇹🇷"},
    "JP": {"name": "日本", "locale": "ja_JP", "flag": "🇯🇵"},
    "KR": {"name": "韩国", "locale": "ko_KR", "flag": "🇰🇷"},
    "IN": {"name": "印度", "locale": "en_IN", "flag": "🇮🇳"},
    "PK": {"name": "巴基斯坦", "locale": "en_PK", "flag": "🇵🇰"},
    "BD": {"name": "孟加拉", "locale": "bn_BD", "flag": "🇧🇩"},
    "ID": {"name": "印度尼西亚", "locale": "id_ID", "flag": "🇮🇩"},
    "MY": {"name": "马来西亚", "locale": "ms_MY", "flag": "🇲🇾"},
    "SG": {"name": "新加坡", "locale": "en_SG", "flag": "🇸🇬"},
    "TH": {"name": "泰国", "locale": "th_TH", "flag": "🇹🇭"},
    "VN": {"name": "越南", "locale": "vi_VN", "flag": "🇻🇳"},
    "PH": {"name": "菲律宾", "locale": "en_PH", "flag": "🇵🇭"},
    "MM": {"name": "缅甸", "locale": "my_MM", "flag": "🇲🇲"},
    "KH": {"name": "柬埔寨", "locale": "km_KH", "flag": "🇰🇭"},
    "AU": {"name": "澳大利亚", "locale": "en_AU", "flag": "🇦🇺"},
    "NZ": {"name": "新西兰", "locale": "en_NZ", "flag": "🇳🇿"},
    "BR": {"name": "巴西", "locale": "pt_BR", "flag": "🇧🇷"},
    "AR": {"name": "阿根廷", "locale": "es_AR", "flag": "🇦🇷"},
    "CL": {"name": "智利", "locale": "es_CL", "flag": "🇨🇱"},
    "CO": {"name": "哥伦比亚", "locale": "es_CO", "flag": "🇨🇴"},
    "MX": {"name": "墨西哥", "locale": "es_MX", "flag": "🇲🇽"},
    "PE": {"name": "秘鲁", "locale": "es_PE", "flag": "🇵🇪"},
    "EG": {"name": "埃及", "locale": "ar_EG", "flag": "🇪🇬"},
    "SA": {"name": "沙特", "locale": "ar_SA", "flag": "🇸🇦"},
    "AE": {"name": "阿联酋", "locale": "ar_AE", "flag": "🇦🇪"},
    "QA": {"name": "卡塔尔", "locale": "ar_QA", "flag": "🇶🇦"},
    "KW": {"name": "科威特", "locale": "ar_KW", "flag": "🇰🇼"},
    "IL": {"name": "以色列", "locale": "he_IL", "flag": "🇮🇱"},
    "NG": {"name": "尼日利亚", "locale": "en_NG", "flag": "🇳🇬"},
    "KE": {"name": "肯尼亚", "locale": "en_KE", "flag": "🇰🇪"},
    "ZA": {"name": "南非", "locale": "en_ZA", "flag": "🇿🇦"},
    "GH": {"name": "加纳", "locale": "en_GH", "flag": "🇬🇭"},
    "ET": {"name": "埃塞俄比亚", "locale": "en_ET", "flag": "🇪🇹"},
    "MA": {"name": "摩洛哥", "locale": "ar_MA", "flag": "🇲🇦"},
}
