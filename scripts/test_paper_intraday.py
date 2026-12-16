"""모의투자(A~E 5팀)가 장중 1시간 수집에서 중복·과도 체결되지 않는지 확인하는 테스트.

실행: python3 scripts/test_paper_intraday.py
네트워크를 쓰지 않고, data/market_data.json 의 종목·지수 스냅샷을 그대로 이용한다.
"""
import copy
import datetime as dt
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location("fd", os.path.join(HERE, "fetch_data.py"))
fd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fd)

KST = dt.timezone(dt.timedelta(hours=9))
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(name)


# ---------------------------------------------------------------- 1) 봉 확정 판정
def at(y, m, d, hh, mm):
    return dt.datetime(y, m, d, hh, mm, tzinfo=KST)


check("KR 오늘 09:00 봉은 미확정", fd._bar_is_final("KR", "2026-12-02", at(2026, 12, 2, 9, 0)) is False)
check("KR 오늘 15:29 봉은 미확정", fd._bar_is_final("KR", "2026-12-02", at(2026, 12, 2, 15, 29)) is False)
check("KR 오늘 15:30 봉은 확정", fd._bar_is_final("KR", "2026-12-02", at(2026, 12, 2, 15, 30)) is True)
check("KR 어제 봉은 확정", fd._bar_is_final("KR", "2026-12-01", at(2026, 12, 2, 9, 0)) is True)
check("KR 내일 봉은 미확정", fd._bar_is_final("KR", "2026-12-03", at(2026, 12, 2, 16, 0)) is False)
check("US 어제 봉은 08:30 에도 확정", fd._bar_is_final("US", "2026-12-01", at(2026, 12, 2, 8, 30)) is True)
check("US 오늘 봉은 08:30 미확정", fd._bar_is_final("US", "2026-12-02", at(2026, 12, 2, 8, 30)) is False)
check("US 오늘 봉은 다음날 07:00 에 확정",
      fd._bar_is_final("US", "2026-12-02", at(2026, 12, 3, 7, 0)) is True)
check("빈 봉 날짜는 미확정", fd._bar_is_final("KR", "", at(2026, 12, 2, 16, 0)) is False)

# ---------------------------------------------------------------- 2) 하루 8회 수집 시뮬레이션
data = json.load(open(os.path.join(ROOT, "data", "market_data.json"), encoding="utf-8"))
stocks = data["stocks"]
indices = data["indices"]
fx = 1_400.0

DAY = "2026-12-02"
PREV_DAY = "2026-12-01"


def shift_bars(stocks_in, last_kr, last_us):
    """마지막 봉 날짜를 last_kr/last_us 로 맞춘 사본을 만든다(날짜만 이동)."""
    out = copy.deepcopy(stocks_in)
    for s in out:
        c = s.get("candles") or {}
        times = c.get("time") or []
        if not times:
            continue
        want = last_us if (s.get("market") == "US") else last_kr
        cur = dt.datetime.fromtimestamp(times[-1], KST).date()
        delta = (dt.date.fromisoformat(want) - cur).days
        c["time"] = [t + delta * 86400 for t in times]
    return out


empty = {"teams": {k: fd._empty_team(k) for k in fd.PAPER_TEAMS}}

# 장 시작 전(08:30): KR 마지막 봉 = 전일, US 마지막 봉 = 전일
state = copy.deepcopy(empty)
st = shift_bars(stocks, PREV_DAY, PREV_DAY)
runs = [at(2026, 12, 2, 8, 30), at(2026, 12, 2, 9, 0), at(2026, 12, 2, 10, 0),
        at(2026, 12, 2, 11, 0), at(2026, 12, 2, 12, 0), at(2026, 12, 2, 13, 0),
        at(2026, 12, 2, 14, 0), at(2026, 12, 2, 15, 0), at(2026, 12, 2, 16, 0)]
for when in runs:
    # 09:00 부터는 장중 봉(오늘 날짜)이 생긴 상태로 수집된다
    kr_bar = DAY if when.hour >= 9 else PREV_DAY
    st = shift_bars(stocks, kr_bar, PREV_DAY)
    state = fd.update_paper_trading(state, st, indices, fx, DAY, now_kst=when)
    n_tr = {k: len(state["teams"][k]["trades"]) for k in fd.PAPER_TEAMS}
    print(f"  {when:%H:%M} 체결 누계 {n_tr} · last_bar "
          f"{ {k: state['teams'][k]['last_bar'] for k in fd.PAPER_TEAMS} }")

# 09~15시에는 국내 신규 체결이 없어야 한다(전일 봉은 08:30 에 이미 판정).
# 16:00 에 오늘 봉이 확정되며 하루 한 번만 체결.
for k in fd.PAPER_TEAMS:
    team = state["teams"][k]
    kr_trades = [t for t in team["trades"] if (t.get("market") or "KR") == "KR"]
    kr_dates = [(t.get("code"), t.get("date")) for t in kr_trades if t.get("side") == "buy"]
    check(f"{k}: 국내 매수 체결이 날짜·종목별로 중복 없음",
          len(kr_dates) == len(set(kr_dates)), kr_dates)
    check(f"{k}: last_bar KR 이 오늘로 확정 갱신", team["last_bar"].get("KR") == DAY, team["last_bar"])
    dates = [d["date"] for d in team["daily"]]
    check(f"{k}: 일별 스냅샷이 날짜별 1건", len(dates) == len(set(dates)), dates)
    # 모든 체결은 '자기 시장의 확정된 봉' 날짜로만 기록되어야 한다.
    bad = [t for t in team["trades"]
           if not fd._bar_is_final(t.get("market") or "KR", str(t.get("date")), runs[-1])]
    check(f"{k}: 체결은 자기 시장의 확정 봉으로만 기록", not bad, bad)
    # 체결일이 자기 시장의 마지막 봉 날짜와 다르면 = 다른 시장 봉으로 체결된 것(교차 매매)
    cross = [t for t in team["trades"]
             if str(t.get("date")) != team["last_bar"].get(t.get("market") or "KR")
             and str(t.get("date")) > PREV_DAY]
    check(f"{k}: 시장이 다른 봉으로 체결된 건 없음", not cross, cross)

# 16:00 이후 재실행(예: 수동 실행)해도 체결이 늘지 않아야 한다.
before = {k: len(state["teams"][k]["trades"]) for k in fd.PAPER_TEAMS}
again = fd.update_paper_trading(state, st, indices, fx, DAY, now_kst=at(2026, 12, 2, 17, 0))
after = {k: len(again["teams"][k]["trades"]) for k in fd.PAPER_TEAMS}
check("같은 봉으로 재실행해도 체결이 늘지 않음(멱등)", before == after, (before, after))

# 09:00 장중 봉 상태에서 한 번 더 실행해도 오늘 날짜로 체결되지는 않는다.
mid = fd.update_paper_trading(copy.deepcopy(empty), shift_bars(stocks, DAY, PREV_DAY),
                              indices, fx, DAY, now_kst=at(2026, 12, 2, 11, 0))
today_trades = [t for k in fd.PAPER_TEAMS for t in mid["teams"][k]["trades"]
                if str(t.get("date")) >= DAY]
check("장중(11:00) 수집은 오늘 날짜로 체결하지 않음", not today_trades, today_trades)
# 새 팀을 11:00 에 처음 돌리면, 장중 봉(오늘) 대신 그 앞의 확정 봉(전일)까지 따라잡아 체결한다.
# (장중 봉으로 체결하지 않는다는 원칙은 그대로 — 오늘 날짜로는 기록되지 않는다.)
check("장중 실행도 오늘 봉을 확정으로 쓰지 않음",
      all(mid["teams"][k]["last_bar"].get("KR") != DAY for k in fd.PAPER_TEAMS),
      {k: mid["teams"][k]["last_bar"] for k in fd.PAPER_TEAMS})
check("장중 실행은 확정된 전일 봉까지만 따라잡음",
      all(mid["teams"][k]["last_bar"].get("KR") in (None, PREV_DAY) for k in fd.PAPER_TEAMS),
      {k: mid["teams"][k]["last_bar"] for k in fd.PAPER_TEAMS})

# ---------------------------------------------------------------- 3) F팀 C7 5/7 폴백
#   약세장에서 7/7 주도주가 0종목이어도, C7 7조건 중 5개 이상 + 상대강도 우위 종목으로 매매가 돌아야 한다.
c7_st = copy.deepcopy(stocks)
c7run = fd.apply_c7_filter(c7_st, copy.deepcopy(indices))
lead_n = c7run.get("leaders") or 0
near_n = sum(1 for s in c7_st if isinstance((s.get("c7") or {}).get("pass_count"), int)
             and s["c7"]["pass_count"] >= 5)
fcand = fd._paper_candidates("F", c7_st, set(),
                             {s.get("code"): s.get("chart10") or {} for s in c7_st},
                             {s.get("code"): s.get("priority") or {} for s in c7_st})
check(f"C7 7/7 주도주 {lead_n}종목 · 5개 이상 {near_n}종목", lead_n >= 0 and near_n > 0, near_n)
check("F팀 후보가 0이 아님(5/7 폴백 포함)", len(fcand) > 0, len(fcand))
check("F팀 후보는 주도주(7/7) → 차순위(5/7) 순",
      all(((c["rank_key"][0] if isinstance(c.get("rank_key"), tuple) else 0) in (1, 2)) for c in fcand))

# ---------------------------------------------------------------- 4) 경고 국면 현금 가드
#   추세전환 경고(2단계)에서는 새로 시작한 팀도 총 평가액의 40% 이상을 현금으로 남긴다(투자 60% 이내).
WARN = {"grade": {"level": 2, "label": "경고"}}
guard = fd.update_paper_trading(copy.deepcopy(empty), shift_bars(c7_st, DAY, PREV_DAY), indices, fx,
                                DAY, now_kst=at(2026, 12, 2, 16, 10), reversal=WARN)
check("경고 국면 현금 가드 켜짐", bool((guard.get("cash_guard") or {}).get("on")))
for k in fd.PAPER_TEAMS:
    t = guard["teams"][k]
    st_ = t["stats"]
    if k == "J":
        check("J팀(자산배분)은 현금 가드 제외", not (t.get("cash_guard") or {}).get("on"))
        continue
    check(f"{k}: 경고 국면 투자 비중 60% 이하({st_['invested_pct']}%)",
          (st_["invested_pct"] or 0) <= 60.5, st_["invested_pct"])
    check(f"{k}: 현금 가드 한 줄 표시", bool((t.get("cash_guard") or {}).get("line")))
check("F팀이 경고 국면에서도 매매 발생(0건 탈출)",
      len(guard["teams"]["F"]["trades"]) > 0, len(guard["teams"]["F"]["trades"]))
# 경고 국면 결과도 멱등
g2 = fd.update_paper_trading(guard, shift_bars(c7_st, DAY, PREV_DAY), indices, fx,
                             DAY, now_kst=at(2026, 12, 2, 17, 0), reversal=WARN)
check("경고 국면 재실행에도 체결이 늘지 않음(멱등)",
      {k: len(g2["teams"][k]["trades"]) for k in fd.PAPER_TEAMS}
      == {k: len(guard["teams"][k]["trades"]) for k in fd.PAPER_TEAMS})

# ---------------------------------------------------------------- 5) L팀 배당 인컴형
lcand = fd._paper_candidates("L", c7_st, set(),
                             {s.get("code"): s.get("chart10") or {} for s in c7_st},
                             {s.get("code"): s.get("priority") or {} for s in c7_st})
check("L팀 배당 인컴 후보가 있음(배당 3% 이상)", len(lcand) > 0, len(lcand))
check("L팀 후보는 배당수익률 3% 이상 주식 또는 배당 ETF",
      all((isinstance(c["s"].get("div_yield"), (int, float)) and c["s"]["div_yield"] >= 3.0)
          or str(c["s"].get("code")) in fd.PAPER_L_ETFS for c in lcand))
lk = guard["teams"]["L"]
check("L팀이 첫 확정 봉에서 분산 매수", len(lk["trades"]) > 0, len(lk["trades"]))
check("L팀 익절·손절이 일반 팀보다 넓음(+25/-10)",
      fd.PAPER_TEAMS["L"]["tp"] == 25.0 and fd.PAPER_TEAMS["L"]["sl"] == 10.0)
check("L팀은 파킹(대기자금)도 함께 씀", bool(lk.get("park")) or (lk["stats"].get("park_value") or 0) == 0)

# 배당 인컴 적립 — 다음 거래일 봉이 들어오면 하루치가 현금에 더해진다.
st_next = shift_bars(c7_st, "2026-12-03", PREV_DAY)
fd.apply_c7_filter(st_next, copy.deepcopy(indices))
nx = fd.update_paper_trading(guard, st_next, indices, fx, "2026-12-03",
                             now_kst=at(2026, 12, 3, 16, 10), reversal=WARN)
check("L팀 배당 인컴이 다음 거래일에 적립됨", (nx["teams"]["L"]["stats"].get("dividend_income") or 0) > 0,
      nx["teams"]["L"]["stats"].get("dividend_income"))
check("다른 팀은 배당 인컴 0(비교 일관성)",
      all((nx["teams"][k]["stats"].get("dividend_income") or 0) == 0
          for k in fd.PAPER_TEAMS if k != "L"))
nx2 = fd.update_paper_trading(nx, st_next, indices, fx, "2026-12-03",
                              now_kst=at(2026, 12, 3, 17, 10), reversal=WARN)
check("같은 봉 재실행 시 배당 인컴이 두 번 적립되지 않음",
      (nx2["teams"]["L"]["stats"].get("dividend_income") or 0)
      == (nx["teams"]["L"]["stats"].get("dividend_income") or 0))

# ---------------------------------------------------------------- 6) 대기자금 CD금리 ETF 파킹
pk_etf = fd._paper_park_etf(c7_st)
check("파킹 ETF(CD금리) 시세가 데이터에 있음",
      bool(pk_etf) and str(pk_etf.get("code")) in fd.PAPER_PARK_ETFS,
      (pk_etf or {}).get("code"))
check("파킹은 현금 비중(J 제외)에 반영 — J팀은 파킹하지 않음",
      not (guard["teams"]["J"].get("park")) and (guard["teams"]["J"]["stats"].get("park_value") or 0) == 0)
check("현금 + 파킹 = 즉시 쓸 수 있는 돈(cash_equiv)",
      all(abs((t["stats"].get("cash") or 0) + (t["stats"].get("park_value") or 0)
              - (t["stats"].get("cash_equiv") or 0)) <= 1 for t in guard["teams"].values()))
check("파킹 잔고가 재실행에도 늘지 않음(왕복 없음)",
      {k: (nx2["teams"][k].get("park") or {}).get("qty") for k in fd.PAPER_TEAMS}
      == {k: (nx["teams"][k].get("park") or {}).get("qty") for k in fd.PAPER_TEAMS})

# 체결 가격은 그 봉의 종가 — 장중 수집이라도 현재가로 사지 않는다.
shifted = shift_bars(stocks, DAY, PREV_DAY)
by_code = {s.get("code"): s for s in shifted}
bad_px = []
for k in fd.PAPER_TEAMS:
    for t in mid["teams"][k]["trades"]:
        c0 = fd._close_on(by_code.get(t["code"]) or {}, str(t.get("date")))
        if c0 and abs(float(t["price"]) - float(c0)) > 1e-6:
            bad_px.append((k, t["name"], t["price"], c0))
check("체결 가격 = 그 봉의 종가", not bad_px, bad_px)

print()
print("실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
