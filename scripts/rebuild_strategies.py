#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
'4대 전략' 필드만 다시 계산한다 (네트워크 없음).
=========================================================================

`scripts/fetch_data.py` 가 시장 데이터를 새로 수집할 때도 같은 계산을 하지만,
이미 받아 둔 일봉·시세(data/market_data.json)로 화면용 전략 지표만 즉시 다시
만들고 싶을 때 쓴다. 계산식은 fetch_data.py 의 `apply_strategy_scores()` 하나만 쓴다.

    python3 scripts/rebuild_strategies.py                 # data/market_data.json 갱신
    python3 scripts/rebuild_strategies.py --path /tmp/x.json

계산 전략
---------
1) 듀얼 모멘텀(12-1)      : D-21 ÷ D-250 - 1 > 0, 지수(KOSPI·S&P500) MA200 상회 여부 함께 표시
2) 가치 + 퀄리티(마법공식) : 같은 시장 안 PER·PBR 백분위(낮을수록 우수) + ROE·영업이익률 백분위
3) 신고가 돌파 · VCP       : 52주 고점 -10% 이내 + MA20 위 + (거래량 1.5배 돌파 또는 ATR 수축 눌림)
4) 외국인·기관 쌍끌이      : 외국인·기관 동반 순매수 + MA20 > MA60 (수급 없으면 정배열+거래량)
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
    ap = argparse.ArgumentParser(description="4대 전략 필드 재계산")
    ap.add_argument("--path", default=os.path.join(project, "data", "market_data.json"))
    args = ap.parse_args(argv)

    with open(args.path, "r", encoding="utf-8") as f:
        data = json.load(f)

    stocks = data.get("stocks") or []
    indices = data.get("indices") or []
    fd.apply_strategy_scores(stocks)
    # 🔥 C7 시장·상대강도 필터도 함께 다시 계산한다(지수 200일선·종목 60일 상대강도).
    c7 = fd.apply_c7_filter(stocks, indices)
    summary = fd.strategy_summary(stocks, indices)
    data["strategy_summary"] = summary

    counts = ((data.get("meta") or {}).get("counts") or {})
    if counts:
        counts["strategy_dual_momentum"] = summary["counts"]["dual_momentum"]
        counts["strategy_value_quality"] = summary["counts"]["value_quality"]
        counts["strategy_vcp"] = summary["counts"]["vcp"]
        counts["strategy_supply_trend"] = summary["counts"]["supply_trend"]
        counts["c7_leaders"] = c7["leaders"]
        counts["c7_rs_strong"] = c7["rs_strong"]

    with open(args.path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    t = summary["market_trend"]
    print(f"[strategies] {args.path}")
    for mk in ("KR", "US"):
        x = t.get(mk) or {}
        print(f"  시장 필터 {x.get('label')}: MA200 {'위' if x.get('above') else '아래'} "
              f"({x.get('position_pct')}%)")
    for k, label in (("dual_momentum", "듀얼 모멘텀"), ("value_quality", "가치+퀄리티"),
                     ("vcp", "신고가·VCP"), ("supply_trend", "외인·기관 쌍끌이")):
        print(f"  {label}: {summary['counts'][k]}종목")
    print(f"  🔥 C7 주도주: {c7['leaders']}/{c7['total']}종목 "
          f"(60일 상대강도>0 {c7['rs_strong']})")
    for s in stocks:
        st = s.get("strategies") or {}
        flags = [k for k in ("dual_momentum", "value_quality", "vcp", "supply_trend")
                 if (st.get(k) or {}).get("pass")]
        if len(flags) >= 2:
            print(f"    {s.get('name')}: " + ", ".join(flags))
    return 0


if __name__ == "__main__":
    sys.exit(main())
