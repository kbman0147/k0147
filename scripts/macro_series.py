#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""장기 거시 시계열 — 한국 국고채 10년 금리 · 소비자물가 상승률 · WTI 유가 · 국내 시가총액.

무엇을 만드나
-------------
`data/macro_series.json`
  · `series` — 2002년 5월부터의 **월별** 4계열
  · `daily`  — 최근 3년의 **일별** 4계열 (주 단위는 화면(app.js)에서 이 일별 값을 주 마지막
               거래일 기준으로 묶어 만든다)

계열
----
· 국고채 10년물 금리(%)        — 일별: 한국은행 ECOS 817Y002 `국고채(10년)` / 월별: 그 일별 값의 월평균,
                                 과거(2000-10~)는 FRED `IRLTLT01KRM156N`(OECD, 월평균)
· 소비자물가 상승률(%)         — ECOS `901Y009`(2020=100) 총지수에서 전년동월비 계산. 월 1회 발표라
                                 일·주 단위에서는 **직전 발표월 값을 그대로 유지**(forward-fill)한다.
· 미국 국채 30년물 금리(%)     — 월별: FRED `GS30` 월평균 / 일별: FRED `DGS30` (최근 3년)
· WTI 유가($/배럴)             — 일별: Yahoo `CL=F` 일봉 / 월별: FRED `WTISPLC` 월평균(최근 달은 일봉 평균)
· 코스피+코스닥 시가총액(조원) — `data/liquidity_ratio.json` 의 일별 시총(억원). 월별은 그 달 마지막 거래일.

한계(화면에도 그대로 적는다)
---------------------------
· ECOS 공개 샘플키는 호출당 10건까지만 받을 수 있어, 일별 국고채 금리는 최근 3년만 받는다
  (인증키 ECOS_API_KEY 가 있으면 한 번에 받는다). 2002년부터의 일별 금리는 이 방식으로는
  수백 번 호출이 필요해 월 단위로만 제공한다.
· 소비자물가는 월 1회 발표 지표다. 일·주 단위 값은 새 발표가 나올 때까지 같은 값을 유지한다.
· 미국 금리는 30년물만 넣었다. 이 카드의 축은 '한국 10년 vs 미국 30년 vs 한국 물가 vs 유가 vs 한국 시총'이고,
  미국 2·10년은 채권 탭 위쪽 '한·미 국채 금리' 카드와 수익률 곡선에서 본다.
"""
from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

import fetch_data as F

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
# FRED 는 브라우저 UA 로 오는 요청을 봇으로 보고 응답하지 않는다(2026-12 확인). 앱 UA 로 부른다.
FRED_HEADERS = {"User-Agent": "StockInsight/1.0 (semin0147@gmail.com)", "Accept": "text/csv,*/*"}
KOREA_10Y = "IRLTLT01KRM156N"     # OECD 장기 국채(10년) 월평균, % (2000-10~)
US_30Y_MONTHLY = "GS30"           # 미국 30년물 월평균, % (1977-04~)
US_30Y_DAILY = "DGS30"            # 미국 30년물 일별, % (일별)
WTI = "WTISPLC"                   # WTI 현물 월평균, $/배럴 (1946-01~)
ECOS_CPI_URL = ("https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/{rows}/901Y009/M/"
                "{start}/{end}/0")
ECOS_KR10Y_URL = ("https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/{rows}/817Y002/D/"
                  "{start}/{end}/010210000")
ECOS_KR10Y_ITEM_TXT = "국고채(10년)"

START_MONTH = "2002-05"           # liquidity_ratio 시총 시계열의 시작 달
DAILY_YEARS = 3                   # 일·주 단위로 보여 줄 기간


# ----------------------------------------------------------------------------- 날짜 도우미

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


def _d(s: str) -> dt.date:
    return dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def _cat(day: dt.date) -> str:
    return day.strftime("%Y%m%d")


def _dstr(day: dt.date) -> str:
    return day.strftime("%Y-%m-%d")


# ----------------------------------------------------------------------------- 수집기

def fred_monthly(series_id: str) -> Dict[str, float]:
    """FRED CSV 한 열 → {"YYYY-MM": 값}. 값이 '.'(결측)인 달은 뺀다."""
    raw = F.http_get(FRED_CSV.format(sid=series_id), timeout=40, retries=3, headers=FRED_HEADERS)
    if not raw:
        F.warn(f"FRED {series_id} 수집 실패")
        return {}
    out: Dict[str, float] = {}
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        if i == 0 or "," not in line:
            continue
        day, val = line.split(",", 1)
        v = F.num(val)
        if len(day) >= 7 and v is not None:
            out[day[:7]] = v
    return out


def fred_daily(series_id: str, first: dt.date, last: dt.date) -> Dict[str, float]:
    """FRED CSV(일별 계열) → {"YYYY-MM-DD": 값}. 범위 밖과 결측('.')은 뺀다.

    GS30·DGS30 처럼 일별로 내려오는 계열은 fred_monthly 로 받으면 같은 달의 마지막 값만 남아
    월 시계열로는 쓸 수 있지만 일별 그래프에는 쓸 수 없다. 그래서 날짜를 그대로 살린다.
    """
    raw = F.http_get(FRED_CSV.format(sid=series_id), timeout=60, retries=3, headers=FRED_HEADERS)
    if not raw:
        F.warn(f"FRED {series_id} 수집 실패")
        return {}
    a, b = _dstr(first), _dstr(last)
    out: Dict[str, float] = {}
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        if i == 0 or "," not in line:
            continue
        day, val = line.split(",", 1)
        day = day.strip()
        if len(day) != 10 or day < a or day > b:
            continue
        v = F.num(val)
        if v is not None:
            out[day] = v
    return out


def _ecos_rows() -> int:
    """인증키가 없으면(샘플키) 호출당 10건까지만 받을 수 있다."""
    return 10 if F.ECOS_KEY in ("", "sample") else 1000


def ecos_cpi_index(first: str, last: str) -> Dict[str, float]:
    """ECOS 소비자물가지수(901Y009, 총지수) 월별 지수 → {"YYYY-MM": 지수}."""
    key = urllib.parse.quote(F.ECOS_KEY)
    rows_n = _ecos_rows()
    step = 10 if rows_n <= 10 else 1000          # 샘플키면 10개월씩 끊어 부른다
    out: Dict[str, float] = {}
    months = _month_seq(first, last)
    for i in range(0, len(months), step):
        chunk = months[i:i + step]
        sa, sb = chunk[0].replace("-", ""), chunk[-1].replace("-", "")
        d = F.get_json(ECOS_CPI_URL.format(key=key, rows=rows_n, start=sa, end=sb),
                       retries=2, timeout=30)
        for r in ((d or {}).get("StatisticSearch") or {}).get("row") or []:
            t = str(r.get("TIME") or "")
            v = F.num(r.get("DATA_VALUE"))
            if len(t) == 6 and v is not None:
                out[f"{t[:4]}-{t[4:]}"] = v
    return out


def ecos_yield_daily(first: dt.date, last: dt.date) -> Dict[str, float]:
    """ECOS 817Y002 국고채(10년) 일별 금리(%) → {"YYYY-MM-DD": 값}.

    샘플키는 호출당 10건이라, 받은 마지막 날짜 다음 날부터 이어서 부른다(빈 구간 없이).
    """
    key = urllib.parse.quote(F.ECOS_KEY)
    rows_n = _ecos_rows()
    out: Dict[str, float] = {}
    cur = first
    guard = 0
    misses = 0
    while cur <= last and guard < 500:
        guard += 1
        # 샘플키(10건)는 12일 창이면 거래일 10일 이하라 잘림 없이 다 받는다.
        end = min(cur + dt.timedelta(days=11), last)
        d = F.get_json(ECOS_KR10Y_URL.format(key=key, rows=rows_n, start=_cat(cur), end=_cat(end)),
                       retries=2, timeout=30)
        rows = ((d or {}).get("StatisticSearch") or {}).get("row") or []
        if not rows:
            # 빈 응답은 그 창에 거래일이 없거나(연휴) 일시 장애다. 반 창만 건너뛰며 겹쳐 다시 본다.
            misses += 1
            if misses >= 5:
                F.warn(f"ECOS 국고채(10년) 일별 수집 중단({_cat(cur)}~) — {len(out)}건까지 받음")
                break
            cur = cur + dt.timedelta(days=6)
            continue
        misses = 0
        last_day = None
        for r in rows:
            t = str(r.get("TIME") or "")
            v = F.num(r.get("DATA_VALUE"))
            if len(t) != 8:
                continue
            last_day = t
            if v is not None:
                out[f"{t[:4]}-{t[4:6]}-{t[6:]}"] = v
        if rows_n <= 10 and last_day:
            nxt = _d(f"{last_day[:4]}-{last_day[4:6]}-{last_day[6:]}") + dt.timedelta(days=1)
            cur = nxt if nxt > cur else cur + dt.timedelta(days=12)
        else:
            cur = end + dt.timedelta(days=1)
    return out


def yahoo_daily(symbol: str, rng: str) -> Dict[str, float]:
    """Yahoo 일봉 종가 → {"YYYY-MM-DD": 값} (UTC 기준 봉 날짜)."""
    j = F.yahoo_chart(symbol, rng=rng, interval="1d")
    if not j:
        F.warn(f"Yahoo {symbol} 일봉 수집 실패")
        return {}
    out: Dict[str, float] = {}
    for r in j.get("rows") or []:
        day = dt.datetime.fromtimestamp(int(r["t"]), dt.timezone.utc).date()
        out[_dstr(day)] = round(float(r["c"]), 2)
    return out


def mcap_daily(ratio_payload: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """일별 시총(억원) → {"YYYY-MM-DD": 조원}."""
    s = ((ratio_payload or {}).get("series") or {})
    out: Dict[str, float] = {}
    for d, v in zip(s.get("dates") or [], s.get("mcap") or []):
        d = str(d or "")
        if len(d) != 8 or not v or v <= 0:
            continue
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = round(v / 10000.0, 2)   # 억원 → 조원
    return out


def mcap_month_end(daily: Dict[str, float]) -> Dict[str, float]:
    """일별 시총 → 그 달 마지막 거래일 값({"YYYY-MM": 조원})."""
    out: Dict[str, float] = {}
    for d in sorted(daily):
        out[d[:7]] = daily[d]
    return out


# ----------------------------------------------------------------------------- 조립

def _cpi_yoy(idx: Dict[str, float]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for m, v in idx.items():
        prev = idx.get(_shift(m, 12))
        if prev and prev > 0:
            out[m] = round((v / prev - 1.0) * 100.0, 2)
    return out


def build(ratio_payload: Optional[Dict[str, Any]], today: Optional[dt.date] = None) -> Dict[str, Any]:
    today = today or dt.date.today()
    # 월 단위는 '끝난 달'까지만 — 진행 중인 달의 평균은 아직 월평균이 아니다.
    last_month = _shift(_mk(today.year, today.month), 1)
    daily_first = dt.date(today.year - DAILY_YEARS, today.month, 1)

    # ---- 수집
    y10_m = fred_monthly(KOREA_10Y)
    u30_m = fred_monthly(US_30Y_MONTHLY)
    wti_m = fred_monthly(WTI)
    mc_d = mcap_daily(ratio_payload)
    mc_m = mcap_month_end(mc_d)
    cpi_idx = ecos_cpi_index(_shift(START_MONTH, 12), _mk(today.year, today.month))
    cpi_m = _cpi_yoy(cpi_idx)
    y10_d_ecos = ecos_yield_daily(daily_first, today)
    u30_d = fred_daily(US_30Y_DAILY, daily_first, today)
    wti_d_yahoo = yahoo_daily("CL=F", f"{DAILY_YEARS + 1}y")

    # 최근 달은 FRED·ECOS 월별 공표가 늦으므로, 일별 값이 있으면 그 달 평균으로 채운다.
    def fill_month_from_daily(monthly: Dict[str, float], daily: Dict[str, float]) -> Dict[str, float]:
        by_month: Dict[str, List[float]] = {}
        for d, v in daily.items():
            by_month.setdefault(d[:7], []).append(v)
        for m, vals in by_month.items():
            if m not in monthly and vals:
                monthly[m] = round(sum(vals) / len(vals), 2)
        return monthly

    y10_m = fill_month_from_daily(y10_m, y10_d_ecos)
    u30_m = fill_month_from_daily(u30_m, u30_d)
    wti_m = fill_month_from_daily(wti_m, wti_d_yahoo)

    months = _month_seq(START_MONTH, last_month)

    def col(src: Dict[str, float], digits: int) -> List[Optional[float]]:
        return [round(src[m], digits) if m in src else None for m in months]

    series = {
        "months": months,
        "yield10": col(y10_m, 2),
        "us30": col(u30_m, 2),
        "cpi_yoy": col(cpi_m, 2),
        "wti": col(wti_m, 2),
        "mcap": col(mc_m, 1),
    }

    # ---- 일별(최근 DAILY_YEARS 년): 축은 국내 거래일(시총 달력). 없으면 금리·유가 날짜를 더한다.
    day_keys = sorted(d for d in mc_d if _dstr(daily_first) <= d <= _dstr(today))
    extra = set()
    for src in (y10_d_ecos, u30_d, wti_d_yahoo):
        extra.update(d for d in src if _dstr(daily_first) <= d <= _dstr(today))
    day_keys = sorted(set(day_keys) | extra)

    def cpi_on(day: str) -> Optional[float]:
        """월 1회 발표 — 그 날짜에 공표돼 있던 마지막 값(직전 발표월)을 그대로 쓴다."""
        m = _shift(day[:7], 1)
        for _ in range(3):
            if m in cpi_m:
                return cpi_m[m]
            m = _shift(m, 1)
        return None

    daily = {
        "dates": day_keys,
        "yield10": [round(y10_d_ecos[d], 2) if d in y10_d_ecos else None for d in day_keys],
        "us30": [round(u30_d[d], 2) if d in u30_d else None for d in day_keys],
        "cpi_yoy": [cpi_on(d) for d in day_keys],
        "wti": [round(wti_d_yahoo[d], 2) if d in wti_d_yahoo else None for d in day_keys],
        "mcap": [round(mc_d[d], 1) if d in mc_d else None for d in day_keys],
    }

    full_m = [i for i, m in enumerate(months)
              if series["yield10"][i] is not None and series["cpi_yoy"][i] is not None
              and series["wti"][i] is not None and series["mcap"][i] is not None]
    full_d = [i for i, d in enumerate(daily["dates"])
              if daily["yield10"][i] is not None and daily["cpi_yoy"][i] is not None
              and daily["wti"][i] is not None and daily["mcap"][i] is not None]

    sources = [
        {"name": "한국은행 ECOS OpenAPI — 817Y002", "use": "국고채(10년) 일별 금리(%, 최근 3년)"},
        {"name": "FRED — IRLTLT01KRM156N (OECD MEI)", "use": "국고채 10년물 월평균 금리(%) · 2000-10~"},
        {"name": "FRED — GS30", "use": "미국 30년물 국채금리 월평균(%) · 1977-04~"},
        {"name": "FRED — DGS30", "use": "미국 30년물 국채금리 일별(%) · 최근 3년"},
        {"name": "한국은행 ECOS OpenAPI — 901Y009", "use": "소비자물가지수(2020=100) 총지수 → 전년동월비 계산"},
        {"name": "Yahoo Finance — CL=F", "use": "WTI 원유 일봉 종가($/배럴, 최근 3년)"},
        {"name": "FRED — WTISPLC", "use": "WTI 현물 월평균 유가($/배럴) · 최근 달은 일봉 평균"},
        {"name": "한국거래소 전종목 시세(FinanceData/marcap)", "use": "코스피+코스닥 보통주 시가총액 합계(억원 → 조원)"},
    ]
    limits = [
        "소비자물가는 월 1회 발표 지표입니다. 일·주 단위에서는 새 발표가 나올 때까지 직전 발표월 값을 그대로 유지합니다.",
        "국고채 금리 일별 값은 한국은행 ECOS 공개 샘플키(호출당 10건) 한도 때문에 최근 3년만 받습니다. "
        "월·연 단위는 2002년부터 FRED(OECD) 월평균으로 이어 붙였습니다.",
        "유가는 WTI 현물(CL=F·WTISPLC)입니다. 브렌트나 국내 정유사 고시가와는 다릅니다.",
        "시총은 코스피·코스닥 보통주 합계입니다(우선주·ETF·ETN·KONEX 제외).",
        "물가 지수는 매년 갱신되는 지수 개편(2020=100) 기준이라 아주 오래된 값의 수준 비교에는 주의가 필요합니다.",
        "미국 30년물은 FRED GS30(월평균)·DGS30(일별)입니다. 장중 실시간 호가는 채권 탭 위쪽 '한·미 국채 금리' 카드(CNBC)에서 봅니다.",
    ]
    note = ("국고채 10년·미국 30년·물가는 같은 % 축에 놓아 한·미 금리 격차와 실질금리(금리−물가)를 눈으로 읽을 수 있게 했고, "
            "유가($)와 시총(조원)은 각자의 축을 씁니다. 연 단위는 금리·물가·유가가 연평균, 시총이 연말 값입니다.")

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "asof": months[-1] if months else "",
        "asof_day": daily["dates"][-1] if daily["dates"] else "",
        "unit": {"yield10": "%", "us30": "%", "cpi_yoy": "%", "wti": "$/배럴", "mcap": "조원"},
        "basis": "일·주: 국고채·미국 30년·유가·시총=그날 값, 물가=직전 발표월 유지 · 월: 금리·물가·유가=월평균(물가는 그 달 지수), 시총=월 마지막 거래일 · 연: 금리·물가·유가=연평균, 시총=연말",
        "series": series,
        "daily": daily,
        "count": len(months),
        "daily_count": len(daily["dates"]),
        "full_count": len(full_m),
        "full_days": len(full_d),
        "first": months[0] if months else "",
        "sources": sources,
        "limits": limits,
        "note": note,
    }


if __name__ == "__main__":  # 개발용: 저장된 유동성 자료로만 조립해 본다
    import json
    import os
    import time

    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, "..", "data", "liquidity_ratio.json")
    ratio = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    t0 = time.time()
    d = build(ratio)
    s, dd = d["series"], d["daily"]
    print(f"{time.time() - t0:.1f}s  months {d['count']} (full {d['full_count']}) "
          f"{d['first']}~{d['asof']} · days {d['daily_count']} (full {d['full_days']}) ~{d['asof_day']}")
    for k in ("yield10", "cpi_yoy", "wti", "mcap"):
        gm = [v for v in s[k] if v is not None]
        gd = [v for v in dd[k] if v is not None]
        print(f"  {k:8s} 월 {len(gm):3d}개 {gm[-2:]} · 일 {len(gd):3d}개 {gd[-2:]}")
    json.dump(d, open(os.path.join(here, "..", "tmp_macro_test.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
