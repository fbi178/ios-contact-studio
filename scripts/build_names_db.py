# -*- coding: utf-8 -*-
"""
build_names_db.py —— 生成姓名/邮箱/公司数据包（给 iOS 用）
=======================================================
要求：姓名、邮箱、公司名必须随机生成，不能复用固定模板。

扩充策略：
  · 姓名池：在现有 49 语种基础上，每个语种补到 40 个名 + 40 个姓
  · 邮箱：英文名池 + 姓池各 200，组合空间约 4 万
  · 公司：品牌 200 + 行业 40 + 后缀 8，组合约 6.4 万
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, r"D:\AI\ios通讯录工具")
sys.stdout.reconfigure(encoding="utf-8")

from backend.app import generator as G  # noqa: E402
from backend.app.countries import all_countries, lang_of  # noqa: E402

# ---------------------------------------------------------------------------
# 扩充：每个语种再补一批常见姓名
# ---------------------------------------------------------------------------
EXTRA = {
    "zh": {
        "given": ["子涵", "欣怡", "梓萱", "雨桐", "诗涵", "思远", "俊杰", "嘉豪",
                  "天宇", "志强", "建国", "秀兰", "桂芳", "丽华", "淑芬", "玉梅",
                  "海燕", "红梅", "春梅", "小燕", "文博", "新宇", "浩宇", "梓豪",
                  "梦琪", "雅静", "雨欣", "婉婷", "晨曦", "静怡", "书瑶", "梦瑶"],
        "family": ["黄", "孙", "马", "朱", "胡", "郭", "何", "高", "林", "罗",
                   "郑", "梁", "谢", "宋", "唐", "许", "韩", "冯", "邓", "曹",
                   "彭", "曾", "肖", "田", "董", "袁", "潘", "蒋", "蔡", "余",
                   "杜", "叶", "程", "苏", "魏", "吕", "丁", "任", "沈", "姚"],
    },
    "en": {
        "given": ["Oliver", "Emma", "Liam", "Ava", "Noah", "Isabella", "Ethan",
                  "Mia", "Lucas", "Charlotte", "Mason", "Amelia", "Logan",
                  "Harper", "Elijah", "Evelyn", "Aiden", "Abigail", "Jack",
                  "Emily", "Owen", "Ella", "Caleb", "Avery", "Ryan", "Scarlett",
                  "Nathan", "Grace", "Isaac", "Chloe", "Luke", "Victoria",
                  "Henry", "Riley", "Dylan", "Aria", "Leo", "Lily", "Adam",
                  "Hannah"],
        "family": ["Walker", "Young", "Allen", "King", "Wright", "Scott",
                   "Torres", "Nguyen", "Hill", "Flores", "Green", "Adams",
                   "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
                   "Carter", "Roberts", "Phillips", "Evans", "Turner", "Parker",
                   "Collins", "Edwards", "Stewart", "Morris", "Murphy", "Cook",
                   "Rogers", "Morgan", "Peterson", "Cooper", "Reed", "Bailey",
                   "Bell", "Kelly", "Howard", "Ward"],
    },
    "de": {
        "given": ["Lukas", "Anna", "Jonas", "Lea", "Leon", "Lena", "Felix",
                  "Marie", "Maximilian", "Sophie", "Paul", "Emma", "Elias",
                  "Mia", "Noah", "Hannah", "Ben", "Emilia", "Finn", "Charlotte",
                  "Louis", "Amelie", "Moritz", "Johanna", "David", "Greta",
                  "Julian", "Lina", "Niklas", "Clara"],
        "family": ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer",
                   "Wagner", "Becker", "Schulz", "Hoffmann", "Koch", "Richter",
                   "Klein", "Wolf", "Schröder", "Neumann", "Zimmermann", "Braun",
                   "Krüger", "Hartmann", "Lange", "Werner", "Lehmann", "Köhler",
                   "Maier", "König", "Huber", "Kaiser", "Fuchs", "Peters"],
    },
    "fr": {
        "given": ["Jean", "Marie", "Pierre", "Sophie", "Michel", "Nathalie",
                  "Alain", "Isabelle", "Julien", "Camille", "Nicolas", "Julie",
                  "Thomas", "Céline", "Antoine", "Laura", "Florian", "Émilie",
                  "Alexandre", "Manon", "Maxime", "Chloé", "Lucas", "Léa",
                  "Hugo", "Inès", "Théo", "Jade"],
        "family": ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard",
                   "Petit", "Durand", "Leroy", "Moreau", "Simon", "Laurent",
                   "Lefebvre", "Michel", "Garcia", "David", "Bertrand", "Roux",
                   "Vincent", "Fournier", "Morel", "Girard", "André", "Mercier",
                   "Blanc", "Guerin", "Muller", "Henry"],
    },
    "ru": {
        "given": ["Александр", "Мария", "Дмитрий", "Анна", "Сергей", "Елена",
                  "Андрей", "Ольга", "Алексей", "Наталья", "Иван", "Ирина",
                  "Михаил", "Татьяна", "Николай", "Светлана", "Павел", "Екатерина",
                  "Максим", "Юлия", "Владимир", "Анастасия", "Роман", "Вера"],
        "family": ["Иванов", "Смирнов", "Кузнецов", "Попов", "Соколов",
                   "Лебедев", "Козлов", "Новиков", "Морозов", "Волков",
                   "Соловьёв", "Васильев", "Зайцев", "Павлов", "Семёнов",
                   "Голубев", "Виноградов", "Богданов", "Воробьёв", "Фёдоров",
                   "Михайлов", "Беляев", "Тарасов", "Белов"],
    },
    "ja": {
        "given": ["蓮", "陽翔", "湊", "大翔", "樹", "悠真", "陽菜", "結衣",
                  "芽依", "凛", "葵", "紬", "陽斗", "颯太", "美咲", "愛莉",
                  "結菜", "莉子", "心春", "咲良", "悠人", "海翔", "蒼空", "楓"],
        "family": ["佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本",
                   "中村", "小林", "加藤", "吉田", "山田", "佐々木", "山口",
                   "松本", "井上", "木村", "林", "斎藤", "清水", "山崎",
                   "森", "池田", "橋本"],
    },
    "ko": {
        "given": ["민준", "서연", "지훈", "하은", "도윤", "서윤", "예준",
                  "지우", "시우", "수아", "주원", "하윤", "건우", "채원",
                  "우진", "지아", "선우", "다은", "연우", "유나"],
        "family": ["김", "이", "박", "최", "정", "강", "조", "윤", "장", "임",
                   "한", "오", "서", "신", "권", "황", "안", "송", "류", "홍"],
    },
    "ar": {
        "given": ["محمد", "أحمد", "علي", "فاطمة", "عائشة", "عمر", "خالد",
                  "سارة", "يوسف", "نورة", "عبدالله", "مريم", "سلطان", "ليلى",
                  "حسن", "هند", "إبراهيم", "دانة", "فهد", "رنا"],
        "family": ["العتيبي", "القحطاني", "الشمري", "الحربي", "المطيري",
                   "الدوسري", "العمري", "الزهراني", "الغامدي", "السبيعي",
                   "الشهري", "البقمي", "المالكي", "الجهني", "العنزي"],
    },
    "es": {
        "given": ["José", "María", "Carlos", "Ana", "Juan", "Lucía", "Miguel",
                  "Sofía", "Diego", "Valentina", "Javier", "Camila", "Alejandro",
                  "Isabella", "Daniel", "Martina", "Pablo", "Paula", "Sergio",
                  "Daniela", "Adrián", "Carmen"],
        "family": ["García", "Rodríguez", "González", "Fernández", "López",
                   "Martínez", "Sánchez", "Pérez", "Gómez", "Ruiz", "Díaz",
                   "Torres", "Ramírez", "Flores", "Jiménez", "Moreno",
                   "Álvarez", "Romero", "Alonso", "Gutiérrez", "Navarro",
                   "Domínguez"],
    },
    "pt": {
        "given": ["João", "Maria", "Pedro", "Ana", "Lucas", "Beatriz", "Gabriel",
                  "Juliana", "Rafael", "Larissa", "Thiago", "Camila", "Bruno",
                  "Fernanda", "Felipe", "Amanda", "Gustavo", "Mariana"],
        "family": ["Silva", "Santos", "Oliveira", "Souza", "Lima", "Pereira",
                   "Costa", "Ferreira", "Almeida", "Rodrigues", "Carvalho",
                   "Gomes", "Martins", "Araújo", "Ribeiro", "Barbosa",
                   "Rocha", "Dias"],
    },
    "it": {
        "given": ["Luca", "Giulia", "Marco", "Sofia", "Alessandro", "Chiara",
                  "Matteo", "Francesca", "Davide", "Aurora", "Lorenzo", "Giorgia",
                  "Andrea", "Martina", "Simone", "Sara", "Federico", "Elena"],
        "family": ["Rossi", "Russo", "Ferrari", "Esposito", "Bianchi", "Romano",
                   "Colombo", "Ricci", "Marino", "Greco", "Bruno", "Gallo",
                   "Conti", "De Luca", "Mancini", "Costa", "Giordano", "Rizzo"],
    },
    "tr": {
        "given": ["Mehmet", "Ayşe", "Mustafa", "Fatma", "Ahmet", "Emine",
                  "Hüseyin", "Zeynep", "Ali", "Elif", "Can", "Selin", "Mert",
                  "Deniz", "Emre", "Merve", "Burak", "Esra", "Onur", "Büşra"],
        "family": ["Yılmaz", "Kaya", "Demir", "Şahin", "Çelik", "Yıldız",
                   "Yıldırım", "Öztürk", "Aydın", "Özdemir", "Arslan", "Doğan",
                   "Kılıç", "Aslan", "Çetin", "Kara", "Koç", "Kurt"],
    },
    "vi": {
        "given": ["Anh", "Bình", "Chi", "Dũng", "Hà", "Hùng", "Lan", "Linh",
                  "Minh", "Nam", "Phương", "Quân", "Thảo", "Tuấn", "Vy", "Hoa",
                  "Khanh", "Mai", "Ngọc", "Trang", "Bảo", "Hạnh", "Long", "Uyên"],
        "family": ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan",
                   "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương",
                   "Lý", "Đinh", "Trịnh", "Mai", "Tô"],
    },
    "th": {
        "given": ["สมชาย", "สมหญิง", "ธนากร", "ณัฐพล", "ปรีชา", "อารีย์",
                  "กิตติ", "ศิริพร", "วรรณา", "ปิยะ", "อนันต์", "จงกล",
                  "ชัยวัฒน์", "ภาวนา", "มานพ", "รัตนา", "สุชาติ", "วันดี"],
        "family": ["ใจดี", "ศรีสุข", "รักไทย", "ทองดี", "แสนสุข", "วงศ์ไทย",
                   "บุญมี", "พงษ์ไพร", "มั่นคง", "เรืองศรี", "จันทร์เพ็ญ",
                   "ทองสุข", "อินทรา", "ประเสริฐ"],
    },
    "id": {
        "given": ["Budi", "Siti", "Agus", "Dewi", "Rizky", "Putri", "Andi",
                  "Ayu", "Bayu", "Indah", "Dimas", "Sari", "Eko", "Wulan",
                  "Fajar", "Nadia", "Hendra", "Ratna"],
        "family": ["Santoso", "Wijaya", "Saputra", "Nugroho", "Pratama",
                   "Hidayat", "Setiawan", "Kurniawan", "Susanto", "Halim",
                   "Gunawan", "Firmansyah", "Hartono", "Suryadi", "Permana"],
    },
    "pl": {
        "given": ["Jakub", "Zuzanna", "Szymon", "Julia", "Antoni", "Maja",
                  "Jan", "Zofia", "Mateusz", "Hanna", "Kacper", "Lena",
                  "Filip", "Alicja", "Michał", "Oliwia"],
        "family": ["Nowak", "Kowalski", "Wiśniewski", "Wójcik", "Kowalczyk",
                   "Kamiński", "Lewandowski", "Zieliński", "Szymański",
                   "Woźniak", "Dąbrowski", "Kozłowski", "Jankowski", "Mazur"],
    },
    "nl": {
        "given": ["Daan", "Emma", "Sem", "Julia", "Lucas", "Sophie", "Milan",
                  "Lotte", "Levi", "Tess", "Luuk", "Sara", "Bram", "Fleur"],
        "family": ["de Jong", "Jansen", "de Vries", "van den Berg", "van Dijk",
                   "Bakker", "Visser", "Smit", "Meijer", "de Boer", "Mulder",
                   "Bos", "Vos", "Peters"],
    },
    "sv": {
        "given": ["Erik", "Anna", "Lars", "Maria", "Karl", "Elin", "Anders",
                  "Sara", "Johan", "Emma", "Nils", "Ida"],
        "family": ["Andersson", "Johansson", "Karlsson", "Nilsson", "Eriksson",
                   "Larsson", "Olsson", "Persson", "Svensson", "Gustafsson",
                   "Pettersson", "Jonsson"],
    },
    "da": {
        "given": ["Peter", "Mette", "Lars", "Helle", "Mads", "Sofie", "Jens",
                  "Anna", "Rasmus", "Ida"],
        "family": ["Nielsen", "Jensen", "Hansen", "Pedersen", "Andersen",
                   "Christensen", "Larsen", "Sørensen", "Rasmussen", "Jørgensen"],
    },
    "no": {
        "given": ["Ole", "Ingrid", "Knut", "Kari", "Sindre", "Astrid", "Lars",
                  "Liv", "Erik", "Mari"],
        "family": ["Hansen", "Johansen", "Olsen", "Larsen", "Andersen",
                   "Pedersen", "Nilsen", "Kristiansen", "Jensen", "Karlsen"],
    },
    "fi": {
        "given": ["Juhani", "Aino", "Matti", "Eeva", "Pekka", "Liisa",
                  "Antti", "Sanna", "Mikko", "Helena"],
        "family": ["Korhonen", "Virtanen", "Mäkinen", "Nieminen", "Mäkelä",
                   "Hämäläinen", "Laine", "Heikkinen", "Koskinen", "Järvinen"],
    },
    "cs": {
        "given": ["Jakub", "Tereza", "Jan", "Eliška", "Tomáš", "Anna",
                  "Petr", "Adéla", "Martin", "Kateřina"],
        "family": ["Novák", "Svoboda", "Dvořák", "Černý", "Procházka",
                   "Kučera", "Veselý", "Horák", "Němec", "Pokorný"],
    },
    "el": {
        "given": ["Γιώργος", "Μαρία", "Νίκος", "Ελένη", "Κώστας", "Σοφία",
                  "Δημήτρης", "Αικατερίνη", "Γιάννης", "Άννα"],
        "family": ["Παπαδόπουλος", "Οικονόμου", "Νικολάου", "Δημητρίου",
                   "Αντωνίου", "Γεωργίου", "Παπαγεωργίου", "Βασιλείου"],
    },
    "he": {
        "given": ["יוסי", "שרה", "דוד", "רחל", "אבי", "מיכל", "משה", "לאה"],
        "family": ["כהן", "לוי", "מזרחי", "פרץ", "ביטון", "דהן", "אברהם",
                   "פרידמן"],
    },
    "uk": {
        "given": ["Олександр", "Марія", "Іван", "Олена", "Андрій", "Софія",
                  "Микола", "Тетяна", "Петро", "Оксана"],
        "family": ["Шевченко", "Коваленко", "Бондаренко", "Ткаченко", "Мельник",
                   "Кравченко", "Бойко", "Ковальчук", "Олійник", "Шевчук"],
    },
    "hi": {
        "given": ["राहुल", "प्रिया", "अमित", "सुनीता", "विकास", "अंजलि",
                  "रोहित", "कविता", "संदीप", "नेहा", "अर्जुन", "पूजा",
                  "मनोज", "दीपा"],
        "family": ["शर्मा", "वर्मा", "गुप्ता", "सिंह", "यादव", "मिश्रा",
                   "चौहान", "पटेल", "राव", "दास", "जोशी", "नायर"],
    },
    "sw": {
        "given": ["Amina", "Joseph", "Grace", "Daniel", "Fatima", "Peter",
                  "Halima", "Samuel", "Zainab", "David", "Neema", "Baraka"],
        "family": ["Okafor", "Mwangi", "Adeyemi", "Ochieng", "Mensah",
                   "Dlamini", "Abebe", "Kone", "Ndlovu", "Osei", "Kamau",
                   "Banda"],
    },
}

# ---------------------------------------------------------------------------
# 邮箱专用英文名池（扩充）
# ---------------------------------------------------------------------------
EMAIL_GIVEN = G._EMAIL_GIVEN + [
    "brandon", "justin", "frank", "scott", "raymond", "gregory", "samuel",
    "benjamin", "patrick", "jack", "dennis", "jerry", "tyler", "aaron",
    "jose", "adam", "henry", "nathan", "douglas", "zachary", "peter",
    "kyle", "walter", "ethan", "jeremy", "harold", "keith", "christian",
    "roger", "noah", "gerald", "carl", "terry", "sean", "austin", "arthur",
    "lawrence", "jesse", "dylan", "bryan", "joe", "jordan", "billy", "bruce",
    "albert", "willie", "gabriel", "logan", "alan", "juan", "wayne", "roy",
    "ralph", "randy", "eugene", "vincent", "russell", "elijah", "louis",
    "bobby", "philip", "johnny", "helen", "sandra", "donna", "carol",
    "ruth", "sharon", "michelle", "laura", "kimberly", "deborah", "jessica",
    "shirley", "cynthia", "angela", "melissa", "brenda", "amy", "anna",
    "rebecca", "virginia", "kathleen", "pamela", "martha", "debra", "amanda",
    "stephanie", "carolyn", "christine", "marie", "janet", "catherine",
    "frances", "ann", "joyce", "diane", "alice", "julie", "heather",
    "teresa", "doris", "gloria", "evelyn", "jean", "cheryl", "mildred",
    "katherine", "joan", "ashley", "judith", "rose", "janice", "kelly",
    "nicole", "judy", "christina", "kathy", "theresa", "beverly", "denise",
    "tammy", "irene", "jane", "lori", "rachel", "marilyn", "andrea",
    "kathryn", "louise", "sara", "anne", "jacqueline", "wanda", "bonnie",
    "julia", "ruby", "lois", "tina", "phyllis", "norma", "paula", "diana",
    "annie", "lillian", "emily", "robin",
]
EMAIL_FAMILY = G._EMAIL_FAMILY + [
    "murphy", "cook", "rogers", "morgan", "peterson", "cooper", "reed",
    "bailey", "bell", "kelly", "howard", "ward", "cox", "diaz", "richardson",
    "wood", "watson", "brooks", "bennett", "gray", "james", "reyes", "cruz",
    "hughes", "price", "myers", "long", "foster", "sanders", "ross", "morales",
    "powell", "sullivan", "russell", "ortiz", "jenkins", "gutierrez", "perry",
    "butler", "barnes", "fisher", "henderson", "coleman", "simmons",
    "patterson", "jordan", "reynolds", "hamilton", "graham", "kim", "gonzales",
    "alexander", "ramos", "wallace", "griffin", "west", "cole", "hayes",
    "chavez", "gibson", "bryant", "ellis", "stevens", "murray", "ford",
    "marshall", "owens", "mcdonald", "harrison", "ruiz", "kennedy", "wells",
    "alvarez", "woods", "mendoza", "castillo", "olson", "webb", "washington",
    "tucker", "freeman", "burns", "henry", "vasquez", "snyder", "simpson",
    "crawford", "jimenez", "porter", "mason", "shaw", "gordon", "wagner",
    "hunter", "romero", "hicks", "dixon", "hunt", "palmer", "robertson",
    "black", "holmes", "stone", "meyer", "boyd", "mills", "warren", "fox",
    "rose", "rice", "moreno", "schmidt", "patel", "ferguson", "nichols",
    "herrera", "medina", "ryan", "fernandez", "weaver", "daniels", "stephens",
    "gardner", "payne", "kelley", "dunn", "pierce", "arnold", "tran", "spencer",
    "peters", "hawkins", "grant", "hansen", "castro", "hoffman", "hart",
    "elliott", "cunningham", "knight", "bradley", "carroll", "hudson", "duncan",
    "armstrong", "berry", "andrews", "johnston", "ray", "lane", "riley",
    "carpenter", "perkins", "aguilar", "silva", "richards", "willis", "matthews",
    "chapman", "lawrence", "garza", "vargas", "watkins", "wheeler", "larson",
    "carlson", "harper", "george", "greene", "burke", "guzman", "morrison",
    "munoz", "jacobs", "obrien", "lawson", "franklin", "lynch", "bishop",
    "carr", "salazar", "austin", "mendez", "gilbert", "jensen", "williamson",
    "montgomery", "harvey", "oliver", "howell", "dean", "hanson", "weber",
    "garrett", "sims", "burton", "fuller", "soto", "mccoy", "welch", "chen",
    "schultz", "walters", "reid", "fields", "walsh", "little", "fowler",
    "bowman", "davidson", "may", "day", "schneider", "newman", "brewer",
    "lucas", "holland", "wong", "banks", "santos", "curtis", "pearson",
    "delgado", "valdez", "pena", "rios", "douglas", "sandoval", "barrett",
    "hopkins", "keller", "guerrero", "stanley", "bates", "alvarado", "beck",
    "ortega", "wade", "estrada", "contreras", "barnett", "caldwell",
    "santiago", "lambert", "powers", "chambers", "nunez", "craig", "leonard",
    "lowe", "rhodes", "byrd", "gregory", "shelton", "frazier", "becker",
    "malone", "fleming", "vega", "sutton", "cohen", "jennings", "parks",
    "mcdaniel", "watts", "barker", "norris", "vaughn", "vazquez", "holt",
    "schwartz", "steele", "benson", "neal", "dominguez", "horton", "terry",
    "wolfe", "hale", "lyons", "graves", "haynes", "miles", "park", "warner",
    "padilla", "bush", "thornton", "mccarthy", "mann", "zimmerman", "erickson",
    "fletcher", "mckinney", "page", "dawson", "joseph", "marquez", "reeves",
    "klein", "espinoza", "baldwin", "moran", "love", "robbins", "higgins",
    "ball", "cortez", "le", "griffith", "bowen", "sharp", "cummings",
    "ramsey", "hardy", "swanson", "barber", "acosta", "luna", "chandler",
    "blair", "daniel", "cross", "simon", "dennis", "oconnor", "quinn",
    "gross", "navarro", "moss", "fitzgerald", "doyle", "mclaughlin",
    "rojas", "brown", "padilla", "baxter",
]

# ---------------------------------------------------------------------------
# 公司名构件（扩充）
# ---------------------------------------------------------------------------
BRANDS = G._COMPANY_BRANDS + [
    "Northgate", "Clearwater", "Highland", "Lakeshore", "Brookfield",
    "Fairview", "Greenfield", "Kingsway", "Riverside", "Oakwood",
    "Pinecrest", "Stonebridge", "Westbrook", "Eastgate", "Southport",
    "Northstar", "Bluepeak", "Redwood", "Silverstone", "Goldenleaf",
    "Ironclad", "Brightpath", "Clearview", "Deepwater", "Everstone",
    "Fastline", "Goldcrest", "Harborview", "Innovex", "Jetstream",
    "Keypoint", "Lightwave", "Maxwell", "Newport", "Optima", "Paramount",
    "Questar", "Rockwell", "Sterling", "Trident", "Unified", "Valiant",
    "Westgate", "Xenith", "Yellowstone", "Zenithar", "Altura", "Borealis",
    "Cascadia", "Dunmore", "Elmwood", "Fairmont", "Granville", "Havenport",
    "Ironcrest", "Junction", "Kestrel", "Longview", "Marston", "Norwood",
    "Oakridge", "Prescott", "Quarryhill", "Ravenna", "Stonehaven", "Thornton",
    "Upland", "Vantage", "Whitmore", "Yarrow", "Zephyr", "Alderwood",
    "Birchwood", "Cedarhill", "Driftwood", "Eastwood", "Fernwood",
    "Glenwood", "Hollybrook", "Ironbark", "Junewood", "Kingsford",
    "Larkfield", "Maplewood", "Northbrook", "Oakfield", "Pinewood",
    "Redcliff", "Southgate", "Timberline", "Underwood", "Valemont",
    "Westfield", "Woodland", "Ashford", "Brentwood", "Crestline",
    "Dellwood", "Elmgrove", "Foxwood", "Greystone", "Hazelwood",
    "Ironwood", "Jessup", "Kirkland", "Lonsdale", "Meadowbrook",
    "Northfield", "Oakmont", "Pemberton", "Quincy", "Rockford",
    "Sherwood", "Thornbury", "Uxbridge", "Vandalia", "Wexford",
    "Yarmouth", "Zionhill", "Bridgeport", "Cambridge", "Dovercourt",
    "Elmhurst", "Fairhaven", "Glenview", "Hampton", "Ipswich",
    # --- 第二批：补足组合数量 ---
    "Aberdeen", "Albion", "Aldergate", "Amberly", "Anchorage", "Arcadia",
    "Ardmore", "Ashton", "Aston", "Avalon", "Aysgarth", "Balmoral",
    "Bancroft", "Bardsley", "Barrowfield", "Beaumont", "Belgrave",
    "Belmont", "Bexley", "Blackstone", "Blythewood", "Bramwell",
    "Brandonhill", "Braxton", "Breckland", "Briarwood", "Brickfield",
    "Bridgemont", "Brockton", "Brookhaven", "Bromley", "Buckingham",
    "Burwood", "Cairnwell", "Calderwood", "Canterbury", "Carlisle",
    "Carrowmore", "Castleton", "Cavendish", "Chadwick", "Chalfont",
    "Chandlerhill", "Charlton", "Chesterton", "Claremont", "Clayton",
    "Clifton", "Copperfield", "Corrington", "Cranfield", "Crawford",
    "Cromwell", "Culverton", "Cunningham", "Dalewood", "Dartmouth",
    "Davenport", "Dawlish", "Denholm", "Devonshire", "Dorchester",
    "Draycott", "Drummond", "Dunbar", "Dunstable", "Eastbourne",
    "Eddington", "Edgemoor", "Elmsworth", "Elstree", "Enfield",
    "Eppington", "Eskdale", "Fairbanks", "Fairchild", "Falkland",
    "Farnham", "Feltham", "Fenwick", "Ferndale", "Fitzroy",
    "Flintwood", "Fordham", "Framwell", "Fulham", "Gainsborough",
    "Galloway", "Garsdale", "Gillingham", "Gladstone", "Glasswell",
    "Goldsmith", "Grafton", "Grenville", "Grimsby", "Grosvenor",
    "Hadleigh", "Halliwell", "Hampstead", "Hanbury", "Hardington",
    "Harlow", "Harrington", "Hartfield", "Hatherley", "Hawthorne",
    "Heathcote", "Henley", "Heronsgate", "Hillingdon", "Holbrook",
    "Hollington", "Hollywell", "Hornington", "Houghton", "Huntingdon",
]

INDUSTRIES = G._COMPANY_INDUSTRIES + [
    "Distribution", "International", "Innovations", "Labs", "Works",
    "Group", "Supply", "Commerce", "Resources", "Products", "Equipment",
    "Development", "Investments", "Management", "Research", "Scientific",
    "Industrial", "Manufacturing", "Processing", "Transport",
    "Communications", "Software", "Data", "Cloud", "Security",
    "Financial", "Insurance", "Realty", "Properties", "Construction",
    "Pharmaceuticals", "Medical", "Diagnostics", "Biosciences",
    "Automotive", "Aerospace", "Marine", "Rail", "Packaging",
    # --- 补足 ---
    "Trading", "Import", "Export", "Wholesale", "Retail", "Sourcing",
    "Procurement", "Merchants", "Cargo", "Freight", "Shipping",
    "Warehousing", "Fulfillment", "Courier", "Catering", "Hospitality",
    "Leisure", "Travel", "Aviation", "Ventures", "Holdings",
    "Partners", "Associates", "Advisory", "Capital", "Equity",
    "Ventures", "Lending", "Banking", "Payments", "Fintech",
    "Analytics", "Intelligence", "Computing", "Networking", "Wireless",
    "Telecom", "Broadcast", "Publishing", "Studios", "Creative",
    "Design", "Marketing", "Advertising", "Branding", "Events",
    "Education", "Training", "Academy", "Learning", "Sciences",
    "Engineering", "Construction", "Infrastructure", "Utilities",
    "Renewables", "Mining", "Metals", "Chemicals", "Plastics",
    "Textiles", "Apparel", "Foods", "Beverages", "Agriculture",
    "Aquaculture", "Forestry", "Agritech", "Biotech", "Genomics",
]
SUFFIXES = ["Inc.", "LLC", "Ltd.", "Group", "International", "Corp.",
            "PLC", "Co.", "GmbH", "S.A.", "PTE", "AG",
            "S.p.A.", "B.V.", "Pty Ltd", "K.K.", "AB", "A/S",
            "Oy", "Sp. z o.o.", "Lda.", "SA", "NV", "SARL"]

# 位置词 / 地名，用于「品牌+地名」型公司名（真实企业常见）
PLACES = [
    "North", "South", "East", "West", "Central", "Midtown", "Uptown",
    "Downtown", "Harbor", "Riverside", "Lakeside", "Seaside", "Hillcrest",
    "Valley", "Summit", "Ridge", "Meadow", "Orchard", "Park", "Garden",
    "Bay", "Port", "Bridge", "Junction", "Crossing", "Landing", "Point",
    "Springs", "Falls", "Heights", "Woods", "Fields", "Glen", "Vale",
    "Dale", "Brook", "Creek", "Marsh", "Cliff", "Shore",
]


def main():
    # 合并姓名池
    pools = {}
    for lang, base in G.NAME_POOLS.items():
        extra = EXTRA.get(lang, {})
        given = list(dict.fromkeys(list(base["given"]) + list(extra.get("given", []))))
        family = list(dict.fromkeys(list(base["family"]) + list(extra.get("family", []))))
        pools[lang] = {"g": given, "f": family}

    # 未在 EXTRA 里的语种也保留
    for lang, extra in EXTRA.items():
        if lang in pools:
            continue
        pools[lang] = {"g": extra.get("given", []), "f": extra.get("family", [])}

    # 地区 -> 语种映射（用于选姓名池）
    region_lang = {}
    for c in all_countries():
        region_lang[c["region"]] = lang_of(c["region"])

    blob = {
        "v": 2,
        "built": "2026-11-29",
        "pools": pools,
        "regionLang": region_lang,
        "email": {
            "g": sorted(set(EMAIL_GIVEN)),
            "f": sorted(set(EMAIL_FAMILY)),
            "domains": ["gmail.com", "outlook.com", "yahoo.com", "hotmail.com",
                        "icloud.com", "qq.com", "163.com", "mail.com",
                        "protonmail.com", "aol.com", "gmx.com", "zoho.com"],
        },
        "company": {
            "brand": sorted(set(BRANDS)),
            "industry": sorted(set(INDUSTRIES)),
            "suffix": sorted(set(SUFFIXES)),
            "place": sorted(set(PLACES)),
        },
        "titles": G.JOB_TITLES + [
            "Chief Technology Officer", "Vice President", "Team Lead",
            "Senior Architect", "Account Executive", "Office Manager",
            "Research Analyst", "Support Specialist", "Compliance Officer",
            "Procurement Manager",
        ],
    }

    text = json.dumps(blob, ensure_ascii=False, separators=(",", ":"))
    path = r"D:\AI\ios通讯录工具\ios-agent\Resources\names.json"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

    # 统计
    ng = sum(len(p["g"]) for p in pools.values())
    nf = sum(len(p["f"]) for p in pools.values())
    print(f"语种数: {len(pools)}")
    print(f"姓名总数: 名 {ng}, 姓 {nf}")
    print(f"邮箱名池: {len(blob['email']['g'])} + {len(blob['email']['f'])} "
          f"→ 组合约 {len(blob['email']['g'])*len(blob['email']['f']):,}")
    print(f"公司构件: {len(blob['company']['brand'])} × "
          f"{len(blob['company']['industry'])} × "
          f"{len(blob['company']['suffix'])} "
          f"→ 约 {len(blob['company']['brand'])*len(blob['company']['industry'])*len(blob['company']['suffix']):,}")
    print(f"职位: {len(blob['titles'])}")
    print(f"地区语种映射: {len(region_lang)}")
    print(f"JSON 体积: {len(text)/1024:.1f} KB")
    print(f"输出: {path}")

    # 组合唯一性抽检
    import random
    rng = random.Random(1)
    seen = set()
    for _ in range(5000):
        e = (rng.choice(blob["email"]["g"]) + "." +
             rng.choice(blob["email"]["f"]) + str(rng.randint(1, 99))
             + "@" + rng.choice(blob["email"]["domains"]))
        seen.add(e)
    print(f"邮箱唯一性: 5000 次生成 -> {len(seen)} 个不同 ({len(seen)/5000*100:.1f}%)")


main()
