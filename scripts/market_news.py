#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📰 오늘의 주요 뉴스 — 검증된 큐레이션 + 공개 RSS 헤드라인.

화면(지수·시황 탭의 '📰 오늘의 주요 뉴스')은 market_data.json['market_news'] 하나만 읽는다.

- 큐레이션: data/market_news.json — 원문 기사를 확인해 사람이 정리한 카드(제목·요약·출처 링크).
  이 파일이 원본이고, 수집기는 내용을 고치지 않고 그대로 싣는다.
- 자동: 연합뉴스 공개 RSS에서 증시·경제 관련 헤드라인만 골라 auto.items 에 덧붙인다.
  화면에서는 접힌 '자동 수집 헤드라인'으로만 보여 준다(검토하지 않은 제목·링크).
- 실패 시: 큐레이션이든 자동 수집이든 직전 market_news 를 그대로 유지한다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

CURATED_FILE = "market_news.json"

# 공개 RSS(연합뉴스). 실패하면 그 피드만 건너뛰고, 전부 실패하면 직전 수집분을 유지한다.
FEEDS: Sequence[Tuple[str, str]] = (
    ("연합뉴스 경제", "https://www.yna.co.kr/rss/economy.xml"),
    ("연합뉴스 산업", "https://www.yna.co.kr/rss/industry.xml"),
    ("연합뉴스 증권", "https://www.yna.co.kr/rss/market.xml"),
)

# 자동 수집 헤드라인은 시장과 무관한 기사를 걸러 내고 붙인다.
# ('예산'·'증권'처럼 넓은 말은 부처 예산·증권사 인사 기사까지 끌어와서 쓰지 않는다.)
KEYWORDS = (
    "코스피", "코스닥", "증시", "주가", "주식시장", "공모주", "상장지수", "ETF", "공시",
    "환율", "원·달러", "원/달러", "엔화", "금리", "국채", "연준", "FOMC", "한국은행", "금통위",
    "소비자물가", "고용", "실업", "무역수지", "반도체", "삼성전자", "하이닉스",
    "비트코인", "이더리움", "가상자산", "디지털자산", "스테이블코인", "유가", "브렌트", "WTI",
    "예산안", "종부세", "관세", "자본시장", "배당", "자사주", "기준금리",
)

AUTO_LIMIT = 8
SKIP_PREFIX = ("[표]", "[게시판]", "[일지]", "[인사]", "[부고]", "[사고]", "[정정]", "[게재]")
TIMEOUT = 12
UA = ("Mozilla/5.0 (compatible; StockInsight/1.0; "
      "+https://kbman0147.github.io/k0147/)")


# ---------------------------------------------------------------- 공통
def _read_json(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else None
    except (OSError, ValueError):
        return None


def _clean(text: Any) -> str:
    text = re.sub(r"<[^>]+>", "", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _key(text: Any, n: int = 36) -> str:
    """제목 중복 판정용 키 — 괄호·기사 접두(…)·문장부호·공백을 없애고 앞부분만 쓴다."""
    s = _clean(text)
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)|【[^】]*】", " ", s)
    s = re.sub(r"[^0-9A-Za-z가-힣]+", "", s)
    return s[:n].lower()


def _valid_url(url: Any) -> str:
    u = str(url or "").strip()
    return u if re.match(r"^https?://", u, re.I) else ""


def _has_keyword(title: str) -> bool:
    return any(k in title for k in KEYWORDS)


def _kst_stamp(value: Any) -> Tuple[str, str]:
    """RFC822 pubDate → (YYYY-MM-DD, 'MM.DD HH:MM' KST). 못 읽으면 ('', '')."""
    try:
        d = parsedate_to_datetime(str(value or "").strip())
    except (TypeError, ValueError):
        return "", ""
    if d is None:
        return "", ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    k = d.astimezone(dt.timezone(dt.timedelta(hours=9)))
    return k.date().isoformat(), k.strftime("%m.%d %H:%M")


# ---------------------------------------------------------------- RSS
def _fetch(url: str) -> Optional[bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()
    except Exception:                                    # noqa: BLE001 — 피드 하나 실패는 치명적이지 않다
        return None


def parse_feed(raw: bytes, source: str) -> List[Dict[str, Any]]:
    """RSS 2.0 / Atom 을 같은 모양(item)으로 읽는다."""
    out: List[Dict[str, Any]] = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return out
    items = root.findall(".//item")
    if not items:                                        # Atom
        items = [el for el in root.iter() if el.tag.endswith("entry")]
    for it in items:
        def _text(*tags: str) -> str:
            for tag in tags:
                for child in it:
                    if child.tag.split("}")[-1] == tag:
                        return _clean(child.text if child.text else "".join(child.itertext()))
            return ""
        title = _text("title")
        link = ""
        for child in it:
            if child.tag.split("}")[-1] == "link":
                link = child.text or child.get("href") or ""
                if link:
                    break
        link = _valid_url(link)
        if not title or not link:
            continue
        date, stamp = _kst_stamp(_text("pubDate", "updated", "published", "dc:date"))
        out.append({"title": title, "url": link, "source": source, "date": date, "time": stamp})
    return out


def collect_auto(limit: int = AUTO_LIMIT) -> Tuple[List[Dict[str, Any]], List[str]]:
    """공개 RSS 에서 시장 관련 헤드라인을 모아 최신순으로 limit 건. (items, 실패한 피드)"""
    seen_title, seen_near, seen_url, rows, failed = set(), set(), set(), [], []
    for source, url in FEEDS:
        raw = _fetch(url)
        if not raw:
            failed.append(source)
            continue
        for row in parse_feed(raw, source):
            if row["title"].startswith(SKIP_PREFIX):
                continue
            k = _key(row["title"])
            near = _key(row["title"], 10)          # 같은 사건의 '종합'·'3년물' 중복 기사 걸러 내기
            if not k or k in seen_title or near in seen_near or row["url"] in seen_url:
                continue
            if not _has_keyword(row["title"]):
                continue
            seen_title.add(k)
            seen_near.add(near)
            seen_url.add(row["url"])
            rows.append(row)
    rows.sort(key=lambda r: (r.get("date") or "", r.get("time") or ""), reverse=True)
    return rows[:limit], failed


# ---------------------------------------------------------------- 조립
def _curated_shape_ok(obj: Optional[Dict[str, Any]]) -> bool:
    if not obj:
        return False
    cats = obj.get("categories")
    if not isinstance(cats, list) or not cats:
        return False
    for c in cats:
        if not isinstance(c, dict) or not isinstance(c.get("items"), list):
            return False
        if not c["items"]:
            return False
    return True


def attach(data_dir: str, prev: Optional[Dict[str, Any]], today: str,
           warn: Optional[Callable[[str], None]] = None) -> Optional[Dict[str, Any]]:
    """market_data['market_news'] 를 만든다. 큐레이션도 직전 값도 없으면 None."""
    say = warn or (lambda _m: None)
    prev_news = ((prev or {}).get("market_news") or {})
    curated = _read_json(os.path.join(data_dir, CURATED_FILE))

    if not _curated_shape_ok(curated):
        if curated is not None:
            say("data/market_news.json 형식이 올바르지 않아 직전 뉴스로 대체합니다")
        curated = prev_news if _curated_shape_ok(prev_news) else None
    if not curated:
        say("오늘의 주요 뉴스를 만들지 못했습니다(큐레이션·직전 값 없음)")
        return None

    now = dt.datetime.now().astimezone()
    curated_date = str(curated.get("asof") or "")
    if curated_date and curated_date != today:
        days = None
        try:
            days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(curated_date)).days
        except ValueError:
            days = None
        if days is not None and days > 0:
            say(f"오늘의 주요 뉴스 큐레이션 기준일이 {curated_date}(오늘 {today}) — 화면에 기준일을 함께 표시합니다")

    auto_items, failed = collect_auto()
    prev_auto = prev_news.get("auto") or {}
    if not auto_items and isinstance(prev_auto.get("items"), list):
        auto_items = prev_auto["items"]                    # 실패 시 직전 자동 수집분 유지
        auto_asof = prev_auto.get("asof") or ""
        auto_note = "이번 수집에서 RSS 를 받지 못해 직전 수집분을 그대로 보여 줍니다."
    else:
        auto_asof = today
        auto_note = ""
    if failed:
        say("연합뉴스 RSS 일부를 받지 못했습니다: " + ", ".join(failed))

    news: Dict[str, Any] = {
        "asof": curated_date or today,
        "asof_label": str(curated.get("asof_label") or (curated_date or today).replace("-", ".")),
        "updated_at": now.isoformat(timespec="seconds"),
        "title": str(curated.get("title") or "오늘의 주요 뉴스"),
        "subtitle": str(curated.get("subtitle") or ""),
        "categories": curated.get("categories") or [],
        "note": str(curated.get("note") or ""),
        "auto": {
            "asof": auto_asof,
            "updated_at": now.isoformat(timespec="seconds"),
            "source": "연합뉴스 RSS(경제·산업·증권)",
            "items": auto_items,
            "note": auto_note or "공개 RSS 에서 시장 관련 제목만 기계적으로 모은 목록입니다(내용 미검토).",
        },
    }
    return news


def main() -> int:
    """단독 실행: data/market_data.json 의 market_news 만 갱신한다(전체 수집 없이)."""
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(here), "data")
    path = os.path.join(data_dir, "market_data.json")
    prev = _read_json(path) or {}
    news = attach(data_dir, prev, dt.date.today().isoformat(), warn=lambda m: print("[news]", m))
    if not news:
        return 1
    prev["market_news"] = news
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prev, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    n = sum(len(c.get("items") or []) for c in news["categories"])
    print(f"[news] 큐레이션 {n}건 · 자동 {len(news['auto']['items'])}건 → {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
