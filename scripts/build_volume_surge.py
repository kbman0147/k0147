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

계산 기준 (2026-12-02 최종 확정)
-------------------------
* 조건 1: 최근 30영업일 '평균' 거래량 ÷ 직전 3개월(최근 30영업일 제외 60영업일) 평균 거래량 ≥ 3.0배
* 조건 2: 조건 1이면서 최근 30영업일 주가 등락률 ≤ +3.0%
* 참고  : 조건 미충족 종목 중 30일 평균 배수 상위 10종목(조건 충족 아님)
* 보조  : 최근 30영업일 일별 최대 거래량 배수는 같이 표기만 한다.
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
        counts["volume_surge_cond1"] = summary["counts"]["cond1"]
        counts["volume_surge_cond2"] = summary["counts"]["cond2"]

    with open(args.path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    c = summary["counts"]
    print(f"[volume_surge] {args.path} — 유니버스 {c['universe']}종목 / "
          f"조건1 {c['cond1']} / 조건2 {c['cond2']} / 참고(상위10) {c['near']} / 기준일 {summary['asof']}")
    for s in stocks:
        v = s.get("volume_surge") or {}
        if v.get("cond1") or v.get("near"):
            flag = "조건2" if v.get("cond2") else ("조건1" if v.get("cond1") else "참고 ")
            print(f"  {flag} {s.get('name'):<20s} {s.get('code'):<8s} "
                  f"30일 평균 {v.get('avg_vol_ratio')}배 · 최대 {v.get('max_vol_ratio')}배 · "
                  f"주가 {v.get('price_change_recent_pct')}% · 폭증일 {v.get('surge_date')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
