# -*- coding: utf-8 -*-
"""
多國即時財經與國際新聞抓取模組
使用公開 RSS（Google News 各國財經/頭條 + 國際主流媒體備援）平行抓取最新新聞。
"""

import hashlib
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Tuple

import requests

from db import SUPPORTED_COUNTRIES

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# 各國預設財經 / 國際焦點 RSS 來源（免 API Key、即時更新）
COUNTRY_RSS_FEEDS: Dict[str, List[Tuple[str, str]]] = {
    "US": [
        (
            "Google News US Business",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
        ),
        ("CNBC Top News", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ],
    "TW": [
        (
            "Google News 台灣財經",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        ),
        (
            "Google News 台灣科技",
            "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        ),
    ],
    "JP": [
        (
            "Google News 日本經濟",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ja&gl=JP&ceid=JP:ja",
        ),
    ],
    "EU": [
        (
            "Google News Europe Business",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-GB&gl=GB&ceid=GB:en",
        ),
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ],
    "KR": [
        (
            "Google News 韓國財經",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko",
        ),
    ],
    "HK": [
        (
            "Google News 中港財經",
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
        ),
    ],
}

_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _TAG_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_pub_date(date_str: str) -> str:
    if not date_str:
        return datetime.now(timezone.utc).isoformat()
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return datetime.now(timezone.utc).isoformat()


def _make_news_id(country: str, title: str, url: str) -> str:
    # 使用國家與正規化標題建立去重 ID，避免 Google News 轉址 URL 每次微調造成重複
    normalized = re.sub(r"\s+", " ", title.strip().lower())
    seed = f"{country}|{normalized[:120]}" if normalized else url
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]


def _extract_source_and_title(raw_title: str, source_tag: str, fallback_source: str) -> Tuple[str, str]:
    title = _clean_text(raw_title)
    source = _clean_text(source_tag) or fallback_source
    # Google News 標題常附帶 " - 媒體名稱"，自動拆分讓介面更乾淨
    if " - " in title:
        parts = title.rsplit(" - ", 1)
        if len(parts[0]) >= 8 and 1 <= len(parts[1]) <= 40:
            title = parts[0].strip()
            if not source_tag:
                source = parts[1].strip()
    return title, source


def _fetch_single_feed(country: str, feed_name: str, url: str, limit: int) -> Tuple[List[Dict[str, Any]], str]:
    """抓取並解析單一 RSS Feed。"""
    items: List[Dict[str, Any]] = []
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"},
            timeout=10,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except Exception as exc:
        return [], f"{country}/{feed_name}: {exc}"

    now_iso = datetime.now(timezone.utc).isoformat()
    channel = root.find("channel")
    raw_items = channel.findall("item") if channel is not None else root.findall(".//item")

    for node in raw_items[: limit * 2]:
        raw_title = node.findtext("title") or ""
        link = (node.findtext("link") or "").strip()
        if not raw_title or not link:
            continue
        source_el = node.find("source")
        source_text = source_el.text if source_el is not None and source_el.text else ""
        title, source = _extract_source_and_title(raw_title, source_text, feed_name)
        desc = _clean_text(node.findtext("description") or "")
        # Google News 的 description 常重複標題，去除重複雜訊
        if desc and desc.startswith(title[:20]):
            desc = ""
        pub_iso = _parse_pub_date(node.findtext("pubDate") or "")
        items.append(
            {
                "id": _make_news_id(country, title, link),
                "country": country,
                "title": title,
                "summary": desc[:320],
                "source": source,
                "url": link,
                "published_at": pub_iso,
                "fetched_at": now_iso,
            }
        )
        if len(items) >= limit:
            break

    return items, ""


def _build_keyword_feed(country: str, keywords: str) -> Tuple[str, str]:
    meta = SUPPORTED_COUNTRIES.get(country, SUPPORTED_COUNTRIES["US"])
    q = urllib.parse.quote(keywords.strip())
    url = (
        f"https://news.google.com/rss/search?q={q}"
        f"&hl={meta['lang']}&gl={meta['gl']}&ceid={meta['ceid']}"
    )
    return f"Google News ({keywords.strip()})", url


def fetch_global_news(
    countries: List[str],
    max_per_country: int = 6,
    custom_keywords: str = "",
) -> Dict[str, Any]:
    """平行抓取多個國家的最新即時新聞。"""
    tasks: List[Tuple[str, str, str, int]] = []
    valid_countries = [c for c in countries if c in SUPPORTED_COUNTRIES] or ["US", "TW"]

    for c in valid_countries:
        if custom_keywords and custom_keywords.strip():
            fname, furl = _build_keyword_feed(c, custom_keywords)
            tasks.append((c, fname, furl, max_per_country))
        feeds = COUNTRY_RSS_FEEDS.get(c, [])
        per_feed_limit = max(3, (max_per_country + len(feeds) - 1) // max(1, len(feeds)))
        for fname, furl in feeds:
            tasks.append((c, fname, furl, per_feed_limit))

    collected_by_country: Dict[str, List[Dict[str, Any]]] = {c: [] for c in valid_countries}
    errors: List[str] = []

    with ThreadPoolExecutor(max_workers=min(10, max(2, len(tasks)))) as pool:
        future_map = {
            pool.submit(_fetch_single_feed, c, fname, furl, lim): c
            for (c, fname, furl, lim) in tasks
        }
        for fut in as_completed(future_map):
            c = future_map[fut]
            items, err = fut.result()
            if err:
                errors.append(err)
            if items:
                collected_by_country[c].extend(items)

    # 每個國家依時間排序、去重並截斷至 max_per_country
    final_items: List[Dict[str, Any]] = []
    seen_ids = set()
    for c in valid_countries:
        c_items = sorted(
            collected_by_country[c],
            key=lambda x: x["published_at"],
            reverse=True,
        )
        added = 0
        for it in c_items:
            if it["id"] in seen_ids:
                continue
            seen_ids.add(it["id"])
            final_items.append(it)
            added += 1
            if added >= max_per_country:
                break

    final_items.sort(key=lambda x: x["published_at"], reverse=True)
    return {
        "items": final_items,
        "errors": errors,
        "fetched_count": len(final_items),
    }
