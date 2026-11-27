/* Stock Insight — app.js
   data/market_data.json 을 읽어 5개 탭을 렌더링한다. 외부 라이브러리는 차트(lightweight-charts)만 사용. */
(function () {
  'use strict';

  var STATE = {
    data: null,
    tab: 'indices',
    target: null,            // { type: 'index' | 'stock', key: string }
    filters: [],             // 선택된 스크리너 태그
    sort: { key: 'change_pct', dir: -1 },
    charts: [],
    syncing: false
  };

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
    ['#supplyBody', '#liquidityBody', '#screenBody', '#chartBody'].forEach(function (s) {
      var t = $(s); if (t) t.innerHTML = '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
    });
  }

  function bindTabs() {
    $$('.tab').forEach(function (btn) {
      btn.addEventListener('click', function () { switchTab(btn.getAttribute('data-tab')); });
    });
  }

  function switchTab(tab) {
    STATE.tab = tab;
    $$('.tab').forEach(function (b) { b.classList.toggle('is-active', b.getAttribute('data-tab') === tab); });
    ['indices', 'supply', 'liquidity', 'screener', 'chart'].forEach(function (t) {
      $('#panel-' + t).hidden = (t !== tab);
    });
    if (tab === 'chart' && STATE.data) renderChartTab();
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
  }

  /* ---------------------------------------------------------------- 지수 탭 */
  function renderIndices() {
    var d = STATE.data;
    var html = (d.indices || []).map(function (ix) {
      var pos = ix.ma_position_pct || {};
      var ma = ix.ma || {};
      return '<article class="card clickable" data-target="index:' + ix.key + '" tabindex="0" role="button">' +
        '<div class="card-top"><span class="card-name">' + ix.name + '</span>' +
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
        '<span class="badge">' + ix.trend + '</span></div>' +
        '</article>';
    }).join('');
    $('#indexGrid').innerHTML = html || '<div class="skeleton">지수 데이터가 없습니다.</div>';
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
      '<div class="note">' + (L.note || '') + '</div>';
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

  function renderScreener() {
    var counts = allTags();
    var order = ['저평가', 'PBR 1배 이하', '고배당', '과매도', '과매수', '정배열', '역배열',
                 'MACD 상향', 'MACD 하향', '거래량 급증', '고점 대비 -30%'];
    var chipHtml = order.filter(function (t) { return counts[t]; }).map(function (t) {
      return '<button class="chip' + (STATE.filters.indexOf(t) >= 0 ? ' on' : '') + '" data-tag="' + t + '">' +
        t + '<span class="cnt">' + counts[t] + '</span></button>';
    }).join('');

    var stocks = (STATE.data.stocks || []).filter(function (s) {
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

    var head = SCREEN_COLUMNS.map(function (c) {
      var ind = STATE.sort.key === c.key ? '<span class="sort-ind">' + (STATE.sort.dir > 0 ? '▲' : '▼') + '</span>' : '';
      return '<th data-sort="' + c.key + '">' + c.label + ind + '</th>';
    }).join('');

    var rows = stocks.map(function (s) {
      var m = s.macd || {};
      return '<tr>' +
        '<td class="name-cell" data-target="stock:' + s.code + '">' + s.name +
        '<small>' + s.code + ' · ' + (s.market === 'KR' ? '국내' : '미국') + ' · ' + (s.sector || '') + '</small></td>' +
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

    $('#screenBody').innerHTML =
      '<div class="chips">' + chipHtml + '</div>' +
      '<div class="hint" style="margin:-4px 0 10px">' + stocks.length + ' / ' + (STATE.data.stocks || []).length + '종목' +
      (STATE.filters.length ? ' · 선택 조건을 모두 만족하는 종목' : ' · 전체') + '</div>' +
      '<div class="table-wrap"><table><thead><tr>' + head + '</tr></thead><tbody>' +
      (rows || '<tr><td colspan="11" style="text-align:center;padding:26px">조건에 맞는 종목이 없습니다.</td></tr>') +
      '</tbody></table></div>' +
      '<div class="note">PER·PBR·배당수익률은 국내 종목은 NAVER(최근 결산 기준), 미국 종목은 Yahoo Finance 기준입니다. ' +
      '거래량배는 당일 거래량 ÷ 직전 20거래일 평균입니다. 값이 없는 항목은 원천 미제공으로 표시하지 않았습니다.</div>';

    $$('[data-tag]', $('#screenBody')).forEach(function (b) {
      b.addEventListener('click', function () {
        var t = b.getAttribute('data-tag');
        var i = STATE.filters.indexOf(t);
        if (i >= 0) STATE.filters.splice(i, 1); else STATE.filters.push(t);
        renderScreener();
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
      return ix ? { kind: 'index', obj: ix, name: ix.name, code: ix.symbol, currency: ix.currency } : null;
    }
    var s = (d.stocks || []).filter(function (x) { return x.code === t.key; })[0];
    return s ? { kind: 'stock', obj: s, name: s.name, code: s.code, currency: s.market === 'US' ? 'USD' : 'KRW' } : null;
  }

  function renderChartTab() {
    var cur = currentSeries();
    if (!cur) {
      $('#chartBody').innerHTML = '<div class="skeleton">표시할 종목/지수가 없습니다.</div>';
      return;
    }
    var d = STATE.data;
    var options = '<optgroup label="지수">' + (d.indices || []).map(function (x) {
      return '<option value="index:' + x.key + '"' + (cur.kind === 'index' && cur.obj.key === x.key ? ' selected' : '') + '>' + x.name + '</option>';
    }).join('') + '</optgroup>' +
      '<optgroup label="국내 종목">' + (d.stocks || []).filter(function (x) { return x.market === 'KR'; }).map(function (x) {
        return '<option value="stock:' + x.code + '"' + (cur.kind === 'stock' && cur.obj.code === x.code ? ' selected' : '') + '>' + x.name + '</option>';
      }).join('') + '</optgroup>' +
      '<optgroup label="미국 종목">' + (d.stocks || []).filter(function (x) { return x.market === 'US'; }).map(function (x) {
        return '<option value="stock:' + x.code + '"' + (cur.kind === 'stock' && cur.obj.code === x.code ? ' selected' : '') + '>' + x.name + '</option>';
      }).join('') + '</optgroup>';

    var o = cur.obj;
    var sig = o.signal || {};
    var levels = [
      ['저항 R2', (o.resistance || {}).r2], ['저항 R1', (o.resistance || {}).r1],
      ['지지 S1', (o.support || {}).s1], ['지지 S2', (o.support || {}).s2]
    ];
    var score = typeof sig.score === 'number' ? sig.score : 0;
    var scoreW = Math.min(50, Math.abs(score) / 5 * 50);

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

    $('#chartBody').innerHTML =
      '<div class="chart-toolbar">' +
        '<select id="symbolSelect" aria-label="종목 또는 지수 선택">' + options + '</select>' +
        '<span class="pill">' + (cur.kind === 'index' ? '지수' : (o.market === 'KR' ? '국내 종목' : '미국 종목')) + '</span>' +
        '<span class="pill">일봉 6개월</span>' +
        '<span class="pill" id="rangeStats"></span>' +
      '</div>' +
      '<div class="chart-grid">' +
        '<div class="chart-stack">' +
          '<div class="pane-label"><span>' + cur.name + ' · ' + cur.code + '</span><span id="ohlcNow"></span></div>' +
          '<div id="priceChart"></div>' +
          '<div class="pane-label"><span>RSI(14)</span><span id="rsiNow"></span></div>' +
          '<div id="rsiChart"></div>' +
          '<div class="pane-label"><span>MACD(12,26,9)</span><span id="macdNow"></span></div>' +
          '<div id="macdChart"></div>' +
        '</div>' +
        '<div class="signal-card">' +
          '<div class="signal-head"><div><div class="hint">기술적 지표 종합</div>' +
          '<div class="signal-label">' + (sig.label || '—') + '</div></div>' +
          '<div style="text-align:right"><div class="price" style="font-size:20px">' + fmtPrice(o.close, cur.currency) + '</div>' +
          '<div class="chg ' + cls(o.change_pct) + '">' + pct(o.change_pct) + '</div></div></div>' +
          '<div class="score-track"><i style="' + (score >= 0
            ? 'left:50%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--up')
            : 'right:50%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--down')) + '"></i></div>' +
          '<div class="score-scale"><span>매도</span><span>관망</span><span>매수</span></div>' +
          '<ul class="reason-list">' + (sig.reasons || []).map(function (r) { return '<li>' + r + '</li>'; }).join('') + '</ul>' +
          '<div class="price-levels">' + levels.map(function (l) {
            return '<div class="level"><span>' + l[0] + '</span><b>' + fmtPrice(l[1], cur.currency) + '</b></div>';
          }).join('') + '</div>' +
          '<div class="badges" style="margin-top:12px">' + sigBadge(sig) +
          '<span class="badge">' + (o.trend || '—') + '</span><span class="badge">' + (o.ma_alignment || '—') + '</span>' +
          '<span class="badge">RSI ' + fmt(o.rsi14, 1) + '</span>' +
          '<span class="badge">거래량 ' + fmt(o.volume_ratio, 2) + '배</span></div>' +
          '<div style="margin-top:14px">' + fundamentals + '</div>' +
        '</div>' +
      '</div>' +
      '<div class="note"><b>참고 안내</b> 이 탭의 매수/매도 판단은 RSI·MACD·이동평균 배열·볼린저밴드·거래량을 ' +
      '합산한 <b>기술적 지표 기반 참고 시그널</b>이며 투자 자문이 아닙니다. 지지·저항은 최근 20·60거래일 ' +
      '고저점으로 계산한 참고 가격대이고, 미래 수익을 보장하지 않습니다. ' +
      '시세 출처: ' + (cur.kind === 'stock' && o.market === 'KR' ? 'NAVER(종가)/Yahoo(일봉)' : 'Yahoo Finance') +
      (o.close_source_note ? ' — ' + o.close_source_note : '') + '</div>';

    var sel = $('#symbolSelect');
    if (sel) {
      sel.addEventListener('change', function () {
        var v = sel.value.split(':');
        STATE.target = { type: v[0], key: v[1] };
        renderChartTab();
      });
    }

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

    var candleSeries = priceChart.addCandlestickSeries({
      upColor: cssVar('--up'), downColor: cssVar('--down'),
      borderVisible: false,
      wickUpColor: cssVar('--up'), wickDownColor: cssVar('--down'),
      priceFormat: { type: 'price', precision: cur.currency === 'USD' ? 2 : 1, minMove: cur.currency === 'USD' ? 0.01 : 0.1 }
    });
    candleSeries.setData(candles);

    var ma20 = sma(closes, 20), ma60 = sma(closes, 60), bb = bollCalc(closes, 20, 2);
    function lineData(arr) {
      var out = [];
      arr.forEach(function (v, i) { if (v !== null && v !== undefined) out.push({ time: times[i], value: v }); });
      return out;
    }
    var ma20Series = priceChart.addLineSeries({ color: '#f0a04b', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    ma20Series.setData(lineData(ma20));
    var ma60Series = priceChart.addLineSeries({ color: '#7a8cff', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    ma60Series.setData(lineData(ma60));
    var bbUp = priceChart.addLineSeries({ color: 'rgba(140,160,200,.55)', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    bbUp.setData(lineData(bb.upper));
    var bbLo = priceChart.addLineSeries({ color: 'rgba(140,160,200,.55)', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    bbLo.setData(lineData(bb.lower));

    // 지지/저항 참고선
    var res = o.resistance || {}, sup = o.support || {};
    var lastVal = closes[closes.length - 1];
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

    // RSI
    var rsiEl = $('#rsiChart');
    var rsiChart = LightweightCharts.createChart(rsiEl, Object.assign(chartBaseOptions(rsiEl.clientHeight || 108), {
      width: rsiEl.clientWidth || width,
      rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.15, bottom: 0.15 } }
    }));
    STATE.charts.push(rsiChart);
    var rsiSeries = rsiChart.addLineSeries({ color: cssVar('--accent'), lineWidth: 1.6, priceLineVisible: false, lastValueVisible: true });
    rsiSeries.setData(lineData(rsiCalc(closes, 14)));
    [30, 70].forEach(function (lvl) {
      rsiSeries.createPriceLine({ price: lvl, color: cssVar('--text-faint'), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: String(lvl) });
    });

    // MACD
    var macdEl = $('#macdChart');
    var macdChart = LightweightCharts.createChart(macdEl, Object.assign(chartBaseOptions(macdEl.clientHeight || 128), {
      width: macdEl.clientWidth || width,
      rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.2, bottom: 0.2 } }
    }));
    STATE.charts.push(macdChart);
    var mv = macdCalc(closes);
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

    // 시간축 동기화
    var charts = [priceChart, rsiChart, macdChart];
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
    $('#ohlcNow').textContent = 'O ' + fmt(c.open[lastIdx], 2) + '  H ' + fmt(c.high[lastIdx], 2) +
      '  L ' + fmt(c.low[lastIdx], 2) + '  C ' + fmt(c.close[lastIdx], 2);
    var rsiVal = rsiCalc(closes, 14)[lastIdx];
    $('#rsiNow').textContent = rsiVal === null ? '—' : rsiVal.toFixed(1);
    var mvLast = mv.hist[lastIdx];
    $('#macdNow').textContent = mvLast === null ? '—' : (mvLast >= 0 ? '+' : '') + mvLast.toFixed(2);
    var hi = Math.max.apply(null, c.high), lo = Math.min.apply(null, c.low);
    $('#rangeStats').textContent = '구간 ' + fmt(lo, 2) + ' ~ ' + fmt(hi, 2);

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

  document.addEventListener('DOMContentLoaded', boot);
})();
