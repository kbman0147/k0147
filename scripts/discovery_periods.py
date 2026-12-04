#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🔍 종목 발굴 — 투자 기간 3단 구분(1일단타 · 중기보유 · 장기보유) 점수 생성기
======================================================================

`data/market_data.json` 의 종목마다 **투자 기간별 적합도 점수(0~100)** 를 매겨
`period_scores` 로 실어 준다. 화면(종목 발굴 탭)은 이 값을 그대로 읽어
`⚡ 1일단타 / 📈 중기보유 / 🏦 장기보유` 세그먼트와 종목별 '추천 기간' 배지·근거 한 줄을 그린다.

기간별 기준(모두 수집된 실제 일봉·수급·재무 값만 사용)
----------------------------------------------------
  ⚡ 1일단타        : 당일 거래대금 25% · 20일 대비 거래량 배수 25% · VWAP20 지지·20봉 고점 근접 30%
                     · 단기 모멘텀(RSI·MACD·5일 등락) 20%.  상한가 근접·투매 급락·변동성 과다·저유동성은 감점.
  📈 중기보유(2주~3개월): 외국인·기관 수급 30% · 추세(MA·슈퍼트렌드·일목) 35% · 20·60일 모멘텀 20%
                     · OBV·거래량 흐름 15%.  역배열·단기 과열 이격은 감점.
  🏦 장기보유(6개월~1년+): PER·PBR 밸류에이션 25% · ROE·퀄리티 25% · 배당 15% · 200일선 지지 20%
                     · 12-1 모멘텀·52주 위치 15%.  고PER·적자·장기선 이탈은 감점.

* 값이 없는 축(ETF의 재무, 미국 종목의 외국인·기관 수급 등)은 그 축을 빼고 남은 비중으로 환산한다.
* 세 점수 중 가장 높은 기간을 '추천 기간'으로 쓰고, 그 기간에서 기여가 큰 근거 2~3개를 한 줄로 만든다.
* 표준 라이브러리만 사용한다(Python 3.11 호환).

사용법
------
    python3 scripts/discovery_periods.py            # data/market_data.json 에 period_scores 덮어쓰기
    python3 scripts/discovery_periods.py --check    # 점수 분포·기간별 개수만 점검
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

KST = dt.timezone(dt.timedelta(hours=9))

PERIODS = [
    {"id": "d", "emoji": "⚡", "label": "1일단타", "keep": (1, 1)},
    {"id": "m", "emoji": "📈", "label": "중기보유", "keep": (2, 3)},
    {"id": "l", "emoji": "🏦", "label": "장기보유", "keep": (6, 12)},
]
PERIOD_LABEL = {p["id"]: p["label"] for p in PERIODS}
PERIOD_EMOJI = {p["id"]: p["emoji"] for p in PERIODS}
MIN_FIT = 60.0          # 이 점수 이상이면 그 기간에 '적합'으로 본다(화면 필터 기준)

# 단타는 '거래대금'이 아니라 '거래량이 터지며 자리를 지키는가'가 핵심이라 유동성은 문턱(게이트)으로만 쓴다.
DAY_W = {"liq": 0.15, "vol": 0.30, "place": 0.35, "mom": 0.20}
MID_W = {"supply": 0.30, "trend": 0.35, "mom": 0.20, "flow": 0.15}
LONG_W = {"value": 0.25, "quality": 0.25, "div": 0.15, "trend": 0.20, "mom": 0.15}


# --------------------------------------------------------------------------------------
# 계산 도우미
# --------------------------------------------------------------------------------------

def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _log_score(v: Optional[float], anchors: Sequence[Tuple[float, float]]) -> Optional[float]:
    """값 → 점수. anchors 는 (값, 점수). 로그 스케일로 사이를 잇는다(유동성처럼 편차 큰 값)."""
    if v is None or v <= 0:
        return None
    pts = sorted(anchors, key=lambda x: x[0])
    if v <= pts[0][0]:
        return float(pts[0][1])
    if v >= pts[-1][0]:
        return float(pts[-1][1])
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        if v <= x1:
            if x1 <= x0:
                return float(y1)
            r = (math.log(v) - math.log(x0)) / (math.log(x1) - math.log(x0))
            return float(y0 + (y1 - y0) * r)
    return float(pts[-1][1])


def _lin_score(v: Optional[float], anchors: Sequence[Tuple[float, float]]) -> Optional[float]:
    """값 → 점수(선형 보간)."""
    if v is None:
        return None
    pts = sorted(anchors, key=lambda x: x[0])
    if v <= pts[0][0]:
        return float(pts[0][1])
    if v >= pts[-1][0]:
        return float(pts[-1][1])
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        if v <= x1:
            if x1 == x0:
                return float(y1)
            return float(y0 + (y1 - y0) * (v - x0) / (x1 - x0))
    return float(pts[-1][1])


def _total(parts: Dict[str, Optional[float]], weights: Dict[str, float]) -> Optional[float]:
    """가용한 축만으로 100점 만점 환산."""
    vals = {k: v for k, v in parts.items() if v is not None}
    if not vals:
        return None
    wsum = sum(weights[k] for k in vals)
    if not wsum:
        return None
    return sum(vals[k] * weights[k] for k in vals) / wsum


def _contrib(parts: Dict[str, Optional[float]], weights: Dict[str, float]) -> Dict[str, float]:
    """축별 기여 점수(합 = 종합 점수). 근거 선택에 쓴다."""
    vals = {k: v for k, v in parts.items() if v is not None}
    if not vals:
        return {}
    wsum = sum(weights[k] for k in vals)
    return {k: vals[k] * weights[k] / wsum for k in vals}


def _candles(s: Dict[str, Any]) -> Dict[str, List[float]]:
    c = s.get("candles") or {}
    out: Dict[str, List[float]] = {}
    for k in ("high", "low", "close", "volume", "open"):
        arr = c.get(k) or []
        out[k] = [float(x) for x in arr if isinstance(x, (int, float))]
    return out


def _ret(closes: Sequence[float], n: int) -> Optional[float]:
    if len(closes) <= n or closes[-n - 1] == 0:
        return None
    return (closes[-1] / closes[-n - 1] - 1.0) * 100.0


def _vwap(closes: Sequence[float], highs: Sequence[float], lows: Sequence[float],
          vols: Sequence[float], n: int = 20) -> Optional[float]:
    m = min(len(closes), len(highs), len(lows), len(vols))
    if m < n or n <= 0:
        return None
    pv = 0.0
    vv = 0.0
    for i in range(m - n, m):
        tp = (highs[i] + lows[i] + closes[i]) / 3.0
        pv += tp * vols[i]
        vv += vols[i]
    return (pv / vv) if vv else None


def _is_etf(s: Dict[str, Any]) -> bool:
    return (s.get("asset_type") or "STOCK").upper() == "ETF"


def _is_us(s: Dict[str, Any]) -> bool:
    return (s.get("market") or "KR") == "US"


def _eok(v: Optional[float]) -> str:
    if v is None:
        return "—"
    return f"{v / 10000:,.1f}조" if v >= 10000 else f"{v:,.0f}억"


def _usd(v: Optional[float]) -> str:
    if v is None:
        return "—"
    return f"${v / 1e9:,.1f}B" if v >= 1e9 else f"${v / 1e6:,.0f}M"


# --------------------------------------------------------------------------------------
# ① 1일단타 — 축 점수(감점은 _day_score 에서 한 번만)
# --------------------------------------------------------------------------------------

LIQ_KR = [(5, 8), (20, 22), (50, 38), (100, 52), (300, 70), (1000, 86), (3000, 96), (10000, 100)]
LIQ_US = [(1, 8), (3, 20), (10, 38), (30, 55), (100, 74), (300, 88), (1000, 97), (5000, 100)]
VOL_ANCHORS = [(0.4, 8), (0.7, 24), (1.0, 42), (1.2, 55), (1.5, 68), (2.0, 80), (3.0, 90), (4.0, 96), (6.0, 100)]


def _day_parts(s: Dict[str, Any]) -> Tuple[Dict[str, Optional[float]], Dict[str, str]]:
    c = _candles(s)
    closes, highs, lows, vols = c["close"], c["high"], c["low"], c["volume"]
    close = _num(s.get("close")) or (closes[-1] if closes else None)
    us = _is_us(s)

    # ① 거래대금 — 종가 × 마지막 봉 거래량
    value = (close * vols[-1]) if (close and vols) else None
    liq = _log_score((value / 1e6 if us else value / 1e8) if value else None, LIQ_US if us else LIQ_KR)

    # ② 거래량 배수 — 당일 ÷ 직전 20거래일 평균(수집기가 준 값 우선)
    vr = _num(s.get("volume_ratio"))
    if vr is None and len(vols) >= 21:
        base = sum(vols[-21:-1]) / 20.0
        vr = (vols[-1] / base) if base else None
    vol = _lin_score(vr, VOL_ANCHORS)

    # ③ 자리 — VWAP20 지지(60%) + 20봉 고점 근접(40%)
    vwap = _vwap(closes, highs, lows, vols, 20)
    dist = ((close / vwap - 1.0) * 100.0) if (vwap and close) else None
    near_gap = None
    if highs and len(highs) >= 21 and close:
        hi20 = max(highs[-21:-1])
        near_gap = (close / hi20 - 1.0) * 100.0 if hi20 else None
    vscore = _lin_score(dist, [(-6, 18), (-3, 32), (-1.5, 52), (-0.5, 72), (0, 88),
                               (1, 100), (4, 86), (8, 58), (15, 30)])
    near = _lin_score(near_gap, [(-15, 30), (-10, 45), (-5, 65), (-2, 82), (0, 94), (3, 100)])
    place = _wavg2(vscore, near, 0.6)
    ma20 = _num((s.get("ma") or {}).get("ma20"))
    slope = _num((s.get("ma20_slope_pct")))
    if place is not None and ma20 and close and close > ma20 and (slope or 0) > 0:
        place = _clamp(place + 5)

    # ④ 단기 모멘텀 — RSI(40%) · MACD 히스토그램(30%) · 5일 등락(30%)
    rsi = _num(s.get("rsi14"))
    rsi_s = _lin_score(rsi, [(20, 30), (30, 40), (40, 58), (50, 82), (55, 96), (65, 100),
                             (72, 82), (80, 45), (90, 25)])
    hist = _num((s.get("macd") or {}).get("macd_hist"))
    hrel = (hist / close * 100.0) if (hist is not None and close) else None
    macd_s = _lin_score(hrel, [(-1.0, 18), (-0.3, 38), (0, 52), (0.2, 72), (0.5, 90), (1.2, 100)])
    r5 = _ret(closes, 5)
    r5_s = _lin_score(r5, [(-12, 15), (-7, 28), (-3, 42), (0, 62), (2, 82), (5, 100),
                           (10, 84), (16, 55), (25, 35)])
    mom = _total({"rsi": rsi_s, "macd": macd_s, "r5": r5_s}, {"rsi": 0.40, "macd": 0.30, "r5": 0.30})

    facts = {
        "liq": (("거래대금 " + _usd(value)) if us else ("거래대금 " + _eok((value / 1e8) if value else None))),
        "liq_raw": value,
        "vol": (f"거래량 {vr:.1f}배" if vr is not None else ""),
        "vwap": (f"VWAP {dist:+.1f}%" if dist is not None else ""),
        "near": (f"20봉 고점 {near_gap:+.1f}%" if near_gap is not None else ""),
        "rsi": (f"RSI {rsi:.0f}" if rsi is not None else ""),
    }
    return {"liq": liq, "vol": vol, "place": place, "mom": mom}, facts


def _wavg2(a: Optional[float], b: Optional[float], wa: float) -> Optional[float]:
    if a is None and b is None:
        return None
    if a is None:
        return b
    if b is None:
        return a
    return a * wa + b * (1.0 - wa)


def _day_score(s: Dict[str, Any], parts: Dict[str, Optional[float]]) -> Optional[float]:
    base = _total(parts, DAY_W)
    if base is None:
        return None
    c = _candles(s)
    closes, vols = c["close"], c["volume"]
    close = _num(s.get("close")) or (closes[-1] if closes else None)
    us = _is_us(s)
    etf = _is_etf(s)
    atr_pct = _num(((s.get("precision") or {}).get("indicators") or {}).get("atr", {}).get("pct"))
    chg = _num(s.get("change_pct"))
    adj = 0.0
    if atr_pct is not None:
        if atr_pct < 1.2:
            adj -= 5
        elif atr_pct > 12:
            adj -= 16
        elif atr_pct > 8:
            adj -= 9
        elif atr_pct > 5.5:
            adj -= 3
    if chg is not None:
        if chg >= (15 if us else 20):
            adj -= 20
        elif chg <= -10:
            adj -= 12
    if etf:
        adj -= 6
    score = _clamp(base + adj)
    vr = _num(s.get("volume_ratio"))
    if vr is None and len(vols) >= 21:
        vbase = sum(vols[-21:-1]) / 20.0
        vr = (vols[-1] / vbase) if vbase else None
    # 거래량이 평소보다 늘지 않은 종목은 단타 후보가 아니다(문턱). 변동성이 너무 작아도 마찬가지.
    if vr is not None:
        if vr < 0.8:
            score = min(score, 46.0)
        elif vr < 1.0:
            score = min(score, 56.0)
        elif vr < 1.2:
            score = min(score, 68.0)
    if atr_pct is not None and atr_pct < 1.2:
        score = min(score, 50.0)
    if close and vols and not us:
        eok = close * vols[-1] / 1e8
        if eok < 50:
            score = min(score, 45.0)
        elif eok < 100:
            score = min(score, 60.0)
    if etf:
        score = min(score, 75.0)
    return round(score, 1)


# --------------------------------------------------------------------------------------
# ② 중기보유
# --------------------------------------------------------------------------------------

def _mid_parts(s: Dict[str, Any]) -> Tuple[Dict[str, Optional[float]], Dict[str, str]]:
    closes = _candles(s)["close"]

    # ① 외국인·기관 수급
    sp = s.get("supply") or {}
    f = _num(sp.get("foreign"))
    i = _num(sp.get("institution"))
    supply_s = None
    if f is not None and i is not None:
        if f > 0 and i > 0:
            supply_s = 100.0
        elif f > 0 or i > 0:
            supply_s = 78.0 if (f + i) > 0 else 58.0
        elif f < 0 and i < 0:
            supply_s = 18.0
        else:
            supply_s = 52.0
    elif f is not None or i is not None:
        supply_s = 76.0 if (f if f is not None else i) > 0 else 28.0

    # ② 추세 — 13대 기법 중 추세 축(MA·슈퍼트렌드·일목) 평균 + 배열 보정
    items = {it.get("key"): _num(it.get("score")) for it in ((s.get("chart10") or {}).get("items") or [])}
    trend_items = [items[k] for k in ("ma", "supertrend", "ichimoku") if items.get(k) is not None]
    trend_s = None
    if trend_items:
        trend_s = sum(trend_items) / len(trend_items)
        align = s.get("ma_alignment") or ""
        if "정배열" in align:
            trend_s += 8
        elif "역배열" in align:
            trend_s -= 10
        trend_s = _clamp(trend_s)

    # ③ 중기 모멘텀 — 20일(40)·60일(35)·12-1(25)
    m20 = _ret(closes, 20)
    m60 = _ret(closes, 60)
    dual = _num(((s.get("strategies") or {}).get("dual_momentum") or {}).get("mom_12_1_pct"))
    m20_s = _lin_score(m20, [(-15, 12), (-8, 30), (-3, 45), (0, 62), (3, 76), (8, 90), (15, 100), (30, 88)])
    m60_s = _lin_score(m60, [(-25, 10), (-12, 28), (-5, 45), (0, 60), (8, 78), (20, 92), (40, 100)])
    dual_s = _lin_score(dual, [(-30, 20), (-10, 42), (0, 64), (20, 82), (50, 94), (100, 100)])
    mom = _total({"m20": m20_s, "m60": m60_s, "dual": dual_s}, {"m20": 0.40, "m60": 0.35, "dual": 0.25})

    # ④ 흐름 — OBV(70%) + 20일 거래량 배수(30%)  ※ 매집 지표는 5·10·20일로 세분화되어 20일 값을 쓴다
    obv_state = str(((s.get("precision") or {}).get("indicators") or {}).get("obv", {}).get("state") or "")
    obv_s = 100.0 if "상승" in obv_state else (20.0 if "하락" in obv_state else (50.0 if obv_state else None))
    _vs = s.get("volume_surge") or {}
    _vs20 = ((_vs.get("periods") or {}).get("20") or {})
    avgvr = _num(_vs20.get("avg_vol_ratio") if _vs20 else _vs.get("avg_vol_ratio"))
    vr_s = _lin_score(avgvr, [(0.6, 20), (0.9, 40), (1.0, 50), (1.3, 72), (2.0, 88), (3.0, 100)])
    flow = _total({"obv": obv_s, "vr": vr_s}, {"obv": 0.70, "vr": 0.30})

    facts = {
        "supply": ("외인·기관 쌍끌이" if (f is not None and i is not None and f > 0 and i > 0)
                   else ("외인·기관 순매수" if ((f is not None or i is not None) and ((f or 0) + (i or 0)) > 0) else "")),
        "align": ("이평 정배열" if "정배열" in (s.get("ma_alignment") or "") else ""),
        "m20": (f"20일 {m20:+.1f}%" if m20 is not None else ""),
        "m60": (f"60일 {m60:+.1f}%" if m60 is not None else ""),
        "obv": ("OBV 상승" if obv_s == 100 else ""),
    }
    return {"supply": supply_s, "trend": trend_s, "mom": mom, "flow": flow}, facts


def _mid_score(s: Dict[str, Any], parts: Dict[str, Optional[float]]) -> Optional[float]:
    score = _total(parts, MID_W)
    if score is None:
        return None
    if "역배열" in (s.get("ma_alignment") or ""):
        score = min(score, 62.0)
    ma20 = _num((s.get("ma") or {}).get("ma20"))
    close = _num(s.get("close"))
    if ma20 and close and (close / ma20 - 1.0) * 100.0 > 18:
        score -= 6
    return round(_clamp(score), 1)


# --------------------------------------------------------------------------------------
# ③ 장기보유
# --------------------------------------------------------------------------------------

def _long_parts(s: Dict[str, Any]) -> Tuple[Dict[str, Optional[float]], Dict[str, str]]:
    per = _num(s.get("per"))
    pbr = _num(s.get("pbr"))
    div = _num(s.get("div_yield"))
    vq = (s.get("strategies") or {}).get("value_quality") or {}
    roe = _num(vq.get("roe"))
    quality_rank = _num(vq.get("quality_score"))

    # ① 밸류에이션 — PER·PBR
    per_s = _lin_score(per if (per is not None and per > 0) else None,
                       [(3, 98), (5, 94), (8, 90), (12, 80), (18, 68), (25, 55), (40, 38), (60, 24), (100, 12)])
    pbr_s = _lin_score(pbr if (pbr is not None and pbr > 0) else None,
                       [(0.4, 98), (0.7, 92), (1.0, 84), (1.5, 70), (2.5, 55), (4, 40), (8, 25), (15, 12)])
    value = _total({"per": per_s, "pbr": pbr_s}, {"per": 0.5, "pbr": 0.5})

    # ② 퀄리티 — ROE(60%) + 퀄리티 백분위(40%)
    roe_s = _lin_score(roe, [(-5, 8), (0, 30), (5, 52), (10, 70), (15, 84), (20, 92), (30, 100)])
    qual = _total({"roe": roe_s, "rank": quality_rank}, {"roe": 0.60, "rank": 0.40})

    # ③ 배당
    div_s = _lin_score(div, [(0, 18), (0.5, 40), (1.0, 56), (1.5, 68), (2.0, 80), (3.0, 92), (4.0, 100), (6.0, 100)])

    # ④ 200일선 지지
    ma200p = _num((s.get("ma_position_pct") or {}).get("ma200"))
    if ma200p is None:
        ma200 = _num((s.get("ma") or {}).get("ma200"))
        close = _num(s.get("close"))
        if ma200 and close:
            ma200p = (close / ma200 - 1.0) * 100.0
    trend200 = _lin_score(ma200p, [(-35, 8), (-25, 18), (-15, 32), (-8, 48), (-3, 62), (0, 74),
                                   (5, 85), (15, 94), (30, 100)])

    # ⑤ 12-1 모멘텀·52주 위치
    dual = _num(((s.get("strategies") or {}).get("dual_momentum") or {}).get("mom_12_1_pct"))
    dual_s = _lin_score(dual, [(-40, 12), (-20, 30), (-5, 48), (0, 60), (15, 76), (40, 90), (80, 100)])
    from52 = _num(s.get("from_high52_pct"))
    pos_s = _lin_score(from52, [(-80, 15), (-60, 28), (-45, 40), (-30, 55), (-15, 72), (-5, 88), (0, 96)])
    mom = _total({"dual": dual_s, "pos": pos_s}, {"dual": 0.55, "pos": 0.45})

    facts = {
        "per": (f"PER {per:.1f}배" if (per is not None and per > 0) else ""),
        "pbr": (f"PBR {pbr:.2f}배" if (pbr is not None and pbr > 0) else ""),
        "roe": (f"ROE {roe:.1f}%" if roe is not None else ""),
        "div": (f"배당 {div:.1f}%" if div is not None else ""),
        "ma200": (f"200일선 {ma200p:+.1f}%" if ma200p is not None else ""),
        "pos": (f"52주 고점 {from52:+.0f}%" if from52 is not None else ""),
    }
    return {"value": value, "quality": qual, "div": div_s, "trend": trend200, "mom": mom}, facts


def _long_score(s: Dict[str, Any], parts: Dict[str, Optional[float]]) -> Optional[float]:
    score = _total(parts, LONG_W)
    if score is None:
        return None
    per = _num(s.get("per"))
    atr_pct = _num(((s.get("precision") or {}).get("indicators") or {}).get("atr", {}).get("pct"))
    if atr_pct is not None and atr_pct > 8:
        score -= 8
    if per is not None and (per > 60 or per <= 0):
        score -= 8
    ma200p = _num((s.get("ma_position_pct") or {}).get("ma200"))
    if ma200p is not None and ma200p < -25:
        score = min(score, 55.0)
    return round(_clamp(score), 1)


# --------------------------------------------------------------------------------------
# 종목 하나
# --------------------------------------------------------------------------------------

# 근거 후보: (축, 사실 키) — 축 기여도 순으로 정렬해 앞의 것부터 쓴다.
DAY_FACTS = [("vol", "vol"), ("place", "vwap"), ("mom", "rsi"), ("liq", "liq")]
MID_FACTS = [("supply", "supply"), ("trend", "align"), ("mom", "m20"), ("flow", "obv"), ("mom", "m60")]
LONG_FACTS = [("value", "per"), ("value", "pbr"), ("quality", "roe"), ("div", "div"), ("trend", "ma200"), ("mom", "pos")]


def _why(parts: Dict[str, Optional[float]], facts: Dict[str, str],
         spec: Sequence[Tuple[str, str]], weights: Dict[str, float], limit: int = 3) -> str:
    c = _contrib(parts, weights)
    ranked = sorted(spec, key=lambda x: -(c.get(x[0], 0.0)))
    out: List[str] = []
    for _, key in ranked:
        t = facts.get(key) or ""
        if t and t not in out:
            out.append(t)
        if len(out) >= limit:
            break
    return " · ".join(out)


def build_stock(s: Dict[str, Any], pick_score: Optional[float] = None) -> Dict[str, Any]:
    """종목 하나의 기간별 점수·근거를 만든다."""
    d_parts, d_f = _day_parts(s)
    m_parts, m_f = _mid_parts(s)
    l_parts, l_f = _long_parts(s)

    d = _day_score(s, d_parts)
    m = _mid_score(s, m_parts)
    l = _long_score(s, l_parts)

    # 오늘의 종목(daytrading) 후보는 같은 잣대로 단타 점수를 끌어올린다.
    if pick_score is not None and d is not None:
        d = max(d, round(_clamp(float(pick_score) * 0.9), 1))

    scores = {"d": d, "m": m, "l": l}
    avail = {k: v for k, v in scores.items() if v is not None}
    best = max(avail, key=lambda k: avail[k]) if avail else None
    why = {
        "d": _why(d_parts, d_f, DAY_FACTS, DAY_W) if d is not None else "",
        "m": _why(m_parts, m_f, MID_FACTS, MID_W) if m is not None else "",
        "l": _why(l_parts, l_f, LONG_FACTS, LONG_W) if l is not None else "",
    }
    if best and not why.get(best):
        why[best] = "지표가 적어 차트 추세 중심으로 평가"
    return {
        "scores": scores,
        "best": best,
        "why": why,
        "fit": {k: (v is not None and v >= MIN_FIT) for k, v in scores.items()},
    }


# --------------------------------------------------------------------------------------
# 전체
# --------------------------------------------------------------------------------------

def build(stocks: Sequence[Dict[str, Any]], daytrading: Optional[Dict[str, Any]] = None,
          warn=None, quiet: bool = False) -> Dict[str, Any]:
    """모든 종목에 period_scores 를 붙이고, 화면용 요약(discovery) 블록을 만든다."""
    picks: Dict[str, float] = {}
    for p in ((daytrading or {}).get("picks") or []):
        code = str(p.get("code") or "")
        sc = _num(p.get("score"))
        if code and sc is not None:
            picks[code] = sc

    counted = {"d": 0, "m": 0, "l": 0}
    fit_count = {"d": 0, "m": 0, "l": 0}
    hist = {"d": [0, 0, 0, 0, 0], "m": [0, 0, 0, 0, 0], "l": [0, 0, 0, 0, 0]}
    for s in stocks:
        try:
            ps = build_stock(s, picks.get(str(s.get("code") or "")))
        except Exception as e:                      # noqa: BLE001 — 한 종목 실패가 전체를 막지 않게
            if warn:
                warn(f"기간 점수 계산 실패 {s.get('code')} — {e}")
            continue
        s["period_scores"] = ps
        best = ps.get("best")
        if best in counted:
            counted[best] += 1
        for k, v in ps["scores"].items():
            if v is None:
                continue
            hist[k][min(4, int(v // 20))] += 1
            if v >= MIN_FIT:
                fit_count[k] += 1

    asof = None
    for s in stocks:
        a = s.get("asof")
        if a and (asof is None or str(a) > str(asof)):
            asof = str(a)
    total = len(stocks)
    if not quiet:
        print("[discovery] 기간 점수 {}종목 — 추천 기간 단타 {} · 중기 {} · 장기 {} / 적합(≥{:g}) 단타 {} · 중기 {} · 장기 {}".format(
            total, counted["d"], counted["m"], counted["l"], MIN_FIT,
            fit_count["d"], fit_count["m"], fit_count["l"]))
        for k in ("d", "m", "l"):
            print("           {} {} 분포(0-20/20-40/40-60/60-80/80-100): {}".format(
                PERIOD_EMOJI[k], PERIOD_LABEL[k], hist[k]))
    return {
        "asof": asof,
        "generated_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "min_fit": MIN_FIT,
        "total": total,
        "periods": [
            {"id": p["id"], "emoji": p["emoji"], "label": p["label"],
             "keep": p["keep"], "best": counted[p["id"]], "fit": fit_count[p["id"]]}
            for p in PERIODS
        ],
        "weights": {"d": DAY_W, "m": MID_W, "l": LONG_W},
        "rule": ("기간 점수 0~100. 단타 = 거래대금·거래량 배수·VWAP 지지·단기 모멘텀, 중기 = 외인·기관 수급·추세·"
                 "20·60일 모멘텀·OBV, 장기 = PER·PBR·ROE·배당·200일선·12-1 모멘텀. "
                 f"{MIN_FIT:g}점 이상이면 그 기간에 적합."),
    }


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="종목 발굴 — 투자 기간 3단(단타·중기·장기) 점수 생성")
    ap.add_argument("--data", default=os.path.join(project, "data", "market_data.json"))
    ap.add_argument("--check", action="store_true", help="점수 분포만 보고 파일은 쓰지 않는다")
    args = ap.parse_args(argv)

    with open(args.data, encoding="utf-8") as f:
        data = json.load(f)
    stocks = data.get("stocks") or []
    if not stocks:
        print("[discovery] stocks 가 없습니다", file=sys.stderr)
        return 1
    blk = build(stocks, data.get("daytrading"),
                warn=lambda m: print("[warn]", m, file=sys.stderr), quiet=args.check)
    if args.check:
        for s in stocks[:8]:
            ps = s.get("period_scores") or {}
            print("  {:<12} {:<5} 단타 {:>5} · 중기 {:>5} · 장기 {:>5} → {}".format(
                (s.get("name") or "")[:12], s.get("market") or "",
                str((ps.get("scores") or {}).get("d")), str((ps.get("scores") or {}).get("m")),
                str((ps.get("scores") or {}).get("l")),
                (ps.get("why") or {}).get(ps.get("best") or "") or ""))
        return 0
    data["discovery"] = blk
    counts = data.setdefault("meta", {}).setdefault("counts", {})
    counts["discovery_best_d"] = blk["periods"][0]["best"]
    counts["discovery_best_m"] = blk["periods"][1]["best"]
    counts["discovery_best_l"] = blk["periods"][2]["best"]
    with open(args.data, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    print(f"[discovery] 기간 점수 저장 → {args.data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
