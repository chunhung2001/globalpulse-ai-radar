# -*- coding: utf-8 -*-
"""
GlobalPulse AI — 真實行情 × 技術量價 × 總經資金 三維短中長期量化引擎
資料來源：Yahoo Finance 公開免費 K 線介面（免 API Key，支援快取與容錯降級）

評分架構：
- 短期（1~5天）：新聞催化 40% + 短線量價動能 (5日漲跌/MA5/量比) 35% + RSI(14) 過熱與超賣修正 25%
- 中期（2週~3月）：均線排列 (MA20/MA60) 45% + 相對大盤強弱 RS (vs SPY) 35% + 新聞趨勢動能 20%
- 長期（半年~1年+）：年線牛熊分水嶺 (MA200/半年斜率) 55% + 全球四大宏觀風向球 (VIX/10Y美債/美元/原油) 45%
"""

import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# 18 大全市場產業對應之高流動性美國產業基準 ETF
SECTOR_BENCHMARK_ETF: Dict[str, str] = {
    "半導體與晶片": "SOXX",
    "AI與雲端運算": "QQQ",
    "網通與電信": "VOX",
    "工業自動化與機器人": "BOTZ",
    "電動車與汽車": "DRIV",
    "能源與石油": "XLE",
    "公用事業與電力": "XLU",
    "金融與銀行": "XLF",
    "不動產與營建": "VNQ",
    "航運與物流": "IYT",
    "生技與醫療": "XLV",
    "消費與零售": "XLY",
    "食品飲料與農業": "XLP",
    "觀光旅遊與餐飲": "PEJ",
    "媒體娛樂與遊戲": "ESPO",
    "軍工與航太": "ITA",
    "原物料與貴金屬": "XLB",
    "加密貨幣與區塊鏈": "BITO",
}

# 全球宏觀風向球與大盤基準
MACRO_SYMBOLS: Dict[str, Dict[str, str]] = {
    "SPY": {"symbol": "SPY", "name": "S&P 500 大盤", "unit": "USD"},
    "VIX": {"symbol": "^VIX", "name": "VIX 恐慌指數", "unit": ""},
    "TNX": {"symbol": "^TNX", "name": "美債10年殖利率", "unit": "%"},
    "DXY": {"symbol": "DX-Y.NYB", "name": "美元指數 DXY", "unit": ""},
    "OIL": {"symbol": "BZ=F", "name": "布蘭特原油", "unit": "USD"},
}

# 各產業對四大總經因子的長期敏感度權重 (-1: 該指標上升對產業不利, +1: 上升對產業有利)
# 順序: (vix_high_effect, yield_up_effect, dxy_up_effect, oil_up_effect)
SECTOR_MACRO_SENSITIVITY: Dict[str, Tuple[float, float, float, float]] = {
    "半導體與晶片": (-0.7, -0.8, -0.3, -0.2),
    "AI與雲端運算": (-0.7, -0.9, -0.2, -0.1),
    "網通與電信": (-0.2, -0.5, -0.1, -0.1),
    "工業自動化與機器人": (-0.6, -0.7, -0.3, -0.2),
    "電動車與汽車": (-0.6, -0.7, -0.3, 0.3),
    "能源與石油": (0.2, 0.2, -0.4, 1.0),
    "公用事業與電力": (0.4, -0.8, 0.0, -0.2),
    "金融與銀行": (-0.6, 0.6, 0.2, 0.0),
    "不動產與營建": (-0.4, -1.0, 0.0, -0.1),
    "航運與物流": (-0.5, -0.3, -0.3, -0.7),
    "生技與醫療": (0.2, -0.5, 0.0, 0.0),
    "消費與零售": (-0.6, -0.5, 0.1, -0.5),
    "食品飲料與農業": (0.5, -0.3, -0.2, -0.3),
    "觀光旅遊與餐飲": (-0.7, -0.4, 0.0, -0.6),
    "媒體娛樂與遊戲": (-0.5, -0.6, -0.1, 0.0),
    "軍工與航太": (0.8, 0.1, 0.1, 0.4),
    "原物料與貴金屬": (0.4, -0.6, -0.9, 0.5),
    "加密貨幣與區塊鏈": (-0.8, -0.9, -0.7, 0.0),
}

_cache_lock = threading.Lock()
_market_cache: Dict[str, Any] = {
    "fetched_at": 0.0,
    "data": None,
}
CACHE_TTL_SECONDS = 600  # 10 分鐘快取


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _sma(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _rsi(closes: List[float], period: int = 14) -> Optional[float]:
    if len(closes) < period + 2:
        return None
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(0.0, d) for d in deltas]
    losses = [max(0.0, -d) for d in deltas]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _pct_change(closes: List[float], lookback: int) -> Optional[float]:
    if len(closes) <= lookback:
        return None
    prev = closes[-1 - lookback]
    if prev == 0:
        return None
    return ((closes[-1] - prev) / prev) * 100.0


def _fetch_yahoo_series(symbol: str) -> Optional[Dict[str, Any]]:
    """從 Yahoo Finance 取得近一年日線收盤價與成交量，計算核心技術指標。"""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1y&interval=1d"
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=8)
        resp.raise_for_status()
        body = resp.json()
        result = (body.get("chart", {}).get("result") or [None])[0]
        if not result:
            return None
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        raw_closes = quote.get("close") or []
        raw_vols = quote.get("volume") or []

        closes: List[float] = []
        vols: List[float] = []
        for idx, c in enumerate(raw_closes):
            if c is None:
                continue
            closes.append(float(c))
            v = raw_vols[idx] if idx < len(raw_vols) and raw_vols[idx] is not None else 0.0
            vols.append(float(v))

        if len(closes) < 25:
            return None

        price = closes[-1]
        ma5 = _sma(closes, 5)
        ma20 = _sma(closes, 20)
        ma60 = _sma(closes, 60)
        ma200 = _sma(closes, 200) or _sma(closes, min(len(closes), 150))
        rsi14 = _rsi(closes, 14)

        avg_vol_20 = _sma(vols[:-1], 20) if len(vols) >= 22 else None
        vol_ratio = (vols[-1] / avg_vol_20) if (avg_vol_20 and avg_vol_20 > 0 and vols[-1] > 0) else 1.0

        return {
            "symbol": symbol,
            "price": round(price, 2),
            "change_1d": round(_pct_change(closes, 1) or 0.0, 2),
            "change_5d": round(_pct_change(closes, 5) or 0.0, 2),
            "change_20d": round(_pct_change(closes, 20) or 0.0, 2),
            "change_60d": round(_pct_change(closes, 60) or 0.0, 2),
            "change_120d": round(_pct_change(closes, min(120, len(closes) - 1)) or 0.0, 2),
            "ma5": round(ma5, 2) if ma5 else None,
            "ma20": round(ma20, 2) if ma20 else None,
            "ma60": round(ma60, 2) if ma60 else None,
            "ma200": round(ma200, 2) if ma200 else None,
            "rsi14": round(rsi14, 1) if rsi14 is not None else 50.0,
            "vol_ratio": round(vol_ratio, 2),
        }
    except Exception:
        return None


def get_market_snapshot(force: bool = False) -> Dict[str, Any]:
    """平行抓取大盤、四大總經風向球與 10 大產業基準 ETF 技術資料（含 10 分鐘快取）。"""
    now = time.time()
    with _cache_lock:
        if not force and _market_cache["data"] and (now - _market_cache["fetched_at"] < CACHE_TTL_SECONDS):
            return _market_cache["data"]

    symbols_to_fetch = list(
        dict.fromkeys(
            [m["symbol"] for m in MACRO_SYMBOLS.values()] + list(SECTOR_BENCHMARK_ETF.values())
        )
    )

    series_map: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(_fetch_yahoo_series, sym): sym for sym in symbols_to_fetch}
        for fut in as_completed(futs):
            sym = futs[fut]
            res = fut.result()
            if res:
                series_map[sym] = res

    # 整理四大總經風向球與大盤解讀
    macro_cards: List[Dict[str, Any]] = []
    vix_data = series_map.get("^VIX")
    tnx_data = series_map.get("^TNX")
    dxy_data = series_map.get("DX-Y.NYB")
    oil_data = series_map.get("BZ=F")
    spy_data = series_map.get("SPY")

    def _make_macro_card(key: str, data: Optional[Dict[str, Any]], mood: str, mood_type: str) -> Dict[str, Any]:
        meta = MACRO_SYMBOLS[key]
        if not data:
            return {
                "key": key,
                "name": meta["name"],
                "symbol": meta["symbol"],
                "price": None,
                "change_1d": 0.0,
                "change_20d": 0.0,
                "unit": meta["unit"],
                "mood": "資料同步中",
                "mood_type": "neutral",
            }
        return {
            "key": key,
            "name": meta["name"],
            "symbol": meta["symbol"],
            "price": data["price"],
            "change_1d": data["change_1d"],
            "change_20d": data["change_20d"],
            "unit": meta["unit"],
            "mood": mood,
            "mood_type": mood_type,
        }

    # S&P 500 大盤
    if spy_data:
        spy_bull = spy_data["ma60"] and spy_data["price"] > spy_data["ma60"]
        macro_cards.append(
            _make_macro_card(
                "SPY",
                spy_data,
                "站穩季線多頭" if spy_bull else "季線下方整理",
                "up" if spy_bull else "down",
            )
        )
    else:
        macro_cards.append(_make_macro_card("SPY", None, "待同步", "neutral"))

    # VIX 恐慌指數
    if vix_data:
        vp = vix_data["price"]
        if vp < 16:
            vm, vt = "市場樂觀低波動", "up"
        elif vp <= 22:
            vm, vt = "波動溫和中性", "neutral"
        else:
            vm, vt = "避險情緒升溫", "down"
        macro_cards.append(_make_macro_card("VIX", vix_data, vm, vt))
    else:
        macro_cards.append(_make_macro_card("VIX", None, "待同步", "neutral"))

    # 美國 10 年期公債殖利率
    if tnx_data:
        c20 = tnx_data["change_20d"]
        if c20 <= -3:
            tm, tt = "殖利率回落利科技", "up"
        elif c20 >= 3:
            tm, tt = "殖利率上揚壓估值", "down"
        else:
            tm, tt = "利率水準高檔震盪", "neutral"
        macro_cards.append(_make_macro_card("TNX", tnx_data, tm, tt))
    else:
        macro_cards.append(_make_macro_card("TNX", None, "待同步", "neutral"))

    # 美元指數
    if dxy_data:
        dc = dxy_data["change_20d"]
        if dc <= -1.2:
            dm, dt = "美元偏弱利新興/金屬", "up"
        elif dc >= 1.2:
            dm, dt = "美元強勢資金回流美", "down"
        else:
            dm, dt = "匯率區間整理", "neutral"
        macro_cards.append(_make_macro_card("DXY", dxy_data, dm, dt))
    else:
        macro_cards.append(_make_macro_card("DXY", None, "待同步", "neutral"))

    # 布蘭特原油
    if oil_data:
        oc = oil_data["change_20d"]
        if oc >= 4:
            om, ot = "油價走強利能源股", "up"
        elif oc <= -4:
            om, ot = "油價回落降通膨壓", "down"
        else:
            om, ot = "油價平穩整理", "neutral"
        macro_cards.append(_make_macro_card("OIL", oil_data, om, ot))
    else:
        macro_cards.append(_make_macro_card("OIL", None, "待同步", "neutral"))

    snapshot = {
        "available": len(series_map) > 0,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "macro_cards": macro_cards,
        "series": series_map,
    }

    if snapshot["available"]:
        with _cache_lock:
            _market_cache["fetched_at"] = now
            _market_cache["data"] = snapshot
    return snapshot


def _score_to_horizon(score: float, tag: str, reason: str) -> Dict[str, Any]:
    """將 -100 ~ +100 的量化分數轉換為方向 (up/down/neutral) 與機率 (50%~95%)。"""
    s = _clamp(score, -100.0, 100.0)
    if s >= 8:
        direction = "up"
        prob = int(round(_clamp(52 + abs(s) * 0.43, 54, 95)))
    elif s <= -8:
        direction = "down"
        prob = int(round(_clamp(52 + abs(s) * 0.43, 54, 95)))
    else:
        direction = "neutral"
        prob = 50
    return {
        "direction": direction,
        "probability": prob,
        "score": round(s, 1),
        "tag": tag,
        "reason": reason,
    }


def enrich_sector_radar_with_horizons(
    radar: List[Dict[str, Any]],
    snapshot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    將原本僅由新聞計算的產業雷達，融合真實行情量價與宏觀因子，
    為每個產業產出「短期 / 中期 / 長期」三維機率與共振評級。
    """
    if snapshot is None:
        snapshot = get_market_snapshot(force=False)

    series = snapshot.get("series") or {}
    spy = series.get("SPY")
    vix = series.get("^VIX")
    tnx = series.get("^TNX")
    dxy = series.get("DX-Y.NYB")
    oil = series.get("BZ=F")

    # 計算總經因子正規化狀態 (-1 ~ +1)
    vix_high = _clamp(((vix["price"] - 18.0) / 10.0), -1.0, 1.0) if vix else 0.0
    yield_up = _clamp((tnx["change_20d"] / 8.0), -1.0, 1.0) if tnx else 0.0
    dxy_up = _clamp((dxy["change_20d"] / 3.0), -1.0, 1.0) if dxy else 0.0
    oil_up = _clamp((oil["change_20d"] / 10.0), -1.0, 1.0) if oil else 0.0

    enriched: List[Dict[str, Any]] = []
    for item in radar:
        sec = item["sector"]
        etf_sym = SECTOR_BENCHMARK_ETF.get(sec, "SPY")
        etf = series.get(etf_sym)

        # 將原本新聞機率轉換成 -100 ~ +100 的新聞情緒分數
        if item.get("news_count", 0) == 0:
            news_score = 0.0
        elif item.get("direction") == "up":
            news_score = _clamp((item.get("dominant_probability", 50) - 50) * 2.1, 0, 95)
        elif item.get("direction") == "down":
            news_score = -_clamp((item.get("dominant_probability", 50) - 50) * 2.1, 0, 95)
        else:
            news_score = 0.0

        if etf:
            price = etf["price"]
            c1 = etf["change_1d"]
            c5 = etf["change_5d"]
            c20 = etf["change_20d"]
            c60 = etf["change_60d"]
            c120 = etf["change_120d"]
            rsi14 = etf["rsi14"]
            vol_r = etf["vol_ratio"]
            ma5 = etf["ma5"] or price
            ma20 = etf["ma20"] or price
            ma60 = etf["ma60"] or price
            ma200 = etf["ma200"] or price

            rs_20 = round(c20 - (spy["change_20d"] if spy else 0.0), 2)
            rs_60 = round(c60 - (spy["change_60d"] if spy else 0.0), 2)

            # -------- 1. ⚡ 短期（1~5 天）：新聞 40% + 量價動能 35% + RSI 過熱/超賣修正 25% --------
            mom_short = _clamp(c5 * 14.0, -75, 75) + (20 if price >= ma5 else -20)
            if vol_r >= 1.25:
                mom_short += 12 if c1 >= 0 else -12
            mom_short = _clamp(mom_short, -95, 95)

            if rsi14 >= 74:
                rsi_adj = -55.0  # 短線過熱，警惕利多出盡
                short_tag = f"⚠️ 短線過熱 (RSI {rsi14})"
            elif rsi14 <= 30:
                rsi_adj = 55.0   # 短線超賣，醞釀技術反彈
                short_tag = f"💎 超賣反彈 (RSI {rsi14})"
            elif rsi14 >= 55:
                rsi_adj = 22.0
                short_tag = f"動能偏多 (RSI {rsi14})"
            elif rsi14 <= 45:
                rsi_adj = -22.0
                short_tag = f"動能偏弱 (RSI {rsi14})"
            else:
                rsi_adj = 0.0
                short_tag = f"量價中性 (RSI {rsi14})"

            short_score = news_score * 0.40 + mom_short * 0.35 + rsi_adj * 0.25
            short_reason = (
                f"{etf_sym} 近5日 {c5:+.1f}%、"
                f"{'站上' if price >= ma5 else '跌破'}MA5，RSI={rsi14}，量比 {vol_r}x"
            )
            short_h = _score_to_horizon(short_score, short_tag, short_reason)

            # -------- 2. 📊 中期（2週~3月）：MA20/MA60 排列 45% + 相對大盤 RS 35% + 新聞 20% --------
            ma_mid = 0.0
            ma_mid += 35 if price >= ma20 else -35
            ma_mid += 35 if price >= ma60 else -35
            ma_mid += 25 if ma20 >= ma60 else -25
            rs_score = _clamp(rs_20 * 10.0 + rs_60 * 4.5, -90, 90)
            med_score = ma_mid * 0.45 + rs_score * 0.35 + news_score * 0.20

            if price >= ma20 and ma20 >= ma60:
                med_tag = "多頭排列"
            elif price < ma20 and ma20 < ma60:
                med_tag = "空頭排列"
            elif rs_20 >= 2.0:
                med_tag = "法人資金流入"
            elif rs_20 <= -2.0:
                med_tag = "跑輸大盤轉弱"
            else:
                med_tag = "月季線糾結"

            med_reason = (
                f"{'月線>季線' if ma20 >= ma60 else '月線<季線'}，"
                f"近20日相對大盤 {rs_20:+.1f}%（近60日 {c60:+.1f}%）"
            )
            med_h = _score_to_horizon(med_score, med_tag, med_reason)

            # -------- 3. 🏛️ 長期（半年~1年+）：MA200 年線牛熊 55% + 四大總經因子 45% --------
            long_tech = 0.0
            long_tech += 45 if price >= ma200 else -45
            long_tech += 25 if ma60 >= ma200 else -25
            long_tech += _clamp(c120 * 1.8, -30, 30)
            long_tech = _clamp(long_tech, -95, 95)

            w_vix, w_tnx, w_dxy, w_oil = SECTOR_MACRO_SENSITIVITY.get(sec, (0, 0, 0, 0))
            macro_raw = (vix_high * w_vix + yield_up * w_tnx + dxy_up * w_dxy + oil_up * w_oil) * 42.0
            macro_score = _clamp(macro_raw, -90, 90)
            long_score = long_tech * 0.55 + macro_score * 0.45

            if price >= ma200 and ma60 >= ma200:
                long_tag = "長多牛市格局"
            elif price < ma200 and ma60 < ma200:
                long_tag = "年線下方承壓"
            else:
                long_tag = "年線多空轉折"

            macro_hint = "總經順風" if macro_score >= 12 else ("總經逆風" if macro_score <= -12 else "總經中性")
            long_reason = (
                f"{'穩站' if price >= ma200 else '低於'}200日年線（半年 {c120:+.1f}%），"
                f"宏觀環境屬「{macro_hint}」"
            )
            long_h = _score_to_horizon(long_score, long_tag, long_reason)

            # -------- 綜合共振評級 --------
            dirs = (short_h["direction"], med_h["direction"], long_h["direction"])
            if dirs == ("up", "up", "up"):
                resonance, res_type = "🔥 三線多頭共振", "bull"
            elif dirs == ("down", "down", "down"):
                resonance, res_type = "❄️ 三線空頭警戒", "bear"
            elif short_h["direction"] == "up" and long_h["direction"] == "down":
                resonance, res_type = "⚡ 短多反彈（長線仍弱）", "warn"
            elif short_h["direction"] == "down" and long_h["direction"] == "up":
                resonance, res_type = "💎 長多回檔（留意買點）", "pullback"
            elif med_h["direction"] == "up" and long_h["direction"] == "up":
                resonance, res_type = "📈 中長多頭結構", "bull"
            elif med_h["direction"] == "down" and long_h["direction"] == "down":
                resonance, res_type = "📉 中長偏空結構", "bear"
            else:
                resonance, res_type = "⚖️ 週期分化震盪", "neutral"

            market_meta = {
                "etf": etf_sym,
                "price": price,
                "change_1d": c1,
                "change_5d": c5,
                "change_20d": c20,
                "rsi14": rsi14,
                "rs_20d": rs_20,
                "above_ma20": price >= ma20,
                "above_ma60": price >= ma60,
                "above_ma200": price >= ma200,
            }
        else:
            # 若暫時無法取得外部行情，平滑降級使用純新聞分析
            base_h = _score_to_horizon(news_score, "僅新聞訊號", "行情暫時無法連線，先以新聞面評估")
            short_h = dict(base_h)
            med_h = _score_to_horizon(news_score * 0.65, "僅新聞訊號", "行情待同步")
            long_h = _score_to_horizon(news_score * 0.4, "僅新聞訊號", "行情待同步")
            resonance, res_type = "📡 新聞面估算中", "neutral"
            market_meta = {"etf": etf_sym, "price": None, "change_1d": 0.0, "rsi14": None, "rs_20d": 0.0}

        # 以中期與短期綜合為主顯示（前端可自由切換短/中/長視角）
        enriched.append(
            {
                **item,
                "benchmark": market_meta,
                "resonance": resonance,
                "resonance_type": res_type,
                "horizons": {
                    "short": short_h,
                    "medium": med_h,
                    "long": long_h,
                },
            }
        )

    return {
        "sector_radar": enriched,
        "macro": {
            "available": snapshot.get("available", False),
            "updated_at": snapshot.get("updated_at"),
            "cards": snapshot.get("macro_cards") or [],
        },
    }
