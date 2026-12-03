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
