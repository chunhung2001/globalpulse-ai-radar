# -*- coding: utf-8 -*-
"""
GlobalPulse AI — 24 小時雲端排程腳本（旗艦版）
支援兩種模式（透過環境變數 MODE 控制）：
1. MODE=radar（預設，每 15 分鐘）：
   - 平行抓取各國最新新聞並執行 AI 產業漲跌分析（附美股/台股標的與 VIP 自選股比對）
   - 自動更新 docs/data.json，讓 GitHub Pages 手機雲端戰情室 24H 保持最新
   - 篩選 VIP 自選股或高機率快訊推播至 LINE（含防重複與單次上限保護）
2. MODE=briefing（每日台股開盤前 08:30 / 美股盤前 21:00）：
   - 抓取各國最新新聞、更新 docs/data.json
   - 發送「十大產業多空總覽 AI 晨報／晚報」精美 Flex 卡片至 LINE
"""

import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from ai_analyzer import analyze_news_item, match_watchlist
from db import SECTOR_TICKERS, SUPPORTED_COUNTRIES, TRACKED_SECTORS
from line_notifier import (
    _build_flex_message,
    _build_plain_text_message,
    _call_line_push,
    send_daily_briefing,
    should_auto_push,
)
from market_engine import enrich_sector_radar_with_horizons, get_market_snapshot
from news_fetcher import fetch_global_news

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(BASE_DIR, "state")
STATE_FILE = os.path.join(STATE_DIR, "pushed_ids.json")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
DOCS_DATA_FILE = os.path.join(DOCS_DIR, "data.json")


def _env_list(name: str, default: List[str]) -> List[str]:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    return [x.strip() for x in raw.split(",") if x.strip()]


def _env_int(name: str, default: int, min_val: int, max_val: int) -> int:
    try:
        val = int((os.environ.get(name) or "").strip())
        return max(min_val, min(max_val, val))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def load_state() -> Dict[str, Any]:
    if not os.path.isfile(STATE_FILE):
        return {"pushed_ids": [], "seen_ids": [], "last_run_at": None}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {
                "pushed_ids": list(data.get("pushed_ids") or []),
                "seen_ids": list(data.get("seen_ids") or []),
                "last_run_at": data.get("last_run_at"),
            }
    except Exception:
        return {"pushed_ids": [], "seen_ids": [], "last_run_at": None}


def save_state(state: Dict[str, Any]) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    state["pushed_ids"] = state["pushed_ids"][-800:]
    state["seen_ids"] = state["seen_ids"][-800:]
    state["last_run_at"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_existing_docs_news() -> Dict[str, Dict[str, Any]]:
    if not os.path.isfile(DOCS_DATA_FILE):
        return {}
    try:
        with open(DOCS_DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {it["id"]: it for it in (data.get("news") or []) if it.get("id")}
    except Exception:
        return {}


def compute_dashboard_from_items(items: List[Dict[str, Any]], pushed_total: int) -> Dict[str, Any]:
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

    for it in items:
        if it.get("overall_sentiment") == "up":
            bullish_news += 1
        elif it.get("overall_sentiment") == "down":
            bearish_news += 1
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
            if imp.get("direction") == "up":
                st["up_scores"].append(prob)
                st["up_count"] += 1
            elif imp.get("direction") == "down":
                st["down_scores"].append(prob)
                st["down_count"] += 1

    radar = []
    for sec, st in sector_stats.items():
        up_sum = sum(st["up_scores"])
        down_sum = sum(st["down_scores"])
        total_weight = up_sum + down_sum
        if total_weight == 0:
            direction, up_prob, down_prob, dom = "neutral", 50, 50, 50
        else:
            avg_up = up_sum / max(1, len(st["up_scores"])) if st["up_scores"] else 0
            avg_down = down_sum / max(1, len(st["down_scores"])) if st["down_scores"] else 0
            ratio_up = up_sum / total_weight
            if ratio_up >= 0.55:
                direction = "up"
                up_prob = min(96, max(55, int(round(avg_up * 0.65 + ratio_up * 35))))
                down_prob, dom = 100 - up_prob, up_prob
            elif ratio_up <= 0.45:
                direction = "down"
                down_prob = min(96, max(55, int(round(avg_down * 0.65 + (1 - ratio_up) * 35))))
                up_prob, dom = 100 - down_prob, down_prob
            else:
                direction, up_prob, down_prob, dom = "neutral", 50, 50, 50

        radar.append(
            {
                "sector": sec,
                "direction": direction,
                "up_probability": up_prob,
                "down_probability": down_prob,
                "dominant_probability": dom,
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
        "pushed_count": pushed_total,
        "sector_radar": radar,
        "countries": SUPPORTED_COUNTRIES,
        "tracked_sectors": TRACKED_SECTORS,
    }


def export_static_dashboard(
    items: List[Dict[str, Any]],
    summary: Dict[str, Any],
    settings: Dict[str, Any],
) -> None:
    """輸出靜態資料至 docs/data.json，讓 GitHub Pages 手機雲端戰情室自動更新。"""
    os.makedirs(DOCS_DIR, exist_ok=True)
    payload = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "ai_provider": settings["ai_provider"],
            "ai_model": settings["ai_model"],
        },
        "dashboard": summary,
        "news": items[:80],
    }
    with open(DOCS_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def load_cloud_settings() -> Dict[str, Any]:
    ai_key = (os.environ.get("AI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()
    default_provider = "gemini" if ai_key else "local"
    provider = (os.environ.get("AI_PROVIDER") or default_provider).strip().lower()

    return {
        "mode": (os.environ.get("MODE") or "radar").strip().lower(),  # radar | briefing
        "session_label": (os.environ.get("SESSION_LABEL") or "").strip() or None,
        "countries": _env_list("COUNTRIES", ["US", "TW", "JP", "EU", "KR", "HK"]),
        "max_items_per_country": _env_int("MAX_ITEMS_PER_COUNTRY", 5, 2, 12),
        "custom_keywords": (os.environ.get("CUSTOM_KEYWORDS") or "").strip(),
        "watchlist_keywords": (
            os.environ.get("WATCHLIST_KEYWORDS")
            or "台積電, 輝達, Nvidia, TSMC, 特斯拉, Tesla, 聯準會, Fed"
        ).strip(),
        "ai_provider": provider,
        "ai_api_key": ai_key,
        "ai_model": (os.environ.get("AI_MODEL") or ("gemini-3.5-flash-lite" if provider == "gemini" else "gpt-4o-mini")).strip(),
        "ai_base_url": (os.environ.get("AI_BASE_URL") or "https://api.openai.com/v1").strip(),
        "ai_auto_analyze_limit": _env_int("AI_BATCH_LIMIT", 10, 1, 30),
        "line_enabled": True,
        "line_channel_access_token": (os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") or "").strip(),
        "line_target_id": (os.environ.get("LINE_TARGET_ID") or "").strip(),
        "line_min_probability": _env_int("LINE_MIN_PROBABILITY", 76, 50, 99),
        "line_direction_filter": (os.environ.get("LINE_DIRECTION_FILTER") or "all").strip().lower(),
        "line_sectors": _env_list("LINE_SECTORS", []),
        "line_use_flex": _env_bool("LINE_USE_FLEX", True),
        "dashboard_url": (
            os.environ.get("DASHBOARD_URL")
            or "https://chunhung2001.github.io/globalpulse-ai-radar/"
        ).strip(),
        "max_push_per_run": _env_int("MAX_PUSH_PER_RUN", 2, 1, 10),
        "dry_run": _env_bool("DRY_RUN", False),
    }


def main() -> int:
    settings = load_cloud_settings()
    token = settings["line_channel_access_token"]
    target_id = settings["line_target_id"]
    dry_run = settings["dry_run"]
    mode = settings["mode"]

    if not dry_run and (not token or not target_id):
        print("[ERROR] 缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_TARGET_ID，請先於 GitHub Secrets 設定。")
        return 1
    if dry_run:
        settings["line_channel_access_token"] = token or "dry-run-token"
        settings["line_target_id"] = target_id or "dry-run-target"

    state = load_state()
    seen_set = set(state["seen_ids"])
    pushed_set = set(state["pushed_ids"])
    existing_docs = load_existing_docs_news()
    is_first_bootstrap = len(seen_set) == 0 and len(pushed_set) == 0

    print(
        f"[INFO] 執行模式：{mode} | 國家：{settings['countries']} | "
        f"AI 引擎：{settings['ai_provider']} | 推播門檻：≥{settings['line_min_probability']}%"
    )

    fetched = fetch_global_news(
        countries=settings["countries"],
        max_per_country=settings["max_items_per_country"],
        custom_keywords=settings["custom_keywords"],
    )
    items = fetched["items"]
    print(f"[INFO] 共抓回 {len(items)} 則新聞（錯誤數：{len(fetched['errors'])}）")

    # 合併既有與新新聞（新新聞執行分析，既有新聞直接沿用已分析資料）
    merged_map: Dict[str, Dict[str, Any]] = dict(existing_docs)
    fresh_candidates: List[Dict[str, Any]] = []
    llm_used = 0
    llm_budget = settings["ai_auto_analyze_limit"]

    for raw in items:
        nid = raw["id"]
        is_fresh = nid not in seen_set and nid not in pushed_set
        if nid in merged_map and not is_fresh:
            merged_map[nid]["line_pushed"] = nid in pushed_set
            merged_map[nid]["watchlist_hits"] = match_watchlist(merged_map[nid], settings["watchlist_keywords"])
            continue

        item_cfg = dict(settings)
        if item_cfg["ai_provider"] in ("gemini", "openai") and item_cfg["ai_api_key"]:
            if llm_used >= llm_budget:
                item_cfg["ai_provider"] = "local"
            else:
                llm_used += 1

        analysis = analyze_news_item(raw, item_cfg, force_llm=False)
        c_meta = SUPPORTED_COUNTRIES.get(raw["country"], {"name": raw["country"], "flag": "🌐"})
        merged = {
            **raw,
            **analysis,
            "country_name": c_meta["name"],
            "country_flag": c_meta["flag"],
            "line_pushed": nid in pushed_set,
            "watchlist_hits": match_watchlist({**raw, **analysis}, settings["watchlist_keywords"]),
        }
        merged_map[nid] = merged
        if is_fresh:
            state["seen_ids"].append(nid)
            ok_push, _ = should_auto_push(merged, settings)
            if ok_push:
                fresh_candidates.append(merged)

    all_news_sorted = sorted(
        merged_map.values(),
        key=lambda x: (x.get("published_at") or "", x.get("fetched_at") or ""),
        reverse=True,
    )[:80]

    summary = compute_dashboard_from_items(all_news_sorted, pushed_total=len(state["pushed_ids"]))
    mkt = enrich_sector_radar_with_horizons(summary["sector_radar"], snapshot=get_market_snapshot(force=True))
    summary["sector_radar"] = mkt["sector_radar"]
    summary["macro"] = mkt["macro"]
    print(f"[INFO] 真實行情與總經三維模型整合完成（可用：{mkt['macro']['available']}）")

    # 無論哪種模式，都同步更新手機版靜態戰情室資料 docs/data.json
    export_static_dashboard(all_news_sorted, summary, settings)
    print(f"[INFO] 已更新手機版雲端戰情室資料：{DOCS_DATA_FILE}（共 {len(all_news_sorted)} 則）")

    # 模式 A：早盤／晚盤 AI 戰情總覽晨報
    if mode == "briefing":
        print(f"[INFO] 準備發送 AI 戰情總覽晨報（dry_run={dry_run}）...")
        if not dry_run:
            ok, detail = send_daily_briefing(
                summary,
                all_news_sorted[:6],
                settings,
                session_label=settings["session_label"],
                record_db_log=False,
            )
            print(f"[{'OK' if ok else 'FAIL'}] 總覽晨報發送結果：{detail}")
            save_state(state)
            return 0 if ok else 1
        print("[DONE] Dry-run 總覽晨報驗證完成。")
        return 0

    # 模式 B：每 15 分鐘即時快訊雷達（VIP 自選股最優先，其次依最高機率排序）
    fresh_candidates.sort(
        key=lambda x: (1 if x.get("watchlist_hits") else 0, int(x.get("max_probability") or 0)),
        reverse=True,
    )
    max_push = 1 if is_first_bootstrap else settings["max_push_per_run"]
    to_push = fresh_candidates[:max_push]

    print(f"[INFO] 符合推播條件共 {len(fresh_candidates)} 則，本次精選推播 {len(to_push)} 則（dry_run={dry_run}）")

    pushed_ok = 0
    for item in to_push:
        title = item.get("title_zh") or item.get("title") or ""
        top = (item.get("impacts") or [{}])[0]
        vip_tag = f" [VIP:{','.join(item['watchlist_hits'][:2])}]" if item.get("watchlist_hits") else ""
        print(
            f"  -> [{item['country']}]{vip_tag} {title[:55]} | "
            f"{top.get('sector')} {top.get('direction')} {top.get('probability')}%"
        )
        if dry_run:
            continue

        dash_url = settings["dashboard_url"]
        msg = _build_flex_message(item, dash_url) if settings["line_use_flex"] else _build_plain_text_message(item, dash_url)
        ok, detail = _call_line_push(token, target_id, [msg])
        if not ok and settings["line_use_flex"] and "HTTP 400" in detail:
            ok, detail = _call_line_push(token, target_id, [_build_plain_text_message(item, dash_url)])

        if ok:
            pushed_ok += 1
            state["pushed_ids"].append(item["id"])
            item["line_pushed"] = True
            print("     [OK] LINE 推播成功")
        else:
            print(f"     [FAIL] {detail}")

    if not dry_run:
        # 更新已推播狀態後重寫一次 docs/data.json
        summary["pushed_count"] = len(state["pushed_ids"])
        export_static_dashboard(all_news_sorted, summary, settings)
        save_state(state)

    print(f"[DONE] 本次排程執行完畢，成功推播 {pushed_ok} 則至 LINE。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
