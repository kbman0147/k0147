#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📰 오늘의 주요 뉴스 — 검증된 큐레이션 + 공개 RSS 헤드라인.

화면(지수·시황 탭의 '📰 오늘의 주요 뉴스')은 market_data.json['market_news'] 하나만 읽는다.

- 큐레이션: data/market_news.json — 원문 기사를 확인해 사람이 정리한 카드(제목·요약·출처 링크).
  이 파일이 원본이고, 수집기는 내용을 고치지 않고 그대로 싣는다.
- 당일 자동 폴백: 큐레이션 기준일(asof)이 오늘과 다르면 옛 기사를 'N일 지남'으로 내보내지 않고,
  연합뉴스 RSS(collect_auto)의 당일·최신 기사를 키워드 규칙으로 kr·global·macro·policy 4개
  카테고리에 자동 분류해 채운다(auto_curated=True). 큐레이션이 오늘 날짜면 큐레이션이 우선한다.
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
    "예산안", "종부세", "관세", "자본시장", "배당금", "배당주", "자사주", "기준금리",
)

# 당일 자동 폴백 — RSS 제목을 4개 카테고리로 나눌 때 쓰는 가중치 규칙.
# 같은 점수면 아래 순서(kr → macro → global → policy)가 우선한다.
CAT_RULES = (
    ("kr", "국내 증시", "📊", "코스피·코스닥·수급", {
        "코스피": 3, "코스닥": 3, "증시": 2, "주가": 2, "외국인": 2, "기관": 2, "상장": 2,
        "공모주": 2, "거래소": 2, "삼성전자": 2, "SK하이닉스": 2, "시가총액": 2, "자사주": 2,
        "순매수": 2, "순매도": 2, "배당금": 2, "배당주": 2, "매매": 1}),
    ("macro", "금리·환율·매크로", "📈", "환율·금리·물가·유가", {
        "환율": 3, "원·달러": 3, "원/달러": 3, "국채": 3, "국고채": 3, "금통위": 3,
        "금리": 2, "한국은행": 2, "한은": 2, "물가": 2, "소비자물가": 2, "유가": 2, "WTI": 2,
        "브렌트": 2, "무역수지": 2, "기준금리": 2, "통안": 2, "외환보유": 2, "비농업": 2,
        "고용": 1, "실업": 1}),
    ("global", "미국·글로벌", "🌎", "뉴욕증시·해외 종목", {
        "나스닥": 3, "다우": 3, "S&P": 3, "뉴욕증시": 3, "미국증시": 3, "엔비디아": 3,
        "필라델피아": 3, "FOMC": 3, "10-Q": 3, "연준": 3, "브로드컴": 2, "테슬라": 2,
        "월가": 2, "오라클": 2, "SEC": 2, "아마존": 2, "애플": 2, "마이크로소프트": 2,
        "구글": 2, "메타": 2, "유럽증시": 2, "일본증시": 2, "중국증시": 2}),
    ("policy", "정책·세제·규제", "🏛️", "세법·법안·규제", {
        "상속세": 3, "증여세": 3, "종부세": 3, "세법": 3, "세제": 3, "시행령": 3,
        "예산안": 3, "법안": 3, "물납": 3, "과세": 3, "재경부": 3, "기획재정부": 3,
        "개정안": 3, "자본시장법": 3, "국회": 2, "규제": 2, "금융위": 2, "공정위": 2, "관세": 2}),
)

AUTO_LIMIT = 8          # 접힌 '자동 수집 헤드라인'에 보여 줄 건수
AUTO_SCAN = 30          # 당일 자동 분류에 훑어볼 RSS 건수
AUTO_PER_CAT = 3        # 자동 분류에서 카테고리당 최대 건수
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
        out.append({"title": title, "url": link, "source": source, "date": date, "time": stamp,
                    "desc": _text("description", "summary", "content")})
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


# ---------------------------------------------------------------- 자동 분류(당일 폴백)
def _classify_title(title: str) -> str:
    best_key, best = "", 0
    for key, _label, _icon, _sub, kws in CAT_RULES:
        score = sum(w for kw, w in kws.items() if kw in title)
        if score > best:
            best, best_key = score, key
    return best_key


def _tokens(title: str) -> set:
    t = re.sub(r"[^0-9A-Za-z가-힣]+", " ", _clean(title))
    return {w for w in t.split() if len(w) >= 2}


def _same_story(a: set, b: set) -> bool:
    """같은 사건의 '종합'·'단독' 기사 판정 — 짧은 쪽 기준 단어 60% 이상 겹치면 같은 기사로 본다."""
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


def _short_desc(desc: Any, limit: int = 180) -> str:
    s = _clean(desc)
    if len(s) <= limit:
        return s
    cut = s[:limit]
    for mark in (". ", "다. ", "요. "):
        at = cut.rfind(mark)
        if at >= 60:
            return cut[:at + len(mark)].strip()
    return cut.rstrip() + "…"


def auto_categories(items: Sequence[Dict[str, Any]], today: str) -> List[Dict[str, Any]]:
    """RSS 기사 → kr·global·macro·policy 카테고리(당일 우선, 카테고리당 최대 3건)."""
    today_rows = [it for it in items if (it.get("date") or "") == today]
    rest = [it for it in items if (it.get("date") or "") != today]
    buckets: Dict[str, List[Dict[str, Any]]] = {key: [] for key, *_ in CAT_RULES}
    seen_tokens: Dict[str, List[set]] = {key: [] for key, *_ in CAT_RULES}
    for it in today_rows + rest:
        title = _clean(it.get("title"))
        if not title:
            continue
        key = _classify_title(title)
        if not key or len(buckets[key]) >= AUTO_PER_CAT:
            continue
        toks = _tokens(title)
        if any(_same_story(toks, prev_t) for prev_t in seen_tokens[key]):
            continue                               # 같은 사건의 '종합'·'단독' 기사는 한 번만
        seen_tokens[key].append(toks)
        stamp = str(it.get("time") or "")
        buckets[key].append({
            "id": "auto-%s-%d" % (key, len(buckets[key]) + 1),
            "time": stamp.split(" ")[-1] if " " in stamp else "",
            "headline": title,
            "summary": _short_desc(it.get("desc")),
            "points": [],
            "sources": [{"name": _clean(it.get("source")) or "연합뉴스 RSS",
                         "url": _valid_url(it.get("url"))}],
            "auto": True,
        })
    out: List[Dict[str, Any]] = []
    for key, label, icon, sub, _kws in CAT_RULES:
        rows = buckets.get(key) or []
        if not rows:
            continue
        out.append({"key": key, "label": label, "icon": icon, "sub": sub, "items": rows})
    return out


def _auto_block(items: Sequence[Dict[str, Any]], today: str, note: str = "") -> Dict[str, Any]:
    now = dt.datetime.now().astimezone()
    return {
        "asof": today,
        "updated_at": now.isoformat(timespec="seconds"),
        "source": "연합뉴스 RSS(경제·산업·증권)",
        "items": list(items)[:AUTO_LIMIT],
        "note": note or "공개 RSS 에서 시장 관련 제목만 기계적으로 모은 목록입니다(내용 미검토).",
    }


def _build_auto_news(items: Sequence[Dict[str, Any]], today: str, curated_asof: str = "") -> Optional[Dict[str, Any]]:
    """RSS 만으로 오늘의 주요 뉴스 카드를 만든다. 분류된 기사가 없으면 None."""
    cats = auto_categories(items, today)
    if not cats:
        return None
    now = dt.datetime.now().astimezone()
    total = sum(len(c["items"]) for c in cats)
    note = ("오늘 자(2026.12.07) 수기 큐레이션이 없어 연합뉴스 RSS 제목·요약을 키워드로 자동 분류했습니다"
            "(%d건, 내용 미검토). 원문 기사로 확인해 주세요. 투자 자문이 아니며 판단의 책임은 본인에게 있습니다."
            % total)
    note = note.replace("2026.12.07", today.replace("-", "."))
    return {
        "asof": today,
        "asof_label": today.replace("-", "."),
        "updated_at": now.isoformat(timespec="seconds"),
        "title": "오늘의 주요 뉴스",
        "subtitle": "국내 증시 · 미국·글로벌 · 금리·환율 · 정책",
        "categories": cats,
        "note": note,
        "auto_curated": True,
        "curated_asof": curated_asof,
        "auto": _auto_block(items, today),
    }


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

    now = dt.datetime.now().astimezone()
    auto_items, failed = collect_auto(limit=AUTO_SCAN)
    if failed:
        say("연합뉴스 RSS 일부를 받지 못했습니다: " + ", ".join(failed))

    if not curated:
        built = _build_auto_news(auto_items, today)
        if built:
            say("수기 큐레이션이 없어 연합뉴스 RSS 로 오늘의 주요 뉴스를 자동 분류했습니다")
            return built
        say("오늘의 주요 뉴스를 만들지 못했습니다(큐레이션·직전 값 없음)")
        return None

    curated_date = str(curated.get("asof") or "")
    # 수기 큐레이션이 오늘이 아니면 옛 기사를 'N일 지남'으로 노출하지 않고 당일 RSS 로 채운다.
    if curated_date != today:
        built = _build_auto_news(auto_items, today, curated_asof=curated_date)
        if built:
            say("오늘의 주요 뉴스 큐레이션 기준일이 %s(오늘 %s) — 연합뉴스 RSS 로 당일 뉴스를 자동 분류했습니다"
                % (curated_date or "없음", today))
            return built
        if curated_date:
            days = None
            try:
                days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(curated_date)).days
            except ValueError:
                days = None
            if days is not None and days > 0:
                say("오늘의 주요 뉴스 큐레이션 기준일이 %s(오늘 %s) — 화면에 기준일을 함께 표시합니다"
                    % (curated_date, today))

    prev_auto = prev_news.get("auto") or {}
    if not auto_items and isinstance(prev_auto.get("items"), list):
        auto_items = prev_auto["items"]                    # 실패 시 직전 자동 수집분 유지
        auto_asof = prev_auto.get("asof") or ""
        auto_note = "이번 수집에서 RSS 를 받지 못해 직전 수집분을 그대로 보여 줍니다."
    else:
        auto_asof = today
        auto_note = ""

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
            "items": list(auto_items)[:AUTO_LIMIT],
            "note": auto_note or "공개 RSS 에서 시장 관련 제목만 기계적으로 모은 목록입니다(내용 미검토).",
        },
    }
    return news


def main() -> int:
    """단독 실행: data/market_data.json 의 market_news·meta.counts 만 갱신한다(전체 수집 없이)."""
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(here), "data")
    path = os.path.join(data_dir, "market_data.json")
    prev = _read_json(path) or {}
    news = attach(data_dir, prev, dt.date.today().isoformat(), warn=lambda m: print("[news]", m))
    if not news:
        return 1
    prev["market_news"] = news
    meta = prev.get("meta") if isinstance(prev.get("meta"), dict) else None
    if meta is not None:
        counts = meta.get("counts") if isinstance(meta.get("counts"), dict) else {}
        counts["market_news"] = sum(len(c.get("items") or []) for c in news.get("categories") or [])
        counts["market_news_auto"] = len((news.get("auto") or {}).get("items") or [])
        meta["counts"] = counts
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prev, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    n = sum(len(c.get("items") or []) for c in news["categories"])
    print(f"[news] 큐레이션 {n}건 · 자동 {len(news['auto']['items'])}건 · 기준 {news.get('asof')}"
          f"{' (RSS 자동 분류)' if news.get('auto_curated') else ''} → {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
