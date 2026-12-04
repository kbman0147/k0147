#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
'🔥 매집 세력 포착' 필드만 다시 계산한다 (네트워크 없음).
=========================================================================

`scripts/fetch_data.py` 가 시장 데이터를 새로 수집할 때도 같은 계산을 하지만,
이미 받아 둔 일봉(data/market_data.json 의 candles)으로 화면용 필드만 즉시
다시 만들고 싶을 때 쓴다. 계산식은 fetch_data.py 의 `volume_surge_block()` 하나만 쓴다.

    python3 scripts/build_volume_surge.py                 # data/market_data.json 갱신
    python3 scripts/build_volume_surge.py --path /tmp/x.json

계산 기준 (2026-12-05 개정 — 30일 단일 → 5·10·20일 세분화)
---------------------------------------------------------
* 기간 N = 5일 · 10일 · 20일(영업일)
* 조건 1: 최근 N영업일 '평균' 거래량 ÷ 직전 60영업일(최근 N영업일 제외) 평균 거래량 ≥ 3.0배
* 조건 2: 조건 1이면서 최근 N영업일 주가 등락률 ≤ +3.0%
* 참고  : 조건 1 미충족 종목 중 N일 평균 배수 상위 10종목(조건 충족 아님)
* 보조  : 최근 N영업일 일별 최대 거래량 배수는 같이 표기만 한다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fetch_data as fd  # noqa: E402  (같은 폴더의 계산식 재사용)


def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="매집 세력 포착 필드 재계산")
    ap.add_argument("--path", default=os.path.join(project, "data", "market_data.json"))
    args = ap.parse_args(argv)

    with open(args.path, "r", encoding="utf-8") as f:
        data = json.load(f)

    stocks = data.get("stocks") or []
    for s in stocks:
        s["volume_surge"] = fd.volume_surge_block(s.get("candles"))
    summary = fd.volume_surge_summary(stocks)
    data["volume_surge"] = summary

    counts = ((data.get("meta") or {}).get("counts") or {})
    if counts:
        periods = summary.get("periods") or {}
        for days in fd.VS_PERIODS:
            pc = (periods.get(str(days)) or {}).get("counts") or {}
            counts[f"volume_surge_cond1_{days}"] = pc.get("cond1", 0)
            counts[f"volume_surge_cond2_{days}"] = pc.get("cond2", 0)
        base = periods.get(str(fd.VS_DEFAULT_PERIOD)) or {}
        bc = base.get("counts") or {}
        counts["volume_surge_cond1"] = bc.get("cond1", 0)
        counts["volume_surge_cond2"] = bc.get("cond2", 0)

    with open(args.path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    periods = summary.get("periods") or {}
    head = " / ".join(
        f"{d}일 조건1 {(periods.get(str(d)) or {}).get('counts', {}).get('cond1', 0)}·"
        f"조건2 {(periods.get(str(d)) or {}).get('counts', {}).get('cond2', 0)}"
        for d in fd.VS_PERIODS)
    print(f"[volume_surge] {args.path} — 유니버스 {summary.get('universe')}종목 / {head} / 기준일 {summary.get('asof')}")
    for days in fd.VS_PERIODS:
        p = periods.get(str(days)) or {}
        codes = set(p.get("cond1") or [])
        print(f"  · {days}일 기준 (조건1 {len(codes)} · 조건2 {len(p.get('cond2') or [])} · 참고 {len(p.get('near') or [])})")
        for s in stocks:
            v = ((s.get("volume_surge") or {}).get("periods") or {}).get(str(days)) or {}
            if (s.get("code") in codes) or v.get("near"):
                flag = "조건2" if v.get("cond2") else ("조건1" if v.get("cond1") else "참고 ")
                print(f"    {flag} {s.get('name'):<20s} {s.get('code'):<8s} "
                      f"{days}일 평균 {v.get('avg_vol_ratio')}배 · 최대 {v.get('max_vol_ratio')}배 · "
                      f"주가 {v.get('price_change_recent_pct')}% · 폭증일 {v.get('surge_date')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
