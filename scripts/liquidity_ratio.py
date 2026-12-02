#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국내 증시 유동성 시계열 — 고객예탁금·신용잔고를 코스피·코스닥 합산 시가총액으로 나눈 비중.

무엇을 만드나
-------------
`data/liquidity_ratio.json` — 2002년 5월부터의 일별
  · 고객예탁금(억원)
  · 신용거래융자 잔고(억원)
  · 코스피+코스닥 시가총액 합계(억원)
를 한 줄씩 담는다. 화면(app.js)이 이 일별 값을 일·주·월·분기·연 단위로 묶어
`예탁금÷시총×100(%)`, `신용잔고÷시총×100(%)` 시계열을 그린다.

자료의 출처와 성격
------------------
· 고객예탁금·신용잔고 : 네이버 증시자금동향 공개 API(금융투자협회 통계 기반).
  `startIdx` 는 페이지 번호, `pageSize` 는 페이지당 건수(최대 200) — `startIdx=0,1,2…` 로 넘긴다.
· 시가총액 : FinanceData/marcap 공개 데이터셋(한국거래소 전종목 시세를 연도별 parquet 으로 배포).
  시장 구분이 KOSPI·KOSDAQ·KOSDAQ GLOBAL 이고 종목코드가 보통주(끝자리 0)인 종목의
  시가총액을 그날그날 합산한다. 우선주·ETF·ETN·KONEX 는 분모에서 뺀다(지수 산출 대상과 같은 범위).

왜 역산이 아니라 실제 값인가
---------------------------
지수 등락률로 과거 시총을 되돌려 계산하면 신규상장·지수 산출기준 변경 때문에 오래된 날일수록
오차가 커진다(코스닥은 10년 새 같은 지수에서 시총이 50% 넘게 달라진 구간이 있다).
그래서 분모는 실제 종목별 시가총액 합계를 쓴다.

갱신 방식
---------
· `--rebuild` (기본): 2002년부터 전 연도 parquet 을 받아 처음부터 다시 만든다.
· `--update`        : 저장된 JSON 의 과거 행은 그대로 두고, 올해(1월이면 작년) parquet 만 받아
                      새 거래일을 덧붙인다. 자동 갱신 워크플로가 쓰는 모드다.
· parquet 을 읽지 못하는 환경(pyarrow 없음)에서는 기존 JSON 을 그대로 두고 경고만 남긴다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

MARCAP_RAW = "https://raw.githubusercontent.com/FinanceData/marcap/master/data/marcap-{year}.parquet"
DEPOSIT_API = "https://stock.naver.com/api/domestic/market/trendDeposit"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": "https://stock.naver.com/", "Accept": "application/json"}

FIRST_YEAR = 2002          # 고객예탁금 시계열이 시작하는 해(2002-05-03~)
DEPOSIT_PAGE = 200         # 네이버가 받아 주는 최대 pageSize
CACHE_DIR = os.environ.get("MARCAP_CACHE", os.path.join(os.path.sep + "tmp", "marcap-cache"))


def log(msg: str) -> None:
    print("[liquidity] " + msg)


# ----------------------------------------------------------------------------- 고객예탁금

def _get_json(url: str, timeout: int = 30, retries: int = 3) -> Optional[Any]:
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:                      # noqa: BLE001 — 재시도 후 포기
            if i == retries - 1:
                log(f"요청 실패 {url} — {e}")
                return None
            time.sleep(1.2 * (i + 1))
    return None


def fetch_deposit_history(max_pages: int = 40) -> List[Dict[str, Any]]:
    """고객예탁금·신용잔고 전 기간(일별, 억원). startIdx 가 페이지 번호라는 점에 주의."""
    rows: List[Dict[str, Any]] = []
    for page in range(max_pages):
        d = _get_json(f"{DEPOSIT_API}?startIdx={page}&pageSize={DEPOSIT_PAGE}")
        content = (d or {}).get("content") or []
        if not content:
            break
        for r in content:
            date = str(r.get("bizdate") or "")
            dep = _num(r.get("customerDeposit"))
            cre = _num(r.get("creditLoan"))
            if len(date) != 8 or dep is None or cre is None:
                continue
            rows.append({"date": date, "deposit": dep, "credit": cre})
        if len(content) < DEPOSIT_PAGE:
            break
        time.sleep(0.12)
    # 같은 날짜가 두 번 오면 마지막 것을 남긴다.
    uniq: Dict[str, Dict[str, Any]] = {r["date"]: r for r in rows}
    return [uniq[k] for k in sorted(uniq)]


def _num(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------- 시가총액

def _parquet_path(year: int) -> Tuple[str, bool]:
    """연도별 parquet 경로. 없으면 내려받는다. (경로, 새로 받았는지)"""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"marcap-{year}.parquet")
    if os.path.exists(path) and os.path.getsize(path) > 1024:
        return path, False
    url = MARCAP_RAW.format(year=year)
    tmp = path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    os.replace(tmp, path)
    return path, True


def marcap_year_totals(year: int) -> Dict[str, Tuple[float, float]]:
    """그 해 일자별 (코스피 시총, 코스닥 시총) 합계 — 단위: 원. 보통주만."""
    import pyarrow.parquet as pq          # 여기서만 필요(없으면 상위에서 건너뛴다)

    path, _ = _parquet_path(year)
    table = pq.read_table(path, columns=["Date", "Code", "Marcap", "Market"])
    d = table.to_pydict()
    out: Dict[str, List[float]] = {}
    for date, code, mc, market in zip(d["Date"], d["Code"], d["Marcap"], d["Market"]):
        if market not in ("KOSPI", "KOSDAQ", "KOSDAQ GLOBAL"):
            continue
        if not code or code[-1] != "0":       # 보통주(우선주·ETF 제외)
            continue
        key = date.strftime("%Y%m%d")
        slot = out.setdefault(key, [0.0, 0.0])
        if market == "KOSPI":
            slot[0] += mc or 0.0
        else:
            slot[1] += mc or 0.0
    return {k: (v[0], v[1]) for k, v in out.items()}


def fetch_mcap_history(years: List[int]) -> Dict[str, float]:
    """{날짜: 코스피+코스닥 시총 합계(원)}"""
    totals: Dict[str, float] = {}
    for y in years:
        try:
            part = marcap_year_totals(y)
        except Exception as e:                # noqa: BLE001 — 한 해 실패해도 나머지는 살린다
            log(f"{y}년 시가총액 수집 실패 — {e}")
            continue
        for k, v in part.items():
            totals[k] = v[0] + v[1]
        log(f"{y}년 {len(part)}거래일 시가총액 합산")
    return totals


# ----------------------------------------------------------------------------- 조립

def _merge(deposit: List[Dict[str, Any]], mcap: Dict[str, float]) -> Dict[str, List[Any]]:
    dates: List[str] = []
    dep: List[int] = []
    cre: List[int] = []
    cap: List[int] = []
    for r in deposit:
        d = r["date"]
        if d not in mcap:
            continue
        dates.append(d)
        dep.append(int(round(r["deposit"])))
        cre.append(int(round(r["credit"])))
        cap.append(int(round(mcap[d] / 1e8)))      # 원 → 억원
    return {"dates": dates, "deposit": dep, "credit": cre, "mcap": cap}


def _payload(series: Dict[str, List[Any]]) -> Dict[str, Any]:
    dates = series["dates"]
    asof = dates[-1] if dates else None
    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "asof": asof,
        "unit": {"deposit": "억원", "credit": "억원", "mcap": "억원"},
        "mcap_basis": "코스피·코스닥 상장 보통주 시가총액 합계(우선주·ETF·KONEX 제외)",
        "series": series,
        "count": len(dates),
        "note": ("고객예탁금·신용거래융자 잔고는 네이버 증시자금동향(금융투자협회 통계 기반)의 일별 확정치이고, "
                 "분모인 시가총액은 한국거래소 전종목 시세(FinanceData/marcap 공개 데이터셋)에서 "
                 "코스피·코스닥 상장 보통주의 시가총액을 그날그날 합산한 실제 값입니다. "
                 "지수 등락률로 되돌려 추정한 값이 아닙니다."),
        "limits": [
            "시가총액은 우선주·ETF·ETN·KONEX를 뺀 코스피·코스닥 보통주 합계입니다(지수 산출 대상과 같은 범위).",
            "고객예탁금·신용잔고는 금융투자협회 발표 기준일의 확정치로, 거래일과 하루~이틀 차이가 날 수 있습니다.",
            "시가총액 공개 데이터셋은 보통 1~2영업일 늦게 올라오므로, 두 자료가 모두 있는 가장 최근 날짜까지만 표시합니다.",
            "신용거래융자 잔고는 신용융자만이며 신용대주·예탁증권담보융자는 포함하지 않습니다.",
            "비중(%)은 두 값으로만 계산한 참고 지표이고, 투자 판단의 근거로 쓰라고 만든 값이 아닙니다.",
        ],
        "sources": [
            {"name": "NAVER 증시자금동향(stock.naver.com)", "use": "고객예탁금·신용거래융자 잔고 일별(억원)"},
            {"name": "FinanceData/marcap (한국거래소 전종목 시세)", "use": "일별 종목별 시가총액 → 코스피·코스닥 보통주 합계"},
        ],
    }


def build(path: str, rebuild: bool = True) -> Optional[Dict[str, Any]]:
    """시계열을 만들어 path 에 쓴다. 실패하면 None(기존 파일 유지)."""
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        log("pyarrow 가 없어 시가총액 갱신을 건너뜁니다(pip install pyarrow).")
        return None

    deposit = fetch_deposit_history()
    if not deposit:
        log("고객예탁금 시계열을 받지 못했습니다 — 기존 파일 유지")
        return None

    now_year = dt.date.today().year
    old: Dict[str, List[Any]] = {"dates": [], "deposit": [], "credit": [], "mcap": []}
    if not rebuild and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = (json.load(f) or {}).get("series") or old
        except Exception:                     # noqa: BLE001
            old = {"dates": [], "deposit": [], "credit": [], "mcap": []}

    if rebuild or not old.get("dates"):
        years = list(range(FIRST_YEAR, now_year + 1))
        mcap = fetch_mcap_history(years)
    else:
        # 과거 행은 그대로 두고 최근 두 해만 새로 받아 덮어쓴다.
        years = [now_year - 1, now_year] if now_year - 1 >= FIRST_YEAR else [now_year]
        mcap = fetch_mcap_history(years)
        prev = dict(zip(old["dates"], zip(old["deposit"], old["credit"], old["mcap"])))
        for k, (dd, cc, mm) in prev.items():
            if k not in mcap and k[:4] < str(now_year - 1):
                mcap[k] = mm * 1e8               # 억원 → 원 (덮어쓰지 않은 과거 값 유지)
        log(f"기존 {len(prev)}행 유지 + {len(years)}개 연도 갱신")

    series = _merge(deposit, mcap)
    if not series["dates"]:
        log("고객예탁금과 시가총액이 겹치는 날짜가 없습니다 — 기존 파일 유지")
        return None

    payload = _payload(series)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    log(f"{len(series['dates'])}거래일 저장 → {path} (기준일 {payload['asof']})")
    return payload


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="시총 대비 예탁금·신용잔고 비중 시계열 생성")
    ap.add_argument("--out", default="data/liquidity_ratio.json")
    ap.add_argument("--update", action="store_true", help="기존 시계열 유지 + 최근 연도만 갱신")
    args = ap.parse_args()
    payload = build(args.out, rebuild=not args.update)
    return 0 if payload else 1


if __name__ == "__main__":
    raise SystemExit(main())
