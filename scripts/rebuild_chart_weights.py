#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
13대 차트 기법 점수 · 최적 가중치 · 모의투자 상태만 다시 계산한다 (네트워크 없음).
=========================================================================

`scripts/fetch_data.py` 가 시장 데이터를 새로 수집할 때도 같은 계산을 하지만,
이미 받아 둔 일봉·시세(data/market_data.json)로 아래 항목만 즉시 다시 만들고 싶을 때 쓴다.
계산식은 fetch_data.py 의 함수(chart10_block·factor_analysis·update_paper_trading)만 쓴다.

    python3 scripts/rebuild_chart_weights.py                  # data/market_data.json 갱신
    python3 scripts/rebuild_chart_weights.py --path /tmp/x.json
    python3 scripts/rebuild_chart_weights.py --no-paper       # 모의투자 상태는 그대로 두고 점수만

다시 만드는 것
--------------
1) 종목·지수의 chart10 (13대 기법 items·점수) — 저장된 일봉(candles)에서 재계산
2) 종목의 priority (투자 우선순위) — fetch_data.priority_proxy
3) factor_analysis (기법별 향후 10일 수익 상관·추천 가중치) → 종목 chart10_opt
4) paper_trading (A~E 5팀 매매·평가) — 마지막 확정 봉까지 따라잡기
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fetch_data as fd  # noqa: E402  (같은 폴더의 계산식 재사용)


def rows_from_candles(cd):
    """화면에 그리는 일봉(candles)을 chart10_series 가 먹는 row 목록으로 바꾼다."""
    times = cd.get("time") or []
    closes = cd.get("close") or []
    opens = cd.get("open") or []
    highs = cd.get("high") or []
    lows = cd.get("low") or []
    vols = cd.get("volume") or []
    n = min(len(times), len(closes), len(opens), len(highs), len(lows), len(vols))
    return [{"t": times[i], "o": opens[i], "h": highs[i], "l": lows[i],
             "c": closes[i], "v": vols[i]} for i in range(n)]


def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="13대 기법 점수·최적 가중치·모의투자 재계산")
    ap.add_argument("--path", default=os.path.join(project, "data", "market_data.json"))
    ap.add_argument("--no-paper", action="store_true", help="모의투자 상태는 건드리지 않는다")
    args = ap.parse_args(argv)

    with open(args.path, "r", encoding="utf-8") as f:
        data = json.load(f)

    stocks = data.get("stocks") or []
    indices = data.get("indices") or []

    # 1) 종목·지수 13대 기법 점수
    done = bad = 0
    for s in stocks + indices:
        cd = s.get("candles") or {}
        rows = rows_from_candles(cd)
        if len(rows) < 30:
            continue
        try:
            s["chart10"] = fd.chart10_block(rows)
            done += 1
        except Exception as e:                        # noqa: BLE001
            bad += 1
            print(f"  !! {s.get('name')} chart10 실패 — {e}")
    print(f"[rebuild] 13대 기법 점수 {done}개 (실패 {bad})")

    # 2) 투자 우선순위(차트 축이 13대 점수)
    for s in stocks:
        try:
            s["priority"] = fd.priority_proxy(s, s.get("chart10"))
        except Exception:                             # noqa: BLE001
            s["priority"] = None

    # 3) 기법별 성과 연관성 → 추천(최적) 가중치 → 종목별 최적 점수
    fa = fd.factor_analysis(stocks)
    if not fa.get("recommended_weights"):
        fa["recommended_weights"] = dict(fd.CHART10_WEIGHT)
        fa["fallback"] = True
    rec = fa["recommended_weights"]
    for s in stocks:
        s["chart10_opt"] = fd.opt_chart_block(s, rec)

    # 4) 모의투자 A~E 5팀 (마지막 확정 봉까지 따라잡기)
    paper = data.get("paper_trading") or {}
    if not args.no_paper:
        fx_items = ((data.get("fx") or {}).get("items") or [])
        usdkrw = next((x.get("value") for x in fx_items if x.get("key") == "USDKRW"), None) or 0.0
        today = fd.dt.datetime.now().astimezone().date().isoformat()
        paper = fd.update_paper_trading(paper, stocks, indices, float(usdkrw), today)
    paper["factor_analysis"] = fa
    data["paper_trading"] = paper

    # 5) 메타(화면 안내용 기법 목록·규칙·최적 가중치 위치)
    meta = data.setdefault("meta", {})
    meta["techniques"] = [{"key": k, "name": n, "sub": sub, "weight": w}
                          for k, n, w, sub in fd.CHART10]
    meta["chart10_rule"] = {"buy": fd.CHART10_BUY, "sell": fd.CHART10_SELL,
                            "count": len(fd.CHART10),
                            "note": (f"{len(fd.CHART10)}대 기법별 0~100점 × 가중치(합 100) → "
                                     "종합 0~100점. 62점 이상 매수, 42점 이하 청산")}
    meta["opt_weights"] = {"key": "recommended_weights", "source": "paper_trading.factor_analysis",
                           "note": ("최적 가중치 = 13대 기법 점수와 향후 10영업일 수익률의 실증 연관성으로 "
                                    "다시 배분한 값(합 100%). 종목 발굴·보유종목 진단 기본값.")}

    with open(args.path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    print(f"[rebuild] {args.path}")
    print(f"  표본 {fa.get('samples')}구간 · 종목 {fa.get('stocks')}개")
    print("  추천 가중치: " + " · ".join(f"{fd.CHART10_NAME.get(k, k)} {rec[k]}%" for k in fd.CHART10_KEYS))
    for k in sorted((paper.get("teams") or {}).keys()):
        t = paper["teams"][k]
        st = t.get("stats") or {}
        print(f"  {k}팀 {t.get('name')} 수익률 {st.get('return_pct')}% · "
              f"보유 {st.get('positions')}종목 · 마지막 봉 {t.get('last_bar')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
