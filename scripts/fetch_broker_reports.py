#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📑 증권사 리포트 종합 — 네이버 금융 리서치(경제분석·투자전략) 최근 7일 자동 수집·요약.

화면(🧭 오늘의 판단 탭의 '📑 증권사 리포트 종합 (최근 7일)')은 market_data.json['brokerage_reports']
하나만 읽는다.

- 수집: 네이버 금융 리서치가 stock.naver.com 새 화면으로 옮겨져 예전 주소
  (finance.naver.com/research/economy_list.naver · market_info_list.naver)가 가리키던
  경제분석 · 투자전략(시황) 목록을 새 공개 JSON API
  (/api/stockSecurity/researches/v2/{economy|invest})에서 최근 7일치로 받는다.
- 선별: 리포트 10~20건. 최근성 · 주제 관련도 · 주제 다양성 · 증권사 분산(증권사당 2건 상한)으로
  고르고, 상세 API에서 PDF 원문 URL(attachUrl)을 받아 앞 2쪽 텍스트(pypdf 가 있으면)와
  네이버가 제공하는 요약 본문(content)을 합쳐 분석한다.
- 분석: 공통 의견(커버리지 상위 주제), 엇갈리는 전망(주제별 상반된 논조), 향후 1주일 핵심 지표
  3선(다음 주 일정 키워드)을 규칙으로 구조화한다. 같은 날짜의 수기 보정이
  data/broker_reports_curated.json 에 있으면 그날 원문을 읽고 정리한 문장을 우선 적용한다
  (리포트 nid 로 원문 링크·PDF 와 이어진다). 보정이 없는 날은 규칙 분석만으로 채운다.
- 실패 시: 직전 market_data.json 의 brokerage_reports 를 그대로 유지한다(수집 전체를 막지 않는다).
- 시간: 전체 15~25초 안에 끝나도록 워커 6개 · 요청 타임아웃 8초 · PDF 앞 2쪽만 · 전체 예산을 둔다.
"""
from __future__ import annotations

import concurrent.futures as _fut
import datetime as dt
import html as _html
import io
import json
import os
import re
import sys
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:                                              # PDF 앞부분 텍스트 추출(없으면 요약 본문만 사용)
    from pypdf import PdfReader                   # type: ignore
except Exception:                                 # noqa: BLE001
    PdfReader = None

# ---------------------------------------------------------------- 상수
API_BASE = "https://stock.naver.com/api/stockSecurity/researches/v2"
PAGE_BASE = "https://stock.naver.com/research"
CATEGORIES: Sequence[Tuple[str, str]] = (("economy", "경제분석"), ("invest", "투자전략·시황"))
WINDOW_DAYS = 7          # 오늘 포함 최근 7일(달력일)
MAX_REPORTS = 20         # 수집 상한(브리프: 10~20건)
AUTO_TARGET = 16         # 수기 보정이 없을 때 목표 건수
MIN_REPORTS = 10
PER_BROKER_CAP = 2
LIST_CAP = 120           # 카테고리당 목록에서 훑을 최대 건수
MAX_PDF_BYTES = 12 * 1024 * 1024
PDF_PAGES = 2
PDF_TEXT_LIMIT = 2400
TIMEOUT = 8
WORKERS = 6
TOTAL_BUDGET_SEC = 22.0
UA = ("Mozilla/5.0 (compatible; StockInsight/1.0; "
      "+https://kbman0147.github.io/k0147/)")
REPORT_HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json",
    "Referer": "https://stock.naver.com/research/economy",
}
CURATED_FILE = "broker_reports_curated.json"

# ---------------------------------------------------------------- 주제 사전
# (key, 화면 라벨, 아이콘, 키워드) — 제목에 걸리면 3점, 본문 언급은 최대 8점으로 센다.
TOPICS: Sequence[Tuple[str, str, str, Sequence[str]]] = (
    ("fed", "연준 통화정책", "🏛️", ("FOMC", "연준", "기준금리", "점도표", "워시")),
    ("inflation", "미국 물가", "📈", ("CPI", "PPI", "물가", "근원", "인플레이션")),
    ("ai", "AI·반도체", "🤖", ("AI", "반도체", "하이퍼스케일러", "데이터센터",
                              "엔비디아", "오라클", "HBM", "메모리", "마이크론")),
    ("oil", "국제유가", "🛢️", ("유가", "WTI", "원유", "OPEC", "호르무즈")),
    ("fx", "달러·환율", "💱", ("달러", "환율", "엔화", "원/달러", "달러-엔", "달러/엔")),
    ("bonds", "장단기 금리·채권", "📉", ("장단기", "금리차", "10년물", "2년물",
                                      "국채", "수익률", "스프레드")),
    ("china", "중국 경기", "🇨🇳", ("중국", "위안", "중앙경제공작회의")),
    ("korea", "국내 증시·수급", "🇰🇷", ("코스피", "코스닥", "외국인", "수급", "순매도", "사이드카")),
    ("earnings", "기업 실적·이익", "💰", ("실적", "이익 전망", "컨센서스", "리비전", "EPS")),
)
TOPIC_BY_KEY = {t[0]: t for t in TOPICS}

# 주제별 상반된 논조 — 양쪽에 서로 다른 증권사 리포트가 있으면 '엇갈리는 전망'으로 올린다.
STANCE_RULES: Dict[str, Tuple[Tuple[str, str, Sequence[str]], Tuple[str, str, Sequence[str]]]] = {
    "fed": (
        ("hawk", "필요하면 더 올린다 — 긴축 지속",
         ("추가 인상", "두 차례 추가", "두차례 추가", "매파", "긴축 지속", "최종금리",
          "3월", "백투백", "인상 전망", "인상 시사")),
        ("dove", "이번이 마지막 — 동결·인하 전환",
         ("마지막", "종료", "인하를 전망", "인하 전망", "비둘기", "동결을 이어", "이번 인상이")),
    ),
    "oil": (
        ("down", "추가 하락·하향 안정",
         ("추가 하락", "하향 안정", "유가 안정", "하락 압력", "약세", "안정세", "하락할까")),
        ("up", "과도한 기대 — 반등 전망",
         ("빠르게 반등", "재상승", "반등할 것", "반등 전망", "과도하게 반영", "공급 불안", "상승 전환")),
    ),
    "ai": (
        ("caution", "자금조달·수익성 우려가 더 크다",
         ("우려", "불확실", "경계", "자금조달", "부담", "신용리스크", "조정", "하향")),
        ("optimism", "악재는 이미 알려진 것 — 반등 여지",
         ("반등", "기회", "견조", "긍정", "호조", "미니 바운스", "하락 베팅", "회복",
          "코어 비중은 유지", "알려진 악재")),
    ),
    "inflation": (
        ("cool", "물가 둔화·안정",
         ("둔화", "안정", "하락 전환", "완화", "희망")),
        ("hot", "물가 압력 지속",
         ("압력", "지속", "재확대", "상향", "높은 수준")),
    ),
}
STANCE_TOPIC_LABEL = {"fed": "연준 추가 인상", "oil": "국제유가 방향",
                      "ai": "AI·반도체 투자", "inflation": "미국 물가"}

# 향후 1주일 핵심 지표 후보 — 리포트 본문에 '예정·다음 주·발표' 맥락으로 등장한 것만 점수를 준다.
INDICATOR_CATALOG: Sequence[Dict[str, Any]] = (
    {
        "key": "central_banks", "name": "주요국 중앙은행 금리 결정 (ECB·BOE·BOJ)",
        "keys": ("ECB", "BOE", "BOJ", "일본은행"), "ctx": r"(회의|기준금리|금리 인상|정책결정)",
        "why": "미국과 주요국의 금리 경로 차이가 달러·엔화·원화를 움직입니다. BOJ의 추가 인상 여부는 "
               "달러/엔 161엔대의 엔화 약세를 되돌릴 분수령입니다.",
        "check": "BOJ가 추가 인상·매파 가이던스를 내놓으면 엔화 강세·달러 약세로 돌아서 원화와 "
                 "신흥국 주식에 우호적입니다. 완화적이면 강달러·약엔이 이어져 원화 약세와 외국인 "
                 "매도 압력이 커질 수 있습니다.",
    },
    {
        "key": "micron", "name": "마이크론 실적 — HBM·메모리 가이던스",
        "keys": ("마이크론",), "ctx": r"(실적|발표|가이던스)",
        "why": "AI 인프라 자금조달 우려로 반도체가 흔들린 가운데, AI 메모리 수요와 HBM 가격 전망을 "
               "확인할 실적입니다. 증권사들이 반등의 계기로 주목합니다.",
        "check": "HBM·메모리 가이던스 상향과 주주환원 강화가 나오면 반도체·코스피 반등의 촉매가 됩니다. "
                 "수요 둔화나 가이던스 하향이면 AI 밸류체인 조정이 길어질 수 있습니다.",
    },
    {
        "key": "us_retail", "name": "미국 소매판매·산업생산",
        "keys": ("소매판매", "산업생산"), "ctx": r"(발표|지표|확인|둔화|예상)",
        "why": "12월 FOMC 점도표가 내년 두 차례 추가 인상을 시사한 뒤, 소비와 생산이 둔화되는지가 "
               "다음 금리 인상 확률을 가릅니다.",
        "check": "소매판매·산업생산이 예상보다 둔화되면 추가 긴축 우려가 완화돼 금리 부담이 줄어듭니다. "
                 "예상을 웃돌면 강한 경기·물가 압력으로 읽혀 금리와 달러가 다시 오를 수 있습니다.",
    },
    {
        "key": "pce", "name": "미국 근원 PCE 물가",
        "keys": ("PCE",), "ctx": r"(발표|지표)",
        "why": "연준이 보는 최종 물가지표입니다. 근원 PCE 전망이 상향된 만큼 서비스 물가 압력이 "
               "이어지는지 확인해야 합니다.",
        "check": "근원 PCE가 예상보다 둔화되면 긴축 경로가 낮아지고, 예상을 웃돌면 추가 인상 우려가 다시 커집니다.",
    },
    {
        "key": "fomc_minutes", "name": "FOMC 의사록",
        "keys": ("의사록",), "ctx": r"(공개|발표|의사록)",
        "why": "매파적 점도표 뒤 위원들의 금리 경로 논의를 확인할 수 있습니다.",
        "check": "추가 인상에 반대하는 위원이 늘면 비둘기 신호, 만장일치 긴축 강조가 나오면 매파 신호입니다.",
    },
    {
        "key": "korea_export", "name": "한국 수출·무역수지",
        "keys": ("수출", "무역수지"), "ctx": r"(발표|수출입|1~20일|1∼20일)",
        "why": "반도체 수출 강세가 국내 성장률 전망(한국은행 2027년 4.1%)을 뒷받침합니다.",
        "check": "반도체 수출 증가가 이어지면 코스피 이익 전망에 우호적, 둔화되면 성장 전망 하향 우려가 커집니다.",
    },
    {
        "key": "us_earnings", "name": "미국 빅테크 실적·가이던스",
        "keys": ("브로드컴", "엔비디아", "오라클", "테슬라"), "ctx": r"(실적 발표|실적을|실적이)",
        "why": "AI 설비투자와 자금조달 지속성을 확인하는 지표입니다.",
        "check": "AI 매출·수주잔고가 기대를 웃돌면 반도체 반등, 자본지출 축소나 잉여현금흐름 악화가 "
                 "부각되면 조정 압력이 커집니다.",
    },
)

# 목록에서 걸러 낼 제목 — 종목 리스트·ETF 신상품 소개·데일리 표 등 (시장 종합과 거리가 먼 것)
_PENALTY_RE = re.compile(
    r"(\[New K-ETF\]|New K-ETF|ETF 라인 업|EPS LIVE|Theme Rotation|Commodity Weekly|"
    r"China Weekly|신규 상장 ETF|\[QWER\]|M\.R\.I|ESG Navigator|Global ETF|ETF Catch-up|"
    r"Kiwoom ETF Weekly|글로벌 키차트|미-일 방위|Global Markets Monitor|Morning Letter)"
)
_UPCOMING_RE = re.compile(
    r"(예정|앞두고|앞둔|다음\s?주|차주|주목|관건|대기|예상되는|예상된다|\d{1,2}\s?일)"
)
_LIST_MARKERS = ("▶", "•", "- ")


# ---------------------------------------------------------------- 공통 유틸
def _read_json(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else None
    except (OSError, ValueError):
        return None


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", _html.unescape(str(text or ""))).strip()


def _valid_url(url: Any) -> str:
    u = str(url or "").strip()
    return u if re.match(r"^https?://", u, re.I) else ""


def _plain_html(raw: Any) -> str:
    """요약 본문 HTML → 한 줄 텍스트."""
    t = re.sub(r"<(br|/p|/div|/li|/tr)[^>]*>", " ", str(raw or ""), flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


def _short(text: str, limit: int = 160) -> str:
    s = _clean(text)
    if len(s) <= limit:
        return s
    cut = s[:limit]
    for mark in (". ", "다. ", "요. ", "음. "):
        at = cut.rfind(mark)
        if at >= limit * 0.5:
            return cut[:at + len(mark)].strip()
    return cut.rstrip() + "…"


def _sentences(text: str) -> List[str]:
    """마침표·물음표·느낌표 뒤에서 자르고, 불릿(- ▶ •) 앞에서도 한 번 더 나눈다."""
    out: List[str] = []
    for chunk in re.split(r"(?<=[.!?])\s+", str(text or "")):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = re.split(r"\s+(?=(?:[-▶•]\s|\d+\)\s))", chunk)
        out.extend(p.strip() for p in parts if p.strip())
    return out


def _jaccard(a: str, b: str) -> float:
    sa = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", a))
    sb = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, len(sa | sb))


def _kst_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))


def _now_kst_iso() -> str:
    return _kst_now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- 네이버 리서치 API
def _http_get(url: str, accept: str, timeout: float = TIMEOUT, limit: Optional[int] = None) -> bytes:
    req = urllib.request.Request(url, headers={**REPORT_HEADERS, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read() if limit is None else resp.read(limit)


def _api_json(url: str, timeout: float = TIMEOUT) -> Dict[str, Any]:
    raw = _http_get(url, "application/json", timeout=timeout)
    obj = json.loads(raw.decode("utf-8", "replace"))
    return obj if isinstance(obj, dict) else {}


def _fetch_list(category: str, start: str, end: str, cap: int = LIST_CAP) -> List[Dict[str, Any]]:
    """최근 7일 목록 — index 는 0부터의 오프셋, size 최대 50."""
    out: List[Dict[str, Any]] = []
    index = 0
    while len(out) < cap:
        url = "%s/%s?size=50&index=%d&startDate=%s&endDate=%s" % (
            API_BASE, category, index, start, end)
        j = _api_json(url)
        items = j.get("items") or []
        if not items:
            break
        out.extend(items)
        if not j.get("hasNext"):
            break
        index += len(items)
    return [it for it in out if start <= str(it.get("writeDate") or "")[:10] <= end]


def _fetch_detail(category: str, nid: str) -> Dict[str, Any]:
    return _api_json("%s/%s/%s" % (API_BASE, category, nid))


def _pdf_text(url: str, deadline: float) -> str:
    """PDF 앞 2쪽 텍스트. pypdf 가 없거나 실패하면 ''(요약 본문만 쓴다)."""
    if not url or PdfReader is None or time.time() > deadline:
        return ""
    try:
        raw = _http_get(url, "application/pdf", timeout=TIMEOUT, limit=MAX_PDF_BYTES + 1)
        if len(raw) > MAX_PDF_BYTES:
            return ""
        reader = PdfReader(io.BytesIO(raw))
        parts: List[str] = []
        for page in list(reader.pages)[:PDF_PAGES]:
            try:
                parts.append(page.extract_text() or "")
            except Exception:                     # noqa: BLE001 — 쪽 하나 실패는 넘어간다
                continue
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        return text[:PDF_TEXT_LIMIT]
    except Exception:                             # noqa: BLE001 — PDF 실패는 치명적이지 않다
        return ""


# ---------------------------------------------------------------- 리포트 정리·선별
def _shape(row: Dict[str, Any], category: str, label: str) -> Dict[str, Any]:
    content = _plain_html(row.get("content"))
    title = _clean(row.get("title"))
    nid = str(row.get("nid") or "")
    return {
        "nid": nid,
        "category": category,
        "category_label": label,
        "broker": _clean(row.get("brokerName")) or "증권사",
        "title": title,
        "date": str(row.get("writeDate") or "")[:10],
        "url": "%s/%s/%s" % (PAGE_BASE, category, nid),
        "pdf": "",
        "pdf_name": "",
        "summary": _short(content, 230),
        "_content": content,
        "_pdf_text": "",
        "_text": title + " " + content,
        "_topics": {},
        "_score": 0.0,
    }


def _topic_scores(title: str, text: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for key, _label, _icon, kws in TOPICS:
        th = sum(1 for kw in kws if kw in title)
        ch = sum(text.count(kw) for kw in kws)
        if th or ch:
            out[key] = th * 3 + min(ch, 8)
    return out


def _prep(r: Dict[str, Any], today: dt.date) -> None:
    r["_topics"] = _topic_scores(r["title"], r["_text"])
    score = 0.0
    score += sum(min(v, 5) for v in r["_topics"].values()) * 0.5
    if r["category"] == "economy":
        score += 3.5
    try:
        days = (today - dt.date.fromisoformat(r["date"])).days
    except ValueError:
        days = 0
    score += max(0, 4 - days) * 0.8
    if _PENALTY_RE.search(r["title"]):
        score -= 3.0
    if len(r["_content"]) > 600:
        score += 0.8
    r["_score"] = score


def _select(candidates: Sequence[Dict[str, Any]], limit: int,
            seed: Sequence[Dict[str, Any]] = ()) -> List[Dict[str, Any]]:
    """관련도 + 주제 다양성 + 증권사 분산(증권사당 2건)으로 limit 건까지 고른다."""
    chosen: List[Dict[str, Any]] = list(seed)
    picked_ids = {r["nid"] for r in chosen}
    bc: Dict[str, int] = {}
    cc: Dict[str, int] = {}
    tc: Dict[str, int] = {}
    for r in chosen:
        bc[r["broker"]] = bc.get(r["broker"], 0) + 1
        cc[r["category"]] = cc.get(r["category"], 0) + 1
        for k in r["_topics"]:
            tc[k] = tc.get(k, 0) + 1
    rows = sorted([r for r in candidates if r["nid"] not in picked_ids],
                  key=lambda r: (-r["_score"], r["date"], r["nid"]))
    while len(chosen) < limit:
        best: Optional[Dict[str, Any]] = None
        best_v = -1e9
        for r in rows:
            if r["nid"] in picked_ids:
                continue
            if bc.get(r["broker"], 0) >= PER_BROKER_CAP:
                continue
            if cc.get(r["category"], 0) >= 11:
                continue
            v = r["_score"]
            for k, val in r["_topics"].items():
                v += 2.2 * (min(val, 5) / 5.0) / (1 + tc.get(k, 0))
            if v > best_v:
                best_v, best = v, r
        if best is None:
            # 상한 때문에 모자라면 증권사 상한을 풀고 점수순으로 채운다(10건 하한 보장)
            pool = [r for r in rows if r["nid"] not in picked_ids and cc.get(r["category"], 0) < 11]
            if not pool:
                pool = [r for r in rows if r["nid"] not in picked_ids]
            if not pool:
                break
            best = max(pool, key=lambda r: (r["_score"], r["date"]))
        chosen.append(best)
        picked_ids.add(best["nid"])
        bc[best["broker"]] = bc.get(best["broker"], 0) + 1
        cc[best["category"]] = cc.get(best["category"], 0) + 1
        for k in best["_topics"]:
            tc[k] = tc.get(k, 0) + 1
    return chosen


def _enrich_one(r: Dict[str, Any], deadline: float) -> Dict[str, Any]:
    """상세 API → PDF 원문 URL → 앞 2쪽 텍스트. 각 단계 실패는 개별로 넘긴다."""
    try:
        d = _fetch_detail(r["category"], r["nid"])
        pdf = _valid_url(d.get("attachUrl"))
        if pdf:
            r["pdf"] = pdf
            r["pdf_name"] = _clean(d.get("attachName"))
        extra = _plain_html(d.get("content"))
        if len(extra) > len(r["_content"]):
            r["_content"] = extra
    except Exception:                             # noqa: BLE001
        pass
    if r["pdf"] and time.time() < deadline:
        r["_pdf_text"] = _pdf_text(r["pdf"], deadline)
    r["_text"] = " ".join(x for x in (r["title"], r["_content"], r["_pdf_text"]) if x)
    r["_topics"] = _topic_scores(r["title"], r["_text"])
    if not r["summary"]:
        r["summary"] = _short(r["_content"], 230)
    return r


def _ref(r: Dict[str, Any]) -> Dict[str, Any]:
    return {"nid": r["nid"], "broker": r["broker"], "title": r["title"], "date": r["date"],
            "url": r["url"], "pdf": r["pdf"]}


# ---------------------------------------------------------------- 자동 분석 (규칙)
def _pick_topic_sentence(r: Dict[str, Any], kws: Sequence[str], stance_kws: Sequence[str] = ()) -> str:
    """리포트에서 주제(그리고 논조)에 가장 잘 맞는 문장 하나."""
    body = r["_content"] or r["_pdf_text"] or r["_text"]
    best, best_v = "", 0.0
    for s in _sentences(body):
        s = re.sub(r"^(?:[-▶•]|\d+\))\s*", "", s).strip()
        if len(s) < 24 or len(s) > 190:
            continue
        hits = sum(1 for k in kws if k in s)
        if not hits and not any(k in r["title"] for k in kws):
            continue
        v = hits * 1.0
        if stance_kws:
            v += sum(1 for k in stance_kws if k in s) * 1.4
        v += sum(1 for cue in ("전망", "예상", "판단", "지적", "시사", "우려", "부담", "가능성",
                                "확대", "둔화", "지속", "반등", "하락", "상승", "높", "낮") if cue in s) * 0.35
        v += min(len(re.findall(r"\d", s)), 6) * 0.12
        if v > best_v:
            best_v, best = v, s
    return _short(best, 150) if best else ""


def _auto_consensus(reports: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cover: Dict[str, List[Tuple[Dict[str, Any], int]]] = {}
    for r in reports:
        for k, v in r["_topics"].items():
            cover.setdefault(k, []).append((r, v))
    ranked = sorted(cover.items(),
                    key=lambda kv: (-len({x[0]["broker"] for x in kv[1]}),
                                    -sum(x[1] for x in kv[1]), kv[0]))
    out: List[Dict[str, Any]] = []
    for topic, rows in ranked[:3]:
        _key, label, icon, kws = TOPIC_BY_KEY[topic]
        rows = sorted(rows, key=lambda x: (-x[1], x[0]["date"]))
        brokers: List[str] = []
        for r, _v in rows:
            if r["broker"] not in brokers:
                brokers.append(r["broker"])
        sents: List[str] = []
        for r, _v in rows:
            s = _pick_topic_sentence(r, kws)
            if not s or any(_jaccard(s, prev) >= 0.5 for prev in sents):
                continue
            sents.append(s)
            if len(sents) >= 2:
                break
        detail = ""
        if sents:
            detail = " / ".join("「%s」 %s" % (rows[i][0]["broker"], s) for i, s in enumerate(sents))
        out.append({
            "topic": topic, "icon": icon,
            "title": "%s — %d개 증권사 공통 화두" % (label, len(brokers)),
            "detail": detail or "여러 증권사가 공통으로 다룬 주제입니다.",
            "brokers": brokers, "count": len(brokers),
            "reports": [_ref(r) for r, _v in rows[:4]],
        })
    return out


def _stance_score(text: str, kws: Sequence[str]) -> int:
    return sum(min(text.count(k), 3) for k in kws)


def _auto_disagreements(reports: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cands: List[Dict[str, Any]] = []
    for topic, (side_a, side_b) in STANCE_RULES.items():
        _key, label, icon, topic_kws = TOPIC_BY_KEY[topic]
        picked: Dict[str, List[Tuple[Dict[str, Any], int]]] = {"a": [], "b": []}
        for r in reports:
            text = r["_text"]
            if topic not in r["_topics"] and not any(k in r["title"] for k in topic_kws):
                continue
            if r["_topics"].get(topic, 0) < 3 and not any(k in r["title"] for k in topic_kws):
                continue
            sa = _stance_score(text, side_a[2])
            sb = _stance_score(text, side_b[2])
            if sa == sb or max(sa, sb) < 2:
                continue
            picked["a" if sa > sb else "b"].append((r, max(sa, sb)))
        if not picked["a"] or not picked["b"]:
            continue
        brokers_all = {r["broker"] for r in reports if r["_topics"].get(topic)}
        if len(brokers_all) < 2:
            continue
        sides = []
        for side_def, who in ((side_a, "a"), (side_b, "b")):
            rows = sorted(picked[who], key=lambda x: (-x[1], x[0]["date"]))[:4]
            brokers: List[str] = []
            for r, _v in rows:
                if r["broker"] not in brokers:
                    brokers.append(r["broker"])
            top = rows[0][0]
            point = _pick_topic_sentence(top, topic_kws, side_def[2])
            if not point:
                point = _short(top["summary"], 140)
            sides.append({
                "key": side_def[0], "label": side_def[1],
                "brokers": brokers,
                "point": "「%s」 %s" % (top["broker"], point) if point else "",
                "reports": [_ref(r) for r, _v in rows[:3]],
            })
        n = len(picked["a"]) + len(picked["b"])
        cands.append({
            "topic": topic, "icon": icon,
            "title": "%s — %d건이 서로 다른 시각" % (STANCE_TOPIC_LABEL.get(topic, label), n),
            "summary": "%s을(를) 놓고 증권사 논조가 엇갈립니다." % STANCE_TOPIC_LABEL.get(topic, label),
            "sides": sides, "_n": n,
        })
    cands.sort(key=lambda c: -c["_n"])
    out = cands[:3]
    for c in out:
        c.pop("_n", None)
    return out


def _date_from_day(day: int, today: dt.date) -> Optional[dt.date]:
    """'17일' 같은 날짜 숫자를 오늘 기준 가장 가까운 이번/다음 달 날짜로."""
    for add_month in (0, 1):
        y, m = today.year, today.month + add_month
        if m > 12:
            y, m = y + 1, m - 12
        try:
            d = dt.date(y, m, day)
        except ValueError:
            continue
        if today <= d <= today + dt.timedelta(days=WINDOW_DAYS):
            return d
    return None


def _when_label(item: Dict[str, Any], reports: Sequence[Dict[str, Any]], today: dt.date) -> str:
    """본문의 '(17일)' 같은 날짜 표기를 찾아 '12/17 · 12/18' 로. 못 찾으면 ''."""
    keys = item["keys"]
    found: List[str] = []
    pat = re.compile(r"(" + "|".join(re.escape(k) for k in keys) + r")[^.\n]{0,18}?(\d{1,2})\s*일")
    for r in reports:
        for m in pat.finditer(r["_text"]):
            d = _date_from_day(int(m.group(2)), today)
            if d:
                lab = "%d/%d" % (d.month, d.day)
                if lab not in found:
                    found.append(lab)
        if len(found) >= 3:
            break
    return " · ".join(found[:3])


def _auto_indicators(reports: Sequence[Dict[str, Any]], today: dt.date) -> List[Dict[str, Any]]:
    scored: List[Tuple[float, Dict[str, Any], List[Dict[str, Any]]]] = []
    for item in INDICATOR_CATALOG:
        keys = item["keys"]
        ctx = re.compile(item.get("ctx") or r"(발표|예정)")
        evidence: List[Dict[str, Any]] = []
        title_hit = 0
        for r in reports:
            if not any(k in r["_text"] for k in keys):
                continue
            if any(k in r["title"] for k in keys):
                title_hit += 1
            for s in _sentences(r["_text"]):
                if (any(k in s for k in keys) and ctx.search(s) and _UPCOMING_RE.search(s)):
                    evidence.append(r)
                    break
        if not evidence:
            continue
        brokers = []
        for r in evidence:
            if r["broker"] not in brokers:
                brokers.append(r["broker"])
        when = _when_label(item, reports, today)
        score = len(brokers) * 1.0 + len(evidence) * 0.35 + title_hit * 0.5 + (1.5 if when else 0.0)
        scored.append((score, item, evidence))
    scored.sort(key=lambda x: (-x[0], x[1]["key"]))
    out: List[Dict[str, Any]] = []
    for i, (score, item, evidence) in enumerate(scored[:3]):
        brokers: List[str] = []
        for r in evidence:
            if r["broker"] not in brokers:
                brokers.append(r["broker"])
        evidence = sorted(evidence, key=lambda r: (r["date"], r["_score"]), reverse=True)
        out.append({
            "rank": i + 1, "key": item["key"], "name": item["name"],
            "when": _when_label(item, reports, today),
            "why": item["why"], "check": item["check"],
            "brokers": brokers, "count": len(evidence),
            "reports": [_ref(r) for r in evidence[:3]],
        })
    return out


# ---------------------------------------------------------------- 수기 보정 (같은 날짜만)
def _load_curated(data_dir: str, today: str) -> Optional[Dict[str, Any]]:
    obj = _read_json(os.path.join(data_dir, CURATED_FILE)) or {}
    entry = obj.get(today) if isinstance(obj, dict) else None
    return entry if isinstance(entry, dict) else None


def _curated_nids(entry: Optional[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    if not entry:
        return out
    def add(n: Any) -> None:
        s = str(n or "").strip()
        if s and s not in out:
            out.append(s)
    for item in entry.get("consensus") or []:
        for n in item.get("nids") or []:
            add(n)
    for item in entry.get("disagreements") or []:
        for side in item.get("sides") or []:
            for n in side.get("nids") or []:
                add(n)
    for item in entry.get("indicators") or []:
        for n in item.get("nids") or []:
            add(n)
    return out


def _curated_refs(nids: Any, by_nid: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for n in nids or []:
        key = str(n)
        r = by_nid.get(key)
        if r and key not in seen:
            seen.add(key)
            out.append(_ref(r))
    return out


def _brokers_of(refs: Sequence[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for ref in refs:
        b = ref.get("broker") or ""
        if b and b not in out:
            out.append(b)
    return out


def _apply_curated(entry: Dict[str, Any], chosen_by_nid: Dict[str, Dict[str, Any]],
                   auto: Dict[str, List[Dict[str, Any]]]) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, bool]]:
    """수기 보정이 있는 섹션만 바꿔 끼운다. 리포트 링크가 하나도 안 맞으면 그 섹션은 규칙 결과 유지."""
    out = {"consensus": [], "disagreements": [], "indicators": []}
    for item in entry.get("consensus") or []:
        refs = _curated_refs(item.get("nids"), chosen_by_nid)
        if not refs:
            continue
        out["consensus"].append({
            "topic": str(item.get("topic") or ""), "icon": str(item.get("icon") or "📌"),
            "title": _clean(item.get("title")), "detail": _clean(item.get("detail")),
            "brokers": _brokers_of(refs), "count": len(_brokers_of(refs)), "reports": refs,
        })
    for item in entry.get("disagreements") or []:
        sides = []
        for side in item.get("sides") or []:
            refs = _curated_refs(side.get("nids"), chosen_by_nid)
            if not refs:
                continue
            sides.append({
                "label": _clean(side.get("label")), "point": _clean(side.get("point")),
                "brokers": _brokers_of(refs), "reports": refs,
            })
        if len(sides) < 2:
            continue
        out["disagreements"].append({
            "topic": str(item.get("topic") or ""), "icon": str(item.get("icon") or "⚖️"),
            "title": _clean(item.get("title")), "summary": _clean(item.get("summary")),
            "sides": sides,
        })
    for i, item in enumerate(entry.get("indicators") or []):
        refs = _curated_refs(item.get("nids"), chosen_by_nid)
        if not item.get("name"):
            continue
        out["indicators"].append({
            "rank": i + 1, "key": str(item.get("key") or "custom"), "name": _clean(item.get("name")),
            "when": _clean(item.get("when")), "why": _clean(item.get("why")),
            "check": _clean(item.get("check")), "brokers": _brokers_of(refs), "count": len(refs),
            "reports": refs,
        })
    flags = {k: bool(out[k]) for k in out}
    return {k: (out[k] or auto[k]) for k in out}, flags


# ---------------------------------------------------------------- 조립
def _public_report(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "nid": r["nid"], "broker": r["broker"], "title": r["title"], "date": r["date"],
        "category": r["category"], "category_label": r["category_label"],
        "url": r["url"], "pdf": r["pdf"], "pdf_name": r["pdf_name"], "summary": r["summary"],
    }


def attach(data_dir: str, prev: Optional[Dict[str, Any]], today: str,
           warn: Optional[Callable[[str], None]] = None,
           today_fixed: bool = False) -> Optional[Dict[str, Any]]:
    """market_data['brokerage_reports'] 를 만든다. 실패하면 None(호출부가 직전 값 유지)."""
    say = warn or (lambda _m: None)
    t0 = time.time()
    deadline = t0 + TOTAL_BUDGET_SEC
    try:
        today_d = dt.date.fromisoformat(today)
    except ValueError:
        today_d = _kst_now().date()
    if not today_fixed:
        # GitHub Actions 러너(UTC)는 08:30 KST = 23:30 UTC 전날이라 today 가 하루 전으로 온다.
        # KST 기준으로 0~1일 차이면 KST 오늘로 맞춘다(--today 로 지정한 과거 날짜는 그대로).
        kt = _kst_now().date()
        if 0 <= (kt - today_d).days <= 1:
            today_d = kt
    today = today_d.isoformat()
    start_d = today_d - dt.timedelta(days=WINDOW_DAYS - 1)
    start, end = start_d.isoformat(), today

    # 1) 목록 수집 (경제분석 + 투자전략·시황)
    candidates: List[Dict[str, Any]] = []
    seen_nid = set()
    failed_cats: List[str] = []
    for cat, label in CATEGORIES:
        try:
            rows = _fetch_list(cat, start, end)
        except Exception as e:                    # noqa: BLE001 — 한 카테고리 실패는 나머지로 진행
            failed_cats.append(cat)
            say("네이버 리서치 %s 목록을 받지 못했습니다 — %s" % (label, e))
            continue
        for row in rows:
            r = _shape(row, cat, label)
            if not r["nid"] or not r["title"] or r["nid"] in seen_nid:
                continue
            seen_nid.add(r["nid"])
            _prep(r, today_d)
            candidates.append(r)
    if not candidates:
        say("증권사 리포트를 한 건도 받지 못했습니다(직전 값 유지)")
        return None
    if len(candidates) < MIN_REPORTS:
        say("최근 %d일 리포트가 %d건뿐입니다 — 모은 것만 싣습니다" % (WINDOW_DAYS, len(candidates)))

    # 2) 선별 — 수기 보정이 그날 있으면 보정이 가리키는 리포트를 먼저 넣는다
    curated = _load_curated(data_dir, today)
    by_nid = {r["nid"]: r for r in candidates}
    forced_ids = [n for n in _curated_nids(curated) if n in by_nid][:MAX_REPORTS]
    seed = [by_nid[n] for n in forced_ids]
    target = min(MAX_REPORTS, max(MIN_REPORTS, AUTO_TARGET))
    if len(seed) < target:
        seed = _select(candidates, target, seed=seed)
    elif len(seed) > MAX_REPORTS:
        seed = seed[:MAX_REPORTS]

    # 3) 상세 + PDF 앞부분 텍스트 (병렬, 전체 예산 안에서)
    with _fut.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        enriched = list(ex.map(lambda r: _enrich_one(r, deadline), seed))
    chosen = sorted(enriched, key=lambda r: (r["date"], r["_score"], r["nid"]), reverse=True)
    chosen_by_nid = {r["nid"]: r for r in chosen}

    # 4) 분석 — 규칙 결과를 만들고, 그날 수기 보정이 있으면 섹션별로 덮어쓴다
    auto = {
        "consensus": _auto_consensus(chosen),
        "disagreements": _auto_disagreements(chosen),
        "indicators": _auto_indicators(chosen, today_d),
    }
    used_curated = False
    if curated:
        analysis, flags = _apply_curated(curated, chosen_by_nid, auto)
        used_curated = any(flags.values())
    else:
        analysis = auto

    brokers: List[str] = []
    for r in chosen:
        if r["broker"] not in brokers:
            brokers.append(r["broker"])
    cats = {cat: sum(1 for r in chosen if r["category"] == cat) for cat, _ in CATEGORIES}
    note = ("네이버 금융 리서치에 공개된 최근 %d일 리포트 %d건을 자동으로 모아 증권사 의견을 정리한 "
            "참고 자료입니다. 원문 제목·PDF 링크로 직접 확인할 수 있으며, 투자 자문이 아닙니다."
            % (WINDOW_DAYS, len(chosen)))
    return {
        "asof": today,
        "asof_label": today.replace("-", "."),
        "window": {"start": start, "end": end, "days": WINDOW_DAYS},
        "updated_at": _now_kst_iso(),
        "title": "증권사 리포트 종합",
        "source": "NAVER 금융 리서치 공개 API (경제분석 · 투자전략·시황)",
        "source_urls": ["https://finance.naver.com/research/economy_list.naver",
                        "https://finance.naver.com/research/market_info_list.naver"],
        "total_collected": len(chosen),
        "brokers": brokers,
        "categories": cats,
        "consensus": analysis["consensus"],
        "disagreements": analysis["disagreements"],
        "indicators": analysis["indicators"],
        "reports": [_public_report(r) for r in chosen],
        "analysis_source": "curated+auto" if used_curated else "auto",
        "note": note,
        "warnings": (["카테고리 수집 실패: " + ", ".join(failed_cats)] if failed_cats else []),
    }


# ---------------------------------------------------------------- 단독 실행
def main(argv: Optional[Sequence[str]] = None) -> int:
    """단독 실행: data/market_data.json 의 brokerage_reports·meta.counts 만 갱신한다."""
    args = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in args
    verbose = "--verbose" in args or "-v" in args
    today = None
    if "--today" in args:
        try:
            today = args[args.index("--today") + 1]
            dt.date.fromisoformat(today)
        except (IndexError, ValueError):
            print("--today 는 YYYY-MM-DD 형식이어야 합니다", file=sys.stderr)
            return 2
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(here), "data")
    path = os.path.join(data_dir, "market_data.json")
    prev = _read_json(path) or {}
    if not today:
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    t0 = time.time()
    block = attach(data_dir, prev, today=today,
                   warn=lambda m: print("[reports]", m, file=sys.stderr),
                   today_fixed=("--today" in args))
    if not block:
        return 1
    took = time.time() - t0
    if dry:
        print(json.dumps({k: block[k] for k in ("asof", "window", "total_collected", "brokers",
                                                "categories", "analysis_source", "consensus",
                                                "disagreements", "indicators")},
                         ensure_ascii=False, indent=2))
        print("[reports] %.1fs · %d건 · 증권사 %d곳 · 분석 %s" % (
            took, block["total_collected"], len(block["brokers"]), block["analysis_source"]),
            file=sys.stderr)
        return 0

    prev["brokerage_reports"] = block
    meta = prev.get("meta") if isinstance(prev.get("meta"), dict) else None
    if meta is not None:
        counts = meta.get("counts") if isinstance(meta.get("counts"), dict) else {}
        counts["brokerage_reports"] = block["total_collected"]
        counts["brokerage_reports_brokers"] = len(block["brokers"])
        meta["counts"] = counts
        sources = meta.get("sources") if isinstance(meta.get("sources"), list) else []
        src_name = "NAVER 금융 리서치 공개 API"
        if not any((s or {}).get("name") == src_name for s in sources):
            sources.append({"name": src_name,
                            "use": "📑 증권사 리포트 종합 — 최근 7일 경제분석·투자전략 리포트(제목·요약·PDF 링크)"})
            meta["sources"] = sources
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prev, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    print("[reports] %s · 최근 %d일(%s~%s) %d건 · 증권사 %d곳 · 공통 %d / 이견 %d / 지표 %d · 분석 %s · %.1fs → %s" % (
        block["asof"], WINDOW_DAYS, block["window"]["start"], block["window"]["end"],
        block["total_collected"], len(block["brokers"]), len(block["consensus"]),
        len(block["disagreements"]), len(block["indicators"]), block["analysis_source"], took, path))
    if verbose:
        for c in block["consensus"]:
            print("  · 공통:", c["title"])
        for c in block["disagreements"]:
            print("  · 이견:", c["title"], " / ".join(s["label"] for s in c["sides"]))
        for c in block["indicators"]:
            print("  · 지표%d: %s (%s)" % (c["rank"], c["name"], c.get("when") or "일정 미확인"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
