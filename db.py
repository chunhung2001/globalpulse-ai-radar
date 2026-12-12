# -*- coding: utf-8 -*-
"""
SQLite 資料儲存層與系統設定管理
管理新聞資料、AI 產業分析結果、LINE 推播紀錄與使用者設定。
"""

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "radar.db")

_db_lock = threading.Lock()

# 支援監控的國家與地區定義
SUPPORTED_COUNTRIES: Dict[str, Dict[str, str]] = {
    "US": {"name": "美國", "flag": "🇺🇸", "lang": "en-US", "gl": "US", "ceid": "US:en"},
    "TW": {"name": "台灣", "flag": "🇹🇼", "lang": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"},
    "JP": {"name": "日本", "flag": "🇯🇵", "lang": "ja", "gl": "JP", "ceid": "JP:ja"},
    "EU": {"name": "歐洲", "flag": "🇪🇺", "lang": "en-GB", "gl": "GB", "ceid": "GB:en"},
    "KR": {"name": "韓國", "flag": "🇰🇷", "lang": "ko", "gl": "KR", "ceid": "KR:ko"},
    "HK": {"name": "中港", "flag": "🇭🇰", "lang": "zh-HK", "gl": "HK", "ceid": "HK:zh-Hant"},
}

# 18 大全市場核心追蹤產業（涵蓋 GICS 11 大板塊 + 熱門投資主題）
TRACKED_SECTORS: List[str] = [
    "半導體與晶片",
    "AI與雲端運算",
    "網通與電信",
    "工業自動化與機器人",
    "電動車與汽車",
    "能源與石油",
    "公用事業與電力",
    "金融與銀行",
    "不動產與營建",
    "航運與物流",
    "生技與醫療",
    "消費與零售",
    "食品飲料與農業",
    "觀光旅遊與餐飲",
    "媒體娛樂與遊戲",
    "軍工與航太",
    "原物料與貴金屬",
    "加密貨幣與區塊鏈",
]

# 各產業連動之代表性美股 / ETF 與台股標的（供 LINE 推播與快速摘要使用）
SECTOR_TICKERS: Dict[str, Dict[str, List[str]]] = {
    "半導體與晶片": {"US": ["NVDA", "TSM", "AMD", "SOXX"], "TW": ["2330 台積電", "2454 聯發科", "00891"]},
    "AI與雲端運算": {"US": ["MSFT", "GOOGL", "AMZN", "QQQ"], "TW": ["2382 廣達", "3231 緯創", "00757"]},
    "網通與電信": {"US": ["TMUS", "ANET", "CSCO", "VOX"], "TW": ["2412 中華電", "2345 智邦", "3363 上詮"]},
    "工業自動化與機器人": {"US": ["ISRG", "SYM", "ABB", "BOTZ"], "TW": ["2049 上銀", "2359 所羅門", "1590 亞德客-KY"]},
    "電動車與汽車": {"US": ["TSLA", "TM", "DRIV"], "TW": ["2317 鴻海", "2308 台達電", "00895"]},
    "能源與石油": {"US": ["XOM", "CVX", "XLE"], "TW": ["6505 台塑化", "1519 華城", "00715L"]},
    "公用事業與電力": {"US": ["NEE", "CEG", "VST", "XLU"], "TW": ["1519 華城", "1513 中興電", "8926 台汽電"]},
    "金融與銀行": {"US": ["JPM", "GS", "XLF"], "TW": ["2881 富邦金", "2882 國泰金", "0055"]},
    "不動產與營建": {"US": ["PLD", "O", "DHI", "VNQ"], "TW": ["2542 興富發", "2520 冠德", "2548 華固"]},
    "航運與物流": {"US": ["ZIM", "FDX", "IYT"], "TW": ["2603 長榮", "2609 陽明", "2618 長榮航"]},
    "生技與醫療": {"US": ["LLY", "NVO", "XLV"], "TW": ["6446 藥華藥", "6472 保瑞", "00678"]},
    "消費與零售": {"US": ["AAPL", "WMT", "XLY"], "TW": ["2912 統一超", "1216 統一", "9910 豐泰"]},
    "食品飲料與農業": {"US": ["KO", "PEP", "ADM", "XLP"], "TW": ["1216 統一", "1210 大成", "1215 卜蜂"]},
    "觀光旅遊與餐飲": {"US": ["BKNG", "RCL", "MAR", "PEJ"], "TW": ["2731 雄獅", "2707 晶華", "2727 王品"]},
    "媒體娛樂與遊戲": {"US": ["NFLX", "DIS", "TTWO", "ESPO"], "TW": ["3293 鈊象", "6180 橘子", "8446 華研"]},
    "軍工與航太": {"US": ["LMT", "RTX", "ITA"], "TW": ["2634 漢翔", "8033 雷虎", "00965"]},
    "原物料與貴金屬": {"US": ["GLD", "FCX", "XLB"], "TW": ["2002 中鋼", "1605 華新", "00635U"]},
    "加密貨幣與區塊鏈": {"US": ["IBIT", "COIN", "MSTR", "BITO"], "TW": ["2376 技嘉", "2377 微星", "6150 撼訊"]},
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "countries": ["US", "TW", "JP", "EU", "KR", "HK"],
    "auto_refresh_enabled": True,
    "refresh_interval_minutes": 5,
    "max_items_per_country": 6,
    "custom_keywords": "",
    "ai_provider": "local",  # local | gemini | openai
    "ai_api_key": "",
    "ai_model": "gemini-3.5-flash-lite",
    "ai_base_url": "https://api.openai.com/v1",
    "ai_auto_analyze_limit": 12,
    "line_enabled": False,
    "line_channel_access_token": "",
    "line_target_id": "",
    "line_min_probability": 72,
    "line_direction_filter": "all",  # all | up | down
    "line_sectors": [],  # 空陣列表示全部產業
    "line_use_flex": True,
    "dashboard_url": "http://127.0.0.1:8765/",
    "watchlist_keywords": "台積電, 輝達, Nvidia, TSMC, 特斯拉, Tesla, 聯準會, Fed",
}


def _get_conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """初始化資料表與預設設定。"""
    with _db_lock:
        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS news_items (
                    id TEXT PRIMARY KEY,
                    country TEXT NOT NULL,
                    title TEXT NOT NULL,
                    title_zh TEXT,
                    summary TEXT,
                    source TEXT,
                    url TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    ai_engine TEXT,
                    ai_summary_zh TEXT,
                    overall_sentiment TEXT,
                    max_probability INTEGER DEFAULT 0,
                    impacts_json TEXT,
                    line_pushed INTEGER DEFAULT 0,
                    line_pushed_at TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_news_published
                ON news_items (published_at DESC)
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS line_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    news_id TEXT,
                    title TEXT,
                    status TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            for k, v in DEFAULT_SETTINGS.items():
                cur.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
            conn.commit()
        finally:
            conn.close()


def get_settings(mask_secrets: bool = False) -> Dict[str, Any]:
    """讀取所有設定；可選擇是否遮罩敏感金鑰。"""
    with _db_lock:
        conn = _get_conn()
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            result = dict(DEFAULT_SETTINGS)
            for row in rows:
                try:
                    result[row["key"]] = json.loads(row["value"])
                except json.JSONDecodeError:
                    result[row["key"]] = row["value"]
            if mask_secrets:
                for secret_key in ("ai_api_key", "line_channel_access_token"):
                    val = str(result.get(secret_key, "") or "")
                    result[f"{secret_key}_configured"] = bool(val)
                    if len(val) > 8:
                        result[secret_key] = f"{val[:4]}••••••{val[-4:]}"
                    elif val:
                        result[secret_key] = "••••••••"
            return result
        finally:
            conn.close()


def update_settings(patch: Dict[str, Any]) -> Dict[str, Any]:
    """更新系統設定；若敏感欄位傳入遮罩值則保留原值。"""
    current = get_settings(mask_secrets=False)
    allowed_keys = set(DEFAULT_SETTINGS.keys())

    with _db_lock:
        conn = _get_conn()
        try:
            for k, v in patch.items():
                if k not in allowed_keys:
                    continue
                if k in ("ai_api_key", "line_channel_access_token"):
                    if isinstance(v, str) and "••••" in v:
                        continue
                if k == "refresh_interval_minutes":
                    v = max(1, min(120, int(v)))
                elif k == "max_items_per_country":
                    v = max(2, min(15, int(v)))
                elif k == "line_min_probability":
                    v = max(50, min(99, int(v)))
                elif k == "ai_auto_analyze_limit":
                    v = max(1, min(40, int(v)))
                elif k == "countries" and isinstance(v, list):
                    v = [c for c in v if c in SUPPORTED_COUNTRIES] or ["US", "TW"]
                current[k] = v
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
            conn.commit()
        finally:
            conn.close()
    return get_settings(mask_secrets=True)


def upsert_news_item(item: Dict[str, Any]) -> bool:
    """新增或更新新聞項目；回傳是否為全新插入。"""
    with _db_lock:
        conn = _get_conn()
        try:
            existing = conn.execute(
                "SELECT id, impacts_json, ai_engine FROM news_items WHERE id = ?",
                (item["id"],),
            ).fetchone()
            if existing:
                return False
            conn.execute(
                """
                INSERT INTO news_items (
                    id, country, title, title_zh, summary, source, url,
                    published_at, fetched_at, ai_engine, ai_summary_zh,
                    overall_sentiment, max_probability, impacts_json,
                    line_pushed, line_pushed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL)
                """,
                (
                    item["id"],
                    item["country"],
                    item["title"],
                    item.get("title_zh") or item["title"],
                    item.get("summary") or "",
                    item.get("source") or "",
                    item["url"],
                    item["published_at"],
                    item["fetched_at"],
                    item.get("ai_engine") or "local",
                    item.get("ai_summary_zh") or "",
                    item.get("overall_sentiment") or "neutral",
                    int(item.get("max_probability") or 0),
                    json.dumps(item.get("impacts") or [], ensure_ascii=False),
                ),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def update_news_analysis(news_id: str, analysis: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """更新指定新聞的 AI 分析結果。"""
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                UPDATE news_items
                SET title_zh = ?,
                    ai_engine = ?,
                    ai_summary_zh = ?,
                    overall_sentiment = ?,
                    max_probability = ?,
                    impacts_json = ?
                WHERE id = ?
                """,
                (
                    analysis.get("title_zh"),
                    analysis.get("ai_engine"),
                    analysis.get("ai_summary_zh"),
                    analysis.get("overall_sentiment"),
                    int(analysis.get("max_probability") or 0),
                    json.dumps(analysis.get("impacts") or [], ensure_ascii=False),
                    news_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return get_news_by_id(news_id)


def mark_news_line_pushed(news_id: str) -> None:
    """標記新聞已推播至 LINE，避免重複通知。"""
    now = datetime.now(timezone.utc).isoformat()
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                "UPDATE news_items SET line_pushed = 1, line_pushed_at = ? WHERE id = ?",
                (now, news_id),
            )
            conn.commit()
        finally:
            conn.close()


def add_line_log(news_id: Optional[str], title: str, status: str, detail: str) -> None:
    """記錄 LINE 推播歷史。"""
    now = datetime.now(timezone.utc).isoformat()
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO line_logs (news_id, title, status, detail, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (news_id, title, status, detail, now),
            )
            conn.commit()
        finally:
            conn.close()


def get_line_logs(limit: int = 30) -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM line_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def _row_to_news(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    try:
        d["impacts"] = json.loads(d.pop("impacts_json") or "[]")
    except json.JSONDecodeError:
        d["impacts"] = []
    # 補齊每個受影響產業的代表美股/台股標的
    for imp in d["impacts"]:
        if not imp.get("tickers"):
            imp["tickers"] = SECTOR_TICKERS.get(imp.get("sector", ""), {"US": [], "TW": []})
    d["line_pushed"] = bool(d.get("line_pushed"))
    country_meta = SUPPORTED_COUNTRIES.get(d["country"], {"name": d["country"], "flag": "🌐"})
    d["country_name"] = country_meta["name"]
    d["country_flag"] = country_meta["flag"]
    return d


def get_news_by_id(news_id: str) -> Optional[Dict[str, Any]]:
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute("SELECT * FROM news_items WHERE id = ?", (news_id,)).fetchone()
            return _row_to_news(row) if row else None
        finally:
            conn.close()


def list_news(
    country: Optional[str] = None,
    sentiment: Optional[str] = None,
    sector: Optional[str] = None,
    min_prob: int = 0,
    query: Optional[str] = None,
    limit: int = 80,
) -> List[Dict[str, Any]]:
    """依條件篩選最新新聞清單。"""
    with _db_lock:
        conn = _get_conn()
        try:
            sql = "SELECT * FROM news_items WHERE 1=1"
            params: List[Any] = []
            if country and country != "ALL":
                sql += " AND country = ?"
                params.append(country)
            if sentiment in ("up", "down", "neutral"):
                sql += " AND overall_sentiment = ?"
                params.append(sentiment)
            if min_prob > 0:
                sql += " AND max_probability >= ?"
                params.append(min_prob)
            sql += " ORDER BY published_at DESC, fetched_at DESC LIMIT ?"
            params.append(limit * 2)
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    items = [_row_to_news(r) for r in rows]

    if sector and sector != "ALL":
        items = [
            it for it in items
            if any(imp.get("sector") == sector for imp in it.get("impacts", []))
        ]
    if query:
        q = query.strip().lower()
        items = [
            it for it in items
            if q in (it.get("title") or "").lower()
            or q in (it.get("title_zh") or "").lower()
            or q in (it.get("ai_summary_zh") or "").lower()
            or q in (it.get("source") or "").lower()
            or any(q in (imp.get("sector") or "").lower() for imp in it.get("impacts", []))
        ]
    return items[:limit]


def get_dashboard_summary() -> Dict[str, Any]:
    """彙整所有新聞的產業漲跌機率雷達與 KPI 統計。"""
    items = list_news(limit=120)
    sector_stats: Dict[str, Dict[str, Any]] = {
        s: {
            "sector": s,
            "up_scores": [],
            "down_scores": [],
            "news_count": 0,
            "up_count": 0,
            "down_count": 0,
        }
        for s in TRACKED_SECTORS
    }

    bullish_news = 0
    bearish_news = 0
    pushed_count = 0

    for it in items:
        if it.get("overall_sentiment") == "up":
            bullish_news += 1
        elif it.get("overall_sentiment") == "down":
            bearish_news += 1
        if it.get("line_pushed"):
            pushed_count += 1

        for imp in it.get("impacts", []):
            sec = imp.get("sector")
            if sec not in sector_stats:
                sector_stats[sec] = {
                    "sector": sec,
                    "up_scores": [],
                    "down_scores": [],
                    "news_count": 0,
                    "up_count": 0,
                    "down_count": 0,
                }
            st = sector_stats[sec]
            st["news_count"] += 1
            prob = int(imp.get("probability") or 50)
            direction = imp.get("direction")
            if direction == "up":
                st["up_scores"].append(prob)
                st["up_count"] += 1
            elif direction == "down":
                st["down_scores"].append(prob)
                st["down_count"] += 1

    radar = []
    for sec, st in sector_stats.items():
        up_sum = sum(st["up_scores"])
        down_sum = sum(st["down_scores"])
        total_weight = up_sum + down_sum
        if total_weight == 0:
            direction = "neutral"
            up_prob = 50
            down_prob = 50
            dominant_prob = 50
        else:
            # 結合方向占比與平均強度，計算綜合機率
            avg_up = up_sum / max(1, len(st["up_scores"])) if st["up_scores"] else 0
            avg_down = down_sum / max(1, len(st["down_scores"])) if st["down_scores"] else 0
            ratio_up = up_sum / total_weight
            if ratio_up >= 0.55:
                direction = "up"
                up_prob = min(96, max(55, int(round(avg_up * 0.65 + ratio_up * 35))))
                down_prob = 100 - up_prob
                dominant_prob = up_prob
            elif ratio_up <= 0.45:
                direction = "down"
                down_prob = min(96, max(55, int(round(avg_down * 0.65 + (1 - ratio_up) * 35))))
                up_prob = 100 - down_prob
                dominant_prob = down_prob
            else:
                direction = "neutral"
                up_prob = 50
                down_prob = 50
                dominant_prob = 50

        radar.append(
            {
                "sector": sec,
                "direction": direction,
                "up_probability": up_prob,
                "down_probability": down_prob,
                "dominant_probability": dominant_prob,
                "news_count": st["news_count"],
                "up_count": st["up_count"],
                "down_count": st["down_count"],
                "tickers": SECTOR_TICKERS.get(sec, {"US": [], "TW": []}),
            }
        )

    radar.sort(key=lambda x: (x["news_count"] > 0, x["dominant_probability"], x["news_count"]), reverse=True)

    return {
        "total_news": len(items),
        "bullish_news": bullish_news,
        "bearish_news": bearish_news,
        "pushed_count": pushed_count,
        "sector_radar": radar,
    }


def prune_old_news(keep_latest: int = 200) -> None:
    """保留最新 N 筆新聞，避免本地資料庫無限膨脹。"""
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                DELETE FROM news_items
                WHERE id NOT IN (
                    SELECT id FROM news_items
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                )
                """,
                (keep_latest,),
            )
            conn.commit()
        finally:
            conn.close()
