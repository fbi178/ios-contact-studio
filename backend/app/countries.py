# -*- coding: utf-8 -*-
"""
countries.py —— 全球国家/地区元数据（含七大洲分组）
================================================
数据来源：libphonenumber 的 245 个 region + 手工补充的：
  · 中文名称
  · 所属大洲
  · 国旗 emoji（由 ISO 3166-1 alpha-2 计算，避免手工录入出错）

国旗算法：区域指示符 = 0x1F1E6 + (字母 - 'A')，两字母拼成一个 emoji。
这样 245 个国家不会有一个写错 —— 之前德国国旗就是手写坏的。
"""
from __future__ import annotations

import phonenumbers

# ---------------------------------------------------------------------------
# 七大洲
# ---------------------------------------------------------------------------
CONTINENTS: dict[str, dict[str, str]] = {
    "AS": {"name": "亚洲", "en": "Asia", "icon": "🌏"},
    "EU": {"name": "欧洲", "en": "Europe", "icon": "🌍"},
    "AF": {"name": "非洲", "en": "Africa", "icon": "🌍"},
    "NA": {"name": "北美洲", "en": "North America", "icon": "🌎"},
    "SA": {"name": "南美洲", "en": "South America", "icon": "🌎"},
    "OC": {"name": "大洋洲", "en": "Oceania", "icon": "🌏"},
    "AN": {"name": "南极洲", "en": "Antarctica", "icon": "🇦🇶"},
}

# ---------------------------------------------------------------------------
# region -> (中文名, 大洲)
# 覆盖 phonenumbers 全部 245 个 region
# ---------------------------------------------------------------------------
_COUNTRY_DATA: dict[str, tuple[str, str]] = {
    # ===== 亚洲 AS =====
    "CN": ("中国", "AS"), "HK": ("中国香港", "AS"), "MO": ("中国澳门", "AS"),
    "TW": ("中国台湾", "AS"), "JP": ("日本", "AS"), "KR": ("韩国", "AS"),
    "KP": ("朝鲜", "AS"), "MN": ("蒙古", "AS"), "IN": ("印度", "AS"),
    "PK": ("巴基斯坦", "AS"), "BD": ("孟加拉国", "AS"), "LK": ("斯里兰卡", "AS"),
    "NP": ("尼泊尔", "AS"), "BT": ("不丹", "AS"), "MV": ("马尔代夫", "AS"),
    "AF": ("阿富汗", "AS"), "MM": ("缅甸", "AS"), "TH": ("泰国", "AS"),
    "VN": ("越南", "AS"), "LA": ("老挝", "AS"), "KH": ("柬埔寨", "AS"),
    "MY": ("马来西亚", "AS"), "SG": ("新加坡", "AS"), "ID": ("印度尼西亚", "AS"),
    "PH": ("菲律宾", "AS"), "BN": ("文莱", "AS"), "TL": ("东帝汶", "AS"),
    "SA": ("沙特阿拉伯", "AS"), "AE": ("阿联酋", "AS"), "QA": ("卡塔尔", "AS"),
    "KW": ("科威特", "AS"), "BH": ("巴林", "AS"), "OM": ("阿曼", "AS"),
    "YE": ("也门", "AS"), "IQ": ("伊拉克", "AS"), "IR": ("伊朗", "AS"),
    "IL": ("以色列", "AS"), "JO": ("约旦", "AS"), "LB": ("黎巴嫩", "AS"),
    "SY": ("叙利亚", "AS"), "TR": ("土耳其", "AS"), "GE": ("格鲁吉亚", "AS"),
    "AM": ("亚美尼亚", "AS"), "AZ": ("阿塞拜疆", "AS"),
    "KZ": ("哈萨克斯坦", "AS"), "UZ": ("乌兹别克斯坦", "AS"),
    "TM": ("土库曼斯坦", "AS"), "TJ": ("塔吉克斯坦", "AS"),
    "KG": ("吉尔吉斯斯坦", "AS"), "PS": ("巴勒斯坦", "AS"),
    "CY": ("塞浦路斯", "AS"),

    # ===== 欧洲 EU =====
    "RU": ("俄罗斯", "EU"), "UA": ("乌克兰", "EU"), "BY": ("白俄罗斯", "EU"),
    "MD": ("摩尔多瓦", "EU"), "PL": ("波兰", "EU"), "CZ": ("捷克", "EU"),
    "SK": ("斯洛伐克", "EU"), "HU": ("匈牙利", "EU"), "RO": ("罗马尼亚", "EU"),
    "BG": ("保加利亚", "EU"), "GR": ("希腊", "EU"), "AL": ("阿尔巴尼亚", "EU"),
    "MK": ("北马其顿", "EU"), "RS": ("塞尔维亚", "EU"), "ME": ("黑山", "EU"),
    "BA": ("波黑", "EU"), "HR": ("克罗地亚", "EU"), "SI": ("斯洛文尼亚", "EU"),
    "AT": ("奥地利", "EU"), "CH": ("瑞士", "EU"), "LI": ("列支敦士登", "EU"),
    "DE": ("德国", "EU"), "FR": ("法国", "EU"), "MC": ("摩纳哥", "EU"),
    "BE": ("比利时", "EU"), "NL": ("荷兰", "EU"), "LU": ("卢森堡", "EU"),
    "GB": ("英国", "EU"), "IE": ("爱尔兰", "EU"), "DK": ("丹麦", "EU"),
    "NO": ("挪威", "EU"), "SE": ("瑞典", "EU"), "FI": ("芬兰", "EU"),
    "IS": ("冰岛", "EU"), "EE": ("爱沙尼亚", "EU"), "LV": ("拉脱维亚", "EU"),
    "LT": ("立陶宛", "EU"), "IT": ("意大利", "EU"), "SM": ("圣马力诺", "EU"),
    "VA": ("梵蒂冈", "EU"), "MT": ("马耳他", "EU"), "AD": ("安道尔", "EU"),
    "ES": ("西班牙", "EU"), "PT": ("葡萄牙", "EU"), "GI": ("直布罗陀", "EU"),
    "FO": ("法罗群岛", "EU"), "GL": ("格陵兰", "EU"), "AX": ("奥兰群岛", "EU"),
    "SJ": ("斯瓦尔巴群岛", "EU"), "GG": ("根西岛", "EU"), "JE": ("泽西岛", "EU"),
    "IM": ("马恩岛", "EU"),

    # ===== 非洲 AF =====
    "EG": ("埃及", "AF"), "LY": ("利比亚", "AF"), "TN": ("突尼斯", "AF"),
    "DZ": ("阿尔及利亚", "AF"), "MA": ("摩洛哥", "AF"), "SD": ("苏丹", "AF"),
    "SS": ("南苏丹", "AF"), "ET": ("埃塞俄比亚", "AF"), "ER": ("厄立特里亚", "AF"),
    "DJ": ("吉布提", "AF"), "SO": ("索马里", "AF"), "KE": ("肯尼亚", "AF"),
    "UG": ("乌干达", "AF"), "TZ": ("坦桑尼亚", "AF"), "RW": ("卢旺达", "AF"),
    "BI": ("布隆迪", "AF"), "CD": ("刚果(金)", "AF"), "CG": ("刚果(布)", "AF"),
    "CF": ("中非", "AF"), "CM": ("喀麦隆", "AF"), "TD": ("乍得", "AF"),
    "NE": ("尼日尔", "AF"), "NG": ("尼日利亚", "AF"), "BJ": ("贝宁", "AF"),
    "TG": ("多哥", "AF"), "GH": ("加纳", "AF"), "CI": ("科特迪瓦", "AF"),
    "LR": ("利比里亚", "AF"), "SL": ("塞拉利昂", "AF"), "GN": ("几内亚", "AF"),
    "GW": ("几内亚比绍", "AF"), "SN": ("塞内加尔", "AF"), "GM": ("冈比亚", "AF"),
    "MR": ("毛里塔尼亚", "AF"), "ML": ("马里", "AF"), "BF": ("布基纳法索", "AF"),
    "CV": ("佛得角", "AF"), "ST": ("圣多美和普林西比", "AF"),
    "GQ": ("赤道几内亚", "AF"), "GA": ("加蓬", "AF"), "AO": ("安哥拉", "AF"),
    "ZM": ("赞比亚", "AF"), "MW": ("马拉维", "AF"), "MZ": ("莫桑比克", "AF"),
    "ZW": ("津巴布韦", "AF"), "BW": ("博茨瓦纳", "AF"), "NA": ("纳米比亚", "AF"),
    "ZA": ("南非", "AF"), "LS": ("莱索托", "AF"), "SZ": ("斯威士兰", "AF"),
    "MG": ("马达加斯加", "AF"), "MU": ("毛里求斯", "AF"), "SC": ("塞舌尔", "AF"),
    "KM": ("科摩罗", "AF"), "RE": ("留尼汪", "AF"), "YT": ("马约特", "AF"),
    "SH": ("圣赫勒拿", "AF"), "EH": ("西撒哈拉", "AF"),

    # ===== 北美洲 NA =====
    "US": ("美国", "NA"), "CA": ("加拿大", "NA"), "MX": ("墨西哥", "NA"),
    "GT": ("危地马拉", "NA"), "BZ": ("伯利兹", "NA"), "SV": ("萨尔瓦多", "NA"),
    "HN": ("洪都拉斯", "NA"), "NI": ("尼加拉瓜", "NA"), "CR": ("哥斯达黎加", "NA"),
    "PA": ("巴拿马", "NA"), "CU": ("古巴", "NA"), "JM": ("牙买加", "NA"),
    "HT": ("海地", "NA"), "DO": ("多米尼加", "NA"), "PR": ("波多黎各", "NA"),
    "BS": ("巴哈马", "NA"), "BB": ("巴巴多斯", "NA"), "TT": ("特立尼达和多巴哥", "NA"),
    "GD": ("格林纳达", "NA"), "LC": ("圣卢西亚", "NA"),
    "VC": ("圣文森特和格林纳丁斯", "NA"), "AG": ("安提瓜和巴布达", "NA"),
    "DM": ("多米尼克", "NA"), "KN": ("圣基茨和尼维斯", "NA"),
    "AI": ("安圭拉", "NA"), "VG": ("英属维尔京群岛", "NA"),
    "KY": ("开曼群岛", "NA"), "BM": ("百慕大", "NA"), "TC": ("特克斯和凯科斯", "NA"),
    "MS": ("蒙特塞拉特", "NA"), "AW": ("阿鲁巴", "NA"), "CW": ("库拉索", "NA"),
    "SX": ("荷属圣马丁", "NA"), "BQ": ("荷兰加勒比", "NA"),
    "PM": ("圣皮埃尔和密克隆", "NA"), "BL": ("圣巴泰勒米", "NA"),
    "MF": ("法属圣马丁", "NA"), "GP": ("瓜德罗普", "NA"), "MQ": ("马提尼克", "NA"),
    "VI": ("美属维尔京群岛", "NA"),

    # ===== 南美洲 SA =====
    "BR": ("巴西", "SA"), "AR": ("阿根廷", "SA"), "CL": ("智利", "SA"),
    "CO": ("哥伦比亚", "SA"), "PE": ("秘鲁", "SA"), "VE": ("委内瑞拉", "SA"),
    "EC": ("厄瓜多尔", "SA"), "BO": ("玻利维亚", "SA"), "PY": ("巴拉圭", "SA"),
    "UY": ("乌拉圭", "SA"), "GY": ("圭亚那", "SA"), "SR": ("苏里南", "SA"),
    "GF": ("法属圭亚那", "SA"), "FK": ("福克兰群岛", "SA"),

    # ===== 大洋洲 OC =====
    "AU": ("澳大利亚", "OC"), "NZ": ("新西兰", "OC"), "PG": ("巴布亚新几内亚", "OC"),
    "FJ": ("斐济", "OC"), "SB": ("所罗门群岛", "OC"), "VU": ("瓦努阿图", "OC"),
    "NC": ("新喀里多尼亚", "OC"), "PF": ("法属波利尼西亚", "OC"),
    "WS": ("萨摩亚", "OC"), "TO": ("汤加", "OC"), "KI": ("基里巴斯", "OC"),
    "TV": ("图瓦卢", "OC"), "NR": ("瑙鲁", "OC"), "PW": ("帕劳", "OC"),
    "FM": ("密克罗尼西亚", "OC"), "MH": ("马绍尔群岛", "OC"),
    "GU": ("关岛", "OC"), "MP": ("北马里亚纳", "OC"), "AS": ("美属萨摩亚", "OC"),
    "CK": ("库克群岛", "OC"), "NU": ("纽埃", "OC"), "TK": ("托克劳", "OC"),
    "WF": ("瓦利斯和富图纳", "OC"), "NF": ("诺福克岛", "OC"),
    "CC": ("科科斯群岛", "OC"), "CX": ("圣诞岛", "OC"),

    # ===== 南极洲 AN =====
    "AQ": ("南极洲", "AN"), "TF": ("法属南部领地", "AN"),
    "BV": ("布韦岛", "AN"), "HM": ("赫德岛", "AN"), "GS": ("南乔治亚", "AN"),

    # ===== 其他领地（按地理归属） =====
    "AC": ("阿森松岛", "AF"),        # 大西洋南部，英国海外领地
    "IO": ("英属印度洋领地", "AS"),   # 查戈斯群岛
    "XK": ("科索沃", "EU"),          # 部分元数据收录
    "TA": ("特里斯坦-达库尼亚", "AF"),
    "DG": ("迪戈加西亚", "AS"),
    "EA": ("休达和梅利利亚", "AF"),
    "IC": ("加那利群岛", "AF"),
}

# 语言映射：用于选姓名池（未收录的走 en 兜底）
_LANG = {
    "CN": "zh", "HK": "zh", "MO": "zh", "TW": "zh", "SG": "zh",
    "US": "en", "CA": "en", "GB": "en", "AU": "en", "NZ": "en",
    "IE": "en", "IN": "hi", "PK": "en", "BD": "hi", "LK": "hi",
    "DE": "de", "AT": "de", "CH": "de", "LI": "de",
    "FR": "fr", "MC": "fr", "BE": "fr",
    "IT": "it", "SM": "it", "VA": "it",
    "ES": "es", "MX": "es", "AR": "es", "CL": "es", "CO": "es",
    "PE": "es", "VE": "es", "EC": "es", "BO": "es", "PY": "es",
    "UY": "es", "GT": "es", "BZ": "es", "SV": "es", "HN": "es",
    "NI": "es", "CR": "es", "PA": "es", "CU": "es", "DO": "es",
    "PR": "es", "AD": "es",
    "PT": "pt", "BR": "pt", "AO": "pt", "MZ": "pt", "CV": "pt",
    "RU": "ru", "BY": "ru", "KZ": "ru", "KG": "ru",
    "UA": "uk", "TR": "tr", "AZ": "tr",
    "JP": "ja", "KR": "ko",
    "ID": "id", "MY": "ms", "BN": "ms",
    "TH": "th", "VN": "vi",
    "SA": "ar", "AE": "ar", "QA": "ar", "KW": "ar", "BH": "ar",
    "OM": "ar", "YE": "ar", "IQ": "ar", "JO": "ar", "LB": "ar",
    "SY": "ar", "EG": "ar", "LY": "ar", "TN": "ar", "DZ": "ar",
    "MA": "ar", "SD": "ar",
    "IL": "he", "IR": "fa",
    "NG": "sw", "KE": "sw", "ZA": "sw", "GH": "sw", "ET": "sw",
    "TZ": "sw", "UG": "sw",
    "NL": "nl", "AW": "nl", "CW": "nl", "SX": "nl", "SR": "nl",
    "PL": "pl", "SE": "sv", "NO": "no", "DK": "da", "FI": "fi",
    "IS": "is", "GR": "el", "CY": "el", "CZ": "cs", "SK": "cs",
    "HU": "hu", "RO": "ro", "BG": "bg", "HR": "hr", "SI": "sl",
    "RS": "sr", "MK": "mk", "AL": "sq", "LT": "lt", "LV": "lv",
    "EE": "et", "GE": "ka", "AM": "hy", "MN": "mn", "NP": "hi",
    "MM": "my", "KH": "km", "LA": "lo",
}

# 区域 fallback：某些地区用宗主国语言
_LANG_FALLBACK = {
    "RE": "fr", "GP": "fr", "MQ": "fr", "GF": "fr", "NC": "fr", "PF": "fr",
    "YT": "fr", "PM": "fr", "BL": "fr", "MF": "fr", "WF": "fr",
    "GI": "en", "BM": "en", "KY": "en", "VG": "en", "AI": "en", "MS": "en",
    "TC": "en", "FK": "en", "SH": "en", "GG": "en", "JE": "en", "IM": "en",
    "GU": "en", "MP": "en", "AS": "en", "VI": "en", "PR": "es",
    "FO": "da", "GL": "da", "AX": "sv", "SJ": "no",
    "CW": "nl", "SX": "nl", "BQ": "nl", "AW": "nl",
}


def flag_of(region: str) -> str:
    """由 ISO 3166-1 alpha-2 计算国旗 emoji。

    区域指示符 A-Z 对应 U+1F1E6..U+1F1FF。
    这样不会像手写那样出现半个字符或 U+FFFD。
    """
    if not region or len(region) != 2:
        return "🏳️"
    try:
        return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in region.upper())
    except Exception:
        return "🏳️"


def country_code(region: str) -> int:
    try:
        return phonenumbers.country_code_for_region(region) or 0
    except Exception:
        return 0


def has_mobile_segment(region: str) -> bool:
    try:
        md = phonenumbers.PhoneMetadata.metadata_for_region(region)
        if md is None:
            return False
        return bool(getattr(md.mobile, "national_number_pattern", None))
    except Exception:
        return False


def lang_of(region: str) -> str:
    return _LANG.get(region) or _LANG_FALLBACK.get(region) or "en"


def name_of(region: str) -> str:
    """地区中文名。未收录时用 region 代码兜底，但绝不返回空。"""
    hit = _COUNTRY_DATA.get(region)
    if hit:
        return hit[0]
    # 未收录：返回代码本身，避免界面出现空白项
    return region


def continent_of(region: str) -> str:
    hit = _COUNTRY_DATA.get(region)
    return hit[1] if hit else "AS"


def all_countries() -> list[dict]:
    """返回全部可用国家/地区（按大洲 -> 中文名排序）。"""
    out = []
    for region in phonenumbers.SUPPORTED_REGIONS:
        cc = country_code(region)
        if not cc:
            continue
        if not has_mobile_segment(region):
            continue
        name = name_of(region)
        continent = continent_of(region)
        out.append({
            "region": region,
            "name": name,
            "continent": continent,
            "continent_name": CONTINENTS.get(continent, {}).get("name", ""),
            "flag": flag_of(region),
            "cc": cc,
            "code": f"+{cc}",
            "lang": lang_of(region),
        })
    order = {k: i for i, k in enumerate(CONTINENTS)}
    out.sort(key=lambda x: (order.get(x["continent"], 99), x["name"]))
    return out


def group_by_continent(countries: list[dict] | None = None) -> list[dict]:
    """按七大洲分组，供前端渲染。"""
    if countries is None:
        countries = all_countries()
    buckets: dict[str, list[dict]] = {}
    for c in countries:
        buckets.setdefault(c["continent"], []).append(c)

    result = []
    for key, meta in CONTINENTS.items():
        items = buckets.get(key, [])
        if not items:
            continue
        result.append({
            "continent": key,
            "name": meta["name"],
            "en": meta["en"],
            "icon": meta["icon"],
            "count": len(items),
            "countries": items,
        })
    return result
