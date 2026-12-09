#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""미국 기준금리(Fed Funds Target Range) 사이클 vs 3대 주가지수 — 채권 탭 장기 시계열.

무엇을 만드나
-------------
`data/us_rate_series.json` (= `market_data.json` 의 `us_rate_series`)
  · `months` — 1992년 1월부터 **월별** 날짜(완료된 달까지만)
  · `rate`   — 그 달 말에 유효했던 기준금리 **목표 상단**(%), `rate_low` — 하단(%)
               (1992~2008년 단일 목표치는 상단=하단이라 두 값이 같다)
  · `sp500` · `nasdaq` · `dow` — S&P 500(^GSPC) · 나스닥 종합(^IXIC) · 다우존스(^DJI)
               그 달 **마지막 거래일 종가**
  · `us2y`   — 미국 2년물 금리(FRED `DGS2`) 그 달 **일별 값의 평균**(%)
  · `gap`    — `us2y − rate`(%p). ‘시장이 기준금리보다 얼마나 더/덜 높은 금리를 값에 넣고
               있는지’ = **선반영(already priced in)** 폭
  · `cycle`  — 지금 사이클 판정(현재 목표범위·직전 FOMC 변동·6개월 누적·사이클·2년물 괴리)

선반영(already priced in)을 왜 넣나
------------------------------------
기준금리 인상 자체는 FOMC가 정하기 전에 이미 시장 금리·주가에 반영된다. 그래서 ‘지난번에
올렸다’만 보면 이미 지나간 재료를 새 악재처럼 세게 된다. 시장이 앞으로의 정책을 어떻게
값에 넣고 있는지는 **2년물 금리(정책금리 기대가 가장 민감하게 붙는 만기)** 로 읽는다.

  · US2Y − 기준금리 상단 > +0.50%p  → 시장이 **추가 인상**을 선반영(긴축 압력)
  · US2Y − 기준금리 상단 < −0.50%p  → 시장이 **인하**를 선반영(완화 기대)
  · 그 사이                          → 기준금리 사이클과 시장 기대가 **균형**(중립)

한계
----
· fedratecalc.com 공개 CSV(1990-07~)를 쓴다. 연준 FOMC 성명·공시 원문을 1차 확인하는
  자료는 아니므로, 발표 직후 몇 시간은 갱신이 늦을 수 있다(실패 시 직전 저장본 유지).
· 지수·2년물은 종가·확정치 기준이고, 마지막 달은 진행 중이면 쓰지 않는다(완료된 달만).
· 2년물 괴리는 ‘시장 기대’의 대용값이다. 기간 프리미엄·국채 수급·해외 수요 때문에
  정책 기대만으로 움직이지는 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any, Dict, List, Optional, Tuple

import fetch_data as F

FED_CSV = "https://fedratecalc.com/data/files/fed-funds-target-range-history.csv"
FED_HEADERS = {"User-Agent": "StockInsight/1.0 (semin0147@gmail.com)", "Accept": "text/csv,*/*"}

START_YEAR = 1992                     # 3대 지수·기준금리를 함께 볼 수 있는 시작 해
START_MONTH = f"{START_YEAR}-01"

GAP_EDGE = 0.50                       # ±0.50%p 를 ‘선반영’과 ‘균형’의 경계로 본다
GAP_LOOKBACK_DAYS = 182               # ‘최근 6개월’ 누적 변동
YEAR_LOOKBACK_DAYS = 365


# ----------------------------------------------------------------------------- 작은 도우미
def _d(s: str) -> dt.date:
    return dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def _mk(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def _shift_month(month: str, back: int) -> str:
    y, m = int(month[:4]), int(month[5:7])
    n = y * 12 + (m - 1) - back
    return _mk(n // 12, n % 12 + 1)


def _month_seq(first: str, last: str) -> List[str]:
    out: List[str] = []
    cur = first
    while cur <= last:
        out.append(cur)
        cur = _shift_month(cur, -1)
    return out


def _month_end(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    if m == 12:
        nxt = dt.date(y + 1, 1, 1)
    else:
        nxt = dt.date(y, m + 1, 1)
    return (nxt - dt.timedelta(days=1)).isoformat()


# ----------------------------------------------------------------------------- 수집
def fed_records() -> List[Dict[str, Any]]:
    """기준금리 목표범위 변동 이력 → [{date, dir, bp, lower, upper, level, type}].

    날짜 오름차순. 값이 비었거나 숫자가 아닌 줄은 버린다.
    """
    raw = F.http_get(FED_CSV, timeout=40, retries=3, headers=FED_HEADERS)
    if not raw:
        return []
    lines = raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    head = [h.strip() for h in (lines[0].split(",") if lines else [])]
    idx = {k: i for i, k in enumerate(head)}
    need = ("date", "direction", "change_bps", "target_lower_pct", "target_upper_pct")
    if not all(k in idx for k in need):
        F.warn("기준금리 CSV 형식이 예상과 다릅니다(헤더 확인 필요)")
        return []
    out: List[Dict[str, Any]] = []
    for line in lines[1:]:
        if not line.strip():
            continue
        cells = line.split(",")
        if len(cells) <= idx["target_upper_pct"]:
            continue
        day = cells[idx["date"]].strip()
        lo, hi = F.num(cells[idx["target_lower_pct"]]), F.num(cells[idx["target_upper_pct"]])
        if len(day) != 10 or lo is None or hi is None:
            continue
        bp = F.num(cells[idx["change_bps"]]) or 0.0
        out.append({
            "date": day,
            "dir": (cells[idx["direction"]].strip() or "hold"),
            "bp": int(round(bp)),
            "lower": float(lo),
            "upper": float(hi),
            "level": (cells[idx["level_as_printed"]].strip()
                      if "level_as_printed" in idx and len(cells) > idx["level_as_printed"] else ""),
            "type": (cells[idx["target_type"]].strip()
                     if "target_type" in idx and len(cells) > idx["target_type"] else ""),
        })
    out.sort(key=lambda r: r["date"])
    return out


def us2y_daily() -> Dict[str, float]:
    """FRED DGS2 일별 → {"YYYY-MM-DD": 값} (us_spread_series 의 수집기를 그대로 쓴다)."""
    try:
        import us_spread_series as _us
        return _us.fred_daily("DGS2")
    except Exception as e:                     # noqa: BLE001 — 부가 데이터
        F.warn(f"FRED DGS2 수집기 사용 실패 :: {e}")
        return {}


def _yahoo_monthly(symbol: str, today: dt.date) -> Dict[str, float]:
    """Yahoo 일봉을 받아 그 달 마지막 거래일 종가만 남긴다({"YYYY-MM": 값}).

    `interval=1mo` 는 일부 심볼에서 달 이름표가 한 달 밀려 오고 `range=max` 는 40년치를
    다 주지 않는다(us_spread_series 에서 확인). 그래서 일봉을 직접 접는다.
    """
    import us_spread_series as _us
    daily = _us.yahoo_daily_history(symbol, dt.date(START_YEAR, 1, 1), today)
    out: Dict[str, float] = {}
    for d in sorted(daily):
        out[d[:7]] = daily[d]
    return out


def _level_at(records: List[Dict[str, Any]], day: str) -> Optional[Dict[str, Any]]:
    """그 날짜에 유효했던 마지막 목표범위 레코드(변동이 없으면 직전 값 유지)."""
    hit = None
    for r in records:
        if r["date"] <= day:
            hit = r
        else:
            break
    return hit


def _sum_bp(records: List[Dict[str, Any]], since: str) -> int:
    return int(sum(r["bp"] for r in records if r["date"] > since))


def cycle_block(records: List[Dict[str, Any]], us2: Dict[str, float]) -> Dict[str, Any]:
    """지금 사이클 판정 — 현재 목표범위·직전 변동·6개월 누적·사이클·2년물 괴리(선반영)."""
    if not records:
        return {}
    last = records[-1]
    ref = _d(last["date"])
    chg6 = _sum_bp(records, (ref - dt.timedelta(days=GAP_LOOKBACK_DAYS)).isoformat())
    chg12 = _sum_bp(records, (ref - dt.timedelta(days=YEAR_LOOKBACK_DAYS)).isoformat())
    if chg6 > 0:
        key, label = "hike", "인상 사이클"
    elif chg6 < 0:
        key, label = "cut", "인하 사이클"
    else:
        key, label = "hold", "동결"

    days = sorted(us2)
    us2v: Optional[float] = None
    us2day: Optional[str] = None
    chg20: Optional[float] = None
    chg60: Optional[float] = None
    if days:
        us2v, us2day = us2[days[-1]], days[-1]
        if len(days) > 20:
            chg20 = round((us2v - us2[days[-21]]) * 100, 0)
        if len(days) > 60:
            chg60 = round((us2v - us2[days[-61]]) * 100, 0)

    upper, lower = float(last["upper"]), float(last["lower"])
    gap = round(us2v - upper, 2) if us2v is not None else None
    if gap is None:
        gkey, glabel = "na", "판단 보류"
    elif gap > GAP_EDGE:
        gkey, glabel = "above", "시장이 추가 인상 선반영"
    elif gap < -GAP_EDGE:
        gkey, glabel = "below", "시장이 인하 선반영"
    else:
        gkey, glabel = "bal", "기준금리와 균형"

    label_range = (f"{lower:.2f}~{upper:.2f}%" if abs(upper - lower) > 1e-9 else f"{upper:.2f}%")
    return {
        "lower": lower,
        "upper": upper,
        "mid": round((lower + upper) / 2, 3),
        "label": label_range,
        "last_date": last["date"],
        "last_bp": int(last["bp"]),
        "last_dir": last["dir"],
        "chg6m_bp": chg6,
        "chg12m_bp": chg12,
        "cycle": key,
        "cycle_label": label,
        "us2": us2v,
        "us2_date": us2day,
        "us2_chg20_bp": chg20,
        "us2_chg60_bp": chg60,
        "gap_pctp": gap,
        "gap_state": gkey,
        "gap_label": glabel,
        "gap_edge": GAP_EDGE,
        "count": len(records),
    }


def current_cycle(us2: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """사이클 블록만 계산한다(지수 시계열 없이). 매크로 점수가 직접 부를 때 쓴다."""
    rec = fed_records()
    if not rec:
        return {}
    return cycle_block(rec, us2 if us2 is not None else us2y_daily())


# ----------------------------------------------------------------------------- 조립
def build(today: Optional[dt.date] = None,
          prev_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """시계열·사이클 블록을 만든다. 핵심 원천이 비면 None(호출측이 직전 저장본 유지)."""
    today = today or dt.date.today()
    last_month = _shift_month(_mk(today.year, today.month), 1)     # 완료된 달까지만

    records = fed_records()
    if not records:
        F.warn("기준금리 이력 수집 실패 — 직전 저장본을 유지합니다")
        return None

    us2 = us2y_daily()
    try:
        sp = _yahoo_monthly("^GSPC", today)
        nq = _yahoo_monthly("^IXIC", today)
        dw = _yahoo_monthly("^DJI", today)
    except Exception as e:                     # noqa: BLE001 — 부가 데이터
        F.warn(f"3대 지수 일봉 수집 실패 :: {e}")
        return None
    if not sp or not nq or not dw:
        return None

    months = _month_seq(START_MONTH, last_month)
    rate: List[Optional[float]] = []
    low: List[Optional[float]] = []
    for m in months:
        rec = _level_at(records, _month_end(m))
        rate.append(round(float(rec["upper"]), 2) if rec else None)
        low.append(round(float(rec["lower"]), 2) if rec else None)

    # 2년물 월평균(그 달 일별 값이 하나도 없으면 결측)
    by_month: Dict[str, List[float]] = {}
    for d, v in us2.items():
        if d >= f"{START_YEAR}-01-01":
            by_month.setdefault(d[:7], []).append(v)
    us2m = {m: round(sum(v) / len(v), 3) for m, v in by_month.items() if v and m in months}

    def col(src: Dict[str, float], digits: int) -> List[Optional[float]]:
        return [round(src[m], digits) if m in src else None for m in months]

    series = {
        "months": months,
        "rate": rate,
        "rate_low": low,
        "sp500": col(sp, 2),
        "nasdaq": col(nq, 2),
        "dow": col(dw, 2),
        "us2y": col(us2m, 3),
    }
    series["gap"] = [
        round(series["us2y"][i] - rate[i], 2)
        if series["us2y"][i] is not None and rate[i] is not None else None
        for i in range(len(months))
    ]

    cyc = cycle_block(records, us2)
    gaps = [g for g in series["gap"] if g is not None]
    full = [i for i, _ in enumerate(months)
            if rate[i] is not None and series["sp500"][i] is not None
            and series["nasdaq"][i] is not None and series["dow"][i] is not None]

    note = ("연준 기준금리(목표범위 상단)와 3대 주가지수를 1992년 1월=100 으로 맞춰 겹쳐 봅니다. "
            "금리는 계단 모양(변동이 있을 때만 꺾임)이고, 오른쪽 지수 축은 배수로 커지므로 "
            "선의 기울기보다 ‘꺾이는 지점 전후로 주가가 어떻게 움직였는지’를 봅니다. "
            "아래 2년물 괴리(US2Y − 기준금리 상단)는 시장이 앞으로의 인상·인하를 얼마나 "
            "미리 값에 넣고 있는지를 보여 줍니다.")
    basis = ("월: 기준금리=그 달 말 유효 상단, 지수=월 마지막 거래일 종가, 2년물=그 달 일별 값 평균 · "
             "괴리 = 2년물 − 기준금리 상단(±0.50%p 경계)")
    limits = [
        "기준금리는 fedratecalc.com 이 공개한 FOMC 목표범위 이력(1990-07~)을 씁니다. 발표 직후에는 "
        "갱신이 몇 시간 늦을 수 있고, 그때는 직전 저장본을 그대로 보여 줍니다.",
        "지수·2년물은 확정 종가 기준입니다. 진행 중인 달은 쓰지 않고 완료된 달까지만 그립니다.",
        "2년물 괴리(US2Y − 기준금리)는 ‘시장 기대’의 대용값입니다. 기간 프리미엄·국채 수급·해외 "
        "수요 때문에 정책 기대만으로 움직이지는 않으므로, 부호와 크기를 방향으로만 읽습니다.",
        "1992년 1월부터입니다. 다우존스 일봉이 1992-01-02부터 시작해 그 이전은 비교하지 않습니다.",
        "지수는 Yahoo Finance 종가를 씁니다. 같은 날 값이 거래소 화면과 1포인트 안팎 다를 수 있습니다.",
    ]
    sources = [
        {"name": "fedratecalc.com — Fed Funds Target Range History(공개 CSV)",
         "use": "미국 기준금리 목표 상·하단 변동 이력 1990-07~ · 사이클·6개월 누적 판정"},
        {"name": "FRED — DGS2", "use": "미국 2년물 금리 일별 → 월평균 · 기준금리 괴리(선반영) 계산"},
        {"name": "Yahoo Finance — ^GSPC · ^IXIC · ^DJI",
         "use": "S&P 500 · 나스닥 종합 · 다우존스 일별 종가 → 월 마지막 거래일"},
    ]

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "asof": months[-1] if months else "",
        "first": months[0] if months else "",
        "count": len(months),
        "full_count": len(full),
        "unit": {"rate": "%", "sp500": "지수", "nasdaq": "지수", "dow": "지수", "us2y": "%", "gap": "%p"},
        "series": series,
        "cycle": cyc,
        "gap_months": sum(1 for g in gaps if g > GAP_EDGE),
        "gap_below_months": sum(1 for g in gaps if g < -GAP_EDGE),
        "rate_changes": len(records),
        "basis": basis,
        "note": note,
        "limits": limits,
        "sources": sources,
    }


if __name__ == "__main__":  # 개발용
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "..", "data", "us_rate_series.json")
    d = build()
    if not d:
        print("수집 실패 — 아무것도 만들지 못했습니다.")
        raise SystemExit(1)
    s, c = d["series"], d["cycle"]
    print(f"months {d['count']} (full {d['full_count']}) {d['first']}~{d['asof']}")
    for k in ("rate", "sp500", "nasdaq", "dow", "us2y", "gap"):
        vals = [v for v in s[k] if v is not None]
        print(f"  {k:7s} {len(vals):3d}개 {vals[-3:]}")
    print(f"  사이클 {c['cycle_label']} · 기준금리 {c['label']} ({c['last_date']} {c['last_bp']:+d}bp) · "
          f"6개월 {c['chg6m_bp']:+d}bp · 2년 {c['us2']}% · 괴리 {c['gap_pctp']:+}%p ({c['gap_label']})")
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"saved {path} ({os.path.getsize(path)/1024:.0f} KB)")
