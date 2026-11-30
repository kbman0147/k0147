#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
app.js 실행 하네스(개발용 자체 점검).
실제 브라우저가 없는 환경에서, 최소 DOM/브라우저 API 스텁을 붙여 app.js 의 렌더 경로를
그대로 실행해 보고 런타임 오류와 비정상 문자열(undefined/NaN)을 찾는다.
"""
import json
import re
import sys
import textwrap

import quickjs

ROOT = "stock-platform"
DATA = open(f"{ROOT}/data/market_data.json", encoding="utf-8").read()
COMPANIES = open(f"{ROOT}/data/company_reports.json", encoding="utf-8").read()
APP = open(f"{ROOT}/app.js", encoding="utf-8").read()

SHIM = r"""
var __errors = [];
var __els = {};
var __tabEls = [];
var __log = [];

function makeEl(name) {
  var el = {
    _name: name, _html: '', textContent: '', hidden: false, value: '', title: '',
    clientWidth: 900, clientHeight: 340, scrollTop: 0,
    classList: { add: function(){}, remove: function(){}, toggle: function(){}, contains: function(){ return false; } },
    addEventListener: function(ev, fn) { (this._h = this._h || {})[ev] = fn; },
    removeEventListener: function(){},
    getAttribute: function(k) { return (this._attrs || {})[k]; },
    setAttribute: function(k, v) { (this._attrs = this._attrs || {})[k] = v; },
    focus: function(){}, remove: function(){}, appendChild: function(){},
    scrollIntoView: function(){},
    querySelector: function() { return null; },
    querySelectorAll: function(sel) { return parseEls(sel, this._html || ''); },
    insertAdjacentHTML: function(pos, html) { this._html = (this._html || '') + html; },
    set innerHTML(v) { this._html = String(v); },
    get innerHTML() { return this._html; }
  };
  Object.defineProperty(el, 'innerHTML', {
    get: function(){ return this._html; },
    set: function(v){ this._html = String(v); }
  });
  return el;
}

function elFor(sel) {
  if (!__els[sel]) __els[sel] = makeEl(sel);
  return __els[sel];
}

// 탭 버튼 6개
['indices','supply','liquidity','screener','chart','company'].forEach(function(t){
  var e = makeEl('.tab:'+t);
  e.setAttribute('data-tab', t);
  __tabEls.push(e);
});

var document = {
  querySelector: function(sel) { return elFor(sel); },
  querySelectorAll: function(sel) { return parseEls(sel, (__els['#screenBody'] || {})._html || ''); },
  addEventListener: function(ev, fn) { if (ev === 'DOMContentLoaded') __bootFn = fn; },
  createElement: function() { return makeEl('new'); },
  documentElement: { _attrs: {}, setAttribute: function(k,v){ this._attrs[k]=v; }, getAttribute: function(k){ return this._attrs[k] || 'dark'; } },
  body: makeEl('body')
};
var __parsed = {};
var __parseCache = {};
function parseEls(sel, html) {
  if (sel === '.tab') return __tabEls;
  var key = sel + '|' + html.length + '|' + html.slice(0, 40);
  if (__parseCache[key]) { __parsed[sel] = __parseCache[key]; return __parseCache[key]; }
  var out = [], m, re, e;
  if (sel === '[data-tag]') {
    re = /data-tag="([^"]+)"/g;
    while ((m = re.exec(html))) { e = makeEl('chip:' + m[1]); e.setAttribute('data-tag', m[1]); out.push(e); }
  } else if (sel === 'th[data-sort]') {
    re = /data-sort="([^"]+)"/g;
    while ((m = re.exec(html))) { e = makeEl('th:' + m[1]); e.setAttribute('data-sort', m[1]); out.push(e); }
  } else if (sel === '[data-target]') {
    re = /data-target="([^"]+)"/g;
    while ((m = re.exec(html))) { e = makeEl('tgt:' + m[1]); e.setAttribute('data-target', m[1]); out.push(e); }
  }
  __parseCache[key] = out;
  __parsed[sel] = out;
  return out;
}
var __bootFn = null;
var window = {
  matchMedia: function(){ return { matches: false }; },
  scrollTo: function(){},
  addEventListener: function(){},
  ResizeObserver: undefined
};
var location = { protocol: 'https:', href: 'https://example.invalid/' };
var localStorage = { _d: {}, getItem: function(k){ return this._d[k] || null; }, setItem: function(k,v){ this._d[k]=v; } };
function getComputedStyle(node) { return { getPropertyValue: function(n){ return ({'--up':'#ff4d6a','--down':'#2ebd85','--warn':'#ffb020','--accent':'#4f8cff','--text-faint':'#66748c','--line':'#232c3d','--line-soft':'#1b2432'})[n] || '#888'; } }; }

var DATA = null;
var DATA2 = null;
function payloadFor(url) {
  return (String(url).indexOf("company_reports") >= 0 && DATA2) ? DATA2 : DATA;
}
function fetchStub(url) {
  var __payload = payloadFor(url);
  return {
    then: function(onOk) {
      try {
        var r = {
          ok: true,
          json: function() {
            return {
              then: function(cb) {
                try { cb(__payload); } catch (e) { __errors.push('render: ' + (e && e.stack ? e.stack : e)); }
                return { then: function(){ return this; }, catch: function(){ return this; } };
              },
              catch: function(){ return this; }
            };
          }
        };
        return onOk(r);
      } catch (e) {
        __errors.push('fetch-then: ' + (e && e.stack ? e.stack : e));
        return { then: function(){ return this; }, catch: function(){ return this; } };
      }
    },
    catch: function() { return this; }
  };
}
function fetch(url) { __log.push('fetch ' + url); return fetchStub(url); }

function seriesStub(name) {
  return {
    setData: function(d) {
      if (!Array.isArray(d)) __errors.push(name + '.setData: not an array');
      else d.forEach(function(pt){ if (pt && (pt.value === undefined && pt.close === undefined)) __errors.push(name + '.setData: bad point ' + JSON.stringify(pt)); });
    },
    createPriceLine: function(){}, applyOptions: function(){}, setMarkers: function(){}
  };
}
var LightweightCharts = {
  CrosshairMode: { Normal: 0 },
  createChart: function(el, opts) {
    __log.push('createChart ' + (el && el._name));
    return {
      addCandlestickSeries: function(){ return seriesStub('candle'); },
      addLineSeries: function(){ return seriesStub('line'); },
      addHistogramSeries: function(){ return seriesStub('hist'); },
      timeScale: function(){ return { fitContent: function(){}, subscribeVisibleLogicalRangeChange: function(){}, setVisibleLogicalRange: function(){} }; },
      applyOptions: function(){}, remove: function(){}
    };
  }
};
var console = { log: function(){}, warn: function(){}, error: function(m){ __errors.push('console.error: ' + m); } };
"""

RUNNER = r"""
DATA = __DATA__;
__BOOT__();
var out = {errors: __errors.slice(), log: __log.slice(), html: {}, tabs: {}};
['#indexGrid','#supplyBody','#liquidityBody','#screenBody','#chartBody','#disclaimer','#metaLine','#asofPill','#supplyAsOf','#errorBox'].forEach(function(s){
  out.html[s] = (__els[s] ? __els[s]._html || (__els[s].textContent || '') : '');
});
out.metaLine = __els['#metaLine'] ? __els['#metaLine'].textContent : '';

// 탭 전환을 실제 클릭 핸들러로 실행
__tabEls.forEach(function(t){
  var h = (t._h || {}).click;
  if (h) { try { h(); } catch(e) { out.errors.push('tab click ' + t.getAttribute('data-tab') + ': ' + (e && e.stack ? e.stack : e)); } }
});
out.afterTabs = {
  chart: __els['#chartBody'] ? __els['#chartBody']._html : '',
  supply: __els['#supplyBody'] ? __els['#supplyBody']._html : '',
  screener: __els['#screenBody'] ? __els['#screenBody']._html : ''
};

// 스크리너 상호작용: 필터 칩 클릭 → 행 수, 정렬 클릭 → 첫 행
function rowCount(html) { return (html.match(/<tr>/g) || []).length; }
function firstName(html) { var m = html.match(/<td class="name-cell"[^>]*>([^<]+)</); return m ? m[1] : null; }
out.inter = {};
var chips = __parsed['[data-tag]'] || [];
if (chips.length) {
  var chip = chips[0];
  var tag = chip.getAttribute('data-tag');
  var before = rowCount(__els['#screenBody']._html);
  try { chip._h.click(); } catch(e) { out.errors.push('chip: ' + e); }
  out.inter.filter = { tag: tag, before: before, after: rowCount(__els['#screenBody']._html),
                       on: (__els['#screenBody']._html.match(/class="chip on"/g) || []).length };
  // 필터 해제
  var chips2 = __parsed['[data-tag]'] || [];
  var same = chips2.filter(function(c){ return c.getAttribute('data-tag') === tag; })[0];
  if (same) { try { same._h.click(); } catch(e) { out.errors.push('chip off: ' + e); } }
}
var ths = __parsed['th[data-sort]'] || [];
if (ths.length) {
  var first = firstName(__els['#screenBody']._html);
  var th = ths.filter(function(x){ return x.getAttribute('data-sort') === 'change_pct'; })[0] || ths[0];
  try { th._h.click(); } catch(e) { out.errors.push('sort: ' + e); }
  out.inter.sort = { col: th.getAttribute('data-sort'), before: first, after: firstName(__els['#screenBody']._html) };
}

// 종목명 클릭 → 차트 탭 이동 확인
var tgts = __parsed['[data-target]'] || [];
var stockTgt = tgts.filter(function(x){ var v = x.getAttribute('data-target'); return v.indexOf('stock:') === 0; })[0];
if (stockTgt) {
  try { stockTgt._h.click(); } catch(e) { out.errors.push('stock target: ' + e); }
  out.inter.stockClick = { target: stockTgt.getAttribute('data-target'),
                            chartHasName: stockTgt.getAttribute('data-target') };
  var cm = (__els['#chartBody']._html || '').match(/<div class="signal-label">([^<]*)</);
  out.inter.stockClick.signalLabel = cm ? cm[1] : null;
}
// 지수 카드 클릭
var idxTgt = (__parsed['[data-target]'] || []).filter(function(x){ return x.getAttribute('data-target').indexOf('index:') === 0; });
if (!idxTgt.length) {
  // #indexGrid 의 data-target 파싱은 #screenBody 기준이므로 직접 파싱
  idxTgt = parseEls('[data-target]', __els['#indexGrid']._html).filter(function(x){ return x.getAttribute('data-target').indexOf('index:') === 0; });
}
if (idxTgt.length) {
  try { idxTgt[idxTgt.length - 1]._h.click(); } catch(e) { out.errors.push('index target: ' + e); }
  var nm = (__els['#chartBody']._html || '').match(/<div class="pane-label"><span>([^<]*)</);
  out.inter.indexClick = { target: idxTgt[idxTgt.length - 1].getAttribute('data-target'), pane: nm ? nm[1] : null };
}

// 차트 탭 select 변경 시뮬레이션
var sel = __els['#symbolSelect'];
if (sel && sel._h && sel._h.change) {
  sel.value = 'stock:NVDA';
  try { sel._h.change(); } catch(e) { out.errors.push('select change: ' + e); }
  var nm2 = (__els['#chartBody']._html || '').match(/<div class="pane-label"><span>([^<]*)</);
  out.inter.selectChange = nm2 ? nm2[1] : null;
} else {
  out.inter.selectChange = 'select 핸들러 없음';
}
// 기업분석: 종목명 검색 → 리포트 발행
out.company = {};
try {
  var q1 = __els['#companyQuery'];
  var b1 = __els['#companySearchBtn'];
  if (q1) q1.value = '삼성전자';
  if (b1 && b1._h && b1._h.click) b1._h.click();
  out.company.byName = (__els['#companyBody'] || {})._html || '';
} catch (e) { out.errors.push('company name search: ' + (e && e.stack ? e.stack : e)); }
// 기업분석: 미수록 사업자번호 → DART 안내 카드
try {
  var q2 = __els['#companyQuery'];
  var b2 = __els['#companySearchBtn'];
  if (q2) q2.value = '123-45-67890';
  if (b2 && b2._h && b2._h.click) b2._h.click();
  out.company.byBizUnknown = (__els['#companyBody'] || {})._html || '';
  if (q2) q2.value = '';
} catch (e) { out.errors.push('company biz search: ' + (e && e.stack ? e.stack : e)); }
// 테마 토글
try { var tb = (__els['#themeBtn']._h || {}).click; if (tb) tb(); } catch(e) { out.errors.push('theme: ' + e); }
// 새로고침
try { var rb = (__els['#reloadBtn']._h || {}).click; if (rb) rb(); } catch(e) { out.errors.push('reload: ' + e); }
out.errors = out.errors.concat(__errors);
JSON.stringify(out);
"""


def main() -> int:
    fail_mode = '--fail-fetch' in sys.argv
    ctx = quickjs.Context()
    ctx.eval(SHIM)
    if fail_mode:
        ctx.eval('''
fetch = function(){ return {
  then: function(){ return { then: function(){ return this; }, catch: function(cb){ cb(new Error('HTTP 404 (테스트)')); return this; } }; },
  catch: function(){ return this; }
};};
''')
    ctx.eval("var __DATA__ = " + json.dumps(json.loads(DATA)) + ";")
    ctx.eval("var DATA2 = " + json.dumps(json.loads(COMPANIES)) + ";")
    ctx.eval(APP)
    ctx.eval("var __BOOT__ = __bootFn;")
    runner = RUNNER.replace("__BOOT__", "__bootFn")
    ctx.eval(runner)
    res = json.loads(ctx.eval("JSON.stringify(out)"))

    ok = True
    if fail_mode:
        html = res["html"].get("#errorBox", "") or (res.get("errorBox") or "")
        print("== fetch 실패 모드 ==")
        print("  errorBox:", (html or "(비어 있음)")[:160])
        print("  런타임 오류:", res["errors"] or "없음")
        return 0 if (html and "불러오지 못했습니다" in html and not res["errors"]) else 1
    print("== 실행 로그 ==")
    for line in res["log"][:8]:
        print("  " + line)

    print("\n== 렌더 결과 ==")
    for sel, html in res["html"].items():
        flag = ""
        if re.search(r"\bundefined\b", html):
            flag += " [undefined 발견]"
        if re.search(r"\bNaN\b", html):
            flag += " [NaN 발견]"
        if flag:
            ok = False
        print(f"  {sel:14s} {len(html):6d} bytes{flag}")

    print("\n  metaLine:", res["metaLine"])

    # 접힘 검증: 주요 이름이 실제로 HTML 에 있는지
    checks = [
        ("지수 카드 코스피", "코스피" in res["html"]["#indexGrid"]),
        ("지수 카드 S&P 500", "S&amp;P 500" in res["html"]["#indexGrid"] or "S&P 500" in res["html"]["#indexGrid"]),
        ("수급 외국인", "외국인" in res["html"]["#supplyBody"]),
        ("수급 베이시스", "베이시스" in res["html"]["#supplyBody"]),
        ("유동성 온도", "온도" in res["html"]["#liquidityBody"]),
        ("유동성 달러인덱스", "달러 인덱스" in res["html"]["#liquidityBody"]),
        ("스크리너 삼성전자", "삼성전자" in res["html"]["#screenBody"]),
        ("스크리너 필터칩", "저평가" in res["html"]["#screenBody"]),
        ("차트 탭 시그널", "기술적 지표 종합" in res["afterTabs"]["chart"]),
        ("차트 탭 지지/저항", "지지 S1" in res["afterTabs"]["chart"]),
        ("차트 안내문", "투자 자문이 아닙니다" in res["afterTabs"]["chart"]),
        ("면책 문구", len(res["html"]["#disclaimer"]) > 20),
    ]
    comp = (res.get("company") or {})
    by_name = comp.get("byName") or ""
    by_biz = comp.get("byBizUnknown") or ""
    checks += [
        ("차트 5대 기법 표", "차트 5대 기법 비교" in res["afterTabs"]["chart"]),
        ("매매 타이밍 조언 카드", "advice-card" in res["afterTabs"]["chart"]),
        ("유동성 국채금리", "주요국 국채금리" in res["html"]["#liquidityBody"]),
        ("유동성 금리차 해석", "금리차 해석" in res["html"]["#liquidityBody"]),
        ("기업분석 검색 리포트", "기업 개요" in by_name and "사업자등록번호" in by_name),
        ("기업분석 미수록 안내", "DART" in by_biz and "찾지 못했습니다" in by_biz),
    ]
    for label, html in (("기업분석 리포트", by_name), ("기업분석 미수록", by_biz)):
        if re.search(r"\bundefined\b", html) or re.search(r"\bNaN\b", html):
            ok = False
            print(f"  !! {label} HTML에 undefined/NaN")
            break
    print("\n== 콘텐츠 확인 ==")
    for name, passed in checks:
        print(f"  {'OK ' if passed else 'FAIL'} {name}")
        if not passed:
            ok = False

    print("\n== 상호작용 ==")
    inter = res.get("inter") or {}
    for k, v in inter.items():
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
    if inter.get("filter"):
        f = inter["filter"]
        if not (f["after"] < f["before"] and f["on"] == 1):
            ok = False
            print("  !! 필터 동작 이상")
    if inter.get("sort"):
        s = inter["sort"]
        if s["before"] == s["after"]:
            print("  (참고) 정렬 후 첫 행이 동일 — 데이터상 우연일 수 있음")
    if inter.get("selectChange") and "NVIDIA" not in str(inter["selectChange"]):
        ok = False
        print("  !! 셀렉트 변경 반영 안 됨")

    print("\n== 런타임 오류 ==")
    if res["errors"]:
        ok = False
        for e in res["errors"]:
            print("  " + str(e)[:600])
    else:
        print("  없음")

    # 샘플 HTML 일부 출력
    print("\n== 기업분석 렌더 ==")
    print("  리포트 길이:", len(by_name), "바이트 · 미수록 안내 길이:", len(by_biz), "바이트")

    print("\n== 샘플 (지수 카드 1개) ==")
    m = re.search(r"<article.*?</article>", res["html"]["#indexGrid"], re.S)
    if m:
        print(textwrap.indent(m.group(0)[:700], "  "))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
