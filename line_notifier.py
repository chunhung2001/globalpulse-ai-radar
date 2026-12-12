# -*- coding: utf-8 -*-
"""
LINE Messaging API 推播通知模組
（因 LINE Notify 已於 2025/03 停服，本模組採用官方 LINE Messaging API Push Message）
支援 Flex Message 視覺化卡片與純文字備援，並支援條件篩選與測試訊息。
"""

from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Tuple

import requests

from db import SUPPORTED_COUNTRIES, add_line_log, mark_news_line_pushed

LINE_PUSH_ENDPOINT = "https://api.line.me/v2/bot/message/push"
TZ_TW = timezone(timedelta(hours=8))


def _format_tw_time(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone(TZ_TW).strftime("%m/%d %H:%M")
    except Exception:
        return datetime.now(TZ_TW).strftime("%m/%d %H:%M")


def should_auto_push(item: Dict[str, Any], settings: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    """判斷某則新聞是否符合使用者設定的 LINE 自動推播門檻。"""
    if not settings.get("line_enabled"):
        return False, []
    if not (settings.get("line_channel_access_token") or "").strip():
        return False, []
    if not (settings.get("line_target_id") or "").strip():
        return False, []
    if item.get("line_pushed"):
        return False, []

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
    lines = [
        f"📡 GlobalPulse AI 產業異動快訊",
        f"{country['flag']} {country['name']}｜{item.get('source', '即時新聞')} ({_format_tw_time(item.get('published_at', ''))})",
        f"━━━━━━━━━━━━",
        f"📰 {title}",
        "",
        "📊 AI 產業漲跌機率預測：",
    ]
    for imp in item.get("impacts", [])[:3]:
        arrow = "📈 看漲" if imp.get("direction") == "up" else "📉 看跌"
        lines.append(f"• {imp.get('sector')}：{arrow} {imp.get('probability')}%")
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
    header_bg = "#065F46" if sentiment == "up" else ("#9F1239" if sentiment == "down" else "#1E3A8A")
    sentiment_badge = "📈 偏多看漲訊號" if sentiment == "up" else ("📉 偏空看跌訊號" if sentiment == "down" else "⚖️ 市場焦點訊號")

    impact_rows: List[Dict[str, Any]] = []
    for imp in item.get("impacts", [])[:3]:
        is_up = imp.get("direction") == "up"
        prob = int(imp.get("probability") or 50)
        color = "#10B981" if is_up else "#F43F5E"
        tag = f"看漲 {prob}%" if is_up else f"看跌 {prob}%"
        impact_rows.append(
            {
                "type": "box",
                "layout": "vertical",
                "margin": "md",
                "paddingAll": "10px",
                "backgroundColor": "#F8FAFC",
                "cornerRadius": "8px",
                "contents": [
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
                    {
                        "type": "text",
                        "text": str(imp.get("reason") or "")[:90],
                        "size": "xs",
                        "color": "#475569",
                        "wrap": True,
                        "margin": "sm",
                    },
                ],
            }
        )

    body_contents: List[Dict[str, Any]] = [
        {
            "type": "text",
            "text": title,
            "weight": "bold",
            "size": "md",
            "color": "#0F172A",
            "wrap": True,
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
                    "text": "GLOBALPULSE AI 警報",
                    "color": "#E2E8F0",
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

    alt_text = f"[{sentiment_badge}] {title}"[:390]
    return {"type": "flex", "altText": alt_text, "contents": bubble}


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

    use_flex = bool(settings.get("line_use_flex", True))
    dash_url = (settings.get("dashboard_url") or "http://127.0.0.1:8765/").strip()
    msg = _build_flex_message(item, dash_url) if use_flex else _build_plain_text_message(item, dash_url)
    ok, detail = _call_line_push(token, target_id, [msg])

    # 若 Flex Message 因欄位長度或特殊字元被拒，自動降級為純文字重試
    if not ok and use_flex and "HTTP 400" in detail:
        ok, detail = _call_line_push(token, target_id, [_build_plain_text_message(item, dash_url)])

    title = item.get("title_zh") or item.get("title") or ""
    if ok:
        mark_news_line_pushed(item["id"])
        add_line_log(item["id"], title, "success", detail)
    else:
        add_line_log(item["id"], title, "failed", detail)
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
        "ai_summary_zh": f"您的 LINE Messaging API 已成功綁定（測試時間：{now_str}）。當各國最新新聞觸發您設定的產業漲跌機率門檻時，系統會自動發送類似卡片提醒。",
        "impacts": [
            {
                "sector": "半導體與晶片",
                "direction": "up",
                "probability": 86,
                "reason": "範例訊號：AI 晶片需求強勁，上游先進製程產能滿載。",
            },
            {
                "sector": "航運與物流",
                "direction": "down",
                "probability": 68,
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
