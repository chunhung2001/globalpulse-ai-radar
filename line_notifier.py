# -*- coding: utf-8 -*-
"""
LINE Messaging API 推播通知模組（旗艦升級版）
支援：
1. 單則新聞 Flex Message 警報卡片（含產業漲跌機率、美股/台股代表標的、VIP 自選股標記、戰情室直達按鈕）
2. 每日台股開盤前／美股盤前 AI 戰情總覽晨報 Flex Message 卡片
3. 純文字備援、推播門檻與 VIP 自選股優先放行、一鍵測試訊息
"""

from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests

from ai_analyzer import match_watchlist
from db import SECTOR_TICKERS, SUPPORTED_COUNTRIES, add_line_log, mark_news_line_pushed

LINE_PUSH_ENDPOINT = "https://api.line.me/v2/bot/message/push"
TZ_TW = timezone(timedelta(hours=8))


def _format_tw_time(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone(TZ_TW).strftime("%m/%d %H:%M")
    except Exception:
        return datetime.now(TZ_TW).strftime("%m/%d %H:%M")


def _format_tickers_line(imp: Dict[str, Any]) -> str:
    tickers = imp.get("tickers") or SECTOR_TICKERS.get(imp.get("sector", ""), {"US": [], "TW": []})
    us = (tickers.get("US") or [])[:3]
    tw = (tickers.get("TW") or [])[:2]
    parts = []
    if us:
        parts.append("美股 " + ", ".join(us))
    if tw:
        parts.append("台股 " + ", ".join(tw))
    return " ｜ ".join(parts)


def should_auto_push(item: Dict[str, Any], settings: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    """判斷某則新聞是否符合 LINE 自動推播門檻；命中 VIP 自選股則優先放行。"""
    if not settings.get("line_enabled"):
        return False, []
    if not (settings.get("line_channel_access_token") or "").strip():
        return False, []
    if not (settings.get("line_target_id") or "").strip():
        return False, []
    if item.get("line_pushed"):
        return False, []

    # 檢查 VIP 自選股關鍵字：命中即優先推播
    watchlist_hits = match_watchlist(item, settings.get("watchlist_keywords") or "")
    item["watchlist_hits"] = watchlist_hits
    if watchlist_hits:
        return True, item.get("impacts") or []

    min_prob = int(settings.get("line_min_probability") or 72)
    dir_filter = (settings.get("line_direction_filter") or "all").lower()
    allowed_sectors = set(settings.get("line_sectors") or [])

    matched = []
    for imp in item.get("impacts", []):
        prob = int(imp.get("probability") or 0)
        direction = (imp.get("direction") or "").lower()
        sector = imp.get("sector") or ""

        if prob < min_prob:
            continue
        if dir_filter in ("up", "down") and direction != dir_filter:
            continue
        if allowed_sectors and sector not in allowed_sectors:
            continue
        matched.append(imp)

    return bool(matched), matched


def _build_plain_text_message(item: Dict[str, Any], dashboard_url: str = "http://127.0.0.1:8765/") -> Dict[str, Any]:
    country = SUPPORTED_COUNTRIES.get(item.get("country", ""), {"name": "國際", "flag": "🌐"})
    title = item.get("title_zh") or item.get("title") or "無標題"
    vip_hits = item.get("watchlist_hits") or []
    header = (
        f"⭐ VIP 自選股優先警報（{', '.join(vip_hits[:3])}）"
        if vip_hits
        else "📡 GlobalPulse AI 產業異動快訊"
    )
    lines = [
        header,
        f"{country['flag']} {country['name']}｜{item.get('source', '即時新聞')} ({_format_tw_time(item.get('published_at', ''))})",
        "━━━━━━━━━━━━",
        f"📰 {title}",
        "",
        "📊 AI 產業漲跌機率預測：",
    ]
    for imp in item.get("impacts", [])[:3]:
        arrow = "📈 看漲" if imp.get("direction") == "up" else "📉 看跌"
        lines.append(f"• {imp.get('sector')}：{arrow} {imp.get('probability')}%")
        tickers_str = _format_tickers_line(imp)
        if tickers_str:
            lines.append(f"  📌 {tickers_str}")
        if imp.get("reason"):
            lines.append(f"  └ {imp.get('reason')}")
    if item.get("ai_summary_zh"):
        lines.extend(["", f"💡 AI 解讀：{item['ai_summary_zh']}"])
    if item.get("url"):
        lines.extend(["", f"🔗 原文連結：{item['url']}"])
    dash = (dashboard_url or "").strip()
    if dash.startswith("http://") or dash.startswith("https://"):
        lines.append(f"📊 開啟戰情室：{dash}")
    return {"type": "text", "text": "\n".join(lines)[:4900]}


def _build_flex_message(item: Dict[str, Any], dashboard_url: str = "http://127.0.0.1:8765/") -> Dict[str, Any]:
    country = SUPPORTED_COUNTRIES.get(item.get("country", ""), {"name": "國際", "flag": "🌐"})
    title = (item.get("title_zh") or item.get("title") or "即時新聞")[:140]
    sentiment = item.get("overall_sentiment", "neutral")
    vip_hits = item.get("watchlist_hits") or []

    if vip_hits:
        header_bg = "#B45309"  # 金琥珀 VIP 警報
        header_left = f"⭐ VIP 自選股警報"
        sentiment_badge = "📈 偏多" if sentiment == "up" else ("📉 偏空" if sentiment == "down" else "⚡ 焦點")
    else:
        header_bg = "#065F46" if sentiment == "up" else ("#9F1239" if sentiment == "down" else "#1E3A8A")
        header_left = "GLOBALPULSE AI 警報"
        sentiment_badge = "📈 偏多看漲訊號" if sentiment == "up" else ("📉 偏空看跌訊號" if sentiment == "down" else "⚖️ 市場焦點訊號")

    impact_rows: List[Dict[str, Any]] = []
    for imp in item.get("impacts", [])[:3]:
        is_up = imp.get("direction") == "up"
        prob = int(imp.get("probability") or 50)
        color = "#10B981" if is_up else "#F43F5E"
        tag = f"看漲 {prob}%" if is_up else f"看跌 {prob}%"
        tickers_str = _format_tickers_line(imp)

        box_contents: List[Dict[str, Any]] = [
            {
                "type": "box",
                "layout": "horizontal",
                "contents": [
                    {
                        "type": "text",
                        "text": str(imp.get("sector", "產業")),
                        "weight": "bold",
                        "size": "sm",
                        "color": "#0F172A",
                        "flex": 3,
                    },
                    {
                        "type": "text",
                        "text": tag,
                        "weight": "bold",
                        "size": "sm",
                        "color": color,
                        "align": "end",
                        "flex": 2,
                    },
                ],
            },
            {
                "type": "box",
                "layout": "horizontal",
                "margin": "sm",
                "height": "6px",
                "backgroundColor": "#E2E8F0",
                "cornerRadius": "4px",
                "contents": [
                    {
                        "type": "box",
                        "layout": "vertical",
                        "width": f"{max(10, min(100, prob))}%",
                        "backgroundColor": color,
                        "cornerRadius": "4px",
                        "contents": [{"type": "filler"}],
                    }
                ],
            },
        ]
        if tickers_str:
            box_contents.append(
                {
                    "type": "text",
                    "text": f"📌 {tickers_str}",
                    "size": "xxs",
                    "weight": "bold",
                    "color": "#0369A1",
                    "wrap": True,
                    "margin": "sm",
                }
            )
        if imp.get("reason"):
            box_contents.append(
                {
                    "type": "text",
                    "text": str(imp.get("reason") or "")[:90],
                    "size": "xs",
                    "color": "#475569",
                    "wrap": True,
                    "margin": "xs",
                }
            )

        impact_rows.append(
            {
                "type": "box",
                "layout": "vertical",
                "margin": "md",
                "paddingAll": "10px",
                "backgroundColor": "#F8FAFC",
                "cornerRadius": "8px",
                "contents": box_contents,
            }
        )

    body_contents: List[Dict[str, Any]] = []
    if vip_hits:
        body_contents.append(
            {
                "type": "text",
                "text": f"🎯 命中自選關鍵字：{' / '.join(vip_hits[:4])}",
                "size": "xs",
                "weight": "bold",
                "color": "#B45309",
                "wrap": True,
                "margin": "none",
            }
        )
    body_contents.extend(
        [
            {
                "type": "text",
                "text": title,
                "weight": "bold",
                "size": "md",
                "color": "#0F172A",
                "wrap": True,
                "margin": "xs" if vip_hits else "none",
            },
            {
                "type": "text",
                "text": f"{country['flag']} {country['name']} · {item.get('source', '')} · {_format_tw_time(item.get('published_at', ''))}",
                "size": "xs",
                "color": "#64748B",
                "margin": "sm",
                "wrap": True,
            },
            {"type": "separator", "margin": "md"},
            *impact_rows,
        ]
    )

    if item.get("ai_summary_zh"):
        body_contents.append(
            {
                "type": "text",
                "text": f"💡 {str(item['ai_summary_zh'])[:180]}",
                "size": "xs",
                "color": "#334155",
                "wrap": True,
                "margin": "md",
            }
        )

    bubble: Dict[str, Any] = {
        "type": "bubble",
        "size": "mega",
        "header": {
            "type": "box",
            "layout": "horizontal",
            "backgroundColor": header_bg,
            "paddingAll": "14px",
            "contents": [
                {
                    "type": "text",
                    "text": header_left,
                    "color": "#F8FAFC",
                    "size": "xs",
                    "weight": "bold",
                    "flex": 3,
                },
                {
                    "type": "text",
                    "text": sentiment_badge,
                    "color": "#FFFFFF",
                    "size": "xs",
                    "weight": "bold",
                    "align": "end",
                    "flex": 3,
                },
            ],
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "16px",
            "contents": body_contents,
        },
    }

    footer_buttons: List[Dict[str, Any]] = []
    url = (item.get("url") or "").strip()
    if url.startswith("http://") or url.startswith("https://"):
        footer_buttons.append(
            {
                "type": "button",
                "style": "primary",
                "color": "#0F172A",
                "height": "sm",
                "action": {
                    "type": "uri",
                    "label": "閱讀新聞原文",
                    "uri": url,
                },
            }
        )

    dash = (dashboard_url or "").strip()
    if dash.startswith("http://") or dash.startswith("https://"):
        footer_buttons.append(
            {
                "type": "button",
                "style": "secondary",
                "height": "sm",
                "action": {
                    "type": "uri",
                    "label": "開啟 GlobalPulse AI 戰情室",
                    "uri": dash,
                },
            }
        )

    if footer_buttons:
        bubble["footer"] = {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "paddingAll": "12px",
            "contents": footer_buttons,
        }

    alt_text = f"[{header_left}] {title}"[:390]
    return {"type": "flex", "altText": alt_text, "contents": bubble}


def _build_briefing_flex(
    summary: Dict[str, Any],
    top_news: List[Dict[str, Any]],
    session_label: Optional[str] = None,
    dashboard_url: str = "http://127.0.0.1:8765/",
) -> Dict[str, Any]:
    """組裝每日早盤（台股開盤前）／晚盤（美股開盤前）AI 戰情總覽晨報 Flex Message。"""
    now_tw = datetime.now(TZ_TW)
    if not session_label:
        session_label = "☀️ 台股開盤前 AI 晨報" if now_tw.hour < 15 else "🌙 美股開盤前 AI 晚報"
    date_str = now_tw.strftime("%Y/%m/%d %H:%M")

    radar = summary.get("sector_radar") or []
    macro_cards = (summary.get("macro") or {}).get("cards") or []

    def _eff_score(sec_item: Dict[str, Any]) -> Tuple[str, int]:
        h = sec_item.get("horizons")
        if h and h.get("medium") and h.get("short"):
            # 晨報優先依短中期綜合判斷，避免單日新聞雜訊
            s_sc = float(h["short"].get("score", 0))
            m_sc = float(h["medium"].get("score", 0))
            l_sc = float(h["long"].get("score", 0))
            avg = s_sc * 0.35 + m_sc * 0.40 + l_sc * 0.25
            if avg >= 8:
                return "up", min(95, max(54, int(round(52 + abs(avg) * 0.43))))
            if avg <= -8:
                return "down", min(95, max(54, int(round(52 + abs(avg) * 0.43))))
            return "neutral", 50
        return sec_item.get("direction", "neutral"), int(sec_item.get("dominant_probability") or 50)

    scored_radar = []
    for s in radar:
        d, p = _eff_score(s)
        scored_radar.append({**s, "_b_dir": d, "_b_prob": p})

    bull_top = sorted(
        [s for s in scored_radar if s["_b_dir"] == "up"],
        key=lambda x: (x["_b_prob"], x.get("news_count", 0)),
        reverse=True,
    )[:3]
    bear_top = sorted(
        [s for s in scored_radar if s["_b_dir"] == "down"],
        key=lambda x: (x["_b_prob"], x.get("news_count", 0)),
        reverse=True,
    )[:3]

    def _sector_block(sec_list: List[Dict[str, Any]], is_up: bool) -> List[Dict[str, Any]]:
        if not sec_list:
            return [{"type": "text", "text": "目前尚無明顯單向強訊號", "size": "xs", "color": "#94A3B8", "margin": "xs"}]
        rows: List[Dict[str, Any]] = []
        color = "#059669" if is_up else "#E11D48"
        bg = "#ECFDF5" if is_up else "#FFF1F2"
        prefix = "看漲" if is_up else "看跌"
        for s in sec_list:
            tickers_str = _format_tickers_line(s)
            h = s.get("horizons") or {}
            hz_line = ""
            if h.get("short") and h.get("medium") and h.get("long"):
                def _ic(x: Dict[str, Any]) -> str:
                    return "▲" if x.get("direction") == "up" else ("▼" if x.get("direction") == "down" else "▬")
                hz_line = (
                    f"短{_ic(h['short'])}{h['short']['probability']}% · "
                    f"中{_ic(h['medium'])}{h['medium']['probability']}% · "
                    f"長{_ic(h['long'])}{h['long']['probability']}%"
                )
            inner = [
                {
                    "type": "box",
                    "layout": "horizontal",
                    "contents": [
                        {"type": "text", "text": s["sector"], "weight": "bold", "size": "xs", "color": "#0F172A", "flex": 3},
                        {"type": "text", "text": f"{prefix} {s['_b_prob']}%", "weight": "bold", "size": "xs", "color": color, "align": "end", "flex": 2},
                    ],
                }
            ]
            if hz_line:
                inner.append({"type": "text", "text": f"{s.get('resonance', '')}｜{hz_line}", "size": "xxs", "color": "#334155", "wrap": True, "margin": "xs"})
            if tickers_str:
                inner.append({"type": "text", "text": tickers_str, "size": "xxs", "color": "#475569", "wrap": True, "margin": "xs"})
            rows.append(
                {
                    "type": "box",
                    "layout": "vertical",
                    "backgroundColor": bg,
                    "cornerRadius": "6px",
                    "paddingAll": "8px",
                    "margin": "xs",
                    "contents": inner,
                }
            )
        return rows

    macro_summary_parts = []
    for mc in macro_cards:
        if mc.get("price") is not None and mc.get("key") in ("VIX", "TNX", "DXY", "OIL"):
            macro_summary_parts.append(f"{mc['key']} {mc['price']}{mc.get('unit','')}")
    macro_line = " ｜ ".join(macro_summary_parts)

    headline_rows: List[Dict[str, Any]] = []
    for n in top_news[:3]:
        c = SUPPORTED_COUNTRIES.get(n.get("country", ""), {"flag": "🌐", "name": "國際"})
        arrow = "📈" if n.get("overall_sentiment") == "up" else ("📉" if n.get("overall_sentiment") == "down" else "⚖️")
        t = (n.get("title_zh") or n.get("title") or "")[:62]
        headline_rows.append(
            {
                "type": "text",
                "text": f"{c['flag']} {arrow} {t}",
                "size": "xs",
                "color": "#1E293B",
                "wrap": True,
                "margin": "xs",
            }
        )

    body_contents: List[Dict[str, Any]] = [
        {
            "type": "text",
            "text": f"統計時間：{date_str} (台北)｜監控 {summary.get('total_news', 0)} 則（多 {summary.get('bullish_news', 0)} / 空 {summary.get('bearish_news', 0)}）",
            "size": "xxs",
            "color": "#64748B",
            "wrap": True,
        },
        *(
            [
                {
                    "type": "text",
                    "text": f"🌍 總經風向：{macro_line}",
                    "size": "xxs",
                    "weight": "bold",
                    "color": "#0369A1",
                    "wrap": True,
                    "margin": "xs",
                }
            ]
            if macro_line
            else []
        ),
        {"type": "separator", "margin": "md"},
        {"type": "text", "text": "📈 強勢看漲 Top 3 產業", "weight": "bold", "size": "sm", "color": "#065F46", "margin": "md"},
        *_sector_block(bull_top, True),
        {"type": "text", "text": "📉 弱勢警戒 Top 3 產業", "weight": "bold", "size": "sm", "color": "#9F1239", "margin": "md"},
        *_sector_block(bear_top, False),
    ]

    if headline_rows:
        body_contents.extend(
            [
                {"type": "separator", "margin": "md"},
                {"type": "text", "text": "🔥 全球焦點頭條速覽", "weight": "bold", "size": "sm", "color": "#0F172A", "margin": "md"},
                *headline_rows,
            ]
        )

    bubble: Dict[str, Any] = {
        "type": "bubble",
        "size": "mega",
        "header": {
            "type": "box",
            "layout": "vertical",
            "backgroundColor": "#0F172A",
            "paddingAll": "15px",
            "contents": [
                {"type": "text", "text": session_label, "color": "#38BDF8", "weight": "bold", "size": "md"},
                {"type": "text", "text": "GlobalPulse AI 十大產業多空總覽", "color": "#CBD5E1", "size": "xs", "margin": "xs"},
            ],
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "15px",
            "contents": body_contents,
        },
    }

    dash = (dashboard_url or "").strip()
    if dash.startswith("http://") or dash.startswith("https://"):
        bubble["footer"] = {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "12px",
            "contents": [
                {
                    "type": "button",
                    "style": "primary",
                    "color": "#0284C7",
                    "height": "sm",
                    "action": {
                        "type": "uri",
                        "label": "開啟 GlobalPulse AI 戰情室",
                        "uri": dash,
                    },
                }
            ],
        }

    return {"type": "flex", "altText": f"{session_label}｜全球產業多空總覽已送達", "contents": bubble}


def _call_line_push(token: str, target_id: str, messages: List[Dict[str, Any]]) -> Tuple[bool, str]:
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "to": target_id.strip(),
        "messages": messages,
    }
    try:
        resp = requests.post(LINE_PUSH_ENDPOINT, headers=headers, json=payload, timeout=12)
        if resp.status_code == 200:
            return True, "推播成功"
        return False, f"LINE API 錯誤 (HTTP {resp.status_code}): {resp.text[:240]}"
    except Exception as exc:
        return False, f"連線 LINE API 失敗: {exc}"


def push_news_to_line(item: Dict[str, Any], settings: Dict[str, Any]) -> Tuple[bool, str]:
    """將指定新聞與 AI 分析結果推送至 LINE。"""
    token = (settings.get("line_channel_access_token") or "").strip()
    target_id = (settings.get("line_target_id") or "").strip()
    if not token or not target_id:
        return False, "請先在設定中填寫 LINE Channel Access Token 與接收目標 User ID / Group ID"

    if not item.get("watchlist_hits"):
        item["watchlist_hits"] = match_watchlist(item, settings.get("watchlist_keywords") or "")

    use_flex = bool(settings.get("line_use_flex", True))
    dash_url = (settings.get("dashboard_url") or "http://127.0.0.1:8765/").strip()
    msg = _build_flex_message(item, dash_url) if use_flex else _build_plain_text_message(item, dash_url)
    ok, detail = _call_line_push(token, target_id, [msg])

    if not ok and use_flex and "HTTP 400" in detail:
        ok, detail = _call_line_push(token, target_id, [_build_plain_text_message(item, dash_url)])

    title = item.get("title_zh") or item.get("title") or ""
    if ok:
        mark_news_line_pushed(item["id"])
        add_line_log(item["id"], title, "success", detail)
    else:
        add_line_log(item["id"], title, "failed", detail)
    return ok, detail


def send_daily_briefing(
    summary: Dict[str, Any],
    top_news: List[Dict[str, Any]],
    settings: Dict[str, Any],
    session_label: Optional[str] = None,
    record_db_log: bool = True,
) -> Tuple[bool, str]:
    """發送早盤／晚盤 AI 戰情總覽晨報至 LINE。"""
    token = (settings.get("line_channel_access_token") or "").strip()
    target_id = (settings.get("line_target_id") or "").strip()
    if not token or not target_id:
        return False, "請先設定 LINE Channel Access Token 與 User ID"

    dash_url = (settings.get("dashboard_url") or "http://127.0.0.1:8765/").strip()
    msg = _build_briefing_flex(summary, top_news, session_label=session_label, dashboard_url=dash_url)
    ok, detail = _call_line_push(token, target_id, [msg])
    if record_db_log:
        add_line_log(None, session_label or "AI 戰情總覽晨報", "success" if ok else "failed", detail)
    return ok, detail


def send_test_message(settings: Dict[str, Any]) -> Tuple[bool, str]:
    """發送測試通知，驗證 LINE Messaging API 串接是否正常。"""
    token = (settings.get("line_channel_access_token") or "").strip()
    target_id = (settings.get("line_target_id") or "").strip()
    if not token or not target_id:
        return False, "請先填寫 Channel Access Token 與 User ID / Group ID"

    now_str = datetime.now(TZ_TW).strftime("%Y/%m/%d %H:%M:%S")
    test_item = {
        "id": "test",
        "country": "TW",
        "title_zh": "GlobalPulse AI 系統連線測試成功！",
        "source": "系統測試通知",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "overall_sentiment": "up",
        "watchlist_hits": ["台積電", "輝達"],
        "ai_summary_zh": f"您的 LINE Messaging API 已成功綁定（測試時間：{now_str}）。系統現已支援台股/美股連動標的、VIP 自選股警報與戰情室一鍵直達按鈕。",
        "impacts": [
            {
                "sector": "半導體與晶片",
                "direction": "up",
                "probability": 86,
                "tickers": SECTOR_TICKERS["半導體與晶片"],
                "reason": "範例訊號：AI 晶片需求強勁，上游先進製程產能滿載。",
            },
            {
                "sector": "航運與物流",
                "direction": "down",
                "probability": 68,
                "tickers": SECTOR_TICKERS["航運與物流"],
                "reason": "範例訊號：燃油與運力波動導致短線成本承壓。",
            },
        ],
        "url": "",
    }
    dash_url = (settings.get("dashboard_url") or "http://127.0.0.1:8765/").strip()
    msg = _build_flex_message(test_item, dash_url) if settings.get("line_use_flex", True) else _build_plain_text_message(test_item, dash_url)
    ok, detail = _call_line_push(token, target_id, [msg])
    add_line_log(None, "LINE 連線測試訊息", "success" if ok else "failed", detail)
    return ok, detail
