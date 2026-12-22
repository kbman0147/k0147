#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
⚡ 추세 전환 감지 — 장중·단기 추세 전환 신호 블록(trend_reversal) 생성기
========================================================================

`data/market_data.json` 최상위 `trend_reversal` 블록을 만든다. 다섯 가지 기준을 한 번에 본다.

  ① 해외 선행 신호   : S&P500 선물(ES=F)·나스닥100 선물(NQ=F)·VIX(^VIX)·원/달러 환율
  ② 수급 변곡        : 외국인 현물 매수→매도 전환, 선물 방향, 프로그램(차익/비차익) 압력
  ③ 시장 내부 체력   : 국내 유니버스 상승/하락 종목 수, ADR(등락비율), 지수 대비 괴리
  ④ 차트 전환 레이더 : 일봉 250개에서 최근 1~3봉에 발생한 추세 전환(슈퍼트렌드·VWAP20·
                       MACD·MFI 다이버전스·RSI 과매도 탈출/과열 이탈 등)
  ⑤ 뉴스·이슈 감성   : 오늘의 주요 뉴스 헤드라인의 호재/악재 키워드 순감성(0=악재 우위 ~ 100=호재 우위)

보조 블록(점수에는 ⑤만 들어가고 나머지는 해석용)
  · 일자별 점수 추이 : 위 신호를 과거 20거래일로 되감아 같은 규칙으로 다시 계산한 점수(100=안정·좋음 ~ 0=경고·나쁨)
  · 업종 자금 이동   : 업종별 등락·시총 비중으로 '전면 투매'인지 '업종 순환매'인지 판정
  · 장중 타임라인   : 평일 장중 갱신마다 그 시각의 점수·외국인 현물·비차익·ADR 을 한 칸씩 누적
  · 과거 경고 검증   : 과거 '경고(33점 이하)' 사례 뒤 코스피 +5·+10거래일 수익률과 최대 낙폭 집계

이 다섯 신호를 0(안정)·1(주의)·2(경고)로 등급화하고 가중 합산해 종합 등급(안정/주의/경고)과
핵심 근거 3줄을 만든다. 화면에 내보내는 점수는 **100점 = 가장 좋은 상황(안정·분할 매집)**, **0점 = 가장
나쁜 상황(경고·매도·비중 축소)** 이다(내부 위험도는 그대로 계산하고 마지막에 100 - 위험점수로 뒤집는다).
④의 종목별 신호는 `stock_signals` 로 전 종목을 함께 실어
화면이 보유종목과 교차 점검할 수 있게 한다(상위 12종목 밖도 잡힌다).

원칙
----
* 값은 수집한 실제 시세에서만 계산한다. 수집에 실패한 항목은 available=false 로 두고 등급 계산에서 뺀다.
* 초 단위 실시간 호가가 아니라 ①은 야후 최신 체결가, ②③은 최신 확정 거래일, ④는 일봉(장중이면 장중 봉 포함) 기준이다.
* 서드파티 패키지 없이 표준 라이브러리만 쓴다.

사용법
------
    python3 scripts/trend_reversal.py                 # data/market_data.json 의 trend_reversal 만 다시 만든다
    python3 scripts/trend_reversal.py --check         # 계산 점검(지표 일치율·검출 종목 수)만 출력

과거 확정 점수는 `data/reversal_history.json` 에 날짜별로 누적되고(fetch_data.py 실행 때 자동 기록),
그 파일을 커밋하지 못하는 실행 환경에서는 직전 market_data.json 의 trend_reversal.history 를 이어받는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

KST = dt.timezone(dt.timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"

# ① 해외 선행 지표: (키, 표시이름, 야후 심볼, 단위, 소수자릿수)
OVERSEAS: Sequence[Dict[str, Any]] = (
    {"key": "ES_F", "name": "S&P500 선물", "symbol": "ES=F", "unit": "pt", "digits": 2, "kind": "equity"},
    {"key": "NQ_F", "name": "나스닥100 선물", "symbol": "NQ=F", "unit": "pt", "digits": 2, "kind": "equity"},
    {"key": "VIX", "name": "VIX(변동성)", "symbol": "^VIX", "unit": "pt", "digits": 2, "kind": "vol"},
)

# ④ 차트 레이더 검출 창(봉 수) — '최근 1~3봉'
WINDOW_BARS = 3
RADAR_SHOW = 12          # 그룹별 화면 노출 상한

# 일자별 추세전환 점수 추이 — 최근 거래일 수와 과거 복원 가중치.
#   과거 20거래일은 그날의 뉴스 RSS 가 남아 있지 않으므로 ④까지 네 신호만으로 100% 환산한다
#   (오늘 이후 새로 쌓이는 장중·일별 점수에만 ⑤ 뉴스·이슈 감성이 들어간다).
HIST_DAYS = 20
HIST_WEIGHTS = {"leading": 23, "supply": 33, "breadth": 21, "radar": 23}

# 종합 점수 가중치(합 100) — 2026-12-08 개선안(사용자 승인)
#   ② 수급 변곡을 가장 무겁게(28%) 두고, ① 해외 선행·④ 차트 레이더 20%, ③ 시장 체력 18%, ⑤ 뉴스·이슈 14%.
OVERALL_WEIGHTS = {"leading": 20, "supply": 28, "breadth": 18, "radar": 20, "news": 14}

# ⑤ 뉴스·이슈 감성 — 헤드라인 키워드 사전(한국어+영어). 제목에 실제로 붙은 말만 세고 문맥은 읽지 않는다.
#   긴 표현을 먼저 지워 '하락 전환'이 '하락'으로 두 번 세지 않게 하고, 금리 인상/인하처럼
#   주식에 반대로 작용하는 말은 표현째로 잡는다. 값이 클수록 그 말의 무게가 크다.
NEWS_POS_TERMS: Dict[str, float] = {
    "사상 최고": 2.0, "사상최고": 2.0, "record high": 2.0, "급등": 2.0, "폭등": 2.0, "surge": 1.5, "rally": 1.5,
    "최고치": 1.5, "신고가": 1.5, "순매수": 1.5, "상승 마감": 1.5, "강세": 1.5, "호실적": 1.5,
    "최대 실적": 1.5, "목표주가 상향": 1.5, "금리 인하": 1.5, "rate cut": 1.5, "반등": 1.2,
    "탈환": 1.2, "흑자": 1.2, "매수 우위": 1.2, "rebound": 1.2, "beats": 1.2, "upgrade": 1.2,
    "돌파": 1.0, "회복": 1.0, "호조": 1.0, "훈풍": 1.0, "수주": 1.0, "상승 전환": 1.0,
    "상승세": 1.0, "청신호": 1.0, "gains": 1.0, "↑": 0.8, "상향": 0.8, "개선": 0.8,
    "완화": 0.8, "인하": 0.8, "기대": 0.6, "상쇄": 0.6,
}
NEWS_NEG_TERMS: Dict[str, float] = {
    "급락": 2.0, "폭락": 2.0, "하한가": 2.0, "crash": 2.0, "plunge": 2.0, "디폴트": 2.0, "부도": 2.0,
    "순매도": 1.5, "하락 마감": 1.5, "목표주가 하향": 1.5, "쇼크": 1.5, "패닉": 1.5, "급감": 1.5,
    "금리 인상": 1.5, "rate hike": 1.5, "확전": 1.5, "selloff": 1.5, "sell-off": 1.5, "slump": 1.5,
    "recession": 1.5, "약세": 1.2, "부진": 1.2, "악화": 1.2, "적자": 1.2, "충격": 1.2,
    "침체": 1.2, "하락 전환": 1.2, "매도 우위": 1.2, "매도세": 1.2, "downgrade": 1.2,
    "우려": 1.0, "손실": 1.0, "하향": 1.0, "공포": 1.0, "둔화": 1.0, "유출": 1.0, "제재": 1.0,
    "암초": 1.0, "하락세": 1.0, "금리 올리": 1.0, "tariff": 1.0, "fear": 1.0,
    "악재": 1.2, "↓": 0.8, "경고": 0.8, "위험": 0.8, "리스크": 0.8,
    "관세": 0.8, "긴장": 0.8, "부담": 0.8, "warning": 0.8, "인상": 0.6,
}
NEWS_SHOW = 3            # 화면에 싣는 대표 헤드라인 수
NEWS_SCALE = 20.0        # 헤드라인당 평균 순감성 1점 → 종합 ±20점
# 키워드 오분류를 줄이는 보수 규칙(2026-12-22)
#   · NEWS_MASK_TERMS: 낱말 안에 다른 뜻이 들어 있는 말 — 키워드로 세기 전에 지운다(관세청 ≠ 관세, 인상적 ≠ 인상).
#   · NEWS_CONCESSIVE: 키워드 바로 뒤에 오면 양보 절('…에도')이라 그 말이 기사의 방향이 아니다.
#   · NEWS_MIX_NEUTRAL: 호재·악재가 섞여 순감성 절댓값이 이 값보다 작으면 중립(0)으로 둔다.
NEWS_MASK_TERMS = ("관세청", "관세사", "인상적")
NEWS_CONCESSIVE = ("에도",)
NEWS_MIX_NEUTRAL = 1.0
NEWS_NOTE = ("제목의 호재·악재 키워드만 세어 방향을 잡습니다. 기관명·형용사(관세청·인상적)처럼 다른 뜻으로 "
             "쓰인 말과 '…에도' 양보 절은 빼고 세며, 호재·악재가 섞인 제목은 중립으로 둡니다. "
             "문맥·반어법·'국고채 금리 하락'처럼 주식과 반대로 읽히는 표현은 여전히 오차가 날 수 있습니다.")
HISTORY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "reversal_history.json")

# ⑧ 오늘 장중 수급·점수 타임라인 — 평일 장중 갱신마다 시간대별 스냅샷을 누적한다.
INTRADAY_START_MIN = 9 * 60          # 장 시작 09:00
INTRADAY_CLOSE_MIN = 16 * 60         # 장 마감 뒤 마지막 점 16:00
INTRADAY_MAX_POINTS = 32             # 하루 최대 보관 점(30분 갱신이어도 충분)

# ⑨ 과거 '경고' 신호 백테스트 — 경고(33점 이하) 뒤 코스피가 실제로 어떻게 움직였나
BT_DAYS = 250                        # 점수를 되감을 거래일 수(코스피 일봉 250개와 같게)
BT_THRESHOLD = 33                    # 경고 등급 기준 점수(이 점수 이하면 경고)
BT_DEBOUNCE = 5                      # 연속 경보 중복 제외(거래일)
BT_HORIZONS = (5, 10)                # 검증 지평: +5거래일(1주) · +10거래일(2주)
BT_SHOCK = -3.0                      # '조정을 겪었다'로 볼 10일 내 최대 낙폭 기준(%)

LEVEL_LABEL = {0: "안정", 1: "주의", 2: "경고"}

# 점수 방향 — 100 = 가장 좋은 상황(안정·분할 매집), 0 = 가장 나쁜 상황(경고·매도·비중 축소).
# 내부 등급(level)은 예전과 같이 0 안정 / 1 주의 / 2 경고 이고, 화면에 내보내는 점수만 '좋은 점수'다.
SCORE_SCALE = "good100"
FUT_BAND_CC = 300          # 선물 롱/숏·헤지 판정 폭(계약) — ② 수급 가중합에 쓴다


def _to_good_score(v: Any) -> Optional[int]:
    """예전 '위험 점수'(100=최악)를 새 '좋은 점수'(100=최상)로 뒤집는다 — 옛 데이터 이어받기용."""
    if not isinstance(v, (int, float)):
        return None
    return max(0, min(100, int(round(100 - float(v)))))

# ② 외국인 현물 × 선물 4조합 — 초보자도 한눈에 읽도록 조합별 이름과 쉬운 풀이를 함께 둔다.
#   spot / fut: +1 = 순매수, -1 = 순매도. lv 는 이 조합이 뜻하는 위험도(0 안정 / 1 주의 / 2 경고).
COMBO_OPTIONS: Sequence[Dict[str, Any]] = (
    {"key": "buy_buy", "spot": 1, "fut": 1, "lv": 0, "icon": "🚀",
     "spot_label": "현물 매수", "fut_label": "선물 매수",
     "title": "찐 상승",
     "desc": "외국인이 실제 주식도 사고 지수 선물까지 삽니다 — 몸으로도, 베팅으로도 상승에 올라탄 상태"},
    {"key": "sell_buy", "spot": -1, "fut": 1, "lv": 1, "icon": "🛡",
     "spot_label": "현물 매도", "fut_label": "선물 매수",
     "title": "비중 축소 + 반등 보험",
     "desc": "주식은 팔아 현금화했지만 선물은 사서 지수 하락에 대비 — 한국에서 완전히 떠난 건 아닙니다"},
    {"key": "buy_sell", "spot": 1, "fut": -1, "lv": 1, "icon": "⚖",
     "spot_label": "현물 매수", "fut_label": "선물 매도",
     "title": "주식 담기 + 하락 보험",
     "desc": "주식은 사들이면서 선물은 팔아 하락 위험을 헤지 — 상승에 베팅하되 손실을 막는 상태"},
    {"key": "sell_sell", "spot": -1, "fut": -1, "lv": 2, "icon": "🚨",
     "spot_label": "현물 매도", "fut_label": "선물 매도",
     "title": "전량 이탈 · 위험",
     "desc": "주식도 팔고 선물도 파는 가장 위험한 하락 신호 — 한국 자산에서 발을 빼는 상태"},
)


# --------------------------------------------------------------------------------------
# 수집
# --------------------------------------------------------------------------------------

def _http_json(url: str, retries: int = 2, timeout: int = 20) -> Optional[Any]:
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError,
                json.JSONDecodeError) as e:  # noqa: PERF203
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504):
                break
        time.sleep(0.7 * (attempt + 1) + random.random() * 0.3)
    return None


def _yahoo_daily(symbol: str, rng: str = "1mo") -> Optional[Dict[str, Any]]:
    """일봉 최근 흐름 + 최신 체결가. 실패 시 None."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(symbol)}?range={rng}&interval=1d&includePrePost=false")
    data = _http_json(url)
    if not data:
        return None
    res = ((data.get("chart") or {}).get("result") or [])
    if not res:
        return None
    r = res[0]
    meta = r.get("meta") or {}
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    closes = q.get("close") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    rows: List[Dict[str, Any]] = []
    for i, t in enumerate(ts):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        rows.append({"t": int(t), "c": float(c),
                     "h": float(highs[i]) if i < len(highs) and highs[i] else float(c),
                     "l": float(lows[i]) if i < len(lows) and lows[i] else float(c)})
    if not rows:
        return None
    rows.sort(key=lambda x: x["t"])
    price = meta.get("regularMarketPrice")
    last = rows[-1]
    if price and abs(float(price) - last["c"]) > 1e-9:
        # 최신 체결가가 마지막 봉보다 더 최근이면 그 값을 '현재가'로 쓰고, 전일 종가는 직전 봉 종가로 둔다.
        prev = last["c"]
        cur = float(price)
        bars = [x["c"] for x in rows]
        cur_t = int(meta.get("regularMarketTime") or last["t"])
        bar_day = dt.datetime.fromtimestamp(last["t"], KST).date()
        cur_day = dt.datetime.fromtimestamp(cur_t, KST).date()
        if cur_day == bar_day:
            bars = bars[:-1] + [cur]
        else:
            bars = bars + [cur]
        last_t = cur_t
    else:
        cur = last["c"]
        prev = rows[-2]["c"] if len(rows) > 1 else None
        bars = [x["c"] for x in rows]
        last_t = last["t"]
    asof_t = int(meta.get("regularMarketTime") or last_t)
    return {
        "price": cur, "prev": prev, "bars": bars[-12:], "asof": asof_t,
        "name": meta.get("shortName") or symbol,
    }


def collect_overseas(warn=None) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for spec in OVERSEAS:
        got = _yahoo_daily(spec["symbol"])
        it = {k: spec[k] for k in ("key", "name", "symbol", "unit", "digits", "kind")}
        if not got:
            it.update({"available": False, "value": None, "change": None, "change_pct": None,
                       "spark": [], "asof": None,
                       "note": "야후 파생 시세 수집 실패 — 이번 갱신에서는 이 신호를 등급에서 제외했습니다."})
            if warn:
                warn(f"추세 전환: {spec['name']} 시세를 받지 못했습니다")
            items.append(it)
            continue
        bars = got["bars"]
        prev = got["prev"] if got["prev"] is not None else (bars[-2] if len(bars) > 1 else None)
        chg = (got["price"] - prev) if prev else None
        chg_pct = (chg / prev * 100.0) if (prev and chg is not None) else None
        it.update({
            "available": True,
            "value": round(got["price"], 2),
            "change": round(chg, 2) if chg is not None else None,
            "change_pct": round(chg_pct, 2) if chg_pct is not None else None,
            "prev": round(prev, 2) if prev else None,
            "spark": [round(x, 2) for x in bars],
            "asof": dt.datetime.fromtimestamp(got["asof"], KST).isoformat(timespec="minutes"),
            "chg5_pct": (round(((got["price"] / bars[-6]) - 1) * 100.0, 2)
                         if len(bars) >= 6 and bars[-6] else None),
            "note": "",
        })
        items.append(it)
    return {"items": items}


# --------------------------------------------------------------------------------------
# 지표 계산 (일봉 종가·고가·저가·거래량)
# --------------------------------------------------------------------------------------

def _ema(values: Sequence[float], n: int) -> List[Optional[float]]:
    k = 2.0 / (n + 1)
    out: List[Optional[float]] = []
    prev: Optional[float] = None
    for v in values:
        if v is None:
            out.append(prev)
            continue
        prev = float(v) if prev is None else float(v) * k + prev * (1 - k)
        out.append(prev)
    return out


def _rsi(closes: Sequence[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    ag = al = 0.0
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        g, l = max(ch, 0.0), max(-ch, 0.0)
        if i <= n:
            ag += g
            al += l
            if i == n:
                ag, al = ag / n, al / n
                out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
            continue
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + l) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    return out


def _mfi(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
         vols: Sequence[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    pos: List[float] = []
    neg: List[float] = []
    for i in range(1, len(closes)):
        tp = (highs[i] + lows[i] + closes[i]) / 3.0
        tp_prev = (highs[i - 1] + lows[i - 1] + closes[i - 1]) / 3.0
        flow = tp * (vols[i] or 0.0)
        pos.append(flow if tp > tp_prev else 0.0)
        neg.append(flow if tp < tp_prev else 0.0)
        if i >= n:
            p = sum(pos[-n:])
            q = sum(neg[-n:])
            out[i] = 100.0 if q == 0 else 100.0 - 100.0 / (1 + p / q)
    return out


def _macd(closes: Sequence[float]) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    e12 = _ema(closes, 12)
    e26 = _ema(closes, 26)
    line = [(a - b) if (a is not None and b is not None) else None for a, b in zip(e12, e26)]
    sig = _ema([x if x is not None else 0.0 for x in line], 9)
    hist = [(a - b) if (a is not None and b is not None) else None for a, b in zip(line, sig)]
    return line, sig, hist


def _atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
         n: int = 10) -> List[Optional[float]]:
    trs: List[float] = []
    for i in range(1, len(closes)):
        trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    out: List[Optional[float]] = [None] * len(closes)
    if len(trs) < n:
        return out
    first = sum(trs[:n]) / n
    out[n] = first
    prev = first
    for i in range(n + 1, len(closes)):
        prev = (prev * (n - 1) + trs[i - 1]) / n
        out[i] = prev
    return out


def _supertrend(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                n: int = 10, mult: float = 3.0) -> Tuple[List[Optional[int]], List[Optional[float]]]:
    """표준 슈퍼트렌드(ATR n·배수 mult). 방향 1=상승, -1=하락, 선값=스톱선."""
    atr = _atr(highs, lows, closes, n)
    direction: List[Optional[int]] = [None] * len(closes)
    line: List[Optional[float]] = [None] * len(closes)
    f_up: Optional[float] = None
    f_dn: Optional[float] = None
    d: Optional[int] = None
    for i in range(len(closes)):
        a = atr[i]
        if a is None:
            continue
        hl2 = (highs[i] + lows[i]) / 2.0
        up = hl2 + mult * a
        dn = hl2 - mult * a
        if f_up is None or f_dn is None or d is None:
            f_up, f_dn, d = up, dn, (1 if closes[i] >= hl2 else -1)
        else:
            f_up = up if (up < f_up or closes[i - 1] > f_up) else f_up
            f_dn = dn if (dn > f_dn or closes[i - 1] < f_dn) else f_dn
            if closes[i] > f_up:
                d = 1
            elif closes[i] < f_dn:
                d = -1
        direction[i] = d
        line[i] = f_dn if d == 1 else f_up
    return direction, line


def _vwap20(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
            vols: Sequence[float], n: int = 20) -> List[Optional[float]]:
    """20봉 롤링 VWAP(거래량 가중 평균가) — 각 봉까지 최근 n봉의 누적 기준."""
    out: List[Optional[float]] = [None] * len(closes)
    for i in range(len(closes)):
        lo = max(0, i - n + 1)
        pv = 0.0
        vv = 0.0
        for j in range(lo, i + 1):
            tp = (highs[j] + lows[j] + closes[j]) / 3.0
            v = vols[j] or 0.0
            pv += tp * v
            vv += v
        if vv > 0:
            out[i] = pv / vv
        elif i + 1 >= n:
            # 거래량이 모두 0(휴장·데이터 결측)이면 단순 평균으로 대체
            out[i] = sum((highs[j] + lows[j] + closes[j]) / 3.0 for j in range(lo, i + 1)) / (i + 1 - lo)
    return out


def _cross(fast: Sequence[Optional[float]], slow: Sequence[Optional[float]],
           win: int = WINDOW_BARS) -> List[Tuple[int, int]]:
    """최근 win봉 안의 교차 (봉 인덱스, 방향 1=상향/-1=하향)."""
    return _cross_range(fast, slow, len(fast) - win, len(fast) - 1)


# --------------------------------------------------------------------------------------
# ④ 차트 전환 레이더
# --------------------------------------------------------------------------------------

def _kst_day(ts: Any) -> Optional[str]:
    try:
        return dt.datetime.fromtimestamp(int(ts), KST).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _stock_series(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """일봉 배열 + 검출에 쓰는 지표 시계열을 한 번만 계산해 둔다. 60봉 미만이면 None."""
    c = s.get("candles") or {}
    closes = c.get("close") or []
    highs = c.get("high") or []
    lows = c.get("low") or []
    vols = c.get("volume") or []
    times = c.get("time") or []
    if len(closes) < 60 or len(highs) != len(closes) or len(vols) != len(closes):
        return None
    cl = [float(x) for x in closes]
    hi = [float(x) for x in highs]
    lo = [float(x) for x in lows]
    vo = [float(x or 0) for x in vols]
    st_dir, _st_line = _supertrend(hi, lo, cl, 10, 3.0)
    m_line, m_sig, _m_hist = _macd(cl)
    return {
        "closes": cl, "highs": hi, "lows": lo, "vols": vo,
        "dates": [_kst_day(t) for t in times],
        "st_dir": st_dir, "vwap": _vwap20(hi, lo, cl, vo, 20),
        "macd_line": m_line, "macd_sig": m_sig,
        "rsi": _rsi(cl, 14), "mfi": _mfi(hi, lo, cl, vo, 14),
    }


def _cross_range(fast: Sequence[Optional[float]], slow: Sequence[Optional[float]],
                 start: int, end: int) -> List[Tuple[int, int]]:
    """start~end(양끝 포함) 봉 안에서 생긴 교차 (봉 인덱스, 방향 1=상향/-1=하향)."""
    ev: List[Tuple[int, int]] = []
    for i in range(max(1, start), min(end, len(fast) - 1) + 1):
        a0, b0, a1, b1 = fast[i - 1], slow[i - 1], fast[i], slow[i]
        if None in (a0, b0, a1, b1):
            continue
        if a0 <= b0 and a1 > b1:
            ev.append((i, 1))
        elif a0 >= b0 and a1 < b1:
            ev.append((i, -1))
    return ev


def _signals_at(ser: Dict[str, Any], idx: int,
                chg: Optional[float] = None, vr: Optional[float] = None
                ) -> Tuple[List[Tuple[int, str, Optional[str]]], List[Tuple[int, str, Optional[str]]]]:
    """idx 봉까지의 최근 WINDOW_BARS 봉에서 발생한 하락/상승 전환 신호.

    idx = 마지막 봉이면 오늘의 레이더와 같은 결과가 나오고, 과거 봉을 넣으면 그날 시점의 신호가 된다.
    """
    closes = ser["closes"]
    days = ser["dates"]
    n = len(closes)
    idx = max(1, min(idx, n - 1))

    def day(i: int) -> Optional[str]:
        return days[i] if 0 <= i < len(days) else None

    bear: List[Tuple[int, str, Optional[str]]] = []      # (가중치, 근거, 날짜)
    bull: List[Tuple[int, str, Optional[str]]] = []
    lo_i = max(1, idx + 1 - WINDOW_BARS)

    # 슈퍼트렌드(ATR10·3.0) 방향 전환
    st_dir = ser["st_dir"]
    for i in range(lo_i, idx + 1):
        a, b = st_dir[i - 1], st_dir[i]
        if a is None or b is None or a == b:
            continue
        if b == -1 and a == 1:
            bear.append((3, "슈퍼트렌드 매수→매도 전환", day(i)))
        elif b == 1 and a == -1:
            bull.append((3, "슈퍼트렌드 매도→매수 전환", day(i)))

    # VWAP20 이탈/회복
    for i, dirn in _cross_range(closes, ser["vwap"], lo_i, idx):
        if dirn < 0:
            bear.append((2, "VWAP20(거래량 가중 평균가) 하향 이탈", day(i)))
        else:
            bull.append((2, "VWAP20 상향 회복", day(i)))

    # MACD 골든/데드크로스
    for i, dirn in _cross_range(ser["macd_line"], ser["macd_sig"], lo_i, idx):
        if dirn < 0:
            bear.append((2, "MACD 데드크로스", day(i)))
        else:
            bull.append((2, "MACD 골든크로스", day(i)))

    # RSI 과매도 탈출 / 과열 이탈
    rsi = ser["rsi"]
    for i in range(lo_i, idx + 1):
        a, b = rsi[i - 1], rsi[i]
        if a is None or b is None:
            continue
        if a <= 30 < b:
            bull.append((2, f"RSI 과매도 탈출({a:.1f}→{b:.1f})", day(i)))
        elif a >= 70 > b:
            bear.append((1, f"RSI 과열 이탈({a:.1f}→{b:.1f})", day(i)))

    # MFI 다이버전스 · 과매도 탈출
    mfi = ser["mfi"]
    tail = [x for x in mfi[max(0, idx - 5):idx + 1] if x is not None]
    prev_tail = [x for x in mfi[max(0, idx - 15):max(0, idx - 5)] if x is not None]
    if tail and prev_tail:
        p_now = max(closes[max(0, idx - 5):idx + 1])
        p_prev = max(closes[max(0, idx - 15):max(0, idx - 5)] or closes[:1])
        m_now = max(tail)
        m_prev = max(prev_tail)
        if p_now > p_prev and m_now < m_prev - 2.0:
            bear.append((2, "MFI 약세 다이버전스(가격 고점↑·자금 흐름↓)", day(idx)))
        if p_now < p_prev and m_now > m_prev + 2.0:
            bull.append((2, "MFI 강세 다이버전스(가격 저점↓·자금 흐름↑)", day(idx)))
    for i in range(lo_i, idx + 1):
        a, b = mfi[i - 1], mfi[i]
        if a is None or b is None:
            continue
        if a <= 20 < b:
            bull.append((2, f"MFI 과매도 탈출({a:.1f}→{b:.1f})", day(i)))

    # 당일 급락 + 거래량 동반(차트 전환 경고 보조)
    if isinstance(chg, (int, float)) and chg <= -7.0 and isinstance(vr, (int, float)) and vr >= 1.5:
        bear.append((2, f"당일 급락 {chg:.1f}% · 거래량 20일 평균의 {vr:.1f}배", day(idx)))
    return bear, bull


def _chg5(ser: Dict[str, Any]) -> Optional[float]:
    """최근 5거래일 등락률(%)"""
    cl = ser["closes"]
    if len(cl) < 6 or not cl[-6]:
        return None
    return round((cl[-1] / cl[-6] - 1) * 100.0, 2)


def _stock_signals(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ser = _stock_series(s)
    if not ser:
        return None
    bear, bull = _signals_at(ser, len(ser["closes"]) - 1, s.get("change_pct"), s.get("volume_ratio"))
    bw = sum(w for w, _t, _d in bear)
    uw = sum(w for w, _t, _d in bull)
    if not bear and not bull:
        return None
    return {"bear": bear, "bull": bull, "bw": bw, "uw": uw, "chg5": _chg5(ser)}


def _uniq(seq: Sequence[str]) -> List[str]:
    out: List[str] = []
    for x in seq:
        if x not in out:
            out.append(x)
    return out


def build_radar(stocks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    warn: List[Dict[str, Any]] = []
    catch: List[Dict[str, Any]] = []
    signals: Dict[str, Dict[str, Any]] = {}
    scanned = 0
    for s in stocks:
        ser = _stock_series(s)
        if not ser:
            continue
        bear, bull = _signals_at(ser, len(ser["closes"]) - 1,
                                 s.get("change_pct"), s.get("volume_ratio"))
        bw = sum(w for w, _t, _d in bear)
        uw = sum(w for w, _t, _d in bull)
        net = bw - uw                    # + = 하락 전환 신호 우위, - = 상승 전환 우위
        chg = s.get("change_pct")
        # 오늘 -7% 넘게 빠진 종목은 어제까지의 '상승 전환' 신호가 이미 무효화된 것으로 본다.
        dead_bull = bool(net < 0 and isinstance(chg, (int, float)) and chg <= -7.0)
        has_sig = bool(bear or bull)
        # 보유종목 점검용 — 화면 상위 12종목이 아니라 일봉이 있는 **모든** 종목을 코드로 남긴다.
        if net > 0:
            status = "down"
        elif net < 0 and not dead_bull:
            status = "up"
        elif has_sig:
            status = "turn"
        else:
            status = "hold"            # 최근 3봉 안에 전환 신호 없음 — 기존 추세 유지
        pick = bear if net > 0 else (bull if net < 0 else (bear if bw >= uw else bull))
        note = ("오늘 -7% 넘게 빠져 상승 전환 신호는 무효로 봤습니다" if dead_bull
                else ("상승·하락 전환 신호가 비슷하게 맞서 방향이 아직 정해지지 않았습니다"
                      if (status == "turn" and has_sig) else ""))
        signals[str(s.get("code"))] = {
            "code": s.get("code"), "name": s.get("name"), "market": s.get("market"),
            "asset_type": s.get("asset_type") or "STOCK",
            "change_pct": chg, "chg5": _chg5(ser), "close": s.get("close"),
            "status": status, "net": net, "st": ser["st_dir"][-1],
            "reasons": _uniq([t for _w, t, _d in sorted(pick, key=lambda x: -x[0])])[:3],
            "date": next((d for _w, _t, d in pick if d), None),
            "note": note,
        }
        if not has_sig:
            continue
        scanned += 1
        if net == 0:
            continue
        if dead_bull:
            continue
        row = {
            "code": s.get("code"), "name": s.get("name"), "market": s.get("market"),
            "asset_type": s.get("asset_type") or "STOCK",
            "change_pct": s.get("change_pct"), "close": s.get("close"),
            "score": ((s.get("chart10_opt") or {}).get("score") if s.get("chart10_opt")
                      else (s.get("chart10") or {}).get("score")),
            "reasons": [], "date": None, "net": net,
        }
        if net > 0:
            row["reasons"] = _uniq([t for _w, t, _d in sorted(bear, key=lambda x: -x[0])])[:3]
            row["date"] = next((d for _w, _t, d in bear if d), None)
            warn.append(row)
        else:
            row["reasons"] = _uniq([t for _w, t, _d in sorted(bull, key=lambda x: -x[0])])[:3]
            row["date"] = next((d for _w, _t, d in bull if d), None)
            catch.append(row)

    def order(r: Dict[str, Any]) -> Tuple[int, str]:
        return (-abs(r["net"]), str(r.get("date") or ""))
    warn.sort(key=order)
    catch.sort(key=order)
    return {
        "scanned": scanned,
        "window": WINDOW_BARS,
        "warn_count": len(warn), "catch_count": len(catch),
        "warn": warn[:RADAR_SHOW], "catch": catch[:RADAR_SHOW],
        "warn_total": len(warn), "catch_total": len(catch),
        "signals": signals,
    }


# --------------------------------------------------------------------------------------
# ⑤ 일자별 추세전환 점수 추이 (최근 HIST_DAYS 거래일)
# --------------------------------------------------------------------------------------

def _axis_dates(stocks: Sequence[Dict[str, Any]], need: int = HIST_DAYS) -> List[str]:
    """국내 유니버스 일봉에서 뽑은 거래일 축(최근 need일) — 차트의 가로축."""
    from collections import Counter
    cnt: Counter = Counter()
    for s in stocks:
        if s.get("market") != "KR" or (s.get("asset_type") or "STOCK") != "STOCK":
            continue
        ts = (s.get("candles") or {}).get("time") or []
        if len(ts) < 60:
            continue
        for t in ts:
            d = _kst_day(t)
            if d:
                cnt[d] += 1
    days = sorted(d for d, n in cnt.items() if n >= 30)
    return days[-need:]


def _yahoo_close_series(symbol: str, rng: str = "3mo") -> Optional[List[Tuple[str, float]]]:
    """야후 일봉 (UTC 날짜, 종가) 목록 — 과거 해외 선행 신호 복원용. 실패 시 None."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(symbol)}?range={rng}&interval=1d&includePrePost=false")
    data = _http_json(url, retries=1)
    res = ((data or {}).get("chart") or {}).get("result") or []
    if not res:
        return None
    r = res[0]
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    closes = q.get("close") or []
    rows: List[Tuple[str, float]] = []
    for i, t in enumerate(ts):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        try:
            d = dt.datetime.fromtimestamp(int(t), dt.timezone.utc).date().isoformat()
        except (TypeError, ValueError, OSError):
            continue
        rows.append((d, float(c)))
    rows.sort(key=lambda x: x[0])
    return rows or None


def _last_before(rows: Sequence[Tuple[str, float]], day: str) -> Optional[int]:
    """해당 날짜 **이전**의 마지막 봉 인덱스(한국장 마감 전에 끝난 미국 세션)."""
    best = None
    for i, (d, _c) in enumerate(rows):
        if d < day:
            best = i
        else:
            break
    return best


def _hist_lead_levels(days: Sequence[str], rng: str = "3mo") -> Dict[str, Dict[str, Any]]:
    """과거 각 거래일의 ① 해외 선행 등급 — 그날 한국장이 서 있던 시점에 끝나 있던 미국 세션 종가로 다시 계산.

    rng 는 야후 일봉 범위 — 추이(20거래일)는 '3mo', 과거 경고 백테스트(250거래일)는 '1y' 를 쓴다.
    """
    rows: Dict[str, Optional[List[Tuple[str, float]]]] = {}
    for spec in OVERSEAS:
        rows[spec["key"]] = _yahoo_close_series(spec["symbol"], rng)
    rows["USDKRW"] = _yahoo_close_series("KRW=X", rng)
    out: Dict[str, Dict[str, Any]] = {}
    for d in days:
        parts: Dict[str, int] = {}
        vals: Dict[str, Any] = {}
        for key in ("ES_F", "NQ_F", "VIX", "USDKRW"):
            ser = rows.get(key)
            if not ser:
                continue
            i = _last_before(ser, d)
            if i is None:
                continue
            close = ser[i][1]
            prev = ser[i - 1][1] if i > 0 else None
            pct = ((close / prev - 1) * 100.0) if prev else None
            if key == "ES_F" and pct is not None:
                lv = 0 if pct >= 0.5 else (2 if pct <= -1.0 else (1 if pct <= -0.4 else 0))
            elif key == "NQ_F" and pct is not None:
                lv = 0 if pct >= 0.5 else (2 if pct <= -1.5 else (1 if pct <= -0.8 else 0))
            elif key == "VIX":
                lv = 2 if close >= 28 else (1 if close >= 22 else 0)
            elif key == "USDKRW" and pct is not None:
                lv = 2 if pct >= 1.0 else (1 if pct >= 0.4 else 0)
            else:
                continue
            parts[key] = lv
            vals[key] = round(close, 2)
            if pct is not None:
                vals[key + "_pct"] = round(pct, 2)
        if parts:
            out[d] = {"level": max(parts.values()), "parts": parts, "vals": vals}
    return out


def _hist_supply_levels(supply: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """수급 history(일자별 표)에서 그날의 ② 수급 변곡 등급을 다시 계산."""
    rows = list((supply or {}).get("history") or [])

    def _iso(d: Any) -> str:
        s = str(d or "")
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else s

    rows.sort(key=lambda x: _iso(x.get("date")))
    out: Dict[str, int] = {}
    prev_spot: Optional[float] = None
    for r in rows:
        f_spot = (r.get("kospi") or {}).get("foreign")
        f_fut = (r.get("futures") or {}).get("foreign")
        prog = None
        try:
            a = (r.get("program_kospi") or {}).get("total")
            b = (r.get("program_kosdaq") or {}).get("total")
            if isinstance(a, (int, float)) or isinstance(b, (int, float)):
                prog = (a or 0.0) + (b or 0.0)
        except (TypeError, ValueError):
            prog = None
        lv = 0
        if isinstance(f_spot, (int, float)):
            lv = 2 if f_spot <= -5000 else (1 if f_spot <= -1500 else 0)
            if isinstance(prev_spot, (int, float)) and prev_spot > 0 > f_spot:
                lv = max(lv, 1)
        if isinstance(f_fut, (int, float)):
            lv = max(lv, 2 if f_fut <= -5000 else (1 if f_fut <= -1500 else 0))
        if prog is not None:
            lv = max(lv, 2 if prog <= -5000 else (1 if prog <= -2000 else 0))
        out[_iso(r.get("date"))] = lv
        prev_spot = f_spot if isinstance(f_spot, (int, float)) else None
    return out


def _hist_score(parts: Dict[str, Optional[int]]) -> Tuple[Optional[int], Optional[int]]:
    """신호 등급 → 종합 점수(100=안정 ~ 0=경고)·등급. 데이터가 없는 신호는 빼고 비중을 다시 나눈다."""
    present = {k: int(v) for k, v in parts.items() if isinstance(v, int) and k in HIST_WEIGHTS}
    if not present:
        return None, None
    tw = sum(HIST_WEIGHTS[k] for k in present)
    risk = sum(HIST_WEIGHTS[k] * v for k, v in present.items()) / (2.0 * tw) * 100
    score = max(0, min(100, int(round(100 - risk))))   # 0=가장 나쁨 · 100=가장 좋음
    if sum(1 for v in present.values() if v == 2) >= 2 and score > 33:
        score = 33                                     # 신호 두 개 이상 경고 → 경고 구간으로 맞춘다
    level = 2 if score <= 33 else (1 if score <= 66 else 0)
    return score, level


def _history_summary(hist: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """어제 대비 증감·연속 일수·최근 흐름을 한 줄로."""
    if not hist:
        return {}
    cur = hist[-1]
    prev = hist[-2] if len(hist) > 1 else None
    delta = None
    if prev is not None and isinstance(cur.get("score"), (int, float)) \
            and isinstance(prev.get("score"), (int, float)):
        delta = int(cur["score"]) - int(prev["score"])
    streak = 1
    for h in reversed(hist[:-1]):
        if h.get("level") == cur.get("level"):
            streak += 1
        else:
            break
    bits: List[str] = []
    rest: List[str] = []
    if delta is not None:
        bits.append(f"어제 대비 {delta:+d}점")
    if prev is not None and cur.get("level") is not None and prev.get("level") is not None:
        d_lv = cur["level"] - prev["level"]          # level 2 = 경고(나쁨) — 오르면 악화
        if d_lv >= 2:
            rest.append(f"{prev.get('label')}에서 하루 만에 {cur.get('label')}로 급락")
        elif d_lv == 1:
            rest.append(f"{prev.get('label')}→{cur.get('label')} 한 단계 악화")
        elif d_lv == -1:
            rest.append(f"{prev.get('label')}→{cur.get('label')} 한 단계 개선")
        elif d_lv <= -2:
            rest.append(f"{prev.get('label')}에서 {cur.get('label')}로 빠르게 개선")
    if streak >= 2:
        rest.append(f"{cur.get('label')} {streak}일 연속")
    if not rest:
        rest.append(f"{cur.get('label')} 유지")
    bits.extend(rest)
    dist = {"안정": 0, "주의": 0, "경고": 0}
    for h in hist:
        if h.get("label") in dist:
            dist[h["label"]] += 1
    peak = max(hist, key=lambda h: (h.get("score") or 0))
    low = min(hist, key=lambda h: (h.get("score") or 0))
    return {
        "text": " · ".join(bits), "flow": " · ".join(rest),
        "delta": delta, "streak": streak,
        "level": cur.get("level"), "label": cur.get("label"),
        "from_label": (prev or {}).get("label"), "from_date": (prev or {}).get("date"),
        "dist": dist, "peak": {"date": peak.get("date"), "score": peak.get("score")},
        "low": {"date": low.get("date"), "score": low.get("score")},
        "days": len(hist),
    }


def _daily_scores(stocks: Sequence[Dict[str, Any]], days: Sequence[str],
                  supply: Optional[Dict[str, Any]], lead_rng: str = "1y") -> List[Dict[str, Any]]:
    """거래일 축 전체에 대해 그날 시점의 추세전환 점수(100=안정 ~ 0=경고)·등급을 확정 일봉으로 다시 계산한다.

    · ① 해외 선행 : 한국장이 열려 있던 시점에 끝나 있던 미국 세션 종가(ES·NQ·VIX·원/달러)
    · ② 수급 변곡 : supply.history 의 일자별 외국인 현물·선물·프로그램(있는 날만)
    · ③ 시장 체력 : 국내 유니버스 일자별 상승/하락 종목 수(ADR)
    · ④ 차트 레이더 : 그날까지 최근 1~3봉에 발생한 전환 신호 수 비율

    추이(최근 20거래일)와 과거 경고 백테스트(250거래일)가 같은 규칙을 쓰도록 한 곳에 모았다.
    """
    days = list(days)
    if not days:
        return []
    stat: Dict[str, Dict[str, int]] = {d: {"up": 0, "down": 0, "flat": 0,
                                           "warn": 0, "catch": 0, "scanned": 0} for d in days}
    for s in stocks:
        ser = _stock_series(s)
        if not ser:
            continue
        idx_of = {d: i for i, d in enumerate(ser["dates"]) if d}
        is_kr = (s.get("market") == "KR" and (s.get("asset_type") or "STOCK") == "STOCK")
        cl = ser["closes"]
        vo = ser["vols"]
        for d in days:
            i = idx_of.get(d)
            if i is None or i < 40 or i >= len(cl):
                continue
            chg = ((cl[i] / cl[i - 1] - 1) * 100.0) if (i >= 1 and cl[i - 1]) else None
            if is_kr and chg is not None:
                stat[d]["up" if chg > 0 else ("down" if chg < 0 else "flat")] += 1
            base = vo[max(0, i - 20):i]
            avg = (sum(base) / len(base)) if base else 0.0
            vr = (vo[i] / avg) if avg else None
            bear, bull = _signals_at(ser, i, chg, vr)
            net = sum(w for w, _t, _dd in bear) - sum(w for w, _t, _dd in bull)
            stat[d]["scanned"] += 1
            if net > 0:
                stat[d]["warn"] += 1
            elif net < 0 and not (isinstance(chg, (int, float)) and chg <= -7.0):
                stat[d]["catch"] += 1

    leads = _hist_lead_levels(days, rng=lead_rng)
    sups = _hist_supply_levels(supply)
    out: List[Dict[str, Any]] = []
    for d in days:
        st = stat[d]
        adr = (st["up"] / st["down"]) if st["down"] else (99.0 if st["up"] else 1.0)
        breadth_lv = 2 if adr <= 0.30 else (1 if adr <= 0.60 else 0)
        ratio = (st["warn"] / st["scanned"]) if st["scanned"] else 0.0
        if st["warn"] == 0 and st["catch"] == 0:
            radar_lv = 0
        elif ratio >= 0.30 and st["warn"] >= st["catch"] * 0.7:
            radar_lv = 2
        elif ratio >= 0.15:
            radar_lv = 1
        else:
            radar_lv = 0
        lead = leads.get(d) or {}
        parts = {"leading": lead.get("level"), "supply": sups.get(d),
                 "breadth": breadth_lv, "radar": radar_lv}
        score, level = _hist_score(parts)
        if score is None:
            continue
        out.append({
            "date": d, "score": score, "level": level, "label": LEVEL_LABEL[level],
            "parts": parts, "supply_used": isinstance(parts["supply"], int),
            "up": st["up"], "down": st["down"], "adr": round(adr, 3),
            "warn": st["warn"], "catch": st["catch"], "scanned": st["scanned"],
            "lead": lead.get("vals") or {}, "source": "calc",
        })
    return out


def build_history(stocks: Sequence[Dict[str, Any]], overall: Dict[str, Any],
                  supply: Optional[Dict[str, Any]],
                  recorded: Optional[Dict[str, Dict[str, Any]]] = None,
                  rows_all: Optional[Sequence[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """최근 거래일별 추세전환 점수(100=안정 ~ 0=경고)·등급 — 확정 일봉으로 다시 계산한 복원값.

    rows_all(백테스트용 250거래일 시계열)을 넘기면 그중 최근 구간만 잘라 써서 다시 계산하지 않는다.
    """
    days = _axis_dates(stocks, HIST_DAYS + 2)
    if not days:
        return []
    want = set(days)
    rows = [r for r in (rows_all if rows_all is not None else _daily_scores(stocks, days, supply, "3mo"))
            if str(r.get("date")) in want]
    hist: List[Dict[str, Any]] = rows[-HIST_DAYS:]
    if not hist:
        return []

    # 오늘(또는 마지막 거래일)은 화면 맨 위 경보 카드와 같은 '실시간' 점수로 맞춘다.
    now = dt.datetime.now(KST)
    today = now.date().isoformat()
    live = {
        "date": today, "score": overall.get("score"), "level": overall.get("level"),
        "label": overall.get("label"), "parts": dict(overall.get("levels") or {}),
        "supply_used": True,
        "news_used": isinstance((overall.get("levels") or {}).get("news"), int),
        "source": "live", "today": True,
    }
    if hist[-1]["date"] == today:
        hist[-1] = live
    elif now.weekday() < 5:
        hist.append(live)
    else:
        live["date"] = hist[-1]["date"]
        live["stale_day"] = True
        hist[-1] = live

    # 앞서 실제로 기록해 둔 확정 점수가 있으면 그날은 그 값을 그대로 쓴다.
    for h in hist[:-1]:
        rec = (recorded or {}).get(h["date"])
        if rec and isinstance(rec.get("score"), (int, float)):
            _rs = int(rec["score"])
            _rl = 2 if _rs <= 33 else (1 if _rs <= 66 else 0)   # 기록된 등급도 점수 구간에서 다시 정한다
            h.update({"score": _rs, "level": _rl,
                      "label": LEVEL_LABEL[_rl], "source": "recorded"})
            if isinstance(rec.get("parts"), dict) and rec["parts"]:
                h["parts"] = rec["parts"]
    return hist[-HIST_DAYS:]


def load_recorded_history(path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    p = path or HISTORY_FILE
    try:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    old_scale = doc.get("score_scale") != SCORE_SCALE     # 예전 파일은 위험 점수(100=최악)로 기록돼 있다
    for it in (doc.get("items") or []):
        d = str(it.get("date") or "")
        if not d:
            continue
        if old_scale and isinstance(it.get("score"), (int, float)):
            it = dict(it, score=_to_good_score(it["score"]))
        out[d] = it
    return out


def recorded_from_block(block: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """직전 market_data.json 의 trend_reversal.history 에서 그날의 실제 점수를 가져온다.

    GitHub Actions 처럼 data/reversal_history.json 을 커밋하지 못하는 환경에서도
    앞서 계산한 확정 점수가 market_data.json 을 타고 다음 실행으로 이어진다.
    """
    out: Dict[str, Dict[str, Any]] = {}
    old_scale = (block or {}).get("score_scale") != SCORE_SCALE
    for h in ((block or {}).get("history") or []):
        d = str(h.get("date") or "")
        if d and isinstance(h.get("score"), (int, float)):
            out[d] = {"date": d,
                      "score": _to_good_score(h["score"]) if old_scale else h["score"],
                      "level": h.get("level"),
                      "label": h.get("label"), "parts": h.get("parts")}
    return out


def record_history(blk: Dict[str, Any], path: Optional[str] = None) -> Optional[str]:
    """오늘의 실제 점수를 data/reversal_history.json 에 누적한다(같은 날짜는 최신 값으로 덮어씀).

    장 마감(15:40 KST) 뒤 실행이면 final=true 로 표시해 확정값으로 보존한다.
    """
    hist = blk.get("history") or []
    if not hist:
        return None
    cur = hist[-1]
    if not isinstance(cur.get("score"), (int, float)):
        return None
    if cur.get("stale_day"):
        # 주말·휴장일 갱신 — 마지막 거래일의 확정 점수를 주말 시점 점수로 덮어쓰지 않는다.
        return None
    p = path or HISTORY_FILE
    now = dt.datetime.now(KST)
    final = now.weekday() < 5 and (now.hour * 60 + now.minute) >= 15 * 60 + 40
    doc: Dict[str, Any] = {"updated": now.isoformat(timespec="seconds"),
                          "score_scale": SCORE_SCALE, "items": []}
    try:
        with open(p, encoding="utf-8") as f:
            old = json.load(f)
        if isinstance(old, dict) and isinstance(old.get("items"), list):
            doc = old
            doc["updated"] = now.isoformat(timespec="seconds")
    except (OSError, json.JSONDecodeError):
        pass
    items = [x for x in (doc.get("items") or []) if str(x.get("date")) != str(cur["date"])]
    doc["score_scale"] = SCORE_SCALE
    items.append({
        "date": cur["date"], "score": int(cur["score"]), "level": cur.get("level"),
        "label": cur.get("label"), "parts": cur.get("parts") or {},
        "recorded_at": now.isoformat(timespec="seconds"), "final": bool(final),
    })
    items.sort(key=lambda x: str(x.get("date")))
    doc["items"] = items[-90:]
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    except OSError:
        return None
    return p


# --------------------------------------------------------------------------------------
# ⑧ 오늘 장중 수급·점수 타임라인 — 08:30~16:00 스냅샷 누적
# --------------------------------------------------------------------------------------

def _bizdate_iso(v: Any) -> Optional[str]:
    """20261204 / 2026-12-04 / 2026-12-04T00:00:00Z → '2026-12-04'."""
    s = str(v or "").strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    return None


def _intraday_slot(day: Optional[str], now: dt.datetime) -> Optional[str]:
    """이번 수집을 타임라인의 어느 시각 칸(HH:MM)에 넣을지 — 장 시작 09:00, 마감 뒤는 16:00.

    · 그 거래일 당일에 도는 갱신이면 지금 시각(09:00~16:00 사이로 자름)
    · 다음 날·주말에 도는 갱신이면 그 거래일의 마감 스냅샷(16:00)을 갱신
    """
    if not day:
        return None
    today = now.date().isoformat()
    if today < day:
        return None
    if today > day:
        mins = INTRADAY_CLOSE_MIN
    else:
        mins = max(INTRADAY_START_MIN, min(INTRADAY_CLOSE_MIN, now.hour * 60 + now.minute))
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _num0(v: Any, digits: int = 0) -> Optional[float]:
    return round(float(v), digits) if isinstance(v, (int, float)) else None


def build_intraday_timeline(prev: Optional[Dict[str, Any]], grade: Dict[str, Any],
                            supply: Optional[Dict[str, Any]], breadth: Optional[Dict[str, Any]],
                            now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """오늘(같은 bizdate) 장중 스냅샷을 시간대별로 이어 붙인다.

    GitHub Actions 는 data/market_data.json 만 커밋하므로, 직전 파일의 같은 날짜 타임라인을
    읽어 새 시각 포인트를 덧붙여 보존한다(같은 시각대는 최신 값으로 덮어씀, 날짜가 바뀌면 초기화).
    """
    now = now or dt.datetime.now(KST)
    day = _bizdate_iso((supply or {}).get("asof")) or now.date().isoformat()
    slot = _intraday_slot(day, now)
    old = (prev or {}).get("intraday_timeline") or {}
    old_scale = (prev or {}).get("score_scale") != SCORE_SCALE   # 예전 파일은 위험 점수(100=최악)
    points: List[Dict[str, Any]] = []
    if str(old.get("date") or "") == day:
        for p in (old.get("points") or []):
            if not isinstance(p, dict):
                continue
            t = str(p.get("time") or "")
            if len(t) != 5 or t[2] != ":" or not isinstance(p.get("score"), (int, float)):
                continue
            _sc = _to_good_score(p["score"]) if old_scale else int(round(p["score"]))
            # 가중치·기준이 바뀌어도 저장된 점수와 등급이 어긋나지 않게, 등급은 점수 구간에서 다시 정한다.
            _lv = 2 if _sc <= 33 else (1 if _sc <= 66 else 0)
            points.append({
                "time": t,
                "score": _sc,
                "level": _lv,
                "label": LEVEL_LABEL[_lv],
                "foreign_spot": _num0(p.get("foreign_spot")),
                "foreign_futures": _num0(p.get("foreign_futures")),
                "program_non_arb": _num0(p.get("program_non_arb")),
                "adr": _num0(p.get("adr"), 2),
                "collected_at": p.get("collected_at"),
            })

    score = grade.get("score")
    if slot and isinstance(score, (int, float)):
        items = {str(x.get("key")): x for x in ((supply or {}).get("items") or []) if isinstance(x, dict)}
        ps = (supply or {}).get("program_split") or {}
        point = {
            "time": slot, "score": int(round(score)), "level": grade.get("level"),
            "label": grade.get("label"),
            "foreign_spot": _num0((items.get("foreign_spot") or {}).get("value")),
            "foreign_futures": _num0((items.get("foreign_futures") or {}).get("value")),
            "program_non_arb": _num0(ps.get("non_arb")),
            "adr": _num0((breadth or {}).get("adr"), 2),
            "collected_at": now.isoformat(timespec="seconds"),
        }
        points = [p for p in points if p["time"] != slot] + [point]
    points.sort(key=lambda p: p["time"])
    points = points[-INTRADAY_MAX_POINTS:]

    first = points[0] if points else None
    last = points[-1] if points else None
    delta = None
    if first and last and len(points) >= 2:
        delta = int(last["score"]) - int(first["score"])
    wd = "?"
    try:
        wd = "월화수목금토일"[dt.date.fromisoformat(day).weekday()]
    except (ValueError, TypeError):
        pass
    return {
        "date": day, "weekday": wd, "updated_at": now.isoformat(timespec="seconds"),
        "slot": slot, "count": len(points), "points": points,
        "first": first, "last": last, "delta": delta,
        "window": {"start": "09:00", "end": "16:00"},
        "cadence": "평일 장중 30분~1시간 갱신마다 한 칸",
        "note": ("평일 장중 갱신 때마다 그 시각의 종합 점수(100=안정·좋음 ~ 0=경고·나쁨)·외국인 현물·비차익·ADR 을 "
                 "한 칸씩 쌓습니다. 날짜가 바뀌면 새로 시작하고, 같은 시각에 다시 돌면 그 칸만 최신 값으로 바뀝니다."),
    }


# --------------------------------------------------------------------------------------
# ⑩ 외국인 고점 매도 전환(설거지·차익실현) 4대 전조
# --------------------------------------------------------------------------------------

def _mfi_bear_div(s: Dict[str, Any]) -> Optional[bool]:
    """그 종목 최근 봉에서 MFI 약세 다이버전스(가격 고점↑·자금 흐름↓)가 생겼는지 — _signals_at 과 같은 규칙."""
    c = s.get("candles") or {}
    cl = [float(x) for x in (c.get("close") or [])]
    hi = [float(x) for x in (c.get("high") or [])]
    lo = [float(x) for x in (c.get("low") or [])]
    vo = [float(x or 0) for x in (c.get("volume") or [])]
    if len(cl) < 60 or len(hi) != len(cl) or len(lo) != len(cl) or len(vo) != len(cl):
        return None
    mfi = _mfi(hi, lo, cl, vo, 14)
    idx = len(cl) - 1
    tail = [x for x in mfi[max(0, idx - 5):idx + 1] if x is not None]
    prev_tail = [x for x in mfi[max(0, idx - 15):max(0, idx - 5)] if x is not None]
    if not tail or not prev_tail:
        return False
    p_now = max(cl[max(0, idx - 5):idx + 1])
    p_prev = max(cl[max(0, idx - 15):max(0, idx - 5)] or cl[:1])
    return bool(p_now > p_prev and max(tail) < max(prev_tail) - 2.0)


def build_foreign_trap(leading: Dict[str, Any], sup: Dict[str, Any], breadth: Dict[str, Any],
                       indices: Optional[Sequence[Dict[str, Any]]],
                       stocks: Sequence[Dict[str, Any]],
                       intraday: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """외국인이 '올려놓고 갑자기 매도'하는 고점 매도 전환의 전조 4가지를 각각 O/X 로 판정한다.

    ① 지수 vs 선물·비차익 꺾임  ② 주가 vs MFI 약세 괴리  ③ 원/달러 환율 역행  ④ 지수 vs ADR 괴리
    전조는 '가능성' 신호다 — 실제 매도 전환은 수급 숫자로 확인해야 한다.
    """
    idx = (next((x for x in (indices or []) if x.get("key") == "KOSPI"), None)
           or next((x for x in (indices or []) if x.get("symbol") == "^KS11"), None) or {})
    candles = idx.get("candles") or {}
    closes = [float(x) for x in (candles.get("close") or []) if isinstance(x, (int, float))]
    index_pct = idx.get("change_pct")
    close = idx.get("close") or (closes[-1] if closes else None)
    high20 = max(closes[-20:]) if len(closes) >= 5 else None
    near_high = bool(close and high20 and close >= high20 * 0.98)
    idx_up = bool((isinstance(index_pct, (int, float)) and index_pct > 0.2) or near_high)

    items: Dict[str, Any] = {str(x.get("key")): x for x in (sup.get("items") or [])}
    f_spot = (items.get("foreign_spot") or {}).get("value")
    f_fut = (items.get("foreign_futures") or {}).get("value")
    ps = sup.get("program_split") or {}
    non_arb = ps.get("non_arb")

    # 타임라인 직전 포인트 — 비차익·선물이 직전 시각보다 줄었는지
    pts = ((intraday or {}).get("points") or [])
    prev_pt = pts[-2] if len(pts) >= 2 else None
    drop_vs_prev = False
    if prev_pt:
        pn = prev_pt.get("program_non_arb")
        pf = prev_pt.get("foreign_futures")
        drop_vs_prev = bool((isinstance(pn, (int, float)) and isinstance(non_arb, (int, float)) and non_arb < pn)
                            or (isinstance(pf, (int, float)) and isinstance(f_fut, (int, float)) and f_fut < pf))

    flow_down = bool((isinstance(f_fut, (int, float)) and f_fut < 0)
                     or (isinstance(non_arb, (int, float)) and non_arb < 0) or drop_vs_prev)
    c1 = bool(idx_up and flow_down)

    # ② MFI 약세 괴리 — 국내 종목 비율 + 시총 상위 10종목
    n_div = n_scan = 0
    big: List[Tuple[float, str, bool]] = []
    for s in stocks:
        if s.get("market") != "KR" or (s.get("asset_type") or "STOCK") != "STOCK":
            continue
        div = _mfi_bear_div(s)
        if div is None:
            continue
        n_scan += 1
        n_div += int(div)
        cap = s.get("market_cap")
        if isinstance(cap, (int, float)):
            big.append((float(cap), str(s.get("name") or ""), div))
    div_ratio = round(100.0 * n_div / n_scan, 1) if n_scan else None
    big.sort(key=lambda x: -x[0])
    big_top = big[:10]
    big_div = sum(1 for _c, _n, d in big_top if d)
    big_names = [nm for _c, nm, d in big_top if d][:3]
    c2 = bool((div_ratio is not None and div_ratio >= 10.0) or big_div >= 2)

    # ③ 원/달러 환율 역행(원화 약세·변동성 확대)
    fx = leading.get("fx") or {}
    fx_val = fx.get("value")
    fx_chg = fx.get("change_pct")
    spark = [float(x) for x in (fx.get("spark") or []) if isinstance(x, (int, float))]
    fx_5d = round((spark[-1] / spark[-6] - 1) * 100.0, 2) if len(spark) >= 6 and spark[-6] else None
    c3 = bool((isinstance(fx_chg, (int, float)) and (fx_chg >= 0.4 or abs(fx_chg) >= 0.8))
              or (isinstance(fx_5d, (int, float)) and fx_5d >= 1.0))

    # ④ 지수는 버티는데 ADR(상승÷하락)이 1 아래 — 지수 착시
    adr = breadth.get("adr")
    c4 = bool((isinstance(index_pct, (int, float)) and index_pct >= -0.3)
              and isinstance(adr, (int, float)) and adr < 1.0)

    def _p(v: Any) -> str:
        return "—" if not isinstance(v, (int, float)) else f"{v:+.2f}%"

    fx_txt = f"{fx_val:,.2f}원" if isinstance(fx_val, (int, float)) else "—"
    adr_txt = f"{adr:.2f}" if isinstance(adr, (int, float)) else "—"

    rows = [
        {"key": "flow_break", "n": 1, "title": "지수 vs 선물·비차익 꺾임", "hit": c1,
         "value": (f"코스피 {_p(index_pct)}" + (" · 최근 20일 고점 -2% 이내" if near_high else "") +
                   f" · 선물 {_contract(f_fut)} · 비차익 {_eok(non_arb)}"
                   + (" · 직전 시각보다 감소" if drop_vs_prev else "")),
         "why": "지수는 고점 부근·상승인데 선물이나 비차익이 먼저 팔자로 돌아서면, 현물을 팔기 전에 보험을 드는 '고점 매도 준비' 움직임입니다."},
        {"key": "mfi_div", "n": 2, "title": "주가 vs 자금흐름(MFI) 약세 괴리", "hit": c2,
         "value": (f"MFI 약세 괴리 {n_div}/{n_scan}종목" + (f"({div_ratio}%)" if div_ratio is not None else "") +
                   f" · 시총 상위 10종목 {big_div}곳"),
         "why": "가격은 고점을 높이는데 자금흐름지수(MFI)는 오히려 낮아지는 종목이 늘면, 큰손이 조용히 물량을 넘기는 중이라는 뜻입니다."
                + (f" 지금은 {', '.join(big_names)} 등입니다." if big_names else "")},
        {"key": "fx", "n": 3, "title": "원/달러 환율 역행(원화 약세)", "hit": c3,
         "value": (f"원/달러 {fx_txt} ({_p(fx_chg)})" + (f" · 5일 {_p(fx_5d)}" if fx_5d is not None else "")),
         "why": "원화가 약해지면 외국인 입장에서 환차손 위험이 커져, 주가가 높을 때부터 미리 팔아 둘 유인이 생깁니다."},
        {"key": "adr_gap", "n": 4, "title": "지수 상승 vs ADR 하락 괴리", "hit": c4,
         "value": (f"코스피 {_p(index_pct)} vs ADR {adr_txt}"),
         "why": "지수는 대형주 몇 개로 버티는데 오르는 종목 수가 줄면(ADR<1), 지수만 보고 있는 사이 속은 이미 팔리고 있는 겁니다."},
    ]
    count = sum(1 for r in rows if r["hit"])
    level = 2 if count >= 3 else (1 if count >= 1 else 0)
    headline = {
        0: "고점 매도 전환 전조 없음 — 지수와 수급이 같은 방향",
        1: "전조 1개 — 아직은 지켜볼 단계",
        2: "전조 2개 — 고점 매도 준비 신호가 보입니다",
        3: "전조 3개 — 외국인 고점 매도 가능성 높음",
        4: "전조 4개 모두 — 올라도 따라가지 말아야 할 자리",
    }[count]
    return {
        "count": count, "total": 4, "level": level, "label": LEVEL_LABEL[level],
        "headline": headline, "items": rows, "asof": idx.get("asof"),
        "index_pct": index_pct, "adr": adr, "foreign_spot": f_spot,
        "note": ("4가지 전조는 '지수가 높은 자리에서 외국인이 먼저 발을 빼는 모양'을 잡는 참고 신호입니다. "
                 "전조가 켜져도 실제 매도가 시작됐다는 뜻은 아니며, ② 수급 변곡의 외국인 현물·비차익 숫자로 확인해야 합니다."),
    }


# --------------------------------------------------------------------------------------
# ⑨ 과거 '경고' 신호 백테스트 — 경고 뒤 코스피는 실제로 어떻게 됐나
# --------------------------------------------------------------------------------------

def _index_close_series(indices: Optional[Sequence[Dict[str, Any]]],
                        key: str = "KOSPI") -> Tuple[str, List[Tuple[str, float]]]:
    it = (next((x for x in (indices or []) if x.get("key") == key), None)
          or next((x for x in (indices or []) if x.get("symbol") == "^KS11"), None) or {})
    c = it.get("candles") or {}
    times = c.get("time") or []
    closes = c.get("close") or []
    rows: List[Tuple[str, float]] = []
    for i, t in enumerate(times):
        d = _kst_day(t)
        v = closes[i] if i < len(closes) else None
        if d and isinstance(v, (int, float)):
            rows.append((d, float(v)))
    rows.sort(key=lambda x: x[0])
    return (it.get("name") or "코스피"), rows


def _agg(vals: Sequence[float]) -> Dict[str, Any]:
    n = len(vals)
    if not n:
        return {"n": 0, "hit": None, "avg": None}
    return {"n": n,
            "hit": round(100.0 * sum(1 for v in vals if v < 0) / n, 1),
            "avg": round(sum(vals) / n, 2)}


def _bt_verdict(h5: Dict[str, Any], b5: Dict[str, Any], mdd_avg: Optional[float],
                shock: Optional[float], base_shock: Optional[float]) -> Dict[str, Any]:
    if not h5.get("n") or not b5.get("n"):
        return {"tag": "na", "label": "사례 부족",
                "line": "검증에 쓸 만큼의 과거 경고 사례가 아직 쌓이지 않았습니다."}
    gap = round(float(h5["hit"]) - float(b5["hit"]), 1)
    mdd_txt = (f" 10거래일 안에 평균 {mdd_avg:.1f}%의 낙폭 구간이 있었고" if isinstance(mdd_avg, (int, float)) else "")
    shock_txt = (f", -3% 이상 조정을 겪은 비율은 {shock:.0f}%(아무 날 {base_shock:.0f}%)"
                 if isinstance(shock, (int, float)) and isinstance(base_shock, (int, float)) else "")
    if gap >= 8:
        return {"tag": "good", "label": "하락 예고로 유효", "gap": gap,
                "line": (f"경고 뒤 5거래일 하락 적중률이 {h5['hit']:.0f}%로, 아무 날이나 골랐을 때"
                         f"({b5['hit']:.0f}%)보다 {gap:.0f}%p 높았습니다.{mdd_txt}{shock_txt}.")}
    if gap <= -8:
        return {"tag": "weak", "label": "변동성 경고에 가까움", "gap": gap,
                "line": (f"경고 뒤 5거래일 하락 적중률이 {h5['hit']:.0f}%로 아무 날({b5['hit']:.0f}%)보다 "
                         f"{abs(gap):.0f}%p 낮았습니다 — 이 기간 경고는 '하락 예고'보다 급등락이 커지는 "
                         f"'변동성 경고'에 가깝게 작동했습니다.{mdd_txt}{shock_txt}.")}
    return {"tag": "similar", "label": "평소와 비슷", "gap": gap,
            "line": (f"경고 뒤 5거래일 하락 적중률이 {h5['hit']:.0f}%로 아무 날({b5['hit']:.0f}%)과 "
                     f"비슷했습니다 — 방향보다 위험 관리(손절·비중)에 쓰는 신호로 보는 게 맞습니다.{mdd_txt}{shock_txt}.")}


def build_backtest(rows: Sequence[Dict[str, Any]], indices: Optional[Sequence[Dict[str, Any]]],
                   now: Optional[dt.datetime] = None,
                   live: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """과거 '경고(33점 이하)' 사례 뒤 코스피의 +5·+10거래일 수익률과 10일 내 최대 낙폭을 집계한다.

    · 사례: 경고 등급에 새로 들어섰거나 머문 날 중 직전 사례와 5거래일 이상 떨어진 날(디바운싱)
    · 지평: 경고일 종가 → +5/+10거래일 종가. MDD: 10거래일 안 최저 종가 기준
    · 기준선: 같은 기간 모든 거래일을 똑같이 계산한 '아무 날' 확률(신호의 가치 비교용)
    """
    now = now or dt.datetime.now(KST)
    name, krows = _index_close_series(indices, "KOSPI")
    rows = [r for r in (rows or []) if isinstance(r.get("score"), (int, float))]
    if not krows or not rows:
        return {"available": False,
                "note": "코스피 일봉이나 과거 점수 시계열이 없어 과거 경고 검증을 만들지 못했습니다."}
    kdays = [d for d, _c in krows]
    kclose = dict(krows)
    ki = {d: i for i, d in enumerate(kdays)}
    span = max(BT_HORIZONS)

    def _fwd(day: str) -> Tuple[Dict[int, float], Optional[float]]:
        i = ki.get(day)
        if i is None:
            return {}, None
        c0 = kclose[day]
        fwd: Dict[int, float] = {}
        for h in BT_HORIZONS:
            if i + h < len(kdays) and c0:
                fwd[h] = round((kclose[kdays[i + h]] / c0 - 1) * 100.0, 2)
        mdd = None
        if i + span < len(kdays) and c0:
            lo = min(kclose[d] for d in kdays[i + 1:i + span + 1])
            mdd = round((lo / c0 - 1) * 100.0, 2)
        return fwd, mdd

    # 사례 추출 — 연속 중복 경보는 5거래일 간격으로만 센다
    cases: List[Dict[str, Any]] = []
    last_i = -BT_DEBOUNCE - 1
    for i, r in enumerate(rows):
        if int(r.get("level") or 0) < 2 and float(r["score"]) > BT_THRESHOLD:
            continue
        if i - last_i < BT_DEBOUNCE:
            continue
        if r["date"] not in ki:
            continue
        fwd, mdd = _fwd(str(r["date"]))
        score, level, label = int(r["score"]), int(r.get("level") or 0), (r.get("label") or "경고")
        # 오늘 사례는 맨 위 경보와 같은 실시간 점수로 맞춘다(과거 복원값과 따로 보이지 않게).
        if live and live.get("date") == r["date"] and isinstance(live.get("score"), (int, float)):
            score, level, label = int(live["score"]), int(live.get("level") or 0), live.get("label") or label
        cases.append({
            "date": r["date"], "score": score, "label": label,
            "close": round(kclose[r["date"]], 2),
            "f5": fwd.get(5), "f10": fwd.get(10), "mdd": mdd,
            "shock": (isinstance(mdd, (int, float)) and mdd <= BT_SHOCK),
            "open": (5 not in fwd), "live": bool(live and live.get("date") == r["date"]),
        })
        last_i = i

    f5 = [c["f5"] for c in cases if isinstance(c.get("f5"), (int, float))]
    f10 = [c["f10"] for c in cases if isinstance(c.get("f10"), (int, float))]
    mdds = [c["mdd"] for c in cases if isinstance(c.get("mdd"), (int, float))]
    shock_n = sum(1 for c in cases if c.get("shock"))
    shock_rate = round(100.0 * shock_n / len(mdds), 1) if mdds else None

    # 기준선 — 같은 기간 모든 거래일의 +5/+10거래일 수익률과 10일 내 -3% 조정 비율
    lo_day, hi_day = rows[0]["date"], rows[-1]["date"]
    base5: List[float] = []
    base10: List[float] = []
    base_shock_n = base_shock_d = 0
    for d in kdays:
        if d < lo_day or d > hi_day:
            continue
        fwd, mdd = _fwd(d)
        if 5 in fwd:
            base5.append(fwd[5])
        if 10 in fwd:
            base10.append(fwd[10])
        if isinstance(mdd, (int, float)):
            base_shock_d += 1
            base_shock_n += int(mdd <= BT_SHOCK)
    b5, b10 = _agg(base5), _agg(base10)
    base_shock = round(100.0 * base_shock_n / base_shock_d, 1) if base_shock_d else None
    h5, h10 = _agg(f5), _agg(f10)
    mdd_avg = round(sum(mdds) / len(mdds), 2) if mdds else None
    mdd_worst = min(mdds) if mdds else None
    verdict = _bt_verdict(h5, b5, mdd_avg, shock_rate, base_shock)

    return {
        "available": True,
        "index": name, "symbol": "^KS11",
        "threshold": BT_THRESHOLD, "debounce": BT_DEBOUNCE, "horizons": list(BT_HORIZONS),
        "period": {"start": lo_day, "end": hi_day, "days": len(rows)},
        "cases": len(cases),
        "h5": h5, "h10": h10, "base5": b5, "base10": b10,
        "mdd_avg": mdd_avg, "mdd_worst": mdd_worst,
        "shock": {"cases": shock_n, "rate": shock_rate, "base": base_shock, "cut": BT_SHOCK},
        "recent": list(reversed(cases[-4:])),
        "verdict": verdict,
        "method": (f"{name} 일봉 {len(rows)}거래일({lo_day}~{hi_day})에서 경고({BT_THRESHOLD}점 이하) 사례 "
                   f"{len(cases)}건을 골라(연속 경보는 {BT_DEBOUNCE}거래일 간격으로 중복 제외), 경고일 종가 대비 "
                   "+5·+10거래일 종가 수익률과 10거래일 안 최저 종가(최대 낙폭)를 쟀습니다. '아무 날' 기준선은 같은 "
                   "기간 모든 거래일을 똑같이 계산한 값입니다."),
        "note": ("과거 점수는 그날까지의 확정 일봉으로 같은 규칙을 다시 적용한 복원값입니다. 과거 통계는 미래를 "
                 "보장하지 않으며, 경고가 하락을 '예고'했는지보다 경고 뒤 위험이 얼마나 컸는지를 보는 참고치입니다."),
        "generated_at": now.isoformat(timespec="seconds"),
    }


# --------------------------------------------------------------------------------------
# ⑥ 업종별 자금 이동 — 전면 투매 vs 업종 순환매
# --------------------------------------------------------------------------------------

def build_sector_flow(sectors: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    items = [x for x in ((sectors or {}).get("items") or [])
             if isinstance(x.get("change_pct"), (int, float)) and x.get("name")]
    if len(items) < 5:
        return {"available": False,
                "note": "업종별 등락 데이터를 받지 못해 자금 이동을 판정하지 못했습니다."}
    n = len(items)
    up = [x for x in items if x["change_pct"] > 0]
    dn = [x for x in items if x["change_pct"] < 0]
    flat = [x for x in items if x["change_pct"] == 0]
    total_w = sum(float(x.get("weight_pct") or 0) for x in items) or 1.0
    up_w = sum(float(x.get("weight_pct") or 0) for x in up)
    up_w_share = up_w / total_w * 100.0
    cap = sum(float(x.get("market_cap") or 0) for x in items)
    wavg = (sum(float(x["change_pct"]) * float(x.get("market_cap") or 0) for x in items) / cap
            if cap else sum(float(x["change_pct"]) for x in items) / n)
    up_ratio, down_ratio = len(up) / n, len(dn) / n

    if down_ratio >= 0.85 and up_w_share < 8:
        mode, title = "selloff", "전면 투매 — 피할 곳 없이 업종이 함께 하락"
    elif up_ratio >= 0.20 and down_ratio >= 0.10 and up_w_share >= 8:
        mode, title = "rotation", "업종 순환매 — 자금이 오르는 업종으로 이동"
    elif down_ratio >= 0.60:
        mode, title = "broad_down", "광범위한 하락 — 일부 업종만 버팀"
    elif up_ratio >= 0.60:
        mode, title = "rally", "업종 동반 상승 — 위험 선호 우위"
    else:
        mode, title = "mixed", "혼조 — 업종별로 엇갈림"

    srt = sorted(items, key=lambda x: (-x["change_pct"], -(x.get("weight_pct") or 0)))
    rev = sorted(items, key=lambda x: (x["change_pct"], -(x.get("weight_pct") or 0)))

    def row(x: Dict[str, Any]) -> Dict[str, Any]:
        chg = float(x["change_pct"])
        return {"name": x.get("name"), "change_pct": round(chg, 2),
                "weight_pct": round(float(x.get("weight_pct") or 0), 2),
                "rising": x.get("rising"), "falling": x.get("falling"),
                "tag": "강세" if chg > 0 else ("선방" if chg >= -0.5 else "약세")}

    strong = [row(x) for x in srt[:3]]
    weak = [row(x) for x in rev[:3]]
    up_names = ", ".join(str(x.get("name")) for x in srt[:max(1, len(up))]) if up else "없음"
    top2 = "·".join(str(x.get("name")) for x in srt[:2]) if srt else ""
    low2 = "·".join(str(x.get("name")) for x in rev[:2]) if rev else ""
    if mode == "selloff":
        line = (f"{n}개 업종 중 {len(up)}개만 올랐고 {len(dn)}개가 내렸습니다. 오른 곳은 "
                f"{up_names} 같은 초소형 업종(상승 업종 비중 {up_w_share:.1f}%)뿐이고, "
                f"시총 가중 평균 {wavg:+.2f}%로 주력 업종이 함께 밀렸습니다 — 자금이 업종 사이를 "
                "도는 순환매가 아니라 피할 곳 없이 대부분 업종이 같이 빠지는 전면 투매입니다.")
    elif mode == "rotation":
        line = (f"{n}개 업종 중 {len(up)}개({len(up) / n * 100:.1f}%)가 올랐고 {len(dn)}개가 내렸습니다. "
                f"다만 오른 업종의 시가총액 비중은 {up_w_share:.1f}%(시총 가중 평균 {wavg:+.2f}%)라 "
                f"{top2} 쪽으로 자금이 몰리고 {low2}에서는 빠져나갔습니다 — 지수가 약해도 돈이 "
                "도는 곳이 있는 업종 순환매입니다.")
    elif mode == "broad_down":
        line = (f"{n}개 업종 중 {len(dn)}개가 내렸고 {len(up)}개만 올랐습니다(상승 업종 비중 "
                f"{up_w_share:.1f}%). {top2}가 그나마 버텼지만 {low2}가 크게 밀려 — 순환매로 보기엔 "
                "하락이 넓은 편입니다.")
    elif mode == "rally":
        line = (f"{n}개 업종 중 {len(up)}개가 올랐고 {len(dn)}개만 내렸습니다. {top2}가 앞장서고 "
                f"시총 가중 평균 {wavg:+.2f}%로 업종이 함께 오르는 구간입니다.")
    else:
        line = (f"{n}개 업종 중 {len(up)}개 상승·{len(dn)}개 하락으로 엇갈렸습니다(상승 업종 비중 "
                f"{up_w_share:.1f}%). {top2}는 오르고 {low2}는 밀려 — 한 방향으로 쏠리지 않은 혼조입니다.")

    return {
        "available": True, "mode": mode, "title": title, "line": line,
        "total": n, "up": len(up), "down": len(dn), "flat": len(flat),
        "up_weight_pct": round(up_w_share, 1), "weighted_change": round(wavg, 2),
        "strong": strong, "weak": weak, "asof": (sectors or {}).get("asof"),
        "note": ("업종 등락률·시가총액 비중은 NAVER 증권 업종 분류 기준이고, "
                 "상승 업종 비중이 작은데 오른 업종만 보이면 순환매가 아니라 일시적 피난입니다."),
    }


# --------------------------------------------------------------------------------------
# ① 해외 선행 신호 등급
# --------------------------------------------------------------------------------------

def _grade_overseas(items: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by = {i["key"]: i for i in items}
    levels: Dict[str, int] = {}
    notes: Dict[str, str] = {}

    es = by.get("ES_F") or {}
    if es.get("available") and es.get("change_pct") is not None:
        p = es["change_pct"]
        lv = 2 if p <= -1.0 else (1 if p <= -0.4 else 0)
        if p >= 0.5:
            lv = 0
        levels["ES_F"] = lv
        notes["ES_F"] = ("미국 대형주 선물이 1% 넘게 밀려 개장 전 위험 회피" if lv == 2
                         else "선물이 소폭 약세" if lv == 1
                         else "선물은 보합·강세로 국내 하락을 이끌지 않음")

    nq = by.get("NQ_F") or {}
    if nq.get("available") and nq.get("change_pct") is not None:
        p = nq["change_pct"]
        lv = 2 if p <= -1.5 else (1 if p <= -0.8 else 0)
        if p >= 0.5:
            lv = 0
        levels["NQ_F"] = lv
        notes["NQ_F"] = ("기술주 선물 낙폭이 커 성장주·반도체에 직접 부담" if lv == 2
                         else "기술주 선물 완만한 약세" if lv == 1
                         else "기술주 선물은 안정적")

    vx = by.get("VIX") or {}
    if vx.get("available") and vx.get("value") is not None:
        v = vx["value"]
        p = vx.get("change_pct") or 0.0
        lv = 2 if v >= 28 else (1 if v >= 22 else 0)
        if p >= 15 and lv < 2:
            lv = max(lv, 1)
        levels["VIX"] = lv
        notes["VIX"] = ("공포 구간(28 이상)" if lv == 2 else
                        "변동성 경계 구간(22 이상)" if lv == 1 else
                        "변동성이 낮아 아직 패닉은 아님")

    return {"levels": levels, "notes": notes}


def _grade_fx(fx_item: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    if not fx_item or fx_item.get("change_pct") is None:
        return 0, "원/달러 환율 변동을 확인하지 못했습니다"
    p = fx_item["change_pct"]
    if p >= 1.0:
        return 2, f"원/달러 {p:+.2f}% 급등 — 외국인 자금 이탈 압력"
    if p >= 0.4:
        return 1, f"원/달러 {p:+.2f}% 상승 — 위험 회피 초기 신호"
    if p <= -0.4:
        return 0, f"원/달러 {p:+.2f}% 하락 — 원화 강세로 외국인 매수에 우호적"
    return 0, f"원/달러 {p:+.2f}% 보합"


# --------------------------------------------------------------------------------------
# ② 수급 변곡
# --------------------------------------------------------------------------------------

def _eok(v: Optional[float]) -> str:
    """억원 단위 값을 '1조 183억'처럼 읽기 쉽게."""
    if v is None:
        return "—"
    s = "-" if v < 0 else "+"
    a = abs(v)
    if a >= 10000:
        jo = int(a // 10000)
        rest = a - jo * 10000
        return f"{s}{jo}조" + (f" {rest:,.0f}억" if rest >= 1 else "")
    return f"{s}{a:,.0f}억"


def _contract(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:+,.0f}계약"


def pct_txt(v: Optional[float]) -> str:
    return "—" if not isinstance(v, (int, float)) else f"{v:+.2f}%"


def _mean(vals: Sequence[Optional[float]]) -> Optional[float]:
    v = [x for x in vals if isinstance(x, (int, float))]
    return sum(v) / len(v) if v else None


def _sign(v: Optional[float]) -> int:
    """순매수 +1 / 순매도 -1 / 0 은 방향 없음."""
    if not isinstance(v, (int, float)) or v == 0:
        return 0
    return 1 if v > 0 else -1


def _dir(tag: str, label: str, line: str) -> Dict[str, Any]:
    """패널이 말하는 '시장 방향성' 한 줄 — tag: up(상승 유지) / turn(전환 경계) / down(하락 우위)."""
    return {"tag": tag, "label": label, "line": line}


def _combo_insight(key: str, f_spot: Optional[float], f_fut: Optional[float]) -> str:
    """지금 조합이 왜 그런 뜻인지 — 오늘 실제 수치를 넣어 2~3문장으로 풀어 쓴다."""
    has = isinstance(f_spot, (int, float)) and isinstance(f_fut, (int, float))
    spot_amt = f"{abs(f_spot):,.0f}억어치" if has else ""
    fut_amt = f"{abs(f_fut):,.0f}계약" if has else ""
    if key == "sell_buy":
        return (f"외국인은 오늘 코스피 주식을 {spot_amt} 순매도했지만, 코스피200 선물은 {fut_amt} 순매수했습니다. "
                "주식은 팔아 현금을 만들고 지수 하락에는 보험을 든 셈이라, '한국 증시를 완전히 떠났다'기보다 "
                "'주식 비중을 줄이고 지켜보겠다'에 가깝습니다. 선물 매수는 하락 보험일 수도, "
                "기존 하락 베팅(숏)을 되사서 청산하는 숏커버링일 수도 있습니다.")
    if key == "sell_sell":
        return (f"외국인은 오늘 코스피 주식을 {spot_amt} 순매도하고 선물도 {fut_amt} 순매도했습니다. "
                "현물과 선물이 같은 방향(하락)을 가리키는 가장 위험한 조합으로, "
                "주식과 지수 베팅을 동시에 줄이는 전량 이탈 신호입니다.")
    if key == "buy_buy":
        return (f"외국인은 오늘 코스피 주식을 {spot_amt} 순매수하고 선물도 {fut_amt} 순매수했습니다. "
                "실제 주식과 지수 베팅이 같은 방향(상승)을 가리키는 가장 힘이 실린 조합입니다.")
    if key == "buy_sell":
        return (f"외국인은 오늘 코스피 주식을 {spot_amt} 순매수했지만 선물은 {fut_amt} 순매도했습니다. "
                "주식은 담되 지수 하락에 대비한 보험을 든 상태로, 상승에 베팅하면서 손실을 줄이려는 조합입니다.")
    return "외국인 현물·선물 방향을 함께 확인하지 못했습니다."


def build_supply(supply: Dict[str, Any]) -> Dict[str, Any]:
    spot = supply.get("spot") or {}
    fut = supply.get("futures") or {}
    prog = supply.get("program") or {}
    opts = supply.get("options") or {}
    hist = supply.get("history") or []
    today = supply.get("bizdate")
    ks = spot.get("KOSPI") or {}
    fk = ((fut.get("flow") or {})) or {}
    pk = prog.get("KOSPI") or {}
    pq = prog.get("KOSDAQ") or {}

    # 직전 5거래일(오늘 제외) 평균 — history 마지막 행이 오늘이면 빼고 센다
    prev_rows = [h for h in hist if str(h.get("date")) != str(today)]
    prev5 = prev_rows[-5:]
    f_spot_avg5 = _mean([(h.get("kospi") or {}).get("foreign") for h in prev5])
    f_fut_avg5 = _mean([(h.get("futures") or {}).get("foreign") for h in prev5])
    prog_avg5 = _mean([(((h.get("program_kospi") or {}).get("total") or 0) +
                        ((h.get("program_kosdaq") or {}).get("total") or 0)) for h in prev5])
    prev_f_spot = ((prev_rows[-1].get("kospi") or {}).get("foreign") if prev_rows else None)
    prev_f_fut = ((prev_rows[-1].get("futures") or {}).get("foreign") if prev_rows else None)

    f_spot = ks.get("foreign")
    f_fut = fk.get("foreign")
    inst_spot = ks.get("institution")

    def _num(d: Dict[str, Any], k: str) -> Optional[float]:
        v = (d or {}).get(k)
        return float(v) if isinstance(v, (int, float)) else None

    def _sum(a: Optional[float], b: Optional[float]) -> Optional[float]:
        if a is None and b is None:
            return None
        return (a or 0.0) + (b or 0.0)

    prog_today = _sum(_num(pk, "total"), _num(pq, "total"))
    prog_nonarb = _sum(_num(pk, "non_arbitrage"), _num(pq, "non_arbitrage"))
    prog_arb = _sum(_num(pk, "arbitrage"), _num(pq, "arbitrage"))

    items: List[Dict[str, Any]] = []

    # 외국인 현물 — 매수→매도 전환 여부
    lv = 0
    note = "외국인 현물 수급을 확인하지 못했습니다"
    if isinstance(f_spot, (int, float)):
        flip = (prev_f_spot is not None and prev_f_spot > 0 > f_spot)
        if f_spot <= -5000:
            lv = 2
        elif f_spot <= -1500:
            lv = 1
        if flip and lv == 0:
            lv = 1
        note = (f"외국인 코스피 현물 {f_spot:+,.0f}억" +
                (f" · 직전일 {prev_f_spot:+,.0f}억에서 매도 전환" if flip else "") +
                (f" · 5거래일 평균 {f_spot_avg5:+,.0f}억" if f_spot_avg5 is not None else ""))
    items.append({"key": "foreign_spot", "name": "외국인 현물(코스피)",
                  "value": f_spot, "unit": "억원", "avg5": f_spot_avg5, "prev": prev_f_spot,
                  "flip": bool(isinstance(f_spot, (int, float)) and isinstance(prev_f_spot, (int, float))
                               and prev_f_spot > 0 > f_spot),
                  "level": lv, "label": LEVEL_LABEL[lv], "note": note})

    # 외국인 선물 — 계약 수(롱 +/숏 −). 옵션(콜/풋)과 헷갈리지 않게 라벨에 방향을 적는다
    lv = 0
    note = "외국인 선물 수급을 확인하지 못했습니다"
    if isinstance(f_fut, (int, float)):
        if f_fut <= -5000:
            lv = 2
        elif f_fut <= -1500:
            lv = 1
        note = (f"코스피200 선물 {f_fut:+,.0f}계약 (롱 +/숏 −)" +
                (f" · 5거래일 평균 {f_fut_avg5:+,.0f}계약" if f_fut_avg5 is not None else ""))
    items.append({"key": "foreign_futures", "name": "외국인 선물(롱+/숏−)",
                  "value": f_fut, "unit": "계약", "avg5": f_fut_avg5, "prev": prev_f_fut,
                  "level": lv, "label": LEVEL_LABEL[lv], "note": note})

    # 프로그램 매매 — 비차익 매도 압력
    lv = 0
    note = "프로그램 매매를 확인하지 못했습니다"
    if prog_today is not None:
        if prog_today <= -5000:
            lv = 2
        elif prog_today <= -2000:
            lv = 1
        note = (f"프로그램 순매수 {prog_today:+,.0f}억"
                + (f"(차익 {prog_arb:+,.0f}억 · 비차익 {prog_nonarb:+,.0f}억)"
                   if prog_arb is not None and prog_nonarb is not None else "") +
                (f" · 5거래일 평균 {prog_avg5:+,.0f}억" if prog_avg5 is not None else ""))
    items.append({"key": "program", "name": "프로그램 매매(코스피+코스닥)",
                  "value": prog_today, "unit": "억원", "avg5": prog_avg5,
                  "arb": prog_arb, "non_arb": prog_nonarb,
                  "level": lv, "label": LEVEL_LABEL[lv], "note": note})

    # 기관 현물(보조)
    inst_lv = 0
    if isinstance(inst_spot, (int, float)):
        inst_lv = 2 if inst_spot <= -5000 else (1 if inst_spot <= -1500 else 0)
    items.append({"key": "institution_spot", "name": "기관 현물(코스피)",
                  "value": inst_spot, "unit": "억원", "avg5": None, "prev": None,
                  "level": inst_lv, "label": LEVEL_LABEL[inst_lv],
                  "note": (f"기관 코스피 현물 {inst_spot:+,.0f}억" if isinstance(inst_spot, (int, float))
                           else "기관 현물 수급을 확인하지 못했습니다")})

    # ---- ② 종합 점수 — 승자독식(max) 폐지, 가중 합산 연속 점수(0~100, 100=가장 좋음) ----
    #   구성: 외국인 현물 45% + 프로그램 '비차익' 35%(차익 제외) + 선물·옵션 20%
    def _lin(v: Optional[float], full: float) -> Optional[float]:
        if not isinstance(v, (int, float)):
            return None
        return max(0.0, min(100.0, 50.0 + (v / full) * 50.0))

    spot_score = _lin(f_spot, 5000.0)        # ±5,000억에서 0/100
    nonarb_score = _lin(prog_nonarb, 5000.0)  # ±5,000억에서 0/100 (차익은 방향성 신호로 쓰지 않음)
    fut_score = _lin(f_fut, 2000.0)          # ±2,000계약에서 0/100
    _or = (opts.get("read") or {}) if isinstance(opts, dict) else {}
    _opt_table = {
        ("buy", "sell"): 80.0, ("sell", "buy"): 20.0,
        ("buy", "buy"): 55.0, ("sell", "sell"): 45.0,
        ("buy", "flat"): 70.0, ("sell", "flat"): 35.0,
        ("flat", "buy"): 30.0, ("flat", "sell"): 60.0,
        ("flat", "flat"): 50.0,
    }
    opt_score = _opt_table.get((_or.get("call_state"), _or.get("put_state")))
    bucket = None
    if fut_score is not None and opt_score is not None:
        bucket = fut_score * 0.5 + opt_score * 0.5
    elif fut_score is not None:
        bucket = fut_score
    elif opt_score is not None:
        bucket = opt_score

    # 헤지 완화 — 현물을 팔아도 선물 매수·콜옵션 매수로 하방을 막았으면 현물 감점을 조금 덜어 준다
    hedge_relief = (isinstance(f_spot, (int, float)) and f_spot < 0
                    and ((isinstance(f_fut, (int, float)) and f_fut > FUT_BAND_CC)
                         or _or.get("call_state") == "buy"))
    if hedge_relief and spot_score is not None:
        spot_score = min(100.0, spot_score + 8.0)

    _parts: List[tuple] = []
    if spot_score is not None:
        _parts.append((spot_score, 0.45))
    if nonarb_score is not None:
        _parts.append((nonarb_score, 0.35))
    if bucket is not None:
        _parts.append((bucket, 0.20))
    if _parts:
        _tw = sum(wt for _, wt in _parts)
        supply_score: Optional[float] = round(sum(v * wt for v, wt in _parts) / _tw, 1)
    else:
        supply_score = None
    level = 0 if supply_score is None else (2 if supply_score <= 33 else (1 if supply_score <= 66 else 0))
    # 선물은 헤지 매수(현물 매도 + 선물 매수)일 수 있어 완화 근거로 따로 적는다
    hedge = (isinstance(f_spot, (int, float)) and isinstance(f_fut, (int, float))
             and f_spot < 0 < f_fut)

    # ---- 외국인 현물 × 선물 4조합: 지금 어느 칸에 있는지 ----
    s_sign, f_sign = _sign(f_spot), _sign(f_fut)
    cur_key = None
    if s_sign and f_sign:
        cur_key = next((o["key"] for o in COMBO_OPTIONS if o["spot"] == s_sign and o["fut"] == f_sign), None)
    cur_opt = next((o for o in COMBO_OPTIONS if o["key"] == cur_key), None) or {}
    combo = {
        "options": list(COMBO_OPTIONS), "current": cur_key,
        "current_title": cur_opt.get("title"), "current_lv": cur_opt.get("lv"),
        "spot_value": f_spot, "fut_value": f_fut,
        "insight": _combo_insight(cur_key, f_spot, f_fut) if cur_key else _combo_insight("", None, None),
    }

    # ---- 프로그램 매매: 차익(기계적 단타) vs 비차익(큰손의 실제 방향) ----
    program_split: Dict[str, Any] = {
        "total": prog_today, "arb": prog_arb, "non_arb": prog_nonarb,
        "kospi": {"total": _num(pk, "total"), "arb": _num(pk, "arbitrage"), "non_arb": _num(pk, "non_arbitrage")},
        "kosdaq": {"total": _num(pq, "total"), "arb": _num(pq, "arbitrage"), "non_arb": _num(pq, "non_arbitrage")},
        "arb_note": "선물·현물 가격 차이를 노린 기계적 단타 — 만기·괴리가 풀리면 빠져나갑니다",
        "non_arb_note": "외국인·연기금 등 큰손이 실제 주식 바스켓을 사고파는 '진짜 방향성' 수급",
    }
    if prog_nonarb is None:
        program_split["line"] = "비차익 수치를 확인하지 못했습니다."
        program_split["tag"] = "turn"
    elif prog_nonarb <= -5000:
        program_split["line"] = (f"비차익 매도가 {_eok(prog_nonarb)} 규모로 크게 나와 "
                                 "큰손의 실제 비중 축소가 진행 중입니다.")
        program_split["tag"] = "down"
    elif prog_nonarb <= -1500:
        program_split["line"] = f"비차익 매도 {_eok(prog_nonarb)} — 큰손이 조금씩 바스켓을 줄이는 중입니다."
        program_split["tag"] = "down"
    elif prog_nonarb >= 5000:
        program_split["line"] = f"비차익 매수 {_eok(prog_nonarb)} — 큰손이 실제 주식 바스켓을 사들이는 중입니다."
        program_split["tag"] = "up"
    elif prog_nonarb >= 1500:
        program_split["line"] = f"비차익 매수 {_eok(prog_nonarb)} — 큰손이 완만하게 바스켓을 늘리는 중입니다."
        program_split["tag"] = "up"
    else:
        program_split["line"] = f"비차익 {_eok(prog_nonarb)}로 뚜렷한 방향성이 없습니다."
        program_split["tag"] = "turn"
    if prog_arb is not None:
        program_split["line"] += (f" 차익 {_eok(prog_arb)}은 기계적 단타라 방향성 신호로 보지 않습니다.")

    # ---- 코스피200 콜·풋옵션 외국인 순매수(억원) — 선물 롱/숏과 함께 읽는 옵션 포지션 ----
    opt_read = (opts.get("read") or {}) if isinstance(opts, dict) else {}
    option_block: Dict[str, Any] = {
        "available": isinstance(opts.get("foreign_call_eok"), (int, float))
        and isinstance(opts.get("foreign_put_eok"), (int, float)),
        "market": opts.get("market") or "코스피200 옵션",
        "unit": opts.get("unit") or "억원",
        "call_eok": opts.get("foreign_call_eok"),
        "put_eok": opts.get("foreign_put_eok"),
        "call_flow": opts.get("call_flow"),
        "put_flow": opts.get("put_flow"),
        "tag": opt_read.get("tag") or "turn",
        "label": opt_read.get("label") or "확인 불가",
        "combo": opt_read.get("combo") or "",
        "headline": opt_read.get("headline") or "옵션 수급을 확인하지 못했습니다.",
        "detail": opt_read.get("detail") or "",
        "pair": opt_read.get("pair") or "",
        "band": opt_read.get("band"),
        "source": opts.get("source") or "KB증권 공개 투자자별 매매동향",
        "bizdate": opts.get("bizdate") or today,
        "note": opts.get("note") or "",
    }

    # ---- ② 패널이 말하는 방향성 (조합 + 비차익) ----
    if cur_key == "sell_sell":
        sdir = _dir("down", "하락 압력 우위 · 전량 이탈",
                    "현물과 선물을 함께 팔아 외국인이 한국 자산에서 발을 빼는 쪽입니다.")
    elif cur_key == "sell_buy":
        sdir = _dir("down", "하락 압력 우위 · 위험 회피",
                    "주식은 팔고 선물은 산 '비중 축소 + 반등 보험' 조합 — 완전한 이탈보다는 위험 회피 성격입니다.")
    elif cur_key == "buy_sell":
        sdir = _dir("turn", "방향 전환 경계 · 주식 담기",
                    "주식은 사지만 선물은 팔아 하락에 대비 — 상승 베팅과 보험을 함께 든 상태입니다.")
    elif cur_key == "buy_buy":
        sdir = _dir("up", "상승 추세 유지 · 찐 상승",
                    "주식과 선물을 함께 사들여 상승 쪽에 힘이 실리는 조합입니다.")
    else:
        sdir = _dir("turn", "방향 확인 필요", "외국인 현물·선물 수급을 함께 확인하지 못했습니다.")
    if prog_nonarb is not None and abs(prog_nonarb) >= 1500:
        sdir["line"] += (" 비차익도 " + _eok(prog_nonarb) + "으로 큰손이 "
                         + ("같은 방향(매도)" if prog_nonarb < 0 else "같은 방향(매수)") + "입니다.")
    if option_block["available"] and option_block["tag"] in ("up", "down", "vol", "quiet"):
        sdir["line"] += " 옵션에서는 " + str(option_block.get("combo") or "") + "(" + str(option_block.get("label") or "") + ")입니다."

    return {
        "level": level, "label": LEVEL_LABEL[level], "items": items,
        "score": supply_score,
        "score_parts": {"spot": None if spot_score is None else round(spot_score, 1),
                        "program_nonarb": None if nonarb_score is None else round(nonarb_score, 1),
                        "futures_options": None if bucket is None else round(bucket, 1),
                        "weights": {"spot": 45, "program_nonarb": 35, "futures_options": 20},
                        "hedge_relief": bool(hedge_relief)},
        "asof": today, "hedge": hedge,
        "summary": ("현물 매도 + 선물 매수 = 헤지성 매도(전량 이탈은 아님)" if hedge
                    else "현물 매수 + 선물 매도 = 상승 베팅 + 하락 보험" if cur_key == "buy_sell"
                    else "현물·선물 방향이 같은 위험 회피" if level >= 1 else "수급은 중립 이상"),
        "combo": combo, "program_split": program_split, "direction": sdir,
        "options": option_block,
        "series": supply.get("series") or {},
    }


# --------------------------------------------------------------------------------------
# ③ 시장 내부 체력(ADR)
# --------------------------------------------------------------------------------------

def collect_market_breadth() -> Optional[Dict[str, Any]]:
    """네이버 증권 지수 통합 API 의 upDownStockInfo — 코스피·코스닥 **전 종목** 등락 수.

    (상한가 rise/upper, 하한가 fall/lower, 보합 steady). 실패하면 None → 유니버스로 대체한다.
    """
    out: Dict[str, Any] = {}
    for mkt in ("KOSPI", "KOSDAQ"):
        d = _http_json(f"https://m.stock.naver.com/api/index/{mkt}/integration", retries=1, timeout=15)
        info = ((d or {}).get("upDownStockInfo") or {})
        def _n(v: Any) -> int:
            return int(float(str(v if v is not None else 0).replace(",", "").strip() or 0))
        try:
            out[mkt] = {
                "upper": _n(info.get("upperCount")),
                "rise": _n(info.get("riseCount")),
                "lower": _n(info.get("lowerCount")),
                "fall": _n(info.get("fallCount")),
                "steady": _n(info.get("steadyCount")),
            }
        except (TypeError, ValueError):
            return None
        if not info:
            return None
    return out


def build_breadth(stocks: Sequence[Dict[str, Any]], indices: Sequence[Dict[str, Any]],
                  supply: Dict[str, Any], market: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    kr = [s for s in stocks if s.get("market") == "KR" and (s.get("asset_type") or "STOCK") == "STOCK"]
    chg = [s.get("change_pct") for s in kr if isinstance(s.get("change_pct"), (int, float))]
    u_up = sum(1 for c in chg if c > 0)
    u_dn = sum(1 for c in chg if c < 0)
    u_flat = sum(1 for c in chg if c == 0)
    if market:
        up = sum(m["rise"] + m["upper"] for m in market.values())
        dn = sum(m["fall"] + m["lower"] for m in market.values())
        flat = sum(m["steady"] for m in market.values())
        scope = "코스피+코스닥 전 종목"
    else:
        up, dn, flat = u_up, u_dn, u_flat
        scope = "국내 시총 상위 350종목(코스피 200·코스닥 150)"
    total = up + dn + flat
    adr = (up / dn) if dn else (99.0 if up else 1.0)
    ks = next((i for i in indices if i.get("key") == "KOSPI"), None) or {}
    kq = next((i for i in indices if i.get("key") == "KOSDAQ"), None) or {}
    idx_pct = ks.get("change_pct")
    med = sorted(chg)[len(chg) // 2] if chg else None

    # 2026-12-08 기준 정상화 — ADR 1.0(오른 종목 = 내린 종목)이 분기점이다.
    #   ADR >= 1.0 안정 / 0.60~1.0 주의(하락 종목이 더 많은 약세 우위) / < 0.60 경고
    if adr >= 1.0:
        lv = 0
    elif adr >= 0.60:
        lv = 1
    else:
        lv = 2
    # 0/50/100 계단식 대신 구간 안에서 이어지는 연속 점수(0~100, 100=가장 좋음).
    #   구간 경계는 등급 기준과 맞물린다(경고 0~33 · 주의 34~66 · 안정 67~100).
    if lv == 0:
        bscore = 67.0 + min(33.0, (adr - 1.0) * 33.0)          # ADR 1.0=67 → 2.0 이상=100
    elif lv == 1:
        bscore = 34.0 + (adr - 0.60) / 0.40 * 32.0             # 0.60=34 → 1.0=66
    else:
        bscore = max(0.0, adr / 0.60 * 33.0)                   # 0=0 → 0.60=33
    bscore = round(min(100.0, max(0.0, bscore)), 1)

    limit_dn = sum(1 for c in chg if c <= -20)
    limit_up = sum(1 for c in chg if c >= 20)
    divergence = None
    if isinstance(idx_pct, (int, float)) and med is not None:
        divergence = round(idx_pct - med, 2)
    summary = (f"상승 {up} · 하락 {dn} · 보합 {flat}(ADR {adr:.2f}) — "
               + ("하락 우위가 뚜렷해 지수보다 체감이 나쁩니다" if adr < 0.6
                  else "하락 종목이 더 많아 체감이 약합니다" if adr < 1.0
                  else "상승·하락이 균형에 가깝습니다" if adr <= 1.6
                  else "상승 종목이 크게 우위입니다"))
    note = ("네이버 증권 지수 통합 API 의 등락 종목 수(상한가·하한가 포함)를 코스피·코스닥 합산한 값이며, "
            "지수 등락률은 이번 수집 시점(1시간 단위) 값이라 두 시각이 조금 다를 수 있습니다."
            if market else
            "전 시장 등락 종목 수를 받지 못해 이 플랫폼의 국내 유니버스 350종목으로 대신 계산했습니다.")
    note += (f" 유니버스 350종목만 보면 상승 {u_up} · 하락 {u_dn} · 보합 {u_flat}이고, "
             "중앙값·괴리는 유니버스 기준입니다.")
    if adr < 0.60:
        bdir = _dir("down", "하락 압력 우위 · 매도 우위 확산",
                    f"오른 종목이 전체의 {round(up / total * 100, 1) if total else 0}%뿐입니다. "
                    f"ADR이 {adr:.2f}이라 오른 종목 수가 내린 종목 수의 {adr:.2f}배에 그칩니다 — "
                    "하락이 시장 전체에 퍼졌습니다.")
    elif adr < 1.0:
        bdir = _dir("turn", "약세 우위 · 하락 종목이 더 많음",
                    f"ADR이 {adr:.2f} — 오른 종목보다 내린 종목이 더 많습니다. "
                    "지수가 버텨도 속은 약해, 반등이 나와도 종목별로 갈립니다.")
    elif adr <= 1.20:
        bdir = _dir("turn", "방향 전환 경계 · 균형",
                    f"ADR이 {adr:.2f}이라 오르는 종목과 내리는 종목이 비슷해, "
                    "방향이 아직 한쪽으로 정해지지 않았습니다.")
    else:
        bdir = _dir("up", "상승 추세 유지 · 상승 우위",
                    f"ADR이 {adr:.2f}이라 오른 종목 수가 내린 종목 수의 {adr:.2f}배 — "
                    "상승이 시장 전체에 퍼지고 있습니다" + ("(다만 과열권은 경계)." if adr >= 2.5 else "."))
    if isinstance(divergence, (int, float)) and abs(divergence) >= 1:
        bdir["line"] += (f" 지수({pct_txt(idx_pct)})보다 종목 중앙값({pct_txt(med)})이 "
                         + ("낮아 체감이 더 나쁩니다." if divergence > 0 else "높아 체감이 더 납니다."))
    return {
        "level": lv, "label": LEVEL_LABEL[lv], "score": bscore,
        "scope": scope, "markets": market,
        "up": up, "down": dn, "flat": flat, "total": total, "adr": round(adr, 3),
        "up_pct": round(up / total * 100, 1) if total else None,
        "limit_up": limit_up, "limit_down": limit_dn,
        "index_pct": idx_pct, "kosdaq_pct": kq.get("change_pct"), "median_pct": med,
        "divergence": divergence,
        "universe": {"up": u_up, "down": u_dn, "flat": u_flat, "total": len(chg)},
        "asof": (supply or {}).get("bizdate"),
        "summary": summary,
        "note": note,
        "direction": bdir,
    }


# --------------------------------------------------------------------------------------
# 종합
# --------------------------------------------------------------------------------------

def _lead_direction(level: int, items: Sequence[Dict[str, Any]], fx_view: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """① 해외 선행이 말하는 시장 방향성."""
    by = {i.get("key"): i for i in items}
    es, nq, vx = by.get("ES_F") or {}, by.get("NQ_F") or {}, by.get("VIX") or {}
    p_es = es.get("change_pct") if es.get("available") else None
    p_nq = nq.get("change_pct") if nq.get("available") else None
    vix = vx.get("value") if vx.get("available") else None
    pfx = (fx_view or {}).get("change_pct")
    bits = []
    if p_es is not None:
        bits.append(f"S&P500 선물 {p_es:+.2f}%")
    if p_nq is not None:
        bits.append(f"나스닥100 선물 {p_nq:+.2f}%")
    if pfx is not None:
        bits.append(f"원/달러 {pfx:+.2f}%")
    if level == 2:
        tag, label = "down", "하락 압력 우위 · 개장 전 위험 회피"
        line = "미국 선물이 개장 전부터 밀려 국내도 하락 출발 쪽으로 기웁니다"
    elif level == 1:
        tag, label = "turn", "방향 전환 경계 · 약세 기움"
        line = "해외 신호가 약세 쪽으로 조금씩 기울고 있습니다"
    else:
        tag, label = "up", "상승 추세 유지 · 해외 신호 양호"
        line = "해외 신호는 국내 하락을 이끌지 않는 쪽입니다"
    line += (" — " + " · ".join(bits) + ".") if bits else "."
    if vix is not None:
        if vix < 20:
            line += f" VIX {vix:.1f}은 낮은 편이라 아직 패닉 단계는 아닙니다."
        elif vix >= 28:
            line += f" VIX {vix:.1f}은 공포 구간(28 이상)입니다."
        else:
            line += f" VIX {vix:.1f}은 공포 구간(28) 아래라 아직 패닉은 아닙니다."
    if isinstance(pfx, (int, float)):
        if pfx >= 0.4:
            line += " 원/달러 상승은 외국인 자금 이탈 압력으로 작용합니다."
        elif pfx <= -0.4:
            line += " 원/달러 하락은 외국인 매수에 우호적입니다."
    return _dir(tag, label, line)


def _radar_direction(radar: Dict[str, Any]) -> Dict[str, Any]:
    """④ 차트 레이더가 말하는 시장 방향성.

    등급(level)·점수와 방향 문구가 어긋나지 않게 한다 — 레이더 등급은 '하락 전환 종목이 유니버스의
    30% 이상'이라는 절대 기준이라, 상승 전환이 조금 더 많아도 경고(2)면 '상승 전환 우위'라고 쓰지 않는다.
    """
    warn, catch = radar.get("warn_total") or 0, radar.get("catch_total") or 0
    w = radar.get("window") or WINDOW_BARS
    lvl = int(radar.get("level") or 0)
    ratio = radar.get("warn_ratio")
    ratio_s = f"{ratio:.0f}%" if isinstance(ratio, (int, float)) else "—"
    if warn == 0 and catch == 0:
        return _dir("turn", "추세 전환 신호 없음",
                    f"최근 {w}봉 안에 추세가 꺾인 종목이 없어 차트만 보면 방향이 유지되는 구간입니다.")
    if lvl >= 2:
        if warn >= catch:
            return _dir("down", "하락 전환 우위 · 경고 수준",
                        f"최근 {w}봉 안에 하락 전환 {warn}종목 vs 상승 전환 {catch}종목 — "
                        f"하락 전환이 유니버스의 {ratio_s}(경고 기준 30% 이상)로 차트가 위에서 꺾이는 종목이 더 많습니다.")
        return _dir("turn", "상·하락 전환 동시 급증 · 하락 경계",
                    f"최근 {w}봉 안에 하락 전환 {warn}종목 · 상승 전환 {catch}종목 — 상승 전환이 더 많지만 "
                    f"하락 전환이 유니버스의 {ratio_s}(경고 기준 30% 이상)라 경고 등급입니다. 방향을 단정하지 않습니다.")
    if warn >= 10 and warn >= catch * 1.3:
        return _dir("down", "하락 전환 우위",
                    f"최근 {w}봉 안에 하락 전환 {warn}종목 vs 상승 전환 {catch}종목 — "
                    "차트가 위에서 꺾이는 종목이 더 많습니다.")
    if catch >= 10 and catch >= warn * 1.3:
        return _dir("up", "상승 전환 우위",
                    f"최근 {w}봉 안에 상승 전환 {catch}종목 vs 하락 전환 {warn}종목 — "
                    "바닥을 다지고 올라서는 종목이 더 많습니다.")
    return _dir("turn", "방향 전환 경계 · 엇갈림",
                f"최근 {w}봉 안에 하락 전환 {warn}종목 · 상승 전환 {catch}종목으로 엇갈려, "
                "차트만으로는 방향이 한쪽으로 정해지지 않았습니다.")


def _news_hits(title: str) -> Tuple[float, float, List[str], List[str]]:
    """헤드라인 하나에서 호재·악재 키워드를 세어 (호재합, 악재합, 호재말, 악재말).

    - 낱말 안에 숨은 다른 뜻(NEWS_MASK_TERMS: 관세청·관세사·인상적)은 먼저 지워 오분류를 막는다.
    - 키워드 바로 뒤가 양보 절('…에도')이면 그 말은 기사의 방향이 아니다.
    """
    low = str(title or "").lower()
    for w in NEWS_MASK_TERMS:
        low = low.replace(w.lower(), "\x00" * len(w))
    pos_kw: List[str] = []
    left = low
    for term in sorted(NEWS_POS_TERMS, key=len, reverse=True):
        at = left.find(term)
        if at < 0 or left[at + len(term): at + len(term) + 2].startswith(NEWS_CONCESSIVE):
            continue
        left = left.replace(term, "\x00")
        pos_kw.append(term)
    neg_kw: List[str] = []
    left = low
    for term in sorted(NEWS_NEG_TERMS, key=len, reverse=True):
        at = left.find(term)
        if at < 0 or left[at + len(term): at + len(term) + 2].startswith(NEWS_CONCESSIVE):
            continue
        left = left.replace(term, "\x00")
        neg_kw.append(term)
    return (sum(NEWS_POS_TERMS[t] for t in pos_kw), sum(NEWS_NEG_TERMS[t] for t in neg_kw), pos_kw, neg_kw)


def _news_tokens(title: str) -> set:
    t = re.sub(r"[^0-9A-Za-z가-힣]+", " ", str(title or ""))
    return {w for w in t.split() if len(w) >= 2}


def _news_same_story(a: set, b: set) -> bool:
    """같은 사건 제목 판정 — 짧은 쪽 기준 단어 60% 이상이 겹치면 같은 기사로 본다."""
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


def _news_headlines(news: Optional[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], str, str]:
    """감성 판정에 쓸 헤드라인 목록 — (항목, 기준일, 출처).

    공개 RSS 자동 수집분(auto)을 우선 쓰고, 그것이 3건 미만이면 사람이 정리한 큐레이션 제목으로 대체한다.
    두 쪽을 섞지 않는 이유: 큐레이션은 기준일이 하루 이상 지난 경우가 많아 오늘 뉴스와 방향이 어긋난다.
    """
    news = news or {}
    auto = news.get("auto") or {}
    rows: List[Dict[str, Any]] = []
    for it in auto.get("items") or []:
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        rows.append({"title": title, "url": it.get("url"), "source": str(it.get("source") or ""),
                     "date": str(it.get("date") or ""), "time": str(it.get("time") or "")})
    if len(rows) >= 3:
        return rows, str(auto.get("asof") or news.get("asof") or ""), str(auto.get("source") or "공개 RSS")
    rows = []
    for cat in news.get("categories") or []:
        for it in cat.get("items") or []:
            title = str(it.get("headline") or it.get("title") or "").strip()
            if not title:
                continue
            src = (it.get("sources") or [{}])[0] or {}
            rows.append({"title": title, "url": src.get("url"),
                         "source": str(src.get("name") or cat.get("label") or ""),
                         "date": str(news.get("asof") or ""), "time": str(it.get("time") or "")})
    return rows, str(news.get("asof") or ""), "오늘의 주요 뉴스 큐레이션"


def build_news(news: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """⑤ 뉴스·이슈 감성 — 주요 헤드라인의 호재/악재 키워드 순감성을 0~100점으로.

    0 = 악재·하락 우위, 100 = 호재·상승 우위(다른 신호와 같은 good100 방향).
    뉴스가 비었으면 중립(50점·주의)으로 안전하게 돌려준다.
    """
    rows, asof, source = _news_headlines(news)
    if not rows:
        return {
            "level": 1, "label": LEVEL_LABEL[1], "score": 50,
            "available": False, "items": [], "counts": {"pos": 0, "neg": 0, "neutral": 0, "total": 0},
            "summary": "뉴스 데이터를 받지 못해 중립(50점)으로 계산했습니다",
            "headline": "뉴스 데이터 없음 — 중립 50점으로 대체(다른 네 신호로 종합)",
            "asof": asof, "source": source, "note": NEWS_NOTE,
            "direction": _dir("turn", "뉴스 판정 보류 · 중립",
                              "뉴스를 받지 못해 중립(50점)으로 두고 나머지 신호로만 판정합니다."),
        }

    # 같은 사건을 다룬 제목이 두 번 세어지지 않게 — 단어가 60% 이상 겹치는 줄은 뺀다.
    uniq: List[Dict[str, Any]] = []
    seen_tok: List[set] = []
    for r in rows:
        tk = _news_tokens(r["title"])
        if any(_news_same_story(tk, prev) for prev in seen_tok):
            continue
        seen_tok.append(tk)
        uniq.append(r)
    rows = uniq
    scored: List[Dict[str, Any]] = []
    for r in rows:
        p, n, pk, nk = _news_hits(r["title"])
        net = round(p - n, 2)
        mixed = bool(pk and nk and abs(net) < NEWS_MIX_NEUTRAL)
        if mixed:
            net = 0.0                     # 호재·악재가 섞인 제목은 한쪽으로 단정하지 않고 중립으로 둔다
        scored.append(dict(r, pos=round(p, 2), neg=round(n, 2), net=net,
                           pos_kw=pk, neg_kw=nk, mixed=mixed,
                           tag=("pos" if net > 0 else ("neg" if net < 0 else "neutral"))))
    n_all = len(scored)
    avg = sum(x["net"] for x in scored) / n_all
    score = int(round(max(0.0, min(100.0, 50 + NEWS_SCALE * max(-2.5, min(2.5, avg))))))
    level = 2 if score <= 33 else (1 if score <= 66 else 0)
    pos_n = sum(1 for x in scored if x["tag"] == "pos")
    neg_n = sum(1 for x in scored if x["tag"] == "neg")
    neu_n = n_all - pos_n - neg_n

    # 대표 헤드라인 — |순감성| 이 큰 순서로 3건. 모두 중립이면 최신 3건.
    ranked = sorted(scored, key=lambda x: -abs(x["net"]))
    top = ranked[:NEWS_SHOW] if any(abs(x["net"]) > 0 for x in ranked) else scored[:NEWS_SHOW]
    items = [{"title": x["title"], "url": x.get("url"), "source": x.get("source"),
              "date": x.get("date"), "time": x.get("time"), "tag": x["tag"],
              "tag_label": {"pos": "호재", "neg": "악재", "neutral": "중립"}[x["tag"]],
              "net": x["net"], "keywords": (x["pos_kw"] + x["neg_kw"])[:4],
              "neg_keywords": x["neg_kw"][:3], "pos_keywords": x["pos_kw"][:3]} for x in top]

    if level == 2:
        tag, label = "down", "하락 압력 우위 · 악재 헤드라인"
        summary = f"악재 우세 · 악재 {neg_n}건 vs 호재 {pos_n}건(중립 {neu_n}건)"
        line = (f"주요 뉴스는 악재 쪽이 우세합니다 — 악재 {neg_n}건 vs 호재 {pos_n}건. "
                f"순감성 {score}점(0=악재 우위 · 100=호재 우위).")
    elif level == 0:
        tag, label = "up", "상승 우위 · 호재 헤드라인"
        summary = f"호재 우세 · 호재 {pos_n}건 vs 악재 {neg_n}건(중립 {neu_n}건)"
        line = (f"주요 뉴스는 호재 쪽이 우세합니다 — 호재 {pos_n}건 vs 악재 {neg_n}건. "
                f"순감성 {score}점(0=악재 우위 · 100=호재 우위).")
    elif pos_n == 0 and neg_n == 0:
        tag, label = "turn", "뚜렷한 호재·악재 없음 · 중립"
        summary = f"뚜렷한 호재·악재 없음 · 중립 {neu_n}건"
        line = (f"주요 뉴스 제목에서는 호재·악재 신호가 잡히지 않았습니다 — 중립 {neu_n}건, "
                f"순감성 {score}점(0=악재 우위 · 100=호재 우위).")
    else:
        tag, label = "turn", "방향 엇갈림 · 호재와 악재"
        summary = f"호재·악재 엇갈림 · 호재 {pos_n}건 vs 악재 {neg_n}건(중립 {neu_n}건)"
        line = (f"뉴스만으로는 방향이 한쪽으로 기울지 않았습니다 — 호재 {pos_n}건 vs 악재 {neg_n}건. "
                f"순감성 {score}점(0=악재 우위 · 100=호재 우위).")
    if items:
        line += " 대표 제목: " + " / ".join("'" + x["title"][:34] + "'" for x in items[:2]) + "."
    return {
        "level": level, "label": LEVEL_LABEL[level], "score": score, "available": True,
        "items": items, "counts": {"pos": pos_n, "neg": neg_n, "neutral": neu_n, "total": n_all},
        "summary": summary,
        "headline": "⑤ 뉴스·이슈 — " + summary + f", 순감성 {score}점",
        "asof": asof, "source": source, "scored": n_all, "note": NEWS_NOTE,
        "direction": _dir(tag, label, line),
    }


def _overall_direction(level: int, score: int, leading: Dict[str, Any], supply: Dict[str, Any],
                       breadth: Dict[str, Any], radar: Dict[str, Any],
                       news: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """다섯 신호를 묶어 '그래서 지금 시장 방향성이 어디로 가는가'를 한눈에 들어오게 요약한다.

    line   : 결론 2문장 (방향 + 그 성격)
    context: 반대편에서 버티는 요인(완화 요인) 한 줄
    watch  : 방향이 바뀌는지 확인할 조건 한 줄
    """
    news = news or {}
    sources: List[Tuple[str, Dict[str, Any]]] = [("leading", leading), ("supply", supply),
                                                 ("breadth", breadth), ("radar", radar)]
    if news.get("direction"):
        sources.append(("news", news))
    tags = {k: ((v.get("direction") or {}).get("tag") or "turn") for k, v in sources}
    n_sig = len(tags)
    kor = {4: "네", 5: "다섯"}.get(n_sig, "여러") + " 신호"
    down_n = sum(1 for t in tags.values() if t == "down")
    up_n = sum(1 for t in tags.values() if t == "up")
    if level == 2:
        tag, label = "down", "단기 하락 압력 우위"
    elif level == 1:
        tag, label = "turn", "방향 전환 경계"
    else:
        tag, label = "up", "상승 추세 유지"

    parts: List[str] = []
    if down_n == n_sig and n_sig:
        parts.append(kor + "가 모두 하락 쪽을 가리킵니다")
    elif down_n >= 3:
        parts.append(f"{kor} 중 {down_n}개가 하락 쪽을 가리킵니다")
    elif up_n >= 3:
        parts.append(f"{kor} 중 {up_n}개가 상승 쪽을 가리킵니다")
    elif down_n == 2 and up_n == 0:
        parts.append(f"{kor} 중 둘이 하락 쪽을 가리킵니다")
    else:
        parts.append(kor + "가 서로 엇갈립니다")

    combo = supply.get("combo") or {}
    cur = combo.get("current")
    if cur == "sell_buy":
        parts.append("외국인은 현물을 팔면서 선물은 사들여('비중 축소 + 반등 보험') "
                     "완전한 이탈보다는 위험 회피·비중 축소 성격입니다")
    elif cur == "sell_sell":
        parts.append("외국인이 현물·선물을 함께 팔아 전량 이탈에 가까운 위험 신호입니다")
    elif cur == "buy_buy":
        parts.append("외국인이 현물·선물을 함께 사들여 상승 쪽에 힘이 실립니다")
    elif cur == "buy_sell":
        parts.append("외국인은 주식을 사면서 선물은 팔아 상승 베팅과 하락 보험을 함께 든 상태입니다")

    ps = supply.get("program_split") or {}
    na = ps.get("non_arb")
    if isinstance(na, (int, float)) and abs(na) >= 1500:
        parts.append("프로그램 비차익도 " + _eok(na) + "으로 큰손의 실제 "
                     + ("매도(비중 축소)" if na < 0 else "매수") + "가 같은 방향입니다")

    # ⑤ 뉴스 — 대표 제목 한 건을 붙여 '무슨 뉴스가 분위기를 눌렀는지'를 바로 보이게 한다.
    if news.get("direction"):
        nv = news.get("items") or []
        top_title = str((nv[0] or {}).get("title") or "")[:32] if nv else ""
        if news.get("level") == 2:
            parts.append("뉴스도 악재가 우세해" + (f"('{top_title}' 등) 심리를 눌러 주고 있습니다" if top_title
                                                     else "심리를 눌러 주고 있습니다"))
        elif news.get("level") == 0:
            parts.append("뉴스는 호재가 우세해" + (f"('{top_title}' 등) 분위기를 받쳐 주고 있습니다" if top_title
                                                    else "분위기를 받쳐 주고 있습니다"))
        else:
            _cnt = news.get("counts") or {}
            parts.append("뉴스는 뚜렷한 호재·악재가 없습니다" if not (_cnt.get("pos") or _cnt.get("neg"))
                         else "뉴스는 호재·악재가 엇갈립니다")

    line = label + "입니다 — " + ". ".join(parts) + "."

    mitigants: List[str] = []
    vx = next((i for i in (leading.get("items") or []) if i.get("key") == "VIX"), {})
    if vx.get("available") and isinstance(vx.get("value"), (int, float)) and vx["value"] < 22:
        mitigants.append(f"변동성(VIX {vx['value']:.1f})은 공포 구간(28) 아래라 패닉성 투매는 아닙니다")
    inst = next((i for i in (supply.get("items") or []) if i.get("key") == "institution_spot"), {})
    if isinstance(inst.get("value"), (int, float)) and inst["value"] >= 1000:
        mitigants.append(f"기관은 현물 {_eok(inst['value'])} 순매수로 아래를 받쳐 주고 있습니다")
    context = ("완화 요인: " + " · ".join(mitigants) + ".") if mitigants else ""

    watch: List[str] = []
    fs = next((i for i in (supply.get("items") or []) if i.get("key") == "foreign_spot"), {})
    if fs.get("value") is not None:
        watch.append(f"외국인 현물 순매수 전환(오늘 {_eok(fs.get('value'))})")
    if isinstance(na, (int, float)):
        watch.append(f"비차익 매수 복귀(오늘 {_eok(na)})")
    if breadth.get("adr") is not None:
        watch.append(f"ADR 1.0 회복(오늘 {breadth['adr']:.2f})")
    return {
        "tag": tag, "label": label, "score": score,
        "line": line, "context": context,
        "watch": ("방향이 바뀌는지 보려면 다음 셋을 확인하세요 — " + " · ".join(watch) + ".") if watch else "",
        "parts": [{"key": k, "tag": tags[k], "label": ((v.get("direction") or {}).get("label") or "")}
                  for k, v in sources],
    }


def _overall(leading: Dict[str, Any], supply: Dict[str, Any], breadth: Dict[str, Any],
             radar: Dict[str, Any], news: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    news = news or {}
    w = dict(OVERALL_WEIGHTS)
    lv = {"leading": leading["level"], "supply": supply["level"],
          "breadth": breadth["level"], "radar": radar["level"],
          "news": int(news.get("level", 1) or 0)}
    # 신호별 0~100 점수(100=가장 좋음) — ② 수급·③ 체력·⑤ 뉴스는 세부 점수(연속값)로,
    #    점수 필드가 없는 ①·④ 는 등급 기준(100/50/0). 종합은 가중 평균이다.
    #    (⑤ 뉴스는 화면에 보여 주는 점수와 가중 평균에 넣는 값을 같게 맞춘다 — 예전에는 등급 환산 50을 넣어
    #     표시 점수(예 46)와 반영값(50)이 달랐다.)
    _nw_score = news.get("score")
    _scores = {
        "leading": 100.0 - 50.0 * lv["leading"],
        "supply": (float(supply["score"]) if isinstance(supply.get("score"), (int, float))
                   else 100.0 - 50.0 * lv["supply"]),
        "breadth": (float(breadth["score"]) if isinstance(breadth.get("score"), (int, float))
                    else 100.0 - 50.0 * lv["breadth"]),
        "radar": 100.0 - 50.0 * lv["radar"],
        "news": (float(_nw_score) if isinstance(_nw_score, (int, float))
                 else 100.0 - 50.0 * lv["news"]),
    }
    tw = sum(w[k] for k in _scores) or 100
    score = int(round(sum(w[k] * _scores[k] for k in _scores) / tw))
    score = max(0, min(100, score))                     # 화면 점수: 100=가장 좋음 · 0=가장 나쁨
    if score <= 33:
        level = 2
    elif score <= 66:
        level = 1
    else:
        level = 0
    # 신호 두 개 이상이 '경고'면 평균 점수가 좋아도 방어 우선 — 점수도 경고 구간(33 이하)으로 맞춘다.
    #   (등급은 항상 점수에서 나오게 둔다 — 배지와 구간 띠가 어긋나지 않도록.)
    if sum(1 for v in lv.values() if v == 2) >= 2 and score > 33:
        score = 33
    level = 2 if score <= 33 else (1 if score <= 66 else 0)

    reasons: List[str] = []
    # ① 선행
    lead_bits = []
    for it in leading.get("items") or []:
        if not it.get("available") or it.get("change_pct") is None:
            continue
        lead_bits.append(f"{it['name']} {it['change_pct']:+.2f}%")
    fx = leading.get("fx") or {}
    if fx.get("change_pct") is not None:
        lead_bits.append(f"원/달러 {fx['change_pct']:+.2f}%")
    reasons.append(("① " + " · ".join(lead_bits) + f" — {leading.get('summary') or ''}").strip())
    # ② 수급
    reasons.append("② " + (supply.get("headline") or supply.get("summary") or ""))
    # ③ 체력
    reasons.append("③ " + (breadth.get("summary") or ""))
    # ④ 레이더
    reasons.append(f"④ 차트 레이더 — 하락 전환 {radar.get('warn_total', 0)}종목 vs "
                   f"상승 전환 {radar.get('catch_total', 0)}종목(유니버스 {radar.get('scanned', 0)}종목 최근 "
                   f"{WINDOW_BARS}봉)")
    # ⑤ 뉴스·이슈
    reasons.append(news.get("headline") or "⑤ 뉴스·이슈 — 중립")
    headline = {
        2: "추세 전환·급락 위험 — 방어 우선",
        1: "초기 경계 — 추세 전환 신호 일부 발생",
        0: "안정(정상) — 추세 전환 신호 없음",
    }[level]
    return {
        "level": level, "label": LEVEL_LABEL[level], "headline": headline,
        "score": score, "reasons": reasons, "levels": lv, "weights": w,
        "direction": _overall_direction(level, score, leading, supply, breadth, radar, news),
        "signals": [
            {"key": "leading", "name": "① 해외 선행", "level": leading["level"],
             "label": leading["label"], "score": int(round(_scores["leading"])),
             "summary": leading.get("summary") or ""},
            {"key": "supply", "name": "② 수급 변곡", "level": supply["level"],
             "label": supply["label"], "score": int(round(_scores["supply"])),
             "summary": supply.get("summary") or ""},
            {"key": "breadth", "name": "③ 시장 체력", "level": breadth["level"],
             "label": breadth["label"], "score": int(round(_scores["breadth"])),
             "summary": breadth.get("summary") or ""},
            {"key": "radar", "name": "④ 차트 레이더", "level": radar["level"],
             "label": radar["label"], "score": int(round(_scores["radar"])),
             "summary": f"하락 전환 {radar.get('warn_total', 0)} · 상승 전환 {radar.get('catch_total', 0)}"},
            {"key": "news", "name": "⑤ 뉴스·이슈", "level": lv["news"],
             "label": LEVEL_LABEL[lv["news"]],
             "score": news.get("score") if isinstance(news.get("score"), int) else 50,
             "summary": news.get("summary") or "",
             "headlines": news.get("items") or []},
        ],
        "signal_scores": {k: round(v, 1) for k, v in _scores.items()},
    }


def build(fx: Optional[Dict[str, Any]] = None, supply: Optional[Dict[str, Any]] = None,
          stocks: Optional[Sequence[Dict[str, Any]]] = None,
          indices: Optional[Sequence[Dict[str, Any]]] = None,
          sectors: Optional[Dict[str, Any]] = None,
          news: Optional[Dict[str, Any]] = None,
          history_path: Optional[str] = None,
          prev_reversal: Optional[Dict[str, Any]] = None,
          warn=None) -> Dict[str, Any]:
    fx = fx or {}
    supply = supply or {}
    stocks = stocks or []
    indices = indices or []

    overseas = collect_overseas(warn=warn)
    fx_item = next((x for x in (fx.get("items") or []) if x.get("key") == "USDKRW"), None)
    fx_view = None
    if fx_item:
        fx_view = {"key": "USDKRW", "name": "원/달러 환율", "symbol": fx_item.get("symbol"),
                   "value": fx_item.get("value"), "change": fx_item.get("change"),
                   "change_pct": fx_item.get("change_pct"), "unit": "원", "digits": 2,
                   "spark": (fx_item.get("spark") or [])[-12:], "asof": fx_item.get("asof"),
                   "available": fx_item.get("value") is not None}

    g = _grade_overseas(overseas["items"])
    levels = g["levels"]
    notes = g["notes"]
    for it in overseas["items"]:
        it["level"] = levels.get(it["key"], 0)
        it["label"] = LEVEL_LABEL[it["level"]]
        if it.get("available"):
            it["note"] = notes.get(it["key"], "")
    fx_level, fx_note = _grade_fx(fx_view)
    if fx_view:
        fx_view["level"] = fx_level
        fx_view["label"] = LEVEL_LABEL[fx_level]
        fx_view["note"] = fx_note
    lead_level = max([levels.get(k, 0) for k in ("ES_F", "NQ_F", "VIX")] + [fx_level])
    avail_n = sum(1 for i in overseas["items"] if i.get("available")) + (1 if fx_view else 0)
    lead_summary = " · ".join([notes[k] for k in ("ES_F", "NQ_F", "VIX") if k in notes] + [fx_note]) \
        if avail_n else "해외 선행 지표를 모두 받지 못했습니다"
    if avail_n and avail_n < 4:
        lead_summary += f" ({avail_n}/4개 지표만 확인)"
    leading = {
        "level": lead_level, "label": LEVEL_LABEL[lead_level],
        "items": overseas["items"], "fx": fx_view,
        "available": avail_n, "summary": lead_summary,
        "source": "Yahoo Finance 선물·변동성 최신 체결가 + fx(원/달러)",
    }
    leading["direction"] = _lead_direction(lead_level, overseas["items"], fx_view)

    sup = build_supply(supply)
    # 헤드라인(② 근거 한 줄)
    f_spot = next((x for x in sup["items"] if x["key"] == "foreign_spot"), {})
    prog = next((x for x in sup["items"] if x["key"] == "program"), {})
    bits = []
    if f_spot.get("value") is not None:
        bits.append(f"외국인 현물 {f_spot['value']:+,.0f}억"
                    + ("(매도 전환)" if f_spot.get("flip") else ""))
    f_fut = next((x for x in sup["items"] if x["key"] == "foreign_futures"), {})
    if f_fut.get("value") is not None:
        bits.append(f"선물 {f_fut['value']:+,.0f}계약")
    if prog.get("value") is not None:
        bits.append(f"프로그램 {prog['value']:+,.0f}억")
    sup["headline"] = " · ".join(bits) + (f" — {sup['summary']}" if bits else "")

    mkt_breadth = collect_market_breadth()
    if mkt_breadth is None and warn:
        warn("추세 전환: 전 시장 등락 종목 수를 받지 못해 국내 유니버스로 대체합니다")
    breadth = build_breadth(stocks, indices, supply, mkt_breadth)
    radar = build_radar(stocks)
    ratio = (radar["warn_total"] / radar["scanned"]) if radar["scanned"] else 0.0
    if radar["warn_total"] == 0 and radar["catch_total"] == 0:
        radar["level"] = 0
    elif ratio >= 0.30 and radar["warn_total"] >= radar["catch_total"] * 0.7:
        radar["level"] = 2
    elif ratio >= 0.15:
        radar["level"] = 1
    else:
        radar["level"] = 0
    radar["warn_ratio"] = round(ratio * 100, 1)
    radar["label"] = LEVEL_LABEL[radar["level"]]
    radar["direction"] = _radar_direction(radar)

    # ⑤ 뉴스·이슈 감성 — 오늘의 주요 뉴스 헤드라인의 호재/악재 키워드 순감성(0=악재 · 100=호재)
    news_blk = build_news(news)

    overall = _overall(leading, sup, breadth, radar, news_blk)

    # 경보 카드에 넣을 3줄 핵심 근거 — 가중치가 큰 신호(수급 28 → 선행·레이더 20 → 체력 18 → 뉴스 14) 순으로,
    #   경고·주의인 신호를 먼저 고른다. 네 번째 신호는 배지와 상세 카드에서 확인한다.
    def _p(v, d=2):
        return "—" if v is None else f"{v:+.{d}f}%"

    def _f(v, d=2):
        return "—" if v is None else f"{v:,.{d}f}"

    es = next((x for x in leading["items"] if x["key"] == "ES_F"), {})
    nq = next((x for x in leading["items"] if x["key"] == "NQ_F"), {})
    vx = next((x for x in leading["items"] if x["key"] == "VIX"), {})
    fxv = leading.get("fx") or {}
    concise = {
        "leading": (f"① 해외 선행 — S&P500 선물 {_p(es.get('change_pct'))} · "
                    f"나스닥100 선물 {_p(nq.get('change_pct'))} · "
                    f"VIX {_f(vx.get('value')) if vx.get('available') else '—'} · "
                    f"원/달러 {_p(fxv.get('change_pct'))}"),
        "supply": ("② 수급 변곡 — 외국인 현물 " + _eok(f_spot.get("value"))
                   + ("(매도 전환)" if f_spot.get("flip") else "")
                   + f" · 선물 {_contract(f_fut.get('value'))} · 프로그램 {_eok(prog.get('value'))}"),
        "breadth": (f"③ 시장 체력 — 상승 {breadth['up']} vs 하락 {breadth['down']}종목"
                    f"({breadth.get('scope') or ''} ADR {breadth['adr']:.2f}), "
                    f"코스피 {_p(breadth.get('index_pct'))}"),
        "radar": (f"④ 차트 레이더 — 하락 전환 {radar['warn_total']}종목 vs "
                  f"상승 전환 {radar['catch_total']}종목"),
        "news": (f"⑤ 뉴스·이슈 — {news_blk.get('summary') or ''}"),
    }
    order = sorted(concise, key=lambda k: -overall["weights"][k])
    pick = [k for k in order if overall["levels"][k] >= 1][:3]
    for k in order:
        if len(pick) >= 3:
            break
        if k not in pick:
            pick.append(k)
    pick.sort(key=lambda k: order.index(k))
    overall["key3"] = [concise[k] for k in pick]
    overall["concise"] = concise

    # ⑤ 일자별 추이 — 확정 일봉으로 과거 날짜의 점수를 같은 규칙으로 다시 계산한 복원값
    #   과거 경고 백테스트와 같은 시계열을 쓰려고 250거래일을 한 번만 계산한다.
    recorded = recorded_from_block(prev_reversal)
    recorded.update(load_recorded_history(history_path))   # 파일에 더 최근 기록이 있으면 그것을 우선
    rows_all = _daily_scores(stocks, _axis_dates(stocks, BT_DAYS), supply, lead_rng="1y")
    history = build_history(stocks, overall, supply, recorded, rows_all=rows_all)
    history_meta = _history_summary(history)
    history_meta["recorded_days"] = sum(1 for h in history if h.get("source") == "recorded")
    history_meta["note"] = ("점수는 100점이 가장 좋은 상황(안정·분할 매집), 0점이 가장 나쁜 상황(경고·매도)입니다. "
                            "과거 점수는 그날까지의 확정 일봉으로 같은 규칙을 다시 적용한 복원값입니다. "
                            "①은 그날 한국장이 열려 있던 시점에 끝나 있던 미국 세션 종가, "
                            "②는 수급 표에 있는 날만 반영(없는 날은 나머지 신호로 환산)했고, "
                            "오늘 점수는 맨 위 종합 경보의 실시간 점수와 같습니다. "
                            "과거 20거래일은 그날의 뉴스가 남아 있지 않아 ⑤ 뉴스·이슈를 빼고 네 신호를 100%로 환산했습니다. "
                            "앞서 기록해 둔 확정 점수가 있는 날은 그 값을 그대로 씁니다.")

    # ⑥ 업종별 자금 이동 — 전면 투매인지 업종 순환매인지
    sector_flow = build_sector_flow(sectors)

    # ⑧ 오늘 장중 타임라인 — 직전 파일의 같은 날짜 스냅샷을 이어받아 한 칸 덧붙인다
    intraday = build_intraday_timeline(prev_reversal, overall, sup, breadth)

    # ⑩ 외국인 고점 매도 전환 4대 전조 — 타임라인의 직전 포인트도 함께 본다
    foreign_trap = build_foreign_trap(leading, sup, breadth, indices, stocks, intraday)

    # ⑨ 과거 '경고' 신호 백테스트 — 250거래일 점수 시계열 × 코스피 일봉
    backtest = build_backtest(rows_all, indices,
                              live={"date": dt.datetime.now(KST).date().isoformat(),
                                    "score": overall.get("score"), "level": overall.get("level"),
                                    "label": overall.get("label")})

    # ④ 레이더의 전체 종목 신호표 — 보유종목을 상위 12종목 밖이라도 빠짐없이 교차 점검하려고 함께 싣는다.
    stock_signals = radar.pop("signals", {})

    now = dt.datetime.now(KST)
    return {
        "asof": supply.get("bizdate"),
        "generated_at": now.isoformat(timespec="seconds"),
        "score_scale": SCORE_SCALE,
        "score_note": ("종합·세부 점수는 100점이 가장 좋은 상황(안정·분할 매집), 0점이 가장 나쁜 상황(경고·매도)입니다. "
                      "종합 = ① 해외 선행 20% + ② 수급 변곡 28% + ③ 시장 체력(ADR) 18% + ④ 차트 레이더 20% + ⑤ 뉴스·이슈 14% 가중 평균 — "
                      "②는 현물 45%·프로그램 비차익 35%·선물·옵션 20% 합산, ③은 ADR 1.0 기준 0~100 연속 점수입니다."),
        "interval_note": ("장중 30분~1시간 단위 갱신입니다. ①은 야후 최신 체결가, ②③은 최신 확정 거래일, "
                          "④는 일봉 최근 3봉(장중이면 오늘 장중 봉 포함), ⑤는 수집된 주요 뉴스 헤드라인 기준 — "
                          "초 단위 실시간 호가가 아닙니다."),
        "grade": overall,
        "leading": leading,
        "supply": sup,
        "breadth": breadth,
        "radar": radar,
        "news": news_blk,
        "history": history,
        "history_meta": history_meta,
        "sector_flow": sector_flow,
        "intraday_timeline": intraday,
        "foreign_trap": foreign_trap,
        "backtest": backtest,
        "stock_signals": stock_signals,
        "guide": [
            {"n": 1, "title": "해외 선행 신호", "desc": "미국 선물은 한국장보다 먼저 열려 오늘 밤 미국장 방향을 미리 보여 줍니다. "
             "VIX(공포지수)는 투자자 불안을 수치로 나타낸 값으로 20 아래면 평온, 28 위면 공포 구간입니다. "
             "선물 -1%대·VIX 22 이상·원화 급락이 겹치면 국내 개장 전부터 경계합니다."},
            {"n": 2, "title": "수급 변곡", "desc": "외국인은 현물(실제 주식)과 선물(지수 베팅)을 따로 움직입니다. 둘 다 팔면 전량 이탈, "
             "현물만 팔고 선물을 사면 '비중 축소 + 반등 보험'입니다. 프로그램 매매 중 비차익은 외국인·연기금 같은 "
             "큰손이 실제 주식 바스켓을 사고파는 진짜 방향이고, 차익은 선물·현물 가격 차를 노린 기계적 단타입니다. "
             "② 점수 = 외국인 현물 45% + 프로그램 비차익 35%(차익 제외) + 선물·옵션 20% 가중 합산이고, "
             "현물을 팔아도 선물·콜옵션을 사서 하방을 막았으면(헤지) 감점을 조금 덜어 줍니다."},
            {"n": 3, "title": "시장 내부 체력(ADR)", "desc": "ADR = 오른 종목 수 ÷ 내린 종목 수. 1.0이면 반반, 0.5면 오른 종목이 내린 종목의 절반입니다. "
             "ADR 1.0 이상이면 안정, 0.6~1.0은 주의(하락 종목이 더 많아 체감이 약한 구간), 0.6 아래는 경고(투매성 하락)로 봅니다. "
             "③ 점수는 ADR에 따라 0~100 사이에서 이어지게 계산합니다."},
            {"n": 4, "title": "차트 기술적 전환", "desc": "슈퍼트렌드 = 추세가 꺾일 때 선을 바꾸는 추세 추종 지표, "
             "VWAP = 거래량까지 반영한 그날의 평균 매입 단가, MFI(자금흐름지수) 다이버전스 = 가격은 오르는데 "
             "거래량이 식어 힘이 빠지는 신호입니다. 최근 1~3봉에 겹치면 추세 전환 확률이 높아집니다."},
            {"n": 5, "title": "뉴스·이슈 감성", "desc": "주요 뉴스 헤드라인의 호재·악재 키워드만 세어 0(악재 우위)~100(호재 우위)으로 "
             "바꿉니다. 악재 제목이 우세하면 심리도 눌린 것으로 보아 종합 점수에 14% 반영합니다. "
             "제목의 말만 보므로 문맥·반어법은 읽지 못합니다."},
        ],
    }


# --------------------------------------------------------------------------------------
# CLI — market_data.json 의 trend_reversal 블록만 다시 만든다
# --------------------------------------------------------------------------------------

def _rebuild(path: str, history_path: Optional[str] = None) -> int:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    blk = build(fx=data.get("fx"), supply=data.get("supply"), stocks=data.get("stocks"),
                indices=data.get("indices"), sectors=data.get("sectors_kr"),
                news=data.get("market_news"),
                history_path=history_path, prev_reversal=data.get("trend_reversal"),
                warn=lambda m: print("  ! " + m, file=sys.stderr))
    data["trend_reversal"] = blk
    counts = data.setdefault("meta", {}).setdefault("counts", {})
    counts["trend_grade"] = blk["grade"]["label"]
    counts["trend_score"] = blk["grade"]["score"]
    counts["trend_warn_stocks"] = blk["radar"]["warn_total"]
    counts["trend_catch_stocks"] = blk["radar"]["catch_total"]
    counts["trend_sector_mode"] = (blk.get("sector_flow") or {}).get("mode")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    record_history(blk, history_path)
    g = blk["grade"]
    it = blk.get("intraday_timeline") or {}
    bt = blk.get("backtest") or {}
    print(f"[trend] {blk['asof']} 종합 {g['label']}({g['score']}점) · 레이더 하락전환 "
          f"{blk['radar']['warn_total']} / 상승전환 {blk['radar']['catch_total']} · "
          f"업종 {(blk.get('sector_flow') or {}).get('mode')} · 추이 {len(blk.get('history') or [])}일 "
          f"({(blk.get('history_meta') or {}).get('text')}) · → {path}")
    print(f"[trend] 장중 타임라인 {it.get('date')} {it.get('count')}칸"
          + (f" (마지막 {it['last']['time']} {it['last']['score']}점)" if it.get("last") else "") +
          f" · 과거 경고 사례 {bt.get('cases')}건"
          + (f" · 5일 적중 {bt['h5']['hit']}% (아무 날 {bt['base5']['hit']}%)"
             if (bt.get("h5") or {}).get("hit") is not None and (bt.get("base5") or {}).get("hit") is not None else ""))
    ft = blk.get("foreign_trap") or {}
    print(f"[trend] 고점 매도 전조 {ft.get('count')}/{ft.get('total')} — {ft.get('headline')} "
          + " · ".join(f"{'O' if r['hit'] else 'X'} {r['title']}" for r in (ft.get("items") or [])))
    nw = blk.get("news") or {}
    print(f"[trend] ⑤ 뉴스·이슈 {nw.get('label')} {nw.get('score')}점 — {nw.get('summary')}"
          + (f" · 대표 '{((nw.get('items') or [{}])[0] or {}).get('title', '')[:40]}'" if nw.get("items") else ""))
    for r in g["reasons"]:
        print("   " + r)
    return 0


def _check(path: str) -> int:
    """계산 점검 — 기존 chart10 지표와 방향이 얼마나 맞는지, 검출 종목 수가 얼마인지."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    stocks = data.get("stocks") or []
    agree = {"supertrend": [0, 0], "vwap": [0, 0], "mfi": [0, 0]}
    for s in stocks:
        c = s.get("candles") or {}
        closes = [float(x) for x in (c.get("close") or [])]
        highs = [float(x) for x in (c.get("high") or [])]
        lows = [float(x) for x in (c.get("low") or [])]
        vols = [float(x or 0) for x in (c.get("volume") or [])]
        if len(closes) < 60:
            continue
        items = {i.get("key"): i for i in ((s.get("chart10") or {}).get("items") or [])}
        st_dir, _line = _supertrend(highs, lows, closes, 10, 3.0)
        if "supertrend" in items and st_dir[-1] is not None:
            want = "sell" if items["supertrend"].get("bias") == "sell" else "buy"
            got = "sell" if st_dir[-1] == -1 else "buy"
            agree["supertrend"][0] += 1
            agree["supertrend"][1] += int(want == got)
        vw = _vwap20(highs, lows, closes, vols, 20)
        import re as _re
        m_vw = _re.search(r"VWAP20 ([\d,.]+)", str((items.get("vwap") or {}).get("value", "")))
        if m_vw and vw[-1]:
            ref = float(m_vw.group(1).replace(",", ""))
            agree["vwap"][0] += 1
            agree["vwap"][1] += int(abs(vw[-1] - ref) / ref * 100 < 0.5)
        mfi = _mfi(highs, lows, closes, vols, 14)
        naive = [x for x in mfi[-14:] if x is not None]
        if "mfi" in items and naive:
            try:
                ref = float(str(items["mfi"].get("value", "")).split("MFI")[1].split("·")[0].strip())
            except (IndexError, ValueError):
                ref = None
            if ref is not None:
                agree["mfi"][0] += 1
                agree["mfi"][1] += int(abs(naive[-1] - ref) <= 3.0)
    for k, (n, ok) in agree.items():
        print(f"  {k}: {ok}/{n} 일치 ({ok / n * 100 if n else 0:.1f}%)")
    blk = build(fx=data.get("fx"), supply=data.get("supply"), stocks=stocks,
                indices=data.get("indices"), sectors=data.get("sectors_kr"),
                news=data.get("market_news"),
                history_path=None, warn=lambda m: None)
    print(f"  검출: 하락 전환 {blk['radar']['warn_total']} / 상승 전환 {blk['radar']['catch_total']} "
          f"(스캔 {blk['radar']['scanned']})")
    print(f"  보유종목 점검용 종목 신호표: {len(blk.get('stock_signals') or {})}종목")
    print(f"  추이: {len(blk.get('history') or [])}일 — {(blk.get('history_meta') or {}).get('text')}")
    print(f"  업종: {(blk.get('sector_flow') or {}).get('mode')} — {(blk.get('sector_flow') or {}).get('line', '')[:80]}")
    _it = blk.get("intraday_timeline") or {}
    print(f"  장중 타임라인: {_it.get('date')} {_it.get('count')}칸"
          + (" " + ", ".join(f"{p['time']} {p['score']}" for p in (_it.get("points") or [])[-6:]) if _it.get("count") else ""))
    _bt = blk.get("backtest") or {}
    if _bt.get("available"):
        print(f"  과거 경고 검증: {_bt['cases']}건 · 5일 적중 {(_bt.get('h5') or {}).get('hit')}%(아무 날 "
              f"{(_bt.get('base5') or {}).get('hit')}%) · 10일 적중 {(_bt.get('h10') or {}).get('hit')}% · "
              f"평균 낙폭 {_bt.get('mdd_avg')}% · 판정 {( _bt.get('verdict') or {}).get('label')}")
    else:
        print(f"  과거 경고 검증: {_bt.get('note')}")
    _ft = blk.get("foreign_trap") or {}
    print(f"  고점 매도 전조: {_ft.get('count')}/{_ft.get('total')} — {_ft.get('headline')}")
    for r in (_ft.get("items") or []):
        print(f"    {'O' if r['hit'] else 'X'} {r['title']}: {r['value']}")
    print(f"  등급: {blk['grade']['label']} {blk['grade']['score']}점 · "
          f"선행 {blk['leading']['level']} 수급 {blk['supply']['level']} "
          f"체력 {blk['breadth']['level']} 레이더 {blk['radar']['level']} "
          f"뉴스 {(blk.get('news') or {}).get('level')}")
    _nw = blk.get("news") or {}
    print(f"  ⑤ 뉴스·이슈 {_nw.get('label')} {_nw.get('score')}점 — {_nw.get('summary')}")
    for r in blk["grade"]["reasons"]:
        print("   " + r)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    default = os.path.join(os.path.dirname(here), "data", "market_data.json")
    ap = argparse.ArgumentParser(description="추세 전환 감지 블록 생성")
    ap.add_argument("--path", default=default)
    ap.add_argument("--check", action="store_true", help="지표 일치율·검출 수만 점검")
    ap.add_argument("--only-reversal", action="store_true",
                    help="trend_reversal 블록만 다시 만든다(기본 동작과 같음 · 명시용)")
    ap.add_argument("--history", default=None,
                    help="과거 확정 점수 누적 파일 경로(기본 data/reversal_history.json)")
    args = ap.parse_args(argv)
    return _check(args.path) if args.check else _rebuild(args.path, args.history)


if __name__ == "__main__":
    sys.exit(main())
