#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""미국 장단기 금리차(10Y−2Y) vs S&P 500 · 코스피 — 채권 탭 장기 시계열.

무엇을 만드나
-------------
`data/us_spread_series.json` (= `market_data.json` 의 `us_spread_series`)
  · `series` — 2000년 1월부터의 **월별** 3계열 (완료된 달까지만, 지수는 그 달 마지막 거래일)
  · `daily`  — 최근 5년의 **일별** 3계열 (주 단위는 화면(app.js)에서 그 주 마지막
               거래일 기준으로 묶어 만든다)

계열
----
· 미국 장단기 금리차(10Y−2Y, %p)  — FRED `T10Y2Y` 일별(1976~). 월별은 그 달 일별 값의 평균.
· S&P 500                         — Yahoo `^GSPC` 일별 종가. 월별은 그 달 마지막 거래일 종가.
· 코스피                           — Yahoo `^KS11` 일별 종가. 월별은 그 달 마지막 거래일 종가.

지수를 일별로만 받아 월별을 직접 접는 이유
----------------------------------------
Yahoo 의 `interval=1mo` 봉은 `^KS11` 에서 **달 이름표가 한 달 밀려** 온다
(2026-12 확인: 2026-06 봉 종가 = 2026-07 마지막 거래일 종가). 또 `range=max` 월봉은
40년치를 169개만 준다. 그래서 두 지수 모두 `period1·period2` 를 직접 지정한 **일봉**을
받아, 달 마지막 거래일 값을 월별로 접는다(6,700여 봉, 한 번의 호출).

축(날짜) 규칙
-------------
일·주 단위 날짜 축은 **미국 거래일**(FRED 금리차 날짜 ∪ S&P 500 일봉)이다.
금리차는 미국 채권 시장 지표라 축을 미국 달력에 맞추고, 코스피는 그 시점까지의
마지막 종가를 유지한다(한국 휴장일). 채권 시장만 쉰 날(주식은 개장)이나 금리차
공표가 하루 늦은 날은 금리차를 직전 확정치로 유지해 선이 끊기지 않게 한다.

한계(화면에도 그대로 적는다)
---------------------------
· 금리차는 FRED 가 공표하는 **확정 일별 종가**다. 채권 탭 위쪽의 실시간 호가(CNBC
  Tradeweb) 10년−2년과는 발표 시점·원천이 달라 소수점 둘째 자리에서 어긋날 수 있다.
· 지수는 종가 기준이고, 마지막 날은 수집 시각에 따라 장중 값일 수 있다.
· S&P 500 은 1957년, 코스피는 1996년 시작이라 2000년 이후만 다룬다.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

import fetch_data as F

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
# FRED 는 브라우저 UA 로 오는 요청을 봇으로 보고 응답하지 않는다(2026-12 확인). 앱 UA 로 부른다.
FRED_HEADERS = {"User-Agent": "StockInsight/1.0 (semin0147@gmail.com)", "Accept": "text/csv,*/*"}
YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockInsight/1.0)", "Accept": "application/json"}

SPREAD_ID = "T10Y2Y"             # 10-Year Treasury Constant Maturity Minus 2-Year, %p
SP500 = "^GSPC"
KOSPI = "^KS11"

START_YEAR = 2000                # 지수·금리차를 함께 볼 수 있는 시작 해
DAILY_YEARS = 5                  # 일·주 단위로 보여 줄 기간


# ----------------------------------------------------------------------------- 날짜 도우미

def _d(s: str) -> dt.date:
    return dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def _dstr(day: dt.date) -> str:
    return day.strftime("%Y-%m-%d")


def _mk(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def _shift(month: str, back: int) -> str:
    y, m = int(month[:4]), int(month[5:7])
    n = y * 12 + (m - 1) - back
    return _mk(n // 12, n % 12 + 1)


def _month_seq(first: str, last: str) -> List[str]:
    out: List[str] = []
    cur = first
    while cur <= last:
        out.append(cur)
        cur = _shift(cur, -1)
    return out


# ----------------------------------------------------------------------------- 수집기

def fred_daily(series_id: str) -> Dict[str, float]:
    """FRED CSV 한 열 → {"YYYY-MM-DD": 값}. 값이 빈 칸(휴장·결측)인 날은 뺀다."""
    raw = F.http_get(FRED_CSV.format(sid=series_id), timeout=45, retries=3, headers=FRED_HEADERS)
    if not raw:
        F.warn(f"FRED {series_id} 수집 실패")
        return {}
    out: Dict[str, float] = {}
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        if i == 0 or "," not in line:
            continue
        day, val = line.split(",", 1)
        v = F.num(val)
        if len(day) == 10 and v is not None:
            out[day] = v
    return out


def yahoo_daily_history(symbol: str, first: dt.date, last: dt.date) -> Dict[str, float]:
    """Yahoo 일봉 종가 전 구간 → {"YYYY-MM-DD": 값} (UTC 기준 봉 날짜).

    `range=max` 대신 기간을 직접 준다 — 일봉은 전 구간(1999-12~)을 한 번에 준다.
    """
    p1 = int(dt.datetime(first.year, first.month, 1, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(dt.datetime(last.year, last.month, last.day, tzinfo=dt.timezone.utc).timestamp()) + 86400
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{symbol}?period1={p1}&period2={p2}&interval=1d&includePrePost=false")
    data = F.get_json(url, timeout=45, retries=3, headers=YAHOO_HEADERS)
    res = ((data or {}).get("chart") or {}).get("result") or []
    if not res:
        F.warn(f"Yahoo {symbol} 일봉 수집 실패")
        return {}
    r = res[0]
    ts = r.get("timestamp") or []
    quote = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []
    out: Dict[str, float] = {}
    for i, t in enumerate(ts):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        day = dt.datetime.fromtimestamp(int(t), dt.timezone.utc).date()
        out[_dstr(day)] = float(c)
    return out


def month_end(daily: Dict[str, float]) -> Dict[str, float]:
    """일별 종가 → 그 달 **마지막 거래일** 값({"YYYY-MM": 값})."""
    out: Dict[str, float] = {}
    for d in sorted(daily):
        out[d[:7]] = daily[d]
    return out


# ----------------------------------------------------------------------------- 조립

def build(today: Optional[dt.date] = None) -> Optional[Dict[str, Any]]:
    """시계열을 만들어 돌려준다. 핵심 원천이 비면 None(호출측이 직전 저장본을 유지)."""
    today = today or dt.date.today()
    # 월 단위는 끝난 달까지만 — 진행 중인 달의 '월평균·월말 종가'는 아직 완성된 값이 아니다.
    last_month = _shift(_mk(today.year, today.month), 1)
    window_first = dt.date(today.year - DAILY_YEARS, today.month, today.day)

    spread_d = {d: v for d, v in fred_daily(SPREAD_ID).items() if d >= f"{START_YEAR}-01-01"}
    sp_d = yahoo_daily_history(SP500, dt.date(START_YEAR, 1, 1), today)
    ks_d = yahoo_daily_history(KOSPI, dt.date(START_YEAR, 1, 1), today)

    if not spread_d or not sp_d or not ks_d:
        return None

    months = _month_seq(_mk(START_YEAR, 1), last_month)

    # ---- 월별 금리차: 그 달 일별 값의 평균
    by_month: Dict[str, List[float]] = {}
    for d, v in spread_d.items():
        by_month.setdefault(d[:7], []).append(v)
    spread_m = {m: round(sum(v) / len(v), 2) for m, v in by_month.items() if m in months and v}
    # ---- 월별 지수: 그 달 마지막 거래일 종가
    sp_m, ks_m = month_end(sp_d), month_end(ks_d)

    def col(srcm: Dict[str, float], digits: int) -> List[Optional[float]]:
        return [round(srcm[m], digits) if m in srcm else None for m in months]

    series = {
        "months": months,
        "spread": col(spread_m, 2),
        "sp500": col(sp_m, 2),
        "kospi": col(ks_m, 2),
    }

    # ---- 일별(최근 5년): 축은 미국 거래일 — S&P 500 일봉과 금리차 날짜의 합집합.
    #      합집합이라야 금리차 공표가 하루 늦어도 그날 주가·코스피가 빠지지 않는다.
    axis = sorted({d for d in sp_d if window_first <= _d(d) <= today}
                  | {d for d in spread_d if window_first <= _d(d) <= today})
    ks_keys = sorted(ks_d)

    def kospi_on(day: str) -> Optional[float]:
        """그 날짜까지의 마지막 코스피 종가(한국 휴장일은 직전 종가)."""
        lo, hi, best = 0, len(ks_keys) - 1, None
        while lo <= hi:
            mid = (lo + hi) // 2
            if ks_keys[mid] <= day:
                best = ks_keys[mid]
                lo = mid + 1
            else:
                hi = mid - 1
        return round(ks_d[best], 2) if best else None

    spread_days: List[Optional[float]] = []
    carry: Optional[float] = spread_d.get(axis[0]) if axis else None
    for d in axis:
        v = spread_d.get(d)
        if v is not None:
            carry = v
        # 채권 시장만 쉰 날, 금리차 공표가 하루 늦은 날은 직전 확정치 유지 — 선이 끊기지 않게.
        spread_days.append(round(carry, 2) if carry is not None else None)

    daily = {
        "dates": axis,
        "spread": spread_days,
        "sp500": [round(sp_d[d], 2) if d in sp_d else None for d in axis],
        "kospi": [kospi_on(d) for d in axis],
    }

    full_m = [i for i, _ in enumerate(months)
              if series["spread"][i] is not None and series["sp500"][i] is not None
              and series["kospi"][i] is not None]
    full_d = [i for i, _ in enumerate(daily["dates"])
              if daily["spread"][i] is not None and daily["sp500"][i] is not None
              and daily["kospi"][i] is not None]

    sources = [
        {"name": "FRED — T10Y2Y", "use": "미국 10년물 − 2년물 국채 금리차(%p) 일별 · 2000-01~ (원계열 1976-06~)"},
        {"name": "Yahoo Finance — ^GSPC", "use": "S&P 500 일별 종가 → 월별은 월 마지막 거래일 · 최근 5년 일별"},
        {"name": "Yahoo Finance — ^KS11", "use": "코스피 일별 종가 → 월별은 월 마지막 거래일 · 최근 5년 일별"},
    ]
    limits = [
        "금리차는 FRED 가 공표하는 확정 일별 종가(T10Y2Y)입니다. 위쪽 실시간 호가(CNBC Tradeweb)의 "
        "10년−2년과는 원천·발표 시점이 달라 소수점 둘째 자리에서 어긋날 수 있습니다.",
        "일·주 단위 날짜 축은 미국 거래일 기준입니다. 코스피는 그 시점까지의 마지막 종가를 유지하므로 "
        "한국 휴장일에는 직전 종가가 그대로 이어집니다.",
        "채권 시장만 쉰 날, 금리차 공표가 지수보다 하루 늦은 날은 금리차를 직전 확정치로 유지합니다.",
        "지수는 종가 기준이고, 마지막 날 값은 수집 시각에 따라 장중 값일 수 있습니다.",
        "2000년 1월부터입니다. S&P 500 은 1957년, 코스피는 1996년에 시작해 그 이전은 비교하지 않습니다.",
        "지수는 Yahoo Finance 종가를 씁니다. 같은 날 값이 증권사·거래소 화면과 1포인트 안팎 다를 수 있습니다.",
    ]
    note = ("미국 국채 10년물과 2년물의 금리차가 0 아래로 내려간 구간(붉은 띠)이 '수익률 곡선 역전'입니다. "
            "역전은 통상 6~18개월 뒤 경기 둔화·금리 인하로 이어지는 신호로 읽고, 역전이 풀려 0 위로 "
            "올라오는 시점은 경기 둔화가 실제로 드러나는 국면과 겹치는 경우가 많습니다. "
            "주가는 그 신호보다 먼저 움직이므로 두 선을 겹쳐 역전기의 주가 흐름을 함께 봅니다.")
    basis = ("일·주: 미국 거래일 값(금리차=FRED 종가, 지수=종가) · 월: 금리차=월평균, 지수=월 마지막 거래일 · "
             "연: 금리차=연평균, 지수=연말(12월 마지막 거래일)")

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "asof": months[-1] if months else "",
        "asof_day": daily["dates"][-1] if daily["dates"] else "",
        "unit": {"spread": "%p", "sp500": "지수", "kospi": "지수"},
        "basis": basis,
        "series": series,
        "daily": daily,
        "count": len(months),
        "daily_count": len(daily["dates"]),
        "full_count": len(full_m),
        "full_days": len(full_d),
        "inverted_months": sum(1 for v in series["spread"] if v is not None and v < 0),
        "inverted_days": sum(1 for v in daily["spread"] if v is not None and v < 0),
        "first": months[0] if months else "",
        "sources": sources,
        "limits": limits,
        "note": note,
    }


if __name__ == "__main__":  # 개발용
    import json
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    d = build()
    if not d:
        print("수집 실패 — 아무것도 만들지 못했습니다.")
        raise SystemExit(1)
    s, dd = d["series"], d["daily"]
    print(f"months {d['count']} (full {d['full_count']}) {d['first']}~{d['asof']} · "
          f"days {d['daily_count']} (full {d['full_days']}) ~{d['asof_day']}")
    for k in ("spread", "sp500", "kospi"):
        gm = [v for v in s[k] if v is not None]
        gd = [v for v in dd[k] if v is not None]
        print(f"  {k:7s} 월 {len(gm):3d}개 {gm[-3:]} · 일 {len(gd):3d}개 {gd[-3:]}")
    print(f"  역전: 월 {d['inverted_months']}개 · 일 {d['inverted_days']}개")
    path = os.path.join(here, "..", "data", "us_spread_series.json")
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"saved {path} ({os.path.getsize(path)/1024:.0f} KB)")
