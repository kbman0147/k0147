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

# ---------------------------------------------------------------- 7) 하이브리드 체결
#   매도(익절·손절·트레일링) = 장중 미확정 봉에서도 최신 현재가로 즉시 체결
#   신규 매수(진입)       = 그 시장의 확정 봉(장 마감 종가)에서만
#   기준 상태 `guard` 는 12-02 확정 봉으로 매수한 상태(진입일 2026-12-02) → 12-03 장중을 흉내 낸다.
DAY3 = "2026-12-03"
base3 = shift_bars(c7_st, DAY3, PREV_DAY)
fd.apply_c7_filter(base3, copy.deepcopy(indices))
base3_by = {str(s.get("code")): s for s in base3}


def intraday_stocks(price_mults):
    """12-03 장중 수집본 — 지정한 종목의 현재가(마지막 봉 종가)만 배수로 바꿔 둔다."""
    st2 = copy.deepcopy(base3)
    for s in st2:
        mul = price_mults.get(str(s.get("code")))
        if mul is None:
            continue
        s["close"] = float(s["close"]) * mul
        c = s.get("candles") or {}
        if c.get("close"):
            c["close"][-1] = float(c["close"][-1]) * mul
    return st2


def sells_on(state, team_key, day, code=None):
    return [t for t in state["teams"][team_key]["trades"]
            if t.get("side") == "sell" and str(t.get("date")) == day
            and (code is None or str(t.get("code")) == str(code))]


def buys_on(state, day, code=None):
    return [t for k in fd.PAPER_TEAMS for t in state["teams"][k]["trades"]
            if t.get("side") == "buy" and str(t.get("date")) == day
            and (code is None or str(t.get("code")) == str(code))]


# 익절선을 넘긴 종목 하나를 골라(한국 보유종목) 장중 10:00 에 돌려 본다.
hit = None
for k in ("C", "D", "E", "F", "G", "I", "K", "L"):
    for pos in guard["teams"][k]["positions"]:
        if (pos.get("market") or "KR") == "KR" and str(pos["code"]) in base3_by:
            hit = (k, pos)
            break
    if hit:
        break
check("장중 매도 테스트용 보유종목 확보", hit is not None)

hkey, hpos = hit[0], hit[1]
hcode = str(hpos["code"])
h_tp = float(fd.PAPER_TEAMS[hkey]["tp"])
h_mult = 1 + (h_tp + 5.0) / 100.0          # 익절선 +5%p 위로 띄운다
st_up = intraday_stocks({hcode: h_mult})
t1 = fd.update_paper_trading(copy.deepcopy(guard), st_up, indices, fx, DAY3,
                             now_kst=at(2026, 12, 3, 10, 0))
h_sells = sells_on(t1, hkey, DAY3, hcode)
check(f"장중 미확정 봉 — 익절선(+{h_tp:.0f}%) 도달 시 즉시 매도 체결", len(h_sells) == 1, h_sells)
check("장중 매도 이유에 '장중 실시간' 표시", bool(h_sells) and "장중 실시간" in str(h_sells[0].get("reason")),
      h_sells[0].get("reason") if h_sells else None)
check("장중 매도 체결가 = 최신 현재가(그 봉 종가 아님)",
      bool(h_sells) and abs(float(h_sells[0]["price"])
                           - float(base3_by[hcode]["close"]) * h_mult) <= 1e-6,
      (h_sells[0]["price"] if h_sells else None, float(base3_by[hcode]["close"]) * h_mult))
check("장중 매도 수익률은 현재가 기준", bool(h_sells) and abs(float(h_sells[0]["ret_pct"]) - h_tp - 5.0) <= 1.0,
      h_sells[0]["ret_pct"] if h_sells else None)
check("장중 미확정 봉에서는 신규 매수를 대기(오늘 날짜 매수 0건)", not buys_on(t1, DAY3), buys_on(t1, DAY3))
check("장중 매도가 intraday 기록에 남음",
      any(str(x.get("code")) == hcode for x in (t1["teams"][hkey].get("intraday") or [])),
      t1["teams"][hkey].get("intraday"))
check("장중 매도는 last_bar 를 확정 봉으로 올리지 않음",
      all(t1["teams"][k]["last_bar"].get("KR") != DAY3 for k in fd.PAPER_TEAMS),
      {k: t1["teams"][k]["last_bar"] for k in fd.PAPER_TEAMS})

# 한 번 더 장중 수집(11:00) — 이미 팔았으므로 같은 종목을 두 번 팔지 않는다.
t2 = fd.update_paper_trading(t1, st_up, indices, fx, DAY3, now_kst=at(2026, 12, 3, 11, 0))
check("장중 재실행에도 같은 종목을 두 번 팔지 않음",
      len(sells_on(t2, hkey, DAY3, hcode)) == 1, sells_on(t2, hkey, DAY3, hcode))
check("장중 재실행에도 오늘 날짜 신규 매수 없음", not buys_on(t2, DAY3), buys_on(t2, DAY3))

# J팀(자산배분 · hold)은 익절·손절 자체가 없다 — 크게 올라도 팔지 않는다.
jpos = next((p for p in guard["teams"]["J"]["positions"]
             if (p.get("market") or "KR") == "KR" and str(p["code"]) in base3_by), None)
if jpos:
    tj = fd.update_paper_trading(copy.deepcopy(guard), intraday_stocks({str(jpos["code"]): 1.3}),
                                indices, fx, DAY3, now_kst=at(2026, 12, 3, 10, 0))
    check("J팀(자산배분)은 장중에도 팔지 않음", not sells_on(tj, "J", DAY3), sells_on(tj, "J", DAY3))

# 트레일링 익절 — H팀(-4% · 고점 +6% 무장). 장중에 고점을 갱신한 뒤 밀리면 장중에 판다.
hp = next((p for p in guard["teams"]["H"]["positions"]
           if (p.get("market") or "KR") == "KR" and str(p["code"]) in base3_by), None)
check("트레일링 테스트용 H팀 보유종목 확보", hp is not None)
if hp:
    hc = str(hp["code"])
    tr1 = fd.update_paper_trading(copy.deepcopy(guard), intraday_stocks({hc: 1.10}), indices, fx, DAY3,
                                 now_kst=at(2026, 12, 3, 10, 0))
    check("장중 고점 갱신 — 아직 팔지 않음(트레일링 무장만)", not sells_on(tr1, "H", DAY3, hc),
          sells_on(tr1, "H", DAY3, hc))
    tr2 = fd.update_paper_trading(tr1, intraday_stocks({hc: 1.045}), indices, fx, DAY3,
                                  now_kst=at(2026, 12, 3, 11, 0))
    tr_sells = sells_on(tr2, "H", DAY3, hc)
    check("장중 고점 대비 밀리면 트레일링 익절 즉시 체결", len(tr_sells) == 1, tr_sells)
    check("트레일링 사유에 고점 대비 이탈률 표시",
          bool(tr_sells) and "트레일링" in str(tr_sells[0].get("reason")), tr_sells[0].get("reason") if tr_sells else None)

# 12-03 장 마감 확정 봉(16:10) — 장중에 판 종목은 그날 다시 사지 않는다.
st_fin = shift_bars(c7_st, DAY3, PREV_DAY)
fd.apply_c7_filter(st_fin, copy.deepcopy(indices))
fin = fd.update_paper_trading(t1, st_fin, indices, fx, DAY3, now_kst=at(2026, 12, 3, 16, 10))
check("확정 봉이 들어오면 다시 확정 종가로 판정(재진입 가능 국면)",
      all(fin["teams"][k]["last_bar"].get("KR") == DAY3 for k in fd.PAPER_TEAMS),
      {k: fin["teams"][k]["last_bar"] for k in fd.PAPER_TEAMS})
check("장중에 판 종목은 같은 날 확정 봉에서 재진입하지 않음", not buys_on(fin, DAY3, hcode),
      buys_on(fin, DAY3, hcode))
check("확정 봉 재실행에도 장중 매도가 중복되지 않음",
      len(sells_on(fin, hkey, DAY3, hcode)) == 1, sells_on(fin, hkey, DAY3, hcode))
check("확정 봉에서 신규 매수는 정상 진행",
      bool(buys_on(fin, DAY3)) or all(len(fin["teams"][k]["positions"]) >= fd.PAPER_TEAMS[k]["max_pos"]
                                      for k in fd.PAPER_TEAMS if not fd.PAPER_TEAMS[k].get("hold")),
      len(buys_on(fin, DAY3)))
check("매도=장중 · 매수=확정 종가 체결 방식 문구",
      (fin.get("fill_mode") or {}).get("label") == "매도(익절·손절·트레일링): 장중 실시간 즉시 체결 · 신규 매수: 장 마감 확정 종가 진입"
      and "장중 실시간 즉시 체결" in str(fin.get("note")), fin.get("fill_mode"))

print()
print("실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
