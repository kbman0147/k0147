#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매크로 국면 점수 — 외부 변수 6개를 0~100점으로 묶어 공격/중립/방어를 판정한다.

무엇을 만드나
-------------
`market_data.json` 의 `macro_regime` 블록

  · component 6개 (각 0~100점, 50 = 중립)
      1. 유동성         20%  고객예탁금 20거래일 추세 + 신용잔고/예탁금 비율의 안정
      2. 통화정책·금리  20%  미국 10년물 수준·20일 변화 + **미국 기준금리 사이클과 선반영(2년물 괴리)**
                             + 10Y−2Y 금리차(역전 해소 방향) + 한국 10년물
      3. 원/달러 환율   15%  1,300원 기준 수준 + 20·60일 원화 강약
      4. 국제유가       15%  WTI 수준(인플레 부담) + 20·60일 급등·급락
      5. 미국 실업률    15%  FRED UNRATE 수준 + 3개월 변화 + 삼 법칙(Sahm rule) 경보
      6. D램·반도체     15%  필라델피아 반도체지수(^SOX) + 마이크론(MU) + 삼성전자·SK하이닉스 모멘텀
  · `score` 가중합(가용 변수만으로 재정규화) → `regime` 공격(≥62)/중립(42~61)/방어(≤41)
  · `fed` — 지금 기준금리 사이클(목표범위·직전 변동·6개월 누적·2년물 괴리 선반영)

왜 ‘인상’ 자체가 아니라 ‘선반영’을 보나
--------------------------------------
기준금리 인상은 결정 전에 이미 시장 금리·주가에 반영된다. 그래서 ‘지난번에 올렸다’를
새 악재처럼 크게 세면 이미 지나간 재료를 두 번 세게 된다. 시장이 앞으로를 어떻게 값에
넣고 있는지는 정책금리 기대가 가장 민감하게 붙는 **2년물 − 기준금리 상단**으로 읽는다.

  · US2Y − 기준금리 상단 > +0.50%p → 추가 인상 선반영(긴축 압력, 감점)
  · US2Y − 기준금리 상단 < −0.50%p → 인하 선반영(완화 기대, 가점)
  · 그 사이                          → 균형(중립, 최근 기준금리 사이클만 보조 반영)

어디에 쓰나
-----------
· 지수·시황 탭의 🌐 매크로 국면 카드
· 종목 발굴의 종합 투자 우선순위 가점·감점(방어면 배당·저PER·인버스, 공격이면 반도체·수출)
· 모의투자 A~E 팀의 신규 진입 기준 점수(방어 국면 +3점)

한계
----
· D램 고정거래가격(DRAMeXchange/TrendForce 유료 데이터)은 공개 API 가 없어 수집하지 않는다.
  대신 반도체지수·메모리 대표주·마이크론의 모멘텀으로 업황을 **프록시**하고, TrendForce 공개
  보도자료의 최신 D램 제목을 근거로 함께 보여 준다(수치 점수에는 넣지 않는다).
· 점수는 기술적 참고 지표이며 투자 자문이 아니다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import fetch_data as F

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
# FRED 는 브라우저 UA 를 봇으로 보고 응답하지 않는다 → 앱 UA(2026-12 확인).
FRED_HEADERS = {"User-Agent": "StockInsight/1.0 (semin0147@gmail.com)", "Accept": "text/csv,*/*"}
TRENDFORCE_NEWS = "https://www.trendforce.com/presscenter/news"
TRENDFORCE_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockInsight/1.0)"}

WEIGHTS: List[Tuple[str, str, str, int]] = [
    ("liquidity", "유동성", "💧", 20),
    ("rates", "통화정책·금리", "🏦", 20),
    ("fx", "원/달러 환율", "💱", 15),
    ("oil", "국제유가(WTI)", "🛢️", 15),
    ("unemployment", "미국 실업률", "👷", 15),
    ("dram", "D램·반도체 업황", "🧠", 15),
]
OFFENSE_AT = 62.0
DEFENSE_AT = 42.0


# ------------------------------------------------------------------ 작은 도우미
def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _cl(v: float, lo: float, hi: float) -> float:
    """0을 중심으로 한 가감(±)을 lo~hi 로 자른다."""
    return lo if v < lo else (hi if v > hi else v)


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None       # NaN 제외
    try:
        f = float(str(v).strip())
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _ffill(seq: Sequence[Any]) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    last: Optional[float] = None
    for x in seq or []:
        v = _num(x)
        if v is not None:
            last = v
        out.append(last)
    return out


def _chg_pct(seq: Sequence[Any], n: int) -> Optional[float]:
    """마지막 값과 n칸 앞 값의 % 변화(결측은 직전 값으로 채운다)."""
    v = _ffill(seq)
    if len(v) < 2 or v[-1] is None:
        return None
    back = max(0, len(v) - 1 - n)
    base = v[back]
    if base in (None, 0):
        return None
    return (v[-1] - base) / abs(base) * 100.0


def _diff(seq: Sequence[Any], n: int) -> Optional[float]:
    """마지막 값 − n칸 앞 값(금리 %p, 실업률 %p 처럼 %가 아닌 차이)."""
    v = _ffill(seq)
    if len(v) < 2 or v[-1] is None:
        return None
    back = max(0, len(v) - 1 - n)
    base = v[back]
    if base is None:
        return None
    return v[-1] - base


def _mom(closes: Sequence[Any], n: int) -> Optional[float]:
    c = [x for x in (_num(v) for v in closes or []) if x is not None]
    if len(c) < n + 1 or not c[-1 - n]:
        return None
    return (c[-1] / c[-1 - n] - 1.0) * 100.0


def _item(items: Sequence[Dict[str, Any]], key: str) -> Optional[Dict[str, Any]]:
    for x in items or []:
        if x.get("key") == key:
            return x
    return None


def _fred_daily(series_id: str, months: int = 4) -> Dict[str, float]:
    """FRED 일별 CSV → {"YYYY-MM-DD": 값} (최근 months 개월만 남긴다)."""
    raw = F.http_get(FRED_CSV.format(sid=series_id), timeout=40, retries=2, headers=FRED_HEADERS)
    if not raw:
        F.warn(f"FRED {series_id} 수집 실패 — 매크로 점수는 직전 값/대체 지표로 계산합니다")
        return {}
    cut = (dt.date.today() - dt.timedelta(days=31 * months)).isoformat()
    out: Dict[str, float] = {}
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        if i == 0 or "," not in line:
            continue
        day, val = line.split(",", 1)
        v = _num(val)
        if v is not None and day[:10] >= cut:
            out[day[:10]] = v
    return out


def _fred_last(series: Dict[str, float]) -> Tuple[Optional[str], Optional[float]]:
    if not series:
        return None, None
    day = max(series)
    return day, series[day]


def _fred_chg(series: Dict[str, float], back: int) -> Optional[float]:
    """영업일 기준 back칸 앞 값과의 차이(관측치가 성긴 시리즈도 사용)."""
    if len(series) < back + 1:
        return None
    days = sorted(series)
    return series[days[-1]] - series[days[-1 - back]]


def _fred_monthly(series_id: str) -> Dict[str, float]:
    raw = F.http_get(FRED_CSV.format(sid=series_id), timeout=40, retries=2, headers=FRED_HEADERS)
    if not raw:
        F.warn(f"FRED {series_id} 수집 실패 — 미국 실업률은 직전 수집값을 유지합니다")
        return {}
    out: Dict[str, float] = {}
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        if i == 0 or "," not in line:
            continue
        day, val = line.split(",", 1)
        v = _num(val)
        if v is not None and len(day) >= 7:
            out[day[:7]] = v
    return out


def _state(score: Optional[float], good: str = "우호", mid: str = "보통", bad: str = "부담",
           hi: float = 60.0, lo: float = 42.0) -> Tuple[str, str]:
    """점수 → (상태 문구, 색 구분)."""
    if score is None:
        return "자료 없음", "neutral"
    if score >= hi:
        return good, "buy"
    if score <= lo:
        return bad, "sell"
    return mid, "neutral"


# ------------------------------------------------------------------ 수집(보조)
def dram_news() -> Optional[Dict[str, Any]]:
    """TrendForce 공개 보도자료에서 가장 최근 'DRAM' 제목 1건 — 근거 표시용."""
    raw = F.http_get(TRENDFORCE_NEWS, timeout=20, retries=1, headers=TRENDFORCE_HEADERS)
    if not raw:
        return None
    txt = raw.decode("utf-8", "replace")
    for href, inner in re.findall(r'<a[^>]+href="([^"]*presscenter/news/[^"]*\.html)"[^>]*>(.*?)</a>',
                                  txt, re.S):
        title = re.sub(r"<[^>]+>", "", inner)
        title = re.sub(r"\s+", " ", title).strip()
        if "DRAM" not in title:
            continue
        m = re.search(r"(\d{8})-(\d+)\.html", href)
        day = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else None
        return {"title": title, "url": "https://www.trendforce.com" + href,
                "date": day, "source": "TrendForce 보도자료(공개)"}
    return None


# ------------------------------------------------------------------ 6대 변수 점수
def score_liquidity(kr: Optional[Dict[str, Any]], prev: Optional[Dict[str, Any]] = None
                    ) -> Dict[str, Any]:
    """고객예탁금 추세(증가=우호) + 신용잔고/예탁금 비율의 안정(과열이면 감점)."""
    items = (kr or {}).get("items") or []
    dep = _item(items, "DEPOSIT")
    ratio = _item(items, "CREDIT_RATIO")
    dep20 = _chg_pct((dep or {}).get("spark") or [], 20) if dep else None
    ratio_lv = _num((ratio or {}).get("value"))
    ratio20 = _diff((ratio or {}).get("spark") or [], 20) if ratio else None

    if dep20 is None and ratio_lv is None:
        p = (prev or {}).get("components") or []
        old = _item(p, "liquidity")
        if old:
            return dict(old, stale=True)
        return {"key": "liquidity", "name": "유동성", "emoji": "💧", "weight": 20,
                "score": None, "state": "자료 없음", "tone": "neutral",
                "value": "—", "basis": [], "contribution": 0,
                "source": "네이버 증시자금동향", "asof": (kr or {}).get("asof")}

    score = 50.0
    basis: List[str] = []
    if dep20 is not None:
        score += _cl(dep20 * 2.0, -10, 12)
        basis.append(f"고객예탁금 20거래일 {dep20:+.1f}%")
    if ratio20 is not None:
        score += _cl(-ratio20 * 4.0, -10, 8)      # 신용 비율 급등은 과열 → 감점
        basis.append(f"신용잔고/예탁금 20거래일 {ratio20:+.1f}%p")
    if ratio_lv is not None:
        lv_adj = -8 if ratio_lv > 32 else (-3 if ratio_lv > 28 else (3 if ratio_lv < 24 else 0))
        score += lv_adj
        basis.append(f"신용잔고/예탁금 {ratio_lv:.1f}%")
    score = _clamp(score)
    state, tone = _state(score, "유동성 풍부", "유동성 보통", "유동성 위축")
    val = []
    if dep20 is not None:
        val.append(f"예탁금 {dep20:+.1f}%(20일)")
    if ratio_lv is not None:
        val.append(f"신용/예탁 {ratio_lv:.1f}%")
    return {"key": "liquidity", "name": "유동성", "emoji": "💧", "weight": 20,
            "score": round(score, 1), "state": state, "tone": tone,
            "value": " · ".join(val) or "—", "basis": basis, "contribution": 0,
            "source": "네이버 증시자금동향(금융투자협회 통계 기반)",
            "asof": (kr or {}).get("asof")}


def score_rates(bonds: Optional[Dict[str, Any]], macro_series: Optional[Dict[str, Any]],
                us_spread: Optional[Dict[str, Any]],
                us10_series: Optional[Dict[str, float]] = None,
                spread_series: Optional[Dict[str, float]] = None,
                fed: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """미국 10년물 수준·변화 + 기준금리 사이클·선반영(2년물 괴리) + 10Y−2Y + 한국 10년물.

    기준금리 인상 자체는 시장에 이미 반영돼 있으므로, ‘지난 변동’보다 **2년물 금리가
    기준금리 상단보다 얼마나 높/낮은지(선반영)** 와 2년물의 최근 방향을 핵심 신호로 본다.
    """
    fed = fed or {}
    fed_gap = _num(fed.get("gap_pctp"))
    fed_cycle = str(fed.get("cycle") or "")
    fed_edge = _num(fed.get("gap_edge")) or 0.5
    us2_chg20 = _num(fed.get("us2_chg20_bp"))
    bitems = (bonds or {}).get("items") or []
    us10 = _num((_item(bitems, "US10Y") or {}).get("value"))
    kr10 = _num(((_item(bitems, "KR10Y") or {}).get("value")))
    spread = _num(((_item((bonds or {}).get("spreads") or [], "US_10Y_2Y") or {}).get("value")))

    us10_series = us10_series or {}
    spread_series = spread_series or {}
    if us10 is None:
        us10 = _fred_last(us10_series)[1]
    us10_d = _fred_chg(us10_series, 20) if us10_series else None
    if spread is None:
        spread = _fred_last(spread_series)[1]
    spread_d = _fred_chg(spread_series, 20) if spread_series else None

    daily = ((macro_series or {}).get("daily") or {})
    kr_hist = daily.get("yield10") or []
    if kr10 is None:
        kr10 = _ffill(kr_hist)[-1] if kr_hist else None
    kr10_d = _diff(kr_hist, 20) if kr_hist else None

    if us10 is None and kr10 is None and spread is None and fed_gap is None:
        return {"key": "rates", "name": "통화정책·금리", "emoji": "🏦", "weight": 20,
                "score": None, "state": "자료 없음", "tone": "neutral", "value": "—",
                "basis": [], "contribution": 0, "source": "CNBC·FRED·ECOS",
                "asof": (bonds or {}).get("note") and None}

    subs: List[Tuple[float, float]] = []          # (점수, 비중)
    basis: List[str] = []
    if us10 is not None:
        s = 50.0 - _cl((us10 - 4.0) * 14.0, -6, 22)
        if us10_d is not None:
            s -= _cl(us10_d * 12.0, -8, 8)        # 금리 급등은 부담
        subs.append((_clamp(s), 0.30))
        basis.append(f"미국 10년물 {us10:.2f}%" + (f" (20일 {us10_d:+.2f}%p)" if us10_d is not None else ""))
    # ---- 기준금리 사이클 + 선반영(2년물 − 기준금리 상단). 이 변수의 핵심 축이다.
    if fed_gap is not None:
        if fed_gap > fed_edge:
            s = 50.0 - min(20.0, 8.0 + (fed_gap - fed_edge) * 25.0)   # 추가 인상 선반영 = 긴축 압력
        elif fed_gap < -fed_edge:
            s = 50.0 + min(18.0, 8.0 + (-fed_edge - fed_gap) * 25.0)  # 인하 선반영 = 완화 기대
        else:
            # 균형 구간 — 최근 기준금리 사이클만 보조로 반영한다(연속 인상 = 감점, 인하 전환 = 가점).
            s = 50.0 + ({"hike": -6.0, "cut": 6.0}.get(fed_cycle, 0.0))
        subs.append((_clamp(s), 0.28))
        if fed.get("label"):
            bits = [f"연준 기준금리 {fed.get('label')}"]
            if fed.get("last_bp") is not None:
                bits.append(f"{str(fed.get('last_date') or '')[:10]} {int(fed.get('last_bp')):+d}bp")
            if fed.get("chg6m_bp") is not None:
                bits.append(f"6개월 {int(fed.get('chg6m_bp')):+d}bp")
            bits.append(str(fed.get("cycle_label") or ""))
            basis.append(" · ".join(b for b in bits if b))
        if fed.get("us2") is not None:
            up = _num(fed.get("upper"))
            basis.append(f"2년물 {float(fed['us2']):.2f}%"
                         + (f" − 기준금리 상단 {up:.2f}%" if up is not None else "")
                         + f" = {fed_gap:+.2f}%p → {fed.get('gap_label') or ''}")
    if us2_chg20 is not None:
        s = 50.0 - _cl(us2_chg20 / 100.0 * 40.0, -8, 12)     # 2년물 급등(시장 기대 긴축)은 부담
        subs.append((_clamp(s), 0.12))
        basis.append(f"2년물 20일 {us2_chg20:+.0f}bp")
    if spread is not None:
        if spread >= 0:
            s = 50.0 + min(14.0, spread * 10.0)
        else:
            s = 50.0 - min(20.0, -spread * 25.0)  # 역전은 경기 둔화 신호
        if spread_d is not None:
            s += _cl(spread_d * 10.0, -4, 8)      # 역전이 풀리는 방향 = 개선
        subs.append((_clamp(s), 0.12))
        basis.append(f"미국 10Y−2Y {spread:+.2f}%p" + (f" (20일 {spread_d:+.2f}%p)" if spread_d is not None else ""))
    if kr10 is not None:
        s = 50.0 - _cl((kr10 - 3.3) * 10.0, -4, 14)
        if kr10_d is not None:
            s -= _cl(kr10_d * 15.0, -6, 8)
        subs.append((_clamp(s), 0.18))
        basis.append(f"한국 10년물 {kr10:.2f}%" + (f" (20일 {kr10_d:+.2f}%p)" if kr10_d is not None else ""))

    score = sum(s * w for s, w in subs) / sum(w for _, w in subs)
    if fed_cycle == "cut" or (fed_gap is not None and fed_gap < -fed_edge):
        state, tone = _state(score, "완화 기대(인하 선반영)", "금리 중립", "금리 부담")
    elif fed_gap is not None and fed_gap > fed_edge:
        state, tone = _state(score, "금리 부담 완화", "금리 중립", "추가 인상 선반영·긴축 부담")
    else:
        state, tone = _state(score, "금리 부담 완화", "금리 중립", "고금리 부담")
    val = []
    if fed.get("label"):
        val.append(f"연준 {fed.get('label')}")
    if fed_gap is not None:
        val.append(f"2년 −기준 {fed_gap:+.2f}%p")
    if us10 is not None:
        val.append(f"미 10Y {us10:.2f}%")
    if spread is not None:
        val.append(f"10Y−2Y {spread:+.2f}%p")
    if kr10 is not None:
        val.append(f"한 10Y {kr10:.2f}%")
    asofs = [x for x in [(_fred_last(us10_series)[0] if us10_series else None),
                         (_fred_last(spread_series)[0] if spread_series else None),
                         str(fed.get("last_date") or "") or None] if x]
    return {"key": "rates", "name": "통화정책·금리", "emoji": "🏦", "weight": 20,
            "score": round(score, 1), "state": state, "tone": tone,
            "value": " · ".join(val) or "—", "basis": basis, "contribution": 0,
            "source": "CNBC(Tradeweb) 호가 · FRED DGS10/DGS2/T10Y2Y · 한국은행 ECOS · fedratecalc.com",
            "asof": (max(asofs) if asofs else (macro_series or {}).get("asof_day")),
            "fed": ({k: fed.get(k) for k in ("label", "lower", "upper", "last_date", "last_bp",
                                             "chg6m_bp", "chg12m_bp", "cycle", "cycle_label", "us2",
                                             "us2_date", "us2_chg20_bp", "gap_pctp", "gap_state",
                                             "gap_label", "gap_edge")} if fed else None)}


def score_fx(fx: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """원/달러 — 1,300원 기준 수준 + 20·60일 원화 강약(원화 약세=감점)."""
    it = _item((fx or {}).get("items") or [], "USDKRW")
    v = _num((it or {}).get("value"))
    if v is None:
        return {"key": "fx", "name": "원/달러 환율", "emoji": "💱", "weight": 15,
                "score": None, "state": "자료 없음", "tone": "neutral", "value": "—",
                "basis": [], "contribution": 0, "source": "Yahoo Finance", "asof": None}
    spark = (it or {}).get("spark") or []
    d20 = _chg_pct(spark, 20)
    d60 = _chg_pct(spark, 60)
    score = 50.0
    score -= _cl((v - 1300.0) * 0.09, -8, 25)
    basis = [f"원/달러 {v:,.1f}원"]
    if d20 is not None:
        score -= _cl(d20 * 3.0, -8, 15)
        basis.append(f"20일 {d20:+.2f}%")
    if d60 is not None:
        score -= _cl(d60 * 1.2, -6, 10)
        basis.append(f"60일 {d60:+.2f}%")
    score = _clamp(score)
    state, tone = _state(score, "원화 강세·안정", "환율 중립", "원화 약세 부담")
    vtxt = f"{v:,.1f}원" + (f" ({d20:+.1f}%, 20일)" if d20 is not None else "")
    return {"key": "fx", "name": "원/달러 환율", "emoji": "💱", "weight": 15,
            "score": round(score, 1), "state": state, "tone": tone, "value": vtxt,
            "basis": basis, "contribution": 0, "source": "Yahoo Finance KRW=X 일봉",
            "asof": str((it or {}).get("asof") or "")[:10] or None}


def score_oil(macro_series: Optional[Dict[str, Any]],
              liquidity: Optional[Dict[str, Any]] = None,
              oil_series: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """WTI — 80달러 위는 인플레 부담, 58달러 아래는 수요 위축 부담. 급등·급락 모두 감점."""
    daily = ((macro_series or {}).get("daily") or {})
    hist = list(daily.get("wti") or []) or list(oil_series or [])
    v = _ffill(hist)[-1] if hist else None
    if v is None:
        v = _num(((_item((liquidity or {}).get("indicators") or [], "WTI") or {}).get("value")))
    if v is None:
        return {"key": "oil", "name": "국제유가(WTI)", "emoji": "🛢️", "weight": 15,
                "score": None, "state": "자료 없음", "tone": "neutral", "value": "—",
                "basis": [], "contribution": 0, "source": "Yahoo Finance CL=F", "asof": None}
    d20 = _chg_pct(hist, 20) if hist else None
    d60 = _chg_pct(hist, 60) if hist else None
    score = 50.0 - _cl((v - 80.0) * 1.8, -10, 30) - _cl((58.0 - v) * 1.0, -4, 15)
    basis = [f"WTI ${v:,.2f}"]
    if d20 is not None:
        score += _cl(-d20 * 2.5, -8, 12)          # 급락은 수요 위축 신호라 가점도 제한
        basis.append(f"20일 {d20:+.1f}%")
    if d60 is not None:
        score += _cl(-d60 * 0.8, -4, 8)
        basis.append(f"60일 {d60:+.1f}%")
    score = _clamp(score)
    state, tone = _state(score, "유가 안정", "유가 중립", "유가 부담")
    vtxt = f"${v:,.2f}" + (f" ({d20:+.1f}%, 20일)" if d20 is not None else "")
    return {"key": "oil", "name": "국제유가(WTI)", "emoji": "🛢️", "weight": 15,
            "score": round(score, 1), "state": state, "tone": tone, "value": vtxt,
            "basis": basis, "contribution": 0, "source": "Yahoo Finance CL=F · FRED WTISPLC",
            "asof": (macro_series or {}).get("asof_day")}


def score_unemployment(unrate: Optional[Dict[str, float]],
                       prev: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """미국 실업률 — 수준(4.0~4.7% 건강) + 3개월 변화 + 삼 법칙 경보."""
    months = sorted((unrate or {}))
    if not months:
        p = (prev or {}).get("components") or []
        old = _item(p, "unemployment")
        if old:
            return dict(old, stale=True)
        return {"key": "unemployment", "name": "미국 실업률", "emoji": "👷", "weight": 15,
                "score": None, "state": "자료 없음", "tone": "neutral", "value": "—",
                "basis": [], "contribution": 0, "source": "FRED UNRATE", "asof": None}
    lv = unrate[months[-1]]
    chg3 = lv - unrate[months[-4]] if len(months) >= 4 else None
    last12 = [unrate[m] for m in months[-12:]]
    low12 = min(last12) if last12 else None
    score = 50.0 + _cl((4.7 - lv) * 10.0, -10, 12) - _cl((3.8 - lv) * 12.0, 0, 12)
    basis = [f"실업률 {lv:.1f}% ({months[-1]})"]
    if chg3 is not None:
        score -= _cl(chg3 * 70.0, -25, 10)        # 3개월 +0.2%p → -14점
        basis.append("3개월 변화 없음" if abs(chg3) < 0.05 else f"3개월 {chg3:+.1f}%p")
    sahm = (lv - low12) if low12 is not None else None
    if sahm is not None and sahm >= 0.3:
        score -= 25.0 if sahm >= 0.5 else 10.0    # 삼 법칙(0.5%p) 경보
        basis.append(f"최근 12개월 최저 대비 {sahm:+.1f}%p" + (" — 삼 법칙 경보" if sahm >= 0.5 else ""))
    score = _clamp(score)
    state, tone = _state(score, "고용 안정", "고용 중립", "고용 둔화 경보")
    chg_txt = ("변화 없음" if abs(chg3) < 0.05 else f"{chg3:+.1f}%p") if chg3 is not None else None
    vtxt = f"{lv:.1f}%" + (f" ({chg_txt}, 3개월)" if chg_txt else "")
    return {"key": "unemployment", "name": "미국 실업률", "emoji": "👷", "weight": 15,
            "score": round(score, 1), "state": state, "tone": tone, "value": vtxt,
            "basis": basis, "contribution": 0, "source": "FRED UNRATE(월별)",
            "asof": months[-1]}


def _mom_rows(stocks: Optional[Sequence[Dict[str, Any]]], code: str) -> Tuple[Optional[float], Optional[float]]:
    if not stocks:
        return None, None
    for s in stocks:
        if str(s.get("code")) == code:
            closes = (s.get("candles") or {}).get("close") or []
            return _mom(closes, 20), _mom(closes, 60)
    return None, None


def score_dram(stocks: Optional[Sequence[Dict[str, Any]]], indices: Optional[Sequence[Dict[str, Any]]],
               sox_series: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """D램·반도체 업황 프록시 — SOX + 마이크론 + 삼성전자·SK하이닉스 모멘텀."""
    subs: List[Tuple[float, float]] = []
    basis: List[str] = []

    def add(label: str, m20: Optional[float], m60: Optional[float], w: float) -> None:
        if m20 is None and m60 is None:
            return
        s = 50.0
        if m20 is not None:
            s += _cl(m20 * 1.1, -22, 22)
        if m60 is not None:
            s += _cl(m60 * 0.45, -14, 14)
        subs.append((_clamp(s), w))
        bits = []
        if m20 is not None:
            bits.append(f"20일 {m20:+.1f}%")
        if m60 is not None:
            bits.append(f"60일 {m60:+.1f}%")
        basis.append(f"{label} " + " · ".join(bits))

    sox_m20, sox_m60 = _mom(sox_series or [], 20), _mom(sox_series or [], 60)
    if sox_m20 is None:
        ix = next((x for x in (indices or []) if x.get("key") == "SOX"), None)
        if ix:
            closes = (ix.get("candles") or {}).get("close") or []
            sox_m20, sox_m60 = _mom(closes, 20), _mom(closes, 60)
            if sox_m20 is None:
                # 지수 일봉이 없으면 20일선 기울기·52주 고점 근접도로 대신한다.
                slope = _num(ix.get("ma20_slope_pct"))
                from_high = _num(ix.get("from_high52_pct"))
                sox_m20 = slope
                sox_m60 = (from_high * 0.3) if from_high is not None else None
    add("필라델피아 반도체(SOX)", sox_m20, sox_m60, 0.3)
    add("마이크론(MU)", *_mom_rows(stocks, "MU"), 0.2)
    add("삼성전자", *_mom_rows(stocks, "005930"), 0.25)
    add("SK하이닉스", *_mom_rows(stocks, "000660"), 0.25)

    if not subs:
        return {"key": "dram", "name": "D램·반도체 업황", "emoji": "🧠", "weight": 15,
                "score": None, "state": "자료 없음", "tone": "neutral", "value": "—",
                "basis": [], "contribution": 0, "source": "SOX·메모리주 모멘텀", "asof": None}
    score = sum(s * w for s, w in subs) / sum(w for _, w in subs)
    state, tone = _state(score, "반도체 상승 사이클", "반도체 혼조", "반도체 하락 사이클")
    # 기준일 = 가장 최근 일봉 날짜
    asof = None
    for s in stocks or []:
        if str(s.get("code")) in ("005930", "000660", "MU"):
            times = (s.get("candles") or {}).get("time") or []
            if times:
                d = dt.datetime.fromtimestamp(int(times[-1]), dt.timezone.utc).astimezone().date().isoformat()
                asof = max(asof, d) if asof else d
    return {"key": "dram", "name": "D램·반도체 업황", "emoji": "🧠", "weight": 15,
            "score": round(score, 1), "state": state, "tone": tone,
            "value": " · ".join(basis[:2]) if basis else "—", "basis": basis, "contribution": 0,
            "source": "SOX·MU·삼성전자·SK하이닉스 일봉 모멘텀(프록시)",
            "asof": asof or dt.date.today().isoformat()}


# ------------------------------------------------------------------ 종합
def regime_of(score: Optional[float]) -> Tuple[str, str, str]:
    """점수 → (키, 표기, 색 구분)."""
    if score is None:
        return "neutral", "판정 보류", "neutral"
    if score >= OFFENSE_AT:
        return "offense", "공격(Risk-On)", "buy"
    if score <= DEFENSE_AT:
        return "defense", "방어(Risk-Off)", "sell"
    return "neutral", "중립(Neutral)", "neutral"


ADVICE = {
    "offense": [
        "위험자산에 힘이 실리는 국면입니다. 반도체·수출·모멘텀 주도주에 무게를 두되, 과열 신호(RSI 70↑)는 확인하세요.",
        "현금 비중은 낮춰도 되지만, 한 종목에 몰기보다 주도 업종 안에서 2~3개로 나눠 담는 편이 안전합니다.",
    ],
    "neutral": [
        "방향이 뚜렷하지 않은 국면입니다. 업종별 온도차가 크니 실적·수급이 받쳐 주는 종목만 고르세요.",
        "신규 매수는 분할로, 방어(배당·저PER)와 공격(반도체·수출)을 반반 정도 섞는 접근이 무난합니다.",
    ],
    "defense": [
        "외부 변수가 부담인 국면입니다. 현금 비중을 높이고 배당·저PER·인버스 같은 방어 자산을 먼저 보세요.",
        "성장주·고베타(반도체·2차전지 등) 추격 매수는 줄이고, 손절선을 평소보다 가까이 두세요.",
    ],
}


def build(fx: Optional[Dict[str, Any]] = None, bonds: Optional[Dict[str, Any]] = None,
          liquidity_kr: Optional[Dict[str, Any]] = None,
          indices: Optional[Sequence[Dict[str, Any]]] = None,
          stocks: Optional[Sequence[Dict[str, Any]]] = None,
          liquidity: Optional[Dict[str, Any]] = None,
          macro_series: Optional[Dict[str, Any]] = None,
          us_spread: Optional[Dict[str, Any]] = None,
          us_rate: Optional[Dict[str, Any]] = None,
          prev: Optional[Dict[str, Any]] = None,
          fetch: bool = True) -> Dict[str, Any]:
    """6대 변수를 점수화해 `macro_regime` 블록을 만든다(네트워크 실패는 직전 값으로 대체).

    `us_rate` 는 `data/us_rate_series.json` 블록(수집기가 미리 만들어 넘긴다). 없으면
    여기서 기준금리·2년물만 다시 받아 사이클을 계산한다(지수 시계열은 필요 없다).
    """
    started = dt.datetime.now(dt.timezone.utc)

    us10: Dict[str, float] = {}
    us_spread_d: Dict[str, float] = {}
    unrate: Dict[str, float] = {}
    sox_series: List[float] = []
    oil_series: List[float] = []
    news = None
    fed = (us_rate or {}).get("cycle") or {}
    if not fed:
        p = (prev or {}).get("fed") or {}
        if p:
            fed = p
    if fetch:
        us10 = _fred_daily("DGS10")
        us_spread_d = _fred_daily("T10Y2Y")
        unrate = _fred_monthly("UNRATE")
        if not fed:
            try:
                import us_rate_cycle as _ur          # 기준금리 CSV + FRED DGS2 만 받아 사이클 판단
                fed = _ur.current_cycle() or {}
            except Exception as e:                   # noqa: BLE001
                F.warn(f"기준금리 사이클 수집 실패 — 금리 점수는 2년물·국채금리만으로 계산합니다 :: {e}")
        if not (((macro_series or {}).get("daily") or {}).get("wti")):
            ch_o = F.yahoo_chart("CL=F", "1y")      # 거시 시계열이 없을 때만 직접 받는다
            if ch_o and ch_o.get("rows"):
                oil_series = [r["c"] for r in ch_o["rows"]]
        if not us_spread_d:
            d = ((us_spread or {}).get("daily") or {})
            us_spread_d = {a: b for a, b in zip(d.get("dates") or [], d.get("spread") or [])
                           if b is not None}
        ch = F.yahoo_chart("^SOX", "6mo")
        if ch and ch.get("rows"):
            sox_series = [r["c"] for r in ch["rows"]]
        try:
            news = dram_news()
        except Exception as e:                     # noqa: BLE001 — 근거 표시용, 실패해도 점수는 계산
            F.warn(f"TrendForce 보도자료 확인 실패 :: {e}")

    comps = [
        score_liquidity(liquidity_kr, prev),
        score_rates(bonds, macro_series, us_spread, us10, us_spread_d, fed),
        score_fx(fx),
        score_oil(macro_series, liquidity, oil_series),
        score_unemployment(unrate, prev),
        score_dram(stocks, indices, sox_series),
    ]
    # 가중치는 변수 정의(WEIGHTS)를 따르고, 점수가 없는 변수는 빼고 재정규화한다.
    wmap = {k: w for k, _, _, w in WEIGHTS}
    tot = 0.0
    wsum = 0.0
    for c in comps:
        if c.get("score") is None:
            c["contribution"] = None
            continue
        w = wmap.get(c["key"], 0)
        tot += float(c["score"]) * w
        wsum += w
        c["weight"] = w
    score = round(tot / wsum, 1) if wsum else None
    for c in comps:
        if c.get("score") is not None:
            c["contribution"] = round((float(c["score"]) - 50.0) * wmap.get(c["key"], 0) / 100.0, 2)

    regime, label, tone = regime_of(score)
    missing = [c["name"] for c in comps if c.get("score") is None]
    # 한 줄 요약 — 점수가 가장 높은/낮은 변수를 앞세운다.
    ranked = sorted([c for c in comps if c.get("score") is not None],
                    key=lambda c: (float(c["score"]) - 50.0) * wmap.get(c["key"], 0), reverse=True)
    summary = ""
    if score is not None and ranked:
        good, bad = ranked[0], ranked[-1]
        parts = []
        if float(good["score"]) >= 55:
            parts.append(f"{good['name']} {float(good['score']):.0f}점(우호)")
        if float(bad["score"]) <= 45:
            parts.append(f"{bad['name']} {float(bad['score']):.0f}점(부담)")
        if not parts:
            parts.append("6개 변수가 모두 중립 근처에 모여 있습니다")
        summary = " · ".join(parts) + f" — 종합 {score + 0.0001:.0f}점, {label}입니다."

    block = {
        "generated_at": started.astimezone().isoformat(timespec="seconds"),
        "score": score,
        "regime": regime,
        "regime_label": label,
        "tone": tone,
        "summary": summary,
        "advice": ADVICE.get(regime, ADVICE["neutral"]),
        "bands": {"offense": OFFENSE_AT, "neutral_min": DEFENSE_AT + 1, "defense": DEFENSE_AT},
        "weights": {k: w for k, _, _, w in WEIGHTS},
        "components": comps,
        "missing": missing,
        "dram_news": news,
        "fed": fed or None,
        "sources": [
            {"name": "FRED — UNRATE", "use": "미국 실업률 월별(3개월 변화·삼 법칙 판정)"},
            {"name": "FRED — DGS10 / DGS2 / T10Y2Y",
             "use": "미국 10년·2년물 금리, 10Y−2Y 금리차 일별(20영업일 변화)"},
            {"name": "fedratecalc.com — Fed Funds Target Range History",
             "use": "미국 기준금리 목표범위 변동 이력 — 사이클·6개월 누적·2년물 괴리(선반영) 판정"},
            {"name": "CNBC(Tradeweb)·한국은행 ECOS", "use": "한·미 국채금리 현재 호가, 한국 10년물 일별"},
            {"name": "NAVER 증시자금동향", "use": "고객예탁금·신용잔고 추세(유동성 점수)"},
            {"name": "Yahoo Finance — KRW=X · CL=F · ^SOX",
             "use": "원/달러 환율, WTI 유가, 필라델피아 반도체지수 모멘텀"},
            {"name": "TrendForce 보도자료(공개)", "use": "최신 D램 업황 제목·링크(점수에는 미반영)"},
        ],
        "note": ("6개 외부 변수를 각각 0~100점(50=중립)으로 점수화해 가중합한 자체 지표입니다. "
                 f"{OFFENSE_AT:.0f}점 이상 공격(Risk-On), {DEFENSE_AT:.0f}점 이하 방어(Risk-Off), "
                 "그 사이는 중립입니다. 점수가 없는 변수는 빼고 나머지 가중치로 다시 환산합니다. "
                 "통화정책·금리는 기준금리 인상 자체보다 2년물 − 기준금리 상단(선반영)과 2년물의 최근 "
                 "방향을 핵심으로 봅니다 — 이미 값에 들어간 인상을 새 악재로 두 번 세지 않기 위해서입니다."),
        "limits": [
            "D램 고정거래가격(DRAMeXchange·TrendForce 유료 데이터)은 공개 API 가 없어 수집하지 않았습니다. "
            "반도체지수·마이크론·삼성전자·SK하이닉스의 20·60일 모멘텀으로 업황을 대신 보는 프록시이며, "
            "TrendForce 공개 보도자료의 최신 D램 제목을 근거로 함께 표시합니다(점수에는 미반영).",
            "기준금리 사이클은 fedratecalc.com 공개 이력(1990-07~)을 쓰고, 2년물 괴리(US2Y − 기준금리 "
            "상단)는 FRED DGS2 확정치입니다. ±0.50%p 를 ‘선반영’과 ‘균형’의 경계로 보는 자체 기준입니다.",
            "2년물 괴리는 시장 기대의 대용값이라 기간 프리미엄·국채 수급·해외 수요로도 움직입니다. "
            "그래서 부호와 방향을 중심으로 읽고, 크기를 정밀한 확률처럼 보지 않습니다.",
            "미국 실업률은 월 1회 발표(전월 확정치)이고, 금리·환율·유가는 각 시장 마감·호가 시점이 달라 "
            "변수마다 기준일(asof)이 다를 수 있습니다.",
            "점수 구간과 가중치는 과거 검증이 아니라 일반적인 매크로 해석에 기반한 참고값이며, 투자 판단의 책임은 본인에게 있습니다.",
        ],
    }
    return block


def apply_to(path: str, **kw) -> Optional[Dict[str, Any]]:
    """이미 만들어진 market_data.json 에 macro_regime 블록만 계산해 넣는다(부분 갱신용)."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    block = build(fx=data.get("fx"), bonds=data.get("bonds"),
                  liquidity_kr=data.get("liquidity_kr"), indices=data.get("indices"),
                  stocks=data.get("stocks"), liquidity=data.get("liquidity"),
                  macro_series=data.get("macro_series"), us_spread=data.get("us_spread_series"),
                  us_rate=data.get("us_rate_series"),
                  prev=data.get("macro_regime"), **kw)
    data["macro_regime"] = block
    meta = data.setdefault("meta", {})
    meta.setdefault("counts", {})["macro_components"] = len(block["components"])
    src = meta.setdefault("sources", [])
    for s in block["sources"]:
        if not any((x or {}).get("name") == s["name"] for x in src):
            src.append(s)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    return block


def main(argv: Optional[Sequence[str]] = None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    path = os.path.join(project, "data", "market_data.json")
    args = list(argv if argv is not None else sys.argv[1:])
    if "--data" in args:
        path = args[args.index("--data") + 1]
    block = apply_to(path)
    if not block:
        print("[macro] 생성 실패", file=sys.stderr)
        return 1
    print(f"[macro] {block['regime_label']} {block['score']}점 — " +
          " · ".join(f"{c['name']} {c['score']}" for c in block["components"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
