#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""배포본(GitHub Pages) 실사이트 점검 — 전체 ETF 화면 + 즉석 차트 연결.

    python3 stock-platform/scripts/check_etf_live.py [--api-base https://...]

서버 주소(--api-base)를 주지 않으면 기본값(Railway)을 쓴다. Railway 가 내려가 있으면
요약 카드 + 재시도 안내가 나오는지까지 확인한다(화면이 깨지지 않아야 한다).
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = "https://kbman0147.github.io/k0147/"
API = ""
for i, a in enumerate(sys.argv):
    if a == "--api-base" and i + 1 < len(sys.argv):
        API = sys.argv[i + 1]


def main():
    errors = []
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 980})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        pg.on("console", lambda m: errors.append("console.error: " + m.text) if m.type == "error" else None)
        pg.goto(LIVE, wait_until="load")
        if API:
            pg.evaluate("(u) => localStorage.setItem('si-rt-url', u)", API)
            pg.reload(wait_until="load")
        pg.wait_for_selector("#indexGrid .idx-card", timeout=90000)
        ver = pg.evaluate("() => (document.querySelector('script[src*=\"app.js\"]') || {}).src || ''")
        pg.locator("#tab-discovery").click()
        pg.wait_for_timeout(200)
        pg.locator('.subnav[data-group="discovery"] .subtab[data-tab="etfall"]').first.click()
        pg.wait_for_selector("#etfAllBody table.etf-table", timeout=60000)
        etf = pg.evaluate("""() => ({
          rows: document.querySelectorAll('#etfAllBody tbody tr').length,
          kpi: [...document.querySelectorAll('#etfAllBody .etf-kpi b')].map(x => x.innerText),
          chips: document.querySelectorAll('#etfAllBody [data-etfcat]').length,
          overflow: document.documentElement.scrollWidth - innerWidth
        })""")
        out.append(("배포본 전체 ETF 화면", etf["rows"] > 0 and etf["chips"] == 8 and etf["overflow"] <= 0, etf))
        pg.fill("#etfAllQuery", "114800")
        pg.wait_for_timeout(500)
        pg.locator("#etfAllBody tbody tr", has_text="114800").first.locator(".name-cell").click()
        pg.wait_for_function(
            "() => !!document.querySelector('#chartBody .verdict-hero') ||"
            " !!document.querySelector('#chartBody .etf-inst-state.err')", timeout=90000)
        pg.wait_for_timeout(1500)
        st = pg.evaluate("""() => {
          const b = document.querySelector('#chartBody');
          return {
            canvases: b.querySelectorAll('canvas').length,
            verdict: (b.querySelector('.vh-verdict')||{}).innerText || '',
            planRows: b.querySelectorAll('.plan-row').length,
            c10: b.querySelectorAll('.tech-card.c10').length,
            err: (((b.querySelector('.etf-inst-state.err')||{}).innerText) || '').replace(/\\s+/g,' ').slice(0,160)
          };
        }""")
        live_api = pg.evaluate("""async () => {
          const base = localStorage.getItem('si-rt-url') || 'https://k0147-production.up.railway.app';
          try {
            const r = await fetch(base + '/api/etf/history/069500');
            const j = await r.json().catch(() => ({}));
            return {status: r.status, ok: j.ok, count: j.count, last: j.last_date};
          } catch (e) { return {status: 0, err: String(e)}; }
        }""")
        out.append(("배포본 미수록 ETF(114800) 즉석 차트", st["canvases"] >= 3 and st["planRows"] >= 3, st))
        out.append(("배포본에서 본 일봉 API 상태", bool(live_api.get("ok")), live_api))
        ctx.close()
        b.close()
    for name, ok, detail in out:
        print(("  OK  " if ok else "  FAIL") + " " + name + " :: " + json.dumps(detail, ensure_ascii=False)[:700])
    print("  JS 오류:", [e[:160] for e in errors] or "없음")
    print("  app.js:", ver)
    return all(o[1] for o in out)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
