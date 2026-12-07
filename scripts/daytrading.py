#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎯 오늘의 단타 — 실전 단타 후보·시장 난이도 블록(daytrading) 생성기
=====================================================================

`data/market_data.json` 최상위 `daytrading` 블록을 만든다. 이미 수집해 둔 일봉(OHLCV)·거래량·
VWAP·등락률만으로 오늘 단타에 적합한 종목을 0~100점으로 점수화하고, 시장 난이도(신호등)까지
한 번에 판정한다.

평가 기준(실전 단타 노하우)
--------------------------
  ① 유동성·거래대금  : 당일 거래대금(종가×거래량)이 100억 이상인 종목만 보고, 클수록 높은 점수
  ② 수급·거래량 폭발  : 당일 거래량 ÷ 20일 평균(거래량배). 1.5~2배 이상이면 가점, 5일 평균도 함께 본다
  ③ 자리(VWAP·돌파)   : 종가가 VWAP20 위인지(지지), VWAP와의 거리(눌림 여지), 20봉 최고가 돌파/근접,
                       20일선 위 + 20일선 상승 여부로 '자리'를 채점
  ④ 변동성·리스크     : ATR20%가 1.5~5.5%면 적정, 10% 초과는 위험. -7% 이하 급락·상한가 근접(+22% 이상)·
                       5일 +25% 급등·VWAP 대비 +15% 이격은 감점(투매·추격 금지)

상위 12종목은 공략 유형(`돌파 모멘텀` / `VWAP 눌림목` / `단기 반등`)과 함께 진입 참고가·손절 기준
(-2% 또는 VWAP 이탈)·목표 구간(+3~5%)·선정 사유 한 줄을 싣는다.

시장 난이도(env)는 `trend_reversal` 의 종합 등급(안정/주의/경고)·점수와 ADR(상승÷하락 종목 수)을
그대로 참조해 `적극 공략` / `선별·소액 대응` / `단타 자제(하락장 주의)` 로 나누고 권장 비중·손절폭을 정한다.

원칙
----
* 값은 수집한 실제 시세에서만 계산한다. 수집이 모자란 종목(일봉 30봉 미만)은 후보에서 뺀다.
* 초 단위 실시간 호가가 아니라 확정 일봉(장중이면 오늘 장중 봉 포함) 기준이다. 화면에도 그렇게 적는다.
* 서드파티 패키지 없이 표준 라이브러리만 쓴다(Python 3.11 호환).

사용법
------
    python3 scripts/daytrading.py                 # data/market_data.json 의 daytrading 만 다시 만든다
    python3 scripts/daytrading.py --check         # 점수 분포·유형별 개수만 점검
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional, Sequence

KST = dt.timezone(dt.timedelta(hours=9))

# ① 유동성 — 이보다 적으면 단타 대상에서 뺀다(체결이 얇아 미끄러짐이 크다).
LIQ_MIN = 100.0          # 억 원
LIQ_FULL = 5000.0        # 억 원(이 이상이면 유동성 만점)
TOP_N = 12               # 후보 상한
MIN_SCORE = 50.0         # 이 점수 아래는 후보로 싣지 않는다
ETF_PENALTY = 8.0        # ETF는 종목 단타보다 한 단계 뒤로(지수·섹터 분산용)
ETF_CAP = 65.0           # ETF 점수 상한 — '국내 주식 중심' 목록 유지
VWAP_N = 20
ATR_N = 14
HIGH_LOOKBACK = 20       # 20봉 최고가(전일까지)

TYPE_LABEL = {
    "breakout": "돌파 모멘텀",
    "vwap": "VWAP 눌림목",
    "rebound": "단기 반등",
}
TYPE_DESC = {
    "breakout": "전일까지의 20봉 최고가를 넘어서거나 바로 아래에서 거래량이 터진 자리 — 돌파가 이어지면 추세를 따라갑니다.",
    "vwap": "상승 흐름에서 VWAP(거래량 가중 평균가) 위로 눌렸다 지지되는 자리 — VWAP 부근 분할 진입이 기본입니다.",
    "rebound": "20봉 고점 대비 크게 밀린 뒤 반등 조짐이 나온 자리 — 짧게 먹고 빠지는 자리라 손절이 더 중요합니다.",
}


# --------------------------------------------------------------------------------------
# 계산 도우미 — 표준 라이브러리만 사용
# --------------------------------------------------------------------------------------

def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _vwap(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
          vols: Sequence[float], n: int = VWAP_N) -> List[Optional[float]]:
    """VWAP(거래량 가중 평균가) 시계열 — 최근 n봉 기준 대표단가 (고+저+종)/3 가중."""
    out: List[Optional[float]] = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        pv = 0.0
        vv = 0.0
        for j in range(i - n + 1, i + 1):
            tp = (highs[j] + lows[j] + closes[j]) / 3.0
            pv += tp * vols[j]
            vv += vols[j]
        out[i] = (pv / vv) if vv else None
    return out


def _atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
         n: int = ATR_N) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) <= n:
        return out
    tr: List[float] = []
    for i in range(1, len(closes)):
        tr.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    for i in range(n, len(closes)):
        window = tr[i - n:i]
        out[i] = (sum(window) / len(window)) if window else None
    return out


def _round_price(v: Optional[float]) -> Optional[int]:
    """원 단위 참고가 — 호가단위까지 맞추지는 않고 1원 단위로 반올림한다."""
    if v is None or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(round(v))


def _pct(v: Optional[float], digits: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:+.{digits}f}%"


# --------------------------------------------------------------------------------------
# 종목 한 개 평가
# --------------------------------------------------------------------------------------

def _indicators(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """일봉에서 단타 판정에 쓰는 값들을 뽑는다. 봉이 모자라면 None."""
    c = s.get("candles") or {}
    cl = [float(x) for x in (c.get("close") or [])]
    hi = [float(x) for x in (c.get("high") or [])]
    lo = [float(x) for x in (c.get("low") or [])]
    op = [float(x) for x in (c.get("open") or [])]
    vo = [float(x or 0) for x in (c.get("volume") or [])]
    times = c.get("time") or []
    if len(cl) < 30 or len(hi) != len(cl) or len(lo) != len(cl) or len(vo) != len(cl):
        return None
    price = float(s.get("close") or cl[-1])
    if price <= 0:
        return None
    vw = _vwap(hi, lo, cl, vo)
    at = _atr(hi, lo, cl)
    vol20 = sum(vo[-21:-1]) / 20.0 if len(vo) > 21 and sum(vo[-21:-1]) else 0.0
    vol5 = sum(vo[-5:]) / 5.0 if len(vo) >= 5 else 0.0
    prior_high = max(hi[-HIGH_LOOKBACK - 1:-1]) if len(hi) > HIGH_LOOKBACK + 1 else max(hi[:-1])
    chg = s.get("change_pct")
    chg = float(chg) if isinstance(chg, (int, float)) else 0.0
    vr = s.get("volume_ratio")
    if not isinstance(vr, (int, float)) or vr <= 0:
        vr = (vo[-1] / vol20) if vol20 else 0.0
    ma = s.get("ma") or {}
    ma20 = ma.get("ma20")
    slope = s.get("ma20_slope_pct")
    chg5 = ((price / cl[-6] - 1) * 100.0) if len(cl) > 6 and cl[-6] else None
    vwap_now = vw[-1]
    atr_now = at[-1]
    return {
        "closes": cl, "highs": hi, "lows": lo, "opens": op, "vols": vo, "times": times,
        "price": price, "vwap": vwap_now, "atr": atr_now,
        "atr_pct": (atr_now / price * 100.0) if atr_now else None,
        "volume_ratio": float(vr),
        "vol5_ratio": (vol5 / vol20) if vol20 else 0.0,
        "value_eok": price * vo[-1] / 1e8,
        "change_pct": chg,
        "chg5": chg5,
        "prior_high": prior_high,
        "from20": (price / prior_high - 1) * 100.0 if prior_high else 0.0,
        "dist_vwap": ((price / vwap_now - 1) * 100.0) if vwap_now else None,
        "above_ma20": bool(ma20 and price > float(ma20)),
        "slope20": float(slope) if isinstance(slope, (int, float)) else 0.0,
        "yang": cl[-1] >= op[-1],
        "rsi": s.get("rsi14"),
        "threshold_high": max(cl[-5:]) if len(cl) >= 5 else price,
    }


def _score_ind(nd: Dict[str, Any]) -> Dict[str, float]:
    """①~④ 항목 점수(합 100)."""
    parts: Dict[str, float] = {}
    vr = nd["volume_ratio"]
    dist = nd["dist_vwap"] if nd["dist_vwap"] is not None else 0.0
    from20 = nd["from20"]
    chg = nd["change_pct"]
    atr_pct = nd["atr_pct"]
    chg5 = nd["chg5"]

    # ① 유동성·거래대금 (0~30) — 로그 스케일(100억 0점 → 5,000억 만점)
    val = max(nd["value_eok"], 1.0)
    t = (math.log10(val) - math.log10(LIQ_MIN)) / (math.log10(LIQ_FULL) - math.log10(LIQ_MIN))
    parts["liquidity"] = round(30.0 * _clamp(t, 0, 1), 1)

    # ② 수급·거래량 폭발 (0~25)
    if vr >= 3.0:
        burst = 25.0
    elif vr >= 2.0:
        burst = 22.0
    elif vr >= 1.5:
        burst = 18.0
    elif vr >= 1.2:
        burst = 12.0
    elif vr >= 1.0:
        burst = 6.0
    else:
        burst = 2.0
    if nd["vol5_ratio"] >= 1.3:
        burst = min(25.0, burst + 3.0)
    parts["volume"] = burst

    # ③ 자리 — VWAP 지지·눌림 여지·20봉 고점 돌파·20일선 (0~30)
    place = 0.0
    if dist >= 0:
        place += 12.0
    elif dist >= -1.0:
        place += 6.0
    if 0 <= dist <= 3:
        place += 5.0
    elif 3 < dist <= 6:
        place += 3.0
    if from20 >= 0:
        place += 13.0
    elif from20 >= -1.5:
        place += 11.0
    elif from20 >= -5.0:
        place += 5.0
    if nd["above_ma20"] and nd["slope20"] > 0:
        place += 5.0
    place = _clamp(place, 0.0, 30.0)
    if dist > 10.0:                     # VWAP 대비 너무 위 = 추격 자리(진입 매력 낮음)
        place = min(place, 12.0)
    parts["place"] = round(place, 1)

    # ④ 변동성·리스크 (0~15) — 급락·과열은 감점
    if atr_pct is None:
        risk = 7.0
    elif atr_pct < 1.5:
        risk = 6.0                      # 너무 무디면 단타 수익 폭이 안 나온다
    elif atr_pct <= 5.5:
        risk = 15.0
    elif atr_pct <= 7.5:
        risk = 11.0
    elif atr_pct <= 10.0:
        risk = 6.0
    else:
        risk = 2.0
    if chg <= -10.0:
        risk -= 8.0                     # 투매성 급락
    elif chg <= -7.0:
        risk -= 5.0
    elif chg >= 20.0:
        risk -= 6.0                     # 상한가 근접 — 추격 위험
    elif chg >= 13.0:
        risk -= 3.0
    if chg5 is not None and chg5 >= 25.0:
        risk -= 3.0
    if dist >= 15.0:
        risk -= 4.0
    parts["risk"] = round(_clamp(risk, 0.0, 15.0), 1)
    return parts


def _classify(nd: Dict[str, Any]) -> Optional[str]:
    """공략 유형 하나를 고른다. 어느 유형에도 맞지 않으면 None(후보 제외)."""
    dist = nd["dist_vwap"] if nd["dist_vwap"] is not None else 0.0
    from20 = nd["from20"]
    chg = nd["change_pct"]
    if from20 >= -1.5 and dist >= 0 and nd["volume_ratio"] >= 1.3:
        return "breakout"
    if 0 <= dist <= 5 and nd["above_ma20"]:
        return "vwap"
    if from20 <= -8 and chg >= -8 and (nd["yang"] or dist >= 0):
        return "rebound"
    return None


def _plan(nd: Dict[str, Any], typ: str) -> Dict[str, Any]:
    """진입 참고가·손절 기준·목표 구간과 그 설명."""
    price = nd["price"]
    vw = nd["vwap"] or price
    if typ == "breakout":
        entry = price
        entry_note = "현재가 부근 — 돌파 유지 확인 후 분할"
        stop = max(vw * 0.995, price * 0.98) if vw < price else price * 0.98
        stop_note = "-2% 이탈 또는 VWAP 아래로 내려오면 즉시 정리"
        target_low, target_high = price * 1.03, price * 1.05
        target_note = "+3~5% (1차 +3% 절반 익절 · 2차 +5%)"
    elif typ == "vwap":
        entry = vw
        entry_note = "VWAP 부근 — 눌림 확인 후 분할 매수"
        stop = vw * 0.985
        stop_note = "VWAP 이탈(-1.5%) 시 즉시 정리"
        target_low, target_high = price * 1.03, price * 1.05
        target_note = "현재가 기준 +3~5% (VWAP에서 반등 폭)"
    else:
        entry = price
        entry_note = "현재가 부근 — 반등 시동 확인 후 소액 진입"
        stop = price * 0.98
        stop_note = "-2% 칼손절 (반등 실패는 바로 인정)"
        target_low, target_high = price * 1.04, price * 1.06
        target_note = "+4~6% (반등은 짧게, 1차 목표에서 절반 익절)"
    return {
        "entry": _round_price(entry), "entry_note": entry_note,
        "stop": _round_price(stop), "stop_note": stop_note,
        "target_low": _round_price(target_low), "target_high": _round_price(target_high),
        "target_note": target_note,
    }


def _reason(nd: Dict[str, Any], typ: str) -> str:
    """선정 사유 한 줄 — 숫자를 그대로 넣어 화면에서 바로 납득되게."""
    vr = nd["volume_ratio"]
    dist = nd["dist_vwap"] if nd["dist_vwap"] is not None else 0.0
    vw_txt = f"{_round_price(nd['vwap']):,}원" if nd["vwap"] else "—"
    if typ == "breakout":
        gap = "20봉 최고가를 넘어섰고" if nd["from20"] >= 0 else "20봉 최고가 바로 아래에서"
        return (f"{gap} 거래량이 20일 평균의 {vr:.1f}배 — 돌파에 힘이 붙는 자리입니다 "
                f"(VWAP {vw_txt} 위 {dist:+.1f}%).")
    if typ == "vwap":
        return (f"VWAP({vw_txt}) 위 {dist:+.1f}%에서 지지 — 상승 흐름의 눌림목이라 "
                f"VWAP 부근 분할 진입, 이탈하면 손절이 명확합니다 (거래량 {vr:.1f}배).")
    return (f"20봉 고점 대비 {nd['from20']:+.1f}% 밀린 뒤 반등 조짐 — 낙폭 과대 반등은 "
            f"짧게 먹고 빠지는 자리입니다 (거래량 {vr:.1f}배).")


def _caution(nd: Dict[str, Any], typ: str) -> str:
    chg = nd["change_pct"]
    atr_pct = nd["atr_pct"] or 0.0
    if chg <= -7:
        return "오늘 -7% 이상 빠진 종목 — 반등 실패 시 낙폭이 커집니다. 1회 소액만."
    if typ == "rebound":
        return "반등은 추세가 아니라 '되돌림' — 목표 도달 즉시 청산."
    if atr_pct >= 8:
        return f"하루 변동폭(ATR) {atr_pct:.1f}%로 큼 — 손절폭을 지키지 않으면 손실이 급격히 커집니다."
    if nd["volume_ratio"] < 1.2:
        return "거래량 증가가 약함 — 시초 거래대금이 줄면 진입을 미루세요."
    return "시장 방향과 반대로 움직이면 미련 없이 정리."


def _evaluate(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """종목 하나 → 후보 dict(조건 미달이면 None)."""
    nd = _indicators(s)
    if not nd:
        return None
    if nd["value_eok"] < LIQ_MIN:                 # ① 거래대금 부족
        return None
    chg = nd["change_pct"]
    if chg >= 22.0 or chg <= -12.0:               # 상한가 근접·투매 급락은 단타 후보에서 제외
        return None
    typ = _classify(nd)
    if not typ:
        return None
    parts = _score_ind(nd)
    score = sum(parts.values())
    is_etf = (s.get("asset_type") or "STOCK") == "ETF"
    if is_etf:
        score = min(score - ETF_PENALTY, ETF_CAP)
    score = round(_clamp(score, 0.0, 100.0), 1)
    if score < MIN_SCORE:
        return None
    plan = _plan(nd, typ)
    pick = {
        "code": s.get("code"),
        "name": s.get("name"),
        "market": s.get("krx") or s.get("market") or "",
        "is_etf": is_etf,
        "price": _round_price(nd["price"]),
        "change_pct": round(chg, 2),
        "value_eok": round(nd["value_eok"], 1),
        "market_cap": s.get("market_cap"),
        "volume_ratio": round(nd["volume_ratio"], 2),
        "vwap": _round_price(nd["vwap"]),
        "atr_pct": round(nd["atr_pct"], 2) if nd["atr_pct"] else None,
        "from20": round(nd["from20"], 1),
        "dist_vwap": round(nd["dist_vwap"], 1) if nd["dist_vwap"] is not None else None,
        "rsi14": nd["rsi"],
        "type": TYPE_LABEL[typ],
        "type_key": typ,
        "score": score,
        "parts": parts,
        "reason": _reason(nd, typ),
        "caution": _caution(nd, typ),
    }
    pick.update(plan)
    return pick


# --------------------------------------------------------------------------------------
# 오늘 단타 환경(신호등)
# --------------------------------------------------------------------------------------

def _env(reversal: Optional[Dict[str, Any]], picks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """trend_reversal 종합 등급·ADR → 오늘 단타 난이도와 권장 매매 비중·손절폭."""
    rev = reversal or {}
    grade = rev.get("grade") or {}
    breadth = rev.get("breadth") or {}
    radar = rev.get("radar") or {}
    level = grade.get("level")
    level = int(level) if isinstance(level, (int, float)) else 1
    label = grade.get("label") or "—"
    score = grade.get("score")
    adr = breadth.get("adr")
    adr = float(adr) if isinstance(adr, (int, float)) else None
    up = breadth.get("up")
    down = breadth.get("down")
    warn_n = radar.get("warn_total")
    catch_n = radar.get("catch_total")

    evidence: List[Dict[str, Any]] = [{
        "k": "추세전환 등급",
        "v": f"{label} {score if score is not None else '—'}점",
        "tone": "off" if level >= 2 else ("warn" if level == 1 else "ok"),
    }]
    if adr is not None:
        evidence.append({
            "k": "ADR(상승÷하락)",
            "v": f"{adr:.2f}",
            "tone": "off" if adr < 0.6 else ("warn" if adr < 1.0 else "ok"),
        })
    if up is not None and down is not None:
        evidence.append({"k": "상승 / 하락 종목", "v": f"{up} / {down}", "tone": "off" if (down or 0) > (up or 0) * 2 else "warn"})
    if warn_n is not None and catch_n is not None:
        evidence.append({
            "k": "차트 레이더",
            "v": f"하락 전환 {warn_n} · 상승 {catch_n}",
            "tone": "off" if (warn_n or 0) > (catch_n or 0) else "ok",
        })

    score_txt = "({}점)".format(score) if score is not None else ""
    adr_txt = " · ADR {:.2f}".format(adr) if adr is not None else ""

    if level >= 2 or (adr is not None and adr < 0.6):
        key, tone = "off", "off"
        env_label = "단타 자제(하락장 주의)"
        size = "신규 진입 0~10% · 하루 1회 이내"
        stop = "-1.0% 이내 · 안 되면 들어가지 않기"
        comment = ("추세전환 '" + str(label) + "'" + score_txt + adr_txt
                   + " — 지금은 버티기보다 현금을 지키는 날입니다. 굳이 한다면 거래대금 1위 종목만 소액으로.")
        checks = [
            "오늘은 후보 목록을 '관찰용'으로만 봅니다. 매수 버튼은 마지막에.",
            "진입한다면 오전 09:00~09:40 한 번, 1회 소액·-1% 칼손절로 끝냅니다.",
            "지수가 반등해도 ADR(오르는 종목 수)이 살아나는지 먼저 확인하세요.",
        ]
    elif level == 1 or (adr is not None and adr < 1.0):
        key, tone = "sel", "warn"
        env_label = "선별·소액 대응"
        size = "1회 20~30% · 하루 2회 이내"
        stop = "-1.5% 칼손절"
        comment = ("추세전환 '" + str(label) + "'" + score_txt + adr_txt
                   + " — 방향이 애매합니다. 후보 중 거래대금 상위·VWAP 위 종목만 골라 짧게 대응하세요.")
        checks = [
            "후보 12개 중 거래대금 1,000억 이상만 추립니다(얇은 종목은 미끄러짐이 큽니다).",
            "VWAP 아래로 내려간 종목은 후보에서 빼고 봅니다.",
            "수익이 나도 +3%에서 절반은 반드시 익절합니다.",
        ]
    else:
        key, tone = "go", "ok"
        env_label = "적극 공략"
        size = "1회 30~50% · 하루 3회 이내"
        stop = "-2% 또는 VWAP 이탈"
        comment = ("추세전환 '" + str(label) + "'" + score_txt + adr_txt
                   + " — 오늘은 단타하기 좋은 장입니다. 거래대금이 실린 돌파 종목을 중심으로 대응하세요.")
        checks = [
            "09:00~09:40 거래대금 상위 + 전일 고점 돌파 종목부터 봅니다.",
            "VWAP 위 지지가 확인된 종목만 담습니다(이탈하면 즉시 정리).",
            "10:30~14:00 횡보 구간에는 새로 사지 않고 보유만 관리합니다.",
        ]

    return {
        "key": key, "tone": tone, "label": env_label,
        "level": level, "trend_label": label, "trend_score": score,
        "adr": round(adr, 2) if adr is not None else None,
        "size": size, "stop": stop, "comment": comment, "checks": checks,
        "evidence": evidence,
        "picks": len(picks),
    }


# --------------------------------------------------------------------------------------
# 시간대 전략 · 5대 철칙
# --------------------------------------------------------------------------------------

SESSIONS: Sequence[Dict[str, Any]] = (
    {
        "time": "09:00~09:40", "title": "장 초반 수급 폭발",
        "tone": "hot",
        "act": "거래대금 상위 + 전일 고점 돌파 종목만. 시초가 급등 뒤 첫 5분 눌림에서 분할 진입.",
        "watch": "시초 거래량이 20일 평균의 1.5배를 넘는지, VWAP 위에서 시가가 지지되는지.",
        "care": "시초가에 바로 쫓아 사면 윗꼬리에 물립니다. 첫 눌림까지 기다리세요.",
    },
    {
        "time": "10:30~14:00", "title": "횡보장 휴식",
        "tone": "rest",
        "act": "신규 진입은 쉬고, 보유 종목의 VWAP 지지만 확인. 이 시간대 수익은 대부분 '안 한 것'에서 나옵니다.",
        "watch": "거래대금이 오전의 30% 아래로 줄면 방향이 꺾인 신호 — 보유를 줄입니다.",
        "care": "점심시간 얇은 호가에 큰 주문을 넣으면 미끄러짐만 커집니다.",
    },
    {
        "time": "14:30~15:20", "title": "종가 수급",
        "tone": "close",
        "act": "기관·외국인의 종가 매매가 몰리는 구간. 당일 거래대금 1위 종목의 15:00 이후 방향을 따라갑니다.",
        "watch": "종가 부근 VWAP 위 유지 + 거래량 재증가 조합.",
        "care": "15:20 이후 동시호가(15:20~15:30)에는 취소가 안 되니 새 진입은 15:20 전에 끝냅니다.",
    },
)

RULES: Sequence[Dict[str, Any]] = (
    {"n": 1, "title": "거래대금이 답",
     "desc": "오늘 거래대금 100억 이상, 상위 50위 안에서만 고릅니다. 돈이 몰리지 않는 종목은 사도 팔 수가 없습니다."},
    {"n": 2, "title": "VWAP 위에서만",
     "desc": "VWAP(거래량 가중 평균가)는 오늘 참여자들의 평균 매입가입니다. 종가가 VWAP 아래로 내려가면 이유를 묻지 않고 정리합니다."},
    {"n": 3, "title": "시간대를 지켜라",
     "desc": "승부는 09:00~09:40과 14:30~15:20에 납니다. 10:30~14:00 횡보 구간에는 새로 사지 않습니다."},
    {"n": 4, "title": "칼손절 -2%",
     "desc": "진입 전에 손절가(-2% 또는 VWAP 이탈)를 정하고 예외 없이 실행합니다. 손절이 늦으면 하루 수익이 한 번에 날아갑니다."},
    {"n": 5, "title": "시장 역행 금지",
     "desc": "추세전환 '경고'·ADR 0.6 미만이면 오늘은 쉽니다. 물타기·손절 미루기는 단타에서 가장 비싼 습관입니다."},
)


# --------------------------------------------------------------------------------------
# 블록 조립
# --------------------------------------------------------------------------------------

def _pick_top(cands: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """점수 상위 12종목. 유형별로 최소 1개씩은 들어가게(빈 필터 방지)."""
    cands = sorted(cands, key=lambda x: (-x["score"], x["code"] or ""))
    top = cands[:TOP_N]
    if len(cands) <= TOP_N:
        return top
    chosen = {p["code"] for p in top}
    for key in ("breakout", "vwap", "rebound"):
        if any(p["type_key"] == key for p in top):
            continue
        best = next((c for c in cands if c["type_key"] == key), None)
        if not best:
            continue
        # 가장 점수가 낮은, 많이 겹친 유형의 후보와 자리를 바꾼다
        counts: Dict[str, int] = {}
        for p in top:
            counts[p["type_key"]] = counts.get(p["type_key"], 0) + 1
        victim = None
        for p in reversed(top):
            if counts.get(p["type_key"], 0) > 1:
                victim = p
                break
        if victim is None:
            continue
        top = [best if p is victim else p for p in top]
        chosen.discard(victim["code"])
        chosen.add(best["code"])
    top.sort(key=lambda x: (-x["score"], x["code"] or ""))
    for i, p in enumerate(top, 1):
        p["rank"] = i
    return top


def build(stocks: Optional[Sequence[Dict[str, Any]]],
          reversal: Optional[Dict[str, Any]] = None,
          supply: Optional[Dict[str, Any]] = None,
          warn=None) -> Dict[str, Any]:
    """`daytrading` 블록 생성. stocks 가 비면 빈 블록(화면은 안내 문구)을 돌려준다."""
    stocks = list(stocks or [])
    cands: List[Dict[str, Any]] = []
    kr_total = 0
    thin = 0
    for s in stocks:
        if (s.get("market") or "") != "KR":
            continue
        kr_total += 1
        p = _evaluate(s)
        if p:
            cands.append(p)
        elif (s.get("candles") or {}).get("close"):
            thin += 1
    picks = _pick_top(cands)
    env = _env(reversal, picks)
    for p in picks:
        p["caution"] = p.get("caution") or ""

    type_counts = [{"key": "all", "label": "전체", "count": len(picks)}]
    for key in ("breakout", "vwap", "rebound"):
        type_counts.append({"key": key, "label": TYPE_LABEL[key],
                            "count": sum(1 for p in picks if p["type_key"] == key)})

    rev = reversal or {}
    asof = rev.get("asof")
    if not asof and supply:
        asof = supply.get("bizdate")
    if not asof:
        asof = dt.datetime.now(KST).date().strftime("%Y%m%d")

    if warn and not picks:
        warn("오늘의 단타 후보가 없습니다(거래대금 100억 이상·급등락 제외 조건)")

    return {
        "asof": asof,
        "generated_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "basis": ("확정 일봉(장중이면 오늘 장중 봉 포함) · NAVER 종가 기준입니다. "
                  "초 단위 실시간 호가가 아니므로 진입 전 현재가와 호가를 꼭 다시 확인하세요."),
        "env": env,
        "universe": {
            "kr_total": kr_total,
            "evaluated": len(stocks),
            "candidates": len(cands),
            "listed": len(picks),
            "filtered": thin,
            "rule": (f"국내 유니버스 {kr_total}종목 중 거래대금 {LIQ_MIN:.0f}억 미만·상한가 근접(+22% 이상)·"
                     f"투매 급락(-12% 이하)을 뺀 뒤 점수 {MIN_SCORE:.0f}점 이상만 후보로 싣습니다."),
        },
        "picks": picks,
        "types": type_counts,
        "type_note": TYPE_DESC,
        "sessions": list(SESSIONS),
        "rules": list(RULES),
        "score_rule": {
            "liquidity": 30, "volume": 25, "place": 30, "risk": 15,
            "note": ("점수 100점 = ① 유동성·거래대금 30 + ② 거래량 폭발 25 + ③ VWAP·자리 30 + "
                     "④ 변동성·리스크 15. ETF는 주식 단타보다 우선순위를 낮춰 -8점, 최대 65점입니다."),
        },
        "note": ("단타는 확률 게임입니다. 이 목록은 '오늘 거래대금과 자리'로 고른 관찰 후보이고, "
                 "매수 추천이 아닙니다. 진입 전 현재가·호가·거래대금을 다시 확인하고, "
                 "손절가(-2% 또는 VWAP 이탈)를 정한 뒤 들어가세요."),
    }


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

def with_pre(block: Optional[Dict[str, Any]], prev: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """당일 첫 수집 스냅샷(pre)을 블록에 남긴다.

    장전(08:30 첫 수집) 후보와 장중·장마감 후보를 나란히 비교하는 자료다.
    같은 날짜의 pre 가 이미 있으면 그대로 두고, 날짜가 바뀌면 이번 블록으로 새로 잡는다.
    """
    blk = dict(block or {})
    prev = prev or {}
    stamp = str(blk.get("generated_at") or "")[:10].replace("-", "")
    old = prev.get("pre") or {}
    if old and str(old.get("day") or "") == stamp and (old.get("picks") or []):
        blk["pre"] = old
        return blk
    picks = [{
        "code": p.get("code"), "name": p.get("name"), "rank": p.get("rank"),
        "score": p.get("score"), "price": p.get("price"), "change_pct": p.get("change_pct"),
        "type": p.get("type"), "type_key": p.get("type_key"), "market_cap": p.get("market_cap"),
    } for p in (blk.get("picks") or [])]
    if picks:
        blk["pre"] = {"day": stamp, "at": blk.get("generated_at"), "asof": blk.get("asof"),
                      "env": (blk.get("env") or {}).get("label", ""), "picks": picks}
    return blk


def _rebuild(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    blk = build(stocks=data.get("stocks"), reversal=data.get("trend_reversal"),
                supply=data.get("supply"),
                warn=lambda m: print("  ! " + m, file=sys.stderr))
    blk = with_pre(blk, data.get("daytrading"))
    data["daytrading"] = blk
    counts = data.setdefault("meta", {}).setdefault("counts", {})
    counts["daytrading_env"] = (blk.get("env") or {}).get("label")
    counts["daytrading_picks"] = len(blk.get("picks") or [])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    env = blk["env"]
    env_label, env_trend = env.get("label"), env.get("trend_label")
    print("[daytrading] {} 환경 '{}' (추세전환 {} {}점 · ADR {}) · 후보 {}종목 → {}".format(
        blk["asof"], env_label, env_trend, env.get("trend_score"), env.get("adr"),
        len(blk["picks"]), path))
    for p in blk["picks"]:
        print(f"   {p['rank']:2d}. {p['name']}({p['code']}) {p['score']:.1f}점 · {p['type']} · "
              f"{p['change_pct']:+.2f}% · 거래대금 {p['value_eok']:.0f}억 · 거래량 {p['volume_ratio']:.2f}배")
    return 0


def _check(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    stocks = data.get("stocks") or []
    blk = build(stocks=stocks, reversal=data.get("trend_reversal"), supply=data.get("supply"))
    kr = [s for s in stocks if (s.get("market") or "") == "KR"]
    print(f"  국내 {len(kr)}종목 · 후보 {blk['universe']['candidates']} · 표시 {len(blk['picks'])}")
    print(f"  환경: {blk['env']['label']} — {blk['env']['comment']}")
    for p in blk["picks"]:
        print(f"   {p['rank']:2d}. {p['name']:14s} {p['score']:5.1f} {p['type']:8s} "
              f"진입 {p['entry']} 손절 {p['stop']} 목표 {p['target_low']}~{p['target_high']}")
    bad = [p["name"] for p in blk["picks"]
           if not (p.get("entry") and p.get("stop") and p.get("target_low"))
           or (p["stop"] or 0) >= (p["entry"] or 0)]
    print(f"  기준선 이상(손절≥진입·값 누락): {bad or '없음'}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    default = os.path.join(os.path.dirname(here), "data", "market_data.json")
    ap = argparse.ArgumentParser(description="오늘의 단타 블록 생성")
    ap.add_argument("--path", default=default)
    ap.add_argument("--check", action="store_true", help="점수 분포·후보만 점검(파일 쓰지 않음)")
    ap.add_argument("--only-daytrading", action="store_true",
                    help="daytrading 블록만 다시 만든다(기본 동작과 같음 · 명시용)")
    args = ap.parse_args(argv)
    return _check(args.path) if args.check else _rebuild(args.path)


if __name__ == "__main__":
    sys.exit(main())
