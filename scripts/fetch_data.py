#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
개인투자용 주식 분석 플랫폼 - 시장 데이터 수집기
================================================

외부 공개 데이터만 수집해 stock-platform/data/market_data.json 을 생성한다.

데이터 출처
-----------
1) Yahoo Finance v8 chart API      : 지수/종목 일봉 시세(시·고·저·종가·거래량), 글로벌 지표
2) Yahoo Finance v7 quote API      : 미국 종목 PER/PBR/배당수익률/시가총액 (crumb 쿠키 사용)
3) NAVER 주식 모바일 API           : 국내 지수·종목 시세, 국내 종목 PER/PBR/배당수익률,
                                     투자자별(개인/외국인/기관) 순매수, 프로그램 매매, 선물 수급

원칙
----
* 어떤 값도 만들어내지 않는다. 수집에 실패한 항목은 None 또는 누락으로 두고 warnings 에 기록한다.
* 파생 값(이동평균, RSI, MACD, 볼린저밴드, 베이시스, 유동성 온도 등)은 수집한 실제 시세로만 계산하며
  계산 방식과 한계를 JSON 과 UI 에 함께 남긴다.
* 서드파티 패키지 없이 파이썬 표준 라이브러리만 사용한다(요구사항: Python 3.9+).

사용법
------
    python3 scripts/fetch_data.py                 # data/market_data.json 갱신
    python3 scripts/fetch_data.py --verbose       # 수집 로그 상세 출력
    python3 scripts/fetch_data.py --out /tmp/x.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.cookiejar
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Sequence

# --------------------------------------------------------------------------------------
# 수집 대상 정의
# --------------------------------------------------------------------------------------

# 지수: (내부키, 표시이름, Yahoo 심볼, 시장구분, 통화)
INDICES: Sequence[Dict[str, str]] = (
    {"key": "KOSPI", "name": "코스피", "symbol": "^KS11", "market": "KR", "currency": "KRW"},
    {"key": "KOSDAQ", "name": "코스닥", "symbol": "^KQ11", "market": "KR", "currency": "KRW"},
    {"key": "SP500", "name": "S&P 500", "symbol": "^GSPC", "market": "US", "currency": "USD"},
    {"key": "NDX", "name": "나스닥 100", "symbol": "^NDX", "market": "US", "currency": "USD"},
    {"key": "SOX", "name": "필라델피아 반도체", "symbol": "^SOX", "market": "US", "currency": "USD"},
    {"key": "NASDAQ", "name": "나스닥 종합", "symbol": "^IXIC", "market": "US", "currency": "USD"},
)

# 유동성/리스크 지표: (내부키, 표시이름, Yahoo 심볼, 단위, 소수자릿수, 성격)
LIQUIDITY: Sequence[Dict[str, Any]] = (
    {"key": "US10Y", "name": "미국 10년물 국채금리", "symbol": "^TNX", "unit": "%", "digits": 3, "kind": "rate"},
    {"key": "USDKRW", "name": "달러/원 환율", "symbol": "KRW=X", "unit": "원", "digits": 2, "kind": "fx"},
    {"key": "DXY", "name": "달러 인덱스", "symbol": "DX-Y.NYB", "unit": "pt", "digits": 3, "kind": "fx"},
    {"key": "VIX", "name": "VIX(변동성)", "symbol": "^VIX", "unit": "pt", "digits": 2, "kind": "vol"},
    {"key": "GOLD", "name": "금(선물)", "symbol": "GC=F", "unit": "USD", "digits": 2, "kind": "commodity"},
    {"key": "WTI", "name": "WTI 유가(선물)", "symbol": "CL=F", "unit": "USD", "digits": 2, "kind": "commodity"},
)

# 종목 유니버스 (국내 14 / 미국 14 = 28종목)
STOCKS: Sequence[Dict[str, str]] = (
    # 국내
    {"code": "005930", "ticker": "005930.KS", "name": "삼성전자", "market": "KR", "sector": "반도체"},
    {"code": "000660", "ticker": "000660.KS", "name": "SK하이닉스", "market": "KR", "sector": "반도체"},
    {"code": "005380", "ticker": "005380.KS", "name": "현대차", "market": "KR", "sector": "자동차"},
    {"code": "000270", "ticker": "000270.KS", "name": "기아", "market": "KR", "sector": "자동차"},
    {"code": "105560", "ticker": "105560.KS", "name": "KB금융", "market": "KR", "sector": "금융"},
    {"code": "035420", "ticker": "035420.KS", "name": "NAVER", "market": "KR", "sector": "인터넷"},
    {"code": "035720", "ticker": "035720.KS", "name": "카카오", "market": "KR", "sector": "인터넷"},
    {"code": "068270", "ticker": "068270.KS", "name": "셀트리온", "market": "KR", "sector": "바이오"},
    {"code": "207940", "ticker": "207940.KS", "name": "삼성바이오로직스", "market": "KR", "sector": "바이오"},
    {"code": "012450", "ticker": "012450.KS", "name": "한화에어로스페이스", "market": "KR", "sector": "방산"},
    {"code": "329180", "ticker": "329180.KS", "name": "HD현대중공업", "market": "KR", "sector": "조선"},
    {"code": "034020", "ticker": "034020.KS", "name": "두산에너빌리티", "market": "KR", "sector": "기계"},
    {"code": "005490", "ticker": "005490.KS", "name": "POSCO홀딩스", "market": "KR", "sector": "철강"},
    {"code": "006400", "ticker": "006400.KS", "name": "삼성SDI", "market": "KR", "sector": "2차전지"},
    # 미국
    {"code": "NVDA", "ticker": "NVDA", "name": "NVIDIA", "market": "US", "sector": "반도체"},
    {"code": "AAPL", "ticker": "AAPL", "name": "Apple", "market": "US", "sector": "하드웨어"},
    {"code": "MSFT", "ticker": "MSFT", "name": "Microsoft", "market": "US", "sector": "소프트웨어"},
    {"code": "TSLA", "ticker": "TSLA", "name": "Tesla", "market": "US", "sector": "자동차"},
    {"code": "AVGO", "ticker": "AVGO", "name": "Broadcom", "market": "US", "sector": "반도체"},
    {"code": "PLTR", "ticker": "PLTR", "name": "Palantir", "market": "US", "sector": "소프트웨어"},
    {"code": "GOOGL", "ticker": "GOOGL", "name": "Alphabet", "market": "US", "sector": "인터넷"},
    {"code": "AMZN", "ticker": "AMZN", "name": "Amazon", "market": "US", "sector": "커머스"},
    {"code": "META", "ticker": "META", "name": "Meta Platforms", "market": "US", "sector": "인터넷"},
    {"code": "AMD", "ticker": "AMD", "name": "AMD", "market": "US", "sector": "반도체"},
    {"code": "TSM", "ticker": "TSM", "name": "TSMC", "market": "US", "sector": "반도체"},
    {"code": "MU", "ticker": "MU", "name": "Micron", "market": "US", "sector": "반도체"},
    {"code": "NFLX", "ticker": "NFLX", "name": "Netflix", "market": "US", "sector": "미디어"},
    {"code": "JPM", "ticker": "JPM", "name": "JPMorgan Chase", "market": "US", "sector": "금융"},
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CANDLE_DAYS = 126          # 차트용 6개월(약 126거래일)
HISTORY_KEEP = 120         # 수급 이력 보관 일수

VERBOSE = False
WARNINGS: List[str] = []


def log(msg: str) -> None:
    if VERBOSE:
        print(f"[fetch] {msg}", file=sys.stderr, flush=True)


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"[warn] {msg}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------------------

_OPENER: Optional[urllib.request.OpenerDirector] = None
_YAHOO_CRUMB: Optional[str] = None


def _opener() -> urllib.request.OpenerDirector:
    global _OPENER
    if _OPENER is None:
        cj = http.cookiejar.CookieJar()
        _OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        _OPENER.addheaders = [
            ("User-Agent", USER_AGENT),
            ("Accept", "application/json,text/plain,*/*"),
            ("Accept-Language", "ko-KR,ko;q=0.9,en;q=0.8"),
        ]
    return _OPENER


def http_get(url: str, *, timeout: int = 25, retries: int = 3,
             headers: Optional[Dict[str, str]] = None) -> Optional[bytes]:
    """GET 요청. 실패 시 지수 백오프로 재시도하고, 끝내 실패하면 None."""
    last_err: Optional[BaseException] = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=headers or {})
        try:
            with _opener().open(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise urllib.error.HTTPError(url, resp.status, "bad status", resp.headers, None)
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            # 4xx 는 재시도해도 결과가 같다(404/409 등). 단 429 는 재시도.
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:  # noqa: PERF203
            last_err = e
        time.sleep(0.8 * (attempt + 1) + random.random() * 0.3)
    log(f"GET 실패 {url} :: {last_err}")
    return None


def get_json(url: str, **kw) -> Optional[Any]:
    raw = http_get(url, **kw)
    if raw is None:
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as e:
        log(f"JSON 파싱 실패 {url} :: {e}")
        return None


def yahoo_crumb() -> Optional[str]:
    """Yahoo quote API 용 crumb(쿠키 기반) 획득."""
    global _YAHOO_CRUMB
    if _YAHOO_CRUMB:
        return _YAHOO_CRUMB
    try:
        http_get("https://fc.yahoo.com", retries=1, timeout=10)  # 쿠키(A3) 발급용, 404 정상
    except Exception:  # pragma: no cover
        pass
    raw = http_get("https://query1.finance.yahoo.com/v1/test/getcrumb", retries=2, timeout=15)
    if raw:
        crumb = raw.decode("utf-8", "replace").strip()
        if crumb and "<" not in crumb and len(crumb) < 32:
            _YAHOO_CRUMB = crumb
            return crumb
    warn("Yahoo crumb 발급 실패 — 미국 종목 밸류에이션(PER/PBR/배당) 항목은 비게 됩니다.")
    return None


# --------------------------------------------------------------------------------------
# Yahoo Finance
# --------------------------------------------------------------------------------------

def yahoo_chart(symbol: str, rng: str = "1y", interval: str = "1d") -> Optional[Dict[str, Any]]:
    """일봉 시계열 수집. 실패 시 None."""
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(symbol)}?range={rng}&interval={interval}&includePrePost=false"
    )
    data = get_json(url)
    if not data or "chart" not in data:
        return None
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        log(f"chart 결과 없음 {symbol} :: {data.get('chart', {}).get('error')}")
        return None
    r = res[0]
    meta = r.get("meta") or {}
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    opens, highs, lows, closes, vols = (q.get(k) or [] for k in ("open", "high", "low", "close", "volume"))

    rows: Optional[List[Dict[str, Any]]] = None
    last_ts = int(ts[-1]) if ts else None
    rm_price = meta.get("regularMarketPrice")
    rm_time = meta.get("regularMarketTime")

    for idx in range(len(ts) - 1, -1, -1):
        c = closes[idx] if idx < len(closes) else None
        if c is None and idx == len(ts) - 1 and rm_price is not None:
            # 마지막 봉의 종가가 아직 비어 있으면(장 마감 직후 등) Yahoo 가 준 최신 체결가로 채운다.
            c = rm_price
        if c is None:
            continue
        t = int(ts[idx])
        o = opens[idx] if idx < len(opens) and opens[idx] is not None else c
        h = highs[idx] if idx < len(highs) and highs[idx] is not None else c
        l = lows[idx] if idx < len(lows) and lows[idx] is not None else c
        v = vols[idx] if idx < len(vols) and vols[idx] is not None else 0
        if rows is None:
            rows = []
        rows.append({"t": t, "o": float(o), "h": float(h), "l": float(l),
                     "c": float(c), "v": float(v)})

    if rows:
        rows.sort(key=lambda r: r["t"])
    if not rows:
        return None
    return {"meta": meta, "rows": rows, "last_ts": last_ts}


def yahoo_quotes(symbols: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """v7 quote(배치). 미국 종목 밸류에이션 지표용. 실패 시 빈 dict."""
    crumb = yahoo_crumb()
    if not crumb:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    # 한 번에 너무 많이 넣지 않도록 10개씩 나눠 호출
    for i in range(0, len(symbols), 10):
        chunk = symbols[i:i + 10]
        url = (
            "https://query1.finance.yahoo.com/v7/finance/quote?symbols="
            + urllib.parse.quote(",".join(chunk))
            + "&crumb=" + urllib.parse.quote(crumb)
        )
        data = get_json(url, retries=2)
        if not data:
            continue
        for q in (data.get("quoteResponse") or {}).get("result") or []:
            out[q.get("symbol")] = q
    return out


# --------------------------------------------------------------------------------------
# NAVER (국내 시세 / 수급 / 밸류에이션)
# --------------------------------------------------------------------------------------

NAVER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json",
}


def naver_json(path: str) -> Optional[Any]:
    return get_json("https://m.stock.naver.com/api" + path, headers=NAVER_HEADERS, retries=3, timeout=20)


def num(value: Any) -> Optional[float]:
    """'+11,625' / '-1.23%' / '1,111,000원' 같은 문자열을 숫자로."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "").replace("+", "")
    if s in ("", "-", "N/A", "nan", "None"):
        return None
    m = re.match(r"^-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def naver_index_basic(code: str) -> Optional[Dict[str, Any]]:
    d = naver_json(f"/index/{code}/basic")
    if not d:
        return None
    return {
        "name": d.get("stockName"),
        "close": num(d.get("closePrice")),
        "change": num(d.get("compareToPreviousClosePrice")),
        "change_pct": num(d.get("fluctuationsRatio")),
        "market_status": d.get("marketStatus"),
        "traded_at": d.get("localTradedAt"),
    }


def naver_index_integration(code: str) -> Optional[Dict[str, Any]]:
    d = naver_json(f"/index/{code}/integration")
    if not d:
        return None
    return {
        "deal": d.get("dealTrendInfo") or None,
        "program": d.get("programTrendInfo") or None,
        "traded_at": (d.get("dealTrendInfo") or {}).get("bizdate") if d.get("dealTrendInfo") else None,
        "market_status": d.get("marketStatus"),
        "month": d.get("month"),
        "close": num(d.get("closePrice")),
        "change_pct": num(d.get("fluctuationsRatio")),
    }


def krw_big(value: Any) -> Optional[float]:
    """'1,049조 4,070억' / '4조 1,218억' 같은 한국식 금액 표기를 원 단위 숫자로."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace(",", "").strip()
    total = 0.0
    matched = False
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(조|억|만)?", s):
        amount = float(m.group(1))
        unit = m.group(2)
        mult = 1.0
        if unit == "조":
            mult = 1e12
        elif unit == "억":
            mult = 1e8
        elif unit == "만":
            mult = 1e4
        total += amount * mult
        matched = True
    return total if matched else None


def naver_stock(code: str) -> Optional[Dict[str, Any]]:
    basic = naver_json(f"/stock/{code}/basic")
    integ = naver_json(f"/stock/{code}/integration")
    if not basic and not integ:
        return None
    basic = basic or {}
    integ = integ or {}
    infos = {}
    for it in integ.get("totalInfos") or []:
        infos[it.get("code")] = it.get("value")
    deals = integ.get("dealTrendInfos") or []
    consensus = integ.get("consensusInfo") or {}
    return {
        "name": basic.get("stockName") or integ.get("stockName"),
        "close": num(basic.get("closePrice")),
        "change": num(basic.get("compareToPreviousClosePrice")),
        "change_pct": num(basic.get("fluctuationsRatio")),
        "volume": num(infos.get("accumulatedTradingVolume")),
        "market_status": basic.get("marketStatus"),
        "traded_at": basic.get("localTradedAt"),
        "per": num(infos.get("per")),
        "pbr": num(infos.get("pbr")),
        "eps": num(infos.get("eps")),
        "bps": num(infos.get("bps")),
        "div_yield": num(infos.get("dividendYieldRatio")),
        "dps": num(infos.get("dividend")),
        "market_cap": krw_big(infos.get("marketValue")),
        "foreign_ratio": num(infos.get("foreignRate")),
        "high52": num(infos.get("highPriceOf52Weeks")),
        "low52": num(infos.get("lowPriceOf52Weeks")),
        "consensus": {
            "opinion": num(consensus.get("recommMean")),
            "target": num(consensus.get("priceTargetMean")),
            "date": consensus.get("createDate"),
        } if consensus else None,
        "deal": deals[0] if deals else None,
    }


# --------------------------------------------------------------------------------------
# 지표 계산 (수집한 실제 시세로부터)
# --------------------------------------------------------------------------------------

def sma(values: Sequence[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if n <= 0:
        return out
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(values: Sequence[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if not values:
        return out
    k = 2.0 / (n + 1)
    prev: Optional[float] = None
    for i, v in enumerate(values):
        if prev is None:
            if i == n - 1:
                prev = sum(values[:n]) / n
                out[i] = prev
        else:
            prev = v * k + prev * (1 - k)
            out[i] = prev
    return out


def rsi(values: Sequence[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) <= n:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, n + 1):
        d = values[i] - values[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / n, losses / n
    out[n] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1 + avg_g / avg_l)
    for i in range(n + 1, len(values)):
        d = values[i] - values[i - 1]
        avg_g = (avg_g * (n - 1) + max(d, 0.0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0.0)) / n
        out[i] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1 + avg_g / avg_l)
    return out


def macd(values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9):
    ef, es = ema(values, fast), ema(values, slow)
    line: List[Optional[float]] = []
    for a, b in zip(ef, es):
        line.append(None if (a is None or b is None) else a - b)
    valid = [x for x in line if x is not None]
    sig_valid = ema(valid, signal)
    sig: List[Optional[float]] = [None] * len(line)
    j = 0
    for i, x in enumerate(line):
        if x is not None:
            sig[i] = sig_valid[j]
            j += 1
    hist: List[Optional[float]] = [
        None if (l is None or s is None) else l - s for l, s in zip(line, sig)
    ]
    return line, sig, hist


def bollinger(values: Sequence[float], n: int = 20, k: float = 2.0):
    mid = sma(values, n)
    upper: List[Optional[float]] = [None] * len(values)
    lower: List[Optional[float]] = [None] * len(values)
    for i in range(n - 1, len(values)):
        window = values[i - n + 1:i + 1]
        m = mid[i]
        if m is None:
            continue
        var = sum((x - m) ** 2 for x in window) / n
        sd = var ** 0.5
        upper[i] = m + k * sd
        lower[i] = m - k * sd
    return upper, mid, lower


def pct(a: Optional[float], b: Optional[float], digits: int = 2) -> Optional[float]:
    if a is None or b in (None, 0):
        return None
    return round((a / b - 1) * 100, digits)


def rnd(x: Optional[float], digits: int = 2) -> Optional[float]:
    return None if x is None else round(x, digits)


def last(seq: Sequence[Optional[float]]) -> Optional[float]:
    for v in reversed(seq):
        if v is not None:
            return v
    return None


# --------------------------------------------------------------------------------------
# 기술적 지표 묶음 + 시그널 스코어
# --------------------------------------------------------------------------------------

def technical_block(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """일봉 rows 로부터 지표·추세·시그널을 계산한다."""
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    vols = [r["v"] for r in rows]

    ma5, ma20, ma60, ma120 = (sma(closes, n) for n in (5, 20, 60, 120))
    rsis = rsi(closes, 14)
    macd_line, macd_sig, macd_hist = macd(closes)
    bb_u, bb_m, bb_l = bollinger(closes, 20, 2)

    close = closes[-1]
    prev = closes[-2] if len(closes) > 1 else None
    cur = {
        "ma5": last(ma5), "ma20": last(ma20), "ma60": last(ma60), "ma120": last(ma120),
        "rsi14": last(rsis),
        "macd": last(macd_line), "macd_signal": last(macd_sig), "macd_hist": last(macd_hist),
        "bb_upper": last(bb_u), "bb_mid": last(bb_m), "bb_lower": last(bb_l),
    }

    # 이동평균 대비 위치(%)
    pos = {k: pct(close, cur[v]) for k, v in
           (("ma5", "ma5"), ("ma20", "ma20"), ("ma60", "ma60"), ("ma120", "ma120"))}

    # 이동평균 배열
    m20, m60, m120 = cur["ma20"], cur["ma60"], cur["ma120"]
    if None not in (m20, m60, m120):
        if close > m20 > m60 > m120:
            alignment = "정배열"
        elif close < m20 < m60 < m120:
            alignment = "역배열"
        elif m20 > m60:
            alignment = "단기 우위(혼조)"
        else:
            alignment = "단기 열위(혼조)"
    else:
        alignment = "산출 불가(상장/데이터 부족)"

    # 20일선 기울기(상승/하락)
    slope20 = None
    ma20_series = [x for x in ma20 if x is not None]
    if len(ma20_series) >= 6:
        base = ma20_series[-6]
        if base:
            slope20 = round((ma20_series[-1] / base - 1) * 100, 2)

    # 추세 진단
    if alignment.startswith("정배열") and (slope20 or 0) > 0:
        trend = "상승 추세(정배열)"
    elif alignment.startswith("역배열") and (slope20 or 0) < 0:
        trend = "하락 추세(역배열)"
    elif m60 and close > m60 and (slope20 or 0) > 0:
        trend = "상승 흐름(조정 후 반등)"
    elif m60 and close < m60 and (slope20 or 0) < 0:
        trend = "하락 흐름(반등 실패)"
    else:
        trend = "횡보·혼조"

    # 거래량 비율 (당일 / 직전 20일 평균)
    vol_ratio = None
    if len(vols) >= 21:
        base_vols = vols[-21:-1]
        avg20 = sum(base_vols) / len(base_vols)
        if avg20 > 0:
            vol_ratio = round(vols[-1] / avg20, 2)

    # 볼린저밴드 내 위치 (%B)
    percent_b = None
    if cur["bb_upper"] is not None and cur["bb_lower"] is not None:
        rng_ = cur["bb_upper"] - cur["bb_lower"]
        if rng_ > 0:
            percent_b = round((close - cur["bb_lower"]) / rng_ * 100, 1)

    # 지지/저항: 최근 20·60거래일 스윙 저점/고점
    support1 = min(lows[-20:]) if len(lows) >= 20 else min(lows)
    support2 = min(lows[-60:]) if len(lows) >= 60 else min(lows)
    resist1 = max(highs[-20:]) if len(highs) >= 20 else max(highs)
    resist2 = max(highs[-60:]) if len(highs) >= 60 else max(highs)

    # 52주 고저 대비
    high52 = max(highs)
    low52 = min(lows)

    # ---- 시그널 스코어 (기술적 지표 합성) ----
    score = 0.0
    reasons: List[str] = []
    r = cur["rsi14"]
    if r is not None:
        if r <= 30:
            score += 2.0
            reasons.append(f"RSI {r:.1f} 과매도")
        elif r <= 40:
            score += 1.0
            reasons.append(f"RSI {r:.1f} 약세권")
        elif r >= 70:
            score -= 2.0
            reasons.append(f"RSI {r:.1f} 과매수")
        elif r >= 60:
            score -= 0.5
            reasons.append(f"RSI {r:.1f} 강세권")
    h = cur["macd_hist"]
    if h is not None:
        if h > 0:
            score += 1.0
            reasons.append("MACD 히스토그램 양전")
        else:
            score -= 1.0
            reasons.append("MACD 히스토그램 음전")
    hist_series = [x for x in macd_hist if x is not None]
    if len(hist_series) >= 4:
        if hist_series[-1] > 0 >= hist_series[-2]:
            score += 1.0
            reasons.append("MACD 골든크로스 발생")
        elif hist_series[-1] < 0 <= hist_series[-2]:
            score -= 1.0
            reasons.append("MACD 데드크로스 발생")
    if m20 and m60:
        if close > m20 > m60:
            score += 1.0
            reasons.append("주가·20일선 > 60일선")
        elif close < m20 < m60:
            score -= 1.0
            reasons.append("주가·20일선 < 60일선")
    if percent_b is not None:
        if percent_b <= 0:
            score += 1.5
            reasons.append("볼린저 하단 이탈")
        elif percent_b >= 100:
            score -= 1.5
            reasons.append("볼린저 상단 돌파")
    if vol_ratio is not None and prev is not None:
        if vol_ratio >= 1.5:
            if close > prev:
                score += 0.5
                reasons.append(f"거래량 {vol_ratio:.1f}배 동반 상승")
            elif close < prev:
                score -= 0.5
                reasons.append(f"거래량 {vol_ratio:.1f}배 동반 하락")

    if score >= 3.5:
        signal, grade = "강한 매수", 5
    elif score >= 1.5:
        signal, grade = "분할 매수", 4
    elif score > -1.5:
        signal, grade = "관망", 3
    elif score > -3.5:
        signal, grade = "분할 매도", 2
    else:
        signal, grade = "매도", 1

    return {
        "close": rnd(close),
        "prev_close": rnd(prev),
        "change": rnd(closes[-1] - prev) if prev is not None else None,
        "change_pct": pct(closes[-1], prev),
        "ma": {k: rnd(v) for k, v in cur.items() if k.startswith("ma") and k != "macd"},
        "ma_position_pct": pos,
        "ma_alignment": alignment,
        "ma20_slope_pct": slope20,
        "rsi14": rnd(cur["rsi14"], 1),
        "macd": {k: rnd(cur[k], 3) for k in ("macd", "macd_signal", "macd_hist")},
        "bollinger": {
            "upper": rnd(cur["bb_upper"]), "mid": rnd(cur["bb_mid"]),
            "lower": rnd(cur["bb_lower"]), "percent_b": percent_b,
        },
        "volume_ratio": vol_ratio,
        "volume_avg20": round(sum(vols[-21:-1]) / 20) if len(vols) >= 21 else None,
        "support": {"s1": rnd(support1), "s2": rnd(support2)},
        "resistance": {"r1": rnd(resist1), "r2": rnd(resist2)},
        "high52": rnd(high52),
        "low52": rnd(low52),
        "from_high52_pct": pct(close, high52),
        "trend": trend,
        "signal": {"label": signal, "grade": grade, "score": rnd(score, 2),
                   "reasons": reasons[:6]},
        "spark": [rnd(c) for c in closes[-60:]],
    }


def candles_for_chart(rows: List[Dict[str, Any]], days: int = CANDLE_DAYS) -> Dict[str, Any]:
    """차트용 압축 일봉(최근 days 거래일)."""
    sel = rows[-days:]
    return {
        "time": [r["t"] for r in sel],
        "open": [rnd(r["o"]) for r in sel],
        "high": [rnd(r["h"]) for r in sel],
        "low": [rnd(r["l"]) for r in sel],
        "close": [rnd(r["c"]) for r in sel],
        "volume": [round(r["v"]) for r in sel],
    }


# --------------------------------------------------------------------------------------
# 수집 단계
# --------------------------------------------------------------------------------------

def collect_indices() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for spec in INDICES:
        ch = yahoo_chart(spec["symbol"], "2y")
        if not ch:
            warn(f"지수 {spec['name']}({spec['symbol']}) 시세 수집 실패")
            continue
        rows = ch["rows"]
        tech = technical_block(rows)
        out.append({
            "key": spec["key"], "name": spec["name"], "symbol": spec["symbol"],
            "market": spec["market"], "currency": spec["currency"],
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "close": tech["close"], "prev_close": tech["prev_close"],
            "change": tech["change"], "change_pct": tech["change_pct"],
            "ma": tech["ma"], "ma_position_pct": tech["ma_position_pct"],
            "rsi14": tech["rsi14"], "macd": tech["macd"],
            "trend": tech["trend"], "ma_alignment": tech["ma_alignment"],
            "ma20_slope_pct": tech["ma20_slope_pct"],
            "bollinger": tech["bollinger"], "volume_ratio": tech["volume_ratio"],
            "high52": tech["high52"], "low52": tech["low52"],
            "from_high52_pct": tech["from_high52_pct"],
            "support": tech["support"], "resistance": tech["resistance"],
            "signal": tech["signal"], "spark": tech["spark"],
            "candles": candles_for_chart(rows),
        })
        log(f"지수 수집 {spec['key']} {tech['close']} ({tech['change_pct']}%)")
    return out


def collect_liquidity() -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for spec in LIQUIDITY:
        ch = yahoo_chart(spec["symbol"], "1y")
        if not ch:
            warn(f"유동성 지표 {spec['name']}({spec['symbol']}) 수집 실패")
            continue
        rows = ch["rows"]
        closes = [r["c"] for r in rows]
        cur = closes[-1]
        prev = closes[-2] if len(closes) > 1 else None
        chg20 = pct(cur, closes[-21]) if len(closes) > 21 else None
        d20 = round(cur - closes[-21], 4) if len(closes) > 21 else None
        items.append({
            "key": spec["key"], "name": spec["name"], "symbol": spec["symbol"],
            "unit": spec["unit"], "kind": spec["kind"], "digits": spec["digits"],
            "value": rnd(cur, spec["digits"]),
            "change": rnd(cur - prev, spec["digits"]) if prev is not None else None,
            "change_pct": pct(cur, prev),
            "change_20d": rnd(d20, spec["digits"]) if spec["kind"] == "rate" else chg20,
            "change_20d_type": "pp" if spec["kind"] == "rate" else "%",
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "spark": [rnd(c, spec["digits"]) for c in closes[-60:]],
        })
        log(f"유동성 {spec['key']} {cur}")

    temp = liquidity_temperature(items)
    return {
        "indicators": items,
        "temperature": temp,
        "note": ("유동성 온도는 미국 10년물 금리·달러인덱스·달러/원·VIX·금·유가의 최근 20거래일 변화와 "
                 "VIX 절대수준을 가중 합산한 자체 산식(참고용)입니다. 투자 판단의 근거로 쓰기 위한 "
                 "정량 모델이 아니며, 원천 데이터의 기준시각은 각 지표의 asof를 따릅니다."),
    }


def liquidity_temperature(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """수집된 지표로만 계산하는 유동성 온도(참고용)."""
    by = {i["key"]: i for i in items}

    def clamp(x: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, x))

    score = 0.0
    components: List[Dict[str, Any]] = []

    t = by.get("US10Y")
    if t and t.get("change_20d") is not None:
        s = clamp(-t["change_20d"] * 100, -25, 25)   # 금리 0.1%p 상승 → -10점
        score += s
        components.append({"key": "US10Y", "name": t["name"], "score": round(s, 1),
                           "detail": f"20거래일 {t['change_20d']:+.2f}%p"})

    d = by.get("DXY")
    if d and d.get("change_20d") is not None:
        s = clamp(-d["change_20d"] * 8, -20, 20)
        score += s
        components.append({"key": "DXY", "name": d["name"], "score": round(s, 1),
                           "detail": f"20거래일 {d['change_20d']:+.2f}%"})

    k = by.get("USDKRW")
    if k and k.get("change_20d") is not None:
        s = clamp(-k["change_20d"] * 8, -15, 15)     # 원화 약세 = 긴축적
        score += s
        components.append({"key": "USDKRW", "name": k["name"], "score": round(s, 1),
                           "detail": f"20거래일 {k['change_20d']:+.2f}%"})

    v = by.get("VIX")
    if v:
        s = clamp((18 - v["value"]) * 1.5, -20, 15)  # VIX 18 기준선
        score += s
        components.append({"key": "VIX", "name": v["name"], "score": round(s, 1),
                           "detail": f"현재 {v['value']}"})

    g = by.get("GOLD")
    if g and g.get("change_20d") is not None:
        s = clamp(-g["change_20d"] * 3, -10, 10)     # 안전자산 선호 = 위험회피
        score += s
        components.append({"key": "GOLD", "name": g["name"], "score": round(s, 1),
                           "detail": f"20거래일 {g['change_20d']:+.2f}%"})

    o = by.get("WTI")
    if o and o.get("change_20d") is not None:
        s = clamp(-o["change_20d"] * 2, -10, 10)     # 유가 급등 = 물가·긴축 압력
        score += s
        components.append({"key": "WTI", "name": o["name"], "score": round(s, 1),
                           "detail": f"20거래일 {o['change_20d']:+.2f}%"})

    score = round(clamp(score, -100, 100), 1)
    if score >= 15:
        level, tone = "완화", "risk-on"
    elif score <= -15:
        level, tone = "긴축", "risk-off"
    else:
        level, tone = "중립", "neutral"

    strongest = sorted(components, key=lambda c: abs(c["score"]), reverse=True)[:3]
    return {
        "level": level, "tone": tone, "score": score,
        "components": components,
        "drivers": strongest,
        "summary": ("0 기준 ±15점 구간을 중립으로 보고, +15 이상 완화 / -15 이하 긴축으로 표시합니다."),
    }


def _supply_row(deal: Optional[Dict[str, Any]], unit: str) -> Optional[Dict[str, Any]]:
    if not deal:
        return None
    return {
        "personal": rnd(num(deal.get("personalValue")), 1),
        "foreign": rnd(num(deal.get("foreignValue")), 1),
        "institution": rnd(num(deal.get("institutionalValue")), 1),
        "unit": unit,
        "bizdate": deal.get("bizdate"),
    }


def collect_supply(prev_history: List[Dict[str, Any]]) -> Dict[str, Any]:
    """국내 현물·선물 수급 + 프로그램 매매. NAVER 공개 API 기준."""
    kospi = naver_index_integration("KOSPI")
    kosdaq = naver_index_integration("KOSDAQ")
    kpi200 = naver_index_integration("KPI200")
    fut = naver_index_integration("FUT")
    fut_basic = naver_index_basic("FUT")
    spot_basic = naver_index_basic("KPI200")

    spot = {
        "KOSPI": _supply_row((kospi or {}).get("deal"), "억원"),
        "KOSDAQ": _supply_row((kosdaq or {}).get("deal"), "억원"),
    }
    if spot["KOSPI"] is None:
        warn("코스피 투자자별 순매수 수집 실패")
    if spot["KOSDAQ"] is None:
        warn("코스닥 투자자별 순매수 수집 실패")

    fut_row = _supply_row((fut or {}).get("deal"), "계약")
    spot_fut_index = {
        "futures_close": (fut_basic or {}).get("close"),
        "futures_change_pct": (fut_basic or {}).get("change_pct"),
        "spot_close": (spot_basic or {}).get("close"),
        "spot_change_pct": (spot_basic or {}).get("change_pct"),
    }
    basis = None
    if spot_fut_index["futures_close"] is not None and spot_fut_index["spot_close"]:
        basis = round(spot_fut_index["futures_close"] - spot_fut_index["spot_close"], 2)

    program = {}
    for market, src in (("KOSPI", kospi), ("KOSDAQ", kosdaq)):
        p = (src or {}).get("program")
        if p:
            program[market] = {
                "arbitrage": rnd(num(p.get("indexDifferenceReal")), 1),
                "non_arbitrage": rnd(num(p.get("indexBiDifferenceReal")), 1),
                "total": rnd(num(p.get("indexTotalReal")), 1),
                "unit": "억원",
                "bizdate": p.get("bizdate"),
            }
    if not program:
        warn("프로그램 매매(차익/비차익) 수집 실패")

    bizdate = None
    for row in (spot.get("KOSPI"), spot.get("KOSDAQ"), fut_row):
        if row and row.get("bizdate"):
            bizdate = row["bizdate"]
            break

    # 일별 이력 누적(매 실행 시 하루씩 쌓임) — 기존 파일 내용에 오늘 관측치를 upsert
    history = [h for h in prev_history if isinstance(h, dict)]
    if bizdate and (spot.get("KOSPI") or spot.get("KOSDAQ") or fut_row):
        entry = {
            "date": bizdate,
            "kospi": spot.get("KOSPI"),
            "kosdaq": spot.get("KOSDAQ"),
            "futures": fut_row,
            "program_kospi": program.get("KOSPI"),
            "program_kosdaq": program.get("KOSDAQ"),
        }
        history = [h for h in history if h.get("date") != bizdate]
        history.append(entry)
        history.sort(key=lambda h: h.get("date") or "")
        history = history[-HISTORY_KEEP:]

    return {
        "bizdate": bizdate,
        "spot": spot,
        "futures": {
            "market": "코스피200 선물",
            "flow": fut_row,
            "close": spot_fut_index["futures_close"],
            "change_pct": spot_fut_index["futures_change_pct"],
            "spot_index": spot_fut_index["spot_close"],
            "basis": basis,
            "basis_pct": rnd(basis / spot_fut_index["spot_close"] * 100, 3)
            if (basis is not None and spot_fut_index["spot_close"]) else None,
            "spot_supply": _supply_row((kpi200 or {}).get("deal"), "억원"),
            "contract_month": (fut or {}).get("month"),
            "spot_index_asof": (fut or {}).get("traded_at"),
        },
        "program": program,
        "history": history,
        "limits": [
            "현물 수급(개인/외국인/기관 순매수)은 NAVER 금융 공개 API가 제공하는 최신 확정 거래일 값입니다(단위: 억원).",
            "선물 수급은 코스피200 선물 투자자별 순매수 계약수이며, 코스피200 현물지수 수급은 별도 항목(spot_supply)으로 표시합니다.",
            "베이시스는 '코스피200 선물 종가 − 코스피200 현물지수 종가'로 계산한 단순 차이입니다(이론가·조정 베이시스 아님).",
            "선물 미결제약정·투자자별 만기 구조·장중 수급은 공개 API로 제공되지 않아 수집하지 않습니다(추정치 생성 없음).",
            "일별 수급 이력은 이 스크립트가 실행될 때마다 하루씩 누적되므로, 최초 실행 시에는 1일치만 존재합니다.",
        ],
    }


def collect_stocks() -> List[Dict[str, Any]]:
    us_symbols = [s["ticker"] for s in STOCKS if s["market"] == "US"]
    us_quotes = yahoo_quotes(us_symbols)
    if not us_quotes:
        warn("미국 종목 밸류에이션(PER/PBR/배당) 일괄 조회 실패")

    out: List[Dict[str, Any]] = []
    for spec in STOCKS:
        row: Dict[str, Any] = {
            "code": spec["code"], "ticker": spec["ticker"], "name": spec["name"],
            "market": spec["market"], "sector": spec.get("sector"),
        }

        # 1) 가격·지표: Yahoo 일봉
        ch = yahoo_chart(spec["ticker"], "1y")
        if not ch and spec["market"] == "KR" and spec["ticker"].endswith(".KS"):
            alt = spec["ticker"][:-3] + ".KQ"
            ch = yahoo_chart(alt, "1y")
            if ch:
                row["ticker"] = alt
        if not ch:
            warn(f"종목 {spec['name']}({spec['ticker']}) 시세 수집 실패 — 목록에서 제외")
            continue
        tech = technical_block(ch["rows"])
        row.update({k: tech[k] for k in (
            "close", "prev_close", "change", "change_pct", "ma", "ma_position_pct",
            "ma_alignment", "ma20_slope_pct", "rsi14", "macd", "bollinger",
            "volume_ratio", "volume_avg20", "support", "resistance", "high52", "low52",
            "from_high52_pct", "trend", "signal", "spark",
        )})
        row["candles"] = candles_for_chart(ch["rows"])
        row["asof"] = dt.datetime.fromtimestamp(
            ch["rows"][-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds")

        # 2) 밸류에이션
        if spec["market"] == "KR":
            nv = naver_stock(spec["code"])
            if nv:
                row["name"] = nv.get("name") or row["name"]
                row["per"] = nv.get("per")
                row["pbr"] = nv.get("pbr")
                row["div_yield"] = nv.get("div_yield")
                row["eps"] = nv.get("eps")
                row["bps"] = nv.get("bps")
                row["dps"] = nv.get("dps")
                row["market_cap"] = nv.get("market_cap")
                row["foreign_ratio"] = nv.get("foreign_ratio")
                deal = nv.get("deal") or {}
                row["supply"] = {
                    "foreign": rnd(num(deal.get("foreignerPureBuyQuant")), 0),
                    "institution": rnd(num(deal.get("organPureBuyQuant")), 0),
                    "personal": rnd(num(deal.get("individualPureBuyQuant")), 0),
                    "unit": "주",
                    "bizdate": deal.get("bizdate"),
                } if deal else None
                row["consensus"] = nv.get("consensus")
                if nv.get("high52") and nv.get("low52"):
                    row["high52"], row["low52"] = nv["high52"], nv["low52"]
                # 국내 종목은 NAVER(국내 원천)의 확정 종가를 대표값으로 쓴다.
                nv_close = nv.get("close")
                if nv_close:
                    if row.get("close") and abs(nv_close / row["close"] - 1) > 0.001:
                        row["close_source_note"] = (
                            f"Yahoo 일봉 {row['close']:,.0f} / NAVER 종가 {nv_close:,.0f} — "
                            "표시·지표는 NAVER 종가 기준, 일봉 차트 마지막 봉은 NAVER 종가로 보정"
                        )
                    row["close"] = nv_close
                    row["change"] = nv.get("change")
                    row["change_pct"] = nv.get("change_pct")
                    row["quote_source"] = "NAVER"
                    if row["candles"]["close"]:
                        row["candles"]["close"][-1] = nv_close
                    if row["spark"]:
                        row["spark"][-1] = nv_close
                    if nv.get("volume") and row["candles"]["volume"]:
                        vol_day = nv["volume"]
                        row["candles"]["volume"][-1] = round(vol_day)
                        if row.get("volume_avg20"):
                            row["volume_ratio"] = round(vol_day / row["volume_avg20"], 2)
                    if nv.get("high52"):
                        row["from_high52_pct"] = pct(nv_close, nv["high52"])
                    for k in ("ma5", "ma20", "ma60", "ma120"):
                        if row["ma"].get(k):
                            row["ma_position_pct"][k] = pct(nv_close, row["ma"][k])
            else:
                warn(f"종목 {spec['name']} 국내 밸류에이션 수집 실패")
        else:
            q = us_quotes.get(spec["ticker"]) or {}
            row["per"] = rnd(q.get("trailingPE"), 2)
            row["pbr"] = rnd(q.get("priceToBook"), 2)
            row["div_yield"] = rnd(q.get("dividendYield"), 2)   # Yahoo 는 % 단위
            row["market_cap"] = q.get("marketCap")
            row["eps"] = rnd(q.get("epsTrailingTwelveMonths"), 2)
            row["quote_source"] = "Yahoo"
            if q.get("regularMarketPrice"):
                row["close"] = rnd(q["regularMarketPrice"])
                row["change_pct"] = rnd(q.get("regularMarketChangePercent"), 2)
                row["change"] = rnd(q.get("regularMarketChange"), 2)
            if q.get("regularMarketPrice") and row.get("close"):
                if abs(q["regularMarketPrice"] / row["close"] - 1) > 0.001:
                    row["close_source_note"] = (
                        f"Yahoo quote {q['regularMarketPrice']} / chart {row['close']} — 원천 간 차이"
                    )

        # 3) 스크리너 태그
        row["tags"] = screen_tags(row)
        out.append(row)
        log(f"종목 수집 {row['name']} {row['close']} ({row['change_pct']}%)")

    return out


def screen_tags(s: Dict[str, Any]) -> List[str]:
    """조건 필터용 태그(모두 수집·계산된 값 기준)."""
    tags: List[str] = []
    per, pbr, dy = s.get("per"), s.get("pbr"), s.get("div_yield")
    if per is not None and 0 < per <= 10:
        tags.append("저평가")
    if pbr is not None and 0 < pbr <= 1:
        tags.append("PBR 1배 이하")
    if dy is not None and dy >= 3:
        tags.append("고배당")
    r = s.get("rsi14")
    if r is not None and r <= 30:
        tags.append("과매도")
    if r is not None and r >= 70:
        tags.append("과매수")
    if s.get("ma_alignment") == "정배열":
        tags.append("정배열")
    if s.get("ma_alignment") == "역배열":
        tags.append("역배열")
    m = s.get("macd") or {}
    if m.get("macd") is not None and m.get("macd_signal") is not None:
        if m["macd"] > m["macd_signal"]:
            tags.append("MACD 상향")
        else:
            tags.append("MACD 하향")
    vr = s.get("volume_ratio")
    if vr is not None and vr >= 1.5:
        tags.append("거래량 급증")
    fh = s.get("from_high52_pct")
    if fh is not None and fh <= -30:
        tags.append("고점 대비 -30%")
    return tags


# --------------------------------------------------------------------------------------
# 메인
# --------------------------------------------------------------------------------------

def load_previous(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def main(argv: Optional[Sequence[str]] = None) -> int:
    global VERBOSE
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="시장 데이터 수집 → market_data.json")
    ap.add_argument("--out", default=os.path.join(project, "data", "market_data.json"))
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    VERBOSE = bool(args.verbose)

    started = dt.datetime.now(dt.timezone.utc)
    prev = load_previous(args.out)
    prev_history = (prev.get("supply") or {}).get("history") or []

    print(f"[fetch] 수집 시작 {started.astimezone().isoformat(timespec='seconds')}")
    indices = collect_indices()
    liquidity = collect_liquidity()
    supply = collect_supply(prev_history)
    stocks = collect_stocks()

    now_local = dt.datetime.now().astimezone()
    data = {
        "meta": {
            "generated_at": now_local.isoformat(timespec="seconds"),
            "generated_at_utc": started.isoformat(timespec="seconds"),
            "data_date": supply.get("bizdate"),
            "timezone": "Asia/Seoul",
            "collector": "stock-platform/scripts/fetch_data.py",
            "sources": [
                {"name": "Yahoo Finance chart/v8 API", "use": "지수·종목 일봉, 글로벌 지표"},
                {"name": "Yahoo Finance quote/v7 API", "use": "미국 종목 PER/PBR/배당수익률/시총"},
                {"name": "NAVER 주식 공개 API", "use": "국내 지수·종목 시세, 국내 PER/PBR/배당, 투자자별 수급, 프로그램 매매, 선물"},
            ],
            "counts": {
                "indices": len(indices),
                "stocks": len(stocks),
                "liquidity": len(liquidity["indicators"]),
                "supply_spot_markets": sum(1 for v in supply["spot"].values() if v),
                "supply_history_days": len(supply["history"]),
            },
            "warnings": WARNINGS,
        },
        "indices": indices,
        "liquidity": liquidity,
        "supply": supply,
        "stocks": stocks,
        "disclaimer": ("본 화면의 수치와 시그널은 공개 시장 데이터를 기술적으로 계산한 참고 자료이며, "
                       "투자 자문·권유가 아닙니다. 데이터는 지연·오류·결측이 있을 수 있고, 투자 판단과 "
                       "그 결과의 책임은 투자자 본인에게 있습니다."),
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    size = os.path.getsize(args.out)
    print(f"[fetch] 완료 {args.out} ({size/1024:.1f} KB)")
    print(f"[fetch] 지수 {len(indices)} / 종목 {len(stocks)} / 유동성 {len(liquidity['indicators'])} / "
          f"수급 기준일 {supply.get('bizdate')} (이력 {len(supply['history'])}일)")
    if WARNINGS:
        print(f"[fetch] 경고 {len(WARNINGS)}건:")
        for w in WARNINGS:
            print(f"        - {w}")
    return 0 if indices and stocks else 1


if __name__ == "__main__":
    sys.exit(main())
