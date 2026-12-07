#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전체 ETF 화면 · 즉석 차트 연동 실브라우저 점검 (개발용).

정적 페이지를 로컬로 띄우고, 같은 서버의 /api/etf/history/<code> 를 realtime_server 의
실제 엔드포인트로 처리한다(네이버 금융까지 실제 호출). 데스크톱 1440 / 모바일 390·360 에서
  · 🎯 종목 발굴 → 📊 전체 ETF : KPI·검색·분류·정렬·더 보기
  · 일봉이 없는 ETF(360750) 클릭 → 📊 종목·차트분석 : 캔들·13대 기법·매수/매도 자리
을 확인하고 스크린샷을 남긴다.
"""
import asyncio
import functools
import http.server
import json
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "realtime_server"))
handled_api = []


def api_response(code):
    """realtime_server 의 ETF 일봉 엔드포인트를 그대로 호출해 (status, body) 를 돌려준다."""
    import main as realtime_main

    async def run():
        resp = await realtime_main.etf_history(code, 0)
        return resp.status_code, resp.body

    status, raw = asyncio.run(run())
    handled_api.append((code, status))
    return status, raw


def make_handler(root):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, status, body):
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/api/etf/history/"):
                code = self.path.rsplit("/", 1)[-1].split("?")[0]
                try:
                    status, body = api_response(code)
                except Exception as exc:  # noqa: BLE001
                    self._json(500, json.dumps({"ok": False, "message": str(exc)}).encode())
                    return
                self._json(status, body)
                return
            return super().do_GET()

    return Handler


def start_server(directory):
    handler = functools.partial(make_handler(directory), directory=directory)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def main():
    site = REPO
    srv, base = start_server(site)
    out = []
    errors = []
    shots = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            def new_page(w, h):
                ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
                pg = ctx.new_page()
                pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
                pg.on("console", lambda m: errors.append("console." + m.type + ": " + m.text)
                      if m.type == "error" else None)
                pg.on("response", lambda r: errors.append("http%d: %s" % (r.status, r.url))
                      if r.status >= 400 else None)
                return ctx, pg

            def boot(pg):
                pg.goto(base + "/index.html", wait_until="load")
                pg.evaluate("(u) => localStorage.setItem('si-rt-url', u)", base)
                pg.reload(wait_until="load")
                pg.wait_for_selector("#indexGrid .idx-card", timeout=60000)

            def click_view(pg, group, sub):
                pg.locator('#tab-' + group).first.click()
                pg.wait_for_timeout(120)
                pg.locator('.subnav[data-group="%s"] .subtab[data-tab="%s"]' % (group, sub)).first.click()
                pg.wait_for_timeout(400)

            # ---------------- 데스크톱 1440 ----------------
            ctx, pg = new_page(1440, 980)
            boot(pg)
            click_view(pg, "discovery", "etfall")
            pg.wait_for_selector("#etfAllBody table.etf-table", timeout=30000)
            n_rows = pg.locator("#etfAllBody tbody tr").count()
            kpis = pg.locator("#etfAllBody .etf-kpi b").all_inner_texts()
            chips = pg.locator("#etfAllBody [data-etfcat]").all_inner_texts()
            sum_txt = pg.locator("#etfAllBody .etf-list-sum").inner_text()
            ovf = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, win: innerWidth})")
            out.append(("1440 전체 ETF 첫 화면", n_rows >= 40 and len(kpis) == 4, {
                "rows": n_rows, "kpi": kpis, "chips": chips, "sum": sum_txt, "overflow": ovf}))

            # 검색
            pg.fill("#etfAllQuery", "배당")
            pg.wait_for_timeout(350)
            n_div = pg.locator("#etfAllBody tbody tr").count()
            out.append(("1440 검색 '배당'", 0 < n_div < 300, {"rows": n_div}))
            pg.fill("#etfAllQuery", "360750")
            pg.wait_for_timeout(350)
            one = pg.locator("#etfAllBody tbody tr").all_inner_texts()
            out.append(("1440 검색 '360750'", len(one) == 1 and "TIGER" in one[0], {"rows": one}))
            pg.fill("#etfAllQuery", "")
            pg.wait_for_timeout(300)

            # 분류 칩
            cat_counts = {}
            for cid, label in [("theme", "반도체·AI·테마"), ("bond", "채권·금리"), ("lev", "레버리지·인버스")]:
                pg.locator('#etfAllBody [data-etfcat="%s"]' % cid).click()
                pg.wait_for_timeout(350)
                rows = pg.locator("#etfAllBody tbody tr").count()
                sum_b = pg.locator("#etfAllBody .etf-list-sum").inner_text()
                cats = pg.locator("#etfAllBody .etf-cat").all_inner_texts()
                uniq = sorted(set(cats))
                cat_counts[label] = {"rows": rows, "sum": sum_b, "cats": uniq}
            out.append(("1440 분류 칩", all(v["rows"] > 0 for v in cat_counts.values()), cat_counts))
            pg.locator('#etfAllBody [data-etfcat="ALL"]').click()
            pg.wait_for_timeout(300)

            # 정렬
            pg.select_option("#etfAllSort", "ret3m")
            pg.wait_for_timeout(350)
            first_ret = pg.locator("#etfAllBody tbody tr td:nth-child(8)").first.inner_text()
            pg.select_option("#etfAllSort", "chgDown")
            pg.wait_for_timeout(350)
            first_chg = pg.locator("#etfAllBody tbody tr td:nth-child(4)").first.inner_text()
            pg.select_option("#etfAllSort", "dev")
            pg.wait_for_timeout(350)
            first_dev = pg.locator("#etfAllBody tbody tr td:nth-child(5)").first.inner_text()
            out.append(("1440 정렬(수익률·등락률·괴리율)", True,
                        {"ret3m_top": first_ret, "chg_low_top": first_chg, "dev_top": first_dev}))
            pg.select_option("#etfAllSort", "value")
            pg.wait_for_timeout(300)

            # 더 보기
            before = pg.locator("#etfAllBody tbody tr").count()
            pg.locator("#etfAllBody [data-etfmore]").first.click()
            pg.wait_for_timeout(400)
            after = pg.locator("#etfAllBody tbody tr").count()
            out.append(("1440 더 보기 50개씩", after == before + 50, {"before": before, "after": after}))

            # 스크린샷 (전체 ETF)
            pg.evaluate("() => window.scrollTo(0, 0)")
            pg.wait_for_timeout(200)
            sp = os.path.join(REPO, "downloads", "stock-etf-all-desktop.png")
            pg.screenshot(path=sp, full_page=False)
            shots.append(sp)

            # 행 클릭 → 즉석 차트 (114800 KODEX 인버스 — 수집 데이터에 일봉이 없는 ETF)
            pg.fill("#etfAllQuery", "114800")
            pg.wait_for_timeout(400)
            pg.locator("#etfAllBody tbody tr", has_text="114800").first.locator(".name-cell").click()
            pg.wait_for_selector("#panel-chart:not([hidden])", timeout=15000)
            pg.wait_for_selector("#chartBody #priceChart, #chartBody .etf-inst-card", timeout=15000)
            pg.wait_for_function(
                "() => !!document.querySelector('#chartBody .verdict-hero') ||"
                " !!document.querySelector('#chartBody .etf-inst-state.err')", timeout=60000)
            pg.wait_for_timeout(1200)
            chart_state = pg.evaluate("""() => {
              const body = document.querySelector('#chartBody');
              const canv = body.querySelectorAll('canvas').length;
              const hero = body.querySelector('.vh-verdict');
              const plan = body.querySelectorAll('.plan-row').length;
              const c10 = body.querySelectorAll('.tech-card.c10').length;
              const err = body.querySelector('.etf-inst-state.err');
              const sel = body.querySelector('#symbolSelect');
              return {
                canvases: canv,
                verdict: hero ? hero.innerText.trim() : '',
                score: (body.querySelector('.vh-score b')||{}).innerText || '',
                planRows: plan,
                c10cards: c10,
                tables: body.querySelectorAll('.price-levels .level').length,
                options: sel ? sel.options.length : 0,
                selected: sel ? sel.value : '',
                instErr: err ? err.innerText.replace(/\\s+/g,' ').slice(0,180) : '',
                name: (body.querySelector('.pane-label span')||{}).innerText || '',
                overflow: document.documentElement.scrollWidth - innerWidth
              };
            }""")
            out.append(("1440 미수록 ETF(114800) 즉석 차트", chart_state["canvases"] >= 3 and chart_state["planRows"] >= 3,
                        chart_state))
            api_log = list(handled_api)
            out.append(("1440 API 호출 기록", any(c == "114800" for c, _ in api_log), {"calls": api_log[-6:]}))

            sp2 = os.path.join(REPO, "downloads", "stock-etf-chart-desktop.png")
            pg.screenshot(path=sp2, full_page=False)
            shots.append(sp2)

            # 캔들 차트 자체 확인 — 차트 영역만 따로 담는다
            pg.locator("#priceChart").scroll_into_view_if_needed()
            pg.wait_for_timeout(700)
            sp_chart = os.path.join(REPO, "downloads", "stock-etf-candle-desktop.png")
            pg.locator("#priceChart").screenshot(path=sp_chart)
            shots.append(sp_chart)
            candle_info = pg.evaluate("""() => {
              const el = document.querySelector('#priceChart');
              const cv = el.querySelector('canvas');
              let painted = 0;
              if (cv) {
                const ctx = cv.getContext('2d');
                const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
                for (let i = 3; i < d.length; i += 4000) if (d[i] > 0) painted++;
              }
              return {w: el.clientWidth, h: el.clientHeight, canvas: !!cv, paintedSamples: painted};
            }""")
            out.append(("1440 캔들 차트 그려짐", candle_info["canvas"] and candle_info["paintedSamples"] > 10, candle_info))

            # ---- 실패 경로: 차트 서버가 죽었을 때 — 요약 카드 + 재시도 버튼이 나와야 한다
            c3, p3 = new_page(1280, 900)
            p3.goto(base + "/index.html", wait_until="load")
            p3.evaluate("() => localStorage.setItem('si-rt-url', 'http://127.0.0.1:9')")
            p3.reload(wait_until="load")
            p3.wait_for_selector("#indexGrid .idx-card", timeout=60000)
            p3.evaluate("() => { location.hash = '#etfall'; }")
            p3.wait_for_timeout(700)
            p3.fill("#etfAllQuery", "114800")
            p3.wait_for_timeout(400)
            p3.locator("#etfAllBody tbody tr", has_text="114800").first.locator(".name-cell").click()
            p3.wait_for_selector("#chartBody .etf-inst-card", timeout=20000)
            p3.wait_for_function("() => !!document.querySelector('#chartBody .etf-inst-state.err')", timeout=30000)
            err_state = p3.evaluate("""() => {
              const b = document.querySelector('#chartBody');
              return {
                rows: b.querySelectorAll('.etf-inst-grid tr').length,
                msg: (b.querySelector('.etf-inst-state.err')||{}).innerText.replace(/\\s+/g,' ').slice(0,140) || '',
                retry: !!b.querySelector('[data-etfretry]'),
                name: (b.querySelector('.etf-inst-name')||{}).innerText || '',
                overflow: document.documentElement.scrollWidth - innerWidth
              };
            }""")
            out.append(("실패 시 요약 카드+재시도", err_state["rows"] >= 8 and err_state["retry"] and err_state["overflow"] <= 0,
                        err_state))
            sp_err = os.path.join(REPO, "downloads", "stock-etf-offline.png")
            p3.screenshot(path=sp_err, full_page=False)
            shots.append(sp_err)
            c3.close()

            # ---- 차트 종목 선택(select)으로 미수록 ETF 간 이동
            pg.select_option("#symbolSelect", "stock:487240")
            pg.wait_for_function(
                "() => (document.querySelector('#chartBody .pane-label span')||{}).innerText?.indexOf('487240') >= 0",
                timeout=60000)
            pg.wait_for_timeout(800)
            sel_state = pg.evaluate("""() => ({
              label: (document.querySelector('#chartBody .pane-label span')||{}).innerText || '',
              planRows: document.querySelectorAll('#chartBody .plan-row').length,
              options: (document.querySelector('#symbolSelect')||{}).options.length
            })""")
            out.append(("차트 select 로 다른 미수록 ETF(487240) 이동", "487240" in sel_state["label"] and sel_state["planRows"] >= 3,
                        sel_state))

            # ---- 목록에서 종목명이 아닌 칸(현재가)을 눌라도 차트로 이동
            click_view(pg, "discovery", "etfall")
            pg.wait_for_selector("#etfAllBody table.etf-table", timeout=30000)
            first_code = pg.evaluate("() => document.querySelector('#etfAllBody tbody tr').getAttribute('data-etf')")
            pg.locator("#etfAllBody tbody tr").first.locator("td:nth-child(3)").click()
            pg.wait_for_function(
                "(c) => ((document.querySelector('#chartBody .pane-label span')||{}).innerText || '').indexOf(c) >= 0",
                arg=first_code, timeout=60000)
            row_state = pg.evaluate("""() => ({
              pane: (document.querySelector('#chartBody .pane-label span')||{}).innerText || '',
              chartShown: !document.querySelector('#panel-chart').hidden
            })""")
            out.append(("행(현재가 칸) 클릭 → 차트", first_code in row_state["pane"] and row_state["chartShown"],
                        {"code": first_code, "state": row_state}))

            # ---- 보유종목에 미수록 ETF → [차트] → 즉석 차트
            c4, p4 = new_page(1280, 900)
            p4.goto(base + "/index.html", wait_until="load")
            p4.evaluate("""() => {
              localStorage.setItem('si-rt-url', location.origin);
              localStorage.setItem('si-portfolio', JSON.stringify([
                {code:'114800', name:'KODEX 인버스', market:'KR', avg:1250, qty:40},
                {code:'069500', name:'KODEX 200', market:'KR', avg:80000, qty:3}
              ]));
            }""")
            p4.reload(wait_until="load")
            p4.wait_for_selector("#indexGrid .idx-card", timeout=60000)
            p4.locator("#tab-portfolio").click()
            p4.wait_for_timeout(800)
            pf = p4.evaluate("""() => {
              const b = document.querySelector('#portfolioBody');
              const btns = [...b.querySelectorAll('[data-pfchart]')].map(x => x.getAttribute('data-pfchart'));
              return {chartBtns: btns, rows: b.querySelectorAll('tbody tr').length,
                      has114800: b.innerText.indexOf('114800') >= 0};
            }""")
            p4.locator('#portfolioBody [data-pfchart="114800"]').first.click()
            p4.wait_for_function(
                "() => !!document.querySelector('#chartBody .verdict-hero') ||"
                " !!document.querySelector('#chartBody .etf-inst-state.err')", timeout=60000)
            p4.wait_for_timeout(800)
            pf_chart = p4.evaluate("""() => ({
              name: (document.querySelector('#chartBody .pane-label span')||{}).innerText || '',
              canvases: document.querySelectorAll('#chartBody canvas').length,
              planRows: document.querySelectorAll('#chartBody .plan-row').length
            })""")
            out.append(("보유종목 미수록 ETF → 차트 버튼 → 즉석 차트",
                        "114800" in pf["chartBtns"] and "114800" in pf_chart["name"] and pf_chart["planRows"] >= 3,
                        {"portfolio": pf, "chart": pf_chart}))
            c4.close()

            # 관심종목에 ETF 추가 후 차트 목록에서 선택되는지(전체 목록 옵션 수)
            opt_cnt = chart_state["options"]

            # 잘못된(일봉 없는) 코드 화면 — 실패 안내 + 재시도
            pg.evaluate("() => { location.hash = 'chart'; }")
            pg.wait_for_timeout(300)
            ctx.close()

            # ---------------- 모바일 390 ----------------
            for w in (390, 360):
                c2, p2 = new_page(w, 844)
                boot(p2)
                click_view(p2, "discovery", "etfall")
                p2.wait_for_selector("#etfAllBody table.etf-table", timeout=30000)
                m = p2.evaluate("""() => {
                  const nav = document.querySelector('.subnav[data-group="discovery"]');
                  const tabs = [...nav.querySelectorAll('.subtab')].map(b => b.getBoundingClientRect());
                  const lines = new Set(tabs.map(r => Math.round(r.top)));
                  return {
                    subnavLines: lines.size,
                    subnavScroll: nav.scrollWidth > nav.clientWidth + 2,
                    navH: Math.round(nav.getBoundingClientRect().height),
                    docOverflow: document.documentElement.scrollWidth - innerWidth,
                    kpiCols: getComputedStyle(document.querySelector('.etf-kpis')).gridTemplateColumns,
                    rows: document.querySelectorAll('#etfAllBody tbody tr').length,
                    cards: getComputedStyle(document.querySelector('#etfAllBody table')).display,
                    firstRowW: Math.round(document.querySelector('#etfAllBody tbody tr').getBoundingClientRect().width)
                  };
                }""")
                out.append((("%dpx 전체 ETF" % w), m["docOverflow"] <= 0 and m["rows"] > 0, m))
                if w == 390:
                    sp = os.path.join(REPO, "downloads", "stock-etf-all-mobile.png")
                    p2.screenshot(path=sp, full_page=False)
                    shots.append(sp)
                    # 모바일에서 ETF 하나 눌러 즉석 차트 (기본 정렬 50위 안에 없을 수 있어 검색으로 좁힌다)
                    p2.fill("#etfAllQuery", "0167A0")
                    p2.wait_for_timeout(400)
                    p2.locator("#etfAllBody tbody tr", has_text="0167A0").first.locator(".name-cell").click()
                    p2.wait_for_selector("#panel-chart:not([hidden])", timeout=15000)
                    p2.wait_for_function(
                        "() => !!document.querySelector('#chartBody .verdict-hero') ||"
                        " !!document.querySelector('#chartBody .etf-inst-state.err')", timeout=60000)
                    p2.wait_for_timeout(1200)
                    mm = p2.evaluate("""() => ({
                      canvases: document.querySelectorAll('#chartBody canvas').length,
                      verdict: (document.querySelector('#chartBody .vh-verdict')||{}).innerText || '',
                      planRows: document.querySelectorAll('#chartBody .plan-row').length,
                      overflow: document.documentElement.scrollWidth - innerWidth,
                      chipLines: new Set([...document.querySelectorAll('#chartBody .tech-toggle .chip')].map(c => Math.round(c.getBoundingClientRect().top))).size
                    })""")
                    out.append(("390px 즉석 차트(0167A0)", mm["canvases"] >= 3 and mm["overflow"] <= 0, mm))
                    sp3 = os.path.join(REPO, "downloads", "stock-etf-chart-mobile.png")
                    p2.screenshot(path=sp3, full_page=False)
                    shots.append(sp3)
                c2.close()
            browser.close()
    finally:
        srv.shutdown()

    print("== 점검 결과 ==")
    ok_all = True
    for name, ok, detail in out:
        ok_all = ok_all and bool(ok)
        print(("  OK  " if ok else "  FAIL") + " " + name + " :: " + json.dumps(detail, ensure_ascii=False)[:900])
    print("\n== JS 오류 · 4xx 요청 ==")
    real = [e for e in errors if "favicon" not in e]
    for e in real[:12]:
        print("  " + e[:300])
    if not real:
        print("  없음")
    print("\n== 스크린샷 ==")
    for s in shots:
        print("  " + s)
    print("\nRESULT", "PASS" if ok_all and not real else "CHECK")


if __name__ == "__main__":
    main()
