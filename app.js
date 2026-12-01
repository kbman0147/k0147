/* Stock Insight — app.js
   data/market_data.json·company_reports.json 을 읽어 7개 탭을 렌더링한다. 외부 라이브러리는 차트(lightweight-charts)만 사용. */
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
    tech: { ma: true, bb: true, macd: true, rsi: true, ichimoku: false, sr: true, fib: true, stoch: true },
    period: '6M',            // 차트 기간 3M / 6M / 1Y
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
    dartBusy: false,
    portfolio: [],           // 보유종목 [{code,name,market,avg,qty,targetPct,stopPct,sample}]
    pfCode: '',              // 보유종목 입력 중인 종목코드
    pfQuery: '',             // 보유종목 검색어
    pfMsg: '',               // 보유종목 안내문
    pfEdit: '',              // 수정 중인 종목코드
    pfForm: { avg: '', qty: '', targetPct: '15', stopPct: '7' },
    etf: null,               // ETF 전체 목록(market_data.json.etf_list 가 없을 때 지연 로드)
    etfLoading: false,
    etfIndex: {}             // ETF 목록 코드→행 색인(검색·평가용)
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

  /* ---------------------------------------------------------------- 보유종목(localStorage) */
  function loadPortfolio() {
    try {
      var raw = localStorage.getItem('si-portfolio');
      var a = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(a)) return [];
      return a.filter(function (h) { return h && h.code; }).map(function (h) {
        return {
          code: String(h.code), name: String(h.name || h.code), market: h.market || 'KR',
          avg: Number(h.avg) || 0, qty: Number(h.qty) || 0,
          targetPct: h.targetPct === undefined || h.targetPct === null ? 15 : Number(h.targetPct),
          stopPct: h.stopPct === undefined || h.stopPct === null ? 7 : Number(h.stopPct),
          sample: !!h.sample
        };
      });
    } catch (e) { return []; }
  }
  function savePortfolio() {
    try { localStorage.setItem('si-portfolio', JSON.stringify(STATE.portfolio)); } catch (e) {}
  }
  function stockByCode(code) {
    var list = (STATE.data && STATE.data.stocks) || [];
    for (var i = 0; i < list.length; i++) if (String(list[i].code) === String(code)) return list[i];
    return null;
  }
  function companyByCode(code) {
    var list = companyList();
    for (var i = 0; i < list.length; i++) if (String(list[i].code) === String(code)) return list[i];
    return null;
  }
  function krxByCode(code) {
    var list = krxItems();
    for (var i = 0; i < list.length; i++) if (String(list[i].code) === String(code)) return list[i];
    return null;
  }
  function portfolioStock(h) { return stockByCode(h.code); }

  /* ---------------------------------------------------------------- ETF */
  /* ETF 는 두 층으로 다룬다.
     ① market_data.json 의 stocks 중 asset_type='ETF' → 일반 종목과 같은 4축 정밀 차트·지지/저항·타이밍
     ② market_data.json.etf_list(국내 상장 ETF 전체) → 현재가·등락률로 평가금액·손익·비중까지만 계산하고,
        상세 일봉이 없으므로 타이밍은 목표 수익률·손절 기준 대비 현재 수익률로만 판단한다. */
  function etfBox() {
    var d = STATE.data || {};
    return d.etf_list || STATE.etf || null;
  }
  function etfList() {
    var box = etfBox();
    return (box && box.items) || [];
  }
  function rebuildEtfIndex() {
    var m = {};
    etfList().forEach(function (e) { if (e && e.code) m[String(e.code)] = e; });
    STATE.etfIndex = m;
  }
  function etfByCode(code) {
    var m = STATE.etfIndex || {};
    return m[String(code)] || null;
  }
  function isEtfAsset(o) {
    return !!o && (o.asset_type === 'ETF' || o.assetType === 'ETF');
  }
  function etfBadge(title) {
    return '<span class="etf-badge" title="' + (title || '상장지수펀드(ETF)') + '">ETF</span>';
  }
  /* ETF 분류 표기 — sector 에 이미 'ETF · '가 붙어 있으면 떼고 한 번만 붙인다. */
  function etfSectorLabel(o) {
    var s = String((o && o.sector) || '').replace(/^ETF\s*·\s*/, '');
    return 'ETF · ' + (s || ((o && o.market === 'US') ? '미국' : '국내'));
  }
  /* 종목코드 하나를 종목/ETF/상장사 목록 어디서든 찾아 공통 형태로 돌려준다. */
  function assetByCode(code) {
    var s = stockByCode(code);
    if (s) return { code: s.code, name: s.name, market: s.market || 'KR',
                    assetType: s.asset_type || 'STOCK', stock: s, etf: null, krx: null, hasChart: true };
    var e = etfByCode(code);
    if (e) return { code: e.code, name: e.name, market: e.market || 'KR',
                    assetType: 'ETF', stock: null, etf: e, krx: null, hasChart: false };
    var k = krxByCode(code);
    if (k) return { code: k.code, name: k.name, market: 'KR',
                    assetType: 'STOCK', stock: null, etf: null, krx: k, hasChart: false };
    return null;
  }
  function assetLabel(a) {
    if (!a) return '시세 미수록';
    if (a.assetType === 'ETF') return 'ETF · ' + (a.market === 'US' ? '미국' : '국내');
    if (a.stock) return (a.stock.market === 'US' ? '미국' : (a.stock.krx || '국내'));
    if (a.krx) return (a.krx.market || '국내') + ' · 시세 미수록';
    return '시세 미수록';
  }
  /* 종목명·코드·검색 키워드를 공백 무시하고 비교한다(예: 'S&P500' ↔ 'S&P 500'). */
  function assetMatch(q, name, code, keys) {
    var ql = String(q || '').toLowerCase();
    var qn = ql.replace(/\s+/g, '');
    if (!qn) return false;
    var nm = String(name || '').toLowerCase();
    if (nm.indexOf(ql) >= 0 || nm.replace(/\s+/g, '').indexOf(qn) >= 0) return true;
    if (String(code || '').toLowerCase().indexOf(ql) >= 0) return true;
    for (var i = 0; i < (keys || []).length; i++) {
      if (String(keys[i]).toLowerCase().replace(/\s+/g, '').indexOf(qn) >= 0) return true;
    }
    return false;
  }
  /* ETF 목록을 아직 못 받았으면 data/etf_list.json 을 한 번만 지연 로드한다. */
  function loadEtfList() {
    if (STATE.etf || STATE.etfLoading || etfList().length) return;
    STATE.etfLoading = true;
    fetch('data/etf_list.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        STATE.etf = json; STATE.etfLoading = false; rebuildEtfIndex();
        if (STATE.tab === 'portfolio' && STATE.data) renderPortfolio();
      })
      .catch(function () { STATE.etfLoading = false; });
  }

  var TECH_ORDER = ['ma', 'bb', 'macd', 'rsi', 'ichimoku'];
  var TECH_LABEL = { ma: '이동평균선', bb: '볼린저 밴드', macd: 'MACD', rsi: 'RSI', ichimoku: '일목균형표' };
  var BIAS_LABEL = { buy: '매수 우위', sell: '매도 우위', neutral: '중립' };
  var OVERLAY_ORDER = ['sr', 'fib'];
  var OVERLAY_LABEL = { sr: '지지·저항선', fib: '피보나치' };
  var PERIODS = [{ key: '3M', bars: 63, label: '3개월' }, { key: '6M', bars: 126, label: '6개월' },
                 { key: '1Y', bars: 250, label: '1년' }];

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
    return fmt(v, Math.abs(v) >= 1000 ? 0 : 1);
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
    STATE.portfolio = loadPortfolio();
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
        rebuildEtfIndex();
        $('#errorBox').hidden = true;
        renderAll();
        loadCompanies();
        loadKrx();
        if (!etfList().length) loadEtfList();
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
    ['#supplyBody', '#liquidityBody', '#screenBody', '#chartBody', '#portfolioBody', '#companyBody'].forEach(function (s) {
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
    ['indices', 'supply', 'liquidity', 'screener', 'chart', 'portfolio', 'company'].forEach(function (t) {
      $('#panel-' + t).hidden = (t !== tab);
    });
    if (tab === 'chart' && STATE.data) renderChartTab();
    if (tab === 'portfolio' && STATE.data) renderPortfolio();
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
      (counts.indices || 0) + '개 지수 · ' + (counts.stocks || 0) + '개 종목' +
      (counts.stocks_etf ? ' (ETF ' + counts.stocks_etf + '종 상세)' : '') +
      (counts.etf_list ? ' · ETF 목록 ' + fmt(counts.etf_list, 0) + '종' : '') +
      ' · 수집 ' + fmtDateTime(meta.generated_at);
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
    if (STATE.tab === 'portfolio') renderPortfolio();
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

  /* ---------------------------------------------------------------- 오늘의 시황 스트립 */
  function stripIndexCard(ix) {
    return '<div class="strip-item clickable" data-target="index:' + ix.key + '" tabindex="0" role="button">' +
      '<span class="strip-label">' + ix.name + '</span>' +
      '<b class="' + cls(ix.change_pct) + '">' + fmt(ix.close, 2) + '</b>' +
      '<small class="' + cls(ix.change_pct) + '">' + arrow(ix.change_pct) + ' ' + pct(ix.change_pct) + '</small></div>';
  }

  function renderMarketStrip() {
    var d = STATE.data || {};
    var box = $('#marketStrip');
    if (!box) return;
    var indices = d.indices || [];
    var byKey = {};
    indices.forEach(function (ix) { byKey[ix.key] = ix; });
    var wanted = ['KOSPI', 'KOSDAQ', 'SP500', 'NASDAQ'];
    var picks = wanted.map(function (k) { return byKey[k]; }).filter(Boolean);
    var html = '<div class="strip-title"><b>오늘의 시황</b><span class="hint" id="stripAsOf">' +
      '기준 ' + fmtBizDate((d.meta || {}).data_date) + ' · 지수·환율·금리</span></div><div class="strip-row">';
    html += picks.map(stripIndexCard).join('');

    var fx = (d.fx || {}).items || [];
    html += fx.map(function (x) {
      var unit = x.unit ? '<small class="unit">' + x.unit + '</small>' : '';
      return '<div class="strip-item"><span class="strip-label">' + x.name + ' <em>' + x.pair + '</em></span>' +
        '<b>' + fmt(x.value, x.digits === undefined ? 2 : x.digits) + unit + '</b>' +
        '<small class="' + cls(x.change_pct) + '">' + arrow(x.change_pct) + ' ' + pct(x.change_pct) + '</small></div>';
    }).join('');

    var bonds = ((d.bonds || {}).items) || [];
    var us10 = null;
    for (var i = 0; i < bonds.length; i++) if (bonds[i].key === 'US10Y') us10 = bonds[i];
    if (us10) {
      html += '<div class="strip-item"><span class="strip-label">미 국채 10년</span><b>' +
        fmt(us10.value, 3) + '<small class="unit">%</small></b><small class="' + cls(us10.bp) + '">' +
        (us10.bp === null || us10.bp === undefined ? '—' : (us10.bp > 0 ? '+' : '') + fmt(us10.bp, 1) + 'bp') + '</small></div>';
    }
    var liq = (d.liquidity || {}).indicators || [];
    liq.forEach(function (x) {
      if (x.key !== 'VIX') return;
      html += '<div class="strip-item"><span class="strip-label">VIX(변동성)</span><b>' + fmt(x.value, 2) + '</b>' +
        '<small class="' + cls(x.change_pct) + '">' + arrow(x.change_pct) + ' ' + pct(x.change_pct) + '</small></div>';
    });
    html += '</div>' +
      '<div class="hint strip-note">지수·환율·금리는 각 원천의 마지막 확정값이며 실시간이 아닙니다. 환율은 1단위당 표기(달러/엔=1달러당 엔)입니다.</div>';
    box.innerHTML = html;
    bindTargetCards(box);
  }

  function renderIndices() {
    var d = STATE.data, list = d.indices || [];
    renderMarketStrip();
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
        (isEtfAsset(s) ? ' ' + etfBadge() : '') +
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

  function axisTableHtml(p) {
    if (!p || !p.axes) return '';
    var rows = p.axes.map(function (ax) {
      var w = Math.min(50, Math.abs(ax.score) / 2);   // -100~100 → 막대 0~50%
      var bar = ax.score >= 0
        ? '<i style="left:50%;width:' + w.toFixed(1) + '%;background:' + cssVar('--up') + '"></i>'
        : '<i style="left:' + (50 - w).toFixed(1) + '%;width:' + w.toFixed(1) + '%;background:' + cssVar('--down') + '"></i>';
      var items = (ax.items || []).map(function (it) {
        var sc = it.score === null || it.score === undefined ? 0 : it.score;
        return '<li><span class="ax-item-label">' + it.label + '</span>' +
          '<span class="ax-item-value">' + it.value + '</span>' +
          '<em class="' + cls(sc) + '">' + (sc > 0 ? '+' : '') + fmt(sc, 2) + '</em></li>';
      }).join('');
      return '<div class="axis">' +
        '<div class="axis-head"><b>' + ax.name + '</b><span class="axis-score ' + cls(ax.score) + '">' +
          (ax.score > 0 ? '+' : '') + fmt(ax.score, 1) + '</span>' +
          '<span class="axis-weight">가중 ' + Math.round(ax.weight * 100) + '%</span></div>' +
        '<div class="score-track axis-track">' + bar + '</div>' +
        '<div class="axis-summary">' + (ax.summary || '') + '</div>' +
        '<ul class="axis-items">' + items + '</ul></div>';
    }).join('');
    return '<div class="axis-grid">' + rows + '</div>';
  }

  function patternsHtml(p) {
    if (!p || !(p.patterns || []).length) {
      return '<div class="hint">최근 3개월 안에 뚜렷한 패턴 신호가 없습니다.</div>';
    }
    return '<div class="pattern-list">' + p.patterns.map(function (pt) {
      var dirCls = pt.dir === 'up' ? 'up' : (pt.dir === 'down' ? 'down' : 'flat');
      return '<span class="pattern ' + dirCls + '" title="' + (pt.date || '') + '">' +
        '<b>' + pt.text + '</b><small>' + (pt.date || '') + (pt.ago !== undefined ? ' · ' + pt.ago + '거래일 전' : '') + '</small></span>';
    }).join('') + '</div>';
  }

  function precisionIndicatorsHtml(p, cur, isIndex) {
    if (!p || !p.indicators) return '';
    var ind = p.indicators;
    var st = ind.stoch || {}, ax = ind.adx || {}, at = ind.atr || {}, ob = ind.obv || {}, bb = ind.bollinger || {};
    var lv = function (v) { return fmtLevel(v, cur, isIndex); };
    var fib = (p.fib && p.fib.levels) || [];
    var piv = p.pivots || {};
    var cells = [
      ['스토캐스틱 %K / %D', fmt(st.k, 1) + ' / ' + fmt(st.d, 1) + '<small>' + (st.state || '') + '</small>'],
      ['ADX / +DI / -DI', fmt(ax.value, 1) + '<small>' + (ax.state || '') + ' · ' + (ax.direction || '') + ' (' +
        fmt(ax.plus_di, 1) + ' / ' + fmt(ax.minus_di, 1) + ')</small>'],
      ['ATR(14)', lv(at.value) + '<small>종가의 ' + fmt(at.pct, 2) + '%</small>'],
      ['OBV', (ob.state || '—') + '<small>' + (ob.slope20 === null || ob.slope20 === undefined ? '' :
        (ob.slope20 > 0 ? '+' : '') + fmt(ob.slope20, 0) + ' (20일)') + '</small>'],
      ['볼린저 %B / 밴드폭', fmt(bb.percent_b, 0) + '% / ' + fmt(bb.width_pct, 1) + '%' +
        '<small>' + (bb.squeeze ? '밴드 수축(스퀴즈)' : '') + '</small>']
    ].map(function (c) {
      return '<div class="pi-cell"><span>' + c[0] + '</span><b>' + c[1] + '</b></div>';
    }).join('');

    var fibRow = fib.map(function (f) {
      return '<div class="ladder-row"><span>피보나치 ' + fmt(f.ratio, 1) + '%</span><b>' + lv(f.price) + '</b>' +
        '<em class="' + cls(f.price - (p.close || 0)) + '">' + (p.close ? pct((f.price / p.close - 1) * 100, 1) : '') + '</em></div>';
    }).join('');
    var pivRow = ['r2', 'r1', 'p', 's1', 's2'].map(function (k) {
      if (piv[k] === null || piv[k] === undefined) return '';
      var nm = { r2: '저항 R2', r1: '저항 R1', p: '피봇 P', s1: '지지 S1', s2: '지지 S2' }[k];
      return '<div class="ladder-row"><span>' + nm + '</span><b>' + lv(piv[k]) + '</b></div>';
    }).join('');

    return '<div class="card precision-card" style="margin-bottom:12px">' +
      '<div class="block-title">정밀 지표 <span class="hint" style="font-weight:400">일봉 실데이터로 계산 · 추정 없음</span></div>' +
      '<div class="pi-grid">' + cells + '</div>' +
      '<div class="ladder-grid">' +
        '<div><div class="ladder-title">피보나치 되돌림 <span class="hint" style="font-weight:400">' +
          (p.fib ? p.fib.note + ' · 최근 120봉' : '') + '</span></div>' + (fibRow || '<div class="hint">산출 불가</div>') + '</div>' +
        '<div><div class="ladder-title">피봇 지지·저항</div>' + (pivRow || '<div class="hint">산출 불가</div>') + '</div>' +
      '</div>' +
    '</div>';
  }

  function adviceHtml(o, cur, isIndex) {
    var a = o.advice;
    if (!a) return '';
    var p = o.precision || null;
    var lv = a.levels || {};
    var countChip = function (n, label, cl) {
      return '<span class="cnt-chip ' + cl + '">' + label + ' <b>' + n + '</b></span>';
    };
    var c = a.counts || {};
    var close = o.close;
    var boxes = [
      ['entry1', '1차 매수 참고', lv.entry1],
      ['entry2', '2차 분할 매수', lv.entry2],
      ['target1', '1차 목표가', lv.target1],
      ['target2', '2차 목표가', lv.target2],
      ['stop', '손절 기준가', lv.stop]
    ].filter(function (b) { return b[2]; }).map(function (b) {
      var box = b[2];
      var dist = (close && box.price) ? (box.price / close - 1) * 100 : null;
      return '<div class="level-box ' + b[0] + '"><span>' + b[1] + '</span>' +
        '<b>' + fmtLevel(box.price, cur, isIndex) + '</b>' +
        '<em class="dist ' + cls(dist) + '">' + (dist === null ? '' : pct(dist, 1)) + '</em>' +
        '<small>' + (box.label || '') + '</small></div>';
    }).join('');

    var verdict = (p && p.verdict) || a.verdict || '—';
    var tone = (p && p.tone) || a.tone || 'neutral';
    var scoreTxt = (p ? '4축 종합 ' + signed(p.score, 1) + ' / 100' : '합산 점수 ' + signed(a.score, 0) + ' / 10');

    return '<div class="advice-card tone-' + tone + '">' +
      '<div class="advice-head">' +
        '<div><div class="hint">정밀 매수·매도 타이밍 (추세·모멘텀·변동성·수급 4축 + 5대 기법)</div>' +
        '<div class="advice-verdict">' + verdict + '</div>' +
        '<div class="advice-counts">' + countChip(c.buy || 0, '매수', 'up') +
          countChip(c.neutral || 0, '중립', 'flat') + countChip(c.sell || 0, '매도', 'down') +
          '<span class="advice-score">5기법 ' + signed(a.score, 0) + '/10 · ' + scoreTxt + '</span></div></div>' +
        '<div class="advice-rr"><span>손익비</span><b>' +
          (lv.risk_reward === null || lv.risk_reward === undefined ? '—' : fmt(lv.risk_reward, 2) + ' : 1') +
          '</b><small>ATR14 ' + fmtLevel(lv.atr14, cur, isIndex) + '</small></div>' +
      '</div>' +
      '<ul class="advice-lines">' + (a.rationale || []).map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' +
      (p && p.flags && p.flags.length
        ? '<div class="flag-row">' + p.flags.map(function (f) { return '<span class="flag">' + f + '</span>'; }).join('') + '</div>' : '') +
      '<div class="levels-grid">' + boxes + '</div>' +
      '<div class="advice-note">' + (a.disclaimer || '기술적 지표 기반 참고용 분석입니다. 최종 투자 판단은 본인 책임입니다.') + '</div>' +
      '</div>' +
      (p ? '<div class="card precision-card" style="margin-bottom:12px">' +
        '<div class="block-title">4축 정밀 점수 <span class="hint" style="font-weight:400">추세 35% · 모멘텀 30% · 거래량 20% · 변동성 15%</span></div>' +
        axisTableHtml(p) +
        '<div class="block-title" style="margin-top:16px">패턴·신호 탐지</div>' + patternsHtml(p) +
      '</div>' : '');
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
    var overlays = OVERLAY_ORDER.map(function (k) {
      return '<button class="chip' + (STATE.tech[k] ? ' on' : '') + '" data-tech="' + k + '">' +
        OVERLAY_LABEL[k] + '</button>';
    }).join('');
    var panes = '<button class="chip' + (STATE.tech.stoch ? ' on' : '') + '" data-tech="stoch">스토캐스틱 패널</button>';
    return '<div class="tech-toggle"><span class="tech-toggle-label">차트 표시</span>' + chips + overlays + panes +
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
    var favLabel = STATE.chartFavOnly ? ' · 관심종목' : '';
    function stockOpts(test) {
      return (d.stocks || []).filter(function (x) {
        return test(x) && (!STATE.chartFavOnly || isFav(x.code));
      }).map(function (x) {
        return '<option value="stock:' + x.code + '"' + (cur.kind === 'stock' && cur.obj.code === x.code ? ' selected' : '') + '>' + x.name + '</option>';
      }).join('');
    }
    function optGroup(label, test) {
      var body = stockOpts(test);
      return body ? '<optgroup label="' + label + favLabel + '">' + body + '</optgroup>' : '';
    }
    var options = indexGroups +
      optGroup('국내 종목', function (x) { return !isEtfAsset(x) && x.market === 'KR'; }) +
      optGroup('국내 ETF', function (x) { return isEtfAsset(x) && x.market === 'KR'; }) +
      optGroup('미국 종목', function (x) { return !isEtfAsset(x) && x.market === 'US'; }) +
      optGroup('미국 ETF', function (x) { return isEtfAsset(x) && x.market === 'US'; });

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
    if (cur.kind === 'stock' && isEtfAsset(o)) {
      /* ETF 는 기업 실적·밸류에이션이 없다 → PER/PBR 대신 ETF 고유 정보를 보여 준다. */
      fundamentals = '<table class="mini-table">' +
        '<tr><td>자산구분</td><td>ETF (기업 실적 없음)</td></tr>' +
        (o.category ? '<tr><td>분류</td><td>' + o.category + '</td></tr>' : '') +
        (o.nav !== null && o.nav !== undefined
          ? '<tr><td>NAV</td><td>' + fmtPrice(o.nav, cur.currency) + '</td></tr>' : '') +
        (o.deviation_pct !== null && o.deviation_pct !== undefined
          ? '<tr><td>NAV 괴리율</td><td class="' + cls(o.deviation_pct) + '">' + pct(o.deviation_pct, 2) + '</td></tr>' : '') +
        (o.aum_krw ? '<tr><td>순자산(설정액)</td><td>' + capFmt(o.aum_krw) + '원</td></tr>' : '') +
        (o.value_krw ? '<tr><td>거래대금</td><td>' + capFmt(o.value_krw) + '원</td></tr>' : '') +
        (o.return_3m !== null && o.return_3m !== undefined
          ? '<tr><td>3개월 수익률</td><td class="' + cls(o.return_3m) + '">' + pct(o.return_3m, 2) + '</td></tr>' : '') +
        '<tr><td>52주 최고/최저</td><td>' + fmtPrice(o.high52, cur.currency) + ' / ' + fmtPrice(o.low52, cur.currency) + '</td></tr>' +
        '</table>';
    } else if (cur.kind === 'stock') {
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
    var stochPane = STATE.tech.stoch
      ? '<div class="pane-label"><span>스토캐스틱 슬로우(%K 14·3 / %D 3)</span><span id="stochNow"></span></div><div id="stochChart"></div>' : '';
    var periodInfo = PERIODS.filter(function (p) { return p.key === STATE.period; })[0] || PERIODS[1];
    var periodBtns = PERIODS.map(function (p) {
      return '<button class="chip period-chip' + (STATE.period === p.key ? ' on' : '') + '" data-period="' + p.key +
        '" title="일봉 ' + p.label + '">' + p.key + '</button>';
    }).join('');

    $('#chartBody').innerHTML =
      adviceHtml(o, cur.currency, isIndex) +
      precisionIndicatorsHtml(o.precision, cur.currency, isIndex) +
      techTableHtml(o) +
      '<div class="chart-toolbar">' +
        '<select id="symbolSelect" aria-label="종목 또는 지수 선택">' + options + '</select>' +
        (cur.kind === 'stock' ? starBtn(cur.obj.code, 'star-lg') : '') +
        '<button class="chip fav-chip' + (STATE.chartFavOnly ? ' on' : '') + '" data-chartfav="1">★ 관심종목만</button>' +
        '<div class="period-group"><span class="tech-toggle-label">기간</span>' + periodBtns + '</div>' +
        '<span class="pill">' + (isIndex ? ('지수 · ' + (o.region || '')) :
          (isEtfAsset(o) ? etfSectorLabel(o) :
            (o.market === 'KR' ? (o.krx || '국내 종목') : '미국 종목'))) + '</span>' +
        '<span class="pill">일봉 ' + periodInfo.label + ' · 보관 최대 1년(250봉)</span>' +
        '<span class="pill" id="rangeStats"></span>' +
      '</div>' +
      techToggleHtml() +
      '<div class="chart-grid">' +
        '<div class="chart-stack">' +
          '<div class="pane-label"><span>' + cur.name + ' · ' + cur.code + '</span><span id="ohlcNow"></span></div>' +
          '<div id="priceChart"></div>' +
          rsiPane +
          macdPane +
          stochPane +
        '</div>' +
        '<div class="signal-card">' +
          '<div class="signal-head"><div><div class="hint">기술적 지표 종합</div>' +
          '<div class="signal-label">' + (sig.label || '—') + '</div></div>' +
          '<div style="text-align:right"><div class="price" style="font-size:20px">' +
          (isIndex ? fmt(o.close, 2) : fmtPrice(o.close, cur.currency)) + '</div>' +
          '<div class="chg ' + cls(o.change_pct) + '">' + pct(o.change_pct) + '</div></div></div>' +
          '<div class="score-track"><i style="' + (score >= 0
            ? 'left:50%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--up')
            : 'left:' + (50 - scoreW).toFixed(1) + '%;width:' + scoreW.toFixed(1) + '%;background:' + cssVar('--down')) + '"></i></div>' +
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
      '<div class="note"><b>참고 안내</b> 이 탭의 매수/매도 판단은 이동평균·볼린저밴드·MACD·RSI·일목균형표 5기법과 ' +
      '추세·모멘텀·변동성·수급 4축 점수, 스토캐스틱·ADX·ATR·OBV·피보나치를 합산한 <b>기술적 지표 기반 참고 시그널</b>이며 투자 자문이 아닙니다. ' +
      '지지·저항과 목표·손절 가격대는 일봉 실데이터(이동평균·볼린저밴드·일목균형표·스윙 고저점·피보나치·피봇·ATR)로 계산한 참고 수치이고, ' +
      '미래 수익을 보장하지 않습니다. ' +
      '시세 출처: ' + (cur.kind === 'stock' && o.asset_type === 'ETF' && o.market === 'KR'
        ? 'NAVER ETF(현재가)/Yahoo(일봉)'
        : (cur.kind === 'stock' && o.market === 'KR' ? 'NAVER(종가)/Yahoo(일봉)' : 'Yahoo Finance')) +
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
          TECH_ORDER.concat(OVERLAY_ORDER, ['stoch']).forEach(function (t) { STATE.tech[t] = true; });
        } else if (STATE.tech[k] !== undefined) {
          STATE.tech[k] = !STATE.tech[k];
        }
        renderChartTab();
      });
    });

    $$('#chartBody [data-period]').forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.period = b.getAttribute('data-period');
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

  function stochCalc(highs, lows, closes, n, kSmooth, dSmooth) {
    n = n || 14; kSmooth = kSmooth || 3; dSmooth = dSmooth || 3;
    var raw = new Array(closes.length).fill(null);
    for (var i = n - 1; i < closes.length; i++) {
      var hh = -Infinity, ll = Infinity;
      for (var j = i - n + 1; j <= i; j++) { if (highs[j] > hh) hh = highs[j]; if (lows[j] < ll) ll = lows[j]; }
      raw[i] = hh === ll ? null : (closes[i] - ll) / (hh - ll) * 100;
    }
    function smooth(arr, m) {
      var out = new Array(arr.length).fill(null);
      for (var k = m - 1; k < arr.length; k++) {
        var sum = 0, ok = true;
        for (var q = k - m + 1; q <= k; q++) { if (arr[q] === null) { ok = false; break; } sum += arr[q]; }
        if (ok) out[k] = sum / m;
      }
      return out;
    }
    var k = smooth(raw, kSmooth);
    var d = smooth(k, dSmooth);
    return { k: k, d: d };
  }

  function volText(v) {
    if (v === null || v === undefined) return '—';
    if (v >= 1e8) return (v / 1e8).toFixed(2) + '억';
    if (v >= 1e4) return (v / 1e4).toFixed(1) + '만';
    return fmt(v, 0);
  }

  function drawCharts(cur) {
    if (typeof LightweightCharts === 'undefined') {
      var stack0 = $('.chart-stack');
      if (stack0) stack0.insertAdjacentHTML('afterbegin',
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

    // 기간(3M/6M/1Y) — 지표는 전체 250봉에서 계산한 뒤 표시 구간만 잘라 쓴다(MA200이 앞부분에서 비지 않도록).
    var N = c.time.length;
    var period = PERIODS.filter(function (p) { return p.key === STATE.period; })[0] || PERIODS[1];
    var start = Math.max(0, N - period.bars);
    function tail(arr) { return (arr || []).slice(start); }
    function alignTo(arr, n) {
      if (!arr) return new Array(n).fill(null);
      if (arr.length === n) return arr;
      if (arr.length > n) return arr.slice(arr.length - n);
      return new Array(n - arr.length).fill(null).concat(arr);
    }
    var times = c.time.slice(start).map(kstDate);
    var closes = c.close.slice(start), highs = c.high.slice(start), lows = c.low.slice(start);
    var opens = c.open.slice(start), vols = (c.volume || []).slice(start);
    var candles = times.map(function (t, i) {
      return { time: t, open: opens[i], high: highs[i], low: lows[i], close: closes[i] };
    });

    var priceEl = $('#priceChart');
    var width = priceEl.clientWidth || 600;
    var priceDigits = cur.currency === 'USD' ? 2 : (cur.kind === 'index' ? 2 : 0);
    var priceChart = LightweightCharts.createChart(priceEl, Object.assign(chartBaseOptions(priceEl.clientHeight || 380), { width: width }));
    STATE.charts.push(priceChart);
    trackChart(priceChart, priceEl);

    var candleSeries = priceChart.addCandlestickSeries({
      upColor: cssVar('--up'), downColor: cssVar('--down'),
      borderVisible: false,
      wickUpColor: cssVar('--up'), wickDownColor: cssVar('--down'),
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 }
    });
    candleSeries.setData(candles);

    // 전체 구간 지표 → 표시 구간으로 자름
    var ma5 = tail(sma(c.close, 5)), ma20 = tail(sma(c.close, 20));
    var ma60 = tail(sma(c.close, 60)), ma120 = tail(sma(c.close, 120));
    var ma200 = tail(alignTo((o.precision && o.precision.series && o.precision.series.ma200) || null, N));
    var bbF = bollCalc(c.close, 20, 2);
    var bb = { upper: tail(bbF.upper), mid: tail(bbF.mid), lower: tail(bbF.lower) };
    var rsiT = tail(rsiCalc(c.close, 14));
    var macdF = macdCalc(c.close);
    var mv = { line: tail(macdF.line), signal: tail(macdF.signal), hist: tail(macdF.hist) };
    var stF = stochCalc(c.high, c.low, c.close, 14, 3, 3);
    var stK = tail(stF.k), stD = tail(stF.d);

    function lineData(arr) {
      var out = [];
      (arr || []).forEach(function (v, i) { if (v !== null && v !== undefined && times[i]) out.push({ time: times[i], value: v }); });
      return out;
    }
    function addLine(chart, arr, color, opts) {
      var s = chart.addLineSeries(Object.assign({
        color: color, lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false
      }, opts || {}));
      s.setData(lineData(arr));
      return s;
    }

    // 1) 이동평균선(5·20·60·120·200)
    if (STATE.tech.ma) {
      addLine(priceChart, ma5, '#8ea2c6');
      addLine(priceChart, ma20, '#f0a04b');
      addLine(priceChart, ma60, '#7a8cff');
      addLine(priceChart, ma120, '#c084fc');
      addLine(priceChart, ma200, '#38bdf8', { lineWidth: 2.2 });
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
      addLine(priceChart, tail(alignTo(ich.tenkan, N)), '#ffd166', { lineWidth: 1.3 });
      addLine(priceChart, tail(alignTo(ich.kijun, N)), '#ef8a62', { lineWidth: 1.3 });
      addLine(priceChart, tail(alignTo(ich.span_a, N)), 'rgba(46,189,133,.75)', { lineWidth: 1, lineStyle: 2 });
      addLine(priceChart, tail(alignTo(ich.span_b, N)), 'rgba(255,77,106,.75)', { lineWidth: 1, lineStyle: 2 });
    }

    // 지지/저항·피보나치 수평선 (화면의 캔들 범위를 벗어나는 수준은 축을 늘려 캔들을 짓누르므로 그리지 않는다)
    var res = o.resistance || {}, sup = o.support || {};
    var loBand = Math.min.apply(null, lows), hiBand = Math.max.apply(null, highs);
    function inBand(v) { return v && v >= loBand * 0.995 && v <= hiBand * 1.005; }
    if (STATE.tech.sr) {
      [[res.r2, 'R2', cssVar('--up')], [res.r1, 'R1', cssVar('--up')],
       [sup.s1, 'S1', cssVar('--down')], [sup.s2, 'S2', cssVar('--down')]].forEach(function (lv) {
        if (!inBand(lv[0])) return;
        candleSeries.createPriceLine({
          price: lv[0], color: lv[2],
          lineWidth: 1, lineStyle: 3, axisLabelVisible: true, title: lv[1]
        });
      });
    }
    if (STATE.tech.fib && o.precision && o.precision.fib) {
      (o.precision.fib.levels || []).forEach(function (f) {
        if (f.ratio === 78.6 || !inBand(f.price)) return;
        candleSeries.createPriceLine({
          price: f.price, color: 'rgba(160,180,220,.55)', lineWidth: 1, lineStyle: 2,
          axisLabelVisible: true, title: 'F' + f.ratio
        });
      });
    }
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
      rsiSeries.setData(lineData(rsiT));
      [30, 70].forEach(function (lvl) {
        rsiSeries.createPriceLine({ price: lvl, color: cssVar('--text-faint'), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: String(lvl) });
      });
    }

    // 3) MACD
    var macdEl = $('#macdChart');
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

    // 6) 스토캐스틱 슬로우 패널
    var stochEl = $('#stochChart');
    if (stochEl) {
      var stochChart = LightweightCharts.createChart(stochEl, Object.assign(chartBaseOptions(stochEl.clientHeight || 118), {
        width: stochEl.clientWidth || width,
        rightPriceScale: { borderColor: cssVar('--line'), scaleMargins: { top: 0.12, bottom: 0.12 } }
      }));
      STATE.charts.push(stochChart);
      trackChart(stochChart, stochEl);
      charts.push(stochChart);
      var kSeries = stochChart.addLineSeries({ color: cssVar('--accent'), lineWidth: 1.5, priceLineVisible: false, lastValueVisible: true });
      kSeries.setData(lineData(stK));
      var dSeries = stochChart.addLineSeries({ color: '#f0a04b', lineWidth: 1.2, priceLineVisible: false, lastValueVisible: false });
      dSeries.setData(lineData(stD));
      [20, 80].forEach(function (lvl) {
        kSeries.createPriceLine({ price: lvl, color: cssVar('--text-faint'), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: String(lvl) });
      });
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

    // 상단 요약·크로스헤어 읽기
    var lastIdx = closes.length - 1;
    function readout(idx) {
      var bits = [];
      bits.push(times[idx]);
      bits.push('시 ' + fmt(opens[idx], priceDigits) + ' · 고 ' + fmt(highs[idx], priceDigits) +
        ' · 저 ' + fmt(lows[idx], priceDigits) + ' · 종 ' + fmt(closes[idx], priceDigits));
      var chg = idx > 0 ? (closes[idx] / closes[idx - 1] - 1) * 100 : null;
      bits.push('(' + pct(chg, 1) + ')');
      bits.push('거래량 ' + volText(vols[idx]));
      if (ma20[idx] !== null) bits.push('MA20 ' + fmt(ma20[idx], priceDigits));
      if (ma60[idx] !== null) bits.push('MA60 ' + fmt(ma60[idx], priceDigits));
      if (ma200[idx] !== null) bits.push('MA200 ' + fmt(ma200[idx], priceDigits));
      if (rsiT[idx] !== null) bits.push('RSI ' + fmt(rsiT[idx], 1));
      if (mv.hist[idx] !== null) bits.push('MACD ' + (mv.hist[idx] >= 0 ? '+' : '') + fmt(mv.hist[idx], 2));
      if (stK[idx] !== null) bits.push('Stoch ' + fmt(stK[idx], 1) + '/' + fmt(stD[idx], 1));
      return bits.join('  ·  ');
    }
    if ($('#ohlcNow')) $('#ohlcNow').textContent = readout(lastIdx);
    try {
      var timeIdx = {};
      times.forEach(function (t, i) { timeIdx[t] = i; });
      var pad2 = function (n) { return String(n).padStart(2, '0'); };
      var timeKey = function (t) {
        if (t === null || t === undefined) return null;
        if (typeof t === 'string') return t;
        if (typeof t === 'number') return kstDate(t);
        if (typeof t === 'object' && t.year) return t.year + '-' + pad2(t.month) + '-' + pad2(t.day);
        return String(t);
      };
      priceChart.subscribeCrosshairMove(function (param) {
        if (!param || !param.time) return;
        var idx = timeIdx[timeKey(param.time)];
        if (idx === undefined || idx < 0 || !$('#ohlcNow')) return;
        $('#ohlcNow').textContent = readout(idx);
      });
    } catch (e) {}

    if ($('#rsiNow')) $('#rsiNow').textContent = rsiT[lastIdx] === null || rsiT[lastIdx] === undefined ? '—' : rsiT[lastIdx].toFixed(1);
    if ($('#macdNow')) { var mvLast = mv.hist[lastIdx]; $('#macdNow').textContent = mvLast === null || mvLast === undefined ? '—' : (mvLast >= 0 ? '+' : '') + mvLast.toFixed(2); }
    if ($('#stochNow')) {
      $('#stochNow').textContent = (stK[lastIdx] === null || stK[lastIdx] === undefined) ? '—' :
        'K ' + stK[lastIdx].toFixed(1) + ' / D ' + (stD[lastIdx] === null || stD[lastIdx] === undefined ? '—' : stD[lastIdx].toFixed(1));
    }
    var hi = Math.max.apply(null, highs), lo = Math.min.apply(null, lows);
    if ($('#rangeStats')) $('#rangeStats').textContent = period.label + ' 구간 ' + fmt(lo, 2) + ' ~ ' + fmt(hi, 2);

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

  /* ---------------------------------------------------------------- 보유종목·실적 */
  function usdKrw() {
    var fx = ((STATE.data || {}).fx || {}).items || [];
    for (var i = 0; i < fx.length; i++) if (fx[i].key === 'USDKRW') return fx[i].value;
    return null;
  }

  function holdingMetrics(h) {
    var a = assetByCode(h.code) || {};
    var s = a.stock || null;
    var e = a.etf || null;
    var price = null, currency = 'KRW', dayChg = null;
    if (s && s.close !== null && s.close !== undefined) {
      price = s.close;
      currency = s.market === 'US' ? 'USD' : 'KRW';
      dayChg = s.change_pct;
    } else if (e) {
      price = (e.price === null || e.price === undefined) ? null : e.price;
      currency = 'KRW';
      dayChg = e.change_pct;
    }
    var cost = h.avg * h.qty;
    var value = price === null ? null : price * h.qty;
    var pnl = value === null ? null : value - cost;
    var ret = (price === null || !h.avg) ? null : (price / h.avg - 1) * 100;
    var rate = (s && s.market === 'US') ? usdKrw() : 1;
    var valueKrw = value === null ? null : (rate ? value * rate : null);
    var costKrw = h.avg * h.qty * ((s && s.market === 'US') ? (rate || 0) : 1);
    return { stock: s, etf: e, asset: a, price: price, cost: cost, value: value, pnl: pnl, ret: ret,
             currency: currency, dayChangePct: dayChg,
             valueKrw: valueKrw, costKrw: costKrw,
             pnlKrw: (valueKrw === null || !costKrw) ? null : valueKrw - costKrw,
             retKrw: (valueKrw === null || !costKrw) ? null : (valueKrw / costKrw - 1) * 100 };
  }

  function holdingTiming(h) {
    var a = assetByCode(h.code) || {};
    var s = a.stock;
    if (!s || s.close === null || s.close === undefined) {
      if (a.etf) return etfListTiming(h, a.etf);
      return { action: '시세 데이터 없음', tone: 'neutral',
               reasons: ['이 종목은 상세 시세·차트 수집 대상이 아니라 보유 평가와 타이밍을 계산할 수 없습니다.',
                         '기업분석 탭에서 기본 정보와 네이버 증권 바로가기를 확인할 수 있습니다.'],
               levels: [] };
    }
    var cur = s.close;
    var ret = (cur / h.avg - 1) * 100;
    var p = s.precision || {};
    var axes = {};
    (p.axes || []).forEach(function (a) { axes[a.key] = a.score; });
    var L = (s.advice || {}).levels || {};
    var r1 = (s.resistance || {}).r1, s1 = (s.support || {}).s1;
    var targetPct = Math.abs(h.targetPct || 15), stopPct = Math.abs(h.stopPct || 7);
    var action, tone, reasons = [];

    reasons.push('평균 매수가 ' + fmtPrice(h.avg, (s.market === 'US' ? 'USD' : 'KRW')) +
      ' → 현재가 ' + fmtPrice(cur, (s.market === 'US' ? 'USD' : 'KRW')) + ' (' + pct(ret, 2) + ')');

    if (ret <= -stopPct) {
      action = '손절 기준 도달 · 비중 축소'; tone = 'strong-sell';
      reasons.push('설정한 손절 기준 -' + fmt(stopPct, 1) + '%를 넘었습니다. 손실 확대를 막는 쪽이 우선입니다.');
    } else if (L.stop && cur <= L.stop.price) {
      action = '차트 손절선 이탈 · 비중 축소'; tone = 'strong-sell';
      reasons.push('종가가 차트 손절선(' + fmtLevel(L.stop.price, (s.market === 'US' ? 'USD' : 'KRW'), false) +
        ') 아래로 내려갔습니다. 추세 훼손 구간입니다.');
    } else if (ret >= targetPct) {
      action = '목표 수익률 달성 · 분할 익절'; tone = 'sell';
      reasons.push('설정한 목표 +' + fmt(targetPct, 1) + '%를 달성했습니다. 일부 이익을 확정할 수 있는 구간입니다.');
    } else if (r1 && cur >= r1 * 0.99 && ((s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 >= 65) || (axes.momentum || 0) < 0)) {
      action = '저항 근접 · 1차 분할 익절'; tone = 'sell';
      reasons.push('20일 고점 저항(' + fmtLevel(r1, (s.market === 'US' ? 'USD' : 'KRW'), false) +
        ')에 근접했고 RSI·모멘텀이 과열/둔화 신호입니다.');
    } else if (L.target1 && cur >= L.target1.price) {
      action = '1차 목표가 도달 · 일부 익절'; tone = 'sell';
      reasons.push('차트 1차 목표가(' + fmtLevel(L.target1.price, (s.market === 'US' ? 'USD' : 'KRW'), false) +
        ')를 넘었습니다. 남은 물량은 추세를 보고 운용하세요.');
    } else if (ret < 0 && s1 && cur <= s1 * 1.015 && (axes.trend || 0) >= -20) {
      action = '지지선 방어 · 분할 추매 검토'; tone = 'buy';
      reasons.push('평가손실 구간이지만 20일 저점 지지(' + fmtLevel(s1, (s.market === 'US' ? 'USD' : 'KRW'), false) +
        ') 위에 있고 추세 축이 무너지지 않았습니다. 손절선을 정한 뒤 분할 접근이 가능합니다.');
    } else if ((axes.trend || 0) > 20 && (axes.momentum || 0) > 0) {
      action = '추세 지속 · 보유'; tone = 'buy';
      reasons.push('추세·모멘텀 축이 모두 우위입니다. 목표가·저항을 확인하며 보유하는 구간입니다.');
    } else if ((axes.trend || 0) < -20 && (axes.momentum || 0) < 0) {
      action = '추세 약화 · 보유 축소 검토'; tone = 'sell';
      reasons.push('추세와 모멘텀이 모두 약합니다. 반등 시 비중을 줄이는 쪽이 안전합니다.');
    } else if (p.score !== undefined && p.score <= -15 && ret > 0) {
      action = '수익 구간 · 일부 익절 검토'; tone = 'sell';
      reasons.push('보유 수익이 나는 가운데 종목 종합 판단이 ‘' + (p.verdict || '약세') + '’(' + signed(p.score, 1) +
        '/100)입니다. 전량이 아니라 일부 이익 확정을 검토하는 구간입니다.');
    } else if (p.score !== undefined && p.score <= -45) {
      action = '추세 훼손 · 비중 축소'; tone = 'strong-sell';
      reasons.push('4축 종합 ' + signed(p.score, 1) + '/100으로 매도 우위가 강합니다. 손절선과 함께 비중을 점검하세요.');
    } else if (p.score !== undefined && p.score >= 15 && ret < targetPct) {
      action = '추세 우위 · 보유(분할 매수 검토)'; tone = 'buy';
      reasons.push('4축 종합 ' + signed(p.score, 1) + '/100으로 매수 우위입니다. 지지선에서 분할 접근이 가능한 구간입니다.');
    } else {
      action = '보유·관망'; tone = 'neutral';
      reasons.push('추세와 모멘텀이 엇갈려 뚜렷한 신호가 없습니다. 지지·저항 돌파를 확인하세요.');
    }

    if (L.target1 && L.target1.price < h.avg) {
      reasons.push('※ 차트 1차 목표가가 평균 매수가보다 낮아, 목표에 닿아도 이익이 나지 않는 상태입니다.');
    }

    if (p.verdict) reasons.push('종목 종합 판단: ' + p.verdict + ' (4축 ' + signed(p.score, 1) + '/100)');
    (p.flags || []).slice(0, 2).forEach(function (f) { reasons.push(f); });

    var levels = [];
    var cur2 = (s.market === 'US' ? 'USD' : 'KRW');
    if (L.entry1) levels.push(['매수 참고', L.entry1.price, (L.entry1.price / cur - 1) * 100]);
    if (L.target1) levels.push(['1차 목표', L.target1.price, (L.target1.price / cur - 1) * 100]);
    if (L.stop) levels.push(['손절선', L.stop.price, (L.stop.price / cur - 1) * 100]);
    var atTarget = L.target1 ? (L.target1.price - h.avg) * h.qty : null;
    var atStop = L.stop ? (L.stop.price - h.avg) * h.qty : null;
    return { action: action, tone: tone, reasons: reasons, levels: levels, currency: cur2,
             atTarget: atTarget, atStop: atStop, targetPct: targetPct, stopPct: stopPct };
  }

  /* 상세 일봉·4축 차트가 없는 ETF(ETF 목록에만 있는 나머지 국내 ETF)의 보유자 판단.
     차트 지표 없이 내 평균 매수가 대비 현재 수익률과 목표 수익률·손절 기준으로만 판단한다. */
  function etfListTiming(h, e) {
    var price = (e.price === null || e.price === undefined) ? null : e.price;
    var targetPct = Math.abs(h.targetPct || 15), stopPct = Math.abs(h.stopPct || 7);
    var currency = 'KRW';
    if (price === null) {
      return { action: 'ETF 시세 확인 불가', tone: 'neutral', currency: currency, etfOnly: true,
               reasons: ['ETF 목록에 이 종목의 현재가가 없어 평가손익을 계산할 수 없습니다.'],
               levels: [], targetPct: targetPct, stopPct: stopPct };
    }
    var ret = (price / h.avg - 1) * 100;
    var reasons = [], action, tone;
    reasons.push('상세 일별 차트가 수록되지 않은 ETF라 목표 수익률·손절 기준과 현재 수익률로만 판단합니다.');
    reasons.push('평균 매수가 ' + fmtPrice(h.avg, currency) + ' → 현재가 ' + fmtPrice(price, currency) +
      ' (' + pct(ret, 2) + (e.change_pct === null || e.change_pct === undefined ? '' :
        ' · 오늘 ' + pct(e.change_pct, 2)) + ')');

    if (ret <= -stopPct) {
      action = '손절 기준 도달 · 비중 축소'; tone = 'strong-sell';
      reasons.push('설정한 손절 기준 -' + fmt(stopPct, 1) + '%를 넘었습니다. 손실 확대를 막는 쪽이 우선입니다.');
    } else if (ret >= targetPct) {
      action = '목표 수익률 달성 · 분할 익절'; tone = 'sell';
      reasons.push('설정한 목표 +' + fmt(targetPct, 1) + '%를 달성했습니다. 일부 이익을 확정할 수 있는 구간입니다.');
    } else if (ret < 0) {
      action = '손실 구간 · 손절선 확인'; tone = 'neutral';
      reasons.push('손절 기준(-' + fmt(stopPct, 1) + '%)까지 ' + fmt(stopPct + ret, 1) +
        '%p 남았습니다. 더 빠지면 비중 축소를 검토하세요.');
    } else {
      action = '수익 구간 · 보유'; tone = 'neutral';
      reasons.push('목표 +' + fmt(targetPct, 1) + '%까지 ' + fmt(Math.max(0, targetPct - ret), 1) +
        '%p 남았습니다. 목표 도달 시 분할 익절을 검토하세요.');
    }
    if (e.nav) reasons.push('NAV ' + fmtPrice(e.nav, currency) + ' · 괴리율 ' + pct(e.deviation_pct, 2));
    if (e.return_3m !== null && e.return_3m !== undefined) {
      reasons.push('최근 3개월 수익률 ' + pct(e.return_3m, 2));
    }
    if (e.value_krw) {
      reasons.push('거래대금 ' + capFmt(e.value_krw) + '원' + (e.category ? ' · 분류 ' + e.category : ''));
    }
    if (e.aum_krw) reasons.push('순자산(설정액) ' + capFmt(e.aum_krw) + '원');

    var targetPrice = h.avg * (1 + targetPct / 100);
    var stopPrice = h.avg * (1 - stopPct / 100);
    var levels = [
      ['목표가', targetPrice, (targetPrice / price - 1) * 100],
      ['손절가', stopPrice, (stopPrice / price - 1) * 100]
    ];
    return { action: action, tone: tone, reasons: reasons, levels: levels, currency: currency,
             atTarget: (targetPrice - h.avg) * h.qty, atStop: (stopPrice - h.avg) * h.qty,
             targetPct: targetPct, stopPct: stopPct, etfOnly: true };
  }

  function pfSuggestList(q) {
    q = String(q || '').trim();
    if (!q) return [];
    var out = [], seen = {}, LIMIT = 10;
    (STATE.data.stocks || []).forEach(function (s) {
      if (out.length >= 6 || seen[s.code]) return;
      if (assetMatch(q, s.name, s.code, s.keywords)) {
        out.push({ code: s.code, name: s.name, market: s.market, assetType: s.asset_type || 'STOCK' });
        seen[s.code] = 1;
      }
    });
    etfList().forEach(function (e) {
      if (out.length >= LIMIT || seen[e.code]) return;
      if (assetMatch(q, e.name, e.code, e.keywords)) {
        out.push({ code: e.code, name: e.name, market: 'KR', assetType: 'ETF', etfOnly: true, price: e.price });
        seen[e.code] = 1;
      }
    });
    krxItems().forEach(function (k) {
      if (out.length >= LIMIT || seen[k.code]) return;
      if (assetMatch(q, k.name, k.code, null)) {
        out.push({ code: k.code, name: k.name, market: 'KR', assetType: 'STOCK', krxOnly: true });
        seen[k.code] = 1;
      }
    });
    return out;
  }

  function pfSuggestHtml(sug) {
    if (!sug.length) return '';
    return '<div class="suggest" id="pfSuggest">' + sug.map(function (s) {
      var etf = isEtfAsset(s);
      return '<button class="chip" data-pfcode="' + s.code + '">' + s.name + ' ' +
        (etf ? etfBadge('ETF — ' + (s.etfOnly ? '상세 차트 미수록, ETF 목록 시세로 평가' : '상세 차트 수록')) : '') +
        ' <small>' + s.code + (s.krxOnly ? ' · 시세 미수록' : '') + '</small></button>';
    }).join('') + '</div>';
  }

  function pfSummaryHtml(rows) {
    var totalCost = 0, totalValue = 0, hasUsd = false, missing = 0;
    rows.forEach(function (r) {
      if (r.m.costKrw) totalCost += r.m.costKrw;
      if (r.m.valueKrw !== null && r.m.valueKrw !== undefined) totalValue += r.m.valueKrw; else missing++;
      if (r.m.currency === 'USD') hasUsd = true;
    });
    var pnl = totalValue - totalCost;
    var ret = totalCost > 0 && totalValue > 0 ? (totalValue / totalCost - 1) * 100 : null;
    var cells = [
      ['총 매입금액', totalCost ? fmt(totalCost, 0) + '원' : '—'],
      ['평가금액', totalValue ? fmt(totalValue, 0) + '원' : '—'],
      ['평가손익', (totalValue && totalCost) ? (pnl >= 0 ? '+' : '') + fmt(pnl, 0) + '원' : '—'],
      ['수익률', ret === null ? '—' : pct(ret, 2)],
      ['보유종목', rows.length + '종목']
    ];
    return '<div class="pf-summary card">' + cells.map(function (c, i) {
      var cl = i === 2 || i === 3 ? cls(i === 2 ? pnl : ret) : '';
      return '<div class="pf-sum-cell"><span>' + c[0] + '</span><b class="' + cl + '">' + c[1] + '</b></div>';
    }).join('') + '</div>' +
      (missing ? '<div class="hint">시세가 수집되지 않은 ' + missing + '종목은 합계에서 뺐습니다.</div>' : '') +
      (hasUsd ? '<div class="hint">미국 종목은 수집된 달러/원 환율(' + fmt(usdKrw(), 2) + '원)로 원화 환산해 합산했습니다.</div>' : '');
  }

  function pfFormHtml() {
    var chosen = STATE.pfCode ? assetByCode(STATE.pfCode) : null;
    /* 종목을 고른 뒤에는 그 검색어의 추천 목록을 다시 띄우지 않는다(입력을 고치면 다시 나온다). */
    var sug = STATE.pfCode ? [] : pfSuggestList(STATE.pfQuery);
    var sugHtml = pfSuggestHtml(sug);
    var openAttr = (!STATE.portfolio.length || STATE.pfEdit || STATE.pfCode || STATE.pfQuery) ? ' open' : '';
    return '<details class="card pf-form-card"' + openAttr + '>' +
      '<summary><span class="block-title" style="margin:0">' + (STATE.pfEdit ? '보유종목 수정' : '보유종목 추가') + '</span>' +
        '<span class="hint" style="font-weight:400;margin:0">브라우저에만 저장됩니다(localStorage)</span></summary>' +
      '<div class="pf-form">' +
        '<div class="pf-field pf-search"><label>종목 · ETF</label>' +
          '<input id="pfQuery" type="search" autocomplete="off" placeholder="종목명·종목코드·ETF 검색 (예: KODEX 200, SPY)" value="' +
            (chosen ? chosen.name + ' (' + chosen.code + ')' : (STATE.pfQuery || '')) + '" />' +
          (chosen ? '<button class="chip ghost" data-pfclear="1">지우기</button>' : '') +
        '</div>' +
        '<div class="pf-field"><label>평균 매수가</label><input id="pfAvg" type="number" inputmode="decimal" min="0" step="any" value="' +
          (STATE.pfForm.avg || '') + '" placeholder="0" /></div>' +
        '<div class="pf-field"><label>보유 수량</label><input id="pfQty" type="number" inputmode="numeric" min="0" step="any" value="' +
          (STATE.pfForm.qty || '') + '" placeholder="0" /></div>' +
        '<div class="pf-field"><label>목표 수익률(%)</label><input id="pfTarget" type="number" inputmode="decimal" min="0" step="0.1" value="' +
          (STATE.pfForm.targetPct || '') + '" /></div>' +
        '<div class="pf-field"><label>손절 기준(%)</label><input id="pfStop" type="number" inputmode="decimal" min="0" step="0.1" value="' +
          (STATE.pfForm.stopPct || '') + '" /></div>' +
        '<div class="pf-actions">' +
          '<button id="pfSave" class="btn-primary">' + (STATE.pfEdit ? '수정 저장' : '추가') + '</button>' +
          (STATE.pfEdit ? '<button class="chip ghost" data-pfcancel="1">취소</button>' : '') +
        '</div>' +
      '</div>' +
      sugHtml +
    '</details>' +
    (STATE.pfMsg ? '<div class="hint pf-msg">' + STATE.pfMsg + '</div>' : '');
  }

  function holdingsTableHtml(rows) {
    if (!rows.length) {
      return '<div class="pf-empty card">' +
        '<div class="block-title">아직 보유종목이 없습니다</div>' +
        '<p class="hint">종목·평균 매수가·수량을 넣으면 평가금액·수익률·비중과 보유자 관점의 매수/매도 타이밍을 계산합니다.</p>' +
        '<button class="btn-primary" data-pfsample="1">예시 포트폴리오 체험하기</button>' +
        '<span class="hint" style="margin-left:8px">예시는 실제 보유가 아니며 [예시]로 표시됩니다.</span></div>';
    }
    var total = 0;
    rows.forEach(function (r) { if (r.m.valueKrw) total += r.m.valueKrw; });
    var body = rows.map(function (r) {
      var h = r.h, m = r.m, cur = m.currency;
      var a = m.asset || {};
      var weight = (total && m.valueKrw) ? m.valueKrw / total * 100 : null;
      var t = holdingTiming(h);
      var tone = t.tone;
      var isEtfRow = a.assetType === 'ETF';
      var notes = [];
      if (t.etfOnly) notes.push('상세 차트 미수록 ETF');
      if (isEtfRow && m.dayChangePct !== null && m.dayChangePct !== undefined) {
        notes.push('오늘 <em class="' + cls(m.dayChangePct) + '">' + pct(m.dayChangePct, 2) + '</em>');
      }
      var timingCell = '<span class="badge sig-' + (tone === 'buy' ? 4 : (tone === 'sell' || tone === 'strong-sell' ? 2 : 3)) + '">' +
          t.action + '</span>' +
        (notes.length ? '<small class="pf-etf-note">' + notes.join(' · ') + '</small>' : '');
      return '<tr>' +
        '<td class="name-cell" data-pfto="' + h.code + '">' + h.name + ' ' +
          (m.stock && m.stock.asset_type === 'ETF' ? etfBadge('ETF — 4축 정밀 차트 수록') :
            (!m.stock && a.etf ? etfBadge('ETF — ETF 목록 시세로 평가, 상세 차트 미수록') : '')) +
          (h.sample ? ' <span class="sample-badge">예시</span>' : '') +
          '<small>' + h.code + ' · ' + assetLabel(a) + '</small></td>' +
        '<td class="num">' + fmtPrice(h.avg, cur) + '</td>' +
        '<td class="num">' + (m.price === null ? '—' : fmtPrice(m.price, cur)) + '</td>' +
        '<td class="num">' + fmt(h.qty, h.qty % 1 ? 2 : 0) + '</td>' +
        '<td class="num">' + (m.value === null ? '—' : fmtPrice(m.value, cur)) + '</td>' +
        '<td class="num ' + cls(m.pnl) + '">' + (m.pnl === null ? '—' : (m.pnl >= 0 ? '+' : '') + fmtPrice(m.pnl, cur)) + '</td>' +
        '<td class="num ' + cls(m.ret) + '">' + (m.ret === null ? '—' : pct(m.ret, 2)) + '</td>' +
        '<td class="num">' + (weight === null ? '—' : fmt(weight, 1) + '%') + '</td>' +
        '<td>' + timingCell + '</td>' +
        '<td class="pf-ops">' + (a.hasChart ? '<button class="chip" data-pfchart="' + h.code + '">차트</button>' : '') +
          '<button class="chip" data-pfedit="' + h.code + '">수정</button>' +
          '<button class="chip ghost" data-pfdel="' + h.code + '">삭제</button></td></tr>';
    }).join('');
    return '<div class="table-wrap"><table class="pf-table"><thead><tr>' +
      '<th>종목</th><th>평균가</th><th>현재가</th><th>수량</th><th>평가금액</th><th>평가손익</th><th>수익률</th><th>비중</th><th>타이밍</th><th>관리</th>' +
      '</tr></thead><tbody>' + body + '</tbody></table></div>';
  }

  function holdingsTimingHtml(rows) {
    if (!rows.length) return '';
    return '<div class="block-title" style="margin-top:18px">보유종목별 매수·매도 타이밍 <span class="hint" style="font-weight:400">' +
      '내 평균 매수가 + 종목 차트 4축 점수·지지/저항·ATR을 결합한 보유자 관점 (상세 차트가 없는 ETF는 목표·손절 기준)</span></div>' +
      '<div class="pf-timing-grid">' + rows.map(function (r) {
        var h = r.h, m = r.m, t = holdingTiming(h);
        var cur = t.currency;
        var a = m.asset || {};
        var isEtf = m.stock ? m.stock.asset_type === 'ETF' : a.assetType === 'ETF';
        var lv = (t.levels || []).map(function (l) {
          return '<span class="pt-level">' + l[0] + ' <b>' + fmtPrice(l[1], cur) + '</b> <em class="' + cls(l[2]) + '">' + pct(l[2], 1) + '</em></span>';
        }).join('');
        return '<div class="pf-timing tone-' + t.tone + '">' +
          '<div class="pf-timing-head"><b>' + h.name + ' ' + (isEtf ? etfBadge() : '') + '</b><span class="badge sig-' +
            (t.tone === 'buy' ? 4 : (t.tone === 'sell' || t.tone === 'strong-sell' ? 2 : 3)) + '">' + t.action + '</span></div>' +
          '<div class="pf-timing-meta">평가 ' + (m.ret === null ? '—' : pct(m.ret, 2)) +
            ' · 비중 ' + (m.valueKrw && r.weight ? fmt(r.weight, 1) + '%' : '—') +
            ' · 목표 +' + fmt(t.targetPct, 0) + '% / 손절 -' + fmt(t.stopPct, 0) + '%' +
            (t.etfOnly ? ' · <span class="pf-etf-tag">상세 차트 미수록 ETF</span>' : '') + '</div>' +
          '<ul class="pf-reasons">' + t.reasons.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul>' +
          '<div class="pf-levels">' + lv + '</div>' +
          (t.atTarget !== null && t.atTarget !== undefined
            ? '<div class="pf-expected">' + (t.etfOnly ? '목표가 도달 시' : '차트 1차 목표 도달 시') +
              ' <b class="' + cls(t.atTarget) + '">' + (t.atTarget >= 0 ? '+' : '') +
              fmtPrice(t.atTarget, cur) + (cur === 'KRW' ? '원' : '') + '</b> · ' + (t.etfOnly ? '손절가 이탈 시' : '손절선 이탈 시') + ' <b class="' + cls(t.atStop) + '">' +
              (t.atStop >= 0 ? '+' : '') + fmtPrice(t.atStop, cur) + (cur === 'KRW' ? '원' : '') + '</b></div>' : '') +
        '</div>';
      }).join('') + '</div>';
  }

  function opinionText(v) {
    if (v === null || v === undefined) return '—';
    var txt = v >= 4.5 ? '강력 매수' : (v >= 3.5 ? '매수' : (v >= 2.5 ? '중립' : '축소'));
    return fmt(v, 2) + ' (' + txt + ')';
  }

  function earningsBoardHtml(rows) {
    var codes = [];
    rows.forEach(function (r) { if (codes.indexOf(r.h.code) < 0) codes.push(r.h.code); });
    STATE.favs.forEach(function (c) { if (codes.indexOf(String(c)) < 0) codes.push(String(c)); });
    if (!codes.length) {
      return '<div class="card" style="margin-top:18px"><div class="block-title">실적 모니터링</div>' +
        '<div class="hint">보유종목을 추가하거나 종목 발굴·차트 탭에서 ☆로 관심종목을 저장하면 이 보드에 실적이 모입니다.</div></div>';
    }
    var body = codes.map(function (code) {
      var s = stockByCode(code), c = companyByCode(code), k = krxByCode(code);
      var e2 = etfByCode(code);
      var name = (s && s.name) || (c && c.name) || (k && k.name) || (e2 && e2.name) || code;
      var etfRow = (s && s.asset_type === 'ETF') || (!s && !!e2);
      if (etfRow) {
        /* ETF 는 기업 실적·밸류에이션이 없다 → 실적 칸만 명확히 표기하고 나머지는 —로 둔다. */
        return '<tr>' +
          '<td class="name-cell" data-earn="' + code + '">' + name + ' ' + etfBadge() +
            '<small>' + code + ' · ETF' + (s ? '' : ' · 상세 차트 미수록') + '</small></td>' +
          '<td class="perf-cell"><span class="etf-noearn">ETF (실적 해당 없음)</span></td>' +
          '<td class="num">—</td><td class="num">—</td><td class="num">—</td>' +
          '<td class="num">—</td><td class="num">—</td>' +
          '<td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td>' +
          '<td class="pf-ops">' + (s ? '<button class="chip" data-earnchart="' + code + '">차트</button>' : '') + '</td></tr>';
      }
      var e = c && c.earnings;
      var per = (s && s.per !== undefined) ? s.per : (c ? c.per : null);
      var pbr = (s && s.pbr !== undefined) ? s.pbr : (c ? c.pbr : null);
      var con = (s && s.consensus) || (c && c.consensus) || null;
      var cur = (s && s.market === 'US') ? 'USD' : 'KRW';
      var cell = function (v, digits, suffix) {
        return v === null || v === undefined ? '—' : fmt(v, digits === undefined ? 0 : digits) + (suffix || '');
      };
      var yoyCell = function (v, fallback) {
        if (v !== null && v !== undefined) return pct(v, 1);
        if (fallback !== null && fallback !== undefined) return pct(fallback, 1) + '<small class="yoy-alt">연간</small>';
        return '—';
      };
      var ay = e && e.annual_yoy ? e.annual_yoy : null;
      var perfCell = '—';
      if (e) {
        perfCell = e.label + (e.yoy_available ? '' : '<small class="perf-basis">' +
          (ay ? '연간 YoY ' + ay.label : '전년 동기 자료 없음') + '</small>');
      }
      return '<tr>' +
        '<td class="name-cell" data-earn="' + code + '">' + name + '<small>' + code +
          (s ? '' : ' · 시세 미수록') + '</small></td>' +
        '<td class="perf-cell">' + perfCell + '</td>' +
        '<td class="num">' + (e ? cell(e.revenue, 0, '억') : '—') + '</td>' +
        '<td class="num">' + (e ? cell(e.op_income, 0, '억') : '—') + '</td>' +
        '<td class="num">' + (e ? cell(e.op_margin, 1, '%') : '—') + '</td>' +
        '<td class="num ' + (e ? cls(e.revenue_yoy) : '') + '">' + (e ? yoyCell(e.revenue_yoy, ay ? ay.revenue_yoy : null) : '—') + '</td>' +
        '<td class="num ' + (e ? cls(e.op_income_yoy) : '') + '">' + (e ? yoyCell(e.op_income_yoy, ay ? ay.op_income_yoy : null) : '—') + '</td>' +
        '<td class="num">' + cell(per, 2) + '</td>' +
        '<td class="num">' + cell(pbr, 2) + '</td>' +
        '<td class="num">' + (con && con.target ? fmtPrice(con.target, cur) : '—') + '</td>' +
        '<td class="num">' + opinionText(con ? con.opinion : null) + '</td>' +
        '<td class="pf-ops"><button class="chip" data-earnchart="' + code + '">차트</button></td></tr>';
    }).join('');
    return '<div class="card" style="margin-top:18px">' +
      '<div class="block-title">실적 모니터링 <span class="hint" style="font-weight:400">보유종목 + ★ 관심종목 · 종목명을 누르면 기업분석으로</span></div>' +
      '<div class="table-wrap"><table class="pf-table earnings"><thead><tr>' +
        '<th>종목</th><th>최근 실적</th><th>매출액</th><th>영업이익</th><th>영업이익률</th><th>매출 YoY</th><th>영업이익 YoY</th><th>PER</th><th>PBR</th><th>목표주가</th><th>투자의견</th><th></th>' +
      '</tr></thead><tbody>' + body + '</tbody></table></div>' +
      '<div class="hint">재무는 네이버 증권 기업실적(확정 연간·분기) 기준입니다. 전년 동기 값이 없으면 전년 연간 기준(YoY에 표기)으로 비교하고, ' +
        '값이 없는 항목은 추정하지 않고 —로 둡니다. 미국 종목은 재무·목표주가가 제공되지 않아 —로 표시됩니다. ' +
        'ETF는 기업 실적이 없어 실적 칸에 <b>ETF (실적 해당 없음)</b>으로 표시합니다.</div></div>';
  }

  function renderPortfolio() {
    var box = $('#portfolioBody');
    if (!box || !STATE.data) return;
    var rows = STATE.portfolio.map(function (h) {
      var m = holdingMetrics(h);
      return { h: h, m: m };
    });
    var total = 0;
    rows.forEach(function (r) { if (r.m.valueKrw) total += r.m.valueKrw; });
    rows.forEach(function (r) { r.weight = (total && r.m.valueKrw) ? r.m.valueKrw / total * 100 : null; });

    box.innerHTML =
      '<div class="panel-note hint">주식시황 → 종목 발굴 → 보유 평가 → 실적 확인 → 보유종목별 타이밍 판단까지 한 탭에서 봅니다. ' +
      '주식뿐 아니라 국내·미국 ETF도 보유종목에 넣을 수 있습니다(ETF 배지 표시). ' +
      '모든 수치는 저장된 보유 정보와 수집 시세로 계산하며, 투자 자문이 아닙니다.</div>' +
      (rows.length ? pfSummaryHtml(rows) : '') +
      pfFormHtml() +
      holdingsTableHtml(rows) +
      holdingsTimingHtml(rows) +
      earningsBoardHtml(rows) +
      '<div class="note"><b>계산 기준</b> 평가금액·손익은 평균 매수가×수량과 수집된 현재가로 계산합니다. ' +
      '보유종목 타이밍은 내 평균 매수가 손익률과 종목의 4축 점수·지지/저항·ATR·RSI를 결합한 참고 의견이며, ' +
      '목표 수익률·손절 기준은 직접 입력한 값입니다. 국내 ETF는 NAVER ETF 목록의 현재가·등락률로 평가하고, ' +
      '일별 차트가 수록된 주요 ETF는 일반 종목과 같은 4축 정밀 차트·타이밍을, 그 외 ETF는 목표·손절 기준 대비 ' +
      '현재 수익률로만 판단합니다(상세 차트 미수록 ETF). 시세가 지연·결측이면 그대로 표시하고 추정하지 않습니다.</div>';

    bindPortfolioEvents();
  }

  function bindPortfolioEvents() {
    var box = $('#portfolioBody');
    if (!box) return;
    var q = $('#pfQuery');
    if (q) {
      q.addEventListener('input', function () {
        STATE.pfQuery = q.value;
        STATE.pfCode = '';
        var chosen = null;
        var sug = pfSuggestList(q.value);
        var holder = $('.pf-form-card');
        var old = $('#pfSuggest');
        if (old) old.remove();
        if (sug.length && holder) {
          holder.insertAdjacentHTML('beforeend', pfSuggestHtml(sug));
          bindSuggestionClicks();
        }
      });
      q.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
          e.preventDefault();
          var sug = pfSuggestList(q.value);
          if (sug.length) { STATE.pfCode = sug[0].code; STATE.pfQuery = sug[0].name; renderPortfolio(); }
        }
      });
    }
    bindSuggestionClicks();
    var save = $('#pfSave');
    if (save) save.addEventListener('click', savePortfolioEntry);
    $$('[data-pfclear]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.pfCode = ''; STATE.pfQuery = ''; renderPortfolio();
      });
    });
    $$('[data-pfcancel]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.pfEdit = ''; STATE.pfCode = ''; STATE.pfQuery = '';
        STATE.pfForm = { avg: '', qty: '', targetPct: '15', stopPct: '7' };
        STATE.pfMsg = ''; renderPortfolio();
      });
    });
    $$('[data-pfsample]', box).forEach(function (b) {
      b.addEventListener('click', addSamplePortfolio);
    });
    $$('[data-pfedit]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-pfedit');
        var h = STATE.portfolio.filter(function (x) { return x.code === code; })[0];
        if (!h) return;
        STATE.pfEdit = code; STATE.pfCode = code; STATE.pfQuery = '';
        STATE.pfForm = { avg: String(h.avg), qty: String(h.qty), targetPct: String(h.targetPct), stopPct: String(h.stopPct) };
        STATE.pfMsg = '';
        renderPortfolio();
      });
    });
    $$('[data-pfdel]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-pfdel');
        var h = STATE.portfolio.filter(function (x) { return x.code === code; })[0];
        if (!h) return;
        if (!window.confirm('“' + h.name + '” 종목을 보유종목에서 삭제할까요?')) return;
        STATE.portfolio = STATE.portfolio.filter(function (x) { return x.code !== code; });
        savePortfolio();
        if (STATE.pfEdit === code) { STATE.pfEdit = ''; STATE.pfCode = ''; }
        STATE.pfMsg = h.name + ' 종목을 삭제했습니다.';
        renderPortfolio();
      });
    });
    $$('[data-pfto]', box).forEach(function (el) {
      el.addEventListener('click', function () {
        var code = el.getAttribute('data-pfto');
        if (stockByCode(code)) { STATE.target = { type: 'stock', key: code }; switchTab('chart'); }
        else if (etfByCode(code)) {
          STATE.pfMsg = '이 ETF는 상세 차트가 수록되지 않았습니다. ETF 목록 시세로 평가하고 목표·손절 기준으로 타이밍을 계산합니다.';
          renderPortfolio();
        } else { STATE.company = null; STATE.companyBasic = krxByCode(code); STATE.companyQuery = code; switchTab('company'); }
      });
    });
    $$('[data-pfchart]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-pfchart');
        if (!stockByCode(code)) { STATE.pfMsg = '이 종목은 상세 차트가 수록되지 않았습니다.'; renderPortfolio(); return; }
        STATE.target = { type: 'stock', key: code };
        switchTab('chart');
      });
    });
    $$('[data-earn]', box).forEach(function (el) {
      el.addEventListener('click', function () {
        var code = el.getAttribute('data-earn');
        var c = companyByCode(code);
        if (c) { STATE.company = c; STATE.companyBasic = null; STATE.companyMiss = ''; STATE.companyQuery = c.name; switchTab('company'); }
        else if (stockByCode(code)) { STATE.target = { type: 'stock', key: code }; switchTab('chart'); }
      });
    });
    $$('[data-earnchart]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-earnchart');
        if (!stockByCode(code)) { STATE.pfMsg = '이 종목은 차트 시세가 수집되지 않았습니다.'; renderPortfolio(); return; }
        STATE.target = { type: 'stock', key: code };
        switchTab('chart');
      });
    });
  }

  function bindSuggestionClicks() {
    $$('#pfSuggest [data-pfcode]').forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-pfcode');
        var a = assetByCode(code);
        STATE.pfCode = code;
        STATE.pfQuery = a ? a.name : code;
        STATE.pfMsg = '';
        renderPortfolio();
      });
    });
  }

  function savePortfolioEntry() {
    var code = STATE.pfCode;
    var avg = Number(input_value($('#pfAvg')));
    var qty = Number(input_value($('#pfQty')));
    var targetPct = Number(input_value($('#pfTarget')));
    var stopPct = Number(input_value($('#pfStop')));
    if (!code) { STATE.pfMsg = '먼저 종목을 검색해 선택해 주세요.'; renderPortfolio(); return; }
    if (!(avg > 0) || !(qty > 0)) { STATE.pfMsg = '평균 매수가와 보유 수량을 0보다 크게 입력해 주세요.'; renderPortfolio(); return; }
    if (!(targetPct > 0) || !(stopPct > 0)) { STATE.pfMsg = '목표 수익률과 손절 기준을 0보다 크게 입력해 주세요.'; renderPortfolio(); return; }
    var a = assetByCode(code) || {};
    var entry = { code: code, name: a.name || code, market: a.market || 'KR',
                  assetType: a.assetType || 'STOCK',
                  avg: avg, qty: qty, targetPct: targetPct, stopPct: stopPct, sample: false };
    var idx = -1;
    STATE.portfolio.forEach(function (x, i) { if (x.code === code) idx = i; });
    if (idx >= 0) STATE.portfolio[idx] = entry; else STATE.portfolio.push(entry);
    savePortfolio();
    STATE.pfMsg = entry.name + ' ' + (idx >= 0 ? '정보를 수정했습니다.' : '종목을 추가했습니다.');
    STATE.pfEdit = ''; STATE.pfCode = ''; STATE.pfQuery = '';
    STATE.pfForm = { avg: '', qty: '', targetPct: '15', stopPct: '7' };
    renderPortfolio();
  }

  function addSamplePortfolio() {
    /* 예시에는 주식·차트가 수록된 ETF·상세 차트가 없는 ETF를 하나씩 넣어 두 모드의 표시를 보여 준다. */
    var picks = [['005930', 1.06, 40, 15, 7], ['035420', 0.93, 15, 20, 8], ['NVDA', 0.88, 8, 25, 10],
                 ['069500', 0.98, 20, 12, 6], ['278530', 1.01, 30, 10, 5]];
    var added = 0;
    picks.forEach(function (p) {
      var a = assetByCode(p[0]);
      if (!a) return;
      var price = a.stock ? a.stock.close : (a.etf ? a.etf.price : null);
      if (!price) return;
      if (STATE.portfolio.some(function (x) { return x.code === p[0]; })) return;
      STATE.portfolio.push({ code: p[0], name: a.name, market: a.market || 'KR', assetType: a.assetType || 'STOCK',
        avg: Math.round(price * p[1] * 100) / 100, qty: p[2], targetPct: p[3], stopPct: p[4], sample: true });
      added++;
    });
    savePortfolio();
    STATE.pfMsg = added ? '예시 포트폴리오 ' + added + '종목을 넣었습니다. 실제 보유가 아니며 [예시]로 표시됩니다.' :
      '예시로 넣을 종목이 이미 들어 있거나 시세가 없습니다.';
    renderPortfolio();
  }

  /* ---------------------------------------------------------------- 기업분석 */
  function loadCompanies() {
    if (STATE.companies) return;
    fetch('data/company_reports.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        STATE.companies = json;
        if (STATE.tab === 'company') renderCompany();
        if (STATE.tab === 'portfolio') renderPortfolio();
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
        if (STATE.tab === 'portfolio') renderPortfolio();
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
