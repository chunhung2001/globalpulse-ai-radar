# -*- coding: utf-8 -*-
"""
GlobalPulse AI — 24 小時雲端排程推播腳本（專為 GitHub Actions / 雲端 Cron 設計）
每次執行流程：
1. 平行抓取各國最新即時新聞
2. 過濾已處理／已推播的新聞（狀態保存於 state/pushed_ids.json）
3. 執行 AI 產業漲跌機率分析（支援 Gemini / OpenAI / 內建量化引擎）
4. 篩選符合機率門檻與產業條件的重點新聞，依機率排序推播至 LINE（內建單次上限保護免費額度）
"""

import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from ai_analyzer import analyze_news_item
from line_notifier import _build_flex_message, _build_plain_text_message, _call_line_push, should_auto_push
from news_fetcher import fetch_global_news

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(BASE_DIR, "state")
STATE_FILE = os.path.join(STATE_DIR, "pushed_ids.json")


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
    # 僅保留最新 800 筆紀錄，確保檔案輕量不膨脹
    state["pushed_ids"] = state["pushed_ids"][-800:]
    state["seen_ids"] = state["seen_ids"][-800:]
    state["last_run_at"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_cloud_settings() -> Dict[str, Any]:
    ai_key = (os.environ.get("AI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()
    default_provider = "gemini" if ai_key else "local"
    provider = (os.environ.get("AI_PROVIDER") or default_provider).strip().lower()

    return {
        "countries": _env_list("COUNTRIES", ["US", "TW", "JP", "EU", "KR", "HK"]),
        "max_items_per_country": _env_int("MAX_ITEMS_PER_COUNTRY", 5, 2, 12),
        "custom_keywords": (os.environ.get("CUSTOM_KEYWORDS") or "").strip(),
        "ai_provider": provider,
        "ai_api_key": ai_key,
        "ai_model": (os.environ.get("AI_MODEL") or ("gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini")).strip(),
        "ai_base_url": (os.environ.get("AI_BASE_URL") or "https://api.openai.com/v1").strip(),
        "ai_auto_analyze_limit": _env_int("AI_BATCH_LIMIT", 10, 1, 30),
        "line_enabled": True,
        "line_channel_access_token": (os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") or "").strip(),
        "line_target_id": (os.environ.get("LINE_TARGET_ID") or "").strip(),
        # 雲端預設門檻設為 78%，兼顧精準度與 LINE 免費每月 200 則額度
        "line_min_probability": _env_int("LINE_MIN_PROBABILITY", 78, 50, 99),
        "line_direction_filter": (os.environ.get("LINE_DIRECTION_FILTER") or "all").strip().lower(),
        "line_sectors": _env_list("LINE_SECTORS", []),
        "line_use_flex": _env_bool("LINE_USE_FLEX", True),
        "dashboard_url": (os.environ.get("DASHBOARD_URL") or "http://127.0.0.1:8765/").strip(),
        "max_push_per_run": _env_int("MAX_PUSH_PER_RUN", 2, 1, 10),
        "dry_run": _env_bool("DRY_RUN", False),
    }


def main() -> int:
    settings = load_cloud_settings()
    token = settings["line_channel_access_token"]
    target_id = settings["line_target_id"]
    dry_run = settings["dry_run"]

    if not dry_run and (not token or not target_id):
        print("[ERROR] 缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_TARGET_ID，請先於 GitHub Secrets 設定。")
        return 1
    if dry_run:
        settings["line_channel_access_token"] = token or "dry-run-token"
        settings["line_target_id"] = target_id or "dry-run-target"

    state = load_state()
    seen_set = set(state["seen_ids"])
    pushed_set = set(state["pushed_ids"])
    is_first_bootstrap = len(seen_set) == 0 and len(pushed_set) == 0

    print(
        f"[INFO] 開始抓取各國新聞：{settings['countries']} | "
        f"AI 引擎：{settings['ai_provider']} | 推播門檻：≥{settings['line_min_probability']}% | "
        f"單次上限：{settings['max_push_per_run']} 則"
    )

    fetched = fetch_global_news(
        countries=settings["countries"],
        max_per_country=settings["max_items_per_country"],
        custom_keywords=settings["custom_keywords"],
    )
    items = fetched["items"]
    print(f"[INFO] 共抓回 {len(items)} 則新聞（錯誤數：{len(fetched['errors'])}）")

    # 僅分析尚未見過的新新聞
    fresh_items = [it for it in items if it["id"] not in seen_set and it["id"] not in pushed_set]
    print(f"[INFO] 過濾去重後，本次新增 {len(fresh_items)} 則待分析新聞")

    candidates: List[Dict[str, Any]] = []
    llm_used = 0
    llm_budget = settings["ai_auto_analyze_limit"]

    for raw in fresh_items:
        item_cfg = dict(settings)
        if item_cfg["ai_provider"] in ("gemini", "openai") and item_cfg["ai_api_key"]:
            if llm_used >= llm_budget:
                item_cfg["ai_provider"] = "local"
            else:
                llm_used += 1

        analysis = analyze_news_item(raw, item_cfg, force_llm=False)
        merged = {**raw, **analysis, "line_pushed": False}
        state["seen_ids"].append(raw["id"])

        ok_push, _ = should_auto_push(merged, settings)
        if ok_push:
            candidates.append(merged)

    # 依最高機率排序，挑出最關鍵的前 N 則推播，避免單次洗版或浪費免費額度
    candidates.sort(key=lambda x: int(x.get("max_probability") or 0), reverse=True)
    max_push = 1 if is_first_bootstrap else settings["max_push_per_run"]
    to_push = candidates[:max_push]

    print(f"[INFO] 符合推播門檻共 {len(candidates)} 則，本次精選推播 {len(to_push)} 則（dry_run={dry_run}）")

    pushed_ok = 0
    for item in to_push:
        title = item.get("title_zh") or item.get("title") or ""
        top = (item.get("impacts") or [{}])[0]
        print(
            f"  -> [{item['country']}] {title[:60]} | "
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
            print(f"     [OK] LINE 推播成功")
        else:
            print(f"     [FAIL] {detail}")

    if not dry_run:
        save_state(state)
    print(f"[DONE] 本次排程執行完畢，成功推播 {pushed_ok} 則至 LINE。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
