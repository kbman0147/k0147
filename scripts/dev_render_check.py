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
try:
    KRX = open(f"{ROOT}/data/krx_list.json", encoding="utf-8").read()
except OSError:
    KRX = '{"items":[]}'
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
['indices','supply','liquidity','screener','chart','portfolio','company'].forEach(function(t){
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
function parseEls(sel, html) {
  if (sel === '.tab') return __tabEls;
  var key = sel + '|' + html.length + '|' + html.slice(0, 40);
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
  else if (sel === '[data-pfcode]' || sel === '#pfSuggest [data-pfcode]') attr = 'data-pfcode';
  if (attr) {
    re = new RegExp(attr + '="([^"]+)"', 'g');
    while ((m = re.exec(html))) { e = makeEl(sel + ':' + m[1]); e.setAttribute(attr, m[1]); out.push(e); }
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
  confirm: function(){ return true; },
  ResizeObserver: undefined
};
var location = { protocol: 'https:', href: 'https://example.invalid/' };
var localStorage = { _d: {}, getItem: function(k){ return this._d[k] || null; }, setItem: function(k,v){ this._d[k]=v; }, removeItem: function(k){ delete this._d[k]; } };
function getComputedStyle(node) { return { getPropertyValue: function(n){ return ({'--up':'#ff4d6a','--down':'#2ebd85','--warn':'#ffb020','--accent':'#4f8cff','--text-faint':'#66748c','--line':'#232c3d','--line-soft':'#1b2432'})[n] || '#888'; } }; }

var DATA = null;
var DATA2 = null;
function payloadFor(url) {
  var u = String(url);
  if (u.indexOf("company_reports") >= 0 && DATA2) return DATA2;
  if (u.indexOf("krx_list") >= 0 && DATA3) return DATA3;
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
['#marketStrip','#marketOpinion','#indexGrid','#supplyBody','#liquidityBody','#screenBody','#chartBody','#portfolioBody','#disclaimer','#metaLine','#asofPill','#supplyAsOf','#errorBox'].forEach(function(s){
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

// 스크리너 상호작용: 필터 칩 클릭 → 행 수, 정렬 클릭 → 첫 행
function rowCount(html) { var m = html.match(/<tr[ >]/g) || []; return Math.max(0, m.length - 1); }
function firstName(html) { var m = html.match(/<td class="name-cell"[^>]*>([^<]+)</); return m ? m[1] : null; }
out.inter = {};
var chips = __parsed['[data-tag]'] || [];
if (chips.length) {
  var chip = chips[0];
  var tag = chip.getAttribute('data-tag');
  var before = rowCount(__els['#screenBody']._html);
  try { chip._h.click(); } catch(e) { out.errors.push('chip: ' + e); }
  out.inter.filter = { tag: tag, before: before, after: rowCount(__els['#screenBody']._html),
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
                        hasDart: chtml.indexOf('dart.fss.or.kr') >= 0, len: chtml.length };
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
                       panel: dhtml.indexOf('DART OpenAPI 키 설정') >= 0,
                       saved: dhtml.indexOf('키 저장됨') >= 0,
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
    bad: nv.indexOf('undefined') >= 0 || nv.indexOf('NaN') >= 0
  };
  var alias = runCompanySearch('엔비디아');
  out.us.alias = { nvda: alias.indexOf('NVIDIA') >= 0, summary: alias.indexOf('한눈에 보는 기업분석 요약') >= 0 };
  var tsla = runCompanySearch('테슬라');
  out.us.tsla = { name: tsla.indexOf('Tesla') >= 0, sec: tsla.indexOf('SEC EDGAR 공식 공시') >= 0 };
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
} catch (e) { out.errors.push('us screen: ' + (e && e.stack ? e.stack : e)); }

// ---- 투자 우선순위(1~N위 정렬 · TOP 3 카드 · 순위 열) ----
function screenRows(html) {
  var rows = [], m, re = /<tr(?: class="[^"]*")?[^>]*>([\s\S]*?)<\/tr>/g;
  while ((m = re.exec(html))) {
    var body = m[1];
    var rankHtml = (body.match(/<td class="rank-cell">([\s\S]*?)<\/td>/) || [])[1] || '';
    var nm = body.match(/<td class="name-cell" data-target="stock:([^"]+)">([^<]+)/);
    var km = body.match(/<td><span class="tri (buy|neutral|sell)/);
    var bm = rankHtml.match(/rank-badge r(\d)/);
    var sm = rankHtml.match(/투자 우선순위 ([\d.]+)점/);
    if (!nm) continue;   // 표 머리글 줄은 건너뛴다
    rows.push({
      rank: rankHtml.replace(/<[^>]+>/g, '').trim(), badge: bm ? Number(bm[1]) : null,
      score: sm ? Number(sm[1]) : null,
      code: nm ? nm[1] : null, name: nm ? nm[2].trim() : null, kind: km ? km[1] : null
    });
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
out.priority = {};
try {
  var scTab2 = __tabEls.filter(function(t){ return t.getAttribute('data-tab') === 'screener'; })[0];
  if (scTab2 && scTab2._h && scTab2._h.click) scTab2._h.click();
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
    style: h0.indexOf('차트·목표가·수급·실적 종합 참고 순위') >= 0,
    note: h0.indexOf('차트·타이밍 35%') >= 0,
    all: r0.map(function (x) { return x.rank + '.' + x.name + ':' + x.kind + ':' + x.score; }),
    top: screenTop(h0),
    top3Head: h0.indexOf('오늘의 투자 우선순위 TOP 3') >= 0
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
    sameSet: r1.length === r0.length && r1.map(function (x) { return x.rank; }).sort().join() ===
      r0.map(function (x) { return x.rank; }).sort().join(),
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
    topMatchesRows: t2.length === 0 || t2.map(function (c) { return c.code; }).join() ===
      r2.slice(0, t2.length).map(function (x) { return x.code; }).join()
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
    ctx.eval("var DATA3 = " + json.dumps(json.loads(KRX)) + ";")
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

    # 시황 스트립: 첫 줄(핵심 6개)과 접힌 기타 환율을 구분해서 센다
    _ms = res["html"]["#marketStrip"]
    _ms_core = _ms.split('class="strip-row strip-core"')[-1].split("strip-more")[0]

    # 접힘 검증: 주요 이름이 실제로 HTML 에 있는지
    checks = [
        ("지수 카드 코스피", "코스피" in res["html"]["#indexGrid"]),
        ("지수 카드 S&P 500", "S&amp;P 500" in res["html"]["#indexGrid"] or "S&P 500" in res["html"]["#indexGrid"]),
        ("수급 외국인", "외국인" in res["html"]["#supplyBody"]),
        ("수급 베이시스", "베이시스" in res["html"]["#supplyBody"]),
        ("유동성 온도", "온도" in res["html"]["#liquidityBody"]),
        ("유동성 달러인덱스", "달러 인덱스" in res["html"]["#liquidityBody"]),
        ("스크리너 삼성전자", "삼성전자" in res["html"]["#screenBody"]),
        ("스크리너 필터칩", "200일선 위" in res["html"]["#screenBody"]),
        ("스크리너 프리셋 5종", res["html"]["#screenBody"].count("data-preset=") == 5),
        ("스크리너 조건 9종", res["html"]["#screenBody"].count('data-tag=') == 9),
        ("스크리너 자산·타이밍 칩", "자산·시장" in res["html"]["#screenBody"]
            and "타이밍 신호" in res["html"]["#screenBody"] and 'data-asset="KR_ETF"' in res["html"]["#screenBody"]),
        ("스크리너 요약 카드", "screen-summary" in res["html"]["#screenBody"]),
        ("스크리너 한 줄 이유·바로가기", "scr-reason" in res["html"]["#screenBody"]
            and "기업분석" in res["html"]["#screenBody"]),
        ("스크리너 정렬 셀렉트", "sortSelect" in res["html"]["#screenBody"]),
        ("차트 탭 시그널", "기술적 지표 종합" in res["afterTabs"]["chart"]),
        ("차트 탭 지지/저항", "지지 S1" in res["afterTabs"]["chart"]),
        ("차트 안내문", "투자 자문이 아닙니다" in res["afterTabs"]["chart"]),
        ("면책 문구", len(res["html"]["#disclaimer"]) > 20),
        ("시황 스트립 핵심 6개", _ms_core.count('class="strip-item') == 6),
        ("시황 기타 환율 접힘", "strip-more" in res["html"]["#marketStrip"]),
        ("시황 요약 의견 카드", "market-opinion" in res["html"]["#marketOpinion"]
            and "주요 지수·시황 요약" in res["html"]["#marketOpinion"]),
        ("시황 요약 핵심 체크 3줄", "① 국내" in res["html"]["#marketOpinion"]
            and "③ 환율·변동성" in res["html"]["#marketOpinion"]),
        ("수급 투자의견 요약", "supply-opinion" in res["html"]["#supplyBody"]
            and "현물·선물 수급 투자의견" in res["html"]["#supplyBody"]),
        ("수급 핵심 체크 3줄", res["html"]["#supplyBody"].count("① 현물") == 1
            and "③ 프로그램" in res["html"]["#supplyBody"]),
        ("유동성 투자의견 요약", "liquidity-opinion" in res["html"]["#liquidityBody"]
            and "유동성 투자의견" in res["html"]["#liquidityBody"]),
        ("유동성 핵심 체크 3줄", "① 글로벌" in res["html"]["#liquidityBody"]
            and "③ 대응 포인트" in res["html"]["#liquidityBody"]),
        ("차트 5초 결론 카드", "verdict-hero" in res["afterTabs"]["chart"]),
        ("차트 신호등 게이지", "tri-board" in res["afterTabs"]["chart"] and "tri-pointer" in res["afterTabs"]["chart"]),
        ("차트 사고팔 가격 카드", "plan-card" in res["afterTabs"]["chart"] and "plan-price" in res["afterTabs"]["chart"]),
        ("차트 4축 쉬운 설명", "ax-why" in res["afterTabs"]["chart"] and "숫자로 보기" in res["afterTabs"]["chart"]),
        ("차트 전문가 숫자 접힘", "expert-card" in res["afterTabs"]["chart"]),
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
        ann = (((us_rep_by_code.get(s.get("code")) or {}).get("financials") or {}).get("annual") or [])
        # 은행처럼 영업이익을 공시하지 않는 기업(연간 영업이익이 전부 —)은 영업이익 항목을 제외한다.
        if ann and all(p.get("op_income") is None for p in ann):
            need = [k for k in need if k not in ("op_margin", "recent_op_income")]
        miss = [k for k in need if s.get(k) is None]
        if miss:
            field_miss[s.get("code")] = miss
    us_js = (res.get("us") or {})
    nvda_js = us_js.get("nvda") or {}
    board_js = us_js.get("board") or {}
    checks += [
        ("미국 주식 14종목 수록", len(us_stocks) == 14),
        ("미국 종목 목표가·실적 필드", not field_miss),
        ("미국 기업리포트 14개사", len(us_reports) == 14),
        ("미국 기업리포트 SEC 재무 3기 이상", all(
            len(((c.get("financials") or {}).get("annual") or [])) >= 3 for c in us_reports)),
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
        ("차트 분석 핵심 5가지", res["afterTabs"]["chart"].count('class="tech-card ') == 5),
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
    checks += [
        ("우선순위 기본 정렬 옵션(첫 항목 우선순위)",
         d0.get("firstOption") == "priority" and d0.get("selectedOption") == "priority"),
        ("순위 엷 1위부터 이어짐", bool(d0.get("sequential")) and (d0.get("ranks") or [""])[0] == "1"),
        ("1~3위 순위 배지", (d0.get("badges") or [])[:3] == [1, 2, 3]),
        ("TOP 3 카드 3장", len(tops) == 3 and (d0.get("top3Head") or False)),
        ("TOP 3 배지·점수·이유", all(c.get("badge") and c.get("score") for c in tops)
            and all(len(c.get("why") or "") >= 4 for c in tops)),
        ("TOP 3 = 목록 1~3위", len(rows0) == 3 and [c.split(":")[0] for c in rows0] == ["1", "2", "3"]
            and tops[0].get("name", "") == (rows0[0].split(":")[1] if rows0 else None)),
        ("TOP 3 카드 바로가기(차트·기업분석)", all(c.get("chart") and c.get("company") for c in tops)),
        ("TOP 3 카드 신호 배지", all(c.get("kind") in ("buy", "neutral", "sell") for c in tops)),
        ("산정 기준 한 줄 표시", bool(d0.get("style")) and bool(d0.get("note"))),
        ("매도 신호는 1~3위에 없음", len(d0.get("sellRanks") or []) > 0
            and all(r > 3 for r in (d0.get("sellRanks") or []))),
        ("다른 열 정렬에도 순위 세트 유지", bool((pri.get("sortedByChange") or {}).get("sameSet"))
            and bool((pri.get("sortedByChange") or {}).get("topUnchanged"))),
        ("순위 엷 클릭으로 우선순위 정렬 복귀", (pri.get("backToPriority") or [""])[0].startswith("1:")),
        ("프리셋 변경 시 순위 재계산", bool((pri.get("preset") or {}).get("sequential"))
            and bool((pri.get("preset") or {}).get("topMatchesRows"))
            and bool((pri.get("preset") or {}).get("topInRows"))),
        ("매도만 걸렸을 때 안내 문구", bool((pri.get("sellOnly") or {}).get("allSell"))
            and bool((pri.get("sellOnly") or {}).get("warn"))),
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

    print("\n== 샘플 (지수 카드 1개) ==")
    m = re.search(r"<article.*?</article>", res["html"]["#indexGrid"], re.S)
    if m:
        print(textwrap.indent(m.group(0)[:700], "  "))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
