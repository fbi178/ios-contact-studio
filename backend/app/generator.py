# -*- coding: utf-8 -*-
"""随机联系人生成器：姓名（按国家/地区）+ 真实号段手机号。"""
from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass, field, asdict

import phonenumbers
from phonenumbers import PhoneNumberType, PhoneNumberFormat, PhoneMetadata

from .segment_sampler import RegexSampler, COUNTRY_META

# --------------------------------------------------------------------------
# 姓名池：覆盖主要区域，可用 Faker 补充，缺失时用内置池保证一定能生成
# --------------------------------------------------------------------------
NAME_POOLS: dict[str, dict[str, list[str]]] = {
    "zh": {
        "given": ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "军", "洋", "勇", "艳",
                  "杰", "娟", "涛", "明", "超", "秀英", "霞", "平", "刚", "桂英", "文",
                  "辉", "建华", "雪", "琳", "晨", "浩然", "子轩", "梓涵", "宇轩", "欣怡"],
        "family": ["王", "李", "张", "刘", "陈", "杨", "黄", "赵", "吴", "周", "徐", "孙",
                   "马", "朱", "胡", "郭", "何", "高", "林", "罗", "郑", "梁", "谢", "宋",
                   "唐", "许", "韩", "冯", "邓", "曹", "彭", "曾", "萧", "田", "董", "袁"],
    },
    "en": {
        "given": ["James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael",
                  "Linda", "David", "Elizabeth", "William", "Barbara", "Richard", "Susan",
                  "Joseph", "Jessica", "Thomas", "Sarah", "Charles", "Karen", "Daniel",
                  "Nancy", "Matthew", "Lisa", "Anthony", "Betty", "Mark", "Sandra"],
        "family": ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
                   "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
                   "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
                   "Lee", "Perez", "Thompson", "White", "Harris", "Sanchez", "Clark"],
    },
    "de": {
        "given": ["Lukas", "Anna", "Jonas", "Lea", "Leon", "Lena", "Felix", "Marie",
                  "Maximilian", "Sophie", "Paul", "Emma", "Elias", "Mia", "Noah", "Hannah",
                  "Ben", "Emilia", "Finn", "Charlotte"],
        "family": ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer", "Wagner",
                   "Becker", "Schulz", "Hoffmann", "Koch", "Richter", "Klein", "Wolf",
                   "Schröder", "Neumann", "Zimmermann", "Braun", "Krüger", "Hartmann"],
    },
    "fr": {
        "given": ["Jean", "Marie", "Pierre", "Sophie", "Michel", "Nathalie", "Alain",
                  "Isabelle", "Julien", "Camille", "Nicolas", "Julie", "Thomas", "Céline",
                  "Antoine", "Laura", "Florian", "Émilie"],
        "family": ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit",
                   "Durand", "Leroy", "Moreau", "Simon", "Laurent", "Lefebvre", "Michel",
                   "Garcia", "David", "Bertrand", "Roux"],
    },
    "ru": {
        "given": ["Александр", "Мария", "Дмитрий", "Анна", "Сергей", "Елена", "Андрей",
                  "Ольга", "Алексей", "Наталья", "Иван", "Ирина", "Михаил", "Татьяна"],
        "family": ["Иванов", "Смирнов", "Кузнецов", "Попов", "Соколов", "Лебедев", "Козлов",
                   "Новиков", "Морозов", "Волков", "Соловьёв", "Васильев", "Зайцев"],
    },
    "ja": {
        "given": ["蓮", "陽翔", "湊", "大翔", "樹", "悠真", "陽菜", "結衣", "芽依", "凛",
                  "葵", "紬", "陽斗", "颯太", "美咲"],
        "family": ["佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本", "中村", "小林",
                   "加藤", "吉田", "山田", "佐々木", "山口", "松本"],
    },
    "ko": {
        "given": ["민준", "서연", "지훈", "하은", "도윤", "서윤", "예준", "지우", "시우",
                  "수아", "주원", "하윤", "건우", "채원"],
        "family": ["김", "이", "박", "최", "정", "강", "조", "윤", "장", "임", "한", "오",
                   "서", "신", "권"],
    },
    "ar": {
        "given": ["محمد", "أحمد", "علي", "فاطمة", "عائشة", "عمر", "خالد", "سارة", "يوسف",
                  "نورة", "عبدالله", "مريم", "سلطان", "ليلى"],
        "family": ["العتيبي", "القحطاني", "الشمري", "الحربي", "المطيري", "الدوسري",
                   "العمري", "الزهراني", "الغامدي", "السبيعي"],
    },
    "hi": {
        "given": ["राहुल", "प्रिया", "अमित", "सुनीता", "विकास", "अंजलि", "रोहित",
                  "कविता", "संदीप", "नेहा", "अर्जुन", "पूजा"],
        "family": ["शर्मा", "वर्मा", "गुप्ता", "सिंह", "यादव", "मिश्रा", "चौहान",
                   "पटेल", "राव", "दास"],
    },
    "th": {
        "given": ["สมชาย", "สมหญิง", "ธนากร", "ณัฐพล", "ปรีชา", "อารีย์", "กิตติ",
                  "ศิริพร", "วรรณา", "ปิยะ"],
        "family": ["ใจดี", "ศรีสุข", "รักไทย", "ทองดี", "แสนสุข", "วงศ์ไทย", "บุญมี"],
    },
    "vi": {
        "given": ["Anh", "Bình", "Chi", "Dũng", "Hà", "Hùng", "Lan", "Linh", "Minh",
                  "Nam", "Phương", "Quân", "Thảo", "Tuấn", "Vy"],
        "family": ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ",
                   "Võ", "Đặng", "Bùi", "Đỗ"],
    },
    "id": {
        "given": ["Budi", "Siti", "Agus", "Dewi", "Rizky", "Putri", "Andi", "Ayu",
                  "Bayu", "Indah", "Dimas", "Sari"],
        "family": ["Santoso", "Wijaya", "Saputra", "Nugroho", "Pratama", "Hidayat",
                   "Setiawan", "Kurniawan", "Susanto", "Halim"],
    },
    "tr": {
        "given": ["Mehmet", "Ayşe", "Mustafa", "Fatma", "Ahmet", "Emine", "Hüseyin",
                  "Zeynep", "Ali", "Elif", "Can", "Selin"],
        "family": ["Yılmaz", "Kaya", "Demir", "Şahin", "Çelik", "Yıldız", "Yıldırım",
                   "Öztürk", "Aydın", "Özdemir"],
    },
    "es": {
        "given": ["José", "María", "Carlos", "Ana", "Juan", "Lucía", "Miguel", "Sofía",
                  "Diego", "Valentina", "Javier", "Camila"],
        "family": ["García", "Rodríguez", "González", "Fernández", "López", "Martínez",
                   "Sánchez", "Pérez", "Gómez", "Ruiz", "Díaz", "Torres"],
    },
    "pt": {
        "given": ["João", "Maria", "Pedro", "Ana", "Lucas", "Beatriz", "Gabriel",
                  "Juliana", "Rafael", "Larissa", "Thiago", "Camila"],
        "family": ["Silva", "Santos", "Oliveira", "Souza", "Lima", "Pereira", "Costa",
                   "Ferreira", "Almeida", "Rodrigues"],
    },
    "it": {
        "given": ["Luca", "Giulia", "Marco", "Sofia", "Alessandro", "Chiara", "Matteo",
                  "Francesca", "Davide", "Aurora"],
        "family": ["Rossi", "Russo", "Ferrari", "Esposito", "Bianchi", "Romano",
                   "Colombo", "Ricci", "Marino", "Greco"],
    },
    "nl": {
        "given": ["Daan", "Emma", "Sem", "Julia", "Lucas", "Sophie", "Milan", "Lotte"],
        "family": ["de Jong", "Jansen", "de Vries", "van den Berg", "van Dijk", "Bakker",
                   "Visser", "Smit"],
    },
    "pl": {
        "given": ["Jakub", "Zuzanna", "Szymon", "Julia", "Antoni", "Maja", "Jan", "Zofia"],
        "family": ["Nowak", "Kowalski", "Wiśniewski", "Wójcik", "Kowalczyk", "Kamiński",
                   "Lewandowski", "Zieliński"],
    },
    "el": {
        "given": ["Γιώργος", "Μαρία", "Νίκος", "Ελένη", "Κώστας", "Σοφία"],
        "family": ["Παπαδόπουλος", "Οικονόμου", "Νικολάου", "Δημητρίου", "Αντωνίου"],
    },
    "he": {
        "given": ["יוסי", "שרה", "דוד", "רחל", "אבי", "מיכל"],
        "family": ["כהן", "לוי", "מזרחי", "פרץ", "ביטון", "דהן"],
    },
    "uk": {
        "given": ["Олександр", "Марія", "Іван", "Олена", "Андрій", "Софія"],
        "family": ["Шевченко", "Коваленко", "Бондаренко", "Ткаченко", "Мельник"],
    },
    "sv": {
        "given": ["Erik", "Anna", "Lars", "Maria", "Karl", "Elin"],
        "family": ["Andersson", "Johansson", "Karlsson", "Nilsson", "Eriksson", "Larsson"],
    },
    "da": {
        "given": ["Peter", "Mette", "Lars", "Helle", "Mads", "Sofie"],
        "family": ["Nielsen", "Jensen", "Hansen", "Pedersen", "Andersen"],
    },
    "no": {
        "given": ["Ole", "Ingrid", "Knut", "Kari", "Sindre", "Astrid"],
        "family": ["Hansen", "Johansen", "Olsen", "Larsen", "Andersen"],
    },
    "fi": {
        "given": ["Juhani", "Aino", "Matti", "Eeva", "Pekka", "Liisa"],
        "family": ["Korhonen", "Virtanen", "Mäkinen", "Nieminen", "Mäkelä"],
    },
    "cs": {
        "given": ["Jakub", "Tereza", "Jan", "Eliška", "Tomáš", "Anna"],
        "family": ["Novák", "Svoboda", "Dvořák", "Černý", "Procházka"],
    },
    "sw": {  # 非洲英语区兜底
        "given": ["Amina", "Joseph", "Grace", "Daniel", "Fatima", "Peter", "Halima",
                  "Samuel", "Zainab", "David"],
        "family": ["Okafor", "Mwangi", "Adeyemi", "Ochieng", "Mensah", "Dlamini",
                   "Abebe", "Kone", "Ndlovu", "Osei"],
    },
}

# --- 补充语言池（覆盖其余国家） ---
NAME_POOLS.update({
    "ms": {
        "given": ["Ahmad", "Siti", "Muhammad", "Nur", "Aisyah", "Ismail",
                  "Farah", "Hakim", "Zara", "Amir", "Liyana", "Danish"],
        "family": ["Abdullah", "Ibrahim", "Hassan", "Rahman", "Yusof",
                   "Osman", "Zainal", "Hamid", "Salleh", "Hashim"],
    },
    "fa": {
        "given": ["\u0639\u0644\u06cc", "\u0641\u0627\u0637\u0645\u0647",
                  "\u0631\u0636\u0627", "\u0645\u0631\u06cc\u0645",
                  "\u062d\u0633\u06cc\u0646", "\u0632\u0647\u0631\u0627"],
        "family": ["\u0627\u062d\u0645\u062f\u06cc",
                   "\u0631\u0636\u0627\u06cc\u06cc",
                   "\u0645\u062d\u0645\u062f\u06cc",
                   "\u062d\u0633\u06cc\u0646\u06cc",
                   "\u06a9\u0631\u06cc\u0645\u06cc"],
    },
    "is": {
        "given": ["J\u00f3n", "Gu\u00f0r\u00fan", "Sigur\u00f0ur", "Anna",
                  "Bj\u00f6rn", "Krist\u00edn", "\u00d3lafur", "Helga"],
        "family": ["J\u00f3nsson", "Gu\u00f0mundsd\u00f3ttir", "Sigur\u00f0sson",
                   "J\u00f3nsd\u00f3ttir", "Bj\u00f6rnsson", "Halld\u00f3rsd\u00f3ttir"],
    },
    "hu": {
        "given": ["L\u00e1szl\u00f3", "M\u00e1ria", "Istv\u00e1n",
                  "Erzs\u00e9bet", "J\u00f3zsef", "Katalin", "Zolt\u00e1n"],
        "family": ["Nagy", "Kov\u00e1cs", "T\u00f3th", "Szab\u00f3",
                   "Horv\u00e1th", "Varga", "Kiss", "Moln\u00e1r"],
    },
    "ro": {
        "given": ["Andrei", "Maria", "Ion", "Elena", "Alexandru", "Ana",
                  "Mihai", "Ioana", "Cristian", "Diana"],
        "family": ["Popescu", "Ionescu", "Popa", "Roman", "Stoica", "Stan",
                   "Dumitru", "Radu", "Munteanu", "Constantin"],
    },
    "bg": {
        "given": ["\u0413\u0435\u043e\u0440\u0433\u0438",
                  "\u041c\u0430\u0440\u0438\u044f",
                  "\u0418\u0432\u0430\u043d",
                  "\u0415\u043b\u0435\u043d\u0430",
                  "\u0414\u0438\u043c\u0438\u0442\u044a\u0440"],
        "family": ["\u0418\u0432\u0430\u043d\u043e\u0432",
                   "\u041f\u0435\u0442\u0440\u043e\u0432",
                   "\u0414\u0438\u043c\u0438\u0442\u0440\u043e\u0432",
                   "\u0421\u0442\u043e\u044f\u043d\u043e\u0432",
                   "\u0422\u043e\u0434\u043e\u0440\u043e\u0432"],
    },
    "hr": {
        "given": ["Ivan", "Ana", "Marko", "Marija", "Luka", "Petra"],
        "family": ["Horvat", "Kova\u010devi\u0107", "Babi\u0107",
                   "Mari\u0107", "Juri\u0107", "Novak"],
    },
    "sl": {
        "given": ["Luka", "Nina", "Marko", "Eva", "Jan", "Maja"],
        "family": ["Novak", "Horvat", "Kova\u010di\u010d", "Krajnc",
                   "Zupan", "Mlakar"],
    },
    "sr": {
        "given": ["\u041c\u0430\u0440\u043a\u043e",
                  "\u0410\u043d\u0430",
                  "\u041d\u0438\u043a\u043e\u043b\u0430"],
        "family": ["\u0408\u043e\u0432\u0430\u043d\u043e\u0432\u0438\u045b",
                   "\u041f\u0435\u0442\u0440\u043e\u0432\u0438\u045b",
                   "\u041d\u0438\u043a\u043e\u043b\u0438\u045b"],
    },
    "mk": {
        "given": ["\u041c\u0430\u0440\u043a\u043e",
                  "\u0410\u043d\u0430",
                  "\u0421\u0442\u0435\u0444\u0430\u043d"],
        "family": ["\u0421\u0442\u043e\u0458\u0430\u043d\u043e\u0432",
                   "\u0408\u043e\u0432\u0430\u043d\u043e\u0432",
                   "\u041d\u0438\u043a\u043e\u043b\u043e\u0432"],
    },
    "sq": {
        "given": ["Arben", "Elira", "Besnik", "Alma", "Dritan", "Dorina"],
        "family": ["Hoxha", "Shehu", "Muca", "Krasniqi", "Berisha", "Gashi"],
    },
    "lt": {
        "given": ["Tomas", "R\u016bta", "Marius", "Egl\u0117", "Darius", "Greta"],
        "family": ["Kazlauskas", "Petrauskas", "Jankauskas",
                   "Stankevi\u010dius", "Vasiliauskas", "\u017dukauskas"],
    },
    "lv": {
        "given": ["J\u0101nis", "Anna", "Andris", "L\u012bga",
                  "M\u0101rti\u0146\u0161", "El\u012bna"],
        "family": ["B\u0113rzi\u0146\u0161", "Kalni\u0146\u0161", "Ozols",
                   "Jansons", "Liepa", "Krasti\u0146\u0161"],
    },
    "et": {
        "given": ["Jaan", "Maria", "Andres", "Kadri", "Toomas", "Liisa"],
        "family": ["Tamm", "Saar", "Sepp", "Kask", "M\u00e4gi", "Rebane"],
    },
    "ka": {
        "given": ["\u10d2\u10d8\u10dd\u10e0\u10d2\u10d8",
                  "\u10dc\u10d8\u10dc\u10dd",
                  "\u10da\u10d4\u10d5\u10d0\u10dc"],
        "family": ["\u10d1\u10d4\u10e0\u10d8\u10eb\u10d4",
                   "\u10d2\u10d4\u10da\u10d0\u10e8\u10d5\u10d8\u10da\u10d8"],
    },
    "hy": {
        "given": ["\u0531\u0580\u0574\u0565\u0576",
                  "\u0531\u0576\u0561\u0570\u056b\u057f",
                  "\u0534\u0561\u057e\u056b\u0569"],
        "family": ["\u0540\u0561\u0580\u0578\u0582\u0569\u0575\u0578\u0582\u0576\u0575\u0561\u0576",
                   "\u054d\u0561\u0580\u0563\u057d\u0575\u0561\u0576"],
    },
    "mn": {
        "given": ["\u0411\u0430\u0442\u0431\u0430\u044f\u0440",
                  "\u0421\u0430\u0440\u0430\u043d\u0433\u044d\u0440\u044d\u043b",
                  "\u0413\u0430\u043d\u0431\u0430\u0442"],
        "family": ["\u0411\u0430\u0442\u0431\u0430\u044f\u0440",
                   "\u0414\u043e\u0440\u0436",
                   "\u042d\u0440\u0434\u044d\u043d\u044d"],
    },
    "my": {
        "given": ["Aung", "Thant", "Zaw", "Myat", "Htun", "Kyi"],
        "family": ["Aung", "Kyaw", "Soe", "Min", "Win", "Lin"],
    },
    "km": {
        "given": ["Sovann", "Li", "Dara", "Piseth", "Chan"],
        "family": ["Sok", "Chan", "Lim", "Heng", "Keo"],
    },
    "lo": {
        "given": ["Somsak", "Nang", "Suli", "Van", "Kham"],
        "family": ["Sisavanh", "Phom", "Vong", "Xai", "Chan"],
    },
    "ne": {
        "given": ["\u0930\u093e\u092e", "\u0938\u0940\u0924\u093e"],
        "family": ["\u0936\u094d\u0930\u0947\u0937\u094d\u0920",
                   "\u0925\u093e\u092a\u093e"],
    },
    "si": {
        "given": ["Sunil", "Nimal", "Kamal", "Sarath", "Anura"],
        "family": ["Perera", "Fernando", "Silva", "Jayasuriya", "Wickramasinghe"],
    },
})


REGION_TO_LANG: dict[str, str] = {
    "CN": "zh", "HK": "zh", "MO": "zh", "TW": "zh", "SG": "zh",
    "US": "en", "CA": "en", "GB": "en", "AU": "en", "NZ": "en", "IE": "en",
    "IN": "hi", "PK": "en", "BD": "hi",
    "DE": "de", "AT": "de", "CH": "de",
    "FR": "fr", "BE": "nl",
    "IT": "it", "ES": "es", "PT": "pt", "BR": "pt", "MX": "es", "AR": "es",
    "CL": "es", "CO": "es", "PE": "es",
    "RU": "ru", "UA": "uk", "TR": "tr", "JP": "ja", "KR": "ko",
    "ID": "id", "MY": "id", "TH": "th", "VN": "vi", "PH": "en", "MM": "en",
    "KH": "en", "SA": "ar", "AE": "ar", "QA": "ar", "KW": "ar", "EG": "ar",
    "MA": "ar", "IL": "he",
    "NG": "sw", "KE": "sw", "ZA": "sw", "GH": "sw", "ET": "sw",
    "NL": "nl", "PL": "pl", "SE": "sv", "NO": "no", "DK": "da", "FI": "fi",
    "GR": "el", "CZ": "cs",
}

MAIL_DOMAINS = ["gmail.com", "outlook.com", "yahoo.com", "hotmail.com", "icloud.com",
                "qq.com", "163.com", "mail.com", "protonmail.com"]


# --------------------------------------------------------------------------
@dataclass
class SegmentInfo:
    region: str
    country_code: int
    pattern: str
    example: str


@dataclass
class GenOptions:
    regions: list[str] = field(default_factory=lambda: ["CN"])
    count: int = 50
    count_mode: str = "total"          # total | per_region
    number_type: str = "mobile"        # mobile | any
    carrier_prefix: str = ""           # 号码前缀过滤，如 131
    with_email: bool = False
    with_company: bool = False
    with_note: bool = True
    seed: int | None = None
    unique: bool = True


@dataclass
class Contact:
    uid: str
    first_name: str
    last_name: str
    display_name: str
    region: str
    country_code: str
    national: str
    e164: str
    international: str
    phone_raw: str
    email: str = ""
    company: str = ""
    title: str = ""
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class ContactGenerator:
    def __init__(self, opts: GenOptions):
        self.opts = opts
        self.rng = random.Random(opts.seed)

    # ---------------- 号段 ----------------
    def _mobile_pattern(self, region: str) -> str | None:
        """取该地区的号码正则。

        号码类型说明：
        * mobile —— 只用 mobile 正则，落在真实运营商手机号段内
        * any    —— 用 general_desc（任意有效号），但**必须**有 mobile 正则兜底校验，
                    否则会采出 161/165 这类不在手机号段内的号
        """
        try:
            md = PhoneMetadata.metadata_for_region(region)
        except Exception:
            md = None
        if md is None:
            return None
        desc = None
        if self.opts.number_type == "any":
            desc = md.general_desc if hasattr(md, "general_desc") else None
        if desc is None:
            desc = md.mobile if hasattr(md, "mobile") else None
        if desc is None or not getattr(desc, "national_number_pattern", None):
            return None
        pat = desc.national_number_pattern
        # 绝不做分支截断：截断后的正则会产生越界号码。
        # 真正需要保护的是"超长正则导致的正则引擎压力"，用 mobile 兜底即可。
        return pat

    def segment_of(self, region: str) -> SegmentInfo | None:
        pat = self._mobile_pattern(region)
        if not pat:
            return None
        cc = phonenumbers.country_code_for_region(region)
        return SegmentInfo(region=region, country_code=cc, pattern=pat[:180] + ("..." if len(pat) > 180 else ""),
                           example=(f"+{cc}" if cc else ""))

    # ---------------- 姓名 ----------------
    def _names(self, region: str) -> tuple[str, str]:
        lang = REGION_TO_LANG.get(region, "en")
        pool = NAME_POOLS.get(lang) or NAME_POOLS["en"]
        if lang == "zh":
            fam = self.rng.choice(pool["family"])
            giv = self.rng.choice(pool["given"])
            return giv, fam
        giv = self.rng.choice(pool["given"])
        fam = self.rng.choice(pool["family"])
        return giv, fam

    @staticmethod
    def _display(first: str, last: str, region: str) -> str:
        if REGION_TO_LANG.get(region) in ("zh", "ja", "ko"):
            return f"{last}{first}"
        return f"{first} {last}"

    # ---------------- 号码 ----------------
    def _sample_number(self, region: str) -> phonenumbers.PhoneNumber | None:
        pat = self._mobile_pattern(region)
        if not pat:
            return None
        sampler = RegexSampler(pat, self.rng)
        cc = phonenumbers.country_code_for_region(region)
        prefix = self.opts.carrier_prefix.strip()

        # 无条件取出 mobile 正则做二次校验。
        # 原因：general_desc（"任意有效号"）里的分支如 CN 的 `1\d{10}`
        # 会产出 161/165 这种"格式过得去但不在手机号段内"的号。
        mobile_pat = None
        try:
            mobile_pat = PhoneMetadata.metadata_for_region(region).mobile.national_number_pattern
        except Exception:
            mobile_pat = None

        for _ in range(400):
            try:
                national = sampler.sample()
            except Exception:
                continue
            if prefix and not national.startswith(prefix):
                continue
            if mobile_pat and not re.fullmatch(mobile_pat, national):
                continue
            candidate = f"+{cc}{national}"
            try:
                num = phonenumbers.parse(candidate, None)
            except Exception:
                continue
            if phonenumbers.is_valid_number(num):
                return num

        # 兜底：只用手机类型的官方示例号，且必须通过有效性与前缀检查
        for ptype in (PhoneNumberType.MOBILE,
                      PhoneNumberType.FIXED_LINE_OR_MOBILE):
            ex = phonenumbers.example_number_for_type(region, ptype)
            if ex is None:
                continue
            if not phonenumbers.is_valid_number(ex):
                continue
            if mobile_pat and not re.fullmatch(mobile_pat, str(ex.national_number)):
                continue
            if prefix and not str(ex.national_number).startswith(prefix):
                continue
            return ex
        return None

    # ---------------- 生成 ----------------
    def generate(self) -> list[Contact]:
        regions = [r for r in self.opts.regions if r]
        if not regions:
            regions = ["CN"]
        if self.opts.count_mode == "per_region":
            plan = [(r, max(0, self.opts.count)) for r in regions]
        else:
            total = max(0, self.opts.count)
            per = total // len(regions)
            rem = total % len(regions)
            plan = [(r, per + (1 if i < rem else 0)) for i, r in enumerate(regions)]

        seen_phones: set[str] = set()
        seen_keys: dict[str, int] = {}
        out: list[Contact] = []
        for region, n in plan:
            produced = 0
            attempts = 0
            # 重试上限：正常每条 1 次即可；前缀过滤过严时才需要多次
            max_attempts = max(60, n * 30)
            while produced < n and attempts < max_attempts:
                attempts += 1
                num = self._sample_number(region)
                if num is None:
                    continue
                # 最终守门：无效号码决不流出
                if not phonenumbers.is_valid_number(num):
                    continue
                e164 = phonenumbers.format_number(num, PhoneNumberFormat.E164)
                if self.opts.unique and e164 in seen_phones:
                    continue
                seen_phones.add(e164)
                first, last = self._names(region)
                display = self._display(first, last, region)
                if self.opts.unique:
                    k = display
                    seen_keys[k] = seen_keys.get(k, 0) + 1
                    if seen_keys[k] > 1:
                        display = f"{display} {seen_keys[k]}"
                produced += 1
                cc = f"+{num.country_code}"
                email = ""
                if self.opts.with_email:
                    email = _make_email(self.rng)
                company = ""
                title = ""
                if self.opts.with_company:
                    company = _make_company(self.rng)
                    title = self.rng.choice(JOB_TITLES)
                note = "iOS 通讯录工具生成" if self.opts.with_note else ""
                out.append(Contact(
                    uid=str(uuid.uuid4()).upper(),
                    first_name=first,
                    last_name=last,
                    display_name=display,
                    region=region,
                    country_code=cc,
                    national=phonenumbers.format_number(num, PhoneNumberFormat.NATIONAL),
                    e164=e164,
                    international=phonenumbers.format_number(num, PhoneNumberFormat.INTERNATIONAL),
                    phone_raw=phonenumbers.format_number(num, PhoneNumberFormat.E164),
                    email=email,
                    company=company,
                    title=title,
                    note=note,
                ))
        return out


# ===========================================================================
# 邮箱 / 公司 / 职位 生成（模块级，供 ContactGenerator 内部调用）
# ===========================================================================
# 邮箱前缀用独立英文名池：不从中/俄/日文姓名音译，
# 否则 slug 会变成乱码或超长串。这更接近真人的注册习惯。
_EMAIL_GIVEN = [
    "james", "john", "robert", "michael", "william", "david", "richard",
    "joseph", "thomas", "charles", "daniel", "matthew", "anthony", "mark",
    "donald", "steven", "paul", "andrew", "joshua", "kenneth", "kevin",
    "brian", "george", "edward", "ronald", "timothy", "jason", "jeffrey",
    "ryan", "jacob", "gary", "nicholas", "eric", "jonathan", "stephen",
    "mary", "patricia", "jennifer", "linda", "elizabeth", "barbara",
    "susan", "jessica", "sarah", "karen", "nancy", "lisa", "margaret",
    "betty", "sandra", "ashley", "dorothy", "kimberly", "emily", "donna",
    "michelle", "carol", "amanda", "melissa", "deborah", "stephanie",
    "rebecca", "laura", "sharon", "cynthia", "kathleen", "amy", "angela",
]
_EMAIL_FAMILY = [
    "smith", "johnson", "williams", "brown", "jones", "garcia", "miller",
    "davis", "rodriguez", "martinez", "hernandez", "lopez", "gonzalez",
    "wilson", "anderson", "thomas", "taylor", "moore", "jackson", "martin",
    "lee", "perez", "thompson", "white", "harris", "sanchez", "clark",
    "ramirez", "lewis", "robinson", "walker", "young", "allen", "king",
    "wright", "scott", "torres", "nguyen", "hill", "flores", "green",
    "adams", "nelson", "baker", "hall", "rivera", "campbell", "mitchell",
    "carter", "roberts", "phillips", "evans", "turner", "parker", "collins",
]

_COMPANY_BRANDS = [
    "Apex", "Aurora", "Beacon", "Bridge", "Bright", "Cardinal", "Cedar",
    "Cobalt", "Compass", "Crescent", "Crystal", "Delta", "Eagle",
    "Easton", "Emerald", "Everest", "Falcon", "Fortis", "Granite",
    "Harbor", "Helix", "Horizon", "Ironwood", "Ivory", "Juniper",
    "Keystone", "Lakeside", "Lantern", "Lighthouse", "Lumen", "Maple",
    "Meridian", "Momentum", "Monarch", "Northwind", "Nova", "Oakline",
    "Orion", "Pacific", "Pinnacle", "Pioneer", "Quantum", "Quarry",
    "Radiant", "Redstone", "Ridgeline", "Sapphire", "Sentinel",
    "Silverline", "Skyline", "Solaris", "Stellar", "Summit", "Sunrise",
    "Terra", "Thrive", "Titan", "Trailhead", "Triumph", "Unity",
    "Vanguard", "Vertex", "Vista", "Westfield", "Willow", "Zenith",
]
_COMPANY_INDUSTRIES = [
    "Solutions", "Systems", "Technologies", "Logistics", "Trading",
    "Consulting", "Industries", "Holdings", "Partners", "Dynamics",
    "Networks", "Engineering", "Analytics", "Ventures", "Enterprises",
    "Services", "Manufacturing", "Capital", "Media", "Digital",
    "Robotics", "Materials", "Energy", "Healthcare", "Foods",
]
_COMPANY_SUFFIXES = ["Inc.", "LLC", "Ltd.", "Group", "International"]

JOB_TITLES = [
    "Account Manager", "Sales Director", "Operations Manager",
    "Software Engineer", "Product Manager", "Marketing Specialist",
    "Business Analyst", "Project Coordinator", "Customer Success Manager",
    "Finance Manager", "HR Specialist", "Supply Chain Analyst",
    "Regional Director", "Technical Lead", "Data Analyst",
    "Quality Assurance Engineer", "Business Development Manager",
    "Administrative Assistant", "Senior Consultant", "Logistics Coordinator",
]


def _make_email(rng: random.Random) -> str:
    """生成像真人注册的邮箱。

    形态分布（贴近真实用户习惯）：
      · first.last / first_last / firstlast   ~68%
      · f.last（首字母缩写）                    ~12%
      · last.first（姓在前）                    ~20%
    其中 60% 带数字后缀（小数字或年份），40% 纯字母。
    前缀一律取英文名池，避免中文/俄文音译成乱码。
    """
    f = rng.choice(_EMAIL_GIVEN)
    l = rng.choice(_EMAIL_FAMILY)

    r = rng.random()
    if r < 0.12:
        base = f[0] + rng.choice([".", ""]) + l
    elif r < 0.32:
        base = l + rng.choice([".", "_", ""]) + f
    else:
        base = f + rng.choice([".", "_", "", ".", "_", ""]) + l

    if rng.random() < 0.60:
        style = rng.random()
        if style < 0.40:
            base += str(rng.randint(1, 99))
        elif style < 0.65:
            base += str(rng.randint(1960, 2010))
        elif style < 0.85:
            base += str(rng.randint(100, 9999))
        else:
            base += str(rng.randint(1, 999))

    return f"{base}@{rng.choice(MAIL_DOMAINS)}"


def _make_company(rng: random.Random) -> str:
    """生成英文标准企业名。

    结构分布：
      · 品牌 + 行业          60%   Apex Solutions
      · 品牌 + 行业 + 后缀    25%   Apex Solutions Inc.
      · 品牌 + 后缀          15%   Apex Group
    """
    brand = rng.choice(_COMPANY_BRANDS)
    industry = rng.choice(_COMPANY_INDUSTRIES)
    suffix = rng.choice(_COMPANY_SUFFIXES)

    r = rng.random()
    if r < 0.60:
        return f"{brand} {industry}"
    if r < 0.85:
        return f"{brand} {industry} {suffix}"
    return f"{brand} {suffix}"
