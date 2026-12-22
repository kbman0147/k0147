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
# 추세전환 점수 추이 그래프의 X축 날짜 — 데이터 20거래일이 라벨로 하나도 빠짐없이 나오는지 비교한다.
TR_DATES = ["%s.%s" % (d[5:7], d[8:10])
            for d in [h.get("date", "") for h in json.loads(DATA).get("trend_reversal", {}).get("history", [])]
            if len(d) >= 10]
# 2단계 시점 배지(1차매집·2차매집·1차축소·2차매도)는 '그 단계에 들어온 첫날' 하나씩 — 기대 개수를 데이터에서 직접 센다.
TR_HIST = [h for h in json.loads(DATA).get("trend_reversal", {}).get("history", []) if h.get("date")]
TR_MK = {"buy1": 0, "buy2": 0, "cut1": 0, "sell2": 0}
for _i in range(1, len(TR_HIST)):
    _p, _c = TR_HIST[_i - 1].get("level"), TR_HIST[_i].get("level")
    if _c == 1 and _p == 2:
        TR_MK["buy1"] += 1
    elif _c == 0 and _p != 0:
        TR_MK["buy2"] += 1
    elif _c == 1 and _p == 0:
        TR_MK["cut1"] += 1
    elif _c == 2 and _p != 2:
        TR_MK["sell2"] += 1
TR_MK_ALL = sum(TR_MK.values())
COMPANIES = open(f"{ROOT}/data/company_reports.json", encoding="utf-8").read()
try:
    KRX = open(f"{ROOT}/data/krx_list.json", encoding="utf-8").read()
except OSError:
    KRX = '{"items":[]}'
try:
    RATIO = open(f"{ROOT}/data/liquidity_ratio.json", encoding="utf-8").read()
except OSError:
    RATIO = '{"series":{"dates":[],"deposit":[],"credit":[],"mcap":[]}}'
APP = open(f"{ROOT}/app.js", encoding="utf-8").read()
INDEX_HTML = open(f"{ROOT}/index.html", encoding="utf-8").read()


def _elder_opt_events(closes):
    """📊 최적화 엘더 MACD — app.js `_elderMacdRun` 과 같은 식(2026-12-20 최적화 규칙).
    · 진입(모두 만족): hist<0 & hist[i]>hist[i-1] & hist[i-1]<=hist[i-2] & 종가>MA200 & MA60>MA200 &
      종가>MA20 & MACD선(12,26)>0
    · 청산: 수익률<=-6% 또는 종가<MA200(손절) / hist>=0(골든크로스) / 진입 후 20봉(타임스탑)
      손절은 실제 적용선 max(진입가×0.94, MA200)이 먼저 닿는 쪽으로 stop6 / stop200 을 가른다."""
    n = len(closes)
    if n < 60:
        return []

    def _ema(vals, ln):
        out = [None] * len(vals)
        k = 2.0 / (ln + 1)
        prev = None
        for _i, _v in enumerate(vals):
            if prev is None:
                if _i == ln - 1:
                    prev = sum(vals[:ln]) / ln
                    out[_i] = prev
            else:
                prev = _v * k + prev * (1 - k)
                out[_i] = prev
        return out

    def _sma(vals, ln):
        out = [None] * len(vals)
        s = 0.0
        for _i, _v in enumerate(vals):
            s += _v
            if _i >= ln:
                s -= vals[_i - ln]
            if _i >= ln - 1:
                out[_i] = s / ln
        return out

    ma20, ma60, ma200 = _sma(closes, 20), _sma(closes, 60), _sma(closes, 200)
    ef, es = _ema(closes, 12), _ema(closes, 26)
    line = [None if (ef[i] is None or es[i] is None) else ef[i] - es[i] for i in range(n)]
    sv = _ema([x for x in line if x is not None], 9)
    sig = [None] * n
    _j = 0
    for i, x in enumerate(line):
        if x is not None:
            sig[i] = sv[_j]
            _j += 1
    hist = [None if (line[i] is None or sig[i] is None) else line[i] - sig[i] for i in range(n)]
    ev = []
    hold = False
    ei = -1
    for i in range(n):
        if hist[i] is None or line[i] is None or ma20[i] is None or ma60[i] is None or ma200[i] is None:
            continue
        if hold:
            ret = (closes[i] / closes[ei] - 1) * 100
            stop6 = ret <= -6.0
            stop200 = closes[i] < ma200[i]
            ex = None
            if stop6 or stop200:
                ex = "stop6" if (stop6 and (closes[ei] * 0.94 >= ma200[i] or not stop200)) else "stop200"
            elif hist[i] >= 0:
                ex = "golden"
            elif i - ei >= 20:
                ex = "time"
            if ex:
                _l6 = closes[ei] * 0.94
                ev.append(dict(entryIdx=ei, exitIdx=i, exitType=ex, retPct=ret,
                               entry=closes[ei], ma200=ma200[i],
                               stopLine=max(_l6, ma200[i]),
                               stopKind=("stop6" if _l6 >= ma200[i] else "stop200"),
                               hold=i - ei))
                hold = False
            continue
        if (hist[i] < 0 and hist[i - 1] is not None and hist[i - 2] is not None
                and hist[i] > hist[i - 1] and hist[i - 1] <= hist[i - 2]
                and closes[i] > ma200[i] and ma60[i] > ma200[i] and closes[i] > ma20[i] and line[i] > 0):
            hold = True
            ei = i
    if hold:
        ret = (closes[-1] / closes[ei] - 1) * 100
        _l6 = closes[ei] * 0.94
        ev.append(dict(entryIdx=ei, exitIdx=None, exitType="open", retPct=ret,
                       entry=closes[ei], ma200=ma200[-1],
                       stopLine=max(_l6, ma200[-1]),
                       stopKind=("stop6" if _l6 >= ma200[-1] else "stop200"),
                       hold=n - 1 - ei, age=n - 1 - ei))
    return ev


def _elder_opt_exit_codes():
    """청산 사건이 있는 종목 코드 — 브라우저 하네스가 차트 청산 화살표를 확인할 종목을 찾을 때 쓴다."""
    try:
        md = json.loads(DATA)
    except Exception:
        return []
    rows = []
    for s in md.get("stocks") or []:
        cl = ((s.get("candles") or {}).get("close")) or []
        closed = [e for e in _elder_opt_events(cl) if e["exitIdx"] is not None]
        if closed and s.get("code"):
            rows.append((len(closed), str(s.get("code"))))
    rows.sort(key=lambda x: -x[0])
    return [c for _, c in rows]

SHIM = r"""
var __errors = [];
var __els = {};
var __tabEls = [];
var __log = [];
var __markers = {};   /* 시리즈별 setMarkers 호출 기록(TD 9 화살표 검증) */
var __plines = {};    /* 시리즈별 createPriceLine 기록(위험선·10일선 검증) */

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

// 탭 버튼 17개(묶음 메뉴 8 + 묶인 화면) — 금·은 · 환율 · 채권 투자 포함
['indices','decision','supply','liquidity','bonds','screener','rising','vcp','chart','portfolio','company','paper','reversal','daytrading','metals','fx','bondinvest'].forEach(function(t){
  var e = makeEl('.tab:'+t);
  e.setAttribute('data-tab', t);
  __tabEls.push(e);
});

var document = {
  querySelector: function(sel) { return elFor(sel); },
  querySelectorAll: function(sel) {
    // '#chartBody [data-fav]' 처럼 범위가 붙은 선택자는 해당 요소의 HTML에서 판다.
    var scope = null;
    var m = sel.match(/^#([A-Za-z0-9_-]+)\s+(.+)$/);
    if (m && __els['#' + m[1]]) scope = __els['#' + m[1]]._html || '';
    // 검색 추천 칩은 insertAdjacentHTML 로 보유종목 카드에 직접 들어가므로 카드 HTML 에서 판다.
    if (!scope && sel.indexOf('#pfSuggest') === 0) scope = (__els['.pf-form-card'] || {})._html || '';
    if (scope === null) scope = (__els['#screenBody'] || {})._html || '';
    return parseEls(sel, scope);
  },
  addEventListener: function(ev, fn) { if (ev === 'DOMContentLoaded') __bootFn = fn; },
  createElement: function() { return makeEl('new'); },
  documentElement: { _attrs: {}, setAttribute: function(k,v){ this._attrs[k]=v; }, getAttribute: function(k){ return this._attrs[k] || 'dark'; } },
  body: makeEl('body')
};
var __parsed = {};
var __parseCache = {};
function __hashStr(s) {
  var h = 5381, i;
  for (i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
  return h;
}
function parseEls(sel, html) {
  if (sel === '.tab') return __tabEls;
  var key = sel + '|' + html.length + '|' + __hashStr(html);
  if (__parseCache[key]) { __parsed[sel] = __parseCache[key]; return __parseCache[key]; }
  var out = [], m, re, e;
  var attr = null;
  if (sel === '[data-tag]') attr = 'data-tag';
  else if (sel === 'th[data-sort]') attr = 'data-sort';
  else if (sel === '[data-target]') attr = 'data-target';
  else if (sel === '[data-fav]') attr = 'data-fav';
  else if (sel === '[data-preset]') attr = 'data-preset';
  else if (sel === '[data-favonly]') attr = 'data-favonly';
  else if (sel === '[data-timing]') attr = 'data-timing';
  else if (sel === '[data-asset]') attr = 'data-asset';
  else if (sel === '[data-krr]') attr = 'data-krr';
  else if (sel === '[data-sox]') attr = 'data-sox';
  else if (sel === '[data-rise-tab]') attr = 'data-rise-tab';
  else if (sel === '[data-rise-asset]') attr = 'data-rise-asset';
  else if (sel === '[data-rise-period]') attr = 'data-rise-period';
  else if (sel === '[data-goto-rising]') attr = 'data-goto-rising';
  else if (sel === '[data-reset]') attr = 'data-reset';
  else if (sel === '[data-company]') attr = 'data-company';
  else if (sel === '[data-suggest]') attr = 'data-suggest';
  else if (sel === '#chartBody [data-fav]') attr = 'data-fav';
  else if (sel === '#chartBody [data-chartfav]') attr = 'data-chartfav';
  else if (sel === '#companyBody [data-fav]') attr = 'data-fav';
  else if (sel === '[data-pfsample]') attr = 'data-pfsample';
  else if (sel === '[data-pfdel]') attr = 'data-pfdel';
  else if (sel === '[data-pfedit]') attr = 'data-pfedit';
  else if (sel === '[data-pfcode]') attr = 'data-pfcode';
  else if (sel === '[data-earn]') attr = 'data-earn';
  else if (sel === '[data-earnchart]') attr = 'data-earnchart';
  else if (sel === '[data-pftarget]') attr = 'data-pftarget';
  else if (sel === '[data-pfequal]') attr = 'data-pfequal';
  else if (sel === '[data-pfreset]') attr = 'data-pfreset';
  else if (sel === '[data-pfcopy]') attr = 'data-pfcopy';
  else if (sel === '[data-alert-filter]') attr = 'data-alert-filter';
  else if (sel === '[data-alert-more]') attr = 'data-alert-more';
  else if (sel === '[data-dartopen]') attr = 'data-dartopen';
  else if (sel === '[data-pfexport]') attr = 'data-pfexport';
  else if (sel === '[data-bond-etf]') attr = 'data-bond-etf';
  else if (sel === '[data-us]') attr = 'data-us';
  else if (sel === '[data-mx]') attr = 'data-mx';
  else if (sel === '[data-usleg]') attr = 'data-usleg';
  else if (sel === '[data-usmode]') attr = 'data-usmode';
  else if (sel === '[data-fedspan]') attr = 'data-fedspan';
  else if (sel === '[data-fedmode]') attr = 'data-fedmode';
  else if (sel === '[data-fedleg]') attr = 'data-fedleg';
  else if (sel === '[data-pfimport]') attr = 'data-pfimport';
  else if (sel === '[data-pfapply]') attr = 'data-pfapply';
  else if (sel === '[data-pftcancel]') attr = 'data-pftcancel';
  else if (sel === '[data-strategy]') attr = 'data-strategy';
  else if (sel === '[data-paperteam]') attr = 'data-paperteam';
  else if (sel === '[data-pfcode]' || sel === '#pfSuggest [data-pfcode]') attr = 'data-pfcode';
  else if (sel === '[data-hmstk]') attr = 'data-hmstk';
  else if (sel === '[data-hmsort]') attr = 'data-hmsort';
  else if (sel === '[data-hmmore]') attr = 'data-hmmore';
  else if (sel === '[data-tr-tab]') attr = 'data-tr-tab';
  else if (sel === '[data-trx-inv]') attr = 'data-trx-inv';
  else if (sel === '[data-trx-market]') attr = 'data-trx-market';
  else if (sel === '[data-dt-filter]') attr = 'data-dt-filter';
  else if (sel === '[data-screenmore]') attr = 'data-screenmore';
  else if (sel === '[data-skx]') attr = 'data-skx';
  else if (sel === '[data-asset]') attr = 'data-asset';
  else if (sel === '[data-region]') attr = 'data-region';
  else if (sel === '[data-krr]') attr = 'data-krr';
  else if (sel === '[data-paperteam]') attr = 'data-paperteam';
  else if (sel === '[data-wmode]') attr = 'data-wmode';
  else if (sel === '#supplyBody [data-ft-period]') attr = 'data-ft-period';
  else if (sel === '#supplyBody [data-ft-market]') attr = 'data-ft-market';
  else if (sel === '#supplyBody [data-ft-idx]') attr = 'data-ft-idx';
  else if (sel === '#fxBody [data-fx-mode]') attr = 'data-fx-mode';
  else if (sel === '#bondinvestBody [data-bd-mode]') attr = 'data-bd-mode';
  else if (sel === '[data-paperrow]') attr = 'data-paperrow';
  else if (sel === '#paperBody tr[data-paperrow]') attr = 'data-paperrow';
  else if (sel === '#paperFindBody [data-phmarket]') attr = 'data-phmarket';
  else if (sel === '#paperFindBody [data-phstate]') attr = 'data-phstate';
  else if (sel === '#paperFindBody [data-phteam]') attr = 'data-phteam';
  else if (sel === '#paperFindBody [data-phgoto]') attr = 'data-phgoto';
  else if (sel === '#paperFindBody [data-phmore]') attr = 'data-phmore';
  else if (sel === '[data-macro]') attr = 'data-macro';
  else if (sel === '[data-tech]') attr = 'data-tech';
  else if (sel === '#chartBody [data-tech]') attr = 'data-tech';
  else if (sel === '#chartBody [data-view]') attr = 'data-view';
  else if (sel === '[data-tech-td9]' || sel === '#chartBody [data-tech-td9]') attr = 'data-tech-td9';
  else if (sel === '[data-tech-elder-macd]' || sel === '#chartBody [data-tech-elder-macd]') attr = 'data-tech-elder-macd';
  else if (sel === '[data-preset]') attr = 'data-preset';
  else if (sel === '[data-period]') attr = 'data-period';
  else if (sel === '.hm-tile') attr = 'data-sector';
  if (attr) {
    re = new RegExp(attr + '="([^"]+)"', 'g');
    while ((m = re.exec(html))) { e = makeEl(sel + ':' + m[1]); e.setAttribute(attr, m[1]); out.push(e); }
  }
  __parseCache[key] = out;
  __parsed[sel] = out;
  return out;
}
var __bootFn = null;
var __windowHandlers = {};
var window = {
  matchMedia: function(){ return { matches: false }; },
  scrollTo: function(){},
  addEventListener: function(ev, fn) { (__windowHandlers[ev] = __windowHandlers[ev] || []).push(fn); },
  confirm: function(){ return true; },
  ResizeObserver: undefined
};
// history 스텁 — 탭 이동·뒤로 가기 동작을 실제로 확인한다.
var __hist = [];
var __histIdx = -1;
function __firePop() {
  (__windowHandlers.popstate || []).forEach(function(fn){
    try { fn({ state: history.state }); } catch(e) { __errors.push('popstate: ' + (e && e.stack ? e.stack : e)); }
  });
}
var history = {
  state: null,
  length: 0,
  pushState: function(st, title, url) {
    __hist = __hist.slice(0, __histIdx + 1);
    __hist.push({ state: st, url: url });
    __histIdx = __hist.length - 1;
    this.state = st; this.length = __hist.length;
  },
  replaceState: function(st, title, url) {
    if (__histIdx < 0) { __hist.push({ state: st, url: url }); __histIdx = 0; }
    else { __hist[__histIdx] = { state: st, url: url }; }
    this.state = st; this.length = __hist.length;
  },
  back: function() {
    if (__histIdx <= 0) return;
    __histIdx--;
    this.state = __hist[__histIdx].state;
    __firePop();
  }
};
var location = { protocol: 'https:', href: 'https://example.invalid/', hash: '' };
var localStorage = { _d: {}, getItem: function(k){ return this._d[k] || null; }, setItem: function(k,v){ this._d[k]=v; }, removeItem: function(k){ delete this._d[k]; } };
function getComputedStyle(node) { return { getPropertyValue: function(n){ return ({'--up':'#ff4d6a','--down':'#2ebd85','--warn':'#ffb020','--accent':'#4f8cff','--text-faint':'#66748c','--line':'#232c3d','--line-soft':'#1b2432'})[n] || '#888'; } }; }

var DATA = null;
var DATA2 = null;
function payloadFor(url) {
  var u = String(url);
  if (u.indexOf("company_reports") >= 0 && DATA2) return DATA2;
  if (u.indexOf("krx_list") >= 0 && DATA3) return DATA3;
  if (u.indexOf("liquidity_ratio") >= 0 && DATA4) return DATA4;
  return DATA;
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
    createPriceLine: function(p){ (__plines[name] = __plines[name] || []).push(p); },
    applyOptions: function(){},
    setMarkers: function(m){ (__markers[name] = __markers[name] || []).push(m); }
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
var out = {errors: __errors.slice(), log: __log.slice(), html: {}, tabs: {}, navInitial: (history.state ? history.state.tab : null)};
['#marketStrip','#marketOpinion','#indexOpinion','#indexGrid','#marketNews','#supplyBody','#liquidityBody','#bondsBody','#screenBody','#risingBody','#vcpBody','#chartBody','#portfolioBody','#disclaimer','#sources','#metaLine','#asofPill','#supplyAsOf','#errorBox','#reversalBody','#trAlert','#dtEnv','#dtPicks','#dtGuide','#decisionBody','#moneyFlow'].forEach(function(s){
  out.html[s] = (__els[s] ? __els[s]._html || (__els[s].textContent || '') : '');
});
out.metaLine = __els['#metaLine'] ? __els['#metaLine'].textContent : '';

// 기준 시각 함수 단위 검증(시간대 표기별 이중 가산 여부)
out.stampProbe = {};
try {
  var __sc = (typeof window !== 'undefined' && window.__siCalc) || {};
  var __f = __sc.fmtStampKST;
  if (typeof __f === 'function') {
    out.stampProbe.kstOffset = __f('2026-12-02T11:45:13+09:00');
    out.stampProbe.utcZ = __f('2026-12-02T02:45:13Z');
    out.stampProbe.utcOffset = __f('2026-12-02T02:45:13+00:00');
    out.stampProbe.naive = __f('2026-12-02T11:45:13');
    out.stampProbe.utcMidnight = __f('2026-12-01T15:30:00Z');
    var __m0 = DATA.meta || {};
    out.stampProbe.asOf = __sc.asOfStamp ? __sc.asOfStamp(__m0) : '';
  }
} catch (e) { out.errors.push('stampProbe: ' + e); }
out.trFlowPeriods = {};
try {
  var __sc2 = window.__siCalc || {};
  var __fs = ((DATA.trend_reversal || {}).supply || {}).series || {};
  if (typeof __sc2.trFlowPeriodRows === 'function') {
    [5, 14, 20, 60, 200].forEach(function (p) {
      var rr = __sc2.trFlowPeriodRows(__fs, p);
      var lastR = rr[rr.length - 1] || {};
      var firstR = rr[0] || {};
      out.trFlowPeriods[p] = {
        n: rr.length, from: firstR.date || '', to: lastR.date || '',
        cumSpot: lastR.cum_spot === undefined ? null : lastR.cum_spot,
        cumFut: lastR.cum_futures === undefined ? null : lastR.cum_futures,
        cumCall: lastR.cum_call === undefined ? null : lastR.cum_call,
        futDays: rr.filter(function (r) { return typeof r.futures === 'number'; }).length,
        optDays: rr.filter(function (r) { return typeof r.call === 'number' || typeof r.put === 'number'; }).length
      };
    });
  }
} catch (e) { out.errors.push('trFlowPeriods: ' + e); }

// 탭 전환을 실제 클릭 핸들러로 실행
__tabEls.forEach(function(t){
  var h = (t._h || {}).click;
  if (h) { try { h(); } catch(e) { out.errors.push('tab click ' + t.getAttribute('data-tab') + ': ' + (e && e.stack ? e.stack : e)); } }
});
out.afterTabs = {
  chart: __els['#chartBody'] ? __els['#chartBody']._html : '',
  supply: __els['#supplyBody'] ? __els['#supplyBody']._html : '',
  screener: __els['#screenBody'] ? __els['#screenBody']._html : '',
  rising: __els['#risingBody'] ? __els['#risingBody']._html : '',
  decision: __els['#decisionBody'] ? __els['#decisionBody']._html : ''
};

// ---- ⚡ 추세전환감지 탭(마지막 탭 클릭 뒤) ----
out.reversal = {};
try {
  var __rb = (__els['#reversalBody'] || {})._html || '';
  var __ab = (__els['#trAlert'] || {})._html || '';
  var __tr = DATA.trend_reversal || {};
  var __g = __tr.grade || {};
  var __rd = __tr.radar || {};
  out.reversal = {
    has: !!__g.label,
    alert: __ab.indexOf('tr-alert') >= 0,
    grade: __g.label || '',
    score: __g.score,
    key3: (__g.key3 || []).length,
    key3Lines: (__ab.match(/<li>/g) || []).length,
    chips: (__ab.match(/class="tr-chip /g) || []).length,
    leadItems: (__rb.match(/class="tr-lead-item /g) || []).length,
    supplyRows: (__rb.match(/class="tr-sup-row"/g) || []).length,
    adrBar: __rb.indexOf('tr-adr-bar') >= 0,
    radarRows: (__rb.match(/class="tr-name-row"/g) || []).length,
    radarTabs: (__rb.match(/data-tr-tab="/g) || []).length,
    guideItems: (__rb.match(/class="tr-guide-item"/g) || []).length,
    dirBlock: __ab.indexOf('지금 시장의 방향성') >= 0 && __ab.indexOf('tr-dir-scale') >= 0,
    dirWatch: __ab.indexOf('방향이 바뀌는지 보려면') >= 0,
    dirChips: (__ab.match(/해외 선행 <b>/g) || []).length + (__ab.match(/수급 변곡 <b>/g) || []).length
      + (__ab.match(/시장 체력 <b>/g) || []).length + (__ab.match(/차트 레이더 <b>/g) || []).length
      + (__ab.match(/뉴스·이슈 <b>/g) || []).length,
    // ⑤ 뉴스·이슈 감성 — 카드(점수·비중 막대·대표 헤드라인 3건)와 상세 근거 속 브리핑
    newsCard: __rb.indexOf('tr-news-card') >= 0,
    newsScore: (__rb.match(/class="tr-nw-score lv[012]"/g) || []).length,
    newsRows: (__rb.match(/class="tr-nw-row (pos|neg|neu)"/g) || []).length,
    newsTags: (__rb.match(/class="tag">(호재|악재|중립)</g) || []).length,
    newsBar: (__rb.match(/class="tr-nw-bar"/g) || []).length,
    newsCounts: __rb.indexOf('헤드라인 ') >= 0,
    newsFold: __ab.indexOf('⑤ 뉴스·이슈 감성') >= 0,
    newsFoldHeads: (__ab.match(/class="tr-nw-brief (pos|neg|neu)"/g) || []).length,
    newsLimit: __ab.indexOf('문맥·반어법 오차') >= 0,
    newsLevel: (__tr.news || {}).level,
    newsDataScore: (__tr.news || {}).score,
    newsWeight: (__g.weights || {}).news,
    weightSum: ((__g.weights || {}).leading || 0) + ((__g.weights || {}).supply || 0)
      + ((__g.weights || {}).breadth || 0) + ((__g.weights || {}).radar || 0)
      + ((__g.weights || {}).news || 0),
    signalKeys: (__g.signals || []).map(function (x) { return x.key; }).join(','),
    levels: (__g.levels || {}),
    comboChips: (__rb.match(/class="tr-combo-chip /g) || []).length,
    comboOn: __rb.indexOf('지금 여기') >= 0,
    progCells: (__rb.match(/class="tr-prog-cell/g) || []).length,
    optCells: (__rb.match(/class="tr-opt-cell"/g) || []).length,
    flowSvg: (__rb.match(/class="tr-flow-svg"/g) || []).length,
    flowPanes: (__rb.match(/data-pane="/g) || []).length,
    flowTabs: (__rb.match(/data-flow-tab="/g) || []).length,
    flowPeriods: (__rb.match(/data-flow-period="/g) || []).length,
    flowPeriodOn: (__rb.match(/class="on" data-flow-period="/g) || []).length,
    flowMix: __rb.indexOf('tr-flow-mix') >= 0,
    flowLegend: (__rb.match(/class="fl-item on"/g) || []).length,
    flowSeries: (__rb.match(/class="fs" data-k=/g) || []).length,
    flowPaths: (__rb.match(/class="fpath"/g) || []).length,
    optRead: __rb.indexOf('tr-opt-read') >= 0,
    optSrc: __rb.indexOf('옵션은 프리미엄 금액(억원)') >= 0,
    progArb: __rb.indexOf('차익거래') >= 0 && __rb.indexOf('비차익거래') >= 0,
    dirLines: (__rb.match(/class="tr-dirline /g) || []).length,
    glossary: __rb.indexOf('VIX = 공포지수') >= 0 && __rb.indexOf('ADR = 오른 종목 수') >= 0
      && __rb.indexOf('슈퍼트렌드') >= 0,
    warnTotal: __rd.warn_total || 0,
    catchTotal: __rd.catch_total || 0,
    histSvg: __rb.indexOf('<svg class="tr-hist"') >= 0,
    histBands: (__rb.match(/class="band lv/g) || []).length,
    histHits: (__rb.match(/data-tr-hi="/g) || []).length,
    histDots: (__rb.match(/class="dot lv/g) || []).length,
    histSum: __rb.indexOf('tr-hist-sum') >= 0
      && (__rb.indexOf('어제 대비') >= 0 || __rb.indexOf('점 유지') >= 0),
    histCardFirst: __rb.indexOf('tr-hist-card') >= 0
      && __rb.indexOf('tr-hist-card') < __rb.indexOf('tr-card-head"><h3>①'),
    // 오늘의 행동 배너 — 등급·직전일 변화로 포지션 행동을 한 줄 표시
    actBanner: __ab.indexOf('class="tr-act ') >= 0,
    actKey: (__ab.split('data-tr-act="')[1] || '').split('"')[0],
    actTitle: (__ab.split('class="tr-act-t">')[1] || '').split('</b>')[0].replace(/<[^>]+>/g, '').trim(),
    actDesc: (__ab.split('class="tr-act-d">')[1] || '').split('</span>')[0],
    actMeta: (__ab.split('class="tr-act-m">')[1] || '').split('</em>')[0],
    // 20일 그래프 위 2단계 시점 배지(1차매집·2차매집·1차축소·2차매도) + 아래 4칸 가이드
    mkAll: (__rb.match(/<g class="tr-mk /g) || []).length,
    mkBuy1: (__rb.match(/<g class="tr-mk buy1"/g) || []).length,
    mkBuy2: (__rb.match(/<g class="tr-mk buy2"/g) || []).length,
    mkCut1: (__rb.match(/<g class="tr-mk cut1"/g) || []).length,
    mkSell2: (__rb.match(/<g class="tr-mk sell2"/g) || []).length,
    mkBuy1Txt: (__rb.match(/<g class="tr-mk buy1"[^>]*><rect[^>]*><\/rect><text[^>]*>1차매집<\/text>/g) || []).length,
    mkBuy2Txt: (__rb.match(/<g class="tr-mk buy2"[^>]*><rect[^>]*><\/rect><text[^>]*>2차매집<\/text>/g) || []).length,
    mkCut1Txt: (__rb.match(/<g class="tr-mk cut1"[^>]*><rect[^>]*><\/rect><text[^>]*>1차축소<\/text>/g) || []).length,
    mkSell2Txt: (__rb.match(/<g class="tr-mk sell2"[^>]*><rect[^>]*><\/rect><text[^>]*>2차매도<\/text>/g) || []).length,
    mkTexts: (__rb.split('<g class="tr-mk ').slice(1).map(function (s) {
      var mm = s.match(/^[a-z0-9]+"[\s\S]*?<text[^>]*>([^<]+)<\/text>/);
      return mm ? mm[1] : '';
    }).join(',')),
    mkSides: (__rb.split('<g class="tr-mk ').slice(1).map(function (s) {
      var mm = s.match(/data-mk-side="(above|below)"/);
      return mm ? mm[1] : '';
    }).filter(function (v) { return v; }).length),
    phaseCells: (__rb.match(/class="tr-phase st-(buy1|buy2|cut1|sell2)/g) || []).length,
    phaseOn: (__rb.match(/class="tr-phase st-[a-z0-9]+ on"/g) || []).length,
    phaseNow: __rb.indexOf('<span class="now">지금</span>') >= 0,
    phaseNowKey: (__rb.split('class="tr-phase ')[1] || ''), // 참고용(첫 칸)
    phaseKeys: (__rb.match(/data-phase="(buy1|buy2|cut1|sell2)"/g) || []).join(','),
    phaseNote: __rb.indexOf('1차=초입, 2차=확정') >= 0,
    phaseBelowGraph: __rb.indexOf('tr-hist-legend') >= 0
      && __rb.indexOf('tr-phase-guide') > __rb.indexOf('tr-hist-legend'),
    phaseBeforeFold: __rb.indexOf('tr-phase-guide') < __rb.indexOf('점수 복원 기준'),
    sfMode: (__rb.match(/class="tr-badge lv[012]">(전면 투매|업종 순환매|광범위한 하락|업종 동반 상승|혼조)/) || [])[1] || '',
    sfRows: ((((__rb.split('tr-sf-card')[1] || '').split('tr-pf-card')[0]).match(/<li><b>/g)) || []).length,
    sfBar: (__rb.match(/class="tr-sf-bar"/g) || []).length,
    pfCard: __rb.indexOf('tr-pf-card') >= 0,
    pfEmpty: __rb.indexOf('보유종목 탭에서 종목을 등록') >= 0,
    pfGuide: (__rb.match(/class="tr-pf-checks"/g) || []).length,
    pfChecks: (__rb.match(/<li><b>\d<\/b>/g) || []).length,
    hasHeadline: __ab.indexOf(__g.headline || '###') >= 0,
    // 점수 방향 — 0=가장 나쁨(경고), 100=가장 좋음(안정). 등급과 점수가 모순이 없는지 본다.
    scoreOk: (__g.level === 2 ? __g.score <= 33
      : (__g.level === 1 ? (__g.score >= 34 && __g.score <= 66) : __g.score >= 67)),
    histScoresOk: (__tr.history || []).every(function (h) {
      return h.level === 2 ? h.score <= 33
        : (h.level === 1 ? (h.score >= 34 && h.score <= 66) : h.score >= 67);
    }),
    bandsOrder: (__rb.match(/class="band lv[012]"/g) || []).join(','),
    // 점수 추이 SVG 안의 눈금만 센다(장중 타임라인 SVG에도 같은 눈금이 있어 전체에서 세면 8개가 된다).
    axisTicks: (function () {
      var seg = (__rb.split('<svg class="tr-hist"')[1] || '').split('</svg>')[0];
      return (seg.match(/text-anchor="end">(?:0|33|67|100)<\/text>/g) || []).length;
    })(),
    legend: (__rb.match(/class="tr-hist-legend">([\s\S]*?)<\/div>/) || ['', ''])[1].replace(/<[^>]+>/g, '|'),
    gaugeLeft: (__ab.split('class="mk" style="left:')[1] || '').split('%')[0],
    gaugeOk: (function () {
      var v = parseFloat((__ab.split('class="mk" style="left:')[1] || '').split('%')[0]);
      var want = Math.max(2, Math.min(98, 100 - Number(__g.score)));
      return isFinite(v) && Math.abs(v - want) < 0.01;
    })(),
    phaseRanges: __rb.indexOf('경고 → 주의 첫날') >= 0 && __rb.indexOf('주의·경고 → 안정 첫날') >= 0
      && __rb.indexOf('안정 → 주의 첫날') >= 0 && __rb.indexOf('안정·주의 → 경고 첫날') >= 0,
    intlN: (((__tr.intraday_timeline || {}).points) || []).length,
    intlLast: (function () {
      var p = ((__tr.intraday_timeline || {}).points) || [];
      var l = p[p.length - 1];
      return l ? (l.time + ' ' + l.score + '점 · ' + (l.label || '')) : '';
    })(),
    intlScoresOk: (function () {
      var pts = ((__tr.intraday_timeline || {}).points) || [];
      return pts.every(function (p) {
        return p.level === 2 ? p.score <= 33
          : (p.level === 1 ? (p.score >= 34 && p.score <= 66) : p.score >= 67);
      });
    })(),
    bad: /undefined|NaN/.test(__rb) || /undefined|NaN/.test(__ab)
  };
  var __box = __els['#reversalBody'];
  // 오늘의 행동 판정 5분기 — 실제 데이터와 별개로 합성 입력을 넣어 2단계 문구를 확인
  out.reversal.actCases = {};
  try {
    var __sc2 = (typeof window !== 'undefined' && window.__siCalc) || {};
    if (__sc2.trActionNow) {
      var __mkAct = function (lv, d) {
        return __sc2.trActionNow({ grade: { level: lv, score: 50, label: '주의' },
          history: [{ date: '2026-12-03', score: 50 - d, level: lv }, { date: '2026-12-04', score: 50, level: lv }],
          history_meta: { delta: d } });
      };
      var __ca = { sell: __mkAct(2, -10), buy: __mkAct(0, 10), down: __mkAct(1, -8),
        up: __mkAct(1, 6), flat: __mkAct(1, 0) };
      out.reversal.actCases = {
        sell: __ca.sell.title, buy: __ca.buy.title, down: __ca.down.title,
        up: __ca.up.title, flat: __ca.flat.title,
        sellDesc: __ca.sell.desc, downDesc: __ca.down.desc, upDesc: __ca.up.desc,
        buyDesc: __ca.buy.desc, flatDesc: __ca.flat.desc,
        keys: [__ca.sell.key, __ca.buy.key, __ca.down.key, __ca.up.key, __ca.flat.key].join(','),
        lvSell: __ca.sell.lv, lvBuy: __ca.buy.lv, lvUp: __ca.up.lv, lvDown: __ca.down.lv, lvFlat: __ca.flat.lv,
        meta: __ca.sell.meta,
        ok: __ca.sell.title.indexOf('2차 전면 방어·매도') >= 0 && __ca.sell.lv === 2
          && __ca.sell.desc.indexOf('수익권 분할 익절 및 현금 확보') >= 0
          && __ca.buy.title.indexOf('2차 본격 매집·보유') >= 0 && __ca.buy.lv === 0
          && __ca.buy.desc.indexOf('추세 확정 구간, 수급 우위 종목 중심 분할 매수') >= 0
          && __ca.up.title.indexOf('1차 선행 매집') >= 0 && __ca.up.lv === 1
          && __ca.up.desc.indexOf('반등 초입 구간, 소액 분할 진입 후 안정(67점↑) 확인 시 확대') >= 0
          && __ca.down.title.indexOf('1차 선행 익절·축소') >= 0 && __ca.down.lv === 1
          && __ca.down.desc.indexOf('고점 꺾임 초입, 수익권 일부 현금화 및 추가 하락 경계') >= 0
          && __ca.flat.title.indexOf('관망') >= 0 && __ca.flat.lv === 1
          && __ca.flat.desc.indexOf('점수 변화 없음, 방향 전환 대기') >= 0
          && [__ca.sell.key, __ca.buy.key, __ca.down.key, __ca.up.key, __ca.flat.key].join(',') === 'sell2,buy2,cut1,buy1,watch'
          && __ca.sell.meta.indexOf('직전 거래일(12.03) 대비 -10점') >= 0
      };
    }
  } catch (e) { out.errors.push('actCases: ' + e); }
  // 툴팁의 시점 판정 1줄 — 등급별 문구
  out.reversal.tip = {};
  try {
    var __sc3 = (typeof window !== 'undefined' && window.__siCalc) || {};
    var __H3 = __tr.history || [];
    if (__sc3.trHistTip && __H3.length) {
      var __bi = -1, __si = -1, __wi = -1, __ti = -1, __k;
      for (__k = 0; __k < __H3.length; __k++) {
        var __lv3 = Number(__H3[__k].level);
        if (__lv3 === 0 && __bi < 0) __bi = __k;
        if (__lv3 === 2 && __si < 0) __si = __k;
        if (__lv3 === 1 && __wi < 0) __wi = __k;
        // '경고 진입 첫날' = 직전 거래일이 경고가 아니던 첫 경고일
        if (__lv3 === 2 && __ti < 0 && __k > 0 && Number(__H3[__k - 1].level) !== 2) __ti = __k;
      }
      var __tb = __bi >= 0 ? __sc3.trHistTip(__H3[__bi], __bi, __H3) : '';
      var __ts = __si >= 0 ? __sc3.trHistTip(__H3[__si], __si, __H3) : '';
      var __tt = __ti >= 0 ? __sc3.trHistTip(__H3[__ti], __ti, __H3) : '';
      var __tw = __wi >= 0 ? __sc3.trHistTip(__H3[__wi], __wi, __H3) : '';
      // 2단계 — 1차매집(경고→주의) · 2차매집(→안정) · 1차축소(안정→주의) · 2차매도(→경고) 첫날
      var __f = function (want, prevLv) {
        for (var q = 1; q < __H3.length; q++) {
          if (Number(__H3[q].level) === want && Number(__H3[q - 1].level) === prevLv) return q;
        }
        return -1;
      };
      var __q1 = __f(1, 2), __q2 = __f(0, 1), __qc = __f(1, 0), __qs = __f(2, 0);
      var __t1 = __q1 >= 0 ? __sc3.trHistTip(__H3[__q1], __q1, __H3) : '';
      var __t2 = __q2 >= 0 ? __sc3.trHistTip(__H3[__q2], __q2, __H3) : '';
      var __tc = __qc >= 0 ? __sc3.trHistTip(__H3[__qc], __qc, __H3) : '';
      var __t4 = __qs >= 0 ? __sc3.trHistTip(__H3[__qs], __qs, __H3) : '';
      out.reversal.tip = {
        line: __t1.indexOf('시점 판정') >= 0,
        buy1: __t1.indexOf('1차 선행 매집 초입') >= 0 && __t1.indexOf('1차매집 배지') >= 0,
        buy2: __t2.indexOf('2차 확인 매집 확정') >= 0 && __t2.indexOf('2차매집 배지') >= 0,
        cut1: __tc.indexOf('1차 선행 익절·축소') >= 0 && __tc.indexOf('1차축소 배지') >= 0,
        sell2: __t4.indexOf('2차 확인 매도·전면 방어') >= 0 && __t4.indexOf('2차매도 배지') >= 0,
        mark: __t2.indexOf('진입 첫날') >= 0,
        hold: __tb.indexOf('2차 본격 매집 구간 유지') >= 0 || __ts.indexOf('2차 전면 방어 구간 유지') >= 0
          || __tw.indexOf('1차 선행 관찰 구간') >= 0,
        bad: /undefined|NaN/.test(__t1 + __t2 + __tc + __t4)
      };
    }
  } catch (e2) { out.errors.push('tipCase: ' + e2); }
  var __rtabs = __box ? __box.querySelectorAll('[data-tr-tab]') : [];
  var __ct = __rtabs.filter(function (t) { return t.getAttribute('data-tr-tab') === 'catch'; })[0];
  if (__ct && __ct._h && __ct._h.click) __ct._h.click();
  var __rb2 = (__els['#reversalBody'] || {})._html || '';
  out.reversal.afterCatch = __rb2.indexOf('상승 전환 포착') >= 0
    && (__rb2.match(/data-tr-tab="catch"/g) || []).length === 1;
  out.reversal.afterCatchRows = (__rb2.match(/class="tr-name-row"/g) || []).length;
  // 첫 종목을 눌러 차트 탭으로 이동하는지
  var __rows = __box ? __box.querySelectorAll('[data-target]') : [];
  var __r0 = __rows.filter(function (r) { return String(r.getAttribute('data-target')).indexOf('stock:') === 0; })[0];
  out.reversal.rowTarget = __r0 ? __r0.getAttribute('data-target') : '';
  if (__r0 && __r0._h && __r0._h.click) __r0._h.click();
  out.reversal.chartOpened = !!(__els['#panel-chart'] && __els['#panel-chart'].hidden === false);
  out.reversal.chartName = ((__els['#chartBody'] || {})._html || '').slice(0, 200);
} catch (e) { out.errors.push('reversal: ' + (e && e.stack ? e.stack : e)); }

// ---- 🔬 추세·유동성 장중 수급 현미경 (1~3단계) ----
out.trx = {};
try {
  var __trxBox = __els['#reversalBody'];
  var __trxRb = (__trxBox || {})._html || '';
  var __trxAb = (__els['#trAlert'] || {})._html || '';
  var __trxIf = DATA.intraday_flow || {};
  var __trxPts = (__trxIf.points || []).filter(function (p) { return p && p.slot; });
  var __trxHead = __trxRb.split('trx-more')[0] || '';
  var __trxS2 = __trxHead.split('trx-s2')[1] || '';
  out.trx = {
    flowline: __trxRb.indexOf('trx-flowline') >= 0 && __trxRb.indexOf('수급 궤적') >= 0
      && __trxRb.indexOf('업종·종목') >= 0 && __trxRb.indexOf('전환 경보') >= 0
      && __trxRb.indexOf('1단계') >= 0 && __trxRb.indexOf('2단계') >= 0 && __trxRb.indexOf('3단계') >= 0,
    steps: (__trxRb.match(/class="card mf-step trx-step trx-s[123]"/g) || []).length,
    order: __trxRb.indexOf('trx-s1') >= 0 && __trxRb.indexOf('trx-s2') > __trxRb.indexOf('trx-s1')
      && __trxRb.indexOf('trx-s3') > __trxRb.indexOf('trx-s2')
      && __trxRb.indexOf('trx-more') > __trxRb.indexOf('trx-s3'),
    noAlert: __trxAb.indexOf('tr-alert') < 0 && __trxAb.indexOf('오늘의 행동') < 0 && __trxAb.indexOf('종합 ') < 0,
    s1Title: __trxRb.indexOf('주체별 장중 수급 흐름') >= 0,
    s1Cells: (((__trxHead.split('trx-s2')[0] || '').match(/class="trx-cell /g)) || []).length,
    s1Chart: (__trxHead.split('trx-s2')[0].match(/class="trx-line"/g) || []).length,
    s1Fallback: __trxHead.indexOf('trx-fallback') >= 0,
    s1Notice: __trxHead.indexOf('장중 30분마다 실시간 궤적이 자동 기록됩니다') >= 0,
    s1Mk: (__trxHead.match(/data-trx-market="/g) || []).length,
    s1Points: __trxPts.length,
    s1Turns: (__trxHead.match(/class="trx-turn /g) || []).length,
    s1Mini: __trxHead.indexOf('class="trx-mini"') >= 0,
    s2Title: __trxHead.indexOf('주체별 집중 업종') >= 0,
    s2Tabs: (__trxHead.match(/data-trx-inv="/g) || []).length,
    s2Lists: (__trxS2.match(/class="trx-list /g) || []).length,
    s2TopRows: (__trxS2.match(/class="trx-row /g) || []).length,
    s2StockLinks: (__trxS2.match(/data-target="stock:/g) || []).length,
    s2Pair: (__trxS2.match(/class="trx-pair /g) || []).length,
    s2PairTitles: __trxS2.indexOf('외인·기관 동반 쌍끌이 TOP 3') >= 0
      && __trxS2.indexOf('개인만 순매수 TOP 3') >= 0,
    s3Title: __trxHead.indexOf('리얼타임 추세전환') >= 0 && __trxHead.indexOf('유동성 체력') >= 0,
    s3Metrics: (__trxHead.match(/class="trx-metric /g) || []).length,
    s3Sigs: (__trxHead.match(/class="trx-sig (up|mid|down)">(강세|경계|이탈)</g) || []).length,
    s3Keys: ['비차익 프로그램', '외국인 선물', 'ADR 상승/하락', '신용 / 예탁금', '글로벌 유동성', '국채 금리차'].every(function (t) {
      return __trxHead.indexOf(t) >= 0;
    }),
    s3SigSum: (__trxHead.match(/class="trx-sigsum"/g) || []).length === 1,
    fold: __trxRb.indexOf('<details class="mf-more trx-more"') >= 0 && __trxRb.indexOf('📖 자세히 보기') >= 0,
    foldHolds: __trxHead.indexOf('tr-alert') < 0
      && (__trxRb.split('📖 자세히 보기')[1] || '').indexOf('tr-dirline') >= 0,
    foldClosed: __trxRb.indexOf('<details class="mf-more trx-more" open') < 0,
    newsFoot: __trxRb.indexOf('제목 키워드만 셈') >= 0,
    bad: /undefined|NaN/.test(__trxRb) || /undefined|NaN/.test(__trxAb)
  };
  // 2단계 투자 주체 탭 전환 — '기관' 탭
  var __itTab = (__trxBox ? __trxBox.querySelectorAll('[data-trx-inv]') : []).filter(function (b) {
    return b.getAttribute('data-trx-inv') === 'institution';
  })[0];
  out.trx.invTab = !!__itTab;
  if (__itTab && __itTab._h && __itTab._h.click) __itTab._h.click();
  var __rb4 = (__els['#reversalBody'] || {})._html || '';
  out.trx.afterInv = {
    on: (__rb4.match(/class="trx-tab on" aria-selected="true" data-trx-inv="institution"/g) || []).length,
    title: __rb4.indexOf('기관 순매수 TOP 3') >= 0,
    bad: /undefined|NaN/.test(__rb4)
  };
  // 1단계 시장 필터 — '코스피' 칩
  var __mkTab = (__trxBox ? __trxBox.querySelectorAll('[data-trx-market]') : []).filter(function (b) {
    return b.getAttribute('data-trx-market') === 'kospi';
  })[0];
  out.trx.mkTab = !!__mkTab;
  if (__mkTab && __mkTab._h && __mkTab._h.click) __mkTab._h.click();
  var __rb5 = (__els['#reversalBody'] || {})._html || '';
  out.trx.afterMk = {
    on: (__rb5.match(/data-trx-market="kospi" aria-pressed="true"/g) || []).length,
    bad: /undefined|NaN/.test(__rb5)
  };
  // 원복(외국인 · 합계)
  var __fiTab = (__trxBox ? __trxBox.querySelectorAll('[data-trx-inv]') : []).filter(function (b) {
    return b.getAttribute('data-trx-inv') === 'foreign';
  })[0];
  if (__fiTab && __fiTab._h && __fiTab._h.click) __fiTab._h.click();
  var __alTab = (__trxBox ? __trxBox.querySelectorAll('[data-trx-market]') : []).filter(function (b) {
    return b.getAttribute('data-trx-market') === 'all';
  })[0];
  if (__alTab && __alTab._h && __alTab._h.click) __alTab._h.click();
} catch (e) { out.errors.push('trx: ' + (e && e.stack ? e.stack : e)); }

// ---- 🎯 오늘의 종목 탭 ----
out.daytrading = {};
try {
  var __dtTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'daytrading'; })[0];
  if (__dtTab && __dtTab._h && __dtTab._h.click) __dtTab._h.click();
  var __env = (__els['#dtEnv'] || {})._html || '';
  var __pk = (__els['#dtPicks'] || {})._html || '';
  var __gd = (__els['#dtGuide'] || {})._html || '';
  var __db = DATA.daytrading || {};
  var __denv = __db.env || {};
  out.daytrading = {
    has: !!__denv.label,
    envLabel: __denv.label || '',
    envKey: __denv.key || '',
    envCard: __env.indexOf('class="dt-env lv') >= 0,
    lamps: (__env.match(/class="dt-lights"/g) || []).length,
    ev: (__env.match(/class="dt-ev /g) || []).length,
    checks: (__env.match(/dt-env-checks/g) || []).length,
    guideSize: __env.indexOf('권장 매매 비중') >= 0 && __env.indexOf('손절폭') >= 0,
    rows: (__pk.match(/class="dt-row"/g) || []).length,
    picks: (__db.picks || []).length,
    filters: (__pk.match(/data-dt-filter="/g) || []).length,
    badges: (__pk.match(/class="dt-badge /g) || []).length,
    plans: (__pk.match(/class="dt-plan"/g) || []).length,
    why: (__pk.match(/class="dt-why"/g) || []).length,
    cautions: (__pk.match(/class="dt-care"/g) || []).length,
    entryTargets: (__pk.match(/data-target="stock:/g) || []).length,
    sessions: (__gd.match(/class="dt-session /g) || []).length,
    sessionNames: ['장 초반 수급 폭발', '횡보장 휴식', '종가 수급']
      .filter(function (n) { return __gd.indexOf(n) >= 0; }).length,
    rules: (__gd.match(/<li><b>\d\. /g) || []).length,
    rulesNames: ['거래대금', 'VWAP 위에서만', '시간대를 지켜라', '칼손절', '시장 역행 금지']
      .filter(function (n) { return __gd.indexOf(n) >= 0; }).length,
    bad: /\bundefined\b|\bNaN\b/.test(__env + __pk + __gd)
  };
  // 유형 필터: '돌파 모멘텀'을 누르면 그 유형만 남는지
  var __fbtns = fresh('[data-dt-filter]', '#dtPicks');
  out.daytrading.filterBtns = __fbtns.length;
  var __bo = __fbtns.filter(function (b) { return b.getAttribute('data-dt-filter') === 'breakout'; })[0];
  var __boWant = ((__db.types || []).filter(function (t) { return t.key === 'breakout'; })[0] || {}).count;
  if (__bo && __bo._h && __bo._h.click) {
    __bo._h.click();
    var __pk2 = (__els['#dtPicks'] || {})._html || '';
    out.daytrading.afterFilter = (__pk2.match(/class="dt-row"/g) || []).length;
    out.daytrading.afterFilterBadges = (__pk2.match(/class="dt-badge t-breakout"/g) || []).length;
    out.daytrading.afterFilterOn = (__pk2.match(/class="dt-filter on"/g) || []).length;
    out.daytrading.filterWant = __boWant || 0;
    // 후보 카드를 누르면 차트 탭으로
    var __drow = fresh('[data-target]', '#dtPicks').filter(function (r) {
      return String(r.getAttribute('data-target')).indexOf('stock:') === 0;
    })[0];
    out.daytrading.rowTarget = __drow ? __drow.getAttribute('data-target') : '';
    if (__drow && __drow._h && __drow._h.click) __drow._h.click();
    out.daytrading.chartOpened = !!(__els['#panel-chart'] && __els['#panel-chart'].hidden === false);
    // 되돌리기: 전체 필터
    var __ab2 = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'daytrading'; })[0];
    if (__ab2 && __ab2._h && __ab2._h.click) __ab2._h.click();
    var __all = fresh('[data-dt-filter]', '#dtPicks')[0];
    if (__all && __all._h && __all._h.click) __all._h.click();
    out.daytrading.backToAll = ((__els['#dtPicks'] || {})._html || '').match(/class="dt-row"/g) || [];
    out.daytrading.backToAll = out.daytrading.backToAll.length;
  }
} catch (e) { out.errors.push('daytrading: ' + (e && e.stack ? e.stack : e)); }

// ---- 주요 지수 투자의견 요약(지수 탭) ----
out.indexOpinion = {};
try {
  var ioh = (__els['#indexOpinion'] || {})._html || '';
  out.indexOpinion.html = ioh;
  out.indexOpinion.head = ioh.indexOf('주요 지수 투자의견 요약') >= 0;
  out.indexOpinion.verdict = /class="io-verdict">[^<]{2,}</.test(ioh);
  out.indexOpinion.badges = (ioh.match(/class="tri /g) || []).length;
  out.indexOpinion.regions = (ioh.match(/class="io-region"/g) || []).length;
  out.indexOpinion.kr = ioh.indexOf('국내') >= 0;
  out.indexOpinion.us = ioh.indexOf('미국') >= 0;
  out.indexOpinion.world = ioh.indexOf('아시아·유럽') >= 0;
  out.indexOpinion.chips = (ioh.match(/class="io-chip"/g) || []).length;
  out.indexOpinion.ma200 = ioh.indexOf('MA200 위') >= 0;
  out.indexOpinion.act = (ioh.match(/→ /g) || []).length;
  out.indexOpinion.bad = /\bundefined\b/.test(ioh) || /\bNaN\b/.test(ioh);
} catch (e) { out.errors.push('indexOpinion: ' + e); }

// ---- 🌐 매크로 국면 점수 카드(지수 탭) ----
out.macroRegime = {};
try {
  var mh = (__els['#macroRegime'] || {})._html || '';
  out.macroRegime.html = mh;
  out.macroRegime.head = mh.indexOf('매크로 국면 점수') >= 0;
  out.macroRegime.tiles = (mh.match(/class="mg-tile /g) || []).length;
  out.macroRegime.names = ['유동성', '통화정책', '원/달러', '국제유가', '미국 실업률', 'D램']
    .filter(function (n) { return mh.indexOf(n) >= 0; }).length;
  out.macroRegime.gauge = mh.indexOf('mg-gauge') >= 0 && mh.indexOf('mg-tick at42') >= 0
    && mh.indexOf('mg-tick at62') >= 0;
  out.macroRegime.regime = /class="mg-verdict">(공격|중립|방어)/.test(mh);
  out.macroRegime.score = /class="mg-verdict">[\s\S]*?<b>[\d.,]+<i>점<\/i><\/b>/.test(mh);
  out.macroRegime.contrib = (mh.match(/class="mg-contrib /g) || []).length;
  out.macroRegime.advice = (mh.match(/<li>/g) || []).length >= 1;
  out.macroRegime.news = mh.indexOf('D램 업황 근거') >= 0;
  out.macroRegime.basis = mh.indexOf('계산 기준·출처') >= 0;
  out.macroRegime.fed = mh.indexOf('class="fed-line"') >= 0 && mh.indexOf('연준 기준금리') >= 0
    && mh.indexOf('2년물') >= 0 && mh.indexOf('괴리') >= 0;
  out.macroRegime.bad = /\bundefined\b/.test(mh) || /\bNaN\b/.test(mh);
} catch (e) { out.errors.push('macroRegime: ' + e); }

// ---- 🏦 채권 탭 ----
// ---- 업종·테마 등락 히트맵 ----
out.sectors = {};
try {
  var __hm = __els['#sectorThemes'] || {};
  var hh = __hm._html || '';
  out.sectors.bytes = hh.length;
  out.sectors.head = hh.indexOf('업종별·테마별 등락 현황') >= 0;
  out.sectors.tiles = (hh.match(/class="hm-tile /g) || []).length;
  out.sectors.upTiles = (hh.match(/hm-up[1-4]/g) || []).length;
  out.sectors.downTiles = (hh.match(/hm-down[1-4]/g) || []).length;
  out.sectors.flatTiles = (hh.match(/hm-flat/g) || []).length;
  out.sectors.legend = (hh.match(/class="hm-leg"/g) || []).length;
  out.sectors.detail = hh.indexOf('hm-detail-inner') >= 0;
  out.sectors.detailLeader = hh.indexOf('주도주') >= 0;
  out.sectors.weight = hh.indexOf('시총 ') >= 0;
  out.sectors.names = (hh.match(/data-sector="([^"]+)"/g) || []).slice(0, 4);
  out.sectors.bad = /\bundefined\b/.test(hh) || /\bNaN\b/.test(hh);
  var __sc2 = window.__siCalc || {};
  // 트리맵 계산: 넓이가 비율대로·서로 겹치지 않고·상자 안에 들어오는지
  var __demo = [];
  for (var dq = 0; dq < 12; dq++) __demo.push({ name: 'x' + dq, w: 100 / (dq + 1) });
  var __lay = (__sc2.squarify ? __sc2.squarify(__demo, 1000, 420) : []) || [];
  var __sum = 0, __wsum = 0, __ov = 0, __out = 0, __err = 0;
  __demo.forEach(function (d) { __wsum += d.w; });
  __lay.forEach(function (t, ti) {
    __sum += t.w * t.h;
    if (t.x < -0.01 || t.y < -0.01 || t.x + t.w > 1000.01 || t.y + t.h > 420.01) __out++;
    var want = (t.it.w / __wsum) * 1000 * 420;
    __err = Math.max(__err, Math.abs(t.w * t.h - want) / want);
    __lay.forEach(function (o, oi) {
      if (oi <= ti) return;
      var ix = Math.max(0, Math.min(t.x + t.w, o.x + o.w) - Math.max(t.x, o.x));
      var iy = Math.max(0, Math.min(t.y + t.h, o.y + o.h) - Math.max(t.y, o.y));
      if (ix * iy > 1) __ov++;
    });
  });
  out.sectors.sqTiles = __lay.length;
  out.sectors.sqArea = Math.round(__sum);
  out.sectors.sqOverlap = __ov;
  out.sectors.sqOut = __out;
  out.sectors.sqErrPct = Math.round(__err * 10000) / 100;
  out.sectors.cls = [7, 4, 2, 0.5, 0, -0.5, -2, -4, -9].map(function (v) {
    return __sc2.hmClass ? __sc2.hmClass(v) : '';
  });
  // 테마 보기로 전환했을 때도 타일·상세가 그려지는지
  // ===== 큐브(타일) 클릭 → 소속 기업 리스트·등락률 =====
  out.sectorStocks = {};
  try {
    var _secItems = (DATA.sectors_kr || {}).items || [];
    var _top = _secItems.slice().sort(function (a, b) { return (b.weight_pct || 0) - (a.weight_pct || 0); })[0] || {};
    out.sectorStocks.group = _top.name;
    var _tiles = fresh('.hm-tile', '#sectorThemes');
    out.sectorStocks.tiles = _tiles.length;
    var _tile = _tiles.filter(function (t) { return t.getAttribute('data-sector') === _top.name; })[0];
    out.sectorStocks.tileFound = !!_tile;
    if (_tile && _tile._h && _tile._h.click) _tile._h.click();
    var _dh = function () { return (__els['#sectorDetail'] || {})._html || ''; };
    var _rows = function (h) {
      return (h.match(/class="hm-stk-row/g) || []).length;
    };
    var _first = function (h) {
      var m = h.match(/class="hm-stk-row[^"]*"[^>]*>(?:<span class="hm-stk-n">)([^<]+)/);
      return m ? m[1] : '';
    };
    var h0 = _dh();
    out.sectorStocks.html = h0;
    out.sectorStocks.rows = _rows(h0);
    out.sectorStocks.firstCap = _first(h0);
    out.sectorStocks.hasList = h0.indexOf('hm-stk-list') >= 0;
    out.sectorStocks.title = h0.indexOf('소속 종목') >= 0;
    out.sectorStocks.count = /hm-stk-cnt">([^<]+)</.test(h0) ? h0.match(/hm-stk-cnt">([^<]+)</)[1] : '';
    out.sectorStocks.samsung = h0.indexOf('삼성전자') >= 0;
    out.sectorStocks.pct = (h0.match(/class="hm-stk-c (up|down|flat)">[+\-\u2013][\d,.]+%/g) || []).length;
    out.sectorStocks.prices = (h0.match(/class="hm-stk-p">[\d,]+</g) || []).length;
    out.sectorStocks.up = (h0.match(/class="hm-stk-c up"/g) || []).length;
    out.sectorStocks.down = (h0.match(/class="hm-stk-c down"/g) || []).length;
    out.sectorStocks.sortBtns = (h0.match(/data-hmsort="/g) || []).length;
    out.sectorStocks.moreBtn = h0.indexOf('data-hmmore') >= 0;
    out.sectorStocks.moreLabel = /data-hmmore="1">([^<]+)</.test(h0) ? h0.match(/data-hmmore="1">([^<]+)</)[1] : '';
    out.sectorStocks.naverLinks = (h0.match(/finance\.naver\.com\/item\/main\.naver\?code=/g) || []).length;
    out.sectorStocks.bad = /\bundefined\b/.test(h0) || /\bNaN\b/.test(h0);
    // 정렬 전환(시춍순 → 등락률순): 첫 종목이 바뀌고 등락률 내림차승이 되돌는지
    var _sortChg = fresh('[data-hmsort]', '#sectorDetail').filter(function (b) { return b.getAttribute('data-hmsort') === 'chg'; })[0];
    out.sectorStocks.sortBtn = !!_sortChg;
    if (_sortChg && _sortChg._h && _sortChg._h.click) _sortChg._h.click();
    var h1 = _dh();
    out.sectorStocks.firstChg = _first(h1);
    var _chgs = (h1.match(/class="hm-stk-c (?:up|down|flat)">[^<]+</g) || []).map(function (x) {
      var t = x.replace(/^[^>]*>/, '').replace(/<$/, '');
      var neg = /^[-\u2013]/.test(t);
      var v = parseFloat(t.replace(/[^\d.]/g, ''));
      return isNaN(v) ? NaN : (neg ? -v : v);
    });
    out.sectorStocks.chgDesc = _chgs.length > 3 && _chgs.slice(0, -1).every(function (v, i) { return v >= _chgs[i + 1]; });
    out.sectorStocks.chgList = _chgs.slice(0, 10);
    // '전짬 보기' → 종목 수가 그 묶음 전체로 늘어난다
    var _more = fresh('[data-hmmore]', '#sectorDetail')[0];
    if (_more && _more._h && _more._h.click) _more._h.click();
    var h2 = _dh();
    out.sectorStocks.rowsAll = _rows(h2);
    out.sectorStocks.listScroll = h2.indexOf('hm-stk-list is-open') >= 0;
    // 플랫폼에 차트가 있는 종목(삼성전자 005930) 클릭 → 차트 탭 이동
    var _btn = fresh('[data-hmstk]', '#sectorDetail').filter(function (b) { return b.getAttribute('data-hmstk') === '005930'; })[0];
    out.sectorStocks.chartBtn = !!_btn;
    if (_btn && _btn._h && _btn._h.click) _btn._h.click();
    out.sectorStocks.afterClick = (history.state ? history.state.tab : null);
    out.sectorStocks.target = (history.state && history.state.target) ? history.state.target.key : '';
    // 업종 탭으로 되돌리고, 항목 초기화(다음 검사에 영향 없게)
    var backIdx2 = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'indices'; })[0];
    if (backIdx2 && backIdx2._h && backIdx2._h.click) backIdx2._h.click();
  } catch (e) { out.errors.push('sectorStocks: ' + (e && e.stack ? e.stack : e)); }

  if (__sc2.setSectorView) {
    __sc2.setSectorView('themes');
    var th = (__els['#sectorThemes'] || {})._html || '';
    out.sectors.themesTiles = (th.match(/class="hm-tile /g) || []).length;
    out.sectors.themesHead = th.indexOf('테마별') >= 0;
    out.sectors.themesOn = th.indexOf('hm-tab is-on" role="tab" aria-selected="true" data-hmview="themes"') >= 0;
    out.sectors.themesBad = /\bundefined\b/.test(th) || /\bNaN\b/.test(th);
    __sc2.setSectorView('industries');
  }
} catch (e) { out.errors.push('sectors: ' + (e && e.stack ? e.stack : e)); }

// ---- 헤더 공유 버튼 ----
out.share = {};
try {
  var sb = __els['#shareBtn'], sm = __els['#shareMenu'];
  out.share.btnEl = !!sb;
  out.share.bound = !!(sb && (sb._h || {}).click);
  if (sb && sb._h && sb._h.click) {
    sm.hidden = true; sb.setAttribute('aria-expanded', 'false');
    sb._h.click({ stopPropagation: function () {} });
    out.share.opened = sm.hidden === false && sb.getAttribute('aria-expanded') === 'true';
    sb._h.click({ stopPropagation: function () {} });
    out.share.closed = sm.hidden === true && sb.getAttribute('aria-expanded') === 'false';
  }
} catch (e) { out.errors.push('share: ' + (e && e.stack ? e.stack : e)); }

// ---- ⚡ 실시간(KIS) 연결 (헤더 버튼·모달·스냅샷 반영·해제 원복) ----
out.realtime = {};
try {
  var rBtn = __els['#rtBtn'], rModal = __els['#rtModal'];
  out.realtime.btn = !!rBtn;
  out.realtime.bound = !!(rBtn && (rBtn._h || {}).click);
  if (rBtn && rBtn._h && rBtn._h.click) {
    rModal.hidden = true; rBtn.setAttribute('aria-expanded', 'false');
    rBtn._h.click({ stopPropagation: function () {} });
    out.realtime.opened = rModal.hidden === false && rBtn.getAttribute('aria-expanded') === 'true';
    var rClose = __els['#rtClose'];
    if (rClose && rClose._h && rClose._h.click) rClose._h.click();
    out.realtime.closed = rModal.hidden === true && rBtn.getAttribute('aria-expanded') === 'false';
  }
  var calc = (typeof window !== 'undefined' && window.__siCalc) || {};
  if (calc.rt) {
    var snap = {
      ok: true, kis_configured: true, market_open: true,
      server_time_kst: '2026-12-04T10:12:33+09:00',
      indices: {
        KOSPI: { key: 'KOSPI', name: '코스피', price: 4100.55, change: 12.34, change_pct: 0.3 },
        KOSDAQ: { key: 'KOSDAQ', name: '코스닥', price: 900.12, change: -5.5, change_pct: -0.61 }
      },
      supply: { KOSPI: { foreign_eok: -9888, institution_eok: 4577, individual_eok: 5210,
                         program: { arb_eok: -120, nonarb_eok: -12530, total_eok: -12650 } } },
      stocks: [{ code: '018260', price: 239500, change: 7000, change_pct: 3.01, value_eok: 4246.8, strength: 92.1 }],
      warnings: []
    };
    calc.rt.apply(snap);
    var st = calc.rt.state();
    out.realtime.on = !!st.on;
    out.realtime.at = st.at || '';
    out.realtime.px = !!calc.rt.val('index:KOSPI');
    out.realtime.codes = calc.rt.codes();
    out.realtime.tab = calc.rt.tab ? calc.rt.tab() : '?';
    out.realtime.grid = (__els['#indexGrid'] || {})._html || '';
    // 단타 탭을 열어 후보 카드가 실시간 값을 쓰는지 본다.
    var dtTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'daytrading'; })[0];
    if (dtTab && dtTab._h && dtTab._h.click) dtTab._h.click();
    out.realtime.picks = (__els['#dtPicks'] || {})._html || '';
    // 추세전환 탭으로 옴겨 실시간 지수·수급 카드를 확인한다.
    var rvTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'reversal'; })[0];
    if (rvTab && rvTab._h && rvTab._h.click) rvTab._h.click();
    out.realtime.live = (__els['#trLive'] || {})._html || '';
    out.realtime.liveHidden = (__els['#trLive'] || {}).hidden === true;
    calc.rt.disconnect();
    out.realtime.offState = !calc.rt.state().on && !calc.rt.val('index:KOSPI');
    out.realtime.restored = (__els['#indexGrid'] || {})._html || '';
    out.realtime.liveAfter = (__els['#trLive'] || {})._html || '';
  }
} catch (e) { out.errors.push('realtime: ' + (e && e.stack ? e.stack : e)); }

  // 💡 차트 해석 박스 — 카드 HTML 에서 이 카드의 해석 블록만 잘라 본다.
  var ciOf = function (h) {
    var i = (h || '').indexOf('class="chart-insight');
    if (i < 0) return '';
    var j = (h || '').indexOf('</ul>', i);
    return (h || '').slice(i, j < 0 ? (h || '').length : j);
  };
  var ciLines = function (h) { return (ciOf(h).match(/<li>/g) || []).length; };

out.bonds = {};
try {
  var bTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'bonds'; })[0];
  if (bTab && bTab._h && bTab._h.click) bTab._h.click();
  var bh = function(){ return (__els['#bondsBody'] || {})._html || ''; };
  out.bonds.hash = (history.state ? history.state.tab : null);
  out.bonds.html = bh();
  var bHtml = bh();
  var linesHtml = (bHtml.split('class="bond-lines"')[1] || '').split('</ul>')[0];
  out.bonds.opinion = bHtml.indexOf('채권·금리 투자의견 요약') >= 0;
  out.bonds.lines = (linesHtml.match(/<li>/g) || []).length;
  out.bonds.lineDuration = linesHtml.indexOf('듀레이션') >= 0;
  out.bonds.lineFx = linesHtml.indexOf('환율') >= 0;
  out.bonds.lineEquity = linesHtml.indexOf('주식시장') >= 0;
  out.bonds.stance = /class="bond-stance (warn|cool|good|neutral)"/.test(bHtml);
  out.bonds.rateCards = (bHtml.match(/class="bond-rate /g) || []).length;
  out.bonds.kr10 = bHtml.indexOf('국고채 10년') >= 0 || bHtml.indexOf('국고 10년') >= 0;
  out.bonds.us2 = bHtml.indexOf('미 국채 2년') >= 0;
  out.bonds.us10 = bHtml.indexOf('미 국채 10년') >= 0;
  out.bonds.us30 = bHtml.indexOf('미 국채 30년') >= 0;
  out.bonds.bp = (bHtml.match(/class="br-chg (up|down|flat)"/g) || []).length;
  out.bonds.spreads = (bHtml.match(/class="bond-spread"/g) || []).length;
  out.bonds.spread102 = bHtml.indexOf('장단기 금리차') >= 0;
  out.bonds.krUs = bHtml.indexOf('한미 금리차') >= 0;
  out.bonds.curve = bHtml.indexOf('class="yield-curve"') >= 0 && (bHtml.match(/curve-dot/g) || []).length >= 3;
  out.bonds.curveTenors = bHtml.indexOf('>2년<') >= 0 && bHtml.indexOf('>10년<') >= 0 && bHtml.indexOf('>30년<') >= 0;
  // 💡 수익률 곡선 해석 박스 — 곡선 모양·경기 의미·주식 시사점 3줄
  var __curveHtml = bHtml.slice(Math.max(0, bHtml.indexOf('bond-curve-card')));
  out.bonds.curveInsight = {
    card: ciOf(__curveHtml) !== '',
    lines: ciLines(__curveHtml),
    shape: __curveHtml.indexOf('곡선 모양') >= 0,
    slope: __curveHtml.indexOf('10Y−2Y') >= 0,
    textbookGone: ciOf(__curveHtml).indexOf('경기·금리') < 0 && ciOf(__curveHtml).indexOf('6~18개월') < 0,
    stocks: __curveHtml.indexOf('주식시장') >= 0,
    tenors3: __curveHtml.indexOf('3개월물은 수집하지 않아') >= 0,
    bad: /\bundefined\b|\bNaN\b/.test(ciOf(__curveHtml))
  };
  out.bonds.etfRows = (bHtml.match(/bond-etf-row/g) || []).length;
  out.bonds.tlt = bHtml.indexOf('TLT') >= 0;
  out.bonds.etfTable = bHtml.indexOf('bond-etf-table') >= 0;
  out.bonds.bad = /\bundefined\b/.test(bHtml) || /\bNaN\b/.test(bHtml);
  // ETF 행 클릭 → 차트 또는 보유종목 탭으로 연결
  var bondLinks = fresh('[data-bond-etf]', '#bondsBody');
  out.bonds.linkCount = bondLinks.length;
  if (bondLinks.length && bondLinks[0]._h && bondLinks[0]._h.click) {
    out.bonds.clickCode = bondLinks[0].getAttribute('data-bond-etf');
    try { bondLinks[0]._h.click(); } catch(e) { out.errors.push('bond etf click: ' + e); }
    out.bonds.afterClick = (history.state ? history.state.tab : null);
  }
  // 💱 환율 투자 · 🏦 채권 투자 (금·환율·채권 메뉴의 하위 탭)
  function __probeAsset(view, bodySel, opts) {
    var o = {};
    var st = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === view; })[0];
    if (st && st._h && st._h.click) st._h.click();
    o.hash = (history.state ? history.state.tab : null);
    var html = (__els[bodySel] || {})._html || '';
    var o2 = opts || {};
    o.bytes = html.length;
    o.cards = (html.match(/class="card mt-op /g) || []).length;
    o.sigs = (html.match(/class="mt-sig (buy|hold|watch)"/g) || []).length;
    o.scores = (html.match(/class="mt-op-score"/g) || []).length;
    o.reasons = (html.match(/class="mt-rv hl-(bull|bear|key)"/g) || []).length;
    o.plans = (html.match(/class="mt-plan-row"/g) || []).length;
    o.checks = (html.match(/class="note-fold mt-checks"/g) || []).length;
    o.macro = (html.match(/class="mt-macro-item /g) || []).length;
    o.kpis = (html.match(/class="mt-kpi /g) || []).length;
    o.etfRows = (html.match(/class="mt-badge /g) || []).length;
    o.etfTable = html.indexOf('mt-etf-table') >= 0;
    o.taxTable = html.indexOf('mt-tax-table') >= 0;
    o.taxRows = (html.match(/data-label="세금"|<th>세금<\/th>/g) || []).length;
    var hostSel = o2.host || '';
    function chartHtml() { return (__els[hostSel] || {})._html || ''; }
    o.chart = chartHtml().indexOf('class="tw-chart"') >= 0;
    o.chartLines = (chartHtml().match(/class="tw-line tw-/g) || []).length;
    o.chartAxes = (chartHtml().match(/class="tw-axis/g) || []).length;
    o.chartTip = chartHtml().indexOf('class="tw-hit"') >= 0 && chartHtml().indexOf('tw-cross') >= 0;
    o.chartBad = /\bundefined\b|\bNaN\b/.test(chartHtml());
    o.modes = (html.match(/data-([a-z]+)-mode="/g) || []).length;
    o.bad = /\bundefined\b/.test(html) || /\bNaN\b/.test(html);
    o.err = __errors.length;
    // 모드 전환 → 차트 다시 그리기
    var chips = fresh(bodySel + ' [data-' + o2.mode + '-mode]', bodySel);
    o.modeCount = chips.length;
    if (chips.length > 1) {
      var last = chips[chips.length - 1];
      try { last._h.click(); } catch (e) { __errors.push(view + ' mode: ' + e); }
      var html2 = (__els[bodySel] || {})._html || '';
      o.afterMode = chartHtml().indexOf('tw-line tw-c2') >= 0 || chartHtml().indexOf('tw-line tw-c3') >= 0;
      o.afterModeLines = (chartHtml().match(/class="tw-line tw-/g) || []).length;
      o.modeOn = (html2.match(/class="chip on"/g) || []).length;
      var back = chips[0];
      try { back._h.click(); } catch (e) { __errors.push(view + ' mode back: ' + e); }
    }
    o.bad2 = /\bundefined\b/.test((__els[bodySel] || {})._html || '');
    return o;
  }
  out.fx = {};
  try { out.fx = __probeAsset('fx', '#fxBody', { mode: 'fx', host: '#fxChartHost' }); }
  catch (e) { out.errors.push('fx: ' + (e && e.stack ? e.stack : e)); }
  out.bondinvest = {};
  try { out.bondinvest = __probeAsset('bondinvest', '#bondinvestBody', { mode: 'bd', host: '#bdChartHost' }); }
  catch (e) { out.errors.push('bondinvest: ' + (e && e.stack ? e.stack : e)); }

  // 국고채금리·물가·유가·시총 장기 시계열(채권 탭) — mxHost 카드 구조
  out.macro = {};
  var mx = (__els['#mxHost'] || {})._html || '';
  out.macro.bytes = mx.length;
  out.macro.card = mx.indexOf('한·미 금리 · 물가 · 유가 · 시가총액 장기 시계열') >= 0;
  out.macro.segs = (mx.match(/data-mx="(daily|weekly|monthly|yearly)"/g) || []).length;
  out.macro.defaultOn = mx.indexOf('class="mx-seg-btn on" role="tab" data-mx="monthly"') >= 0;
  out.macro.kpis = (mx.match(/class="mx-kpi /g) || []).length;
  out.macro.lines = (mx.match(/class="mx-line /g) || []).length;
  out.macro.area = mx.indexOf('class="mx-area"') >= 0;
  out.macro.legend = (mx.match(/data-mxleg=/g) || []).length;
  out.macro.axisPct = mx.indexOf('class="mx-chart"') >= 0 && (mx.match(/class="mx-axis"/g) || []).length >= 8;
  out.macro.axisRight = (mx.match(/class="mx-axis mcap"/g) || []).length >= 4
      && (mx.match(/class="mx-axis wti"/g) || []).length >= 3;
  out.macro.tip = mx.indexOf('class="mx-tip"') >= 0;
  out.macro.cols = (mx.match(/<th>/g) || []).length;
  out.macro.real = mx.indexOf('실질금리') >= 0;
  out.macro.rows = (mx.split('<tbody>')[1] || '').split('</tbody>')[0].split('<tr>').length - 1;
  out.macro.cpiNote = mx.indexOf('물가는 월 1회 발표') >= 0 && mx.indexOf('일·주는 직전값') >= 0;
  out.macro.sources = mx.indexOf('ECOS') >= 0 && mx.indexOf('FRED') >= 0 && mx.indexOf('CL=F') >= 0;
  out.macro.bad = /\bundefined\b/.test(mx) || /\bNaN\b/.test(mx);
  out.macro.series = (function () {
    var M = (DATA || {}).macro_series || {};
    var s = M.series || {}, d = M.daily || {};
    return { months: (s.months || []).length, counts: ['yield10', 'us30', 'cpi_yoy', 'wti', 'mcap']
      .map(function (k) { return (s[k] || []).filter(function (v) { return v !== null; }).length; }),
      days: (d.dates || []).length,
      dayCounts: ['yield10', 'us30', 'cpi_yoy', 'wti', 'mcap']
        .map(function (k) { return (d[k] || []).filter(function (v) { return v !== null; }).length; }),
      first: (s.months || [])[0], asof: (s.months || [])[(s.months || []).length - 1] };
  })();

  // 💡 국고채금리·물가·유가·시총 시계열 해석 박스 — 실질금리·유가·시총 동행
  out.macro.insight = {};
  out.macro.insight.card = ciOf(mx) !== '' && mx.indexOf('💡') >= 0;
  out.macro.insight.lines = ciLines(mx);
  out.macro.insight.real = ciOf(mx).indexOf('실질금리') >= 0 && ciOf(mx).indexOf('물가') >= 0;
  out.macro.insight.oil = ciOf(mx).indexOf('WTI 유가') >= 0;
  out.macro.insight.mcap = ciOf(mx).indexOf('시총 동행') >= 0;
  out.macro.insight.bad = /\bundefined\b|\bNaN\b/.test(ciOf(mx));
  (function () {
    var byId = {};
    fresh('[data-mx]', '#mxHost').forEach(function (b) { byId[b.getAttribute('data-mx')] = b; });
    var seen = {};
    ['daily', 'weekly', 'monthly', 'yearly'].forEach(function (pid) {
      if (!byId[pid] || !byId[pid]._h || !byId[pid]._h.click) return;
      try {
        byId[pid]._h.click();
        seen[pid] = ciOf((__els['#mxHost'] || {})._html || '');
      } catch (e) { out.errors.push('mx insight ' + pid + ': ' + e); }
    });
    out.macro.insight.switch = {
      lens: ['daily', 'weekly', 'monthly', 'yearly'].map(function (k) { return (seen[k] || '').length; }),
      distinct: [seen.daily, seen.weekly, seen.monthly, seen.yearly]
        .filter(function (v, i, a) { return v && a.indexOf(v) === i; }).length
    };
    try { if (byId.monthly && byId.monthly._h) byId.monthly._h.click(); } catch (e) {}
  })();

  // 미국 장단기 금리차(10Y−2Y) vs S&P 500·코스피 —채권 탭 두 번째 시계열 카드(out.us)
  out.usspread = {};
  var us = (__els['#usHost'] || {})._html || '';
  out.usspread.bytes = us.length;
  out.usspread.card = us.indexOf('미국 장단기 금리차(10Y−2Y) vs 주가(S&P 500 · 코스피)') >= 0;
  out.usspread.segs = (us.match(/data-us="(daily|weekly|monthly|yearly)"/g) || []).length;
  out.usspread.defaultOn = us.indexOf('class="mx-seg-btn on" role="tab" data-us="monthly"') >= 0;
  out.usspread.modes = (us.match(/data-usmode="(base|actual)"/g) || []).length;
  out.usspread.modeOn = us.indexOf('class="us-mode-btn on" data-usmode="base"') >= 0;
  out.usspread.lines = (us.match(/class="us-line /g) || []).length;
  out.usspread.legend = (us.match(/data-usleg=/g) || []).length;
  out.usspread.kpis = (us.match(/class="us-kpi /g) || []).length;
  out.usspread.badges = (us.match(/class="us-badge (inv|narrow|normal)"/g) || []).length;
  out.usspread.zero = us.indexOf('class="us-zero"') >= 0 && us.indexOf('0.00%p') >= 0;
  out.usspread.bands = (us.match(/class="us-inv-band"/g) || []).length;
  out.usspread.bandLab = us.indexOf('class="us-inv-lab"') >= 0;
  out.usspread.axisL = (us.match(/class="us-axis spread"/g) || []).length;
  out.usspread.axisR = (us.match(/class="us-axis idx"/g) || []).length;
  out.usspread.tip = us.indexOf('class="us-tip"') >= 0;
  out.usspread.cols = (us.match(/<th>/g) || []).length;
  out.usspread.status = us.indexOf('역전') >= 0 && us.indexOf('축소') >= 0;
  out.usspread.read = us.indexOf('6~18개월') >= 0;
  out.usspread.sources = us.indexOf('T10Y2Y') >= 0 && us.indexOf('^GSPC') >= 0 && us.indexOf('^KS11') >= 0;
  out.usspread.rows = (us.split('<tbody>')[1] || '').split('</tbody>')[0].split('<tr>').length - 1;
  out.usspread.bad = /\bundefined\b/.test(us) || /\bNaN\b/.test(us);
  // 💡 금리차 vs 주가 해석 박스 — 지금 위치·원인(장기/단기)·주가 시사점
  out.usspread.insight = {
    card: ciOf(us) !== '' && us.indexOf('💡') >= 0,
    lines: ciLines(us),
    place: ciOf(us).indexOf('금리차') >= 0 && ciOf(us).indexOf('역전') >= 0,
    cause: ciOf(us).indexOf('원인') >= 0,
    stocks: ciOf(us).indexOf('주가') >= 0,
    bad: /\bundefined\b|\bNaN\b/.test(ciOf(us))
  };
  out.usspread.series = (function () {
    var U = (DATA || {}).us_spread_series || {};
    var s = U.series || {}, d = U.daily || {};
    var sm = s.spread || [], sp = s.sp500 || [], sk = s.kospi || [];
    var neg = 0, minV = null, maxV = null;
    for (var i = 0; i < sm.length; i++) {
      if (sm[i] === null || sm[i] === undefined) continue;
      if (sm[i] < 0) neg++;
      if (minV === null || sm[i] < minV) minV = sm[i];
      if (maxV === null || sm[i] > maxV) maxV = sm[i];
    }
    return {
      months: (s.months || []).length,
      counts: [sm, sp, sk].map(function (a) { return a.filter(function (v) { return v !== null; }).length; }),
      days: (d.dates || []).length,
      dayCounts: [(d.spread || []), (d.sp500 || []), (d.kospi || [])]
        .map(function (a) { return a.filter(function (v) { return v !== null; }).length; }),
      first: (s.months || [])[0], asof: (s.months || [])[(s.months || []).length - 1],
      asofDay: d.dates ? d.dates[(d.dates || []).length - 1] : '',
      neg: neg, minV: minV, maxV: maxV,
      inverted: U.inverted_months || 0,
      ok: (U.series || {}).spread && (U.daily || {}).spread
    };
  })();
  // 카드 안에서 단위·모드·범례 버튼을 실제로 눌러 본다
  (function () {
    var seg = fresh('[data-us]', '#usHost');
    out.usspread.clickSegs = seg.length;
    out.usspread.segLabels = seg.map(function (b) { return b.getAttribute('data-us'); });
    var byId = {};
    seg.forEach(function (b) { byId[b.getAttribute('data-us')] = b; });
    var ubody = function () { return (__els['#usHost'] || {})._html || ''; };
    out.usspread.switch = {};
    ['daily', 'weekly', 'yearly', 'monthly'].forEach(function (pid) {
      try {
        byId[pid]._h.click();
        var h = ubody();
        out.usspread.switch[pid] = {
          on: h.indexOf('class="mx-seg-btn on" role="tab" data-us="' + pid + '"') >= 0,
          rows: (h.split('<tbody>')[1] || '').split('</tbody>')[0].split('<tr>').length - 1,
          lines: (h.match(/class="us-line /g) || []).length,
          insight: ciOf(h),
          bad: /\bundefined\b|\bNaN\b/.test(h)
        };
      } catch (e) { out.errors.push('us switch ' + pid + ': ' + e); }
    });
    var modes = fresh('[data-usmode]', '#usHost');
    out.usspread.modeCount = modes.length;
    try {
      var act = null;
      modes.forEach(function (b) { if (b.getAttribute('data-usmode') === 'actual') act = b; });
      if (act && act._h && act._h.click) {
        act._h.click();
        var h2 = ubody();
        out.usspread.actualOn = h2.indexOf('class="us-mode-btn on" data-usmode="actual"') >= 0;
        out.usspread.actualAxis = (h2.match(/class="us-axis idx">([^<]+)</g) || []).slice(-1)[0] || '';
        out.usspread.actualBad = /\bundefined\b|\bNaN\b/.test(h2);
        // 되돌린다
        var baseB = null;
        fresh('[data-usmode]', '#usHost').forEach(function (b) { if (b.getAttribute('data-usmode') === 'base') baseB = b; });
        if (baseB && baseB._h && baseB._h.click) baseB._h.click();
        out.usspread.baseBack = (__els['#usHost'] || {})._html.indexOf('class="us-mode-btn on" data-usmode="base"') >= 0;
      }
    } catch (e) { out.errors.push('us mode: ' + e); }
    var legs = fresh('[data-usleg]', '#usHost');
    out.usspread.legCount = legs.length;
    try {
      var spLeg = null;
      legs.forEach(function (b) { if (b.getAttribute('data-usleg') === 'sp500') spLeg = b; });
      if (spLeg && spLeg._h && spLeg._h.click) {
        spLeg._h.click();
        var h3 = ubody();
        out.usspread.offLines = (h3.match(/class="us-line /g) || []).length;
        out.usspread.offLegend = (h3.match(/data-usleg="sp500" class="us-legend-item sp500 off"|class="us-legend-item sp500 off"/g) || []).length;
        var spBack = null;
        fresh('[data-usleg]', '#usHost').forEach(function (b) { if (b.getAttribute('data-usleg') === 'sp500') spBack = b; });
        if (spBack && spBack._h && spBack._h.click) spBack._h.click();
        out.usspread.onLines = ((__els['#usHost'] || {})._html.match(/class="us-line /g) || []).length;
      }
    } catch (e) { out.errors.push('us legend: ' + e); }
  })();

  // 🇺🇸 미국 기준금리 사이클 vs 3대 주가지수 — 채권 탭 세 번째 시계열 카드(out.fed)
  out.fed = {};
  var fedh = (__els['#fedHost'] || {})._html || '';
  out.fed.bytes = fedh.length;
  out.fed.card = fedh.indexOf('미국 기준금리 사이클 vs 3대 주가지수') >= 0;
  out.fed.spans = (fedh.match(/data-fedspan="(all|20|10|5)"/g) || []).length;
  out.fed.defaultOn = fedh.indexOf('class="mx-seg-btn on" role="tab" data-fedspan="all"') >= 0;
  out.fed.modes = (fedh.match(/data-fedmode="(base|actual)"/g) || []).length;
  out.fed.lines = (fedh.match(/class="fed-seq /g) || []).length;
  out.fed.legend = (fedh.match(/data-fedleg=/g) || []).length;
  out.fed.kpis = (fedh.match(/class="fed-kpi /g) || []).length;
  out.fed.band = (fedh.match(/class="fed-band"/g) || []).length;
  out.fed.step = (fedh.match(/class="fed-seq rate"/g) || []).length;
  out.fed.axisL = (fedh.match(/class="fed-axis rate"/g) || []).length;
  out.fed.axisR = (fedh.match(/class="fed-axis idx"/g) || []).length;
  out.fed.tip = fedh.indexOf('class="fed-tip') >= 0;
  out.fed.cols = (fedh.match(/<th>/g) || []).length;
  out.fed.rows = (fedh.split('<tbody>')[1] || '').split('</tbody>')[0].split('<tr>').length - 1;
  out.fed.line = fedh.indexOf('class="fed-line"') >= 0 && fedh.indexOf('연준 기준금리') >= 0
    && fedh.indexOf('괴리') >= 0 && fedh.indexOf('선반영') >= 0;
  out.fed.gapBadge = (fedh.match(/class="fed-gap (above|below|bal)"/g) || []).length;
  out.fed.insight = { card: ciOf(fedh) !== '', lines: ciLines(fedh),
    cycle: ciOf(fedh).indexOf('금리 사이클') >= 0, gap: ciOf(fedh).indexOf('선반영') >= 0,
    stocks: ciOf(fedh).indexOf('주가') >= 0, bad: /\bundefined\b|\bNaN\b/.test(ciOf(fedh)) };
  out.fed.bad = /\bundefined\b/.test(fedh) || /\bNaN\b/.test(fedh);
  out.fed.data = (function () {
    var U = (DATA || {}).us_rate_series || {};
    var s = U.series || {}, c = U.cycle || {};
    return { months: (s.months || []).length,
      counts: ['rate', 'sp500', 'nasdaq', 'dow', 'us2y', 'gap']
        .map(function (k) { return (s[k] || []).filter(function (v) { return v !== null; }).length; }),
      first: (s.months || [])[0], asof: (s.months || [])[(s.months || []).length - 1],
      label: c.label, gap: c.gap_pctp, gapState: c.gap_state, cycle: c.cycle,
      chg6: c.chg6m_bp, band: U.gap_months || 0 };
  })();
  // 기간·줌·범례 버튼을 실제로 눌러 본다
  (function () {
    var spans = fresh('[data-fedspan]', '#fedHost');
    out.fed.spanCount = spans.length;
    out.fed.switch = {};
    var byId = {};
    spans.forEach(function (b) { byId[b.getAttribute('data-fedspan')] = b; });
    ['20', '10', '5', 'all'].forEach(function (sid) {
      try {
        byId[sid]._h.click();
        var h = (__els['#fedHost'] || {})._html || '';
        out.fed.switch[sid] = {
          on: h.indexOf('class="mx-seg-btn on" role="tab" data-fedspan="' + sid + '"') >= 0,
          rows: (h.split('<tbody>')[1] || '').split('</tbody>')[0].split('<tr>').length - 1,
          lines: (h.match(/class="fed-seq /g) || []).length,
          bad: /\bundefined\b|\bNaN\b/.test(h)
        };
      } catch (e) { out.errors.push('fed switch ' + sid + ': ' + e); }
    });
    try {
      var act = fresh('[data-fedmode]', '#fedHost').filter(function (b) { return b.getAttribute('data-fedmode') === 'actual'; })[0];
      act._h.click();
      var h2 = (__els['#fedHost'] || {})._html || '';
      out.fed.actualOn = h2.indexOf('class="fed-mode-btn on" data-fedmode="actual"') >= 0;
      out.fed.actualBad = /\bundefined\b|\bNaN\b/.test(h2);
      var base = fresh('[data-fedmode]', '#fedHost').filter(function (b) { return b.getAttribute('data-fedmode') === 'base'; })[0];
      base._h.click();
      var h3 = (__els['#fedHost'] || {})._html || '';
      out.fed.baseBack = h3.indexOf('class="fed-mode-btn on" data-fedmode="base"') >= 0;
      var leg = fresh('[data-fedleg]', '#fedHost').filter(function (b) { return b.getAttribute('data-fedleg') === 'nasdaq'; })[0];
      leg._h.click();
      var h4 = (__els['#fedHost'] || {})._html || '';
      out.fed.offLines = (h4.match(/class="fed-seq /g) || []).length;
      out.fed.offLegend = (h4.match(/class="fed-legend-item nasdaq off"/g) || []).length;
      leg._h.click();
      out.fed.backLines = ((__els['#fedHost'] || {})._html.match(/class="fed-seq /g) || []).length;
    } catch (e) { out.errors.push('fed mode/legend: ' + e); }
  })();

  // 지수 탭으로 되돌린다
  var backIdx = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'indices'; })[0];
  if (backIdx && backIdx._h && backIdx._h.click) backIdx._h.click();
} catch (e) { out.errors.push('bonds: ' + e); }

// ---- 🔥 매집 세력 포착: 기간(5·10·20일) 전환 · 조건 1/2 전환 · 시장 필터 · 참고 분리 · 종목 이동 ----
out.rise = {};
try {
  var riseTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'rising'; })[0];
  if (riseTab && riseTab._h && riseTab._h.click) riseTab._h.click();
  var rh = function(){ return (__els['#risingBody'] || {})._html || ''; };
  var bodyRows = function(h) {
    var m = h.match(/<tbody>([\s\S]*?)<\/tbody>/);
    return m ? (m[1].match(/<tr/g) || []).length : 0;
  };
  var mainSeg = function(h) { return h.split('class="rise-ref"')[0]; };
  var kpiOf = function(h) {
    return { cond1: (h.match(/class="rise-kpi c1"><span>조건 1<\/span><b>(\d+)/) || [])[1],
             cond2: (h.match(/class="rise-kpi c2"><span>조건 2<\/span><b>(\d+)/) || [])[1] };
  };
  var headText = function(h) {
    var m = h.match(/<thead>([\s\S]*?)<\/thead>/);
    return m ? m[1].replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') : '';
  };
  var periodBtn = function(p) {
    return fresh('[data-rise-period]', '#risingBody').filter(function(b){ return b.getAttribute('data-rise-period') === p; })[0];
  };
  out.rise.tabHash = (history.state ? history.state.tab : null);
  out.rise.html = rh();
  // 기간 세분화(2026-12-05): 5일 · 10일 · 20일, 기본 5일. 선택 기간에 맞춰 문구·건수·표가 바뀐다.
  out.rise.periodBtns = (rh().match(/data-rise-period="/g) || []).length;
  out.rise.periodOn = (rh().match(/class="rise-period on"/g) || []).length;
  out.rise.defaultPeriod = (rh().match(/class="rise-period on"[^>]*data-rise-period="(\d+)"/) || [])[1];
  out.rise.formula = rh().indexOf('최근 5영업일 평균 거래량') >= 0
    && rh().indexOf('직전 60영업일(최근 5영업일 제외)') >= 0
    && rh().indexOf('3.0배') >= 0 && rh().indexOf('주가 등락률 ≤ +3.0%') >= 0
    && rh().indexOf('최근 30영업일 평균 거래량') < 0;
  out.rise.kpi = { universe: /class="rise-kpi"><span>유니버스<\/span><b>(\d+)</.test(rh()),
                   cond1: /class="rise-kpi c1"><span>조건 1<\/span><b>(\d+)</.test(rh()),
                   cond2: /class="rise-kpi c2"><span>조건 2<\/span><b>(\d+)</.test(rh()) };
  out.rise.kpiVals = kpiOf(rh());
  out.rise.subOn = (rh().match(/class="rise-sub on"/g) || []).length;
  out.rise.subLabels = (rh().match(/data-rise-tab="cond1"[^>]*>([^<]*)/) || [])[1] || '';
  out.rise.cond1Rows = bodyRows(mainSeg(rh()));
  out.rise.cond1Html = mainSeg(rh());
  out.rise.head5 = headText(mainSeg(rh()));
  out.rise.ref = {
    block: rh().indexOf('class="rise-ref"') >= 0,
    head: rh().indexOf('참고 · 5일 평균 거래량 배수 상위') >= 0,
    notCond: rh().indexOf('조건 충족 아님') >= 0,
    rows: (rh().split('class="rise-ref"')[1] || '').match(/rise-near-row/g) ? ((rh().split('class="rise-ref"')[1] || '').match(/rise-near-row/g) || []).length : 0,
    afterMain: rh().indexOf('class="rise-ref"') > rh().indexOf('class="rise-table"')
  };
  // 기간 전환(10일 → 20일) — KPI·표 머리·참고 머리 문구가 그 기간으로 바뀐다
  out.rise.switch = {};
  ['10', '20'].forEach(function(p) {
    var pb = periodBtn(p);
    if (pb && pb._h && pb._h.click) pb._h.click();
    var h = rh();
    out.rise.switch[p] = {
      on: (h.match(/class="rise-period on"[^>]*data-rise-period="(\d+)"/) || [])[1] === p,
      kpi: kpiOf(h),
      rows: bodyRows(mainSeg(h)),
      head: headText(mainSeg(h)).indexOf(p + '일 평균 거래량') >= 0
            && headText(mainSeg(h)).indexOf('최근 ' + p + '영업일 주가') >= 0,
      refHead: h.indexOf('참고 · ' + p + '일 평균 거래량 배수 상위') >= 0,
      formula: h.indexOf('최근 ' + p + '영업일 평균 거래량') >= 0
    };
  });
  var p5 = periodBtn('5');
  if (p5 && p5._h && p5._h.click) p5._h.click();
  // 조건 2 전환
  var c2btn = fresh('[data-rise-tab]', '#risingBody').filter(function(b){ return b.getAttribute('data-rise-tab') === 'cond2'; })[0];
  out.rise.hasCond2Btn = !!c2btn;
  if (c2btn && c2btn._h && c2btn._h.click) c2btn._h.click();
  out.rise.cond2Rows = bodyRows(mainSeg(rh()));
  out.rise.cond2Html = mainSeg(rh());
  out.rise.cond2Desc = rh().indexOf('매집(조용한 매수)') >= 0;
  // 시장 필터(한국 주식)
  var krBtn = fresh('[data-rise-asset]', '#risingBody').filter(function(b){ return b.getAttribute('data-rise-asset') === 'KR'; })[0];
  if (krBtn && krBtn._h && krBtn._h.click) krBtn._h.click();
  out.rise.krRows = bodyRows(mainSeg(rh()));
  out.rise.krOn = /data-rise-asset="KR"/.test(rh()) && (rh().match(/mkt-seg-btn on/g) || []).length === 1;
  // 종목 클릭 → 차트 탭 이동 (앱이 실제로 바인딩한 요소 사용)
  var firstTarget = (__parsed['[data-target]'] || []).filter(function(x){ return x.getAttribute('data-target').indexOf('stock:') === 0; })[0];
  out.rise.hasTarget = !!firstTarget;
  if (firstTarget && firstTarget._h && firstTarget._h.click) firstTarget._h.click();
  out.rise.chartJump = (__els['#chartBody']._html || '').indexOf('pane-label') >= 0;
  out.rise.chartTab = (history.state ? history.state.tab : null);
  // 안드로이드 뒤로 가기 → 매집 세력 포착 탭 복귀
  history.back();
  if (!history.state || history.state.tab !== 'rising') history.back();
  out.rise.backTab = (history.state ? history.state.tab : null);
  out.rise.backHtml = rh().length > 200;
  // 조건 충족 0건인 날의 안내 문구 확인 (모든 기간의 조건을 잠시 빗기고 원상 복구)
  var bak = [];
  DATA.stocks.forEach(function(s){
    var ps = s.volume_surge && s.volume_surge.periods;
    if (!ps) return;
    Object.keys(ps).forEach(function(k){ bak.push([ps[k], ps[k].cond1, ps[k].cond2]); ps[k].cond1 = false; ps[k].cond2 = false; });
  });
  var riseTab2 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'rising'; })[0];
  if (riseTab2 && riseTab2._h && riseTab2._h.click) riseTab2._h.click();
  out.rise.empty = {
    msg: rh().indexOf('현재 유니버스') >= 0 && rh().indexOf('충족 종목 0건') >= 0,
    ref: rh().indexOf('class="rise-ref"') >= 0,
    rows: bodyRows(mainSeg(rh()))
  };
  bak.forEach(function(b){ b[0].cond1 = b[1]; b[0].cond2 = b[2]; });
  if (riseTab2 && riseTab2._h && riseTab2._h.click) riseTab2._h.click();
  // 예전 데이터(수집기가 기간 필드를 아직 안 넣은 경우) → 일봉으로 화면에서 직접 계산
  var allAsset = (__parsed['[data-rise-asset]'] || []).filter(function(b){ return b.getAttribute('data-rise-asset') === 'ALL'; })[0];
  if (allAsset && allAsset._h && allAsset._h.click) allAsset._h.click();
  var c1Tab = (__parsed['[data-rise-tab]'] || []).filter(function(b){ return b.getAttribute('data-rise-tab') === 'cond1'; })[0];
  if (c1Tab && c1Tab._h && c1Tab._h.click) c1Tab._h.click();
  var bakVS = DATA.stocks.map(function(s){ var v = s.volume_surge; delete s.volume_surge; return v; });
  var bakSum = DATA.volume_surge; delete DATA.volume_surge;
  if (riseTab2 && riseTab2._h && riseTab2._h.click) riseTab2._h.click();
  out.rise.fallback = {
    cond1: (rh().match(/class="rise-kpi c1"><span>조건 1<\/span><b>(\d+)/) || [])[1],
    cond2: (rh().match(/class="rise-kpi c2"><span>조건 2<\/span><b>(\d+)/) || [])[1],
    rows: bodyRows(mainSeg(rh())),
    bad: rh().indexOf('undefined') >= 0 || rh().indexOf('NaN') >= 0
  };
  DATA.stocks.forEach(function(s, i){ if (bakVS[i]) s.volume_surge = bakVS[i]; });
  DATA.volume_surge = bakSum;
  if (riseTab2 && riseTab2._h && riseTab2._h.click) riseTab2._h.click();
} catch (e) { out.errors.push('rising: ' + (e && e.stack ? e.stack : e)); }

// ---- 검증 전략 프리셋 4종(듀얼 모멘텀·가치+퀄리티·VCP·수급 정배열) ----
out.vstrat = {};
try {
  var sTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTab && sTab._h && sTab._h.click) sTab._h.click();
  var shtml = function(){ return (__els['#screenBody'] || {})._html || ''; };
  var rowsOf = function(h){ return (h.match(/<tr data-mkt=/g) || []).length; };
  out.vstrat.presets = (shtml().match(/data-preset="/g) || []).length;
  out.vstrat.sep = shtml().indexOf('preset-sep') >= 0;
  out.vstrat.reason = { cards: shtml().indexOf('검증 전략') >= 0, note: shtml().indexOf('C7 시장·상대강도 11%') >= 0 };
  out.vstrat.trend = shtml().indexOf('strat-trend') >= 0;
  ['dual', 'valqual', 'vcp', 'supply', 'td9', 'elderMacd'].forEach(function(id){
    var btn = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === id; })[0];
    if (btn && btn._h && btn._h.click) btn._h.click();
    var h = shtml();
    out.vstrat[id] = {
      rows: rowsOf(h),
      on: h.indexOf('class="preset on"') >= 0,
      badge: h.indexOf('class="strat-badge"') >= 0,
      trend: h.indexOf('strat-trend') >= 0,
      bad: h.indexOf('undefined') >= 0 || h.indexOf('NaN') >= 0
    };
    var btn2 = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === id; })[0];
    if (btn2 && btn2._h && btn2._h.click) btn2._h.click();
  });
} catch (e) { out.errors.push('strat presets: ' + (e && e.stack ? e.stack : e)); }

// ---- 🔥 C7 시장·상대강도 필터(주도주 프리셋·환경 띠·상대강도 칩·정렬) ----
out.c7 = {};
try {
  var sTabC = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTabC && sTabC._h && sTabC._h.click) sTabC._h.click();
  var hc = function(){ return (__els['#screenBody'] || {})._html || ''; };
  var rowsC = function(h){ return (h.match(/<tr data-mkt=/g) || []).length; };
  out.c7.strip = hc().indexOf('c7-strip') >= 0;
  out.c7.ma200 = hc().indexOf('MA200') >= 0;
  out.c7.rsBtn = hc().indexOf('data-c7rs') >= 0;
  out.c7.baseRows = rowsC(hc());
  var c7btn = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'c7'; })[0];
  out.c7.presetBtn = !!c7btn;
  if (c7btn && c7btn._h && c7btn._h.click) c7btn._h.click();
  out.c7.presetRows = rowsC(hc());
  out.c7.presetOn = hc().indexOf('class="preset on"') >= 0;
  out.c7.presetNote = hc().indexOf('상대강도') >= 0;
  out.c7.bad = hc().indexOf('undefined') >= 0 || hc().indexOf('NaN') >= 0;
  var c7btn2 = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'c7'; })[0];
  if (c7btn2 && c7btn2._h && c7btn2._h.click) c7btn2._h.click();   // 프리셋 끄기
  var rsBtn = (__parsed['[data-c7rs]'] || [])[0];
  if (rsBtn && rsBtn._h && rsBtn._h.click) rsBtn._h.click();
  out.c7.rsRows = rowsC(hc());
  out.c7.rsChipOn = (hc().match(/class="chip on"/g) || []).length >= 1;
  out.c7.rsBadge = hc().indexOf('c7-badge') >= 0 || hc().indexOf('상대강도') >= 0;
  out.c7.bad2 = hc().indexOf('undefined') >= 0 || hc().indexOf('NaN') >= 0;
  // 되돌리기 — 상대강도 칩 끄고 프리셋·조건 초기화
  var rsBtn2 = (__parsed['[data-c7rs]'] || [])[0];
  if (rsBtn2 && rsBtn2._h && rsBtn2._h.click) rsBtn2._h.click();
} catch (e) { out.errors.push('c7: ' + (e && e.stack ? e.stack : e)); }

// ---- 📐 TD 9 단기반등 — 프리셋·배지·배너·위험선/10일선 + 차트 매수·매도 화살표 ----
out.td9 = {};
try {
  var sTab9 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTab9 && sTab9._h && sTab9._h.click) sTab9._h.click();
  var h9 = function(){ return (__els['#screenBody'] || {})._html || ''; };
  out.td9.presetChip = h9().indexOf('data-preset="td9"') >= 0;
  out.td9.chips = (h9().match(/data-preset="/g) || []).length;
  var b9 = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'td9'; })[0];
  if (b9 && b9._h && b9._h.click) b9._h.click();
  var hh = h9();
  out.td9.rows = (hh.match(/<tr data-mkt=/g) || []).length;
  out.td9.on = hh.indexOf('class="preset on"') >= 0;
  out.td9.note = hh.indexOf('class="td9-note"') >= 0 && hh.indexOf('국내 365종목 백테스트') >= 0;
  out.td9.badges = (hh.match(/class="td9-badge/g) || []).length;
  out.td9.prices = (hh.match(/class="td9-px"/g) || []).length;
  out.td9.riskPct = (hh.match(/위험선 [\d,\.]+ \(-/g) || []).length;
  out.td9.targetPct = hh.indexOf('10일선 ') >= 0;
  out.td9.mobile = (hh.match(/TD 9 위험선 · 목표/g) || []).length;
  out.td9.bad = hh.indexOf('undefined') >= 0 || hh.indexOf('NaN') >= 0;
  out.td9.codes = (hh.match(/data-scr-toggle="([A-Za-z0-9\.]+)"/g) || []).map(function(x){ return x.replace(/[^A-Za-z0-9\.]/g, ''); });
  var m9 = hh.match(/data-target="stock:([A-Za-z0-9\.]+)"/);
  out.td9.code = m9 ? m9[1] : null;
  // TD 9 종목을 눌러 차트로 이동 — 화살표가 그 차트에 그려지는지(앞의 3종목까지 확인)
  var codes9 = [];
  (hh.match(/data-target="stock:([A-Za-z0-9\.]+)"/g) || []).forEach(function(x){
    var cd = x.replace(/^.*stock:/, '').replace(/[^A-Za-z0-9\.]/g, '');
    if (codes9.indexOf(cd) < 0) codes9.push(cd);
  });
  codes9 = codes9.slice(0, 3);
  out.td9.tried = codes9;
  var buys9 = 0, exits9 = 0, mb = null, mx = null, sorted9 = true, drawn9 = 0;
  for (var ci9 = 0; ci9 < codes9.length; ci9++) {
    var btn9 = (__parsed['[data-target]'] || []).filter(function(b){ return b.getAttribute('data-target') === 'stock:' + codes9[ci9]; })[0];
    if (!btn9 || !btn9._h || !btn9._h.click) continue;
    btn9._h.click();
    var mkAll = (__markers.candle || []);
    var mk = mkAll.length ? mkAll[mkAll.length - 1] : [];
    var t9up = mk.filter(function(m){ return m.shape === 'arrowUp' && String(m.text || '').indexOf('TD9') === 0; });
    var t9dn = mk.filter(function(m){ return m.shape === 'arrowDown' && /^(10선 청산|손절|10일 정리)/.test(String(m.text || '')); });
    if (mk.length && (buys9 + exits9) === 0) drawn9 = t9up.length + t9dn.length;
    t9up.forEach(function(m){ buys9++; if (!mb) mb = m; });
    t9dn.forEach(function(m){ exits9++; if (!mx) mx = m; });
    var ts9 = mk.map(function(m){ return String(m && m.time); });
    for (var i9 = 1; i9 < ts9.length; i9++) { if (ts9[i9] < ts9[i9 - 1]) { sorted9 = false; break; } }
    if (buys9 >= 1 && exits9 >= 1) break;
  }
  var ch9 = (__els['#chartBody'] || {})._html || '';
  out.td9.chartNote = ch9.indexOf('class="td9-cnote"') >= 0;
  out.td9.chartToggle = ch9.indexOf('data-tech-td9') >= 0;
  out.td9.chartBad = ch9.indexOf('undefined') >= 0 || ch9.indexOf('NaN') >= 0;
  out.td9.markers = drawn9;
  out.td9.buys = buys9;
  out.td9.exits = exits9;
  out.td9.buyText = (mb && mb.text) || '';
  out.td9.buyPos = (mb && mb.position) || '';
  out.td9.exitText = (mx && mx.text) || '';
  out.td9.exitPos = (mx && mx.position) || '';
  out.td9.sorted = sorted9;
  var pl9 = (__plines.candle || []);
  out.td9.riskLine = pl9.filter(function(p){ return p && String(p.title || '').indexOf('위험선') >= 0; }).length;
  out.td9.maLine = pl9.filter(function(p){ return p && String(p.title || '').indexOf('10일선') >= 0; }).length;
  // 화살표 끄기 → 새 마커를 그리지 않는지(엘더 MACD 마커만 남고 TD 9 마커는 사라진다)
  out.td9.markCalls = (__markers.candle || []).length;
  var t9btn = (__parsed['#chartBody [data-tech-td9]'] || __parsed['[data-tech-td9]'] || [])[0];
  if (t9btn && t9btn._h && t9btn._h.click) t9btn._h.click();
  var mkAllAfter9 = (__markers.candle || []);
  out.td9.offCalls = mkAllAfter9.length;
  out.td9.offLeft = mkAllAfter9.length > out.td9.markCalls
      ? (mkAllAfter9[mkAllAfter9.length - 1] || []).filter(function(m){ return String(m.text || '').indexOf('TD9') === 0; }).length
      : -1;
  out.td9.offNote = ((__els['#chartBody'] || {})._html || '').indexOf('화살표 꺼짐') >= 0;
  if (t9btn && t9btn._h && t9btn._h.click) t9btn._h.click();   // 다시 켜기
  var b9b = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'td9'; })[0];
  if (b9b && b9b._h && b9b._h.click) b9b._h.click();           // 프리셋 끄기
} catch (e) { out.errors.push('td9: ' + (e && e.stack ? e.stack : e)); }

// ---- 📊 엘더 MACD 히스토그램 — 프리셋·배지·배너·현재 상태 + 차트 매수·청산 화살표 ----
out.elder = {};
try {
  var sTabE = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTabE && sTabE._h && sTabE._h.click) sTabE._h.click();
  var hE = function(){ return (__els['#screenBody'] || {})._html || ''; };
  out.elder.presetChip = hE().indexOf('data-preset="elderMacd"') >= 0;
  out.elder.chips = (hE().match(/data-preset="/g) || []).length;
  var bE = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'elderMacd'; })[0];
  if (bE && bE._h && bE._h.click) bE._h.click();
  var hhE = hE();
  out.elder.rows = (hhE.match(/<tr data-mkt=/g) || []).length;
  out.elder.on = hhE.indexOf('class="preset on"') >= 0;
  out.elder.note = hhE.indexOf('class="elder-note"') >= 0
    && hhE.indexOf('최적화 엘더 MACD (정배열·20일선 위·MACD&gt;0·-6% 손절)') >= 0
    && hhE.indexOf('382종목 51봉 백테스트') >= 0 && hhE.indexOf('승률 61.5%') >= 0
    && hhE.indexOf('순 +1.81%') >= 0 && hhE.indexOf('PF 1.59') >= 0;
  out.elder.badges = (hhE.match(/class="elder-badge/g) || []).length;
  out.elder.px = (hhE.match(/class="elder-px"/g) || []).length;
  out.elder.mobile = (hhE.match(/엘더 MACD 200일선 · 막대/g) || []).length;
  out.elder.stopTxt = (hhE.match(/손절선 /g) || []).length;
  out.elder.bad = hhE.indexOf('undefined') >= 0 || hhE.indexOf('NaN') >= 0;
  var codesE = [];
  (hhE.match(/data-target="stock:([A-Za-z0-9\.]+)"/g) || []).forEach(function(x){
    var cd = x.replace(/^.*stock:/, '').replace(/[^A-Za-z0-9\.]/g, '');
    if (codesE.indexOf(cd) < 0) codesE.push(cd);
  });
  codesE = codesE.slice(0, 10);
  out.elder.tried = codesE;
  var buysE = 0, exitsE = 0, mbE = null, mxE = null, sortedE = true, drawnE = 0, curE = -1, lineE = 0, stopByCodeE = {};
  for (var ciE = 0; ciE < codesE.length; ciE++) {
    var btnE = (__parsed['[data-target]'] || []).filter(function(b){ return b.getAttribute('data-target') === 'stock:' + codesE[ciE]; })[0];
    if (!btnE || !btnE._h || !btnE._h.click) continue;
    btnE._h.click();
    var mkAllE = (__markers.candle || []);
    var mkE = mkAllE.length ? mkAllE[mkAllE.length - 1] : [];
    var eUp = mkE.filter(function(m){ return m.shape === 'arrowUp' && String(m.text || '').indexOf('엘더') === 0; });
    var eDn = mkE.filter(function(m){ return m.shape === 'arrowDown' && /^(골든크로스 청산|-6% 손절|200일선 손절|20봉 정리)/.test(String(m.text || '')); });
    if (mkE.length && (buysE + exitsE) === 0) drawnE = eUp.length + eDn.length;
    var lineNowE = (__plines.candle || []).filter(function(p){ return p && String(p.title || '').indexOf('엘더 손절선') >= 0; });
    curE = lineNowE.length;
    if (curE > lineE) lineE = curE;
    if (lineNowE.length) stopByCodeE[codesE[ciE]] = { price: lineNowE[0].price, title: String(lineNowE[0].title || '') };
    buysE += eUp.length; exitsE += eDn.length;
    if (!mbE && eUp.length) mbE = eUp[0];
    if (!mxE && eDn.length) mxE = eDn[0];
    var tsE = mkE.map(function(m){ return String(m && m.time); });
    for (var iE = 1; iE < tsE.length; iE++) { if (tsE[iE] < tsE[iE - 1]) { sortedE = false; break; } }
    if (buysE >= 1 && exitsE >= 1) break;
  }
  out.elder.stopByCode = stopByCodeE;
  var chE0 = (__els['#chartBody'] || {})._html || '';
  out.elder.chartHoldStop = chE0.indexOf('보유 중 · 적용 손절선 ') >= 0;
  // 청산 화살표 — 필터에 잡힌 종목이 아직 보유 중(매수 화살표만)이면, 청산 사건이 있는 종목(파이썬이 미리 찾은 목록)을
  //  목록에서 찾아 눌러 -6%/200일선 손절·골든크로스 청산 화살표까지 확인한다.
  if (exitsE === 0 && typeof __ELDER_EXIT_CODES !== 'undefined' && __ELDER_EXIT_CODES.length) {
    var bEoff = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'elderMacd'; })[0];
    if (bEoff && bEoff._h && bEoff._h.click) bEoff._h.click();   // 프리셋 잠시 끄기 → 전체 목록
    for (var moreI = 0; moreI < 5; moreI++) {
      var hRows = (__els['#screenBody'] || {})._html || '';
      var hit = false;
      for (var xi = 0; xi < __ELDER_EXIT_CODES.length && !hit; xi++) {
        var xc = __ELDER_EXIT_CODES[xi];
        if (hRows.indexOf('data-target="stock:' + xc + '"') < 0) continue;
        var xb = (__parsed['[data-target]'] || []).filter(function(b){ return b.getAttribute('data-target') === 'stock:' + xc; })[0];
        if (!xb || !xb._h || !xb._h.click) continue;
        xb._h.click();
        var mkX = (__markers.candle || []);
        var lastX = mkX.length ? mkX[mkX.length - 1] : [];
        var eDnX = lastX.filter(function(m){ return m.shape === 'arrowDown' && /^(골든크로스 청산|-6% 손절|200일선 손절|20봉 정리)/.test(String(m.text || '')); });
        if (eDnX.length >= 1) {
          out.elder.exitCode = xc;
          out.elder.exitText = String(eDnX[0].text || '');
          out.elder.exitPos = eDnX[0].position || '';
          out.elder.exitAll = eDnX.map(function(m){ return String(m.text || ''); });
          exitsE += eDnX.length;
          hit = true;
        }
      }
      if (hit) break;
      var moreB = (__parsed['[data-screenmore]'] || [])[0];
      if (moreB && moreB._h && moreB._h.click) moreB._h.click(); else break;
    }
    // 프리셋을 다시 켜 둔다(아래 '프리셋 끄기'와 짝을 맞춘다)
    var bEon = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'elderMacd'; })[0];
    if (bEon && bEon._h && bEon._h.click) bEon._h.click();
  }
  var chE = (__els['#chartBody'] || {})._html || '';
  out.elder.chartNote = chE.indexOf('class="elder-cnote"') >= 0;
  out.elder.chartToggle = chE.indexOf('data-tech-elder-macd') >= 0;
  out.elder.chartState = chE.indexOf('지금 200일선 ') >= 0 && chE.indexOf('막대 ') >= 0;
  out.elder.chartRule = chE.indexOf('최적화 엘더 MACD (정배열·20일선 위·MACD&gt;0·-6% 손절)') >= 0
    && chE.indexOf('승률 61.5%') >= 0 && chE.indexOf('순 +1.81%') >= 0 && chE.indexOf('PF 1.59') >= 0;
  out.elder.chartBad = chE.indexOf('undefined') >= 0 || chE.indexOf('NaN') >= 0;
  out.elder.markers = drawnE;
  out.elder.buys = buysE;
  out.elder.exits = exitsE;
  out.elder.buyText = (mbE && mbE.text) || '';
  out.elder.buyPos = (mbE && mbE.position) || '';
  out.elder.exitText = (mxE && mxE.text) || out.elder.exitText || '';
  out.elder.exitPos = (mxE && mxE.position) || out.elder.exitPos || '';
  out.elder.sorted = sortedE;
  out.elder.ma200Line = lineE;
  // 화살표 끄기 → 엘더 마커가 사라지고 요약줄이 '화살표 꺼짐'
  out.elder.markCalls = (__markers.candle || []).length;
  var eb = (__parsed['#chartBody [data-tech-elder-macd]'] || __parsed['[data-tech-elder-macd]'] || [])[0];
  if (eb && eb._h && eb._h.click) eb._h.click();
  var mkAfterE = (__markers.candle || []);
  out.elder.offCalls = mkAfterE.length;
  out.elder.offLeft = mkAfterE.length > out.elder.markCalls
      ? (mkAfterE[mkAfterE.length - 1] || []).filter(function(m){ return String(m.text || '').indexOf('엘더') === 0; }).length
      : -1;
  out.elder.offNote = ((__els['#chartBody'] || {})._html || '').indexOf('화살표 꺼짐') >= 0;
  if (eb && eb._h && eb._h.click) eb._h.click();   // 다시 켜기
  var bEb = (__parsed['[data-preset]'] || []).filter(function(b){ return b.getAttribute('data-preset') === 'elderMacd'; })[0];
  if (bEb && bEb._h && bEb._h.click) bEb._h.click();   // 프리셋 끄기
} catch (e) { out.errors.push('elder: ' + (e && e.stack ? e.stack : e)); }

// ---- 투자 기간 3단: ⚡ 1일단타 · 📈 중기보유 · 🏦 장기보유 ----
out.period = {};
try {
  var sTab4 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTab4 && sTab4._h && sTab4._h.click) sTab4._h.click();
  var sh4 = function(){ return (__els['#screenBody'] || {})._html || ''; };
  var chipsP = function(){ return __parsed['[data-period]'] || []; };
  var rowsP = function(h){ return (h.match(/<tr data-mkt=/g) || []).length; };
  var badges4 = function(h){ return {
    d: (h.match(/class="per-badge d/g) || []).length,
    m: (h.match(/class="per-badge m/g) || []).length,
    l: (h.match(/class="per-badge l/g) || []).length,
    none: (h.match(/class="per-badge none/g) || []).length
  }; };
  var scoresOf = function(h, id){ return (h.match(new RegExp('class="per-badge ' + id + '(?: hi| fit| low)?">[^<]*<b>(\\d+)<\\/b>', 'g')) || []).map(function(x){ return Number(x.replace(/[^0-9]/g, '')); }); };
  out.period.chips = chipsP().map(function(b){ return b.getAttribute('data-period'); });
  var h0 = sh4();
  out.period.head = (h0.match(/추천 기간/g) || []).length;
  out.period.all = { rows: rowsP(h0), badges: badges4(h0), why: (h0.match(/class="per-why"/g) || []).length,
                     top: (h0.match(/class="pt-per"/g) || []).length,
                     bad: h0.indexOf('undefined') >= 0 || h0.indexOf('NaN') >= 0 };
  ['d', 'm', 'l'].forEach(function(pid){
    var chip = chipsP().filter(function(b){ return b.getAttribute('data-period') === pid; })[0];
    if (chip && chip._h && chip._h.click) chip._h.click();
    var h = sh4();
    var sc = scoresOf(h, pid);
    var sorted = true;
    for (var i = 1; i < sc.length; i++) { if (sc[i] > sc[i-1]) { sorted = false; break; } }
    var other = 0;
    ['d','m','l'].forEach(function(k){ if (k !== pid) other += badges4(h)[k]; });
    out.period[pid] = {
      rows: rowsP(h), own: badges4(h)[pid], other: other, why: (h.match(/class="per-why"/g) || []).length,
      on: h.indexOf('per-chip ' + pid + ' on') >= 0, sorted: sorted, first: sc.slice(0, 3),
      scope: h.indexOf('60점↑') >= 0, top: (h.match(/class="pt-per"/g) || []).length,
      minOk: sc.length ? sc[sc.length-1] >= 60 : false,
      bad: h.indexOf('undefined') >= 0 || h.indexOf('NaN') >= 0
    };
    var chip2 = chipsP().filter(function(b){ return b.getAttribute('data-period') === pid; })[0];
    if (chip2 && chip2._h && chip2._h.click) chip2._h.click();
  });
  var allChip = chipsP().filter(function(b){ return b.getAttribute('data-period') === 'ALL'; })[0];
  if (allChip && allChip._h && allChip._h.click) allChip._h.click();
  out.period.back = rowsP(sh4());
  // 데이터에 period_scores 가 없을 때(예전 JSON) 화면이 스스로 추정해 배지를 그리는지
  var bakPS = DATA.stocks.map(function(s){ var v = s.period_scores; delete s.period_scores; return v; });
  if (sTab4 && sTab4._h && sTab4._h.click) sTab4._h.click();
  var he = sh4();
  out.period.fallback = { badges: badges4(he), why: (he.match(/class="per-why"/g) || []).length,
                          bad: he.indexOf('undefined') >= 0 || he.indexOf('NaN') >= 0 };
  DATA.stocks.forEach(function(s, i){ if (bakPS[i]) s.period_scores = bakPS[i]; });
  if (sTab4 && sTab4._h && sTab4._h.click) sTab4._h.click();
} catch (e) { out.errors.push('period: ' + (e && e.stack ? e.stack : e)); }

// ---- 보유종목·실적: 예시 포트폴리오 → 평가·타이밍·실적 렌더 ----
out.pf = {};
try {
  var pfTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTab && pfTab._h && pfTab._h.click) pfTab._h.click();
  var pfHtml = (__els['#portfolioBody'] || {})._html || '';
  out.pf.empty = pfHtml.indexOf('아직 보유종목이 없습니다') >= 0;
  var sampleBtn = (__parsed['[data-pfsample]'] || [])[0];
  if (sampleBtn && sampleBtn._h && sampleBtn._h.click) sampleBtn._h.click();
  pfHtml = (__els['#portfolioBody'] || {})._html || '';
  out.pf.rows = (pfHtml.match(/<tr>/g) || []).length - 1;
  out.pf.saved = localStorage.getItem('si-portfolio');
  out.pf.summary = pfHtml.indexOf('총 매입금액') >= 0;
  out.pf.timing = (pfHtml.match(/pf-timing tone-/g) || []).length;
  out.pf.earnings = pfHtml.indexOf('실적 모니터링') >= 0;
  out.pf.badge = pfHtml.indexOf('sample-badge') >= 0;
  var delBtn = (__parsed['[data-pfdel]'] || [])[0];
  if (delBtn && delBtn._h && delBtn._h.click) delBtn._h.click();
  pfHtml = (__els['#portfolioBody'] || {})._html || '';
  out.pf.afterDelete = (pfHtml.match(/<tr>/g) || []).length - 1;
  var earnBtn = (__parsed['[data-earnchart]'] || [])[0];
  if (earnBtn && earnBtn._h && earnBtn._h.click) {
    out.pf.chartJump = (__els['#chartBody']._html || '').indexOf('pane-label') >= 0;
  }
} catch (e) { out.errors.push('portfolio: ' + (e && e.stack ? e.stack : e)); }

// ---- ETF: 검색 · 보유종목 추가 · 평가/타이밍 · 차트 그룹 · 실적 표기 ----
out.etf = {};
try {
  var pfTab3 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTab3 && pfTab3._h && pfTab3._h.click) pfTab3._h.click();

  // 1) 국내 ETF 검색 → 추천 칩(ETF 배지)
  var qe = __els['#pfQuery'] || (__els['#pfQuery'] = makeEl('#pfQuery'));  // 데이터 실패 모드에서도 견디게
  qe.value = 'KODEX 200';
  if (qe._h && qe._h.input) qe._h.input();
  var chipsK = __parsed['#pfSuggest [data-pfcode]'] || [];
  var cardHtml = (__els['.pf-form-card'] || {})._html || '';
  out.etf.searchKodex = {
    chips: chipsK.map(function(c){ return c.getAttribute('data-pfcode'); }),
    badge: cardHtml.indexOf('etf-badge') >= 0
  };

  // 2) 미국 ETF 검색 → SPY 추천
  var qs = __els['#pfQuery'];
  qs.value = 'SPY';
  if (qs._h && qs._h.input) qs._h.input();
  var chipsS = __parsed['#pfSuggest [data-pfcode]'] || [];
  out.etf.searchSpy = chipsS.map(function(c){ return c.getAttribute('data-pfcode'); });

  // 3) 차트가 수록된 ETF(TIGER 미국S&P500)를 보유종목에 추가
  var qt = __els['#pfQuery'];
  qt.value = 'TIGER 미국S&P500';
  if (qt._h && qt._h.input) qt._h.input();
  var chipT = (__parsed['#pfSuggest [data-pfcode]'] || []).filter(function(c){ return c.getAttribute('data-pfcode') === '360750'; })[0];
  out.etf.debugTiger = { chips: (__parsed['#pfSuggest [data-pfcode]'] || []).map(function(c){ return c.getAttribute('data-pfcode'); }),
                         has360750: !!chipT, hasHandler: !!(chipT && chipT._h && chipT._h.click) };
  if (chipT && chipT._h && chipT._h.click) chipT._h.click();
  out.etf.debugChosen = ((__els['.pf-form-card'] || {})._html || '').match(/id="pfQuery"[^>]*value="([^"]*)"/)
    ? (__els['.pf-form-card']._html || '').match(/id="pfQuery"[^>]*value="([^"]*)"/)[1] : null;
  __els['#pfAvg'] = __els['#pfAvg'] || document.querySelector('#pfAvg');
  __els['#pfQty'] = __els['#pfQty'] || document.querySelector('#pfQty');
  __els['#pfAvg'].value = '23000';
  __els['#pfQty'].value = '50';
  var saveBtn = __els['#pfSave'];
  if (saveBtn && saveBtn._h && saveBtn._h.click) saveBtn._h.click();
  var etfHtml = (__els['#portfolioBody'] || {})._html || '';
  out.etf.added = etfHtml.indexOf('TIGER 미국S&P500') >= 0;
  out.etf.folded = {
    calc: etfHtml.indexOf('계산 기준') >= 0,
    notice: etfHtml.indexOf('투자 자문·권유가 아니며') >= 0,
    noteFold: etfHtml.indexOf('note-fold') >= 0
  };
  out.etf.msg = (etfHtml.match(/class="hint pf-msg">([^<]*)</) || [])[1] || null;
  out.etf.saved = localStorage.getItem('si-portfolio');
  out.etf.badgeRows = (etfHtml.match(/etf-badge/g) || []).length;
  out.etf.noChartNote = etfHtml.indexOf('상세 차트 미수록 ETF') >= 0;
  out.etf.noEarn = etfHtml.indexOf('ETF (실적 해당 없음)') >= 0;
  out.etf.sampleEtfValuation = etfHtml.indexOf('KODEX 200TR') >= 0;
  out.etf.etfTimingCards = (etfHtml.match(/pf-timing tone-/g) || []).length;
  out.etf.htmlHasBad = /\bundefined\b|\bNaN\b/.test(etfHtml);

  // 4) 차트 탭: ETF 그룹 + ETF 기본정보(NAV 등)
  var chTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'chart'; })[0];
  if (chTab && chTab._h && chTab._h.click) chTab._h.click();
  var chHtml = (__els['#chartBody'] || {})._html || '';
  out.etf.chartGroups = {
    kr: chHtml.indexOf('국내 ETF') >= 0,
    us: chHtml.indexOf('미국 ETF') >= 0,
    hasKodex: chHtml.indexOf('value="stock:069500"') >= 0,
    hasSpy: chHtml.indexOf('value="stock:SPY"') >= 0
  };
  var selEtf = __els['#symbolSelect'];
  if (selEtf && selEtf._h && selEtf._h.change) {
    selEtf.value = 'stock:069500';
    try { selEtf._h.change(); } catch(e) { out.errors.push('etf select: ' + e); }
    var eHtml = (__els['#chartBody'] || {})._html || '';
    var pane = eHtml.match(/<div class="pane-label"><span>([^<]*)</);
    out.etf.chart = {
      pane: pane ? pane[1] : null,
      fundamentalEtf: eHtml.indexOf('ETF (기업 실적 없음)') >= 0,
      nav: eHtml.indexOf('NAV') >= 0,
      perf: eHtml.indexOf('402040') < 0
    };
  }
} catch (e) { out.errors.push('etf: ' + (e && e.stack ? e.stack : e)); }

// ---- ⚡ 추세전환감지: 보유종목을 등록한 뒤 '흐름 점검' 칸이 채워지는지 ----
out.reversal.pfAfter = {};
try {
  var rvTab3 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'reversal'; })[0];
  if (rvTab3 && rvTab3._h && rvTab3._h.click) rvTab3._h.click();
  var hb = (__els['#reversalBody'] || {})._html || '';
  var pfList = [];
  try { pfList = JSON.parse(localStorage.getItem('si-portfolio') || '[]'); } catch (e2) { pfList = []; }
  out.reversal.pfAfter = {
    holdings: pfList.length,
    rows: (hb.match(/class="tr-pf-row /g) || []).length,
    states: (hb.match(/class="st">[^<]+</g) || []).map(function(s){ return s.replace(/.*>(.*)</, '$1'); }),
    d5: (hb.match(/class="d5 [^"]*">5일 /g) || []).length,
    guide: (hb.match(/class="tr-pf-checks"/g) || []).length,
    emptyGone: hb.indexOf('보유종목 탭에서 종목을 등록') < 0,
    bad: hb.indexOf('undefined') >= 0 || hb.indexOf('NaN') >= 0
  };
} catch (e) { out.errors.push('reversal pf: ' + (e && e.stack ? e.stack : e)); }

// 스크리너 상호작용: 필터 칩 클릭 → 행 수, 정렬 클릭 → 첫 행
function rowCount(html) { var m = html.match(/<tr[ >]/g) || []; return Math.max(0, m.length - 1); }
function firstName(html) { var m = html.match(/<td class="name-cell"[^>]*>([^<]+)</); return m ? m[1] : null; }
out.inter = {};
var chips = __parsed['[data-tag]'] || [];
if (chips.length) {
  var chip = chips[0];
  var tag = chip.getAttribute('data-tag');
  var summaryCount = function (html) {
    var m = html.match(/class="ss-count">(\d+)</);
    return m ? Number(m[1]) : null;
  };
  var before = rowCount(__els['#screenBody']._html);
  var beforeN = summaryCount(__els['#screenBody']._html);
  try { chip._h.click(); } catch(e) { out.errors.push('chip: ' + e); }
  out.inter.filter = { tag: tag, before: before, after: rowCount(__els['#screenBody']._html),
                       beforeN: beforeN, afterN: summaryCount(__els['#screenBody']._html),
                       on: (__els['#screenBody']._html.match(/class="chip on" data-tag=/g) || []).length };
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
  var nmHtml = (__els['#chartBody'] || {})._html || '';
  var nm2 = nmHtml.match(/<div class="pane-label"><span>([^<]*)</);
  out.inter.selectChange = nm2 ? nm2[1] : null;
  out.inter.stockNews = {
    card: nmHtml.indexOf('최근 핵심 뉴스') >= 0,
    list: nmHtml.indexOf('news-list') >= 0,
    link: /news-list"><li><a href="https?:/.test(nmHtml),
    events: nmHtml.indexOf('주요 일정') >= 0
  };
  // 💡 관점별 핵심 해석 — 관점 칩(📊 추세·🎯 지지·저항·⚡ 매매신호·📈 보조지표)을 누르면
  //    그 관점 지표만 차트에 그리고 차트 위 핵심 해석 2줄·패널이 함께 바뀐다.
  out.chartShape = {};
  try {
    var cb = function () { return (__els['#chartBody'] || {})._html || ''; };
    var onTech = function (h) {
      var res = [], mm, re = /<button type="button" class="chip on" data-tech="([a-zA-Z0-9]+)"/g;
      while ((mm = re.exec(h))) res.push(mm[1]);
      return res;
    };
    var actView = function (h) {
      var vm = h.match(/<button type="button" class="vp-chip on" data-view="([a-z]+)"/);
      return vm ? vm[1] : '';
    };
    var ciTitle = function (h) { return ((h.match(/<b class="ci-title">([^<]*)</) || [])[1]) || ''; };
    var clickView = function (k) {
      var vb = (__parsed['#chartBody [data-view]'] || []).filter(function (b) { return b.getAttribute('data-view') === k; })[0];
      if (vb && vb._h && vb._h.click) vb._h.click();
    };
    clickView('trend');      // 앞선 TD 9·엘더 테스트가 바꿔 둔 관점을 기본('추세')으로 되돌린 뒤 잰다
    var ci1 = ciOf(cb());
    out.chartShape.card = ci1 !== '' && cb().indexOf('관점 핵심 해석') >= 0;
    out.chartShape.lines = ciLines(cb());
    out.chartShape.view = actView(cb());
    out.chartShape.viewChips = (cb().match(/data-view="/g) || []).length;
    out.chartShape.advClosed = cb().indexOf('<details class="chart-adv">') >= 0;
    out.chartShape.techChips = (cb().match(/data-tech="/g) || []).length;
    out.chartShape.techOn = onTech(cb());
    out.chartShape.ma = ci1.indexOf('MA20') >= 0 && ci1.indexOf('MA200') >= 0;
    out.chartShape.panes0 = ['rsiChart', 'macdChart', 'stochChart'].filter(function (id) { return cb().indexOf('id="' + id + '"') >= 0; }).length;
    out.chartShape.notes0 = (cb().indexOf('td9-cnote') >= 0) || (cb().indexOf('elder-cnote') >= 0);
    out.chartShape.bad = /\bundefined\b|\bNaN\b/.test(ci1);
    var sel3 = __els['#symbolSelect'];
    if (sel3 && sel3._h && sel3._h.change) {
      sel3.value = 'stock:005930';
      sel3._h.change();
      var ci2 = ciOf(cb());
      out.chartShape.switch = { symbol: 'stock:005930', changed: ci2 !== '' && ci2 !== ci1, lines: ciLines(cb()) };
      sel3.value = 'stock:NVDA';
      sel3._h.change();
    }
    // 관점 전환 — 차트 지표(칩)·보조 패널·화살표 메모·핵심 해석이 관점대로 바뀐다
    out.chartShape.views = {};
    ['level', 'signal', 'osc', 'trend'].forEach(function (vk) {
      clickView(vk);
      var h = cb(), ci = ciOf(h);
      out.chartShape.views[vk] = {
        view: actView(h), lines: ciLines(h), on: onTech(h),
        panes: ['rsiChart', 'macdChart', 'stochChart'].filter(function (id) { return h.indexOf('id="' + id + '"') >= 0; }).join(','),
        td9: h.indexOf('td9-cnote') >= 0, elder: h.indexOf('elder-cnote') >= 0,
        title: ciTitle(h),
        text: ci.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').slice(0, 320),
        bad: /\bundefined\b|\bNaN\b/.test(ci)
      };
    });
    // ⚙️ 세부 지표 직접 선택 — 추세(이동평균선)에 MACD를 직접 켜면 관점 밖 조합 = '직접 선택', 끄면 관점 복귀
    var macdChip = function () {
      return (__parsed['#chartBody [data-tech]'] || []).filter(function (b) { return b.getAttribute('data-tech') === 'macd'; })[0];
    };
    var mt = macdChip();
    if (mt && mt._h && mt._h.click) mt._h.click();
    out.chartShape.custom = { view: actView(cb()), customChip: cb().indexOf('vp-custom') >= 0, on: onTech(cb()),
                              title: ciTitle(cb()), bad: /\bundefined\b|\bNaN\b/.test(cb()) };
    var mt2 = macdChip();
    if (mt2 && mt2._h && mt2._h.click) mt2._h.click();
    out.chartShape.customBack = { view: actView(cb()), on: onTech(cb()) };
  } catch (e) { out.errors.push('chart views: ' + (e && e.stack ? e.stack : e)); }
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
  out.company.dartPanel = {
    collapsed: /<details class="card dart-panel" id="dartPanel">/.test(out.company.byName),
    title: out.company.byName.indexOf('실시간 DART 공시 연동 설정') >= 0,
    guide: out.company.byName.indexOf('1분 만에 무료 인증키 발급받는 법') >= 0,
    steps: out.company.byName.indexOf('1단계') >= 0 && out.company.byName.indexOf('3단계') >= 0,
    cors: out.company.byName.indexOf('CORS') >= 0,
    news: out.company.byName.indexOf('최근 핵심 뉴스') >= 0
  };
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

// ---- 관심종목 · 조건 프리셋 · 전 상장사 검색 · DART 패널 ----
function fresh(sel, name) { return parseEls(sel, (__els[name] || {})._html || ''); }
out.newfeat = {};

// 1) 조건 프리셋 클릭 → 행 수 변화 · 활성 표시
var pbtn = fresh('[data-preset]', '#screenBody');
if (pbtn.length) {
  var pBefore = rowCount(__els['#screenBody']._html);
  try { pbtn[0]._h.click(); } catch(e) { out.errors.push('preset: ' + e); }
  var pAfter = rowCount(__els['#screenBody']._html);
  out.newfeat.preset = { id: pbtn[0].getAttribute('data-preset'), before: pBefore, after: pAfter,
                         on: (__els['#screenBody']._html.match(/class="preset on"/g) || []).length };
  var rbtn = fresh('[data-reset]', '#screenBody');
  if (rbtn.length) { try { rbtn[0]._h.click(); } catch(e) { out.errors.push('reset: ' + e); } }
  out.newfeat.reset = { rows: rowCount(__els['#screenBody']._html),
                        on: (__els['#screenBody']._html.match(/class="preset on"/g) || []).length };
}

// 2) ★ 관심종목 토글 → 저장 · 필터
var sbtn = fresh('[data-fav]', '#screenBody');
if (sbtn.length) {
  var fcode = sbtn[0].getAttribute('data-fav');
  try { sbtn[0]._h.click(); } catch(e) { out.errors.push('fav: ' + e); }
  out.newfeat.fav = { code: fcode, stored: localStorage.getItem('si-favs'),
                      onCount: (__els['#screenBody']._html.match(/class="star on"/g) || []).length };
  var fbtn = fresh('[data-favonly]', '#screenBody');
  if (fbtn.length) {
    try { fbtn[0]._h.click(); } catch(e) { out.errors.push('favonly: ' + e); }
    out.newfeat.favOnly = { rows: rowCount(__els['#screenBody']._html),
                            on: (__els['#screenBody']._html.match(/fav-chip on/g) || []).length };
    var fbtn2 = fresh('[data-favonly]', '#screenBody');
    if (fbtn2.length) { try { fbtn2[0]._h.click(); } catch(e) {} }
  }
  // 차트 탭 상단 ★ 버튼도 같은 저장소를 쓰는지
  try {
    var st = (__parsed['[data-target]'] || []).filter(function(x){ return x.getAttribute('data-target').indexOf('stock:') === 0; })[0];
    if (st) st._h.click();
    out.newfeat.chartStar = ((__els['#chartBody']._html || '').match(/class="star[^"]*" data-fav=/g) || []).length;
    var cf = fresh('#chartBody [data-chartfav]', '#chartBody');
    if (cf.length) {
      try { cf[0]._h.click(); } catch(e) { out.errors.push('chartfav: ' + e); }
      var chh = __els['#chartBody']._html || '';
      out.newfeat.chartFav = { on: chh.indexOf('fav-chip on') >= 0,
                               optgroup: chh.indexOf('· 관심종목') >= 0 };
      var cf2 = fresh('#chartBody [data-chartfav]', '#chartBody');
      if (cf2.length) { try { cf2[0]._h.click(); } catch(e) {} }
    }
  } catch(e) { out.errors.push('chart star: ' + e); }
}

// 3) 전 상장사 검색 → 기본 정보 카드
out.newfeat.krx = {};
try {
  var reports = (DATA2 && DATA2.reports) ? DATA2.reports : [];
  var have = {};
  reports.forEach(function(c){ have[String(c.code)] = 1; });
  var items = (DATA3 && DATA3.items) ? DATA3.items : [];
  var cand = null;
  for (var i = 0; i < items.length; i++) { if (!have[String(items[i].code)]) { cand = items[i]; break; } }
  if (cand) {
    var qel = __els['#companyQuery'];
    var bel = __els['#companySearchBtn'];
    if (qel) qel.value = cand.name;
    if (bel && bel._h && bel._h.click) bel._h.click();
    var chtml = (__els['#companyBody'] || {})._html || '';
    out.newfeat.krx = { name: cand.name, code: cand.code,
                        hasBasic: chtml.indexOf('기본 기업 정보') >= 0,
                        hasNaver: chtml.indexOf('finance.naver.com/item/main.naver?code=' + cand.code) >= 0,
                        hasDart: chtml.indexOf('dart.fss.or.kr') >= 0, len: chtml.length,
                        dartOpenBtn: chtml.indexOf('data-dartopen') >= 0 };
    // 미수록 종목의 「인증키 입력 열기」 → DART 설정 펼침
    var dop = (parseEls('[data-dartopen]', chtml) || [])[0];
    if (dop && dop._h && dop._h.click) dop._h.click();
    var chtml2 = (__els['#companyBody'] || {})._html || '';
    out.newfeat.krx.dartOpen = /<details class="card dart-panel" id="dartPanel" open>/.test(chtml2);
  }
} catch (e) { out.errors.push('krx search: ' + (e && e.stack ? e.stack : e)); }

// 4) DART 키 저장 → 상태 표시
out.newfeat.dart = {};
try {
  var dk = __els['#dartKey'];
  if (dk) dk.value = '0123456789abcdef0123456789abcdef01234567';
  var ds = __els['#dartSave'];
  if (ds && ds._h && ds._h.click) ds._h.click();
  var dhtml = (__els['#companyBody'] || {})._html || '';
  out.newfeat.dart = { stored: localStorage.getItem('si-dart-key') ? 'yes' : 'no',
                       panel: dhtml.indexOf('실시간 DART 공시 연동 설정') >= 0,
                       saved: dhtml.indexOf('DART 연동됨') >= 0,
                       guide: dhtml.indexOf('1분 만에 무료 인증키 발급받는 법') >= 0,
                       statusPill: (dhtml.match(/id="dartStatus"/g) || []).length };
} catch (e) { out.errors.push('dart: ' + (e && e.stack ? e.stack : e)); }

// 5) 유동성 국내 카드 · 6) 마지막 봉 OHLC 정합성
var lhtml = __els['#liquidityBody']._html || '';
out.newfeat.krLiq = { deposit: lhtml.indexOf('고객예탁금') >= 0, credit: lhtml.indexOf('신용거래융자') >= 0,
                      m2: lhtml.indexOf('M2 통화량') >= 0, ratio: lhtml.indexOf('신용잔고 / 예탁금') >= 0,
                      chart: lhtml.indexOf('krLiqChart') >= 0 };
out.newfeat.candles = {};
(DATA.indices || []).forEach(function(ix){
  var c = ix.candles || {};
  if (!c.time || !c.time.length) { out.newfeat.candles[ix.key] = 'no-candles'; return; }
  var j = c.time.length - 1;
  var o = c.open[j], h = c.high[j], l = c.low[j], cl = c.close[j];
  out.newfeat.candles[ix.key] = (h >= o && h >= cl && l <= o && l <= cl && h > l) ? 'ok' : 'flat';
});

// ---- 미국 종목 기업분석(SEC 공시·목표주가·실적) · 실적 보드 ----
out.us = {};
try {
  // 재무제표 표의 기간 열(왼쪽→오른쪽) — 최신순 검증용
  function finCols(html) {
    var res = [], re = /<table class="fin-table">([\s\S]*?)<\/table>/g, m;
    while ((m = re.exec(String(html || '')))) {
      var ths = (m[1].match(/<th>[^<]*<\/th>/g) || []).map(function(t){ return t.replace(/<[^>]+>/g, ''); });
      res.push(ths.slice(1));   // 첫 열 '구분' 제외
    }
    return res;
  }
  function runCompanySearch(v) {
    var q = __els['#companyQuery'], b = __els['#companySearchBtn'];
    if (q) q.value = v;
    if (b && b._h && b._h.click) b._h.click();
    return (__els['#companyBody'] || {})._html || '';
  }
  var nv = runCompanySearch('NVDA');
  out.us.nvda = {
    len: nv.length,
    summary: nv.indexOf('한눈에 보는 기업분석 요약') >= 0,
    consensus: nv.indexOf('월가 애널리스트 컨센서스') >= 0,
    fin: nv.indexOf('연간·분기 실적') >= 0,
    sec: nv.indexOf('SEC EDGAR 공식 공시') >= 0,
    secLink: nv.indexOf('sec.gov/Archives/edgar') >= 0,
    points: nv.indexOf('투자 포인트') >= 0 && nv.indexOf('리스크') >= 0,
    target: nv.indexOf('평균 목표주가') >= 0,
    upside: nv.indexOf('상승여력') >= 0,
    usd: nv.indexOf('$') >= 0,
    news: nv.indexOf('최근 핵심 뉴스') >= 0 && nv.indexOf('news-list') >= 0,
    events: nv.indexOf('주요 일정') >= 0,
    bad: nv.indexOf('undefined') >= 0 || nv.indexOf('NaN') >= 0
  };
  var alias = runCompanySearch('엔비디아');
  out.us.alias = { nvda: alias.indexOf('NVIDIA') >= 0, summary: alias.indexOf('한눈에 보는 기업분석 요약') >= 0 };
  var tsla = runCompanySearch('테슬라');
  out.us.tsla = { name: tsla.indexOf('Tesla') >= 0, sec: tsla.indexOf('SEC EDGAR 공식 공시') >= 0 };
  out.finCols = { us: finCols(nv) };
  out.finCols.kr = finCols((out.company || {}).byName || '');
  var alphabet = runCompanySearch('알파벳A');
  out.us.alphabet = { googl: alphabet.indexOf('Alphabet') >= 0, report: alphabet.indexOf('기업 개요') >= 0 };
  var spacex = runCompanySearch('스페이스X');
  out.us.spacex = { name: spacex.indexOf('SpaceX') >= 0, news: spacex.indexOf('최근 핵심 뉴스') >= 0,
                    sec: spacex.indexOf('SEC EDGAR 공식 공시') >= 0,
                    bad: spacex.indexOf('undefined') >= 0 || spacex.indexOf('NaN') >= 0 };
  var unknown = runCompanySearch('BRK-B');
  out.us.unknown = { miss: unknown.indexOf('찾지 못했습니다') >= 0,
                     yahoo: unknown.indexOf('finance.yahoo.com/quote/BRK-B') >= 0 };
  var qi = __els['#companyQuery'];
  if (qi && qi._h && qi._h.input) { qi.value = '엔비'; qi._h.input(); }
  var sug = (__els['#companySuggest'] || {})._html || '';
  out.us.suggest = { hasNvda: sug.indexOf('data-suggest="NVDA"') >= 0, html: sug.slice(0, 160) };
} catch (e) { out.errors.push('us company: ' + (e && e.stack ? e.stack : e)); }

// 실적 모니터링 보드에 미국 종목(★NVDA)을 넣어 SEC 재무·목표주가가 보이는지 확인
try {
  var pfTab4 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTab4 && pfTab4._h && pfTab4._h.click) pfTab4._h.click();
  var star = parseEls('[data-fav]', __els['#screenBody']._html).filter(function (b) {
    return b.getAttribute('data-fav') === 'NVDA';
  })[0];
  if (star && star._h && star._h.click) star._h.click();
  if (pfTab4 && pfTab4._h && pfTab4._h.click) pfTab4._h.click();
  var ph = (__els['#portfolioBody'] || {})._html || '';
  var rowMatch = ph.match(/<tr><td class="name-cell" data-earn="NVDA"[\s\S]*?<\/tr>/);
  var row = rowMatch ? rowMatch[0] : '';
  out.us.board = {
    row: !!row, usd: row.indexOf('USD') >= 0, dollar: row.indexOf('$') >= 0,
    noEok: row.indexOf('억') < 0, targetCell: row.indexOf('$') >= 0,
    snippet: row.slice(0, 420)
  };
  var back = star && parseEls('[data-fav]', __els['#screenBody']._html).filter(function (b) {
    return b.getAttribute('data-fav') === 'NVDA';
  })[0];
  if (back && back._h && back._h.click) back._h.click();
} catch (e) { out.errors.push('us board: ' + (e && e.stack ? e.stack : e)); }

// 종목 발굴 '목표가 여력 15%+' 필터에 미국 종목이 포함되는지
try {
  var scTab = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (scTab && scTab._h && scTab._h.click) scTab._h.click();
  var usSeg = parseEls('[data-asset]', __els['#screenBody']._html).filter(function (c) {
    return c.getAttribute('data-asset') === 'US';
  })[0];
  if (usSeg && usSeg._h && usSeg._h.click) usSeg._h.click();
  var upChip = parseEls('[data-tag]', __els['#screenBody']._html).filter(function (c) {
    return c.getAttribute('data-tag') === 'upside';
  })[0];
  if (upChip && upChip._h && upChip._h.click) upChip._h.click();
  var sh = __els['#screenBody']._html || '';
  out.us.screen = {
    on: sh.indexOf('class="chip on" data-tag="upside"') >= 0,
    rows: (sh.match(/<tr[ >]/g) || []).length,
    hasNVDA: sh.indexOf('NVDA') >= 0,
    usNames: ['NVDA', 'AVGO', 'GOOGL', 'META', 'AMD', 'TSM', 'MU', 'NFLX'].filter(function (n) { return sh.indexOf(n) >= 0; })
  };
  var upChip2 = parseEls('[data-tag]', sh).filter(function (c) {
    return c.getAttribute('data-tag') === 'upside';
  })[0];
  if (upChip2 && upChip2._h && upChip2._h.click) upChip2._h.click();
  // 다음 검사를 위해 '전체' 시장으로 되돌린다
  var allSeg = parseEls('[data-asset]', __els['#screenBody']._html || '').filter(function (c) {
    return c.getAttribute('data-asset') === 'ALL';
  })[0];
  if (allSeg && allSeg._h && allSeg._h.click) allSeg._h.click();
} catch (e) { out.errors.push('us screen: ' + (e && e.stack ? e.stack : e)); }

// ---- 투자 우선순위(1~N위 정렬 · TOP 3 카드 · 순위 열) ----
function screenRows(html) {
  var rows = [], m, re = /<tr(?: class="[^"]*")?[^>]*>([\s\S]*?)<\/tr>/g;
  while ((m = re.exec(html))) {
    var body = m[1];
    var rankHtml = (body.match(/<td class="rank-cell">([\s\S]*?)<\/td>/) || [])[1] || '';
    var nm = body.match(/<td class="name-cell" data-target="stock:([^"]+)">([^<]+)/);
    var km = body.match(/<td><span class="tri (buy|neutral|sell)/);
    var mk2 = body.match(/class="mkt-badge ([a-z]+)"/);
    var bm = rankHtml.match(/rank-badge r(\d)/);
    var sm = rankHtml.match(/투자 우선순위 ([\d.]+)점/);
    var mk = m[0].match(/data-mkt="([A-Z]+)"/);
    if (!nm) continue;   // 표 머리글 줄은 건너뛴다
    if (nm) {
      rows.push({
      rank: rankHtml.replace(/<[^>]+>/g, '').trim(), badge: bm ? Number(bm[1]) : null,
      score: sm ? Number(sm[1]) : null, mkt: mk ? mk[1] : null,
      code: nm ? nm[1] : null, name: nm ? nm[2].trim() : null, kind: km ? km[1] : null
    });
    }
  }
  return rows;
}
function screenTop(html) {
  var cards = [], m, re = /<article class="pt-card r(\d)">([\s\S]*?)<\/article>/g;
  while ((m = re.exec(html))) {
    var body = m[2];
    var nm = body.match(/<div class="pt-name" data-target="stock:([^"]+)"[^>]*>([^<]+)/);
    var sc = body.match(/<span class="pt-score"[^>]*>([\d.,]+)<i>/);
    var bd = body.match(/<span class="pt-badge">([^<]+)</);
    var why = body.match(/<p class="pt-why">([^<]*)</);
    var km = body.match(/<span class="pt-sig"><span class="tri (buy|neutral|sell)/);
    cards.push({
      pos: Number(m[1]), badge: bd ? bd[1].trim() : null,
      code: nm ? nm[1] : null, name: nm ? nm[2].trim() : null,
      score: sc ? Number(sc[1]) : null, kind: km ? km[1] : null,
      why: why ? why[1] : '',
      chart: /data-target="stock:[^"]+">차트</.test(body),
      company: /data-company-link="[^"]+">기업분석</.test(body)
    });
  }
  return cards;
}
// 시장별 TOP 3 블록(<section class="priority-top" data-mkt="KR"> …)
function screenBlocks(html) {
  var blocks = [], m, re = /<section class="priority-top" data-mkt="([A-Z]+)">([\s\S]*?)<\/section>/g;
  while ((m = re.exec(html))) blocks.push({ mkt: m[1], cards: screenTop(m[2]) });
  return blocks;
}
// 각 블록의 카드가 그 시장 행의 1~N위와 같은지
function blockMatchesRows(html) {
  var blocks = screenBlocks(html), rows = screenRows(html);
  var ok = blocks.length > 0;
  blocks.forEach(function (b) {
    var mine = rows.filter(function (x) { return x.mkt === b.mkt; }).slice(0, b.cards.length);
    if (!mine.length) return;                  // 그 시장 행이 화면 범위에 없으면 비교하지 않는다
    var want = b.cards.slice(0, mine.length).map(function (c) { return c.code; });
    if (mine.map(function (x) { return x.code; }).join() !== want.join()) ok = false;
  });
  return ok;
}
out.priority = {};
try {
  var scTab2 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (scTab2 && scTab2._h && scTab2._h.click) scTab2._h.click();
  // 표는 상위 50행부터 보여 준다 — 검사에서는 '더 보기'를 눌러 전 종목을 펼친 뒤 순위·TOP3를 본다.
  for (var mi = 0; mi < 8; mi++) {
    var mBtn = parseEls('[data-screenmore]', __els['#screenBody']._html || '')[0];
    if (!mBtn || !mBtn._h || !mBtn._h.click) break;
    mBtn._h.click();
  }
  // 기본 상태: 정렬 = 투자 우선순위 순
  var h0 = (__els['#screenBody'] || {})._html || '';
  var sel0 = __els['#sortSelect'];
  var opt0 = (h0.match(/<select id="sortSelect"[^>]*><option value="([^"]+)"[^>]*selected/) || [])[1] ||
             (h0.match(/<option value="([^"]+)" selected>/) || [])[1] || null;
  var r0 = screenRows(h0);
  out.priority.default = {
    sortKey: sel0 ? sel0.value : null,
    selectedOption: opt0,
    firstOption: (h0.match(/<select id="sortSelect"[^>]*><option value="([^"]+)"/) || [])[1] || null,
    firstRow: r0.slice(0, 3).map(function (x) { return x.rank + ':' + x.name + ':' + x.kind; }),
    sequential: r0.every(function (x, i) { return x.rank === String(i + 1); }),
    badges: r0.slice(0, 4).map(function (x) { return x.badge; }),
    ranks: r0.map(function (x) { return x.rank; }),
    sellRanks: r0.filter(function (x) { return x.kind === 'sell'; }).map(function (x) { return Number(x.rank); }),
    style: h0.indexOf('종합 참고 순위') >= 0,
    note: h0.indexOf('차트·타이밍 27%') >= 0 && h0.indexOf('C7 시장·상대강도 11%') >= 0,
    all: r0.map(function (x) { return x.rank + '.' + x.name + ':' + x.kind + ':' + x.score; }),
    top: screenTop(h0),
    topMatches: blockMatchesRows(h0),
    blocks: screenBlocks(h0).map(function (b) { return { mkt: b.mkt, n: b.cards.length, codes: b.cards.map(function (c) { return c.code; }) }; }),
    top3Head: h0.indexOf('오늘의 투자 우선순위 TOP 3') >= 0 ||
      (h0.indexOf('한국 주식 TOP 3') >= 0 && h0.indexOf('미국 주식 TOP 3') >= 0)
  };

  // 다른 열로 정렬해도 순위 열은 우선순위 순위 그대로
  var thsP = parseEls('th[data-sort]', h0);
  var thP = thsP.filter(function (x) { return x.getAttribute('data-sort') === 'change_pct'; })[0];
  if (thP && thP._h && thP._h.click) thP._h.click();
  var h1 = __els['#screenBody']._html || '';
  var r1 = screenRows(h1);
  out.priority.sortedByChange = {
    order: r1.slice(0, 3).map(function (x) { return x.rank + ':' + x.name; }),
    rankSet: r1.map(function (x) { return x.rank; }).sort(function (a, b) { return a - b; }).join(',').slice(0, 24),
    sameSet: r1.length === r0.length &&
      (function () {
        var a = r1.map(function (x) { return x.rank; });
        var b = a.slice().sort();
        if (a.slice().sort().join() === r0.map(function (x) { return x.rank; }).sort().join()) return true;
        // 표를 끝까지 펼치지 못한 경우: 행 수가 같고 순위가 서로 겹치지 않으면 정상
        return b.every(function (v, i) { return i === 0 || v !== b[i - 1]; });
      })(),
    topUnchanged: JSON.stringify(screenTop(h1).map(function (c) { return c.code; })) ===
      JSON.stringify(screenTop(h0).map(function (c) { return c.code; }))
  };
  // 기본(우선순위) 정렬로 되돌리기
  var thPr = parseEls('th[data-sort]', h1).filter(function (x) { return x.getAttribute('data-sort') === 'priority'; })[0];
  if (thPr && thPr._h && thPr._h.click) thPr._h.click();
  out.priority.backToPriority = screenRows(__els['#screenBody']._html || '').slice(0, 1).map(function (x) { return x.rank + ':' + x.name; });

  // 프리셋 적용 → 필터된 목록 기준으로 순위·TOP 3 재계산
  var pb = parseEls('[data-preset]', __els['#screenBody']._html).filter(function (b) {
    return b.getAttribute('data-preset') === 'value-bounce';
  })[0];
  if (pb && pb._h && pb._h.click) pb._h.click();
  var h2 = __els['#screenBody']._html || '';
  var r2 = screenRows(h2);
  var t2 = screenTop(h2);
  out.priority.preset = {
    rows: r2.length,
    sequential: r2.every(function (x, i) { return x.rank === String(i + 1); }),
    first: r2.map(function (x) { return x.rank + ':' + x.name + ':' + x.kind + ':' + x.score; }),
    top: t2.map(function (c) { return c.pos + ':' + c.name + ':' + c.score; }),
    topInRows: t2.every(function (c) { return r2.some(function (x) { return x.code === c.code; }); }),
    topMatchesRows: blockMatchesRows(h2)
  };
  var rb = parseEls('[data-reset]', h2)[0];
  if (rb && rb._h && rb._h.click) rb._h.click();

  // 매도 신호만 남긴 필터 → 매도 종목이 상위에 오지 않음을 알리는 문구
  var sellChip = parseEls('[data-timing]', __els['#screenBody']._html).filter(function (b) {
    return b.getAttribute('data-timing') === 'sell';
  })[0];
  if (sellChip && sellChip._h && sellChip._h.click) sellChip._h.click();
  var h3 = __els['#screenBody']._html || '';
  var r3 = screenRows(h3);
  out.priority.sellOnly = {
    rows: r3.length,
    allSell: r3.length > 0 && r3.every(function (x) { return x.kind === 'sell'; }),
    warn: h3.indexOf('매도 신호 종목만 있어요') >= 0,
    top: screenTop(h3).map(function (c) { return c.pos + ':' + c.name; })
  };
  var allChip = parseEls('[data-timing]', h3).filter(function (b) {
    return b.getAttribute('data-timing') === 'ALL';
  })[0];
  if (allChip && allChip._h && allChip._h.click) allChip._h.click();
} catch (e) { out.errors.push('priority: ' + (e && e.stack ? e.stack : e)); }

// ---- 시장 분리(한국 주식 / 미국 주식 / ETF / 전체) ----
out.markets = {};
try {
  function clickAsset(id) {
    var b = parseEls('[data-asset]', __els['#screenBody']._html).filter(function (x) {
      return x.getAttribute('data-asset') === id;
    })[0];
    if (b && b._h && b._h.click) b._h.click();
    return __els['#screenBody']._html || '';
  }
  function segCounts(html) {
    var o = {}, re = /<button class="mkt-seg-btn[^"]*"[^>]*data-asset="([A-Z]+)"[^>]*>[\s\S]*?<small>(\d+)종목<\/small>/g, m;
    while ((m = re.exec(html))) o[m[1]] = Number(m[2]);
    return o;
  }
  function segActive(html, id) {
    return new RegExp('class="mkt-seg-btn on"[^>]*data-asset="' + id + '"').test(html);
  }
  function viewOf(id) {
    var html = clickAsset(id);
    var rows = screenRows(html), blocks = screenBlocks(html);
    var mkts = {};
    rows.forEach(function (x) { mkts[x.mkt] = (mkts[x.mkt] || 0) + 1; });
    return {
      active: segActive(html, id),
      blocks: blocks.map(function (b) { return b.mkt; }),
      cards: blocks.length ? blocks[0].cards.length : 0,
      rows: rows.length, mkts: mkts,
      sequential: rows.every(function (x, i) { return x.rank === String(i + 1); }),
      topMatches: blockMatchesRows(html),
      badges: (html.match(/class="mkt-badge /g) || []).length,
      title: (html.match(/<div class="pt-head"><b>([^<]+)</) || [])[1] || '',
      segActiveLabel: (html.match(/class="mkt-seg-btn on"[\s\S]*?<b>([^<]+)<\/b>/) || [])[1] || '',
      hasEtfInTable: /class="mkt-badge etf"/.test(html)
    };
  }

  var hAll = clickAsset('ALL');
  for (var mi2 = 0; mi2 < 8; mi2++) {
    var mBtn2 = parseEls('[data-screenmore]', __els['#screenBody']._html || '')[0];
    if (!mBtn2 || !mBtn2._h || !mBtn2._h.click) break;
    mBtn2._h.click();
  }
  hAll = __els['#screenBody']._html || '';
  var rAll = screenRows(hAll);
  var bAll = screenBlocks(hAll);
  out.markets.ALL = {
    seg: segCounts(hAll),
    active: segActive(hAll, 'ALL'),
    blocks: bAll.map(function (b) { return b.mkt; }),
    cards: bAll.map(function (b) { return b.cards.length; }),
    rows: rAll.length,
    krRows: rAll.filter(function (x) { return x.mkt === 'KR'; }).length,
    usRows: rAll.filter(function (x) { return x.mkt === 'US'; }).length,
    etfRows: rAll.filter(function (x) { return x.mkt === 'ETF'; }).length,
    sequential: rAll.every(function (x, i) { return x.rank === String(i + 1); }),
    topMatches: blockMatchesRows(hAll),
    badges: (hAll.match(/class="mkt-badge /g) || []).length,
    headKr: hAll.indexOf('한국 주식 TOP 3') >= 0,
    headUs: hAll.indexOf('미국 주식 TOP 3') >= 0,
    segBar: hAll.indexOf('class="mkt-seg"') >= 0
  };
  out.markets.KR = viewOf('KR');
  out.markets.US = viewOf('US');
  out.markets.ETF = viewOf('ETF');
  out.markets.backToAll = (function () {
    var html = clickAsset('ALL');
    return { active: segActive(html, 'ALL'), blocks: screenBlocks(html).map(function (b) { return b.mkt; }) };
  })();
} catch (e) { out.errors.push('markets: ' + (e && e.stack ? e.stack : e)); }

// ---- 포트폴리오 건강검진·리밸런싱·타이밍 알림 ----
out.health = {};
try {
  var pfT1 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfT1 && pfT1._h && pfT1._h.click) pfT1._h.click();
  var hh = (__els['#portfolioBody'] || {})._html || '';
  out.health.banner = hh.indexOf('오늘의 타이밍 알림') >= 0;
  out.health.chips = (hh.match(/alert-chip/g) || []).length;
  out.health.items = (hh.match(/alert-item tone-/g) || []).length;
  // 2026-12-16 개편: 클릭 필터 칩(전체·매도·손절·매수 자리·신호 전환)·종목당 1행·상위 5건+더보기
  out.health.filterKeys = (hh.match(/data-alert-filter="[a-z]+"/g) || []).map(function (x) { return x.split('"')[1]; });
  out.health.filterLabels = (hh.match(/<button[^>]*class="alert-chip[^"]*"[^>]*>[\s\S]*?<\/button>/g) || [])
    .map(function (x) { return x.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim(); });
  out.health.alertCodes = (hh.split('class="alert-list"')[1] || '').split('</ul>')[0]
    .split('data-pfchart="').slice(1).map(function (x) { return x.split('"')[0]; });
  out.health.alertRows = (hh.split('class="alert-list"')[1] || '').split('</ul>')[0]
    .split('<li class="alert-item ').slice(1).map(function (x) {
      return { cls: x.split('"')[0],
               badge: (x.match(/class="badge al-badge">([^<]*)</) || [])[1] || '',
               name: (x.match(/class="alert-name">([^<]*)</) || [])[1] || '',
               brief: (x.match(/class="ab-main">([^<]*)</) || [])[1] || '',
               tag: (x.match(/class="alert-tag">([^<]*)</) || [])[1] || '' };
    });
  out.health.chipOn = (hh.match(/alert-chip tone-[a-z]+ on[ "]/g) || []).length;
  out.health.section = hh.indexOf('포트폴리오 비중·리스크 건강검진') >= 0;
  out.health.diag = /pf-diag (ok|warn)/.test(hh);
  out.health.mixRows = (hh.match(/class="mix-row"/g) || []).length;
  out.health.currency = hh.indexOf('통화 비중') >= 0 && (hh.indexOf('원화(KRW)') >= 0 || hh.indexOf('달러(USD)') >= 0);
  out.health.sector = hh.indexOf('업종·자산군 비중') >= 0;
  out.health.rebalance = hh.indexOf('리밸런싱 계산기') >= 0;
  out.health.targets = (hh.match(/data-pftarget=/g) || []).length;
  out.health.orders = (hh.match(/class="num rb-order/g) || []).length;
  out.health.bad = /—%|undefined|NaN/.test(hh);
  // 균등 비중 맞추기
  var eqBtn = (parseEls('[data-pfequal]', hh) || [])[0];
  if (eqBtn && eqBtn._h && eqBtn._h.click) eqBtn._h.click();
  var hh2 = (__els['#portfolioBody'] || {})._html || '';
  var targets2 = [];
  var re2 = /data-pftarget="([^"]+)"[^>]*value="([^"]+)"/g, m2;
  while ((m2 = re2.exec(hh2))) targets2.push(Number(m2[2]));
  out.health.equal = {
    stored: localStorage.getItem('si-pf-targets'),
    sum: Math.round(targets2.reduce(function(a, b){ return a + b; }, 0) * 10) / 10,
    count: targets2.length
  };
  // 목표 비중 직접 입력 → 재계산·합계 안내
  var tInp = (parseEls('[data-pftarget]', hh2) || [])[0];
  if (tInp && tInp._h && tInp._h.change) { tInp.value = '55'; tInp._h.change(); }
  var hh3 = (__els['#portfolioBody'] || {})._html || '';
  out.health.edit = { sumWarn: hh3.indexOf('목표 비중 합계가') >= 0,
                      has55: /data-pftarget="[^"]+"[^>]*value="55/.test(hh3) };
  // 현재 비중으로 되돌리기
  var rsBtn = (parseEls('[data-pfreset]', hh3) || [])[0];
  if (rsBtn && rsBtn._h && rsBtn._h.click) rsBtn._h.click();
  out.health.reset = { stored: localStorage.getItem('si-pf-targets') };
  // 보유·관심종목 목록 복사
  var hhR = (__els['#portfolioBody'] || {})._html || '';
  var cp = (parseEls('[data-pfcopy]', hhR) || [])[0];
  if (cp && cp._h && cp._h.click) cp._h.click();
  var hh4 = (__els['#portfolioBody'] || {})._html || '';
  var copySrc = (hh4.match(/id="pfCopySrc"[^>]*>([\s\S]*?)<\/textarea>/) || [])[1] || '';
  out.health.copy = { len: copySrc.length, hasHolding: copySrc.indexOf('평단') >= 0,
                      hasTarget: copySrc.indexOf('목표 +') >= 0, msg: hh4.indexOf('복사') >= 0 };
  // ---- 🔔 타이밍 알림 개편(2026-12-16): 클릭 필터 · 종목당 1행 · 상위 5건 + 더보기 ----
  var alertSeg = function (h) { return (h.split('class="alert-list"')[1] || '').split('</ul>')[0]; };
  var alertRowsOf = function (h) {
    return alertSeg(h).split('<li class="alert-item ').slice(1).map(function (x) {
      return { cat: (x.match(/cat-([a-z]+)/) || [])[1] || '',
               badge: (x.match(/class="badge al-badge">([^<]*)</) || [])[1] || '',
               name: (x.match(/class="alert-name">([^<]*)</) || [])[1] || '',
               brief: (x.match(/class="ab-main">([^<]*)</) || [])[1] || '',
               tag: (x.match(/class="alert-tag">([^<]*)</) || [])[1] || '',
               code: (x.match(/data-pfchart="([^"]+)"/) || [])[1] || '' };
    });
  };
  var alertMoreTxt = function (h) { return (h.match(/data-alert-more="1"[^>]*>([^<]*)</) || [])[1] || ''; };
  var fClick = function (key) {
    var cur = (__els['#portfolioBody'] || {})._html || '';
    var btn = (parseEls('[data-alert-filter]', cur) || []).filter(function (b) {
      return b.getAttribute('data-alert-filter') === key;
    })[0];
    if (btn && btn._h && btn._h.click) btn._h.click();
    var h = (__els['#portfolioBody'] || {})._html || '';
    return { on: new RegExp('alert-chip tone-' + key + ' on[ "]').test(h),
             rows: alertRowsOf(h), more: h.indexOf('data-alert-more="1"') >= 0,
             moreTxt: alertMoreTxt(h) };
  };
  var fS = fClick('sell'), fB = fClick('buy'), fF = fClick('flip'), fA = fClick('all');
  out.health.filters = { sell: fS, buy: fB, flip: fF, all: fA };
  // 신호 전환 종목을 ★관심으로 담아 6건 이상 → 더보기 토글 확인
  var scTabF = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'screener'; })[0];
  if (scTabF && scTabF._h && scTabF._h.click) scTabF._h.click();
  ['000660', '373220', '402340', '009150', '207940', '005380', '032830'].forEach(function (cd) {
    var sb = (parseEls('[data-fav]', __els['#screenBody']._html || '') || []).filter(function (b) {
      return b.getAttribute('data-fav') === cd;
    })[0];
    if (sb && sb._h && sb._h.click) sb._h.click();
  });
  var pfTabF = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTabF && pfTabF._h && pfTabF._h.click) pfTabF._h.click();
  var hm0 = (__els['#portfolioBody'] || {})._html || '';
  var hm0Rows = alertRowsOf(hm0);
  out.health.more = { collapsed: { rows: hm0Rows.length, more: hm0.indexOf('data-alert-more="1"') >= 0, txt: alertMoreTxt(hm0) } };
  var mb1 = (parseEls('[data-alert-more]', hm0) || [])[0];
  if (mb1 && mb1._h && mb1._h.click) mb1._h.click();
  var hm1 = (__els['#portfolioBody'] || {})._html || '';
  out.health.more.open = { rows: alertRowsOf(hm1).length, txt: alertMoreTxt(hm1) };
  var mb2 = (parseEls('[data-alert-more]', hm1) || [])[0];
  if (mb2 && mb2._h && mb2._h.click) mb2._h.click();
  var hm2 = (__els['#portfolioBody'] || {})._html || '';
  out.health.more.closed = { rows: alertRowsOf(hm2).length, txt: alertMoreTxt(hm2) };
  var fF2 = fClick('flip');
  out.health.more.flipCollapsed = { rows: fF2.rows.length, on: fF2.on, more: fF2.more, txt: fF2.moreTxt,
                                    cats: fF2.rows.map(function (r) { return r.cat; }) };
  var mb3 = (parseEls('[data-alert-more]', (__els['#portfolioBody'] || {})._html || '') || [])[0];
  if (mb3 && mb3._h && mb3._h.click) mb3._h.click();
  var hm4 = (__els['#portfolioBody'] || {})._html || '';
  var fF3 = { rows: alertRowsOf(hm4).length, txt: alertMoreTxt(hm4) };
  // 필터를 바꾸면 접힘으로 초기화
  var fA2 = fClick('all');
  out.health.more.flipOpen = fF3;
  out.health.more.resetOnFilter = { rows: fA2.rows.length, txt: fA2.moreTxt };
  out.health.alertRowsBad = /\bundefined\b|\bNaN\b/.test(hm0);
} catch (e) { out.errors.push('health: ' + (e && e.stack ? e.stack : e)); }

// ---- 기기 간 복사·불러오기(왕복) ----
out.transfer = {};
try {
  var pfT2 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfT2 && pfT2._h && pfT2._h.click) pfT2._h.click();
  var th0 = (__els['#portfolioBody'] || {})._html || '';
  var exBtn = (parseEls('[data-pfexport]', th0) || [])[0];
  out.transfer.button = !!exBtn;
  if (exBtn && exBtn._h && exBtn._h.click) exBtn._h.click();
  var th1 = (__els['#portfolioBody'] || {})._html || '';
  var exText = (th1.match(/id="pfExportText"[^>]*>([\s\S]*?)<\/textarea>/) || [])[1] || '';
  out.transfer.export = {
    len: exText.length,
    app: exText.indexOf('stock-insight-portfolio') >= 0,
    portfolio: exText.indexOf('"portfolio"') >= 0,
    favs: exText.indexOf('"favs"') >= 0,
    msg: th1.indexOf('복사했습니다') >= 0 || th1.indexOf('자동 복사를 막았어요') >= 0
  };
  // 가져오기 화면 열기
  var imBtn = (parseEls('[data-pfimport]', th1) || [])[0];
  if (imBtn && imBtn._h && imBtn._h.click) imBtn._h.click();
  var th2 = (__els['#portfolioBody'] || {})._html || '';
  out.transfer.importForm = th2.indexOf('id="pfImportText"') >= 0 && th2.indexOf('data-pfapply="replace"') >= 0;
  // 붙여넣기 → 덮어쓰기
  var payload = JSON.stringify({ app: 'stock-insight-portfolio', version: 1,
    portfolio: [{ code: '005930', name: '삼성전자', market: 'KR', avg: 180000, qty: 10, targetPct: 15, stopPct: 7 },
                { code: 'NVDA', name: 'NVIDIA', market: 'US', avg: 150, qty: 5, targetPct: 20, stopPct: 10 }],
    favs: ['NVDA', 'TSLA'] });
  var impEl = __els['#pfImportText'] || document.querySelector('#pfImportText');
  __els['#pfImportText'] = impEl;
  impEl.value = payload;
  var apBtns = parseEls('[data-pfapply]', th2);
  var apRep = apBtns.filter(function(b){ return b.getAttribute('data-pfapply') === 'replace'; })[0];
  if (apRep && apRep._h && apRep._h.click) apRep._h.click();
  var th3 = (__els['#portfolioBody'] || {})._html || '';
  var st3 = localStorage.getItem('si-portfolio') || '';
  out.transfer.replace = {
    stored: st3 ? JSON.parse(st3).length : 0,
    nvda: st3.indexOf('NVDA') >= 0,
    favs: localStorage.getItem('si-favs'),
    msg: th3.indexOf('가져왔습니다') >= 0,
    rows: (th3.match(/<tr>/g) || []).length - 1,
    health: th3.indexOf('포트폴리오 비중·리스크 건강검진') >= 0
  };
  // 병합: 기존(005930·NVDA) 유지 + NAVER 1건 추가
  var imBtn2 = (parseEls('[data-pfimport]', th3) || [])[0];
  if (imBtn2 && imBtn2._h && imBtn2._h.click) imBtn2._h.click();
  var th4 = (__els['#portfolioBody'] || {})._html || '';
  __els['#pfImportText'].value = JSON.stringify({ app: 'stock-insight-portfolio', version: 1,
    portfolio: [{ code: '035420', name: 'NAVER', market: 'KR', avg: 200000, qty: 3, targetPct: 15, stopPct: 7 },
                { code: '005930', name: '삼성전자', market: 'KR', avg: 1, qty: 1 }],
    favs: ['AAPL'] });
  var apMg = parseEls('[data-pfapply]', th4).filter(function(b){ return b.getAttribute('data-pfapply') === 'merge'; })[0];
  if (apMg && apMg._h && apMg._h.click) apMg._h.click();
  var th5 = (__els['#portfolioBody'] || {})._html || '';
  var st5 = localStorage.getItem('si-portfolio') || '';
  out.transfer.merge = {
    stored: st5 ? JSON.parse(st5).length : 0,
    naver: st5.indexOf('035420') >= 0,
    favs: localStorage.getItem('si-favs'),
    msg: th5.indexOf('병합했습니다') >= 0
  };
  // 잘못된 붙여넣기 → 안내문
  var imBtn3 = (parseEls('[data-pfimport]', th5) || [])[0];
  if (imBtn3 && imBtn3._h && imBtn3._h.click) imBtn3._h.click();
  var th6 = (__els['#portfolioBody'] || {})._html || '';
  __els['#pfImportText'].value = 'not a json';
  var apBad = parseEls('[data-pfapply]', th6).filter(function(b){ return b.getAttribute('data-pfapply') === 'replace'; })[0];
  if (apBad && apBad._h && apBad._h.click) apBad._h.click();
  var th7 = (__els['#portfolioBody'] || {})._html || '';
  out.transfer.invalid = { msg: th7.indexOf('JSON 형식이 아닙니다') >= 0,
                           kept: (localStorage.getItem('si-portfolio') || '').indexOf('035420') >= 0 };
  var cancelBtn = (parseEls('[data-pftcancel]', th7) || [])[0];
  if (cancelBtn && cancelBtn._h && cancelBtn._h.click) cancelBtn._h.click();
} catch (e) { out.errors.push('transfer: ' + (e && e.stack ? e.stack : e)); }

// ---- 미국 종목 한글 별칭 검색(보유종목) · 목록 밖 페커 안내 ----
out.ussearch = {};
try {
  var pfTab6 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTab6 && pfTab6._h && pfTab6._h.click) pfTab6._h.click();
  function tryQuery(q) {
    var inp = __els['#pfQuery'] || document.querySelector('#pfQuery');
    __els['#pfQuery'] = inp;
    inp.value = q;
    if (inp._h && inp._h.input) inp._h.input();
    var card = (__els['.pf-form-card'] || {})._html || '';
    var chips = [];
    var re = /data-pfcode="([^"]+)"/g, mm;
    while ((mm = re.exec(card))) chips.push(mm[1]);
    return { chips: chips, note: card.indexOf('상세 수록 목록') >= 0, yahoo: card.indexOf('finance.yahoo.com/quote/') >= 0 };
  }
  function has(q, code) { return tryQuery(q).chips.indexOf(code) >= 0; }
  out.ussearch.nvda = has('엔비디아', 'NVDA');
  out.ussearch.googl = has('알파벳A', 'GOOGL');
  out.ussearch.googlSpace = has('알파벳 A', 'GOOGL');
  out.ussearch.google = has('구글', 'GOOGL');
  out.ussearch.tsla = has('테슬라', 'TSLA');
  out.ussearch.msft = has('마소', 'MSFT');
  out.ussearch.jpm = has('JP모건', 'JPM');
  out.ussearch.schd = has('슈드', 'SCHD');
  out.ussearch.spy = has('스파이', 'SPY');
  out.ussearch.tqqq = has('TQQQ', 'TQQQ');
  out.ussearch.tqqqKo = has('나스닥3배', 'TQQQ');
  out.ussearch.soxl = has('속슬', 'SOXL');
  out.ussearch.spacex = has('스페이스X', 'SPCX');
  out.ussearch.spacexEn = has('SpaceX', 'SPCX');
  out.ussearch.unknown = tryQuery('BRK-B');
  __els['#pfQuery'].value = '';
} catch (e) { out.errors.push('ussearch: ' + (e && e.stack ? e.stack : e)); }

// ---- 브라우저 뒤로 가기(탭·종목 복원) ----
out.nav = {};
try {
  out.nav.initial = history.state ? history.state.tab : null;
  function tabClick(name) {
    var t = __tabEls.filter(function(x){ return x.getAttribute('data-tab') === name; })[0];
    if (t && t._h && t._h.click) t._h.click();
  }
  tabClick('portfolio');
  out.nav.pushedPortfolio = history.state ? history.state.tab : null;
  tabClick('chart');
  var ns1 = __els['#symbolSelect'];
  if (ns1 && ns1._h && ns1._h.change) { ns1.value = 'stock:NVDA'; ns1._h.change(); }
  var ns2 = __els['#symbolSelect'];
  if (ns2 && ns2._h && ns2._h.change) { ns2.value = 'stock:TSLA'; ns2._h.change(); }
  var paneBefore = ((__els['#chartBody'] || {})._html || '').match(/<div class="pane-label"><span>([^<]*)</);
  history.back();
  var paneAfter = ((__els['#chartBody'] || {})._html || '').match(/<div class="pane-label"><span>([^<]*)</);
  history.back();
  history.back();
  out.nav.back = {
    tab: history.state ? history.state.tab : null,
    paneBefore: paneBefore ? paneBefore[1] : null,
    paneAfter: paneAfter ? paneAfter[1] : null,
    chartHidden: !!((__els['#panel-chart'] || {}).hidden),
    portfolioShown: !((__els['#panel-portfolio'] || {}).hidden),
    bodyHasHealth: ((__els['#portfolioBody'] || {})._html || '').indexOf('포트폴리오 비중·리스크') >= 0
  };
} catch (e) { out.errors.push('nav: ' + (e && e.stack ? e.stack : e)); }

// ---- 주소 해시 딥링크(#portfolio)로 바로 열기 ----
out.hashlink = {};
try {
  location.hash = '#portfolio';
  (__windowHandlers.hashchange || []).forEach(function(fn){ try { fn(); } catch(e) { out.errors.push('hashchange: ' + e); } });
  out.hashlink = { hash: location.hash,
                   portfolioShown: !((__els['#panel-portfolio'] || {}).hidden),
                   chartHidden: !!((__els['#panel-chart'] || {}).hidden) };
  location.hash = '#chart';
  (__windowHandlers.hashchange || []).forEach(function(fn){ try { fn(); } catch(e) {} });
  out.hashlink.chartShown = !((__els['#panel-chart'] || {}).hidden);
  location.hash = '';
} catch (e) { out.errors.push('hashlink: ' + (e && e.stack ? e.stack : e)); }

// ---- 10대 기법 가중치 점수 · 1년 백테스트 · 증시 캘린더 ----
out.c10 = {};
try {
  var chartH = (__els['#chartBody'] || {})._html || '';
  var weights = [];
  var wm, wre = /class="wchip">가중치 (\d+)%/g;
  while ((wm = wre.exec(chartH))) weights.push(parseInt(wm[1], 10));
  out.c10.cards = (chartH.match(/class="tech-card c10 /g) || []).length;
  out.c10.weights = weights;
  out.c10.weightSum = weights.reduce(function (a, b) { return a + b; }, 0);
  out.c10.sumCard = chartH.indexOf('c10-sum') >= 0 && chartH.indexOf('13개 기법') >= 0;
  out.c10.hero = chartH.indexOf('13대 기법 가중치 점수') >= 0;
  out.c10.quick = chartH.indexOf('VWAP20 ') >= 0 && chartH.indexOf('추세 · 스톱') >= 0
    && chartH.indexOf('MFI ') >= 0 && chartH.indexOf('c10-quick') < 0;
  out.c10.overlayChips = (chartH.match(/data-tech="(vwap|supertrend)"/g) || []).length;
  out.c10.optLine = chartH.indexOf('최적 가중치 적용 시') >= 0;
  out.c10.breakdown = chartH.indexOf('c10-breakdown') >= 0;
  out.c10.btCard = chartH.indexOf('bt-card') >= 0;
  out.c10.btBars = chartH.indexOf('신호 매매') >= 0 && chartH.indexOf('단순 보유') >= 0;
  out.c10.btStats = chartH.indexOf('최대 낙폭(MDD)') >= 0 && chartH.indexOf('거래 횟수') >= 0 && chartH.indexOf('승률') >= 0;
  out.c10.btTrades = chartH.indexOf('최근 매매') >= 0 || chartH.indexOf('bt-open') >= 0;
  out.c10.bad = /undefined|NaN/.test(chartH);
  // ---- ④ 실전 3종(매물대 · 상대강도 · 주봉 일치) ----
  var p3S = chartH.indexOf('p3-card'), p3E = chartH.indexOf('⑤ 차트 분석');
  var p3H = p3S >= 0 ? chartH.slice(p3S, p3E > p3S ? p3E : p3S + 30000) : '';
  var mtfM = p3H.match(/class="mtf-badge ([a-z]+)"><b>([^<]+)<\/b><em>([^<]+)<\/em>/);
  out.c10.p3 = {
    card: p3H.length > 0,
    boxes: (p3H.match(/class="p3-box"/g) || []).length,
    vpBars: (p3H.match(/class="vp-bar/g) || []).length,
    vpPoc: (p3H.match(/class="vp-bar poc"/g) || []).length,
    vpLines: p3H.indexOf('vp-poc') >= 0 && p3H.indexOf('vp-cur') >= 0,
    vpLegend: p3H.indexOf('최대 매물대') >= 0 && p3H.indexOf('매물 70% 구간') >= 0,
    vpSupRes: p3H.indexOf('지지 매물') >= 0 && p3H.indexOf('저항 매물') >= 0,
    rsChips: (p3H.match(/class="rs-chip /g) || []).length,
    rsBench: (p3H.match(/기준 ([^<]+)<\/span>/) || [])[1] || '',
    rsSpark: p3H.indexOf('p3-spark') >= 0 && p3H.indexOf('<polyline') >= 0,
    rsBadge: (p3H.match(/class="p3-badge ([a-z]+)">([^<]+)</) || []).slice(1),
    mtf: mtfM ? mtfM.slice(1) : null,
    bad: /undefined|NaN/.test(p3H)
  };
  // 같은 계산을 데이터 원본에서 한 번 더 — 파이썬과 JS 값이 맞는지
  var _p3s = (__DATA__.stocks || [])[0] || {};
  var _p3vp = window.__siCalc.vpCalc(_p3s.candles, 250, 24);
  var _p3wk = window.__siCalc.weekCalc(_p3s.candles);
  var _p3ix = ((__DATA__.indices || [])[0] || {});
  var _p3rs = window.__siCalc.rsCalc({ kind: 'stock', obj: _p3s }, _p3ix);
  out.c10.p3nums = {
    code: _p3s.code,
    poc: _p3vp ? _p3vp.pocPrice : null,
    pocShare: _p3vp ? _p3vp.pocShare : null,
    abovePct: _p3vp ? _p3vp.abovePct : null,
    vaLo: _p3vp ? _p3vp.vaLo : null,
    vaHi: _p3vp ? _p3vp.vaHi : null,
    weeks: _p3wk ? _p3wk.weeks : null,
    ma10: _p3wk ? _p3wk.ma10 : null,
    ma20: _p3wk ? _p3wk.ma20 : null,
    trend: _p3wk ? _p3wk.trend : null,
    ex60: _p3rs && _p3rs.periods[1] ? _p3rs.periods[1].ex : null,
    mansfield: _p3rs ? _p3rs.mansfield : null
  };
  // 저장 점수(파이썬) vs 화면 계산(JS) 비교
  var cmp = [];
  (__DATA__.stocks || []).forEach(function (s) {
    var js = window.__siCalc.chart10Latest(s.candles);
    cmp.push({ code: s.code, stored: s.chart10 ? s.chart10.score : null, js: js ? js.score : null });
  });
  out.c10.compare = cmp;
  var bt = window.__siCalc.backtest10(((__DATA__.stocks || [])[0] || {}).candles);
  out.c10.btNums = { signalRet: bt.signalRet, holdRet: bt.holdRet, closed: bt.closed, mdd: bt.mdd };
  var calH = (__els['#marketCalendar'] || {})._html || '';
  out.cal = {
    card: calH.indexOf('cal-card') >= 0,
    rows: (calH.match(/class="cal-row/g) || []).length,
    dday: (calH.match(/class="dday /g) || []).length,
    next: (calH.match(/class="cal-next">([\s\S]*?)<\/div>/) || [])[1] || '',
    foldPast: calH.indexOf('지난 일정') >= 0
  };
  // ---- 📰 오늘의 주요 뉴스 (지수·탭) ----
  var mnH = (__els['#marketNews'] || {})._html || '';
  var mnData = (__DATA__ && __DATA__.market_news) || {};
  out.news = {
    html: mnH,
    card: mnH.indexOf('mn-card') >= 0,
    title: mnH.indexOf('오늘의 주요 뉴스') >= 0,
    asof: (mnH.match(/class="mn-asof">([^<]+)</) || [])[1] || '',
    cats: (mnH.match(/class="mn-cat"/g) || []).length,
    items: (mnH.match(/class="mn-item"/g) || []).length,
    headlines: (mnH.match(/class="mn-hl"/g) || []).length,
    extLinks: (mnH.match(/<a class="mn-hl" href="https?:\/\/[^"]+" target="_blank" rel="noopener"/g) || []).length,
    srcLinks: (mnH.match(/class="mn-src">[\s\S]*?<a href="https?:\/\//g) || []).length,
    srcNames: ['연합뉴스', 'Businesskorea', 'Yahoo Finance', 'CNBC', '블록미디어', '한국경제']
      .filter(function (n) { return mnH.indexOf('>' + n) >= 0 || mnH.indexOf(n + ' <span') >= 0; }).length,
    auto: mnH.indexOf('mn-auto') >= 0 && mnH.indexOf('자동 수집 헤드라인') >= 0,
    autoN: (mnH.match(/class="mn-auto-list"[\s\S]*?<\/ul>/) || [''])[0].split('<li>').length - 1,
    stale: mnH.indexOf('mn-stale') >= 0,
    note: mnH.indexOf('mn-note') >= 0,
    dataCats: (mnData.categories || []).length,
    dataItems: (mnData.categories || []).reduce(function (a, c) { return a + (c.items || []).length; }, 0),
    dataAsOf: mnData.asof || '',
    bad: /\bundefined\b/.test(mnH) || /\bNaN\b/.test(mnH)
  };
} catch (e) { out.errors.push('c10: ' + (e && e.stack ? e.stack : e)); }

// ---- 성향별 포트폴리오 전략 ----
out.strat = {};
try {
  var pfTabS = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'portfolio'; })[0];
  if (pfTabS && pfTabS._h && pfTabS._h.click) pfTabS._h.click();
  var hs = (__els['#portfolioBody'] || {})._html || '';
  var card = (hs.match(/<div class="card strat-card">[\s\S]*?<div class="hint strat-foot">/) || [''])[0];
  out.strat.section = card.length > 0;
  out.strat.chips = (card.match(/data-strategy="/g) || []).length;
  out.strat.rows = (card.match(/class="strat-row/g) || []).length;
  out.strat.picks = (card.match(/class="strat-pick"/g) || []).length;
  out.strat.chartBtn = card.indexOf('data-target="stock:') >= 0;
  out.strat.diag = (card.match(/class="strat-diag"/g) || []).length;
  out.strat.gapUnder = (card.match(/gap under">([^<]+)</) || [])[1] || '';
  var chipG = parseEls('[data-strategy]', hs).filter(function (b) { return b.getAttribute('data-strategy') === 'growth'; })[0];
  if (chipG && chipG._h && chipG._h.click) chipG._h.click();
  var hs2 = (__els['#portfolioBody'] || {})._html || '';
  var card2 = (hs2.match(/<div class="card strat-card">[\s\S]*?<div class="hint strat-foot">/) || [''])[0];
  out.strat.switched = card2.indexOf('strat-desc\">🚀') >= 0;
  out.strat.stored = localStorage.getItem('si-strategy');
  var chipB = parseEls('[data-strategy]', hs2).filter(function (b) { return b.getAttribute('data-strategy') === 'balanced'; })[0];
  if (chipB && chipB._h && chipB._h.click) chipB._h.click();
  out.strat.bad = /undefined|NaN/.test(card2);
} catch (e) { out.errors.push('strat: ' + (e && e.stack ? e.stack : e)); }

// ---- 모의투자 탭 ----
out.paper = {};
try {
  var pTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'paper'; })[0];
  out.paper.tabButton = !!pTab;
  if (pTab && pTab._h && pTab._h.click) pTab._h.click();
  var ph = (__els['#paperBody'] || {})._html || '';
  out.paper.shown = !((__els['#panel-paper'] || {}).hidden);
  out.paper.banner = ph.indexOf('paper-banner') >= 0 && ph.indexOf('원금 1억') >= 0;
  var lead = (ph.match(/<table class="paper-table leader">[\s\S]*?<\/table>/) || [''])[0];
  out.paper.leaderRows = Math.max(0, (lead.match(/<tr/g) || []).length - 1);
  out.paper.leaderHasRank = lead.indexOf('🥇') >= 0;
  out.paper.teams = (ph.match(/data-paperteam="/g) || []).length;
  var posTable = (ph.match(/<table class="paper-table">[\s\S]*?<\/table>/) || [''])[0];
  out.paper.posRows = Math.max(0, (posTable.match(/<tr/g) || []).length - 1);
  var tradeTable = (ph.match(/<table class="paper-table trades">[\s\S]*?<\/table>/) || [''])[0];
  out.paper.tradeRows = Math.max(0, (tradeTable.match(/<tr/g) || []).length - 1);
  out.paper.basis = ph.indexOf('paper-basis') >= 0;
  out.paper.kpis = (ph.match(/class="paper-kpis"/g) || []).length;
  out.paper.weightBadges = (ph.match(/class="pw-badge/g) || []).length;
  out.paper.weightFocus = ph.indexOf('pw-focus') >= 0;
  var wm = (ph.match(/<table class="paper-table wmatrix[^"]*">[\s\S]*?<\/table>/) || [''])[0];
  out.paper.wmatrixRows = Math.max(0, (wm.match(/<tr><td class="name-cell">/g) || []).length);
  out.paper.wmatrixCols = (wm.match(/<th[ >]/g) || []).length;
  out.paper.wperfRows = (ph.match(/<table class="paper-table wperf">/) || []).length > 0;
  out.paper.wfold = ph.indexOf('details class="paper-wfold"') >= 0
      && ph.indexOf('팀별 13대 기법 가중치 상세 비교') >= 0;
  out.paper.lbWeights = (ph.match(/class="lb-w"/g) || []).length;
  out.paper.lbRowsClickable = (ph.match(/data-paperrow="/g) || []).length;
  out.paper.faRows = (ph.match(/class="fa-row"/g) || []).length;
  out.paper.factor = ph.indexOf('13대 차트 기법별 수익 연관성') >= 0;
  out.paper.faReco = ph.indexOf('데이터 기반 추천 가중치') >= 0;
  out.paper.curves = (ph.match(/class="paper-curves"/g) || []).length;
  out.paper.legCount = (ph.match(/class="pc-leg"/g) || []).length;
  out.paper.curveLines = (ph.match(/<polyline /g) || []).length;
  out.paper.defLine = (ph.match(/class="paper-def on"/g) || []).length;
  out.paper.defText = ((ph.match(/class="paper-def on"[^>]*>([\s\S]{0,200}?)(?:<\/div>)/) || ["", ""])[1] || "");
  out.paper.paletteDots = (ph.match(/class="pc-dot"/g) || []).length;
  var bTab = parseEls('[data-paperteam]', ph).filter(function (b) { return b.getAttribute('data-paperteam') === 'B'; })[0];
  if (bTab && bTab._h && bTab._h.click) bTab._h.click();
  var ph2 = (__els['#paperBody'] || {})._html || '';
  out.paper.switched = ph2.indexOf('균형형 종합 우선순위') >= 0;
  // 🎯 팀 상세 → 종목발굴 그 팀 기준으로 전체 보기(양방향 연결) 버튼
  out.paper.disc = ph.indexOf('data-papertodisc="A"') >= 0 && ph.indexOf('종목발굴에서 이 팀 기준으로') >= 0;
  out.paper.bad = /undefined|NaN/.test(ph) || /undefined|NaN/.test(ph2);
  // ---- 🔍 투자종목 통합 조회 — A~L 전 팀 보유·체결 종목 검색·필터·이동 ----
  (function () {
    var _ptd = __DATA__.paper_trading || {};
    var _idx = {};
    Object.keys(_ptd.teams || {}).forEach(function (k) {
      var t = _ptd.teams[k] || {};
      (t.positions || []).forEach(function (p) {
        if (!p || !p.code) return;
        var o = _idx[p.code] || (_idx[p.code] = { m: p.market, name: p.name, teams: {}, hold: 0 });
        o.teams[k] = 1; o.hold = 1;
      });
      (t.trades || []).forEach(function (tr) {
        if (!tr || !tr.code) return;
        var o = _idx[tr.code] || (_idx[tr.code] = { m: tr.market, name: tr.name, teams: {}, hold: 0 });
        o.teams[k] = 1;
      });
    });
    var _codes = Object.keys(_idx);
    var _held = _codes.filter(function (c) { return _idx[c].hold; });
    var _us = _codes.filter(function (c) { return _idx[c].m === 'US'; });
    var _tm = {};
    _codes.forEach(function (c) {
      Object.keys(_idx[c].teams).forEach(function (k) { _tm[k] = (_tm[k] || 0) + 1; });
    });
    var _tmBest = Object.keys(_tm).sort(function (a, b) { return _tm[b] - _tm[a]; })[0] || 'A';
    var _sample = null;
    _held.some(function (c) {
      var nm = _idx[c].name || '';
      if (nm.length < 2) return false;
      var hit = _codes.filter(function (c2) { return (_idx[c2].name || '').indexOf(nm) >= 0; });
      if (hit.length === 1) { _sample = { code: c, name: nm }; return true; }
      return false;
    });
    var _TOP = 8;
    function _listHtml() { return ((__els['#paperFindBody'] || {})._html || ''); }
    function _rows() { return (_listHtml().match(/class="ph-row/g) || []).length; }
    function _chip(attr, val) {
      var key = attr.slice(1, -1);
      return parseEls('#paperFindBody ' + attr, _listHtml()).filter(function (b) {
        return b.getAttribute(key) === val;
      })[0];
    }
    function _click(el) { if (el && el._h && el._h.click) el._h.click(); return !!el; }
    var _inp = elFor('#paperSearch');
    function _type(v) { _inp.value = v; if (_inp._h && _inp._h.input) _inp._h.input(); }
    var _cm = ph2.match(/id="paperHoldCount">([\s\S]*?)<\/span>/);
    out.paper.findSection = ph2.indexOf('🔍 모의투자 투자종목 통합 조회') >= 0 && ph2.indexOf('id="paperSearch"') >= 0;
    out.paper.findCodes = _codes.length;
    out.paper.findHeld = _held.length;
    out.paper.findRowsExpect = Math.min(_TOP, _codes.length);
    out.paper.findRowsDefault = (ph2.match(/class="ph-row/g) || []).length;
    out.paper.findCount = _cm ? _cm[1].replace(/<[^>]+>/g, '') : '';
    out.paper.findBadges = (ph2.match(/class="mkt-badge/g) || []).length;
    out.paper.findChart = (ph2.match(/class="mini-btn ph-chart" data-target="stock:/g) || []).length;
    out.paper.findTeamBadge = (ph2.match(/data-phgoto="/g) || []).length;
    out.paper.findAvg = ph2.indexOf('평단 ') >= 0 && ph2.indexOf('최근 매수') >= 0;
    out.paper.findPrice = ph2.indexOf('현재 ') >= 0;
    // ① 종목명 검색 ② 종목코드 검색
    out.paper.findNameQ = _sample ? _sample.name : '';
    if (_sample) {
      _type(_sample.name);
      out.paper.findNameRows = _rows();
      out.paper.findNameHit = _listHtml().indexOf(_sample.name) >= 0;
      _type(_sample.code);
      out.paper.findCodeRows = _rows();
    }
    // ③ 없는 검색어 ④ 지우기
    _type('zzzz없는종목');
    out.paper.findMissRows = _rows();
    out.paper.findMissMsg = _listHtml().indexOf('맞는 종목이 없습니다') >= 0;
    _type('');
    out.paper.findClearRows = _rows();
    // ⑤ 시장 필터(미국 → 전체)
    _click(_chip('[data-phmarket]', 'US'));
    out.paper.findUsRows = _rows();
    out.paper.findUsExpect = Math.min(_TOP, _us.length);
    out.paper.findCountUs = ((__els['#paperHoldCount'] || {})._html || '').replace(/<[^>]+>/g, '');
    _click(_chip('[data-phmarket]', 'all'));
    out.paper.findAllRows = _rows();
    // ⑥ 상태 필터(보유 중)
    _click(_chip('[data-phstate]', 'hold'));
    out.paper.findHoldRows = _rows();
    out.paper.findHoldExpect = Math.min(_TOP, _held.length);
    _click(_chip('[data-phstate]', 'all'));
    // ⑦ 팀 필터
    out.paper.findTeamName = _tmBest;
    out.paper.findTeamExpect = Math.min(_TOP, _tm[_tmBest] || 0);
    _click(_chip('[data-phteam]', _tmBest));
    out.paper.findTeamRows = _rows();
    _click(_chip('[data-phteam]', 'all'));
    // ⑧ 모두 보기
    _click(_chip('[data-phmore]', '1'));
    out.paper.findAllShow = _rows();
    // ⑨ 팀 배지 → 팀 상세
    var _got = parseEls('#paperFindBody [data-phgoto]', _listHtml())[0];
    var _gk = _got ? _got.getAttribute('data-phgoto') : '';
    _click(_got);
    var _ph4 = (__els['#paperBody'] || {})._html || '';
    out.paper.findBadgeJump = !!_gk && _ph4.indexOf('paper-tab on" data-paperteam="' + _gk + '"') >= 0;
    // ⑩ 리더보드 행 → 팀 상세
    var _lrow = parseEls('#paperBody tr[data-paperrow]', _ph4)[0];
    var _lk = _lrow ? _lrow.getAttribute('data-paperrow') : '';
    _click(_lrow);
    var _ph5 = (__els['#paperBody'] || {})._html || '';
    out.paper.lbJump = !!_lk && _ph5.indexOf('paper-tab on" data-paperteam="' + _lk + '"') >= 0;
    out.paper.findBad = /undefined|NaN/.test(_listHtml()) || /undefined|NaN/.test(_ph5);
  })();
  // 종목 발굴 — 최적 가중치 배너·토글
  var sTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'screener'; })[0];
  if (sTab && sTab._h && sTab._h.click) sTab._h.click();
  var scH = (__els['#screenBody'] || {})._html || '';
  out.paper.wmode = scH.indexOf('최적 가중치 적용 중') >= 0;
  out.paper.wmodeToggle = (scH.match(/data-wmode=/g) || []).length === 1;
  // 표준 가중치로 전환했을 때 배지가 바뀌는지
  var wb = parseEls('[data-wmode]', scH)[0];
  if (wb && wb._h && wb._h.click) wb._h.click();
  var scH2 = (__els['#screenBody'] || {})._html || '';
  out.paper.wmodeStd = scH2.indexOf('표준 가중치 적용 중') >= 0;
  if (wb && wb._h && wb._h.click) wb._h.click();
  // 🌐 매크로 반영 배너 · 켜기/끄기
  out.paper.macroBar = scH.indexOf('매크로 국면 반영 중') >= 0;
  out.paper.macroToggle = (scH.match(/data-macro=/g) || []).length === 1;
  var scNow = (__els['#screenBody'] || {})._html || '';
  var mbtn = parseEls('[data-macro]', scNow)[0];
  if (mbtn && mbtn._h && mbtn._h.click) mbtn._h.click();
  var scH3 = (__els['#screenBody'] || {})._html || '';
  out.paper.macroOff = scH3.indexOf('매크로 국면 꺼짐') >= 0;
  var mbtn2 = parseEls('[data-macro]', scH3)[0];
  if (mbtn2 && mbtn2._h && mbtn2._h.click) mbtn2._h.click();
  var scH4 = (__els['#screenBody'] || {})._html || '';
  out.paper.macroBack = scH4.indexOf('매크로 국면 반영 중') >= 0;
  // 모의투자 화면의 매크로 줄·팀 배지
  if (pTab && pTab._h && pTab._h.click) pTab._h.click();
  var ph3 = (__els['#paperBody'] || {})._html || '';
  out.paper.macroLine = ph3.indexOf('paper-macro') >= 0 && ph3.indexOf('🌐 매크로 국면') >= 0;
  out.paper.macroChip = ph3.indexOf('paper-macro-chip') >= 0;
} catch (e) { out.errors.push('paper: ' + (e && e.stack ? e.stack : e)); }

// ---- 🧭 수급 탭: 주체별(외국인·기관·개인) 현물·선물 조합 해석 ----
out.soa = {};
try {
  var sTab2 = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'supply'; })[0];
  if (sTab2 && sTab2._h && sTab2._h.click) sTab2._h.click();
  var sb = function () { return (__els['#supplyBody'] || {})._html || ''; };
  out.soa.section = sb().indexOf('주체별 현물·선물 조합') >= 0;
  out.soa.cards = (sb().match(/class="sa-card /g) || []).length;
  out.soa.chips = (sb().match(/class="sa-chip /g) || []).length;
  out.soa.badges = (sb().match(/class="tri (buy|sell|neutral)"/g) || []).length;
  out.soa.mix = /class="sa-mix (buy|sell|neutral)"/.test(sb()) && sb().indexOf('오늘의 조합') >= 0;
  out.soa.guide = sb().indexOf('주체별 매도 효과 한눈에 보기') >= 0
    && sb().indexOf('sup-guide-table') >= 0;
  var gt = (sb().match(/<table class="sup-guide-table">[\s\S]*?<\/table>/) || [''])[0];
  out.soa.guideCols = (gt.match(/<th>/g) || []).length;
  out.soa.guideRows = (gt.match(/<tr><td class="sg-who">/g) || []).length;
  out.soa.guideActors = ['외국인', '기관', '개인'].filter(function (x) { return gt.indexOf(x) >= 0; }).length;
  out.soa.bad = /undefined|NaN/.test(sb());
  // 오늘 데이터가 '외국인 현물 매수 + 선물 매도(헤지)' 조합일 때만 그 문장을 요구한다.
  var today = { f: (DATA.supply.spot.KOSPI || {}).foreign, ff: ((DATA.supply.futures || {}).flow || {}).foreign };
  out.soa.todayCombo = { foreignSpot: today.f, foreignFutures: today.ff };
  out.soa.caseHedge = (today.f > 0 && today.ff < 0)
    ? sb().indexOf('하락 위험만 방어(헤지)하는') >= 0 : true;
  var mixBefore = (sb().match(/class="sa-mix[^"]*"/) || [''])[0];
  // 반대 조합(외국인 현물·선물 동반 매도, 개인 홀로 매수)으로 바꿔 판정이 바뀌는지
  var bak = {
    kf: DATA.supply.spot.KOSPI.foreign, ki: DATA.supply.spot.KOSPI.institution, kp: DATA.supply.spot.KOSPI.personal,
    qf: DATA.supply.spot.KOSDAQ.foreign, qi: DATA.supply.spot.KOSDAQ.institution, qp: DATA.supply.spot.KOSDAQ.personal,
    ff: DATA.supply.futures.flow.foreign, fi: DATA.supply.futures.flow.institution, fp: DATA.supply.futures.flow.personal
  };
  DATA.supply.spot.KOSPI.foreign = -4200; DATA.supply.spot.KOSDAQ.foreign = -800;
  DATA.supply.futures.flow.foreign = -2600;
  DATA.supply.spot.KOSPI.institution = -1200; DATA.supply.spot.KOSDAQ.institution = -300;
  DATA.supply.futures.flow.institution = -1400;
  DATA.supply.spot.KOSPI.personal = 2600; DATA.supply.spot.KOSDAQ.personal = 600;
  // 수급 탭은 탭 전환 때 다시 그리지 않으므로, 새로고침 버튼으로 전체를 다시 그린다.
  var reS = function () {
    var rb = __els['#reloadBtn'] || {};
    if (rb._h && rb._h.click) rb._h.click();
    if (sTab2 && sTab2._h && sTab2._h.click) sTab2._h.click();
  };
  reS();
  // 가이드 표에도 비슷한 문구가 있으므로 카드 본문에만 있는 표현으로 확인한다.
  out.soa.caseWeak = sb().indexOf('대형주 현물 이탈과 선물 하방 압력이 겹친') >= 0;
  out.soa.caseRetailTrap = sb().indexOf('개인이 혼자 받는') >= 0;
  out.soa.caseInstSell = sb().indexOf('기관 자금이 빠지는 구간') >= 0;
  out.soa.caseMixSell = /class="sa-mix sell"/.test(sb());
  out.soa.mixClass = (sb().match(/class="sa-mix[^"]*"/) || [''])[0];
  // 원복
  DATA.supply.spot.KOSPI.foreign = bak.kf; DATA.supply.spot.KOSPI.institution = bak.ki; DATA.supply.spot.KOSPI.personal = bak.kp;
  DATA.supply.spot.KOSDAQ.foreign = bak.qf; DATA.supply.spot.KOSDAQ.institution = bak.qi; DATA.supply.spot.KOSDAQ.personal = bak.qp;
  DATA.supply.futures.flow.foreign = bak.ff; DATA.supply.futures.flow.institution = bak.fi; DATA.supply.futures.flow.personal = bak.fp;
  reS();
  // 원복: 변이 전과 같은 조합 표시로 돌아왔는지
  out.soa.restored = (sb().match(/class="sa-mix[^"]*"/) || [''])[0] === mixBefore;
} catch (e) { out.errors.push('soa: ' + (e && e.stack ? e.stack : e)); }

// ---- 📉 수급 탭: 외국인 누적 순매수 추이(5·20·60·120·200일 × 코스피·코스닥 × 지수 겹쳐 보기) ----
out.ftrend = {};
try {
  var ftTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'supply'; })[0];
  if (ftTab && ftTab._h && ftTab._h.click) ftTab._h.click();
  var ftB = function () { return (__els['#supplyBody'] || {})._html || ''; };
  var ftSvg = function () { return (__els['#ftChartHost'] || {})._html || ''; };
  var ftStats = function () { return (__els['#ftStatsHost'] || {})._html || ''; };
  var ftCumPts = function () {
    var m = ftSvg().match(/class="ft-line cum up" points="([^"]*)"/);
    return m ? m[1].split(' ').length : 0;
  };
  out.ftrend.card = ftB().indexOf('class="card ft-card"') >= 0;
  out.ftrend.periods = (ftB().match(/data-ft-period="/g) || []).length;
  out.ftrend.markets = (ftB().match(/data-ft-market="/g) || []).length;
  out.ftrend.idxChips = (ftB().match(/data-ft-idx="/g) || []).length;
  out.ftrend.defaultOn = ftB().indexOf('data-ft-period="20" class="chip on"') >= 0 ||
    /class="chip on" data-ft-period="20"/.test(ftB());
  out.ftrend.svg = ftSvg().indexOf('<svg class="ft-chart"') >= 0;
  out.ftrend.lines = (ftSvg().match(/class="ft-line /g) || []).length;      // 누적(위/아래 2겹) + 코스피 + 코스닥
  out.ftrend.points20 = ftCumPts();
  out.ftrend.zero = ftSvg().indexOf('class="ft-zero"') >= 0;                // 0원 기준선
  out.ftrend.area = (ftSvg().match(/class="ft-area /g) || []).length;       // 양수 빨강 / 음수 파랑 두 겹
  out.ftrend.clip = ftSvg().indexOf('url(#ftClipUp)') >= 0 && ftSvg().indexOf('url(#ftClipDn)') >= 0;
  out.ftrend.stats = ftStats().indexOf('20일 누적 순매수') >= 0 &&
    ftStats().indexOf('순매수 / 순매도 일수') >= 0 && ftStats().indexOf('코스피 20일') >= 0 &&
    ftStats().indexOf('코스닥 20일') >= 0;
  out.ftrend.read = ((__els['#ftRead'] || {})._html || '').indexOf('그래서 어떻게?') >= 0;
  // 범례 span 은 카드 HTML 안에 들어 있다(실브라우저에서는 토글 때 outerHTML 로 다시 그린다).
  out.ftrend.legend = ftB().indexOf('class="ft-legend" id="ftLegend"') >= 0
    && ftB().indexOf('>외국인 누적<') >= 0;
  out.ftrend.clean = !/undefined|NaN/.test(ftB() + ftSvg() + ftStats());

  // 기간 칩 200일 → 제목·점 개수가 함께 바뀌는지
  var pick = function (sel, val) {
    var arr = document.querySelectorAll(sel);
    for (var i = 0; i < arr.length; i++) {
      if (arr[i].getAttribute(sel.indexOf('period') >= 0 ? 'data-ft-period'
            : (sel.indexOf('market') >= 0 ? 'data-ft-market' : 'data-ft-idx')) === val) return arr[i];
    }
    return null;
  };
  var c200 = pick('#supplyBody [data-ft-period]', '200');
  out.ftrend.has200 = !!c200;
  if (c200 && c200._h && c200._h.click) c200._h.click();
  out.ftrend.title200 = ((__els['#ftChartTitle'] || {}).textContent || ftSvg() || '').length >= 0
    && ftStats().indexOf('200일 누적 순매수') >= 0;
  out.ftrend.points200 = ftCumPts();
  var cK = pick('#supplyBody [data-ft-market]', 'kospi');
  if (cK && cK._h && cK._h.click) cK._h.click();
  out.ftrend.kospiOnly = ftStats().indexOf('코스피 · 외국인 현물') >= 0;
  var cQ = pick('#supplyBody [data-ft-idx]', 'kosdaq');
  if (cQ && cQ._h && cQ._h.click) cQ._h.click();
  out.ftrend.idxOff = (ftSvg().match(/class="ft-line /g) || []).length === 3;   // 누적 2겹 + 코스피만
  out.ftrend.clean2 = !/undefined|NaN/.test(ftSvg() + ftStats());
  // 원복 — 기본(20일 · 코스피+코스닥 · 지수 둘 다)
  var c20 = pick('#supplyBody [data-ft-period]', '20');
  if (c20 && c20._h && c20._h.click) c20._h.click();
  var cBoth = pick('#supplyBody [data-ft-market]', 'both');
  if (cBoth && cBoth._h && cBoth._h.click) cBoth._h.click();
  var cQ2 = pick('#supplyBody [data-ft-idx]', 'kosdaq');
  if (cQ2 && cQ2._h && cQ2._h.click) cQ2._h.click();
  out.ftrend.restored = ftStats().indexOf('20일 누적 순매수') >= 0 && ftCumPts() === 20 &&
    (ftSvg().match(/class="ft-line /g) || []).length === 4;
} catch (e) { out.errors.push('ftrend: ' + (e && e.stack ? e.stack : e)); }

// ---- ⚙️ 수급 탭: 프로그램 매매(차익·비차익) 수급의 질 판정 ----
out.prog = {};
try {
  var pTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'supply'; })[0];
  if (pTab && pTab._h && pTab._h.click) pTab._h.click();
  var pb = function () { return (__els['#supplyBody'] || {})._html || ''; };
  var reP = function () {
    var rb = __els['#reloadBtn'] || {};
    if (rb._h && rb._h.click) rb._h.click();
    if (pTab && pTab._h && pTab._h.click) pTab._h.click();
  };
  out.prog.section = pb().indexOf('프로그램 수급의 질') >= 0;
  out.prog.verdict = /class="prog-verdict (buy|sell|neutral)"/.test(pb());
  out.prog.wide = /class="card prog-card"/.test(pb()) && pb().indexOf('class="prog-grid"') >= 0;
  // 2026-12-06 설명 다이어트: 교과서식 차익/비차익 개념 가이드는 걷어냈다 → 화면에 없는 것이 정상.
  out.prog.guideGone = pb().indexOf('차익거래 vs 비차익거래 한눈에 보기') < 0
    && pb().indexOf('pg-guide') < 0;
  out.prog.today = pb().indexOf('실수요 유입 우위') >= 0 && /class="prog-verdict buy"/.test(pb());
  out.prog.bad = /undefined|NaN/.test(pb());
  // 프로그램 값만 바꿔 네 가지 판정이 실제로 바뀌는지
  var bakP = {
    ka: DATA.supply.program.KOSPI.arbitrage, kn: DATA.supply.program.KOSPI.non_arbitrage, kt: DATA.supply.program.KOSPI.total,
    qa: DATA.supply.program.KOSDAQ.arbitrage, qn: DATA.supply.program.KOSDAQ.non_arbitrage, qt: DATA.supply.program.KOSDAQ.total
  };
  var setP = function (ka, kn, qa, qn) {
    DATA.supply.program.KOSPI.arbitrage = ka; DATA.supply.program.KOSPI.non_arbitrage = kn;
    DATA.supply.program.KOSPI.total = ka + kn;
    DATA.supply.program.KOSDAQ.arbitrage = qa; DATA.supply.program.KOSDAQ.non_arbitrage = qn;
    DATA.supply.program.KOSDAQ.total = qa + qn;
    reP();
  };
  setP(120, -3000, -20, -600);
  out.prog.casePassive = pb().indexOf('패시브·바스켓 이탈') >= 0 && /class="prog-verdict sell"/.test(pb());
  setP(2400, -120, 300, -40);
  out.prog.caseBasis = pb().indexOf('단기 베이시스 차익 유입') >= 0 && /class="prog-verdict neutral"/.test(pb());
  setP(-800, 4200, -60, 500);
  out.prog.caseDemand = pb().indexOf('차익 매도 물량을 흡수') >= 0 && /class="prog-verdict buy"/.test(pb());
  setP(80, 90, -10, 20);
  out.prog.caseNeutral = pb().indexOf('프로그램만으로는 방향을 정하기 어렵습니다') >= 0 && /class="prog-verdict neutral"/.test(pb());
  DATA.supply.program.KOSPI.arbitrage = bakP.ka; DATA.supply.program.KOSPI.non_arbitrage = bakP.kn;
  DATA.supply.program.KOSPI.total = bakP.kt;
  DATA.supply.program.KOSDAQ.arbitrage = bakP.qa; DATA.supply.program.KOSDAQ.non_arbitrage = bakP.qn;
  DATA.supply.program.KOSDAQ.total = bakP.qt;
  reP();
  out.prog.restored = pb().indexOf('실수요 유입 우위') >= 0;
} catch (e) { out.errors.push('prog: ' + (e && e.stack ? e.stack : e)); }

// ---- 📉 유동성 탭: 시총 대비 예탁금·신용잔고 비중 시계열(일·주·월·분기·연) ----
// ---- 업종·테마 트리맵: 숨은 탭(폭 0)에서 먼저 그려도 깨지지 않는지 ----
out.sectors.reflow = {};
try {
  var __hmHost = __els['#sectorThemes'];
  var __keepW = __hmHost.clientWidth;
  __hmHost.clientWidth = 0;
  __sc2.setSectorView('industries');
  out.sectors.reflow.skipHidden = ((__hmHost._html || '').match(/class="hm-tile/g) || []).length === 0;
  __hmHost.clientWidth = 390;
  __sc2.setSectorView('industries');
  var __h2 = __hmHost._html || '';
  var __tileRe = /style="left:([\d.]+)px;top:([\d.]+)px;width:([\d.]+)px;height:([\d.]+)px"/g, __tm;
  var __outside = 0, __tcount = 0, __boxArea = 0;
  while ((__tm = __tileRe.exec(__h2))) {
    __tcount++;
    var __x = +__tm[1], __y = +__tm[2], __w = +__tm[3], __h = +__tm[4];
    if (__x + __w > 370 || __y + __h > 600) __outside++;
    __boxArea += __w * __h;
  }
  out.sectors.reflow.tiles = (__h2.match(/class="hm-tile/g) || []).length;
  out.sectors.reflow.insideTiles = __tcount;
  out.sectors.reflow.outside = __outside;
  out.sectors.reflow.area = Math.round(__boxArea);
  out.sectors.reflow.mobileLimit = out.sectors.reflow.tiles <= 24;
  __hmHost.clientWidth = __keepW;
  __sc2.setSectorView('industries');
} catch (e) { out.errors.push('sectors reflow: ' + e); }

out.krr = {};
try {
  var lqTab = __tabEls.filter(function (t) { return t.getAttribute('data-tab') === 'liquidity'; })[0];
  if (lqTab && lqTab._h && lqTab._h.click) lqTab._h.click();
  var krr = function () { return (__els['#krrHost'] || {})._html || ''; };
  var rowsOf = function (h) { var b = (h.match(/<tbody>([\s\S]*?)<\/tbody>/) || [])[1] || ''; return (b.match(/<tr/g) || []).length; };
  out.krr.inBody = (__els['#liquidityBody'] || {})._html.indexOf('krrHost') >= 0;
  out.krr.head = krr().indexOf('시가총액 대비 고객예탁금·신용잔고 비중') >= 0;
  out.krr.segs = (krr().match(/data-krr="/g) || []).length;
  out.krr.segLabels = ['일', '주', '월', '분기', '연'].filter(function (lb) {
    return krr().indexOf('>' + lb + '</button>') >= 0;
  }).length;
  out.krr.chart = krr().indexOf('class="krr-chart"') >= 0
    && (krr().match(/class="krr-line acc"/g) || []).length === 1
    && (krr().match(/class="krr-line warn"/g) || []).length === 1;
  var pts = (krr().match(/class="krr-line acc" points="([^"]*)"/) || [])[1] || '';
  out.krr.points = pts ? pts.split(' ').length : 0;
  out.krr.dots = (krr().match(/class="krr-last/g) || []).length;
  out.krr.hit = krr().indexOf('class="krr-hit"') >= 0;
  out.krr.kpis = (krr().match(/class="krr-kpi /g) || []).length;
  out.krr.kpiVals = (krr().match(/class="krr-kpi-val">([\d.]+)<small>%<\/small>/g) || []).length;
  out.krr.rowsDaily = rowsOf(krr());
  out.krr.tableCols = (krr().match(/<th>/g) || []).length;
  out.krr.legend = (krr().match(/krr-legend-item/g) || []).length;
  out.krr.basisFold = krr().indexOf('시총 대비 비중 기준·한계') >= 0
    && krr().indexOf('코스피·코스닥 상장 보통주 시가총액 합계') >= 0;
  out.krr.bad = /undefined|NaN/.test(krr());
  // 주기 전환 — 연 단위는 20~30개, 월 단위는 그보다 촘촘해야 한다
  var click = function (id) {
    var b = parseEls('[data-krr]', krr()).filter(function (x) { return x.getAttribute('data-krr') === id; })[0];
    if (b && b._h && b._h.click) b._h.click();
  };
  click('yearly');
  out.krr.rowsYearly = rowsOf(krr());
  out.krr.yearlyOn = /class="krr-seg-btn on" role="tab" data-krr="yearly"/.test(krr()) || krr().indexOf('data-krr="yearly" aria-selected="true"') >= 0;
  out.krr.yearlyLabel = /<td class="krr-d">(19|20)\d\d<\/td>/.test(krr());
  click('monthly');
  out.krr.rowsMonthly = rowsOf(krr());
  out.krr.monthlyLabel = /<td class="krr-d">(19|20)\d\d\.\d\d<\/td>/.test(krr());
  click('weekly');
  out.krr.rowsWeekly = rowsOf(krr());
  click('quarterly');
  out.krr.rowsQuarterly = rowsOf(krr());
  click('daily');
  out.krr.rowsBackDaily = rowsOf(krr());
  out.krr.windowNote = krr().indexOf('기간 말 잔고/종가 기준') >= 0;
  // 💡 시총 대비 비중 차트 해석 박스 — 주기마다 그 주기의 실제 수치로 다시 쓴다
  out.krr.insight = {};
  out.krr.insight.card = krr().indexOf('class="chart-insight') >= 0 && krr().indexOf('💡') >= 0;
  out.krr.insight.title = krr().indexOf('이 차트가 말하는 의미') >= 0;
  out.krr.insight.lines = ciLines(krr());
  out.krr.insight.indices = krr().indexOf('예탁금−신용 격차') >= 0 && krr().indexOf('반대매매') >= 0;
  out.krr.insight.bad = /\bundefined\b|\bNaN\b/.test(ciOf(krr()));
  var __krrCiDaily = ciOf(krr());
  click('yearly');
  var __krrCiYearly = ciOf(krr());
  click('monthly');
  var __krrCiMonthly = ciOf(krr());
  click('daily');
  out.krr.insight.switch = {
    daily: __krrCiDaily.length, yearly: __krrCiYearly.length, monthly: __krrCiMonthly.length,
    changed: __krrCiDaily !== __krrCiYearly && __krrCiYearly !== __krrCiMonthly
      && __krrCiDaily !== __krrCiMonthly
  };
  out.krr.insight.yearlyWord = __krrCiYearly.indexOf('년') >= 0;
} catch (e) { out.errors.push('krr: ' + (e && e.stack ? e.stack : e)); }

out.errors = out.errors.concat(__errors);
JSON.stringify(out);

"""


def tree_between(v, lo, hi) -> bool:
    try:
        return lo <= float(v) <= hi
    except (TypeError, ValueError):
        return False


# --------------------------------------------------------------------------------------
# 실브라우저 확인(선택) — CSS 레이아웃은 quickjs 스텁으로 잴 수 없어 Chromium 으로 직접 잰다.
#   · 390px·360px 폭에서 상단 메뉴 10개가 스크롤 없이 5열 × 2줄로 다 들어오는지
#   · 업종·테마 히트맵 타일이 상자 안에서 겹치지 않고 시총 비중대로 놓이는지
#   · 헤더 공유 버튼이 좁은 화면에서도 넘치지 않고, 눌렀을 때 메뉴·링크 복사가 도는지
# playwright/chromium 이 없는 환경에서는 SKIP 으로 넘어간다(다른 점검은 그대로 수행).
# --------------------------------------------------------------------------------------

import functools
import http.server
import os as _os
import threading


def _chromium_env() -> None:
    """chromium 이 필요로 하는 라이브러리가 작업공간 캐시에만 있을 때 경로를 잡아 준다."""
    cand = "/workspace/.cache/chlibs/root/usr/lib/x86_64-linux-gnu"
    if _os.path.isdir(cand):
        cur = _os.environ.get("LD_LIBRARY_PATH", "")
        if cand not in cur:
            _os.environ["LD_LIBRARY_PATH"] = cand + (":" + cur if cur else "")


def browser_checks(expect_top: str, expect_top_weight: float):
    """(이름, 통과) 목록을 돌려준다. 브라우저가 없으면 None."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    _chromium_env()

    root_abs = _os.path.abspath(ROOT)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root_abs)

    class _Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):  # noqa: D401 — 점검 중 서버 로그는 감춘다
            return

    quiet = functools.partial(_Quiet, directory=root_abs)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), quiet)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    out: List[Tuple[str, bool]] = []

    # 상단 메뉴 8개 + 하위 탭 — 화면(탭) 하나를 열려면 그 묶음 메뉴를 먼저 누르고,
    # 묶인 화면이면 하위 탭을 이어서 누른다. (2026-12-06 메뉴 통합)
    VIEW_GROUPS = {
        "indices": ("indices", None),
        "decision": ("decision", None),
        "reversal": ("trend", None),
        "supply": ("trend", "supply"),
        "liquidity": ("trend", "liquidity"),
        "bonds": ("trend", "bonds"),
        "screener": ("discovery", None),
        "daytrading": ("discovery", "daytrading"),
        "rising": ("discovery", "rising"),
        "vcp": ("discovery", "vcp"),
        "etfall": ("discovery", "etfall"),
        "chart": ("analysis", None),
        "company": ("analysis", "company"),
        "report": ("analysis", "report"),
        "portfolio": ("portfolio", None),
        "paper": ("paper", None),
        # 🪙 금·환율·채권은 버튼 id 가 tab-metals, 묶음 키는 assets 다 — 하위 탭 그룹은 버튼의 data-group 에서 읽는다.
        "metals": ("metals", "metals"),
        "fx": ("metals", "fx"),
        "bondinvest": ("metals", "bondinvest"),
    }

    def goto_view(pg, view: str, timeout: int = 8000):
        """탭(화면) 하나를 연다 — 묶음 메뉴 → 하위 탭 순서. 실패하면 False."""
        group, sub = VIEW_GROUPS.get(view, (view, None))
        try:
            btn = pg.locator("#tab-" + group).first
            btn.click(timeout=timeout)
            if sub:
                # 하위 탭 묶음 이름은 대메뉴 버튼의 data-group 을 따른다(예: tab-metals → assets).
                gkey = btn.get_attribute("data-group") or group
                pg.locator('.subnav[data-group="%s"] .subtab[data-tab="%s"]' % (gkey, sub)).first.click(timeout=timeout)
            pg.wait_for_timeout(150)
            return True
        except Exception:
            return False

    def insight_probe(pg, card_sel: str):
        """카드 안의 💡 해석 박스를 실제 브라우저에서 잰다(줄 수·넘침·undefined)."""
        return pg.evaluate("""(sel) => {
          const card = document.querySelector(sel);
          if (!card) return { found: false, why: 'no card' };
          const ci = card.querySelector('.chart-insight');
          if (!ci) return { found: false, why: 'no insight' };
          const r = ci.getBoundingClientRect(), cr = card.getBoundingClientRect();
          const tag = ci.querySelector('.ci-tag');
          return { found: true, lines: ci.querySelectorAll('.ci-lines li').length,
                   title: (ci.querySelector('.ci-title') || {}).textContent || '',
                   tag: tag ? tag.textContent : '',
                   text: (ci.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 220),
                   ciW: r.width, cardW: cr.width,
                   over: r.right > cr.right + 1 || r.left < cr.left - 1,
                   docW: document.documentElement.scrollWidth, vw: innerWidth,
                   bad: /undefined|NaN/.test(ci.innerText || '') };
        }""", card_sel)

    TAB_JS = r"""
    () => {
      const nav = document.querySelector('.tabs');
      const tabs = [...nav.querySelectorAll('.tab')];
      const boxes = tabs.map(t => t.getBoundingClientRect());
      const tops = [...new Set(boxes.map(b => Math.round(b.top)))];
      const svg = nav.scrollWidth, cv = nav.clientWidth;
      const clipped = tabs.filter(t => t.scrollWidth > t.clientWidth + 1)
                          .map(t => t.getAttribute('data-tab'));
      const wrapped = tabs.filter(t => {
        const s = t.querySelector('.t-short');
        if (!s) return false;
        const r = s.getBoundingClientRect();
        const lh = parseFloat(getComputedStyle(s).lineHeight) || 0;
        return lh > 0 && r.height > lh * 1.4;
      }).map(t => t.getAttribute('data-tab'));
      const perRow = {};
      boxes.forEach((b, i) => { const k = Math.round(b.top); perRow[k] = (perRow[k] || 0) + 1; });
      return {
        vw: innerWidth, count: tabs.length, rows: tops.length,
        perRow: Object.values(perRow),
        minLeft: Math.min(...boxes.map(b => b.left)),
        maxRight: Math.max(...boxes.map(b => b.right)),
        navScrollW: svg, navClientW: cv,
        docScrollW: document.documentElement.scrollWidth,
        clipped, wrapped,
        label: tabs[tabs.length - 1].innerText.trim()
      };
    }
    """

    MX_JS = r"""
    () => {
      const card = document.querySelector('.mx-card');
      const svg = document.querySelector('.mx-chart');
      if (!card || !svg) return null;
      const cr = card.getBoundingClientRect(), sr = svg.getBoundingClientRect();
      const kp = document.querySelector('.mx-kpis');
      const segs = [...document.querySelectorAll('[data-mx]')];
      const lines = [...document.querySelectorAll('.mx-chart .mx-line')];
      return {
        vw: innerWidth, docW: document.documentElement.scrollWidth,
        cardW: cr.width, cardRight: cr.right, svgW: sr.width, svgH: sr.height,
        segs: segs.map(b => b.getAttribute('data-mx')),
        segLabel: segs.map(b => b.textContent.trim()),
        on: segs.filter(b => b.classList.contains('on')).map(b => b.getAttribute('data-mx')),
        segNowrap: segs.every(b => getComputedStyle(b).whiteSpace === 'nowrap'),
        segRows: [...new Set(segs.map(b => Math.round(b.getBoundingClientRect().top)))].length,
        lines: lines.length, paths: lines.map(p => (p.getAttribute('d') || '').slice(0, 1)),
        badPath: lines.filter(p => /NaN|undefined|null/.test(p.getAttribute('d') || '')).length,
        kpis: document.querySelectorAll('.mx-kpi').length,
        kpiCols: kp ? getComputedStyle(kp).gridTemplateColumns.split(' ').length : 0,
        legend: document.querySelectorAll('[data-mxleg]').length,
        legendOff: document.querySelectorAll('[data-mxleg].off').length,
        rows: document.querySelectorAll('.mx-table tbody tr').length,
        first: (document.querySelector('.mx-table tbody tr td') || {}).textContent || '',
        cols: document.querySelectorAll('.mx-table thead th').length,
        bad: /\bundefined\b|\bNaN\b/.test(card.innerHTML),
        tip: !!document.querySelector('.mx-tip')
      };
    }
    """

    US_JS = r"""
    () => {
      const card = document.querySelector('.us-card');
      const svg = document.querySelector('.us-chart');
      if (!card || !svg) return null;
      const cr = card.getBoundingClientRect(), sr = svg.getBoundingClientRect();
      const kp = document.querySelector('.us-kpis');
      const segs = [...document.querySelectorAll('[data-us]')];
      const lines = [...document.querySelectorAll('.us-chart .us-line')];
      const modes = [...document.querySelectorAll('[data-usmode]')];
      return {
        vw: innerWidth, docW: document.documentElement.scrollWidth,
        cardW: cr.width, cardRight: cr.right, svgW: sr.width, svgH: sr.height,
        segs: segs.map(b => b.getAttribute('data-us')),
        segLabel: segs.map(b => b.textContent.trim()),
        on: segs.filter(b => b.classList.contains('on')).map(b => b.getAttribute('data-us')),
        segNowrap: segs.every(b => getComputedStyle(b).whiteSpace === 'nowrap'),
        segRows: [...new Set(segs.map(b => Math.round(b.getBoundingClientRect().top)))].length,
        modes: modes.map(b => b.getAttribute('data-usmode')),
        modeOn: modes.filter(b => b.classList.contains('on')).map(b => b.getAttribute('data-usmode')),
        lines: lines.length, paths: lines.map(p => (p.getAttribute('d') || '').slice(0, 1)),
        badPath: lines.filter(p => /NaN|undefined|null/.test(p.getAttribute('d') || '')).length,
        bands: document.querySelectorAll('.us-inv-band').length,
        invLabels: document.querySelectorAll('.us-inv-lab').length,
        zero: !!document.querySelector('.us-zero'),
        kpis: document.querySelectorAll('.us-kpi').length,
        kpiCols: kp ? getComputedStyle(kp).gridTemplateColumns.split(' ').length : 0,
        badges: [...document.querySelectorAll('.us-badge')].map(b => b.textContent.trim()),
        legend: document.querySelectorAll('[data-usleg]').length,
        legendOff: document.querySelectorAll('[data-usleg].off').length,
        rows: document.querySelectorAll('.us-table tbody tr').length,
        first: (document.querySelector('.us-table tbody tr td') || {}).textContent || '',
        cols: document.querySelectorAll('.us-table thead th').length,
        statuses: [...document.querySelectorAll('.us-table td.us-st')].slice(0, 4).map(t => t.textContent.trim()),
        bad: /\bundefined\b|\bNaN\b/.test(card.innerHTML),
        tip: !!document.querySelector('.us-tip')
      };
    }
    """

    FED_JS = r"""
    () => {
      const card = document.querySelector('.fed-card');
      const svg = document.querySelector('.fed-chart');
      if (!card || !svg) return null;
      const cr = card.getBoundingClientRect(), sr = svg.getBoundingClientRect();
      const kp = document.querySelector('.fed-kpis');
      const segs = [...document.querySelectorAll('[data-fedspan]')];
      const lines = [...document.querySelectorAll('.fed-chart .fed-seq')];
      const modes = [...document.querySelectorAll('[data-fedmode]')];
      const line = document.querySelector('.fed-line');
      return {
        vw: innerWidth, docW: document.documentElement.scrollWidth,
        cardW: cr.width, cardRight: cr.right, svgW: sr.width, svgH: sr.height,
        segs: segs.map(b => b.getAttribute('data-fedspan')),
        segLabel: segs.map(b => b.textContent.trim()),
        on: segs.filter(b => b.classList.contains('on')).map(b => b.getAttribute('data-fedspan')),
        segNowrap: segs.every(b => getComputedStyle(b).whiteSpace === 'nowrap'),
        segRows: [...new Set(segs.map(b => Math.round(b.getBoundingClientRect().top)))].length,
        modes: modes.map(b => b.getAttribute('data-fedmode')),
        lines: lines.length, paths: lines.map(p => (p.getAttribute('d') || '').slice(0, 1)),
        badPath: lines.filter(p => /NaN|undefined|null/.test(p.getAttribute('d') || '')).length,
        band: document.querySelectorAll('.fed-band').length,
        step: document.querySelectorAll('.fed-seq.rate').length,
        kpis: document.querySelectorAll('.fed-kpi').length,
        kpiCols: kp ? getComputedStyle(kp).gridTemplateColumns.split(' ').length : 0,
        legs: document.querySelectorAll('[data-fedleg]').length,
        rows: document.querySelectorAll('.fed-table tbody tr').length,
        cols: document.querySelectorAll('.fed-table thead th').length,
        lineTxt: line ? (line.innerText || '').replace(/\s+/g, ' ').trim() : '',
        rangeTxt: (card.querySelector('.block-title .hint') || {}).textContent || '',
        gapBadges: document.querySelectorAll('.fed-gap.above, .fed-gap.below, .fed-gap.bal').length,
        bannerOver: line ? line.getBoundingClientRect().right > cr.right + 1 : false,
        bad: /\bundefined\b|\bNaN\b/.test(card.innerHTML),
        tip: !!document.querySelector('.fed-tip')
      };
    }
    """

    HEAT_JS = r"""
    () => {
      const map = document.querySelector('#sectorMap');
      const mr = map.getBoundingClientRect();
      const els = [...map.querySelectorAll('.hm-tile')];
      const tiles = els.map(t => {
        const r = t.getBoundingClientRect();
        const chg = t.querySelector('.hm-chg');
        return { name: t.getAttribute('data-sector'), x: r.left, y: r.top, w: r.width, h: r.height,
                 cls: t.className, chg: chg ? chg.textContent : '' };
      });
      let ov = 0, outside = 0, area = 0;
      tiles.forEach((a, i) => {
        area += a.w * a.h;
        if (a.x < mr.left - 0.6 || a.y < mr.top - 0.6 ||
            a.x + a.w > mr.right + 0.6 || a.y + a.h > mr.bottom + 0.6) outside++;
        tiles.forEach((b, j) => {
          if (j <= i) return;
          const ix = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
          const iy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
          if (ix * iy > 2) ov++;
        });
      });
      const big = tiles.slice().sort((a, b) => b.w * b.h - a.w * a.h)[0] || null;
      let bigText = null;
      if (big) {
        const el = els.filter(e => e.getAttribute('data-sector') === big.name)[0];
        const nm = el ? el.querySelector('.hm-name') : null;
        bigText = {
          name: big.name,
          hasName: !!nm,
          nameFits: nm ? (nm.scrollWidth <= nm.clientWidth + 1) : false,
          chg: big.chg
        };
      }
      const tabs = [...document.querySelectorAll('[data-hmview]')].map(b => ({
        key: b.getAttribute('data-hmview'), on: b.classList.contains('is-on'), box: b.getBoundingClientRect().width
      }));
      return {
        mapW: mr.width, mapH: mr.height, count: tiles.length,
        area, mapArea: mr.width * mr.height,
        overlap: ov, outside,
        minTile: Math.min(...tiles.map(t => Math.min(t.w, t.h))),
        up: tiles.filter(t => /hm-up/.test(t.cls)).length,
        down: tiles.filter(t => /hm-down/.test(t.cls)).length,
        flat: tiles.filter(t => /hm-flat/.test(t.cls)).length,
        bigText, tabs,
        colorSample: (els.filter(t => /hm-up[1-4]/.test(t.className))[0] || {}).className || ''
      };
    }
    """

    STOCK_JS = r"""
    () => {
      const box = document.querySelector('#sectorDetail');
      const rows = [...box.querySelectorAll('.hm-stk-row')];
      const list = box.querySelector('.hm-stk-list');
      const br = box.getBoundingClientRect();
      const lr = list ? list.getBoundingClientRect() : { width: 0 };
      let over = 0;
      rows.forEach(r => {
        const rr = r.getBoundingClientRect();
        if (rr.right > br.right + 0.6 || rr.left < br.left - 0.6) over++;
      });
      const prices = rows.filter(r => r.querySelector('.hm-stk-p')).length;
      const pcts = rows.filter(r => r.querySelector('.hm-stk-c')).length;
      const firstCap = rows[0] ? rows[0].textContent.trim().slice(0, 18) : '';
      const chgBtn = [...box.querySelectorAll('[data-hmsort]')].filter(b => b.getAttribute('data-hmsort') === 'chg')[0];
      let firstChg = '', chgDesc = false;
      if (chgBtn) {
        chgBtn.click();
        const rows2 = [...box.querySelectorAll('.hm-stk-row')];
        firstChg = rows2[0] ? rows2[0].textContent.trim().slice(0, 18) : '';
        const vals = rows2.map(r => {
          const e = r.querySelector('.hm-stk-c');
          if (!e) return NaN;
          const t = e.textContent;
          const v = parseFloat(t.replace(/[^\d.]/g, ''));
          return /^[-\u2013]/.test(t) ? -v : v;
        }).filter(v => !isNaN(v));
        chgDesc = vals.length > 3 && vals.slice(0, -1).every((v, i) => v >= vals[i + 1]);
        const capBtn = [...box.querySelectorAll('[data-hmsort]')].filter(b => b.getAttribute('data-hmsort') === 'cap')[0];
        if (capBtn) capBtn.click();          // 원래 정렬로 되돌린다
      }
      const more = box.querySelector('[data-hmmore]');
      const moreTxt = more ? more.textContent.trim() : '';
      if (more) more.click();
      const rowsAll = box.querySelectorAll('.hm-stk-row').length;
      const scrollY = (() => {
        const l = box.querySelector('.hm-stk-list');
        return l ? getComputedStyle(l).overflowY : '';
      })();
      return {
        rows: rows.length, prices, pcts, over,
        listW: lr.width, boxW: br.width, docScrollW: document.documentElement.scrollWidth,
        firstCap, firstChg, chgDesc, moreTxt, rowsAll, scrollY,
        sortedOn: !!chgBtn
      };
    }
    """

    HEADER_JS = r"""
    () => {
      const rc = (el) => { const b = el.getBoundingClientRect();
        return {x: b.x, y: b.y, w: b.width, h: b.height, right: b.right, bottom: b.bottom}; };
      const tb = document.querySelector('.topbar');
      const tbr = rc(tb);
      const brand = rc(document.querySelector('.brand'));
      const pill = rc(document.querySelector('#asofPill'));
      const h1 = document.querySelector('.brand-text h1');
      const rg = document.createRange(); rg.selectNodeContents(h1);
      const hb = rg.getBoundingClientRect();
      const h1r = {x: hb.x, y: hb.y, w: hb.width, h: hb.height, right: hb.right, bottom: hb.bottom};
      const btns = ['#rtBtn', '#reloadBtn', '#themeBtn', '#shareBtn']
        .map(s => document.querySelector(s)).filter(Boolean).map(rc);
      const all = [h1r, pill].concat(btns);
      let overlap = 0; const pairs = [];
      for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
        const a = all[i], c = all[j];
        if (!(a.right <= c.x + 0.5 || c.right <= a.x + 0.5 || a.bottom <= c.y + 0.5 || c.bottom <= a.y + 0.5)) {
          overlap++; pairs.push([i, j]);
        }
      }
      let outside = 0;
      all.forEach(a => { if (a.x < tbr.x - 0.5 || a.right > tbr.right + 0.5 ||
                            a.y < tbr.y - 0.5 || a.bottom > tbr.bottom + 0.5) outside++; });
      const meta = document.querySelector('#metaLine');
      return {
        vw: innerWidth, topbarH: tbr.h, topbarBottom: tbr.bottom, btnRight: btns.length ? btns[btns.length - 1].right : 0,
        btnW: btns.length ? btns[0].w : 0, btnCount: btns.length, brandW: brand.w,
        overlap: overlap, pairs: pairs, outside: outside,
        h1Text: (h1.textContent || '').trim(), h1Right: h1r.right, h1Bottom: h1r.bottom,
        h1Clip: h1.scrollWidth > h1.clientWidth + 1,
        pillTop: pill.y, pillRight: pill.right, pillBottom: pill.bottom,
        twoRows: pill.y >= h1r.bottom - 0.5 && pill.bottom <= tbr.bottom + 0.5 && pill.y > h1r.y,
        docScrollW: document.documentElement.scrollWidth,
        metaClip: meta ? (meta.scrollWidth > meta.clientWidth + 1) : false
      };
    }
    """

    # 탭 전환·뒤로 가기 뒤에 본문 제목이 고정 띠(헤더 + 탭 바)에 가려지는지 잰다.
    BODY_JS = r"""
    () => {
      const tabs = document.querySelector('.tabs').getBoundingClientRect();
      const on = document.querySelector('.panel:not([hidden])');
      const head = on ? on.querySelector('h2') : null;
      const hb = head ? head.getBoundingClientRect() : null;
      const first = on ? on.querySelector('.card, .market-strip, .panel-head') : null;
      const fb = first ? first.getBoundingClientRect() : null;
      return { scrollY: Math.round(window.scrollY), tab: on ? on.id : '',
               h2: head ? (head.textContent || '').trim() : '',
               headTop: hb ? Math.round(hb.top) : null,
               firstTop: fb ? Math.round(fb.top) : null,
               tabsBottom: Math.round(tabs.bottom) };
    }
    """


    # 💸 지수 탭 4단 Money Flow — 화면 직전에 끼워 넣은 숫자만 읽는다(접힌 안내문 없음)
    MF_JS = r"""
    () => {
      const qa = (s, r) => [...(r || document).querySelectorAll(s)];
      const mf = document.querySelector('#moneyFlow');
      if (!mf) return { steps: 0 };
      let over = 0;
      qa('*', mf).forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && (r.right > document.documentElement.clientWidth + 1.5 || r.left < -1.5)) over++;
      });
      const d = document.querySelector('#indexMore');
      return {
        steps: qa('.mf-step', mf).length, regions: qa('.mf-region', mf).length,
        fx: qa('.mf-fxrow .mf-kv', mf).length, metrics: qa('.mf-metric', mf).length,
        secIn: qa('.mf-sec-col.in .mf-sec-row', mf).length, secOut: qa('.mf-sec-col.out .mf-sec-row', mf).length,
        picks: qa('.mf-pick', mf).length, fxtag: (mf.querySelector('.mf-fxtag') || {}).innerText || '',
        moreOpen: d ? d.open : null, over: over,
        docW: document.documentElement.scrollWidth, bad: /\bundefined\b|\bNaN\b/.test(mf.innerText)
      };
    }
    """

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()

            # (1) 모바일 메뉴 5×2 · (2) 헤더 공유 · (3) 히트맵
            for w, h in ((390, 844), (360, 800)):
                ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2,
                                          is_mobile=True, has_touch=True)
                pg = ctx.new_page()
                pg.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                pg.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                t = pg.evaluate(TAB_JS)
                hd = pg.evaluate(HEADER_JS)
                out += [
                    (f"{w}px 메인 메뉴 8개 전부 뷰포트 안(좌 {t['minLeft']:.0f}·우 {t['maxRight']:.0f} ≤ {t['vw']})",
                     t["count"] == 8 and t["minLeft"] >= 0 and t["maxRight"] <= t["vw"] + 0.5),
                    (f"{w}px 메인 메뉴 4+4 그리드 두 줄", t["rows"] == 2 and t["perRow"] == [4, 4]),
                    (f"{w}px 메뉴 가로 스크롤 없음(scrollWidth {t['navScrollW']:.0f} = clientWidth {t['navClientW']:.0f})",
                     t["navScrollW"] <= t["navClientW"] + 1 and t["docScrollW"] <= w + 1),
                    (f"{w}px 메뉴 글자 잘림·줄바꿈 없음", not t["clipped"] and not t["wrapped"]),
                    (f"{w}px 헤더 2단(높이 {hd['topbarH']:.0f}px · 배지 아래줄 {hd['twoRows']} · 제목·배지·버튼 겹침 {hd['overlap']}) · 문서 폭 {hd['docScrollW']}",
                     hd["topbarH"] <= 96 and hd["docScrollW"] <= w + 1 and hd["twoRows"] and hd["overlap"] == 0),
                    (f"{w}px 공유 버튼 헤더 안에 들어옴(우단 {hd['btnRight']:.0f} ≤ {hd['vw']})",
                     hd["btnRight"] <= hd["vw"] + 0.5 and hd["btnW"] >= 28),
                ]
                hm = pg.evaluate(HEAT_JS)
                out += [
                    (f"{w}px 히트맵 타일 {hm['count']}개 · 상자 넘침 {hm['outside']} · 겹침 {hm['overlap']}",
                     hm["count"] >= 20 and hm["outside"] == 0 and hm["overlap"] == 0),
                    (f"{w}px 히트맵이 상자를 채움(타일 간격 1px 제외 {hm['area'] / hm['mapArea'] * 100:.1f}%)",
                     hm["area"] / hm["mapArea"] >= 0.88),
                    (f"{w}px 히트맵 상승·하락 색 공존(상승 {hm['up']} · 하락 {hm['down']} · 보합 {hm['flat']})",
                     hm["up"] > 0 and hm["down"] > 0),
                    (f"{w}px 가장 큰 타일 = 시총 1위 '{expect_top}' · 이름·등락률 표시",
                     bool(hm["bigText"]) and hm["bigText"]["name"] == expect_top
                     and hm["bigText"]["hasName"] and hm["bigText"]["nameFits"]),
                    (f"{w}px 업종/테마 전환 버튼 2개", len(hm["tabs"]) == 2 and hm["tabs"][0]["on"]),
                ]
                # 💸 지수 탭 4단 Money Flow(글로벌 → 큰손 → 업종 → 종목) — 첫 화면에는 4단계만, 기존 상세는 접힘
                mf = pg.evaluate(MF_JS)
                out += [
                    (f"{w}px 💸 Money Flow 4단계 카드 {mf['steps']}개 · 자세히 보기 접힘 {mf['moreOpen']} · 넘침 {mf['over']} · 문서 {mf['docW']} ≤ {w}",
                     mf["steps"] == 4 and mf["moreOpen"] is False and mf["over"] == 0
                     and mf["docW"] <= w + 1 and not mf["bad"]),
                    (f"{w}px 💸 Money Flow 1단계 국가 {mf['regions']}·환율 {mf['fx']}·태그 {'O' if mf['fxtag'] else 'X'} · 2단계 지표 {mf['metrics']} · 업종 {mf['secIn']}+{mf['secOut']} · 종목 {mf['picks']}",
                     mf["regions"] == 4 and mf["fx"] == 3 and bool(mf["fxtag"]) and mf["metrics"] == 5
                     and mf["secIn"] == 3 and mf["secOut"] == 3 and mf["picks"] == 3),
                ]

                # 큐브를 누르면 아래 상세에 소속 종목 리스트(현재가·등락률)가 붙는다
                pg.locator("#sectorMap .hm-tile").first.click()
                pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=20000)
                st = pg.evaluate(STOCK_JS)
                out += [
                    (f"{w}px 큐브 클릭 → 소속 종목 {st['rows']}줄(현재가 {st['prices']}·등락률 {st['pcts']})",
                     st["rows"] >= 20 and st["prices"] >= 20 and st["pcts"] >= 20),
                    (f"{w}px 소속 종목 가로 넘침 없음(목록 {st['listW']:.0f} ≤ 상세 {st['boxW']:.0f} · 문서 {st['docScrollW']})",
                     st["over"] == 0 and st["listW"] <= st["boxW"] + 0.6 and st["docScrollW"] <= w + 1),
                    (f"{w}px 소속 종목 정렬 전환(시총순 '{(st['firstCap'] or '')[:10]}' → 등락률순 '{(st['firstChg'] or '')[:10]}')",
                     st["sortedOn"] and bool(st["firstCap"]) and st["firstCap"] != st["firstChg"] and st["chgDesc"]),
                    (f"{w}px 소속 종목 전체 보기('{st['moreTxt']}' → {st['rowsAll']}줄·스크롤 {st['scrollY']})",
                     st["rowsAll"] > st["rows"] and st["scrollY"] in ("auto", "scroll")),
                ]
                pg.locator("#sectorDetail").scroll_into_view_if_needed()

                # 공유 메뉴: 열림 → 링크 복사 → 페이스북/X 주소
                pg.click("#shareBtn")
                m = pg.evaluate("""() => {
                  const menu = document.querySelector('#shareMenu');
                  const r = menu.getBoundingClientRect();
                  const items = [...menu.querySelectorAll('[data-share]')].filter(b => !b.hidden);
                  return { open: !menu.hidden, items: items.map(b => b.getAttribute('data-share')),
                           right: r.right, left: r.left, vw: innerWidth,
                           labels: items.map(b => b.textContent.trim()) };
                }""")
                out += [
                    (f"{w}px 공유 버튼 → 메뉴 열림 · 항목 {len(m['items'])}개",
                     m["open"] and len(m["items"]) >= 3 and m["left"] >= 0 and m["right"] <= m["vw"] + 0.5),
                ]
                pg.evaluate("""() => {
                  navigator.clipboard.writeText = () => Promise.resolve();   // 클립보드 권한 없이도 흐름 확인
                  window.__opened = [];
                  window.open = (u) => { window.__opened.push(u); return { focus: function(){} }; };
                }""")
                pg.click('[data-share="copy"]')
                toast = pg.evaluate("""() => {
                  const t = document.querySelector('#toast');
                  return { hidden: t.hidden, text: t.textContent, on: t.classList.contains('is-on') };
                }""")
                pg.click("#shareBtn")
                pg.click('[data-share="facebook"]')
                pg.click("#shareBtn")
                pg.click('[data-share="x"]')
                urls = pg.evaluate("() => window.__opened")
                out += [
                    (f"{w}px 링크 복사 → 토스트 '{toast['text']}'", (not toast["hidden"]) and "복사" in toast["text"]),
                    (f"{w}px 페이스북·X 공유 주소 생성(현재 탭 링크 포함)", any("facebook.com/sharer" in u for u in urls)
                     and any("twitter.com/intent/tweet" in u for u in urls)
                     and any("kbman0147.github.io%2Fk0147" in u for u in urls)),
                ]

                # (4-b) 🏦 채권 탭 — 국고채금리·물가·유가·시총 장기 시계열(월 기본)
                goto_view(pg, 'bonds')
                pg.wait_for_selector('.mx-chart', timeout=30000)
                pg.wait_for_timeout(200)
                mxm = pg.evaluate(MX_JS) or {}
                out += [
                    (f"{w}px 시계열 카드: 선 {mxm.get('lines')}개 · KPI {mxm.get('kpis')}개 · 범례 {mxm.get('legend')}개",
                     mxm.get("lines") == 5 and mxm.get("kpis") == 5 and mxm.get("legend") == 5
                     and not mxm.get("bad") and mxm.get("badPath") == 0),
                    (f"{w}px 시계열 카드 가로 넘침 없음(카드 {mxm.get('cardW', 0):.0f} ≤ 화면 {mxm.get('vw')} · 문서 {mxm.get('docW')})",
                     (mxm.get("cardRight") or 0) <= (mxm.get("vw") or 0) + 0.5
                     and (mxm.get("docW") or 0) <= (mxm.get("vw") or 0) + 1),
                    (f"{w}px 시계열 KPI 2열 배치", mxm.get("kpiCols") == 2),
                ]
                # (4-b-2) 같은 채권 탭 — 미국 장단기 금리차 vs S&P 500·코스피(모바일)
                pg.wait_for_selector('.us-chart', timeout=30000)
                pg.wait_for_timeout(200)
                usm = pg.evaluate(US_JS) or {}
                out += [
                    (f"{w}px 금리차 vs 주가 카드: 선 {usm.get('lines')}개 · KPI {usm.get('kpis')}개 · "
                     f"역전끔 {usm.get('bands')}개 · 범례 {usm.get('legend')}개",
                     usm.get("lines") == 3 and usm.get("kpis") == 3 and (usm.get("bands") or 0) >= 3
                     and (usm.get("legend") or 0) == 3 and not usm.get("bad") and usm.get("badPath") == 0),
                    (f"{w}px 금리차 카드 가로 넘침 없음(카드 {usm.get('cardW', 0):.0f} ≤ 화면 {usm.get('vw')} · 문서 {usm.get('docW')})",
                     (usm.get("cardRight") or 0) <= (usm.get("vw") or 0) + 0.5
                     and (usm.get("docW") or 0) <= (usm.get("vw") or 0) + 1),
                    (f"{w}px 금리차 카드 KPI 2열 배치(금리차 카드는 폭 전체)", usm.get("kpiCols") == 2),
                    (f"{w}px 금리차 카드 전환 버튼 {len(usm.get('segLabel') or [])}개 한 줄",
                     len(usm.get("segs") or []) == 4 and (usm.get("segLabel") or []) == ["일", "주", "월", "연"]
                     and bool(usm.get("segNowrap")) and usm.get("segRows") == 1),
                    (f"{w}px 금리차 카드 0.00%p 기준선·상태 배지 {usm.get('badges')}",
                     bool(usm.get("zero")) and len(usm.get("badges") or []) >= 1),
                ]
                # (4-b-2-2) 같은 채권 탭 — 미국 기준금리 사이클 vs 3대 주가지수(모바일)
                pg.wait_for_selector('.fed-chart', timeout=30000)
                pg.wait_for_timeout(200)
                fdm = pg.evaluate(FED_JS) or {}
                out += [
                    (f"{w}px 기준금리 카드: 선 {fdm.get('lines')}개(계단 {fdm.get('step')}) · KPI {fdm.get('kpis')}개 · "
                     f"띠 {fdm.get('band')}개 · 범례 {fdm.get('legs')}개",
                     fdm.get("lines") == 4 and fdm.get("step") == 1 and fdm.get("kpis") == 3
                     and (fdm.get("band") or 0) >= 100 and (fdm.get("legs") or 0) == 4
                     and not fdm.get("bad") and fdm.get("badPath") == 0),
                    (f"{w}px 기준금리 카드 가로 넘침 없음(카드 {fdm.get('cardW', 0):.0f} ≤ 화면 {fdm.get('vw')} · 문서 {fdm.get('docW')})",
                     (fdm.get("cardRight") or 0) <= (fdm.get("vw") or 0) + 0.5
                     and (fdm.get("docW") or 0) <= (fdm.get("vw") or 0) + 1 and not fdm.get("bannerOver")),
                    (f"{w}px 기준금리 카드 KPI 2열(기준금리 칸은 폭 전체)", fdm.get("kpiCols") == 2),
                    (f"{w}px 기준금리 카드 기간 버튼 {len(fdm.get('segLabel') or [])}개 한 줄({', '.join(fdm.get('segLabel') or [])})",
                     len(fdm.get("segs") or []) == 4 and bool(fdm.get("segNowrap")) and fdm.get("segRows") == 1),
                    (f"{w}px 선반영 한 줄: '{str(fdm.get('lineTxt'))[:38]}'",
                     bool(fdm.get("lineTxt")) and "연준 기준금리" in (fdm.get("lineTxt") or "")
                     and "괴리" in (fdm.get("lineTxt") or "") and (fdm.get("gapBadges") or 0) >= 1),
                ]

                # (4-b-3) 💡 차트 해석 박스 — 수익률 곡선·4대 거시 변수·금리차 카드 아래에 3줄씩
                _cy = insight_probe(pg, '.bond-curve-card')
                _mxi = insight_probe(pg, '.mx-card')
                _usi = insight_probe(pg, '.us-card')
                _fdi = insight_probe(pg, '.fed-card')
                out += [
                    (f"{w}px 💡 수익률 곡선 해석 박스 {_cy.get('lines')}줄 '{str(_cy.get('tag'))[:14]}'",
                     bool(_cy.get("found")) and _cy.get("lines") == 2 and not _cy.get("over")
                     and not _cy.get("bad") and ("곡선" in (_cy.get("text") or ""))),
                    (f"{w}px 💡 4대 거시 변수 해석 박스 {_mxi.get('lines')}줄 '{str(_mxi.get('tag'))[:14]}'",
                     bool(_mxi.get("found")) and _mxi.get("lines") == 3 and not _mxi.get("over")
                     and not _mxi.get("bad") and ("실질금리" in (_mxi.get("text") or ""))),
                    (f"{w}px 💡 금리차 해석 박스 {_usi.get('lines')}줄 '{str(_usi.get('tag'))[:14]}'",
                     bool(_usi.get("found")) and _usi.get("lines") == 3 and not _usi.get("over")
                     and not _usi.get("bad") and ("금리차" in (_usi.get("text") or ""))),
                    (f"{w}px 💡 기준금리 해석 박스 {_fdi.get('lines')}줄 '{str(_fdi.get('tag'))[:16]}'",
                     bool(_fdi.get("found")) and _fdi.get("lines") == 3 and not _fdi.get("over")
                     and not _fdi.get("bad") and ("선반영" in (_fdi.get("text") or ""))),
                    (f"{w}px 해석 박스 4개 모두 카드 폭 안(문서 {(_mxi.get('docW') or 0)} ≤ 화면 {w})",
                     all((x.get("docW") or 0) <= w + 1 for x in (_cy, _mxi, _usi, _fdi))
                     and all((x.get("ciW") or 0) <= (x.get("cardW") or 0) + 0.5 for x in (_cy, _mxi, _usi, _fdi))),
                ]
                # 단위를 바꾸면 해석 문구도 그 단위 데이터로 바뀐다(월 → 연)
                _mx_before = _mxi.get("text") or ""
                pg.locator('.mx-card [data-mx="yearly"]').click()
                pg.wait_for_timeout(250)
                _mx_after = insight_probe(pg, '.mx-card')
                pg.locator('.mx-card [data-mx="monthly"]').click()
                pg.wait_for_timeout(200)
                out.append((f"{w}px 해석 문구가 단위(월→연)에 맞춰 바뀜",
                            bool(_mx_after.get("found")) and (_mx_after.get("text") or "") != _mx_before
                            and ("년" in (_mx_after.get("text") or "") or "연" in (_mx_after.get("text") or ""))))
                ctx.close()

            # (4) 데스크톱은 기존 10칸 한 줄 유지
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            pg.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            pg.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
            t = pg.evaluate(TAB_JS)
            out.append(("1280px 데스크톱 메뉴 8개 한 줄 유지", t["rows"] == 1 and t["perRow"] == [8]))
            hm = pg.evaluate(HEAT_JS)
            out.append((f"1280px 히트맵 타일 {hm['count']}개 · 넘침 {hm['outside']} · 겹침 {hm['overlap']}",
                        hm["count"] >= 40 and hm["outside"] == 0 and hm["overlap"] == 0))
            # 시총 1위 큐브를 눌러 소속 종목 리스트까지 담은 화면을 남긴다
            pg.locator(f'#sectorMap .hm-tile[data-sector="{expect_top}"]').first.click()
            pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=20000)
            st = pg.evaluate(STOCK_JS)
            out += [
                (f"1280px 큐브 클릭 → 소속 종목 {st['rows']}줄·정렬 전환·전체 보기",
                 st["rows"] >= 20 and st["sortedOn"] and st["firstCap"] != st["firstChg"]
                 and st["rowsAll"] > st["rows"]),
                (f"1280px 소속 종목 가로 넘침 없음(문서 {st['docScrollW']}px)", st["over"] == 0
                 and st["listW"] <= st["boxW"] + 0.6),
            ]

            # (4-z) ⚡ 추세전환감지 — 1920·390 레이아웃, 경보 카드, 실시간 위젯, 종목 클릭 연동
            REV_JS = r"""() => {
              const panel = document.querySelector('#panel-reversal');
              const alert = document.querySelector('#trAlert .tr-alert');
              const cards = [...panel.querySelectorAll('.tr-card')];
              const rows = [...panel.querySelectorAll('.tr-name-row')];
              const tvGone = !document.querySelector('#trTvBoard, #trTvHost');
              const firstCard = panel.querySelector('.card');
              const subTab = document.querySelector('.subnav[data-group="trend"] .subtab[data-tab="reversal"]');
              const subNav = document.querySelector('.subnav[data-group="trend"]');
              return {
                alert: !!alert,
                alertText: alert ? alert.innerText.replace(/\s+/g, ' ').trim().slice(0, 160) : '',
                title: (panel.querySelector('h2') || {}).textContent || '',
                lamp: (panel.querySelector('.tr-lamp b') || {}).textContent || '',
                chips: panel.querySelectorAll('.tr-chip').length,
                cards: cards.length,
                dirBlock: !!panel.querySelector('.tr-dir'),
                dirLabel: (panel.querySelector('.tr-dir-label') || {}).textContent || '',
                dirScale: !!panel.querySelector('.tr-dir-scale .mk'),
                dirSub: panel.querySelectorAll('.tr-dir-sub').length,
                dirLines: panel.querySelectorAll('.tr-dirline').length,
                comboChips: panel.querySelectorAll('.tr-combo-chip').length,
                comboOn: panel.querySelectorAll('.tr-combo-chip.on').length,
                comboNow: (panel.querySelector('.tr-combo-chip.on .cc-now') || {}).textContent || '',
                comboTitle: (panel.querySelector('.tr-combo-chip.on .cc-title') || {}).textContent || '',
                progCells: panel.querySelectorAll('.tr-prog-cell').length,
                progLine: ((panel.querySelector('.tr-prog-line') || {}).textContent || '').slice(0, 80),
                comboGridW: (() => { const g = panel.querySelector('.tr-combo-grid');
                  const c = panel.querySelector('.tr-combo-chip');
                  return g && c ? Math.round(g.getBoundingClientRect().width - c.getBoundingClientRect().width) : 0; })(),
                leadItems: panel.querySelectorAll('.tr-lead-item').length,
                supplyRows: panel.querySelectorAll('.tr-sup-row').length,
                guide: panel.querySelectorAll('.tr-guide-item').length,
                rows: rows.length,
                tabLabel: subTab ? subTab.innerText.trim() : '',
                shortVisible: subNav ? !subNav.hidden : null,
                fullVisible: subNav ? !subNav.hidden : null,
                tvGone,
                firstCard: firstCard ? (firstCard.querySelector('h3') || {}).textContent || '' : '',
                hist: (() => {
                  const c = panel.querySelector('.tr-hist-card');
                  if (!c) return { has: false };
                  const hits = c.querySelectorAll('[data-tr-hi]');
                  return {
                    has: !!c.querySelector('svg.tr-hist'),
                    bands: c.querySelectorAll('rect.band').length,
                    dots: c.querySelectorAll('circle.dot').length,
                    hits: hits.length,
                    line: ((c.querySelector('polyline.line') || {}).getAttribute ?
                      (c.querySelector('polyline.line').getAttribute('points') || '').split(' ').length : 0),
                    sum: (c.querySelector('.tr-hist-sum') || {}).innerText || '',
                    legend: c.querySelectorAll('.tr-hist-legend span').length,
                    svgW: Math.round(((c.querySelector('svg.tr-hist') || {}).getBoundingClientRect ?
                      c.querySelector('svg.tr-hist').getBoundingClientRect().width : 0)),
                    cardW: Math.round(c.getBoundingClientRect().width),
                    tip: !!c.querySelector('.tr-hist-tip'),
                    xLabels: c.querySelectorAll('text.ax-x').length,
                    xText: [...c.querySelectorAll('text.ax-x')].map(t => (t.textContent || '').trim()).join(','),
                    xTicks: c.querySelectorAll('line.trt').length,
                    xGuides: c.querySelectorAll('line.trg').length,
                    xRot: (() => { const t = c.querySelector('text.ax-x'); return t ? (t.getAttribute('transform') || '') : ''; })(),
                    xCross: !!c.querySelector('line.trX') && !!c.querySelector('circle.trXdot'),
                    xAligned: (() => {
                      const ts = [...c.querySelectorAll('text.ax-x')].map(t => parseFloat(t.getAttribute('x')));
                      const ds = [...c.querySelectorAll('circle.dot')].map(d => parseFloat(d.getAttribute('cx')));
                      if (!ts.length || ts.length !== ds.length) return -1;
                      let worst = 0;
                      ts.forEach((x, i) => { worst = Math.max(worst, Math.abs(x - ds[i])); });
                      return Math.round(worst * 100) / 100;
                    })(),
                    xOverlap: (() => {
                      const bs = [...c.querySelectorAll('text.ax-x')].map(t => t.getBoundingClientRect());
                      let worst = 0;
                      for (let i = 0; i < bs.length; i++) for (let j = i + 1; j < bs.length; j++) {
                        const ox = Math.min(bs[i].right, bs[j].right) - Math.max(bs[i].left, bs[j].left);
                        const oy = Math.min(bs[i].bottom, bs[j].bottom) - Math.max(bs[i].top, bs[j].top);
                        if (ox > 0.5 && oy > 0.5) worst = Math.max(worst, ox);
                      }
                      return Math.round(worst * 10) / 10;
                    })(),
                    xClipped: (() => {
                      const s = c.querySelector('svg.tr-hist');
                      if (!s) return 99;
                      const sb = s.getBoundingClientRect();
                      return [...c.querySelectorAll('text.ax-x')].filter(t => {
                        const b = t.getBoundingClientRect();
                        return b.left < sb.left - 1 || b.right > sb.right + 1 ||
                          b.top < sb.top - 1 || b.bottom > sb.bottom + 1 || b.width < 3 || b.height < 3;
                      }).length;
                    })()
                  };
                })(),
                sf: (() => {
                  const c = panel.querySelector('.tr-sf-card');
                  if (!c) return { mode: '' };
                  return {
                    mode: ((c.querySelector('.tr-badge') || {}).textContent || '').trim(),
                    strong: c.querySelectorAll('.tr-sf-list.up li').length,
                    weak: c.querySelectorAll('.tr-sf-list.down li').length,
                    bar: c.querySelectorAll('.tr-sf-bar i').length,
                    line: ((c.querySelector('.tr-sf-line') || {}).textContent || '').slice(0, 60)
                  };
                })(),
                pf: (() => {
                  const c = panel.querySelector('.tr-pf-card');
                  if (!c) return { guide: 0 };
                  return {
                    guide: c.querySelectorAll('.tr-pf-checks li').length,
                    empty: ((c.querySelector('.tr-empty') || {}).textContent || '').indexOf('보유종목 탭에서 종목을 등록') >= 0,
                    rows: c.querySelectorAll('.tr-pf-row').length
                  };
                })(),
                it: (() => {
                  const c = panel.querySelector('.tr-it-card');
                  if (!c) return { has: false };
                  return {
                    has: true,
                    tiles: c.querySelectorAll('.tr-it-tile').length,
                    svg: !!c.querySelector('svg.it-chart'),
                    dots: c.querySelectorAll('svg.it-chart circle.it-dot').length,
                    bands: c.querySelectorAll('svg.it-chart rect.it-band').length,
                    rows: c.querySelectorAll('.tr-it-table tbody tr').length,
                    head: ((c.querySelector('h3') || {}).textContent || '').replace(/\s+/g, ' ').trim(),
                    badge: ((c.querySelector('.tr-badge') || {}).textContent || '').trim(),
                    sum: ((c.querySelector('.tr-it-sum') || {}).textContent || '').replace(/\s+/g, ' ').slice(0, 70),
                    notice: ((c.querySelector('.tr-it-notice') || {}).textContent || '').replace(/\s+/g, ' ')
                  };
                })(),
                bt: (() => {
                  const c = panel.querySelector('.tr-bt-card');
                  if (!c) return { has: false };
                  const stats = [...c.querySelectorAll('.tr-bt-stat')];
                  return {
                    has: true,
                    stats: stats.length,
                    statsText: stats.map(x => x.textContent.replace(/\s+/g, ' ').trim()).join(' | ').slice(0, 220),
                    rows: c.querySelectorAll('.tr-bt-table tbody tr').length,
                    cols: c.querySelectorAll('.tr-bt-table thead th').length,
                    badge: ((c.querySelector('.tr-badge') || {}).textContent || '').trim(),
                    line: ((c.querySelector('.tr-bt-line') || {}).textContent || '').replace(/\s+/g, ' ').slice(0, 90),
                    foot: ((c.querySelector('.tr-foot') || {}).textContent || '').length,
                    tableW: (() => { const t = c.querySelector('.tr-bt-table'); return t ? Math.round(t.getBoundingClientRect().width) : 0; })(),
                    cardW: Math.round(c.getBoundingClientRect().width)
                  };
                })(),
                tp: (() => {
                  const c = panel.querySelector('.tr-tp-card');
                  if (!c) return { has: false };
                  const items = [...c.querySelectorAll('.tr-tp-item')];
                  const cards = [...panel.querySelectorAll('.tr-card')];
                  const idx = cards.indexOf(c);
                  return {
                    has: true,
                    items: items.length,
                    on: c.querySelectorAll('.tr-tp-item.on').length,
                    dots: c.querySelectorAll('.tp-dot').length,
                    whys: c.querySelectorAll('.tp-why').length,
                    badge: ((c.querySelector('.tr-badge') || {}).textContent || '').trim(),
                    head: ((c.querySelector('.tr-tp-head') || {}).textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60),
                    values: items.map(x => ((x.querySelector('.tp-v') || {}).textContent || '').replace(/\s+/g, ' ')).join(' | ').slice(0, 200),
                    afterTimeline: idx > 0 && cards[idx - 1].className.indexOf('tr-it-card') >= 0
                  };
                })(),
                news: (() => {
                  const c = panel.querySelector('.tr-news-card');
                  if (!c) return { has: false };
                  const rows = [...c.querySelectorAll('.tr-nw-row')];
                  return {
                    has: true,
                    score: ((c.querySelector('.tr-nw-score') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
                    rows: rows.length,
                    tags: rows.map(r => ((r.querySelector('.tag') || {}).textContent || '').trim()),
                    links: rows.filter(r => r.querySelector('a[href^="https://"]')).length,
                    bar: c.querySelectorAll('.tr-nw-bar i').length,
                    counts: ((c.querySelector('.tr-nw-counts') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
                    foot: ((c.querySelector('.tr-foot') || {}).innerText || '').replace(/\s+/g, ' ').trim().slice(0, 200),
                    w: Math.round(c.getBoundingClientRect().width),
                    over: c.scrollWidth > c.clientWidth + 1,
                    bad: /undefined|NaN/.test(c.innerText || '')
                  };
                })(),
                docW: document.documentElement.scrollWidth, vw: innerWidth,
                over: document.documentElement.scrollWidth > innerWidth + 1,
                bad: /undefined|NaN/.test(panel.innerText || '')
              };
            }"""
            _trm = (json.loads(DATA).get("trend_reversal") or {})
            _tl = _trm.get("intraday_timeline") or {}
            _bt = _trm.get("backtest") or {}
            _tl_n = int(_tl.get("count") or len(_tl.get("points") or []))
            _bt_n = len(_bt.get("recent") or [])
            _bt_label = (_bt.get("verdict") or {}).get("label") or ""
            _ft = _trm.get("foreign_trap") or {}
            _ft_n = int(_ft.get("count") or 0)
            _ft_head = _ft.get("headline") or ""
            _nw_items = len((_trm.get("news") or {}).get("items") or [])
            _nw_lv = (_trm.get("news") or {}).get("level")
            _nw_score = (_trm.get("news") or {}).get("score")
            for w, h, mob in ((1920, 1080, False), (390, 844, True)):
                ctx2 = browser.new_context(viewport={"width": w, "height": h}, is_mobile=mob,
                                          has_touch=mob, device_scale_factor=1 if w > 1000 else 2)
                pg2 = ctx2.new_page()
                _err2 = []
                pg2.on("pageerror", lambda e: _err2.append(str(e)))
                pg2.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                pg2.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                goto_view(pg2, 'reversal')
                pg2.wait_for_selector("#panel-reversal .tr-alert", timeout=30000)
                pg2.wait_for_timeout(500)
                rv = pg2.evaluate(REV_JS)
                out += [
                    (f"{w}px ⚡ 탭 라벨 '{rv['tabLabel']}' (모바일 축약 표시 {rv['shortVisible']} · 전체 표시 {rv['fullVisible']})",
                     "추세전환감지" in (_rlab := rv["tabLabel"]) and (rv["shortVisible"] or rv["fullVisible"])),
                    (f"{w}px 추세전환감지 제목·경보 카드(등급 '{rv['lamp']}' · 배지 {rv['chips']}개)",
                     bool(rv["title"]) and "추세전환감지" in rv["title"] and rv["alert"] and rv["chips"] == 5),
                    (f"{w}px ① 선행 4지표 · ② 수급 4행 · 가이드 5개 · 카드 {rv['cards']}장",
                     rv["leadItems"] == 4 and rv["supplyRows"] == 4 and rv["guide"] == 5 and rv["cards"] >= 3),
                    (f"{w}px 방향성 요약 '{rv['dirLabel']}' · 눈금 · 신호 5칸 · 보조 2줄",
                     rv["dirBlock"] and bool(rv["dirLabel"]) and rv["dirScale"]
                     and rv["chips"] == 5 and rv["dirSub"] == 2),
                    (f"{w}px ② 외국인 4조합 카드 4칸 중 1칸 강조('{rv['comboNow']}' · {rv['comboTitle'].strip()})",
                     rv["comboChips"] == 4 and rv["comboOn"] == 1 and "지금" in rv["comboNow"]),
                    (f"{w}px ② 프로그램 차익·비차익 분리 2칸 · 해석 '{rv['progLine'][:16]}'",
                     rv["progCells"] == 2 and len(rv["progLine"]) > 5),
                    (f"{w}px ①~⑤ 카드마다 방향 한 줄 {rv['dirLines']}개",
                     rv["dirLines"] == 5),
                    (f"{w}px ⑤ 뉴스 카드 — '{rv['news']['score']}' · 헤드라인 {rv['news']['rows']}건"
                     f"(태그 {','.join(rv['news']['tags'])}) · 링크 {rv['news']['links']} · 막대 {rv['news']['bar']}칸"
                     f" · 넘침 {rv['news']['over']}",
                     bool(rv["news"].get("has")) and 2 <= rv["news"]["rows"] <= 3
                     and rv["news"]["bad"] is False and rv["news"]["bar"] == 3
                     and rv["news"]["links"] == rv["news"]["rows"] and not rv["news"]["over"]
                     and str(_nw_score) in rv["news"]["score"]),
                    (f"{w}px ⑤ 뉴스 카드 하단 안내 '{rv['news']['foot'][:44]}'",
                     "0점 = 악재 우위" in rv["news"]["foot"] and "문맥 오차" in rv["news"]["foot"]
                     and "헤드라인" in rv["news"]["counts"]),
                    (f"{w}px ④ 레이더 목록 {rv['rows']}줄 · 가로 넘침 없음(문서 {rv['docW']} ≤ {rv['vw']})",
                     rv["rows"] > 0 and not rv["over"] and rv["docW"] <= rv["vw"] + 1),
                    (f"{w}px 실시간 시세 보드 제거 · 첫 카드 '{rv['firstCard']}'",
                     rv["tvGone"] and "추세전환 점수 추이" in rv["firstCard"]),
                    (f"{w}px ⑤ 추이 그래프(띠 {rv['hist']['bands']}·선 {rv['hist']['line']}점·"
                     f"점 {rv['hist']['dots']}·히트 {rv['hist']['hits']}·폭 {rv['hist']['svgW']}/{rv['hist']['cardW']})",
                     bool(rv["hist"].get("has")) and rv["hist"]["bands"] == 3
                     and rv["hist"]["hits"] >= 15 and rv["hist"]["dots"] == rv["hist"]["hits"]
                     and rv["hist"]["line"] == rv["hist"]["hits"]
                     and rv["hist"]["svgW"] <= rv["hist"]["cardW"]),
                    (f"{w}px ⑤ 어제 대비 요약 '{rv['hist']['sum'][:46]}'",
                     ("어제 대비" in rv["hist"]["sum"]) and rv["hist"]["tip"]),
                    (f"{w}px ⑤ X축 날짜 {rv['hist']['xLabels']}개 전부({rv['hist']['xText'][:38]}…) · "
                     f"눈금 {rv['hist']['xTicks']} · 가이드 {rv['hist']['xGuides']} · 회전 {rv['hist']['xRot'][:14]}",
                     rv["hist"]["xLabels"] == len(TR_DATES) and rv["hist"]["xTicks"] == len(TR_DATES)
                     and rv["hist"]["xGuides"] == len(TR_DATES) and rv["hist"]["xText"] == ",".join(TR_DATES)),
                    (f"{w}px ⑤ 날짜 라벨이 점 중심과 1:1(어긋남 {rv['hist']['xAligned']}px) · "
                     f"겹침 {rv['hist']['xOverlap']}px · 잘림 {rv['hist']['xClipped']}개 · 기준선 {rv['hist']['xCross']}",
                     rv["hist"]["xAligned"] >= 0 and rv["hist"]["xAligned"] <= 0.15
                     and rv["hist"]["xOverlap"] <= 0.5 and rv["hist"]["xClipped"] == 0
                     and rv["hist"]["xCross"]),
                    (f"{w}px ⑥ 업종 판정 '{rv['sf']['mode']}' · 강세 {rv['sf']['strong']}/"
                     f"약세 {rv['sf']['weak']} · 막대 {rv['sf']['bar']}",
                     bool(rv["sf"]["mode"]) and rv["sf"]["strong"] == 3
                     and rv["sf"]["weak"] == 3 and rv["sf"]["bar"] == 2),
                    (f"{w}px ⑦ 보유종목 안내(빈 상태) · 행동 가이드 {rv['pf']['guide']}줄",
                     rv["pf"]["guide"] == 3 and (rv["pf"]["empty"] or rv["pf"]["rows"] > 0)),
                    (f"{w}px ⑧ 장중 타임라인 '{rv['it']['head'][:34]}' · 시각 {_tl_n}개 · 타일 {rv['it']['tiles']} · "
                     f"표 {rv['it']['rows']}행 · SVG {rv['it']['svg']}/{rv['it']['dots']}점",
                     rv["it"]["has"] and rv["it"]["tiles"] == 4
                     and "장중 수급·점수 타임라인" in rv["it"]["head"]
                     and rv["it"]["rows"] == (_tl_n if _tl_n >= 2 else 0)
                     and rv["it"]["svg"] == (_tl_n >= 2)
                     and (rv["it"]["dots"] == _tl_n if _tl_n >= 2 else True)
                     and (rv["it"]["bands"] in (0, 3))
                     and bool(rv["it"]["badge"])),
                    (f"{w}px ⑧ 누적 안내·스냅샷 '{rv['it']['sum'][:40]}'",
                     (("쌓입니다" in rv["it"]["notice"]) == (_tl_n < 3))
                     and len(rv["it"]["sum"]) > 6 and bool(rv["it"]["badge"])),
                    (f"{w}px ⑨ 과거 경고 검증 카드(사례 {_bt_n}건 · 지표 {rv['bt']['stats']}칸 · "
                     f"표 {rv['bt']['rows']}행/{rv['bt']['cols']}열 · 판정 '{rv['bt']['badge']}')",
                     rv["bt"]["has"] and rv["bt"]["stats"] == 6 and rv["bt"]["rows"] == _bt_n
                     and rv["bt"]["cols"] == 5 and rv["bt"]["badge"] == _bt_label
                     and len(rv["bt"]["line"]) > 20 and rv["bt"]["foot"] > 60),
                    (f"{w}px ⑨ 해석 '{rv['bt']['line'][:40]}'",
                     ("적중률" in rv["bt"]["line"]) and rv["bt"]["statsText"].count("%") >= 4),
                    (f"{w}px ⑩ 고점 매도 전조 {rv['tp']['items']}칸 중 {rv['tp']['on']}칸 감지 · "
                     f"배지 '{rv['tp']['badge']}' · 불빛 {rv['tp']['dots']}",
                     rv["tp"]["has"] and rv["tp"]["items"] == 4 and rv["tp"]["on"] == _ft_n
                     and rv["tp"]["badge"] == f"{_ft_n}/4 감지" and rv["tp"]["dots"] == 4
                     and rv["tp"]["whys"] == 4 and rv["tp"]["afterTimeline"]),
                    (f"{w}px ⑩ 판정 '{rv['tp']['head'][:34]}' = 데이터 '{_ft_head[:24]}'",
                     bool(rv["tp"]["head"]) and rv["tp"]["head"] == _ft_head[:60]
                     and len(rv["tp"]["values"]) > 40),
                    (f"{w}px ⑧⑨ 추가 뒤에도 가로 넘침 없음(문서 {rv['docW']} ≤ {rv['vw']})",
                     not rv["over"]),
                    (f"{w}px 추세전환감지 undefined/NaN 없음", not rv["bad"]),
                ]
                if rv["rows"]:
                    pg2.locator("#panel-reversal .tr-name-row").first.click()
                    pg2.wait_for_timeout(600)
                    _act = pg2.evaluate("() => (document.querySelector('.subtab.is-active') || {}).getAttribute ? document.querySelector('.subtab.is-active').getAttribute('data-tab') : ''")
                    _has = pg2.evaluate("() => !!document.querySelector('#panel-chart .chart-stack, #panel-chart #priceChart')")
                    out.append((f"{w}px 레이더 종목 클릭 → 차트 탭 이동(활성 '{_act}')", _act == "chart" and _has))
                try:
                    goto_view(pg2, 'reversal')
                    pg2.wait_for_selector("#panel-reversal .tr-hist-wrap", timeout=30000)
                    pg2.evaluate("""() => {
                      const el = document.querySelector('#panel-reversal .tr-hist-wrap');
                      if (el) el.scrollIntoView({ block: 'center' });
                    }""")
                    pg2.wait_for_timeout(250)
                    _hitbox = pg2.evaluate("""() => {
                      const r = [...document.querySelectorAll('#panel-reversal [data-tr-hi]')];
                      if (!r.length) return null;
                      const b = r[r.length - 1].getBoundingClientRect();
                      return { x: b.x + b.width / 2, y: b.y + b.height / 2, w: b.width, h: b.height };
                    }""")
                    if _hitbox:
                        pg2.mouse.move(_hitbox["x"], _hitbox["y"])
                        pg2.wait_for_timeout(250)
                    _tip = pg2.evaluate("() => { const t = document.querySelector('#panel-reversal .tr-hist-tip'); return t ? { hidden: t.hidden, text: (t.innerText || '').replace(/\\s+/g, ' ').slice(0, 80), left: t.style.left } : null; }")
                    _crx = pg2.evaluate("""() => {
                      const l = document.querySelector('#panel-reversal .tr-hist .trX');
                      const d = document.querySelector('#panel-reversal .tr-hist .trXdot');
                      if (!l || !d) return null;
                      return { o: l.getAttribute('opacity'), x: parseFloat(l.getAttribute('x1')),
                               cx: parseFloat(d.getAttribute('cx')), do: d.getAttribute('opacity'),
                               cls: d.getAttribute('class') || '' };
                    }""")
                    out.append((f"{w}px ⑤ 점 위에 마우스 → 툴팁 '{(_tip or {}).get('text', '')[:34]}' (좌 {(_tip or {}).get('left')})",
                                bool(_tip) and not _tip["hidden"] and len(_tip["text"]) > 6
                                and bool(_tip["left"])))
                    _tx = (_tip or {}).get("text", "")
                    out.append((f"{w}px ⑤ 툴팁에 연도까지 날짜·직전 거래일 대비({_tx[:26]})",
                                bool(re.search(r"\d{4}\.\d{2}\.\d{2}\s*\([일월화수목금토]\)", _tx))
                                and "직전 거래일" in _tx))
                    out.append((f"{w}px ⑤ 점을 가리키면 세로 기준선이 그 점에(불투명 {(_crx or {}).get('o')} · "
                                f"X {(_crx or {}).get('x')} = 점 {(_crx or {}).get('cx')})",
                                bool(_crx) and _crx["o"] == "1" and _crx["do"] == "1"
                                and _crx["x"] is not None and abs(_crx["x"] - _crx["cx"]) <= 0.15
                                and "trXdot" in _crx["cls"]))
                except Exception as _et:
                    out.append((f"{w}px ⑤ 점 위에 마우스 → 툴팁 ({_et})", False))
                out.append((f"{w}px 추세전환감지 점검 중 JS 오류 없음", not _err2))


                # (4-z-1) 🎯 오늘의 종목 — ① 신호등 ② 후보(필터·차트 이동) ③ 시간대 전략·5대 철칙
                DT_JS = r"""() => {
                  const panel = document.querySelector('#panel-daytrading');
                  const env = panel.querySelector('.dt-env');
                  const rows = [...panel.querySelectorAll('.dt-row')];
                  const subTab = document.querySelector('.subnav[data-group="discovery"] .subtab[data-tab="daytrading"]');
                  const subNav = document.querySelector('.subnav[data-group="discovery"]');
                  const first = rows[0];
                  const litOn = [...panel.querySelectorAll('.dt-lights i')]
                    .filter(i => getComputedStyle(i).opacity === '1').length;
                  return {
                    tabLabel: subTab ? subTab.innerText.replace(/\s+/g, ' ').trim() : '',
                    shortVisible: subNav ? !subNav.hidden : null,
                    fullVisible: subNav ? !subNav.hidden : null,
                    title: (panel.querySelector('h2') || {}).textContent || '',
                    env: !!env,
                    label: (panel.querySelector('.dt-lamp b') || {}).textContent || '',
                    lights: panel.querySelectorAll('.dt-lights i').length,
                    litOn: litOn,
                    ev: panel.querySelectorAll('.dt-ev').length,
                    checks: panel.querySelectorAll('.dt-env-checks li').length,
                    size: (panel.querySelector('.dt-env-guide b') || {}).textContent || '',
                    rows: rows.length,
                    filters: [...panel.querySelectorAll('.dt-filter')].map(b => b.textContent.trim()),
                    sessions: panel.querySelectorAll('.dt-session').length,
                    rules: panel.querySelectorAll('.dt-rules li').length,
                    times: [...panel.querySelectorAll('.dt-time')].map(t => t.textContent.trim()),
                    badges: [...new Set([...panel.querySelectorAll('.dt-badge')].map(b => b.textContent))],
                    scores: rows.map(r => (r.querySelector('.dt-score b') || {}).textContent || ''),
                    firstPlan: first ? [...first.querySelectorAll('.dt-plan span')]
                      .map(s => s.textContent.replace(/\s+/g, ' ').trim()) : [],
                    firstWhy: first ? ((first.querySelector('.dt-why') || {}).textContent || '') : '',
                    over: rows.filter(r => r.getBoundingClientRect().right > innerWidth + 0.5).length,
                    docW: document.documentElement.scrollWidth, vw: innerWidth,
                    bad: /undefined|NaN/.test(panel.innerText || '')
                  };
                }"""
                goto_view(pg2, 'daytrading')
                pg2.wait_for_selector("#panel-daytrading .dt-row", timeout=30000)
                pg2.wait_for_timeout(400)
                dt = pg2.evaluate(DT_JS)
                out += [
                    (f"{w}px 🎯 탭 라벨 '{dt['tabLabel']}' (축약 {dt['shortVisible']} · 전체 {dt['fullVisible']})",
                     "오늘의 종목" in (dt["tabLabel"] or "") and (dt["shortVisible"] or dt["fullVisible"])),
                    (f"{w}px ① 난이도 신호등 '{dt['label']}' · 램프 {dt['lights']}칸(켜짐 {dt['litOn']}) · 근거 {dt['ev']}개",
                     bool(dt["title"]) and "오늘의 종목" in dt["title"] and dt["env"]
                     and bool(dt["label"]) and dt["lights"] == 3 and dt["litOn"] == 1 and dt["ev"] >= 3),
                    (f"{w}px ① 권장 비중 '{dt['size'][:16]}' · 행동 지침 {dt['checks']}줄",
                     len(dt["size"]) > 4 and dt["checks"] == 3),
                    (f"{w}px ② 후보 {dt['rows']}개 · 필터 {dt['filters']} · 점수 상위 {dt['scores'][:3]}",
                     dt["rows"] > 0 and len(dt["filters"]) == 4
                     and all(float(x) > 0 for x in dt["scores"] if x)),
                    (f"{w}px ② 유형 배지 {dt['badges']} · 기준선 {dt['firstPlan']}",
                     len(dt["badges"]) >= 1 and len(dt["firstPlan"]) == 3
                     and len(dt["firstWhy"]) > 15),
                    (f"{w}px ② 후보 가로 넘침 없음(문서 {dt['docW']} ≤ {dt['vw']})",
                     dt["over"] == 0 and dt["docW"] <= dt["vw"] + 1),
                    (f"{w}px ③ 시간대 전략 {dt['sessions']}개 {dt['times']} · 5대 철칙 {dt['rules']}개",
                     dt["sessions"] == 3 and dt["rules"] == 5
                     and dt["times"] == ["09:00~09:40", "10:30~14:00", "14:30~15:20"]),
                    (f"{w}px 오늘의 종목 undefined/NaN 없음", not dt["bad"]),
                ]
                # 유형 필터를 누르면 그 유형만 남는다
                _all_rows = dt["rows"]
                pg2.locator("#panel-daytrading .dt-filter").nth(1).click()
                pg2.wait_for_timeout(300)
                _fl = pg2.evaluate("""() => {
                  const panel = document.querySelector('#panel-daytrading');
                  const rows = [...panel.querySelectorAll('.dt-row')];
                  return { rows: rows.length,
                    on: panel.querySelectorAll('.dt-filter.on').length,
                    onLabel: (panel.querySelector('.dt-filter.on') || {}).textContent || '',
                    onlyType: rows.every(r => (r.querySelector('.dt-badge') || {}).textContent === '돌파 모멘텀') };
                }""")
                out.append((f"{w}px ② 필터 '{_fl['onLabel'].strip()}' → {_fl['rows']}건(전체 {_all_rows}) · 칩 1개 켜짐",
                            _fl["rows"] > 0 and _fl["rows"] < _all_rows and _fl["on"] == 1 and _fl["onlyType"]))
                pg2.locator("#panel-daytrading .dt-filter").first.click()
                pg2.wait_for_timeout(250)
                _back = pg2.evaluate("() => document.querySelectorAll('#panel-daytrading .dt-row').length")
                out.append((f"{w}px ② '전체' 필터로 {_back}건 복귀", _back == _all_rows))
                # 후보 카드를 누르면 차트·시그널 탭에서 그 종목 차트가 열린다
                _pick = pg2.evaluate("() => (document.querySelector('#panel-daytrading .dt-row') || {}).getAttribute ? document.querySelector('#panel-daytrading .dt-row').getAttribute('data-target') : ''")
                pg2.locator("#panel-daytrading .dt-row").first.click()
                pg2.wait_for_timeout(600)
                _dact = pg2.evaluate("() => (document.querySelector('.subtab.is-active') || {}).getAttribute ? document.querySelector('.subtab.is-active').getAttribute('data-tab') : ''")
                _dhas = pg2.evaluate("() => !!document.querySelector('#panel-chart .chart-stack, #panel-chart #priceChart')")
                out.append((f"{w}px ② 후보 클릭('{_pick}') → 차트 탭 이동(활성 '{_dact}')",
                            _dact == "chart" and _dhas and str(_pick).startswith("stock:")))
                out.append((f"{w}px 오늘의 종목 점검 중 JS 오류 없음", not _err2))
                ctx2.close()

            # (4-z-2) ⑦ 보유종목을 등록하면 흐름표가 채워지는지(1920)
            try:
                ctxp = browser.new_context(viewport={"width": 1920, "height": 1080})
                pgp = ctxp.new_page()
                _errp = []
                pgp.on("pageerror", lambda e: _errp.append(str(e)))
                pgp.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                pgp.evaluate("""() => localStorage.setItem('si-portfolio', JSON.stringify([
                    {code:'005930', name:'삼성전자', market:'KR', avg:200000, qty:20},
                    {code:'000660', name:'SK하이닉스', market:'KR', avg:1100000, qty:5},
                    {code:'360750', name:'TIGER 미국S&P500', market:'KR', avg:23000, qty:50}
                ]))""")
                pgp.reload(wait_until="networkidle", timeout=90000)
                pgp.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                goto_view(pgp, 'reversal')
                pgp.wait_for_selector("#panel-reversal .tr-pf-row", timeout=30000)
                pgp.wait_for_timeout(400)
                _pfr = pgp.evaluate("""() => {
                  const c = document.querySelector('#panel-reversal .tr-pf-card');
                  const rows = [...c.querySelectorAll('.tr-pf-row')];
                  return { rows: rows.length,
                    states: rows.map(r => ((r.querySelector('.st') || {}).textContent || '').trim()),
                    d5: rows.filter(r => ((r.querySelector('.d5') || {}).textContent || '').indexOf('5일') === 0).length,
                    why: rows.filter(r => ((r.querySelector('.rs') || {}).textContent || '').length > 5).length,
                    down: c.querySelectorAll('.tr-pf-row.st-down').length,
                    clickable: rows.filter(r => r.getAttribute('data-target')).length,
                    badge: ((c.querySelector('.tr-card-head .tr-badge') || {}).textContent || '').trim(),
                    guide: c.querySelectorAll('.tr-pf-checks li').length,
                    docW: document.documentElement.scrollWidth, vw: innerWidth,
                    bad: /undefined|NaN/.test(c.innerText || '') };
                }""")
                _ok_states = ("하락 전환", "상승 전환", "전환 경계", "상승 유지", "하락 흐름 유지", "차트 신호 없음")
                out += [
                    (f"⑦ 보유 3종목 흐름표(상태 {_pfr['states']} · 5일 {_pfr['d5']} · 사유 {_pfr['why']})",
                     _pfr["rows"] == 3 and _pfr["d5"] == 3 and _pfr["why"] == 3
                     and all(s in _ok_states for s in _pfr["states"])),
                    (f"⑦ 보유종목 배지 '{_pfr['badge']}' · 차트 연결 {_pfr['clickable']} · "
                     f"가이드 {_pfr['guide']}줄 · 넘침 없음({_pfr['docW']}≤{_pfr['vw']})",
                     bool(_pfr["badge"]) and _pfr["guide"] == 3 and _pfr["clickable"] >= 1
                     and not _pfr["bad"] and _pfr["docW"] <= _pfr["vw"] + 1),
                    ("⑦ 보유종목 점검 중 JS 오류 없음", not _errp),
                ]
                ctxp.close()
            except Exception as _ep:
                out.append((f"⑦ 보유종목 흐름표 점검 실패: {_ep}", False))

            # (4-b-0) 💡 유동성·차트·시그널 해석 박스(모바일 390) — 주기/종목을 바꾸면 문구도 바뀐다
            _js_e = []
            ctxm = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                      has_touch=True, device_scale_factor=2)
            pgm = ctxm.new_page()
            pgm.on("pageerror", lambda e: _js_e.append(str(e)))
            pgm.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            goto_view(pgm, 'liquidity')
            pgm.wait_for_selector('.krr-chart', timeout=30000)
            pgm.wait_for_timeout(250)
            _k1 = insight_probe(pgm, '.krr-card')
            pgm.locator('.krr-card [data-krr="yearly"]').click()
            pgm.wait_for_timeout(250)
            _k2 = insight_probe(pgm, '.krr-card')
            pgm.locator('.krr-card [data-krr="daily"]').click()
            pgm.wait_for_timeout(200)
            out += [
                (f"390px 💡 유동성 해석 박스 {_k1.get('lines')}줄 '{str(_k1.get('tag'))[:14]}'",
                 bool(_k1.get("found")) and _k1.get("lines") == 3 and not _k1.get("over")
                 and not _k1.get("bad") and ("예탁금" in (_k1.get("text") or ""))),
                ("390px 유동성 해석 문구가 주기(일→연)에 맞춰 바뀜",
                 bool(_k2.get("found")) and (_k2.get("text") or "") != (_k1.get("text") or "")
                 and ("년" in (_k2.get("text") or ""))),
            ]
            goto_view(pgm, 'chart')
            pgm.wait_for_selector('#priceChart', timeout=30000)
            pgm.wait_for_timeout(400)
            _c1 = insight_probe(pgm, '.chart-stack')
            _opts = pgm.evaluate("() => [...document.querySelectorAll('#symbolSelect option')].map(o => o.value)")
            _cur = pgm.evaluate("() => (document.querySelector('#symbolSelect') || {}).value || ''")
            _other = next((o for o in _opts if o.startswith('stock:') and o != _cur), None)
            if _other:
                pgm.select_option('#symbolSelect', _other)
                pgm.wait_for_timeout(400)
            _c2 = insight_probe(pgm, '.chart-stack')
            out += [
                (f"390px 💡 관점별 핵심 해석 박스 {_c1.get('lines')}줄 '{_c1.get('title')}' '{str(_c1.get('tag'))[:14]}'",
                 bool(_c1.get("found")) and _c1.get("lines") == 2 and not _c1.get("over")
                 and not _c1.get("bad") and ("관점" in (_c1.get("title") or ""))),
                ("390px 차트 해석이 종목을 바꾸면 그 종목 데이터로 바뀜",
                 bool(_c2.get("found")) and _other is not None and (_c2.get("text") or "") != (_c1.get("text") or "")),
                ("390px 해석 박스 넣은 뒤 자바스크립트 오류 없음", not _js_e),
            ]
            ctxm.close()

            # (4-b-1) ④ 실전 3종(매물대·상대강도·주봉 일치) — 데스크톱·모바일 배치·기준 지수
            P3_JS = """() => {
              const card = document.querySelector('.p3-card');
              if (!card) return { found: false };
              const els = [...card.querySelectorAll('.p3-box')];
              const boxes = els.map(b => ({ w: +b.getBoundingClientRect().width.toFixed(1),
                                            h: +b.getBoundingClientRect().height.toFixed(1),
                                            over: b.scrollWidth > b.clientWidth + 1 }));
              let overlap = 0;
              for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
                const a = els[i].getBoundingClientRect(), b = els[j].getBoundingClientRect();
                if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) overlap++;
              }
              const svg = [...card.querySelectorAll('svg')].map(s => Math.round(s.getBoundingClientRect().width));
              const headSpans = [...card.querySelectorAll('.p3-h span')].map(x => x.textContent.trim());
              return { found: true, boxes, overlap, svg, heads: headSpans,
                       bench: (headSpans[1] || ''), mtf: (card.querySelector('.mtf-badge b') || {}).textContent || '',
                       rows: card.querySelectorAll('.mtf-row').length,
                       chips: card.querySelectorAll('.rs-chip').length,
                       bars: card.querySelectorAll('.vp-bar').length,
                       docW: document.documentElement.scrollWidth, vw: innerWidth,
                       cardOver: card.scrollWidth > card.clientWidth + 1,
                       bad: /undefined|NaN/.test(card.innerText || '') };
            }"""
            for _w, _h in ((1440, 900), (390, 844), (360, 800)):
                ctp = browser.new_context(viewport={"width": _w, "height": _h}, is_mobile=(_w < 600),
                                          has_touch=(_w < 600), device_scale_factor=2 if _w < 600 else 1)
                pgp = ctp.new_page()
                _epp = []
                pgp.on("pageerror", lambda e: _epp.append(str(e)))
                pgp.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                if not goto_view(pgp, 'chart'):
                    out.append((f"{_w}px ④ 실전 3종 — 차트 화면 열기 실패", False))
                    ctp.close()
                    continue
                pgp.wait_for_selector('#priceChart', timeout=30000)
                pgp.select_option('#symbolSelect', 'stock:005930')
                pgp.wait_for_timeout(450)
                p3a = pgp.evaluate(P3_JS) or {}
                pgp.select_option('#symbolSelect', 'stock:NVDA')
                pgp.wait_for_timeout(450)
                p3b = pgp.evaluate(P3_JS) or {}
                pgp.select_option('#symbolSelect', 'index:KOSPI')
                pgp.wait_for_timeout(450)
                p3c = pgp.evaluate(P3_JS) or {}
                _bk, _bu, _bc = (p3a.get("bench") or ""), (p3b.get("bench") or ""), (p3c.get("bench") or "")
                out += [
                    (f"{_w}px ④ 실전 3종 3칸(막대 {p3a.get('bars')}·RS칩 {p3a.get('chips')}·주봉 {p3a.get('rows')}줄)"
                     f" · 칸 겹침 {p3a.get('overlap')}",
                     bool(p3a.get("found")) and len(p3a.get("boxes") or []) == 3 and p3a.get("overlap") == 0
                     and p3a.get("bars") == 24 and p3a.get("chips") == 3 and p3a.get("rows") == 3),
                    (f"{_w}px ④ 실전 3종 가로 넘침 0(문서 {p3a.get('docW')} ≤ {p3a.get('vw')}) · SVG {p3a.get('svg')}",
                     all(b.get("over") is False for b in (p3a.get("boxes") or [])) and not p3a.get("cardOver")
                     and (p3a.get("vw") or 0) <= _w + 1 and (p3a.get("docW") or 0) <= (p3a.get("vw") or 0) + 1
                     and all(x and x > 40 for x in (p3a.get("svg") or [0]))),
                    (f"{_w}px ④ 기준 지수 — 삼성전자 '{_bk}' → NVDA '{_bu}' → 코스피 '{_bc}'",
                     "코스피" in _bk and "S&P 500" in _bu and "코스닥" in _bc),
                    (f"{_w}px ④ 주봉 배지 '{p3a.get('mtf')}' · JS 오류 {len(_epp)}",
                     bool(p3a.get("mtf")) and not p3a.get("bad") and not _epp),
                ]
                ctp.close()

            # (4-b-2) 모바일 15개 화면 — 레이아웃 뷰포트 확장(가로 삐져나옴)·넘치는 표 전수 점검
            OVER_JS = """() => {
              const vw = innerWidth;
              const panel = document.querySelector('.panel:not([hidden])') || document.body;
              const wide = [];
              panel.querySelectorAll('*').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width < 1 || r.height < 1) return;
                if (r.right <= vw + 1) return;
                let p = el.parentElement, scrolls = false;
                while (p && p !== document.body) {
                  if (/(auto|scroll)/.test(getComputedStyle(p).overflowX)) { scrolls = true; break; }
                  p = p.parentElement;
                }
                if (!scrolls) wide.push((el.className && el.className.toString().split(' ')[0]) || el.tagName);
              });
              const tables = [...panel.querySelectorAll('table')].filter(t => {
                const p = t.parentElement;
                return !(p && /(auto|scroll)/.test(getComputedStyle(p).overflowX)) && t.scrollWidth > p.clientWidth + 1;
              }).length;
              return { vw, docW: document.documentElement.scrollWidth, wide: wide.slice(0, 4), tables };
            }"""
            for _w, _h in ((390, 844), (360, 800)):
                ctm = browser.new_context(viewport={"width": _w, "height": _h}, is_mobile=True, has_touch=True,
                                          device_scale_factor=2)
                pgm2 = ctm.new_page()
                pgm2.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                _bad_view = []
                for _view, _grp, _sub in (("indices", "indices", None), ("reversal", "trend", None),
                                          ("supply", "trend", "supply"), ("liquidity", "trend", "liquidity"),
                                          ("bonds", "trend", "bonds"), ("screener", "discovery", None),
                                          ("daytrading", "discovery", "daytrading"), ("rising", "discovery", "rising"),
                                          ("vcp", "discovery", "vcp"),
                                          ("chart", "analysis", None), ("company", "analysis", "company"),
                                          ("report", "analysis", "report"),
                                          ("portfolio", "portfolio", None), ("paper", "paper", None),
                                          ("metals", "metals", "metals"), ("fx", "metals", "fx"),
                                          ("bondinvest", "metals", "bondinvest")):
                    if not goto_view(pgm2, _view):
                        _bad_view.append(_view + ":open")
                        continue
                    pgm2.wait_for_timeout(180)
                    _ov = pgm2.evaluate(OVER_JS) or {}
                    if (_ov.get("vw") or 0) > _w + 1 or (_ov.get("docW") or 0) > _w + 1:
                        _bad_view.append(f"{_view}:줌{_ov.get('vw')}")
                    elif _ov.get("wide") or _ov.get("tables"):
                        _bad_view.append(f"{_view}:넘침{( _ov.get('wide') or [])}{_ov.get('tables')}")
                out.append((f"{_w}px 17개 화면(금·환율·채권 포함) 가로 넘침·레이아웃 확장 0건"
                            + (f" (문제 {_bad_view})" if _bad_view else ""), not _bad_view))
                ctm.close()

            # (4-b-4) 숨은 탭(#bonds)에서 먼저 그려도 업종·테마 트리맵이 폭에 맞게 다시 그려지는지
            TREEMAP_JS = """() => {
              const map = document.querySelector('#sectorMap');
              if (!map) return { err: 'no map' };
              const mr = map.getBoundingClientRect();
              const tiles = [...map.querySelectorAll('.hm-tile')].map(t => {
                const r = t.getBoundingClientRect();
                return { x: r.x - mr.x, y: r.y - mr.y, w: r.width, h: r.height };
              });
              const inside = tiles.filter(t => t.x >= -0.5 && t.y >= -0.5
                                             && t.x + t.w <= mr.width + 1 && t.y + t.h <= mr.height + 1).length;
              const area = tiles.reduce((s, t) => s + t.w * t.h, 0);
              const biggest = Math.max(0, ...tiles.map(t => t.w * t.h));
              return { count: tiles.length, inside: inside, mapW: mr.width, mapH: mr.height,
                       cover: mr.width * mr.height ? area / (mr.width * mr.height) : 0,
                       biggest: mr.width * mr.height ? biggest / (mr.width * mr.height) : 1 };
            }"""
            for w, h in ((390, 844), (1440, 900)):
                ctxt = browser.new_context(viewport={"width": w, "height": h}, is_mobile=(w < 600), has_touch=(w < 600))
                pgt = ctxt.new_page()
                pgt.goto(base + "/index.html#bonds", wait_until="networkidle", timeout=90000)
                goto_view(pgt, 'indices')
                pgt.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                pgt.wait_for_timeout(400)
                _tm = pgt.evaluate(TREEMAP_JS) or {}
                out += [
                    (f"{w}px 숨은 탭에서 그린 뒤 지수·시황을 열어도 트리맵 타일 {_tm.get('count')}개가 상자 안에",
                     (_tm.get("count") or 0) >= 8 and _tm.get("inside") == _tm.get("count")
                     and (_tm.get("cover") or 0) >= 0.85),
                    (f"{w}px 트리맵이 한 타일로 덮이지 않음(가장 큰 타일 {100 * (_tm.get('biggest') or 0):.0f}% ≤ 60%)",
                     (_tm.get("biggest") or 1) <= 0.6),
                ]
                ctxt.close()

            # (4-c) 🏦 채권 탭 — 국고채금리·물가·유가·시총 시계열의 일·주·월·연 전환(데스크톱)
            goto_view(pg, 'bonds')
            pg.wait_for_selector('.mx-chart', timeout=30000)
            pg.wait_for_timeout(200)
            mx0 = pg.evaluate(MX_JS) or {}
            out += [
                (f"1280px 시계열 전환 버튼 {len(mx0.get('segs') or [])}개({'·'.join(mx0.get('segLabel') or [])}) 한 줄",
                 len(mx0.get("segs") or []) == 4 and (mx0.get("segLabel") or []) == ["일", "주", "월", "연"]
                 and bool(mx0.get("segNowrap")) and mx0.get("segRows") == 1),
                (f"1280px 시계열 KPI 5열 · 선 5개 · 범례 5개",
                 mx0.get("kpiCols") == 5 and mx0.get("lines") == 5 and mx0.get("legend") == 5
                 and mx0.get("kpis") == 5 and not mx0.get("bad")),
                (f"1280px 시계열 표 {mx0.get('cols')}열 · 첫 행 '{mx0.get('first')}'",
                 mx0.get("cols") == 7 and bool(mx0.get("first"))),
            ]
            _need = {"daily": (30, 10, "일"), "weekly": (26, 10, "주"),
                     "monthly": (36, 7, "월"), "yearly": (25, 4, "연")}
            for _pid, (_rows, _len, _lab) in _need.items():
                pg.locator(f'[data-mx="{_pid}"]').click()
                pg.wait_for_timeout(220)
                st = pg.evaluate(MX_JS) or {}
                _first = str(st.get("first") or "")
                _fmt_ok = (len(_first) >= _len and _first[:4].isdigit())
                out.append((f"1280px '{_lab}' 전환 → 표 {st.get('rows')}행 · 첫 행 '{_first}' · 선 {st.get('lines')}개",
                            st.get("rows") == _rows and st.get("on") == [_pid]
                            and st.get("lines") == 5 and _fmt_ok))
            # 범례 켜기/끄기
            pg.locator('[data-mxleg="wti"]').click()
            pg.wait_for_timeout(200)
            off = pg.evaluate(MX_JS) or {}
            pg.locator('[data-mxleg="wti"]').click()
            pg.wait_for_timeout(200)
            back = pg.evaluate(MX_JS) or {}
            out.append((f"범례 클릭 → 유가선 끔(선 {off.get('lines')}개·off {off.get('legendOff')}) → 되살림({back.get('lines')}개)",
                        off.get("lines") == 4 and off.get("legendOff") == 1 and back.get("lines") == 5))
            # 크로스헤어 툴팁 — 네 지표가 한 번에 보이는지
            pg.locator('.mx-chart').scroll_into_view_if_needed()
            pg.wait_for_timeout(150)
            _box = pg.evaluate("""() => { const r = document.querySelector('.mx-chart').getBoundingClientRect();
              return { x: r.x, y: r.y, w: r.width, h: r.height }; }""")
            pg.mouse.move(_box["x"] + _box["w"] * 0.55, _box["y"] + _box["h"] * 0.5)
            pg.wait_for_timeout(250)
            tip = pg.evaluate("""() => { const t = document.querySelector('.mx-tip');
              return { hidden: t.hidden, text: t.textContent.replace(/\\s+/g, ' ').trim() }; }""")
            out.append(("크로스헤어 툴팁에 금리·물가·유가·시총 동시 표시",
                        (not tip["hidden"]) and all(k in tip["text"] for k in ("국고채 10년", "물가", "WTI", "시가총액"))))
            pg.mouse.move(5, 5)

            # (4-d) 🏻 채권 탭 — 미국 장단기 금리차 vs S&P 500·코스피의 일·주·월·연·모드·범례·툴팁(데스크톱)
            pg.wait_for_selector('.us-chart', timeout=30000)
            pg.wait_for_timeout(200)
            us0 = pg.evaluate(US_JS) or {}
            out += [
                (f"1280px 금리차 카드: 선 3개 · KPI 3개 · 역전끔 {us0.get('bands')}개 · 표 {us0.get('cols')}열",
                 us0.get("lines") == 3 and us0.get("kpis") == 3 and (us0.get("bands") or 0) >= 3
                 and us0.get("cols") == 5 and not us0.get("bad") and us0.get("badPath") == 0),
                (f"1280px 금리차 카드 KPI 3열 · 상태 배지 {us0.get('badges')}",
                 us0.get("kpiCols") == 3 and len(us0.get("badges") or []) >= 1),
                (f"1280px 금리차 카드 지수 표시 전환 {us0.get('modes')}(기본 {us0.get('modeOn')})",
                 (us0.get("modes") or []) == ["base", "actual"] and (us0.get("modeOn") or []) == ["base"]),
            ]
            _uneed = {"daily": (30, 10), "weekly": (30, 10), "monthly": (36, 7), "yearly": (25, 4)}
            for _pid, (_rows, _len) in _uneed.items():
                pg.locator(f'[data-us="{_pid}"]').click()
                pg.wait_for_timeout(220)
                st = pg.evaluate(US_JS) or {}
                _first = str(st.get("first") or "")
                _fmt_ok = (len(_first) >= _len and _first[:2].isdigit())
                _rows_ok = (st.get("rows") or 0) >= _rows if _pid == "yearly" else st.get("rows") == _rows
                out.append((f"1280px 금리차 '{_pid}' 전환 → 표 {st.get('rows')}행 · 첫 행 '{_first}' · 선 {st.get('lines')}개",
                            _rows_ok and st.get("on") == [_pid]
                            and st.get("lines") == 3 and _fmt_ok))
            # 지수 표시 전환 — 기준=100 → 실제 지수(우측 축 숫자가 지수값으로 바뀐다)
            pg.locator('[data-usmode="actual"]').click()
            pg.wait_for_timeout(220)
            act = pg.evaluate("""() => {
              const ax = [...document.querySelectorAll('.us-axis:not(.spread)')].map(t => t.textContent.trim());
              const on = [...document.querySelectorAll('[data-usmode].on')].map(b => b.getAttribute('data-usmode'));
              return { axes: ax, on: on, lines: document.querySelectorAll('.us-chart .us-line').length,
                       bad: /\\bundefined\\b|\\bNaN\\b/.test(document.querySelector('.us-card').innerHTML) };
            }""") or {}
            pg.locator('[data-usmode="base"]').click()
            pg.wait_for_timeout(220)
            bak = pg.evaluate(US_JS) or {}
            out.append((f"1280px '실제 지수' 전환 → 우측 축 {act.get('axes', [])[:3]}",
                        act.get("on") == ["actual"] and act.get("lines") == 3 and not act.get("bad")
                        and any("," in a for a in (act.get("axes") or []))
                        and (bak.get("modeOn") or []) == ["base"]))
            # 범례 켜기/끄기
            pg.locator('[data-usleg="kospi"]').click()
            pg.wait_for_timeout(200)
            uoff = pg.evaluate(US_JS) or {}
            pg.locator('[data-usleg="kospi"]').click()
            pg.wait_for_timeout(200)
            uback = pg.evaluate(US_JS) or {}
            out.append((f"금리차 카드 범례 클릭 → 코스피선 끔(선 {uoff.get('lines')}개·off {uoff.get('legendOff')}) → 되살림({uback.get('lines')}개)",
                        uoff.get("lines") == 2 and uoff.get("legendOff") == 1 and uback.get("lines") == 3))
            # 크로스헤어 툴팁 — 금리차·S&P 500·코스피가 한 번에, 지수는 실제 값으로
            pg.locator('.us-chart').scroll_into_view_if_needed()
            pg.wait_for_timeout(150)
            _ubox = pg.evaluate("""() => { const r = document.querySelector('.us-chart').getBoundingClientRect();
              return { x: r.x, y: r.y, w: r.width, h: r.height }; }""")
            pg.mouse.move(_ubox["x"] + _ubox["w"] * 0.6, _ubox["y"] + _ubox["h"] * 0.5)
            pg.wait_for_timeout(250)
            utip = pg.evaluate("""() => { const t = document.querySelector('.us-tip');
              return { hidden: t.hidden, text: t.textContent.replace(/\\s+/g, ' ').trim() }; }""")
            out.append((f"금리차 카드 툴팁: '{utip['text'][:70]}'",
                        (not utip["hidden"]) and all(k in utip["text"] for k in ("10Y−2Y", "S&P 500", "코스피"))))
            # (4-e) 🇺🇸 미국 기준금리 사이클 vs 3대 주가지수(데스크톱) — 기간·모드·범례·툴팁
            pg.wait_for_selector('.fed-chart', timeout=30000)
            pg.wait_for_timeout(200)
            fd0 = pg.evaluate(FED_JS) or {}
            out += [
                (f"1280px 기준금리 카드: 선 {fd0.get('lines')}개 · KPI {fd0.get('kpis')}개 · 띠 {fd0.get('band')}개 · 표 {fd0.get('cols')}열",
                 fd0.get("lines") == 4 and fd0.get("kpis") == 3 and (fd0.get("band") or 0) >= 100
                 and fd0.get("cols") == 8 and not fd0.get("bad") and fd0.get("badPath") == 0),
                (f"1280px 기준금리 카드 KPI 3열 · 범례 {fd0.get('legs')}개 · 기간 {fd0.get('segs')}(기본 {fd0.get('on')})",
                 fd0.get("kpiCols") == 3 and (fd0.get("legs") or 0) == 4
                 and (fd0.get("segs") or []) == ["all", "20", "10", "5"] and (fd0.get("on") or []) == ["all"]),
            ]
            _frange = {}
            for _fid in ("20", "10", "5", "all"):
                pg.locator(f'[data-fedspan="{_fid}"]').click()
                pg.wait_for_timeout(220)
                st = pg.evaluate(FED_JS) or {}
                _frange[_fid] = str((st.get("rangeTxt") or "").split(" ~ ")[0])
                out.append((f"1280px 기준금리 '{_fid}' 전환 → 구간 '{str(st.get('rangeTxt'))[:26]}' · 표 {st.get('rows')}행 · 선 {st.get('lines')}개",
                            (st.get("rows") or 0) >= 12 and st.get("on") == [_fid]
                            and st.get("lines") == 4 and not st.get("badPath")))
            out.append((f"1280px 기준금리 기간이 구간 라벨에 그대로 반영({_frange.get('all')}/{_frange.get('20')}/{_frange.get('10')}/{_frange.get('5')})",
                        _frange.get("all", "").startswith("1992")
                        and _frange.get("20", "") > _frange.get("all", "zzz")
                        and _frange.get("10", "") > _frange.get("20", "zzz")
                        and _frange.get("5", "") > _frange.get("10", "zzz")))
            pg.locator('[data-fedmode="actual"]').click()
            pg.wait_for_timeout(220)
            fact = pg.evaluate("""() => {
              const ax = [...document.querySelectorAll('.fed-axis.idx')].map(t => t.textContent.trim());
              const on = [...document.querySelectorAll('[data-fedmode].on')].map(b => b.getAttribute('data-fedmode'));
              return { axes: ax, on: on, lines: document.querySelectorAll('.fed-chart .fed-seq').length,
                       bad: /\\bundefined\\b|\\bNaN\\b/.test(document.querySelector('.fed-card').innerHTML) };
            }""") or {}
            pg.locator('[data-fedmode="base"]').click()
            pg.wait_for_timeout(220)
            fbak = pg.evaluate(FED_JS) or {}
            out.append((f"1280px 기준금리 '실제 지수' 전환 → 우측 축 {fact.get('axes', [])[:3]}",
                        fact.get("on") == ["actual"] and fact.get("lines") == 4 and not fact.get("bad")
                        and any("," in a for a in (fact.get("axes") or []))))
            pg.locator('[data-fedleg="nasdaq"]').click()
            pg.wait_for_timeout(200)
            foff = pg.evaluate(FED_JS) or {}
            pg.locator('[data-fedleg="nasdaq"]').click()
            pg.wait_for_timeout(200)
            fback = pg.evaluate(FED_JS) or {}
            out.append((f"기준금리 카드 범례 클릭 → 나스닥선 끔(선 {foff.get('lines')}개) → 되살림({fback.get('lines')}개)",
                        foff.get("lines") == 3 and fback.get("lines") == 4))
            pg.locator('.fed-chart').scroll_into_view_if_needed()
            pg.wait_for_timeout(150)
            _fbox = pg.evaluate("""() => { const r = document.querySelector('.fed-chart').getBoundingClientRect();
              return { x: r.x, y: r.y, w: r.width, h: r.height }; }""")
            pg.mouse.move(_fbox["x"] + _fbox["w"] * 0.55, _fbox["y"] + _fbox["h"] * 0.5)
            pg.wait_for_timeout(250)
            ftip = pg.evaluate("""() => { const t = document.querySelector('.fed-tip');
              return { hidden: t.hidden, text: t.textContent.replace(/\\s+/g, ' ').trim() }; }""")
            out.append((f"기준금리 카드 툴팁: '{ftip['text'][:60]}'",
                        (not ftip["hidden"]) and all(k in ftip["text"] for k in ("기준금리", "2년물", "S&P 500", "나스닥", "다우"))))
            pg.mouse.move(5, 5)
            ctx.close()

            # (5) 스크린샷 — 카드가 화면 안에 통째로 들어오는 높이에서 찍어야 고정 헤더가 겹치지 않는다
            _module = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))   # stock-platform/
            _shot = _os.path.join(_os.path.dirname(_module), "downloads",
                                  "stock-sectors-themes-20261202.png")
            _shot2 = _os.path.join(_os.path.dirname(_module), "downloads",
                                   "stock-sector-stocks-list-20261202.png")
            ctx = browser.new_context(viewport={"width": 1280, "height": 1800})
            pg = ctx.new_page()
            pg.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            pg.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
            pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=20000)
            # 고정 헤더(상단바·탭)가 카드 위에 겹쳐 찍히지 않게 캡처 동안만 감춘다
            pg.add_style_tag(content=".topbar, .tabs { display: none !important; }")

            def _card_shot(path: str) -> None:
                # 카드를 화면 안으로 끌어온 뒤, 보이는 그 자리를 그대로 잘라 찍는다
                pg.evaluate("""() => {
                  const r = document.querySelector('.hm-card').getBoundingClientRect();
                  window.scrollBy(0, r.top - 8);
                }""")
                pg.wait_for_timeout(120)
                box = pg.evaluate("""() => {
                  const r = document.querySelector('.hm-card').getBoundingClientRect();
                  return { x: Math.max(0, r.left), y: Math.max(0, r.top),
                           width: Math.min(r.width, innerWidth), height: Math.min(r.height, innerHeight) };
                }""")
                pg.screenshot(path=path, clip=box)

            _card_shot(_shot)                                   # 업종·테마 히트맵 화면
            pg.locator(f'#sectorMap .hm-tile[data-sector="{expect_top}"]').first.click()
            pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=20000)
            pg.wait_for_timeout(150)
            _card_shot(_shot2)                                  # 큐브 → 소속 종목 리스트
            ctx.close()

            # (5-b) 🏦 채권 탭 — 국고채금리·물가·유가·시총 네 변수 시계열 화면
            _shot3 = _os.path.join(_os.path.dirname(_module), "downloads",
                                   "stock-macro-yield-cpi-mcap-20261202.png")
            ctx = browser.new_context(viewport={"width": 1280, "height": 1500})
            pg = ctx.new_page()
            pg.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            goto_view(pg, 'bonds')
            pg.wait_for_selector(".mx-chart", timeout=30000)
            pg.wait_for_timeout(300)
            pg.add_style_tag(content=".topbar, .tabs { display: none !important; }")
            pg.evaluate("""() => {
              const r = document.querySelector('.mx-card').getBoundingClientRect();
              window.scrollBy(0, r.top - 8);
            }""")
            pg.wait_for_timeout(150)
            _mbox = pg.evaluate("""() => {
              const r = document.querySelector('.mx-card').getBoundingClientRect();
              return { x: Math.max(0, r.left), y: Math.max(0, r.top),
                       width: Math.min(r.width, innerWidth),
                       height: Math.min(r.height, innerHeight) };
            }""")
            pg.screenshot(path=_shot3, clip=_mbox)
            _shot_ok = _os.path.exists(_shot3) and _os.path.getsize(_shot3) > 20000
            out.append((f"스크린샷 저장: {_os.path.basename(_shot3)}"
                        f"({_os.path.getsize(_shot3) // 1024 if _os.path.exists(_shot3) else 0} KB)", _shot_ok))
            ctx.close()

            # (5-c) 🏻 채권 탭 — 미국 장단기 금리차 vs S&P 500·코스피 카드(요청된 스크린샷)
            _shot4 = _os.path.join(_os.path.dirname(_module), "downloads",
                                   "stock-us-spread-vs-stocks-20261202.png")
            ctx = browser.new_context(viewport={"width": 1280, "height": 2100})
            pg = ctx.new_page()
            pg.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            goto_view(pg, 'bonds')
            pg.wait_for_selector(".us-chart", timeout=30000)
            pg.wait_for_timeout(350)
            # 고정 헤더가 카드 위에 겹쳐 찍히지 않게 캐쳘 동안만 감춘다
            pg.add_style_tag(content=".topbar, .tabs { display: none !important; }")
            pg.locator('.us-card').scroll_into_view_if_needed()
            pg.wait_for_timeout(150)
            pg.locator('.us-card').screenshot(path=_shot4)
            _shot4_ok = _os.path.exists(_shot4) and _os.path.getsize(_shot4) > 20000
            out.append((f"스크린샷 저장: {_os.path.basename(_shot4)}"
                        f"({_os.path.getsize(_shot4) // 1024 if _os.path.exists(_shot4) else 0} KB)", _shot4_ok))
            ctx.close()

            # ---------------------------------------------------------------- (6) 전 화면 버튼 실클릭 점검
            # 태블릿 세로(768) 에서 10개 탭의 주요 버튼을 실제로 눌러, 누르기 전/후 화면이 바뀌는지 본다.
            ctx = browser.new_context(viewport={"width": 1024, "height": 1200}, has_touch=True)
            pg = ctx.new_page()
            pg.on("dialog", lambda d: d.accept())          # 삭제 확인창은 '확인'을 누른다
            js_errors = []
            reqs = []
            pg.on("pageerror", lambda e: js_errors.append(str(e)))
            pg.on("request", lambda r: reqs.append(r.url))
            pg.goto(base + "/index.html", wait_until="networkidle", timeout=120000)
            pg.wait_for_selector("#sectorMap .hm-tile", timeout=60000)

            def jss(src, arg=None):
                return pg.evaluate(src, arg) if arg is not None else pg.evaluate(src)

            missing_sel = []

            def click_sel(sel, idx=0):
                try:
                    pg.locator(sel).nth(idx).click(timeout=6000)
                    pg.wait_for_timeout(120)
                    return True
                except Exception:
                    try:                                   # 고정 헤더 등에 가려졌으면 한 번 더(강제 클릭)
                        pg.locator(sel).nth(idx).click(timeout=4000, force=True)
                        pg.wait_for_timeout(120)
                        return True
                    except Exception:
                        missing_sel.append(sel)
                        return False

            def click_view(view):
                """8개 메뉴 구조 — 묶음 메뉴를 먼저 누르고, 묶인 화면이면 하위 탭을 이어서 누른다."""
                group, sub = VIEW_GROUPS.get(view, (view, None))
                ok = click_sel("#tab-" + group)
                if sub:
                    ok = click_sel('.subnav[data-group="%s"] .subtab[data-tab="%s"]' % (group, sub)) and ok
                return ok

            def body_len():
                return len(jss("() => document.querySelector('#main').innerText"))

            def first_row_text():
                return jss("() => (document.querySelector('#sectorDetail .hm-stk-row')||{}).innerText || ''")

            def rows():
                return jss("() => document.querySelectorAll('#sectorDetail .hm-stk-row').length")

            # 1) 헤더 버튼 — 테마 전환 / 새로고침 / 공유
            t0 = jss("() => document.documentElement.getAttribute('data-theme')")
            click_sel("#themeBtn")
            t1 = jss("() => document.documentElement.getAttribute('data-theme')")
            out.append(("버튼: 주야 테마 전환", t0 != t1 and t1 in ("dark", "light")))
            click_sel("#themeBtn")

            click_sel("#shareBtn")
            menu_open = jss("() => !document.querySelector('#shareMenu').hidden")
            click_sel('[data-share="copy"]')
            toast = jss("() => ({on: document.querySelector('#toast').classList.contains('is-on'),"
                        " text: document.querySelector('#toast').textContent})")
            out.append(("버튼: 공유 메뉴 열기 → 링크 복사 토스트",
                        bool(menu_open) and bool(toast["on"]) and "복사" in toast["text"]))
            click_sel("#shareBtn")

            reqs.clear()
            click_sel("#reloadBtn")
            pg.wait_for_selector("#sectorMap .hm-tile", timeout=60000)
            pg.wait_for_timeout(600)
            out.append(("버튼: 새로고침(데이터 재요청)",
                        any("market_data.json" in u and "t=" in u for u in reqs)))

            # 2) 8개 메뉴 · 16개 화면 전환 (묶인 메뉴는 하위 탭까지)
            tab_ids = ["indices", "decision", "reversal", "supply", "liquidity", "bonds", "screener",
                       "daytrading", "rising", "vcp", "etfall", "chart", "company", "report", "portfolio", "paper"]
            tab_ok = []
            for tid in tab_ids:
                click_view(tid)
                shown = jss("(t) => { const p = document.querySelector('#panel-' + t);"
                            " return !!p && !p.hidden; }", tid)
                active = jss("(t) => { const g = t.groupKey, s = t.tab;"
                             " const gt = document.querySelector('#tab-' + g);"
                             " const st = document.querySelector('.subnav[data-group=\"' + g + '\"] .subtab[data-tab=\"' + s + '\"]');"
                             " return !!gt && gt.classList.contains('is-active') && (!st || st.classList.contains('is-active')); }",
                             {"groupKey": VIEW_GROUPS.get(tid, (tid, None))[0], "tab": tid})
                length = body_len()
                tab_ok.append((tid, shown, active, length > 120))
            failed_tabs = [t + "(표시" + ("O" if a else "X") + "·활성" + ("O" if b else "X") + "·길이" + ("O" if c else "X") + ")"
                           for t, a, b, c in tab_ok if not (a and b and c)]
            out.append(("버튼: 8개 메뉴 · 16개 화면 전환" + ("(" + ", ".join(failed_tabs) + " 실패)" if failed_tabs else " 전부 통과"),
                        all(a and b and c for _t, a, b, c in tab_ok)))

            # 3) 지수·시황 — 업종/테마 전환 · 큐브 · 정렬 · 전체보기 · 접이식
            click_view("indices")
            pg.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
            click_sel('[data-hmview="themes"]')
            themes_tiles = jss("() => document.querySelectorAll('#sectorMap .hm-tile').length")
            themes_on = jss("() => { const b = document.querySelector('[data-hmview=\"themes\"]');"
                            " return b && b.classList.contains('is-on'); }")
            out.append(("버튼: 업종별 → 테마별 전환", themes_tiles >= 20 and bool(themes_on)))
            click_sel('[data-hmview="industries"]')

            click_sel("#sectorMap .hm-tile")
            pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=15000)
            out.append(("버튼: 트리맵 큐브 클릭 → 소속 종목 표시", rows() >= 20))

            # 첫 화면(페이지를 새로 연 직후)의 정렬 버튼도 눌리는지 — 첫 화면 '등락률순' 먹통 버그 회귀 검사
            pg.reload(wait_until="networkidle")
            pg.wait_for_selector("#sectorDetail .hm-stk-row", timeout=60000)
            first_cap = first_row_text()
            click_sel('[data-hmsort="chg"]')
            first_chg = first_row_text()
            chg_on = jss("() => { const b = document.querySelector('[data-hmsort=\"chg\"]');"
                         " return b && b.classList.contains('is-on'); }")
            chg_desc = jss("() => {"
                           " const v = [...document.querySelectorAll('#sectorDetail .hm-stk-c')].slice(0, 12).map(e => {"
                           "   const t = e.textContent; const n = parseFloat(t.replace(/[^0-9.]/g, ''));"
                           "   return /^[-\u2013]/.test(t) ? -n : n;"
                           " }).filter(x => !isNaN(x));"
                           " return v.length > 5 && v.slice(0, -1).every((x, i) => x >= v[i + 1]); }")
            out.append(("버튼: 첫 화면 '등락률순' 클릭 → 순서 변경('" + first_cap[:8] + "'→'" + first_chg[:8] + "')",
                        bool(first_cap) and first_cap != first_chg and bool(chg_on) and bool(chg_desc)))
            click_sel('[data-hmsort="cap"]')
            out.append(("버튼: '시총순' 되돌리기", first_row_text() == first_cap))

            n_before = rows()
            click_sel("[data-hmmore]")
            n_after = rows()
            out.append(("버튼: 소속 종목 전체 보기(" + str(n_before) + "→" + str(n_after) + "줄)", n_after > n_before))
            click_sel("[data-hmmore]")

            # 💸 지수 탭 4단 Money Flow 개편(2026-12-20): '오늘의 시황' 줄은 '📖 자세히 보기'(#indexMore) 접기 안에 있다 → 먼저 접기를 연다
            if jss("() => { const d = document.querySelector('#indexMore'); return !!d && !d.open; }"):
                click_sel("#indexMore > summary")
                pg.wait_for_timeout(150)
            click_sel(".strip-more summary")
            out.append(("버튼: '기타 환율·변동성' 펼치기",
                        bool(jss("() => document.querySelector('.strip-more').open"))))
            if jss("() => document.querySelectorAll('.note-fold').length"):
                pg.locator(".note-fold summary").first.click()
                pg.wait_for_timeout(100)
                out.append(("버튼: '산출 기준' 펼치기",
                            bool(jss("() => document.querySelector('.note-fold').open"))))

            # 4) 유동성 — 일/주/월/분기/연
            click_view("liquidity")
            krr_ids = jss("() => [...document.querySelectorAll('[data-krr]')].map(b => b.getAttribute('data-krr'))")
            krr_ok = []
            for pid in krr_ids:
                click_sel('[data-krr="' + pid + '"]')
                on = jss("(p) => { const b = document.querySelector('[data-krr=\"' + p + '\"]');"
                         " return b && b.classList.contains('on'); }", pid)
                txt = jss("() => (document.querySelector('#liquidityBody')||{}).innerText || ''")
                krr_ok.append((pid, bool(on), len(txt)))
            bad_krr = [p for p, o, l in krr_ok if not (o and l > 500)]
            out.append(("버튼: 유동성 기간 " + str(len(krr_ids)) + "개" + ("(" + ", ".join(bad_krr) + " 실패)" if bad_krr else " 전부 반응"),
                        len(krr_ids) >= 4 and not bad_krr))

            # 5) 종목 발굴 — 시장 필터 · 검색 · 코스피/코스닥 · 더 보기 · 검증 전략 칩 · 표 정렬
            click_view("screener")
            mkt_ids = jss("() => [...document.querySelectorAll('[data-asset]')].map(b => b.getAttribute('data-asset'))")
            mkt_rows = []
            for mid in mkt_ids:
                click_sel('[data-asset="' + mid + '"]')
                mkt_rows.append((mid, jss("() => document.querySelectorAll('#screenBody tbody tr').length")))
            out.append(("버튼: 종목 발굴 시장 필터 " + str(len(mkt_ids)) + "개 " + str(mkt_rows),
                        len(mkt_ids) >= 3 and all(n > 0 for _m, n in mkt_rows)))

            # 한국 350종목 — 코스피/코스닥 좁히기
            click_sel('[data-asset="KR"]')
            total_kr = jss("() => { const m = (document.querySelector('.ss-count')||{}).textContent;"
                           " return m ? parseInt(m.replace(/[^0-9]/g,''), 10) : 0; }")
            click_sel('[data-skx="KOSPI"]')
            kospi_n = jss("() => { const m = (document.querySelector('.ss-count')||{}).textContent;"
                          " return m ? parseInt(m.replace(/[^0-9]/g,''), 10) : 0; }")
            click_sel('[data-skx="KOSDAQ"]')
            kosdaq_n = jss("() => { const m = (document.querySelector('.ss-count')||{}).textContent;"
                           " return m ? parseInt(m.replace(/[^0-9]/g,''), 10) : 0; }")
            click_sel('[data-skx="ALL"]')
            out.append(("버튼: 코스피 200/코스닥 150 필터(한국 " + str(total_kr) + " = " +
                        str(kospi_n) + "+" + str(kosdaq_n) + ")",
                        total_kr >= 300 and kospi_n >= 150 and kosdaq_n >= 100
                        and abs(kospi_n + kosdaq_n - total_kr) <= 2))

            # 종목명 검색
            if jss("() => !!document.querySelector('#screenQuery')"):
                pg.fill("#screenQuery", "삼성")
                pg.wait_for_timeout(400)
                found = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
                names = jss("() => (document.querySelector('#screenBody tbody')||{}).innerText || ''")
                pg.fill("#screenQuery", "")
                pg.wait_for_timeout(300)
                out.append(("버튼: 종목 발굴 검색('삼성' → " + str(found) + "행)", 0 < found <= 30 and "삼성" in names))
            else:
                out.append(("버튼: 종목 발굴 검색", False))

            # 표가 길면 '더 보기'로 나눠 그린다(350행을 한 번에 그리지 않음)
            if jss("() => !!document.querySelector('[data-screenmore]')"):
                before_n = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
                click_sel("[data-screenmore]")
                after_n = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
                out.append(("버튼: 종목 발굴 더 보기(" + str(before_n) + "→" + str(after_n) + "행)", after_n > before_n))
            else:
                out.append(("버튼: 종목 발굴 더 보기(행 수 적어 버튼 없음)", True))
            preset_ids = jss("() => [...document.querySelectorAll('[data-preset]')].map(b => b.getAttribute('data-preset'))")
            # 마지막 프리셋(C7 주도주)은 시장 국면에 따라 0종목일 수 있으므로,
            # 픽스처로는 항상 종목이 있는 'supply' 프리셋을 쓴다(비어 있으면 마지막).
            last_preset = "supply" if "supply" in preset_ids else (preset_ids[-1] if preset_ids else "")
            if last_preset:
                click_sel('[data-preset="' + last_preset + '"]')
            preset_on = jss("(p) => { const b = document.querySelector('[data-preset=\"' + p + '\"]');"
                            " return b && b.classList.contains('on'); }", last_preset)
            out.append(("버튼: 종목 발굴 검증 전략 칩(" + str(len(preset_ids)) + "개 중 마지막)", bool(preset_on)))
            click_sel('[data-mkt="KR"]')
            sort_before = jss("() => (document.querySelector('#screenBody tbody tr')||{}).innerText || ''")
            ths = jss("() => [...document.querySelectorAll('#screenBody th[data-sort]')].map(t => t.getAttribute('data-sort'))")
            if ths:
                pick_th = "change_pct" if "change_pct" in ths else ths[0]
                click_sel('#screenBody th[data-sort="' + pick_th + '"]')
                sort_after = jss("() => (document.querySelector('#screenBody tbody tr')||{}).innerText || ''")
                out.append(("버튼: 종목 발굴 표 머리글 정렬", sort_before != sort_after))
            else:
                out.append(("버튼: 종목 발굴 표 머리글 정렬", True))

            # 2026-12-20 단순화: 투자 기간·팀별 발굴·상태 카드는 '⚙️ 상세 필터·설정' 안쪽(기본 접힘) — 펼쳐서 조작한다.
            out.append(("버튼: 종목 발굴 ⚙️ 상세 필터·설정 기본 접힘",
                        jss("() => { const b = document.querySelector('[data-scradv]'); const p = document.querySelector('#scrAdv');"
                            " return !!b && !!p && p.hidden && b.getAttribute('aria-expanded') === 'false'; }")))
            click_sel("[data-scradv]")
            pg.wait_for_timeout(200)
            out.append(("버튼: ⚙️ 상세 필터·설정 펼치기(투자 기간·팀·카드·필터)",
                        jss("() => { const p = document.querySelector('#scrAdv');"
                            " return !!p && !p.hidden && document.querySelectorAll('#scrAdv .per-chip').length >= 4"
                            " && !!document.querySelector('#scrAdv #screenTeamSel'); }")))

            # 투자 기간 3단 — 칩을 누르면 그 기간 60점 이상만 그 기간 점수 순으로
            click_sel('[data-period="ALL"]')
            per_all = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
            per_badges = jss("() => document.querySelectorAll('#screenBody .per-badge').length")
            for pid in ("d", "m", "l"):
                click_sel('[data-period="' + pid + '"]')
                p_rows = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
                p_own = jss("() => document.querySelectorAll('#screenBody .per-badge." + pid + "').length")
                p_other = jss("() => document.querySelectorAll('#screenBody .per-badge.d, #screenBody .per-badge.m, #screenBody .per-badge.l').length") - p_own
                p_min = jss("() => [...document.querySelectorAll('#screenBody .per-badge b')].map(b => Number(b.textContent))")
                on = jss("(id) => { const b = document.querySelector('[data-period=\"' + id + '\"]');"
                         " return b && b.classList.contains('on'); }", pid)
                ok = bool(on) and p_rows > 0 and p_own > 0 and p_other == 0 and (not p_min or min(p_min) >= 60)
                out.append(("버튼: 기간 " + pid + " → " + str(p_rows) + "행 · 배지 " + str(p_own) + "개 · 최저 " +
                            (str(min(p_min)) if p_min else "-") + "점", ok))
            click_sel('[data-period="ALL"]')
            per_back = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
            out.append(("버튼: 기간 전체 복귀(" + str(per_back) + "행 · 배지 " + str(per_badges) + "개)",
                        per_back == per_all and per_badges > 0))

            # 🏆 종목발굴 ↔ 모의투자 — 팀별 발굴 선택 · 보유/다음 후보 배지 · 양방향 이동
            _tvals = jss("() => [...document.querySelectorAll('#screenTeamSel option')].map(o => o.value)")
            _ptall = json.loads(DATA).get("paper_trading", {}).get("teams", {})
            if len(_tvals) >= 11:
                click_sel("[data-reset]")            # 앞 단계의 시장·프리셋 필터를 모두 풀고 전체에서 본다
                pg.wait_for_timeout(200)
                pg.select_option("#screenTeamSel", "E")
                pg.wait_for_timeout(400)
                _e = jss("() => ({ rows: document.querySelectorAll('#screenBody tbody tr').length,"
                         " hold: document.querySelectorAll('#screenBody .pt-flag.hold').length,"
                         " next: document.querySelectorAll('#screenBody .pt-flag.next').length,"
                         " scope: (document.querySelector('#screenBody .ss-scope')||{}).textContent || '',"
                         " ranks: [...document.querySelectorAll('#screenBody .rank-cell')]"
                         ".map(c => (c.textContent||'').trim()).filter(t => /^[0-9]+$/.test(t)).slice(0, 6),"
                         " min: (document.querySelector('#screenBody .scr-team-info')||{}).textContent || '' })")
                _eheld = len((_ptall.get("E") or {}).get("positions") or [])
                _eranks = [str(i) for i in range(1, min(6, len(_e["ranks"])) + 1)]
                out.append(("버튼: 종목 발굴 🏆 E팀 발굴(보유 " + str(_e["hold"]) + " · 다음 후보 " +
                            str(_e["next"]) + " · " + str(_e["rows"]) + "행 · 순위 " + str(_e["ranks"]) + ")",
                            "E팀 발굴" in _e["scope"] and 0 < _e["hold"] <= _eheld and _e["rows"] > 0
                            and _e["rows"] == _e["hold"] + _e["next"] and _e["ranks"] == _eranks))
                pg.select_option("#screenTeamSel", "")
                pg.wait_for_timeout(300)
                _back = jss("() => document.querySelectorAll('#screenBody tbody tr').length")
                out.append(("버튼: 팀 해제 → 전체 종목 복귀(" + str(_back) + "행)", _back > _e["rows"]))
                _pt_n = jss("() => document.querySelectorAll('#screenBody .ptag').length")
                if _pt_n:
                    click_sel("#screenBody .ptag")
                    pg.wait_for_timeout(600)
                    _onpaper = jss("() => { const p = document.querySelector('#panel-paper');"
                                   " return !!p && !p.hidden && !!document.querySelector('#paperTeamDetail'); }")
                    out.append(("버튼: 종목 발굴 보유 배지(" + str(_pt_n) + "개) → 모의투자 팀 상세", bool(_onpaper)))
                    _disc = jss("() => { const b = document.querySelector('#paperBody [data-papertodisc]');"
                                " if (!b) return null; const k = b.getAttribute('data-papertodisc'); b.click(); return k; }")
                    pg.wait_for_timeout(600)
                    _selv = jss("() => { const s = document.querySelector('#screenTeamSel'); return s ? s.value : ''; }")
                    out.append(("버튼: 모의투자 팀 상세 → 종목발굴 그 팀 기준(" + str(_disc) + "→" + str(_selv) + ")",
                                bool(_disc) and _selv == _disc))
                    if _selv:
                        pg.select_option("#screenTeamSel", "")
                        pg.wait_for_timeout(250)
                    click_view("screener")
                else:
                    out.append(("버튼: 종목 발굴 보유 배지 → 모의투자 팀 상세(배지 없음)", True))

            # 6) 매집 포착 — 기간(5·10·20일)·조건·시장 필터·종목 이동
            click_view("rising")
            _per_seen = []
            for _p in ("5", "10", "20"):
                click_sel('[data-rise-period="' + _p + '"]')
                _per_seen.append((_p, bool(jss("(p) => { const b = document.querySelector('[data-rise-period=\"' + p + '\"]');"
                                               " return b && b.classList.contains('on'); }", _p)),
                                  jss("() => { const h = (document.querySelector('#risingBody .rise-table thead')||{}).innerText || '';"
                                      " return h.indexOf('최근 ' + (document.querySelector('[data-rise-period].on')||{}).getAttribute('data-rise-period') + '영업일 주가') >= 0; }")))
            out.append(("버튼: 매집 포착 기간 5·10·20일 전환 " + str([(p, ok1 and ok2) for p, ok1, ok2 in _per_seen]),
                        all(ok1 and ok2 for _p, ok1, ok2 in _per_seen)))
            click_sel('[data-rise-period="5"]')
            click_sel('[data-rise-tab="cond2"]')
            out.append(("버튼: 매집 포착 조건 2 전환",
                        bool(jss("() => { const b = document.querySelector('[data-rise-tab=\"cond2\"]');"
                                 " return b && b.classList.contains('on'); }"))))
            click_sel('[data-rise-asset="KR"]')
            out.append(("버튼: 매집 포착 시장 필터(한국)",
                        bool(jss("() => { const b = document.querySelector('[data-rise-asset=\"KR\"]');"
                                 " return b && b.classList.contains('on'); }"))))

            # 7) 차트 분석 — 종목 선택 · 기간 · 지표 칩
            click_view("chart")
            opts = jss("() => [...document.querySelectorAll('#symbolSelect option')].map(o => o.value)")
            target_val = next((o for o in opts if o.startswith("stock:")), None)
            if target_val:
                pg.select_option("#symbolSelect", target_val)
                pg.wait_for_timeout(500)
                picked = jss("() => (document.querySelector('#chartBody')||{}).innerText || ''")
                out.append(("버튼: 차트 종목 선택(select)", len(picked) > 500))
            else:
                out.append(("버튼: 차트 종목 선택(select)", False))
            click_sel('[data-period="3M"]')
            p3 = jss("() => { const b = document.querySelector('#chartBody [data-period=\"3M\"]'); return b && b.classList.contains('on'); }")
            click_sel('[data-period="1Y"]')
            p1 = jss("() => { const b = document.querySelector('#chartBody [data-period=\"1Y\"]'); return b && b.classList.contains('on'); }")
            click_sel('#chartBody [data-period="6M"]')
            out.append(("버튼: 차트 기간 3M/1Y 전환", bool(p3) and bool(p1)))
            # 2026-12-20: 관점 프리셋(📊 추세·🎯 지지·저항·⚡ 매매신호·📈 보조지표) — 누르면 그 지표만 그리고 핵심 해석이 바뀐다.
            VIEW_JS = """() => { const ci = document.querySelector('#chartBody .chart-insight');
              const on = document.querySelector('#chartBody [data-view].on');
              return { on: on ? on.getAttribute('data-view') : '',
                title: ci ? ((ci.querySelector('.ci-title')||{}).textContent||'') : '',
                nLines: ci ? ci.querySelectorAll('.ci-lines li').length : 0,
                text: ci ? (ci.innerText||'').replace(/\\s+/g,' ').trim() : '',
                chips: [...document.querySelectorAll('#chartBody .tech-toggle .chip.on')].map(x => x.getAttribute('data-tech')),
                panes: ['rsiChart','macdChart','stochChart'].filter(id => !!document.getElementById(id)),
                notes: !!document.querySelector('#chartBody .td9-cnote') || !!document.querySelector('#chartBody .elder-cnote') }; }"""
            view_ids = jss("() => [...document.querySelectorAll('#chartBody [data-view]')].map(b => b.getAttribute('data-view'))")
            _vw = {}
            for vid in ("trend", "level", "signal", "osc"):
                if vid in view_ids:
                    click_sel('#chartBody [data-view="' + vid + '"]')
                    pg.wait_for_timeout(350)
                _vw[vid] = jss(VIEW_JS)
            out.append(("버튼: 차트 관점 프리셋 4개(📊 추세·🎯 지지·저항·⚡ 매매신호·📈 보조지표) 1줄 칩",
                        view_ids == ["trend", "level", "signal", "osc"]))
            _vok = {
                "trend": (_vw["trend"]["on"] == "trend" and _vw["trend"]["nLines"] == 2 and "MA20" in _vw["trend"]["text"]
                          and _vw["trend"]["chips"] == ["ma"] and not _vw["trend"]["panes"] and not _vw["trend"]["notes"]),
                "level": (_vw["level"]["on"] == "level" and _vw["level"]["nLines"] == 2 and "지지" in _vw["level"]["text"]
                          and "VWAP" in _vw["level"]["text"]
                          and sorted(_vw["level"]["chips"]) == sorted(["sr", "fib", "ichimoku", "vwap"])
                          and not _vw["level"]["panes"]),
                "signal": (_vw["signal"]["on"] == "signal" and _vw["signal"]["nLines"] == 2
                           and "슈퍼트렌드" in _vw["signal"]["text"] and "TD 9" in _vw["signal"]["text"]
                           and sorted(_vw["signal"]["chips"]) == sorted(["supertrend", "td9", "elderMacd"])
                           and _vw["signal"]["notes"] and not _vw["signal"]["panes"]),
                "osc": (_vw["osc"]["on"] == "osc" and _vw["osc"]["nLines"] == 2 and "RSI" in _vw["osc"]["text"]
                        and "볼린저" in _vw["osc"]["text"]
                        and sorted(_vw["osc"]["chips"]) == sorted(["bb", "macd", "rsi", "stoch"])
                        and len(_vw["osc"]["panes"]) == 3),
            }
            out.append(("버튼: 차트 관점 전환 → 차트 지표·핵심 해석 2줄·보조 패널이 관점대로 바뀜 " + str(_vok),
                        all(_vok.values())))
            click_sel('#chartBody [data-view="trend"]')
            pg.wait_for_timeout(300)
            adv_before = jss("() => { const d = document.querySelector('#chartBody .chart-adv'); return !!d && d.open; }")
            click_sel('#chartBody .chart-adv > summary')
            pg.wait_for_timeout(250)
            adv_open = jss("() => { const d = document.querySelector('#chartBody .chart-adv'); return !!d && d.open; }")
            click_sel('#chartBody .chart-adv [data-tech="macd"]')
            pg.wait_for_timeout(350)
            macd_on = jss("() => { const b = document.querySelector('#chartBody .chart-adv [data-tech=\"macd\"]');"
                          " const d = document.querySelector('#chartBody .chart-adv');"
                          " const on = document.querySelector('#chartBody [data-view].on');"
                          " return { on: !!b && b.classList.contains('on'), open: !!d && d.open,"
                          " custom: !!document.querySelector('#chartBody .vp-custom'),"
                          " view: on && on.getAttribute ? (on.getAttribute('data-view') || '') : '' }; }")
            click_sel('#chartBody .chart-adv [data-tech="macd"]')
            pg.wait_for_timeout(350)
            macd_off = jss("() => { const b = document.querySelector('#chartBody .chart-adv [data-tech=\"macd\"]');"
                           " const on = document.querySelector('#chartBody [data-view].on');"
                           " return { off: !!b && !b.classList.contains('on'),"
                           " view: on && on.getAttribute ? (on.getAttribute('data-view') || '') : '' }; }")
            out.append(("버튼: 차트 ⚙️ 세부 지표 직접 선택(기본 접힘 → 펼침 → MACD 켜기/끄기 · 펼침 유지 · 관점 밖은 '직접 선택')",
                        (not adv_before) and adv_open and macd_on["on"] and macd_on["open"]
                        and macd_on["custom"] and macd_off["off"] and macd_off["view"] == "trend"))

            # 8) 보유종목 — 예시 넣기 · 목록 복사 · 비우기
            click_view("portfolio")
            click_sel("[data-pfsample]")
            pf_rows = jss("() => new Set(Array.from(document.querySelectorAll('#portfolioBody [data-pfdel]')).map(function (b) { return b.getAttribute('data-pfdel'); })).size")
            out.append(("버튼: 보유종목 예시 넣기(" + str(pf_rows) + "종목)", pf_rows >= 2))
            click_sel("[data-pfcopy]")
            out.append(("버튼: 보유·관심종목 목록 복사",
                        bool(jss("() => { const t = document.querySelector('#pfCopySrc');"
                                 " return !!t && String(t.value || t.textContent || '').length > 20; }"))))
            dels = jss("() => new Set(Array.from(document.querySelectorAll('#portfolioBody [data-pfdel]')).map(function (b) { return b.getAttribute('data-pfdel'); })).size")
            if click_sel("#portfolioBody [data-pfdel]"):
                after_del = jss("() => new Set(Array.from(document.querySelectorAll('#portfolioBody [data-pfdel]')).map(function (b) { return b.getAttribute('data-pfdel'); })).size")
                out.append(("버튼: 보유종목 삭제(" + str(dels) + "→" + str(after_del) + ")", after_del == dels - 1))
            else:
                out.append(("버튼: 보유종목 삭제", False))

            # 9) 기업분석 — 검색
            click_view("company")
            if jss("() => !!document.querySelector('#companyQuery')"):
                pg.fill("#companyQuery", "삼성전자")
                pg.press("#companyQuery", "Enter")          # 기업분석 검색은 Enter 로 실행된다
                pg.wait_for_timeout(700)
                txtc = jss("() => (document.querySelector('#companyBody')||{}).innerText || ''")
                out.append(("버튼: 기업분석 검색 입력 → 리포트", len(txtc) > 300))
            else:
                out.append(("버튼: 기업분석 검색 입력 → 리포트", False))

            # 10) 모의투자 — A/B/C 팀 전환
            click_view("paper")
            teams = jss("() => [...document.querySelectorAll('[data-paperteam]')].map(b => b.getAttribute('data-paperteam'))")
            team_ok = []
            for tm in teams:
                click_sel('[data-paperteam="' + tm + '"]')
                team_ok.append((tm, bool(jss("(t) => { const b = document.querySelector('[data-paperteam=\"' + t + '\"]');"
                                             " return b && b.classList.contains('on'); }", tm))))
            out.append(("버튼: 모의투자 팀 전환(" + str(len(teams)) + "개)",
                        len(teams) >= 2 and all(o for _t, o in team_ok)))

            # 10-b) 🔍 투자종목 통합 조회 — 입력·필터·이동 (2026-12-10 신설)
            click_view("paper")
            _pf = jss("""() => ({ input: !!document.querySelector('#paperSearch'),
              rows: document.querySelectorAll('#paperFindBody .ph-row').length,
              chips: document.querySelectorAll('#paperFindBody .ph-chip').length,
              chart: document.querySelectorAll('#paperFindBody [data-target^="stock:"]').length,
              badges: document.querySelectorAll('#paperFindBody .ph-team').length,
              wperf: !!document.querySelector('#paperBody table.wperf'),
              wfold: !!document.querySelector('#paperBody details.paper-wfold') })""")
            out.append((f"🔍 통합 조회 검색창·{_pf['rows']}줄·필터 {_pf['chips']}개·팀배지 {_pf['badges']}개·차트 {_pf['chart']}개",
                        _pf["input"] and _pf["rows"] >= 1 and _pf["chips"] >= 10
                        and _pf["chart"] >= 1 and _pf["badges"] >= 1))
            out.append(("리더보드 중복 성과표 제거 · 가중치 접이식(실브라우저)",
                        (not _pf["wperf"]) and bool(_pf["wfold"])))
            if _pf["input"]:
                _nm = jss("() => (document.querySelector('#paperFindBody .ph-name')||{}).innerText||''")
                pg.fill("#paperSearch", _nm)
                pg.wait_for_timeout(400)
                _qq = jss("""() => ({ rows: document.querySelectorAll('#paperFindBody .ph-row').length,
                  count: ((document.querySelector('#paperHoldCount')||{}).innerText||'').replace(/\\s+/g,' ').trim(),
                  hit: ((document.querySelector('#paperFindBody')||{}).innerText||'').indexOf(""" + json.dumps(_nm, ensure_ascii=False) + """) >= 0 })""")
                out.append((f"통합 조회 이름 검색 '{_nm}' → {_qq['rows']}줄 ({_qq['count']})",
                            _qq["rows"] == 1 and bool(_qq["hit"])))
                # 입력 중 포커스 유지 — 목록만 갱신되는지
                pg.click("#paperSearch")
                pg.fill("#paperSearch", "")
                pg.type("#paperSearch", "0", delay=80)
                pg.wait_for_timeout(250)
                _fo = jss("() => (document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : '')")
                out.append((f"통합 조회 입력 중 포커스 유지({_fo})", _fo == "paperSearch"))
                pg.fill("#paperSearch", "")
                pg.wait_for_timeout(350)
                _clr = jss("() => document.querySelectorAll('#paperFindBody .ph-row').length")
                out.append((f"통합 조회 검색 지우면 {_clr}줄 복귀", _clr == _pf["rows"]))
                if click_sel('#paperFindBody [data-phmarket="US"]'):
                    pg.wait_for_timeout(400)
                    _us = jss("""() => ({ rows: document.querySelectorAll('#paperFindBody .ph-row').length,
                      us: [...document.querySelectorAll('#paperFindBody .ph-row')].filter(r => (r.innerText||'').indexOf('미국') >= 0).length })""")
                    out.append((f"통합 조회 시장 필터 미국 → {_us['rows']}줄(미국 배지 {_us['us']})",
                                _us["rows"] >= 1 and _us["rows"] == _us["us"]))
                    click_sel('#paperFindBody [data-phmarket="all"]')
                    pg.wait_for_timeout(300)
                _tk = jss("() => { const b = document.querySelector('#paperFindBody [data-phgoto]'); return b ? b.getAttribute('data-phgoto') : ''; }")
                if _tk and click_sel('#paperFindBody [data-phgoto="' + _tk + '"]'):
                    pg.wait_for_timeout(800)
                    _on = jss("(t) => { const b = document.querySelector('[data-paperteam=\"' + t + '\"]'); return b ? b.classList.contains('on') : null; }", _tk)
                    _top = jss("() => { const e = document.querySelector('#paperTeamDetail'); return e ? Math.round(e.getBoundingClientRect().top) : -1; }")
                    out.append((f"통합 조회 팀 배지 '{_tk}' → 팀 상세 전환(상세 top {_top}px)", _on is True))
                _lk = jss("() => { const r = document.querySelector('#paperBody table.paper-table.leader tr[data-paperrow]'); return r ? r.getAttribute('data-paperrow') : ''; }")
                if _lk and click_sel("#paperBody table.paper-table.leader tr[data-paperrow=\"" + _lk + "\"]"):
                    pg.wait_for_timeout(800)
                    _lon = jss("(t) => { const b = document.querySelector('[data-paperteam=\"' + t + '\"]'); return b ? b.classList.contains('on') : null; }", _lk)
                    out.append((f"리더보드 행 '{_lk}' 클릭 → 팀 상세 전환", _lon is True))
                _code, _cname = jss("""() => { const b = document.querySelector('#paperFindBody [data-target^="stock:"]');
                   const row = b ? b.closest('.ph-row') : null;
                   return [b ? b.getAttribute('data-target').split(':')[1] : '', row ? ((row.querySelector('.ph-name')||{}).innerText||'') : '']; }""")
                if _code and click_sel('#paperFindBody [data-target="stock:' + _code + '"]'):
                    pg.wait_for_timeout(1200)
                    _ch = jss("""() => ({ hash: location.hash, shown: !((document.querySelector('#panel-chart')||{}).hidden),
                       txt: ((document.querySelector('#chartBody')||{}).innerText||'') })""")
                    out.append((f"통합 조회 [📊 차트] '{_cname}' → 차트 탭 열림({'#' + str(_code) if _ch['shown'] else '없음'})",
                                _ch["shown"] and _ch["hash"] == "#chart" and _cname in _ch["txt"]))
                    click_view("paper")
                    pg.wait_for_timeout(500)


            out.append(("버튼 점검 중 자바스크립트 오류 없음(" + "; ".join(js_errors[:2]) + ")", not js_errors))
            out.append(("점검한 버튼이 모두 화면에 있음(" + (", ".join(sorted(set(missing_sel))[:4]) or "없음") + ")",
                        not missing_sel))
            ctx.close()

            # 11) 모바일 헤더 겹침·본문 상단 가려짐 (2026-12-04 제보 버그)
            #   · 헤더: 제목 'Stock Insight' · '기준 …' 배지 · 버튼 4개가 1픽셀도 겹치지 않고,
            #     배지는 2번째 줄로 내려간다(≤768px 2단 헤더).
            #   · 본문: 아래로 스크롤한 뒤 탭을 바꾸거나 뒤로 가기로 돌아와도
            #     패널 제목·첫 카드가 고정 헤더+탭 바 밑으로 깔리지 않는다.
            for w2, h2 in ((390, 844), (360, 800)):
                c2 = browser.new_context(viewport={"width": w2, "height": h2}, device_scale_factor=2,
                                         is_mobile=True, has_touch=True)
                p2 = c2.new_page()
                p2.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                p2.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                hh = p2.evaluate(HEADER_JS)
                out += [
                    (f"{w2}px 모바일 헤더: 제목·기준 배지·버튼 {hh['btnCount']}개 겹침 {hh['overlap']}건(배지 2번째 줄 {hh['twoRows']})",
                     hh["overlap"] == 0 and hh["twoRows"] and hh["btnCount"] == 4),
                    (f"{w2}px 헤더 요소가 헤더 밖으로 넘치지 않음(넘침 {hh['outside']} · 문서 폭 {hh['docScrollW']} ≤ {w2})",
                     hh["outside"] == 0 and hh["docScrollW"] <= w2 + 1),
                    (f"{w2}px 제목 '{hh['h1Text']}' 잘림 없이 표시(오른쪽 {hh['h1Right']:.0f} < 배지 시작)",
                     bool(hh["h1Text"]) and not hh["h1Clip"]),
                ]
                # (11-a) 깊게 스크롤한 상태에서 탭 전환 → 본문 제목이 탭 바에 가려지지 않는다
                p2.evaluate("window.scrollTo(0, 1500)")
                p2.wait_for_timeout(150)
                goto_view(p2, 'reversal')
                p2.wait_for_timeout(600)
                sw = p2.evaluate(BODY_JS)
                out += [
                    (f"{w2}px 탭 전환 후 '{sw['h2']}' 제목 상단 {sw['headTop']}px ≥ 탭 바 아래 {sw['tabsBottom']}px",
                     sw["headTop"] is not None and sw["headTop"] >= sw["tabsBottom"] - 0.5),
                    # 2026-12-16부터 브랜드 헤더는 스크롤로 올라가고 대메뉴 바(.tabs)만 sticky(top:0)다.
                    # 탭을 바꾸면 본문 맨 위가 대메뉴 바 바로 아래에 붙도록 헤더 높이만큼만 내려간다(스크롤 = 탭 바 아래 시작).
                    (f"{w2}px 탭 전환 후 본문이 대메뉴 바 아래에 붙음(스크롤 {sw['scrollY']}px · 제목 {sw['headTop']}px ≥ {sw['tabsBottom']}px)",
                     sw["scrollY"] == 0 or sw["headTop"] >= sw["tabsBottom"] - 0.5),
                ]
                # (11-b) 뒤로 가기 — 예전에는 저장된 스크롤 위치가 되살아나 제목이 헤더 밑에 깔렸다
                p2.evaluate("window.scrollTo(0, 600)")
                p2.wait_for_timeout(150)
                goto_view(p2, 'indices')
                p2.wait_for_timeout(400)
                p2.go_back()
                p2.wait_for_timeout(700)
                bk = p2.evaluate(BODY_JS)
                out += [
                    (f"{w2}px 뒤로 가기 복원 후 '{bk['h2']}' 제목 상단 {bk['headTop']}px ≥ 탭 바 아래 {bk['tabsBottom']}px",
                     bk["headTop"] is not None and bk["headTop"] >= bk["tabsBottom"] - 0.5),
                    (f"{w2}px 뒤로 가기 복원 후 첫 카드 상단 {bk['firstTop']}px ≥ 탭 바 아래 {bk['tabsBottom']}px",
                     bk["firstTop"] is not None and bk["firstTop"] >= bk["tabsBottom"] - 0.5),
                ]
                c2.close()

            # (4-z-2) 매집·매도 시점 배지·3칸 가이드 — 1440/390/360 에서 겹침·넘침 0
            MK_JS = r"""() => {
              const panel = document.querySelector('#panel-reversal');
              const card = panel.querySelector('.tr-hist-card');
              const act = panel.querySelector('.tr-act');
              const svg = card.querySelector('svg.tr-hist');
              const sb = svg.getBoundingClientRect();
              const mk = [...card.querySelectorAll('.tr-mk')];
              const bx = e => e.getBoundingClientRect();
              const ov = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 &&
                                   Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5;
              const labels = [...card.querySelectorAll('text.ax-x, text.ax, text.cur, circle.dot, circle.halo')];
              const pairs = [];
              mk.forEach(g => labels.forEach(o => {
                if (ov(bx(g), bx(o))) pairs.push((g.getAttribute('data-mk') || '') + '/' + o.tagName.toLowerCase());
              }));
              for (let i = 0; i < mk.length; i++) for (let j = i + 1; j < mk.length; j++) {
                if (ov(bx(mk[i]), bx(mk[j]))) pairs.push('mk/mk');
              }
              const clipped = mk.filter(g => { const b = bx(g);
                return b.top < sb.top - 1 || b.bottom > sb.bottom + 1 ||
                  b.left < sb.left - 1 || b.right > sb.right + 1; }).length;
              const phases = [...card.querySelectorAll('.tr-phase')];
              const labelsX = [...card.querySelectorAll('text.ax-x')];
              let xOver = 0;
              for (let i = 0; i < labelsX.length; i++) for (let j = i + 1; j < labelsX.length; j++) {
                if (ov(bx(labelsX[i]), bx(labelsX[j]))) xOver++;
              }
              const cnt = k => card.querySelectorAll('.tr-mk.' + k).length;
              return {
                all: mk.length,
                buy1: cnt('buy1'), buy2: cnt('buy2'), cut1: cnt('cut1'), sell2: cnt('sell2'),
                texts: mk.map(g => (g.querySelector('text') || {}).textContent || '').join(','),
                sides: mk.map(g => (g.getAttribute('data-mk-side') || '')[0] + (g.getAttribute('data-mk-lane') || '')).join(','),
                pairsMk: (() => { let n = 0; for (let i = 0; i < mk.length; i++) for (let j = i + 1; j < mk.length; j++) {
                  if (ov(bx(mk[i]), bx(mk[j]))) n++; } return n; })(),
                curText: (card.querySelector('text.cur') || {}).textContent || '',
                curBelow: (() => { const t = card.querySelector('text.cur');
                  if (!t) return null;
                  const tb = bx(t);
                  const near = mk.filter(g => { const b = bx(g);
                    return Math.abs((b.left + b.right) / 2 - (tb.left + tb.right) / 2) < 44; });
                  if (!near.length) return null;
                  const gap = Math.round(tb.top - bx(near[near.length - 1]).bottom);
                  return gap < 0 ? 99 : gap; })(),
                overlap: pairs.length, pairs: pairs.slice(0, 4), clipped,
                phase: phases.length, phaseOn: card.querySelectorAll('.tr-phase.on').length,
                phaseKeys: [...card.querySelectorAll('.tr-phase')].map(e => e.getAttribute('data-phase')).join(','),
                phaseOver: phases.filter(e => e.scrollWidth > e.clientWidth + 1).length,
                phaseH: phases.length ? Math.round(Math.max(...phases.map(e => e.getBoundingClientRect().height))) : 0,
                act: !!act, actKey: act ? act.getAttribute('data-tr-act') : '',
                actText: act ? act.innerText.replace(/\s+/g, ' ').trim().slice(0, 120) : '',
                actOver: act ? act.scrollWidth > act.clientWidth + 1 : true,
                cardOver: card.scrollWidth > card.clientWidth + 1,
                chips: (() => {
                  const ch = [...panel.querySelectorAll('.tr-chip')];
                  let pairs2 = 0;
                  for (let i = 0; i < ch.length; i++) for (let j = i + 1; j < ch.length; j++) {
                    if (ov(bx(ch[i]), bx(ch[j]))) pairs2++;
                  }
                  const wrap = panel.querySelector('.tr-chips');
                  const wb = wrap ? bx(wrap) : null;
                  return {
                    count: ch.length,
                    rows: new Set(ch.map(e => Math.round(bx(e).top))).size,
                    pairs: pairs2,
                    clipped: ch.filter(e => { const b = bx(e);
                      return b.left < -1 || b.right > innerWidth + 1; }).length,
                    overflow: wrap ? ch.some(e => { const b = bx(e);
                      return b.right > wb.right + 1 || b.left < wb.left - 1; }) : true,
                    texts: ch.map(e => e.innerText.replace(/\s+/g, ' ').trim()).join(' | ')
                  };
                })(),
                news: (() => {
                  const c = panel.querySelector('.tr-news-card');
                  if (!c) return { has: false };
                  const rows = [...c.querySelectorAll('.tr-nw-row')];
                  const b = c.getBoundingClientRect();
                  return {
                    has: true,
                    rows: rows.length,
                    tags: rows.map(r => ((r.querySelector('.tag') || {}).textContent || '').trim()),
                    w: Math.round(b.width),
                    over: c.scrollWidth > c.clientWidth + 1,
                    rowOver: rows.filter(r => r.scrollWidth > r.clientWidth + 1).length,
                    score: ((c.querySelector('.tr-nw-score') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
                    bad: /undefined|NaN/.test(c.innerText || '')
                  };
                })(),
                xOver,
                docW: document.documentElement.scrollWidth, vw: innerWidth,
                bad: /undefined|NaN/.test(card.innerText || '')
              };
            }"""
            for w3, h3 in ((1440, 900), (390, 844), (360, 800)):
                ctx3 = browser.new_context(viewport={"width": w3, "height": h3}, is_mobile=(w3 < 700),
                                          has_touch=(w3 < 700), device_scale_factor=1 if w3 > 1000 else 2)
                pg3 = ctx3.new_page()
                _e3 = []
                pg3.on("pageerror", lambda e: _e3.append(str(e)))
                pg3.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                pg3.wait_for_selector("#sectorMap .hm-tile", timeout=30000)
                goto_view(pg3, 'reversal')
                pg3.wait_for_selector("#panel-reversal .tr-mk", timeout=30000)
                pg3.wait_for_timeout(350)
                mk = pg3.evaluate(MK_JS)
                _ptxt = mk["pairs"]
                out += [
                    (f"{w3}px 오늘의 행동 배너[{mk['actKey']}] '{mk['actText'][:64]}'",
                     bool(mk["act"]) and "오늘의 행동" in mk["actText"] and not mk["actOver"]
                     and mk["actKey"] in ("sell2", "buy2", "buy1", "cut1", "watch")
                     and any(k in mk["actText"] for k in ("2차 전면 방어·매도", "2차 본격 매집·보유",
                                                          "1차 선행 매집", "1차 선행 익절·축소", "관망"))),
                    (f"{w3}px ⑤ 2단계 배지 1차매집 {mk['buy1']}·2차매집 {mk['buy2']}·1차축소 {mk['cut1']}·"
                     f"2차매도 {mk['sell2']} / 기대 {TR_MK['buy1']}/{TR_MK['buy2']}/{TR_MK['cut1']}/{TR_MK['sell2']} "
                     f"· '{mk['texts']}'",
                     mk["buy1"] == TR_MK["buy1"] and mk["buy2"] == TR_MK["buy2"]
                     and mk["cut1"] == TR_MK["cut1"] and mk["sell2"] == TR_MK["sell2"]
                     and mk["all"] == TR_MK_ALL),
                    (f"{w3}px ⑤ 배지끼리 상호 겹침 {mk['pairsMk']}건 · 위/아래·줄 배치 {mk['sides']}",
                     mk["pairsMk"] == 0 and len(mk["sides"].split(',')) == TR_MK_ALL),
                    (f"{w3}px ⑤ 배지↔점·날짜·현재점수 라밸 겹침 {mk['overlap']}건{_ptxt} · 잘림 {mk['clipped']}개 · "
                     f"'100점' 라밸 아래 여유 {mk['curBelow']}px",
                     mk["overlap"] == 0 and mk["clipped"] == 0
                     and (mk["curBelow"] is None or mk["curBelow"] >= 2)),
                    (f"{w3}px ⑤ 아래 4단계 가이드 {mk['phase']}칸(지금 {mk['phaseOn']}) · "
                     f"{mk['phaseKeys']} · 넘침 {mk['phaseOver']}칸 · 높이 {mk['phaseH']}px",
                     mk["phase"] == 4 and mk["phaseOn"] == 1 and mk["phaseOver"] == 0
                     and mk["phaseKeys"] == "buy1,buy2,cut1,sell2"),
                    (f"{w3}px ③ 카드·문서 가로 넘침 없음(카드 {mk['cardOver']} · 문서 {mk['docW']} ≤ {mk['vw']})",
                     not mk["cardOver"] and mk["docW"] <= mk["vw"] + 1),
                    (f"{w3}px ⑤ 신호 칩 {mk['chips']['count']}개(줄 {mk['chips']['rows']}) · 겹침 {mk['chips']['pairs']}건"
                     f" · 칩 넘침 {mk['chips']['overflow']} · 화면 밖 {mk['chips']['clipped']}",
                     mk["chips"]["count"] == 5 and mk["chips"]["pairs"] == 0
                     and not mk["chips"]["overflow"] and mk["chips"]["clipped"] == 0),
                    (f"{w3}px ⑤ 뉴스 카드 폭 {mk['news']['w']} · 헤드라인 {mk['news']['rows']}건"
                     f"(태그 {','.join(mk['news']['tags'])}) · 넘침 {mk['news']['over']}/{mk['news']['rowOver']}",
                     bool(mk["news"].get("has")) and mk["news"]["rows"] == min(3, _nw_items)
                     and not mk["news"]["bad"]
                     and not mk["news"]["over"] and mk["news"]["rowOver"] == 0),
                    (f"{w3}px 날짜 라밸 겹침 {mk['xOver']} · undefined/NaN {mk['bad']} · JS 오류 {len(_e3)}",
                     mk["xOver"] == 0 and not mk["bad"] and not _e3),
                ]
                ctx3.close()

            # (6) 2026-12-07 보완 4종 — 차트·리포트 LIVE · 보유종목 리포트 연동 · 오늘의 종목 고도화 · ETF 이상치
            _pf_seed = ("localStorage.setItem('si-portfolio', JSON.stringify(["
                        "{code:'005930',name:'삼성전자',market:'KR',avg:186000,qty:40,targetPct:15,stopPct:7},"
                        "{code:'000660',name:'SK하이닉스',market:'KR',avg:280000,qty:5,targetPct:12,stopPct:8}]));")
            RT_JS = r"""() => { const c = window.__siCalc;
              c.rt.apply({ok:true, kis_configured:true, market_open:true,
                server_time_kst:'2026-12-07T14:05:11+09:00',
                indices:{KOSPI:{key:'KOSPI',name:'코스피',price:4100.55,change:12.3,change_pct:0.3}},
                supply:{KOSPI:{foreign_eok:-9888,institution_eok:4577,individual_eok:5210,
                  program:{arb_eok:-120,nonarb_eok:-12530,total_eok:-12650}}},
                stocks:[{code:'005930',price:186900,change:900,change_pct:0.48,open:186000,high:187400,
                  low:185600,volume:12000000,value_eok:4200}], warnings:[]});
              return {on: c.rt.state().on, open: c.rt.state().marketOpen}; }"""
            _ctx6 = browser.new_context(viewport={"width": 1440, "height": 950})
            _ctx6.add_init_script(_pf_seed)
            _pg6 = _ctx6.new_page()
            _e6 = []
            _pg6.on("pageerror", lambda e: _e6.append(str(e)))
            _pg6.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
            _pg6.wait_for_timeout(600)

            # ① 차트 · 리포트 현재가 LIVE
            goto_view(_pg6, "chart")
            _pg6.select_option("#symbolSelect", "stock:005930")
            _pg6.wait_for_timeout(500)
            _rt_in = _pg6.evaluate(RT_JS)
            _pg6.wait_for_timeout(600)
            _chart = _pg6.evaluate(r"""() => ({ px: ((document.querySelector('#rtPxNow')||{}).innerText||'').replace(/\s+/g,' ').trim(),
              live: !!document.querySelector('#rtPxNow .rt-live-badge, .rt-live-badge'),
              ohlc: ((document.querySelector('#ohlcNow')||{}).textContent||'').slice(0, 90),
              cand: !!document.querySelector('#priceChart') })""")
            out.append(("실시간(장중) 연결 → 차트 현재가·등락률에 KIS 값·LIVE 배지 "
                        f"'{_chart['px']}'", _rt_in.get("on") and _rt_in.get("open")
                        and "186,900" in _chart["px"] and _chart["live"]))
            out.append((f"실시간(장중) → 차트 오늘 마지막 봉(OHLC)을 KIS 시·고·저로 갱신 '{_chart['ohlc'][:64]}'",
                        "시 186,000" in _chart["ohlc"] and "종 186,900" in _chart["ohlc"]))

            goto_view(_pg6, "report")
            _pg6.wait_for_timeout(500)
            _pg6.fill("#reportQuery", "005930")
            _pg6.keyboard.press("Enter")
            _pg6.wait_for_timeout(700)
            _rp = _pg6.evaluate(r"""() => { const b = document.querySelector('#reportBody');
              return { name: ((b.querySelector('.rp-title b')||{}).textContent||''),
                price: ((b.querySelector('.rp-price b')||{}).textContent||''),
                live: !!b.querySelector('.rt-live-badge'),
                hold: b.querySelectorAll('.rp-hold-cell').length,
                state: ((b.querySelector('.rp-hold-state')||{}).textContent||'').trim(),
                me: !!b.querySelector('.rpl-me'),
                meNote: ((b.querySelector('.rpl-me-note')||{}).innerText||'').replace(/\s+/g,' ').trim(),
                chips: b.querySelectorAll('.rp-hold-chip').length,
                bad: /undefined|NaN/.test(b.innerText||'') }; }""")
            out.append((f"리포트 현재가 LIVE '{_rp['name']} {_rp['price']}' · 배지 {_rp['live']}",
                        "186,900" in _rp["price"] and _rp["live"] and not _rp["bad"]))
            out.append((f"리포트 '내 보유종목 기준' 카드 4칸 · 상태 '{_rp['state']}' · 가격 바 내 평단 마커 {_rp['me']}",
                        _rp["name"] == "삼성전자" and _rp["hold"] == 4 and _rp["me"] and _rp["chips"] >= 1
                        and "내 평단 186,000원" in _rp["meNote"]))

            # ② 보유종목 → [📋 리포트] 원클릭
            goto_view(_pg6, "portfolio")
            _pg6.wait_for_timeout(600)
            _pf = _pg6.evaluate(r"""() => ({ hold: document.querySelectorAll('#portfolioBody table.pf-table tbody [data-pfedit]').length,
              rows: document.querySelectorAll('#portfolioBody table.pf-table tbody tr').length,
              btns: document.querySelectorAll('#portfolioBody [data-pfreport]').length,
              btnCodes: new Set(Array.from(document.querySelectorAll('#portfolioBody [data-pfreport]')).map(function (b) { return b.getAttribute('data-pfreport'); })).size,
              label: ((document.querySelector('#portfolioBody [data-pfreport]')||{}).textContent||'').trim() })""")
            _pg6.locator('#portfolioBody [data-pfreport="000660"]').first.click()
            _pg6.wait_for_timeout(800)
            _pf2 = _pg6.evaluate(r"""() => ({ panel: !document.querySelector('#panel-report').hidden,
              name: ((document.querySelector('#reportBody .rp-title b')||{}).textContent||''),
              hold: document.querySelectorAll('#reportBody .rp-hold-cell').length })""")
            out.append((f"보유종목 행마다 [📋 리포트] 버튼 {_pf['btnCodes']}종목분(버튼 {_pf['btns']}개·표+모바일 줄 {_pf['hold']}·표 행 {_pf['rows']}) · 라벨 '{_pf['label']}'",
                        _pf["btnCodes"] == 2 and _pf["hold"] == 2 and "리포트" in _pf["label"]))
            out.append((f"보유종목 [📋 리포트] 클릭 → 리포트 탭 '{_pf2['name']}' · 내 보유 카드 {_pf2['hold']}칸",
                        _pf2["panel"] and _pf2["name"] == "SK하이닉스" and _pf2["hold"] == 4))

            # ③ 오늘의 종목 — 장 시간·시총/거래대금 필터·장전 비교
            goto_view(_pg6, "daytrading")
            _pg6.wait_for_timeout(900)
            _dt = _pg6.evaluate(r"""() => { const e = document.querySelector('#dtEnv'), k = document.querySelector('#dtPicks');
              const boxes = [...e.querySelectorAll('.dth-box')];
              return { hours: !!e.querySelector('.dt-hours'), n: boxes.length,
                kr: boxes[0] ? boxes[0].innerText.replace(/\s+/g,' ').trim().slice(0, 60) : '',
                us: boxes[1] ? boxes[1].innerText.replace(/\s+/g,' ').trim().slice(0, 60) : '',
                segs: e.querySelectorAll('.dth-seg').length,
                capChips: k.querySelectorAll('[data-dt-cap]').length,
                pre: !!k.querySelector('.dt-pre'), preRows: k.querySelectorAll('.dtp-row').length,
                preSum: [...k.querySelectorAll('.dtp-sum span')].map(x => x.innerText.replace(/\s+/g,' ').trim()).join(' | '),
                picks: k.querySelectorAll('.dt-row').length,
                caps: /시총/.test(k.innerText || ''),
                bad: /undefined|NaN/.test(e.innerText + k.innerText) }; }""")
            out.append((f"오늘의 종목 장 시간 카드 — 한국/미국 {_dt['n']}칸 · 세션 바 {_dt['segs']}개 "
                        f"'{_dt['kr'][:28]}' / '{_dt['us'][:28]}'",
                        _dt["hours"] and _dt["n"] == 2 and _dt["segs"] >= 3
                        and "한국" in _dt["kr"] and "미국" in _dt["us"]))
            out.append((f"오늘의 종목 시총·거래대금 필터 칩 {_dt['capChips']}개 · 후보 행에 시총 표시 {_dt['caps']}",
                        _dt["capChips"] == 4 and _dt["caps"]))
            _pg6.locator('#dtPicks [data-dt-cap="cap10000"]').first.click()
            _pg6.wait_for_timeout(500)
            _dtf = _pg6.evaluate(r"""() => ({ picks: document.querySelectorAll('#dtPicks .dt-row').length,
              sum: ((document.querySelector('#dtPicks .dt-cap-sum')||{}).innerText||'').replace(/\s+/g,' ').trim(),
              on: ((document.querySelector('#dtPicks [data-dt-cap].on')||{}).innerText||'').replace(/\s+/g,' ').trim() })""")
            out.append((f"시총 1조+ 필터 → 후보 {_dtf['picks']}종 '{_dtf['sum']}' (전체 {_dt['picks']}종)",
                        _dtf["picks"] < _dt["picks"] and "1조" in _dtf["on"] and "/" in _dtf["sum"]))
            out.append((f"장전(08:30 첫 수집)→지금 추천 비교 카드 · {_dt['preRows']}행 · '{_dt['preSum'][:40]}'",
                        _dt["pre"] and _dt["preRows"] >= 10 and "유지" in _dt["preSum"] and "새 진입" in _dt["preSum"]))
            out.append((f"오늘의 종목 undefined/NaN {_dt['bad']} · JS 오류 {len(_e6)}", not _dt["bad"] and not _e6))

            # ④ ETF 괴리율 이상치
            goto_view(_pg6, "etfall")
            _pg6.wait_for_timeout(500)
            _pg6.fill("#etfAllQuery", "265690")
            _pg6.wait_for_timeout(600)
            _etf = _pg6.evaluate(r"""() => { const b = document.querySelector('#etfAllBody');
              const tr = b.querySelector('tbody tr');
              return { row: tr ? tr.innerText.replace(/\s+/g,' ').trim().slice(0, 80) : '',
                badge: b.querySelectorAll('.dev-anomaly').length,
                big: /17,318|17318/.test(b.innerText || '') }; }""")
            out.append((f"ETF 괴리율 이상치 — '이상치' 배지 {_etf['badge']}개 · 원수치 표기 {_etf['big']} '{_etf['row'][:52]}'",
                        _etf["badge"] >= 1 and not _etf["big"]))
            _pg6.fill("#etfAllQuery", "")
            _pg6.wait_for_timeout(500)
            _pg6.select_option("#etfAllSort", "dev")
            _pg6.wait_for_timeout(600)
            _etf2 = _pg6.evaluate(r"""() => { const rows = [...document.querySelectorAll('#etfAllBody tbody tr')].slice(0, 3);
              const dev = r => { const c = r.cells[4]; return c ? c.innerText.replace(/\s+/g,' ').trim() : ''; };
              const nums = rows.map(r => { const m = /(-?[\d,]+\.\d+)%/.exec(dev(r)); return m ? Math.abs(parseFloat(m[1].replace(/,/g,''))) : null; });
              return { nums: nums, devs: rows.map(dev) }; }""")
            _n = [x for x in _etf2["nums"] if x is not None]
            out.append((f"ETF 괴리율순 정렬 — 앞 3종 |괴리율| {_n} (내림차순·이상치 제외)",
                        len(_n) == 3 and _n[0] >= _n[1] >= _n[2] and _n[0] < 50))
            _ctx6.close()

            # 모바일 390·360 — 문서 폭 == 화면 폭, 리더보드 카드형
            for _w6, _h6 in ((390, 844), (360, 800)):
                _c6 = browser.new_context(viewport={"width": _w6, "height": _h6}, is_mobile=True,
                                          has_touch=True, device_scale_factor=2)
                _c6.add_init_script(_pf_seed)
                _p6 = _c6.new_page()
                _er6 = []
                _p6.on("pageerror", lambda e: _er6.append(str(e)))
                _p6.goto(base + "/index.html", wait_until="networkidle", timeout=90000)
                goto_view(_p6, "paper")
                _p6.wait_for_timeout(900)
                _lb = _p6.evaluate(r"""() => { const t = document.querySelector('#paperBody table.paper-table.leader');
                  const w = t ? t.closest('.table-wrap') : null;
                  const r = t ? t.querySelector('tbody tr') : null;
                  return { docW: document.documentElement.scrollWidth, vw: innerWidth,
                    cards: t ? t.classList.contains('m-cards') : false,
                    over: w ? w.scrollWidth - w.clientWidth : -1,
                    rowW: r ? Math.round(r.getBoundingClientRect().width) : 0,
                    cols: r ? r.cells.length : 0 }; }""")
                out.append((f"{_w6}px 모의투자 리더보드 — 문서 폭 {_lb['docW']} == {_lb['vw']} · 카드형 {_lb['cards']} "
                            f"· 표 넘침 {_lb['over']}px · {_lb['cols']}열 행 폭 {_lb['rowW']}",
                            _lb["docW"] <= _lb["vw"] + 1 and _lb["cards"] and _lb["over"] <= 2
                            and _lb["cols"] == 10))
                goto_view(_p6, "daytrading")
                _p6.wait_for_timeout(800)
                _dtm = _p6.evaluate(r"""() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth,
                  hours: !!document.querySelector('#dtEnv .dt-hours'),
                  pre: !!document.querySelector('#dtPicks .dt-pre'),
                  over: [...document.querySelectorAll('#dtEnv .dt-hours, #dtPicks .dt-pre, #dtPicks .dt-card')]
                        .filter(c => c.scrollWidth > c.clientWidth + 1).length })""")
                out.append((f"{_w6}px 오늘의 종목 — 문서 폭 {_dtm['docW']} == {_dtm['vw']} · 장 시간 {_dtm['hours']} "
                            f"· 장전 비교 {_dtm['pre']} · 카드 넘침 {_dtm['over']}",
                            _dtm["docW"] <= _dtm["vw"] + 1 and _dtm["hours"] and _dtm["pre"] and _dtm["over"] == 0))
                goto_view(_p6, "report")
                _p6.wait_for_timeout(700)
                _rpm = _p6.evaluate(r"""() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth,
                  hold: document.querySelectorAll('#reportBody .rp-hold-cell').length,
                  me: !!document.querySelector('#reportBody .rpl-me'),
                  over: [...document.querySelectorAll('#reportBody .rp-hold, #reportBody .rp-lane-card')]
                        .filter(c => c.scrollWidth > c.clientWidth + 1).length,
                  bad: /undefined|NaN/.test((document.querySelector('#reportBody')||{}).innerText || '') })""")
                out.append((f"{_w6}px 리포트 내 보유 카드 {_rpm['hold']}칸 · 내 평단 마커 {_rpm['me']} "
                            f"· 문서 폭 {_rpm['docW']} == {_rpm['vw']} · 넘침 {_rpm['over']}",
                            _rpm["hold"] == 4 and _rpm["me"] and _rpm["docW"] <= _rpm["vw"] + 1
                            and _rpm["over"] == 0 and not _rpm["bad"]))
                out.append((f"{_w6}px 20261208-1 화면 JS 오류 {len(_er6)}", not _er6))
                _c6.close()

            # 🧭 오늘의 투자판단 — 첫 화면 2블록(키워드 칩·관심 종목) + '📖 자세히 보기' 접힘 ·
            #   펼친 뒤 5단계 카드·체크 저장·후보 클릭 → 리포트 · 관심 종목 클릭 → 차트분석 · 다크/라이트
            for _wd, _wdh, _mob in ((1440, 950, False), (390, 844, True), (360, 800, True)):
                _c = browser.new_context(viewport={"width": _wd, "height": _wdh}, is_mobile=_mob,
                                         has_touch=_mob, device_scale_factor=2 if _mob else 1)
                _c.add_init_script("try{localStorage.setItem('si-theme','dark')}catch(e){}")
                _p = _c.new_page()
                _errs = []
                _p.on("pageerror", lambda e: _errs.append(str(e)))
                _p.goto(base + "/index.html#decision", wait_until="networkidle", timeout=90000)
                _p.wait_for_selector("#decisionBody .dec-brief", timeout=30000)
                _p.wait_for_timeout(300)
                _pd = _p.evaluate("""() => {
                  const body = document.querySelector('#decisionBody');
                  const pr = body.getBoundingClientRect();
                  let over = 0;
                  body.querySelectorAll('*').forEach(el => {
                    const r = el.getBoundingClientRect();
                    if ((r.width || r.height) && (r.right > pr.right + 1 || r.left < pr.left - 1)) over++;
                  });
                  const dm = body.querySelector('details.dec-more');
                  const vis = body.innerText.replace(/\\s+/g, ' ').trim();
                  return { docW: document.documentElement.scrollWidth, vw: innerWidth, over: over,
                           bad: /undefined|NaN/.test(vis),
                           brief: body.querySelectorAll('.dec-brief').length,
                           kw: body.querySelectorAll('.dec-kw').length,
                           wrow: body.querySelectorAll('.dec-wrow').length,
                           more: !!dm, moreOpen: !!(dm && dm.open), visLen: vis.length,
                           steps: body.querySelectorAll('.dec-step').length,
                           checks: body.querySelectorAll('[data-dec-check]').length,
                           kpis: body.querySelectorAll('.dec-kpi').length,
                           picks: body.querySelectorAll('.dec-pick').length,
                           bkr: body.querySelectorAll('#dec-broker').length,
                           bkrInd: body.querySelectorAll('.bkr-ind').length,
                           bkrRep: body.querySelectorAll('.bkr-rep').length };
                }""")
                # 기본 화면은 핵심 키워드만 — 문장·단계는 닫힌 접기 안에 있고, 첫 화면 글자 수가 짧은지 본다
                out.append((f"{_wd}px 🧭 첫 화면 2블록 — 키워드 칩 {_pd['kw']} · 관심종목 {_pd['wrow']}행 · 글자 {_pd['visLen']}자 (접힘 {_pd['moreOpen']})",
                            _pd["brief"] == 1 and _pd["kw"] == 4 and 3 <= _pd["wrow"] <= 5 and _pd["more"]
                            and (not _pd["moreOpen"]) and _pd["visLen"] <= 900 and _pd["over"] == 0
                            and _pd["docW"] <= _pd["vw"] + 1))
                # '📖 자세히 보기'를 펼친 먼저 1~5단계 카드를 확인 — 펼친 상태의 가로 넒침도 0
                _p.locator("#decisionBody details.dec-more > summary").first.click()
                _p.wait_for_timeout(250)
                _po = _p.evaluate("""() => {
                  const body = document.querySelector('#decisionBody');
                  const pr = body.getBoundingClientRect();
                  let over = 0;
                  body.querySelectorAll('*').forEach(el => {
                    const r = el.getBoundingClientRect();
                    if ((r.width || r.height) && (r.right > pr.right + 1 || r.left < pr.left - 1)) over++;
                  });
                  const dm = body.querySelector('details.dec-more');
                  return { open: !!(dm && dm.open), over: over,
                           docW: document.documentElement.scrollWidth,
                           bad: /undefined|NaN/.test(body.innerText) };
                }""")
                out.append((f"{_wd}px 🧭 자세히 보기 펼침 {_po['open']} · 넘침 {_po['over']} · 문서 {_po['docW']} ≤ {_pd['vw']}",
                            _po["open"] and _po["over"] == 0 and _po["docW"] <= _pd["vw"] + 1 and not _po["bad"]))
                _p.locator("#decisionBody [data-dec-check]").first.check()
                _p.wait_for_timeout(150)
                _saved = _p.evaluate("() => localStorage.getItem('si-decision-checks') || ''")
                _cnt = _p.locator("#decCheckCount").first.inner_text()
                _p.locator("#decisionBody [data-dec-report]").first.click()
                _p.wait_for_timeout(600)
                _rep = _p.evaluate("() => ({shown: !document.querySelector('#panel-report').hidden,"
                                   " hash: location.hash, body: document.querySelector('#reportBody').innerText.length})")
                out += [
                    (f"{_wd}px 🧭 5단계 카드·지표 {_pd['kpis']}칸·후보 {_pd['picks']}행 (문서 {_pd['docW']} ≤ {_pd['vw']})",
                     _pd["steps"] == 5 and _pd["checks"] == 5 and _pd["kpis"] >= 15 and _pd["picks"] >= 1
                     and _pd["over"] == 0 and _pd["docW"] <= _pd["vw"] + 1),
                    (f"{_wd}px 🧭 undefined/NaN {_pd['bad']} · JS 오류 {len(_errs)}",
                     (not _pd["bad"]) and (not _errs)),
                    (f"{_wd}px 🧭 체크 저장 → '{_cnt.strip()}' ({_saved[:34]})",
                     "size" in _saved and _cnt.strip().endswith("1/5")),
                    (f"{_wd}px 🧭 후보 클릭 → 리포트 {_rep['hash']} (본문 {_rep['body']}자)",
                     _rep["shown"] and "report" in _rep["hash"] and _rep["body"] > 500),
                    (f"{_wd}px 📑 증권사 리포트 카드 1 · 지표 3선 {_pd['bkrInd']} · 원문 목록 {_pd['bkrRep']}행",
                     _pd["bkr"] == 1 and _pd["bkrInd"] == 3 and _pd["bkrRep"] >= 1),
                ]
                # 🎯 오늘 관심 종목 클릭 → 그 종목 차트분석 탭(단기신호 종목은 ⚡ 매매신호 관점)
                _p.locator("#tab-decision").first.click()
                _p.wait_for_timeout(300)
                _p.locator("#decisionBody .dec-wrow").first.click()
                _p.wait_for_timeout(600)
                _wc = _p.evaluate("""() => ({shown: !document.querySelector('#panel-chart').hidden,
                    hash: location.hash, body: (document.querySelector('#chartBody') || {}).innerText.length,
                    view: ((document.querySelector('#chartBody .vp-chip.on') || {}).textContent || '').trim()}) """)
                out.append((f"{_wd}px 🧭 관심 종목 클릭 → 차트분석 {_wc['hash']} · 관점 '{_wc['view']}' (본문 {_wc['body']}자)",
                            _wc["shown"] and "chart" in _wc["hash"] and _wc["body"] > 500 and bool(_wc["view"])))
                _p.locator("#tab-decision").first.click()
                _p.wait_for_timeout(250)
                _p.click("#themeBtn")
                _p.wait_for_timeout(250)
                _lt = _p.evaluate("""() => ({docW: document.documentElement.scrollWidth,
                    bad: /undefined|NaN/.test(document.querySelector('#decisionBody').innerText)})""")
                out.append((f"{_wd}px 🧭 라이트 모드 문서 폭 {_lt['docW']} · undefined {_lt['bad']}",
                            _lt["docW"] <= _wd + 1 and not _lt["bad"]))
                _c.close()

            browser.close()
    except Exception as e:                      # 실행 환경 문제(브라우저 없음 등)는 SKIP 으로 알린다
        import traceback as _tb; print(f"  SKIP 실브라우저 확인 — {type(e).__name__}: {str(e)[:160]}"); print(_tb.format_exc()[-1800:])
        return None
    finally:
        srv.shutdown()
    return out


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
    ctx.eval("var DATA3 = " + json.dumps(json.loads(KRX)) + ";")
    ctx.eval("var DATA4 = " + json.dumps(json.loads(RATIO)) + ";")
    ctx.eval(APP)
    ctx.eval("var __BOOT__ = __bootFn;")
    # 📊 최적화 엘더 MACD — 청산 화살표를 확인할 종목 목록(청산 사건이 있는 순서)
    try:
        _ex_codes_js = json.dumps(_elder_opt_exit_codes())
    except Exception:
        _ex_codes_js = "[]"
    ctx.eval("var __ELDER_EXIT_CODES = " + _ex_codes_js + ";")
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

    # 시황 스트립: 첫 줄(핵심 6개)과 접힌 기타 환율을 구분해서 센다
    _ms = res["html"]["#marketStrip"]
    _ms_core = _ms.split('class="strip-row strip-core"')[-1].split("strip-more")[0]

    # 기준 표시가 "2026.12.02 10:40"(년.월.일 시:분·KST)까지 나오는지 확인한다.
    # 입력에 시간대 표기(Z·±HH:MM)가 있으면 그 표기를 실제 UTC로 읽어 KST로 바꾼다(겹가산 금지).
    def _kst_stamp(iso):
        _s = (iso or "").strip()
        _m2 = re.match(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?", _s)
        if not _m2:
            return ""
        _y, _mo, _d, _hh, _mi = (int(_m2.group(i)) for i in range(1, 6))
        if re.search(r"(Z|[+-]\d{2}:?\d{2})$", _s):
            import datetime as _dt
            try:
                _t = _dt.datetime.fromisoformat(_s.replace("Z", "+00:00"))
            except ValueError:
                _t = _dt.datetime(_y, _mo, _d, _hh, _mi, tzinfo=_dt.timezone.utc)
            _t = _t.astimezone(_dt.timezone(_dt.timedelta(hours=9)))
            _y, _mo, _d, _hh, _mi = _t.year, _t.month, _t.day, _t.hour, _t.minute
        return "%04d.%02d.%02d %02d:%02d" % (_y, _mo, _d, _hh, _mi)

    _meta0 = json.loads(DATA).get("meta") or {}
    _stamp = _kst_stamp(_meta0.get("generated_at") or _meta0.get("generated_at_utc") or "")
    # 예전 버그(시간대 표기가 있어도 +9시간을 또 더함)가 냈을 값 − 이 값이 나오면 이중 가산 재발
    _stamp_double = ""
    _m3 = re.match(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", str(_meta0.get("generated_at") or ""))
    # 겹가산 여부는 "표기 없는 입력과 +9 누적"을 구분해 볼 때만 뜻이 있다.
    # 입력에 시간대 표기(Z·±HH:MM)가 있으면 올바른 KST 값 자체가 +9와 같아지므로
    # (UTC 데이터는 늘 그렇다) 이 비교로는 오탐만 나온다. 그 경우는 위 fmtStampKST 프로브가 맡는다.
    _raw_gen = str(_meta0.get("generated_at") or "")
    _has_tz = bool(re.search(r"(Z|[+-]\d{2}:?\d{2})$", _raw_gen))
    if _m3 and _stamp and not _has_tz:
        import datetime as _dt
        _d3 = _dt.datetime(*(int(_m3.group(i)) for i in range(1, 6))) + _dt.timedelta(hours=9)
        _stamp_double = _d3.strftime("%Y.%m.%d %H:%M")
    _probe = res.get("stampProbe") or {}

    # 🧭 오늘의 투자판단 — 1~3단계 점수·수급 수치가 데이터와 그대로 맞는지(문구가 아니라 숫자로 본다)
    _dec = (res.get("afterTabs") or {}).get("decision", "") or res["html"].get("#decisionBody", "")
    _d0 = json.loads(DATA)
    _tr0 = _d0.get("trend_reversal") or {}
    _g0 = _tr0.get("grade") or {}
    _mr0 = _d0.get("macro_regime") or {}
    _sp0 = _d0.get("supply") or {}
    _bd0 = _d0.get("bonds") or {}
    _dec_words = {"attack": "공격 비중 확대", "select": "선별 분할 접근", "defend": "관망·방어 우선"}

    def _dec_plan0():
        _p = [(_g0.get("score"), 45), (_mr0.get("score"), 30), ((_tr0.get("supply") or {}).get("score"), 25)]
        _tv = sum(v * w for v, w in _p if isinstance(v, (int, float)))
        _tw = sum(w for v, w in _p if isinstance(v, (int, float)))
        _sc = int(round(_tv / _tw)) if _tw else None
        _k = "attack" if (_sc is not None and _sc >= 62) else ("select" if (_sc is not None and _sc >= 42) else "defend")
        if _g0.get("level") == 2 and _k == "attack":
            _k = "select"
        return _sc, _k

    _dec_sc, _dec_key = _dec_plan0()
    _dec_bond = {b.get("key"): b for b in (_bd0.get("items") or [])}
    _bkr_d = _d0.get("brokerage_reports") or {}
    _dec_f = ((_sp0.get("spot") or {}).get("KOSPI") or {}).get("foreign")
    _dec_vix = None
    for _it in ((_tr0.get("leading") or {}).get("items") or []):
        if _it.get("key") == "VIX":
            _dec_vix = _it

    def _dec_eok(v):
        return "{:,.0f}억원".format(v)

    # 접힘 검증: 주요 이름이 실제로 HTML 에 있는지
    checks = [
        ("지수 카드 코스피", "코스피" in res["html"]["#indexGrid"]),
        ("지수 카드 S&P 500", "S&amp;P 500" in res["html"]["#indexGrid"] or "S&P 500" in res["html"]["#indexGrid"]),
        # 💸 지수 탭 4단 Money Flow (2026-12-20)
        ("💸 Money Flow 4단계(글로벌·큰손·업종·종목) 렌더",
            all(t in res["html"]["#moneyFlow"] for t in ("글로벌 자금 이동", "한국 장 큰손의 속내",
                "업종별 자금 유입 vs 이탈", "실제 돈이 꽂힌 종목 TOP 3"))
            and res["html"]["#moneyFlow"].count('class="card mf-step') == 4),
        ("💸 Money Flow 1단계 — 국가 증시 4칸(닛케이·유로스톡스 포함) · 안전자산 · 주요 환율 3칸(원/달러·달러/엔·DXY) · 환율 태그",
            res["html"]["#moneyFlow"].count('class="mf-region ') == 4
            and "닛케이" in res["html"]["#moneyFlow"] and "유로스톡스" in res["html"]["#moneyFlow"]
            and "달러 인덱스(DXY)" in res["html"]["#moneyFlow"] and "달러/엔" in res["html"]["#moneyFlow"]
            and "mf-fxtag" in res["html"]["#moneyFlow"] and "원화" in res["html"]["#moneyFlow"]),
        ("💸 Money Flow 2단계 — 외국인 현물·선물·프로그램 비차익·기관 현물·VIX 5칸 + 옵션",
            res["html"]["#moneyFlow"].count('class="mf-metric ') == 5 and "비차익" in res["html"]["#moneyFlow"]
            and "VIX" in res["html"]["#moneyFlow"] and "옵션" in res["html"]["#moneyFlow"]),
        ("💸 Money Flow 3·4단계 — 업종 유입·이탈 각 3줄(6줄) · 종목 TOP 3 클릭 → 차트분석(stock:) 연결",
            res["html"]["#moneyFlow"].count('class="mf-sec-row ') == 6
            and res["html"]["#moneyFlow"].count('class="mf-pick ') == 3
            and res["html"]["#moneyFlow"].count('data-target="stock:') == 3),
        ("💸 Money Flow undefined/NaN 없음",
            not re.search(r"\bundefined\b|\bNaN\b", res["html"]["#moneyFlow"])),
        ("수급 외국인", "외국인" in res["html"]["#supplyBody"]),
        ("수급 베이시스", "베이시스" in res["html"]["#supplyBody"]),
        ("유동성 온도", "온도" in res["html"]["#liquidityBody"]),
        ("유동성 달러인덱스", "달러 인덱스" in res["html"]["#liquidityBody"]),
        ("스크리너 종목 표(상위 20행 이상)", res["html"]["#screenBody"].count("<tr data-mkt=") >= 20),
        ("스크리너 검색창·코스피/코스닥 필터", 'id="screenQuery"' in res["html"]["#screenBody"]
            and 'data-skx="KOSPI"' in res["html"]["#screenBody"]
            and 'data-skx="KOSDAQ"' in res["html"]["#screenBody"]),
        ("스크리너 필터칩", "200일선 위" in res["html"]["#screenBody"]),
        ("스크리너 프리셋 11종(기존 4 + 검증 전략 4 + C7 + TD 9 + 엘더 MACD)", res["html"]["#screenBody"].count("data-preset=") == 11),
        ("스크리너 조건 11종(상대강도>지수·🏆 모의투자 보유 포함)", res["html"]["#screenBody"].count('data-tag=') == 11),
        ("🏆 팀별 발굴 선택줄(A~L 12팀 + 전체)", 'id="screenTeamSel"' in res["html"]["#screenBody"]
            and res["html"]["#screenBody"].count('<option value=') >= 13),
        ("스크리너 시장 세그먼트·타이밍 칩", 'class="mkt-seg"' in res["html"]["#screenBody"]
            and all(f'data-asset="{i}"' in res["html"]["#screenBody"] for i in ("KR", "US", "ETF", "ALL"))
            and "타이밍 신호" in res["html"]["#screenBody"]),
        ("스크리너 요약 카드", "screen-summary" in res["html"]["#screenBody"]),
        ("스크리너 한 줄 이유·바로가기", "scr-reason" in res["html"]["#screenBody"]
            and "기업분석" in res["html"]["#screenBody"]),
        ("스크리너 투자 기간 3단 칩(⚡·📈·🏦 + 전체)",
            all(f'data-period="{i}"' in res["html"]["#screenBody"] for i in ("ALL", "d", "m", "l"))
            and "1일단타" in res["html"]["#screenBody"] and "중기보유" in res["html"]["#screenBody"]
            and "장기보유" in res["html"]["#screenBody"]),
        ("스크리너 행마다 추천 기간 배지·근거 한 줄", "per-badge" in res["html"]["#screenBody"]
            and "per-why" in res["html"]["#screenBody"] and "추천 기간" in res["html"]["#screenBody"]),
        ("스크리너 TOP 3에도 기간 배지", "pt-per" in res["html"]["#screenBody"]),
        ("스크리너 정렬 셀렉트", "sortSelect" in res["html"]["#screenBody"]),
        ("차트 탭 시그널", "13대 기법 가중치 종합" in res["afterTabs"]["chart"]),
        ("차트 탭 지지/저항", "지지 S1" in res["afterTabs"]["chart"]),
        ("차트 판단 기준 접힘", "판단 기준·시세 출처" in res["afterTabs"]["chart"]),
        ("면책 문구", len(res["html"]["#disclaimer"]) > 20),
        ("시황 스트립 핵심 6개", _ms_core.count('class="strip-item') == 6),
        ("시황 기타 환율 접힘", "strip-more" in res["html"]["#marketStrip"]),
        ("시황 단위가 숫자와 한 줄(span.unit)", 'class="unit"' in _ms and 'small class="unit"' not in _ms
            and _ms.count('<span class="unit">') >= 5),
        ("헤더 기준 표시(년.월.일 시:분)", bool(_stamp) and res["html"]["#asofPill"] == "기준 " + _stamp),
        ("기준 = generated_at의 KST 벽시계(겹가산 없음)", bool(_stamp) and res["html"]["#asofPill"] == "기준 " + _stamp
            and (True if _has_tz else (bool(_stamp_double) and _stamp_double != _stamp
            and res["html"]["#asofPill"] != "기준 " + _stamp_double))),
        ("fmtStampKST +09:00 입력 그대로", _probe.get("kstOffset") == "2026.12.02 11:45"),
        ("fmtStampKST UTC(Z) → +9 한 번만", _probe.get("utcZ") == "2026.12.02 11:45"),
        ("fmtStampKST +00:00 → +9 한 번만", _probe.get("utcOffset") == "2026.12.02 11:45"),
        ("fmtStampKST 표기 없으면 KST로 그대로", _probe.get("naive") == "2026.12.02 11:45"),
        ("fmtStampKST 날짜 경계(UTC 12-01 15:30 → 12-02 00:30)", _probe.get("utcMidnight") == "2026.12.02 00:30"),
        ("fmtStampKST asOfStamp 우선순위(generated_at 우선)", _probe.get("asOf") == _stamp),
        ("시황 스트립 기준 시각", bool(_stamp) and ("기준 " + _stamp) in _ms),
        ("시황 요약 기준 시각", bool(_stamp) and ("기준 " + _stamp) in res["html"]["#marketOpinion"]),
        ("지수 투자의견 기준 시각", bool(_stamp) and ("기준 " + _stamp) in res["html"]["#indexOpinion"]),
        ("수급 기준 시각", bool(_stamp) and ("기준 " + _stamp) in res["html"]["#supplyAsOf"]
            and ("기준 " + _stamp) in res["html"]["#supplyBody"]),
        ("시황 요약 의견 카드", "market-opinion" in res["html"]["#marketOpinion"]
            and "주요 지수·시황 요약" in res["html"]["#marketOpinion"]),
        ("시황 요약 핵심 체크 3줄", "① 국내" in res["html"]["#marketOpinion"]
            and "③ 환율·변동성" in res["html"]["#marketOpinion"]),
        ("수급 투자의견 요약", "supply-opinion" in res["html"]["#supplyBody"]
            and "현물·선물 수급 투자의견" in res["html"]["#supplyBody"]),
        ("수급 핵심 체크 3줄", res["html"]["#supplyBody"].count("① 현물") == 1
            and "③ 프로그램" in res["html"]["#supplyBody"]),
        ("수급 옵션 카드(콜·풋 순매수 + 해석)", "opt-card" in res["html"]["#supplyBody"]
            and "콜옵션" in res["html"]["#supplyBody"] and "풋옵션" in res["html"]["#supplyBody"]),
        ("수급 핵심 체크 ④ 옵션", "④ 옵션" in res["html"]["#supplyBody"]),
        ("유동성 투자의견 요약", "liquidity-opinion" in res["html"]["#liquidityBody"]
            and "유동성 투자의견" in res["html"]["#liquidityBody"]),
        ("유동성 핵심 체크 2줄(대응 포인트는 요약과 중복이라 제거)", "① 글로벌" in res["html"]["#liquidityBody"]
            and "② 국내 자금" in res["html"]["#liquidityBody"]
            and "③ 대응 포인트" not in res["html"]["#liquidityBody"]),
        ("차트 5초 결론 카드", "verdict-hero" in res["afterTabs"]["chart"]),
        ("차트 신호등 게이지", "tri-board" in res["afterTabs"]["chart"] and "tri-pointer" in res["afterTabs"]["chart"]),
        ("차트 사고팔 가격 카드", "plan-card" in res["afterTabs"]["chart"] and "plan-price" in res["afterTabs"]["chart"]),
        ("차트 4축 쉬운 설명", "ax-why" in res["afterTabs"]["chart"] and "숫자로 보기" in res["afterTabs"]["chart"]),
        ("차트 전문가 숫자 접힘", "expert-card" in res["afterTabs"]["chart"]),
        # 🧭 오늘의 투자판단
        ("🧭 판단 카드+5단계 카드(히어로 1 · 단계 5)", _dec.count('class="card dec-step"') == 5
            and 'dec-hero' in _dec and 'dec-kpis' in _dec),
        ("🧭 오늘의 행동 지침이 종합 점수 규칙과 일치", bool(_dec) and _dec_words[_dec_key] in _dec
            and ("종합 <b>%d</b>" % _dec_sc) in _dec and ("%d점" % _dec_sc) in _dec),
        ("🧭 1단계 추세전환 등급·점수", bool(_dec) and (_g0.get("label") or "###") in _dec
            and str(_g0.get("score")) in _dec and ("%.2f" % _dec_vix.get("value")) in _dec),
        ("🧭 2단계 매크로 국면·미 10년 금리", bool(_dec) and (_mr0.get("regime_label") or "###") in _dec
            and ("%.3f%%" % _dec_bond["US10Y"]["value"]) in _dec
            and ("%.3f%%" % _dec_bond["KR10Y"]["value"]) in _dec),
        ("🧭 2단계 연준 기준금리·2년 괴리(선반영)", bool(_dec)
            and ((_mr0.get("fed") or {}).get("label") or "###") in _dec
            and "연준 기준금리" in _dec and "시장 선반영" in _dec
            and ((_mr0.get("fed") or {}).get("gap_label") or "###") in _dec),
        ("🧭 3단계 외국인 현물·비차익·ADR", bool(_dec) and _dec_f is not None
            and _dec_eok(_dec_f).replace(",", "") in _dec.replace(",", "")
            and _dec_eok(((_sp0.get("program") or {}).get("KOSPI") or {}).get("non_arbitrage")).replace(",", "")
                in _dec.replace(",", "")
            and ("ADR" in _dec) and ("상승 %s" % "{:,.0f}".format((_tr0.get("breadth") or {}).get("up"))).replace(",", "")
                in _dec.replace(",", "")),
        ("🧭 4단계 후보 → 종합 리포트 바로가기 버튼", _dec.count('data-dec-report="') >= 1
            and 'dec-pick' in _dec),
        ("🧭 5단계 체크리스트 5개 + 저장 안내", _dec.count('data-dec-check="') == 5 and "localStorage" in _dec),
        ("🧭 탭 바로가기 버튼 4+5개", _dec.count('data-dec-go="') >= 8),
        ("🧭 첫 화면 핵심 2블록 — 종합 배너 + 키워드 칩 4개 · ⚡ 오늘의 신호 5행",
            'class="card dec-brief' in _dec and 'class="dec-kws"' in _dec
            and len(re.findall(r'class="dec-kw(?: |")', _dec)) == 4
            and _dec.count('class="dec-wrow"') == 5 and '⚡ 오늘의 신호' in _dec
            and '오늘 신호 우선' in _dec and '종목 발굴 종합순 보기' in _dec
            and 'data-dec-go="screener"' in _dec
            and 'data-dec-chart="' in _dec),
        ("🧭 자세히 보기 접기(기본 닫힘) 안에 히어로·1~5단계·증권사 리포트",
            '<details class="dec-more" id="decMore">' in _dec
            and '자세히 보기' in _dec
            and _dec.find('<details class="dec-more"') < _dec.find('dec-hero')
            and _dec.find('<details class="dec-more"') < _dec.find('class="card dec-step"')
            and _dec.find('class="card dec-step"') < _dec.find('class="card bkr-card"')),
        ("🧭 undefined/NaN 없음", bool(_dec) and not re.search(r"\bundefined\b|\bNaN\b", _dec)),
        # 📑 증권사 리포트 종합 (최근 7일)
        ("📑 증권사 리포트 종합 카드(공통 의견 · 이견 A/B · 핵심 지표 3선 · 원문 목록 접힘)",
            ('class="card bkr-card"' in _dec and 'id="dec-broker"' in _dec
             and '증권사 리포트 종합' in _dec and '공통 의견' in _dec and '엇갈리는 전망' in _dec
             and '향후 1주일 핵심 지표 3선' in _dec and 'class="bkr-side side-a"' in _dec
             and 'class="bkr-side side-b"' in _dec and _dec.count('class="bkr-ind"') == 3
             and '<details class="bkr-all">' in _dec)),
        ("📑 수집 리포트 목록·PDF 보기 링크 = 데이터 건수",
            bool(_bkr_d) and _bkr_d.get("total_collected") == len(_bkr_d.get("reports") or [])
            and _dec.count('class="bkr-rep"') == len(_bkr_d.get("reports") or [])
            and _dec.count('class="bkr-pdf"') >= len(_bkr_d.get("reports") or [])
            and all((not r.get("pdf")) or (r.get("pdf") in _dec) for r in (_bkr_d.get("reports") or []))),
    ]
    comp = (res.get("company") or {})
    by_name = comp.get("byName") or ""
    by_biz = comp.get("byBizUnknown") or ""
    # ---- 미국 종목 기업분석(SEC 공시·XBRL 재무·월가 목표주가) 데이터 검증 ----
    mdata = json.loads(DATA)
    comps = json.loads(COMPANIES)
    us_stocks = [s for s in (mdata.get("stocks") or [])
                 if s.get("market") == "US" and (s.get("asset_type") or "STOCK") == "STOCK"]
    us_reports = [c for c in (comps.get("reports") or []) if c.get("market") == "US"]
    need_fields = ["target_price", "upside_pct", "opinion", "op_margin", "yoy_revenue",
                   "recent_revenue", "recent_op_income"]
    field_miss = {}
    us_rep_by_code = {c.get("code"): c for c in us_reports}
    for s in us_stocks:
        need = list(need_fields)
        rep = us_rep_by_code.get(s.get("code")) or {}
        ann = ((rep.get("financials") or {}).get("annual") or [])
        # 신규 상장 등으로 SEC 재무가 아직 없는 기업(SPCX)은 컨센서스·목표가만 필수로 본다.
        if not rep.get("financials"):
            need = [k for k in need if k in ("target_price", "upside_pct", "opinion")]
        # 은행처럼 영업이익을 공시하지 않는 기업(연간 영업이익이 전부 —)은 영업이익 항목을 제외한다.
        elif ann and all(p.get("op_income") is None for p in ann):
            need = [k for k in need if k not in ("op_margin", "recent_op_income")]
        miss = [k for k in need if s.get(k) is None]
        if miss:
            field_miss[s.get("code")] = miss
    us_js = (res.get("us") or {})
    nvda_js = us_js.get("nvda") or {}
    board_js = us_js.get("board") or {}
    uss = res.get("ussearch") or {}
    checks += [
        ("미국 주식 15종목 수록", len(us_stocks) == 15),
        ("미국 종목 한글 별칭 검색(보유종목·기업분석)", all([
            uss.get("nvda"), uss.get("googl"), uss.get("googlSpace"), uss.get("google"),
            uss.get("tsla"), uss.get("msft"), uss.get("jpm"), uss.get("schd"), uss.get("spy"),
            uss.get("tqqq"), uss.get("tqqqKo"), uss.get("soxl"), uss.get("spacex"), uss.get("spacexEn"),
            bool((us_js.get("alphabet") or {}).get("googl"))])),
        ("목록 밖 미국 페커 안내(Yahoo 링크)", bool((uss.get("unknown") or {}).get("note"))
            and bool((uss.get("unknown") or {}).get("yahoo"))),
        ("기업분석 목록 밖 페커 안내", bool((us_js.get("unknown") or {}).get("miss"))
            and bool((us_js.get("unknown") or {}).get("yahoo"))),
        ("SpaceX 리포트(뉴스·SEC 공시·짧은 상장)", bool((us_js.get("spacex") or {}).get("name"))
            and bool((us_js.get("spacex") or {}).get("news"))
            and bool((us_js.get("spacex") or {}).get("sec"))
            and not bool((us_js.get("spacex") or {}).get("bad"))),
        ("미국 종목 목표가·실적 필드", not field_miss),
        ("미국 기업리포트 15개사", len(us_reports) == 15),
        ("미국 기업리포트 SEC 재무 3기 이상", all(
            len(((c.get("financials") or {}).get("annual") or [])) >= 3
            for c in us_reports if c.get("financials"))),
        ("미국 기업리포트 목표주가·SEC 공시 5건 이상", all(
            bool((c.get("consensus") or {}).get("target")) and len(c.get("disclosures") or []) >= 5
            for c in us_reports)),
        ("미국 기업분석 5개 섹션(요약·컨센서스·실적·공시·포인트)", all(
            nvda_js.get(k) for k in ("summary", "consensus", "fin", "sec", "points"))),
        ("월가 목표주가·상승여력 표시", bool(nvda_js.get("target")) and bool(nvda_js.get("upside"))),
        ("SEC 공시 원문 링크", bool(nvda_js.get("secLink"))),
        ("미국 종목 한글 별칭 검색(엔비디아)", bool((us_js.get("alias") or {}).get("nvda"))
            and bool((us_js.get("alias") or {}).get("summary"))),
        ("미국 종목 검색 추천(NVDA)", bool((us_js.get("suggest") or {}).get("hasNvda"))),
        ("미국 종목 실적 보드 달러 표기", bool(board_js.get("row")) and bool(board_js.get("dollar"))
            and bool(board_js.get("usd")) and bool(board_js.get("noEok"))),
        ("미국 리포트 undefined/NaN 없음", not nvda_js.get("bad")),
        ("미국 종목 목표가 여력 필터", bool((us_js.get("screen") or {}).get("hasNVDA"))
            and (us_js.get("screen") or {}).get("rows", 0) > 0),
    ]
    if field_miss:
        print("  !! 미국 종목 필드 누락:", field_miss)
    checks += [
        ("차트 분석 13대 기법 카드", res["afterTabs"]["chart"].count('class="tech-card ') == 13),
        ("매매 타이밍 조언 카드", "advice-card" in res["afterTabs"]["chart"]),
        ("유동성 국채금리", "주요국 국채금리" in res["html"]["#liquidityBody"]),
        ("유동성 금리차 해석", "금리차 해석" in res["html"]["#liquidityBody"]),
        ("기업분석 검색 리포트", "기업 개요" in by_name and "사업자등록번호" in by_name),
        ("기업분석 미수록 안내", "DART" in by_biz and "찾지 못했습니다" in by_biz),
        ("보유종목 예시 체험", (res.get("pf") or {}).get("rows", 0) >= 3),
        ("보유종목 평가 요약", bool((res.get("pf") or {}).get("summary"))),
        ("보유종목 타이밍 카드", (res.get("pf") or {}).get("timing", 0) >= 1),
        ("실적 모니터링 보드", bool((res.get("pf") or {}).get("earnings"))),
        ("보유종목 삭제", (res.get("pf") or {}).get("afterDelete", 9) < (res.get("pf") or {}).get("rows", 0)),
        ("보유종목→차트 이동", bool((res.get("pf") or {}).get("chartJump"))),
    ]
    etf = (res.get("etf") or {})
    checks += [
        ("ETF 검색(KODEX 200) 추천", '069500' in (etf.get("searchKodex") or {}).get("chips", [])),
        ("ETF 검색 추천에 ETF 배지", bool((etf.get("searchKodex") or {}).get("badge"))),
        ("ETF 검색(SPY) 추천", 'SPY' in (etf.get("searchSpy") or [])),
        ("ETF 보유종목 추가", bool(etf.get("added"))),
        ("보유종목 ETF 배지", (etf.get("badgeRows") or 0) >= 2),
        ("ETF 목록 시세 평가(278530)", bool(etf.get("sampleEtfValuation"))),
        ("상세 차트 미수록 ETF 표시", bool(etf.get("noChartNote"))),
        ("ETF 실적 해당 없음 표기", bool(etf.get("noEarn"))),
        ("ETF 타이밍 카드", (etf.get("etfTimingCards") or 0) >= 3),
        ("차트 탭 국내 ETF 그룹", bool((etf.get("chartGroups") or {}).get("kr")) and bool((etf.get("chartGroups") or {}).get("hasKodex"))),
        ("차트 탭 미국 ETF 그룹", bool((etf.get("chartGroups") or {}).get("us")) and bool((etf.get("chartGroups") or {}).get("hasSpy"))),
        ("ETF 차트 기본정보(NAV·실적 없음)", bool((etf.get("chart") or {}).get("fundamentalEtf")) and bool((etf.get("chart") or {}).get("nav"))),
        ("ETF 차트 패널", "KODEX 200" in str((etf.get("chart") or {}).get("pane"))),
        ("ETF 화면에 undefined/NaN 없음", not bool(etf.get("htmlHasBad"))),
    ]
    # ---- 투자 우선순위(1~N위 정렬 · TOP 3 카드 · 순위 열) ----
    pri = (res.get("priority") or {})
    d0 = pri.get("default") or {}
    tops = d0.get("top") or []
    rows0 = d0.get("firstRow") or []
    blocks0 = d0.get("blocks") or []
    checks += [
        ("우선순위 기본 정렬 옵션(첫 항목 우선순위)",
         d0.get("firstOption") == "priority" and d0.get("selectedOption") == "priority"),
        ("순위 엷 1위부터 이어짐", bool(d0.get("sequential")) and (d0.get("ranks") or [""])[0] == "1"),
        ("1~3위 순위 배지", (d0.get("badges") or [])[:3] == [1, 2, 3]),
        ("TOP 3 카드 시장별 3장", [b.get("mkt") for b in blocks0] == ["KR", "US"]
            and all(b.get("n") == 3 for b in blocks0) and bool(d0.get("top3Head"))),
        ("TOP 3 배지·점수·이유", all(c.get("badge") and c.get("score") for c in tops)
            and all(len(c.get("why") or "") >= 4 for c in tops)),
        ("TOP 3 = 시장별 1~3위", bool(d0.get("topMatches"))),
        ("표 첫 행이 1위부터", [c.split(":")[0] for c in rows0] == ["1", "2", "3"]),
        ("TOP 3 카드 바로가기(차트·기업분석)", all(c.get("chart") and c.get("company") for c in tops)),
        ("TOP 3 카드 신호 배지", all(c.get("kind") in ("buy", "neutral", "sell") for c in tops)),
        ("산정 기준 한 줄 표시", bool(d0.get("style")) and bool(d0.get("note"))),
        ("매도 신호는 1~3위에 없음", all(r > 3 for r in (d0.get("sellRanks") or []))),
        ("다른 열 정렬에도 순위 세트 유지", bool((pri.get("sortedByChange") or {}).get("sameSet"))
            and bool((pri.get("sortedByChange") or {}).get("topUnchanged"))),
        ("순위 엷 클릭으로 우선순위 정렬 복귀", (pri.get("backToPriority") or [""])[0].startswith("1:")),
        ("프리셋 변경 시 순위 재계산", bool((pri.get("preset") or {}).get("sequential"))
            and bool((pri.get("preset") or {}).get("topMatchesRows"))
            and bool((pri.get("preset") or {}).get("topInRows"))),
        ("매도만 걸렸을 때 안내 문구", bool((pri.get("sellOnly") or {}).get("allSell"))
            and bool((pri.get("sellOnly") or {}).get("warn"))),
    ]
    # ---- 시장 분리(한국 주식 / 미국 주식 / ETF / 전체) ----
    _st = json.loads(DATA).get("stocks") or []
    _KR_N = sum(1 for x in _st if x.get("market") == "KR" and (x.get("asset_type") or "STOCK") != "ETF")
    _US_N = sum(1 for x in _st if x.get("market") == "US" and (x.get("asset_type") or "STOCK") != "ETF")
    _ETF_N = sum(1 for x in _st if (x.get("asset_type") or "STOCK") == "ETF")
    _ALL_N = len(_st)
    mk = res.get("markets") or {}
    mall = mk.get("ALL") or {}
    mkr = mk.get("KR") or {}
    mus = mk.get("US") or {}
    metf = mk.get("ETF") or {}
    checks += [
        (f"시장 세그먼트 4버튼 수(한국{_KR_N}·미국{_US_N}·ETF{_ETF_N}·전체{_ALL_N})",
         (mall.get("seg") or {}) == {"KR": _KR_N, "US": _US_N, "ETF": _ETF_N, "ALL": _ALL_N}),
        ("전체 탭이 기본 활성", bool(mall.get("active")) and bool(mall.get("segBar"))),
        ("전체: 한국·미국 TOP 3 분리 표시", (mall.get("blocks") or []) == ["KR", "US"]
            and (mall.get("cards") or []) == [3, 3] and bool(mall.get("headKr")) and bool(mall.get("headUs"))),
        (f"전체: 표에 시장 배지 {_ALL_N}종목", (mall.get("rows") or 0) == _ALL_N
            and (mall.get("krRows"), mall.get("usRows"), mall.get("etfRows")) == (_KR_N, _US_N, _ETF_N)
            and (mall.get("badges") or 0) == _ALL_N),
        ("전체: 시장별 TOP 3가 각 시장 1~3위", bool(mall.get("topMatches"))),
        (f"한국 주식 탭: 한국만 {_KR_N}종목", bool(mkr.get("active")) and mkr.get("rows") == _KR_N
            and (mkr.get("mkts") or {}) == {"KR": _KR_N} and (mkr.get("blocks") or []) == ["KR"]
            and mkr.get("cards") == 3 and bool(mkr.get("sequential")) and bool(mkr.get("topMatches"))
            and "한국 주식" in str(mkr.get("title"))),
        (f"미국 주식 탭: 미국만 {_US_N}종목", bool(mus.get("active")) and mus.get("rows") == _US_N
            and (mus.get("mkts") or {}) == {"US": _US_N} and (mus.get("blocks") or []) == ["US"]
            and mus.get("cards") == 3 and bool(mus.get("sequential")) and bool(mus.get("topMatches"))
            and "미국 주식" in str(mus.get("title"))),
        (f"ETF 탭: ETF만 {_ETF_N}종목(국내·미국)", bool(metf.get("active")) and metf.get("rows") == _ETF_N
            and (metf.get("mkts") or {}) == {"ETF": _ETF_N} and metf.get("cards") == 3
            and bool(metf.get("sequential")) and bool(metf.get("topMatches"))),
        ("시장 탭에서는 표 배지 숨김", (mkr.get("badges") or 0) == 0 and (mus.get("badges") or 0) == 0),
        ("전체로 돌리면 두 블록 복귀", bool((mk.get("backToAll") or {}).get("active"))
            and (mk.get("backToAll") or {}).get("blocks") == ["KR", "US"]),
    ]
    # ---- 고지·설명 축소(푸터 한 줄 · 카드 안 고지 결합 접기) ----
    disc = res["html"].get("#disclaimer") or ""
    srcs = res["html"].get("#sources") or ""
    chart_html = res["afterTabs"].get("chart") or ""
    port_html = res["html"].get("#portfolioBody") or ""
    checks += [
        ("푸터 한 줄 고지", "공개 시장 데이터" in disc and len(disc) < 80),
        ("데이터 출처 접기", "note-fold" in srcs and "데이터 출처" in srcs),
        ("수급 한계 접기", "수집 기준·한계" in (res["html"].get("#supplyBody") or "")),
        ("유동성 기준 접기", (res["html"].get("#liquidityBody") or "").count("note-fold") >= 3),
        ("차트 고지 결합 접기", "판단 기준·시세 출처" in chart_html and "advice-note" not in chart_html),
        ("보유종목 계산 기준 접기", bool(((res.get("etf") or {}).get("folded") or {}).get("calc"))
            and bool(((res.get("etf") or {}).get("folded") or {}).get("noteFold"))),
        ("카드 반복 고지문 제거", "최종 투자 판단" not in chart_html
            and not bool(((res.get("etf") or {}).get("folded") or {}).get("notice"))),
    ]
    # ---- 뉴스·일정·건강검진·기기 간 복사·뒤로 가기 ----
    stocks_all = mdata.get("stocks") or []
    news_missing = [s.get("code") for s in stocks_all if not s.get("news")]
    news_rows = [n for s in stocks_all for n in (s.get("news") or [])]
    news_bad = [n for n in news_rows if not str(n.get("url") or "").startswith("http") or not n.get("title")]
    news_three = sum(1 for s in stocks_all if len(s.get("news") or []) == 3)
    cal_us = [s for s in stocks_all if s.get("market") == "US" and (s.get("asset_type") or "STOCK") == "STOCK"]
    cal_missing = [s.get("code") for s in cal_us if not s.get("events")]
    rep_news = [c.get("code") for c in (comps.get("reports") or []) if not c.get("news")]
    stock_news_js = (res.get("inter") or {}).get("stockNews") or {}
    cs_js = res.get("chartShape") or {}
    _cv = cs_js.get("views") or {}
    def _cv_ok(k, want_on, must, panes=None, notes=None):
        v = _cv.get(k) or {}
        ok = (v.get("view") == k and v.get("lines") == 2 and not v.get("bad")
              and sorted(v.get("on") or []) == sorted(want_on)
              and all(m in (v.get("text") or "") for m in must)
              and ("관점 핵심 해석" in (v.get("title") or "")))
        if panes is not None:
            ok = ok and (v.get("panes") or "") == panes
        if notes is not None:
            ok = ok and bool(v.get("td9")) == notes[0] and bool(v.get("elder")) == notes[1]
        return ok
    _cv_level = _cv_ok("level", ["sr", "fib", "ichimoku", "vwap"], ["지지", "VWAP", "구름", "피보나치"], panes="", notes=(False, False))
    _cv_signal = _cv_ok("signal", ["supertrend", "td9", "elderMacd"], ["슈퍼트렌드", "TD 9", "엘더 MACD"], panes="", notes=(True, True))
    _cv_osc = _cv_ok("osc", ["bb", "macd", "rsi", "stoch"], ["RSI", "MACD", "볼린저", "스토캐스틱"], panes="rsiChart,macdChart,stochChart", notes=(False, False))
    _cv_trend = _cv_ok("trend", ["ma"], ["MA20", "MA200"], panes="", notes=(False, False))
    _cv_custom = (cs_js.get("custom") or {})
    _cv_back = (cs_js.get("customBack") or {})
    hl = res.get("health") or {}
    tr = res.get("transfer") or {}
    nv = res.get("nav") or {}
    ex = tr.get("export") or {}
    checks += [
        ("미국 주식·ETF 수록(TQQQ·SOXL·SPCX)", all(
            code in {x.get("code") for x in stocks_all}
            for code in ("TQQQ", "SOXL", "SPCX"))),
        ("TQQQ·SOXL 차트·4축 분석", all(
            len((s.get("candles") or {}).get("close") or []) >= 200
            and (s.get("precision") or {}).get("score") is not None
            for s in stocks_all if s.get("code") in ("TQQQ", "SOXL"))),
        ("SPCX 짧은 상장 대응(봉·목표가·일정)", all(
            len((s.get("candles") or {}).get("close") or []) >= 60
            and s.get("target_price") is not None and s.get("events") is not None
            for s in stocks_all if s.get("code") == "SPCX")),
        ("국내 종목 뉴스 90% 이상 수록", len(news_missing) <= max(3, len(stocks_all) // 10)),
        ("뉴스 3건 종목 " + str(len(stocks_all) * 9 // 10) + "개 이상", news_three >= len(stocks_all) * 9 // 10),
        ("뉴스 제목·원문 URL 정상", not news_bad),
        ("미국 15개사 실적·배당 일정", not cal_missing),
        ("기업리포트 뉴스 포함(90% 이상)", len(rep_news) <= max(2, len(comps.get("reports") or []) // 10)),
        ("차트 탭 뉴스 카드", bool(stock_news_js.get("card")) and bool(stock_news_js.get("list"))
            and bool(stock_news_js.get("link")) and bool(stock_news_js.get("events"))),
        ("💡 관점별 핵심 해석 ① 기본 '추세' 관점 — 관점 칩 4개 · 이동평균선만 ON · 세부 지표 접힘 · MA20·MA200 수치 2줄",
         bool(cs_js.get("card")) and cs_js.get("lines") == 2 and cs_js.get("view") == "trend"
         and cs_js.get("viewChips") == 4 and bool(cs_js.get("advClosed"))
         and (cs_js.get("techOn") or []) == ["ma"] and cs_js.get("panes0") == 0
         and not cs_js.get("notes0") and bool(cs_js.get("ma"))),
        ("💡 관점별 핵심 해석 ② 관점 전환 — 🎯 지지·저항(지지·VWAP·구름·피보나치) / ⚡ 매매신호(슈퍼트렌드·TD 9·엘더 MACD + 메모) / 📈 보조지표(RSI·MACD·볼린저·스토캐스틱 + 패널 3)",
         _cv_level and _cv_signal and _cv_osc and _cv_trend),
        ("💡 관점별 핵심 해석 ③ 마지막 '추세' 재선택 — 이동평균선만 남고 패널·화살표 메모 꺼짐",
         _cv_trend),
        ("차트 ⚙️ 세부 지표 직접 선택 — 관점 밖 조합(추세+MACD)은 '직접 선택' 칩, 끄면 '추세' 관점 복귀",
         bool(_cv_custom) and _cv_custom.get("view") == "" and bool(_cv_custom.get("customChip"))
         and sorted(_cv_custom.get("on") or []) == ["ma", "macd"]
         and ("직접 선택" in (_cv_custom.get("title") or "")) and not _cv_custom.get("bad")
         and _cv_back.get("view") == "trend" and (_cv_back.get("on") or []) == ["ma"]),
        ("차트 해석이 종목을 바꾸면 그 종목 데이터로 바뀜",
         bool((cs_js.get("switch") or {}).get("changed")) and (cs_js.get("switch") or {}).get("lines") == 2),
        ("차트 해석 undefined/NaN 없음", not cs_js.get("bad")),
        ("기업분석 뉴스·일정 카드", bool(nvda_js.get("news")) and bool(nvda_js.get("events"))),
        ("타이밍 알림 배너·칩", bool(hl.get("banner")) and (hl.get("chips") or 0) >= 1),
        ("타이밍 알림 필터 칩 4개(전체·🔴 매도·손절·🟢 매수 자리·🟡 신호 전환)",
         (hl.get("filterKeys") or []) == ["all", "sell", "buy", "flip"]
         and len(hl.get("filterLabels") or []) == 4
         and any("🔴 매도·손절" in x for x in hl.get("filterLabels") or [])
         and any("🟢 매수 자리" in x for x in hl.get("filterLabels") or [])
         and any("🟡 신호 전환" in x for x in hl.get("filterLabels") or [])),
        ("타이밍 알림 종목당 1행(중복 코드 없음) · 배지·이름·핵심 수치 2줄",
         bool(hl.get("alertRows"))
         and len(set(hl.get("alertCodes") or [])) == len(hl.get("alertCodes") or [])
         and all(r.get("badge") and r.get("name") and r.get("brief") for r in hl.get("alertRows") or [])
         and hl.get("chipOn") == 1),
        ("타이밍 알림 필터 클릭 → 해당 분류만 · 활성 칩 1개",
         (hl.get("filters") or {}).get("sell", {}).get("on")
         and (hl.get("filters") or {}).get("buy", {}).get("on")
         and (hl.get("filters") or {}).get("flip", {}).get("on")
         and (hl.get("filters") or {}).get("all", {}).get("on")
         and all(r.get("cat") == "sell" for r in ((hl.get("filters") or {}).get("sell") or {}).get("rows") or [])
         and all(r.get("cat") == "buy" for r in ((hl.get("filters") or {}).get("buy") or {}).get("rows") or [])
         and all(r.get("cat") == "flip" for r in ((hl.get("filters") or {}).get("flip") or {}).get("rows") or [])),
        ("타이밍 알림 상위 5건 + 더보기/접기 토글 · 필터에서도 동작",
         (lambda m: (m.get("collapsed") or {}).get("rows") == 5 and (m.get("collapsed") or {}).get("more")
                     and "더보기" in str((m.get("collapsed") or {}).get("txt", ""))
                     and (m.get("open") or {}).get("rows", 0) > 5
                     and "접기" in str((m.get("open") or {}).get("txt", ""))
                     and (m.get("closed") or {}).get("rows") == 5
                     and (m.get("flipCollapsed") or {}).get("on")
                     and (m.get("flipCollapsed") or {}).get("rows") == 5
                     and (m.get("flipCollapsed") or {}).get("more")
                     and (m.get("flipOpen") or {}).get("rows", 0) > 5
                     and (m.get("resetOnFilter") or {}).get("rows") == 5
                     and "더보기" in str((m.get("resetOnFilter") or {}).get("txt", "")))(hl.get("more") or {})),
        ("타이밍 알림 값에 undefined/NaN 없음", not bool(hl.get("alertRowsBad"))),
        ("비중·리스크 건강검진 진단", bool(hl.get("section")) and bool(hl.get("diag"))),
        ("통화·업종 비중 막대", bool(hl.get("currency")) and bool(hl.get("sector"))
            and (hl.get("mixRows") or 0) >= 4),
        ("리밸런싱 계산기(목표 입력·주문)", bool(hl.get("rebalance"))
            and (hl.get("targets") or 0) >= 3 and (hl.get("orders") or 0) >= 3),
        ("균등 비중 맞추기(합계 100%)", (hl.get("equal") or {}).get("sum") == 100
            and (hl.get("equal") or {}).get("count", 0) >= 3),
        ("목표 비중 변경 재계산", bool((hl.get("edit") or {}).get("has55"))),
        ("보유·관심종목 목록 복사", bool((hl.get("copy") or {}).get("hasHolding"))),
        ("건강검진 화면에 —%/undefined 없음", not bool(hl.get("bad"))),
        ("기기 간 내보내기 JSON", bool(ex.get("app")) and bool(ex.get("portfolio")) and bool(ex.get("favs"))),
        ("기기 간 가져오기 입력창", bool(tr.get("importForm"))),
        ("가져오기 덮어쓰기(2종목·즉시 재렌더)", (tr.get("replace") or {}).get("stored") == 2
            and bool((tr.get("replace") or {}).get("nvda")) and bool((tr.get("replace") or {}).get("msg"))
            and bool((tr.get("replace") or {}).get("health"))),
        ("가져오기 병합(1종목 추가)", (tr.get("merge") or {}).get("stored") == 3
            and bool((tr.get("merge") or {}).get("naver")) and bool((tr.get("merge") or {}).get("msg"))),
        ("잘못된 JSON 안내·기존 유지", bool((tr.get("invalid") or {}).get("msg"))
            and bool((tr.get("invalid") or {}).get("kept"))),
        ("뒤로 가기 → 직전 탭 복원", (nv.get("back") or {}).get("tab") == "portfolio"
            and bool((nv.get("back") or {}).get("portfolioShown"))
            and bool((nv.get("back") or {}).get("chartHidden"))),
        ("뒤로 가기 → 직전 종목 복원", "NVIDIA" in str((nv.get("back") or {}).get("paneAfter"))),
        ("초기 히스토리 replaceState", res.get("navInitial") == "indices"),
        ("주소 해시 딥링크 탭 전환", bool((res.get("hashlink") or {}).get("portfolioShown"))
            and bool((res.get("hashlink") or {}).get("chartHidden"))
            and bool((res.get("hashlink") or {}).get("chartShown"))),
    ]
    # ---- 10대 기법 가중치 점수 · 1년 백테스트 · 증시 캘린더 · 성향 전략 · 모의투자 ----
    c10 = res.get("c10") or {}
    # ④ 실전 3종 — 화면(JS)이 낸 값을 원본 데이터에서 다시 계산해 맞춰 본다
    p3 = c10.get("p3") or {}
    p3n = c10.get("p3nums") or {}
    p3_ok = False
    try:
        _st = (mdata.get("stocks") or [{}])[0]
        _ix = (mdata.get("indices") or [{}])[0]
        _cd = _st.get("candles") or {}
        _H, _L, _V, _C = _cd["high"], _cd["low"], _cd["volume"], _cd["close"]
        _n = len(_C)
        _fr = max(0, _n - 250)
        _lo = min(x for x in _L[_fr:] if x > 0)
        _hi = max(_H[_fr:])
        _step = (_hi - _lo) / 24
        _bins = [0.0] * 24
        _tot = 0.0
        for _i in range(_fr, _n):
            _v = _V[_i] or 0
            if not _v:
                continue
            _tot += _v
            _a = max(_lo, min(_hi, _L[_i]))
            _b = max(_lo, min(_hi, _H[_i]))
            _i0 = min(23, int((_a - _lo) / _step))
            _i1 = min(23, int((_b - _lo) / _step))
            for _j in range(_i0, _i1 + 1):
                _bins[_j] += _v / (_i1 - _i0 + 1)
        _poc = max(range(24), key=lambda k: _bins[k])
        _px = lambda k: _lo + _step * (k + 0.5)
        _above = sum(_bins[k] for k in range(24) if _px(k) > _C[-1]) / _tot * 100
        import datetime as _dt
        _keys, _wk = [], []
        for _i, _ts in enumerate(_cd["time"]):
            _d = _dt.datetime.fromtimestamp(_ts, _dt.timezone.utc)
            _mon = (_d - _dt.timedelta(days=_d.weekday())).date()
            if not _keys or _keys[-1] != _mon:
                _keys.append(_mon)
                _wk.append(_C[_i])
            else:
                _wk[-1] = _C[_i]
        _icl = _ix["candles"]["close"]
        _ex60 = (_C[-1] / _C[-61] - 1) * 100 - (_icl[-1] / _icl[-61] - 1) * 100
        p3_ok = (p3n.get("code") == _st.get("code")
                 and abs((p3n.get("poc") or 0) - _px(_poc)) < 1.0
                 and abs((p3n.get("pocShare") or 0) - _bins[_poc] / _tot * 100) < 0.2
                 and abs((p3n.get("abovePct") or 0) - _above) < 0.2
                 and p3n.get("weeks") == len(_wk)
                 and abs((p3n.get("ma10") or 0) - sum(_wk[-10:]) / 10) < 1.0
                 and abs((p3n.get("ma20") or 0) - sum(_wk[-20:]) / 20) < 1.0
                 and abs((p3n.get("ex60") or 0) - _ex60) < 0.05
                 and p3n.get("trend") in ("up", "down", "mixed"))
    except Exception as _p3e:
        print("  !! ④ 실전 3종 재계산 실패:", _p3e)
        p3_ok = False
    cal = res.get("cal") or {}
    strat = res.get("strat") or {}
    paper = res.get("paper") or {}
    cmp_rows = c10.get("compare") or []
    cmp_bad = [r for r in cmp_rows if r.get("stored") is None or r.get("js") is None]
    cmp_max = max([abs((r.get("stored") or 0) - (r.get("js") or 0)) for r in cmp_rows] or [0])
    bt = c10.get("btNums") or {}
    m_events = (mdata.get("market_events") or {}).get("items") or []
    paper_md = mdata.get("paper_trading") or {}
    checks += [
        ("13대 기법 카드 13장", c10.get("cards") == 13),
        ("가중치 합 100%", c10.get("weightSum") == 100),
        ("가중치 순서(14·11·11·10·10·9·8·8·7·5·3·2·2)",
         c10.get("weights") == [14, 11, 11, 10, 10, 9, 8, 8, 7, 5, 3, 2, 2]),
        ("가중치 종합 점수 카드", bool(c10.get("sumCard"))),
        ("VWAP·MFI·슈퍼트렌드 값은 ⑤ 기법 카드에 표시(중복 요약 c10-quick 제거)", bool(c10.get("quick"))),
        ("VWAP·슈퍼트렌드 차트표시 버튼", (c10.get("overlayChips") or 0) >= 2),
        ("13대 기법 카드의 최적 가중치 점수", bool(c10.get("optLine"))),
        ("5초 결론 카드 가중치 점수", bool(c10.get("hero"))),
        ("기법 기여도 표", bool(c10.get("breakdown"))),
        ("1년 신호 백테스트 카드", bool(c10.get("btCard")) and bool(c10.get("btBars"))),
        ("백테스트 지표(승률·횟수·MDD)", bool(c10.get("btStats"))),
        ("백테스트 매매 내역", bool(c10.get("btTrades"))),
        ("백테스트 계산값 정상", bt.get("closed") is not None
            and tree_between(bt.get("signalRet", 0), -100, 500)),
        ("71종목 점수 일치(파이썬=JS ±1점)", not cmp_bad and cmp_max <= 1.0),
        ("차트 탭 undefined/NaN 없음", not c10.get("bad")),
        ("④ 실전 3종 카드 3칸(매물대·상대강도·주봉)", bool(p3.get("card")) and p3.get("boxes") == 3),
        ("④ 매물대 24구간 막대·POC 1개·POC/현재가 선", p3.get("vpBars") == 24 and p3.get("vpPoc") == 1
            and bool(p3.get("vpLines"))),
        ("④ 매물대 70% 구간·지지/저항 매물 표시", bool(p3.get("vpLegend")) and bool(p3.get("vpSupRes"))),
        ("④ 상대강도 20·60·120일 3칸 · 기준 '%s'" % p3.get("rsBench"),
         p3.get("rsChips") == 3 and str(p3.get("rsBench") or "").strip() != "" and bool(p3.get("rsSpark"))),
        ("④ 일봉·주봉 일치 배지 '%s'" % ((p3.get("mtf") or ["", "", ""])[1] if p3.get("mtf") else ""),
         bool(p3.get("mtf")) and len(p3.get("mtf") or []) == 3),
        ("④ 실전 3종 값 = 원본 재계산(POC·매물비중·주봉·60일 초과수익)", p3_ok),
        ("④ 실전 3종 undefined/NaN 없음", not p3.get("bad")),
        ("증시 캘린더 카드", bool(cal.get("card"))),
        ("캘린더 일정 펼침 3건 + 나머지 접힘", (cal.get("rows") or 0) >= 3
            and (cal.get("foldPast") is not None)),
        ("D-day 배지", (cal.get("dday") or 0) >= 1),
        ("다음 일정 안내", str(cal.get("next")).startswith("다음 일정") and "—" in str(cal.get("next"))),
        ("성향 전략 카드·3버튼", bool(strat.get("section")) and strat.get("chips") == 3),
        ("성향별 배분 4줄(주식3+현금성)", (strat.get("rows") or 0) == 4),
        ("부족 영역 진단", bool(strat.get("diag")) and bool(strat.get("gapUnder"))),
        ("부족 영역 추천·차트 바로가기",
         (strat.get("picks") or 0) >= 1 and bool(strat.get("chartBtn"))),
        ("성향 전환 반영(공격 성장형)", bool(strat.get("switched")) and strat.get("stored") == "growth"),
        ("모의투자 탭·리더보드 12팀", bool(paper.get("tabButton")) and bool(paper.get("shown"))
            and paper.get("leaderRows") == 12 and bool(paper.get("leaderHasRank"))),
        ("모의투자 기간 배너", bool(paper.get("banner"))),
        ("모의투자 팀 탭 12개", paper.get("teams") == 12),
        ("12팀 자산 곡선 비교 차트·범례", (paper.get("curves") or 0) == 1
            and (paper.get("curveLines") or 0) >= 12 and (paper.get("legCount") or 0) >= 12),
        ("팀 색 표시(탭·리더보드 12팀)", (paper.get("paletteDots") or 0) >= 24),
        ("🛡 하락장 방어 규칙 줄", (paper.get("defLine") or 0) >= 1
            and str(paper.get("defText") or "").count("방어") >= 1),
        ("모의투자 보유 포지션 3종목 이상", (paper.get("posRows") or 0) >= 3),
        ("모의투자 체결 일지", (paper.get("tradeRows") or 0) >= 3),
        ("모의투자 팀 전환", bool(paper.get("switched"))),
        ("🎯 팀 상세 → 종목발굴 이 팀 기준 버튼", bool(paper.get("disc"))),
        ("팀별 적용 가중치 TOP3 배지", (paper.get("weightBadges") or 0) >= 3
            and paper.get("weightFocus") is True),
        ("13대 기법 가중치 분포표(13행 × 14열)", (paper.get("wmatrixRows") or 0) == 13
            and (paper.get("wmatrixCols") or 0) == 14),
        ("리더보드 중복 성과표 제거 · 가중치 접이식(팀·전략 칸 TOP2 %d팀)" % (paper.get("lbWeights") or 0),
         not paper.get("wperfRows") and bool(paper.get("wfold"))
            and (paper.get("lbWeights") or 0) == 12 and (paper.get("lbRowsClickable") or 0) == 12),
        ("🔍 투자종목 통합 조회 섹션·검색창·필터", bool(paper.get("findSection"))
            and (paper.get("findTeamBadge") or 0) >= 4 and (paper.get("findChart") or 0) >= 1
            and (paper.get("findBadges") or 0) >= 1),
        ("통합 조회 기본 %d줄 = 앞 %d종목(전체 %d · 보유 %d)" % (
            paper.get("findRowsDefault") or 0, paper.get("findRowsExpect") or 0,
            paper.get("findCodes") or 0, paper.get("findHeld") or 0),
         paper.get("findRowsDefault") == paper.get("findRowsExpect")
            and str(paper.get("findCodes")) in str(paper.get("findCount") or "")),
        ("통합 조회 현재가·평단 범위·최근 매수일", bool(paper.get("findPrice")) and bool(paper.get("findAvg"))),
        ("통합 조회 이름 검색 '%s' → 1종목 · 코드 검색 → 1종목" % (paper.get("findNameQ") or ""),
         bool(paper.get("findNameHit")) and paper.get("findNameRows") == 1
            and paper.get("findCodeRows") == 1),
        ("통합 조회 없는 검색어 → 0줄·안내문 · 지우면 %d줄 복귀" % (paper.get("findRowsExpect") or 0),
         paper.get("findMissRows") == 0 and bool(paper.get("findMissMsg"))
            and paper.get("findClearRows") == paper.get("findRowsExpect")),
        ("통합 조회 시장 필터 미국 %d줄(전체 복귀 %d줄)" % (
            paper.get("findUsRows") or 0, paper.get("findAllRows") or 0),
         paper.get("findUsRows") == paper.get("findUsExpect")
            and paper.get("findAllRows") == paper.get("findRowsExpect")),
        ("통합 조회 상태 필터 보유 중 %d줄" % (paper.get("findHoldRows") or 0),
         paper.get("findHoldRows") == paper.get("findHoldExpect")),
        ("통합 조회 팀 필터 %s %d줄" % (paper.get("findTeamName") or "", paper.get("findTeamRows") or 0),
         paper.get("findTeamRows") == paper.get("findTeamExpect")),
        ("통합 조회 모두 보기 → 전체 %d종목" % (paper.get("findCodes") or 0),
         paper.get("findAllShow") == paper.get("findCodes")),
        ("팀 배지·리더보드 행 클릭 → 팀 상세 전환",
         bool(paper.get("findBadgeJump")) and bool(paper.get("lbJump"))),
        ("통합 조회 undefined/NaN 없음", not paper.get("findBad")),
        ("기법별 성과 연관성 13행 분석", (paper.get("faRows") or 0) == 13
            and bool(paper.get("factor")) and bool(paper.get("faReco"))),
        ("모의투자 undefined/NaN 없음", not paper.get("bad")),
        ("모의투자 원금 1억·12팀 저장", paper_md.get("initial_capital") == 100000000
            and len(paper_md.get("teams") or {}) == 12),
        ("팀별 chart_weights 합계 100 · 13기법", all(
            sum((t.get("chart_weights") or {}).values()) == 100
            and len(t.get("chart_weights") or {}) == 13
            for t in (paper_md.get("teams") or {}).values())),
        ("factor_analysis 13기법 · 추천가중치 합100",
         len(((paper_md.get("factor_analysis") or {}).get("items") or [])) == 13
            and sum((((paper_md.get("factor_analysis") or {}).get("recommended_weights")) or {}).values()) == 100
            and ((paper_md.get("factor_analysis") or {}).get("samples") or 0) >= 500),
        ("종목 발굴 최적 가중치 배너·토글", bool(paper.get("wmode")) and bool(paper.get("wmodeToggle"))
            and bool(paper.get("wmodeStd"))),
        ("🌐 종목 발굴 매크로 반영 배너·토글", bool(paper.get("macroBar")) and bool(paper.get("macroToggle"))),
        ("매크로 반영 끄기→켜기", bool(paper.get("macroOff")) and bool(paper.get("macroBack"))),
        ("모의투자 매크로 국면 줄·팀 배지", bool(paper.get("macroLine")) and bool(paper.get("macroChip"))),
        ("보유종목 최적 가중치 카드", "pf-opt" in open(f"{ROOT}/app.js", encoding="utf-8").read()
            and "최적 가중치 차트 점수" in open(f"{ROOT}/app.js", encoding="utf-8").read()),
        ("증시 캘린더 데이터 9건", len(m_events) >= 9),
    ]

    # ---- 📰 오늘의 주요 뉴스 (지수·시황 탭) ----
    news = res.get("news") or {}
    mn_data = mdata.get("market_news") or {}
    mn_cats = [c for c in (mn_data.get("categories") or []) if (c.get("items") or [])]
    mn_items = [it for c in mn_cats for it in (c.get("items") or [])]
    mn_auto = bool(mn_data.get("auto_curated"))     # RSS 자동 분류 카드는 요약이 없을 수 있다
    mn_bad_items = [it.get("headline") for it in mn_items
                    if not str(it.get("headline") or "").strip()
                    or (not mn_auto and not str(it.get("summary") or "").strip())
                    or not re.match(r"^https?://", str((it.get("sources") or [{}])[0].get("url") or ""))]
    mn_src_n = sum(len(it.get("sources") or []) for it in mn_items)
    mn_names = sorted({str(s.get("name") or "") for it in mn_items for s in (it.get("sources") or [])
                       if str(s.get("name") or "").strip()})
    _mn_html = str(news.get("html") or "")
    _mn_name_miss = [n for n in mn_names if n not in _mn_html]
    _dd = str((mdata.get("meta") or {}).get("data_date") or "")
    # data_date 는 '20261203' 형식 — 뉴스 기준일(YYYY-MM-DD)과 같은 날인지 비교한다.
    _dd_iso = _dd if "-" in _dd else (f"{_dd[:4]}-{_dd[4:6]}-{_dd[6:8]}" if len(_dd) >= 8 else _dd)
    checks += [
        ("오늘의 주요 뉴스 카드", bool(news.get("card")) and bool(news.get("title"))),
        ("뉴스 기준일 표시(연.월.일)", str(news.get("asof") or "").startswith(mn_data.get("asof_label") or "x")),
        (f"뉴스 분류 {len(mn_cats)} · 기사 {len(mn_items)}건",
         news.get("cats") == len(mn_cats) and news.get("items") == len(mn_items)
            and news.get("dataCats") == len(mn_cats) and news.get("dataItems") == len(mn_items)),
        (f"뉴스 제목 전부 원문 링크(새 창·noopener) {len(mn_items)}건", news.get("extLinks") == len(mn_items)),
        (f"뉴스 출처 링크 {mn_src_n}개 · 출처명 {len(mn_names)}종 모두 표시",
         (news.get("srcLinks") or 0) >= len(mn_items) and not _mn_name_miss),
        ("뉴스 기준일이 오늘이면 '지남' 배지 없음", news.get("stale") is False
            and bool(_dd_iso) and mn_data.get("asof") == _dd_iso),
        ("자동 수집 헤드라인 접힘", bool(news.get("auto"))),
        ("뉴스 데이터 필수 항목(제목·요약·출처 링크)", not mn_bad_items),
        ("뉴스 카드 undefined/NaN 없음", not news.get("bad")),
    ]
    if mn_bad_items:
        print("  !! 뉴스 항목 누락:", mn_bad_items)
    if _mn_name_miss:
        print("  !! 화면에 안 보이는 출처명:", _mn_name_miss)

    # ---- 🔥 매집 세력 포착 (기간 5·10·20일 × N일 평균 거래량 ≥ 3배 × N영업일 주가 ≤ +3%) ----
    rise = res.get("rise") or {}
    vs = mdata.get("volume_surge") or {}
    vs_periods = vs.get("periods") or {}

    def _pblk(s, days):
        return (((s.get("volume_surge") or {}).get("periods") or {}).get(str(days)) or {})

    _vs_by_code = {str(s.get("code")): s for s in (mdata.get("stocks") or [])}
    _p5 = vs_periods.get("5") or {}
    _c5 = _p5.get("counts") or {}
    _kr_cond2 = [c for c in (_p5.get("cond2") or [])
                 if str((_vs_by_code.get(str(c)) or {}).get("market")) == "KR"
                 and (_vs_by_code.get(str(c)) or {}).get("asset_type") != "ETF"]
    _cond1_codes = {str(c) for c in (_p5.get("cond1") or [])}
    rise_main = rise.get("cond1Html") or ""
    rise_leak = [n.get("name") for n in (_p5.get("near") or [])
                 if str(n.get("code")) not in _cond1_codes and n.get("name") and n.get("name") in rise_main]
    rise_html = rise.get("html") or ""

    # 기간마다 조건 1·2·참고 목록·비교 구간을 일봉에서 다시 센다.
    vs_period_ok = {}
    for _d in (5, 10, 20):
        _pd = vs_periods.get(str(_d)) or {}
        _exp1 = sorted(str(s.get("code")) for s in (mdata.get("stocks") or [])
                       if (_pblk(s, _d).get("avg_vol_ratio") or 0) >= 3.0)
        _got1 = sorted(str(c) for c in (_pd.get("cond1") or []))
        _exp2 = sorted(str(s.get("code")) for s in (mdata.get("stocks") or [])
                       if _pblk(s, _d).get("cond1")
                       and _pblk(s, _d).get("price_change_recent_pct") is not None
                       and _pblk(s, _d)["price_change_recent_pct"] <= 3.0)
        _got2 = sorted(str(c) for c in (_pd.get("cond2") or []))
        _near = _pd.get("near") or []
        # 비교 구간(직전 60영업일)이 최근 N영업일과 겹치지 않는지 일봉으로 직접 다시 센다.
        _bad = []
        for _s in (mdata.get("stocks") or [])[:12]:
            _v = (_s.get("candles") or {}).get("volume") or []
            _n = len(_v)
            if _n < _d + 2:
                continue
            _b = _v[max(0, _n - _d - 60):_n - _d]
            _r = _v[_n - _d:]
            if not _b or not _r or sum(_b) <= 0:
                continue
            _avg = (sum(_r) / len(_r)) / (sum(_b) / len(_b))
            if abs(_avg - (_pblk(_s, _d).get("avg_vol_ratio") or 0)) > 0.05:
                _bad.append(str(_s.get("code")))
        _near_sorted = [(x.get("avg_multiple") or x.get("multiple") or 0) for x in _near]
        vs_period_ok[_d] = {
            "rule": _pd.get("recent_days") == _d and _pd.get("base_days") == 60,
            "cond1": _exp1 == _got1,
            "cond1_n": len(_got1),
            "cond2": _exp2 == _got2,
            "cond2_n": len(_got2),
            "counts": (_pd.get("counts") or {}).get("cond1") == len(_got1)
                      and (_pd.get("counts") or {}).get("cond2") == len(_got2),
            "near": len(_near) == 10 and all((x.get("avg_multiple") or x.get("multiple") or 0) < 3.0 for x in _near),
            "near_sorted": _near_sorted == sorted(_near_sorted, reverse=True),
            "no_overlap": not _bad,
            "formula": bool(_pd.get("formula")) and f"최근 {_d}영업일" in str(_pd.get("formula")),
        }
    _sw = rise.get("switch") or {}
    _sw10 = _sw.get("10") or {}
    _sw20 = _sw.get("20") or {}
    checks += [
        ("🔥 매집 세력 탭·해시", bool(rise.get("hasTarget")) and rise.get("tabHash") == "rising"),
        ("🔥 매집 세력 하위 탭·제목", 'data-group="discovery"' in INDEX_HTML
            and 'data-tab="rising"' in INDEX_HTML
            and 'id="panel-rising"' in INDEX_HTML
            and '매집 세력 포착</button>' in INDEX_HTML          # 하위 탭 이름은 전체 이름(이모지는 <span class="s-ico">로 감싸 좁은 화면에서 숨긴다)
            and "🔥 매집 세력 포착" in INDEX_HTML),           # 화면 제목도 전체 이름
        ("매집 세력 기간 3종(5·10·20일)·직전 60영업일",
            set(vs_periods) == {"5", "10", "20"}
            and all(vs_period_ok[d]["rule"] for d in (5, 10, 20))
            and vs.get("default_period") == 5),
        ("매집 세력 기본 기간 = 5일", vs.get("rule", {}).get("recent_days") == 5
            and (vs.get("rule", {}).get("periods") or []) == [5, 10, 20]),
        *[(f"매집 세력 {d}일 조건1 = 평균 3배↑ ({vs_period_ok[d]['cond1_n']}종목)", vs_period_ok[d]["cond1"])
          for d in (5, 10, 20)],
        *[(f"매집 세력 {d}일 조건2 = 조건1 ∩ 등락률 ≤ +3% ({vs_period_ok[d]['cond2_n']}종목)", vs_period_ok[d]["cond2"])
          for d in (5, 10, 20)],
        *[(f"매집 세력 {d}일 건수·산식·참고 정합", vs_period_ok[d]["counts"] and vs_period_ok[d]["formula"]
           and vs_period_ok[d]["near"] and vs_period_ok[d]["near_sorted"]) for d in (5, 10, 20)],
        *[(f"매집 세력 {d}일 비교 구간 겹침 없음", vs_period_ok[d]["no_overlap"]) for d in (5, 10, 20)],
        ("매집 세력 주가 조건 ≤ +3%", all(
            _pblk(s, 5).get("price_change_recent_pct") is not None
            and _pblk(s, 5)["price_change_recent_pct"] <= 3.0
            for s in (mdata.get("stocks") or []) if _pblk(s, 5).get("cond2"))),
        ("매집 세력 산출 공식(5일 평균·직전 60영업일·≤3%)", bool(rise.get("formula"))),
        (f"매집 세력 조건1 표 = 데이터 {_c5.get('cond1')}종목", rise.get("cond1Rows") == _c5.get("cond1")),
        (f"매집 세력 조건2 표 = 데이터 {_c5.get('cond2')}종목", rise.get("cond2Rows") == _c5.get("cond2")),
        ("매집 세력 KPI 3개(유니버스·조건1·조건2)", all((rise.get("kpi") or {}).values())),
        ("매집 세력 기간 칩 3개·1개 활성·기본 5일", rise.get("periodBtns") == 3
            and rise.get("periodOn") == 1 and str(rise.get("defaultPeriod")) == "5"),
        ("매집 세력 기간 전환 10일(KPI·표 머리·참고·산식)", bool(_sw10.get("on")) and bool(_sw10.get("head"))
            and bool(_sw10.get("refHead")) and bool(_sw10.get("formula"))
            and str((_sw10.get("kpi") or {}).get("cond1")) == str(vs_period_ok[10]["cond1_n"])
            and str((_sw10.get("kpi") or {}).get("cond2")) == str(vs_period_ok[10]["cond2_n"])),
        ("매집 세력 기간 전환 20일(KPI·표 머리·참고·산식)", bool(_sw20.get("on")) and bool(_sw20.get("head"))
            and bool(_sw20.get("refHead")) and bool(_sw20.get("formula"))
            and str((_sw20.get("kpi") or {}).get("cond1")) == str(vs_period_ok[20]["cond1_n"])
            and str((_sw20.get("kpi") or {}).get("cond2")) == str(vs_period_ok[20]["cond2_n"])),
        ("매집 세력 표 머리에 선택 기간(5일) 표기", "최근 5영업일 주가" in str(rise.get("head5"))
            and "5일 평균 거래량" in str(rise.get("head5"))),
        ("매집 세력 조건 전환(1개 활성)", rise.get("subOn") == 1 and bool(rise.get("hasCond2Btn"))),
        ("매집 세력 조건 라벨에 기간 표기", "5일 평균 3배↑" in str(rise.get("subLabels"))),
        ("매집 세력 조건2 설명", bool(rise.get("cond2Desc")) and "5영업일" in rise_html),
        ("매집 세력 참고 목록 = 5일 평균 3배 미만 상위 10", bool((rise.get("ref") or {}).get("head"))),
        ("매집 세력 참고 목록 분리", bool((rise.get("ref") or {}).get("block"))
            and bool((rise.get("ref") or {}).get("notCond"))
            and bool((rise.get("ref") or {}).get("afterMain"))),
        ("매집 세력 참고 목록이 조건 표에 안 섮임", not rise_leak),
        ("매집 세력 시장 필터(한국)", rise.get("krRows") == len(_kr_cond2) and bool(rise.get("krOn"))),
        ("매집 세력 종목 → 차트 이동", bool(rise.get("chartJump")) and rise.get("chartTab") == "chart"),
        ("매집 세력 뒤로가기 복귀", rise.get("backTab") == "rising"),
        ("매집 세력 undefined/NaN 없음", not re.search(r"\bundefined\b", rise_html)
            and not re.search(r"\bNaN\b", rise_html)),
        ("종목 발굴 → 매집 세력 연결 배너", "data-goto-rising" in res["html"]["#screenBody"]
            and "매집 세력 포착" in res["html"]["#screenBody"]),
        ("매집 세력 0건 안내 문구", bool((rise.get("empty") or {}).get("msg"))
            and (rise.get("empty") or {}).get("rows") == 0
            and bool((rise.get("empty") or {}).get("ref"))),
        ("매집 세력 이전 데이터 자체 계산(일봉)", str((rise.get("fallback") or {}).get("cond1")) == str(_c5.get("cond1"))
            and str((rise.get("fallback") or {}).get("cond2")) == str(_c5.get("cond2"))
            and (rise.get("fallback") or {}).get("rows") == _c5.get("cond1")
            and not (rise.get("fallback") or {}).get("bad")),
    ]

    # ---- 🚀 VCP 돌파 — 데이터에서 같은 식으로 다시 계산해 화면과 맞춘다 ----
    _vbo, _vnear, _vuni = [], [], 0
    for _s in (mdata.get("stocks") or []):
        _cc = _s.get("candles") or {}
        _cl, _ch, _clo, _cv = (_cc.get(k) or [] for k in ("close", "high", "low", "volume"))
        _cn = min(len(_cl), len(_ch), len(_clo), len(_cv))
        if _cn < 130:
            continue
        _vuni += 1
        _piv = max(_ch[_cn - 120:_cn - 5])
        _dist = (_cl[-1] / _piv - 1) * 100
        _bo = next((_i for _i in range(_cn - 3, _cn) if _cl[_i] > _piv and _cl[_i - 1] <= _piv), -1)
        _vm = None
        if _bo >= 0:
            _base = _cv[max(0, _bo - 20):_bo]
            if _base and sum(_base) > 0:
                _vm = _cv[_bo] / (sum(_base) / len(_base))
        _dds = []
        for _k in range(3):
            _a = _cn - 90 + _k * 30
            _peak, _mdd = _ch[_a], 0.0
            for _i in range(_a, _a + 30):
                _peak = max(_peak, _ch[_i])
                _mdd = max(_mdd, (_peak - _clo[_i]) / _peak * 100)
            _dds.append(_mdd)
        _shrink = _dds[0] > _dds[1] > _dds[2]
        if _bo >= 0 and _vm is not None and _vm >= 1.3 and _dist <= 10:
            _vbo.append(_s)
        elif -5 <= _dist <= 0 and _shrink:
            _vnear.append(_s)
    _vh = res["html"]["#vcpBody"]
    _vkpi = re.findall(r'class="vcp-kpi[^"]*"><span>[^<]*</span><b>(\d+)</b>', _vh)
    _vcards = _vh.count('class="vcp-card')
    checks += [
        ("🚀 VCP 하위 탭·패널·본문", 'data-tab="vcp"' in INDEX_HTML and 'id="panel-vcp"' in INDEX_HTML
            and 'id="vcpBody"' in INDEX_HTML),
        (f"🚀 VCP 카드 수 = 돌파 {len(_vbo)} + 임박 {len(_vnear)}", _vcards == len(_vbo) + len(_vnear)),
        (f"🚀 VCP KPI(돌파·임박·검증) {_vkpi}", len(_vkpi) == 3 and int(_vkpi[0]) == len(_vbo)
            and int(_vkpi[1]) == len(_vnear) and int(_vkpi[2]) == _vuni),
        ("🚀 VCP 카드마다 미니 차트(전고점 점선·손절 점선·거래량)", _vcards >= 1
            and _vh.count('class="vcp-svg"') == _vcards and _vh.count('class="vcp-piv"') == _vcards
            and _vh.count('class="vcp-stop"') == _vcards and _vh.count('class="vcp-vol"') == _vcards),
        ("🚀 VCP 카드 상태 배지·파동 칩·4칸 수치", _vh.count('class="vcp-state') == _vcards
            and _vh.count('class="vcp-flow"') == _vcards and _vh.count('class="vcp-stats"') == _vcards
            and _vh.count('vf-chip') >= _vcards * 3),
        ("🚀 VCP 카드 → 차트 이동(data-target)", _vh.count('<article class="vcp-card') == _vcards
            and _vh.count('data-target="stock:') >= _vcards),
    ]

    # ---- 검증 전략 4종(듀얼 모멘텀·가치+퀄리티·VCP·수급 정배열) ----
    strat = res.get("vstrat") or {}
    ss = mdata.get("strategy_summary") or {}
    st_by_code = {str(s.get("code")): (s.get("strategies") or {}) for s in (mdata.get("stocks") or [])}
    st_counts = ss.get("counts") or {}
    recomputed = {"dual_momentum": 0, "value_quality": 0, "vcp": 0, "supply_trend": 0}
    for _st in st_by_code.values():
        for _k in recomputed:
            if (_st.get(_k) or {}).get("pass"):
                recomputed[_k] += 1
    checks += [
        ("검증 전략 지표 71종목 수록", all(k in st_by_code for k in st_by_code)
            and all(all(x in st for x in ("dual_momentum", "vcp", "supply_trend", "value_quality"))
                    for st in st_by_code.values())),
        ("검증 전략 건수 = 종목별 판정 합계", all(st_counts.get(k) == recomputed[k] for k in recomputed)),
        ("시장 추세 필터(코스피·S&P500 MA200)", bool((ss.get("market_trend") or {}).get("KR", {}).get("label"))
            and isinstance((ss.get("market_trend") or {}).get("KR", {}).get("above"), bool)
            and bool((ss.get("market_trend") or {}).get("US", {}).get("label"))),
        ("전략 프리셋 11개·검증 그룹 구분", strat.get("presets") == 11 and bool(strat.get("sep"))),
        ("전략 프리셋 시장 추세 안내", bool(strat.get("trend"))),
        ("듀얼 모멘텀 프리셋 결과·배지", (strat.get("dual") or {}).get("rows", 0) >= 1
            and bool((strat.get("dual") or {}).get("on")) and bool((strat.get("dual") or {}).get("badge"))),
        ("가치+퀄리티 프리셋 결과·배지", (strat.get("valqual") or {}).get("rows", 0) >= 1
            and bool((strat.get("valqual") or {}).get("on")) and bool((strat.get("valqual") or {}).get("badge"))),
        ("VCP 프리셋 결과·배지", (strat.get("vcp") or {}).get("rows", 0) >= 1
            and bool((strat.get("vcp") or {}).get("on")) and bool((strat.get("vcp") or {}).get("badge"))),
        ("수급 정배열 프리셋 결과·배지", (strat.get("supply") or {}).get("rows", 0) >= 1
            and bool((strat.get("supply") or {}).get("on")) and bool((strat.get("supply") or {}).get("badge"))),
        ("전략 프리셋 화면 undefined/NaN 없음", not any((strat.get(k) or {}).get("bad")
            for k in ("dual", "valqual", "vcp", "supply"))),
        ("추천 이유·카드에 검증 전략 반영", bool((strat.get("reason") or {}).get("cards"))
            and bool((strat.get("reason") or {}).get("note"))),
        ("검증 전략 2개 이상 충족 종목 존재", sum(1 for _st in st_by_code.values()
            if sum(1 for _k in ("dual_momentum", "value_quality", "vcp", "supply_trend")
                   if (_st.get(_k) or {}).get("pass")) >= 2) >= 2),
    ]

    # ---- 🔥 C7 시장·상대강도 필터(지수 200일선 + 종목 60일 상대강도) ----
    _c7p = res.get("c7") or {}
    _mst = mdata.get("stocks") or []
    _midx = mdata.get("indices") or []
    _c7sum = ss.get("c7") or {}
    _lead_n = sum(1 for _s in _mst if ((_s.get("c7") or {}).get("state") == "lead"))
    _rs_n = sum(1 for _s in _mst if (_s.get("rs_60d") is not None and _s.get("rs_strong") is True))
    checks += [
        ("C7 필드(rs_60d·rs_strong·c7) 전 종목 수록",
            all(_s.get("rs_60d") is not None and "rs_strong" in _s and isinstance(_s.get("c7"), dict)
                for _s in _mst if ((_s.get("candles") or {}).get("close") or []) and
                len((_s.get("candles") or {}).get("close") or []) > 61)),
        ("C7 주도주·상대강도 건수 = 종목별 만전 합계",
            _c7sum.get("leaders") == _lead_n and _c7sum.get("rs_strong") == _rs_n),
        ("지수 above_ma200·ma200_gap_pct 명시",
            all(i.get("above_ma200") is not None and i.get("ma200_gap_pct") is not None
                for i in _midx if i.get("ma") and (i.get("ma") or {}).get("ma200"))),
        ("🌍 글로벌 지수(닛케이·유로스톡스·상하이·항셍) · 주요 환율 DXY 수록",
            all(any(i.get("key") == _k for i in _midx) for _k in ("N225", "STOXX50E", "SSEC", "HSI"))
            and any(_f.get("key") == "DXY" for _f in ((mdata.get("fx") or {}).get("items") or []))),
        ("C7 상대강도 = 종목 60일 - 지수 60일",
            all(abs(round((_s.get("c7") or {}).get("ret_60d_pct", 0)
                         - (_s.get("c7") or {}).get("bench_ret_60d_pct", 0), 2)
                    - ((_s.get("c7") or {}).get("rs_60d") or 0)) <= 0.02
                for _s in _mst[:40] if (_s.get("c7") or {}).get("available"))),
        ("스크리너 C7 스트립(지수 200일선·상대강도 버튼)",
            bool(_c7p.get("strip")) and bool(_c7p.get("ma200")) and bool(_c7p.get("rsBtn"))),
        ("C7 주도주 프리셋 버튼·동작",
            bool(_c7p.get("presetBtn")) and bool(_c7p.get("presetOn"))
            and (_c7p.get("presetRows") or 0) == _lead_n),
        ("C7 상대강도>지수 버튼 → 종목 추림",
            (_c7p.get("rsRows") or 0) > 0 and (_c7p.get("rsRows") or 0) <= (_c7p.get("baseRows") or 0)
            and bool(_c7p.get("rsChipOn"))),
        ("C7 화면 undefined/NaN 없음", not _c7p.get("bad") and not _c7p.get("bad2")),
    ]

    # ---- 📐 TD 9 단기반등(톰 디마크) — 화면과 같은 식으로 파이썬에서 다시 계산해 맞춘다 ----
    _t9p = res.get("td9") or {}
    _td9_open = 0
    for _s in _mst:
        _c = _s.get("candles") or {}
        _cl = _c.get("close") or []
        _hi = _c.get("high") or []
        _lo = _c.get("low") or []
        _n = len(_cl)
        if _n < 30 or len(_hi) != _n or len(_lo) != _n:
            continue
        _cnt = 0
        _last = None
        for _i in range(4, _n):
            if _cl[_i] < _cl[_i - 4]:
                _cnt = 1 if _cnt >= 9 else _cnt + 1
            else:
                _cnt = 0
            if _cnt != 9:
                continue
            _base = _cl[_i - 9]
            if not _base or (_cl[_i] / _base - 1) * 100 > -10:
                continue
            _k = min(range(_i - 8, _i + 1), key=lambda j: _lo[j])
            _risk = _lo[_k] - (_hi[_k] - _lo[_k])
            _gone = False
            for _j in range(_i + 1, _n):
                _ma = sum(_cl[_j - 9:_j + 1]) / 10
                if _cl[_j] < _risk or _cl[_j] > _ma or _j - _i >= 9:
                    _gone = True
                    break
            _last = (_i, _gone)
        if _last and not _last[1] and (_n - 1 - _last[0]) <= 2:
            _td9_open += 1
    checks += [
        ("📐 TD 9 프리셋 칩(매매 기준 배너 포함)", bool(_t9p.get("presetChip")) and (_t9p.get("chips") or 0) == 11),
        ("📐 TD 9 필터 건수 = 재계산 %d종목" % _td9_open, (_t9p.get("rows") or -1) == _td9_open and bool(_t9p.get("on"))),
        ("📐 TD 9 매매 기준 배너(백테스트 승률·평균)", bool(_t9p.get("note"))),
        ("📐 TD 9 배지·위험선/10일선 가격 표시", (_t9p.get("badges") or 0) >= max(1, (_t9p.get("rows") or 0))
            and (_t9p.get("prices") or 0) >= 1 and (_t9p.get("riskPct") or 0) >= 1
            and bool(_t9p.get("targetPct"))),
        ("📐 TD 9 모바일 상세 위험선·목표 칸", (_t9p.get("mobile") or 0) >= 1),
        ("📐 TD 9 화면 undefined/NaN 없음", not _t9p.get("bad")),
        ("📐 TD 9 종목 → 차트 매수 화살표(▲ belowBar)", (_t9p.get("buys") or 0) >= 1
            and _t9p.get("buyPos") == "belowBar" and str(_t9p.get("buyText") or "").startswith("TD9 매수")),
        ("📐 TD 9 청산·손절 화살표(▼ aboveBar)", (_t9p.get("exits") or 0) >= 1 and _t9p.get("exitPos") == "aboveBar"
            and any(k in str(_t9p.get("exitText") or "") for k in ("청산", "손절", "정리"))),
        ("📐 TD 9 화살표 시간 오름차순", bool(_t9p.get("sorted"))),
        ("📐 TD 9 위험선·10일선 수평선", (_t9p.get("riskLine") or 0) >= 1 and (_t9p.get("maLine") or 0) >= 1),
        ("📐 TD 9 차트 요약줄·화살표 토글", bool(_t9p.get("chartNote")) and bool(_t9p.get("chartToggle"))
            and not _t9p.get("chartBad")),
        ("📐 TD 9 화살표 끄기 → TD 9 마커 사라짐", _t9p.get("offLeft") in (0, -1)
            and bool(_t9p.get("offNote"))),
    ]

    # ---- 📊 최적화 엘더 MACD — 화면과 같은 식으로 파이썬에서 다시 계산해 맞춘다 ----
    _ep = res.get("elder") or {}
    _elder_recent = 0
    _elder_closed = 0
    _elder_wins = 0
    _elder_ret_sum = 0.0
    _elder_net_sum = 0.0
    _elder_gwin = 0.0
    _elder_gloss = 0.0
    _elder_exit_types = {}
    _elder_stop_expect = {}
    for _s in _mst:
        _cl = ((_s.get("candles") or {}).get("close")) or []
        if len(_cl) < 60:
            continue
        for _e in _elder_opt_events(_cl):
            if _e["exitIdx"] is None:
                if _e["age"] <= 2:
                    _elder_recent += 1
                    _elder_stop_expect[str(_s.get("code"))] = (_e["stopLine"], _e["stopKind"])
            else:
                _elder_closed += 1
                _elder_ret_sum += _e["retPct"]
                _elder_net_sum += _e["retPct"] - 0.25
                _elder_exit_types[_e["exitType"]] = _elder_exit_types.get(_e["exitType"], 0) + 1
                if _e["retPct"] > 0:
                    _elder_wins += 1
                    _elder_gwin += _e["retPct"]
                else:
                    _elder_gloss += -_e["retPct"]

    _ep_lines = _ep.get("stopByCode") or {}
    _elder_stop_ok = False
    _elder_stop_seen = None
    for _c, _sb in _ep_lines.items():
        _exp = _elder_stop_expect.get(str(_c))
        if not _exp:
            continue
        _sl, _sk = _exp
        _title = str((_sb or {}).get("title") or "")
        _want = "-6%" if _sk == "stop6" else "200일선"
        _price = float((_sb or {}).get("price") or 0)
        _elder_stop_seen = {"code": str(_c), "price": round(_price, 2), "expect": round(_sl, 2),
                            "kind": _sk, "title": _title}
        if abs(_price - _sl) <= 0.01 and "엘더 손절선" in _title and _want in _title:
            _elder_stop_ok = True
    _elder_exit_txt = str(_ep.get("exitText") or "")

    checks += [
        ("📊 엘더 MACD 프리셋 칩(매매 기준 배너 포함)", bool(_ep.get("presetChip")) and (_ep.get("chips") or 0) == 11),
        ("📊 엘더 MACD 필터 건수 = 재계산 %d종목" % _elder_recent, (_ep.get("rows") or -1) == _elder_recent and bool(_ep.get("on"))),
        ("📊 최적화 엘더 MACD 매매 기준 배너(규칙·승률 61.5%·순 +1.81%·PF 1.59)", bool(_ep.get("note"))),
        ("📊 엘더 MACD 배지·200일선/막대·손절선 상태 표시", (_ep.get("badges") or 0) >= max(1, (_ep.get("rows") or 0))
            and (_ep.get("px") or 0) >= 1 and bool(_ep.get("mobile")) and (_ep.get("stopTxt") or 0) >= 1),
        ("📊 엘더 MACD 화면 undefined/NaN 없음", not _ep.get("bad")),
        ("📊 엘더 MACD 종목 → 차트 매수 화살표(▲ belowBar)", (_ep.get("buys") or 0) >= 1
            and _ep.get("buyPos") == "belowBar" and _ep.get("buyText") == "엘더 매수"),
        ("📊 엘더 MACD 청산·손절 화살표(▼ aboveBar, -6%/200일선·골든크로스)", (_ep.get("exits") or 0) >= 1
            and _ep.get("exitPos") == "aboveBar"
            and any(k in _elder_exit_txt for k in ("-6% 손절", "200일선 손절", "골든크로스", "정리"))),
        ("📊 엘더 MACD 화살표 시간 오름차순", bool(_ep.get("sorted"))),
        ("📊 엘더 MACD 보유 중 손절선 = max(진입가×0.94, MA200)", bool(_elder_stop_ok) and (_ep.get("ma200Line") or 0) >= 1),
        ("📊 엘더 MACD 차트 요약줄·최적화 규칙·현재 상태·화살표 토글", bool(_ep.get("chartNote")) and bool(_ep.get("chartToggle"))
            and bool(_ep.get("chartState")) and bool(_ep.get("chartRule")) and bool(_ep.get("chartHoldStop"))
            and not _ep.get("chartBad")),
        ("📊 엘더 MACD 화살표 끄기 → 엘더 마커 사라짐", _ep.get("offLeft") in (0, -1)
            and bool(_ep.get("offNote"))),
    ]
    print("\n== 📊 최적화 엘더 MACD 재계산 (382종목 · 51봉 · 비용 0.25%) ==")
    print("  " + json.dumps({
        "최근 3봉 미청산 종목": _elder_recent, "청산 건수": _elder_closed,
        "청산 유형": _elder_exit_types,
        "승률": round(_elder_wins / _elder_closed * 100, 1) if _elder_closed else None,
        "총평균": round(_elder_ret_sum / _elder_closed, 2) if _elder_closed else None,
        "순평균": round(_elder_net_sum / _elder_closed, 2) if _elder_closed else None,
        "PF": round(_elder_gwin / _elder_gloss, 2) if _elder_gloss else None,
        "보유 손절선": _elder_stop_seen,
        "JS": {k: _ep.get(k) for k in ("rows", "buys", "exits", "exitCode", "exitText", "exitPos", "exitAll",
                                       "ma200Line", "chartRule", "chartHoldStop", "chartNote")},
    }, ensure_ascii=False))

    # ---- 재무제표 기간 열: 가장 최근 연도·분기가 왼쪽 첫 열 ----
    fin_cols = res.get("finCols") or {}
    kr_name_rep = next((c for c in (comps.get("reports") or []) if c.get("name") == "삼성전자"), {}) or {}
    us_nvda_rep = next((c for c in (comps.get("reports") or []) if c.get("code") == "NVDA"), {}) or {}

    def _labels(rep, key):
        fin = (rep or {}).get("financials") or {}
        return sorted([str(p.get("label") or "") for p in (fin.get(key) or [])], reverse=True)

    kr_cols = fin_cols.get("kr") or []
    us_cols = fin_cols.get("us") or []
    checks += [
        ("국내 재무제표 연간 최신순(왼쪽 첫 열이 최근 연도)",
         len(kr_cols) >= 1 and kr_cols[0] == _labels(kr_name_rep, "annual")),
        ("국내 재무제표 분기 최신순",
         len(kr_cols) >= 2 and kr_cols[1] == _labels(kr_name_rep, "quarter")),
        ("미국 재무제표 연간 최신순(SEC XBRL)",
         len(us_cols) >= 1 and us_cols[0] == _labels(us_nvda_rep, "annual")),
        ("미국 재무제표 분기 최신순",
         len(us_cols) >= 2 and us_cols[1] == _labels(us_nvda_rep, "quarter")),
    ]


    # ---- 주요 지수 투자의견 요약 · 🏦 채권 탭 ----
    iop = res.get("indexOpinion") or {}
    mg = res.get("macroRegime") or {}
    bd = res.get("bonds") or {}
    checks += [
        ("주요 지수 투자의견 요약 박스", bool(iop.get("head")) and bool(iop.get("verdict"))),
        ("지수 의견 배지(종합 + 지역별)", (iop.get("badges") or 0) >= 4),
        ("지수 의견 국내·미국·아시아 3줄", (iop.get("regions") or 0) == 3 and bool(iop.get("kr"))
            and bool(iop.get("us")) and bool(iop.get("world"))),
        ("지수 의견 근거 칩(MA200·신호 분포)", (iop.get("chips") or 0) >= 4 and bool(iop.get("ma200"))),
        ("지수 의견 지역별 실행 문장", (iop.get("act") or 0) >= 3),
        ("지수 의견 undefined/NaN 없음", not iop.get("bad")),
        ("지역 필터 칩보다 위에 지수 의견", INDEX_HTML.find('id="indexOpinion"') >= 0
            and INDEX_HTML.find('id="indexOpinion"') < INDEX_HTML.find('id="indexRegions"')),
        ("🌐 매크로 국면 카드 자리", INDEX_HTML.find('id="macroRegime"') >= 0),
        ("매크로 6개 변수 타일", (mg.get("tiles") or 0) == 6 and (mg.get("names") or 0) == 6),
        ("🌐 매크로 카드에 연준 기준금리·2년물 괴리(선반영) 한 줄", bool(mg.get("fed"))),
        ("매크로 점수 게이지·구간 눈금", bool(mg.get("gauge"))),
        ("매크로 판정·점수 표시", bool(mg.get("regime")) and bool(mg.get("score"))),
        ("매크로 변수별 기여도", (mg.get("contrib") or 0) >= 4),
        ("매크로 계산 기준·출처 접힘", bool(mg.get("basis"))),
        ("매크로 undefined/NaN 없음", not mg.get("bad")),
        ("🏦 채권 탭 버튼·패널", 'data-tab="bonds"' in INDEX_HTML and 'id="panel-bonds"' in INDEX_HTML
            and 'id="bondsBody"' in INDEX_HTML),
        ("채권 탭 전환·렌더", bd.get("hash") == "bonds" and bool(bd.get("opinion"))),
        ("채권 투자의견 3줄(듀레이션·환율·주식)", (bd.get("lines") or 0) == 3
            and bool(bd.get("lineDuration")) and bool(bd.get("lineFx")) and bool(bd.get("lineEquity"))),
        ("채권 투자의견 배지", bool(bd.get("stance"))),
        ("한·미 국채 금리 카드 4개 이상", (bd.get("rateCards") or 0) >= 4
            and bool(bd.get("kr10")) and bool(bd.get("us2")) and bool(bd.get("us10")) and bool(bd.get("us30"))),
        ("전일 대비 bp 표시", (bd.get("bp") or 0) >= 4),
        ("금리차 카드(10Y-2Y·한미차)", (bd.get("spreads") or 0) >= 2
            and bool(bd.get("spread102")) and bool(bd.get("krUs"))),
        ("미국 수익률 곡선 SVG(2·10·30년)", bool(bd.get("curve")) and bool(bd.get("curveTenors"))),
        ("💡 수익률 곡선 해석 박스(곡선 모양·주식시장 2줄 · 교과서 설명 없음)",
         bool((bd.get("curveInsight") or {}).get("card")) and (bd.get("curveInsight") or {}).get("lines") == 2
         and bool((bd.get("curveInsight") or {}).get("shape")) and bool((bd.get("curveInsight") or {}).get("textbookGone"))
         and bool((bd.get("curveInsight") or {}).get("stocks")) and bool((bd.get("curveInsight") or {}).get("slope"))),
        ("곡선 해석에 10Y−2Y·30Y−10Y·3개월물 한계 표기", bool((bd.get("curveInsight") or {}).get("tenors3"))
         and not (bd.get("curveInsight") or {}).get("bad")),
        ("채권 ETF 표·TLT", bool(bd.get("etfTable")) and (bd.get("etfRows") or 0) >= 5 and bool(bd.get("tlt"))),
        ("채권 ETF 클릭 연결(차트/보유)", (bd.get("linkCount") or 0) >= 5
            and bd.get("afterClick") in ("chart", "portfolio")),
        ("채권 탭 undefined/NaN 없음", not bd.get("bad")),
    ]

    # ---- 💱 환율 투자 · 🏦 채권 투자 (금·환율·채권 메뉴의 하위 탭 2개) ----
    _fxi = res.get("fx") or {}
    _bdi = res.get("bondinvest") or {}
    checks += [
        ("💱 환율 투자 탭 버튼·패널", 'data-tab="fx"' in INDEX_HTML and 'id="panel-fx"' in INDEX_HTML
            and 'id="fxBody"' in INDEX_HTML),
        ("환율 투자 탭 전환·렌더", _fxi.get("hash") == "fx" and (_fxi.get("bytes") or 0) > 3000),
        ("환율 투자의견 카드 2장(달러·엔)", (_fxi.get("cards") or 0) == 2 and (_fxi.get("sigs") or 0) >= 2
            and (_fxi.get("scores") or 0) == 2),
        ("환율 카드 근거 3줄·전략 3줄·채점 근거 접기", (_fxi.get("reasons") or 0) >= 6
            and (_fxi.get("plans") or 0) >= 6 and (_fxi.get("checks") or 0) == 2),
        ("환율 매크로 신호 3칸(DXY·한미 금리차·60일 레인지)", (_fxi.get("macro") or 0) == 3),
        ("환율 시세 KPI 5칸", (_fxi.get("kpis") or 0) >= 5),
        ("환율 3개월 추이 SVG·통화 전환 버튼 6개", bool(_fxi.get("chart")) and (_fxi.get("modeCount") or 0) == 6
            and bool(_fxi.get("afterMode")) and (_fxi.get("modeOn") or 0) == 1 and not _fxi.get("bad2")),
        ("환율 ETF 표 12종", bool(_fxi.get("etfTable")) and (_fxi.get("etfRows") or 0) >= 12),
        ("환테크 세금·비용 비교표", bool(_fxi.get("taxTable"))),
        ("환율 투자 undefined/NaN 없음", not _fxi.get("bad")),
        ("🏦 채권 투자 탭 버튼·패널", 'data-tab="bondinvest"' in INDEX_HTML and 'id="panel-bondinvest"' in INDEX_HTML
            and 'id="bondinvestBody"' in INDEX_HTML),
        ("채권 투자 탭 전환·렌더", _bdi.get("hash") == "bondinvest" and (_bdi.get("bytes") or 0) > 3000),
        ("채권 투자의견 카드 3장(미 장기·국고채·파킹)", (_bdi.get("cards") or 0) == 3
            and (_bdi.get("sigs") or 0) >= 3 and (_bdi.get("scores") or 0) == 3),
        ("채권 카드 근거 3줄·전략 5줄(헤지·듀레이션 포함)·채점 접기", (_bdi.get("reasons") or 0) >= 9
            and (_bdi.get("plans") or 0) >= 15 and (_bdi.get("checks") or 0) == 3),
        ("금리·스프레드 신호 3칸", (_bdi.get("macro") or 0) == 3),
        ("금리·채권 KPI 7칸", (_bdi.get("kpis") or 0) >= 7),
        ("채권 3개월 추이 SVG·보기 전환 버튼 3개", bool(_bdi.get("chart")) and (_bdi.get("modeCount") or 0) == 3
            and bool(_bdi.get("afterMode")) and (_bdi.get("modeOn") or 0) == 1 and not _bdi.get("bad2")),
        ("채권 ETF 표 15종", bool(_bdi.get("etfTable")) and (_bdi.get("etfRows") or 0) >= 15),
        ("채권 세금·비용 비교표", bool(_bdi.get("taxTable"))),
        ("채권 투자 undefined/NaN 없음", not _bdi.get("bad")),
        ("8개 대메뉴 · 추세·유동성 4탭 · 금·환율·채권 3탭",
         len(re.findall(r'<button class="tab[ "][^>]*data-group=', INDEX_HTML)) == 8
            and len(re.findall(r'<div class="subnav" data-group="trend"', INDEX_HTML)) == 1
            and len(re.findall(r'<div class="subnav" data-group="assets"', INDEX_HTML)) == 1
            and len(re.findall(r'data-group="trend"[^>]*role="tablist"|role="tablist"[^>]*data-group="trend"', INDEX_HTML)) >= 1
            and 'id="tab-macro"' not in INDEX_HTML and 'data-group="macro"' not in INDEX_HTML),
    ]

    # ---- 📊 국고채금리·물가·유가·시총 장기 시계열(채권 탭 카드) ----
    mc = res.get("macro") or {}
    ms = mc.get("series") or {}
    _mcounts = ms.get("counts") or [0, 0, 0, 0]
    _mdays = ms.get("dayCounts") or [0, 0, 0, 0]
    checks += [
        ("장기 시계열 카드(한·미 금리·물가·유가·시총)", bool(mc.get("card"))),
        ("일·주·월·연 4개 전환 버튼", (mc.get("segs") or 0) == 4 and bool(mc.get("defaultOn"))),
        ("지표 5계열 선(국고10Y·미30Y·물가·유가·시총) + 시총 영역", (mc.get("lines") or 0) == 5 and bool(mc.get("area"))),
        ("범례 5개 켜기/끄기 버튼", (mc.get("legend") or 0) == 5),
        ("왼쪽 % 축 + 오른쪽 시총·유가 두 축", bool(mc.get("axisPct")) and bool(mc.get("axisRight"))),
        ("KPI 카드 5개(국고10Y·미30Y·물가·유가·시총)", (mc.get("kpis") or 0) == 5),
        ("상세 표 7열(기간·국고10Y·미30Y·물가·실질금리·유가·시총)", (mc.get("cols") or 0) == 7 and bool(mc.get("real"))),
        ("상세 표 36개월 기본", (mc.get("rows") or 0) >= 12),
        ("크로스헤어 툴팁 자리", bool(mc.get("tip"))),
        ("물가는 월 1회·일·주는 직전값 안내", bool(mc.get("cpiNote"))),
        ("수집 출처(ECOS·FRED·CL=F) 표기", bool(mc.get("sources"))),
        ("시계열 월별 2002~2026 · 5계열 290개월 이상", ms.get("months", 0) >= 290
            and min(_mcounts) >= 280 and str(ms.get("first")) [:4] == "2002"),
        ("시계열 일별 5계열(미국 30년 포함) 700일 이상", (ms.get("days") or 0) >= 700 and min(_mdays) >= 650),
        ("장기 시계열 undefined/NaN 없음", not mc.get("bad")),
        ("💡 4대 거시 변수 해석 박스(실질금리·유가·시총 동행 3줄)",
         bool((mc.get("insight") or {}).get("card")) and (mc.get("insight") or {}).get("lines") == 3
         and bool((mc.get("insight") or {}).get("real")) and bool((mc.get("insight") or {}).get("oil"))
         and bool((mc.get("insight") or {}).get("mcap"))),
        ("4대 거시 해석이 일·주·월·연마다 다시 계산됨",
         len([x for x in (((mc.get("insight") or {}).get("switch") or {}).get("lens") or []) if x > 100]) == 4
         and ((mc.get("insight") or {}).get("switch") or {}).get("distinct", 0) >= 4),
        ("4대 거시 해석 undefined/NaN 없음", not (mc.get("insight") or {}).get("bad")),
    ]

    # ---- 📉 미국 장단기 금리차 vs S&P 500·코스피 (채권 탭 두 번째 시계열 카드) ----
    usr = res.get("usspread") or {}
    uss = usr.get("series") or {}
    _ucounts = uss.get("counts") or [0, 0, 0]
    _udays = uss.get("dayCounts") or [0, 0, 0]
    _usw = usr.get("switch") or {}
    checks += [
        ("금리차 vs 주가 카드(미국 10Y−2Y · S&P 500 · 코스피)", bool(usr.get("card"))),
        ("금리차 카드 일·주·월·연 4개 전환 버튼(기본 월)", (usr.get("segs") or 0) == 4 and bool(usr.get("defaultOn"))
         and (usr.get("segLabels") or []) == ["daily", "weekly", "monthly", "yearly"]),
        ("금리차 카드 지수 표시 전환(기준=100 / 실제 지수)",
         (usr.get("modes") or 0) == 2 and bool(usr.get("modeOn")) and bool(usr.get("actualOn"))
         and bool(usr.get("baseBack")) and not usr.get("actualBad")),
        ("0.00%p 점선 기준선 + 역전 구간 붉은 띠", bool(usr.get("zero")) and (usr.get("bands") or 0) >= 3),
        ("역전 구간 '역전' 라벨", bool(usr.get("bandLab"))),
        ("왼쪽 %p 축 + 오른쪽 지수 축", (usr.get("axisL") or 0) >= 4 and (usr.get("axisR") or 0) >= 4),
        ("계열 3개 선 · 범례 3개 · 범례 토글(3→2→3)", (usr.get("lines") or 0) == 3 and (usr.get("legend") or 0) == 3
         and usr.get("offLines") == 2 and usr.get("onLines") == 3),
        ("KPI 3개(금리차 상태 배지 · S&P 500 · 코스피)", (usr.get("kpis") or 0) == 3 and (usr.get("badges") or 0) >= 1),
        ("상세 표 5열(기간·금리차·상태·S&P 500·코스피)", (usr.get("cols") or 0) == 5 and bool(usr.get("status"))),
        ("크로스헤어 툴팁 자리", bool(usr.get("tip"))),
        ("역전·역전 해소 해설 1줄", bool(usr.get("read"))),
        ("수집 출처(FRED T10Y2Y · Yahoo ^GSPC·^KS11) 표기", bool(usr.get("sources"))),
        ("단위 전환 일·주·월·연 모두 표·선 유지", all((_usw.get(k) or {}).get("on") and (int((_usw.get(k) or {}).get("rows") or 0) >= 5)
            and (int((_usw.get(k) or {}).get("lines") or 0) == 3) and not (_usw.get(k) or {}).get("bad")
            for k in ("daily", "weekly", "monthly", "yearly"))),
        ("금리차 월별 2000~2026 · 3계열 300개월 이상", (uss.get("months") or 0) >= 300 and min(_ucounts) >= 290
         and str(uss.get("first"))[:4] == "2000"),
        ("금리차 일별 3계열 1,100일 이상(최근 5년)", (uss.get("days") or 0) >= 1100 and min(_udays) >= 1100),
        ("금리차 값이 실제 역전 구간 포함", (uss.get("neg") or 0) >= 6
         and (uss.get("inverted") or 0) >= 6 and (uss.get("minV") or 0) < -0.5 and (uss.get("maxV") or 0) > 1.5),
        ("금리차 카드 undefined/NaN 없음", not usr.get("bad")),
        ("💡 금리차 vs 주가 해석 박스(위치·원인·주가 3줄)",
         bool((usr.get("insight") or {}).get("card")) and (usr.get("insight") or {}).get("lines") == 3
         and bool((usr.get("insight") or {}).get("place")) and bool((usr.get("insight") or {}).get("cause"))
         and bool((usr.get("insight") or {}).get("stocks"))),
        ("금리차 해석이 단위마다 다시 계산됨(일·주·월·연)",
         len(set(((usr.get("switch") or {}).get(k) or {}).get("insight") or ""
                 for k in ("daily", "weekly", "monthly", "yearly"))) == 4),
        ("금리차 해석 undefined/NaN 없음", not (usr.get("insight") or {}).get("bad")),
    ]

    # ---- 🇺🇸 미국 기준금리 사이클 vs 3대 주가지수 (채권 탭 세 번째 시계열 카드) ----
    fdr = res.get("fed") or {}
    fdd = fdr.get("data") or {}
    _fcounts = fdd.get("counts") or [0, 0, 0, 0, 0, 0]
    _fsw = fdr.get("switch") or {}
    _f0 = json.loads(DATA).get("us_rate_series") or {}
    _fc = _f0.get("cycle") or {}
    checks += [
        ("기준금리 vs 3대 지수 카드(S&P 500·나스닥·다우)", bool(fdr.get("card"))),
        ("기준금리 카드 기간 4종(전체·20년·10년·5년, 기본 전체)", (fdr.get("spans") or 0) == 4
         and bool(fdr.get("defaultOn"))),
        ("기준금리 카드 지수 표시 전환(시작=100 / 실제 지수)", (fdr.get("modes") or 0) == 2
         and bool(fdr.get("actualOn")) and bool(fdr.get("baseBack")) and not fdr.get("actualBad")),
        ("기준금리 계단선 + 목표범위(상·하단) 띠", bool(fdr.get("step")) and (fdr.get("band") or 0) >= 100),
        ("왼쪽 기준금리(%) 축 + 오른쪽 지수 축", (fdr.get("axisL") or 0) >= 4 and (fdr.get("axisR") or 0) >= 4),
        ("계열 4개 선 · 범례 4개 · 범례 토글(4→3→4)", (fdr.get("lines") or 0) == 4 and (fdr.get("legend") or 0) == 4
         and fdr.get("offLines") == 3 and fdr.get("backLines") == 4 and (fdr.get("offLegend") or 0) == 1),
        ("KPI 3개(기준금리·2년물·시장 선반영)", (fdr.get("kpis") or 0) == 3),
        ("현재 기준금리 · 2년물 · 괴리(선반영)를 한 줄로", bool(fdr.get("line")) and (fdr.get("gapBadge") or 0) >= 1),
        ("상세 표 8열(월·기준금리·2년물·괴리·선반영·3지수)", (fdr.get("cols") or 0) == 8 and (fdr.get("rows") or 0) >= 12),
        ("크로스헤어 툴팁 자리", bool(fdr.get("tip"))),
        ("기간 전환(20년·10년·5년·전체) 모두 선·표 유지", all((_fsw.get(k) or {}).get("on")
            and int((_fsw.get(k) or {}).get("rows") or 0) >= 5 and int((_fsw.get(k) or {}).get("lines") or 0) == 4
            and not (_fsw.get(k) or {}).get("bad") for k in ("20", "10", "5", "all"))),
        ("기준금리 월별 1992~ · 6계열 400개월 이상", (fdd.get("months") or 0) >= 400 and min(_fcounts) >= 400
         and str(fdd.get("first"))[:4] == "1992"),
        ("사이클 판정(기준금리 " + str(_fc.get("label")) + " · 6개월 " + str(_fc.get("chg6m_bp")) +
         "bp · 2년 괴리 " + str(_fc.get("gap_pctp")) + "%p " + str(_fc.get("gap_label")) + ")",
         bool(_fc.get("label")) and _fc.get("cycle") in ("hike", "cut", "hold")
         and _fc.get("gap_state") in ("above", "below", "bal") and _fc.get("us2") is not None),
        ("기준금리 카드 undefined/NaN 없음", not fdr.get("bad")),
        ("💡 기준금리 해석 박스(금리 사이클·선반영·주가 3줄)",
         bool((fdr.get("insight") or {}).get("card")) and (fdr.get("insight") or {}).get("lines") == 3
         and bool((fdr.get("insight") or {}).get("cycle")) and bool((fdr.get("insight") or {}).get("gap"))
         and bool((fdr.get("insight") or {}).get("stocks"))),
        ("기준금리 해석 undefined/NaN 없음", not (fdr.get("insight") or {}).get("bad")),
    ]

    # ---- 📊 업종별·테마별 등락 히트맵(트리맵) ----
    hs = res.get("sectors") or {}
    _d0 = json.loads(DATA)
    _sec = _d0.get("sectors_kr") or {}
    _thm = _d0.get("themes_kr") or {}
    checks += [
        ("업종·테마 히트맵 섹션(📊 업종별·테마별 등락 현황)", bool(hs.get("head"))),
        ("히트맵 타일 40개 이상", (hs.get("tiles") or 0) >= 40),
        ("타일에 상승(빨강)·하락(파랑) 색 단계", (hs.get("upTiles") or 0) > 0 and (hs.get("downTiles") or 0) > 0),
        ("등락률 9단계 색 매핑", hs.get("cls") == ["hm-up4", "hm-up3", "hm-up2", "hm-up1",
                                             "hm-flat", "hm-down1", "hm-down2", "hm-down3", "hm-down4"]),
        ("타일 안 이름·등락률·시총 비중", bool(hs.get("names")) and bool(hs.get("weight"))),
        ("타일 누르면 상세(주도주·상승/하락 종목수)", bool(hs.get("detail")) and bool(hs.get("detailLeader"))),
        ("범례 9단계", (hs.get("legend") or 0) >= 9),
        ("트리맵 넓이 = 시총 비중(12칸 오차 1% 이내)", hs.get("sqTiles") == 12
            and hs.get("sqErrPct", 99) <= 1.0 and hs.get("sqArea", 0) == 1000 * 420),
        ("트리맵 타일 겹침·화면 넘침 없음", hs.get("sqOverlap") == 0 and hs.get("sqOut") == 0),
        ("테마별 전환 시 타일·상세 유지", (hs.get("themesTiles") or 0) >= 40
            and bool(hs.get("themesHead")) and bool(hs.get("themesOn"))),
        ("업종·테마 타일 undefined/NaN 없음", not hs.get("bad") and not hs.get("themesBad")),
        ("업종 79개·테마 260개 이상 수집", (_sec.get("count") or 0) >= 70 and (_thm.get("count") or 0) >= 200),
        ("업종 타일에 시총 비중·주도주 값", all((it.get("weight_pct") is not None and it.get("leader"))
                                          for it in (_sec.get("items") or [])[:10])),
        ("숨은 탭(폭 0)에서 먼저 그려도 타일을 그리지 않고 보류",
         bool((hs.get("reflow") or {}).get("skipHidden"))),
        ("폭이 생기면 그 폭으로 다시 그려 타일이 상자 안에 들어감(모바일 390px)",
         (hs.get("reflow") or {}).get("tiles", 0) >= 8 and (hs.get("reflow") or {}).get("outside") == 0
         and (hs.get("reflow") or {}).get("insideTiles") == (hs.get("reflow") or {}).get("tiles")
         and bool((hs.get("reflow") or {}).get("mobileLimit"))),
    ]

    # ---- 🌡️ 큐브(타일) 클릭 → 소속 기업 리스트·등락률 ----
    ss = res.get("sectorStocks") or {}
    _ssitems = [it for it in ((_sec.get("items") or []) + (_thm.get("items") or []))
                if (it.get("stocks") or [])]
    _ssrows = sum(len(it.get("stocks") or []) for it in _ssitems)
    checks += [
        ("큐브 클릭 → 소속 종목 리스트(종목명·현재가·등락률)",
         (ss.get("rows") or 0) >= 20 and bool(ss.get("hasList")) and bool(ss.get("title"))
         and bool(ss.get("samsung")) and (ss.get("prices") or 0) >= 20 and (ss.get("pct") or 0) >= 20),
        ("소속 종목 등락률 빨강/파랑 구분", (ss.get("up") or 0) > 0 and (ss.get("down") or 0) > 0),
        ("소속 종목 정렬 전환(시총순 → 등락률순)·등락률 내림차순",
         (ss.get("sortBtns") or 0) == 2 and bool(ss.get("firstCap")) and ss.get("firstCap") != ss.get("firstChg")
         and bool(ss.get("chgDesc"))),
        ("소속 종목 전체 보기(펼침·스크롤·종목 수 증가)",
         bool(ss.get("moreBtn")) and (ss.get("rowsAll") or 0) > (ss.get("rows") or 0) and bool(ss.get("listScroll"))),
        ("소속 종목 클릭 → 차트 분석 탭(플랫폼 종목)·네이버 링크(미수록)",
         ss.get("afterClick") == "chart" and ss.get("target") == "005930" and (ss.get("naverLinks") or 0) > 0),
        ("소속 종목 리스트 undefined/NaN 없음", not ss.get("bad")),
        ("소속 종목 데이터 130묶음·6,000행 이상", len(_ssitems) >= 130 and _ssrows >= 6000),
        ("소속 종목 데이터에 현재가·등락률·시총 값", all(
            (r.get("price") is not None and r.get("chg") is not None and r.get("cap") is not None)
            for it in _ssitems[:3] for r in (it.get("stocks") or [])[:10])),
    ]

    # ---- 🔗 헤더 공유 버튼 ----
    sh = res.get("share") or {}
    checks += [
        ("헤더 공유 버튼·메뉴·토스트 마크업", 'id="shareBtn"' in INDEX_HTML and 'id="shareMenu"' in INDEX_HTML
            and 'id="toast"' in INDEX_HTML and 'aria-label="공유"' in INDEX_HTML),
        ("공유 메뉴 4가지(기기·복사·페이스북·X)",
         all(('data-share="%s"' % k) in INDEX_HTML for k in ("device", "copy", "facebook", "x"))),
        ("공유 버튼 클릭 → 메뉴 열림/닫힘", bool(sh.get("bound")) and bool(sh.get("opened"))
            and bool(sh.get("closed"))),
        ("기기 공유(navigator.share)·클립보드·SNS 주소 코드", "navigator.share" in open(f"{ROOT}/app.js", encoding="utf-8").read()
            and "clipboard" in open(f"{ROOT}/app.js", encoding="utf-8").read()
            and "facebook.com/sharer/sharer.php" in open(f"{ROOT}/app.js", encoding="utf-8").read()
            and "twitter.com/intent/tweet" in open(f"{ROOT}/app.js", encoding="utf-8").read()),
        ("공유 링크에 개인 기록(localStorage) 미포함 안내", "localStorage 에만" in open(f"{ROOT}/app.js", encoding="utf-8").read()),
    ]

    # ---- ⚡ 실시간(KIS) 연결 ----
    rtl = res.get("realtime") or {}
    _app_js = open(f"{ROOT}/app.js", encoding="utf-8").read()

    def _num_in(text, value, digits=2):
        plain = f"{value:.{digits}f}"
        grouped = f"{value:,.{digits}f}"
        return plain in text or grouped in text

    checks += [
        ("헤더 실시간 버튼·모달 마크업", 'id="rtBtn"' in INDEX_HTML and 'id="rtModal"' in INDEX_HTML
            and 'id="rtUrl"' in INDEX_HTML and 'id="rtTest"' in INDEX_HTML and 'id="rtOff"' in INDEX_HTML
            and '연결 테스트 및 저장' in INDEX_HTML and '20초마다' in INDEX_HTML),
        ("실시간 버튼 클릭 → 모달 열림/닫힘", bool(rtl.get("bound")) and bool(rtl.get("opened"))
            and bool(rtl.get("closed"))),
        ("실시간 스냅샷 → 지수 카드 현재가·등락·실시간 배지",
         _num_in(rtl.get("grid", ""), 4100.55, 2) and ("+0.30%" in rtl.get("grid", "") or "+0.3%" in rtl.get("grid", ""))
         and "rt-tag" in rtl.get("grid", "")),
        ("실시간 스냅샷 → 오늘의 종목 후보 현재가·배지",
         _num_in(rtl.get("picks", ""), 239500, 0) and "rt-tag" in rtl.get("picks", "")),
        ("실시간 스냅샷 → 보유종목 현재가에 실시간 적용(주입한 종목코드 반영)",
         "018260" in (rtl.get("codes") or [])),
        ("실시간 스냅샷 → 추세전환 실시간 수급 카드(외국인·프로그램 차익/비차익)",
         "실시간 지수·수급" in rtl.get("live", "")
         and ("-9,888억" in rtl.get("live", "") or "-9888억" in rtl.get("live", ""))
         and "차익" in rtl.get("live", "") and "비차익" in rtl.get("live", "")),
        ("연결 해제 → 수집 데이터 원복(실시간 배지·값 제거)",
         bool(rtl.get("offState")) and "rt-tag" not in rtl.get("restored", "")
         and not _num_in(rtl.get("restored", ""), 4100.55, 2)),
        ("실시간 폴링·저장 키 구현", "si-rt-url" in _app_js and "RT_POLL_OPEN = 20000" in _app_js
            and "/api/realtime/snapshot" in _app_js and "/health" in _app_js
            and "localStorage.setItem(RT_LS" in _app_js),
        ("실시간 종목코드 30개 제한·수집 데이터 fallback", "slice(0, 30)" in _app_js
            and "rtFormSafe" in _app_js and "rtStopTimer" in _app_js),
    ]

    for label, html in (("기업분석 리포트", by_name), ("기업분석 미수록", by_biz)):
        if re.search(r"\bundefined\b", html) or re.search(r"\bNaN\b", html):
            ok = False
            print(f"  !! {label} HTML에 undefined/NaN")
            break
    # ---- 🎨 숫자 색 통일(플러스=빨강 / 마이너스=파랑) + 모바일 표 정리 ----
    def _hex_hue(hx):
        hx = hx.strip().lstrip('#')
        if len(hx) == 3:
            hx = ''.join(c * 2 for c in hx)
        if len(hx) != 6:
            return None
        try:
            r, g, b = (int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        except ValueError:
            return None
        mx, mn = max(r, g, b), min(r, g, b)
        d = mx - mn
        if d == 0:
            return 0.0
        if mx == r:
            h = ((g - b) / d) % 6
        elif mx == g:
            h = (b - r) / d + 2
        else:
            h = (r - g) / d + 4
        return h * 60

    def _theme_vars(block_text):
        return dict(re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+);", block_text))

    _css = open(f"{ROOT}/styles.css", encoding="utf-8").read()
    _dark = _theme_vars(_css.split("html[data-theme=\"light\"]")[0])
    _light = _theme_vars(_css.split("html[data-theme=\"light\"]")[1].split("}")[0])
    _app = open(f"{ROOT}/app.js", encoding="utf-8").read()
    color_checks = []
    for theme_name, vars_ in (("다크", _dark), ("라이트", _light)):
        up_h, down_h = _hex_hue(vars_.get("up", "")), _hex_hue(vars_.get("down", ""))
        color_checks.append((f"{theme_name} 플러스 색 = 빨강 계열(--up {vars_.get('up')})",
                             up_h is not None and (up_h <= 20 or up_h >= 335)))
        color_checks.append((f"{theme_name} 마이너스 색 = 파랑 계열(--down {vars_.get('down')})",
                             down_h is not None and 200 <= down_h <= 260))
    color_checks += [
        ("매수·매도 토큰이 플러스·마이너스 색을 그대로 씀", bool(re.search(r"--buy:\s*var\(--up\)", _css))
            and bool(re.search(r"--sell:\s*var\(--down\)", _css))),
        ("상승 .up / 하락 .down 클래스 매핑", ".up { color: var(--up); }" in _css
            and ".down { color: var(--down); }" in _css),
        ("신호 배지 매수=빨강·매도=파랑", ".badge.sig-5 { color: #fff; background: var(--up)" in _css
            and ".badge.sig-1 { color: #fff; background: var(--down)" in _css),
        ("투자의견 분포 막대 매수=빨강·매도=파랑", ".cons-seg.sc-sb { background: var(--up); }" in _css
            and ".cons-seg.sc-ss { background: var(--down); }" in _css),
        ("MACD 히스토그램이 빨강·파랑", "rgba(240,68,82,.55)" in _app and "rgba(59,130,246,.55)" in _app),
        ("옛 초록(#2ebd85·#0a8f63) 색 토큰 잔존 없음", "2ebd85" not in (vars_.get("down") or "")
            and "0a8f63" not in (vars_.get("down") or "")
            and "2ebd85" not in _css and "0a8f63" not in _css),
        ("일봉 캔들이 --up/--down 사용", "upColor: cssVar('--up')" in _app and "downColor: cssVar('--down')" in _app),
        # ---- 모바일 표 정리 ----
        ("모바일 카드 CSS(≤768px · .m-cards)", "@media (max-width: 768px)" in _css and "table.m-cards" in _css),
        ("표 가로 스크롤 보장(.table-wrap overflow-x)", "overflow-x: auto" in _css.split(".table-wrap {")[1].split("}")[0]),
        ("표 스크롤 안내 문구 CSS", ".table-scroll-hint" in _css),
        ("버튼·배지 1줄 정렬 CSS", ".badge, .chip, .mini-btn, .tri, .tab" in _css and "white-space: nowrap" in _css),
        ("표 머리글 → data-label 이동 코드", "data-label" in _app and "m-cards" in _app),
        ("표 넘침 감시(MutationObserver)", "MutationObserver" in _app and "decorateTables" in _app),
        # ---- 2026-12-16 보유종목 모바일 컴팩트 줄 + 오늘 종가 매수 후보 ----
        ("보유종목 모바일 줄 목록(.pf-mlist) · PC 표는 ≤768px 숨김",
         ".pf-hold-wrap { display: none !important; }" in _css and ".pf-mlist { display: block; }" in _css
         and 'class="pf-mlist"' in _app),
        ("보유종목 상세보기 토글(한 번에 한 종목) · 상태 유지",
         "data-pftoggle" in _app and "STATE.pfOpen" in _app and "pf-mdetail" in _app),
        ("보유종목 상세 펼침 칸 - 평균가·수량·평가금액·오늘 등락률·관리 버튼",
         "<span>평균가</span>" in _app and "<span>평가금액</span>" in _app
         and 'class="pf-mdact"' in _app),
        ("오늘 종가 매수 후보 카드(D·E·K·L팀 · TOP 5)",
         "오늘 종가 매수 후보" in _app and "DEC_CLOSE_TEAMS" in _app and 'class="card dcp"' in _app),
        ("모의투자 하이브리드 체결 문구(매도 장중 · 매수 확정 종가)",
         "장중 실시간 즉시 체결" in _app and "동시호가 직전" in _app),
    ]
    # ---- 수급 탭: 주체별 현물·선물 조합 해석 ----
    a = res.get("soa") or {}
    checks += [
        ("수급 주체별 조합 섹션", bool(a.get("section"))),
        ("주체 카드 3개(외국인·기관·개인)", a.get("cards") == 3 and a.get("chips") == 6),
        ("주체별 긍정/부정/중립 배지", (a.get("badges") or 0) >= 3),
        ("오늘의 조합 요약", bool(a.get("mix"))),
        ("매도 효과 가이드 표(4열·3주체)", bool(a.get("guide")) and a.get("guideCols") == 4
            and a.get("guideRows") == 3 and a.get("guideActors") == 3),
        ("현물 매수 + 선물 매도 = 건강한 매수 장세", bool(a.get("caseHedge"))),
        ("현물·선물 동반 매도 = 가장 경계할 약세", bool(a.get("caseWeak"))),
        ("개인 홀로 매수 = 고점 부담", bool(a.get("caseRetailTrap"))),
        ("기관 현물·선물 동반 매도 = 자금 이탈", bool(a.get("caseInstSell"))),
        ("약세 조합에서 시장 판정도 매도 우위", bool(a.get("caseMixSell"))),
        ("데이터 원복 후 원래 판정", bool(a.get("restored"))),
        ("주체별 분석 undefined/NaN 없음", not a.get("bad")),
    ]
    # ---- 수급 탭: 프로그램 매매(차익·비차익) 수급의 질 ----
    pg = res.get("prog") or {}
    checks += [
        ("수급 프로그램 수급의 질 판정", bool(pg.get("section")) and bool(pg.get("verdict"))),
        ("프로그램 카드 넓게 배치(prog-grid)", bool(pg.get("wide"))),
        ("차익/비차익 교과서 가이드 제거(설명 다이어트)", bool(pg.get("guideGone"))),
        ("오늘 데이터 = 실수요 유입 우위", bool(pg.get("today"))),
        ("비차익 순매도 = 패시브·바스켓 이탈", bool(pg.get("casePassive"))),
        ("차익 순매수 위주 = 되돌림 유의", bool(pg.get("caseBasis"))),
        ("차익 매도 흡수 = 실수요 유입 우위", bool(pg.get("caseDemand"))),
        ("차익·비차익 모두 소폭 = 중립", bool(pg.get("caseNeutral"))),
        ("프로그램 데이터 원복", bool(pg.get("restored"))),
        ("프로그램 판정 undefined/NaN 없음", not pg.get("bad")),
    ]
    print("\n== 콘텐츠 확인 ==")
    k = res.get("krr") or {}
    checks += [
        ("유동성 탭에 비중 카드 자리(#krrHost)", bool(k.get("inBody"))),
        ("비중 카드 제목", bool(k.get("head"))),
        ("주기 버튼 5개(일·주·월·분기·연)", k.get("segs") == 5 and k.get("segLabels") == 5),
        ("이중 라인 SVG 차트", bool(k.get("chart")) and (k.get("points") or 0) > 100),
        ("최신 점·크로스헤어 히트영역", (k.get("dots") or 0) >= 2 and bool(k.get("hit"))),
        ("KPI 2개(예탁금·신용)", k.get("kpis") == 2 and k.get("kpiVals") == 2),
        ("요약 통계(최고·최저) 2줄", k.get("legend") == 2),
        ("표 열 6개(기준일·예탁금·신용·시총·예탁금/시총·신용/시총)", k.get("tableCols") == 6),
        ("일 단위 표(최근 40행)", k.get("rowsDaily") == 40),
        ("연 단위 전환", k.get("yearlyOn") and 20 <= (k.get("rowsYearly") or 0) <= 30 and bool(k.get("yearlyLabel"))),
        ("월 단위 전환", k.get("rowsMonthly") == 40 and bool(k.get("monthlyLabel"))),
        ("분기·주 단위 전환", (k.get("rowsQuarterly") or 0) > 0 and (k.get("rowsWeekly") or 0) == 40),
        ("일 단위 복귀", k.get("rowsBackDaily") == 40),
        ("집계 기준(기간 말) 안내", bool(k.get("windowNote"))),
        ("시총 분모(보통주 합계) 안내", bool(k.get("basisFold"))),
        ("비중 카드 undefined/NaN 없음", not k.get("bad")),
        ("💡 시총 대비 비중 해석 박스(대기 자금·신용 과열·수급 탄력 3줄)",
         bool((k.get("insight") or {}).get("card")) and (k.get("insight") or {}).get("lines") == 3
         and bool((k.get("insight") or {}).get("title")) and bool((k.get("insight") or {}).get("indices"))),
        ("해석 문구가 주기(일·월·연)마다 그 주기 데이터로 바뀜",
         3 == len(set((k.get("insight") or {}).get("switch", {}).get(x) for x in ("daily", "yearly", "monthly")))
         and ((k.get("insight") or {}).get("switch") or {}).get("changed") is not False
         and all(((k.get("insight") or {}).get("switch") or {}).get(x) or 0 > 100 for x in ("daily", "yearly"))),
        ("해석 박스 undefined/NaN 없음", not (k.get("insight") or {}).get("bad")),
    ]
    checks += color_checks

    # ---- ⚡ 추세전환감지 ----
    _rv = res.get("reversal") or {}
    _tx = res.get("trx") or {}
    _tx_ai = _tx.get("afterInv") or {}
    _tx_am = _tx.get("afterMk") or {}
    # 외국인 누적 순매수 추이 기간 전환 기대값 — foreign_trend(200일) + series 우선 병합, 선택 기간 첫날부터 누적
    _sup = _d0.get("supply") or {}
    _tf_by = {}
    for _r in (_sup.get("foreign_trend") or []):
        _d = str(_r.get("date") or "").replace("-", "")
        if _d:
            _tf_by.setdefault(_d, {})["spot"] = _r.get("kospi_foreign")
    _tfs = ((_d0.get("trend_reversal") or {}).get("supply") or {}).get("series") or {}
    for _r in (_tfs.get("rows") or []):
        _d = str(_r.get("date") or "").replace("-", "")
        _row = _tf_by.setdefault(_d, {})
        for _k in ("spot", "futures", "call", "put"):
            if isinstance(_r.get(_k), (int, float)):
                _row[_k] = _r[_k]
    _tf_dates = sorted(_tf_by)
    _tf_exp = {}
    for _p in (5, 14, 20, 60, 200):
        _w = _tf_dates[-_p:]
        _sv = [_tf_by[_d].get("spot") for _d in _w if isinstance(_tf_by[_d].get("spot"), (int, float))]
        _tf_exp[_p] = (len(_w), round(sum(_sv), 1) if _sv else None)
    _tfp = res.get("trFlowPeriods") or {}
    _tf_ok = all((_tfp.get(str(_p)) or {}).get("n") == _tf_exp[_p][0]
                 and abs(((_tfp.get(str(_p)) or {}).get("cumSpot") or 0) - (_tf_exp[_p][1] or 0)) < 0.05
                 for _p in (5, 14, 20, 60, 200))
    checks += [
        ("② 외국인 누적 순매수 추이 기간별 계산(5·14·20·60·200일 — 200일 현물 누적까지 이어짐)",
         _tf_ok and all((_tfp.get(str(_p)) or {}).get("n") == _tf_exp[_p][0] for _p in (5, 14, 20, 60, 200))),
        ("⚡ 추세·유동성 데이터(trend_reversal) 존재", bool(_rv.get("has"))),
        # 🔬 장중 수급 현미경 (2026-12-20 개편) — 1·2·3단계 + '📖 자세히 보기'
        ("🔬 3단계 흐름 안내('1단계 수급 궤적 → 2단계 업종·종목 → 3단계 전환 경보')",
         bool(_tx.get("flowline"))),
        (f"🔬 1→2→3단계 카드 {_tx.get('steps')}개 · 아래 '📖 자세히 보기' 기본 접힘",
         _tx.get("steps") == 3 and bool(_tx.get("order")) and bool(_tx.get("fold"))
         and bool(_tx.get("foldClosed")) and bool(_tx.get("foldHolds"))),
        ("🔬 상단 종합 점수·'오늘의 행동' 카드 제거(오늘의 판단과 중복 제거)",
         bool(_tx.get("noAlert"))),
        (f"1단계 ⏱️ 주체별 장중 수급 흐름 — 주체 3칸 · 시장 칩 {_tx.get('s1Mk')}개 · 궤적 {_tx.get('s1Points')}포인트",
         bool(_tx.get("s1Title")) and (_tx.get("s1Cells") or 0) >= 3 and _tx.get("s1Mk") == 3),
        (f"1단계 궤적 차트/대체 안내 — 선 {_tx.get('s1Chart')} · 변곡 태그 {_tx.get('s1Turns')} · 폴백 {bool(_tx.get('s1Fallback'))}",
         ((_tx.get("s1Points") or 0) >= 2 and (_tx.get("s1Chart") or 0) == 3)
         or ((_tx.get("s1Points") or 0) == 0 and bool(_tx.get("s1Fallback")) and bool(_tx.get("s1Notice")))
         or ((_tx.get("s1Points") or 0) == 1 and not _tx.get("s1Chart"))),
        (f"2단계 🔬 주체별 집중 업종 & 종목 — 주체 탭 {_tx.get('s2Tabs')}개 · TOP3 목록 {_tx.get('s2Lists')}개 · 행 {_tx.get('s2TopRows')}개",
         bool(_tx.get("s2Title")) and _tx.get("s2Tabs") == 3 and _tx.get("s2Lists") == 4
         and 6 <= (_tx.get("s2TopRows") or 0) <= 12),
        (f"2단계 쌍끌이 vs 개인만 순매수 비교 {_tx.get('s2Pair')}칸 · 종목→차트 링크 {_tx.get('s2StockLinks')}개",
         _tx.get("s2Pair") == 2 and bool(_tx.get("s2PairTitles")) and (_tx.get("s2StockLinks") or 0) >= 1),
        (f"2단계 '기관' 탭 전환 → '{_tx_ai.get('title')}' · 선택 유지 {_tx_ai.get('on')}",
         bool(_tx.get("invTab")) and _tx_ai.get("on") == 1 and bool(_tx_ai.get("title"))
         and not _tx_ai.get("bad")),
        (f"3단계 🚨 리얼타임 추세전환 · 유동성 체력 — 핵심 지표 {_tx.get('s3Metrics')}칸 · 변곡 태그 {_tx.get('s3Sigs')}개",
         bool(_tx.get("s3Title")) and _tx.get("s3Metrics") == 6 and bool(_tx.get("s3Keys"))
         and _tx.get("s3Sigs") == 6 and bool(_tx.get("s3SigSum"))),
        (f"3단계 변곡 신호(강세/경계/이탈) · 1단계 시장 필터 '코스피' 전환 {_tx_am.get('on')}",
         bool(_tx.get("mkTab")) and (_tx_am.get("on") or 0) >= 1 and not _tx_am.get("bad")),
        ("① 해외 선행 4개 지표(선물 2·VIX·환율)", _rv.get("leadItems") == 4),
        ("② 수급 변곡 4행", _rv.get("supplyRows") == 4),
        ("③ 시장 체력 ADR 게이지", bool(_rv.get("adrBar"))),
        (f"④ 차트 레이더 하락 {_rv.get('warnTotal')}·상승 {_rv.get('catchTotal')}종목",
         (_rv.get("warnTotal") or 0) > 0 and (_rv.get("catchTotal") or 0) > 0),
        ("④ 하락/상승 전환 탭 2개·전환 동작", _rv.get("radarTabs") == 2 and bool(_rv.get("afterCatch"))),
        ("추세 전환 감지 가이드 5개(⑤ 뉴스·이슈 포함)", _rv.get("guideItems") == 5),
        ("①~⑤ 상세 카드(해외 선행·수급 조합·레이더·뉴스·업종) '📖 자세히 보기' 접기 안 보존",
         bool(_tx.get("fold")) and bool(_tx.get("foldHolds")) and _rv.get("leadItems") == 4
         and _rv.get("supplyRows") == 4 and (_rv.get("radarRows") or 0) > 0),
        ("② 외국인 4조합 카드 4칸 + '지금 여기' 1칸", (_rv.get("comboChips") or 0) == 4
         and bool(_rv.get("comboOn"))),
        ("② 프로그램 차익·비차익 분리", (_rv.get("progCells") or 0) == 2 and bool(_rv.get("progArb"))),
        ("② 옵션 포지션(콜·풋 순매수) 2칸 + 해석·출처", (_rv.get("optCells") or 0) == 2
         and bool(_rv.get("optRead")) and bool(_rv.get("optSrc"))),
        ("② 외국인 누적 순매수 추이 그래프 — SVG 2판·탭 2·범례 4·계열 4·선 4", 
         (_rv.get("flowSvg") or 0) == 2 and (_rv.get("flowPanes") or 0) == 2
         and (_rv.get("flowTabs") or 0) == 2 and (_rv.get("flowLegend") or 0) == 4
         and (_rv.get("flowSeries") or 0) == 4 and (_rv.get("flowPaths") or 0) == 4),
        ("② 외국인 누적 순매수 추이 기간 버튼 5개(5·14·20·60·200일, 기본 14일)",
         (_rv.get("flowPeriods") or 0) == 5 and (_rv.get("flowPeriodOn") or 0) == 1),
        ("①~⑤ 카드별 '방향' 한 줄 5개", (_rv.get("dirLines") or 0) == 5),
        (f"⑤ 뉴스·이슈 카드 — 점수 칸 {_rv.get('newsScore')} · 헤드라인 {_rv.get('newsRows')}건"
         f"(태그 {_rv.get('newsTags')}) · 비중 막대 {_rv.get('newsBar')} · 건수 표기 {_rv.get('newsCounts')}",
         bool(_rv.get("newsCard")) and (_rv.get("newsScore") or 0) == 1
         and 2 <= (_rv.get("newsRows") or 0) <= 3 and (_rv.get("newsTags") or 0) == (_rv.get("newsRows") or 0)
         and (_rv.get("newsBar") or 0) == 1 and bool(_rv.get("newsCounts"))),
        ("⑤ 뉴스·이슈 키워드 한계 1줄(상세 접기 안 카드)", bool(_tx.get("newsFoot"))),
        (f"⑤ 뉴스·이슈가 종합 14%로 반영 — 신호 {_rv.get('signalKeys')} · 가중치 합 {_rv.get('weightSum')}%"
         f" · 등급 '{_rv.get('newsLevel')}' {_rv.get('newsDataScore')}점",
         _rv.get("signalKeys") == 'leading,supply,breadth,radar,news'
         and _rv.get("weightSum") == 100 and _rv.get("newsWeight") == 14
         and _rv.get("newsLevel") in (0, 1, 2) and (_rv.get("newsDataScore") or 0) >= 0),
        ("VIX·ADR·슈퍼트렌드 쉬운 풀이 병기", bool(_rv.get("glossary"))),
        (f"레이더 종목 클릭 → 차트 탭('{_rv.get('rowTarget')}')", bool(_rv.get("chartOpened"))),
        (f"⑤ 추세전환 점수 추이 SVG(구간띠 {_rv.get('histBands')}·점 {_rv.get('histDots')}·히트 {_rv.get('histHits')})",
         bool(_rv.get("histSvg")) and _rv.get("histBands") == 3
         and (_rv.get("histHits") or 0) >= 15 and _rv.get("histDots") == _rv.get("histHits")),
        ("⑤ '어제 대비' 한 줄 요약 · 경보 바로 아래 배치",
         bool(_rv.get("histSum")) and bool(_rv.get("histCardFirst"))),
        ("첫 화면 간결성 — 종합 점수·'오늘의 행동' 없이 1·2·3단계 카드만",
         bool(_tx.get("noAlert")) and _tx.get("steps") == 3),
        ("✅ 행동 판정 5분기(안정 2차 본격 매집·보유 / 주의↑ 1차 선행 매집 / 주의↓ 1차 선행 익절·축소 / 주의= 관망 / 경고 2차 전면 방어·매도)",
         bool((_rv.get("actCases") or {}).get("ok"))),
        (f"✓ 점수 방향 0=나쁨·100=좋음 — 종합 '{_rv.get('grade')}' {_rv.get('score')}점 · 20일 등급과 일치",
         bool(_rv.get("scoreOk")) and bool(_rv.get("histScoresOk"))),
        (f"✓ ⑤ 그래프 구간 띠 위→아래 초록·노랑·빨강({_rv.get('bandsOrder')}) · Y축 눈금 {_rv.get('axisTicks')}개(0/33/67/100)",
         _rv.get("bandsOrder") == 'class="band lv2",class="band lv1",class="band lv0"'
         and (_rv.get("axisTicks") or 0) == 4),
        (f"✓ ⑤ 범례 새 구간(안정 67~100 · 경고 0~33) · 4단계 가이드 구간(상세 접기 안)",
         '안정 67~100' in (_rv.get("legend") or '') and '경고 0~33' in (_rv.get("legend") or '')
         and bool(_rv.get("phaseRanges"))),
        (f"✓ ⑧ 장중 타임라인 점수도 새 기준({_rv.get('intlN')}칸) · 마지막 '{_rv.get('intlLast')}'",
         bool(_rv.get("intlScoresOk")) and (_rv.get("intlN") or 0) >= 1),
        (f"⑤ 2단계 시점 배지 — 1차매집 {_rv.get('mkBuy1')}·2차매집 {_rv.get('mkBuy2')}·1차축소 {_rv.get('mkCut1')}·"
         f"2차매도 {_rv.get('mkSell2')} / 기대 {TR_MK['buy1']}/{TR_MK['buy2']}/{TR_MK['cut1']}/{TR_MK['sell2']} · "
         f"배지 글자 '{_rv.get('mkTexts')}' · 위/아래 지정 {_rv.get('mkSides')}개",
         _rv.get("mkBuy1") == TR_MK["buy1"] and _rv.get("mkBuy2") == TR_MK["buy2"]
         and _rv.get("mkCut1") == TR_MK["cut1"] and _rv.get("mkSell2") == TR_MK["sell2"]
         and _rv.get("mkAll") == TR_MK_ALL
         and _rv.get("mkBuy1Txt") == TR_MK["buy1"] and _rv.get("mkBuy2Txt") == TR_MK["buy2"]
         and _rv.get("mkCut1Txt") == TR_MK["cut1"] and _rv.get("mkSell2Txt") == TR_MK["sell2"]
         and (_rv.get("mkTexts") or "").count("1차매집") == TR_MK["buy1"]
         and (_rv.get("mkTexts") or "").count("2차매집") == TR_MK["buy2"]
         and (_rv.get("mkTexts") or "").count("1차축소") == TR_MK["cut1"]
         and (_rv.get("mkTexts") or "").count("2차매도") == TR_MK["sell2"]
         and (_rv.get("mkSides") or 0) == TR_MK_ALL),
        (f"⑤ 아래 4단계 가이드(칸 {_rv.get('phaseCells')} · 지금 {_rv.get('phaseOn')}) · 단계 키 {_rv.get('phaseKeys')}",
         _rv.get("phaseCells") == 4 and _rv.get("phaseOn") == 1 and bool(_rv.get("phaseNow"))
         and (_rv.get("phaseKeys") or "").count("data-phase") == 4
         and _rv.get("phaseKeys") == 'data-phase="buy1",data-phase="buy2",data-phase="cut1",data-phase="sell2"'
         and bool(_rv.get("phaseNote")) and bool(_rv.get("phaseBelowGraph"))
         and bool(_rv.get("phaseBeforeFold"))),
        ("⑤ 툴팁 2단계 시점 판정(1차 선행 매집 초입 / 2차 확인 매집 확정 / 1차 선행 익절·축소 / 2차 확인 매도·전면 방어 + 진입 첫날)",
         bool((_rv.get("tip") or {}).get("line")) and bool((_rv.get("tip") or {}).get("buy1"))
         and bool((_rv.get("tip") or {}).get("buy2")) and bool((_rv.get("tip") or {}).get("cut1"))
         and bool((_rv.get("tip") or {}).get("sell2")) and bool((_rv.get("tip") or {}).get("mark"))
         and bool((_rv.get("tip") or {}).get("hold")) and not (_rv.get("tip") or {}).get("bad")),
        (f"⑥ 업종 자금 이동 판정 '{_rv.get('sfMode')}' · Top3 두 줄(합 {_rv.get('sfRows')}) · 막대",
         bool(_rv.get("sfMode")) and _rv.get("sfRows") == 6 and (_rv.get("sfBar") or 0) == 1),
        (f"⑦ 보유종목 체크(빈 상태 안내) · 행동 가이드 {_rv.get('pfChecks')}줄",
         bool(_rv.get("pfCard")) and bool(_rv.get("pfEmpty")) and _rv.get("pfChecks") == 3),
        (f"⑦ 보유종목 등록 뒤 흐름표(보유 {(_rv.get('pfAfter') or {}).get('holdings')}종목 → "
         f"행 {(_rv.get('pfAfter') or {}).get('rows')} · 상태 {(_rv.get('pfAfter') or {}).get('states')})",
         (_rv.get("pfAfter") or {}).get("holdings", 0) > 0
         and (_rv.get("pfAfter") or {}).get("rows") == (_rv.get("pfAfter") or {}).get("holdings")
         and (_rv.get("pfAfter") or {}).get("d5") == (_rv.get("pfAfter") or {}).get("holdings")
         and len((_rv.get("pfAfter") or {}).get("states") or []) == (_rv.get("pfAfter") or {}).get("holdings")
         and not (_rv.get("pfAfter") or {}).get("bad")),
        ("추세전환감지 undefined/NaN 없음", not _rv.get("bad")),
        ("🔬 장중 수급 현미경 undefined/NaN 없음(탭·시장 필터 전환 뒤 포함)",
         not _tx.get("bad") and not _tx_ai.get("bad") and not _tx_am.get("bad")),
    ]

    # ---- 🎯 오늘의 종목 ----
    _dt = res.get("daytrading") or {}
    _ft = res.get("ftrend") or {}
    checks += [
        ("🎯 오늘의 종목 데이터(daytrading) 존재", bool(_dt.get("has"))),
        (f"① 난이도 신호등 카드('{_dt.get('envLabel')}' · 신호 {_dt.get('lamps')}칸 · 근거 {_dt.get('ev')}개)",
         bool(_dt.get("envCard")) and bool(_dt.get("envLabel")) and (_dt.get("lamps") or 0) == 1
         and (_dt.get("ev") or 0) >= 3),
        (f"① 권장 비중·손절폭·행동 지침 {_dt.get('checks')}줄",
         bool(_dt.get("guideSize")) and (_dt.get("checks") or 0) == 1),
        (f"② 후보 {_dt.get('rows')}개(데이터 {_dt.get('picks')}종목) · 유형 배지·기준선·사유",
         _dt.get("rows") == _dt.get("picks") and (_dt.get("rows") or 0) > 0
         and (_dt.get("badges") or 0) == (_dt.get("rows") or -1)
         and (_dt.get("plans") or 0) == (_dt.get("rows") or -1)
         and (_dt.get("why") or 0) == (_dt.get("rows") or -1)),
        (f"② 필터 칩 {_dt.get('filters')}개(전체+유형3) · 카드마다 차트 이동 연결",
         (_dt.get("filters") or 0) == 4 and (_dt.get("entryTargets") or 0) == (_dt.get("rows") or -1)),
        (f"② 유형 필터 '돌파 모멘텀' → {_dt.get('afterFilter')}건(기대 {_dt.get('filterWant')}) · 배지 일치·칩 켜짐",
         _dt.get("afterFilter") == _dt.get("filterWant") and _dt.get("afterFilterOn") == 1
         and (_dt.get("afterFilterBadges") or 0) == (_dt.get("afterFilter") or -1)),
        (f"② 필터 해제 → 전체 {_dt.get('backToAll')}건 복귀 · 후보 클릭 → 차트 탭('{_dt.get('rowTarget')}')",
         _dt.get("backToAll") == _dt.get("picks") and bool(_dt.get("chartOpened"))),
        (f"③ 시간대 전략 {_dt.get('sessions')}개({_dt.get('sessionNames')}) · 5대 철칙 {_dt.get('rules')}개({_dt.get('rulesNames')})",
         (_dt.get("sessions") or 0) == 3 and _dt.get("sessionNames") == 3
         and (_dt.get("rules") or 0) == 5 and _dt.get("rulesNames") == 5),
        ("오늘의 종목 undefined/NaN 없음", not _dt.get("bad")),
        # 📉 외국인 누적 순매수 추이(기간 5·20·60·120·200일 × 코스피·코스닥 × 지수 겹쳐 보기)
        (f"📉 외국인 추이 카드 · 기간 {_ft.get('periods')}칩 · 시장 {_ft.get('markets')} · 지수 {_ft.get('idxChips')} · 기본 20일",
         _ft.get("card") and _ft.get("periods") == 5 and _ft.get("markets") == 3
         and _ft.get("idxChips") == 2 and _ft.get("defaultOn")),
        (f"📉 20일 선 {_ft.get('lines')}개(누적 2겹+지수 2) · 점 {_ft.get('points20')}개 · 0선·면 {_ft.get('area')}겹·클립",
         _ft.get("svg") and _ft.get("lines") == 4 and _ft.get("points20") == 20
         and _ft.get("zero") and _ft.get("area") == 2 and _ft.get("clip")),
        (f"📉 요약(누적·코스피·코스닥·순매수일수)·해석 문장·범례 · undefined/NaN 없음",
         _ft.get("stats") and _ft.get("read") and _ft.get("legend") and _ft.get("clean")),
        (f"📉 200일 전환 → 점 {_ft.get('points200')}개 · 코스피만 선택 {_ft.get('kospiOnly')} · 코스닥 지수 끄기 {_ft.get('idxOff')}",
         _ft.get("has200") and _ft.get("points200") == 200 and _ft.get("kospiOnly")
         and _ft.get("idxOff") and _ft.get("clean2")),
        ("📉 기간·시장·지수 원복 → 20일 · 선 4개", bool(_ft.get("restored"))),
    ]

    print("\n== 콘텐츠 확인 ==")
    for name, passed in checks:
        print(f"  {'OK ' if passed else 'FAIL'} {name}")
        if not passed:
            ok = False

    print("\n== 상호작용 ==")
    inter = res.get("inter") or {}
    for k, v in inter.items():
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
    print("\n== 💡 관점별 핵심 해석(관점 프리셋) ==\n  "
          + json.dumps(res.get("chartShape") or {}, ensure_ascii=False))

    print("\n== 투자 우선순위 ==")
    for k, v in pri.items():
        if k == "default":
            v = {kk: vv for kk, vv in v.items() if kk != "top"}
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
    for line in (d0.get("all") or []):
        print("   " + line)
    for c in (d0.get("top") or []):
        print(f"  TOP{c.get('pos')}: {c.get('badge')} {c.get('name')} · {c.get('score')}점 · "
              f"{c.get('kind')} · {c.get('why')}")

    print("\n== ETF ==")
    for k, v in (res.get("etf") or {}).items():
        if k in ("saved", "msg"):
            continue
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
    if inter.get("filter"):
        f = inter["filter"]
        # 필터를 걸면 '조건에 맞는 종목 수'(요약)가 줄고 칩이 켜진다 — 표는 50행까지만 그려 행 수로는 비교하지 않는다
        _fb, _fa = f.get("beforeN"), f.get("afterN")
        if not (((_fb is not None and _fa is not None and _fa < _fb) or f["after"] < f["before"]) and f["on"] == 1):
            ok = False
            print("  !! 필터 동작 이상")
    if inter.get("sort"):
        s = inter["sort"]
        if s["before"] == s["after"]:
            print("  (참고) 정렬 후 첫 행이 동일 — 데이터상 우연일 수 있음")
    if inter.get("selectChange") and "NVIDIA" not in str(inter["selectChange"]):
        ok = False
        print("  !! 셀렉트 변경 반영 안 됨")

    print("\n== 13대 기법·백테스트·캘린더·성향 전략·모의투자 ==")
    for k in ("c10", "cal", "strat", "paper"):
        v = dict(res.get(k) or {})
        if k == "c10":
            v.pop("compare", None)
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")

    print("\n== 시총 대비 예탁금·신용잔고 비중 ==\n  " + json.dumps(res.get("krr") or {}, ensure_ascii=False))
    print("\n== 수급 주체별 조합 ==\n  " + json.dumps(res.get("soa") or {}, ensure_ascii=False))
    print("\n== 수급 프로그램 매매 ==\n  " + json.dumps(res.get("prog") or {}, ensure_ascii=False))
    print("\n== 외국인 누적 순매수 추이 ==\n  " + json.dumps(res.get("ftrend") or {}, ensure_ascii=False))

    print("\n== 검증 전략 프리셋 ==\n  " + json.dumps(res.get("vstrat") or {}, ensure_ascii=False))
    print("\n== 📐 TD 9 ==\n  " + json.dumps(res.get("td9") or {}, ensure_ascii=False))
    print("\n== 📊 엘더 MACD ==\n  " + json.dumps(res.get("elder") or {}, ensure_ascii=False))
    print("\n== 🔥 C7 시장·상대강도 ==\n  " + json.dumps(res.get("c7") or {}, ensure_ascii=False))

    print("\n== 주요 지수 투자의견 요약 · 채권 탭 ==")
    _iop = dict(res.get("indexOpinion") or {})
    _iop.pop("html", None)
    print("  indexOpinion: " + json.dumps(_iop, ensure_ascii=False))
    _bd = dict(res.get("bonds") or {})
    _bd.pop("html", None)
    print("  bonds: " + json.dumps(_bd, ensure_ascii=False))

    print("\n== 업종·테마 히트맵 ==\n  " + json.dumps(res.get("sectors") or {}, ensure_ascii=False))
    _ss = dict(res.get("sectorStocks") or {})
    _ss.pop("html", None)
    print("\n== 업종·테마 소속 종목(큐브 클릭) ==\n  " + json.dumps(_ss, ensure_ascii=False))
    print("\n== 공유 ==\n  " + json.dumps(res.get("share") or {}, ensure_ascii=False))

    print("\n== ⚡ 추세전환감지 ==")
    _rvp = dict(res.get("reversal") or {})
    _rvp.pop("chartName", None)
    print("  " + json.dumps(_rvp, ensure_ascii=False))
    print("\n== 🔬 장중 수급 현미경 ==")
    print("  " + json.dumps(res.get("trx") or {}, ensure_ascii=False))

    print("\n== 🔥 매집 세력 포착 ==")
    rv = dict(res.get("rise") or {})
    for k in ("html", "cond1Html", "cond2Html"):
        rv.pop(k, None)
    print("  " + json.dumps(rv, ensure_ascii=False))

    print("\n== 새 기능(관심종목·프리셋·전상장사·DART·국내유동성) ==")
    nf = res.get("newfeat") or {}
    for k, v in nf.items():
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")

    pr = nf.get("preset") or {}
    if pr:
        if pr.get("on") != 1 or not pr.get("after"):
            ok = False
            print("  !! 프리셋 활성/결과 이상")
    rs = nf.get("reset") or {}
    if rs and (not rs.get("rows") or rs.get("on") != 0):
        ok = False
        print("  !! 프리셋 초기화 이상")
    fv = nf.get("fav") or {}
    if fv:
        if not fv.get("stored") or str(fv.get("code")) not in str(fv.get("stored")):
            ok = False
            print("  !! 관심종목 저장 안 됨")
        if (fv.get("onCount") or 0) < 1:
            ok = False
            print("  !! ★ 표시 안 됨")
    fo = nf.get("favOnly") or {}
    if fo and fo.get("rows") != 1:
        ok = False
        print("  !! ★ 관심종목만 보기 필터 이상")
    if nf.get("chartStar") == 0:
        ok = False
        print("  !! 차트 탭 ★ 버튼 없음")
    cf = nf.get("chartFav") or {}
    if not (cf.get("on") and cf.get("optgroup")):
        ok = False
        print("  !! 차트 탭 관심종목만 필터 이상")
    krx = nf.get("krx") or {}
    if krx:
        if not (krx.get("hasBasic") and krx.get("hasNaver") and krx.get("hasDart")):
            ok = False
            print("  !! 전 상장사 기본 카드/링크 미출력")
    else:
        ok = False
        print("  !! 전 상장사 검색 테스트 미실행(krx_list.json 없음?)")
    dt = nf.get("dart") or {}
    if dt and not (dt.get("panel") and dt.get("saved")):
        ok = False
        print("  !! DART 키 패널/저장 상태 이상")
    kl = nf.get("krLiq") or {}
    if not (kl.get("deposit") and kl.get("credit") and kl.get("m2")):
        ok = False
        print("  !! 국내 유동성 카드(예탁금·신용잔고·M2) 누락")
    cb = nf.get("candles") or {}
    flat = [k for k, v in cb.items() if v != "ok"]
    if flat:
        ok = False
        print("  !! 마지막 봉 시·고·저 비정상:", flat)

    # ---- 실브라우저 확인(모바일 메뉴 그리드 · 히트맵 · 공유) ----
    _top = ((_d0.get("sectors_kr") or {}).get("items") or [{}])[0]
    _bc = browser_checks(_top.get("name") or "", float(_top.get("weight_pct") or 0))
    if _bc:
        print("\n== 실브라우저 확인 ==")
        for _n, _p in _bc:
            print(f"  {'OK ' if _p else 'FAIL'} {_n}")
            if not _p:
                ok = False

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
    print("  미국 NVDA 리포트:", json.dumps(nvda_js, ensure_ascii=False))
    print("  미국 NVDA 실적 보드:", json.dumps({k: v for k, v in board_js.items() if k != "snippet"}, ensure_ascii=False))

    print("\n== 건강검진·알림·기기 간 복사·뒤로 가기 ==")
    for k in ("health", "transfer", "nav"):
        print(f"  {k}: {json.dumps(res.get(k) or {}, ensure_ascii=False)}")

    print("\n== 샘플 (지수 카드 1개) ==")
    m = re.search(r"<article.*?</article>", res["html"]["#indexGrid"], re.S)
    if m:
        print(textwrap.indent(m.group(0)[:700], "  "))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
