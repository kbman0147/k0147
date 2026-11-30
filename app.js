/* Stock Insight — app.js
   data/market_data.json·company_reports.json 을 읽어 6개 탭을 렌더링한다. 외부 라이브러리는 차트(lightweight-charts)만 사용. */
(function () {
  'use strict';

  var STATE = {
    data: null,
    companies: null,
    tab: 'indices',
    target: null,            // { type: 'index' | 'stock', key: string }
    filters: [],             // 선택된 스크리너 태그
    sort: { key: 'change_pct', dir: -1 },
    charts: [],
    chartEls: [],
    syncing: false,
    region: 'ALL',           // 지수 카드 지역 필터
    tech: { ma: true, bb: true, macd: true, rsi: true, ichimoku: false },
    company: null,           // 상세 리포트 객체
    companyBasic: null,      // 상세 미수록 종목의 기본정보(krx_list)
    companyQuery: '',
    companyMiss: '',
    favs: [],                // 관심종목 종목코드(localStorage)
    favOnly: false,          // ★ 관심종목만 보기(스크리너)
    chartFavOnly: false,     // ★ 관심종목만 보기(차트 선택 목록)
    preset: null,            // 조건 검색 프리셋 id
    krx: null,              // 상장법인 목록(지연 로드)
    krxLoading: false,
    dartKey: '',             // DART OpenAPI 키(브라우저 localStorage에만 저장)
    dart: null,              // DART 실시간 조회 결과
    dartBusy: false
  };

  // 조건 검색 프리셋 — 화면의 모든 값은 수집된 실데이터(signal/지표)로만 판정한다.
  var PRESETS = [
    { id: 'golden', label: '📈 골든크로스·정배열', hint: '20·60·120일선 정배열 + MACD 상향',
      test: function (s) {
        var m = s.macd || {};
        return s.ma_alignment === '정배열' && m.macd !== null && m.macd !== undefined &&
          m.macd_signal !== null && m.macd_signal !== undefined && m.macd > m.macd_signal;
      } },
    { id: 'value', label: '💎 저평가 가치주', hint: 'PER 10배 이하 · PBR 1배 이하',
      test: function (s) { return s.per > 0 && s.per <= 10 && s.pbr > 0 && s.pbr <= 1; } },
    { id: 'oversold', label: '🔥 과매도 반등', hint: 'RSI(14) 35 이하',
      test: function (s) { return s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 <= 35; } },
    { id: 'dividend', label: '💰 고배당', hint: '배당수익률 3% 이상',
      test: function (s) { return s.div_yield !== null && s.div_yield !== undefined && s.div_yield >= 3; } },
    { id: 'surge', label: '🚀 거래량 급증 상승', hint: '거래량 1.5배 이상 + 상승',
      test: function (s) { return (s.volume_ratio || 0) >= 1.5 && (s.change_pct || 0) > 0; } }
  ];

  /* ---------------------------------------------------------------- 관심종목 */
  function loadFavs() {
    try {
      var raw = localStorage.getItem('si-favs');
      var a = raw ? JSON.parse(raw) : [];
      return Array.isArray(a) ? a.map(String) : [];
    } catch (e) { return []; }
  }
  function saveFavs() {
    try { localStorage.setItem('si-favs', JSON.stringify(STATE.favs)); } catch (e) {}
  }
  function isFav(code) { return STATE.favs.indexOf(String(code)) >= 0; }
  function toggleFav(code) {
    code = String(code);
    var i = STATE.favs.indexOf(code);
    if (i >= 0) STATE.favs.splice(i, 1); else STATE.favs.push(code);
    saveFavs();
    renderScreener();
    if (STATE.tab === 'chart') renderChartTab();
    if (STATE.tab === 'company') renderCompany();
  }
  function starBtn(code, extra) {
    var on = isFav(code);
    return '<button class="star' + (on ? ' on' : '') + (extra ? ' ' + extra : '') +
      '" data-fav="' + code + '" title="' + (on ? '관심종목에서 빼기' : '관심종목에 추가') +
      '" aria-pressed="' + (on ? 'true' : 'false') + '">' + (on ? '★' : '☆') + '</button>';
  }

  var TECH_ORDER = ['ma', 'bb', 'macd', 'rsi', 'ichimoku'];
  var TECH_LABEL = { ma: '이동평균선', bb: '볼린저 밴드', macd: 'MACD', rsi: 'RSI', ichimoku: '일목균형표' };
  var BIAS_LABEL = { buy: '매수 우위', sell: '매도 우위', neutral: '중립' };

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* ---------------------------------------------------------------- 포맷 */
  function fmt(v, digits) {
    if (v === null || v === undefined || (typeof v === 'number' && !isFinite(v))) return '—';
    var d = digits === undefined ? 0 : digits;
    return Number(v).toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtPrice(v, currency) {
    if (v === null || v === undefined) return '—';
    if (currency === 'USD') return '$' + fmt(v, v >= 1000 ? 0 : 2);
    return fmt(v, Number.isInteger(v) ? 0 : 1);
  }
  function sign(v) { return v > 0 ? '+' : (v < 0 ? '' : ''); }
  function cls(v) { return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); }
  function arrow(v) { return v > 0 ? '▲' : (v < 0 ? '▼' : '–'); }
  function pct(v, d) { return v === null || v === undefined ? '—' : sign(v) + fmt(v, d === undefined ? 2 : d) + '%'; }
  function signed(v, d) { return v === null || v === undefined ? '—' : sign(v) + fmt(v, d === undefined ? 0 : d); }

  function kstDate(ts) {
    // lightweigh-charts 는 'YYYY-MM-DD' 문자열을 UTC 기준으로 해석한다(차트 표기용).
    var d = new Date(ts * 1000);
    return d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' +
           String(d.getUTCDate()).padStart(2, '0');
  }
  function fmtDateTime(iso) {
    if (!iso) return '—';
    try {
      var d = new Date(iso);
      return d.toLocaleString('ko-KR', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch (e) { return iso; }
  }
  function fmtBizDate(s) {
    if (!s || String(s).length !== 8) return s || '—';
    s = String(s);
    return s.slice(0, 4) + '.' + s.slice(4, 6) + '.' + s.slice(6, 8);
  }

  /* ---------------------------------------------------------------- 테마 */
  function initTheme() {
    var saved = null;
    try { saved = localStorage.getItem('si-theme'); } catch (e) {}
    var theme = saved || (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    applyTheme(theme);
    $('#themeBtn').addEventListener('click', function () {
      applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
  }
  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    $('#themeBtn').textContent = theme === 'dark' ? '☾' : '☀';
    try { localStorage.setItem('si-theme', theme); } catch (e) {}
    if (STATE.charts.length) renderChartTab();  // 차트 색상 갱신
  }
  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  /* ---------------------------------------------------------------- 스파크라인 */
  function sparkline(values, color, height) {
    if (!values || values.length < 2) return '';
    var w = 100, h = height || 30, pad = 2;
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    var span = (max - min) || 1;
    var step = w / (values.length - 1);
    var pts = values.map(function (v, i) {
      var x = i * step;
      var y = h - pad - ((v - min) / span) * (h - pad * 2);
      return x.toFixed(2) + ',' + y.toFixed(2);
    });
    var id = 'g' + Math.random().toString(36).slice(2, 8);
    return '<svg class="spark" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" aria-hidden="true">' +
      '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="' + color + '" stop-opacity="0.32"/>' +
      '<stop offset="100%" stop-color="' + color + '" stop-opacity="0"/>' +
      '</linearGradient></defs>' +
      '<polyline points="' + pts.join(' ') + '" fill="none" stroke="' + color + '" stroke-width="1.6" ' +
      'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' +
      '<polygon points="0,' + h + ' ' + pts.join(' ') + ' ' + w + ',' + h + '" fill="url(#' + id + ')"/>' +
      '</svg>';
  }

  function sigBadge(sig) {
    var g = (sig && sig.grade) || 3;
    return '<span class="badge sig-' + g + '">' + (sig ? sig.label : '—') + '</span>';
  }

  /* ---------------------------------------------------------------- 부트 */
  function boot() {
    initTheme();
    bindTabs();
    STATE.favs = loadFavs();
    try { STATE.dartKey = localStorage.getItem('si-dart-key') || ''; } catch (e) { STATE.dartKey = ''; }
    $('#reloadBtn').addEventListener('click', function () { loadData(true); });
    loadData(false);
  }

  function loadData(force) {
    var url = 'data/market_data.json' + (force ? '?t=' + Date.now() : '');
    showSkeleton();
    fetch(url, { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (json) {
        STATE.data = json;
        $('#errorBox').hidden = true;
        renderAll();
        loadCompanies();
        loadKrx();
      })
      .catch(function (err) {
        var box = $('#errorBox');
        box.hidden = false;
        box.innerHTML = '<b>데이터를 불러오지 못했습니다.</b> (' + String(err.message || err) + ')';
        if (location.protocol === 'file:') {
          box.innerHTML += '<br>브라우저 보안 정책 때문에 <code>file://</code> 로는 JSON 을 읽을 수 없습니다. ' +
            '폴더에서 <code>python3 -m http.server 8000</code> 을 실행한 뒤 ' +
            '<code>http://localhost:8000</code> 으로 열어 주세요.';
        } else {
          box.innerHTML += '<br><code>data/market_data.json</code> 이 있는지, ' +
            '<code>python3 scripts/fetch_data.py</code> 로 생성되었는지 확인해 주세요.';
        }
        $('#metaLine').textContent = '데이터 없음';
        $$('.skeleton').forEach(function (s) { s.textContent = '데이터 없음'; });
      });
  }

  function showSkeleton() {
    $('#indexGrid').innerHTML = '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
    ['#supplyBody', '#liquidityBody', '#screenBody', '#chartBody', '#companyBody'].forEach(function (s) {
      var t = $(s); if (t) t.innerHTML = '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
    });
  }

  function bindTabs() {
    $$('.tab').forEach(function (btn) {
      btn.addEventListener('click', function () { switchTab(btn.getAttribute('data-tab')); });
    });
  }

  /* 차트를 만든 뒤 숨겨진 탭 때문에 폭이 0으로 잡힌 경우, 탭을 보여 줄 때 실제 폭으로 다시 맞춘다. */
  function trackChart(chart, el) {
    STATE.charts.push(chart);
    STATE.chartEls.push({ chart: chart, el: el });
  }

  function fitCharts() {
    STATE.chartEls.forEach(function (p) {
      var w = p.el && p.el.clientWidth;
      if (!w || w <= 80) return;
      var prev = p.width || 0;
      if (Math.abs(w - prev) <= 1) return;          // 폭이 그대로면 손대지 않는다
      try {
        p.chart.applyOptions({ width: w });
        if (!prev) p.chart.timeScale().fitContent();  // 술김 탭에서 0폭으로 만들어진 차트만 범위를 다시 맞춘다
        p.width = w;
      } catch (e) {}
    });
  }

  function switchTab(tab) {
    STATE.tab = tab;
    $$('.tab').forEach(function (b) { b.classList.toggle('is-active', b.getAttribute('data-tab') === tab); });
    ['indices', 'supply', 'liquidity', 'screener', 'chart', 'company'].forEach(function (t) {
      $('#panel-' + t).hidden = (t !== tab);
    });
    if (tab === 'chart' && STATE.data) renderChartTab();
    if (tab === 'company') { loadKrx(); renderCompany(); }
    fitCharts();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function renderAll() {
    var d = STATE.data;
    if (!d) return;
    var meta = d.meta || {};
    var counts = meta.counts || {};
    $('#metaLine').textContent =
      (counts.indices || 0) + '개 지수 · ' + (counts.stocks || 0) + '개 종목 · ' +
      '수집 ' + fmtDateTime(meta.generated_at);
    $('#asofPill').textContent = '기준일 ' + fmtBizDate(meta.data_date);
    $('#disclaimer').textContent = d.disclaimer || '';
    $('#sources').textContent = (meta.sources || []).map(function (s) { return s.name + '(' + s.use + ')'; }).join(' · ');

    if (!STATE.target) {
      var first = (d.indices && d.indices[0]) || null;
      STATE.target = first ? { type: 'index', key: first.key } : (d.stocks[0] ? { type: 'stock', key: d.stocks[0].code } : null);
    }
    renderIndices();
    renderSupply();
    renderLiquidity();
    renderScreener();
    if (STATE.tab === 'chart') renderChartTab();
    if (STATE.tab === 'company') renderCompany();
  }

  /* ---------------------------------------------------------------- 지수 탭 */
  var REGION_LABEL = { KR: '한국', US: '미국', EU: '유럽', JP: '일본', CN: '중국', HK: '홍콩', IN: '인도' };

  function indexCard(ix) {
    var pos = ix.ma_position_pct || {};
    var ma = ix.ma || {};
    return '<article class="card clickable" data-target="index:' + ix.key + '" tabindex="0" role="button">' +
      '<div class="card-top"><span class="card-name">' + ix.name +
      (ix.region ? '<em class="region-tag">' + ix.region + '</em>' : '') + '</span>' +
      '<span class="card-sym">' + ix.symbol + '</span></div>' +
      '<div class="price-row"><span class="price">' + fmt(ix.close, 2) + '</span>' +
      '<span class="chg ' + cls(ix.change_pct) + '">' + arrow(ix.change_pct) + ' ' + fmt(Math.abs(ix.change || 0), 2) +
      ' (' + pct(ix.change_pct) + ')</span></div>' +
      sparkline(ix.spark, cls(ix.change_pct) === 'up' ? cssVar('--up') : cssVar('--down'), 34) +
      '<div class="ma-list">' +
      '<div><span>MA20</span><b>' + fmt(ma.ma20, 2) + '</b><em class="' + cls(pos.ma20) + '">' + pct(pos.ma20, 1) + '</em></div>' +
      '<div><span>MA60</span><b>' + fmt(ma.ma60, 2) + '</b><em class="' + cls(pos.ma60) + '">' + pct(pos.ma60, 1) + '</em></div>' +
      '<div><span>MA120</span><b>' + fmt(ma.ma120, 2) + '</b><em class="' + cls(pos.ma120) + '">' + pct(pos.ma120, 1) + '</em></div>' +
      '<div><span>RSI(14)</span><b>' + fmt(ix.rsi14, 1) + '</b><em class="' + (ix.rsi14 >= 70 ? 'up' : (ix.rsi14 <= 30 ? 'down' : 'flat')) + '">' + (ix.rsi14 >= 70 ? '과매수' : (ix.rsi14 <= 30 ? '과매도' : '')) + '</em></div>' +
      '</div>' +
      '<div class="badges">' + sigBadge(ix.signal) +
      '<span class="badge">' + ix.trend + '</span>' +
      '<span class="badge ccy">' + (ix.currency || '') + '</span></div>' +
      '</article>';
  }

  function renderIndices() {
    var d = STATE.data, list = d.indices || [];
    var regions = (d.meta && d.meta.regions) || [];
    if (!regions.length) {
      var seen = {};
      list.forEach(function (ix) {
        if (!seen[ix.market]) {
          seen[ix.market] = 1;
          regions.push({ market: ix.market, label: REGION_LABEL[ix.market] || ix.market,
                         count: list.filter(function (x) { return x.market === ix.market; }).length });
        }
      });
    }
    $('#indexRegions').innerHTML =
      '<button class="chip' + (STATE.region === 'ALL' ? ' on' : '') + '" data-region="ALL">전체<span class="cnt">' +
        list.length + '</span></button>' +
      regions.map(function (r) {
        return '<button class="chip' + (STATE.region === r.market ? ' on' : '') + '" data-region="' + r.market + '">' +
          r.label + '<span class="cnt">' + r.count + '</span></button>';
      }).join('');

    var html = regions.filter(function (r) { return STATE.region === 'ALL' || r.market === STATE.region; })
      .map(function (r) {
        var items = list.filter(function (ix) { return ix.market === r.market; });
        if (!items.length) return '';
        return '<div class="region-block"><div class="region-head"><b>' + r.label + '</b>' +
          '<span>' + items.length + '개 지수</span></div>' +
          '<div class="grid-cards">' + items.map(indexCard).join('') + '</div></div>';
      }).join('');
    $('#indexGrid').innerHTML = html || '<div class="skeleton">지수 데이터가 없습니다.</div>';
    $$('[data-region]', $('#indexRegions')).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.region = b.getAttribute('data-region');
        renderIndices();
      });
    });
    bindTargetCards($('#indexGrid'));
  }

  function bindTargetCards(root) {
    $$('[data-target]', root).forEach(function (el) {
      var go = function () {
        var v = el.getAttribute('data-target').split(':');
        STATE.target = { type: v[0], key: v[1] };
        switchTab('chart');
      };
      el.addEventListener('click', go);
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  }

  /* ---------------------------------------------------------------- 수급 탭 */
  function flowRows(title, obj, unit, digits) {
    if (!obj) return '<div class="block-title">' + title + '</div><div class="note">수집된 수급 데이터가 없습니다.</div>';
    var items = [
      { k: 'foreign', label: '외국인', v: obj.foreign },
      { k: 'institution', label: '기관', v: obj.institution },
      { k: 'personal', label: '개인', v: obj.personal }
    ];
    var max = Math.max.apply(null, items.map(function (i) { return Math.abs(i.v || 0); })) || 1;
    return '<div class="block-title">' + title + '</div>' + items.map(function (i) {
      var w = (Math.abs(i.v || 0) / max) * 50;
      var bar = i.v >= 0
        ? '<i class="pos" style="left:50%;width:' + w.toFixed(1) + '%"></i>'
        : '<i class="neg" style="right:50%;width:' + w.toFixed(1) + '%"></i>';
      return '<div class="flow-row"><span class="who">' + i.label + '</span>' +
        '<span class="flow-bar"><i style="left:50%;width:1px;background:var(--line)"></i>' + bar + '</span>' +
        '<span class="flow-val ' + cls(i.v) + '">' + signed(i.v, digits === undefined ? 0 : digits) + '</span></div>';
    }).join('') +
      '<div class="hint" style="margin-top:2px">단위: ' + unit + '</div>';
  }

  function renderSupply() {
    var s = STATE.data.supply || {};
    var spot = s.spot || {};
    var fut = s.futures || {};
    var prog = s.program || {};

    var html = '<div class="section-grid">' +
      '<div class="card">' + flowRows('코스피 현물 순매수', spot.KOSPI, '억원') + '</div>' +
      '<div class="card">' + flowRows('코스닥 현물 순매수', spot.KOSDAQ, '억원') + '</div>' +
      '<div class="card">' +
        '<div class="block-title">코스피200 선물 순매수 (계약)</div>' +
        (fut.flow ? '' : '<div class="note">선물 수급 데이터가 없습니다.</div>') +
        (fut.flow ? [
          ['외국인', fut.flow.foreign], ['기관', fut.flow.institution], ['개인', fut.flow.personal]
        ].map(function (r) {
          return '<div class="flow-row"><span class="who">' + r[0] + '</span>' +
            '<span class="flow-bar"><i style="left:50%;width:1px;background:var(--line)"></i>' +
            (r[1] >= 0 ? '<i class="pos" style="left:50%;width:' + Math.min(50, Math.abs(r[1]) / 12000 * 50).toFixed(1) + '%"></i>'
                       : '<i class="neg" style="right:50%;width:' + Math.min(50, Math.abs(r[1]) / 12000 * 50).toFixed(1) + '%"></i>') +
            '</span><span class="flow-val ' + cls(r[1]) + '">' + signed(r[1]) + '</span></div>';
        }).join('') : '') +
        '<table class="mini-table" style="margin-top:10px">' +
          '<tr><td>선물 종가</td><td>' + fmt(fut.close, 2) + ' <em class="' + cls(fut.change_pct) + '">' + pct(fut.change_pct) + '</em></td></tr>' +
          '<tr><td>코스피200 현물</td><td>' + fmt(fut.spot_index, 2) + '</td></tr>' +
          '<tr><td>베이시스(선물−현물)</td><td class="' + cls(fut.basis) + '">' + signed(fut.basis, 2) + ' (' + pct(fut.basis_pct, 2) + ')</td></tr>' +
          (fut.contract_month ? '<tr><td>근월물</td><td>' + fut.contract_month + '</td></tr>' : '') +
        '</table>' +
      '</div>' +
      '<div class="card">' +
        '<div class="block-title">프로그램 매매 (억원)</div>' +
        '<table class="mini-table">' +
          '<tr><td style="color:var(--text-faint)"></td><td style="color:var(--text-faint)">차익</td><td style="color:var(--text-faint)">비차익</td><td style="color:var(--text-faint)">합계</td></tr>' +
          ['KOSPI', 'KOSDAQ'].map(function (m) {
            var p = prog[m];
            if (!p) return '<tr><td>' + m + '</td><td colspan="3">—</td></tr>';
            return '<tr><td>' + (m === 'KOSPI' ? '코스피' : '코스닥') + '</td>' +
              '<td class="' + cls(p.arbitrage) + '">' + signed(p.arbitrage) + '</td>' +
              '<td class="' + cls(p.non_arbitrage) + '">' + signed(p.non_arbitrage) + '</td>' +
              '<td class="' + cls(p.total) + '">' + signed(p.total) + '</td></tr>';
          }).join('') +
        '</table>' +
        '<div class="hint" style="margin-top:8px">현물·프로그램 매매는 NAVER 금융 공개 API의 최신 확정 거래일 값입니다.</div>' +
      '</div>' +
    '</div>';

    // 일별 이력
    html += '<div class="card" style="margin-top:12px">' +
      '<div class="block-title">일별 수급 이력 (' + (s.history || []).length + '거래일 누적)</div>' +
      '<div id="supplyHistory"></div>' +
      '<div class="hint" style="margin-top:8px">이력은 이 대시보드의 수집 스크립트가 실행될 때마다 하루씩 쌓입니다. ' +
      'GitHub Actions 로 평일 2회 실행하면 자동으로 누적됩니다.</div></div>';

    // 한계 안내
    html += '<div class="note"><b>수집 기준과 한계</b><ul>' +
      (s.limits || []).map(function (t) { return '<li>' + t + '</li>'; }).join('') +
      '<li>수집 불가 항목은 추정치를 만들지 않고 비워 두거나 표시하지 않습니다.</li>' +
      '</ul></div>';

    $('#supplyBody').innerHTML = html;
    $('#supplyAsOf').textContent = '기준일 ' + fmtBizDate(s.bizdate) + ' · 외국인/기관/개인 순매수';

    var hist = s.history || [];
    var target = $('#supplyHistory');
    if (!target) return;
    if (hist.length < 2) {
      target.innerHTML = '<div class="hint">누적된 이력이 1거래일뿐입니다. 다음 수집부터 추이가 표시됩니다. ' +
        '(현재: ' + fmtBizDate(s.bizdate) + ')</div>';
      return;
    }
    target.innerHTML = '<div id="historyChart" style="height:170px"></div>';
    drawHistoryChart(hist);
  }

  function drawHistoryChart(hist) {
    if (typeof LightweightCharts === 'undefined') return;
    var el = $('#historyChart');
    if (!el) return;
    var chart = LightweightCharts.createChart(el, {
      height: 170,
      layout: { background: { color: 'transparent' }, textColor: cssVar('--text-faint'), fontSize: 10 },
      grid: { vertLines: { color: cssVar('--line-soft') }, horzLines: { color: cssVar('--line-soft') } },
      rightPriceScale: { borderColor: cssVar('--line') },
      timeScale: { borderColor: cssVar('--line') },
      handleScale: false,
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal }
    });
    var f = chart.addHistogramSeries({ color: cssVar('--up'), priceLineVisible: false, title: '외국인' });
    var i = chart.addHistogramSeries({ color: cssVar('--accent'), priceLineVisible: false, title: '기관' });
    var toTime = function (d) { d = String(d); return d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8); };
    f.setData(hist.filter(function (h) { return h.kospi; }).map(function (h) {
      return { time: toTime(h.date), value: h.kospi.foreign || 0 };
    }));
    i.setData(hist.filter(function (h) { return h.kospi; }).map(function (h) {
      return { time: toTime(h.date), value: h.kospi.institution || 0 };
    }));
    chart.timeScale().fitContent();
    STATE.charts.push(chart);
    trackChart(chart, el);
  }

  /* ---------------------------------------------------------------- 유동성 탭 */
  function renderLiquidity() {
    var L = STATE.data.liquidity || {};
    var t = L.temperature || {};
    var score = t.score || 0;
    var pctArc = Math.max(-100, Math.min(100, score));
    var R = 68, C = 2 * Math.PI * R;
    var frac = (pctArc + 100) / 200;              // 0 ~ 1
    var color = score >= 15 ? cssVar('--up') : (score <= -15 ? cssVar('--down') : cssVar('--warn'));

    var gauge = '<div class="gauge-wrap">' +
      '<div class="gauge"><svg width="168" height="168" viewBox="0 0 168 168">' +
      '<circle cx="84" cy="84" r="' + R + '" fill="none" stroke="' + cssVar('--line-soft') + '" stroke-width="14"/>' +
      '<circle cx="84" cy="84" r="' + R + '" fill="none" stroke="' + color + '" stroke-width="14" ' +
      'stroke-linecap="round" stroke-dasharray="' + (C * frac).toFixed(1) + ' ' + C.toFixed(1) + '"/></svg>' +
      '<div class="center"><b style="color:' + color + '">' + (t.level || '—') + '</b>' +
      '<small>온도 ' + fmt(score, 1) + ' / ±100</small></div></div>' +
      '<div style="flex:1;min-width:190px"><ul class="driver-list">' +
      (t.drivers || []).map(function (dv) {
        return '<li><span>' + dv.name + ' <small style="color:var(--text-faint)">' + dv.detail + '</small></span>' +
          '<span class="sc ' + cls(dv.score) + '">' + signed(dv.score, 1) + '</span></li>';
      }).join('') + '</ul>' +
      '<div class="hint" style="margin-top:8px">' + (t.summary || '') + '</div></div></div>';

    var cards = (L.indicators || []).map(function (x) {
      var isRate = x.kind === 'rate';
      var chgTxt = isRate
        ? (x.change_20d === null ? '—' : signed(x.change_20d, 2) + '%p')
        : pct(x.change_20d, 2);
      return '<div class="card">' +
        '<div class="card-top"><span class="card-name">' + x.name + '</span><span class="card-sym">' + x.symbol + '</span></div>' +
        '<div class="price-row"><span class="price">' + fmt(x.value, x.digits === undefined ? 2 : x.digits) + '</span>' +
        '<span class="chg ' + cls(isRate ? x.change : x.change_pct) + '">' +
        (isRate ? (x.change === null || x.change === undefined ? '—' : signed(x.change, 3) + '%p') : pct(x.change_pct)) +
        '</span></div>' +
        sparkline(x.spark, cls(x.change_20d) === 'up' ? cssVar('--up') : cssVar('--down'), 32) +
        '<div class="ma-list">' +
        '<div><span>단위</span><b>' + x.unit + '</b><em></em></div>' +
        '<div><span>20일 변화</span><b class="' + cls(x.change_20d) + '">' + chgTxt + '</b><em></em></div>' +
        '</div>' +
        '</div>';
    }).join('');

    $('#liquidityBody').innerHTML =
      '<div class="card" style="margin-bottom:12px">' + gauge + '</div>' +
      '<div class="grid-cards">' + cards + '</div>' +
      '<div class="note">' + (L.note || '') + '</div>' +
      krLiquidityHtml() +
      '<div class="card" style="margin-top:12px">' + bondsHtml() + '</div>';
    drawKrLiquidityChart();
  }

  /* ---- 국내 증시 유동성(고객예탁금·신용잔고·M2) ---- */
  var KR_UNIT_HINT = { '억원': '조원 환산', '%': '', '조원': '' };

  function krValueText(x) {
    if (x.unit === '억원' && x.value !== null && x.value !== undefined) {
      return fmt(x.value / 10000, 2) + '<small>조원</small>';
    }
    return fmt(x.value, x.digits === undefined ? 2 : x.digits) + '<small>' + x.unit + '</small>';
  }

  function krChangeText(x) {
    if (x.change === null || x.change === undefined) return '—';
    var d = x.unit === '억원' ? (x.change / 10000) : x.change;
    var digits = x.unit === '억원' ? 2 : (x.digits === undefined ? 1 : x.digits);
    var sign2 = d > 0 ? '+' : '';
    return sign2 + fmt(d, digits) + (x.unit === '억원' ? '조' : (x.unit === '%' ? '%p' : x.unit)) +
      (x.change_pct !== null && x.change_pct !== undefined ? ' (' + pct(x.change_pct) + ')' : '');
  }

  function krLiquidityHtml() {
    var K = (STATE.data && STATE.data.liquidity_kr) || {};
    var items = K.items || [];
    if (!items.length) {
      return '<div class="card" style="margin-top:12px"><div class="block-title">국내 증시 유동성</div>' +
        '<div class="note">고객예탁금·신용잔고·M2 통화량을 수집하지 못했습니다. (원천: 네이버 증시자금동향 / 한국은행 ECOS)</div></div>';
    }
    var cards = items.map(function (x) {
      var freq = x.freq === '월' ? '전월 대비' : '전일 대비';
      return '<div class="card kr-liq-card">' +
        '<div class="card-top"><span class="card-name">' + x.name + '</span>' +
        '<span class="card-sym">' + (x.freq || '') + '·' + (x.asof_label || x.asof || '') + '</span></div>' +
        '<div class="price-row"><span class="price">' + krValueText(x) + '</span>' +
        '<span class="chg ' + cls(x.change) + '">' + krChangeText(x) + '</span></div>' +
        sparkline(x.spark, cls(x.change) === 'up' ? cssVar('--up') : cssVar('--down'), 32) +
        '<div class="ma-list"><div><span>' + freq + '</span><b class="' + cls(x.change) + '">' +
        krChangeText(x) + '</b><em></em></div>' +
        '<div><span>원천 단위</span><b>' + (x.unit === '억원' ? fmt(x.value, 0) + '억원' : (x.unit || '')) + '</b><em></em></div></div>' +
        (x.derived ? '<div class="hint" style="margin-top:6px">' + x.derived + '</div>' : '') +
        '</div>';
    }).join('');

    var hasChart = items.some(function (x) { return x.key === 'DEPOSIT' || x.key === 'CREDIT'; });
    return '<div class="block-title" style="margin-top:18px">국내 증시 유동성 <span class="hint" style="font-weight:400">' +
        '고객예탁금·신용잔고(네이버 증시자금동향) · M2(한국은행 ECOS)</span></div>' +
      '<div class="grid-cards">' + cards + '</div>' +
      (hasChart ? '<div class="card" style="margin-top:12px"><div class="block-title">고객예탁금 · 신용잔고 추이' +
        ' <span class="hint" style="font-weight:400">단위 조원 · 최근 60영업일</span></div>' +
        '<div id="krLiqChart" style="height:210px"></div></div>' : '') +
      '<div class="note">' + (K.note || '') +
      ((K.limits || []).length ? '<ul>' + K.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '') +
      '</div>';
  }

  function drawKrLiquidityChart() {
    if (typeof LightweightCharts === 'undefined') return;
    var el = $('#krLiqChart');
    if (!el) return;
    var K = (STATE.data && STATE.data.liquidity_kr) || {};
    var items = K.items || [];
    var by = {};
    items.forEach(function (x) { by[x.key] = x; });
    var dep = by.DEPOSIT, cre = by.CREDIT;
    if (!dep || !cre) return;
    var chart = LightweightCharts.createChart(el, {
      height: 210,
      layout: { background: { color: 'transparent' }, textColor: cssVar('--text-faint'), fontSize: 10 },
      grid: { vertLines: { color: cssVar('--line-soft') }, horzLines: { color: cssVar('--line-soft') } },
      rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.12, bottom: 0.12 } },
      timeScale: { borderColor: cssVar('--line'), rightOffset: 2 },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
      localization: { locale: 'ko-KR' }
    });
    STATE.charts.push(chart);
    trackChart(chart, el);
    function seriesFor(item, color, title) {
      var s = chart.addLineSeries({ color: color, lineWidth: 1.8, priceLineVisible: false, title: title });
      var dates = item.spark_dates || [];
      var pts = [];
      (item.spark || []).forEach(function (v, i) {
        if (v === null || v === undefined || !dates[i]) return;
        pts.push({ time: dates[i], value: Math.round(v / 1000) / 10 });   // 억원 → 조원(소수 1자리)
      });
      s.setData(pts);
      return s;
    }
    seriesFor(dep, cssVar('--accent'), '고객예탁금');
    seriesFor(cre, cssVar('--down'), '신용잔고');
    chart.timeScale().fitContent();
  }

  /* ---- 주요국 국채금리 ---- */
  function fmtBondTime(iso) {
    if (!iso) return '—';
    try {
      var d = new Date(String(iso).replace(/([+-]\d{2})(\d{2})$/, '$1:$2'));
      if (isNaN(d.getTime())) return String(iso).slice(0, 16).replace('T', ' ');
      return d.toLocaleString('ko-KR', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch (e) { return String(iso).slice(0, 16).replace('T', ' '); }
  }

  function bondsHtml() {
    var B = (STATE.data && STATE.data.bonds) || {};
    var items = B.items || [];
    if (!items.length) {
      return '<div class="block-title">주요국 국채금리</div>' +
        '<div class="note">국채금리 데이터를 수집하지 못했습니다. (원천: CNBC quote API)</div>';
    }
    var cards = items.map(function (b) {
      var dir = (b.bp === null || b.bp === undefined) ? 'flat' : (b.bp > 0 ? 'up' : (b.bp < 0 ? 'down' : 'flat'));
      return '<div class="bond-card">' +
        '<div class="bond-top"><span class="bond-country">' + b.country +
        ' <small>' + b.tenor + '</small></span><span class="card-sym">' + b.symbol + '</span></div>' +
        '<div class="bond-val">' + fmt(b.value, 3) + '<small>%</small></div>' +
        '<div class="bond-chg ' + dir + '">' +
        ((b.bp === null || b.bp === undefined) ? '—' : (b.bp > 0 ? '+' : '') + fmt(b.bp, 1) + 'bp') + '</div>' +
        '<div class="bond-asof">' + fmtBondTime(b.asof) + ' 기준</div>' +
        (b.official ? '<div class="bond-asof">미 재무부 ' + fmt(b.official.value, 2) + '% (' +
          String(b.official.asof).slice(5) + ')</div>' : '') +
        '</div>';
    }).join('');

    var spreads = (B.spreads || []).map(function (s) {
      var dir = s.value > 0 ? 'up' : (s.value < 0 ? 'down' : 'flat');
      return '<div class="spread-card">' +
        '<div class="spread-name">' + s.name + '</div>' +
        '<div class="spread-val ' + dir + '">' + signed(s.value, 3) + '<small>%p</small>' +
        '<em>(' + (s.bp > 0 ? '+' : '') + fmt(s.bp, 1) + 'bp)</em></div>' +
        '<div class="spread-parts">' + (s.parts || []).map(function (p) {
          return p.country + ' ' + p.tenor + ' ' + fmt(p.value, 2) + '%';
        }).join(' · ') + '</div>' +
        '<div class="hint">' + s.interpretation + '</div>' +
        '</div>';
    }).join('');

    return '<div class="block-title">주요국 국채금리 <span class="hint" style="font-weight:400">' +
        '시장 호가 기준 · 전일 대비 bp</span></div>' +
      '<div class="bond-grid">' + cards + '</div>' +
      (spreads ? '<div class="block-title" style="margin-top:16px">금리차 해석</div>' +
        '<div class="spread-grid">' + spreads + '</div>' : '') +
      '<div class="note">' + (B.note || '') +
      ((B.limits || []).length ? '<ul>' + B.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '') +
      '</div>';
  }

  /* ---------------------------------------------------------------- 스크리너 */
  var SCREEN_COLUMNS = [
    { key: 'name', label: '종목', type: 'text' },
    { key: 'close', label: '현재가', type: 'num' },
    { key: 'change_pct', label: '등락률', type: 'pct' },
    { key: 'per', label: 'PER', type: 'num1' },
    { key: 'pbr', label: 'PBR', type: 'num2' },
    { key: 'div_yield', label: '배당%', type: 'num2' },
    { key: 'rsi14', label: 'RSI', type: 'num1' },
    { key: 'macd_rel', label: 'MACD%', type: 'num2' },
    { key: 'volume_ratio', label: '거래량배', type: 'num2' },
    { key: 'ma_alignment', label: '이평배열', type: 'text' },
    { key: 'signal', label: '시그널', type: 'sig' }
  ];

  function macdRel(s) {
    // 종목 간 비교를 위해 MACD 히스토그램을 주가 대비 %로 정규화
    var h = (s.macd || {}).macd_hist;
    if (h === null || h === undefined || !s.close) return null;
    return h / s.close * 100;
  }

  function allTags() {
    var counts = {};
    (STATE.data.stocks || []).forEach(function (s) {
      (s.tags || []).forEach(function (t) { counts[t] = (counts[t] || 0) + 1; });
    });
    return counts;
  }

  function activePreset() {
    var found = null;
    PRESETS.forEach(function (p) { if (p.id === STATE.preset) found = p; });
    return found;
  }

  function presetCount(p) {
    return (STATE.data.stocks || []).filter(function (s) { return p.test(s); }).length;
  }

  function renderScreener() {
    var counts = allTags();
    var order = ['저평가', 'PBR 1배 이하', '고배당', '과매도', '과매수', '정배열', '역배열',
                 'MACD 상향', 'MACD 하향', '거래량 급증', '고점 대비 -30%'];
    var chipHtml = order.filter(function (t) { return counts[t]; }).map(function (t) {
      return '<button class="chip' + (STATE.filters.indexOf(t) >= 0 ? ' on' : '') + '" data-tag="' + t + '">' +
        t + '<span class="cnt">' + counts[t] + '</span></button>';
    }).join('');

    var presetHtml = PRESETS.map(function (p) {
      return '<button class="preset' + (STATE.preset === p.id ? ' on' : '') + '" data-preset="' + p.id +
        '" title="' + p.hint + '">' + p.label + '<span class="cnt">' + presetCount(p) + '</span></button>';
    }).join('');

    var favCount = (STATE.data.stocks || []).filter(function (s) { return isFav(s.code); }).length;
    var preset = activePreset();

    var stocks = (STATE.data.stocks || []).filter(function (s) {
      if (STATE.favOnly && !isFav(s.code)) return false;
      if (preset && !preset.test(s)) return false;
      return STATE.filters.every(function (t) { return (s.tags || []).indexOf(t) >= 0; });
    });

    stocks.sort(function (a, b) {
      var k = STATE.sort.key, dir = STATE.sort.dir;
      var av, bv;
      if (k === 'macd_rel') { av = macdRel(a); bv = macdRel(b); }
      else if (k === 'signal') { av = (a.signal || {}).grade; bv = (b.signal || {}).grade; }
      else { av = a[k]; bv = b[k]; }
      if (typeof av === 'string' || typeof bv === 'string') {
        return String(av || '').localeCompare(String(bv || ''), 'ko') * dir;
      }
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      return (av - bv) * dir;
    });

    var head = '<th class="fav-col">★</th>' + SCREEN_COLUMNS.map(function (c) {
      var ind = STATE.sort.key === c.key ? '<span class="sort-ind">' + (STATE.sort.dir > 0 ? '▲' : '▼') + '</span>' : '';
      return '<th data-sort="' + c.key + '">' + c.label + ind + '</th>';
    }).join('');

    var rows = stocks.map(function (s) {
      var m = s.macd || {};
      return '<tr class="' + (isFav(s.code) ? 'is-fav' : '') + '">' +
        '<td class="fav-col">' + starBtn(s.code) + '</td>' +
        '<td class="name-cell" data-target="stock:' + s.code + '">' + s.name +
        '<small>' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') + ' · ' + (s.sector || '') + '</small></td>' +
        '<td class="num">' + fmtPrice(s.close, s.market === 'US' ? 'USD' : 'KRW') + '</td>' +
        '<td class="num ' + cls(s.change_pct) + '">' + pct(s.change_pct) + '</td>' +
        '<td class="num">' + fmt(s.per, 2) + '</td>' +
        '<td class="num">' + fmt(s.pbr, 2) + '</td>' +
        '<td class="num">' + fmt(s.div_yield, 2) + '</td>' +
        '<td class="num">' + fmt(s.rsi14, 1) + '</td>' +
        '<td class="num ' + cls(macdRel(s)) + '">' + fmt(macdRel(s), 2) + '</td>' +
        '<td class="num ' + ((s.volume_ratio || 0) >= 1.5 ? 'up' : '') + '">' + fmt(s.volume_ratio, 2) + '</td>' +
        '<td>' + (s.ma_alignment || '—') + '</td>' +
        '<td>' + sigBadge(s.signal) + '</td>' +
        '</tr>';
    }).join('');

    var activeNote = [];
    if (preset) activeNote.push('프리셋 ' + preset.label + ' (' + preset.hint + ')');
    if (STATE.favOnly) activeNote.push('★ 관심종목만');
    if (STATE.filters.length) activeNote.push('조건 ' + STATE.filters.join('·'));

    $('#screenBody').innerHTML =
      '<div class="preset-bar"><span class="preset-label">조건 프리셋</span>' + presetHtml +
        '<button class="chip ghost" data-reset="1">↺ 초기화</button></div>' +
      '<div class="chips">' + chipHtml +
        '<button class="chip fav-chip' + (STATE.favOnly ? ' on' : '') + '" data-favonly="1">★ 관심종목만<span class="cnt">' +
        favCount + '</span></button></div>' +
      '<div class="hint" style="margin:-4px 0 10px">' + stocks.length + ' / ' + (STATE.data.stocks || []).length + '종목' +
      (activeNote.length ? ' · ' + activeNote.join(' · ') : ' · 전체') +
      ' <span style="color:var(--text-faint)">(행의 ☆를 누르면 관심종목에 저장됩니다 · 브라우저에 유지)</span></div>' +
      '<div class="table-wrap"><table><thead><tr>' + head + '</tr></thead><tbody>' +
      (rows || '<tr><td colspan="12" style="text-align:center;padding:26px">조건에 맞는 종목이 없습니다.</td></tr>') +
      '</tbody></table></div>' +
      '<div class="note">PER·PBR·배당수익률은 국내 종목은 NAVER(최근 결산 기준), 미국 종목은 Yahoo Finance 기준입니다. ' +
      '거래량배는 당일 거래량 ÷ 직전 20거래일 평균입니다. 프리셋 판정은 수집된 실제 지표만 사용하며, ' +
      '값이 없는 종목은 어떤 프리셋에도 잡히지 않습니다.</div>';

    $$('[data-tag]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function () {
        var t = b.getAttribute('data-tag');
        var i = STATE.filters.indexOf(t);
        if (i >= 0) STATE.filters.splice(i, 1); else STATE.filters.push(t);
        renderScreener();
      });
    });
    $$('[data-preset]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function () {
        var id = b.getAttribute('data-preset');
        STATE.preset = STATE.preset === id ? null : id;
        renderScreener();
      });
    });
    $$('[data-favonly]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.favOnly = !STATE.favOnly;
        renderScreener();
      });
    });
    $$('[data-reset]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.filters = []; STATE.preset = null; STATE.favOnly = false;
        STATE.sort = { key: 'change_pct', dir: -1 };
        renderScreener();
      });
    });
    $$('[data-fav]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        toggleFav(b.getAttribute('data-fav'));
      });
    });
    $$('th[data-sort]', $('#screenBody')).forEach(function (th) {
      th.addEventListener('click', function () {
        var k = th.getAttribute('data-sort');
        if (STATE.sort.key === k) STATE.sort.dir *= -1;
        else STATE.sort = { key: k, dir: k === 'name' || k === 'ma_alignment' ? 1 : -1 };
        renderScreener();
      });
    });
    bindTargetCards($('#screenBody'));
  }

  /* ---------------------------------------------------------------- 차트 탭 */
  function currentSeries() {
    var d = STATE.data, t = STATE.target;
    if (!d || !t) return null;
    if (t.type === 'index') {
      var ix = (d.indices || []).filter(function (x) { return x.key === t.key; })[0];
      return ix ? { kind: 'index', obj: ix, name: ix.name, code: ix.symbol, currency: ix.currency,
                    lastBar: (ix.candles || {}).last_bar || null } : null;
    }
    var s = (d.stocks || []).filter(function (x) { return x.code === t.key; })[0];
    return s ? { kind: 'stock', obj: s, name: s.name, code: s.code,
                 currency: s.market === 'US' ? 'USD' : 'KRW',
                 lastBar: (s.candles || {}).last_bar || null } : null;
  }

  function fmtLevel(v, cur, isIndex) {
    if (v === null || v === undefined) return '—';
    if (isIndex) return fmt(v, 2);
    if (cur === 'USD') return '$' + fmt(v, v >= 1000 ? 1 : 2);
    return fmt(v, 0) + '원';
  }

  function biasBadge(bias) {
    var map = { buy: 'sig-4', neutral: 'sig-3', sell: 'sig-2' };
    return '<span class="badge ' + (map[bias] || 'sig-3') + '">' + (BIAS_LABEL[bias] || '중립') + '</span>';
  }

  function adviceHtml(o, cur, isIndex) {
    var a = o.advice;
    if (!a) return '';
    var lv = a.levels || {};
    var countChip = function (n, label, cl) {
      return '<span class="cnt-chip ' + cl + '">' + label + ' <b>' + n + '</b></span>';
    };
    var c = a.counts || {};
    var boxes = [
      ['entry1', '1차 매수 고려', lv.entry1],
      ['entry2', '2차 분할 매수', lv.entry2],
      ['target1', '목표·차익 1차', lv.target1],
      ['target2', '목표·차익 2차', lv.target2],
      ['stop', '손절·리스크선', lv.stop]
    ].filter(function (b) { return b[2]; }).map(function (b) {
      var box = b[2];
      return '<div class="level-box ' + b[0] + '"><span>' + b[1] + '</span>' +
        '<b>' + fmtLevel(box.price, cur, isIndex) + '</b>' +
        '<small>' + (box.label || '') + '</small></div>';
    }).join('');

    return '<div class="advice-card tone-' + (a.tone || 'neutral') + '">' +
      '<div class="advice-head">' +
        '<div><div class="hint">차트 5대 기법 종합 매매 타이밍</div>' +
        '<div class="advice-verdict">' + (a.verdict || '—') + '</div>' +
        '<div class="advice-counts">' + countChip(c.buy || 0, '매수', 'up') +
          countChip(c.neutral || 0, '중립', 'flat') + countChip(c.sell || 0, '매도', 'down') +
          '<span class="advice-score">합산 점수 ' + signed(a.score, 0) + ' / 10</span></div></div>' +
        '<div class="advice-rr"><span>손익비</span><b>' +
          (lv.risk_reward === null || lv.risk_reward === undefined ? '—' : fmt(lv.risk_reward, 2) + ' : 1') +
          '</b><small>ATR14 ' + fmt(lv.atr14, isIndex ? 2 : (cur === 'USD' ? 2 : 0)) + '</small></div>' +
      '</div>' +
      '<ul class="advice-lines">' + (a.rationale || []).map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' +
      '<div class="levels-grid">' + boxes + '</div>' +
      '<div class="advice-note">' + (a.disclaimer || '기술적 지표 기반 참고용 분석입니다. 최종 투자 판단은 본인 책임입니다.') + '</div>' +
      '</div>';
  }

  function techTableHtml(o) {
    var tech = o.techniques;
    if (!tech) return '';
    var rows = TECH_ORDER.map(function (k) {
      var t = tech[k];
      if (!t) return '';
      var vals = (t.values || []).map(function (v) {
        return v.label + ' ' + fmt(v.value, Math.abs(v.value) < 10 ? 2 : 1) + (v.unit || '');
      }).join(' · ');
      var sig = t.signal
        ? t.signal.date + (t.signal.ago !== undefined ? ' (' + t.signal.ago + '거래일 전)' : '') + ' · ' + t.signal.text
        : '최근 1년 내 신호 없음';
      return '<tr data-tech="' + k + '"><td class="tech-name">' + t.name + '<small>' + (t.sub || '') + '</small></td>' +
        '<td>' + biasBadge(t.bias) + '</td>' +
        '<td>' + t.state + '</td>' +
        '<td class="tech-vals">' + vals + '</td>' +
        '<td class="tech-note">' + (t.note || '') + '</td>' +
        '<td class="tech-sig">' + sig + '</td></tr>';
    }).join('');
    return '<div class="card" style="margin-bottom:12px">' +
      '<div class="block-title">차트 5대 기법 비교 <span class="hint" style="font-weight:400">' +
      '행을 누르면 해당 기법을 차트에 표시/숨김합니다.</span></div>' +
      '<div class="table-wrap tech-table"><table><thead><tr>' +
      '<th>기법</th><th>상태</th><th>현재 국면</th><th>핵심 수치</th><th>한줄 해석</th><th>최근 시그널</th>' +
      '</tr></thead><tbody>' + rows + '</tbody></table></div></div>';
  }

  function techToggleHtml() {
    var chips = TECH_ORDER.map(function (k) {
      return '<button class="chip' + (STATE.tech[k] ? ' on' : '') + '" data-tech="' + k + '">' +
        TECH_LABEL[k] + '</button>';
    }).join('');
    return '<div class="tech-toggle"><span class="tech-toggle-label">차트 표시</span>' + chips +
      '<button class="chip ghost" data-tech="all">전체 표시</button></div>';
  }

  function renderChartTab() {
    var cur = currentSeries();
    if (!cur) {
      $('#chartBody').innerHTML = '<div class="skeleton">표시할 종목/지수가 없습니다.</div>';
      return;
    }
    var d = STATE.data;
    var indexByRegion = (d.meta && d.meta.regions) || [];
    var indexGroups = indexByRegion.length
      ? indexByRegion.map(function (r) {
          return '<optgroup label="지수 · ' + r.label + '">' + (d.indices || []).filter(function (x) { return x.market === r.market; })
            .map(function (x) {
              return '<option value="index:' + x.key + '"' +
                (cur.kind === 'index' && cur.obj.key === x.key ? ' selected' : '') + '>' + x.name + '</option>';
            }).join('') + '</optgroup>';
        }).join('')
      : '<optgroup label="지수">' + (d.indices || []).map(function (x) {
          return '<option value="index:' + x.key + '"' +
            (cur.kind === 'index' && cur.obj.key === x.key ? ' selected' : '') + '>' + x.name + '</option>';
        }).join('') + '</optgroup>';
    var options = indexGroups +
      '<optgroup label="국내 종목' + (STATE.chartFavOnly ? ' · 관심종목' : '') + '">' +
      (d.stocks || []).filter(function (x) {
        return x.market === 'KR' && (!STATE.chartFavOnly || isFav(x.code));
      }).map(function (x) {
        return '<option value="stock:' + x.code + '"' + (cur.kind === 'stock' && cur.obj.code === x.code ? ' selected' : '') + '>' + x.name + '</option>';
      }).join('') + '</optgroup>' +
      '<optgroup label="미국 종목' + (STATE.chartFavOnly ? ' · 관심종목' : '') + '">' +
      (d.stocks || []).filter(function (x) {
        return x.market === 'US' && (!STATE.chartFavOnly || isFav(x.code));
      }).map(function (x) {
        return '<option value="stock:' + x.code + '"' + (cur.kind === 'stock' && cur.obj.code === x.code ? ' selected' : '') + '>' + x.name + '</option>';
      }).join('') + '</optgroup>';

    var o = cur.obj;
    var isIndex = cur.kind === 'index';
    var sig = o.signal || {};
    var levels = [
      ['저항 R2', (o.resistance || {}).r2], ['저항 R1', (o.resistance || {}).r1],
      ['지지 S1', (o.support || {}).s1], ['지지 S2', (o.support || {}).s2]
    ];
    var score = typeof sig.score === 'number' ? sig.score : 0;
    var scoreW = Math.min(50, Math.abs(score) / 10 * 50);

    var fundamentals = '';
    if (cur.kind === 'stock') {
      fundamentals = '<table class="mini-table">' +
        '<tr><td>PER</td><td>' + fmt(o.per, 2) + '</td></tr>' +
        '<tr><td>PBR</td><td>' + fmt(o.pbr, 2) + '</td></tr>' +
        '<tr><td>배당수익률</td><td>' + fmt(o.div_yield, 2) + '%</td></tr>' +
        '<tr><td>시가총액</td><td>' + capFmt(o.market_cap) + '</td></tr>' +
        (o.consensus && o.consensus.target
          ? '<tr><td>증권가 목표주가</td><td>' + fmtPrice(o.consensus.target, cur.currency) + '</td></tr>' +
            '<tr><td>투자의견(5점)</td><td>' + fmt(o.consensus.opinion, 2) + '</td></tr>' : '') +
        '</table>';
    } else {
      fundamentals = '<table class="mini-table">' +
        '<tr><td>52주 최고</td><td>' + fmt(o.high52, 2) + '</td></tr>' +
        '<tr><td>52주 최저</td><td>' + fmt(o.low52, 2) + '</td></tr>' +
        '<tr><td>고점 대비</td><td class="' + cls(o.from_high52_pct) + '">' + pct(o.from_high52_pct, 1) + '</td></tr>' +
        '<tr><td>MA20 기울기</td><td class="' + cls(o.ma20_slope_pct) + '">' + pct(o.ma20_slope_pct, 2) + '</td></tr>' +
        '</table>';
    }

    var rsiPane = STATE.tech.rsi
      ? '<div class="pane-label"><span>RSI(14)</span><span id="rsiNow"></span></div><div id="rsiChart"></div>' : '';
    var macdPane = STATE.tech.macd
      ? '<div class="pane-label"><span>MACD(12,26,9)</span><span id="macdNow"></span></div><div id="macdChart"></div>' : '';

    $('#chartBody').innerHTML =
      adviceHtml(o, cur.currency, isIndex) +
      techTableHtml(o) +
      '<div class="chart-toolbar">' +
        '<select id="symbolSelect" aria-label="종목 또는 지수 선택">' + options + '</select>' +
        (cur.kind === 'stock' ? starBtn(cur.obj.code, 'star-lg') : '') +
        '<button class="chip fav-chip' + (STATE.chartFavOnly ? ' on' : '') + '" data-chartfav="1">★ 관심종목만</button>' +
        '<span class="pill">' + (isIndex ? ('지수 · ' + (o.region || '')) : (o.market === 'KR' ? (o.krx || '국내 종목') : '미국 종목')) + '</span>' +
        '<span class="pill">일봉 6개월</span>' +
        '<span class="pill" id="rangeStats"></span>' +
      '</div>' +
      techToggleHtml() +
      '<div class="chart-grid">' +
        '<div class="chart-stack">' +
          '<div class="pane-label"><span>' + cur.name + ' · ' + cur.code + '</span><span id="ohlcNow"></span></div>' +
          '<div id="priceChart"></div>' +
          rsiPane +
          macdPane +
        '</div>' +
        '<div class="signal-card">' +
          '<div class="signal-head"><div><div class="hint">기술적 지표 종합</div>' +
          '<div class="signal-label">' + (sig.label || '—') + '</div></div>' +
          '<div style="text-align:right"><div class="price" style="font-size:20px">' +
          (isIndex ? fmt(o.close, 2) : fmtPrice(o.close, cur.currency)) + '</div>' +
          '<div class="chg ' + cls(o.change_pct) + '">' + pct(o.change_pct) + '</div></div></div>' +
          '<div class="score-track"><i style="' + (score >= 0
            ? 'left:50%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--up')
            : 'right:50%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--down')) + '"></i></div>' +
          '<div class="score-scale"><span>매도</span><span>관망</span><span>매수</span></div>' +
          '<ul class="reason-list">' + (sig.reasons || []).map(function (r) { return '<li>' + r + '</li>'; }).join('') + '</ul>' +
          '<div class="price-levels">' + levels.map(function (l) {
            return '<div class="level"><span>' + l[0] + '</span><b>' +
              (isIndex ? fmt(l[1], 2) : fmtPrice(l[1], cur.currency)) + '</b></div>';
          }).join('') + '</div>' +
          '<div class="badges" style="margin-top:12px">' + sigBadge(sig) +
          '<span class="badge">' + (o.trend || '—') + '</span><span class="badge">' + (o.ma_alignment || '—') + '</span>' +
          '<span class="badge">RSI ' + fmt(o.rsi14, 1) + '</span>' +
          '<span class="badge">거래량 ' + fmt(o.volume_ratio, 2) + '배</span></div>' +
          '<div style="margin-top:14px">' + fundamentals + '</div>' +
        '</div>' +
      '</div>' +
      '<div class="note"><b>참고 안내</b> 이 탭의 매수/매도 판단은 이동평균·볼린저밴드·MACD·RSI·일목균형표를 ' +
      '합산한 <b>기술적 지표 기반 참고 시그널</b>이며 투자 자문이 아닙니다. 지지·저항과 목표·손절 가격대는 ' +
      '일봉 실데이터(이동평균·볼린저밴드·일목균형표·스윙 고저점·ATR)로 계산한 참고 수치이고, 미래 수익을 보장하지 않습니다. ' +
      '시세 출처: ' + (cur.kind === 'stock' && o.market === 'KR' ? 'NAVER(종가)/Yahoo(일봉)' : 'Yahoo Finance') +
      (o.close_source_note ? ' — ' + o.close_source_note : '') +
      (cur.lastBar ? ' — 마지막 봉(' + cur.lastBar.date + ')의 시·고·저는 ' + cur.lastBar.source + '로 보완했습니다.' : '') + '</div>';

    var sel = $('#symbolSelect');
    if (sel) {
      sel.addEventListener('change', function () {
        var v = sel.value.split(':');
        STATE.target = { type: v[0], key: v[1] };
        renderChartTab();
      });
    }
    $$('#chartBody [data-fav]').forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        toggleFav(b.getAttribute('data-fav'));
      });
    });
    $$('#chartBody [data-chartfav]').forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.chartFavOnly = !STATE.chartFavOnly;
        if (STATE.chartFavOnly && STATE.target && STATE.target.type === 'stock' && !isFav(STATE.target.key)) {
          var firstFav = (STATE.data.stocks || []).filter(function (s) { return isFav(s.code); })[0];
          if (firstFav) STATE.target = { type: 'stock', key: firstFav.code };
        }
        renderChartTab();
      });
    });

    $$('.tech-toggle [data-tech], tr[data-tech]').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-tech');
        if (k === 'all') {
          TECH_ORDER.forEach(function (t) { STATE.tech[t] = true; });
        } else if (STATE.tech[k] !== undefined) {
          STATE.tech[k] = !STATE.tech[k];
        }
        renderChartTab();
      });
    });

    drawCharts(cur);
  }

  function capFmt(v) {
    if (!v) return '—';
    if (v >= 1e12) return (v / 1e12).toFixed(2) + '조';
    if (v >= 1e8) return (v / 1e8).toFixed(0) + '억';
    return fmt(v);
  }

  /* ---- 지표 계산(파이썬과 동일한 방식) ---- */
  function sma(values, n) {
    var out = new Array(values.length).fill(null), sum = 0;
    for (var i = 0; i < values.length; i++) {
      sum += values[i];
      if (i >= n) sum -= values[i - n];
      if (i >= n - 1) out[i] = sum / n;
    }
    return out;
  }
  function ema(values, n) {
    var out = new Array(values.length).fill(null), k = 2 / (n + 1), prev = null;
    for (var i = 0; i < values.length; i++) {
      if (prev === null) {
        if (i === n - 1) { prev = values.slice(0, n).reduce(function (a, b) { return a + b; }, 0) / n; out[i] = prev; }
      } else { prev = values[i] * k + prev * (1 - k); out[i] = prev; }
    }
    return out;
  }
  function rsiCalc(values, n) {
    n = n || 14;
    var out = new Array(values.length).fill(null);
    if (values.length <= n) return out;
    var g = 0, l = 0, i, d;
    for (i = 1; i <= n; i++) { d = values[i] - values[i - 1]; g += Math.max(d, 0); l += Math.max(-d, 0); }
    var ag = g / n, al = l / n;
    out[n] = al === 0 ? 100 : 100 - 100 / (1 + ag / al);
    for (i = n + 1; i < values.length; i++) {
      d = values[i] - values[i - 1];
      ag = (ag * (n - 1) + Math.max(d, 0)) / n;
      al = (al * (n - 1) + Math.max(-d, 0)) / n;
      out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al);
    }
    return out;
  }
  function macdCalc(values) {
    var ef = ema(values, 12), es = ema(values, 26);
    var line = values.map(function (_, i) { return (ef[i] === null || es[i] === null) ? null : ef[i] - es[i]; });
    var valid = line.filter(function (x) { return x !== null; });
    var sv = ema(valid, 9), sig = new Array(line.length).fill(null), j = 0;
    line.forEach(function (x, i) { if (x !== null) { sig[i] = sv[j]; j++; } });
    var hist = line.map(function (x, i) { return (x === null || sig[i] === null) ? null : x - sig[i]; });
    return { line: line, signal: sig, hist: hist };
  }
  function bollCalc(values, n, k) {
    n = n || 20; k = k || 2;
    var mid = sma(values, n), up = new Array(values.length).fill(null), lo = new Array(values.length).fill(null);
    for (var i = n - 1; i < values.length; i++) {
      var win = values.slice(i - n + 1, i + 1), m = mid[i];
      if (m === null) continue;
      var v = win.reduce(function (a, b) { return a + (b - m) * (b - m); }, 0) / n;
      up[i] = m + k * Math.sqrt(v); lo[i] = m - k * Math.sqrt(v);
    }
    return { upper: up, mid: mid, lower: lo };
  }

  function disposeCharts() {
    STATE.charts.forEach(function (c) { try { c.remove(); } catch (e) {} });
    STATE.charts = [];
    STATE.chartEls = [];
  }

  function chartBaseOptions(height) {
    return {
      height: height,
      layout: { background: { color: 'transparent' }, textColor: cssVar('--text-faint'), fontSize: 10 },
      grid: { vertLines: { color: cssVar('--line-soft') }, horzLines: { color: cssVar('--line-soft') } },
      rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.08, bottom: 0.08 } },
      timeScale: { borderColor: cssVar('--line'), timeVisible: false, rightOffset: 3 },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal, vertLine: { labelBackgroundColor: cssVar('--accent') } },
      localization: { locale: 'ko-KR' }
    };
  }

  function drawCharts(cur) {
    if (typeof LightweightCharts === 'undefined') {
      var stack = $('.chart-stack');
      if (stack) stack.insertAdjacentHTML('afterbegin',
        '<div class="note">차트 라이브러리(CDN)를 불러오지 못했습니다. 네트워크 연결을 확인해 주세요. ' +
        '숫자·시그널 정보는 정상 동작합니다.</div>');
      return;
    }
    disposeCharts();
    var o = cur.obj, c = o.candles;
    if (!c || !c.time || !c.time.length) {
      $('.chart-stack').insertAdjacentHTML('afterbegin', '<div class="note">이 종목의 일봉 데이터가 없습니다.</div>');
      return;
    }
    var times = c.time.map(kstDate);
    var closes = c.close;
    var candles = times.map(function (t, i) {
      return { time: t, open: c.open[i], high: c.high[i], low: c.low[i], close: c.close[i] };
    });

    var priceEl = $('#priceChart');
    var width = priceEl.clientWidth || 600;
    var priceChart = LightweightCharts.createChart(priceEl, Object.assign(chartBaseOptions(priceEl.clientHeight || 380), { width: width }));
    STATE.charts.push(priceChart);
    trackChart(priceChart, priceEl);

    var candleSeries = priceChart.addCandlestickSeries({
      upColor: cssVar('--up'), downColor: cssVar('--down'),
      borderVisible: false,
      wickUpColor: cssVar('--up'), wickDownColor: cssVar('--down'),
      priceFormat: { type: 'price', precision: 2, minMove: cur.currency === 'USD' ? 0.01 : 0.01 }
    });
    candleSeries.setData(candles);

    var bb = bollCalc(closes, 20, 2);
    function lineData(arr) {
      var out = [];
      arr.forEach(function (v, i) { if (v !== null && v !== undefined && times[i]) out.push({ time: times[i], value: v }); });
      return out;
    }
    function addLine(chart, arr, color, opts) {
      var s = chart.addLineSeries(Object.assign({
        color: color, lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false
      }, opts || {}));
      s.setData(lineData(arr));
      return s;
    }

    // 1) 이동평균선(5·20·60·120)
    if (STATE.tech.ma) {
      addLine(priceChart, sma(closes, 5), '#8ea2c6');
      addLine(priceChart, sma(closes, 20), '#f0a04b');
      addLine(priceChart, sma(closes, 60), '#7a8cff');
      addLine(priceChart, sma(closes, 120), '#c084fc');
    }
    // 2) 볼린저밴드(20일 ±2σ)
    if (STATE.tech.bb) {
      addLine(priceChart, bb.upper, 'rgba(140,160,200,.7)', { lineWidth: 1, lineStyle: 2 });
      addLine(priceChart, bb.mid, 'rgba(140,160,200,.45)', { lineWidth: 1, lineStyle: 3 });
      addLine(priceChart, bb.lower, 'rgba(140,160,200,.7)', { lineWidth: 1, lineStyle: 2 });
    }
    // 5) 일목균형표(전환·기준·선행스팬1·2)
    if (STATE.tech.ichimoku && o.ichimoku) {
      var ich = o.ichimoku;
      var off = closes.length - (ich.tenkan || []).length;
      function alignIch(arr) {
        var out = new Array(closes.length).fill(null);
        (arr || []).forEach(function (v, i) {
          var j = i + (off > 0 ? off : 0);
          if (j >= 0 && j < out.length) out[j] = v;
        });
        return out;
      }
      addLine(priceChart, alignIch(ich.tenkan), '#ffd166', { lineWidth: 1.3 });
      addLine(priceChart, alignIch(ich.kijun), '#ef8a62', { lineWidth: 1.3 });
      addLine(priceChart, alignIch(ich.span_a), 'rgba(46,189,133,.75)', { lineWidth: 1, lineStyle: 2 });
      addLine(priceChart, alignIch(ich.span_b), 'rgba(255,77,106,.75)', { lineWidth: 1, lineStyle: 2 });
    }

    // 지지/저항 참고선
    var res = o.resistance || {}, sup = o.support || {};
    [
      [res.r1, cssVar('--up'), 'R1'], [sup.s1, cssVar('--down'), 'S1']
    ].forEach(function (lv) {
      if (lv[0]) {
        candleSeries.createPriceLine({
          price: lv[0], color: lv[1], lineWidth: 1, lineStyle: 3,
          axisLabelVisible: true, title: lv[2]
        });
      }
    });
    var prev = o.prev_close;
    if (prev) {
      candleSeries.createPriceLine({ price: prev, color: cssVar('--text-faint'), lineWidth: 1, lineStyle: 1, axisLabelVisible: false, title: '' });
    }

    var charts = [priceChart];

    // 4) RSI
    var rsiEl = $('#rsiChart');
    if (rsiEl) {
      var rsiChart = LightweightCharts.createChart(rsiEl, Object.assign(chartBaseOptions(rsiEl.clientHeight || 108), {
        width: rsiEl.clientWidth || width,
        rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.15, bottom: 0.15 } }
      }));
      STATE.charts.push(rsiChart);
      trackChart(rsiChart, rsiEl);
      charts.push(rsiChart);
      var rsiSeries = rsiChart.addLineSeries({ color: cssVar('--accent'), lineWidth: 1.6, priceLineVisible: false, lastValueVisible: true });
      rsiSeries.setData(lineData(rsiCalc(closes, 14)));
      [30, 70].forEach(function (lvl) {
        rsiSeries.createPriceLine({ price: lvl, color: cssVar('--text-faint'), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: String(lvl) });
      });
    }

    // 3) MACD
    var macdEl = $('#macdChart');
    var mv = macdCalc(closes);
    if (macdEl) {
      var macdChart = LightweightCharts.createChart(macdEl, Object.assign(chartBaseOptions(macdEl.clientHeight || 128), {
        width: macdEl.clientWidth || width,
        rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.2, bottom: 0.2 } }
      }));
      STATE.charts.push(macdChart);
      trackChart(macdChart, macdEl);
      charts.push(macdChart);
      var histSeries = macdChart.addHistogramSeries({
        priceLineVisible: false, lastValueVisible: false,
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 }
      });
      histSeries.setData(mv.hist.map(function (v, i) {
        if (v === null) return null;
        return { time: times[i], value: v, color: v >= 0 ? 'rgba(255,77,106,.55)' : 'rgba(46,189,133,.55)' };
      }).filter(Boolean));
      var macdLine = macdChart.addLineSeries({ color: cssVar('--accent'), lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false });
      macdLine.setData(lineData(mv.line));
      var sigLine = macdChart.addLineSeries({ color: '#f0a04b', lineWidth: 1.2, priceLineVisible: false, lastValueVisible: false });
      sigLine.setData(lineData(mv.signal));
    }

    // 시간축 동기화
    charts.forEach(function (ch, idx) {
      ch.timeScale().subscribeVisibleLogicalRangeChange(function (range) {
        if (!range || STATE.syncing) return;
        STATE.syncing = true;
        charts.forEach(function (other, j) {
          if (j !== idx) other.timeScale().setVisibleLogicalRange(range);
        });
        STATE.syncing = false;
      });
    });
    priceChart.timeScale().fitContent();

    // 상단 요약
    var lastIdx = closes.length - 1;
    if ($('#ohlcNow')) {
      $('#ohlcNow').textContent = 'O ' + fmt(c.open[lastIdx], 2) + '  H ' + fmt(c.high[lastIdx], 2) +
        '  L ' + fmt(c.low[lastIdx], 2) + '  C ' + fmt(c.close[lastIdx], 2);
    }
    var rsiVal = rsiCalc(closes, 14)[lastIdx];
    if ($('#rsiNow')) $('#rsiNow').textContent = rsiVal === null ? '—' : rsiVal.toFixed(1);
    var mvLast = mv.hist[lastIdx];
    if ($('#macdNow')) $('#macdNow').textContent = mvLast === null ? '—' : (mvLast >= 0 ? '+' : '') + mvLast.toFixed(2);
    var hi = Math.max.apply(null, c.high), lo = Math.min.apply(null, c.low);
    if ($('#rangeStats')) $('#rangeStats').textContent = '구간 ' + fmt(lo, 2) + ' ~ ' + fmt(hi, 2);

    // 리사이즈 대응
    var stackEl = $('.chart-stack');
    if (window.ResizeObserver && stackEl) {
      var ro = new ResizeObserver(function () {
        var w = stackEl.clientWidth - 12;
        if (w > 100) charts.forEach(function (ch) { ch.applyOptions({ width: w }); });
      });
      ro.observe(stackEl);
      STATE._ro = ro;
    }
  }

  /* ---------------------------------------------------------------- 기업분석 */
  function loadCompanies() {
    if (STATE.companies) return;
    fetch('data/company_reports.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        STATE.companies = json;
        if (STATE.tab === 'company') renderCompany();
      })
      .catch(function (err) {
        STATE.companies = { reports: [], error: String(err.message || err) };
        if (STATE.tab === 'company') renderCompany();
      });
  }

  function companyList() {
    return (STATE.companies && STATE.companies.reports) || [];
  }

  function findCompany(q) {
    var s = String(q || '').trim();
    if (!s) return null;
    var list = companyList();
    var digits = s.replace(/[^0-9]/g, '');
    var byCode = list.filter(function (c) { return String(c.code).toUpperCase() === s.toUpperCase(); })[0];
    if (byCode) return byCode;
    if (digits.length === 10) {
      var byBiz = list.filter(function (c) {
        return String(c.biz_no || '').replace(/[^0-9]/g, '') === digits;
      })[0];
      return byBiz || { __biz: digits };
    }
    var exact = list.filter(function (c) { return c.name === s; })[0];
    if (exact) return exact;
    return list.filter(function (c) { return String(c.name).toLowerCase().indexOf(s.toLowerCase()) >= 0; })[0] || null;
  }

  function finTable(rows) {
    if (!rows || !rows.length) return '<div class="hint">재무제표 데이터가 없습니다(원본 미제공).</div>';
    var head = '<tr><th>구분</th>' + rows.map(function (p) { return '<th>' + p.label + '</th>'; }).join('') + '</tr>';
    function row(label, key) {
      return '<tr><td>' + label + '</td>' + rows.map(function (p) {
        var v = p[key];
        return '<td class="num">' + (v === null || v === undefined ? '—' : fmt(v, 0)) + '</td>';
      }).join('') + '</tr>';
    }
    return '<div class="table-wrap"><table class="fin-table"><thead>' + head + '</thead><tbody>' +
      row('매출액', 'revenue') + row('영업이익', 'op_income') + row('당기순이익', 'net_income') +
      row('ROE(%)', 'roe') + '</tbody></table></div>' +
      '<div class="hint">단위: 억원 (ROE는 %)</div>';
  }

  function bizFallbackHtml(digits) {
    var pretty = digits.slice(0, 3) + '-' + digits.slice(3, 5) + '-' + digits.slice(5);
    return '<div class="report-card">' +
      '<div class="report-head"><div><h3>사업자번호 ' + pretty + '</h3>' +
      '<p class="hint">수록된 28개 상장사 데이터에서 이 사업자번호를 찾지 못했습니다.</p></div></div>' +
      '<div class="note"><b>정적 웹 브라우저 보안(CORS)으로 임의 사업자번호의 DART 실시간 조회가 제한됩니다.</b><br>' +
      'DART·네이버 증권 링크로 직접 확인하시거나, 피클(제네시스)에게 사업자번호를 알려 주시면 즉시 조회해 ' +
      '리포트를 작성해 드립니다.</div>' +
      '<div class="company-links">' +
      '<a href="https://dart.fss.or.kr/dsab007/main.do?option=num&textCrpNm=' + digits + '&textCrpNm100=' + digits +
      '" target="_blank" rel="noopener">DART에서 사업자번호로 검색</a>' +
      '<a href="https://dart.fss.or.kr/dsab007/main.do" target="_blank" rel="noopener">DART 공시통합검색</a>' +
      '<a href="https://finance.naver.com/" target="_blank" rel="noopener">네이버 증권</a>' +
      '</div></div>';
  }

  function reportHtml(c) {
    var isKR = c.market === 'KR';
    var f = c.financials || {};
    var tech = c.tech || {};
    var tq = tech.techniques || {};
    var lv = tech.levels || {};
    var links = c.links || {};
    var cur = c.currency;
    var counts = tech.counts || {};
    // 기업리포트 데이터가 오래되어도 종목 시세는 market_data(최신)를 우선해 보여 준다.
    var live = null;
    (STATE.data.stocks || []).forEach(function (s) { if (s.code === c.code) live = s; });
    var price = (live && live.close !== null && live.close !== undefined) ? live.close : c.price;
    var chgPct = (live && live.change_pct !== undefined) ? live.change_pct : c.change_pct;
    var priceAsof = (live && live.asof) ? live.asof : c.asof;
    var liveNote = (live && c.price !== null && c.price !== undefined && price !== c.price)
      ? ' · 리포트 수록 시세 ' + (isKR ? fmt(c.price, 0) + '원' : '$' + fmt(c.price, 2)) + ' (시세는 최신 수집값 우선)' : '';

    var techRows = TECH_ORDER.map(function (k) {
      var t = tq[k];
      if (!t) return '';
      return '<li>' + biasBadge(t.bias) + ' <b>' + (t.name || TECH_LABEL[k]) + '</b> ' + (t.state || '') + '</li>';
    }).join('');

    var levelBoxes = [
      ['entry1', '1차 매수(지지)', lv.entry1],
      ['target1', '목표·차익 1차', lv.target1],
      ['stop', '손절·리스크선', lv.stop]
    ].filter(function (b) { return b[2]; }).map(function (b) {
      return '<div class="level-box ' + b[0] + '"><span>' + b[1] + '</span><b>' +
        fmtLevel(b[2].price, cur, false) + '</b><small>' + (b[2].label || '') + '</small></div>';
    }).join('');

    var disclosures = (c.disclosures || []).length
      ? '<ul class="disc-list">' + c.disclosures.map(function (d) {
          return '<li><span class="d-date">' + String(d.datetime || '').slice(0, 10) + '</span>' +
            '<span class="d-title">' + (d.title || '') + '</span></li>';
        }).join('') + '</ul>'
      : '<div class="hint">' + (isKR ? '공시 목록을 수집하지 못했습니다.' : '미국 기업 — DART 공시 대상이 아닙니다. SEC EDGAR에서 확인하세요.') + '</div>';

    return '<div class="report-card" id="reportCard">' +
      '<div class="report-head">' +
        '<div><h3>' + c.name + ' <small>' + c.code + '</small>' + (isKR ? starBtn(c.code, 'star-lg') : '') + '</h3>' +
        '<p class="hint">' + (isKR ? (c.krx || '국내') : '미국') + ' 상장 · ' + (c.sector || '업종 미분류') +
        ' · 기준 ' + fmtDateTime(priceAsof) + liveNote + '</p></div>' +
        '<div class="report-price"><b>' + (isKR ? fmt(price, 0) + '원' : '$' + fmt(price, 2)) + '</b>' +
        '<span class="chg ' + cls(chgPct) + '">' + pct(chgPct) + '</span></div>' +
      '</div>' +

      '<div class="report-sec"><div class="block-title">1. 기업 개요</div>' +
        '<div class="kv-grid">' +
          '<div><span>기업명</span><b>' + c.name + '</b></div>' +
          '<div><span>종목코드</span><b>' + c.code + '</b></div>' +
          '<div><span>사업자등록번호</span><b>' + (c.biz_no || '-') + '</b></div>' +
          '<div><span>업종</span><b>' + (c.sector || '-') + '</b></div>' +
          '<div><span>현재가</span><b>' + (isKR ? fmt(price, 0) + '원' : '$' + fmt(price, 2)) + '</b></div>' +
          '<div><span>시가총액</span><b>' + capFmt(c.market_cap) + '</b></div>' +
        '</div>' +
        '<div class="hint">' + (c.biz_no_note || '') + '</div></div>' +

      '<div class="report-sec"><div class="block-title">2. 재무·밸류에이션 요약</div>' +
        '<div class="kv-grid">' +
          '<div><span>PER</span><b>' + fmt(c.per, 2) + '</b></div>' +
          '<div><span>PBR</span><b>' + fmt(c.pbr, 2) + '</b></div>' +
          '<div><span>ROE</span><b>' + fmt(c.roe, 2) + '%</b></div>' +
          '<div><span>배당수익률</span><b>' + fmt(c.div_yield, 2) + '%</b></div>' +
          '<div><span>52주 최고/최저</span><b>' + fmt(c.high52, isKR ? 0 : 2) + ' / ' + fmt(c.low52, isKR ? 0 : 2) + '</b></div>' +
        '</div>' +
        (f.annual ? '<div class="block-title" style="margin-top:12px">연간 실적</div>' + finTable(f.annual) :
          '<div class="hint" style="margin-top:8px">연간 재무제표는 네이버 증권에서 제공되지 않아 미표시입니다(수집 한계).</div>') +
        (f.quarter && f.quarter.length ? '<div class="block-title" style="margin-top:12px">최근 분기</div>' + finTable(f.quarter) : '') +
      '</div>' +

      '<div class="report-sec"><div class="block-title">3. 최근 공시 (금융감독원·거래소)</div>' + disclosures +
        (links.dart ? '<div class="company-links small"><a href="' + links.dart + '" target="_blank" rel="noopener">DART에서 전체 공시 보기</a></div>' : '') +
        dartLiveHtml(c) +
      '</div>' +

      '<div class="report-sec"><div class="block-title">4. 차트 5대 기법 기술적 요약</div>' +
        '<div class="report-verdict"><span class="badge sig-' + (tech.verdict ? (counts.buy >= counts.sell ? 4 : 2) : 3) + '">' +
          (tech.verdict || '—') + '</span>' +
          '<span class="hint">매수 ' + (counts.buy || 0) + ' · 중립 ' + (counts.neutral || 0) + ' · 매도 ' + (counts.sell || 0) + '</span></div>' +
        '<ul class="tech-brief">' + techRows + '</ul>' +
        '<div class="levels-grid">' + levelBoxes + '</div>' +
        '<div class="hint">지지·목표·손절 가격대는 일봉의 이동평균·볼린저밴드·일목균형표·스윙 고저점·ATR로 계산한 참고치입니다.</div>' +
      '</div>' +

      '<div class="report-tools">' +
        '<button id="printReport" class="btn-primary">인쇄 / PDF 저장</button>' +
        (links.naver ? '<a href="' + links.naver + '" target="_blank" rel="noopener">네이버 증권</a>' : '') +
        (links.dart ? '<a href="' + links.dart + '" target="_blank" rel="noopener">DART 전자공시</a>' : '') +
        (links.sec ? '<a href="' + links.sec + '" target="_blank" rel="noopener">SEC EDGAR</a>' : '') +
      '</div>' +
      '<div class="advice-note">기술적 지표 기반 참고용 분석입니다. 투자 자문·권유가 아니며 최종 투자 판단과 그 결과의 책임은 투자자 본인에게 있습니다.</div>' +
      '</div>';
  }

  /* ---------------------------------------------------------------- 전 상장사 색인 */
  function loadKrx() {
    if (STATE.krx || STATE.krxLoading) return;
    STATE.krxLoading = true;
    fetch('data/krx_list.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        STATE.krx = json;
        STATE.krxLoading = false;
        if (STATE.tab === 'company') renderCompany();
      })
      .catch(function (err) {
        STATE.krx = { items: [], error: String(err.message || err) };
        STATE.krxLoading = false;
        if (STATE.tab === 'company') renderCompany();
      });
  }

  function krxItems() { return (STATE.krx && STATE.krx.items) || []; }

  function findKrx(q) {
    var s = String(q || '').trim();
    if (!s) return null;
    var list = krxItems();
    if (!list.length) return null;
    var up = s.toUpperCase();
    var byCode = list.filter(function (c) { return String(c.code).toUpperCase() === up; })[0];
    if (byCode) return byCode;
    var exact = list.filter(function (c) { return c.name === s; });
    if (exact.length) return exact[0];
    var starts = list.filter(function (c) { return c.name.indexOf(s) === 0; });
    if (starts.length) return starts[0];
    return list.filter(function (c) { return c.name.indexOf(s) >= 0; })[0] || null;
  }

  function krxSuggest(q) {
    var s = String(q || '').trim();
    if (!s) return [];
    var out = [], list = krxItems();
    for (var i = 0; i < list.length && out.length < 8; i++) {
      var c = list[i];
      if (c.name.indexOf(s) === 0 || String(c.code).indexOf(s) === 0 || c.name.indexOf(s) >= 0) out.push(c);
    }
    return out;
  }

  function basicCardHtml(k) {
    var cur = 'KRW';
    var priced = k.price !== null && k.price !== undefined;
    return '<div class="report-card basic-card">' +
      '<div class="report-head">' +
        '<div><h3>' + (k.name || '—') + ' <small>' + k.code + '</small>' + starBtn(k.code, 'star-lg') + '</h3>' +
        '<p class="hint">' + (k.market || '') + ' 상장 · ' + (k.industry || '업종 미분류') + '</p></div>' +
        '<div class="report-price"><b>' + (priced ? fmtPrice(k.price, cur) : '—') + '</b>' +
        '<span class="chg ' + cls(k.change_pct) + '">' + pct(k.change_pct) + '</span></div>' +
      '</div>' +
      '<div class="report-sec"><div class="block-title">기본 기업 정보</div>' +
        '<div class="kv-grid">' +
          '<div><span>기업명</span><b>' + (k.name || '—') + '</b></div>' +
          '<div><span>종목코드</span><b>' + k.code + '</b></div>' +
          '<div><span>시장구분</span><b>' + (k.market || '—') + '</b></div>' +
          '<div><span>업종</span><b>' + (k.industry || '미분류') + '</b></div>' +
          '<div><span>현재가(수집 시점)</span><b>' + (priced ? fmtPrice(k.price, cur) : '—') + '</b></div>' +
          '<div><span>시가총액</span><b>' + (k.market_cap ? capFmt(k.market_cap) : '—') + '</b></div>' +
        '</div>' +
        '<div class="hint">전 상장사 색인(data/krx_list.json)에서 찾은 기본 정보입니다. 가격·시가총액은 수집 시점 스냅샷이며 ' +
        '실시간이 아니어서, 실시간 시세·차트는 아래 네이버 증권 링크에서 확인해 주세요.</div>' +
      '</div>' +
      '<div class="note"><b>상세 리포트(재무·공시·차트 5기법)는 이 종목을 수록하고 있지 않습니다.</b><br>' +
        '이 화면은 코스피·코스닥 <b>전 상장사</b>를 검색할 수 있도록 종목명·코드·시장구분·업종 색인을 함께 제공하고, ' +
        '재무·공시·차트까지 묶은 상세 리포트는 주요 상장사(국내 33·미국 14)만 발행합니다.</div>' +
      '<div class="report-tools">' +
        '<a href="https://finance.naver.com/item/main.naver?code=' + k.code + '" target="_blank" rel="noopener">네이버 증권 (실시간 시세)</a>' +
        '<a href="https://dart.fss.or.kr/dsab007/main.do?option=corp&textCrpNm=' + encodeURIComponent(k.name || '') + '" target="_blank" rel="noopener">DART 전자공시</a>' +
        '<a href="https://m.stock.naver.com/domestic/stock/' + k.code + '/total" target="_blank" rel="noopener">네이버 증권(모바일)</a>' +
      '</div>' +
      dartLiveHtml(k) +
      '</div>';
  }

  /* ---------------------------------------------------------------- DART OpenAPI(선택) */
  function dartKeyStatus() {
    if (!STATE.dartKey) return '키 없음';
    var tail = STATE.dartKey.slice(-4);
    return '키 저장됨 (끝 ' + tail + ')';
  }

  function dartPanelHtml() {
    return '<div class="card dart-panel">' +
      '<div class="block-title">DART OpenAPI 키 설정 <span class="hint" style="font-weight:400">(선택 · 브라우저에만 저장)</span></div>' +
      '<div class="hint">무료 인증키를 넣으면 이 브라우저에서 기업개황·최근 공시를 DART OpenAPI로 조회해 봅니다. ' +
      '키는 이 브라우저(localStorage)에만 저장되고 저장소나 다른 곳으로 전송되지 않으며, 요청은 opendart.fss.or.kr 로만 나갑니다. ' +
      '키가 없어도 수록 종목의 상세 리포트는 그대로 열립니다.</div>' +
      '<div class="dart-row">' +
        '<input id="dartKey" type="password" autocomplete="off" aria-label="DART OpenAPI 인증키" placeholder="DART 인증키(40자리)" value="' + (STATE.dartKey || '') + '" />' +
        '<button id="dartSave" class="btn-primary">저장</button>' +
        '<button id="dartClear" class="chip ghost"' + (STATE.dartKey ? '' : ' disabled') + '>삭제</button>' +
        '<span class="pill" id="dartStatus">' + dartKeyStatus() + '</span>' +
      '</div>' +
      '<div class="hint" id="dartHint">키 발급: <a href="https://opendart.fss.or.kr/uss/umt/cmm/EgovMberSbscrbView.do" target="_blank" rel="noopener">opendart.fss.or.kr → 개발가이드·인증키 신청</a></div>' +
      '</div>';
  }

  function dartLiveHtml(c) {
    if (!STATE.dartKey) return '';
    var corp = c && (c.dart_corp_code || (c.__krx && c.__krx.corp_code));
    if (!STATE.dart || STATE.dart.code !== (c && c.code)) {
      return '<div class="dart-live"><div class="block-title" style="font-size:13px">DART OpenAPI 실시간 조회</div>' +
        (corp ? '<button id="dartLookup" class="btn-primary">이 기업 DART 조회</button>' +
                 '<span class="hint" style="margin-left:8px">DART 고유번호 ' + corp + '</span>'
               : '<div class="hint">이 종목은 DART 고유번호를 확보하지 못해 실시간 조회를 할 수 없습니다. ' +
                 'DART 공시통합검색에서 종목명으로 확인해 주세요.</div>') + '</div>';
    }
    var r = STATE.dart;
    if (r.error) {
      return '<div class="dart-live"><div class="block-title" style="font-size:13px">DART OpenAPI 실시간 조회</div>' +
        '<div class="note">' + r.error + '</div>' +
        '<div class="hint">브라우저 보안(CORS)으로 막힌 경우, 키를 알려 주시면 수집 스크립트가 DART OpenAPI로 ' +
        '기업개황·공시를 받아 리포트에 싣도록 만들 수 있습니다(python3 scripts/fetch_data.py --dart-key KEY).</div></div>';
    }
    var p = r.profile || {};
    var rows = Object.keys(p).map(function (k) {
      return '<div><span>' + k + '</span><b>' + p[k] + '</b></div>';
    }).join('');
    var list = (r.disclosures || []).map(function (d) {
      return '<li><span class="d-date">' + String(d.rcept_dt || '').slice(0, 10) + '</span>' +
        '<span class="d-title"><a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + (d.rcept_no || '') +
        '" target="_blank" rel="noopener">' + (d.report_nm || '') + '</a></span></li>';
    }).join('');
    return '<div class="dart-live"><div class="block-title" style="font-size:13px">DART OpenAPI 실시간 조회</div>' +
      (rows ? '<div class="kv-grid">' + rows + '</div>' : '<div class="hint">기업개황 응답이 비어 있습니다.</div>') +
      (list ? '<div class="block-title" style="margin-top:10px;font-size:13px">DART 공시</div><ul class="disc-list">' + list + '</ul>' : '') +
      '</div>';
  }

  function dartLookup(corpCode, code) {
    if (!STATE.dartKey || !corpCode) return;
    STATE.dartBusy = true;
    STATE.dart = { code: code, error: 'DART OpenAPI에 요청하는 중…' };
    renderCompany();
    var base = 'https://opendart.fss.or.kr/api/';
    var key = encodeURIComponent(STATE.dartKey);
    fetch(base + 'company.json?crtfc_key=' + key + '&corp_code=' + encodeURIComponent(corpCode), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (prof) {
        var st = prof && prof.status;
        if (st && st !== '000') {
          var msg = { '010': '인증키가 유효하지 않습니다(010).', '011': '사용할 수 없는 키입니다(011).',
                      '013': 'DART에 해당 기업 정보가 없습니다(013).', '020': '요청 한도를 초과했습니다(020).' }[st];
          STATE.dart = { code: code, error: msg || ((prof && prof.message) || ('status ' + st)) };
          STATE.dartBusy = false;
          renderCompany();
          return;
        }
        STATE.dart = { code: code, profile: prof || {}, disclosures: [] };
        STATE.dartBusy = false;
        renderCompany();
      })
      .catch(function (err) {
        STATE.dartBusy = false;
        STATE.dart = { code: code, error: 'DART OpenAPI 호출 실패: ' + String((err && err.message) || err) };
        renderCompany();
      });
  }

  function renderCompany() {
    var box = $('#companyBody');
    if (!box) return;
    var list = companyList();
    var quick = ['삼성전자', 'SK하이닉스', '현대차', 'NAVER', '셀트리온', '에코프로비엠', 'NVIDIA'];
    var quickChips = quick.filter(function (n) {
      return list.some(function (c) { return c.name === n; });
    }).map(function (n) {
      return '<button class="chip" data-company="' + n + '">' + n + '</button>';
    }).join('');

    var krxCount = krxItems().length;
    var html = '<div class="company-search">' +
      '<input id="companyQuery" type="search" aria-label="기업 검색" autocomplete="off" placeholder="종목명 · 종목코드 · 사업자등록번호(000-00-00000)" value="' +
      (STATE.companyQuery || '') + '" />' +
      '<button id="companySearchBtn" class="btn-primary">리포트 발행</button></div>' +
      '<div class="chips quick-chips">' + quickChips +
      (krxCount ? '<span class="hint" style="align-self:center">전 상장사 ' + krxCount + '종목 검색 가능</span>'
                : '<span class="hint" style="align-self:center">상장사 목록 불러오는 중…</span>') + '</div>' +
      '<div id="companySuggest" class="suggest"></div>' +
      dartPanelHtml();

    if (!list.length) {
      html += '<div class="note">기업분석 데이터(data/company_reports.json)를 불러오는 중이거나 수집되지 않았습니다.' +
        (STATE.companies && STATE.companies.error ? ' (' + STATE.companies.error + ')' : '') + '</div>';
    } else if (STATE.company) {
      html += STATE.company.__biz ? bizFallbackHtml(STATE.company.__biz) : reportHtml(STATE.company);
    } else if (STATE.companyBasic) {
      html += basicCardHtml(STATE.companyBasic);
    } else if (STATE.companyMiss) {
      html += '<div class="note">“' + STATE.companyMiss + '” 에 해당하는 기업을 찾지 못했습니다. ' +
        '종목명·종목코드로 다시 검색하거나, 사업자번호 10자리를 입력하시면 DART 조회 경로를 안내합니다.</div>';
    } else {
      html += '<div class="note">상세 리포트 ' + list.length + '개사 · 전 상장사 ' + krxCount + '종목을 검색할 수 있습니다. ' +
        '종목명·종목코드를 넣거나 위 칩을 누르세요. 상세 수록 종목은 재무·공시·차트까지 발행하고, ' +
        '그 외 상장사는 기본 정보와 네이버 증권·DART 바로가기를 보여 줍니다.</div>';
    }

    box.innerHTML = html;

    var input = $('#companyQuery');
    var run = function () {
      var q = input ? input.value : '';
      STATE.companyQuery = q;
      STATE.dart = null;
      var found = findCompany(q);
      STATE.company = (found && !found.__biz) ? found : null;
      STATE.companyBasic = null;
      STATE.companyMiss = '';
      if (!STATE.company) {
        var k = findKrx(q);
        if (k) STATE.companyBasic = k;
        else if (found && found.__biz) STATE.company = found;
        else STATE.companyMiss = q;
      }
      renderCompany();
    };
    if (input) {
      input.addEventListener('keydown', function (e) { if (e.key === 'Enter') run(); });
      input.addEventListener('input', function () {
        var box2 = $('#companySuggest');
        if (!box2) return;
        var sug = krxSuggest(input.value);
        box2.innerHTML = sug.length ? sug.map(function (c) {
          return '<button class="chip" data-suggest="' + c.code + '">' + c.name +
            ' <small>' + c.code + ' · ' + c.market + '</small></button>';
        }).join('') : '';
        $$('[data-suggest]', box2).forEach(function (b) {
          b.addEventListener('click', function () {
            var code = b.getAttribute('data-suggest');
            STATE.companyQuery = code;
            var found = findCompany(code);
            STATE.company = (found && !found.__biz) ? found : null;
            STATE.companyBasic = null; STATE.companyMiss = ''; STATE.dart = null;
            if (!STATE.company) {
              var k = findKrx(code);
              if (k) STATE.companyBasic = k; else STATE.companyMiss = code;
            }
            renderCompany();
          });
        });
      });
    }
    if ($('#companySearchBtn')) $('#companySearchBtn').addEventListener('click', run);
    $$('[data-company]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var n = b.getAttribute('data-company');
        STATE.companyQuery = n;
        STATE.dart = null;
        var found = findCompany(n);
        STATE.company = (found && !found.__biz) ? found : null;
        STATE.companyBasic = null; STATE.companyMiss = '';
        if (!STATE.company) {
          var k = findKrx(n);
          if (k) STATE.companyBasic = k; else STATE.companyMiss = n;
        }
        renderCompany();
      });
    });
    $$('#companyBody [data-fav]').forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        toggleFav(b.getAttribute('data-fav'));
      });
    });
    var keyInput = $('#dartKey');
    if ($('#dartSave')) {
      $('#dartSave').addEventListener('click', function () {
        STATE.dartKey = keyInput ? input_value(keyInput) : '';
        try { localStorage.setItem('si-dart-key', STATE.dartKey); } catch (e) {}
        STATE.dart = null;
        renderCompany();
      });
    }
    if ($('#dartClear')) {
      $('#dartClear').addEventListener('click', function () {
        STATE.dartKey = '';
        STATE.dart = null;
        try { localStorage.removeItem('si-dart-key'); } catch (e) {}
        renderCompany();
      });
    }
    if ($('#dartLookup')) {
      $('#dartLookup').addEventListener('click', function () {
        var c = STATE.company || STATE.companyBasic || {};
        dartLookup(c.dart_corp_code || (c.__krx && c.__krx.corp_code), c.code);
      });
    }
    if ($('#printReport')) {
      $('#printReport').addEventListener('click', function () { window.print(); });
    }
  }

  function input_value(el) { return el ? String(el.value || '').trim() : ''; }

  document.addEventListener('DOMContentLoaded', boot);
})();
