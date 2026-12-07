#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ETF 일봉 API 점검 — realtime_server 를 띄우지 않고 ASGI 인프로세스로 호출한다.

    python3 stock-platform/scripts/test_etf_history.py

확인 항목: 정상 코드 · 영문 섞인 신형 코드 · 봉 수 옵션 · 캐시 · 잘못된 코드 · 없는 코드.
"""
import asyncio
import json
import os
import sys

import httpx

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "realtime_server"))
import main as realtime  # noqa: E402


async def run():
    tr = httpx.ASGITransport(app=realtime.app)
    rows = []
    async with httpx.AsyncClient(transport=tr, base_url="http://test") as c:
        for path, want in (("/api/etf/history/069500", 200),
                           ("/api/etf/history/114800", 200),
                           ("/api/etf/history/0167A0", 200),
                           ("/api/etf/history/069500?count=60", 200),
                           ("/api/etf/history/12345", 400),
                           ("/api/etf/history/999999", 404)):
            r = await c.get(path)
            d = r.json()
            ok = r.status_code == want and (d.get("ok") is (want == 200))
            n = d.get("count") or 0
            if want == 200:
                ok = ok and n >= 30 and len(d.get("bars") or []) == n
                bar = (d.get("bars") or [{}])[-1]
                ok = ok and bar.get("close") and bar.get("time")
            rows.append({"path": path, "status": r.status_code, "ok": ok,
                         "name": d.get("name"), "count": n,
                         "first": d.get("first_date"), "last": d.get("last_date"),
                         "error": d.get("error")})
        r2 = await c.get("/api/etf/history/069500")
        cached = r2.json().get("cached")
        r3 = await c.get("/")
        version = r3.json().get("version")
    for x in rows:
        print(("  OK  " if x["ok"] else "  FAIL") + " " + x["path"] +
              " => " + json.dumps({k: x[k] for k in ("status", "name", "count", "first", "last", "error")}, ensure_ascii=False))
    print("  캐시 재조회 cached=%s (True 여야 정상)" % cached)
    print("  서버 버전 %s" % version)
    return all(x["ok"] for x in rows) and cached is True


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(run()) else 1)
