# -*- coding: utf-8 -*-
"""
AI 產業漲跌機率分析引擎
支援三種模式：
1. Google Gemini API (推薦，免費額度高且支援嚴格 JSON 結構化輸出)
2. OpenAI / 相容 API (GPT-4o-mini / Groq / DeepSeek / Ollama)
3. 內建多語系量化規則引擎 (免 API Key，立即可運作並作為網路異常時的安全備援)
"""

import json
import re
from typing import Any, Dict, List, Tuple

import requests

from db import SECTOR_TICKERS, SUPPORTED_COUNTRIES, TRACKED_SECTORS

# 多語系產業關鍵字庫（中 / 英 / 日 / 韓）
SECTOR_KEYWORDS: Dict[str, List[str]] = {
    "半導體與晶片": [
        "semiconductor", "chip", "chips", "tsmc", "nvidia", "intel", "amd", "asml",
        "qualcomm", "broadcom", "micron", "sk hynix", "foundry", "wafer", "hbm", "dram",
        "半導體", "晶片", "台積電", "輝達", "聯發科", "晶圓", "封測", "記憶體", "艾司摩爾",
        "半導体", "チップ", "반도체", "칩", "삼성전자", "하이닉스",
    ],
    "AI與雲端運算": [
        "ai", "artificial intelligence", "openai", "gemini", "chatgpt", "llm", "cloud",
        "data center", "datacenter", "microsoft", "google", "meta", "amazon", "aws", "azure",
        "gpu", "server", "software", "saas", "cybersecurity", "robot", "robotics",
        "人工智慧", "雲端", "資料中心", "伺服器", "軟體", "資安", "機器人", "算力", "大模型",
        "クラウド", "データセンター", "인공지능", "클라우드", "데이터센터",
    ],
    "能源與石油": [
        "oil", "crude", "brent", "wti", "opec", "energy", "gas", "lng", "solar", "wind",
        "nuclear", "power", "electricity", "grid", "refinery", "exxon", "chevron", "shell",
        "石油", "原油", "油價", "能源", "天然氣", "電力", "核電", "太陽能", "綠能", "儲能", "重電",
        "原油", "エネルギー", "電力", "원유", "에너지", "석유",
    ],
    "金融與銀行": [
        "fed", "federal reserve", "interest rate", "rate cut", "rate hike", "central bank",
        "boj", "ecb", "bank", "banking", "jpmorgan", "goldman", "bond", "yield", "treasury",
        "inflation", "cpi", "gdp", "recession", "dollar", "yen", "currency", "insurance",
        "聯準會", "升息", "降息", "利率", "央行", "銀行", "金融", "金控", "公債", "殖利率",
        "通膨", "匯率", "美元", "日圓", "壽險", "股市", "美債",
        "日銀", "金利", "銀行", "金融", "円安", "円高", "금리", "은행", "금융", "환율", "인플레이션",
    ],
    "電動車與汽車": [
        "ev", "electric vehicle", "tesla", "byd", "toyota", "honda", "hyundai", "kia",
        "volkswagen", "bmw", "mercedes", "ford", "gm", "auto", "automotive", "car", "battery",
        "autonomous", "self-driving", "robotaxi",
        "電動車", "汽車", "特斯拉", "比亞迪", "豐田", "電池", "充電樁", "自駕", "車用",
        "自動車", "トヨタ", "전기차", "자동차", "현대차", "배터리",
    ],
    "航運與物流": [
        "shipping", "freight", "container", "port", "logistics", "supply chain", "red sea",
        "suez", "panama", "airline", "aviation", "boeing", "airbus", "cargo", "maersk",
        "航運", "貨櫃", "運價", "海運", "空運", "航空", "物流", "港口", "長榮", "陽明", "紅海", "供應鏈",
        "海運", "物流", "航空", "해운", "물류", "항공", "컨테이너",
    ],
    "生技與醫療": [
        "pharma", "biotech", "fda", "drug", "vaccine", "obesity", "glp-1", "eli lilly",
        "novo nordisk", "pfizer", "moderna", "healthcare", "medical", "hospital", "clinical",
        "生技", "製藥", "醫療", "新藥", "減肥藥", "臨床", "醫材", "健保", "醫院",
        "製薬", "医療", "バイオ", "바이오", "제약", "의료",
    ],
    "消費與零售": [
        "retail", "consumer", "walmart", "costco", "apple", "iphone", "nike", "starbucks",
        "luxury", "lvmh", "e-commerce", "alibaba", "jd", "spending", "sales", "tourism", "hotel",
        "零售", "消費", "電商", "蘋果", "觀光", "旅遊", "餐飲", "內需", "精品", "通路", "百貨",
        "小売", "消費", "観光", "소매", "소비", "유통", "관광",
    ],
    "軍工與航太": [
        "defense", "military", "war", "missile", "drone", "lockheed", "raytheon", "nato",
        "geopolitical", "conflict", "sanction", "aerospace", "satellite", "spacex", "starlink",
        "軍工", "國防", "飛彈", "無人機", "航太", "衛星", "戰爭", "衝突", "制裁", "地緣政治",
        "防衛", "軍事", "衛星", "방산", "국방", "전쟁", "드론",
    ],
    "原物料與貴金屬": [
        "gold", "silver", "copper", "steel", "aluminum", "lithium", "mining", "commodity",
        "commodities", "iron ore", "rare earth", "metal", "tariff", "tariffs",
        "黃金", "金價", "白銀", "銅價", "鋼鐵", "原物料", "礦業", "稀土", "金屬", "關稅", "貿易戰",
        "金価格", "鉄鋼", "資源", "금값", "구리", "철강", "원자재", "관세",
    ],
    "網通與電信": [
        "5g", "6g", "telecom", "optical", "fiber", "cisco", "verizon", "t-mobile", "at&t",
        "cpo", "photonics", "router", "broadband", "spectrum", "network",
        "網通", "電信", "光通訊", "矽光子", "中華電", "台灣大", "遠傳", "基地台", "寬頻", "交換器",
        "通信", "光ファイバー", "통신", "네트워크",
    ],
    "工業自動化與機器人": [
        "robot", "robotics", "humanoid", "automation", "factory", "industrial", "cnc",
        "fanuc", "abb", "siemens", "caterpillar", "machinery", "manufacturing",
        "機器人", "人形機器人", "自動化", "工具機", "機械", "工業", "智慧製造", "上銀", "所羅門", "機械手臂",
        "ロボット", "自動化", "로봇", "자동화",
    ],
    "公用事業與電力": [
        "utility", "utilities", "power grid", "blackout", "electricity", "water", "nuclear power",
        "hydropower", "transformer", "substation", "power plant", "duke energy", "nextera",
        "公用事業", "電價", "電費", "台電", "缺電", "停電", "電網", "發電", "核電", "水資源", "變壓器",
        "電力会社", "電気代", "전력", "전기요금",
    ],
    "不動產與營建": [
        "real estate", "housing", "mortgage", "reit", "reits", "homebuilder", "property",
        "commercial real estate", "rent", "home sales", "construction",
        "房地產", "房市", "房價", "房貸", "營建", "建商", "都更", "土地", "商辦", "打房", "囤房稅", "央行限貸",
        "不動産", "住宅", "부동산", "주택", "건설",
    ],
    "食品飲料與農業": [
        "food", "beverage", "agriculture", "grain", "wheat", "corn", "soybean", "coffee",
        "cocoa", "coca-cola", "pepsi", "nestle", "grocery", "fertilizer", "livestock",
        "食品", "飲料", "農業", "糧食", "小麥", "黃豆", "咖啡", "可可", "統一", "味全", "農產品", "雞蛋", "肉價",
        "食品", "飲料", "農業", "식품", "음료", "농업",
    ],
    "觀光旅遊與餐飲": [
        "tourism", "travel", "hotel", "resort", "cruise", "booking", "airbnb", "restaurant",
        "mcdonald", "marriott", "hilton", "vacation", "passenger", "theme park",
        "觀光", "旅遊", "飯店", "旅宿", "郵輪", "餐飲", "餐廳", "出國", "機票", "旅展", "雄獅", "王品", "晶華",
        "観光", "旅行", "ホテル", "관광", "여행", "호텔",
    ],
    "媒體娛樂與遊戲": [
        "netflix", "disney", "streaming", "gaming", "video game", "esports", "nintendo",
        "sony", "playstation", "xbox", "box office", "movie", "music", "spotify", "media",
        "串流", "遊戲", "電競", "手遊", "任天堂", "迪士尼", "電影", "票房", "娛樂", "文創", "鈊象", "音樂", "演唱會",
        "ゲーム", "エンタメ", "任天堂", "게임", "엔터", "콘텐츠",
    ],
    "加密貨幣與區塊鏈": [
        "bitcoin", "btc", "ethereum", "eth", "crypto", "cryptocurrency", "blockchain",
        "coinbase", "stablecoin", "defi", "web3", "binance", "solana", "halving", "microstrategy",
        "比特幣", "以太幣", "加密貨幣", "虛擬貨幣", "區塊鏈", "穩定幣", "幣圈", "挖礦", "板卡", "顯卡",
        "ビットコイン", "仮想通貨", "비트코인", "가상자산", "암호화폐",
    ],
}

# 正面利多詞彙（多語系）
BULLISH_TERMS = [
    "surge", "soar", "jump", "rally", "record", "beat", "beats", "growth", "boom", "boost",
    "expand", "expansion", "upgrade", "profit", "strong", "gain", "gains", "rise", "rises",
    "breakthrough", "deal", "partnership", "invest", "investment", "stimulus", "rate cut",
    "approval", "approved", "demand", "bullish", "recover", "recovery", "high", "outperform",
    "大漲", "飆升", "創高", "新高", "利多", "成長", "擴張", "擴產", "優於預期", "獲利", "強勁",
    "突破", "合作", "訂單", "大單", "刺激", "降息", "回溫", "復甦", "看漲", "受惠", "核准", "買超",
    "上昇", "最高", "増益", "好調", "拡大", "提携", "投資",
    "상승", "급등", "호실적", "성장", "확대", "수주", "최고", "인하",
]

# 負面利空詞彙（多語系）
BEARISH_TERMS = [
    "plunge", "drop", "fall", "falls", "slump", "crash", "miss", "misses", "loss", "losses",
    "cut", "cuts", "layoff", "layoffs", "ban", "tariff", "tariffs", "sanction", "sanctions",
    "probe", "investigation", "lawsuit", "recall", "shortage", "delay", "warning", "downgrade",
    "recession", "inflation", "rate hike", "strike", "war", "conflict", "crisis", "weak",
    "decline", "sink", "tumble", "fear", "risk", "halt", "suspend", "deficit", "fine",
    "breach", "hack", "outage", "bankruptcy", "default", "fraud", "scandal", "shutdown", "leak",
    "大跌", "重挫", "暴跌", "利空", "衰退", "虧損", "裁員", "禁令", "關稅", "制裁", "調查",
    "召回", "缺料", "延遲", "下修", "降評", "升息", "通膨", "罷工", "戰爭", "衝突", "危機",
    "疲軟", "下滑", "萎縮", "風險", "停工", "罰款", "賣超", "承壓", "外洩", "駭客", "破產", "違約", "裁罰",
    "下落", "急落", "減益", "赤字", "懸念", "規制", "関税", "縮小",
    "하락", "급락", "적자", "감소", "위기", "관세", "제재", "우려", "파업",
]

# 跨產業反向連動規則（事件發生時，A 產業漲往往伴隨 B 產業成本承壓）
CROSS_SECTOR_EFFECTS = [
    (
        ["oil", "crude", "opec", "油價", "原油", "中東", "紅海", "war", "conflict", "戰爭"],
        [
            ("能源與石油", "up", 74, "地緣風險或供給收緊推升原油與能源報價預期"),
            ("軍工與航太", "up", 68, "地緣衝突升溫帶動國防與軍工需求預期"),
            ("航運與物流", "down", 66, "燃油成本墊高或航道風險壓抑運輸與航空利潤"),
        ],
    ),
    (
        ["rate cut", "降息", "寬鬆", "stimulus", "刺激"],
        [
            ("AI與雲端運算", "up", 76, "利率下行有助高成長科技股估值擴張與資本支出"),
            ("半導體與晶片", "up", 73, "資金成本降低與需求回溫支撐半導體景氣"),
            ("原物料與貴金屬", "up", 70, "降息預期通常壓抑美元並支撐黃金與大宗商品"),
        ],
    ),
    (
        ["rate hike", "升息", "鷹派", "hot inflation", "通膨升溫", "higher for longer"],
        [
            ("金融與銀行", "up", 67, "高利率環境短期有助銀行淨利差表現"),
            ("AI與雲端運算", "down", 71, "利率維持高檔將壓縮高估值科技股折現倍數"),
            ("消費與零售", "down", 68, "借貸與生活成本偏高恐抑制終端消費動能"),
        ],
    ),
    (
        ["tariff", "tariffs", "關稅", "貿易戰", "制裁", "sanction", "ban", "禁令"],
        [
            ("半導體與晶片", "down", 72, "貿易壁壘與出口管制恐擾亂晶片供應鏈與出貨"),
            ("電動車與汽車", "down", 69, "關稅調升增加整車與零組件跨境成本壓力"),
            ("原物料與貴金屬", "up", 66, "避險情緒升溫吸引資金轉向黃金等防禦性資產"),
        ],
    ),
]


def _clamp_prob(val: float) -> int:
    return max(51, min(96, int(round(val))))


def _term_in_text(term: str, text: str) -> bool:
    """純英文/數字短詞使用單字邊界比對（避免 war 誤中 warn、ai 誤中 email）；中日韓維持子字串比對。"""
    if term.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None
    return term in text


def match_watchlist(item: Dict[str, Any], watchlist_str: str) -> List[str]:
    """檢查新聞是否命中使用者設定的自選股 / VIP 關鍵字清單。"""
    if not watchlist_str:
        return []
    tokens = [t.strip() for t in re.split(r"[,，、;\n]+", watchlist_str) if t.strip()]
    if not tokens:
        return []
    haystack = " ".join(
        [
            str(item.get("title") or ""),
            str(item.get("title_zh") or ""),
            str(item.get("summary") or ""),
            str(item.get("ai_summary_zh") or ""),
        ]
    ).lower()
    hits: List[str] = []
    for tok in tokens:
        if _term_in_text(tok.lower(), haystack):
            hits.append(tok)
    return hits


def _attach_tickers(impacts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """為每個產業影響項目補齊美股與台股代表性標的／ETF。"""
    for imp in impacts:
        base = SECTOR_TICKERS.get(imp.get("sector", ""), {"US": [], "TW": []})
        existing = imp.get("tickers")
        if isinstance(existing, dict):
            us = list(dict.fromkeys((existing.get("US") or []) + base["US"]))[:4]
            tw = list(dict.fromkeys((existing.get("TW") or []) + base["TW"]))[:3]
            imp["tickers"] = {"US": us, "TW": tw}
        else:
            imp["tickers"] = {"US": list(base["US"]), "TW": list(base["TW"])}
    return impacts


def analyze_local(item: Dict[str, Any]) -> Dict[str, Any]:
    """內建多語系量化分析引擎（零 API Key 即可運作）。"""
    title = item.get("title") or ""
    summary = item.get("summary") or ""
    text = f"{title} {summary}".lower()

    # 計算情緒分數
    bull_hits = [w for w in BULLISH_TERMS if _term_in_text(w, text)]
    bear_hits = [w for w in BEARISH_TERMS if _term_in_text(w, text)]
    score = len(bull_hits) - len(bear_hits)

    # 找出命中產業
    sector_scores: List[Tuple[str, int]] = []
    for sec, kws in SECTOR_KEYWORDS.items():
        hits = sum(1 for kw in kws if _term_in_text(kw, text))
        if hits > 0:
            sector_scores.append((sec, hits))
    sector_scores.sort(key=lambda x: x[1], reverse=True)

    impacts: List[Dict[str, Any]] = []
    used_sectors = set()

    # 先檢查跨產業宏觀連動規則
    for triggers, effects in CROSS_SECTOR_EFFECTS:
        if any(_term_in_text(t, text) for t in triggers):
            is_oil_drop = ("oil" in triggers or "油價" in triggers) and score < 0
            for sec, direction, base_prob, reason in effects:
                if sec in used_sectors:
                    continue
                eff_dir = direction
                eff_reason = reason
                if is_oil_drop:
                    if sec == "能源與石油":
                        eff_dir = "down"
                        eff_reason = "原油報價走跌壓縮上游能源與石油企業毛利預期"
                    elif sec == "航運與物流":
                        eff_dir = "up"
                        eff_reason = "油價回落有助降低航運與航空燃油成本、改善獲利"
                    elif sec == "軍工與航太":
                        continue
                boost = min(14, (len(bull_hits) + len(bear_hits)) * 3)
                prob = _clamp_prob(base_prob + boost)
                impacts.append(
                    {
                        "sector": sec,
                        "direction": eff_dir,
                        "probability": prob,
                        "impact_level": "高" if prob >= 78 else ("中" if prob >= 66 else "低"),
                        "reason": eff_reason,
                    }
                )
                used_sectors.add(sec)
                if len(impacts) >= 3:
                    break
        if len(impacts) >= 3:
            break

    # 依新聞內文命中的產業補齊預測
    for sec, hits in sector_scores:
        if len(impacts) >= 3:
            break
        if sec in used_sectors:
            continue
        if score > 0:
            direction = "up"
            prob = _clamp_prob(63 + hits * 6 + min(score, 4) * 5)
            reason = f"新聞出現正面成長與利多訊號，短線有望帶動「{sec}」族群買盤與情緒轉強。"
        elif score < 0:
            direction = "down"
            prob = _clamp_prob(63 + hits * 6 + min(abs(score), 4) * 5)
            reason = f"新聞隱含成本上升、監管或需求走弱風險，短線恐對「{sec}」造成修正壓力。"
        else:
            # 若正負詞相當，依關鍵字權重與標題雜湊給予審慎傾向
            bias_up = (len(title) % 2 == 0)
            direction = "up" if bias_up else "down"
            prob = _clamp_prob(55 + hits * 4)
            reason = (
                f"事件直接關聯「{sec}」基本面動態，市場多空訊號交錯，呈現審慎偏"
                + ("多" if bias_up else "空")
                + "格局。"
            )
        impacts.append(
            {
                "sector": sec,
                "direction": direction,
                "probability": prob,
                "impact_level": "高" if prob >= 78 else ("中" if prob >= 66 else "低"),
                "reason": reason,
            }
        )
        used_sectors.add(sec)
        if len(impacts) >= 3:
            break

    # 若未命中特定產業，歸類至宏觀金融與消費零售
    if not impacts:
        direction = "up" if score > 0 else ("down" if score < 0 else "neutral")
        prob = _clamp_prob(58 + abs(score) * 5) if direction != "neutral" else 52
        impacts.append(
            {
                "sector": "金融與銀行",
                "direction": "up" if direction == "up" else ("down" if direction == "down" else "up"),
                "probability": prob,
                "impact_level": "中" if prob >= 66 else "低",
                "reason": "屬總體經濟或綜合市場事件，優先反映於金融市場風險偏好與資金流向。",
            }
        )

    impacts.sort(key=lambda x: x["probability"], reverse=True)
    _attach_tickers(impacts)
    top = impacts[0]
    overall = top["direction"] if top["probability"] >= 56 else "neutral"
    country_name = SUPPORTED_COUNTRIES.get(item.get("country", ""), {}).get("name", "國際")
    dir_label = "看漲" if overall == "up" else ("看跌" if overall == "down" else "中性震盪")
    ai_summary = (
        f"【{country_name}即時解讀】焦點指向「{top['sector']}」（{dir_label}機率 {top['probability']}%），"
        f"{top['reason']}"
    )

    return {
        "title_zh": title,
        "ai_engine": "local",
        "ai_summary_zh": ai_summary,
        "overall_sentiment": overall,
        "max_probability": top["probability"],
        "impacts": impacts,
    }


def _build_llm_prompt(item: Dict[str, Any]) -> str:
    country_name = SUPPORTED_COUNTRIES.get(item.get("country", ""), {}).get("name", item.get("country", "國際"))
    sectors_str = "、".join(TRACKED_SECTORS)
    return f"""你是一位頂尖的全球宏觀經濟與產業股市分析師。請分析以下最新即時新聞，判斷它最可能造成哪些產業股價或景氣出現「上漲(up)」或「下跌(down)」，並估算發生機率（50~98之間的整數）。

新聞來源地區：{country_name}
媒體：{item.get('source', '')}
原文標題：{item.get('title', '')}
原文摘要：{item.get('summary', '')}

請優先從以下 18 個標準產業名稱中挑選 1 到 3 個最直接受影響的產業：
{sectors_str}

請嚴格只回傳純 JSON 物件（不要任何 Markdown 標記或額外文字），格式如下：
{{
  "title_zh": "將新聞標題翻譯或潤飾為自然流暢的繁體中文標題",
  "ai_summary_zh": "用 1 到 2 句繁體中文精準總結此事件對市場的核心衝擊",
  "overall_sentiment": "up 或 down 或 neutral",
  "impacts": [
    {{
      "sector": "產業名稱（請使用上述標準名稱）",
      "direction": "up 或 down",
      "probability": 78,
      "impact_level": "高 或 中 或 低",
      "reason": "簡明繁體中文說明為何該產業看漲或看跌（35字以內）",
      "tickers": {{
        "US": ["代表美股或ETF代號，如 NVDA", "SOXX"],
        "TW": ["代表台股或ETF，如 2330 台積電"]
      }}
    }}
  ]
}}"""


def _parse_llm_json(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _normalize_llm_result(data: Dict[str, Any], item: Dict[str, Any], engine_name: str) -> Dict[str, Any]:
    raw_impacts = data.get("impacts") or []
    impacts: List[Dict[str, Any]] = []
    for imp in raw_impacts[:3]:
        sec = str(imp.get("sector") or "金融與銀行").strip()
        direction = str(imp.get("direction") or "up").lower().strip()
        if direction not in ("up", "down"):
            direction = "up"
        try:
            prob = _clamp_prob(float(imp.get("probability", 65)))
        except (TypeError, ValueError):
            prob = 65
        level = str(imp.get("impact_level") or ("高" if prob >= 78 else "中")).strip()
        reason = str(imp.get("reason") or "受新聞事件影響，市場預期產生波動。").strip()
        impacts.append(
            {
                "sector": sec,
                "direction": direction,
                "probability": prob,
                "impact_level": level,
                "reason": reason,
                "tickers": imp.get("tickers") if isinstance(imp.get("tickers"), dict) else None,
            }
        )

    if not impacts:
        return analyze_local(item)

    impacts.sort(key=lambda x: x["probability"], reverse=True)
    _attach_tickers(impacts)
    overall = str(data.get("overall_sentiment") or impacts[0]["direction"]).lower().strip()
    if overall not in ("up", "down", "neutral"):
        overall = impacts[0]["direction"]

    return {
        "title_zh": str(data.get("title_zh") or item.get("title") or "").strip(),
        "ai_engine": engine_name,
        "ai_summary_zh": str(data.get("ai_summary_zh") or impacts[0]["reason"]).strip(),
        "overall_sentiment": overall,
        "max_probability": impacts[0]["probability"],
        "impacts": impacts,
    }


def _analyze_with_gemini(item: Dict[str, Any], api_key: str, model: str) -> Dict[str, Any]:
    model_id = (model or "gemini-3.5-flash-lite").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": _build_llm_prompt(item)}]}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
        },
    }
    resp = requests.post(url, json=payload, timeout=25)
    resp.raise_for_status()
    body = resp.json()
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    parsed = _parse_llm_json(text)
    return _normalize_llm_result(parsed, item, f"gemini:{model_id}")


def _analyze_with_openai(item: Dict[str, Any], api_key: str, model: str, base_url: str) -> Dict[str, Any]:
    endpoint = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    model_id = (model or "gpt-4o-mini").strip()
    payload = {
        "model": model_id,
        "temperature": 0.25,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "你是專業的全球財經與產業股市分析師，只輸出合法 JSON。"},
            {"role": "user", "content": _build_llm_prompt(item)},
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=25)
    resp.raise_for_status()
    body = resp.json()
    text = body["choices"][0]["message"]["content"]
    parsed = _parse_llm_json(text)
    return _normalize_llm_result(parsed, item, f"openai:{model_id}")


def analyze_news_item(item: Dict[str, Any], settings: Dict[str, Any], force_llm: bool = False) -> Dict[str, Any]:
    """依據使用者設定執行 AI 產業漲跌機率分析，異常時自動平滑降級。"""
    provider = (settings.get("ai_provider") or "local").lower()
    api_key = (settings.get("ai_api_key") or "").strip()
    model = (settings.get("ai_model") or "").strip()
    base_url = (settings.get("ai_base_url") or "https://api.openai.com/v1").strip()

    if provider == "gemini" and api_key:
        try:
            return _analyze_with_gemini(item, api_key, model or "gemini-3.5-flash-lite")
        except Exception as exc:
            if force_llm:
                raise RuntimeError(f"Gemini API 呼叫失敗：{exc}") from exc
            fallback = analyze_local(item)
            fallback["ai_engine"] = "local (Gemini 暫時降級)"
            return fallback

    if provider == "openai" and api_key:
        try:
            return _analyze_with_openai(item, api_key, model or "gpt-4o-mini", base_url)
        except Exception as exc:
            if force_llm:
                raise RuntimeError(f"OpenAI API 呼叫失敗：{exc}") from exc
            fallback = analyze_local(item)
            fallback["ai_engine"] = "local (OpenAI 暫時降級)"
            return fallback

    return analyze_local(item)
