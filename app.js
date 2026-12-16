/* Stock Insight — app.js
   data/market_data.json·company_reports.json 을 읽어 9개 탭을 렌더링한다. 외부 라이브러리는 차트(lightweight-charts)만 사용. */
(function () {
  'use strict';

  var STATE = {
    data: null,
    companies: null,
    tab: 'indices',
    target: null,            // { type: 'index' | 'stock', key: string }
    filters: [],             // 선택된 스크리너 태그
    sort: { key: 'priority', dir: -1 },
    pmap: {},                // 종목코드 → 투자 우선순위 점수·순위(렌더시 재계산)
    charts: [],
    chartEls: [],
    syncing: false,
    region: 'ALL',           // 지수 카드 지역 필터
    tech: { ma: true, bb: true, macd: true, rsi: true, ichimoku: false, sr: true, fib: true, stoch: true,
            vwap: false, supertrend: false },
    c10mode: 'opt',          // 차트 점수 기준(opt 최적 가중치 / std 표준 가중치) — 종목 발굴·보유종목 공통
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
    dartOpen: false,         // DART 설정 접힘/펼침
    historySkip: false,      // 히스토리 push 중복 방지(복원 중에는 쌓지 않는다)
    histReady: false,        // 초기 replaceState 완료 여부
    portfolio: [],           // 보유종목 [{code,name,market,avg,qty,targetPct,stopPct,sample}]
    pfCode: '',              // 보유종목 입력 중인 종목코드
    pfQuery: '',             // 보유종목 검색어
    pfMsg: '',               // 보유종목 안내문
    pfEdit: '',              // 수정 중인 종목코드
    pfTargets: loadPfTargets(),   // 리밸런싱 목표 비중(종목코드→%)
    pfCopyMsg: '',           // 목록 복사 안내문
    pfTransfer: { mode: '', msg: '' },   // 기기 간 복사·불러오기 상태
    pfForm: { avg: '', qty: '', targetPct: '15', stopPct: '7' },
    etf: null,               // ETF 전체 목록(market_data.json.etf_list 가 없을 때 지연 로드)
    etfLoading: false,
    etfIndex: {},            // ETF 목록 코드→행 색인(검색·평가용)
    etfHist: {},             // 코드→{status:'loading'|'ok'|'err', at, err, count, name}(즉석 일봉 조회 상태)
    etfStock: {},            // 코드→임시 stock 객체(즉석 일봉 + etf_list 메타로 만든 차트용 객체)
    etfAllQuery: '',         // 📊 전체 ETF — 종목명·코드 검색
    etfAllCat: 'ALL',        // 📊 전체 ETF — 카테고리 필터
    etfAllSort: 'value',     // 📊 전체 ETF — 정렬(거래대금·수익률·등락률·설정액·괴리율)
    etfAllShow: 50,          // 📊 전체 ETF — 보여 줄 행 수(더 보기 50개씩)
    strategy: 'balanced',    // 성향별 포트폴리오 전략(안정형·균형·공격)
    paperTeam: 'A',          // 모의투자에서 보고 있는 팀
    paperFind: { q: '', market: 'all', state: 'all', team: 'all' },  // 🔍 투자종목 통합 조회 — 검색어·필터
    paperFindAll: false,     // 🔍 투자종목 통합 조회 — 앞 8종목만 보여 줄지, 전부 펼칠지
    rising: 'cond1',         // 매집 세력 포착 — 보고 있는 조건(cond1/cond2)
    risingAsset: 'ALL',      // 매집 세력 포착 — 시장 필터(전체/한국/미국/ETF)
    risingPeriod: '5',       // 매집 세력 포착 — 평균 기간(5일/10일/20일)
    vcpTab: 'all',           // VCP 돌파 — 상태 필터(all/bo/near)
    vcpAsset: 'ALL',         // VCP 돌파 — 시장 필터(전체/한국/미국/ETF)
    vcpShow: 12,             // VCP 돌파 — 카드로 보여 줄 종목 수(더 보기로 늘린다)
    vcpCache: null,          // VCP 계산 캐시(데이터가 바뀌면 다시 계산)
    decPickCache: null,      // 🧭 오늘의 투자판단 — 4단계 후보 계산 캐시(데이터가 바뀌면 다시 계산)
    reversalTab: 'warn',     // 추세전환감지 — 레이더에서 보고 있는 방향(warn/catch)
    krr: null,               // 시총 대비 예탁금·신용잔고 시계열(data/liquidity_ratio.json, 지연 로드)
    krrLoading: false,
    krrPeriod: 'daily',      // 그 시계열의 집계 주기(일·주·월·분기·연)
    mx: null,                // 국고채금리·물가·유가·시총 시계열(data/macro_series.json, 지연 로드)
    mxLoading: false,
    mxPeriod: 'monthly',     // 그 시계열의 집계 단위(일·주·월·연)
    mxOff: {},               // 범례에서 꺼 둔 지표
    us: null,                // 미국 장단기 금리차 vs S&P 500·코스피(data/us_spread_series.json, 지연 로드)
    usLoading: false,
    usPeriod: 'monthly',     // 그 카드의 집계 단위(일·주·월·연)
    usOff: {},               // 범례에서 꺼 둔 계열
    usMode: 'base',          // 오른쪽 지수 축 — base(기준=100) / actual(실제 지수)
    fed: null,               // 미국 기준금리 사이클 vs 3대 지수(data/us_rate_series.json, 지연 로드)
    fedLoading: false,
    fedSpan: 'all',          // 그 카드의 기간(전체/20년/10년/5년)
    fedOff: {},              // 범례에서 꺼 둔 계열
    fedMode: 'base',         // 지수 축 — base(시작=100) / actual(실제 지수)
    sectorView: 'industries',  // 업종·테마 히트맵에서 보는 묶음(industries/themes)
    screenQuery: '',           // 종목 발굴 — 종목명·코드 빠른 검색
    screenKrx: 'ALL',          // 종목 발굴 — 코스피/코스닥 좁히기(ALL/KOSPI/KOSDAQ)
    screenShow: 50,            // 종목 발굴 — 표에 보여 줄 행 수(더 보기로 늘린다)
    screenTeam: null,          // 종목 발굴 — 🏆 모의투자 팀별 발굴 기준(A~L, null=전체)
    pteamView: null,           // 🏆 팀별 발굴 계산 캐시(종목 데이터가 바뀌면 다시 계산)
    ptHeld: null,              // 🏆 모의투자 보유 종목 색인 캐시(종목코드 → 팀 배열)
    periodSel: 'ALL',          // 종목 발굴 — 투자 기간 세그먼트(ALL/d/m/l)
    hmSort: 'cap',             // 업종·테마 소속 종목 정렬(cap 시총순 / chg 등락률순)
    hmAll: false,              // 소속 종목 전체 펼침
    sectorPick: null,          // 히트맵에서 고른 업종·테마 이름(아래 상세에 표시)
    reportCode: '',            // 📋 종합 투자 리포트 — 마지막으로 고른 종목코드(차트 선택과 동기화)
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

  /* 수집기가 넣은 전략 지표(strategies)에서 한 기법만 꺼낸다. 예전 데이터(전략 필드 없음)면 null. */
  function stgOf(s, key) {
    var st = s && s.strategies;
    if (!st || !st[key]) return null;
    return st[key];
  }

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
    if (STATE.tab === 'report') renderReportTab();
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
    STATE.pfTransfer = { mode: '', msg: '' };   // 종목이 바뀌면 이전 복사·불러오기 안내는 지운다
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
                    assetType: 'ETF', stock: null, etf: e, krx: null, hasChart: true };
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
        if (STATE.tab === 'etfall') renderEtfAll();
        if (STATE.tab === 'chart' && STATE.data) renderChartTab();
      })
      .catch(function () { STATE.etfLoading = false; });
  }

  /* ================================================================
     국내 상장 ETF 1,194종 — 목록에는 메타(현재가·NAV·설정액·거래대금·3개월 수익률)만 있고
     일봉은 23종만 수집된다. 나머지는 고를 때마다 Railway 서버(/api/etf/history)가
     네이버 금융 일봉 250봉을 즉석으로 받아 온다(키 필요 없음 · 10분 캐시).
     받아 온 일봉 + etf_list 메타를 합쳐 stocks 의 일반 종목과 같은 모양의 임시 객체를 만든다.
     ================================================================ */
  var ETF_API_DEFAULT = 'https://k0147-production.up.railway.app';

  /* 일봉 API 주소 — 화면에서 저장한 실시간 서버 주소(Railway)가 있으면 같은 서버를 쓴다. */
  function etfApiBase() {
    var saved = '';
    try { saved = rtLoadUrl(); } catch (e) { saved = ''; }
    return saved || ETF_API_DEFAULT;
  }

  function etfHistOf(code) { return (STATE.etfHist || {})[String(code)] || null; }
  function etfStockOf(code) { return (STATE.etfStock || {})[String(code)] || null; }

  /* 6자리 국내 ETF 코드 → {code,name,price,...} 메타(목록에 있으면). */
  function etfMeta(code) {
    var e = etfByCode(code);
    if (e) return e;
    var s = stockByCode(code);
    if (s) return s;
    return { code: String(code), name: String(code), market: 'KR', category: '' };
  }

  /* 서버 응답 → candles({time,open,high,low,close,volume}) */
  function etfBarsToCandles(resp) {
    var raw = (resp && resp.bars) || [];
    var c = { time: [], open: [], high: [], low: [], close: [], volume: [] };
    raw.forEach(function (b) {
      if (!b) return;
      var t = null;
      if (typeof b.time === 'number' && isFinite(b.time)) t = Math.floor(b.time);
      else if (b.date && /^\d{4}-\d{2}-\d{2}$/.test(String(b.date))) {
        var p = String(b.date).split('-');
        t = Math.floor(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2])) / 1000);
      }
      if (t === null) return;
      var o = Number(b.open), h = Number(b.high), l = Number(b.low), cl = Number(b.close);
      if (!isFinite(o) || !isFinite(h) || !isFinite(l) || !isFinite(cl) || cl <= 0) return;
      c.time.push(t); c.open.push(o); c.high.push(h); c.low.push(l); c.close.push(cl);
      c.volume.push(isFinite(Number(b.volume)) ? Number(b.volume) : 0);
    });
    c.last_bar = c.time.length
      ? { date: kstDate(c.time[c.time.length - 1]), source: (resp && resp.source) || '네이버 금융' } : null;
    return c;
  }

  /* 일봉 + ETF 메타 → stocks 의 일반 ETF 객체와 같은 모양(차트·13대 기법·매수/매도 자리 모두 계산) */
  function buildEtfStock(code, meta, candles, resp) {
    code = String(code);
    meta = meta || {};
    var n = candles.close.length;
    if (!n) return null;
    var i = n - 1, close = candles.close[i];
    var prev = n > 1 ? candles.close[i - 1] : null;
    var change = (prev === null) ? null : close - prev;
    var chgPct = (prev === null || !prev) ? null : (close / prev - 1) * 100;
    var hi52 = null, lo52 = null;
    for (var k = 0; k < n; k++) {
      if (hi52 === null || candles.high[k] > hi52) hi52 = candles.high[k];
      if (lo52 === null || candles.low[k] < lo52) lo52 = candles.low[k];
    }
    var ma5 = sma(candles.close, 5), ma20 = sma(candles.close, 20), ma60 = sma(candles.close, 60);
    var ma120 = sma(candles.close, 120), ma200 = sma(candles.close, 200);
    var rsiS = rsiCalc(candles.close, 14);
    var atrS = atrSmaCalc(candles.high, candles.low, candles.close, 14);
    var st = stochCalc(candles.high, candles.low, candles.close, 14, 3, 3);
    var adx = adxCalc(candles.high, candles.low, candles.close, 14);
    var obv = obvCalc(candles.close, candles.volume || []);
    var boll = bollCalc(candles.close, 20, 2);
    var ich = ichimokuCalc(candles.high, candles.low, candles.close);
    var volAvg = n > 20 ? candles.volume.slice(n - 21, n - 1).reduce(function (a, b) { return a + (b || 0); }, 0) / 20 : null;
    var volRatio = (volAvg && candles.volume[i] !== undefined) ? candles.volume[i] / volAvg : null;

    var ma20v = ma20[i], ma60v = ma60[i], ma120v = ma120[i], ma200v = ma200[i];
    var alignment = '혼조';
    if (ma20v !== null && ma60v !== null && ma120v !== null) {
      alignment = (ma20v > ma60v && ma60v > ma120v) ? '정배열'
        : (ma20v < ma60v && ma60v < ma120v ? '역배열' : '혼조');
    }
    var trend = (ma200v === null || close === null) ? '—'
      : (close > ma200v ? (alignment === '정배열' ? '장기 상승' : '상승 전환') : (alignment === '역배열' ? '장기 하락' : '하락 전환'));
    var slope20 = (ma20v !== null && ma20[i - 5] !== undefined && ma20[i - 5] !== null && ma20[i - 5])
      ? (ma20v / ma20[i - 5] - 1) * 100 : null;

    /* 지지·저항 — 최근 120봉 스윙 고저점 + 피봇(전일 시·고·저·종가는 일봉에 시가만 있어 근사) */
    var from = Math.max(0, n - 120);
    var swingHi = null, swingLo = null;
    for (var j = from; j < n; j++) {
      if (swingHi === null || candles.high[j] > swingHi) swingHi = candles.high[j];
      if (swingLo === null || candles.low[j] < swingLo) swingLo = candles.low[j];
    }
    var hh = candles.high[i], ll = candles.low[i], cc = candles.close[i], pc = (prev === null ? cc : prev);
    var pivotP = (hh + ll + cc) / 3;
    var pivots = {
      p: pivotP, r1: 2 * pivotP - ll, s1: 2 * pivotP - hh,
      r2: pivotP + (hh - ll), s2: pivotP - (hh - ll)
    };
    var resR1 = Math.max(pivots.r1, ma20v || 0);
    var resR2 = Math.max(pivots.r2, swingHi || 0);
    var supS1 = Math.min(pivots.s1, ma20v || pivots.s1);
    var supS2 = Math.min(pivots.s2, swingLo || pivots.s2);
    if (resR2 <= close) resR2 = Math.max(resR1 * 1.03, close * 1.03);
    if (supS1 >= close) supS1 = Math.min(close * 0.985, ma20v || close * 0.985);
    if (supS2 >= supS1) supS2 = supS1 * 0.97;

    /* 피보나치 되돌림 — 최근 120봉 고점·저점 사이(고점이 나중이면 상승 파동) */
    var hiIdx = from, loIdx = from;
    for (var q = from; q < n; q++) {
      if (candles.high[q] >= candles.high[hiIdx]) hiIdx = q;
      if (candles.low[q] <= candles.low[loIdx]) loIdx = q;
    }
    var fibDir = hiIdx >= loIdx ? 'up' : 'down';
    var fibHi = candles.high[hiIdx], fibLo = candles.low[loIdx];
    var fibLevels = [23.6, 38.2, 50, 61.8, 78.6].map(function (r) {
      var price = fibDir === 'up' ? fibHi - (fibHi - fibLo) * r / 100 : fibLo + (fibHi - fibLo) * r / 100;
      return { ratio: r, price: price };
    });

    var atr = atrS[i];
    var atrBase = atr || close * 0.02;
    /* 매수·목표·손절 자리는 지지·저항에서 시작하되, 너무 먼 값(스윙 한참 아래)은 현실적인 폭으로 자른다. */
    var entry1 = Math.max(supS1, close * 0.94);
    if (!(entry1 > 0) || entry1 >= close) entry1 = close * 0.98;
    var entry2 = Math.max(supS2, entry1 * 0.95, close * 0.88);
    if (!(entry2 > 0) || entry2 >= entry1) entry2 = entry1 * 0.97;
    var target1 = Math.min(Math.max(resR1, close * 1.03), close * 1.12);
    var target2 = Math.min(Math.max(resR2, target1 * 1.03), close * 1.30);
    if (!(target2 > target1)) target2 = target1 * 1.05;
    var stopPrice = Math.max(close * 0.90, Math.min(entry2 - atrBase, entry2 * 0.985));
    if (!(stopPrice > 0) || stopPrice >= entry2) stopPrice = entry2 * 0.98;
    if (stopPrice >= close) stopPrice = close * 0.95;
    var rr = (stopPrice < close) ? (target1 - close) / (close - stopPrice) : null;

    var stK = st.k[i], stD = st.d[i];
    var atrPct = (atr && close) ? atr / close * 100 : null;
    var obvSlope = (n > 21) ? (obv[i] - obv[i - 20]) / 20 : null;
    var bbPctB = (boll.upper[i] !== null && boll.lower[i] !== null && boll.upper[i] !== boll.lower[i])
      ? (close - boll.lower[i]) / (boll.upper[i] - boll.lower[i]) * 100 : null;
    var bbWidth = (boll.mid[i]) ? (boll.upper[i] - boll.lower[i]) / boll.mid[i] * 100 : null;

    var flags = [];
    if (ma200v !== null && close < ma200v) flags.push('종가가 MA200 아래(장기 추세 이탈)');
    if (rsiS[i] !== null && rsiS[i] >= 70) flags.push('RSI 과매수');
    if (rsiS[i] !== null && rsiS[i] <= 30) flags.push('RSI 과매도');

    return {
      code: code, ticker: code, name: meta.name || code,
      market: 'KR', krx: meta.krx || 'KOSPI',
      sector: 'ETF · ' + (meta.category || '국내'),
      asset_type: 'ETF', assetType: 'ETF',
      category: meta.category || '',
      close: close, prev_close: prev, change: change, change_pct: chgPct,
      nav: (meta.nav === undefined ? null : meta.nav),
      deviation_pct: (meta.deviation_pct === undefined ? null : meta.deviation_pct),
      aum_krw: meta.aum_krw || null, value_krw: meta.value_krw || null,
      return_3m: (meta.return_3m === undefined ? null : meta.return_3m),
      volume: candles.volume[i] || null,
      high52: hi52, low52: lo52,
      from_high52_pct: (hi52 && close) ? (close / hi52 - 1) * 100 : null,
      rsi14: rsiS[i], volume_ratio: volRatio,
      ma_alignment: alignment, ma20_slope_pct: slope20, trend: trend,
      ma: { ma5: ma5[i], ma20: ma20v, ma60: ma60v, ma120: ma120v, ma200: ma200v },
      support: { s1: supS1, s2: supS2 }, resistance: { r1: resR1, r2: resR2 },
      candles: candles,
      ichimoku: { tenkan: ich.tenkan, kijun: ich.kijun, span_a: ich.spanA, span_b: ich.spanB },
      precision: {
        available: true,
        asof: candles.last_bar ? candles.last_bar.date : '',
        close: close,
        indicators: {
          stoch: { k: stK, d: stD,
            state: (stK === null ? '' : (stK >= 80 ? '과매수' : (stK <= 20 ? '과매도' : '중립'))) },
          adx: { value: adx.adx[i], plus_di: adx.pdi[i], minus_di: adx.ndi[i],
            state: (adx.adx[i] === null ? '' : (adx.adx[i] >= 25 ? '추세 형성' : '추세 약함')),
            direction: (adx.pdi[i] !== null && adx.ndi[i] !== null ? (adx.pdi[i] >= adx.ndi[i] ? '상승' : '하락') : '') },
          atr: { value: atr, pct: atrPct },
          obv: { value: obv[i], state: (obvSlope === null ? '—' : (obvSlope > 0 ? '상승(매수 우위)' : '하락(매도 우위)')), slope20: obvSlope },
          bollinger: { percent_b: bbPctB, width_pct: bbWidth,
            squeeze: (bbWidth !== null && bbWidth <= 8) }
        },
        fib: { direction: fibDir, levels: fibLevels,
          note: fibDir === 'up' ? '상승 파동(저점→고점) 뒤 되돌림 구간' : '하락 파동(고점→저점) 뒤 반등 구간' },
        pivots: pivots,
        patterns: [], flags: flags,
        series: { ma200: ma200 }
      },
      advice: {
        verdict: '', grade: 3, tone: 'neutral', score: null,
        counts: { buy: 0, neutral: 0, sell: 0 }, rationale: [],
        levels: {
          entry1: { price: entry1, label: '1차 지지(피봇 S1·20일선)', kind: '1차 매수 고려' },
          entry2: { price: entry2, label: '2차 지지(피봇 S2)', kind: '2차 분할 매수' },
          target1: { price: target1, label: '1차 저항(피봇 R1·20일선)', kind: '목표·차익실현 1차' },
          target2: { price: target2, label: '2차 저항(스윙 고점)', kind: '목표·차익실현 2차' },
          stop: { price: stopPrice, label: '2차 지지 이탈 + ATR14 보정', kind: '손절 기준' },
          risk_reward: rr
        }
      },
      quote_source: '네이버 금융',
      close_source_note: '일봉 ' + n + '봉 즉석 조회(' + ((resp && resp.source) || '네이버 금융') +
        (resp && resp.fetched_at ? ' · ' + fmtDateTime(resp.fetched_at) : '') + ')',
      news: [], news_source: '—', events: [],
      instant: true
    };
  }

  /* REST 호출 — 성공하면 STATE.etfStock[code] 에 임시 stock 객체를 넣고 상태를 ok 로. */
  function loadEtfHistory(code, force) {
    code = String(code);
    var prev = etfHistOf(code);
    if (!force && prev && (prev.status === 'loading' || prev.status === 'ok')) return;
    STATE.etfHist[code] = { status: 'loading', at: Date.now(), err: '' };
    var url = etfApiBase() + '/api/etf/history/' + encodeURIComponent(code);
    fetch(url, { cache: 'no-store' })
      .then(function (r) {
        return r.json().then(function (j) { return { ok: r.ok, body: j }; })
          .catch(function () { return { ok: false, body: null }; });
      })
      .then(function (res) {
        var body = res.body || {};
        if (!body.ok || !(body.bars || []).length) {
          throw new Error(body.message || body.error || '일봉 데이터를 받지 못했습니다.');
        }
        var candles = etfBarsToCandles(body);
        var obj = buildEtfStock(code, etfMeta(code), candles, body);
        if (!obj) throw new Error('일봉을 해석하지 못했습니다.');
        STATE.etfStock[code] = obj;
        STATE.etfHist[code] = { status: 'ok', at: Date.now(), err: '', count: candles.close.length,
          name: body.name || obj.name, cached: !!body.cached };
      })
      .catch(function (e) {
        STATE.etfStock[code] = null;
        STATE.etfHist[code] = { status: 'err', at: Date.now(),
          err: String((e && e.message) || e || '알 수 없는 오류'), count: 0 };
      })
      .then(function () {
        // 보고 있던 화면이 그 종목이면 다시 그린다(차트·전체 ETF 목록 양쪽).
        if (STATE.tab === 'chart' && STATE.data) renderChartTab();
        if (STATE.tab === 'etfall') renderEtfAll();
        if (STATE.tab === 'report' && STATE.data) renderReportTab();
      });
  }

  /* 즉석 조회 대기·실패 화면 — etf_list 메타 요약 카드는 항상 먼저 보여 준다. */
  function etfInstantPanel(code) {
    var meta = etfMeta(code);
    var rec = etfHistOf(code) || {};
    var loading = rec.status === 'loading';
    var rows = [
      ['현재가', meta.price === undefined || meta.price === null ? '—' : fmtPrice(meta.price, 'KRW')],
      ['등락률', meta.change_pct === undefined || meta.change_pct === null ? '—' : pct(meta.change_pct, 2)],
      ['NAV', meta.nav === undefined || meta.nav === null ? '—' : fmtPrice(meta.nav, 'KRW')],
      ['NAV 괴리율', etfDevPlain(meta, 2)],
      ['설정액(순자산)', meta.aum_krw ? capFmt(meta.aum_krw) + '원' : '—'],
      ['거래대금', meta.value_krw ? capFmt(meta.value_krw) + '원' : '—'],
      ['3개월 수익률', meta.return_3m === undefined || meta.return_3m === null ? '—' : pct(meta.return_3m, 2)],
      ['분류', meta.category || 'ETF'],
      ['기준일', (etfBox() || {}).generated_at ? fmtDateTime((etfBox() || {}).generated_at) : '—']
    ];
    var cells = rows.map(function (r) {
      var tone = r[0] === '등락률' || r[0] === '3개월 수익률' ? ' class="' + cls(meta.change_pct) + '"' :
        (r[0] === 'NAV 괴리율' ? ' class="' + ((etfDevOf(meta) && etfDevOf(meta).anomaly) ? 'flat' : cls(meta.deviation_pct)) + '"' : '');
      return '<tr><td>' + r[0] + '</td><td' + tone + '>' + r[1] + '</td></tr>';
    }).join('');
    var head = '<div class="etf-inst-head">' +
      '<div><div class="etf-inst-name">' + (meta.name || code) + ' ' + etfBadge() + '</div>' +
      '<div class="hint">' + code + ' · ' + (meta.category || '국내 상장 ETF') + '</div></div>' +
      '<div class="etf-inst-api">일봉 출처 <b>' + escHtml(etfApiBase().replace(/^https?:\/\//, '')) + '</b></div>' +
      '</div>';
    var status;
    if (loading) {
      status = '<div class="etf-inst-state loading"><span class="loading-dot"></span>' +
        '<b>250봉 일봉을 불러오는 중입니다…</b><span>처음 조회는 1~2초, 같은 종목은 10분간 바로 열립니다.</span></div>';
    } else if (rec.status === 'err') {
      status = '<div class="etf-inst-state err"><b>일봉 차트를 불러오지 못했습니다</b>' +
        '<span>' + escHtml(rec.err || '차트 서버가 응답하지 않습니다.') + '</span>' +
        '<span class="hint">차트 서버(Railway)가 잠시 멈춰 있을 수 있습니다. 아래 요약은 수집 데이터 기준이라 그대로 볼 수 있어요.</span>' +
        '<button type="button" class="btn-primary" data-etfretry="' + code + '">↻ 다시 시도</button></div>';
    } else {
      status = '';
    }
    return '<div class="card etf-inst-card">' +
      head + status +
      '<div class="etf-inst-grid"><table class="mini-table">' + cells + '</table></div>' +
      '<p class="hint">이 ETF는 수집 데이터에 일봉이 없어 고를 때마다 네이버 금융에서 250봉을 즉석으로 받아 차트·13대 기법·매수/매도 자리를 계산합니다.</p>' +
      '</div>';
  }

  var TECH_ORDER = ['ma', 'bb', 'macd', 'rsi', 'ichimoku'];
  var TECH_LABEL = { ma: '이동평균선', bb: '볼린저 밴드', macd: 'MACD', rsi: 'RSI', ichimoku: '일목균형표' };
  var BIAS_LABEL = { buy: '매수 우위', sell: '매도 우위', neutral: '중립' };
  var OVERLAY_ORDER = ['sr', 'fib', 'vwap', 'supertrend'];
  var OVERLAY_LABEL = { sr: '지지·저항선', fib: '피보나치', vwap: 'VWAP(20·60)', supertrend: '슈퍼트렌드' };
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
      var mm = String(d.getMonth() + 1).padStart(2, '0'), dd = String(d.getDate()).padStart(2, '0');
      var hh = String(d.getHours()).padStart(2, '0'), mi = String(d.getMinutes()).padStart(2, '0');
      return mm + '.' + dd + ' ' + hh + ':' + mi;
    } catch (e) { return iso; }
  }
  function fmtBizDate(s) {
    if (!s || String(s).length !== 8) return s || '—';
    s = String(s);
    return s.slice(0, 4) + '.' + s.slice(4, 6) + '.' + s.slice(6, 8);
  }

  /* 수집 시각을 한국 시간(KST, UTC+9)으로 "2026.12.02 10:40"까지 표시한다.
     입력에 시간대 표기(Z·+09:00 등)가 있으면 그 표기를 실제 UTC 시각으로 읽어 +9시간을 한 번만 더하고,
     표기가 없을 때만 입력된 연·월·일·시·분을 이미 KST로 본다. (예: "…+09:00"에 9시간을 또 더해 20:45가 되던 버그) */
  function pad2(v) { return (v < 10 ? '0' : '') + v; }
  function fmtStampKST(iso) {
    var s = String(iso || '').trim();
    var m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/);
    if (!m) return '';
    var y = +m[1], mo = +m[2], da = +m[3], hh = +m[4], mi = +m[5];
    if (/(?:Z|[+-]\d{2}:?\d{2})$/.test(s)) {
      var k = new Date(s);
      if (!isNaN(k.getTime())) {
        k = new Date(k.getTime() + 9 * 3600 * 1000);
        y = k.getUTCFullYear(); mo = k.getUTCMonth() + 1; da = k.getUTCDate();
        hh = k.getUTCHours(); mi = k.getUTCMinutes();
      }
    }
    return y + '.' + pad2(mo) + '.' + pad2(da) + ' ' + pad2(hh) + ':' + pad2(mi);
  }
  /* 기준 표시용: "2026.12.02 10:40" (수집 시각). 없으면 날짜만. */
  function asOfStamp(meta) {
    meta = meta || {};
    var st = fmtStampKST(meta.generated_at) || fmtStampKST(meta.generated_at_utc);
    return st || fmtBizDate(meta.data_date || '');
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
  /* 헤더(모바일 2단)·탭 바 높이는 글꼴·실시간 상태·화면 폭에 따라 바뀐다.
     바뀔 때마다 --topbar-h·--tabs-h 를 다시 넘겨 고정 띠 아래로 본문이 가려지지 않게 한다. */
  function watchStickyHeights() {
    if (typeof ResizeObserver === 'undefined') return;
    var obs = function (el) {
      if (!el) return null;
      try {
        var ro = new ResizeObserver(function () { syncTopbarHeight(); });
        ro.observe(el);
        return ro;
      } catch (e) { return null; }
    };
    STATE.stickyRO = [obs(document.querySelector('.topbar')), obs(document.querySelector('.tabs'))];
  }

  function boot() {
    /* 뒤로 가기 때 브라우저가 예전 스크롤 위치를 임의로 되살리지 않게 한다(탭마다 우리가 직접 잡는다). */
    try {
      if (typeof history !== 'undefined' && history && 'scrollRestoration' in history) {
        history.scrollRestoration = 'manual';
      }
    } catch (e) {}
    initTheme();
    bindTabs();
    watchTableLayout();
    syncTopbarHeight();
    watchStickyHeights();
    centerActiveTab(false);
    if (typeof window !== 'undefined' && window.addEventListener) {
      window.addEventListener('resize', function () {
        syncTopbarHeight(); applyMetaLine(); centerActiveTab(false);
        if (STATE.data && $('#sectorThemes')) renderSectors();   // 타일 크기는 화면 폭에 맞춰 다시 계산
        // 추세전환 점수 추이 그래프는 폭에 맞춰 좌표를 다시 잡는다(좁은 화면↔넓은 화면 전환 때만).
        if (STATE.data && STATE.tab === 'reversal' && $('#reversalBody')) {
          var nr = window.innerWidth < 700;
          if (nr !== STATE.trNarrow) renderReversal();
        }
        // 금·은 차트는 그린 폭에 맞춰 좌표를 잡으므로 폭이 바뀌면 다시 그린다.
        if (STATE.data && STATE.tab === 'metals' && $('#metalsBody')) drawMetalsChart();
        // 환율·채권 차트도 같은 이유로 폭이 바뀌면 다시 그린다.
        if (STATE.data && STATE.tab === 'fx' && $('#fxChartHost')) drawFxChart();
        if (STATE.data && STATE.tab === 'bondinvest' && $('#bdChartHost')) drawBdChart();
      });
    }
    // 업종·테마 트리맵 — 숨은 탭에서 그렸거나(폭 0) 화면 폭이 바뀌면 그린 폭과 달라지므로 다시 그린다.
    if (typeof ResizeObserver !== 'undefined') {
      var hmHost = $('#sectorThemes');
      if (hmHost) {
        STATE.hmRO = new ResizeObserver(function () {
          if (!STATE.data) return;
          var w = hmHost.clientWidth;
          if (w >= 160 && Math.abs(w - (STATE.hmLayoutW || 0)) > 2) renderSectors();
        });
        try { STATE.hmRO.observe(hmHost); } catch (e) { STATE.hmRO = null; }
      }
    }
    STATE.favs = loadFavs();
    try { STATE.macroOn = localStorage.getItem('si-macro') !== 'off'; } catch (e) { STATE.macroOn = true; }
    STATE.portfolio = loadPortfolio();
    STATE.strategy = loadStrategy();
    try { STATE.dartKey = localStorage.getItem('si-dart-key') || ''; } catch (e) { STATE.dartKey = ''; }
    $('#reloadBtn').addEventListener('click', function () { loadData(true); });
    bindShare();
    bindPaperLinks();      // 🏆 모의투자 보유 배지 → 그 팀 상세(화면마다 다시 그려져도 한 곳에서 받는다)
    initRealtime();
    initHistory();
    loadData(false);
  }

  /* ---------------------------------------------------------------- 브라우저 뒤로 가기
     모바일/홈화면 PWA에서 뒤로 가기를 눌러도 사이트를 바로 나가지 않고,
     직전에 보던 탭·차트 종목·기업분석 리포트로 돌아가게 한다. */
  var TAB_LIST = ['indices', 'decision', 'supply', 'liquidity', 'bonds', 'screener', 'rising', 'vcp', 'etfall', 'chart', 'company', 'report', 'portfolio', 'paper', 'metals', 'fx', 'bondinvest', 'reversal', 'daytrading'];

  /* 상단 메뉴 8개 — 화면을 묶은 단위. 주소 해시는 예전 탭 이름(#reversal·#bonds·#metals 등)을 그대로
     받아, 종목 클릭·추세전환 내부 링크·옛 즐겨찾기 딥링크가 모두 같은 화면으로 이어진다.
     · ⚡ 추세·유동성 = 추세전환감지·수급·유동성·국채금리를 한 메뉴로
     · 🪙 금·환율·채권 = 금·은 · 환율 · 채권 투자를 한 메뉴로(묶음 키 assets, #metals 해시 호환) */
  var TAB_GROUPS = [
    { key: 'indices', views: ['indices'] },
    { key: 'decision', views: ['decision'] },
    { key: 'trend', views: ['reversal', 'supply', 'liquidity', 'bonds'] },
    { key: 'discovery', views: ['screener', 'daytrading', 'rising', 'vcp', 'etfall'] },
    { key: 'analysis', views: ['chart', 'company', 'report'] },
    { key: 'portfolio', views: ['portfolio'] },
    { key: 'paper', views: ['paper'] },
    { key: 'assets', views: ['metals', 'fx', 'bondinvest'] }
  ];
  function groupOfTab(tab) {
    for (var i = 0; i < TAB_GROUPS.length; i++) {
      var g = TAB_GROUPS[i];
      if (g.key === tab || g.views.indexOf(tab) >= 0) return g;
    }
    return TAB_GROUPS[0];
  }
  /* 메뉴 묶음 이름이 들어오면 그 묶음의 첫 탭으로 — 화면은 언제나 탭 하나가 열린 상태다. */
  function normalizeTab(tab) {
    if (TAB_LIST.indexOf(tab) >= 0) return tab;
    return groupOfTab(tab).views[0];
  }

  function histObj() { return (typeof history !== 'undefined') ? history : null; }

  function histState() {
    var st = { si: 1, tab: STATE.tab };
    if (STATE.tab === 'chart' && STATE.target && STATE.target.key) {
      st.target = { type: STATE.target.type, key: STATE.target.key };
    }
    if (STATE.tab === 'company') {
      st.companyQuery = STATE.companyQuery || '';
      st.companyCode = (STATE.company && STATE.company.code) ||
        (STATE.companyBasic && STATE.companyBasic.code) || '';
    }
    if (STATE.tab === 'report') st.reportCode = STATE.reportCode || '';
    return st;
  }

  function pushHistory() {
    if (STATE.historySkip || !STATE.histReady) return;
    var h = histObj();
    if (!h || !h.pushState) return;
    try { h.pushState(histState(), '', '#' + (STATE.tab || 'indices')); } catch (e) {}
  }

  function restoreCompanyByCode(code) {
    STATE.company = null; STATE.companyBasic = null; STATE.companyMiss = '';
    if (!code) return;
    var c = companyByCode(code);
    if (c) { STATE.company = c; return; }
    var k = krxByCode(code);
    if (k) { STATE.companyBasic = k; return; }
    STATE.companyMiss = code;
  }

  function onPopState(e) {
    var st = e && e.state;
    var tab = (st && st.si && TAB_LIST.indexOf(st.tab) >= 0) ? st.tab : 'indices';
    STATE.historySkip = true;
    try {
      if (st && st.si && st.target && st.target.key) {
        STATE.target = { type: st.target.type, key: st.target.key };
      }
      if (tab === 'company') restoreCompanyByCode(st && st.companyCode);
      if (tab === 'report' && st && st.reportCode) STATE.reportCode = String(st.reportCode);
      switchTab(tab);
    } finally {
      STATE.historySkip = false;
    }
  }

  function initHistory() {
    var h = histObj();
    if (!h) return;
    if (typeof window !== 'undefined' && window.addEventListener) {
      window.addEventListener('popstate', onPopState);
      // 주소 끝 해시가 바뀌면(딥링크·직접 주소 입력) 그 탭으로 따라간다. pushState 는 hashchange 를 만들지 않는다.
      window.addEventListener('hashchange', syncFromHash);
    }
    var initial = '';
    try { initial = (typeof location !== 'undefined' && location.hash) ? String(location.hash).replace('#', '') : ''; }
    catch (e) { initial = ''; }
    if (TAB_LIST.indexOf(initial) >= 0 && initial !== STATE.tab) {
      STATE.historySkip = true;
      try { switchTab(initial); } finally { STATE.historySkip = false; }
    }
    STATE.histReady = true;
    if (h.replaceState) {
      try { h.replaceState(histState(), '', '#' + (STATE.tab || 'indices')); } catch (e) {}
    }
  }

  /* 주소 해시(#portfolio 등)와 현재 탭을 맞춘다. 데이터가 늦게 도착해도 한 번 더 호출된다. */
  function syncFromHash() {
    var t = '';
    try { t = (typeof location !== 'undefined' && location.hash) ? String(location.hash).replace('#', '') : ''; }
    catch (e) { t = ''; }
    if (TAB_LIST.indexOf(t) < 0 || t === STATE.tab) return;
    STATE.historySkip = true;
    try { switchTab(t); } finally { STATE.historySkip = false; }
  }

  function loadData(force) {
    var url = 'data/market_data.json' + (force ? '?t=' + Date.now() : '');
    showSkeleton();
    // 평소에는 브라우저 캐시를 쓰되 ETag 로 매번 새로 확인한다(자료가 그대로면 304 로 본문을 받지 않는다).
    fetch(url, { cache: force ? 'no-store' : 'no-cache' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (json) {
        STATE.data = json;
        rebuildEtfIndex();
        $('#errorBox').hidden = true;
        renderAll();
        syncFromHash();      // 페이지가 뜬 뒤 해시가 적용된 경우(딥링크) 그 탭으로
        loadCompanies();
        loadKrx();
        if (!etfList().length) loadEtfList();
        if (STATE.rt && STATE.rt.on) rtPoll();   // 새 데이터에 맞춰 종목코드 목록으로 다시 받는다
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
    ['#supplyBody', '#liquidityBody', '#bondsBody', '#screenBody', '#risingBody', '#vcpBody', '#etfAllBody', '#chartBody', '#companyBody', '#reportBody', '#portfolioBody', '#paperBody', '#metalsBody', '#fxBody', '#bondinvestBody', '#reversalBody', '#trAlert', '#dtEnv', '#dtPicks', '#dtGuide'].forEach(function (s) {
      var t = $(s); if (t) t.innerHTML = '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
    });
  }

  function bindTabs() {
    $$('.tab').forEach(function (btn) {
      btn.addEventListener('click', function () {
        // 상단 메뉴는 data-group(묶음), 예전 구조의 버튼은 data-tab(탭) — 둘 다 받는다.
        switchTab(btn.getAttribute('data-group') || btn.getAttribute('data-tab'));
      });
    });
    $$('.subtab').forEach(function (btn) {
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

  /* 탭 바가 좁아 가로로 넘칠 때(모바일) 활성 메뉴가 가운데 오도록 스크롤한다. */
  function centerActiveTab(smooth) {
    var bar = $('.tabs');
    if (!bar || typeof bar.scrollWidth !== 'number') return;
    if (bar.scrollWidth <= bar.clientWidth + 2) return;
    var btn = null;
    var gk = groupOfTab(STATE.tab).key;
    $$('.tab').forEach(function (b) {
      if (btn) return;
      var key = b.getAttribute('data-group') || b.getAttribute('data-tab');
      if (groupOfTab(key).key === gk) btn = b;
    });
    if (!btn || typeof btn.offsetLeft !== 'number' || typeof btn.offsetWidth !== 'number') return;
    var left = btn.offsetLeft - (bar.clientWidth - btn.offsetWidth) / 2;
    if (!isFinite(left)) return;
    left = Math.max(0, Math.min(left, bar.scrollWidth - bar.clientWidth));
    if (bar.scrollTo) { try { bar.scrollTo({ left: left, behavior: smooth ? 'smooth' : 'auto' }); } catch (e) { bar.scrollLeft = left; } }
    else bar.scrollLeft = left;
  }

  /* 모바일에서 하위 탭 줄이 가로로 넘칠 때(예: 종목 발굴 4개) 활성 하위 탭이 보이게 스크롤한다. */
  function centerActiveSubtab() {
    var nav = null;
    $$('.subnav').forEach(function (n) { if (!nav && !n.hidden) nav = n; });
    if (!nav || typeof nav.scrollWidth !== 'number' || typeof nav.clientWidth !== 'number') return;
    if (nav.scrollWidth <= nav.clientWidth + 2) return;
    var btn = nav.querySelector ? nav.querySelector('.subtab.is-active') : null;
    if (!btn || typeof btn.offsetLeft !== 'number' || typeof btn.offsetWidth !== 'number') return;
    var left = btn.offsetLeft - (nav.clientWidth - btn.offsetWidth) / 2;
    if (!isFinite(left)) return;
    left = Math.max(0, Math.min(left, nav.scrollWidth - nav.clientWidth));
    if (nav.scrollTo) { try { nav.scrollTo({ left: left, behavior: 'smooth' }); } catch (e) { nav.scrollLeft = left; } }
    else nav.scrollLeft = left;
  }

  function switchTab(tab) {
    var prev = STATE.tab;
    // 이미 열린 메뉴를 다시 누르면 그 안에서 보던 화면(하위 탭)을 그대로 둔다.
    if (TAB_LIST.indexOf(tab) < 0 && STATE.group === tab && TAB_LIST.indexOf(prev) >= 0) tab = prev;
    tab = normalizeTab(tab);
    var g = groupOfTab(tab);
    STATE.tab = tab;
    STATE.group = g.key;
    $$('.tab').forEach(function (b) {
      var key = b.getAttribute('data-group') || b.getAttribute('data-tab');
      var on = groupOfTab(key).key === g.key;
      b.classList.toggle('is-active', on);
      if (b.setAttribute) b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $$('.subtab').forEach(function (b) {
      var on = b.getAttribute('data-tab') === tab;
      b.classList.toggle('is-active', on);
      if (b.setAttribute) b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    // 하위 탭 줄은 그 묶음(2개 이상인 메뉴)이 열렸을 때만 보인다.
    $$('.subnav').forEach(function (n) { n.hidden = n.getAttribute('data-group') !== g.key; });
    TAB_LIST.forEach(function (t) {
      var p = $('#panel-' + t);
      if (p) p.hidden = (t !== tab);
    });
    if (tab === 'rising' && STATE.data) renderRising();
    if (tab === 'vcp' && STATE.data) renderVcp();
    if (tab === 'etfall') renderEtfAll();
    if (tab === 'indices' && STATE.data) renderSectors();   // 숨은 동안 폭을 못 재고 못 그렸다면 여기서 그린다
    if (tab === 'bonds' && STATE.data) renderBonds();
    if (tab === 'chart' && STATE.data) renderChartTab();
    if (tab === 'portfolio' && STATE.data) renderPortfolio();
    if (tab === 'paper' && STATE.data) renderPaper();
    if (tab === 'metals' && STATE.data) renderMetals();
    if (tab === 'fx' && STATE.data) renderFxInvest();
    if (tab === 'bondinvest' && STATE.data) renderBondInvest();
    if (tab === 'reversal' && STATE.data) renderReversal();
    if (tab === 'decision' && STATE.data) renderDecision();
    if (tab === 'daytrading' && STATE.data) renderDayTrading();
    if (tab === 'company') { loadKrx(); renderCompany(); }
    if (tab === 'report' && STATE.data) { loadKrx(); renderReportTab(); }
    fitCharts();
    centerActiveTab();
    centerActiveSubtab();
    if (typeof decorateTables === 'function') decorateTables(document);
    scrollToPanelTop();   // 고정 헤더·탭 바 아래로 본문 첫 카드가 가려지지 않게
    if (tab !== prev) pushHistory();
  }

  /* 긴 출처·계산 기준 안내는 'ⓘ 기준'으로 접어 둔다 — 화면을 차지하지 않게. */
  function foldNote(title, bodyHtml) {
    if (!bodyHtml) return '';
    return '<details class="note-fold"><summary>ⓘ ' + title + '</summary>' +
      '<div class="note-body">' + bodyHtml + '</div></details>';
  }

  /* 상단 헤더 — 좁은 화면에서는 로고 옆 설명을 짧게 줄여 잘리지 않게 한다. */
  function applyMetaLine() {
    var el = $('#metaLine'), m = STATE.metaLine;
    if (!el || !m) return;
    var w = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth : 1280;
    el.textContent = w <= 340 ? m.tiny : (w <= 640 ? m.short : m.full);
  }

  function setMetaLine(meta, counts) {
    // 국내는 시총 상위(코스피 200·코스닥 150) 유니버스라 종목 수가 매 수집 때 달라질 수 있다 → 데이터에서 센다.
    var all = (STATE.data && STATE.data.stocks) || [];
    var kr = 0, us = 0, etf = 0;
    all.forEach(function (x) {
      if (isEtfAsset(x)) etf++;
      else if (x.market === 'US') us++;
      else kr++;
    });
    var rule = ((meta || {}).universe || {}).rule || '';
    STATE.metaLine = {
      full: (counts.indices || 0) + '개 지수 · 종목 ' + fmt(all.length, 0) +
        (kr ? ' (국내 ' + kr + (rule ? '·시총 상위 200/150' : '') + ' · 미국 ' + us + ' · ETF ' + etf + ')' : '') +
        (counts.etf_list ? ' · ETF 목록 ' + fmt(counts.etf_list, 0) + '종' : '') +
        ' · 수집 ' + fmtDateTime(meta.generated_at),
      short: (counts.indices || 0) + '개 지수 · 종목 ' + fmt(all.length, 0) +
        (kr ? ' (국내 ' + kr + ')' : ''),
      tiny: '지수 ' + (counts.indices || 0) + ' · 종목 ' + fmt(all.length, 0)
    };
    applyMetaLine();
  }

  /* 탭 바가 헤더 바로 아래에 붙도록 실제 헤더·탭 바 높이를 CSS 변수로 넘긴다.
     --topbar-h: 헤더 높이(모바일 2단이면 그만큼 커진다) · --tabs-h: 탭 바 높이
     --sticky-h = 둘의 합. 본문이 이 띠 아래로 들어오지 않게 스크롤 위치를 잡는다. */
  function syncTopbarHeight() {
    var tb = document.querySelector('.topbar');
    var tabs = document.querySelector('.tabs');
    var root = document.documentElement;
    if (!root || !root.style || !root.style.setProperty) return;
    if (tb && typeof tb.offsetHeight === 'number' && tb.offsetHeight) {
      root.style.setProperty('--topbar-h', tb.offsetHeight + 'px');
    }
    if (tabs && typeof tabs.offsetHeight === 'number' && tabs.offsetHeight) {
      root.style.setProperty('--tabs-h', tabs.offsetHeight + 'px');
    }
  }

  /* 고정 띠(대메뉴 탭 바)의 높이 — 2026-12-16부터 대메뉴 바만 sticky(top:0)라 탭 바 높이만 센다. */
  function stickyStackHeight() {
    var tabs = document.querySelector('.tabs');
    return (tabs && tabs.offsetHeight) || 0;
  }

  /* 탭을 바꿨을 때 본문 첫 카드·제목이 고정 띠에 가려지지 않는 위치로 올린다.
     예전에는 window.scrollTo({top:0,behavior:'smooth'}) 였는데,
     (a) 뒤로 가기로 돌아올 때 브라우저가 예전 스크롤 위치(history)를 되살려
     패널 제목·카드 윗부분이 헤더 밑에 깔렸고(모바일 3줄 탭 바 + 2단 헤더),
     (b) 부드러운 스크롤이 중간에 끊기면 같은 일이 생겼다.
     지금은 고정 띠 높이를 실제로 재서 한 번에 정확히 올린다. */
  function scrollToPanelTop() {
    var main = document.querySelector('main');
    var tabs = document.querySelector('.tabs');
    /* 탭 바는 고정(sticky)이라 화면 안에서의 아래 끝 = 헤더 높이 + 탭 바 높이. 서브픽셀까지 맞춘다. */
    var stick = stickyStackHeight();
    var y = 0;
    if (main && main.getBoundingClientRect) {
      y = main.getBoundingClientRect().top + (window.pageYOffset || window.scrollY || 0) - stick;
    }
    y = Math.max(0, Math.round(y));
    try {
      if (window.scrollTo) window.scrollTo({ top: y, left: 0, behavior: 'auto' });
    } catch (e) {
      try { window.scrollTo(0, y); } catch (e2) {}
    }
  }

  function renderAll() {
    var d = STATE.data;
    if (!d) return;
    var meta = d.meta || {};
    var counts = meta.counts || {};
    setMetaLine(meta, counts);
    $('#asofPill').textContent = '기준 ' + asOfStamp(meta);
    $('#disclaimer').textContent = '공개 시장 데이터를 기술적으로 계산한 참고 자료입니다. 투자 판단과 그 결과의 책임은 본인에게 있습니다.';
    $('#sources').innerHTML = '<details class="note-fold foot-src"><summary>ⓘ 데이터 출처</summary>' +
      '<div class="note-body">' +
      (meta.sources || []).map(function (s) { return s.name + ' — ' + s.use; }).join('<br>') +
      '</div></details>';

    if (!STATE.target) {
      var first = (d.indices && d.indices[0]) || null;
      STATE.target = first ? { type: 'index', key: first.key } : (d.stocks[0] ? { type: 'stock', key: d.stocks[0].code } : null);
    }
    renderIndices();
    renderSectors();
    renderSupply();
    renderLiquidity();
    renderBonds();
    renderScreener();
    renderRising();
    renderVcp();
    if (STATE.tab === 'chart') renderChartTab();
    if (STATE.tab === 'portfolio') renderPortfolio();
    if (STATE.tab === 'paper') renderPaper();
    if (STATE.tab === 'metals') renderMetals();
    if (STATE.tab === 'fx') renderFxInvest();
    if (STATE.tab === 'bondinvest') renderBondInvest();
    if (STATE.tab === 'reversal') renderReversal();
    if (STATE.tab === 'decision') renderDecision();
    if (STATE.tab === 'daytrading') renderDayTrading();
    if (STATE.tab === 'company') renderCompany();
    if (STATE.tab === 'report') renderReportTab();
  }

  /* ---------------------------------------------------------------- 지수 탭 */
  var REGION_LABEL = { KR: '한국', US: '미국', EU: '유럽', JP: '일본', CN: '중국', HK: '홍콩', IN: '인도' };

  /* 지수 카드 순서(위에서부터 읽기 좋은 순) — 국내 → 미국 → 아시아·유럽.
     데이터에 없는 키(다우 등)는 순서표에만 있어도 무해하고, 새 지수가 생기면 뒤에 붙는다. */
  var INDEX_ORDER = [
    'KOSPI', 'KOSDAQ',                                                       // 국내
    'NASDAQ', 'SP500', 'DJI', 'NDX', 'SOX',                                  // 미국: 나스닥 종합 → S&P500 → 다우 → 나스닥100 → 필반
    'N225', 'SSEC', 'HSI', 'STOXX50E', 'NIFTY'                               // 아시아·유럽
  ];
  var INDEX_GROUPS = [
    { label: '국내', markets: ['KR'] },
    { label: '미국', markets: ['US'] },
    { label: '아시아·유럽', markets: ['JP', 'CN', 'HK', 'EU', 'IN'] }
  ];
  function indexRank(ix) {
    var i = INDEX_ORDER.indexOf(ix.key);
    return i < 0 ? 900 : i;
  }

  /* 지수 카드: 세로로 긴 카드 대신 한 줄에 여러 개 놓는 컴팩트 가로 카드.
     이름·현재가·등락률 배지·핵심 보조치(MA20·MA200 대비, RSI)만 남기고
     절대 등락·통화·추세는 title(길게 누르기/마우스 오버)로 접어 둔다. */
  function indexCard(ix) {
    var pos = ix.ma_position_pct || {};
    var live = rtVal('index:' + ix.key);      // 실시간 연결 시 현재가·등락만 덮어쓴다(차트·MA는 수집 데이터 그대로)
    var price = live ? live.price : ix.close;
    var chgPct = live ? live.change_pct : ix.change_pct;
    var chgVal = live ? live.change : ix.change;
    var dir = cls(chgPct);
    var sig = ix.signal || {};
    var sigLabel = sig.label || '—';
    var dot = sigLabel.indexOf('·');
    var sigShort = dot > 0 ? sigLabel.slice(0, dot) : sigLabel;   // 카드가 좁아도 배지가 넘치지 않게
    var tip = ix.name + ' ' + (ix.symbol || '') +
      ' · ' + fmt(price, 2) + ' · ' + arrow(chgPct) + ' ' + fmt(Math.abs(chgVal || 0), 2) +
      ' (' + pct(chgPct) + ')' +
      ' · ' + sigLabel +
      (ix.trend ? ' · ' + ix.trend : '') +
      (ix.currency ? ' · ' + ix.currency : '') +
      (live ? ' · KIS 실시간' : '');
    return '<article class="idx-card clickable" data-target="index:' + ix.key + '" tabindex="0" role="button" title="' + tip + '">' +
      '<div class="idx-top"><span class="idx-name">' + ix.name + '</span>' +
      '<span class="badge sig-' + (sig.grade || 3) + '">' + sigShort + '</span></div>' +
      '<div class="idx-price"><b>' + fmt(price, 2) + '</b>' +
      '<span class="chg ' + dir + '">' + arrow(chgPct) + ' ' + fmt(Math.abs(chgPct || 0), 2) + '%</span>' +
      rtTag('index:' + ix.key) + '</div>' +
      '<div class="idx-spark">' + sparkline(ix.spark, dir === 'up' ? cssVar('--up') : cssVar('--down'), 22) + '</div>' +
      '<div class="idx-meta">' +
      '<span>MA20<em class="' + cls(pos.ma20) + '"> ' + pct(pos.ma20, 1) + '</em></span>' +
      '<span>MA200<em class="' + cls(pos.ma200) + '"> ' + pct(pos.ma200, 1) + '</em></span>' +
      '<span>RSI<b> ' + fmt(ix.rsi14, 1) + '</b></span>' +
      '</div>' +
      '</article>';
  }

  /* ---------------------------------------------------------------- 오늘의 시황 스트립 */
  function stripIndexCard(ix) {
    var live = rtVal('index:' + ix.key);
    var price = live ? live.price : ix.close;
    var chgPct = live ? live.change_pct : ix.change_pct;
    return '<div class="strip-item clickable" data-target="index:' + ix.key + '" tabindex="0" role="button">' +
      '<span class="strip-label">' + ix.name + (live ? ' <em class="rt-mini">실시간</em>' : '') + '</span>' +
      '<b class="' + cls(chgPct) + '">' + fmt(price, 2) + '</b>' +
      '<small class="' + cls(chgPct) + '">' + arrow(chgPct) + ' ' + pct(chgPct) + '</small></div>';
  }

  function stripFxCard(x, label) {
    var unit = x.unit ? '<span class="unit">' + x.unit + '</span>' : '';
    return '<div class="strip-item"><span class="strip-label">' + (label || x.name) +
      ' <em>' + (x.pair || '') + '</em></span>' +
      '<b>' + fmt(x.value, x.digits === undefined ? 2 : x.digits) + unit + '</b>' +
      '<small class="' + cls(x.change_pct) + '">' + arrow(x.change_pct) + ' ' + pct(x.change_pct) + '</small></div>';
  }

  function renderMarketStrip() {
    var d = STATE.data || {};
    var box = $('#marketStrip');
    if (!box) return;
    var indices = d.indices || [];
    var byKey = {};
    indices.forEach(function (ix) { byKey[ix.key] = ix; });
    // 첫 화면에는 핵심 6개만 (코스피·코스닥·S&P500·나스닥·원/달러·미 10년물)
    var core = ['KOSPI', 'KOSDAQ', 'SP500', 'NASDAQ']
      .map(function (k) { return byKey[k]; }).filter(Boolean);

    var fx = (d.fx || {}).items || [];
    var fxByKey = {};
    fx.forEach(function (x) { fxByKey[x.key] = x; });

    var bonds = ((d.bonds || {}).items) || [];
    var us10 = null;
    for (var i = 0; i < bonds.length; i++) if (bonds[i].key === 'US10Y') us10 = bonds[i];

    var vix = null;
    ((d.liquidity || {}).indicators || []).forEach(function (x) { if (x.key === 'VIX') vix = x; });

    var html = '<div class="strip-title"><b>오늘의 시황</b><span class="hint" id="stripAsOf">' +
      '기준 ' + asOfStamp(d.meta) + ' · 핵심 6개</span></div>' +
      '<div class="strip-row strip-core">';
    html += core.map(stripIndexCard).join('');
    if (fxByKey.USDKRW) html += stripFxCard(fxByKey.USDKRW, '원/달러');
    if (us10) {
      html += '<div class="strip-item"><span class="strip-label">미 국채 10년 <em>US10Y</em></span><b>' +
        fmt(us10.value, 3) + '<span class="unit">%</span></b><small class="' + cls(us10.bp) + '">' +
        (us10.bp === null || us10.bp === undefined ? '—' : (us10.bp > 0 ? '+' : '') + fmt(us10.bp, 1) + 'bp') + '</small></div>';
    }
    html += '</div>';

    // 나머지 환율·변동성은 접어 둔다 (첫 화면이 답답하지 않게)
    var extra = fx.filter(function (x) { return x.key !== 'USDKRW'; })
      .map(function (x) { return stripFxCard(x); }).join('');
    if (vix) {
      extra += '<div class="strip-item"><span class="strip-label">VIX(변동성) <em>^VIX</em></span><b>' +
        fmt(vix.value, 2) + '</b><small class="' + cls(vix.change_pct) + '">' +
        arrow(vix.change_pct) + ' ' + pct(vix.change_pct) + '</small></div>';
    }
    if (extra) {
      var n = fx.filter(function (x) { return x.key !== 'USDKRW'; }).length + (vix ? 1 : 0);
      html += '<details class="strip-more"><summary>기타 환율·변동성 보기' +
        '<span class="hint">' + n + '개 · 달러/엔 · 유로/달러 · 위안 · 파운드 · VIX</span></summary>' +
        '<div class="strip-row">' + extra + '</div></details>';
    }
    html += '<div class="hint strip-note">' +
      ((STATE.rt && STATE.rt.on && (rtVal('index:KOSPI') || rtVal('index:KOSDAQ')))
        ? '코스피·코스닥은 KIS 실시간(20초) · 나머지는 원천의 마지막 확정값'
        : '원천의 마지막 확정값 기준 · 실시간 아님') + '</div>';
    box.innerHTML = html;
    bindTargetCards(box);
  }

  /* ---- 지수·시황 탭: 오늘의 주요 지수·시황 요약 의견 ---- */
  function marketOpinionHtml(d) {
    var idx = (d || {}).indices || [];
    if (!idx.length) return '';
    var byKey = {};
    idx.forEach(function (x) { byKey[x.key] = x; });
    var pick = function (keys) { return keys.map(function (k) { return byKey[k]; }).filter(Boolean); };
    var dom = pick(['KOSPI', 'KOSDAQ']);
    var us = pick(['SP500', 'NDX', 'SOX', 'NASDAQ']);
    var world = pick(['STOXX50E', 'N225', 'SSEC', 'HSI', 'NSEI']);
    var avg = function (arr) {
      var v = arr.filter(function (x) { return typeof x.change_pct === 'number'; });
      if (!v.length) return null;
      return v.reduce(function (a, x) { return a + x.change_pct; }, 0) / v.length;
    };
    var domAvg = avg(dom), usAvg = avg(us), worldAvg = avg(world);

    var fx = null;
    ((d.fx || {}).items || []).forEach(function (x) { if (x.key === 'USDKRW') fx = x; });
    var vix = null;
    (((d || {}).liquidity || {}).indicators || []).forEach(function (x) { if (x.key === 'VIX') vix = x; });

    var upCount = idx.filter(function (x) { return (x.change_pct || 0) > 0; }).length;
    var downCount = idx.filter(function (x) { return (x.change_pct || 0) < 0; }).length;

    var sc = 0;
    if (domAvg !== null) sc += domAvg * 0.8;
    if (usAvg !== null) sc += usAvg * 0.8;
    if (worldAvg !== null) sc += worldAvg * 0.5;
    if (fx && typeof fx.change_pct === 'number') sc += fx.change_pct < 0 ? 0.3 : -0.3;
    var vixLevel = vix ? vix.value : null;
    if (vixLevel !== null) sc += vixLevel <= 15 ? 0.6 : (vixLevel <= 20 ? 0.2 : (vixLevel <= 25 ? -0.2 : -0.7));

    var kind = sc >= 1 ? 'buy' : (sc <= -1 ? 'sell' : 'neutral');
    var verdict = kind === 'buy' ? '강세·매수 우호' : (kind === 'sell' ? '약세·경계' : '중립·혼조');
    var nm = function (x) { return x.name + ' ' + pct(x.change_pct, 2); };

    // ① 국내
    var sent1 = dom.length
      ? (domAvg > 0.2 ? '코스피·코스닥이 ' + (dom.length > 1 ? '모두 ' : '') + '올랐어요.'
        : domAvg < -0.2 ? '코스피·코스닥이 함께 내렸어요.'
          : '코스피·코스닥은 거의 제자리였어요.')
      : '';

    // ② 해외: 동반 상승 / 엇갈림
    var sent2 = '';
    if (us.length) {
      var same = (domAvg === null || usAvg === null) ? true : ((domAvg > 0 && usAvg > 0) || (domAvg < 0 && usAvg < 0));
      sent2 = same
        ? '미국 증시도 ' + (usAvg > 0 ? '같이 올라 ' : '같이 내려 ') + '방향이 같아요.'
        : '미국 증시는 ' + (usAvg > 0 ? '올랐는데 ' : '내렸는데 ') + '우리 시장과 방향이 엇갈렸어요 — 우리 시장만의 재료가 있는지 살펴보세요.';
    }

    // ③ 환율·변동성
    var sent3 = '';
    if (fx) {
      sent3 = '원/달러는 ' + fmt(fx.value, 2) + '원으로 ' + (fx.change_pct < 0
        ? '원화가 강해졌어요(외국인 돈이 들어오기 좋은 쪽).'
        : '원화가 약해졌어요(외국인 돈이 빠져나가기 쉬운 쪽).');
    }
    if (vixLevel !== null) {
      sent3 += ' VIX(공포지수)는 ' + fmt(vixLevel, 2) + '로 ' + (vixLevel >= 25 ? '많이 긴장한 상태예요.'
        : (vixLevel >= 20 ? '조금 긴장한 상태예요.' : '차분한 상태예요.'));
    }

    var fxTip = (vixLevel !== null && vixLevel >= 25)
      ? '변동성이 큰 구간이에요 — 하루 등락이 커질 수 있으니 손절선을 미리 정해 두세요.'
      : (fx && fx.change_pct > 0.3)
        ? '원화가 약해지는 중이에요 — 외국인 돈이 빠지면 지수가 흔들릴 수 있으니 추격 매수는 조심하세요.'
        : '환율과 변동성 모두 부담이 크지 않아요 — 위험자산을 보기 좋은 환경이에요.';

    var tip = kind === 'buy'
      ? '오늘은 ' + hl('위험을 감수하는 쪽', 'bull') + '에 힘이 실려요. 다만 추격 매수보다 눌릴 때 나눠 담는 편이 안전해요.'
      : kind === 'sell'
        ? '지수가 약하고 불안한 날이에요. 무리하게 사기보다 ' + hl('현금을 지키고', 'bear') +
          ', 갖고 있는 종목의 손절선을 다시 확인하세요.'
        : hl('방향이 엇갈리는 날', 'warn') + '이에요. 성급한 추격 매수보다 보유 종목을 점검하고, 다음 방향이 확인될 때 움직이세요.';

    return '<div class="card supply-opinion market-opinion ' + kind + '">' +
      '<div class="so-head">' +
      '<div><div class="vh-kicker">오늘의 주요 지수·시황 요약 <span>기준 ' +
      asOfStamp((d || {}).meta) + '</span></div>' +
      '<div class="so-verdict">' + verdict + '</div></div>' +
      // 같은 말을 배지로 한 번 더 쓰지 않는다 — 판정은 제목·색으로 이미 분명하다.
      '<span class="liq-kind ' + kind + '">' + (kind === 'buy' ? '우호' : (kind === 'sell' ? '경계' : '중립')) + '</span>' +
      '</div>' +
      '<p class="so-summary">' + [sent1, sent2, sent3].filter(Boolean).join(' ') + ' ' + tip + '</p>' +
      '<ul class="so-checks">' +
      '<li><b>① 국내</b><span>' + (dom.length ? dom.map(function (x) {
        return x.name + ' ' + fmt(x.close, 2) + ' (' + pct(x.change_pct, 2) + ')';
      }).join(' · ') : '—') + ' — 전체 ' + idx.length + '개 지수 중 ' + upCount + '개가 올랐어요.</span></li>' +
      '<li><b>② 해외</b><span>' + (us.length ? us.map(nm).join(' · ') : '') +
      (world.length ? '<br>' + world.map(nm).join(' · ') : '') + '</span></li>' +
      '<li><b>③ 환율·변동성</b><span>' +
      (fx ? '원/달러 ' + fmt(fx.value, 2) + '원 (' + pct(fx.change_pct, 2) + ')' : '') +
      (vixLevel !== null ? ' · VIX ' + fmt(vixLevel, 2) + ' (' + pct(vix.change_pct, 2) + ')' : '') +
      '<br>' + fxTip + '</span></li>' +
      '</ul>' +
      '</div>';
  }

  /* ---------------------------------------------------------------- 📰 오늘의 주요 뉴스
     시장 전체 뉴스는 수집 데이터(market_news)만으로 그린다. 원문을 확인해 정리한 큐레이션 카드가
     본문이고, 공개 RSS 에서 기계적으로 모은 헤드라인은 접힌 목록으로만 덧붙인다(내용 미검토). */
  function mnUrl(u) {
    u = String(u || '').trim();
    return /^https?:\/\//i.test(u) ? u : '';
  }

  function mnSourcesHtml(it) {
    var out = [];
    ((it && it.sources) || []).forEach(function (s) {
      var name = escHtml((s && s.name) || '출처');
      var u = mnUrl(s && s.url);
      out.push(u ? '<a href="' + escHtml(u) + '" target="_blank" rel="noopener">' + name +
        ' <span aria-hidden="true">↗</span></a>' : name);
    });
    if (!out.length && it && it.source) out.push(escHtml(it.source));
    var tail = it && it.time ? ' <span class="mn-dot">·</span> ' + escHtml(it.time) : '';
    return out.length ? out.join(' <span class="mn-dot">·</span> ') + tail : '';
  }

  function mnItemHtml(it) {
    it = it || {};
    var first = ((it.sources || [])[0] || {}).url;
    var url = mnUrl(it.url || first);
    var head = escHtml(it.headline || it.title || '');
    var points = (it.points || []).filter(Boolean).map(function (p) {
      return '<li>' + escHtml(p) + '</li>';
    }).join('');
    var src = mnSourcesHtml(it);
    return '<li class="mn-item">' +
      (url ? '<a class="mn-hl" href="' + escHtml(url) + '" target="_blank" rel="noopener">' + head + '</a>'
           : '<span class="mn-hl">' + head + '</span>') +
      (it.summary ? '<p class="mn-sum">' + escHtml(it.summary) + '</p>' : '') +
      (points ? '<ul class="mn-points">' + points + '</ul>' : '') +
      (src ? '<div class="mn-src">출처 ' + src + '</div>' : '') +
      '</li>';
  }

  function mnCatHtml(c) {
    var items = (c && c.items) || [];
    return '<section class="mn-cat">' +
      '<h3 class="mn-cat-h"><span class="mn-ico" aria-hidden="true">' + escHtml(c.icon || '📌') + '</span>' +
      escHtml(c.label || '뉴스') + '<span class="mn-cnt">' + items.length + '건</span></h3>' +
      '<ul class="mn-items">' + items.map(mnItemHtml).join('') + '</ul></section>';
  }

  function mnAutoHtml(auto) {
    var items = (auto && auto.items) || [];
    if (!items.length) return '';
    return '<details class="mn-auto"><summary>자동 수집 헤드라인 ' + items.length + '건' +
      '<span class="hint">' + escHtml(auto.source || '공개 RSS') + ' · 제목·링크만, 내용 미검토</span></summary>' +
      '<ul class="mn-auto-list">' + items.map(function (x) {
        var u = mnUrl(x && x.url);
        return '<li>' + (u ? '<a href="' + escHtml(u) + '" target="_blank" rel="noopener">' +
          escHtml(x.title || '') + '</a>' : escHtml((x && x.title) || '')) +
          '<span class="mn-auto-meta">' + escHtml((x && x.source) || '') +
          (x && x.time ? ' · ' + escHtml(x.time) : '') + '</span></li>';
      }).join('') + '</ul>' +
      (auto.note ? '<div class="hint mn-auto-note">' + escHtml(auto.note) + '</div>' : '') +
      '</details>';
  }

  function marketNewsHtml(d) {
    var mn = (d || {}).market_news;
    if (!mn) return '';
    var cats = (mn.categories || []).filter(function (c) { return c && (c.items || []).length; });
    if (!cats.length) return '';
    var total = 0;
    cats.forEach(function (c) { total += c.items.length; });
    var asof = String(mn.asof || '');
    var label = String(mn.asof_label || asof.replace(/-/g, '.'));
    var age = asof ? -ddayOf(asof, todayKstStr()) : null;      // 기준일이 오늘보다 며칠 전인지
    var stale = (age !== null && age > 0)
      ? '<span class="mn-stale" title="기준일 이후 새 뉴스로 갱신되지 않았습니다">' +
        (age >= 2 ? age + '일 지남' : '오늘 기준 아님') + '</span>' : '';
    var sub = escHtml(mn.subtitle || '');
    return '<div class="card mn-card">' +
      '<div class="mn-head"><div class="mn-title">📰 ' + escHtml(mn.title || '오늘의 주요 뉴스') +
        '<span class="mn-asof">' + escHtml(label) + ' 기준</span>' + stale + '</div>' +
        '<div class="mn-sub">' + (sub ? sub + ' · ' : '') + total +
        '건 · 제목을 누르면 원문이 새 창에서 열립니다</div></div>' +
      '<div class="mn-cats">' + cats.map(mnCatHtml).join('') + '</div>' +
      mnAutoHtml(mn.auto) +
      (mn.note ? '<div class="hint mn-note">' + escHtml(mn.note) + '</div>' : '') +
      '</div>';
  }

  /* ---------------------------------------------------------------- 증시 캘린더 */
  /* 주요 증시 빅 이벤트 — 수집 데이터(market_events)의 공식 일정만 표시한다. */
  function todayKstStr() {
    var now = new Date();
    var t = new Date(now.getTime() + (now.getTimezoneOffset() + 540) * 60000);
    return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0');
  }

  function ddayOf(dateStr, todayStr) {
    var a = new Date(dateStr + 'T00:00:00Z'), b = new Date(todayStr + 'T00:00:00Z');
    if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
    return Math.round((a - b) / 86400000);
  }

  function ddayChipHtml(n) {
    if (n === null || n === undefined) return '';
    var label = n === 0 ? 'D-DAY' : (n > 0 ? 'D-' + n : '지남');
    var kind = n === 0 ? 'today' : (n > 0 && n <= 3 ? 'soon' : (n > 0 ? 'up' : 'past'));
    return '<span class="dday ' + kind + '">' + label + '</span>';
  }

  var C10_EVENT_ICON = { FOMC: '🏛️', CPI: '📈', 고용: '👷', 금통위: '🇰🇷', 만기: '🎯' };
  var C10_EVENT_NATION = { US: '🇺🇸 미국', KR: '🇰🇷 한국' };

  function calendarCardHtml() {
    var d = STATE.data || {};
    var ev = d.market_events;
    if (!ev || !(ev.items || []).length) return '';
    var today = todayKstStr();
    var items = ev.items.slice().sort(function (a, b) {
      return String(a.date).localeCompare(String(b.date));
    }).map(function (e) {
      var n = ddayOf(e.date, today);
      var dt = new Date(e.date + 'T00:00:00Z');
      var wd = isNaN(dt.getTime()) ? '' : '일월화수목금토'.charAt(dt.getUTCDay());
      return { e: e, n: n, dateLabel: e.date.replace(/-/g, '.') + (wd ? ' (' + wd + ')' : '') };
    });
    var upcoming = items.filter(function (x) { return x.n !== null && x.n >= 0; });
    var past = items.filter(function (x) { return x.n !== null && x.n < 0; }).reverse();
    var next = upcoming.slice(0, 3);           // 첫 화면이 길어지지 않게 다가오는 3건만 펼친다
    var more = upcoming.slice(3);

    function row(x) {
      var e = x.e;
      var soon = x.n !== null && x.n <= 3;
      return '<li class="cal-row' + (soon ? ' soon' : '') + '">' +
        ddayChipHtml(x.n) +
        '<span class="cal-date">' + x.dateLabel + (e.time_kst ? ' ' + e.time_kst + ' KST' : '') + '</span>' +
        '<span class="cal-name">' + (C10_EVENT_ICON[e.kind] || '📌') + ' ' + e.title +
        ' <em class="cal-nation">' + (C10_EVENT_NATION[e.country] || e.country || '') + '</em></span>' +
        '<span class="cal-impact">' + (e.impact || '') + '</span>' +
        '</li>';
    }

    var foldMore = more.length
      ? '<details class="cal-fold"><summary>그 뒤 일정 ' + more.length + '건 더 보기</summary><ul>' +
        more.map(row).join('') + '</ul></details>' : '';
    var foldPast = past.length
      ? '<details class="cal-fold"><summary>지난 일정 ' + past.length + '건</summary><ul>' +
        past.map(row).join('') + '</ul></details>' : '';
    var nextOne = next[0];

    return '<div class="card cal-card">' +
      '<div class="block-title">📅 주요 증시 빅 이벤트 캘린더 <span class="hint" style="font-weight:400">' +
      'FOMC·CPI·고용보고서·금통위 등 공식 일정 · 시각은 한국 시간(KST)</span></div>' +
      (nextOne
        ? '<div class="cal-next">다음 일정 <b>' + nextOne.e.title + '</b> — ' + nextOne.dateLabel +
          (nextOne.e.time_kst ? ' ' + nextOne.e.time_kst + ' KST' : '') + '</div>'
        : '<div class="cal-next">예정된 일정이 없습니다.</div>') +
      '<ul class="cal-list">' + next.map(row).join('') + '</ul>' +
      foldMore + foldPast +
      foldNote('일정 출처', (ev.note || '') + '<br>지난 일정은 접어서 보관하고, 접속일 기준으로 다가오는 순서대로 D-day 를 표시합니다.') +
      '</div>';
  }

  /* ---- 지수 탭: 주요 지수 투자의견 요약 (지역 필터 칩 위) ----
     지수 카드가 보여 주는 MA20·MA200·RSI·기술적 신호를 그룹별로 묶어
     "지금 지수를 어떻게 대할지" 한 장으로 정리한다. 오늘 등락률(위쪽 시황 카드)과는
     성격이 달라 제목에도 근거를 적어 둔다. */
  function indexOpinionHtml(d) {
    var idx = (d || {}).indices || [];
    if (!idx.length) return '';
    var num = function (v) { return (typeof v === 'number' && isFinite(v)) ? v : null; };
    var ma200 = function (x) { return num((x.ma_position_pct || {}).ma200); };
    var ma20 = function (x) { return num((x.ma_position_pct || {}).ma20); };
    var sigNorm = function (x) {
      /* 신호 등급(5 적극 매수 ~ 1 매도 주의)을 -1~+1 로 옮긴다. 중립(3)이 0. */
      var g = (x.signal || {}).grade;
      if (num(g) === null) {
        var sc = num((x.signal || {}).score);
        return sc === null ? 0 : Math.max(-1, Math.min(1, sc / 6));
      }
      return g >= 5 ? 1 : (g === 4 ? 0.6 : (g === 3 ? 0 : (g === 2 ? -0.6 : -1)));
    };
    var stats = function (list) {
      var n = list.length || 1;
      var sigAvg = list.reduce(function (a, x) { return a + sigNorm(x); }, 0) / n;
      var above = list.filter(function (x) { var v = ma200(x); return v !== null && v > 0; }).length;
      var rs = list.filter(function (x) { return num(x.rsi14) !== null; });
      var rsi = rs.length ? rs.reduce(function (a, x) { return a + x.rsi14; }, 0) / rs.length : null;
      var up = list.filter(function (x) { return num(x.change_pct) !== null && x.change_pct > 0; }).length;
      var buy = list.filter(function (x) { return ((x.signal || {}).grade || 3) >= 4; }).length;
      var sell = list.filter(function (x) { var g = (x.signal || {}).grade; return g === 1 || g === 2; }).length;
      var score = 0.5 * sigAvg + 0.3 * ((above / n) * 2 - 1) +
        0.2 * (rsi === null ? 0 : Math.max(-1, Math.min(1, (rsi - 50) / 20)));
      return { n: list.length, sigAvg: sigAvg, above: above, rsi: rsi, up: up,
               buy: buy, sell: sell, score: score };
    };
    var level = function (score) {
      if (score >= 0.5) return { kind: 'buy', short: '강세', text: '강세 · 비중 확대', act: '눌리면 분할 매수' };
      if (score >= 0.18) return { kind: 'buy', short: '매수 우위', text: '매수 우위 · 분할 매수', act: '눌릴 때 나눠 담기' };
      if (score > -0.18) return { kind: 'neutral', short: '중립', text: '중립 · 분할 접근', act: '방향 확인 뒤 소량 분할' };
      if (score > -0.5) return { kind: 'sell', short: '약세 우위', text: '약세 우위 · 비중 축소', act: '비중 줄이고 반등은 차익 실현' };
      return { kind: 'sell', short: '위험', text: '위험 · 현금 확보', act: '신규 매수 멈추고 손절선 점검' };
    };
    var TIPS = {
      buy: '장기 추세(MA200)가 살아 있어 눌림은 기회입니다. 다만 RSI가 70을 넘는 과열 구간이면 한 번에 담지 말고 나눠 담으세요.',
      neutral: '방향이 아직 정해지지 않았습니다. 지수는 소량씩 분할하고, 종목은 실적·수급이 받쳐 주는 것만 고르세요.',
      sell: '지수가 장기 추세선(MA200) 아래에 머물러 반등이 제한적입니다. 비중을 줄이고 현금 비중을 높이며 손절선을 다시 정하세요.'
    };

    var all = stats(idx);
    var lv = level(all.score);
    var groups = [
      { label: '🇰🇷 국내', markets: ['KR'], names: ['KOSPI', 'KOSDAQ'], fallback: '코스피·코스닥' },
      { label: '🇺🇸 미국', markets: ['US'], names: ['NASDAQ', 'SP500', 'NDX', 'SOX'], fallback: '미국 4개 지수' },
      { label: '🌏 아시아·유럽', markets: ['JP', 'CN', 'HK', 'EU', 'IN'], names: ['N225', 'SSEC', 'HSI', 'STOXX50E', 'NIFTY'], fallback: '아시아·유럽 5개 지수' }
    ];
    var byKey = {};
    idx.forEach(function (x) { byKey[x.key] = x; });

    var rows = groups.map(function (g) {
      var list = idx.filter(function (x) { return g.markets.indexOf(x.market) >= 0; });
      if (!list.length) return '';
      var st = stats(list);
      var gl = level(st.score);
      var where = st.above === st.n ? '전부 MA200 위'
        : (st.above === 0 ? '전부 MA200 아래' : 'MA200 위 ' + st.above + '/' + st.n);
      var rsiTxt = st.rsi === null ? '' : ' · RSI ' + fmt(st.rsi, 1);
      var main = g.names.filter(function (k) { return byKey[k]; }).slice(0, 3)
        .map(function (k) { return byKey[k].name; }).join('·') || g.fallback;
      return '<li class="io-region">' +
        '<b class="io-rlabel">' + g.label + '</b>' +
        triPill(gl.kind, gl.short, 'sm') +
        '<span class="io-line">' + main + ' ' + where + rsiTxt +
        (st.sell ? ' · 매도 신호 ' + st.sell + '개' : '') +
        ' → ' + hl(gl.act, gl.kind === 'buy' ? 'bull' : (gl.kind === 'sell' ? 'bear' : 'key')) +
        '</span>' +
        '</li>';
    }).join('');

    /* 지금 할 일 한 줄 — 결론 문장에서 방향(앞)과 행동(뒤)을 같은 색으로 강조한다. */
    var tip2 = lv.kind === 'buy'
      ? hlPhrase(hlPhrase(TIPS.buy, '장기 추세(MA200)가 살아 있어', 'bull'), '나눠 담으세요', 'bull')
      : lv.kind === 'sell'
        ? hlPhrase(hlPhrase(TIPS.sell, '장기 추세선(MA200) 아래', 'bear'), '현금 비중을 높이며', 'bear')
        : hlPhrase(TIPS.neutral, '방향이 아직 정해지지 않았습니다', 'key');
    return '<div class="card io-box ' + lv.kind + '">' +
      '<div class="io-head">' +
      '<div><div class="vh-kicker">📊 주요 지수 투자의견 요약' +
      '<span>MA200·RSI·기술적 신호 기준 · 오늘 등락과 별개 · 기준 ' + asOfStamp((d || {}).meta) + '</span></div>' +
      '<div class="io-verdict">' + lv.text + '</div></div>' +
      triPill(lv.kind, lv.short, 'lg') +
      '</div>' +
      '<div class="io-chips">' +
      '<span class="io-chip">오늘 <b>' + all.up + '</b>/' + all.n + ' 상승</span>' +
      '<span class="io-chip">MA200 위 <b>' + all.above + '</b> · 아래 <b>' + (all.n - all.above) + '</b></span>' +
      '<span class="io-chip">매수 신호 <b>' + all.buy + '</b></span>' +
      '<span class="io-chip">매도 신호 <b>' + all.sell + '</b></span>' +
      (all.rsi === null ? '' : '<span class="io-chip">평균 RSI <b>' + fmt(all.rsi, 1) + '</b></span>') +
      '</div>' +
      '<p class="io-tip">' + tip2 + '</p>' +
      '<ul class="io-regions">' + rows + '</ul>' +
      foldNote('계산 기준', '지수 판정은 <b>이동평균선(MA200·MA20)·RSI·기술적 신호 점수</b>를 함께 본 값입니다. ' +
        '등락률(오늘 하루)만으로 판단하지 않으므로 위쪽 <b>오늘의 시황</b>과 방향이 다를 수 있습니다. ' +
        '기준일·수집 시각이 지수마다 다를 수 있고, 투자 판단의 책임은 본인에게 있습니다.') +
      '</div>';
  }

  function renderIndices() {
    var d = STATE.data, list = d.indices || [];
    renderMarketStrip();
    var mo = $('#marketOpinion');
    if (mo) mo.innerHTML = marketOpinionHtml(d);
    var mg = $('#macroRegime');
    if (mg) mg.innerHTML = macroCardHtml();
    var io = $('#indexOpinion');
    if (io) io.innerHTML = indexOpinionHtml(d);
    var nw = $('#marketNews');
    if (nw) nw.innerHTML = marketNewsHtml(d);
    var cal = $('#marketCalendar');
    if (cal) cal.innerHTML = calendarCardHtml();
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

    // 정해진 순서(국내 → 미국 → 아시아·유럽)로 한 번에 정렬한 뒤, 세 그룹으로 나눠
    // 각 그룹 안에서만 가로 카드 그리드를 만든다. 지역별로 쌓이던 7개 블록이 3줄로 줄어든다.
    var sorted = list.map(function (ix, i) { return { ix: ix, i: i }; })
      .sort(function (a, b) {
        var ra = indexRank(a.ix), rb = indexRank(b.ix);
        return ra === rb ? a.i - b.i : ra - rb;
      })
      .map(function (o) { return o.ix; });
    var groups = INDEX_GROUPS.slice();
    var known = {};
    INDEX_GROUPS.forEach(function (g) { g.markets.forEach(function (m) { known[m] = 1; }); });
    var extra = [];
    sorted.forEach(function (ix) { if (!known[ix.market] && extra.indexOf(ix.market) < 0) extra.push(ix.market); });
    if (extra.length) groups.push({ label: '기타', markets: extra });

    var html = groups.map(function (g) {
      if (STATE.region !== 'ALL' && g.markets.indexOf(STATE.region) < 0) return '';
      var items = sorted.filter(function (ix) { return g.markets.indexOf(ix.market) >= 0; });
      if (!items.length) return '';
      return '<div class="idx-group"><div class="idx-group-head"><b>' + g.label + '</b>' +
        '<span>' + items.length + '개</span></div>' +
        '<div class="idx-grid">' + items.map(indexCard).join('') + '</div></div>';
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

  /* ---------------------------------------------------------------- 🌐 매크로 국면
     유동성·국채금리·유가·미국 실업률·원/달러·D램 6대 외부 변수를 하나의 0~100점으로 묶은
     '매크로 국면 점수'(market_data.json.macro_regime)를 지수·시황 탭에 보여 주고,
     종목 발굴의 투자 우선순위·모의투자 진입 기준에 반영한다. */
  function macroBlock() {
    var m = (STATE.data || {}).macro_regime;
    return (m && m.components && m.components.length) ? m : null;
  }
  function macroEnabled() { return STATE.macroOn !== false; }
  function macroComp(key) {
    var m = macroBlock();
    if (!m) return null;
    var hit = null;
    (m.components || []).forEach(function (c) { if (c.key === key) hit = c; });
    return hit;
  }
  function macroLabel() {
    var m = macroBlock();
    return m ? m.regime_label : '';
  }

  function macroGaugeHtml(score) {
    var s = (typeof score === 'number' && isFinite(score)) ? score : null;
    if (s === null) return '';
    var p = Math.max(0, Math.min(100, s));
    return '<div class="mg-gauge" role="img" aria-label="매크로 국면 점수 ' + fmt(s, 0) + '점">' +
      '<span class="mg-fill" style="width:' + fmt(p, 1) + '%"></span>' +
      '<i class="mg-tick at42" title="42점 이하 = 방어"></i>' +
      '<i class="mg-tick at62" title="62점 이상 = 공격"></i></div>' +
      '<div class="mg-scale"><span>방어 0~41</span><span>중립 42~61</span><span>공격 62~100</span></div>';
  }

  function macroCardHtml() {
    var m = macroBlock();
    if (!m) return '';
    var tone = m.tone || 'neutral';
    var comps = m.components || [];
    var score = (typeof m.score === 'number') ? m.score : null;
    var tiles = comps.map(function (c) {
      var sc = (typeof c.score === 'number') ? c.score : null;
      var contrib = (typeof c.contribution === 'number') ? c.contribution : null;
      return '<div class="mg-tile ' + (c.tone || 'neutral') + '">' +
        '<div class="mg-tile-top"><span class="mg-name">' + (c.emoji || '') + ' ' + c.name +
        '<em>' + (c.weight || 0) + '%</em></span>' +
        '<b class="mg-score">' + (sc === null ? '—' : fmt(sc, 0)) + '<i>점</i></b></div>' +
        '<div class="mg-state">' + (c.state || '—') +
        (contrib === null ? '' : '<span class="mg-contrib ' + cls(contrib) + '">' +
          (contrib > 0 ? '+' : '') + fmt(contrib, 1) + '</span>') + '</div>' +
        '<div class="mg-detail">' + (c.value || '—') + '</div>' +
        '</div>';
    }).join('');
    var advice = (m.advice || []).slice(0, 2).map(function (t) { return '<li>' + t + '</li>'; }).join('');
    var news = m.dram_news;
    var newsHtml = news
      ? '<p class="mg-news">📄 D램 업황 근거: ' +
        '<a href="' + news.url + '" target="_blank" rel="noopener">' + escHtml(news.title) + '</a>' +
        (news.date ? ' <span>(' + news.date + ' · ' + (news.source || 'TrendForce') + ')</span>' : '') + '</p>'
      : '';
    var comps2 = comps.map(function (c) {
      var bits = (c.basis || []).join(' · ');
      return '<li><b>' + c.name + '</b> ' + fmt(c.score, 0) + '점 · 비중 ' + c.weight + '% — ' +
        bits + (c.asof ? ' <em>(기준 ' + c.asof + ')</em>' : '') + '</li>';
    }).join('');
    return '<div class="card macro-card ' + tone + '">' +
      '<div class="mg-head">' +
      '<div><div class="vh-kicker">🌐 매크로 국면 점수 <span>6대 외부 변수 가중합 · ' +
        asOfStamp((STATE.data || {}).meta) + '</span></div>' +
      '<div class="mg-verdict">' + (m.regime_label || '') +
        (score === null ? '' : ' <b>' + fmt(score, 0) + '<i>점</i></b>') + '</div></div>' +
      triPill(tone, m.regime === 'offense' ? '공격' : (m.regime === 'defense' ? '방어' : '중립'), 'lg') +
      '</div>' +
      macroGaugeHtml(score) +
      (m.summary ? '<p class="mg-summary">' + m.summary + '</p>' : '') +
      fedLineHtml(m.fed) +
      '<div class="mg-grid">' + tiles + '</div>' +
      (advice ? '<ul class="mg-advice">' + advice + '</ul>' : '') +
      newsHtml +
      foldNote('계산 기준·출처',
        '<ul class="mg-basis">' + comps2 + '</ul>' +
        '<p>' + escHtml(m.note || '') + '</p>' +
        '<p class="hint">' + (m.limits || []).map(function (t) { return escHtml(t); }).join(' ') + '</p>') +
      '</div>';
  }

  /* 외부 매크로 변수를 종목의 투자 우선순위에 반영한다(±4점 상한).
     · 방어 국면: 인버스·방어 업종·저PER·고배당 가점, 성장·고베타 감점
     · 공격 국면: 반도체·수출·모멘텀 가점, 방어주는 소폭 감점
     · 중립 국면: D램·유동성 점수에 따라 성장주만 ±1점 */
  var MACRO_DEF_SECTOR = /통신|유틸|전기가스|전력|필수소비|식품|음료|생활용품|제약|보험|은행|금융|리츠/;
  var MACRO_GROWTH_SECTOR = /반도체|전자|디스플레이|2차전지|배터리|바이오|게임|엔터|소프트웨어|인터넷|로봇|자동차|조선|기계/;

  function macroAdjOf(s) {
    var m = macroBlock();
    if (!m || !macroEnabled() || s === undefined || s === null) return { adj: 0, why: '' };
    var sector = String(s.sector || '');
    var label = String(s.name || '') + ' ' + String(s.sector || '') + ' ' + String(s.asset_type || '');
    var isInverse = /인버스/.test(label);
    var isDefensive = MACRO_DEF_SECTOR.test(sector);
    var isGrowth = MACRO_GROWTH_SECTOR.test(sector);
    var per = numOrNull(s.per), dy = numOrNull(s.div_yield);
    var adj = 0, why = [];
    if (m.regime === 'defense') {
      if (isInverse) { adj += 3; why.push('방어 국면 인버스'); }
      else if (isDefensive) { adj += 2; why.push('방어 업종'); }
      if (!isInverse && per !== null && per > 0 && per <= 10) { adj += 1; why.push('저PER'); }
      if (!isInverse && dy !== null && dy >= 3) { adj += 1; why.push('고배당'); }
      if (!isInverse && isGrowth && !isDefensive) { adj -= 3; why.push('성장·고베타 경계'); }
      else if (!isInverse && !isDefensive && numOrNull(s.pbr) !== null && s.pbr >= 4) { adj -= 1; why.push('고밸류 경계'); }
    } else if (m.regime === 'offense') {
      if (isGrowth) { adj += 2; why.push('성장·수출 가점'); }
      var dram = macroComp('dram');
      if (isGrowth && dram && (dram.score || 0) >= 60) { adj += 1; why.push('반도체 업황 우호'); }
      if (isDefensive) { adj -= 1; why.push('방어주 소폭 감점'); }
    } else {
      var d2 = macroComp('dram'), l2 = macroComp('liquidity');
      if (isGrowth && d2 && d2.score !== null && d2.score >= 60) { adj += 1; why.push('반도체 업황 우호'); }
      else if (isGrowth && d2 && d2.score !== null && d2.score <= 40) { adj -= 1; why.push('반도체 업황 부담'); }
      if (isGrowth && l2 && l2.score !== null && l2.score <= 40) { adj -= 1; why.push('유동성 위축'); }
    }
    adj = Math.max(-4, Math.min(4, adj));
    return { adj: adj, why: adj ? why.join('·') : '' };
  }

  /* 종목 발굴 상단 — 매크로 반영 중 표시 + 켜기/끄기 */
  function macroBarHtml() {
    var m = macroBlock();
    if (!m) return '';
    var on = macroEnabled();
    var tone = m.tone || 'neutral';
    return '<div class="macro-bar' + (on ? ' on' : '') + '">' +
      '<span class="macro-badge">' + (on ? '🌐 매크로 국면 반영 중' : '🌐 매크로 국면 꺼짐') + '</span>' +
      '<span class="macro-state ' + tone + '">' + (m.regime_label || '') +
        (m.score === null ? '' : ' <b>' + fmt(m.score, 0) + '점</b>') + '</span>' +
      '<span class="hint">투자 우선순위 ±4점</span>' +
      '<button class="chip' + (on ? ' on' : '') + '" data-macro="' + (on ? 'off' : 'on') + '">' +
        (on ? '반영 끄기' : '반영 켜기') + '</button></div>';
  }

  /* ---------------------------------------------------------------- 공유
     헤더의 공유 버튼 → 기기 공유 창(모바일) · 링크 복사 · 페이스북 · X.
     주소는 지금 보고 있는 탭 해시까지만 담는다. 보유종목·관심종목은 localStorage 에만 있어
     링크에 실리지 않으므로 공유해도 개인 기록이 노출되지 않는다. */
  var SHARE_BASE = 'https://kbman0147.github.io/k0147/';
  var SHARE_TITLE = 'Stock Insight — 개인투자용 시장 분석';
  var SHARE_TEXT = '지수·수급·유동성·종목발굴·차트·보유종목·모의투자를 한 화면에서 보는 시장 분석 보드';

  function shareUrl() {
    var hash = '';
    try { hash = (location && location.hash ? location.hash : '').replace(/^#\/?/, ''); } catch (e) { hash = ''; }
    return SHARE_BASE + (hash ? '#' + hash : '');
  }

  function canNativeShare() {
    try { return typeof navigator !== 'undefined' && !!navigator && typeof navigator.share === 'function'; }
    catch (e) { return false; }
  }

  var toastTimer = null;
  function showToast(msg) {
    var el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    el.classList.add('is-on');
    if (toastTimer && typeof clearTimeout === 'function') clearTimeout(toastTimer);
    if (typeof setTimeout !== 'function') return;   // 타이머가 없는 점검 환경에서도 오류 없이
    toastTimer = setTimeout(function () {
      el.classList.remove('is-on');
      el.hidden = true;
    }, 2200);
  }

  function copyShareLink() {
    var url = shareUrl();
    var done = function () { showToast('링크가 복사되었습니다'); };
    var fallback = function () {
      try {
        var ta = document.createElement('textarea');
        ta.value = url; ta.setAttribute('readonly', 'readonly');
        ta.style.position = 'absolute'; ta.style.left = '-9999px';
        document.body.appendChild(ta); ta.select();
        var ok = document.execCommand && document.execCommand('copy');
        document.body.removeChild(ta);
        if (ok) done(); else showToast('복사하지 못했습니다. 주소창의 링크를 복사해 주세요.');
      } catch (e) {
        showToast('복사하지 못했습니다. 주소창의 링크를 복사해 주세요.');
      }
    };
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done, fallback);
      } else { fallback(); }
    } catch (e) { fallback(); }
  }

  function openShareWindow(url) {
    try {
      var w = window.open(url, '_blank', 'noopener,noreferrer,width=620,height=560');
      if (!w) showToast('팝업이 막혔습니다. 브라우저의 팝업 차단을 풀어 주세요.');
    } catch (e) { showToast('공유 창을 열지 못했습니다.'); }
  }

  function closeShareMenu() {
    var menu = $('#shareMenu'), btn = $('#shareBtn');
    if (menu) menu.hidden = true;
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function bindShare() {
    var btn = $('#shareBtn'), menu = $('#shareMenu');
    if (!btn || !menu) return;
    var devBtn = menu.querySelector('[data-share="device"]');
    // 기기 공유 창(navigator.share)을 지원하지 않는 브라우저에서는 그 항목을 감춘다.
    if (devBtn && !canNativeShare()) devBtn.hidden = true;

    btn.addEventListener('click', function (e) {
      if (e && e.stopPropagation) e.stopPropagation();
      var willOpen = menu.hidden;
      menu.hidden = !willOpen;
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
    if (typeof document !== 'undefined' && document.addEventListener) {
      document.addEventListener('click', function (e) {
        if (menu.hidden) return;
        var t = e && e.target;
        if (t && (menu.contains ? menu.contains(t) : false)) return;
        if (t && btn.contains && btn.contains(t)) return;
        closeShareMenu();
      });
      document.addEventListener('keydown', function (e) {
        if (e && (e.key === 'Escape' || e.key === 'Esc')) closeShareMenu();
      });
    }

    $$('[data-share]', menu).forEach(function (item) {
      item.addEventListener('click', function () {
        var kind = item.getAttribute('data-share');
        var url = shareUrl();
        closeShareMenu();
        if (kind === 'device') {
          if (!canNativeShare()) { copyShareLink(); return; }
          try {
            navigator.share({ title: SHARE_TITLE, text: SHARE_TEXT, url: url })
              .catch(function () { /* 사용자가 취소한 경우는 조용히 넘긴다 */ });
          } catch (e) { copyShareLink(); }
        } else if (kind === 'copy') {
          copyShareLink();
        } else if (kind === 'facebook') {
          openShareWindow('https://www.facebook.com/sharer/sharer.php?u=' + encodeURIComponent(url));
        } else if (kind === 'x') {
          openShareWindow('https://twitter.com/intent/tweet?url=' + encodeURIComponent(url) +
            '&text=' + encodeURIComponent(SHARE_TITLE + ' — ' + SHARE_TEXT));
        }
      });
    });
  }

  /* ---------------------------------------------------------------- 업종·테마 등락 히트맵(트리맵)
     NAVER 증권 업종·테마 랭킹의 실제 시가총액·등락률로 그린다.
     타일 넓이 = 시가총액 비중, 타일 색 = 전일 대비 등락률(상승 빨강 / 하락 파랑),
     작은 타일은 글자를 줄이거나 숨기고, 누르면 아래 상세에 전체 값이 뜬다. */
  var HM_LIMIT = 45;          // 트리맵에 그리는 타일 수(시총 상위)
  var HM_LEGEND = [
    { cls: 'hm-up4', label: '+6%↑' }, { cls: 'hm-up3', label: '+3%' }, { cls: 'hm-up2', label: '+1%' },
    { cls: 'hm-up1', label: '0%↑' }, { cls: 'hm-flat', label: '보합' },
    { cls: 'hm-down1', label: '0%↓' }, { cls: 'hm-down2', label: '-1%' },
    { cls: 'hm-down3', label: '-3%' }, { cls: 'hm-down4', label: '-6%↓' }
  ];

  function escHtml(v) {
    return String(v === null || v === undefined ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* ---------------------------------------------------------------- 핵심 내용 강조
     글자 수는 그대로 두고 배경·굵기만 얹어 '결론·수치·행동 신호'를 눈에 띄게 한다.
     hl(text, cls)     — 통짜로 감싼다.
     hlPhrase(문장, 구절, cls) — 문장 안에서 그 구절만 감싼다. 구절이 없거나 문장이
        비어 있으면 원문을 그대로 돌려주므로, 수집 데이터가 바뀌어 표현이 달라져도
        문장이 깨지지 않는다(강조만 빠진다). */
  function hl(text, cls) {
    return '<span class="hl-' + (cls || 'key') + '">' + text + '</span>';
  }
  function hlPhrase(text, phrase, cls) {
    if (!text || !phrase) return text || '';
    var i = String(text).indexOf(phrase);
    if (i < 0) return text;
    return String(text).slice(0, i) + '<span class="hl-' + (cls || 'key') + '">' + phrase +
      '</span>' + String(text).slice(i + phrase.length);
  }
  /* 등락률 → 타일 색 단계(상승 4단계 · 보합 · 하락 4단계) */
  function hmClass(v) {
    if (v === null || v === undefined || !isFinite(v)) return 'hm-flat';
    if (v >= 6) return 'hm-up4';
    if (v >= 3) return 'hm-up3';
    if (v >= 1) return 'hm-up2';
    if (v > 0) return 'hm-up1';
    if (v === 0) return 'hm-flat';
    if (v > -1) return 'hm-down1';
    if (v > -3) return 'hm-down2';
    if (v > -6) return 'hm-down3';
    return 'hm-down4';
  }

  /* Squarified Treemap — 넓이 비율을 지키면서 타일을 최대한 정사각형에 가깝게 배치한다.
     표준 squarify(브리슨) 알고리즘: 짧은 변을 따라 한 줄(row)씩 채우고,
     그 줄의 최악 가로세로비(worst ratio)가 나빠지기 전에 다음 줄로 넘어간다. */
  function hmWorstRatio(row, side) {
    var mx = 0, mn = Infinity, sum = 0, i, a;
    for (i = 0; i < row.length; i++) {
      a = row[i];
      if (a > mx) mx = a;
      if (a < mn) mn = a;
      sum += a;
    }
    if (!(sum > 0) || !(side > 0)) return Infinity;
    var s2 = side * side, r2 = sum * sum;
    return Math.max(s2 * mx / r2, r2 / (s2 * mn));
  }

  /* 타일 넓이로 쓸 값 — 업종·테마 데이터는 weight_pct(시총 비중), 시험용 입력은 w 를 쓴다. */
  function hmWeight(it) {
    var v = (it && it.weight_pct !== undefined && it.weight_pct !== null) ? it.weight_pct : (it ? it.w : 0);
    v = Number(v);
    return (isFinite(v) && v > 0) ? v : 0.0001;
  }

  function hmSquarify(items, W, H) {
    var out = [], total = 0, i;
    for (i = 0; i < items.length; i++) total += hmWeight(items[i]);
    if (!(total > 0) || !(W > 0) || !(H > 0)) return out;
    var scale = (W * H) / total;
    var nodes = [];
    for (i = 0; i < items.length; i++) {
      nodes.push({ it: items[i], area: hmWeight(items[i]) * scale });
    }
    var cx = 0, cy = 0, cw = W, ch = H, k = 0;
    while (k < nodes.length && cw > 0.5 && ch > 0.5) {
      var side = Math.min(cw, ch);
      var row = [], rowArea = 0, best = Infinity;
      while (k < nodes.length) {                      // 한 줄에 넣을 타일을 정한다
        var a2 = nodes[k].area;
        var cand = row.concat([a2]);
        var candArea = rowArea + a2;
        var w2 = hmWorstRatio(cand, side);
        if (row.length && w2 > best) break;
        row = cand; rowArea = candArea; best = w2; k++;
      }
      if (!row.length) break;
      var maxThick = cw >= ch ? cw : ch;
      var thick = Math.min(rowArea / side, maxThick);
      if (!(thick > 0)) break;
      var off = 0, r, len, node;
      for (r = 0; r < row.length; r++) {
        len = row[r] / thick;
        node = nodes[k - row.length + r];
        if (cw >= ch) {                                // 세로 띠(왼쪽부터)
          node.x = cx;
          node.y = cy + off;
          node.w = thick;
          node.h = Math.max(0, Math.min(len, ch - off));
        } else {                                       // 가로 띠(위부터)
          node.x = cx + off;
          node.y = cy;
          node.w = Math.max(0, Math.min(len, cw - off));
          node.h = thick;
        }
        off += len;
      }
      if (cw >= ch) { cx += thick; cw -= thick; } else { cy += thick; ch -= thick; }
    }
    for (i = 0; i < nodes.length; i++) {
      if (nodes[i].w > 0.5 && nodes[i].h > 0.5) out.push(nodes[i]);   // 겹치거나 0이 된 타일은 싣지 않는다
    }
    return out;
  }

  /* 안전판 — squarify 결과가 상자를 거의 못 채우면(폭을 잘못 쟀거나 아주 좁은 화면)
     넓이 비율을 지키는 단순 분할(slice-and-dice)로 다시 놓는다. 타일이 사라지지 않게 하는 최소 보장. */
  function hmSliceDice(items, W, H) {
    var out = [], total = 0, i;
    for (i = 0; i < items.length; i++) total += hmWeight(items[i]);
    if (!(total > 0) || !(W > 0) || !(H > 0)) return out;
    var nodes = items.map(function (it) { return { it: it, area: hmWeight(it) / total }; });
    function cut(list, x, y, w, h) {
      if (!list.length || w <= 0 || h <= 0) return;
      if (list.length === 1) { out.push({ it: list[0].it, x: x, y: y, w: w, h: h }); return; }
      var sum = 0, k;
      for (k = 0; k < list.length; k++) sum += list[k].area;
      var acc = 0, split = 1;
      for (k = 0; k < list.length - 1; k++) {
        acc += list[k].area;
        if (acc >= sum / 2) { split = k + 1; break; }
        split = k + 2;
      }
      if (split < 1) split = 1;
      if (split >= list.length) split = list.length - 1;
      var a = list.slice(0, split), b = list.slice(split), sa = 0;
      for (k = 0; k < a.length; k++) sa += a[k].area;
      var frac = sum > 0 ? sa / sum : 0.5;
      if (w >= h) {
        cut(a, x, y, w * frac, h);
        cut(b, x + w * frac, y, w * (1 - frac), h);
      } else {
        cut(a, x, y, w, h * frac);
        cut(b, x, y + h * frac, w, h * (1 - frac));
      }
    }
    cut(nodes, 0, 0, W, H);
    return out;
  }

  function hmBlock() {
    var d = STATE.data || {};
    var key = STATE.sectorView === 'themes' ? 'themes_kr' : 'sectors_kr';
    var blk = d[key] || {};
    var items = (blk.items || []).slice().sort(function (a, b) {
      return (b.weight_pct || 0) - (a.weight_pct || 0);
    });
    return { key: STATE.sectorView, blk: blk, items: items };
  }

  /* 타일 안 라벨 — 긴 테마 이름(괄호 설명 등)은 줄여 쓰고, 전체 이름은 툴팁·상세에 남긴다. */
  function hmLabel(name) {
    var s2 = String(name || '');
    var cut = s2.indexOf('(');
    if (cut > 1) s2 = s2.slice(0, cut).trim();
    if (s2.length > 13) s2 = s2.slice(0, 12) + '…';
    return s2;
  }

  /* 타일 폭에 이름이 들어가는지 어림 계산(한글 글자폭 ≈ 글자크기). 넘치면 말줄임으로 둔다. */
  function hmFits(text, px, width) {
    return String(text || '').length * px * 1.02 <= width - 6;
  }

  function hmTileHtml(t, color) {
    var it = t.it, area = t.w * t.h, inner = '', label = hmLabel(it.name);
    var x = t.x + 1, y = t.y + 1, w = Math.max(0, t.w - 2), h = Math.max(0, t.h - 2);
    var big = area >= 30000 ? ' hm-xl' : '';
    if (area >= 9000 && w >= 92) {
      inner = '<span class="hm-name">' + escHtml(label) + '</span>' +
        '<span class="hm-chg">' + pct(it.change_pct, 2) + '</span>' +
        (it.weight_pct === null || it.weight_pct === undefined ? ''
          : '<span class="hm-w">시총 ' + fmt(it.weight_pct, 1) + '%</span>');
    } else if (area >= 3600 && w >= 58 && hmFits(label, 11.6, w)) {
      inner = '<span class="hm-name">' + escHtml(label) + '</span>' +
        '<span class="hm-chg hm-chg-m">' + pct(it.change_pct, 1) + '</span>';
    } else if (area >= 1900 && h >= 38 && w >= 40 && hmFits(label, 9.5, w)) {
      inner = '<span class="hm-name hm-name-s">' + escHtml(label) + '</span>' +
        '<span class="hm-chg hm-chg-s">' + pct(it.change_pct, 1) + '</span>';
    } else if (area >= 900 && w >= 32) {
      inner = '<span class="hm-chg hm-chg-s">' + pct(it.change_pct, 1) + '</span>';
    }
    var tip = it.name + ' ' + pct(it.change_pct, 2) +
      (it.weight_pct === null || it.weight_pct === undefined ? '' : ' · 시총 비중 ' + fmt(it.weight_pct, 1) + '%') +
      ' | 상승 ' + it.rising + ' · 보합 ' + it.flat + ' · 하락 ' + it.falling +
      (it.leader ? ' | 주도주 ' + it.leader : '') +
      (it.hot ? ' | 급등 ' + it.hot + (it.hot_change_pct === null || it.hot_change_pct === undefined ? '' : ' ' + pct(it.hot_change_pct, 1)) : '');
    return '<button type="button" class="hm-tile' + big + ' ' + color + (STATE.sectorPick === it.name ? ' is-sel' : '') + '"' +
      ' style="left:' + x.toFixed(1) + 'px;top:' + y.toFixed(1) + 'px;width:' + w.toFixed(1) + 'px;height:' + h.toFixed(1) + 'px"' +
      ' data-sector="' + escHtml(it.name) + '" title="' + escHtml(tip) + '" aria-label="' + escHtml(tip) + '">' +
      inner + '</button>';
  }

  function hmDetailHtml(it) {
    if (!it) return '';
    var cap = (it.market_cap ? fmt(it.market_cap / 1e12, 1) + '조원' : '—');
    var rows = [
      '<span>상승 <b class="up">' + fmt(it.rising, 0) + '</b></span>',
      '<span>보합 <b>' + fmt(it.flat, 0) + '</b></span>',
      '<span>하락 <b class="down">' + fmt(it.falling, 0) + '</b></span>'
    ];
    if (it.leader) {
      rows.push('<span>주도주 <b>' + escHtml(it.leader) + '</b>' +
        (it.leader_share_pct === null || it.leader_share_pct === undefined ? '' : ' 시총 ' + fmt(it.leader_share_pct, 1) + '%') + '</span>');
    }
    if (it.hot) {
      rows.push('<span>오늘 급등 <b>' + escHtml(it.hot) + '</b>' +
        (it.hot_change_pct === null || it.hot_change_pct === undefined ? '' : ' ' + pct(it.hot_change_pct, 1)) + '</span>');
    }
    return '<div class="hm-detail-inner">' +
      '<div class="hm-d-head"><b>' + escHtml(it.name) + '</b>' +
      '<span class="hm-d-chg ' + cls(it.change_pct) + '">' + arrow(it.change_pct) + ' ' + pct(it.change_pct, 2) + '</span>' +
      '</div>' +
      '<div class="hm-d-meta">시가총액 ' + cap + ' · 전체 비중 ' + fmt(it.weight_pct, 1) + '%</div>' +
      '<div class="hm-d-rows">' + rows.join('') + '</div>' +
      hmStocksHtml(it) +
      '</div>';
  }

  /* ---------------------------------------------------------------- 업종·테마 소속 종목
     큐브를 누르면 그 업종·테마에 속한 기업의 현재가·등락률을 보여 준다.
     목록은 수집기가 각 업종·테마 항목(item.stocks)에 함께 실어 보낸다(추가 요청 없음). */
  var HM_STOCK_SHOW = 30;               // 상세에 먼저 보여 줄 종목 수(나머지는 '전체 보기')

  function hmPickItem() {
    var items = (hmBlock() || {}).items || [];
    for (var i = 0; i < items.length; i++) if (items[i].name === STATE.sectorPick) return items[i];
    return items[0] || null;
  }

  function hmRefreshDetail() {
    var box = $('#sectorDetail');
    if (!box) return;
    var it = hmPickItem();
    if (!it) return;
    box.innerHTML = hmDetailHtml(it);
    hmBindDetail(box);
  }

  /* 종목 한 줄 — 플랫폼에 차트가 있는 종목은 차트 탭으로, 나머지는 네이버 증권으로 연결한다. */
  function hmStockRowHtml(s) {
    var nm = '<span class="hm-stk-n">' + escHtml(s.name) +
      (s.mkt ? '<i>' + escHtml(s.mkt) + '</i>' : '') + '</span>';
    var pr = '<span class="hm-stk-p">' + (s.price === null || s.price === undefined ? '—' : fmt(s.price, 0)) + '</span>';
    var ch = '<span class="hm-stk-c ' + cls(s.chg) + '">' + pct(s.chg, 2) + '</span>';
    var tip = s.name + ' · 시총 ' + (s.cap ? fmt(s.cap / 10000, 1) + '조원' : '—');
    if (stockByCode(s.code)) {
      return '<button type="button" class="hm-stk-row is-chart" data-hmstk="' + escHtml(s.code) + '"' +
        ' title="' + escHtml(tip + ' · 차트 분석으로 이동') + '">' + nm + pr + ch + '</button>';
    }
    return '<a class="hm-stk-row" href="https://finance.naver.com/item/main.naver?code=' +
      encodeURIComponent(String(s.code)) + '" target="_blank" rel="noopener"' +
      ' title="' + escHtml(tip + ' · 네이버 증권에서 보기') + '">' + nm + pr + ch + '</a>';
  }

  function hmStocksHtml(it) {
    var title = '<span class="hm-stk-title">소속 종목</span>';
    var all = (it && it.stocks) || [];
    if (!all.length) {
      return '<div class="hm-stk"><div class="hm-stk-head">' + title + '</div>' +
        '<div class="hm-stk-msg">이 업종·테마의 종목 목록이 아직 없습니다. ' +
        '<a href="https://finance.naver.com/sise/" target="_blank" rel="noopener">네이버 증권</a>에서 볼 수 있고, ' +
        '다음 수집 때 채워집니다.</div></div>';
    }
    var byChg = STATE.hmSort === 'chg';
    var list = all.slice().sort(function (a, b) {
      return byChg ? ((b.chg || 0) - (a.chg || 0)) : ((b.cap || 0) - (a.cap || 0));
    });
    var shown = STATE.hmAll ? list : list.slice(0, HM_STOCK_SHOW);
    var sortBtn = function (key, label) {
      return '<button type="button" class="hm-sort' + (STATE.hmSort === key ? ' is-on' : '') + '"' +
        ' data-hmsort="' + key + '" aria-pressed="' + (STATE.hmSort === key ? 'true' : 'false') + '">' + label + '</button>';
    };
    var cnt = it.stock_total || all.length;
    return '<div class="hm-stk">' +
      '<div class="hm-stk-head">' + title +
        '<em class="hm-stk-cnt">' + fmt(all.length, 0) + '개' +
        (cnt && cnt !== all.length ? ' / 전체 ' + fmt(cnt, 0) + '개' : '') + '</em>' +
        '<span class="hm-stk-sort">' + sortBtn('cap', '시총순') + sortBtn('chg', '등락률순') + '</span>' +
      '</div>' +
      '<div class="hm-stk-list' + (STATE.hmAll ? ' is-open' : '') + '">' +
        shown.map(hmStockRowHtml).join('') + '</div>' +
      (list.length > HM_STOCK_SHOW
        ? '<button type="button" class="hm-stk-more" data-hmmore="1">' +
          (STATE.hmAll ? '접기' : '전체 ' + fmt(list.length, 0) + '개 보기') + '</button>'
        : '') +
      '</div>';
  }

  function hmBindDetail(box) {
    if (!box) return;
    $$('[data-hmstk]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-hmstk');
        if (!stockByCode(code)) return;
        STATE.target = { type: 'stock', key: code };
        switchTab('chart');
        pushHistory();
      });
    });
    $$('[data-hmsort]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var v = b.getAttribute('data-hmsort');
        if (v === STATE.hmSort) return;
        STATE.hmSort = v; STATE.hmAll = false;
        hmRefreshDetail();
      });
    });
    $$('[data-hmmore]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.hmAll = !STATE.hmAll;
        hmRefreshDetail();
      });
    });
  }

  function hmSummaryHtml(blk, items) {
    var strong = items.slice().sort(function (a, b) { return (b.change_pct || 0) - (a.change_pct || 0); });
    var weak = items.slice().sort(function (a, b) { return (a.change_pct || 0) - (b.change_pct || 0); });
    var pick = function (arr, n) {
      return arr.filter(function (x) { return (x.weight_pct || 0) >= 0.5; }).slice(0, n)
        .map(function (x) { return escHtml(x.name) + ' ' + pct(x.change_pct, 2); }).join(' · ');
    };
    var up = pick(strong, 3), down = pick(weak, 3);
    return '<div class="hm-sum">' +
      '<span class="hm-chip up">상승 <b>' + fmt(blk.up, 0) + '</b></span>' +
      '<span class="hm-chip down">하락 <b>' + fmt(blk.down, 0) + '</b></span>' +
      '<span class="hm-chip">보합 <b>' + fmt(blk.flat, 0) + '</b></span>' +
      (up ? '<span class="hm-lead up">돈이 몰리는 곳 ' + up + '</span>' : '') +
      (down ? '<span class="hm-lead down">빠지는 곳 ' + down + '</span>' : '') +
      '</div>';
  }

  function renderSectors() {
    var host = $('#sectorThemes');
    if (!host) return;
    var sBlk = (STATE.data || {}).sectors_kr || {};
    var tBlk = (STATE.data || {}).themes_kr || {};
    if (!(sBlk.items || []).length && !(tBlk.items || []).length) { host.innerHTML = ''; return; }

    var v = hmBlock();
    var blk = v.blk, items = v.items;
    if (!items.length) { host.innerHTML = ''; return; }
    if (STATE.sectorPick) {
      var keep = false;
      for (var q = 0; q < items.length; q++) { if (items[q].name === STATE.sectorPick) keep = true; }
      if (!keep) STATE.sectorPick = null;
    }
    if (!STATE.sectorPick) STATE.sectorPick = items[0].name;

    var hostW = host.clientWidth || 0;
    // 숨은 탭(지수·시황이 아닌 탭)에서 먼저 그려지면 폭을 잴 수 없다.
    // 그때 900 으로 짐작해 그리면 탭을 열었을 때 타일이 오른쪽으로 넘쳐 첫 타일만 꽉 차 보인다(2026-12-03 수정).
    if (hostW < 160) {
      STATE.hmPending = true;
      host.innerHTML = '';
      return;
    }
    STATE.hmPending = false;
    STATE.hmLayoutW = hostW;                 // 어느 폭으로 그렸는지 — 폭이 바뀌면 다시 그린다
    var innerW = Math.max(280, hostW - (hostW < 560 ? 24 : 28));
    var mapH = hostW < 560
      ? Math.round(Math.min(Math.max(innerW * 1.36, 380), 560))
      : Math.round(Math.min(Math.max(hostW * 0.38, 340), 470));

    // 좁은 화면에서는 타일을 줄이고 상자 높이를 키워, 글자가 읽히는 크기를 지킨다.
    var limit = hostW < 560 ? 24 : HM_LIMIT;
    var list = items.slice(0, limit);
    // 상자(#sectorMap)는 border-box 라 테두리 1px 씩을 뺀 내용 영역에 타일을 놓는다.
    var boxW = Math.max(160, innerW - 2), boxH = Math.max(120, mapH - 2);
    var tiles = hmSquarify(list, boxW, boxH);
    // 안전판 — 타일이 상자를 거의 못 채우거나 하나만 남으면 단순 분할로 다시 놓는다.
    var cover = 0;
    tiles.forEach(function (t) { cover += t.w * t.h; });
    if (!tiles.length || cover < boxW * boxH * 0.85 || (tiles.length === 1 && list.length > 1)) {
      tiles = hmSliceDice(list, boxW, boxH);
    }
    var mapHtml = tiles.map(function (t) { return hmTileHtml(t, hmClass(t.it.change_pct)); }).join('');

    var tabBtn = function (key, label, count) {
      return '<button type="button" class="hm-tab' + (STATE.sectorView === key ? ' is-on' : '') + '"' +
        ' role="tab" aria-selected="' + (STATE.sectorView === key ? 'true' : 'false') + '" data-hmview="' + key + '">' +
        label + '<span class="cnt">' + fmt(count, 0) + '</span></button>';
    };
    var legend = HM_LEGEND.map(function (l) {
      return '<span class="hm-leg"><i class="hm-sw ' + l.cls + '"></i>' + l.label + '</span>';
    }).join('');

    var sel = items.filter(function (x) { return x.name === STATE.sectorPick; })[0] || items[0];
    var note = (blk.note || '') +
      '<br>전체 ' + fmt(blk.count, 0) + '개 가운데 시가총액 상위 ' + fmt(list.length, 0) + '개만 그립니다' +
      (blk.shown_market_cap_pct ? ' (시총의 ' + fmt(blk.shown_market_cap_pct, 1) + '%)' : '') +
      '. 수집 ' + fmtDateTime(blk.asof) + ' 기준이며, 투자 판단의 책임은 본인에게 있습니다.';

    host.innerHTML = '<div class="hm-card">' +
      '<div class="hm-head">' +
        '<div class="hm-title"><h3>📊 업종별·테마별 등락 현황</h3>' +
          '<span class="hm-asof">' + fmtDateTime(blk.asof) + ' 기준</span></div>' +
        '<div class="hm-tabs" role="tablist" aria-label="업종·테마 전환">' +
          tabBtn('industries', '업종별', (sBlk.count || 0)) +
          tabBtn('themes', '테마별', (tBlk.count || 0)) +
        '</div>' +
      '</div>' +
      hmSummaryHtml(blk, items) +
      '<div class="hm-map" id="sectorMap" style="height:' + mapH + 'px">' + mapHtml + '</div>' +
      '<div class="hm-legend">' + legend +
        '<span class="hm-leg-note">넓이=시가총액 비중 · 색=오늘 등락률</span></div>' +
      '<div class="hm-detail" id="sectorDetail" aria-live="polite">' + hmDetailHtml(sel) + '</div>' +
      foldNote('산출 기준', note) +
      '</div>';

    $$('[data-hmview]', host).forEach(function (b) {
      b.addEventListener('click', function () {
        var next = b.getAttribute('data-hmview');
        if (next === STATE.sectorView) return;
        STATE.sectorView = next;
        STATE.sectorPick = null;
        STATE.hmAll = false;
        renderSectors();
      });
    });
    $$('.hm-tile', host).forEach(function (t) {
      t.addEventListener('click', function () {
        var name = t.getAttribute('data-sector');
        if (STATE.sectorPick !== name) STATE.hmAll = false;   // 다른 큐브로 옮기면 '전체 보기'는 접는다
        STATE.sectorPick = name;
        $$('.hm-tile', host).forEach(function (o) { o.classList.toggle('is-sel', o === t); });
        hmRefreshDetail();
      });
    });
    // 처음 그린 상세(가장 큰 큐브가 기본 선택)의 버튼도 눌리게 한다 —
    // 첫 화면에서 '등락률순'을 바로 눌렀을 때 반응이 없던 원인(바인딩 누락).
    hmBindDetail($('#sectorDetail'));
  }

  function bindTargetCards(root) {
    $$('[data-target]', root).forEach(function (el) {
      var go = function () {
        var v = el.getAttribute('data-target').split(':');
        STATE.target = { type: v[0], key: v[1] };
        switchTab('chart');
        pushHistory();      // 이미 차트 탭이어도 종목 이동을 히스토리에 남긴다
      };
      el.addEventListener('click', go);
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  }

  /* ---------------------------------------------------------------- 표 정리(모바일)
     · 머리글 글자를 각 칸의 data-label 로 옮기고, 목록형 표에는 .m-cards 를 답아
       좀은 화면(≤768px)에서 한 행이 한 장의 카드로 펼쳐지게 한다(CSS 전용).
     · 가로로 넘치는 표에는 '밀어서 보기' 안내를 달해 잘린 열이 있다는 걸 알린다. */
  var TABLE_CARD_CLASSES = ['screen-table', 'rise-table', 'pf-table', 'paper-table', 'krr-table'];

  function decorateTables(root) {
    var scope = root || document;
    $$('table', scope).forEach(function (t) {
      var headRow = t.tHead && t.tHead.rows && t.tHead.rows[0];
      if (!headRow || !t.tBodies) return;
      var labels = [];
      for (var h = 0; h < headRow.cells.length; h++) labels.push((headRow.cells[h].textContent || '').trim());
      var isCard = false;
      for (var c0 = 0; c0 < TABLE_CARD_CLASSES.length; c0++) {
        if (t.classList && t.classList.contains(TABLE_CARD_CLASSES[c0])) isCard = true;
      }
      if (isCard && t.classList && !t.classList.contains('m-cards')
          && !t.classList.contains('no-mcards')) t.classList.add('m-cards');
      for (var b = 0; b < t.tBodies.length; b++) {
        var rows = t.tBodies[b].rows;
        for (var r = 0; r < rows.length; r++) {
          var cells = rows[r].cells;
          if (!cells.length) continue;
          // 카드 제목이 될 칸 — 앞 세 칸 중 가장 정보가 많은 칸(이름/종목 칸)
          var titleIdx = 0, best = -1;
          for (var c = 0; c < Math.min(3, cells.length); c++) {
            var t2 = (cells[c].textContent || '').trim();
            var w = t2.length + (cells[c].getAttribute('data-target') ? 10 : 0) +
                    (String(cells[c].className).indexOf('name-cell') > -1 ? 10 : 0);
            if (w > best) { best = w; titleIdx = c; }
          }
          for (var i2 = 0; i2 < cells.length; i2++) {
            var td = cells[i2];
            if (labels[i2] && !td.getAttribute('colspan') && td.getAttribute('data-label') !== labels[i2]) {
              td.setAttribute('data-label', labels[i2]);
            }
            var txt2 = (td.textContent || '').trim();
            if (!td.classList) continue;
            if (i2 === titleIdx && !td.getAttribute('colspan') && !td.classList.contains('m-title')) {
              td.className = (td.className ? td.className + ' ' : '') + 'm-title';
            } else if (labels[i2] === '★' && !td.classList.contains('m-fav')) {
              td.className = (td.className ? td.className + ' ' : '') + 'm-fav';
            } else if (txt2.length > 14 && !td.classList.contains('m-wide') && !td.getAttribute('colspan')) {
              td.className = (td.className ? td.className + ' ' : '') + 'm-wide';
            }
            // 값 아래 보조 설명(small)이 붙은 칸은 한 줄 폭을 다 쓴다.
            if (td.querySelector && td.querySelector('small') && i2 !== titleIdx && !td.classList.contains('m-full')) {
              td.className = (td.className ? td.className + ' ' : '') + 'm-full';
            }
          }
        }
      }
      // 카드로 펼친 표는 표 테두리(.table-wrap) 없이 그린다.
      var wrap = t.closest ? t.closest('.table-wrap') : null;
      if (wrap && wrap.classList) {
        if (t.classList.contains('m-cards')) wrap.classList.add('m-cards-wrap');
        else wrap.classList.remove('m-cards-wrap');
      }
    });
    // 넘치는 표에만 안내 문구 — 스크롤 영역 바깥(표 카드 바로 아래)에 한 번만 둔다.
    $$('.table-wrap', scope).forEach(function (w) {
      var over = w.scrollWidth > w.clientWidth + 2;
      var sib = w.nextElementSibling;
      var hint = sib && sib.classList && sib.classList.contains('table-scroll-hint') ? sib : null;
      if (over && !hint) {
        var p = (w.ownerDocument || document).createElement('p');
        p.className = 'table-scroll-hint';
        p.innerHTML = '<span>↔ 좌우로 밀어서 전체 보기</span>';
        if (w.parentNode) w.parentNode.insertBefore(p, w.nextSibling);
      } else if (!over && hint && hint.parentNode) {
        hint.parentNode.removeChild(hint);
      }
    });
  }

  /* 렌더는 innerHTML 로 계속 새로 그려지므로, #main 의 변화를 모아 표 정리를 다시 한다. */
  function watchTableLayout() {
    var main = $('#main');
    if (!main || typeof MutationObserver === 'undefined') return;
    var timer = null;
    var obs = new MutationObserver(function () {
      if (timer) return;
      timer = setTimeout(function () {
        timer = null;
        decorateTables(document);
      }, 90);
    });
    obs.observe(main, { childList: true, subtree: true });
    if (typeof window !== 'undefined' && window.addEventListener) {
      window.addEventListener('resize', function () { decorateTables(document); });
    }
  }

  /* ---------------------------------------------------------------- 차트 해석 박스(💡 공통 틀)
     모든 주요 차트 아래에 같은 모양의 카드로 붙는다. 문구는 고정하지 않고,
     그때 표시 중인 데이터(주기·종목·기간)로 호출부가 계산해 넘긴다. */
  function ciSigned(v, d, unit) {
    if (v === null || v === undefined || !isFinite(v)) return '—';
    return (v > 0 ? '+' : '') + fmt(v, d === undefined ? 2 : d) + (unit === undefined ? '%p' : unit);
  }
  function ciAvg(rows, key) {
    var s = 0, c = 0;
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i][key];
      if (v !== null && v !== undefined && isFinite(v)) { s += v; c++; }
    }
    return c ? s / c : null;
  }
  function ciMinMax(rows, key) {
    var mn = null, mx = null;
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i][key];
      if (v === null || v === undefined || !isFinite(v)) continue;
      if (mn === null || v < mn) mn = v;
      if (mx === null || v > mx) mx = v;
    }
    return [mn, mx];
  }
  /* 값이 기간 최저~최고 사이 어디쯤인지(0=최저, 1=최고) */
  function ciWhere(v, mn, mx) {
    if (v === null || v === undefined || mn === null || mx === null || !(mx > mn)) return null;
    return (v - mn) / (mx - mn);
  }
  function ciHtml(o) {
    if (!o) return '';
    var rows = (o.rows || []).filter(function (r) { return r && r.text; });
    if (!rows.length) return '';
    return '<div class="chart-insight' + (o.cls ? ' ' + o.cls : '') + '" role="note" aria-label="' +
        escHtml(o.title || '차트 해석') + '">' +
      '<div class="ci-head"><span class="ci-ico" aria-hidden="true">💡</span>' +
      '<b class="ci-title">' + escHtml(o.title || '이 차트가 말하는 의미') + '</b>' +
      (o.tag ? '<span class="ci-tag ' + (o.tone || 'neutral') + '">' + escHtml(o.tag) + '</span>' : '') +
      '</div>' +
      '<ul class="ci-lines">' + rows.map(function (r) {
        return '<li><b>' + escHtml(r.label || '') + '</b><span>' + r.text + '</span></li>';
      }).join('') + '</ul>' +
      (o.foot ? '<p class="ci-foot">' + o.foot + '</p>' : '') +
      '</div>';
  }

  /* ---------------------------------------------------------------- 채권·금리 탭 */
  function bondByKey(k) {
    var list = (((STATE.data || {}).bonds || {}).items) || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === k) return list[i];
    return null;
  }
  function bondSpreadByKey(k) {
    var list = (((STATE.data || {}).bonds || {}).spreads) || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === k) return list[i];
    return null;
  }
  function bondVal(x) { return (x && typeof x.value === 'number' && isFinite(x.value)) ? x.value : null; }
  function bpTxt(bp, d) {
    if (bp === null || bp === undefined || !isFinite(bp)) return '—';
    return (bp > 0 ? '+' : '') + fmt(bp, d === undefined ? 1 : d) + 'bp';
  }

  /* 듀레이션(만기) 관점의 한 줄 의견 — 금리 수준·곡선 모양만으로 판단한다. */
  function bondStance() {
    var us2 = bondVal(bondByKey('US2Y')), us10 = bondVal(bondByKey('US10Y'));
    var us30 = bondVal(bondByKey('US30Y')), kr10 = bondVal(bondByKey('KR10Y'));
    var slope = (us10 !== null && us2 !== null) ? us10 - us2 : null;
    var longSpread = (us30 !== null && us10 !== null) ? us30 - us10 : null;
    var krUs = (kr10 !== null && us10 !== null) ? kr10 - us10 : null;
    var kind, text, dur, short;
    if (slope !== null && slope < -0.05) {
      kind = 'cool'; text = '경기둔화 신호 · 장기채 분할 매수'; short = '장기채 분할';
      dur = '중·장기채를 나눠 담는 쪽이 유리합니다';
    } else if ((us10 !== null && us10 >= 4.5) || (us30 !== null && us30 >= 5.2)) {
      kind = 'warn'; text = '장기금리 부담 · 단기채 우위'; short = '단기채 우위';
      dur = '1~3년 단기채·CD·KOFR형으로 짧게 가져가는 편이 안전합니다';
    } else if (us10 !== null && us10 <= 3.6) {
      kind = 'good'; text = '금리 하락 여지 · 중·장기채 유리'; short = '중·장기채 우위';
      dur = '중·장기채를 분할로 담기 좋은 구간입니다';
    } else {
      kind = 'neutral'; text = '금리 중립 · 만기 짧게'; short = '만기 짧게';
      dur = '3~5년 중기채 중심이 무난합니다';
    }
    return { us2: us2, us10: us10, us30: us30, kr10: kr10, slope: slope,
             longSpread: longSpread, krUs: krUs, kind: kind, text: text, short: short, dur: dur };
  }

  function bondOpinionHtml() {
    var d = STATE.data || {};
    var b = d.bonds || {};
    if (!(b.items || []).length) return '';
    var st = bondStance();
    var us10 = bondByKey('US10Y'), kr10 = bondByKey('KR10Y'), us2 = bondByKey('US2Y'), us30 = bondByKey('US30Y');
    var bp10 = us10 ? us10.bp : null;
    var sp102 = bondSpreadByKey('US_10Y_2Y');
    var spKrUs = bondSpreadByKey('KR_US_10Y');
    var curve = st.slope === null ? '' : (st.slope > 0.05 ? '정상(우상향)' : (st.slope < -0.05 ? '역전(우하향)' : '평탄화'));
    /* 투자의견 종류별 강조 색 — 장기금리 부담은 warn, 중·장기채 우위는 bull. */
    var bHl = st.kind === 'good' ? 'bull' : (st.kind === 'warn' ? 'warn' : 'key');

    var line1 = '<b>듀레이션</b><span>미 10년 ' + fmt(st.us10, 2) + '% · ' + '국고 10년 ' + fmt(st.kr10, 2) + '%' +
      (st.slope === null ? '' : ' · 10Y-2Y ' + (st.slope > 0 ? '+' : '') + fmt(st.slope, 2) + '%p(' + curve + ')') +
      ' — ' + hl(st.dur, bHl) + '</span>';
    var line2 = '<b>환율·한미차</b><span>' + (st.krUs === null ? '한·미 10년 금리 비교 자료가 없습니다.' :
      '한미 10년 금리차 ' + (st.krUs > 0 ? '+' : '') + fmt(st.krUs, 2) + '%p — ' + (st.krUs < 0
        ? hl('미국 금리가 더 높아 원화 자산 이탈 압력', 'warn')
        : hl('한국 금리가 더 높아 원화 강세·외국인 유입에 우호적', 'bull'))) + '</span>';
    var line3 = '<b>주식시장</b><span>' + (bp10 === null ? '' :
      '10년 금리 전일 대비 ' + bpTxt(bp10) + ' — ' + (bp10 > 1
        ? hl('금리 상승은 성장주에 부담', 'warn') + ', 은행·보험·배당주에 우호적'
        : bp10 < -1
          ? hl('금리 하락은 성장주·리츠에 우호적', 'bull') + '(경기 둔화라면 지수는 약할 수 있음)'
          : '금리 변화가 작아 주식시장 영향도 제한적')) + '</span>';

    return '<div class="card bond-opinion ' + st.kind + '">' +
      '<div class="bo-head">' +
      '<div><div class="vh-kicker">🏦 채권·금리 투자의견 요약' +
      '<span>금리 수준·곡선 모양 기준 · 기준 ' + asOfStamp(d.meta) + '</span></div>' +
      '<div class="bo-verdict">' + st.text + '</div></div>' +
      '<span class="bond-stance ' + st.kind + '">' + (st.short || st.text) + '</span>' +
      '</div>' +
      '<div class="io-chips">' +
      (us10 ? '<span class="io-chip">미 10년 <b>' + fmt(us10.value, 2) + '%</b> ' + bpTxt(us10.bp) + '</span>' : '') +
      (kr10 ? '<span class="io-chip">국고 10년 <b>' + fmt(kr10.value, 2) + '%</b> ' + bpTxt(kr10.bp) + '</span>' : '') +
      (sp102 ? '<span class="io-chip">10Y-2Y <b>' + (sp102.value > 0 ? '+' : '') + fmt(sp102.value, 2) + '%p</b></span>' : '') +
      (spKrUs ? '<span class="io-chip">한미차 <b>' + (spKrUs.value > 0 ? '+' : '') + fmt(spKrUs.value, 2) + '%p</b></span>' : '') +
      '</div>' +
      '<ul class="bond-lines"><li>' + line1 + '</li><li>' + line2 + '</li><li>' + line3 + '</li></ul>' +
      '</div>';
  }

  /* 미국 국채 만기별 수익률 곡선(2Y → 10Y → 30Y) — 역전/정상화를 한눈에. */
  function yieldCurveSvg(pts) {
    if (!pts.length) return '';
    var W = 360, H = 172, L = 36, R = 14, T = 24, B = 32;
    var vals = pts.map(function (p) { return p.v; });
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    var pad = Math.max(0.12, (mx - mn) * 0.75);
    var lo = Math.floor((mn - pad) * 10) / 10, hi = Math.ceil((mx + pad) * 10) / 10;
    if (hi - lo < 0.4) { hi = lo + 0.4; }
    var px = function (i) { return pts.length === 1 ? (L + (W - R) / 2) : L + (W - L - R) * i / (pts.length - 1); };
    var py = function (v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); };
    var inverted = vals[vals.length - 1] < vals[0];
    var col = inverted ? 'var(--warn)' : 'var(--accent)';
    var grid = '';
    for (var g = 0; g <= 2; g++) {
      var gv = lo + (hi - lo) * g / 2, gy = py(gv);
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>' +
        '<text x="' + (L - 6) + '" y="' + (gy + 3.5).toFixed(1) + '" text-anchor="end" class="yc-axis">' + gv.toFixed(1) + '</text>';
    }
    var line = pts.map(function (p, i) { return px(i).toFixed(1) + ',' + py(p.v).toFixed(1); }).join(' ');
    var dots = pts.map(function (p, i) {
      var cx = px(i), cy = py(p.v);
      return '<circle class="curve-dot" cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="4" fill="' + col + '"/>' +
        '<text x="' + cx.toFixed(1) + '" y="' + (cy - 10).toFixed(1) + '" text-anchor="middle" class="yc-val">' + p.v.toFixed(2) + '%</text>' +
        '<text x="' + cx.toFixed(1) + '" y="' + (H - B + 18) + '" text-anchor="middle" class="yc-axis">' + p.label + '</text>';
    }).join('');
    return '<svg class="yield-curve" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="미국 국채 수익률 곡선">' +
      grid + '<polyline points="' + line + '" fill="none" stroke="' + col + '" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>' +
      dots + '</svg>';
  }

  /* 수익률 곡선의 해석 — 단기(2년) → 중기(10년) → 장기(30년) 기울기와 오늘 변동으로 모양을 판정한다. */
  function yieldInsightHtml() {
    var us2 = bondByKey('US2Y'), us10 = bondByKey('US10Y'), us30 = bondByKey('US30Y');
    var v2 = bondVal(us2), v10 = bondVal(us10), v30 = bondVal(us30);
    if (v2 === null || v10 === null) return '';
    var slope = v10 - v2;                                   // 10Y − 2Y
    var longSp = (v30 === null) ? null : v30 - v10;          // 30Y − 10Y
    var hump = (v30 !== null && v2 > v10 && v30 > v10);      // 중간이 꺼진 모양
    var shape, tone, tag;
    if (slope < -0.05) { shape = '역전(우하향)'; tone = 'warn'; tag = '역전 — 경기 둔화 신호'; }
    else if (slope <= 0.15) { shape = '평탄'; tone = 'neutral'; tag = '평탄 — 방향 대기'; }
    else if (longSp !== null && longSp >= 0.25) { shape = '가파른 정상(우상향)'; tone = 'good'; tag = '가파른 우상향'; }
    else { shape = '정상(우상향)'; tone = 'good'; tag = '정상 우상향'; }

    var pts = [];
    pts.push('2년 ' + fmt(v2, 2) + '%');
    pts.push('10년 ' + fmt(v10, 2) + '%');
    if (v30 !== null) pts.push('30년 ' + fmt(v30, 2) + '%');
    var line1 = pts.join(' → ') + ' — ' +
      (hump ? '중간(10년)이 꺼진 모양' : shape + ' 곡선') +
      ' · 10Y−2Y ' + ciSigned(slope) + (longSp === null ? '' : ' · 30Y−10Y ' + ciSigned(longSp));

    var level = v10 >= 4.5 ? '밸류에이션 부담 수준 — 은행·보험·배당주가 상대 우위'
      : (v10 <= 3.6 ? '낮은 수준 — 성장주·리츠에 우호적'
        : '중간 수준 — 주식 방향은 실적·수급이 결정');
    var bp = [];
    if (us2 && us2.bp !== null && us2.bp !== undefined) bp.push('2년 ' + bpTxt(us2.bp));
    if (us10 && us10.bp !== null && us10.bp !== undefined) bp.push('10년 ' + bpTxt(us10.bp));
    if (us30 && us30.bp !== null && us30.bp !== undefined) bp.push('30년 ' + bpTxt(us30.bp));
    var line3 = '10년 ' + fmt(v10, 2) + '%는 ' + level +
      (bp.length ? ' 오늘은 ' + bp.join('·') + '로 ' +
        (Math.abs(us10.bp || 0) <= 1 && Math.abs((us30 || {}).bp || 0) <= 1 ? '거의 제자리입니다.' : '움직였습니다.') : '');

    return ciHtml({
      title: '이 차트가 말하는 의미', tag: tag, tone: tone,
      rows: [{ label: '곡선 모양', text: line1 }, { label: '주식시장', text: line3 }],
      foot: (us10 && us10.asof ? '기준 ' + fmtDateTime(us10.asof) + ' · ' : '') +
        '미 국채 2·10·30년 CNBC(Tradeweb) 시장 호가 · 3개월물은 수집하지 않아 단기 기준을 2년으로 봅니다'
    });
  }

  function bondRateCard(x) {
    if (!x) return '';
    var bp = x.bp, dir = bp > 0 ? 'up' : (bp < 0 ? 'down' : 'flat');
    var off = x.official ? '공식 ' + fmt(x.official.value, 2) + '% · ' + (x.official.asof || '') : '';
    return '<div class="bond-rate ' + dir + '">' +
      '<div class="br-top"><span class="br-name">' + x.name + '</span>' +
      '<span class="br-tenor">' + (x.tenor || '') + '</span></div>' +
      '<div class="br-value"><b>' + fmt(x.value, 3) + '</b><small>%</small></div>' +
      '<div class="br-chg ' + dir + '">' + arrow(bp) + ' ' + fmt(Math.abs(bp || 0), 1) + 'bp</div>' +
      (off ? '<div class="br-off">' + off + '</div>' : '') +
      '</div>';
  }

  /* 채권 ETF — 수집된 ETF 목록에서 채권·금리 키워드로 고른다. */
  function bondEtfRows() {
    var d = STATE.data || {};
    var seen = {}, out = [];
    (d.stocks || []).forEach(function (s) {
      if (!isEtfAsset(s)) return;
      if (!/(국채|Treasury|채권|Bond)/i.test(String(s.name || ''))) return;
      if (seen[s.code]) return;
      seen[s.code] = 1;
      out.push({ code: s.code, name: s.name, market: s.market || 'US', price: s.close,
                 change_pct: s.change_pct, charted: true });
    });
    ((d.etf_list || {}).items || []).forEach(function (e) {
      var code = String(e.code || ''), nm = String(e.name || '');
      if (!code || seen[code]) return;
      if (/혼합/.test(nm)) return;   // 채권혼합형은 주식이 섞여 듀레이션 판단에 쓰지 않는다
      if (!(e.category === '채권·금리' || /(채권|국고채|회사채|미국채|단기채|종합채|CD금리|KOFR|머니마켓)/.test(nm))) return;
      seen[code] = 1;
      out.push({ code: code, name: nm, market: e.market || 'KR', price: e.price,
                 change_pct: e.change_pct, nav: e.nav, deviation_pct: e.deviation_pct,
                 aum: e.aum_krw, ret3m: e.return_3m, charted: !!stockByCode(code) });
    });
    out.sort(function (a, b) {
      var ca = a.charted ? 0 : 1, cb = b.charted ? 0 : 1;
      if (ca !== cb) return ca - cb;
      return (b.aum || 0) - (a.aum || 0);
    });
    return out;
  }

  /* ETF 이름으로 듀레이션 성격을 짧게 분류한다(표의 보조 설명). */
  function bondEtfType(name) {
    var n = String(name || '');
    if (/(머니마켓|CD|KOFR|단기채|단기)/.test(n)) return '단기금리형';
    if (/(미국.*(국채|30년|10년)|Treasury|TLT)/i.test(n)) return '미국채';
    if (/(종합채권|회사채|국고채|국채)/.test(n)) return '종합·국채';
    if (/채권/.test(n)) return '채권';
    return '채권형';
  }

  /* 종목코드 하나로 차트 화면을 연다 — 수집 데이터가 없어도 ETF 목록에 있으면 즉석 일봉으로 연다. */
  function goChartByCode(code) {
    code = String(code);
    if (!stockByCode(code) && !etfByCode(code)) return false;
    STATE.target = { type: 'stock', key: code };
    switchTab('chart');
    return true;
  }

  /* 종목코드 하나로 📋 종합 투자 리포트를 연다 — 보유종목·카드에서 원클릭. */
  function openReportFor(code) {
    code = String(code || '');
    if (!code) return;
    STATE.reportCode = code;
    STATE.target = { type: 'stock', key: code };
    switchTab('report');
  }

  /* ETF 행 → 상세 차트가 있으면 차트 탭, 없으면 즉석 일봉이 있는 차트 탭(자동 조회). */
  function openEtfLink(code) {
    if (goChartByCode(code)) return;
    var e = etfByCode(code);
    if (e) {
      STATE.pfCode = code; STATE.pfQuery = e.name || code; STATE.pfEdit = '';
      STATE.pfMsg = (e.name || code) + ' — 상세 차트가 없는 ETF라 보유종목 평가·타이밍 계산으로 연결했습니다. 평균 매수가와 수량을 넣어 주세요.';
      switchTab('portfolio');
      return;
    }
    STATE.pfMsg = code + ' 는 아직 시세가 수집되지 않았습니다.';
    switchTab('portfolio');
  }

  function renderBonds() {
    var d = STATE.data || {};
    var box = $('#bondsBody');
    if (!box) return;
    var b = d.bonds || {};
    var items = b.items || [];
    if (!items.length) {
      box.innerHTML = '<div class="skeleton">채권 데이터가 없습니다.</div>';
      return;
    }
    var us2 = bondByKey('US2Y'), us10 = bondByKey('US10Y'), us30 = bondByKey('US30Y'), kr10 = bondByKey('KR10Y');
    var others = items.filter(function (x) { return ['US2Y', 'US10Y', 'US30Y', 'KR10Y'].indexOf(x.key) < 0; });
    var pts = [];
    if (us2) pts.push({ label: '2년', v: us2.value });
    if (us10) pts.push({ label: '10년', v: us10.value });
    if (us30) pts.push({ label: '30년', v: us30.value });
    var st = bondStance();
    var curveState = st.slope === null ? '—'
      : (st.slope > 0.05 ? '정상(우상향)' : (st.slope < -0.05 ? '역전(우하향)' : '평탄화'));

    var html = bondOpinionHtml();

    html += '<div class="panel-head"><h2>한·미 국채 금리</h2>' +
      '<p class="hint">전일 대비 bp(0.01%p)</p></div>' +
      '<div class="bond-rates">' + bondRateCard(us2) + bondRateCard(us10) + bondRateCard(us30) + bondRateCard(kr10) + '</div>';

    // 국고채금리·물가·유가·시총 장기 시계열 — 시계열이 도착하면 그 카드만 다시 그린다.
    html += '<div id="mxHost">' + mxCardHtml() + '</div>';

    // 미국 장단기 금리차 vs S&P 500·코스피 — 역전 구간을 주가와 겹쳐 본다.
    html += '<div id="usHost">' + usCardHtml() + '</div>';

    // 미국 기준금리 사이클 vs 3대 주가지수(1992~) — 인상 자체보다 '선반영'(2년물 괴리)을 본다.
    html += '<div id="fedHost">' + fedCardHtml() + '</div>';

    var spreads = (b.spreads || []);
    if (spreads.length) {
      html += '<div class="card bond-spread-card"><div class="block-title">📐 금리차(스프레드)</div>' +
        '<div class="bond-spreads">' + spreads.map(function (sp) {
          var dir = sp.bp > 0 ? 'up' : (sp.bp < 0 ? 'down' : 'flat');
          return '<div class="bond-spread">' +
            '<div class="bs-name">' + sp.name + '</div>' +
            '<div class="bs-value ' + dir + '">' + (sp.value > 0 ? '+' : '') + fmt(sp.value, 3) + '<small>%p</small></div>' +
            '<p class="bs-note">' + (sp.interpretation || '') + '</p></div>';
        }).join('') + '</div></div>';
    }

    if (pts.length >= 2) {
      html += '<div class="card bond-curve-card">' +
        '<div class="block-title">📈 미국 국채 수익률 곡선(2년 → 10년 → 30년) <span class="hint" style="font-weight:400">' +
        curveState + '</span></div>' +
        '<div class="curve-wrap">' + yieldCurveSvg(pts) + '</div>' +
        yieldInsightHtml() +
        '</div>';
    }

    if (others.length) {
      html += '<details class="bond-others"><summary>다른 나라 국채 금리 ' + others.length + '개 보기</summary>' +
        '<div class="bond-rates">' + others.map(bondRateCard).join('') + '</div></details>';
    }

    var etfs = bondEtfRows();
    var rows = etfs.slice(0, 14).map(function (e) {
      var dir = cls(e.change_pct);
      var dev = (e.deviation_pct === null || e.deviation_pct === undefined) ? '—' : pct(e.deviation_pct, 2);
      var aum = e.aum ? fmt(e.aum / 100000000, 0) + '억' : '—';
      var ret = (e.ret3m === null || e.ret3m === undefined) ? '—' : pct(e.ret3m, 1);
      return '<tr class="bond-etf-row" data-bond-etf="' + e.code + '" tabindex="0" role="button" title="' + e.name + ' — 누르면 ' +
        (e.charted ? '차트·시그널' : '즉석 차트(250봉)') + '으로 연결">' +
        '<td class="name-cell"><b>' + e.name + '</b><small>' + e.code + ' · ' + e.market + ' · ' + bondEtfType(e.name) + '</small></td>' +
        '<td class="num">' + fmt(e.price, e.price >= 1000 ? 0 : 2) + '</td>' +
        '<td class="num ' + dir + '">' + pct(e.change_pct, 2) + '</td>' +
        '<td class="num">' + dev + '</td>' +
        '<td class="num">' + ret + '</td>' +
        '<td class="num">' + aum + '</td>' +
        '<td class="num go">' + (e.charted ? '차트 →' : '즉석 차트 →') + '</td>' +
        '</tr>';
    }).join('');

    html += '<div class="card bond-etf-card">' +
      '<div class="block-title">📄 채권 ETF — 단기금리형부터 장기채까지 대표 상품 ' +
      '<span class="hint" style="font-weight:400">수집 ' + etfs.length + '종 중 상위 ' + Math.min(14, etfs.length) + '종 · 누르면 차트/보유와 연결</span></div>' +
      '<div class="table-wrap"><table class="paper-table bond-etf-table">' +
      '<thead><tr><th>종목</th><th>현재가</th><th>등락</th><th>NAV괴리</th><th>3개월</th><th>순자산</th><th></th></tr></thead>' +
      '<tbody>' + (rows || '<tr><td colspan="7">채권 ETF 목록이 없습니다.</td></tr>') + '</tbody></table></div>' +
      '</div>';

    html += foldNote('데이터 기준·한계', (b.note || '') +
      ((b.limits || []).length ? '<br>· ' + (b.limits || []).join('<br>· ') : '') +
      ((b.sources || []).length ? '<br>출처: ' + (b.sources || []).map(function (s) { return s.name + ' — ' + s.use; }).join(' / ') : ''));

    box.innerHTML = html;
    mxLoad();
    usLoad();
    fedLoad();
    $$('[data-bond-etf]', box).forEach(function (tr) {
      var go = function () { openEtfLink(tr.getAttribute('data-bond-etf')); };
      tr.addEventListener('click', go);
      tr.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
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

  /* ---- 수급 탭: 오늘의 현물·선물 수급 투자의견 요약 ---- */
  /* 수집일이 시장 기준일과 같으면 시각까지, 다른 날짜면 그 날짜만. */
  function stampForDate(dateStr, meta) {
    var d8 = String(dateStr || '');
    meta = meta || {};
    if (d8 && d8 === String(meta.data_date || '')) return asOfStamp(meta);
    return fmtBizDate(d8);
  }

  function supplyStamp(s) {
    var meta = (STATE.data || {}).meta || {};
    return stampForDate((s || {}).bizdate, meta);
  }

  /* ================================================================ 수급 탭: 주체별 조합 해석
     외국인·기관·개인의 '현물 방향 × 선물 방향' 조합이 주가 흐름에 긍정인지 부정인지 중립인지
     규칙으로 판정한다. 값은 이미 수집된 현물(억원)·선물(계약) 순매수만 쓴다(추정 없음). */

  var SUP_BAND = { spot: 100, fut: 300 };     // 이 폭 안이면 '방향 없음'으로 본다.

  function supSign(v, band) {
    if (v === null || v === undefined || isNaN(v)) return 'none';
    if (v >= band) return 'buy';
    if (v <= -band) return 'sell';
    return 'flat';
  }
  function supWon(v) { return (v === null || v === undefined || isNaN(v)) ? '—' : signed(v, 0) + '억'; }
  function supCtr(v) { return (v === null || v === undefined || isNaN(v)) ? '—' : signed(v, 0) + '계약'; }
  function supChip(d, v, unit) {
    var like = unit === 'fut' ? supCtr(v) : supWon(v);
    var k = (d === 'buy' ? 'up' : (d === 'sell' ? 'down' : 'flat'));
    return '<span class="sa-chip ' + k + '">' + (d === 'buy' ? '▲ ' : (d === 'sell' ? '▼ ' : '– ')) +
      (unit === 'fut' ? '선물 ' : '현물 ') + like + '</span>';
  }

  /* 외국인 — 현물로 실제 주식을 사는지, 선물로 방향을 거는지(또는 헤지하는지)로 나눈다. */
  function supForeign(spot, fut) {
    if (spot === 'buy' && fut === 'sell')
      return { kind: 'buy', badge: '긍정', line: '현물을 사면서 선물은 팔아 하락 위험만 방어(헤지)하는 <b>건강한 매수 장세</b>입니다.' };
    if (spot === 'buy' && fut === 'buy')
      return { kind: 'buy', badge: '긍정', line: '현물과 선물을 같은 방향으로 사들여 <b>지수를 밀어 올리는 힘</b>이 가장 큰 조합입니다.' };
    if (spot === 'buy')
      return { kind: 'buy', badge: '긍정', line: '현물 매수가 중심입니다. 선물은 방향을 정하지 않아 <b>실수급 위주의 매수</b>로 읽힙니다.' };
    if (spot === 'sell' && fut === 'sell')
      return { kind: 'sell', badge: '부정', line: '대형주 현물 이탈과 선물 하방 압력이 겹친 <b>가장 경계할 약세 신호</b>입니다.' };
    if (spot === 'sell' && fut === 'buy')
      return { kind: 'neutral', badge: '중립', line: '현물은 차익실현으로 팔고 선물은 사서 지수를 방어하는 <b>엇갈린 조합</b>입니다. 방향은 중립.' };
    if (spot === 'sell')
      return { kind: 'sell', badge: '부정', line: '현물 순매도로 <b>수급이 빠지는 구간</b>입니다. 선물은 방향이 없습니다.' };
    if (fut === 'buy')
      return { kind: 'buy', badge: '긍정', line: '현물은 쉬고 선물을 사들여 <b>지수 상승에 베팅</b>하는 쪽입니다.' };
    if (fut === 'sell')
      return { kind: 'sell', badge: '부정', line: '현물은 쉬고 선물을 팔아 <b>하락에 베팅</b>하는 쪽입니다.' };
    return { kind: 'neutral', badge: '중립', line: '현물·선물 모두 방향이 뚜렷하지 않아 <b>관망</b>으로 읽힙니다.' };
  }

  /* 기관 — 현물 매도는 환매·리밸런싱, 선물 매수는 보유 주식 방어 성격이 강하다. */
  function supInstitution(spot, fut) {
    if (spot === 'buy' && fut === 'buy')
      return { kind: 'buy', badge: '긍정', line: '현물·선물 동반 매수로 <b>기관 자금이 적극적으로 유입</b>되는 조합입니다.' };
    if (spot === 'buy' && fut === 'sell')
      return { kind: 'buy', badge: '긍정', line: '현물을 사면서 선물로 위험을 줄이는 <b>실수급 매수 + 헤지</b> 조합입니다.' };
    if (spot === 'buy')
      return { kind: 'buy', badge: '긍정', line: '현물 매수 중심으로 <b>기관 실수급은 우호적</b>입니다.' };
    if (spot === 'sell' && fut === 'buy')
      return { kind: 'neutral', badge: '중립', line: '현물 매도는 <b>환매·차익실현 성격</b>이고, 선물 매수는 보유 주식 방어(헤지)로 읽혀 방향은 중립입니다.' };
    if (spot === 'sell' && fut === 'sell')
      return { kind: 'sell', badge: '부정', line: '현물과 선물을 함께 줄여 <b>기관 자금이 빠지는 구간</b>입니다.' };
    if (spot === 'sell')
      return { kind: 'sell', badge: '부정', line: '현물 순매도로 <b>단기 수급 부담</b>이 있습니다(환매·리밸런싱일 수 있음).' };
    if (fut === 'buy')
      return { kind: 'neutral', badge: '중립', line: '현물은 방향이 없고 선물만 매수해 <b>지수 방어</b> 성격으로 읽힙니다.' };
    if (fut === 'sell')
      return { kind: 'sell', badge: '부정', line: '현물은 방향이 없고 선물을 팔아 <b>지수를 견제</b>하는 쪽입니다.' };
    return { kind: 'neutral', badge: '중립', line: '현물·선물 모두 방향이 없어 <b>중립</b>입니다.' };
  }

  /* 개인 — 개인이 판 물량을 누가 받는지(손바뀜)가 핵심. 개인 단독 매수는 고점 부담으로 본다. */
  function supRetail(spot, fut, spotForeign, spotInst) {
    var othersBuy = (spotForeign === 'buy' || spotInst === 'buy');
    var othersSell = (spotForeign === 'sell' && spotInst === 'sell');
    if (spot === 'sell' && othersBuy)
      return { kind: 'buy', badge: '긍정', line: '개인이 판 물량을 외국인·기관이 받는 <b>손바뀜</b>입니다. 물량이 힘 있는 주체로 넘어가는 모양입니다.' };
    if (spot === 'sell')
      return { kind: 'neutral', badge: '중립', line: '개인 매도가 나오지만 받아 주는 주체가 뚜렷하지 않아 <b>방향은 중립</b>입니다.' };
    if (spot === 'buy' && othersSell)
      return { kind: 'sell', badge: '경계', line: '외국인·기관이 파는 물량을 개인이 혼자 받는 <b>고점 부담</b> 구간입니다.' };
    if (spot === 'buy' && !othersBuy)
      return { kind: 'neutral', badge: '중립', line: '개인 매수에 외국인·기관이 뚜렷하게 동참하지 않아 <b>힘이 약한 매수</b>입니다.' };
    if (spot === 'buy')
      return { kind: 'neutral', badge: '중립', line: '개인이 사고 외국인·기관도 사는 <b>동반 매수</b>입니다.' };
    if (fut === 'buy')
      return { kind: 'neutral', badge: '중립', line: '현물은 방향이 없고 선물을 매수(롱)했습니다. 개인 롱은 <b>물량 부담</b>으로 읽는 경우가 많습니다.' };
    if (fut === 'sell')
      return { kind: 'neutral', badge: '중립', line: '현물은 방향이 없고 선물 롱을 청산(매도)했습니다. <b>과열이 조금 식는</b> 신호입니다.' };
    return { kind: 'neutral', badge: '중립', line: '현물·선물 모두 방향이 없어 <b>관망</b>입니다.' };
  }

  /* 프로그램 — 차익(기계적·베이시스)과 비차익(실수요)의 조합으로 '프로그램 수급의 질'을 판정한다.
     코스피+코스닥 합계를 쓰고, 방향 폭(SUP_PROG_BAND) 안이면 방향이 없는 것으로 본다. */
  var SUP_PROG_BAND = 300;   // 억원

  function supProgramJudge(s) {
    var prog = (s || {}).program || {};
    var mk = prog.KOSPI || {}, mq = prog.KOSDAQ || {};
    var n = function (v) { return (v === null || v === undefined || isNaN(Number(v))) ? null : Number(v); };
    var sum = function (f) {
      if (n(mk[f]) === null && n(mq[f]) === null) return null;
      return (n(mk[f]) || 0) + (n(mq[f]) || 0);
    };
    var arb = sum('arbitrage'), non = sum('non_arbitrage'), total = sum('total');
    if (arb === null && non === null) return null;
    if (total === null) total = (arb || 0) + (non || 0);
    var a = arb === null ? 0 : arb, na = non === null ? 0 : non;
    var B = SUP_PROG_BAND;
    var out;
    if (na >= B && a >= 0) {
      out = { kind: 'buy', badge: '수급 양호', title: '실수요 유입 우위',
        line: '차익 <b>' + supWon(a) + '</b>·비차익 <b>' + supWon(na) + '</b>로 <b>둘 다 순매수</b>입니다. 가격차를 노린 기계적 물량이 아니라 실제 주식을 사는 자금이 들어와 <b>수급의 질이 좋은 편</b>입니다.' };
    } else if (na >= B) {
      if (Math.abs(a) <= na)
        out = { kind: 'buy', badge: '수급 양호', title: '실수요 유입 우위',
          line: '차익은 <b>' + supWon(a) + '</b> 순매도지만 비차익이 <b>' + supWon(na) + '</b> 순매수로 <b>차익 매도 물량을 흡수</b>했습니다. 실수요가 우위라 수급의 질은 양호합니다.' };
      else
        out = { kind: 'neutral', badge: '혼조', title: '실수요 매수 vs 차익 매도',
          line: '비차익이 <b>' + supWon(na) + '</b> 순매수지만 차익 순매도(<b>' + supWon(a) + '</b>)가 더 커 <b>실수요와 기계적 매도가 맞서는</b> 모양입니다.' };
    } else if (a >= B) {
      if (na <= -B)
        out = { kind: 'neutral', badge: '경계', title: '차익 매수로 버티는 장',
          line: '차익은 <b>' + supWon(a) + '</b> 순매수지만 비차익이 <b>' + supWon(na) + '</b> 순매도입니다. <b>기계적 물량이 지수를 버티는</b> 모양이라 만기·베이시스가 바뀌면 매물이 빠질 수 있습니다.' };
      else
        out = { kind: 'neutral', badge: '되돌림 유의', title: '단기 베이시스 차익 유입',
          line: '차익 <b>' + supWon(a) + '</b> 순매수가 중심이고 비차익은 <b>' + supWon(na) + '</b>입니다. 실수요가 아니라 <b>베이시스 차익을 노린 단기 물량</b>이라 되돌림에 유의해야 합니다.' };
    } else if (na <= -B) {
      out = { kind: 'sell', badge: '수급 부담', title: '패시브·바스켓 이탈',
        line: '비차익이 <b>' + supWon(na) + '</b> 순매도로 <b>ETF·인덱스 같은 바스켓 자금이 빠지는</b> 구간입니다' +
          (a > 0 ? ' (차익 순매수 ' + supWon(a) + '가 일부 상쇄)' : '') + '. 수급에 부담으로 작용합니다.' };
    } else {
      out = { kind: 'neutral', badge: '중립', title: '프로그램 중립',
        line: '차익 <b>' + supWon(a) + '</b>·비차익 <b>' + supWon(na) + '</b>로 모두 소폭이라 <b>프로그램만으로는 방향을 정하기 어렵습니다</b>.' };
    }
    out.arb = arb; out.non = non; out.total = total;
    return out;
  }

  /* 차익거래·비차익거래 뜻과 수급에서 읽는 법 — 접어 두는 참고 가이드. (화면 설명 다이어트로 제거)
     2026-12-06: 교과서식 개념 설명은 걷어냈다. 판정 카드의 한 줄(line)이 그 역할을 한다. */

  function supActorCard(name, emoji, spotVal, futVal, spotDir, futDir, judge, unitNote) {
    return '<div class="sa-card ' + judge.kind + '">' +
      '<div class="sa-top"><span class="sa-name">' + emoji + ' ' + name + '</span>' +
      triPill(judge.kind, judge.badge) + '</div>' +
      '<div class="sa-chips">' + supChip(spotDir, spotVal, 'spot') + supChip(futDir, futVal, 'fut') + '</div>' +
      '<p class="sa-line">' + judge.line + '</p>' +
      '</div>';
  }

  function supplyActorsHtml(s) {
    var spot = (s || {}).spot || {}, fut = ((s || {}).futures || {}).flow || {};
    var k = spot.KOSPI || {}, q = spot.KOSDAQ || {};
    var nv = function (v) { return (v === null || v === undefined || isNaN(Number(v))) ? null : Number(v); };
    var z = function (v) { return v === null ? 0 : v; };
    var spotF = (nv(k.foreign) === null && nv(q.foreign) === null) ? null : z(nv(k.foreign)) + z(nv(q.foreign));
    var spotI = (nv(k.institution) === null && nv(q.institution) === null) ? null : z(nv(k.institution)) + z(nv(q.institution));
    var spotP = (nv(k.personal) === null && nv(q.personal) === null) ? null : z(nv(k.personal)) + z(nv(q.personal));
    var futF = nv(fut.foreign), futI = nv(fut.institution), futP = nv(fut.personal);
    if (spotF === null && futF === null) return '';

    var dF = supSign(spotF, SUP_BAND.spot), dI = supSign(spotI, SUP_BAND.spot), dP = supSign(spotP, SUP_BAND.spot);
    var fF = supSign(futF, SUP_BAND.fut), fI = supSign(futI, SUP_BAND.fut), fP = supSign(futP, SUP_BAND.fut);

    var jF = supForeign(dF, fF);
    var jI = supInstitution(dI, fI);
    var jP = supRetail(dP, fP, dF, dI);

    // 시장 전체 — 외국인 현물·선물에 가장 큰 무게, 기관 현물·프로그램은 보조.
    var prog = (s || {}).program || {};
    var pk = prog.KOSPI || {}, pq = prog.KOSDAQ || {};
    var progTotal = (nv(pk.total) === null && nv(pq.total) === null) ? null : z(nv(pk.total)) + z(nv(pq.total));
    var score = 0;
    if (dF === 'buy') score += 1.2; else if (dF === 'sell') score -= 1.2;
    if (fF === 'buy') score += 1.0; else if (fF === 'sell') score -= 1.0;
    if (dI === 'buy') score += 0.6; else if (dI === 'sell') score -= 0.6;
    if (progTotal !== null) score += progTotal > 0 ? 0.4 : (progTotal < 0 ? -0.4 : 0);
    if (jP.kind === 'buy') score += 0.3; else if (jP.kind === 'sell') score -= 0.3;
    var mixKind = score >= 1 ? 'buy' : (score <= -1 ? 'sell' : 'neutral');
    var mixText;
    if (mixKind === 'buy') {
      mixText = '주체별 조합을 모두 더하면 <b>매수 우위</b>입니다. 다만 하루 숫자만 보고 따라가기보다 외국인 현물 순매수가 2~3일 이어지는지 확인하세요.';
    } else if (mixKind === 'sell') {
      mixText = '주체별 조합을 모두 더하면 <b>매도 우위</b>입니다. 반등이 나와도 추격 매수보다 비중 관리가 유리할 수 있습니다.';
    } else {
      mixText = '주체별 조합이 서로 힘을 겨루는 <b>중립·혼조</b>입니다. 한쪽으로 정리될 때까지는 서두르지 않는 편이 좋습니다.';
    }

    var guide = '<table class="sup-guide-table"><thead><tr><th>주체</th><th>현물 매도</th><th>선물 매도</th>' +
      '<th>주가에 미치는 영향</th></tr></thead><tbody>' +
      '<tr><td class="sg-who">외국인</td><td data-l="현물 매도">대형주에서 돈이 빠져나가 <b>지수 하방 압력</b></td>' +
      '<td data-l="선물 매도">하락 베팅·헤지 확대로 <b>선물이 현물을 끌어내림</b></td>' +
      '<td data-l="주가에 미치는 영향">둘이 겹치면 <span class="down">가장 경계할 약세 신호</span>, 현물 매도 + 선물 매수는 중립</td></tr>' +
      '<tr><td class="sg-who">기관</td><td data-l="현물 매도">환매·리밸런싱 성격이 많아 <b>단기 수급 부담</b></td>' +
      '<td data-l="선물 매도">보유 주식을 지키려는 헤지로 <b>지수를 견제</b></td>' +
      '<td data-l="주가에 미치는 영향">현물 매도 + 선물 매수는 <span class="flat">중립(방어)</span>, 둘 다 매도면 부정</td></tr>' +
      '<tr><td class="sg-who">개인</td><td data-l="현물 매도">판 물량을 외국인·기관이 받으면 <b>손바뀜(긍정)</b></td>' +
      '<td data-l="선물 매도">개인 롱 청산은 <b>과열 완화</b>로 읽는 경우가 많음</td>' +
      '<td data-l="주가에 미치는 영향">외국인·기관이 파는데 개인만 사면 <span class="down">고점 부담(경계)</span></td></tr>' +
      '</tbody></table>';

    return '<div class="sup-actors">' +
      '<div class="sa-head">주체별 현물·선물 조합 <span class="hint">현물 억원 · 선물 계약 · 방향 폭 ±' +
        SUP_BAND.spot + '억/±' + SUP_BAND.fut + '계약 미만은 중립</span></div>' +
      '<div class="sa-grid">' +
      supActorCard('외국인', '🌐', spotF, futF, dF, fF, jF) +
      supActorCard('기관', '🏛️', spotI, futI, dI, fI, jI) +
      supActorCard('개인', '🙋', spotP, futP, dP, fP, jP) +
      '</div>' +
      '<div class="sa-mix ' + mixKind + '"><b>오늘의 조합</b> ' + mixText + '</div>' +
      foldNote('주체별 매도 효과 한눈에 보기', guide) +
      '</div>';
  }

  function supplyOpinionHtml(s) {
    var spot = s.spot || {}, fut = s.futures || {}, prog = s.program || {};
    var k = spot.KOSPI || {}, q = spot.KOSDAQ || {};
    var ff = fut.flow || {};
    var pk = prog.KOSPI || {}, pq = prog.KOSDAQ || {};
    var n = function (v) { return (v === null || v === undefined || isNaN(Number(v))) ? null : Number(v); };
    var zero = function (v) { return v === null ? 0 : v; };

    var spotF = (n(k.foreign) === null && n(q.foreign) === null) ? null : zero(n(k.foreign)) + zero(n(q.foreign));
    var spotI = (n(k.institution) === null && n(q.institution) === null) ? null : zero(n(k.institution)) + zero(n(q.institution));
    var spotP = (n(k.personal) === null && n(q.personal) === null) ? null : zero(n(k.personal)) + zero(n(q.personal));
    var futF = n(ff.foreign), futI = n(ff.institution), futP = n(ff.personal);
    var progTotal = (n(pk.total) === null && n(pq.total) === null) ? null : zero(n(pk.total)) + zero(n(pq.total));
    if (spotF === null && futF === null) return '';

    var sc = 0;
    if (spotF !== null) sc += spotF > 0 ? 1.2 : (spotF < 0 ? -1.2 : 0);
    if (spotI !== null) sc += spotI > 0 ? 0.6 : (spotI < 0 ? -0.6 : 0);
    if (futF !== null) sc += futF > 0 ? 1.0 : (futF < 0 ? -1.0 : 0);
    if (progTotal !== null) sc += progTotal > 0 ? 0.4 : (progTotal < 0 ? -0.4 : 0);
    var kind = sc >= 1 ? 'buy' : (sc <= -1 ? 'sell' : 'neutral');
    var verdict = kind === 'buy' ? '매수 우위' : (kind === 'sell' ? '매도 우위' : '중립·혼조');

    var won = function (v) { return v === null ? '—' : signed(v, 0) + '억'; };
    var ctr = function (v) { return v === null ? '—' : signed(v, 0) + '계약'; };
    var dir = function (v) { return v === null ? '' : (v > 0 ? '사들였어요' : (v < 0 ? '팔았어요' : '사고팔지 않았어요')); };

    // 1) 현물·기관
    var sent1;
    if (spotF === null) {
      sent1 = '현물 수급 자료는 오늘 확정치가 아직 없어요.';
    } else {
      var amt = function (v) { return fmt(Math.abs(v), 0) + '억 원'; };
      sent1 = '외국인이 국내 주식을 ' + (spotF !== 0 ? amt(spotF) + '어치 ' + dir(spotF) : '사고팔지 않았어요') + '.';
      if (spotI !== null) {
        sent1 += ' 같은 날 기관은 ' + amt(spotI) + '어치 ' + (spotI > 0 ? '사들였고' : (spotI < 0 ? '팔았고' : '움직이지 않았고')) +
          ', 개인은 ' + (spotP === null ? '자료 없음' : amt(spotP) + '어치 ' + (spotP > 0 ? '샀어요' : '팔았어요')) + '.';
      }
    }

    // 2) 선물
    var sameDir = (spotF !== null && futF !== null && ((spotF > 0 && futF > 0) || (spotF < 0 && futF < 0)));
    var sent2;
    if (futF === null) {
      sent2 = '선물 수급 자료는 오늘 확정치가 아직 없어요.';
    } else if (spotF === null) {
      sent2 = '코스피200 선물에서는 외국인이 ' + ctr(futF) + ' ' + dir(futF) + ' (롱 +/숏 −, 기관 ' + ctr(futI) + ').';
    } else if (sameDir) {
      sent2 = '코스피200 선물에서도 외국인이 ' + ctr(futF) + ' ' + dir(futF) +
        ' (롱 +/숏 −) — ' + hl('현물과 같은 방향', 'bull') + '이라 지수를 받쳐 주는 힘이 돼요.';
    } else {
      sent2 = '다만 코스피200 선물에서는 외국인이 ' + ctr(futF) + ' ' + dir(futF) +
        ' (롱 +/숏 −) — ' + hl('현물과 방향이 엇갈려', 'warn') + ' 단기 흔들림에 주의해야 해요.';
    }

    // 2-1) 옵션(콜·풋) — 선물이 '콜인지 풋인지'를 프리미엄 금액으로 보여 준다
    var opt = s.options || {}, orad = opt.read || {};
    var oc = (typeof opt.foreign_call_eok === 'number') ? opt.foreign_call_eok : null;
    var op = (typeof opt.foreign_put_eok === 'number') ? opt.foreign_put_eok : null;
    var sent4 = '';
    if (oc !== null || op !== null) {
      sent4 = '옵션에서는 외국인이 콜옵션 ' + won(oc) + ', 풋옵션 ' + won(op) +
        '을 순매수해 ' + hl(orad.headline || '방향 확인 전', orad.tag === 'down' ? 'bear' : (orad.tag === 'up' ? 'bull' : 'warn')) + '입니다.' +
        (orad.detail ? ' ' + orad.detail : '');
    }

    // 3) 프로그램 + 의미 (차익/비차익 구성까지 한 줄로)
    var sent3;
    var pj = supProgramJudge(s);
    if (progTotal === null) {
      sent3 = '프로그램 매매 자료는 오늘 확정치가 아직 없어요.';
    } else if (progTotal > 0) {
      sent3 = '프로그램 매매는 ' + won(progTotal) + ' 순매수로 지수에 힘을 보태고 있어요.';
      if (pj) sent3 += ' 비차익 ' + won(pj.non) + '으로 <b>' + pj.title + '</b>입니다.';
    } else if (progTotal < 0) {
      sent3 = '프로그램 매매는 ' + won(progTotal) + ' 순매도로 지수를 살짝 누르고 있어요.';
      if (pj) sent3 += ' 비차익 ' + won(pj.non) + '으로 <b>' + pj.title + '</b>입니다.';
    } else {
      sent3 = '프로그램 매매는 사고판 금액이 비슷해 방향이 없어요.';
    }

    var tip = kind === 'buy'
      ? hlPhrase('수급은 우호적이에요. 다만 하루치 숫자만 보고 따라가기보다, 외국인 순매수가 2~3일 이어지는지 확인하며 나눠서 대응하는 편이 안전해요.',
        '외국인 순매수가 2~3일 이어지는지', 'key')
      : kind === 'sell'
        ? hlPhrase('수급은 무거운 편이에요. 반등이 나와도 추격 매수보다 비중을 줄이거나 현금을 확보하는 쪽이 유리할 수 있어요.',
          '비중을 줄이거나 현금을 확보하는 쪽', 'bear')
        : hlPhrase('수급은 서로 힘을 겨루는 중이에요. 방향이 한쪽으로 정리되기 전까지는 성급하게 베팅하지 않는 편이 좋아요.',
          '성급하게 베팅하지 않는 편', 'warn');

    // 최근 흐름 (5거래일)
    var hist = s.history || [];
    var tail = hist.slice(-5);
    var sum = function (getter) {
      var t = 0, c = 0;
      tail.forEach(function (h) { var v = getter(h); if (v !== null && v !== undefined) { t += Number(v); c++; } });
      return c ? t : null;
    };
    var f5 = sum(function (h) { return ((h.kospi || {}).foreign); }) === null ? null
      : sum(function (h) { return ((h.kospi || {}).foreign); }) + (sum(function (h) { return ((h.kosdaq || {}).foreign); }) || 0);
    var streakBuy = 0, streakSell = 0;
    for (var i = tail.length - 1; i >= 0; i--) {
      var fv = ((tail[i].kospi || {}).foreign);
      if (fv === null || fv === undefined) break;
      if (Number(fv) > 0 && streakSell === 0) streakBuy++;
      else if (Number(fv) < 0 && streakBuy === 0) streakSell++;
      else break;
    }
    var trendTxt = '';
    if (tail.length) {
      trendTxt = '최근 ' + tail.length + '거래일 외국인 현물 누적 ' + (f5 === null ? '—' : won(f5)) +
        (streakBuy > 1 ? ' · ' + streakBuy + '거래일 연속 순매수' : (streakSell > 1 ? ' · ' + streakSell + '거래일 연속 순매도' : ''));
    }

    var basisTxt = (fut.basis === null || fut.basis === undefined) ? ''
      : (fut.basis > 0
        ? '베이시스 ' + signed(fut.basis, 2) + ' — 선물이 현물보다 비싼 콘탱고라 시장이 앞으로를 조금 더 밝게 보고 있어요.'
        : '베이시스 ' + signed(fut.basis, 2) + ' — 선물이 현물보다 싼 백워데이션이라 앞으로를 조금 무겁게 보고 있어요.');

    return '<div class="card supply-opinion ' + kind + '">' +
      '<div class="so-head">' +
      '<div><div class="vh-kicker">오늘의 현물·선물 수급 투자의견 <span>기준 ' + supplyStamp(s) + '</span></div>' +
      '<div class="so-verdict">' + verdict + '</div></div>' +
      // 같은 말을 배지로 한 번 더 쓰지 않는다 — 판정은 제목·색으로 이미 분명하다.
      '<span class="liq-kind ' + kind + '">' + (kind === 'buy' ? '우호' : (kind === 'sell' ? '경계' : '중립')) + '</span>' +
      '</div>' +
      '<p class="so-summary">' + sent1 + ' ' + sent2 + ' ' + sent3 + (sent4 ? ' ' + sent4 : '') + '</p>' +
      supplyActorsHtml(s) +
      '<ul class="so-checks">' +
      '<li><b>① 현물</b><span>코스피 외국인 ' + won(n(k.foreign)) + ' · 기관 ' + won(n(k.institution)) +
      ' · 개인 ' + won(n(k.personal)) + '<br>코스닥 외국인 ' + won(n(q.foreign)) + ' · 기관 ' + won(n(q.institution)) +
      ' · 개인 ' + won(n(q.personal)) + '</span></li>' +
      '<li><b>② 선물</b><span>외국인 ' + ctr(futF) + ' · 기관 ' + ctr(futI) + ' · 개인 ' + ctr(futP) +
      ' <em class="hint">계약 수 · 롱 +/숏 −</em>' +
      (basisTxt ? '<br>' + basisTxt : '') + '</span></li>' +
      '<li><b>③ 프로그램</b><span>코스피 차익 ' + won(n(pk.arbitrage)) + ' · 비차익 ' + won(n(pk.non_arbitrage)) +
      ' · 합계 ' + won(n(pk.total)) + '<br>코스닥 합계 ' + won(n(pq.total)) + '</span></li>' +
      '<li><b>④ 옵션</b><span>' + (oc === null && op === null
        ? '옵션 수급 자료 없음'
        : '콜옵션 ' + won(oc) + ' · 풋옵션 ' + won(op) + ' <em class="hint">프리미엄 금액</em><br>' +
          (orad.headline || '방향 확인 전') + (orad.detail ? ' — ' + orad.detail : '')) + '</span></li>' +
      '</ul>' +
      '<div class="so-tip"><b>그래서 어떻게?</b> ' + tip + '</div>' +
      (trendTxt ? '<div class="hint so-trend">' + trendTxt + '</div>' : '') +
      '</div>';
  }

  /* ================================================================ 수급 탭: 외국인 누적 순매수 추이
     코스피·코스닥 200거래일의 외국인 순매수(억원)와 지수 종가를 기간(5·20·60·120·200일)별 누적선으로 겹쳐 본다.
     값은 scripts/fetch_data.py 가 만든 supply.foreign_trend(과거→현재) 를 그대로 쓰고 화면에서 새 숫자를 만들지 않는다. */

  var FT_PERIODS = [5, 20, 60, 120, 200];
  var FT_PERIOD_DEFAULT = 20;
  var FT_MARKETS = [
    { key: 'both', label: '코스피+코스닥' },
    { key: 'kospi', label: '코스피' },
    { key: 'kosdaq', label: '코스닥' }
  ];
  var FT_IDX = [{ key: 'kospi', label: '코스피 지수' }, { key: 'kosdaq', label: '코스닥 지수' }];

  function ftMeta() { return ((STATE.data || {}).supply || {}).foreign_trend_meta || {}; }

  function ftRows() {
    var t = ((STATE.data || {}).supply || {}).foreign_trend;
    return (t && t.length) ? t : [];
  }

  function ftPeriodKey() {
    var k = Number(STATE.ftPeriod);
    return FT_PERIODS.indexOf(k) >= 0 ? k : FT_PERIOD_DEFAULT;
  }

  function ftMarketKey() {
    for (var i = 0; i < FT_MARKETS.length; i++) if (FT_MARKETS[i].key === STATE.ftMarket) return STATE.ftMarket;
    return 'both';
  }

  function ftMarketLabel(key) {
    for (var i = 0; i < FT_MARKETS.length; i++) if (FT_MARKETS[i].key === key) return FT_MARKETS[i].label;
    return '코스피+코스닥';
  }

  function ftIdxOn(which) {
    var m = STATE.ftIdx || {};
    return m[which] !== false;
  }

  function ftLast(arr) {
    if (!arr) return null;
    for (var i = arr.length - 1; i >= 0; i--) {
      var v = arr[i];
      if (v !== null && v !== undefined && !isNaN(v)) return v;
    }
    return null;
  }

  function ftLastIdx(arr) {
    for (var i = arr.length - 1; i >= 0; i--) {
      var v = arr[i];
      if (v !== null && v !== undefined && !isNaN(v)) return i;
    }
    return -1;
  }

  /* 억원 → '−2조 4,500억' 처럼 조·억을 함께 읽히게 (누적이 수조까지 커진다). */
  function ftWon(v) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    var a = Math.abs(v), jo = Math.floor(a / 10000), eok = Math.round(a % 10000);
    if (eok === 10000) { jo += 1; eok = 0; }
    var s = v < 0 ? '-' : '+';
    if (jo > 0 && eok > 0) return s + fmt(jo) + '조 ' + fmt(eok) + '억';
    if (jo > 0) return s + fmt(jo) + '조';
    return s + fmt(eok) + '억';
  }

  /* 축 눈금 표기 — 같은 축 안에서 단위가 섞이지 않게 범위 폭으로 조/억을 정한다. */
  function ftQty(v, jo) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    if (jo) return (v / 10000).toFixed(1) + '조';
    return fmt(Math.round(v)) + '억';
  }

  /* 선택 기간 × 시장의 누적·일별·지수 시계열. cum 은 값이 있는 첫날부터 쌓는다(없는 과거를 0으로 채우지 않음). */
  function ftSeriesData() {
    var rows = ftRows(), p = ftPeriodKey(), mkt = ftMarketKey();
    var key = mkt === 'kospi' ? 'kospi_foreign' : (mkt === 'kosdaq' ? 'kosdaq_foreign' : 'total_foreign');
    var win = rows.slice(Math.max(0, rows.length - p));
    var dates = [], daily = [], cum = [], kc = [], qc = [], acc = null;
    win.forEach(function (r) {
      dates.push(r.date);
      var v = (typeof r[key] === 'number') ? r[key] : null;
      daily.push(v);
      if (v !== null) acc = (acc === null ? 0 : acc) + v;
      cum.push(acc);
      kc.push(typeof r.kospi_close === 'number' ? r.kospi_close : null);
      qc.push(typeof r.kosdaq_close === 'number' ? r.kosdaq_close : null);
    });
    function rel(arr) {
      var base = null;
      for (var i = 0; i < arr.length; i++) if (arr[i] !== null) { base = arr[i]; break; }
      return arr.map(function (v) { return (v === null || !base) ? null : (v / base - 1) * 100; });
    }
    return { dates: dates, daily: daily, cum: cum, kospi: kc, kosdaq: qc,
             kospiPct: rel(kc), kosdaqPct: rel(qc), period: p, market: mkt };
  }

  function ftLegendHtml(showK, showQ) {
    return '<span class="ft-legend" id="ftLegend"><i class="cum"></i>외국인 누적' +
      (showK ? '<i class="kospi"></i>코스피' : '') +
      (showQ ? '<i class="kosdaq"></i>코스닥' : '') + '</span>';
  }

  function ftStatsHtml(d) {
    var cum = ftLast(d.cum);
    var kp = ftLast(d.kospiPct), qp = ftLast(d.kosdaqPct);
    var kl = ftLast(d.kospi), ql = ftLast(d.kosdaq);
    var buy = 0, sell = 0, flat = 0;
    d.daily.forEach(function (v) {
      if (v === null || v === undefined) return;
      if (v > 0) buy++; else if (v < 0) sell++; else flat++;
    });
    var days = d.daily.filter(function (v) { return v !== null && v !== undefined; }).length;
    var mk = ftMarketLabel(d.market);
    var cumLabel = d.period + '일 누적 순매수';
    var cells = [];

    cells.push('<div class="ft-stat cum">' +
      '<span class="ft-stat-l">' + cumLabel + '</span>' +
      '<b class="' + cls(cum) + '">' + ftWon(cum) + '</b>' +
      '<small>' + escHtml(mk) + ' · 외국인 현물</small></div>');

    cells.push('<div class="ft-stat kospi">' +
      '<span class="ft-stat-l">코스피 ' + d.period + '일</span>' +
      '<b class="' + cls(kp) + '">' + pct(kp, 2) + '</b>' +
      '<small>' + fmt(kl, 2) + ' pt</small></div>');

    cells.push('<div class="ft-stat kosdaq">' +
      '<span class="ft-stat-l">코스닥 ' + d.period + '일</span>' +
      '<b class="' + cls(qp) + '">' + pct(qp, 2) + '</b>' +
      '<small>' + fmt(ql, 2) + ' pt</small></div>');

    cells.push('<div class="ft-stat days">' +
      '<span class="ft-stat-l">순매수 / 순매도 일수</span>' +
      '<b>' + buy + '일 / ' + sell + '일</b>' +
      '<small>' + days + '거래일 중' + (flat ? ' · 보합 ' + flat + '일' : '') + '</small></div>');

    return cells.join('');
  }

  /* 받침에 맞춰 조사를 고른다('코스닥는' → '코스닥은'). */
  function ftJosa(word, withBatchim, noBatchim) {
    var s2 = String(word || '');
    if (!s2) return noBatchim;
    var c = s2.charCodeAt(s2.length - 1);
    if (c < 0xAC00 || c > 0xD7A3) return noBatchim;
    return ((c - 0xAC00) % 28) ? withBatchim : noBatchim;
  }

  /* 수급과 지수의 방향이 같은지, 최근 5일이 기간 방향에서 돌아섰는지를 한 줄로 읽어 준다. */
  function ftReadHtml(d) {
    var cum = ftLast(d.cum);
    if (cum === null) return '';
    var mkt = d.market;
    var ref = mkt === 'both' ? ftLast(d.kospiPct) : (mkt === 'kospi' ? ftLast(d.kospiPct) : ftLast(d.kosdaqPct));
    var refName = (mkt === 'kosdaq') ? '코스닥' : '코스피';
    var tail = d.daily.slice(-5).filter(function (v) { return v !== null && v !== undefined; });
    var t5 = tail.length ? tail.reduce(function (a, b) { return a + b; }, 0) : null;
    var line;
    if (ref === null) {
      line = '외국인은 ' + d.period + '일간 <b>' + ftWon(cum) + '</b>을 순매수했습니다.';
    } else if (cum > 0 && ref > 0) {
      line = '외국인이 <b>' + ftWon(cum) + '</b> 순매수한 동안 ' + refName + '도 <b>' + pct(ref, 2) +
        '</b> 올라, 수급이 지수를 끌어올린 구간입니다.';
    } else if (cum > 0 && ref <= 0) {
      line = '외국인은 <b>' + ftWon(cum) + '</b> 순매수인데 ' + refName + ftJosa(refName, '은', '는') +
        ' <b>' + pct(ref, 2) + '</b> 내렸습니다. 국내 매도 물량을 외국인이 받아낸 구간이라, ' +
        '수급만 보면 바닥 다지기에 가깝습니다.';
    } else if (cum <= 0 && ref > 0) {
      line = '외국인은 <b>' + ftWon(cum) + '</b> 순매도인데 ' + refName + ftJosa(refName, '은', '는') +
        ' <b>' + pct(ref, 2) + '</b> 올랐습니다. 개인·기관이 물량을 받아낸 장이라, ' +
        '외국인이 돌아오면 탄력이 붙는 자리입니다.';
    } else {
      line = '외국인 순매도(<b>' + ftWon(cum) + '</b>)와 ' + refName + ' 하락(<b>' + pct(ref, 2) +
        '</b>)이 겹쳤습니다. 수급이 매수로 돌아서는지가 반등의 첫 조건입니다.';
    }
    var turn = '';
    if (t5 !== null && t5 !== 0 && d.period > 5) {
      if (t5 > 0 && cum < 0) turn = ' 최근 5일은 <b>' + ftWon(t5) + '</b>로 매수 전환했습니다.';
      else if (t5 < 0 && cum > 0) turn = ' 최근 5일은 <b>' + ftWon(t5) + '</b>로 매도 전환했습니다.';
      else turn = ' 최근 5일 누적은 ' + ftWon(t5) + '으로 기간 방향과 같습니다.';
    }
    return '<div class="so-tip"><b>그래서 어떻게?</b> ' + line + turn + '</div>';
  }

  function ftChartHtml() {
    var d = ftSeriesData();
    var host = $('#ftChartHost');
    if (!d.dates.length) {
      return '<div class="note">외국인 누적 순매수 시계열을 아직 받지 못했습니다. 다음 수집(평일 08:30·30분 간격) 뒤에 다시 확인해 주세요.</div>';
    }
    if (d.dates.length < 2) {
      return '<div class="note">선택한 기간(' + d.period + '일)의 거래일이 2일 이상 모여야 차트를 그릴 수 있습니다.</div>';
    }
    function hasVal(a) { return a.some(function (v) { return v !== null && v !== undefined; }); }
    var W = Math.max(300, (host && host.clientWidth) || 0);
    var narrow = W <= 620;
    var H = narrow ? 212 : 286, L = narrow ? 48 : 54, R = narrow ? 46 : 50, T = 14, B = 24;
    var n = d.dates.length;
    var showK = ftIdxOn('kospi') && hasVal(d.kospiPct);
    var showQ = ftIdxOn('kosdaq') && hasVal(d.kosdaqPct);

    function dom(arr, zero) {
      var vals = arr.filter(function (v) { return v !== null && v !== undefined && !isNaN(v); });
      if (!vals.length) return [0, 1];
      var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
      if (zero) { mn = Math.min(mn, 0); mx = Math.max(mx, 0); }
      if (mn === mx) { mn -= 1; mx += 1; }
      var pad = (mx - mn) * 0.08;
      return [mn - pad, mx + pad];
    }
    var ra = dom(d.cum, true);
    var idxVals = [];
    if (showK) idxVals = idxVals.concat(d.kospiPct);
    if (showQ) idxVals = idxVals.concat(d.kosdaqPct);
    var rb = dom(idxVals, true);
    var xf = function (i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); };
    var ya = function (v) { return T + (H - T - B) * (1 - (v - ra[0]) / (ra[1] - ra[0])); };
    var yb = function (v) { return T + (H - T - B) * (1 - (v - rb[0]) / (rb[1] - rb[0])); };
    var yz = ya(0), yb0 = yb(0);

    var joUnit = (ra[1] - ra[0]) >= 10000;   // 1조 이상 범위만 조 단위로 적는다(작으면 억이 더 읽힌다)
    var grid = '', i, gy, va, vb;
    for (i = 0; i <= 3; i++) {
      gy = T + (H - T - B) * i / 3;
      va = ra[1] - (ra[1] - ra[0]) * i / 3;
      vb = rb[1] - (rb[1] - rb[0]) * i / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>';
      /* 0선 바로 옆 눈금은 '0' 표시와 겹치므로 숫자를 비운다(선은 남긴다). */
      if (Math.abs(yz - gy) > 20) {
        grid += '<text class="ft-axis" x="' + (L - 6) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="end">' +
          ftQty(va, joUnit) + '</text>';
      }
      /* 지수 0% 선이 이 눈금 바로 옆에 있으면 '0%' 표시와 겹치므로 눈금 숫자를 비운다. */
      if ((showK || showQ) && Math.abs(yb(0) - gy) > 14) {
        grid += '<text class="ft-axis pct" x="' + (W - R + 6) + '" y="' + (gy + 3.4).toFixed(1) +
          '" text-anchor="start">' + pct(vb, 1) + '</text>';
      }
    }
    /* 0 기준선 — 왼쪽은 외국인 누적 0억, 오른쪽은 지수 0%(기간 첫날)이라 자리가 다르면 둘 다 그린다. */
    var zero = '<line class="ft-zero" x1="' + L + '" y1="' + yz.toFixed(1) + '" x2="' + (W - R) +
      '" y2="' + yz.toFixed(1) + '"/>' +
      '<text class="ft-axis zero" x="' + (L - 6) + '" y="' + (yz + 3.4).toFixed(1) + '" text-anchor="end">0</text>';
    if ((showK || showQ) && Math.abs(yb0 - yz) > 10) {
      zero += '<line class="ft-zero pct" x1="' + L + '" y1="' + yb0.toFixed(1) + '" x2="' + (W - R) +
        '" y2="' + yb0.toFixed(1) + '"/>' +
        '<text class="ft-axis pct" x="' + (W - R + 6) + '" y="' + (yb0 + 3.4).toFixed(1) +
        '" text-anchor="start">0%</text>';
    }

    function tickLabel(s) {
      return d.period >= 120 ? s.slice(2, 4) + '.' + s.slice(5, 7) : s.slice(5, 7) + '.' + s.slice(8, 10);
    }
    var tn = narrow ? 3 : 5, ticks = [];
    for (i = 0; i < tn; i++) ticks.push(Math.round((n - 1) * i / (tn - 1)));
    var xlab = ticks.map(function (k) {
      var tx = xf(k).toFixed(1);
      /* 마지막 눈금은 오른쪽 축 숫자와 겹치지 않게 오른쪽 정렬한다. */
      var anchor = k === n - 1 ? 'end' : (k === 0 ? 'start' : 'middle');
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".5"/>' +
        '<text class="ft-axis" x="' + tx + '" y="' + (H - B + 16) + '" text-anchor="' + anchor + '">' +
        escHtml(tickLabel(d.dates[k])) + '</text>';
    }).join('');

    function pts(arr, yf) {
      var out = [], k, v;
      for (k = 0; k < n; k++) {
        v = arr[k];
        if (v === null || v === undefined) continue;
        out.push(xf(k).toFixed(1) + ',' + yf(v).toFixed(1));
      }
      return out.join(' ');
    }
    function endDot(arr, yf, cls2) {
      var k = ftLastIdx(arr);
      if (k < 0) return '';
      return '<circle class="ft-dot ' + cls2 + '" cx="' + xf(k).toFixed(1) + '" cy="' +
        yf(arr[k]).toFixed(1) + '" r="3.2"/>';
    }
    /* 누적선과 0선 사이를 채운다 — 0 위는 빨강, 아래는 파랑(양수 매수/음수 매도). */
    function areaToZero(arr) {
      var s = '', started = false, firstX = '', lastX = '', k, v;
      for (k = 0; k < n; k++) {
        v = arr[k];
        if (v === null || v === undefined) continue;
        s += (started ? 'L' : 'M') + xf(k).toFixed(1) + ',' + ya(v).toFixed(1);
        if (!started) { firstX = xf(k).toFixed(1); started = true; }
        lastX = xf(k).toFixed(1);
      }
      if (!started) return '';
      return s + 'L' + lastX + ',' + yz.toFixed(1) + 'L' + firstX + ',' + yz.toFixed(1) + 'Z';
    }

    var cumLast = ftLast(d.cum);
    var cumCls = cumLast > 0 ? 'up' : (cumLast < 0 ? 'down' : 'flat');
    var area = areaToZero(d.cum);
    var clipUpH = Math.max(0, yz - T).toFixed(1);
    var clipDnH = Math.max(0, (H - B) - yz).toFixed(1);
    var cumPts = pts(d.cum, ya);
    var kPts = showK ? pts(d.kospiPct, yb) : '';
    var qPts = showQ ? pts(d.kosdaqPct, yb) : '';

    STATE.ftGeo = { W: W, H: H, L: L, R: R, T: T, B: B, n: n, ser: d,
                    ya: ya, yb: yb, showK: showK, showQ: showQ };

    var aria = '최근 ' + d.period + '거래일 외국인 누적 순매수와 코스피·코스닥 지수 추이';
    return '<svg class="ft-chart" viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H +
        '" role="img" aria-label="' + escHtml(aria) + '">' +
      '<defs>' +
        '<clipPath id="ftClipUp"><rect x="' + L + '" y="' + T + '" width="' + (W - L - R) +
          '" height="' + clipUpH + '"/></clipPath>' +
        '<clipPath id="ftClipDn"><rect x="' + L + '" y="' + yz.toFixed(1) + '" width="' + (W - L - R) +
          '" height="' + clipDnH + '"/></clipPath>' +
      '</defs>' +
      grid + zero +
      (area ? '<path class="ft-area up" d="' + area + '" clip-path="url(#ftClipUp)"/>' : '') +
      (area ? '<path class="ft-area down" d="' + area + '" clip-path="url(#ftClipDn)"/>' : '') +
      (kPts ? '<polyline class="ft-line kospi" points="' + kPts + '"/>' : '') +
      (qPts ? '<polyline class="ft-line kosdaq" points="' + qPts + '"/>' : '') +
      (cumPts ? '<polyline class="ft-line cum up" points="' + cumPts + '" clip-path="url(#ftClipUp)"/>' : '') +
      (cumPts ? '<polyline class="ft-line cum down" points="' + cumPts + '" clip-path="url(#ftClipDn)"/>' : '') +
      xlab +
      (showK ? endDot(d.kospiPct, yb, 'kospi') : '') +
      (showQ ? endDot(d.kosdaqPct, yb, 'kosdaq') : '') +
      (cumLast !== null ? endDot(d.cum, ya, 'cum ' + cumCls) : '') +
      '<line class="ft-cross" x1="0" y1="' + T + '" x2="0" y2="' + (H - B) +
        '" stroke="var(--text-faint)" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      '<circle class="ft-hdot cum" cx="0" cy="0" r="3.6" opacity="0"/>' +
      (showK ? '<circle class="ft-hdot kospi" cx="0" cy="0" r="3.2" opacity="0"/>' : '') +
      (showQ ? '<circle class="ft-hdot kosdaq" cx="0" cy="0" r="3.2" opacity="0"/>' : '') +
      '<rect class="ft-hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) + '" height="' +
        (H - T - B) + '" fill="transparent"/>' +
      '</svg>';
  }

  function bindFtChart() {
    var host = $('#ftChartHost');
    if (!host) return;
    var svg = host.querySelector('.ft-chart');
    var g = STATE.ftGeo;
    if (!svg || !g) return;
    var tip = $('#ftTip');
    var cross = svg.querySelector('.ft-cross');
    var hit = svg.querySelector('.ft-hit');
    var dotC = svg.querySelector('.ft-hdot.cum');
    var dotK = svg.querySelector('.ft-hdot.kospi');
    var dotQ = svg.querySelector('.ft-hdot.kosdaq');
    if (!cross || !hit) return;
    var d = g.ser;

    function put(dot, x, y) {
      if (!dot) return;
      dot.setAttribute('cx', x); dot.setAttribute('cy', y); dot.setAttribute('opacity', '1');
    }

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * g.W;
      var k = Math.round((vx - g.L) / (g.W - g.L - g.R) * (g.n - 1));
      k = Math.max(0, Math.min(g.n - 1, k));
      var px = (g.L + (g.W - g.L - g.R) * k / (g.n - 1)).toFixed(1);
      cross.setAttribute('x1', px); cross.setAttribute('x2', px); cross.setAttribute('opacity', '1');
      if (dotC && d.cum[k] !== null && d.cum[k] !== undefined) put(dotC, px, g.ya(d.cum[k]).toFixed(1));
      if (dotK && d.kospiPct[k] !== null && d.kospiPct[k] !== undefined) {
        put(dotK, px, g.yb(d.kospiPct[k]).toFixed(1));
      }
      if (dotQ && d.kosdaqPct[k] !== null && d.kosdaqPct[k] !== undefined) {
        put(dotQ, px, g.yb(d.kosdaqPct[k]).toFixed(1));
      }
      if (tip) {
        var day = d.daily[k];
        var html = '<b>' + escHtml(String(d.dates[k]).replace(/-/g, '.')) + '</b>' +
          '<span class="ft-t-day">당일 <b class="' + cls(day) + '">' + ftWon(day) + '</b></span>' +
          '<span class="ft-t-cum">' + d.period + '일 누적 <b class="' + cls(d.cum[k]) + '">' + ftWon(d.cum[k]) + '</b></span>';
        if (d.kospi[k] !== null && d.kospi[k] !== undefined) {
          html += '<span class="ft-t-idx kospi">코스피 <b>' + fmt(d.kospi[k], 2) + '</b> <em class="' +
            cls(d.kospiPct[k]) + '">' + pct(d.kospiPct[k], 2) + '</em></span>';
        }
        if (d.kosdaq[k] !== null && d.kosdaq[k] !== undefined) {
          html += '<span class="ft-t-idx kosdaq">코스닥 <b>' + fmt(d.kosdaq[k], 2) + '</b> <em class="' +
            cls(d.kosdaqPct[k]) + '">' + pct(d.kosdaqPct[k], 2) + '</em></span>';
        }
        tip.innerHTML = html;
        tip.hidden = false;
        var left = px / g.W * rect.width;
        left = Math.max(78, Math.min(rect.width - 78, left));
        tip.style.left = left + 'px';
      }
    }

    function leave() {
      cross.setAttribute('opacity', '0');
      if (dotC) dotC.setAttribute('opacity', '0');
      if (dotK) dotK.setAttribute('opacity', '0');
      if (dotQ) dotQ.setAttribute('opacity', '0');
      if (tip) tip.hidden = true;
    }

    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  function drawFtStats() {
    var host = $('#ftStatsHost');
    if (!host) return;
    var d = ftSeriesData();
    host.innerHTML = ftStatsHtml(d);
    var read = $('#ftRead');
    if (read) read.innerHTML = ftReadHtml(d);
  }

  function drawForeignTrend() {
    var host = $('#ftChartHost');
    if (!host) return;
    // 기간·시장을 바꾸면 앞서 띄운 툴팁은 다른 기간의 숫자라 그대로 두면 안 된다.
    var tipEl = $('#ftTip');
    if (tipEl) { tipEl.hidden = true; tipEl.innerHTML = ''; }
    var d = ftSeriesData();
    var titleEl = $('#ftChartTitle');
    if (titleEl) {
      titleEl.textContent = '📉 최근 ' + d.period + '거래일 외국인 누적 순매수 추이';
    }
    var legEl = $('#ftLegend');
    var showK = ftIdxOn('kospi'), showQ = ftIdxOn('kosdaq');
    if (legEl) legEl.outerHTML = ftLegendHtml(showK, showQ);
    host.innerHTML = ftChartHtml();
    drawFtStats();
    bindFtChart();
    watchFtWidth();
  }

  /* 숨은 탭에서 폭 0으로 그렸거나 화면 폭이 바뀌면 그린 폭과 달라지므로 다시 그린다(SVG 좌표를 폭에 맞춤). */
  function watchFtWidth() {
    if (typeof ResizeObserver === 'undefined') return;
    var host = $('#ftChartHost');
    if (!host) return;
    if (STATE.ftRO && STATE.ftROHost === host) return;
    if (STATE.ftRO) { try { STATE.ftRO.disconnect(); } catch (e) {} }
    STATE.ftROHost = host;
    STATE.ftRO = new ResizeObserver(function () {
      if (!STATE.data || STATE.tab !== 'supply') return;
      var g = STATE.ftGeo, w = host.clientWidth;
      if (w < 200 || !g) return;
      if (Math.abs(w - g.W) <= 2) return;
      host.innerHTML = ftChartHtml();
      bindFtChart();
    });
    try { STATE.ftRO.observe(host); } catch (e) { STATE.ftRO = null; }
  }

  function ftCardHtml() {
    var meta = ftMeta(), rows = ftRows();
    var period = ftPeriodKey(), mkt = ftMarketKey();
    var bad = rows.length < 2;
    var head = '<div class="ft-head">' +
      '<div class="block-title"><span id="ftChartTitle">📉 최근 ' + period +
        '거래일 외국인 누적 순매수 추이</span>' +
        ftLegendHtml(ftIdxOn('kospi'), ftIdxOn('kosdaq')) + '</div>' +
      '<span class="ft-meta">' + (meta.days ? escHtml(String(meta.days)) + '거래일 · ' +
        escHtml(String(meta.from || '').replace(/-/g, '.')) + '~' +
        escHtml(String(meta.to || '').replace(/-/g, '.')) : '') +
        (meta.stale ? ' · 일별 수집 지연(직전 수집분)' : '') + '</span></div>';

    var ctrls = '<div class="ft-ctrls">' +
      '<span class="ft-group"><span class="ft-glabel">기간</span>' +
        FT_PERIODS.map(function (p) {
          return '<button type="button" class="chip' + (p === period ? ' on' : '') +
            '" data-ft-period="' + p + '">' + p + '일</button>';
        }).join('') + '</span>' +
      '<span class="ft-group"><span class="ft-glabel">시장</span>' +
        FT_MARKETS.map(function (m) {
          return '<button type="button" class="chip' + (m.key === mkt ? ' on' : '') +
            '" data-ft-market="' + m.key + '">' + m.label + '</button>';
        }).join('') + '</span>' +
      '<span class="ft-group"><span class="ft-glabel">지수</span>' +
        FT_IDX.map(function (x) {
          var on = ftIdxOn(x.key);
          return '<button type="button" class="chip ft-idx-chip' + (on ? ' on' : '') +
            '" data-ft-idx="' + x.key + '"><span class="ft-tick">✓</span>' + x.label + '</button>';
        }).join('') + '</span>' +
      '</div>';

    var body = bad
      ? '<div class="note">외국인 누적 순매수 시계열을 아직 받지 못했습니다. 다음 수집(평일 08:30·30분 간격) 뒤에 다시 확인해 주세요.</div>'
      : '<div class="ft-stats" id="ftStatsHost"></div>' +
        '<div class="ft-chart-wrap"><div id="ftChartHost" class="ft-chart-host"></div>' +
        '<div class="ft-tip" id="ftTip" hidden></div></div>' +
        '<p class="ft-note">굵은 선 = 외국인 누적 순매수(억원, 0선 위 빨강·아래 파랑) · 얇은 선 = 지수 ' +
        '(기간 첫날 종가를 0%로 둔 등락률) · 점 위에 마우스를 올리거나 손가락으로 짚으면 그날 수치가 나옵니다.</p>' +
        '<div id="ftRead"></div>';

    return '<div class="card ft-card" style="margin-top:12px">' + head + ctrls + body + '</div>';
  }

  function bindForeignTrend() {
    var box = $('#supplyBody');
    if (!box) return;
    $$('#supplyBody [data-ft-period]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.ftPeriod = Number(btn.getAttribute('data-ft-period'));
        $$('#supplyBody [data-ft-period]').forEach(function (b) { b.classList.toggle('on', b === btn); });
        drawForeignTrend();
      });
    });
    $$('#supplyBody [data-ft-market]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.ftMarket = btn.getAttribute('data-ft-market');
        $$('#supplyBody [data-ft-market]').forEach(function (b) { b.classList.toggle('on', b === btn); });
        drawForeignTrend();
      });
    });
    $$('#supplyBody [data-ft-idx]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var k = btn.getAttribute('data-ft-idx');
        STATE.ftIdx = STATE.ftIdx || { kospi: true, kosdaq: true };
        STATE.ftIdx[k] = !ftIdxOn(k);
        btn.classList.toggle('on', STATE.ftIdx[k]);
        drawForeignTrend();
      });
    });
    drawForeignTrend();
  }

  function renderSupply() {
    var s = STATE.data.supply || {};
    var spot = s.spot || {};
    var fut = s.futures || {};
    var prog = s.program || {};
    var pj = supProgramJudge(s);

    // 코스피200 옵션(콜·풋) 외국인 순매수 — 선물(계약)과 달리 프리미엄 금액(억원)
    var opt = s.options || {}, orad = opt.read || {};
    var oc = (typeof opt.foreign_call_eok === 'number') ? opt.foreign_call_eok : null;
    var op = (typeof opt.foreign_put_eok === 'number') ? opt.foreign_put_eok : null;
    var optBar = function (v) {
      if (v === null) return '';
      var w = Math.min(50, Math.abs(v) / 50 * 50).toFixed(1);   // ±50억을 반폭으로
      return v >= 0 ? '<i class="pos" style="left:50%;width:' + w + '%"></i>'
                    : '<i class="neg" style="right:50%;width:' + w + '%"></i>';
    };
    var optCard = '<div class="card opt-card">' +
      '<div class="block-title">코스피200 옵션 외국인 순매수 <span class="hint">억원</span></div>' +
      ((oc === null && op === null)
        ? '<div class="note">옵션 수급 데이터가 없습니다.</div>'
        : [['콜옵션', oc], ['풋옵션', op]].map(function (r) {
            var v = r[1];
            return '<div class="flow-row"><span class="who">' + r[0] + '</span>' +
              '<span class="flow-bar"><i style="left:50%;width:1px;background:var(--line)"></i>' + optBar(v) + '</span>' +
              '<span class="flow-val ' + (v === null ? '' : cls(v)) + '">' + (v === null ? '—' : signed(v, 0)) + '</span></div>';
          }).join('') +
          '<p class="opt-read ' + (orad.tag || 'turn') + '"><b>' + (orad.headline || '방향 확인 전') + '</b>' +
            (orad.detail ? ' — ' + orad.detail : '') + '</p>' +
          '<div class="hint">' + (opt.source || 'KB증권 공개 투자자별 매매동향') +
            ' · 장중 잠정치 · ±' + (orad.band || 5) + '억 미만은 중립</div>') +
      '</div>';

    var html = supplyOpinionHtml(s) + ftCardHtml() +
      '<div class="section-grid">' +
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
      optCard +
    '</div>';

    // 프로그램 매매 — 수급의 질 자동 판정 + 차익/비차익 가이드 (넓은 카드로 따로)
    html += '<div class="card prog-card">' +
      '<div class="block-title">프로그램 매매 (억원)</div>' +
      '<div class="prog-grid">' +
        (pj ? '<div class="prog-verdict ' + pj.kind + '">' +
          '<div class="pv-top"><span class="pv-title">⚙️ 프로그램 수급의 질 · ' + pj.title + '</span>' +
            triPill(pj.kind, pj.badge) + '</div>' +
          '<p class="pv-line">' + pj.line + '</p>' +
          '<div class="pv-base">코스피+코스닥 합계 차익 ' + supWon(pj.arb) + ' · 비차익 ' + supWon(pj.non) +
            ' · 방향 폭 ±' + SUP_PROG_BAND + '억 미만은 중립</div>' +
          '</div>' : '') +
        '<div class="prog-side">' +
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
          '<div class="hint" style="margin-top:8px">NAVER 금융 · 최신 확정 거래일</div>' +
        '</div>' +
      '</div>' +
    '</div>';

    // 일별 이력
    html += '<div class="card" style="margin-top:12px">' +
      '<div class="block-title">일별 수급 이력 (' + (s.history || []).length + '거래일 누적)</div>' +
      '<div id="supplyHistory"></div>' +
      '<div class="hint" style="margin-top:8px">수집할 때마다 하루씩 누적</div></div>';

    // 한계 안내 — 길어서 접어 둔다
    html += foldNote('수집 기준·한계', '<ul>' +
      (s.limits || []).map(function (t) { return '<li>' + t + '</li>'; }).join('') +
      '<li>수집 불가 항목은 추정치 없이 비움</li>' +
      '</ul>');

    $('#supplyBody').innerHTML = html;
    $('#supplyAsOf').textContent = '기준 ' + supplyStamp(s) + ' · 외국인/기관/개인 순매수';
    bindForeignTrend();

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
  /* ---- 유동성 탭: 오늘의 글로벌·국내 유동성 투자의견 요약 ---- */
  function liquidityOpinionHtml(d) {
    var L = (d || {}).liquidity || {};
    var t = L.temperature || {};
    var gScore = typeof t.score === 'number' ? t.score : 0;
    var ind = {};
    (L.indicators || []).forEach(function (x) { ind[x.key] = x; });
    var kr = {};
    (((d || {}).liquidity_kr || {}).items || []).forEach(function (x) { kr[x.key] = x; });
    var dep = kr.DEPOSIT, cre = kr.CREDIT, ratio = kr.CREDIT_RATIO, m2 = kr.M2;
    if (!ind.DXY && !ind.US10Y && !dep) return '';

    var jo = function (v) { return (v === null || v === undefined) ? '—' : (v / 10000).toFixed(1); };

    // 국내 자금 점수 (-100 ~ +100)
    var krScore = 0, krParts = 0;
    if (dep && typeof dep.change_pct === 'number') {
      krParts++;
      krScore += dep.change_pct > 1 ? 40 : (dep.change_pct > 0 ? 15 : (dep.change_pct > -1 ? -15 : -40));
    }
    if (cre && typeof cre.change_pct === 'number') {
      krParts++;
      krScore += cre.change_pct < -0.5 ? 20 : (cre.change_pct < 0 ? 10 : (cre.change_pct < 1.5 ? -10 : -30));
    }
    if (ratio && typeof ratio.value === 'number') {
      krParts++;
      krScore += ratio.value >= 30 ? -30 : (ratio.value >= 25 ? -10 : (ratio.value >= 20 ? 10 : 25));
    }
    var total = krParts ? gScore * 0.55 + krScore * 0.45 : gScore;
    var kind = total >= 15 ? 'buy' : (total <= -15 ? 'sell' : 'neutral');
    var verdict = kind === 'buy' ? '유동성 우호적' : (kind === 'sell' ? '유동성 경계' : '중립·혼조');

    // ① 글로벌 돈 사정
    var gTone = gScore >= 15 ? '넉넉한 편' : (gScore <= -15 ? '팍팍한 편' : '반반인 상태');
    var dxy = ind.DXY, us10 = ind.US10Y, vix = ind.VIX, fx = ind.USDKRW;
    var dxy20 = dxy && typeof dxy.change_20d === 'number' ? dxy.change_20d : null;
    var factors = [];
    if (dxy20 !== null) {
      factors.push(dxy20 > 0
        ? '달러 인덱스가 ' + fmt(dxy.value, 1) + '로 최근 20거래일 새 ' + dxy20.toFixed(1) + '% 올라 달러가 강해지고 있어요. 달러가 강하면 미국으로 돈이 모여 한국 같은 신흥국 증시로 오는 돈이 줄어들어요.'
        : '달러 인덱스가 ' + fmt(dxy.value, 1) + '로 최근 20거래일 새 ' + Math.abs(dxy20).toFixed(1) + '% 내려 달러가 약해졌어요. 달러가 약하면 신흥국으로 돈이 흘러가기 좋은 환경이에요.');
    }
    if (us10 && typeof us10.change_20d === 'number' && Math.abs(us10.change_20d) >= 0.05) {
      factors.push('미국 10년 금리는 ' + fmt(us10.value, 2) + '%로 ' + (us10.change_20d > 0 ? '올라' : '내려') +
        ' 돈을 빌리는 값이 ' + (us10.change_20d > 0 ? '비싸졌어요' : '싸졌어요') + '.');
    }
    if (vix) {
      factors.push('VIX(변동성)는 ' + fmt(vix.value, 2) + '로 ' + (vix.value >= 25 ? '높아 위험을 피하려는 분위기예요.'
        : (vix.value <= 15 ? '낮아 위험을 감수하려는 분위기예요.' : '보통 수준이에요.')));
    }
    var sent1 = '세계 돈 사정은 ' + gTone + '이에요.' + (factors.length ? ' ' + factors[0] : '');

    // ② 국내 증시 자금
    var sent2 = '';
    if (dep) {
      sent2 = '국내 증시에 대기 중인 돈(고객예탁금)은 ' + jo(dep.value) + '조원으로 ' +
        (typeof dep.change === 'number' ? (dep.change > 0 ? '최근 ' + Math.abs(dep.change / 10000).toFixed(1) + '조원 늘었어요.'
          : '최근 ' + Math.abs(dep.change / 10000).toFixed(1) + '조원 줄었어요.') : '집계되고 있어요.');
    }
    if (cre) {
      sent2 += ' 빚을 내서 산 주식(신용잔고)은 ' + jo(cre.value) + '조원으로 ' +
        (typeof cre.change_pct === 'number'
          ? (cre.change_pct < 0 ? '줄어 빚투 과열이 가라앉는 중이에요.' : '늘어 빚투가 다시 늘고 있어요.')
          : '집계되고 있어요.');
    }
    if (!sent2 && m2) {
      sent2 = '시중 통화량(M2)은 ' + fmt(m2.value, 1) + '조원으로 ' + (m2.change_pct > 0 ? '늘었어요.' : '줄었어요.');
    }

    // ③ 그래서 어떻게
    var tip = kind === 'buy'
      ? '돈이 마르지 않고 조금씩 풀리는 환경이에요. 다만 신용잔고 비율' + (ratio ? '(' + fmt(ratio.value, 1) + '%)' : '') +
        '이 더 높아지면 조정이 커질 수 있으니, ' + hl('빚을 늘리는 매매는 조심하세요', 'warn') + '.'
      : kind === 'sell'
        ? '돈이 조여드는 쪽이에요. ' + hl('주식 비중을 줄이고 현금·단기채', 'bear') + ' 쪽을 늘려 두는 걸 고려할 자리예요.'
        : '돈이 넉넉하지도 마르지도 않은 상태예요. 방향이 정해질 때까지 ' +
          hl('현금 비중을 남겨 두는 편', 'key') + '이 좋아요.';

    var bond = null;
    (((d || {}).bonds || {}).items || []).forEach(function (b) { if (b.key === 'US10Y') bond = b; });
    var us10bp = bond && typeof bond.bp === 'number' ? (bond.bp > 0 ? '+' : '') + fmt(bond.bp, 1) + 'bp' : '—';

    return '<div class="card supply-opinion liquidity-opinion ' + kind + '">' +
      '<div class="so-head">' +
      '<div><div class="vh-kicker">오늘의 글로벌·국내 유동성 투자의견 <span>기준 ' +
      stampForDate((((d || {}).liquidity_kr || {}).asof || '').replace(/-/g, ''), (d || {}).meta) + '</span></div>' +      '<div class="so-verdict">' + verdict + '</div></div>' +
      // 같은 말을 배지로 한 번 더 쓰지 않는다 — 판정은 제목·색으로 이미 분명하다.
      '<span class="liq-kind ' + kind + '">' + (kind === 'buy' ? '우호' : (kind === 'sell' ? '경계' : '중립')) + '</span>' +
      '</div>' +
      // 결론 한 줄 → 핵심 수치 2줄 → 긴 설명은 접어 둔다.
      '<p class="liq-line">' + tip + '</p>' +
      '<ul class="so-checks">' +
      '<li><b>① 글로벌</b><span>' +
      (dxy ? '달러 인덱스 ' + fmt(dxy.value, 1) + (dxy20 === null ? '' : ' (20일 ' + pct(dxy20, 1) + ')') : '') +
      (fx ? ' · 달러/원 ' + fmt(fx.value, 2) + '원 (' + pct(fx.change_pct, 1) + ')' : '') +
      (us10 ? ' · 미 10년 금리 ' + fmt(us10.value, 3) + '% (' + us10bp + ')' : '') +
      (vix ? ' · VIX ' + fmt(vix.value, 2) + ' (' + pct(vix.change_pct, 1) + ')' : '') +
      '</span></li>' +
      '<li><b>② 국내 자금</b><span>' +
      (dep ? '고객예탁금 ' + jo(dep.value) + '조원 (' + pct(dep.change_pct, 2) + ')' : '') +
      (cre ? ' · 신용잔고 ' + jo(cre.value) + '조원 (' + pct(cre.change_pct, 2) + ')' : '') +
      (ratio ? ' · 신용잔고/예탁금 ' + fmt(ratio.value, 1) + '% ' +
        (ratio.value >= 30 ? '(빚투 과열 주의)' : (ratio.value >= 25 ? '(조금 높은 편)' : '(양호)')) : '') +
      (m2 ? ' · M2 ' + fmt(m2.value, 1) + '조원 (' + pct(m2.change_pct, 2) + ', 전월)' : '') +
      '</span></li>' +
      '</ul>' +
      '<details class="liq-why"><summary>왜 지금 이런 판단인가 — 문장으로 보기</summary>' +
      '<p class="so-summary">' + sent1 + ' ' + sent2 + '</p></details>' +
      '</div>';
  }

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
      return '<div class="card liq-ind">' +
        '<div class="card-top"><span class="card-name">' + x.name + '</span><span class="card-sym">' + x.symbol + '</span></div>' +
        '<div class="price-row"><span class="price">' + fmt(x.value, x.digits === undefined ? 2 : x.digits) +
        '<small class="unit">' + x.unit + '</small></span>' +
        '<span class="chg ' + cls(isRate ? x.change : x.change_pct) + '">' +
        (isRate ? (x.change === null || x.change === undefined ? '—' : signed(x.change, 3) + '%p') : pct(x.change_pct)) +
        '</span></div>' +
        sparkline(x.spark, cls(x.change_20d) === 'up' ? cssVar('--up') : cssVar('--down'), 32) +
        '<div class="liq-meta"><span>20일 변화</span><b class="' + cls(x.change_20d) + '">' + chgTxt + '</b></div>' +
        '</div>';
    }).join('');

    $('#liquidityBody').innerHTML =
      liquidityOpinionHtml(STATE.data) +
      '<div class="card liq-temp">' + gauge + '</div>' +
      '<div class="grid-cards liq-grid">' + cards + '</div>' +
      foldNote('유동성 온도 산식', L.note) +
      krLiquidityHtml() +
      '<div id="krrHost" style="margin-top:12px">' + krrCardHtml() + '</div>' +
      '<details class="liq-bonds"><summary>주요국 국채금리 · 금리차 해석 보기</summary>' +
      '<div class="card">' + bondsHtml() + '</div></details>';
    drawKrLiquidityChart();
    krrLoad();
    bindKrr();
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
        '<div class="liq-meta"><span>' + freq + '</span><b>' +
        (x.unit === '억원' ? fmt(x.value, 0) + '억원' : '') + '</b></div>' +
        (x.derived ? '<div class="hint" style="margin-top:6px">' + x.derived + '</div>' : '') +
        '</div>';
    }).join('');

    var hasChart = items.some(function (x) { return x.key === 'DEPOSIT' || x.key === 'CREDIT'; });
    return '<div class="block-title" style="margin-top:18px">국내 증시 유동성 <span class="hint" style="font-weight:400">' +
        '고객예탁금·신용잔고(네이버 증시자금동향) · M2(한국은행 ECOS)</span></div>' +
      '<div class="grid-cards kr-liq-grid">' + cards + '</div>' +
      (hasChart ? '<div class="card" style="margin-top:12px"><div class="block-title">고객예탁금 · 신용잔고 추이' +
        ' <span class="hint" style="font-weight:400">단위 조원 · 최근 60영업일</span></div>' +
        '<div id="krLiqChart" style="height:210px"></div></div>' : '') +
      foldNote('국내 유동성 기준·한계', (K.note || '') +
        ((K.limits || []).length ? '<ul>' + K.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : ''));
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

  /* ================================================================ 시총 대비 예탁금·신용잔고
     국내 증시 유동성을 '시가총액 대비 비중(%)'으로 보는 시계열.
     · 자료: data/liquidity_ratio.json (일별 예탁금·신용잔고·코스피+코스닥 시총, 억원)
     · 화면에서만 일·주·월·분기·연으로 묶는다(기간 말 값 기준).
     · 분모인 시가총액은 실제 종목별 시가총액 합계다(지수 등락률 역산이 아님). */

  var KRR_PERIODS = [
    { id: 'daily', label: '일', desc: '거래일' },
    { id: 'weekly', label: '주', desc: '주 마지막 거래일' },
    { id: 'monthly', label: '월', desc: '월 마지막 거래일' },
    { id: 'quarterly', label: '분기', desc: '분기 마지막 거래일' },
    { id: 'yearly', label: '연', desc: '연 마지막 거래일' }
  ];
  var KRR_LIMIT = { daily: 500, weekly: 260, monthly: 120, quarterly: 60, yearly: 9999 };

  function krrPeriodLabel(id) {
    for (var i = 0; i < KRR_PERIODS.length; i++) if (KRR_PERIODS[i].id === id) return KRR_PERIODS[i];
    return KRR_PERIODS[0];
  }

  /* 일별 원자료 → 비중(%)까지 계산한 배열. 단위는 모두 조원. */
  function krrRows() {
    var K = STATE.krr;
    if (!K || !K.series || !K.series.dates) return [];
    var s = K.series, out = [];
    for (var i = 0; i < s.dates.length; i++) {
      var d = String(s.dates[i] || ''), dep = s.deposit[i], cre = s.credit[i], cap = s.mcap[i];
      if (d.length !== 8 || !cap || cap <= 0) continue;
      var depJ = dep / 10000, creJ = cre / 10000, capJ = cap / 10000;
      out.push({
        d: d, dep: depJ, cre: creJ, mc: capJ,
        dr: depJ / capJ * 100, cr: creJ / capJ * 100
      });
    }
    return out;
  }

  /* 같은 주·월·분기·연에 속한 날들을 묶고 '기간 마지막 거래일' 값을 남긴다. */
  function krrKey(d, period) {
    if (period === 'daily') return d;
    if (period === 'monthly') return d.slice(0, 6);
    if (period === 'quarterly') return d.slice(0, 4) + 'Q' + (Math.floor((Number(d.slice(4, 6)) - 1) / 3) + 1);
    if (period === 'yearly') return d.slice(0, 4);
    // 주: 목요일이 속한 해의 ISO 주차(연말·연초 주가 겹치지 않게)
    var dt = new Date(Number(d.slice(0, 4)), Number(d.slice(4, 6)) - 1, Number(d.slice(6, 8)));
    var t = new Date(dt.getTime());
    t.setDate(t.getDate() + 4 - (t.getDay() || 7));
    var y = t.getFullYear();
    var wk = Math.ceil(((t - new Date(y, 0, 1)) / 86400000 + 1) / 7);
    return y + 'W' + (wk < 10 ? '0' : '') + wk;
  }

  function krrAggregate(rows, period) {
    var out = [], lastKey = null;
    for (var i = 0; i < rows.length; i++) {
      var k = krrKey(rows[i].d, period);
      if (k === lastKey) out[out.length - 1] = rows[i];       // 같은 기간이면 마지막 값으로 교체
      else { out.push(rows[i]); lastKey = k; }
    }
    return out;
  }

  function krrDateLabel(d, period, narrow) {
    // 좁은 화면의 축 눈금은 연도를 두 자리로 줄여 겹치지 않게 한다.
    var y4 = narrow ? d.slice(2, 4) : d.slice(0, 4);
    if (period === 'yearly') return d.slice(0, 4);
    if (period === 'quarterly' || period === 'monthly') return y4 + '.' + d.slice(4, 6);
    return y4 + '.' + d.slice(4, 6) + '.' + d.slice(6, 8);
  }

  function krrNum(v, digits) { return fmt(v, digits === undefined ? 2 : digits); }

  function krrRange(vals) {
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    if (!isFinite(mn) || !isFinite(mx)) return [0, 1];
    if (mx - mn < 0.12) { var mid = (mn + mx) / 2; mn = mid - 0.06; mx = mid + 0.06; }
    var pad = (mx - mn) * 0.12;
    return [Math.max(0, mn - pad * 0.6), mx + pad];
  }

  /* 화면 폭에 맞춘 SVG 좌표계 — 뷰박스 비율을 실제 크기와 같게 두어 글자가 눌리지 않게 한다. */
  function krrChartW() {
    var w = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth : 1280;
    return w <= 640 ? 400 : 760;
  }

  /* 이중 축 SVG — 왼쪽 축 예탁금 비중, 오른쪽 축 신용잔고 비중. */
  function krrSvg(pts, period) {
    if (pts.length < 2) return '<div class="note">표시할 시계열이 부족합니다.</div>';
    var W = krrChartW(), H = W <= 640 ? 210 : 250, L = 46, R = 50, T = 16, B = 28;
    STATE.krrW = W; STATE.krrH = H;
    var n = pts.length;
    var a = pts.map(function (p) { return p.dr; });
    var b = pts.map(function (p) { return p.cr; });
    var ra = krrRange(a), rb = krrRange(b);
    var x = function (i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); };
    var ya = function (v) { return T + (H - T - B) * (1 - (v - ra[0]) / (ra[1] - ra[0])); };
    var yb = function (v) { return T + (H - T - B) * (1 - (v - rb[0]) / (rb[1] - rb[0])); };

    var grid = '', g, gy, va, vb;
    for (g = 0; g <= 3; g++) {
      gy = T + (H - T - B) * g / 3;
      va = ra[1] - (ra[1] - ra[0]) * g / 3;
      vb = rb[1] - (rb[1] - rb[0]) * g / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>' +
        '<text x="' + (L - 7) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="end" class="krr-axis acc">' + va.toFixed(2) + '</text>' +
        '<text x="' + (W - R + 7) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="start" class="krr-axis warn">' + vb.toFixed(2) + '</text>';
    }

    var lineA = '', lineB = '';
    for (var i = 0; i < n; i++) {
      lineA += (i ? ' ' : '') + x(i).toFixed(1) + ',' + ya(a[i]).toFixed(1);
      lineB += (i ? ' ' : '') + x(i).toFixed(1) + ',' + yb(b[i]).toFixed(1);
    }

    // x축 눈금 4~5개 — 처음·끝은 살리고 가운데를 고르게.
    var narrow = W <= 640;
    var ticks = [], tn = Math.min(narrow ? 3 : 5, n), ti;
    for (ti = 0; ti < tn; ti++) ticks.push(Math.round((n - 1) * ti / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = x(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".55"/>' +
        '<text x="' + tx + '" y="' + (H - B + 17) + '" text-anchor="middle" class="krr-axis">' +
        krrDateLabel(pts[idx].d, period, narrow) + '</text>';
    }).join('');

    var lastI = n - 1;
    var dots = '<circle class="krr-last acc" cx="' + x(lastI).toFixed(1) + '" cy="' + ya(a[lastI]).toFixed(1) + '" r="3.6"/>' +
      '<circle class="krr-last warn" cx="' + x(lastI).toFixed(1) + '" cy="' + yb(b[lastI]).toFixed(1) + '" r="3.6"/>';

    return '<svg class="krr-chart" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" ' +
        'aria-label="시가총액 대비 고객예탁금·신용잔고 비중 추이">' +
      grid +
      '<polyline class="krr-line acc" points="' + lineA + '"/>' +
      '<polyline class="krr-line warn" points="' + lineB + '"/>' +
      xlab + dots +
      '<line class="krr-cross" x1="0" y1="' + T + '" x2="0" y2="' + (H - B) + '" stroke="var(--text-faint)" ' +
        'stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      '<circle class="krr-hdot acc" cx="0" cy="0" r="3.4" opacity="0"/>' +
      '<circle class="krr-hdot warn" cx="0" cy="0" r="3.4" opacity="0"/>' +
      '<rect class="krr-hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) + '" height="' + (H - T - B) +
        '" fill="transparent"/>' +
      '</svg>';
  }

  function krrKpiHtml(pts, period) {
    if (!pts.length) return '';
    var last = pts[pts.length - 1], prev = pts.length > 1 ? pts[pts.length - 2] : null;
    var dA = prev ? last.dr - prev.dr : null;
    var dB = prev ? last.cr - prev.cr : null;
    var per = krrPeriodLabel(period);
    function card(kind, name, val, chg, sub) {
      return '<div class="krr-kpi ' + kind + '">' +
        '<div class="krr-kpi-top"><i class="krr-dot ' + kind + '"></i><span>' + name + '</span></div>' +
        '<div class="krr-kpi-val">' + krrNum(val, 2) + '<small>%</small>' +
        (chg === null ? '' : '<em class="' + cls(chg) + '">' + (chg > 0 ? '+' : '') + krrNum(chg, 2) + '%p</em>') +
        '</div>' +
        '<div class="krr-kpi-sub">' + sub + '</div></div>';
    }
    var sub = function (v) {
      return '예탁금 ' + krrNum(v.dep, 1) + '조 · 시총 ' + krrNum(v.mc, 0) + '조 · ' + krrDateLabel(v.d, 'daily');
    };
    var prevWord = period === 'daily' ? '전일' : (period === 'weekly' ? '전주' : (period === 'monthly' ? '전월'
      : (period === 'quarterly' ? '전분기' : '전년')));
    return '<div class="krr-kpis">' +
      card('acc', '시총 대비 고객예탁금', last.dr, dA, sub(last)) +
      card('warn', '시총 대비 신용잔고', last.cr, dB,
        '신용 ' + krrNum(last.cre, 1) + '조 · ' + prevWord + ' 대비') +
      '</div>';
  }

  function krrStatLine(name, kind, pts) {
    var vals = pts.map(function (p) { return kind === 'acc' ? p.dr : p.cr; });
    var mx = Math.max.apply(null, vals), mn = Math.min.apply(null, vals);
    return '<span class="krr-legend-item"><i class="krr-dot ' + kind + '"></i>' + name +
      ' <b>' + krrNum(vals[vals.length - 1], 2) + '%</b>' +
      '<em>최고 ' + krrNum(mx, 2) + '% · 최저 ' + krrNum(mn, 2) + '%</em></span>';
  }

  function krrTableHtml(pts, period, total) {
    // 좁은 화면에서는 카드형으로 펼쳐지므로 줄 수를 줄인다.
    var cap = krrChartW() <= 640 ? 12 : 40;
    var rows = pts.slice(-cap).reverse();
    var body = rows.map(function (p, i) {
      var chg = i < rows.length - 1 ? p.dr - rows[i + 1].dr : null;
      return '<tr>' +
        '<td class="krr-d">' + krrDateLabel(p.d, period) + '</td>' +
        '<td>' + krrNum(p.dep, 1) + '</td>' +
        '<td>' + krrNum(p.cre, 1) + '</td>' +
        '<td>' + krrNum(p.mc, 0) + '</td>' +
        '<td class="' + (chg === null ? '' : cls(chg)) + '"><b>' + krrNum(p.dr, 2) + '</b>' +
        (chg === null ? '' : '<small>' + (chg > 0 ? '+' : '') + krrNum(chg, 2) + 'p</small>') + '</td>' +
        '<td>' + krrNum(p.cr, 2) + '</td>' +
        '</tr>';
    }).join('');
    return '<div class="table-wrap"><table class="krr-table">' +
      '<thead><tr><th>기준일</th><th>예탁금(조)</th><th>신용(조)</th><th>시총(조)</th>' +
      '<th>예탁금/시총</th><th>신용/시총</th></tr></thead>' +
      '<tbody>' + body + '</tbody></table></div>' +
      '<div class="hint">최근 ' + rows.length + '개 표시 (현재 화면 ' + total + '개 · 전체 ' +
        (STATE.krr ? (STATE.krr.count || 0) : 0) + '거래일)</div>';
  }

  /* 시총 대비 비중 차트의 해석 — 고른 주기의 표시 구간에서 평균·최근 변화·두 선의 격차를 계산한다. */
  var KRR_RECENT = { daily: 20, weekly: 12, monthly: 12, quarterly: 8, yearly: 5 };
  var KRR_UNIT = { daily: '거래일', weekly: '주', monthly: '개월', quarterly: '분기', yearly: '년' };

  function krrInsightHtml(shown, period) {
    if (!shown || shown.length < 3) return '';
    var n = shown.length, last = shown[n - 1];
    var unit = KRR_UNIT[period] || '구간';
    var recentN = Math.min(n - 1, KRR_RECENT[period] || 12);
    var prev = shown[n - 1 - recentN];
    var drAvg = ciAvg(shown, 'dr'), crAvg = ciAvg(shown, 'cr');
    var drMM = ciMinMax(shown, 'dr'), crMM = ciMinMax(shown, 'cr');
    var drChg = prev ? last.dr - prev.dr : null;
    var crChg = prev ? last.cr - prev.cr : null;
    var gap = last.dr - last.cr;
    var gapChg = prev ? gap - (prev.dr - prev.cr) : null;
    var drPos = ciWhere(last.dr, drMM[0], drMM[1]);
    var crPos = ciWhere(last.cr, crMM[0], crMM[1]);
    var step = Math.max(0.01, (crMM[1] - crMM[0]) * 0.05);      // 주기별로 '의미 있는 변화' 크기

    var tone = 'neutral', tag = '중립';
    if (crChg !== null && crChg > step && last.cr >= crAvg) { tone = 'warn'; tag = '신용 과열 경계'; }
    else if (crChg !== null && crChg < -step) { tone = 'good'; tag = '빚투 청산'; }
    else if (drAvg !== null && last.dr >= drAvg * 1.03 && gapChg !== null && gapChg > 0) { tone = 'good'; tag = '대기 자금 여유'; }
    else if (drAvg !== null && last.dr <= drAvg * 0.97 && gapChg !== null && gapChg < 0) { tone = 'warn'; tag = '대기 자금 얇음'; }

    var drVsAvg = drAvg === null ? null : last.dr - drAvg;
    var drWord = drPos === null ? '' : (drPos < 0.34 ? '기간 최저 쪽' : (drPos > 0.66 ? '기간 최고 쪽' : '기간 중간 정도'));
    var drSay = drPos === null ? '' : (drPos < 0.35
      ? '대기 자금이 얇아 지수가 밀릴 때 받아 줄 여력이 크지 않습니다.'
      : (drPos > 0.65 ? '대기 자금이 두터워 하락을 받아 줄 여유가 있습니다.'
        : '대기 자금은 평균 정도로, 수급이 한쪽으로 쏠린 상태는 아닙니다.'));
    drSay = hlPhrase(hlPhrase(drSay, '받아 줄 여력이 크지 않습니다', 'bear'), '하락을 받아 줄 여유가 있습니다', 'bull');
    var line1 = '시총 대비 예탁금 <b>' + krrNum(last.dr, 2) + '%</b> — 표시 구간 평균 ' +
      krrNum(drAvg, 2) + '%보다 ' + (drVsAvg === null ? '—' : Math.abs(drVsAvg).toFixed(2) + '%p ' +
        (drVsAvg >= 0 ? '높음' : '낮음')) +
      (drWord ? ' · ' + drWord : '') + (drChg === null ? '' : ' · 최근 ' + recentN + unit + ' ' + ciSigned(drChg)) +
      '. ' + drSay;

    var crSay = crChg === null ? '신용잔고 변화를 계산할 표본이 부족합니다.' : (crChg > step
      ? (last.cr >= crAvg ? '빚을 내 산 주식이 늘어 반대매매(강제 청산) 위험이 커지는 쪽입니다.'
        : '신용이 다시 늘고 있지만 아직 평균보다 낮아 과열로 단정하기는 이릅니다.')
      : (crChg < -step ? '빚투가 줄어 반대매매 압력이 완화되는 쪽입니다.'
        : '신용 비중은 큰 변화 없이 안정적입니다.'));
    crSay = hlPhrase(hlPhrase(crSay, '반대매매(강제 청산) 위험이 커지는 쪽', 'bear'),
      '반대매매 압력이 완화되는 쪽', 'bull');
    var line2 = '시총 대비 신용잔고 <b>' + krrNum(last.cr, 2) + '%</b> — ' +
      (ciWhere(last.cr, crMM[0], crMM[1]) === null ? '' : (crPos > 0.66 ? '기간 최고 쪽 · ' : (crPos < 0.34 ? '기간 최저 쪽 · ' : ''))) +
      (crChg === null ? '변화 —' : '최근 ' + recentN + unit + ' ' + ciSigned(crChg)) + '. ' + crSay;

    var gapSay = gapChg === null ? '두 선의 격차 변화를 계산할 표본이 부족합니다.' : (gapChg > step
      ? ((drChg !== null && drChg > 0 && crChg !== null && crChg <= 0)
        ? '예탁금이 늘고 신용이 줄어 수급 탄력이 살아나는 신호 — 지수가 밀릴 때 매수 여력이 된다는 뜻입니다.'
        : '현금이 신용보다 빨리 쌓여 수급 탄력이 살아나는 신호 — 지수가 밀릴 때 매수 여력이 된다는 뜻입니다.')
      : (gapChg < -step
        ? ((drChg !== null && drChg < 0 && crChg !== null && crChg >= 0)
          ? '신용이 늘고 예탁금이 줄어 완충 여력이 빠르게 줄어드는 구도 — 상승이 과열되면 조정 폭이 커질 수 있습니다.'
          : ((drChg !== null && drChg < 0 && (crChg === null || crChg < 0))
            ? '예탁금이 신용보다 더 빠지고 있어 완충 여력이 줄어드는 구도 — 반등이 나와도 오래가기 어려울 수 있습니다.'
            : '신용이 예탁금보다 빨리 늘어 완충 여력이 줄어드는 구도 — 상승이 과열되면 조정 폭이 커질 수 있습니다.'))
        : '두 선이 나란히 움직여 수급 구조에 큰 변화가 없는 구간입니다.'));
    gapSay = hlPhrase(hlPhrase(gapSay, '수급 탄력이 살아나는 신호', 'bull'),
      '완충 여력이 줄어드는 구도', 'warn');
    var line3 = '예탁금−신용 격차 <b>' + krrNum(gap, 2) + '%p</b> — ' +
      (gapChg === null ? '변화 —' : '최근 ' + recentN + unit + ' ' + ciSigned(gapChg)) + '. ' + gapSay;

    return ciHtml({
      title: '이 차트가 말하는 의미', tag: tag, tone: tone,
      rows: [{ label: '대기 자금', text: line1 }, { label: '신용 위험', text: line2 }, { label: '수급 탄력', text: line3 }],
      foot: '표시 구간 ' + krrDateLabel(shown[0].d, period) + '~' + krrDateLabel(last.d, period) + ' (' + n + unit +
        ') · 평균은 이 구간 기준 · 분모는 코스피·코스닥 시가총액 합계'
    });
  }

  function krrCardHtml() {
    var K = STATE.krr;
    if (!K) {
      return '<div class="card krr-card"><div class="block-title">시가총액 대비 고객예탁금·신용잔고 비중</div>' +
        '<div class="note">시계열(data/liquidity_ratio.json)을 불러오는 중입니다.</div></div>';
    }
    var all = krrRows();
    if (!all.length) {
      return '<div class="card krr-card"><div class="block-title">시가총액 대비 고객예탁금·신용잔고 비중</div>' +
        '<div class="note">시총 대비 비중 시계열을 만들지 못했습니다. (원천: 네이버 증시자금동향 · 한국거래소 전종목 시세)</div></div>';
    }
    var period = STATE.krrPeriod || 'daily';
    var per = krrPeriodLabel(period);
    var agg = krrAggregate(all, period);
    var shown = agg.slice(-KRR_LIMIT[period]);
    var first = shown[0], lastS = shown[shown.length - 1];

    var seg = KRR_PERIODS.map(function (p) {
      return '<button class="krr-seg-btn' + (p.id === period ? ' on' : '') + '" role="tab" data-krr="' + p.id +
        '" aria-selected="' + (p.id === period ? 'true' : 'false') + '" title="' + p.desc + '">' + p.label + '</button>';
    }).join('');

    return '<div class="card krr-card">' +
      '<div class="krr-head">' +
      '<div class="block-title">시가총액 대비 고객예탁금·신용잔고 비중' +
      ' <span class="hint" style="font-weight:400">단위 % · ' + krrDateLabel(first.d, period) + ' ~ ' +
      krrDateLabel(lastS.d, period) + ' · 기간 말 잔고/종가 기준</span></div>' +
      '<div class="krr-seg" role="tablist" aria-label="집계 주기">' + seg + '</div>' +
      '</div>' +
      krrKpiHtml(agg, period) +
      '<div class="krr-chart-wrap">' +
      krrSvg(shown, period) +
      '<div class="krr-tip" hidden></div>' +
      '</div>' +
      krrInsightHtml(shown, period) +
      '<div class="krr-legend">' +
      krrStatLine('예탁금/시총', 'acc', shown) +
      krrStatLine('신용/시총', 'warn', shown) +
      '</div>' +
      krrTableHtml(shown, period, shown.length) +
      foldNote('시총 대비 비중 기준·한계',
        (K.note || '') +
        '<p class="krr-basis">분모(시총) : ' + (K.mcap_basis || '코스피·코스닥 시가총액 합계') + '</p>' +
        ((K.limits || []).length ? '<ul>' + K.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '')) +
      '</div>';
  }

  /* 카드만 다시 그린다(주기 전환·데이터 도착). */
  function krrRenderHost() {
    var host = $('#krrHost');
    if (!host) return;
    host.innerHTML = krrCardHtml();
    bindKrr();
  }

  function krrLoad() {
    // 수집 결과(market_data.json)에 시계열이 함께 실려 오면 그것을 쓰고, 없으면 파일을 한 번 받는다.
    if (!STATE.krr && STATE.data && STATE.data.liquidity_ratio) {
      STATE.krr = STATE.data.liquidity_ratio;
      krrRenderHost();
      return;
    }
    if (STATE.krr || STATE.krrLoading) return;
    STATE.krrLoading = true;
    fetch('data/liquidity_ratio.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { STATE.krr = d || null; STATE.krrLoading = false; krrRenderHost(); })
      .catch(function () { STATE.krrLoading = false; });
  }

  /* 주기 전환 + 차트 크로스헤어. */
  function bindKrr() {
    var host = $('#krrHost');
    if (!host) return;
    var btns = host.querySelectorAll('[data-krr]');
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.krrPeriod = btn.getAttribute('data-krr');
          krrRenderHost();
        });
      })(btns[i]);
    }
    var svg = host.querySelector('.krr-chart');
    if (!svg) return;
    var tip = host.querySelector('.krr-tip');
    var cross = svg.querySelector('.krr-cross');
    var dotA = svg.querySelector('.krr-hdot.acc');
    var dotB = svg.querySelector('.krr-hdot.warn');
    var lineA = svg.querySelector('.krr-line.acc');
    var lineB = svg.querySelector('.krr-line.warn');
    if (!cross || !dotA || !dotB || !lineA || !lineB) return;
    var W = STATE.krrW || krrChartW(), H = STATE.krrH || 250, L = 46, R = 50, T = 16, B = 28;
    var all = krrRows();
    var period = STATE.krrPeriod || 'daily';
    var pts = krrAggregate(all, period).slice(-KRR_LIMIT[period]);
    var n = pts.length;
    if (n < 2) return;
    var px = function (idx) { return L + (W - L - R) * idx / (n - 1); };

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * W;
      var idx = Math.round((vx - L) / (W - L - R) * (n - 1));
      idx = Math.max(0, Math.min(n - 1, idx));
      var p = pts[idx];
      var pa = lineA.points.getItem(idx), pb = lineB.points.getItem(idx);
      var x = px(idx).toFixed(1);
      cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('opacity', '1');
      dotA.setAttribute('cx', x); dotA.setAttribute('cy', pa.y.toFixed(1)); dotA.setAttribute('opacity', '1');
      dotB.setAttribute('cx', x); dotB.setAttribute('cy', pb.y.toFixed(1)); dotB.setAttribute('opacity', '1');
      if (tip) {
        tip.hidden = false;
        tip.innerHTML = '<b>' + krrDateLabel(p.d, period) + '</b>' +
          '<span class="acc">예탁금/시총 <b>' + krrNum(p.dr, 2) + '%</b></span>' +
          '<span class="warn">신용/시총 <b>' + krrNum(p.cr, 2) + '%</b></span>' +
          '<span class="dim">예탁금 ' + krrNum(p.dep, 1) + '조 · 신용 ' + krrNum(p.cre, 1) + '조 · 시총 ' + krrNum(p.mc, 0) + '조</span>';
        var left = px(idx) / W * rect.width;
        left = Math.max(70, Math.min(rect.width - 70, left));
        tip.style.left = left + 'px';
      }
    }
    function leave() {
      cross.setAttribute('opacity', '0');
      dotA.setAttribute('opacity', '0');
      dotB.setAttribute('opacity', '0');
      if (tip) tip.hidden = true;
    }
    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  /* ================================================================ 한·미 금리·물가·유가·시총 장기 시계열
     채권 탭 — 다섯 변수를 한 그래프에 겹쳐 본다.
       · 왼쪽 % 축 : 국고채 10년(%) + 미국 국채 30년(%) + 소비자물가 상승률(%)
       · 오른쪽 축 : 국내 시가총액(조원, 영역) · WTI 유가($/배럴, 선)
     · 자료: data/macro_series.json (2002-05~월별 / 최근 3년 일별)
     · 일·주·월·연 네 단위로 묶어 본다. 물가는 월 1회 발표 지표라 일·주에서는 직전 발표치를 유지한다. */

  var MX_PERIODS = [
    { id: 'daily', label: '일', desc: '거래일 값' },
    { id: 'weekly', label: '주', desc: '그 주 마지막 거래일' },
    { id: 'monthly', label: '월', desc: '금리·물가·유가 월평균 · 시총 월 마지막 거래일' },
    { id: 'yearly', label: '연', desc: '금리·물가·유가 연평균 · 시총 연말' }
  ];
  var MX_LIMIT = { daily: 260, weekly: 156, monthly: 9999, yearly: 9999 };
  var MX_TABLE = { daily: 30, weekly: 26, monthly: 36, yearly: 9999 };
  var MX_DEFS = [
    { k: 'yield10', name: '국고채 10년', short: '금리', unit: '%', axis: 'pct', digits: 2 },
    { k: 'us30', name: '미국 30년', short: '미30년', unit: '%', axis: 'pct', digits: 2 },
    { k: 'cpi_yoy', name: '소비자물가', short: '물가', unit: '%', axis: 'pct', digits: 2 },
    { k: 'wti', name: 'WTI 유가', short: '유가', unit: '$', axis: 'wti', digits: 2 },
    { k: 'mcap', name: '국내 시가총액', short: '시총', unit: '조', axis: 'mcap', digits: 0 }
  ];

  /* 계열 키 → 한 글자 행 키. 예전 코드가 yield10→y, cpi_yoy→c, wti→w, mcap→m 로 삼항 연산을
     이어 붙였는데, 계열이 다섯이 되면서 한 곳(mxKey)에서만 관리한다. */
  var MX_ROWKEY = { yield10: 'y', us30: 'u', cpi_yoy: 'c', wti: 'w', mcap: 'm' };
  function mxKey(k) { return MX_ROWKEY[k] || 'y'; }

  function mxDef(k) {
    for (var i = 0; i < MX_DEFS.length; i++) if (MX_DEFS[i].k === k) return MX_DEFS[i];
    return MX_DEFS[0];
  }

  function mxPeriodMeta(id) {
    for (var i = 0; i < MX_PERIODS.length; i++) if (MX_PERIODS[i].id === id) return MX_PERIODS[i];
    return MX_PERIODS[2];
  }

  function mxNum(v, d) { return (v === null || v === undefined) ? '—' : fmt(v, d); }

  /* 기간별 행 만들기 — 모든 행은 {d:'YYYYMMDD', y, u, c, w, m} (없는 값은 null). */
  function mxRows(period) {
    var M = STATE.mx || {};
    var out = [], i, r;
    if (period === 'daily' || period === 'weekly') {
      var d = M.daily || {}, dates = d.dates || [];
      for (i = 0; i < dates.length; i++) {
        r = { d: String(dates[i]).replace(/-/g, ''), y: d.yield10[i], u: (d.us30 || [])[i], c: d.cpi_yoy[i], w: d.wti[i], m: d.mcap[i] };
        if (r.y === null && r.u === null && r.c === null && r.w === null && r.m === null) continue;
        out.push(r);
      }
      if (period === 'weekly') {
        var wout = [], lastKey = null;
        for (i = 0; i < out.length; i++) {
          var k = krrKey(out[i].d, 'weekly');
          if (k === lastKey) wout[wout.length - 1] = out[i];
          else { wout.push(out[i]); lastKey = k; }
        }
        out = wout;
      }
      return out;
    }
    var s = M.series || {};
    if (period === 'yearly') {
      var years = [], by = {};
      (s.months || []).forEach(function (mo, j) {
        var y = String(mo).slice(0, 4);
        var row = { d: y + '0101', y: s.yield10[j], u: (s.us30 || [])[j], c: s.cpi_yoy[j], w: s.wti[j], m: s.mcap[j] };
        if (!by[y]) { by[y] = { d: y + '0101', ys: [], us: [], cs: [], ws: [], m: null }; years.push(y); }
        var b = by[y];
        if (row.y !== null && row.y !== undefined) b.ys.push(row.y);
        if (row.u !== null && row.u !== undefined) b.us.push(row.u);
        if (row.c !== null && row.c !== undefined) b.cs.push(row.c);
        if (row.w !== null && row.w !== undefined) b.ws.push(row.w);
        if (row.m !== null && row.m !== undefined) b.m = row.m;      // 연말 = 그 해 마지막 달 값
      });
      var avg = function (a) { return a.length ? Math.round(a.reduce(function (x, y2) { return x + y2; }, 0) / a.length * 100) / 100 : null; };
      return years.map(function (y) {
        var b = by[y];
        return { d: b.d, y: avg(b.ys), u: avg(b.us), c: avg(b.cs), w: avg(b.ws), m: b.m };
      });
    }
    (s.months || []).forEach(function (mo, j) {
      r = { d: String(mo).replace(/-/g, '') + '01', y: s.yield10[j], u: (s.us30 || [])[j], c: s.cpi_yoy[j], w: s.wti[j], m: s.mcap[j] };
      if (r.y === null && r.u === null && r.c === null && r.w === null && r.m === null) return;
      out.push(r);
    });
    return out;
  }

  function mxLabel(d, period, narrow) {
    if (period === 'yearly') return d.slice(0, 4);
    if (period === 'monthly') return (narrow ? d.slice(2, 4) : d.slice(0, 4)) + '.' + d.slice(4, 6);
    return (narrow ? d.slice(2, 4) : d.slice(0, 4)) + '.' + d.slice(4, 6) + '.' + d.slice(6, 8);
  }

  function mxChartW() {
    var w = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth : 1280;
    return w <= 640 ? 400 : 780;
  }

  function mxOn(k) { return !(STATE.mxOff && STATE.mxOff[k]); }

  function mxRange(vals) {
    var got = vals.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    if (!got.length) return [0, 1];
    var mn = Math.min.apply(null, got), mx = Math.max.apply(null, got);
    if (mx - mn < 0.2) { var mid = (mn + mx) / 2; mn = mid - 0.1; mx = mid + 0.1; }
    var pad = (mx - mn) * 0.1;
    return [Math.max(0, mn - pad), mx + pad];
  }

  function mxRange0(vals) {
    var got = vals.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    var mx = got.length ? Math.max.apply(null, got) : 1;
    return [0, mx * 1.08];
  }

  /* 선 하나를 그리는 path — 값이 없는 구간은 끊고 다음 값부터 새로 긋는다. */
  function mxPath(vals, px, py) {
    var out = '', pen = false;
    for (var i = 0; i < vals.length; i++) {
      var v = vals[i];
      if (v === null || v === undefined) { pen = false; continue; }
      out += (pen ? 'L' : 'M') + px(i).toFixed(1) + ',' + py(v).toFixed(1);
      pen = true;
    }
    return out;
  }

  function mxAreaPath(vals, px, py, baseY) {
    var first = -1, last = -1, i;
    for (i = 0; i < vals.length; i++) if (vals[i] !== null && vals[i] !== undefined) { if (first < 0) first = i; last = i; }
    if (first < 0) return '';
    var d = 'M' + px(first).toFixed(1) + ',' + baseY.toFixed(1);
    for (i = first; i <= last; i++) {
      var v = vals[i];
      if (v === null || v === undefined) continue;
      d += 'L' + px(i).toFixed(1) + ',' + py(v).toFixed(1);
    }
    d += 'L' + px(last).toFixed(1) + ',' + baseY.toFixed(1) + 'Z';
    return d;
  }

  function mxSvg(rows, period) {
    if (!rows || rows.length < 2) return '<div class="note">표시할 시계열이 부족합니다.</div>';
    var W = mxChartW(), H = W <= 640 ? 240 : 280;
    var narrow = W <= 640;
    var L = narrow ? 34 : 40, R = narrow ? 62 : 74, T = 14, B = 24;
    var plotW = W - L - R, plotH = H - T - B;
    STATE.mxW = W; STATE.mxH = H;
    var n = rows.length;
    var px = function (i) { return L + plotW * (n === 1 ? 0.5 : i / (n - 1)); };

    var ys = rows.map(function (r) { return r.y; });
    var us = rows.map(function (r) { return r.u; });
    var cs = rows.map(function (r) { return r.c; });
    var ws = rows.map(function (r) { return r.w; });
    var ms = rows.map(function (r) { return r.m; });
    var pr = mxRange(ys.concat(cs).concat(us));
    var wr = mxRange0(ws);
    var mr = mxRange0(ms);
    var pyP = function (v) { return T + plotH * (1 - (v - pr[0]) / (pr[1] - pr[0])); };
    var pyW = function (v) { return T + plotH * (1 - (v - wr[0]) / (wr[1] - wr[0])); };
    var pyM = function (v) { return T + plotH * (1 - (v - mr[0]) / (mr[1] - mr[0])); };
    var baseY = T + plotH;

    // 격자 + 왼쪽 % 축 + 오른쪽 두 축(시총·유가)
    var grid = '', g, gy, wCol = R - (narrow ? 30 : 38);
    for (g = 0; g <= 3; g++) {
      gy = T + plotH * g / 3;
      var pv = pr[1] - (pr[1] - pr[0]) * g / 3;
      var mv = mr[1] - (mr[1] - mr[0]) * g / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>' +
        '<text x="' + (L - 6) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="end" class="mx-axis">' + pv.toFixed(1) + '</text>' +
        '<text x="' + (W - R + 5) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="start" class="mx-axis mcap">' + fmt(mv, 0) + '</text>';
    }
    for (g = 0; g <= 2; g++) {
      var wv = wr[1] - (wr[1] - wr[0]) * g / 2;
      grid += '<text x="' + (W - R + 5 + wCol) + '" y="' + (T + plotH * g / 2 + 3.4).toFixed(1) +
        '" text-anchor="start" class="mx-axis wti">' + fmt(wv, 0) + '</text>';
    }

    // x축 눈금 4~5개
    var ticks = [], tn = Math.min(narrow ? 3 : 5, n), ti;
    for (ti = 0; ti < tn; ti++) ticks.push(Math.round((n - 1) * ti / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = px(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".55"/>' +
        '<text x="' + tx + '" y="' + (H - B + 16) + '" text-anchor="middle" class="mx-axis">' +
        mxLabel(rows[idx].d, period, narrow) + '</text>';
    }).join('');

    var area = mxOn('mcap') ? '<path class="mx-area" d="' + mxAreaPath(ms, px, pyM, baseY) + '"/>' +
      '<path class="mx-line mcap" d="' + mxPath(ms, px, pyM) + '"/>' : '';
    var lineY = mxOn('yield10') ? '<path class="mx-line yield" d="' + mxPath(ys, px, pyP) + '"/>' : '';
    var lineU = mxOn('us30') ? '<path class="mx-line us30" d="' + mxPath(us, px, pyP) + '"/>' : '';
    var lineC = mxOn('cpi_yoy') ? '<path class="mx-line cpi" d="' + mxPath(cs, px, pyP) + '"/>' : '';
    var lineW = mxOn('wti') ? '<path class="mx-line wti" d="' + mxPath(ws, px, pyW) + '"/>' : '';

    // 마지막 값 점
    var lastI = -1, dots = '';
    for (var q = n - 1; q >= 0; q--) { if (rows[q].y !== null || rows[q].m !== null) { lastI = q; break; } }
    if (lastI >= 0) {
      var lst = rows[lastI];
      if (mxOn('yield10') && lst.y !== null) dots += '<circle class="mx-last yield" cx="' + px(lastI).toFixed(1) + '" cy="' + pyP(lst.y).toFixed(1) + '" r="3.4"/>';
      if (mxOn('us30') && lst.u !== null && lst.u !== undefined) dots += '<circle class="mx-last us30" cx="' + px(lastI).toFixed(1) + '" cy="' + pyP(lst.u).toFixed(1) + '" r="3.4"/>';
      if (mxOn('cpi_yoy') && lst.c !== null) dots += '<circle class="mx-last cpi" cx="' + px(lastI).toFixed(1) + '" cy="' + pyP(lst.c).toFixed(1) + '" r="3.4"/>';
      if (mxOn('wti') && lst.w !== null) dots += '<circle class="mx-last wti" cx="' + px(lastI).toFixed(1) + '" cy="' + pyW(lst.w).toFixed(1) + '" r="3.4"/>';
    }

    return '<svg class="mx-chart" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" ' +
        'aria-label="국고채 10년·미국 30년 금리·소비자물가 상승률·WTI 유가·국내 시가총액 장기 시계열">' +
      '<defs><linearGradient id="mxAreaGrad" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="#4f8cff" stop-opacity="0.28"/>' +
      '<stop offset="100%" stop-color="#4f8cff" stop-opacity="0.02"/></linearGradient></defs>' +
      grid + area + lineW + lineC + lineY + lineU + xlab + dots +
      '<line class="mx-cross" x1="0" y1="' + T + '" x2="0" y2="' + baseY + '" stroke="var(--text-faint)" ' +
        'stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      '<circle class="mx-hdot yield" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="mx-hdot us30" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="mx-hdot cpi" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="mx-hdot wti" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<rect class="mx-hit" x="' + L + '" y="' + T + '" width="' + plotW + '" height="' + plotH + '" fill="transparent"/>' +
      '</svg>';
  }

  /* 마지막으로 값이 있던 지점 — 물가처럼 최근 달이 아직 비어 있는 계열도 실제 최신치를 보여 준다. */
  function mxLastVal(rows, key) {
    for (var i = rows.length - 1; i >= 0; i--) {
      var v = rows[i][key];
      if (v !== null && v !== undefined) return { v: v, d: rows[i].d, i: i };
    }
    return { v: null, d: null, i: -1 };
  }

  function mxPrevVal(rows, key, before) {
    for (var i = before - 1; i >= 0; i--) {
      var v = rows[i][key];
      if (v !== null && v !== undefined) return v;
    }
    return null;
  }

  function mxKpis(rows, period) {
    if (!rows.length) return '';
    var lastRow = rows[rows.length - 1];
    var word = period === 'daily' ? '전거래일' : (period === 'weekly' ? '전주' : (period === 'monthly' ? '전월' : '전년'));
    var rY = mxLastVal(rows, 'y'), rC = mxLastVal(rows, 'c');
    var real = (rY.v !== null && rC.v !== null) ? rY.v - rC.v : null;
    var cards = MX_DEFS.map(function (def) {
      var key = mxKey(def.k);
      var lv = mxLastVal(rows, key);
      var pv = lv.i > 0 ? mxPrevVal(rows, key, lv.i) : null;
      var chg = (pv === null || lv.v === null) ? null : lv.v - pv;
      var unit = def.k === 'mcap' ? '조원' : def.unit;
      var digits = def.k === 'mcap' ? 0 : 2;      var dp = def.k === 'mcap' ? 1 : 2;
      var stale = (lv.d && lastRow.d && lv.d !== lastRow.d)
        ? ' · ' + (period === 'monthly' ? Number(lv.d.slice(4, 6)) + '월' : mxLabel(lv.d, period)) : '';
      return '<div class="mx-kpi ' + def.k + (mxOn(def.k) ? '' : ' off') + '" data-mxkpi="' + def.k +
        '" title="' + def.name + ' ' + mxNum(lv.v, digits) + unit + (stale ? ' · ' + mxLabel(lv.d, period) + ' 기준' : '') + '">' +
        '<div class="mx-kpi-top"><i class="mx-dot ' + def.k + '"></i><span>' + def.name + '</span></div>' +
        '<div class="mx-kpi-val">' + mxNum(lv.v, digits) + '<small>' + unit + '</small>' +
        (chg === null ? '' : '<em class="' + cls(chg) + '">' + (chg > 0 ? '+' : '') + fmt(chg, dp) +
          (def.k === 'mcap' ? '조' : (def.k === 'wti' ? '$' : '%p')) + '</em>') + '</div>' +
        '<div class="mx-kpi-sub">' + word + ' 대비' + stale +
          (real !== null && def.k === 'cpi_yoy' ? ' · 실질금리 ' + (real > 0 ? '+' : '') + fmt(real, 2) + '%p' : '') +
        '</div></div>';
    }).join('');
    return '<div class="mx-kpis">' + cards + '</div>';
  }

  function mxTableHtml(rows, period) {
    var cap = MX_TABLE[period] || 36;
    var shown = rows.slice(-cap).reverse();
    var body = shown.map(function (r) {
      var real = (r.y !== null && r.y !== undefined && r.c !== null && r.c !== undefined) ? r.y - r.c : null;
      return '<tr>' +
        '<td class="mx-d">' + mxLabel(r.d, period) + '</td>' +
        '<td>' + mxNum(r.y, 2) + '</td>' +
        '<td>' + mxNum(r.u, 2) + '</td>' +
        '<td>' + mxNum(r.c, 2) + '</td>' +
        '<td class="' + (real === null ? '' : cls(real)) + '"><b>' + (real === null ? '—' : (real > 0 ? '+' : '') + fmt(real, 2)) + '</b></td>' +
        '<td>' + mxNum(r.w, 2) + '</td>' +
        '<td>' + mxNum(r.m, 0) + '</td>' +
        '</tr>';
    }).join('');
    return '<div class="table-wrap"><table class="mx-table">' +
      '<thead><tr><th>기간</th><th>국고채 10년(%)</th><th>미국 30년(%)</th><th>물가 상승률(%)</th><th>실질금리(%p)</th>' +
      '<th>WTI 유가($)</th><th>시가총액(조원)</th></tr></thead>' +
      '<tbody>' + (body || '<tr><td colspan="7">표시할 값이 없습니다.</td></tr>') + '</tbody></table></div>' +
      '<div class="hint">최근 ' + shown.length + '개 표시 · 전체 ' + rows.length + '개 (' +
        (period === 'daily' || period === 'weekly' ? '일·주 단위는 최근 3년' : '2002년 5월부터') + ')</div>';
  }

  /* 금리·물가·유가·시총 시계열의 해석 — 실질금리·유가 추세·시총과의 동행/역행을 계산한다. */
  /* 금리·물가·유가·시총 시계열의 해석 — 실질금리·유가 추세·시총과의 동행/역행을 계산한다.
     변화는 '긴 구간 시작'이 아니라 최근 몇 구간(일 20·주 12·월 12·연 5) 기준으로 잰다 —
     20년 전과 비교하면 수치가 커져 '지금 환경'을 읽기 어렵기 때문이다. */
  var MX_RECENT = { daily: 20, weekly: 12, monthly: 12, yearly: 5 };

  function mxInsightHtml(shown, period) {
    if (!shown || shown.length < 3) return '';
    var n = shown.length, last = shown[n - 1], first = shown[0];
    var unit = { daily: '거래일', weekly: '주', monthly: '개월', yearly: '년' }[period] || '구간';
    var has = function (v) { return v !== null && v !== undefined && isFinite(v); };
    var rn = Math.min(n - 1, MX_RECENT[period] || 12);
    var prev = shown[n - 1 - rn];
    var recent = '최근 ' + rn + unit;
    var real = (has(last.y) && has(last.c)) ? last.y - last.c : null;
    var dy = (has(last.y) && has(prev.y)) ? last.y - prev.y : null;
    var dc = (has(last.c) && has(prev.c)) ? last.c - prev.c : null;
    var dw = (has(last.w) && prev.w) ? (last.w / prev.w - 1) * 100 : null;
    var dm = (has(last.m) && prev.m) ? (last.m / prev.m - 1) * 100 : null;

    var tone = 'neutral', tag = '중립';
    if (real === null) { tone = 'neutral'; tag = '실질금리 계산 불가'; }
    else if (real < 0) { tone = 'warn'; tag = '실질금리 마이너스'; }
    else if (real >= 2) { tone = 'warn'; tag = '실질금리 제약'; }
    else { tone = 'good'; tag = '실질금리 완만'; }
    if (has(dy) && has(dm) && dy > 0 && dm < 0) { tone = 'warn'; tag = '금리 부담 우위'; }

    var realSay = real === null ? '금리·물가 중 하나가 비어 계산하지 못했습니다.'
      : (real < 0
        ? '물가가 금리보다 높아 현금·채권의 실질 가치가 줄어드는 구간입니다. 실물자산·주식으로 자금이 갈 수 있지만, 물가가 높다는 뜻이기도 합니다.'
        : (real >= 2
          ? '물가를 빼도 이자가 남는 구간입니다. 예금·채권으로 구매력을 지킬 수 있어, 주식은 그보다 높은 이익 성장을 보여야 오릅니다.'
          : '물가를 빼면 이자가 조금 남는 정도입니다. 채권과 주식이 극단으로 쏠리지 않는 중립 구간입니다.'));
    realSay = hlPhrase(hlPhrase(realSay, '실질 가치가 줄어드는 구간', 'warn'),
      '예금·채권으로 구매력을 지킬 수 있어', 'bull');
    var line1 = '국고 10년 ' + fmt(last.y, 2) + '% − 물가 ' + fmt(last.c, 2) + '% = 실질금리 <b>' +
      (real === null ? '—' : (real > 0 ? '+' : '') + fmt(real, 2) + '%p') + '</b> — ' + realSay +
      ((has(dy) || has(dc)) ? ' (' + recent + ' 금리 ' + ciSigned(dy) + '·물가 ' + ciSigned(dc, 2, '%p') + ')' : '');

    var oilSay = dw === null ? '유가 시계열이 비어 추세를 계산하지 못했습니다.'
      : (dw >= 8 ? '유가가 올라 인플레 압력을 더하는 중입니다. 금리 인하 기대를 늦출 수 있어 성장주에 부담입니다.'
        : (dw <= -8 ? '유가가 내려 물가 부담을 덜었습니다. 금리와 주식 모두에 우호적인 방향입니다.'
          : '유가가 옆걸음이라 물가 압력은 중립입니다.'));
    oilSay = hlPhrase(hlPhrase(oilSay, '인플레 압력을 더하는 중', 'warn'),
      '물가 부담을 덜었습니다', 'bull');
    var line2 = 'WTI 유가 $' + fmt(last.w, 2) + ' — ' + recent + ' ' + ciSigned(dw, 1, '%') + '. ' + oilSay;

    var mcapSay = (dy === null || dm === null) ? '금리나 시총이 비어 동행·역행을 판단하지 못했습니다.'
      : (dy > 0 && dm > 0 ? '금리가 올라도 시총이 늘어 이익·수급이 금리 부담을 이긴 구간입니다(강세 지속 여지, 다만 금리가 더 오르면 밸류에이션 압박).'
        : (dy > 0 && dm < 0 ? '금리 상승이 시총을 누르는 구도입니다. 할인율에 민감한 성장주·장기채가 불리합니다.'
          : (dy < 0 && dm > 0 ? '금리 하락과 시총 증가가 겹친 우호적인 조합입니다(할인율 하락 + 이익 기대).'
            : '금리도 시총도 줄어 경기 둔화 우려가 금리 하락보다 크게 작용한 구간입니다.')));
    var line3 = recent + ' 시총 ' + ciSigned(dm, 1, '%') + '·국고 10년 ' + ciSigned(dy) + ' — ' + mcapSay;

    // 한·미 금리 격차 — 미국 30년물이 함께 그려지므로 같은 시점의 차이를 함께 적는다.
    var gap = (has(last.u) && has(last.y)) ? last.u - last.y : null;
    var gapTxt = gap === null ? '' : ' · 미국 30년 ' + fmt(last.u, 2) + '% − 국고 10년 ' + fmt(last.y, 2) +
      '% = ' + (gap > 0 ? '+' : '') + fmt(gap, 2) + '%p';

    return ciHtml({
      title: '이 차트가 말하는 의미', tag: tag, tone: tone,
      rows: [{ label: '실질금리', text: line1 }, { label: '유가·물가', text: line2 }, { label: '시총 동행', text: line3 }],
      foot: '표시 구간 ' + mxLabel(first.d, period) + '~' + mxLabel(last.d, period) + ' (' + n + unit +
        ') · 변화는 최근 ' + rn + unit + ' 기준 · 실질금리 = 국고 10년 − 소비자물가(전년동월비)' + gapTxt
    });
  }

  function mxCardHtml() {
    var M = STATE.mx;
    if (!M) {
      return '<div class="card mx-card"><div class="block-title">📊 한·미 금리 · 물가 · 유가 · 시가총액 장기 시계열</div>' +
        '<div class="note">시계열(data/macro_series.json)을 불러오는 중입니다.</div></div>';
    }
    var period = STATE.mxPeriod || 'monthly';
    var meta = mxPeriodMeta(period);
    var rows = mxRows(period);
    if (!rows.length) {
      return '<div class="card mx-card"><div class="block-title">📊 한·미 금리 · 물가 · 유가 · 시가총액 장기 시계열</div>' +
        '<div class="note">시계열을 만들지 못했습니다. (원천: 한국은행 ECOS · FRED · Yahoo CL=F · 한국거래소)</div></div>';
    }
    var shown = rows.slice(-(MX_LIMIT[period] || rows.length));
    var seg = MX_PERIODS.map(function (p) {
      return '<button class="mx-seg-btn' + (p.id === period ? ' on' : '') + '" role="tab" data-mx="' + p.id +
        '" aria-selected="' + (p.id === period ? 'true' : 'false') + '" title="' + p.desc + '">' + p.label + '</button>';
    }).join('');
    var last = shown[shown.length - 1];
    var legend = MX_DEFS.map(function (def) {
      var key = mxKey(def.k);
      var lv = mxLastVal(shown, key);
      var unit = def.unit === '$' ? '$' : (def.k === 'mcap' ? '조' : '%');
      return '<button type="button" class="mx-legend-item ' + def.k + (mxOn(def.k) ? '' : ' off') + '" data-mxleg="' + def.k +
        '" aria-pressed="' + (mxOn(def.k) ? 'true' : 'false') + '" title="눌러서 이 선을 켜고 끕니다">' +
        '<i class="mx-dot ' + def.k + '"></i><span>' + def.name + '</span> <b>' + mxNum(lv.v, def.k === 'mcap' ? 0 : 2) + unit + '</b></button>';
    }).join('');

    return '<div class="card mx-card">' +
      '<div class="mx-head">' +
      '<div class="block-title">📊 한·미 금리 · 물가 · 유가 · 시가총액 장기 시계열' +
      ' <span class="hint" style="font-weight:400">' + mxLabel(shown[0].d, period) + ' ~ ' +
      mxLabel(last.d, period) + ' · ' + meta.desc + '</span></div>' +
      '<div class="mx-seg" role="tablist" aria-label="집계 단위">' + seg + '</div>' +
      '</div>' +
      mxKpis(shown, period) +
      '<div class="mx-chart-wrap">' + mxSvg(shown, period) + '<div class="mx-tip" hidden></div></div>' +
      mxInsightHtml(shown, period) +
      '<div class="mx-legend" role="group" aria-label="지표 켜기/끄기">' + legend + '</div>' +
      '<p class="hint mx-basis">왼쪽 %(국고 10Y·미 30Y·물가) · 오른쪽 조원·$/배럴 · 범례 클릭으로 켜기 · 물가는 월 1회 발표(일·주는 직전값)</p>' +
      mxTableHtml(shown, period) +
      foldNote('시계열 기준·출처·한계', (M.note || '') +
        '<p class="mx-basis">' + (M.basis || '') + '</p>' +
        ((M.limits || []).length ? '<ul>' + M.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '') +
        ((M.sources || []).length ? '<p>출처: ' + M.sources.map(function (s) { return s.name + ' — ' + s.use; }).join(' / ') + '</p>' : '')) +
      '</div>';
  }

  function mxRenderHost() {
    var host = $('#mxHost');
    if (!host) return;
    host.innerHTML = mxCardHtml();
    bindMx();
  }

  function mxLoad() {
    if (!STATE.mx && STATE.data && STATE.data.macro_series) {
      STATE.mx = STATE.data.macro_series;
      mxRenderHost();
      return;
    }
    if (STATE.mx || STATE.mxLoading) { if (STATE.mx) mxRenderHost(); return; }
    STATE.mxLoading = true;
    fetch('data/macro_series.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { STATE.mx = d || null; STATE.mxLoading = false; mxRenderHost(); })
      .catch(function () { STATE.mxLoading = false; });
  }

  /* 단위 전환 · 범례 켜기/끄기 · 크로스헤어 */
  function bindMx() {
    var host = $('#mxHost');
    if (!host) return;
    var btns = host.querySelectorAll('[data-mx]');
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.mxPeriod = btn.getAttribute('data-mx');
          mxRenderHost();
        });
      })(btns[i]);
    }
    var legs = host.querySelectorAll('[data-mxleg]');
    for (var j = 0; j < legs.length; j++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          var k = btn.getAttribute('data-mxleg');
          STATE.mxOff = STATE.mxOff || {};
          var onCount = MX_DEFS.filter(function (d) { return mxOn(d.k); }).length;
          if (!STATE.mxOff[k] && onCount <= 1) return;      // 마지막 하나는 끄지 않는다
          STATE.mxOff[k] = !STATE.mxOff[k];
          mxRenderHost();
        });
      })(legs[j]);
    }

    var svg = host.querySelector('.mx-chart');
    var tip = host.querySelector('.mx-tip');
    if (!svg || !tip) return;
    var period = STATE.mxPeriod || 'monthly';
    var rows = mxRows(period).slice(-(MX_LIMIT[period] || 1e9));
    var n = rows.length;
    if (n < 2) return;
    var W = STATE.mxW || mxChartW(), H = STATE.mxH || 280;
    var narrow = W <= 640;
    var L = narrow ? 34 : 40, R = narrow ? 62 : 74, T = 14, B = 24;
    var plotW = W - L - R, plotH = H - T - B;
    var ys = rows.map(function (r) { return r.y; });
    var cs = rows.map(function (r) { return r.c; });
    var ws = rows.map(function (r) { return r.w; });
    var pr = mxRange(ys.concat(cs)), wr = mxRange0(ws);
    var pyP = function (v) { return T + plotH * (1 - (v - pr[0]) / (pr[1] - pr[0])); };
    var pyW = function (v) { return T + plotH * (1 - (v - wr[0]) / (wr[1] - wr[0])); };
    var px = function (idx) { return L + plotW * idx / (n - 1); };
    var cross = svg.querySelector('.mx-cross');
    var dotY = svg.querySelector('.mx-hdot.yield');
    var dotU = svg.querySelector('.mx-hdot.us30');
    var dotC = svg.querySelector('.mx-hdot.cpi');
    var dotW = svg.querySelector('.mx-hdot.wti');

    function put(el, idx, val, py) {
      if (!el) return;
      if (val === null || val === undefined) { el.setAttribute('opacity', '0'); return; }
      el.setAttribute('cx', px(idx).toFixed(1));
      el.setAttribute('cy', py(val).toFixed(1));
      el.setAttribute('opacity', '1');
    }

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * W;
      var idx = Math.round((vx - L) / plotW * (n - 1));
      idx = Math.max(0, Math.min(n - 1, idx));
      var r = rows[idx];
      var x = px(idx).toFixed(1);
      if (cross) { cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('opacity', '1'); }
      if (mxOn('yield10')) put(dotY, idx, r.y, pyP); else if (dotY) dotY.setAttribute('opacity', '0');
      if (mxOn('us30')) put(dotU, idx, r.u, pyP); else if (dotU) dotU.setAttribute('opacity', '0');
      if (mxOn('cpi_yoy')) put(dotC, idx, r.c, pyP); else if (dotC) dotC.setAttribute('opacity', '0');
      if (mxOn('wti')) put(dotW, idx, r.w, pyW); else if (dotW) dotW.setAttribute('opacity', '0');
      var real = (r.y !== null && r.y !== undefined && r.c !== null && r.c !== undefined) ? r.y - r.c : null;
      tip.hidden = false;
      tip.innerHTML = '<b>' + mxLabel(r.d, period) + '</b>' +
        '<span class="yield">국고채 10년 <b>' + mxNum(r.y, 2) + '%</b></span>' +
        '<span class="us30">미국 30년 <b>' + mxNum(r.u, 2) + '%</b></span>' +
        '<span class="cpi">물가 상승률 <b>' + mxNum(r.c, 2) + '%</b></span>' +
        '<span class="dim">실질금리 ' + (real === null ? '—' : (real > 0 ? '+' : '') + fmt(real, 2) + '%p') + '</span>' +
        '<span class="wti">WTI 유가 <b>' + (r.w === null ? '—' : '$' + fmt(r.w, 2)) + '</b></span>' +
        '<span class="mcap">시가총액 <b>' + mxNum(r.m, 0) + '조원</b></span>';
      var left = px(idx) / W * rect.width;
      left = Math.max(80, Math.min(rect.width - 80, left));
      tip.style.left = left + 'px';
    }
    function leave() {
      if (cross) cross.setAttribute('opacity', '0');
      [dotY, dotU, dotC, dotW].forEach(function (d) { if (d) d.setAttribute('opacity', '0'); });
      tip.hidden = true;
    }
    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  /* ================================================================ 미국 장단기 금리차 vs 주가
     채권 탭 — 미국 국채 10년−2년 금리차(왼쪽 %p 축)와 S&P 500·코스피(오른쪽 지수 축)를 한 그래프에.
       · 0.00%p 점선 기준선 + 역전(0 미만) 구간은 붉은 띠로 강조
       · 오른쪽 지수 축은 기본 '기준=100' 정규화, '실제 지수'로 전환 가능(툴팁·표는 언제나 실제 값)
     · 자료: data/us_spread_series.json (2000-01~월별 / 최근 5년 일별)
     · 일·주·월·연 네 단위로 묶어 본다. 주 단위는 그 주 마지막 미국 거래일 값이다. */

  var US_TITLE = '📉 미국 장단기 금리차(10Y−2Y) vs 주가(S&P 500 · 코스피)';
  var US_PERIODS = [
    { id: 'daily', label: '일', desc: '미국 거래일 값' },
    { id: 'weekly', label: '주', desc: '그 주 마지막 거래일' },
    { id: 'monthly', label: '월', desc: '금리차 월평균 · 지수 월 마지막 거래일' },
    { id: 'yearly', label: '연', desc: '금리차 연평균 · 지수 연말' }
  ];
  var US_LIMIT = { daily: 520, weekly: 280, monthly: 9999, yearly: 9999 };
  var US_TABLE = { daily: 30, weekly: 30, monthly: 36, yearly: 9999 };
  var US_DEFS = [
    { k: 'spread', row: 's', name: '미국 10Y−2Y', short: '금리차', unit: '%p', digits: 2 },
    { k: 'sp500', row: 'p', name: 'S&P 500', short: 'S&P 500', unit: '', digits: 2 },
    { k: 'kospi', row: 'k', name: '코스피', short: '코스피', unit: '', digits: 2 }
  ];

  function usPeriodMeta(id) {
    for (var i = 0; i < US_PERIODS.length; i++) if (US_PERIODS[i].id === id) return US_PERIODS[i];
    return US_PERIODS[2];
  }

  function usDef(k) {
    for (var i = 0; i < US_DEFS.length; i++) if (US_DEFS[i].k === k) return US_DEFS[i];
    return US_DEFS[0];
  }

  function usOn(k) { return !(STATE.usOff && STATE.usOff[k]); }

  /* 0선을 기준으로 상태를 나눈다 — 역전(<0) · 축소(0~0.5%p) · 정상(0.5%p 이상) */
  function usStatus(v) {
    if (v === null || v === undefined || !isFinite(v)) return { key: 'na', label: '—' };
    if (v < 0) return { key: 'inv', label: '역전' };
    if (v < 0.5) return { key: 'narrow', label: '축소' };
    return { key: 'normal', label: '정상' };
  }

  /* 기간별 행 만들기 — 모든 행은 {d:'YYYYMMDD', s(금리차), p(S&P 500), k(코스피)} (없는 값은 null). */
  function usRows(period) {
    var M = STATE.us || {};
    var out = [], i, r;
    if (period === 'daily' || period === 'weekly') {
      var d = M.daily || {}, dates = d.dates || [];
      for (i = 0; i < dates.length; i++) {
        r = {
          d: String(dates[i]).replace(/-/g, ''),
          s: (d.spread || [])[i], p: (d.sp500 || [])[i], k: (d.kospi || [])[i]
        };
        if (r.s === null && r.p === null && r.k === null) continue;
        out.push(r);
      }
      if (period === 'weekly') {
        var wout = [], lastKey = null;
        for (i = 0; i < out.length; i++) {
          var kk = krrKey(out[i].d, 'weekly');
          if (kk === lastKey) wout[wout.length - 1] = out[i];
          else { wout.push(out[i]); lastKey = kk; }
        }
        out = wout;
      }
      return out;
    }
    var s = M.series || {}, months = s.months || [];
    if (period === 'yearly') {
      var years = [], by = {};
      months.forEach(function (mo, j) {
        var y = String(mo).slice(0, 4);
        if (!by[y]) { by[y] = { d: y + '0101', ss: [], p: null, k: null }; years.push(y); }
        var b = by[y];
        var sv = (s.spread || [])[j], pv = (s.sp500 || [])[j], kv = (s.kospi || [])[j];
        if (sv !== null && sv !== undefined) b.ss.push(sv);
        if (pv !== null && pv !== undefined) b.p = pv;      // 연말 = 그 해 마지막 달 값
        if (kv !== null && kv !== undefined) b.k = kv;
      });
      return years.map(function (y) {
        var b = by[y];
        var avg = b.ss.length ? Math.round(b.ss.reduce(function (x, y2) { return x + y2; }, 0) / b.ss.length * 100) / 100 : null;
        return { d: b.d, s: avg, p: b.p, k: b.k };
      });
    }
    months.forEach(function (mo, j) {
      r = {
        d: String(mo).replace(/-/g, '') + '01',
        s: (s.spread || [])[j], p: (s.sp500 || [])[j], k: (s.kospi || [])[j]
      };
      if (r.s === null && r.p === null && r.k === null) return;
      out.push(r);
    });
    return out;
  }

  function usLabel(d, period, narrow) {
    if (!d) return '';
    if (period === 'yearly') return d.slice(0, 4);
    if (period === 'monthly') return (narrow ? d.slice(2, 4) : d.slice(0, 4)) + '.' + d.slice(4, 6);
    return (narrow ? d.slice(2, 4) : d.slice(0, 4)) + '.' + d.slice(4, 6) + '.' + d.slice(6, 8);
  }

  function usPrevWord(period) {
    return period === 'daily' ? '전거래일' : (period === 'weekly' ? '전주' : (period === 'monthly' ? '전월' : '전년'));
  }

  function usLast(rows, key) {
    for (var i = rows.length - 1; i >= 0; i--) {
      var v = rows[i][key];
      if (v !== null && v !== undefined) return { v: v, d: rows[i].d, i: i };
    }
    return { v: null, d: null, i: -1 };
  }

  function usPrev(rows, key, before) {
    for (var i = before - 1; i >= 0; i--) {
      var v = rows[i][key];
      if (v !== null && v !== undefined) return v;
    }
    return null;
  }

  function usFirst(rows, key) {
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i][key];
      if (v !== null && v !== undefined) return v;
    }
    return null;
  }

  /* 채권 탭 위쪽 실시간 호가(CNBC Tradeweb)의 10년−2년 — FRED 확정치와 나란히 보여 준다. */
  function usLiveSpread() {
    var items = ((STATE.data || {}).bonds || {}).items || [];
    var u2 = null, u10 = null;
    for (var i = 0; i < items.length; i++) {
      if (items[i].key === 'US2Y') u2 = items[i];
      if (items[i].key === 'US10Y') u10 = items[i];
    }
    if (!u2 || !u10 || u2.value === null || u10.value === null) return null;
    return Math.round((u10.value - u2.value) * 1000) / 1000;
  }

  function usSpreadRange(vals) {
    var got = vals.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    if (!got.length) return [-1, 1];
    var mn = Math.min.apply(null, got), mx = Math.max.apply(null, got);
    mn = Math.min(0, mn); mx = Math.max(0, mx);          // 0선은 항상 안에 둔다
    if (mx - mn < 0.4) { mx += 0.2; mn -= 0.2; }
    var pad = (mx - mn) * 0.12;
    return [mn - (mn < 0 ? pad : 0), mx + pad];
  }

  function usIdxRange(vals) {
    var got = vals.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    if (!got.length) return [0, 1];
    var mn = Math.min.apply(null, got), mx = Math.max.apply(null, got);
    if (mx - mn < 1e-6) { mx += 1; mn -= 1; }
    var pad = (mx - mn) * 0.08;
    // 지수 축에 음수 눈금이 생기지 않게 0 아래로는 내려가지 않는다.
    var lo = mn - pad;
    if (lo <= 0) lo = mn > 0 ? mn * 0.85 : 0;
    return [lo, mx + pad];
  }

  function usPath(vals, px, py) {
    var out = '', pen = false;
    for (var i = 0; i < vals.length; i++) {
      var v = vals[i];
      if (v === null || v === undefined) { pen = false; continue; }
      out += (pen ? 'L' : 'M') + px(i).toFixed(1) + ',' + py(v).toFixed(1);
      pen = true;
    }
    return out;
  }

  /* 역전(0 미만) 구간의 x 범위 — 연속된 음수 구간마다 [시작, 끝] 색인 */
  function usInvRuns(rows) {
    var runs = [], start = -1, i, neg;
    for (i = 0; i < rows.length; i++) {
      var v = rows[i].s;
      neg = (v !== null && v !== undefined && v < 0);
      if (neg && start < 0) start = i;
      if (!neg && start >= 0) { runs.push([start, i - 1]); start = -1; }
    }
    if (start >= 0) runs.push([start, rows.length - 1]);
    return runs;
  }

  function usChartW() {
    var w = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth : 1280;
    return w <= 640 ? 400 : 780;
  }

  function usSvg(rows, period) {
    if (!rows || rows.length < 2) return '<div class="note">표시할 시계열이 부족합니다.</div>';
    var mode = STATE.usMode === 'actual' ? 'actual' : 'base';
    var W = usChartW(), H = W <= 640 ? 250 : 300;
    var narrow = W <= 640;
    var L = narrow ? 36 : 42, R = narrow ? 44 : 54, T = 14, B = 24;
    var plotW = W - L - R, plotH = H - T - B;
    var n = rows.length;
    var px = function (i) { return L + plotW * (i / (n - 1)); };

    var ss = rows.map(function (r) { return r.s; });
    var ps = rows.map(function (r) { return r.p; });
    var ks = rows.map(function (r) { return r.k; });
    var bP = usFirst(rows, 'p'), bK = usFirst(rows, 'k');
    var useBase = (mode === 'base') && !!bP && !!bK;
    var np = useBase ? ps.map(function (v) { return v === null ? null : v / bP * 100; }) : ps;
    var nk = useBase ? ks.map(function (v) { return v === null ? null : v / bK * 100; }) : ks;

    var sr = usSpreadRange(ss);
    var ir = usIdxRange(np.concat(nk));
    var pyS = function (v) { return T + plotH * (1 - (v - sr[0]) / (sr[1] - sr[0])); };
    var pyI = function (v) { return T + plotH * (1 - (v - ir[0]) / (ir[1] - ir[0])); };
    var y0 = pyS(0);

    STATE.usGeo = {
      W: W, H: H, L: L, R: R, T: T, B: B, plotW: plotW, plotH: plotH, n: n,
      sr: sr, ir: ir, mode: mode, useBase: useBase, bP: bP, bK: bK, period: period
    };

    // 격자 + 왼쪽 %p 축(금리차) + 오른쪽 지수 축
    var grid = '', g, gy, gv;
    for (g = 0; g <= 3; g++) {
      gy = T + plotH * g / 3;
      gv = sr[1] - (sr[1] - sr[0]) * g / 3;
      var iv = ir[1] - (ir[1] - ir[0]) * g / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>' +
        '<text x="' + (L - 6) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="end" class="us-axis spread">' +
        (gv > 0 ? '+' : '') + gv.toFixed(1) + '</text>' +
        '<text x="' + (W - R + 5) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="start" class="us-axis idx">' +
        fmt(iv, 0) + '</text>';
    }

    // 0.00%p 점선 기준선 — 역전과 정상을 가르는 선
    var zero = '';
    if (y0 >= T - 0.5 && y0 <= T + plotH + 0.5) {
      zero = '<line class="us-zero" x1="' + L + '" y1="' + y0.toFixed(1) + '" x2="' + (W - R) + '" y2="' + y0.toFixed(1) + '"/>' +
        '<text x="' + (L + 4) + '" y="' + (y0 - 4).toFixed(1) + '" class="us-zero-lab">0.00%p</text>';
    }

    // 역전 구간 — 붉은 띠로 '언제 역전됐고 언제 풀렸는지'를 표시
    var bands = '', labs = '', runs = usInvRuns(rows);
    if (usOn('spread')) {
      runs.forEach(function (run, ri) {
        var x1 = px(run[0]), x2 = px(run[1]);
        if (x2 - x1 < 1.5) x2 = x1 + 1.5;
        if (x2 > W - R) x2 = W - R;
        bands += '<rect class="us-inv-band" x="' + x1.toFixed(1) + '" y="' + T + '" width="' +
          (x2 - x1).toFixed(1) + '" height="' + plotH + '"/>';
        if (x2 - x1 >= 22 && ri < 9) {
          labs += '<text class="us-inv-lab" x="' + ((x1 + x2) / 2).toFixed(1) + '" y="' + (T + 10) +
            '" text-anchor="middle">역전</text>';
        }
      });
    }

    // x축 눈금 4~5개
    var ticks = [], tn = Math.min(narrow ? 3 : 5, n), ti;
    for (ti = 0; ti < tn; ti++) ticks.push(Math.round((n - 1) * ti / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = px(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".55"/>' +
        '<text x="' + tx + '" y="' + (H - B + 16) + '" text-anchor="middle" class="us-axis">' +
        usLabel(rows[idx].d, period, narrow) + '</text>';
    }).join('');

    var lineS = usOn('spread') ? '<path class="us-line spread" d="' + usPath(ss, px, pyS) + '"/>' : '';
    var lineP = usOn('sp500') ? '<path class="us-line sp500" d="' + usPath(np, px, pyI) + '"/>' : '';
    var lineK = usOn('kospi') ? '<path class="us-line kospi" d="' + usPath(nk, px, pyI) + '"/>' : '';

    // 마지막 값 점
    var lastI = n - 1, dots = '';
    var lr = rows[lastI];
    if (usOn('spread') && lr.s !== null && lr.s !== undefined) dots += '<circle class="us-last spread" cx="' + px(lastI).toFixed(1) + '" cy="' + pyS(lr.s).toFixed(1) + '" r="3.2"/>';
    if (usOn('sp500') && np[lastI] !== null && np[lastI] !== undefined) dots += '<circle class="us-last sp500" cx="' + px(lastI).toFixed(1) + '" cy="' + pyI(np[lastI]).toFixed(1) + '" r="3.2"/>';
    if (usOn('kospi') && nk[lastI] !== null && nk[lastI] !== undefined) dots += '<circle class="us-last kospi" cx="' + px(lastI).toFixed(1) + '" cy="' + pyI(nk[lastI]).toFixed(1) + '" r="3.2"/>';

    return '<svg class="us-chart" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" ' +
        'aria-label="미국 장단기 금리차(10Y−2Y)와 S&P 500·코스피 비교">' +
      grid + bands + labs + zero + lineP + lineK + lineS + xlab + dots +
      '<line class="us-cross" x1="0" y1="' + T + '" x2="0" y2="' + (T + plotH) + '" stroke="var(--text-faint)" ' +
        'stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      '<circle class="us-hdot spread" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="fed-hdot sp500" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="us-hdot kospi" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<rect class="us-hit" x="' + L + '" y="' + T + '" width="' + plotW + '" height="' + plotH + '" fill="transparent"/>' +
      '</svg>';
  }

  function usKpis(rows, period) {
    if (!rows.length) return '';
    var last = rows[rows.length - 1];
    var word = usPrevWord(period);
    var ls = usLast(rows, 's'), ps_ = usLast(rows, 'p'), ks_ = usLast(rows, 'k');
    var st = usStatus(ls.v);
    var chg = null;
    var prevS = ls.i > 0 ? usPrev(rows, 's', ls.i) : null;
    if (prevS !== null && ls.v !== null) chg = ls.v - prevS;
    var live = usLiveSpread();
    var stale = (ls.d && last.d && ls.d !== last.d) ? ' · ' + usLabel(ls.d, period) + ' 기준' : '';

    var spreadSub = word + ' 대비' + (chg === null ? ' —' : ' ' + (chg > 0 ? '+' : '') + fmt(chg, 2) + '%p') + stale +
      (live === null ? '' : ' · 실시간 ' + (live > 0 ? '+' : '') + fmt(live, 3) + '%p');
    var spSub = '', koSub = '';
    var pv = ps_.i > 0 ? usPrev(rows, 'p', ps_.i) : null;
    var kv = ks_.i > 0 ? usPrev(rows, 'k', ks_.i) : null;
    var pchg = (pv && ps_.v !== null) ? ps_.v - pv : null;
    var kchg = (kv && ks_.v !== null) ? ks_.v - kv : null;
    var pBase = usFirst(rows, 'p'), kBase = usFirst(rows, 'k');
    var pRet = (pBase && ps_.v !== null) ? (ps_.v / pBase - 1) * 100 : null;
    var kRet = (kBase && ks_.v !== null) ? (ks_.v / kBase - 1) * 100 : null;
    spSub = word + ' ' + (pchg === null ? '—' : (pchg > 0 ? '+' : '') + fmt(pchg, 2)) +
      (pRet === null ? '' : ' · 구간 ' + pct(pRet, 1));
    koSub = word + ' ' + (kchg === null ? '—' : (kchg > 0 ? '+' : '') + fmt(kchg, 2)) +
      (kRet === null ? '' : ' · 구간 ' + pct(kRet, 1));

    return '<div class="us-kpis">' +
      '<div class="us-kpi spread' + (usOn('spread') ? '' : ' off') + '" data-uslegkpi="spread">' +
        '<div class="us-kpi-top"><i class="us-dot spread"></i><span>미국 10Y−2Y</span>' +
        '<em class="us-badge ' + st.key + '">' + st.label + '</em></div>' +
        '<div class="us-kpi-val">' + (ls.v === null ? '—' : (ls.v > 0 ? '+' : '') + fmt(ls.v, 2)) + '<small>%p</small></div>' +
        '<div class="us-kpi-sub">' + spreadSub + '</div></div>' +
      '<div class="us-kpi sp500' + (usOn('sp500') ? '' : ' off') + '" data-uslegkpi="sp500">' +
        '<div class="us-kpi-top"><i class="us-dot sp500"></i><span>S&amp;P 500</span></div>' +
        '<div class="us-kpi-val">' + fmt(ps_.v, 2) + '</div>' +
        '<div class="us-kpi-sub">' + spSub + '</div></div>' +
      '<div class="us-kpi kospi' + (usOn('kospi') ? '' : ' off') + '" data-uslegkpi="kospi">' +
        '<div class="us-kpi-top"><i class="us-dot kospi"></i><span>코스피</span></div>' +
        '<div class="us-kpi-val">' + fmt(ks_.v, 2) + '</div>' +
        '<div class="us-kpi-sub">' + koSub + '</div></div>' +
      '</div>';
  }

  function usTableHtml(rows, period) {
    var cap = US_TABLE[period] || 36;
    var shown = rows.slice(-cap).reverse();
    var body = shown.map(function (r) {
      var st = usStatus(r.s);
      return '<tr>' +
        '<td class="us-d">' + usLabel(r.d, period) + '</td>' +
        '<td class="' + (r.s === null || r.s === undefined ? '' : cls(r.s)) + '"><b>' +
          (r.s === null || r.s === undefined ? '—' : (r.s > 0 ? '+' : '') + fmt(r.s, 2)) + '</b></td>' +
        '<td class="us-st ' + st.key + '">' + st.label + '</td>' +
        '<td>' + fmt(r.p, 2) + '</td>' +
        '<td>' + fmt(r.k, 2) + '</td>' +
        '</tr>';
    }).join('');
    var whole = (period === 'daily' || period === 'weekly') ? '일·주 단위는 최근 5년' : '2000년 1월부터';
    return '<div class="table-wrap"><table class="us-table">' +
      '<thead><tr><th>기간</th><th>10Y−2Y(%p)</th><th>상태</th><th>S&amp;P 500</th><th>코스피</th></tr></thead>' +
      '<tbody>' + (body || '<tr><td colspan="5">표시할 값이 없습니다.</td></tr>') + '</tbody></table></div>' +
      '<div class="hint">최근 ' + shown.length + '개 표시 · 전체 ' + rows.length + '개 (' + whole + ')</div>';
  }

  /* 미국 장단기 금리차 vs 주가 카드의 해석 — 지금이 역전 중인지·풀린 직후인지와 그 원인·주가 시사점. */
  function usInsightHtml(shown, period) {
    if (!shown || shown.length < 3) return '';
    var n = shown.length;
    var ls = usLast(shown, 's');
    var s = ls.v;
    if (s === null || s === undefined) return '';
    var unit = { daily: '거래일', weekly: '주', monthly: '개월', yearly: '년' }[period] || '구간';
    var i, lastNeg = -1;
    for (i = n - 1; i >= 0; i--) { if (shown[i].s !== null && shown[i].s !== undefined && shown[i].s < 0) { lastNeg = i; break; } }
    var since = lastNeg >= 0 ? (n - 1 - lastNeg) : null;      // 역전이 풀린 뒤 지난 구간 수
    var run = 0;
    if (s < 0) { for (i = n - 1; i >= 0; i--) { if (shown[i].s !== null && shown[i].s < 0) run++; else break; } }
    var prevS = usPrev(shown, 's', n - 1);
    var chg = prevS === null ? null : s - prevS;
    var st = usStatus(s);
    var fresh = 18;                                            // '해소 직후'로 보는 기간(월 기준)
    if (period === 'daily') fresh = 18 * 21;
    else if (period === 'weekly') fresh = 18 * 4;
    else if (period === 'yearly') fresh = 2;
    var tone = s < 0 ? 'warn' : (since !== null && since <= fresh ? 'warn' : (s < 0.5 ? 'neutral' : 'good'));
    var tag = s < 0 ? ('역전 ' + run + unit + '째')
      : (since !== null && since <= fresh ? '역전 해소 직후'
        : (s < 0.5 ? '축소 구간' : '정상 구간'));

    var line1;
    if (s < 0) {
      line1 = '10Y−2Y <b>' + ciSigned(s) + '</b> — 역전이 ' + run + unit + '째 이어지는 중입니다. 0 아래라는 건 단기(2년) 금리가 장기(10년)보다 높다는 뜻입니다.' +
        (chg === null ? '' : ' ' + usPrevWord(period) + ' 대비 ' + ciSigned(chg) + '로 ' + (chg > 0 ? '역전이 조금 풀렸습니다.' : '역전이 더 깊어졌습니다.'));
    } else if (since !== null) {
      line1 = '10Y−2Y <b>' + ciSigned(s) + '</b> — 역전에서 풀려 플러스로 올라온 지 ' + since + unit + '째입니다(직전 역전 ' +
        usLabel(shown[lastNeg].d, period) + '). ' +
        (chg === null ? '' : usPrevWord(period) + ' 대비 ' + ciSigned(chg) + '.');
    } else {
      line1 = '10Y−2Y <b>' + ciSigned(s) + '</b> — 표시 구간에서는 역전 없이 플러스가 이어졌습니다' +
        (chg === null ? '' : ' (' + usPrevWord(period) + ' 대비 ' + ciSigned(chg) + ' ' + (chg > 0 ? '확대' : '축소') + ')') + '. 표시 구간에 역전이 없어 해소 여부는 판단하지 않습니다.';
    }

    var us2 = bondByKey('US2Y'), us10 = bondByKey('US10Y'), us30 = bondByKey('US30Y');
    var b10 = (us10 && us10.bp !== null && us10.bp !== undefined) ? us10.bp : null;
    var b2 = (us2 && us2.bp !== null && us2.bp !== undefined) ? us2.bp : null;
    var b30 = (us30 && us30.bp !== null && us30.bp !== undefined) ? us30.bp : null;
    var line2;
    if (b10 === null || b2 === null) {
      line2 = '오늘 금리 호가 변동 자료가 없어 장기·단기 어느 쪽이 금리차를 움직였는지는 가리지 못했습니다.';
    } else {
      var wid = b10 - b2;
      var why;
      if (Math.abs(wid) < 0.5) why = '두 금리가 거의 같이 움직여';
      else if (b10 > 0 && b2 > 0) why = wid > 0 ? '장기(10년)가 더 올라' : '단기(2년)가 더 올라';
      else if (b10 < 0 && b2 < 0) why = wid > 0 ? '단기(2년)가 더 내려' : '장기(10년)가 더 내려';
      else if (b10 > 0 && b2 <= 0) why = '장기(10년)는 오르고 단기(2년)는 내려';
      else why = '장기(10년)는 내리고 단기(2년)는 올라';
      var move = Math.abs(wid) < 0.5 ? '금리차가 거의 제자리입니다.' : ('금리차가 ' + (wid > 0 ? '벌어졌습니다.' : '좁혀졌습니다.'));
      var mosaic;
      if (Math.abs(wid) < 0.5) mosaic = ' 두 금리가 함께 움직여 금리만으로 주식 방향을 바꿀 날은 아닙니다.';
      else if (b10 > 0 && b2 > 0 && wid > 0) mosaic = ' 장기 금리 상승은 성장주 밸류에이션에 부담, 은행·보험에 우호적입니다.';
      else if (b2 < 0 && b10 >= 0) mosaic = ' 단기 금리 하락은 유동성 기대에 우호적인 방향입니다.';
      else if (b10 < 0 && b2 >= 0) mosaic = ' 단기 금리 상승은 유동성 기대를 약하게 만듭니다.';
      else if (wid > 0) mosaic = ' 단기 금리가 더 내려 금리차가 벌어진 모양으로, 경기 둔화 우려가 먼저 반영된 경우가 많습니다.';
      else mosaic = ' 장기 금리가 더 내려 할인율 부담은 줄었습니다.';
      line2 = '오늘 ' + why + ' ' + move + ' (10년 ' + bpTxt(b10) + '·2년 ' + bpTxt(b2) +
        (b30 === null ? '' : '·30년 ' + bpTxt(b30)) + ')' + mosaic;
    }

    var baseI = (lastNeg >= 0 && s >= 0) ? lastNeg : Math.max(0, n - 1 - 12);
    var fp = shown[baseI] ? shown[baseI].p : null, lp = usLast(shown, 'p').v;
    var fk = shown[baseI] ? shown[baseI].k : null, lk = usLast(shown, 'k').v;
    var pRet = (fp && lp) ? (lp / fp - 1) * 100 : null;
    var kRet = (fk && lk) ? (lk / fk - 1) * 100 : null;
    var stocks = [];
    if (pRet !== null) stocks.push('S&P 500 ' + ciSigned(pRet, 1, '%'));
    if (kRet !== null) stocks.push('코스피 ' + ciSigned(kRet, 1, '%'));
    var baseWord = (lastNeg >= 0 && s >= 0) ? '역전이 풀린 뒤' : '최근 ' + Math.max(1, n - 1 - baseI) + unit;
    var line3 = (stocks.length ? baseWord + ' ' + stocks.join('·') + '.' : '') +
      (since !== null && s >= 0 && since <= fresh ? ' 신호보다 주가가 먼저 움직인 구간입니다.'
        : (s < 0 ? ' 금리차가 0을 향해 올라오는지가 둔화 시점의 단서입니다.'
          : (chg !== null && chg < 0 ? ' 금리차 축소는 경기 기대 약화이거나 단기 금리 상승입니다.'
            : ' 금리차 확대는 경기 기대가 살아 있다는 뜻입니다.')));

    var live = usLiveSpread();
    line1 = hlPhrase(hlPhrase(line1, '역전이 더 깊어졌습니다', 'warn'), '역전이 조금 풀렸습니다', 'bull');
    line2 = hlPhrase(line2, '성장주 밸류에이션에 부담', 'warn');
    line3 = hlPhrase(line3, '금리차 확대는 경기 기대가 살아 있다는 뜻입니다', 'bull');
    return ciHtml({
      title: '이 차트가 말하는 의미', tag: tag, tone: tone,
      rows: [{ label: '금리차', text: line1 }, { label: '원인', text: line2 }, { label: '주가', text: line3 }],
      foot: '금리차는 FRED 확정 종가(T10Y2Y)' + (live === null ? '' : ' · 실시간 호가 10Y−2Y ' + ciSigned(live, 3)) +
        ' · 표시 구간 ' + usLabel(shown[0].d, period) + '~' + usLabel(shown[n - 1].d, period) + ' (' + n + unit + ')'
    });
  }

  function usCardHtml() {
    var M = STATE.us;
    if (!M) {
      return '<div class="card us-card"><div class="block-title">' + US_TITLE + '</div>' +
        '<div class="note">시계열(data/us_spread_series.json)을 불러오는 중입니다.</div></div>';
    }
    var period = STATE.usPeriod || 'monthly';
    var meta = usPeriodMeta(period);
    var rows = usRows(period);
    if (!rows.length) {
      return '<div class="card us-card"><div class="block-title">' + US_TITLE + '</div>' +
        '<div class="note">시계열을 만들지 못했습니다. (원천: FRED T10Y2Y · Yahoo ^GSPC·^KS11)</div></div>';
    }
    var shown = rows.slice(-(US_LIMIT[period] || rows.length));
    var seg = US_PERIODS.map(function (p) {
      return '<button class="mx-seg-btn' + (p.id === period ? ' on' : '') + '" role="tab" data-us="' + p.id +
        '" aria-selected="' + (p.id === period ? 'true' : 'false') + '" title="' + p.desc + '">' + p.label + '</button>';
    }).join('');
    var mode = STATE.usMode === 'actual' ? 'actual' : 'base';
    var modeBtns = [['base', '기준=100'], ['actual', '실제 지수']].map(function (m) {
      return '<button class="us-mode-btn' + (m[0] === mode ? ' on' : '') + '" data-usmode="' + m[0] + '" ' +
        'aria-pressed="' + (m[0] === mode ? 'true' : 'false') + '" title="' + (m[0] === 'base'
          ? '두 지수를 시작값=100 으로 맞춰 상대 수익률을 봅니다' : 'S&P 500·코스피 실제 지수 값을 그대로 봅니다') +
        '">' + m[1] + '</button>';
    }).join('');
    var last = shown[shown.length - 1];
    var legend = US_DEFS.map(function (def) {
      var lv = usLast(shown, def.row);
      var unit = def.k === 'spread' ? '%p' : '';
      var val = lv.v === null ? '—' : (def.k === 'spread' ? (lv.v > 0 ? '+' : '') + fmt(lv.v, 2) : fmt(lv.v, 2));
      return '<button type="button" class="us-legend-item ' + def.k + (usOn(def.k) ? '' : ' off') + '" data-usleg="' + def.k +
        '" aria-pressed="' + (usOn(def.k) ? 'true' : 'false') + '" title="눌러서 이 선을 켜고 끕니다">' +
        '<i class="us-dot ' + def.k + '"></i><span>' + def.name + '</span> <b>' + val + unit + '</b></button>';
    }).join('');

    return '<div class="card us-card">' +
      '<div class="us-head">' +
      '<div class="block-title">' + US_TITLE +
      ' <span class="hint" style="font-weight:400">' + usLabel(shown[0].d, period) + ' ~ ' +
      usLabel(last.d, period) + ' · ' + meta.desc + '</span></div>' +
      '<div class="us-ctrls">' +
        '<div class="mx-seg us-seg" role="tablist" aria-label="집계 단위">' + seg + '</div>' +
        '<div class="us-mode" role="group" aria-label="지수 표시 방식">' + modeBtns + '</div>' +
      '</div></div>' +
      usKpis(shown, period) +
      '<div class="us-chart-wrap">' + usSvg(shown, period) + '<div class="us-tip" hidden></div></div>' +
      usInsightHtml(shown, period) +
      '<div class="us-legend" role="group" aria-label="계열 켜기/끄기">' + legend + '</div>' +
      '<p class="hint us-basis">왼쪽 미 10Y−2Y(%p, 0.00 = 역전 경계) · 오른쪽 지수 · 붉은 띠 = 역전 구간 · 범례 클릭으로 켜기</p>' +
      usTableHtml(shown, period) +
      foldNote('시계열 기준·출처·한계', (M.note || '') +
        '<p class="us-basis">' + (M.basis || '') + '</p>' +
        ((M.limits || []).length ? '<ul>' + M.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '') +
        ((M.sources || []).length ? '<p>출처: ' + M.sources.map(function (s) { return s.name + ' — ' + s.use; }).join(' / ') + '</p>' : '')) +
      '</div>';
  }

  function usRenderHost() {
    var host = $('#usHost');
    if (!host) return;
    host.innerHTML = usCardHtml();
    bindUs();
  }

  function usLoad() {
    if (!STATE.us && STATE.data && STATE.data.us_spread_series) {
      STATE.us = STATE.data.us_spread_series;
      usRenderHost();
      return;
    }
    if (STATE.us || STATE.usLoading) { if (STATE.us) usRenderHost(); return; }
    STATE.usLoading = true;
    fetch('data/us_spread_series.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { STATE.us = d || null; STATE.usLoading = false; usRenderHost(); })
      .catch(function () { STATE.usLoading = false; });
  }

  /* 단위·지수 표시 전환, 범례 켜기/끄기, 크로스헤어 */
  function bindUs() {
    var host = $('#usHost');
    if (!host) return;
    var btns = host.querySelectorAll('[data-us]');
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.usPeriod = btn.getAttribute('data-us');
          usRenderHost();
        });
      })(btns[i]);
    }
    var modes = host.querySelectorAll('[data-usmode]');
    for (var m = 0; m < modes.length; m++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.usMode = btn.getAttribute('data-usmode') === 'actual' ? 'actual' : 'base';
          usRenderHost();
        });
      })(modes[m]);
    }
    var legs = host.querySelectorAll('[data-usleg]');
    for (var j = 0; j < legs.length; j++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          var k = btn.getAttribute('data-usleg');
          STATE.usOff = STATE.usOff || {};
          var onCount = US_DEFS.filter(function (d) { return usOn(d.k); }).length;
          if (!STATE.usOff[k] && onCount <= 1) return;      // 마지막 하나는 끄지 않는다
          STATE.usOff[k] = !STATE.usOff[k];
          usRenderHost();
        });
      })(legs[j]);
    }

    var svg = host.querySelector('.us-chart');
    var tip = host.querySelector('.us-tip');
    var geo = STATE.usGeo;
    if (!svg || !tip || !geo) return;
    var period = STATE.usPeriod || 'monthly';
    var rows = usRows(period).slice(-(US_LIMIT[period] || 1e9));
    var n = geo.n;
    if (rows.length !== n || n < 2) return;
    var W = geo.W, L = geo.L, T = geo.T, B = geo.B, plotW = geo.plotW, plotH = geo.plotH;
    var narrow = W <= 640;
    var px = function (idx) { return L + plotW * idx / (n - 1); };
    var pyS = function (v) { return T + plotH * (1 - (v - geo.sr[0]) / (geo.sr[1] - geo.sr[0])); };
    var pyI = function (v) { return T + plotH * (1 - (v - geo.ir[0]) / (geo.ir[1] - geo.ir[0])); };
    var cross = svg.querySelector('.us-cross');
    var dotS = svg.querySelector('.us-hdot.spread');
    var dotP = svg.querySelector('.us-hdot.sp500');
    var dotK = svg.querySelector('.us-hdot.kospi');

    function normP(v) { return (geo.useBase && v !== null && v !== undefined) ? v / geo.bP * 100 : v; }
    function normK(v) { return (geo.useBase && v !== null && v !== undefined) ? v / geo.bK * 100 : v; }

    function put(el, idx, val, py) {
      if (!el) return;
      if (val === null || val === undefined) { el.setAttribute('opacity', '0'); return; }
      el.setAttribute('cx', px(idx).toFixed(1));
      el.setAttribute('cy', py(val).toFixed(1));
      el.setAttribute('opacity', '1');
    }

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * W;
      var idx = Math.round((vx - L) / plotW * (n - 1));
      idx = Math.max(0, Math.min(n - 1, idx));
      var r = rows[idx];
      var x = px(idx).toFixed(1);
      if (cross) { cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('opacity', '1'); }
      if (usOn('spread')) put(dotS, idx, r.s, pyS); else if (dotS) dotS.setAttribute('opacity', '0');
      if (usOn('sp500')) put(dotP, idx, normP(r.p), pyI); else if (dotP) dotP.setAttribute('opacity', '0');
      if (usOn('kospi')) put(dotK, idx, normK(r.k), pyI); else if (dotK) dotK.setAttribute('opacity', '0');
      var st = usStatus(r.s);
      var baseP = usFirst(rows, 'p'), baseK = usFirst(rows, 'k');
      var rp = (baseP && r.p !== null) ? (r.p / baseP - 1) * 100 : null;
      var rk = (baseK && r.k !== null) ? (r.k / baseK - 1) * 100 : null;
      tip.hidden = false;
      tip.innerHTML = '<b>' + usLabel(r.d, period) + '</b>' +
        '<span class="spread">10Y−2Y <b>' + (r.s === null ? '—' : (r.s > 0 ? '+' : '') + fmt(r.s, 2) + '%p') +
          '</b> <em class="us-badge ' + st.key + '">' + st.label + '</em></span>' +
        '<span class="sp500">S&amp;P 500 <b>' + fmt(r.p, 2) + '</b>' +
          (rp === null ? '' : ' <span class="dim">' + pct(rp, 1) + '</span>') + '</span>' +
        '<span class="kospi">코스피 <b>' + fmt(r.k, 2) + '</b>' +
          (rk === null ? '' : ' <span class="dim">' + pct(rk, 1) + '</span>') + '</span>' +
        (narrow ? '' : '<span class="dim">괄호 = 구간 시작 대비 수익률</span>');
      var left = px(idx) / W * rect.width;
      left = Math.max(narrow ? 72 : 90, Math.min(rect.width - (narrow ? 72 : 90), left));
      tip.style.left = left + 'px';
    }
    function leave() {
      if (cross) cross.setAttribute('opacity', '0');
      [dotS, dotP, dotK].forEach(function (d) { if (d) d.setAttribute('opacity', '0'); });
      tip.hidden = true;
    }
    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  /* ================================================================ 미국 기준금리 사이클 vs 3대 주가지수
     채권 탭 — 연준 기준금리(목표범위 상단)와 S&P 500 · 나스닥 · 다우를 1992년부터 겹쳐 본다.
       · 금리는 계단형(변동이 있을 때만 꺾임) + 목표범위(상·하단) 띠
       · 오른쪽 지수 축은 기본 '시작=100' 정규화, '실제 지수'로 전환 가능
       · 핵심은 '인상 그 자체'가 아니라 **2년물 − 기준금리 상단**(시장이 무엇을 선반영 중인지)
     · 자료: data/us_rate_series.json (월별 1992-01~ · 완료된 달까지만) */

  var FED_TITLE = '🏦 미국 기준금리 사이클 vs 3대 주가지수';
  var FED_SPANS = [
    { id: 'all', label: '전체', desc: '1992년부터' },
    { id: '20', label: '20년', desc: '최근 20년' },
    { id: '10', label: '10년', desc: '최근 10년' },
    { id: '5', label: '5년', desc: '최근 5년' }
  ];
  var FED_DEFS = [
    { k: 'rate', name: '연준 기준금리', short: '기준금리' },
    { k: 'sp500', name: 'S&P 500', short: 'S&P 500' },
    { k: 'nasdaq', name: '나스닥', short: '나스닥' },
    { k: 'dow', name: '다우', short: '다우' }
  ];

  function fedData() {
    var d = STATE.fed || (STATE.data || {}).us_rate_series || null;
    return (d && d.series && (d.series.months || []).length >= 2) ? d : null;
  }

  /* 사이클 블록 — 시계열이 없어도 매크로 국면(macro_regime.fed)에서 가져와 한 줄은 늘 보이게 한다. */
  function fedCycle() {
    var d = fedData();
    if (d && d.cycle && d.cycle.label) return d.cycle;
    var mr = (STATE.data || {}).macro_regime || {};
    return (mr.fed && mr.fed.label) ? mr.fed : null;
  }

  function fedOn(k) { return !(STATE.fedOff && STATE.fedOff[k]); }

  function fedDay(s) {
    var t = String(s || '');
    return t.length >= 10 ? t.slice(0, 4) + '.' + t.slice(5, 7) + '.' + t.slice(8, 10) : t;
  }
  function fedMonthLabel(m, narrow) {
    var t = String(m || '');
    if (t.length < 7) return t;
    return (narrow ? t.slice(2, 4) : t.slice(0, 4)) + '.' + t.slice(5, 7);
  }

  /* 2년물 괴리 → 선반영 판정(±0.50%p 경계). 데이터가 준 값을 우선 쓰고 없으면 직접 센다. */
  function fedGapState(gap) {
    if (gap === null || gap === undefined || !isFinite(gap)) return { key: 'na', label: '판단 보류' };
    if (gap > 0.5) return { key: 'above', label: '추가 인상 선반영' };
    if (gap < -0.5) return { key: 'below', label: '인하 선반영' };
    return { key: 'bal', label: '기준금리와 균형' };
  }
  function fedGapTone(gap) {
    var s = fedGapState(gap).key;
    return s === 'above' ? 'lv2' : (s === 'below' ? 'lv0' : 'lv1');
  }

  function fedRows() {
    var d = fedData();
    if (!d) return [];
    var s = d.series, m = s.months || [];
    var span = STATE.fedSpan || 'all';
    var keep = (span === 'all') ? m.length : Math.min(m.length, parseInt(span, 10) * 12);
    var out = [];
    for (var i = m.length - keep; i < m.length; i++) {
      out.push({
        d: m[i], r: (s.rate || [])[i], rl: (s.rate_low || [])[i],
        p: (s.sp500 || [])[i], n: (s.nasdaq || [])[i], w: (s.dow || [])[i],
        u2: (s.us2y || [])[i], g: (s.gap || [])[i]
      });
    }
    return out;
  }

  /* 한 줄 요약 — 현재 기준금리 · 직전 변동 · 2년물 · 괴리(선반영). 채권 카드·매크로 카드·
     오늘의 투자판단 2단계가 같은 문장을 쓴다(표현이 갈리지 않게). */
  function fedLineHtml(cycle) {
    var c = cycle || fedCycle();
    if (!c || !c.label) return '';
    var head = ['연준 기준금리 <b>' + escHtml(c.label) + '</b>'];
    if (c.last_date) {
      head.push(fedDay(c.last_date) +
        (c.last_bp ? ' ' + (c.last_bp > 0 ? '+' : '') + fmt(c.last_bp, 0) + 'bp' : ''));
    }
    if (c.chg6m_bp !== null && c.chg6m_bp !== undefined) {
      head.push('6개월 ' + (c.chg6m_bp > 0 ? '+' : '') + fmt(c.chg6m_bp, 0) + 'bp' +
        (c.cycle_label ? ' · ' + escHtml(c.cycle_label) : ''));
    }
    if (c.us2 !== null && c.us2 !== undefined) head.push('2년물 <b>' + fmt(c.us2, 2) + '%</b>');
    var gap = '';
    if (c.gap_pctp !== null && c.gap_pctp !== undefined) {
      var st = fedGapState(c.gap_pctp);
      gap = ' → 괴리 <b class="fed-gap ' + st.key + '">' + (c.gap_pctp > 0 ? '+' : '') +
        fmt(c.gap_pctp, 2) + '%p</b> — ' + escHtml(c.gap_label || st.label);
    }
    return '<p class="fed-line">' + head.join(' · ') + gap + '</p>';
  }

  function fedIdxRange(vals) {
    var got = vals.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    if (!got.length) return [0, 1];
    var mn = Math.min.apply(null, got), mx = Math.max.apply(null, got);
    if (mx - mn < 1e-6) { mx += 1; mn -= 1; }
    var pad = (mx - mn) * 0.08;
    var lo = mn - pad;
    if (lo <= 0) lo = mn > 0 ? mn * 0.85 : 0;
    return [lo, mx + pad];
  }

  /* 기준금리 계단선 — 값이 바뀐 지점에서만 세로로 꺾인다. */
  function fedStepPath(vals, px, py) {
    var out = '', started = false;
    for (var i = 0; i < vals.length; i++) {
      var v = vals[i];
      if (v === null || v === undefined) { started = false; continue; }
      var x = px(i).toFixed(1), y = py(v).toFixed(1);
      out += started ? ('H' + x + 'V' + y) : ('M' + x + ',' + y);
      started = true;
    }
    return out;
  }

  function fedChartW() {
    var w = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth : 1280;
    return w <= 640 ? 400 : 780;
  }

  function fedSvg(rows) {
    if (!rows || rows.length < 2) return '<div class="note">표시할 시계열이 부족합니다.</div>';
    var mode = STATE.fedMode === 'actual' ? 'actual' : 'base';
    var W = fedChartW(), H = W <= 640 ? 268 : 330;
    var narrow = W <= 640;
    var L = narrow ? 30 : 36, R = narrow ? 44 : 52, T = 14, B = 24;
    var plotW = W - L - R, plotH = H - T - B;
    var n = rows.length;
    var px = function (i) { return L + plotW * (i / (n - 1)); };

    var rs = rows.map(function (r) { return r.r; });
    var ps = rows.map(function (r) { return r.p; });
    var ns = rows.map(function (r) { return r.n; });
    var ws = rows.map(function (r) { return r.w; });
    var bP = usFirst(rows, 'p'), bN = usFirst(rows, 'n'), bW = usFirst(rows, 'w');
    var useBase = (mode === 'base') && !!bP && !!bN && !!bW;
    var np = useBase ? ps.map(function (v) { return v === null ? null : v / bP * 100; }) : ps;
    var nn = useBase ? ns.map(function (v) { return v === null ? null : v / bN * 100; }) : ns;
    var nw = useBase ? ws.map(function (v) { return v === null ? null : v / bW * 100; }) : ws;

    var got = rs.filter(function (v) { return v !== null && v !== undefined && isFinite(v); });
    var rTop = got.length ? Math.max.apply(null, got) : 6;
    rTop = Math.max(2, Math.ceil(rTop + 0.5));
    var rr = [0, rTop];
    var ir = fedIdxRange(np.concat(nn).concat(nw));
    var pyR = function (v) { return T + plotH * (1 - (v - rr[0]) / (rr[1] - rr[0])); };
    var pyI = function (v) { return T + plotH * (1 - (v - ir[0]) / (ir[1] - ir[0])); };

    STATE.fedGeo = {
      W: W, H: H, L: L, R: R, T: T, B: B, plotW: plotW, plotH: plotH, n: n,
      rr: rr, ir: ir, mode: mode, useBase: useBase, bP: bP, bN: bN, bW: bW, start: rows[0].d
    };

    // 격자 + 왼쪽 기준금리(%) 축 + 오른쪽 지수 축
    var grid = '', g, gy, gv, iv;
    for (g = 0; g <= 3; g++) {
      gy = T + plotH * g / 3;
      gv = rr[1] - (rr[1] - rr[0]) * g / 3;
      iv = ir[1] - (ir[1] - ir[0]) * g / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>' +
        '<text x="' + (L - 5) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="end" class="fed-axis rate">' +
        fmt(gv, gv < 10 ? 1 : 0) + '</text>' +
        '<text x="' + (W - R + 5) + '" y="' + (gy + 3.4).toFixed(1) + '" text-anchor="start" class="fed-axis idx">' +
        fmt(iv, 0) + '</text>';
    }

    // 목표범위(상·하단) 띠 — 2008년 이후처럼 범위가 있을 때만 두께가 생긴다.
    var band = '';
    if (usOn2('rate')) {
      for (var i = 0; i < n - 1; i++) {
        var hi = rows[i].r, lo = (rows[i].rl === null || rows[i].rl === undefined) ? rows[i].r : rows[i].rl;
        if (hi === null || hi === undefined || lo === null || lo === undefined) continue;
        if (Math.abs(hi - lo) < 1e-9) continue;
        var x1 = px(i), x2 = px(i + 1), yTop = pyR(hi), yBot = pyR(lo);
        band += '<rect class="fed-band" x="' + x1.toFixed(1) + '" y="' + Math.min(yTop, yBot).toFixed(1) +
          '" width="' + Math.max(0.8, (x2 - x1)).toFixed(1) + '" height="' +
          Math.max(0.6, Math.abs(yBot - yTop)).toFixed(1) + '"/>';
      }
    }

    // x축 — 연도 5~6개
    var ticks = [], tn = Math.min(narrow ? 4 : 6, n), ti;
    for (ti = 0; ti < tn; ti++) ticks.push(Math.round((n - 1) * ti / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = px(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".55"/>' +
        '<text x="' + tx + '" y="' + (H - B + 16) + '" text-anchor="middle" class="fed-axis">' +
        fedMonthLabel(rows[idx].d, narrow) + '</text>';
    }).join('');

    var lineR = usOn2('rate') ? '<path class="fed-seq rate" d="' + fedStepPath(rs, px, pyR) + '"/>' : '';
    var lineP = usOn2('sp500') ? '<path class="fed-seq sp500" d="' + usPath(np, px, pyI) + '"/>' : '';
    var lineN = usOn2('nasdaq') ? '<path class="fed-seq nasdaq" d="' + usPath(nn, px, pyI) + '"/>' : '';
    var lineW = usOn2('dow') ? '<path class="fed-seq dow" d="' + usPath(nw, px, pyI) + '"/>' : '';

    var lastI = n - 1, lr = rows[lastI], dots = '';
    if (usOn2('rate') && lr.r !== null && lr.r !== undefined) {
      dots += '<circle class="fed-dot rate" cx="' + px(lastI).toFixed(1) + '" cy="' + pyR(lr.r).toFixed(1) + '" r="3.2"/>';
    }
    if (usOn2('sp500') && np[lastI] !== null && np[lastI] !== undefined) dots += '<circle class="fed-last sp500" cx="' + px(lastI).toFixed(1) + '" cy="' + pyI(np[lastI]).toFixed(1) + '" r="3.2"/>';
    if (usOn2('nasdaq') && nn[lastI] !== null && nn[lastI] !== undefined) dots += '<circle class="fed-last nasdaq" cx="' + px(lastI).toFixed(1) + '" cy="' + pyI(nn[lastI]).toFixed(1) + '" r="3.2"/>';
    if (usOn2('dow') && nw[lastI] !== null && nw[lastI] !== undefined) dots += '<circle class="fed-last dow" cx="' + px(lastI).toFixed(1) + '" cy="' + pyI(nw[lastI]).toFixed(1) + '" r="3.2"/>';

    return '<svg class="fed-chart" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" ' +
        'aria-label="미국 기준금리 사이클과 S&amp;P 500·나스닥·다우 장기 비교">' +
      grid + band + lineP + lineN + lineW + lineR + xlab + dots +
      '<line class="fed-cross" x1="0" y1="' + T + '" x2="0" y2="' + (T + plotH) + '" stroke="var(--text-faint)" ' +
        'stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      '<circle class="fed-hdot rate" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="fed-hdot sp500" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="fed-hdot nasdaq" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<circle class="fed-hdot dow" cx="0" cy="0" r="3.2" opacity="0"/>' +
      '<rect class="fed-hit" x="' + L + '" y="' + T + '" width="' + plotW + '" height="' + plotH + '" fill="transparent"/>' +
      '</svg>';
  }

  /* 범례·KPI 공용 — 연준 기준금리 선만 켜고 끄는 키가 usOn(금리차 카드)과 겹치지 않게 따로 둔다. */
  function usOn2(k) { return !(STATE.fedOff && STATE.fedOff[k]); }

  function fedKpis(rows, cycle) {
    var c = cycle || fedCycle() || {};
    var st = fedGapState(c.gap_pctp);
    var lastR = usLast(rows, 'r');
    var rSub = [];
    if (c.last_date) rSub.push(fedDay(c.last_date) + (c.last_bp ? ' ' + (c.last_bp > 0 ? '+' : '') + fmt(c.last_bp, 0) + 'bp' : ''));
    if (c.chg6m_bp !== null && c.chg6m_bp !== undefined) rSub.push('6개월 ' + (c.chg6m_bp > 0 ? '+' : '') + fmt(c.chg6m_bp, 0) + 'bp');
    if (c.cycle_label) rSub.push(c.cycle_label);
    var u2Sub = [];
    if (c.us2_chg20_bp !== null && c.us2_chg20_bp !== undefined) u2Sub.push('20일 ' + (c.us2_chg20_bp > 0 ? '+' : '') + fmt(c.us2_chg20_bp, 0) + 'bp');
    if (c.gap_pctp !== null && c.gap_pctp !== undefined) u2Sub.push('기준금리보다 ' + (c.gap_pctp > 0 ? '+' : '') + fmt(c.gap_pctp, 2) + '%p');
    if (c.us2_date) u2Sub.push('기준 ' + fedDay(c.us2_date));
    return '<div class="fed-kpis">' +
      '<div class="fed-kpi fedrate">' +
        '<div class="fed-kpi-top"><i class="fed-dot rate"></i><span>연준 기준금리</span>' +
          (c.cycle_label ? '<em class="fed-badge ' + (c.cycle === 'hike' ? 'inv' : (c.cycle === 'cut' ? 'narrow' : '')) + '">' + escHtml(c.cycle_label) + '</em>' : '') + '</div>' +
        '<div class="fed-kpi-val">' + (c.label ? escHtml(c.label) : (lastR.v === null ? '—' : fmt(lastR.v, 2) + '%')) + '</div>' +
        '<div class="fed-kpi-sub">' + (rSub.join(' · ') || '—') + '</div></div>' +
      '<div class="fed-kpi usar2">' +
        '<div class="fed-kpi-top"><i class="fed-dot us2"></i><span>미 국채 2년물</span></div>' +
        '<div class="fed-kpi-val">' + (c.us2 === null || c.us2 === undefined ? '—' : fmt(c.us2, 2)) + '<small>%</small></div>' +
        '<div class="fed-kpi-sub">' + (u2Sub.join(' · ') || '—') + '</div></div>' +
      '<div class="fed-kpi fedgap ' + st.key + '">' +
        '<div class="fed-kpi-top"><i class="fed-dot gap"></i><span>시장 선반영(2년−기준)</span></div>' +
        '<div class="fed-kpi-val">' + (c.gap_pctp === null || c.gap_pctp === undefined ? '—' : (c.gap_pctp > 0 ? '+' : '') + fmt(c.gap_pctp, 2)) + '<small>%p</small></div>' +
        '<div class="fed-kpi-sub"><em class="fed-gap ' + st.key + '">' + escHtml(c.gap_label || st.label) + '</em> · ±0.50%p 경계</div></div>' +
      '</div>';
  }

  /* 해석 — ① 사이클 ② 선반영(무엇이 이미 값에 들어갔나) ③ 주가. */
  function fedInsightHtml(rows) {
    var c = fedCycle();
    if (!c || !c.label) return '';
    var n = rows.length, last = rows[n - 1];
    var st = fedGapState(c.gap_pctp);
    var unit = '개월';
    var tone = st.key === 'above' ? 'warn' : (st.key === 'below' ? 'good' : 'neutral');

    var l1 = '기준금리 <b>' + escHtml(c.label) + '</b>' +
      (c.last_date ? ', ' + fedDay(c.last_date) + ' ' + (c.last_bp ? (c.last_bp > 0 ? '+' : '') + fmt(c.last_bp, 0) + 'bp' : '동결') : '') +
      (c.chg6m_bp !== null && c.chg6m_bp !== undefined ? ' · 6개월 ' + (c.chg6m_bp > 0 ? '+' : '') + fmt(c.chg6m_bp, 0) + 'bp' : '') +
      ' — ' + escHtml(c.cycle_label || '') + '입니다. ' +
      (c.cycle === 'hike' ? '인상은 대개 발표 전에 이미 주가·금리에 반영되므로, 인상 자체보다 <b>시장이 몇 번 더 올릴 것으로 보는지</b>가 주가에 더 크게 작용합니다.'
        : (c.cycle === 'cut' ? '인하 기대는 위험자산에 우호적이지만, 인하가 경기 둔화 때문이면 주가에는 부담이 될 수 있습니다.'
          : '기준금리가 6개월째 그대로여서 정책 자체는 중립입니다.'));

    var l2;
    if (c.gap_pctp === null || c.gap_pctp === undefined) {
      l2 = '2년물 자료가 없어 시장 선반영을 판단하지 못했습니다.';
    } else if (st.key === 'above') {
      l2 = '2년물 <b>' + fmt(c.us2, 2) + '%</b>가 기준금리 상단 <b>' + fmt(c.upper, 2) +
        '%</b>보다 <b class="fed-gap above">+' + fmt(c.gap_pctp, 2) + '%p</b> 높습니다 — 시장은 <b>추가 인상</b>을 이미 값에 넣고 있습니다. ' +
        '그래서 다음 인상이 단행돼도 새 악재가 아니고, 반대로 2년물이 내려와 괴리가 줄면 그것이 완화 신호입니다.';
    } else if (st.key === 'below') {
      l2 = '2년물 <b>' + fmt(c.us2, 2) + '%</b>가 기준금리 상단 <b>' + fmt(c.upper, 2) +
        '%</b>보다 <b class="fed-gap below">' + fmt(c.gap_pctp, 2) + '%p</b> 낮습니다 — 시장은 <b>인하</b>를 선반영하고 있습니다. ' +
        '금리를 내려도 새 재료가 아니며, 괴리가 더 벌어지면 경기 둔화 우려가 커진 것으로 읽습니다.';
    } else {
      l2 = '2년물 <b>' + fmt(c.us2, 2) + '%</b>와 기준금리 상단 <b>' + fmt(c.upper, 2) +
        '%</b>의 차이가 <b class="fed-gap bal">' + fmt(c.gap_pctp, 2) + '%p</b>로 ±0.50%p 안입니다 — 시장 기대와 기준금리가 균형입니다. ' +
        '이 구간에서는 다음 FOMC의 신호(점도표·성명)가 방향을 가릅니다.';
    }

    /* 지금 국면(연속 인상·인하)의 시작 달 — 마지막으로 금리를 올린 달의 **직전 달**부터 센다.
       (예: 2026-09·12 두 번 올렸다면 2026-08 부터가 이 인상 국면이다) */
    var startI = Math.max(0, n - 1);
    for (var i = n - 1; i > 0; i--) {
      var a = rows[i].r, b = rows[i - 1].r;
      if (a === null || a === undefined || b === null || b === undefined) continue;
      var up = a > b, down = a < b;
      if (c.cycle === 'hike') {
        if (up) startI = i - 1;
        else if (down) break;                     // 인상 이전 구간으로 벗어나면 멈춘다
      } else if (c.cycle === 'cut') {
        if (down) startI = i - 1;
        else if (up) break;
      } else break;
    }
    startI = Math.max(0, Math.min(startI, n - 2));
    var sp = rows[startI].p, lp = last.p, sn = rows[startI].n, ln = last.n, sw = rows[startI].w, lw = last.w;
    var rets = [], retVals = [];
    function addRet(name, a, b) {
      if (!a || !b) return;
      var v = (b / a - 1) * 100;
      retVals.push(v);
      rets.push(name + ' ' + ciSigned(v, 1, '%'));
    }
    addRet('S&amp;P 500', sp, lp);
    addRet('나스닥', sn, ln);
    addRet('다우', sw, lw);
    var allUp = retVals.length > 0 && retVals.every(function (v) { return v > 0; });
    var allDown = retVals.length > 0 && retVals.every(function (v) { return v < 0; });
    var phaseWord = c.cycle === 'hike' ? '인상 국면' : (c.cycle === 'cut' ? '인하 국면' : '동결 구간');
    var tail;
    if (c.cycle === 'hike') {
      tail = allDown
        ? '이번 인상 국면에서 3대 지수가 모두 조정을 받았습니다 — 이미 값을 넣은 인상(선반영)이 식는지, 즉 2년물이 내려와 괴리가 줄어드는지가 반등의 단서입니다.'
        : (allUp
          ? '인상에도 주가는 올랐습니다 — 실적·유동성 같은 다른 재료가 더 컸다는 뜻입니다. 인상이 끝나는 시점(2년물 괴리 축소)이 매수 타이밍과 겹치는 경우가 많습니다.'
          : '인상 국면에서도 업종별 온도차가 큽니다 — 인상 횟수보다 인상이 끝나는 시점(2년물 괴리 축소)이 매수 타이밍과 겹치는 경우가 많습니다.');
    } else if (c.cycle === 'cut') {
      tail = '금리를 내리는 국면의 주가 흐름입니다. 인하가 경기 둔화 때문인지(실업률·신용 스프레드) 확인이 필요합니다.';
    } else {
      tail = '기준금리가 멈춘 구간의 주가 흐름입니다.';
    }
    var l3 = (rows[startI] && rows[startI].d ? fedMonthLabel(rows[startI].d) + '부터 ' + phaseWord + ' ' : '') +
      (rets.length ? rets.join(' · ') + '. ' : '') + tail;

    return ciHtml({
      title: '이 차트가 말하는 의미', tag: (c.cycle_label || '') + (c.gap_pctp === null || c.gap_pctp === undefined ? '' : ' · ' + st.label), tone: tone,
      rows: [{ label: '금리 사이클', text: l1 }, { label: '선반영', text: l2 }, { label: '주가', text: l3 }],
      foot: '기준금리 = 목표범위 상단(fedratecalc 공개 이력) · 2년물 = FRED DGS2' +
        (c.us2_date ? ' (' + fedDay(c.us2_date) + ' 확정)' : '') +
        ' · 괴리 > +0.50%p = 추가 인상 선반영, < −0.50%p = 인하 선반영 · 표시 구간 ' +
        fedMonthLabel(rows[0].d) + '~' + fedMonthLabel(last.d) + ' (' + n + unit + ')'
    });
  }

  function fedTableHtml(rows) {
    var shown = rows.slice(-18).reverse();
    var body = shown.map(function (r) {
      var st = fedGapState(r.g);
      var rng = (r.rl === null || r.rl === undefined || Math.abs(r.r - r.rl) < 1e-9)
        ? fmt(r.r, 2) + '%' : fmt(r.rl, 2) + '~' + fmt(r.r, 2) + '%';
      return '<tr>' +
        '<td class="fed-d">' + fedMonthLabel(r.d) + '</td>' +
        '<td><b>' + rng + '</b></td>' +
        '<td>' + (r.u2 === null || r.u2 === undefined ? '—' : fmt(r.u2, 2) + '%') + '</td>' +
        '<td class="' + (r.g > 0 ? 'up' : (r.g < 0 ? 'down' : '')) + '">' + (r.g === null || r.g === undefined ? '—' : (r.g > 0 ? '+' : '') + fmt(r.g, 2) + '%p') + '</td>' +
        '<td class="fed-st ' + st.key + '">' + st.label + '</td>' +
        '<td>' + fmt(r.p, 2) + '</td>' +
        '<td>' + fmt(r.n, 2) + '</td>' +
        '<td>' + fmt(r.w, 2) + '</td>' +
        '</tr>';
    }).join('');
    return '<div class="table-wrap"><table class="fed-table">' +
      '<thead><tr><th>월</th><th>기준금리</th><th>2년물</th><th>괴리</th><th>선반영</th><th>S&amp;P 500</th><th>나스닥</th><th>다우</th></tr></thead>' +
      '<tbody>' + (body || '<tr><td colspan="8">표시할 값이 없습니다.</td></tr>') + '</tbody></table></div>' +
      '<div class="hint">최근 ' + shown.length + '개월 표시 · 전체 ' + rows.length + '개월(선택 구간) · 괴리 = 2년물 − 기준금리 상단</div>';
  }

  function fedCardHtml() {
    var M = fedData();
    var cycle = fedCycle();
    if (!M) {
      return '<div class="card fed-card"><div class="block-title">' + FED_TITLE +
        ' <span class="hint" style="font-weight:400">미국 기준금리 vs S&amp;P 500·나스닥·다우</span></div>' +
        fedLineHtml(cycle) +
        '<div class="note">시계열(data/us_rate_series.json)을 불러오는 중입니다.</div></div>';
    }
    var rows = fedRows();
    if (!rows.length) {
      return '<div class="card fed-card"><div class="block-title">' + FED_TITLE + '</div>' +
        fedLineHtml(cycle) +
        '<div class="note">시계열을 만들지 못했습니다. (원천: fedratecalc · FRED DGS2 · Yahoo ^GSPC·^IXIC·^DJI)</div></div>';
    }
    var span = STATE.fedSpan || 'all';
    var seg = FED_SPANS.map(function (p) {
      return '<button class="mx-seg-btn' + (p.id === span ? ' on' : '') + '" role="tab" data-fedspan="' + p.id +
        '" aria-selected="' + (p.id === span ? 'true' : 'false') + '" title="' + p.desc + '">' + p.label + '</button>';
    }).join('');
    var mode = STATE.fedMode === 'actual' ? 'actual' : 'base';
    var modeBtns = [['base', '시작=100'], ['actual', '실제 지수']].map(function (m) {
      return '<button class="fed-mode-btn' + (m[0] === mode ? ' on' : '') + '" data-fedmode="' + m[0] + '" ' +
        'aria-pressed="' + (m[0] === mode ? 'true' : 'false') + '" title="' + (m[0] === 'base'
          ? '선택 구간 시작값=100 으로 맞춰 상대 수익률을 봅니다' : '지수 실제 값을 그대로 봅니다') +
        '">' + m[1] + '</button>';
    }).join('');
    var lastRow = rows[rows.length - 1];
    var legend = FED_DEFS.map(function (def) {
      var lv = usLast(rows, def.k === 'rate' ? 'r' : (def.k === 'sp500' ? 'p' : (def.k === 'nasdaq' ? 'n' : 'w')));
      var val = lv.v === null ? '—' : (def.k === 'rate' ? fmt(lv.v, 2) + '%' : fmt(lv.v, 2));
      return '<button type="button" class="fed-legend-item ' + def.k + (fedOn(def.k) ? '' : ' off') + '" data-fedleg="' + def.k +
        '" aria-pressed="' + (fedOn(def.k) ? 'true' : 'false') + '" title="눌러서 이 선을 켜고 끕니다">' +
        '<i class="fed-dot ' + def.k + '"></i><span>' + def.name + '</span> <b>' + val + '</b></button>';
    }).join('');

    return '<div class="card fed-card">' +
      '<div class="fed-head">' +
        '<div class="block-title">' + FED_TITLE +
          ' <span class="hint" style="font-weight:400">' + fedMonthLabel(rows[0].d) + ' ~ ' +
          fedMonthLabel(lastRow.d) + ' · 월 · 계단 = 기준금리 변동</span></div>' +
        '<div class="fed-ctrls">' +
          '<div class="mx-seg us-seg" role="tablist" aria-label="기간">' + seg + '</div>' +
          '<div class="fed-mode" role="group" aria-label="지수 표시 방식">' + modeBtns + '</div>' +
        '</div></div>' +
      fedLineHtml(cycle) +
      fedKpis(rows, cycle) +
      '<div class="fed-chart-wrap">' + fedSvg(rows) + '<div class="fed-tip" hidden></div></div>' +
      fedInsightHtml(rows) +
      '<div class="fed-legend" role="group" aria-label="계열 켜기/끄기">' + legend + '</div>' +
      '<p class="hint fed-basis">왼쪽 = 연준 기준금리(%, 상·하단 띠) · 오른쪽 = 3대 지수 · 괴리 = 2년물 − 기준금리 상단(시장 선반영) · 범례 클릭으로 켜기</p>' +
      fedTableHtml(rows) +
      foldNote('시계열 기준·출처·한계', (M.note || '') +
        '<p class="fed-basis">' + (M.basis || '') + '</p>' +
        ((M.limits || []).length ? '<ul>' + M.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : '') +
        ((M.sources || []).length ? '<p>출처: ' + M.sources.map(function (s) { return s.name + ' — ' + s.use; }).join(' / ') + '</p>' : '')) +
      '</div>';
  }

  function fedRenderHost() {
    var host = $('#fedHost');
    if (!host) return;
    host.innerHTML = fedCardHtml();
    bindFed();
  }

  function fedLoad() {
    if (!STATE.fed && STATE.data && STATE.data.us_rate_series) {
      STATE.fed = STATE.data.us_rate_series;
      fedRenderHost();
      return;
    }
    if (STATE.fed || STATE.fedLoading) { if (STATE.fed) fedRenderHost(); return; }
    STATE.fedLoading = true;
    fetch('data/us_rate_series.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) { STATE.fed = d || null; STATE.fedLoading = false; fedRenderHost(); })
      .catch(function () { STATE.fedLoading = false; });
  }

  /* 기간·모드·범례 전환 + 크로스헤어 */
  function bindFed() {
    var host = $('#fedHost');
    if (!host) return;
    var btns = host.querySelectorAll('[data-fedspan]');
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.fedSpan = btn.getAttribute('data-fedspan');
          fedRenderHost();
        });
      })(btns[i]);
    }
    var modes = host.querySelectorAll('[data-fedmode]');
    for (var m = 0; m < modes.length; m++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          STATE.fedMode = btn.getAttribute('data-fedmode') === 'actual' ? 'actual' : 'base';
          fedRenderHost();
        });
      })(modes[m]);
    }
    var legs = host.querySelectorAll('[data-fedleg]');
    for (var j = 0; j < legs.length; j++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          var k = btn.getAttribute('data-fedleg');
          STATE.fedOff = STATE.fedOff || {};
          var onCount = FED_DEFS.filter(function (d) { return fedOn(d.k); }).length;
          if (!STATE.fedOff[k] && onCount <= 1) return;      // 마지막 하나는 끄지 않는다
          STATE.fedOff[k] = !STATE.fedOff[k];
          fedRenderHost();
        });
      })(legs[j]);
    }

    var svg = host.querySelector('.fed-chart');
    var tip = host.querySelector('.fed-tip');
    var geo = STATE.fedGeo;
    if (!svg || !tip || !geo) return;
    var rows = fedRows();
    var n = geo.n;
    if (rows.length !== n || n < 2) return;
    var W = geo.W, L = geo.L, T = geo.T, plotW = geo.plotW, plotH = geo.plotH;
    var narrow = W <= 640;
    var px = function (idx) { return L + plotW * idx / (n - 1); };
    var pyR = function (v) { return T + plotH * (1 - (v - geo.rr[0]) / (geo.rr[1] - geo.rr[0])); };
    var pyI = function (v) { return T + plotH * (1 - (v - geo.ir[0]) / (geo.ir[1] - geo.ir[0])); };
    var cross = svg.querySelector('.fed-cross');
    var dotR = svg.querySelector('.fed-hdot.rate');
    var dotP = svg.querySelector('.fed-hdot.sp500');
    var dotN = svg.querySelector('.fed-hdot.nasdaq');
    var dotW = svg.querySelector('.fed-hdot.dow');

    function norm(v, base) { return (geo.useBase && v !== null && v !== undefined) ? v / base * 100 : v; }
    function put(el, idx, val, py) {
      if (!el) return;
      if (val === null || val === undefined) { el.setAttribute('opacity', '0'); return; }
      el.setAttribute('cx', px(idx).toFixed(1));
      el.setAttribute('cy', py(val).toFixed(1));
      el.setAttribute('opacity', '1');
    }

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * W;
      var idx = Math.round((vx - L) / plotW * (n - 1));
      idx = Math.max(0, Math.min(n - 1, idx));
      var r = rows[idx];
      var x = px(idx).toFixed(1);
      if (cross) { cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('opacity', '1'); }
      if (fedOn('rate')) put(dotR, idx, r.r, pyR); else if (dotR) dotR.setAttribute('opacity', '0');
      if (fedOn('sp500')) put(dotP, idx, norm(r.p, geo.bP), pyI); else if (dotP) dotP.setAttribute('opacity', '0');
      if (fedOn('nasdaq')) put(dotN, idx, norm(r.n, geo.bN), pyI); else if (dotN) dotN.setAttribute('opacity', '0');
      if (fedOn('dow')) put(dotW, idx, norm(r.w, geo.bW), pyI); else if (dotW) dotW.setAttribute('opacity', '0');
      var baseP = usFirst(rows, 'p'), baseN = usFirst(rows, 'n'), baseW = usFirst(rows, 'w');
      var rp = (baseP && r.p !== null) ? (r.p / baseP - 1) * 100 : null;
      var rn = (baseN && r.n !== null) ? (r.n / baseN - 1) * 100 : null;
      var rw = (baseW && r.w !== null) ? (r.w / baseW - 1) * 100 : null;
      var st = fedGapState(r.g);
      var rng = (r.rl === null || r.rl === undefined || Math.abs(r.r - r.rl) < 1e-9)
        ? fmt(r.r, 2) + '%' : fmt(r.rl, 2) + '~' + fmt(r.r, 2) + '%';
      tip.hidden = false;
      tip.innerHTML = '<b>' + fedMonthLabel(r.d) + '</b>' +
        '<span class="rate">기준금리 <b>' + rng + '</b></span>' +
        '<span class="us2">2년물 <b>' + (r.u2 === null || r.u2 === undefined ? '—' : fmt(r.u2, 2) + '%') +
          '</b> <em class="fed-gap ' + st.key + '">' + (r.g === null || r.g === undefined ? '—' : (r.g > 0 ? '+' : '') + fmt(r.g, 2) + '%p') + ' · ' + st.label + '</em></span>' +
        '<span class="sp500">S&amp;P 500 <b>' + fmt(r.p, 2) + '</b>' +
          (rp === null ? '' : ' <span class="dim">' + pct(rp, 1) + '</span>') + '</span>' +
        '<span class="nasdaq">나스닥 <b>' + fmt(r.n, 2) + '</b>' +
          (rn === null ? '' : ' <span class="dim">' + pct(rn, 1) + '</span>') + '</span>' +
        '<span class="dow">다우 <b>' + fmt(r.w, 2) + '</b>' +
          (rw === null ? '' : ' <span class="dim">' + pct(rw, 1) + '</span>') + '</span>' +
        (narrow ? '' : '<span class="dim">괄호 = 구간 시작 대비 수익률</span>');
      var left = px(idx) / W * rect.width;
      left = Math.max(narrow ? 72 : 90, Math.min(rect.width - (narrow ? 72 : 90), left));
      tip.style.left = left + 'px';
    }
    function leave() {
      if (cross) cross.setAttribute('opacity', '0');
      [dotR, dotP, dotN, dotW].forEach(function (d) { if (d) d.setAttribute('opacity', '0'); });
      tip.hidden = true;
    }
    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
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
      foldNote('국채금리 기준·한계', (B.note || '') +
        ((B.limits || []).length ? '<ul>' + B.limits.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' : ''));
  }

  /* ---------------------------------------------------------------- 스크리너 */
  /* 종목 발굴: ①투자 스타일 프리셋 ②자산/시장 ③타이밍 신호 ④기술적·가치 조건 ⑤정렬
     — 모든 판정은 수집된 실제 지표(signal·precision·supply·consensus)만 사용한다. */

  function screenGrade(s) {
    var p = s.precision || {};
    if (typeof p.grade === 'number') return p.grade;
    return (s.signal || {}).grade || 3;
  }
  function screenScore(s) {
    var p = s.precision || {};
    return typeof p.score === 'number' ? p.score : (screenGrade(s) - 3) * 25;
  }
  function screenKind(s) {
    if (s && s.chart10 && s.chart10.kind) return s.chart10.kind;
    var g = screenGrade(s);
    return g >= 4 ? 'buy' : (g === 3 ? 'neutral' : 'sell');
  }
  function ma200Pos(s) {
    var p = (s.ma_position_pct || {}).ma200;
    if (p !== null && p !== undefined) return p;
    var m = (s.ma || {}).ma200;
    return (m && s.close) ? (s.close / m - 1) * 100 : null;
  }

  /* ---------------------------------------------------------------- 🔥 C7 시장·상대강도 필터
     김직선 3지표 일봉 백테스트(2026-12-08, 한국 357종목·10년)에서 채택한 부분만 얹는다.
       C7 = ① 지수(코스피·코스닥·S&P 500)가 200일선 위 ② 종목 60거래일 수익률 > 그 시장 지수 60거래일 수익률
     필터를 빼면 20일 초과수익 +1.0%p, 걸면 +2.3%p (포트폴리오 CAGR 20.1%→25.0%, MDD −58.6%→−37.6%).
     수집기(fetch_data.py apply_c7_filter)가 넣은 c7 블록을 읽고, 예전 데이터면 차트의 일봉에서 직접 계산한다. */
  var C7_STATE = {
    lead:              { label: '🔥 시장 주도주',        short: '🔥주도',    score: 100, tone: 'buy' },
    strong_index_weak: { label: '⚡ 역풍 속 강세',       short: '⚡역풍강세', score: 45,  tone: 'neutral' },
    index_only:        { label: '🌊 시장 순풍·상대 약세', short: '🌊상대약세', score: 40,  tone: 'neutral' },
    weak:              { label: '🛡 약세 국면',          short: '🛡약세',    score: 10,  tone: 'sell' },
    unknown:           { label: '— 자료 없음',           short: '—',        score: 50,  tone: 'neutral' }
  };

  function c7StateOf(above, rs) {
    if (above === null || above === undefined || rs === null || rs === undefined) return 'unknown';
    if (above && rs > 0) return 'lead';
    if (!above && rs > 0) return 'strong_index_weak';
    if (above) return 'index_only';
    return 'weak';
  }

  function c7Of(s) {
    if (!s) return null;
    var c = s.c7;
    if (c && c.rs_60d !== undefined) {
      if (!c.label) {
        var d0 = C7_STATE[c.state || 'unknown'] || C7_STATE.unknown;
        c.label = d0.label; c.short = d0.short; c.score = d0.score; c.tone = d0.tone;
      }
      return c;
    }
    // 예전 데이터(수집 전) — 기준 지수와 겹치는 날로 60일 상대강도를 그 자리에서 계산한다.
    var bench = null;
    try { bench = rsBenchOf({ kind: 'stock', obj: s }); } catch (e) { bench = null; }
    var rs = (s.rs_60d === undefined) ? null : s.rs_60d;
    if (rs === null) {
      try {
        var r = bench ? rsCalc({ obj: s }, bench) : null;
        if (r && r.periods && r.periods[1]) rs = r.periods[1].ex;
      } catch (e2) { rs = null; }
    }
    var above = null, gap = null;
    if (bench) {
      if (bench.above_ma200 !== undefined) above = !!bench.above_ma200;
      else if (bench.close && (bench.ma || {}).ma200) above = bench.close > bench.ma.ma200;
      if (bench.ma200_gap_pct !== undefined) gap = bench.ma200_gap_pct;
      else if (bench.close && (bench.ma || {}).ma200) gap = (bench.close / bench.ma.ma200 - 1) * 100;
    }
    var state = c7StateOf(above, rs);
    var d = C7_STATE[state] || C7_STATE.unknown;
    return { available: rs !== null, bench: (bench || {}).key || '', bench_name: (bench || {}).name || '',
      rs_60d: rs, rs_strong: (rs !== null && rs > 0), index_above_ma200: above,
      index_ma200_gap_pct: gap, state: state, label: d.label, short: d.short,
      score: d.score, tone: d.tone, lead: state === 'lead', note: '' };
  }

  /* 표·카드에 붙는 C7 배지 — 주도주 · 역풍 속 강세(지수 아래에서도 상대강도 우위) ·
     약세인데 매수 신호가 잡힌 종목의 주의 배지. 상대강도가 약한 종목에는 배지를 달지 않는다(표가 지저분해진다). */
  function c7Badge(s) {
    var c = c7Of(s);
    if (!c || !c.available) return '';
    var tip = 'C7 — ' + (c.note || (c.label + ' · ' + (c.bench_name || '지수') + ' 대비 60일 ' +
      (c.rs_60d === null ? '—' : signed(c.rs_60d, 2) + '%p')));
    if (c.lead) return '<span class="c7-badge buy" title="' + escHtml(tip) + '">' + c.short + '</span>';
    if (c.state === 'strong_index_weak' && screenKind(s) === 'buy') {
      return '<span class="c7-badge cool" title="' + escHtml(tip) + '">' + c.short + '</span>';
    }
    if (c.state === 'weak' && screenKind(s) === 'buy') {
      return '<span class="c7-badge warn" title="' + escHtml(tip) + '">⚠ C7약세</span>';
    }
    return '';
  }
  function targetUpside(s) {
    var c = s.consensus || {};
    if (!c.target || !s.close) return null;
    return (c.target / s.close - 1) * 100;
  }
  function supplyNet(s) {
    var sp = s.supply || {};
    var f = sp.foreign, i = sp.institution;
    if ((f === null || f === undefined) && (i === null || i === undefined)) return null;
    return (f || 0) + (i || 0);
  }
  function atrPct(s) { return (((s.precision || {}).indicators || {}).atr || {}).pct; }
  function recentUpSignal(s) {
    var pat = (s.precision || {}).patterns || [];
    for (var i = 0; i < pat.length; i++) {
      var p = pat[i];
      if (p.dir !== 'up') continue;
      if (['ma_cross', 'macd_cross', 'divergence'].indexOf(p.type) < 0) continue;
      if (p.ago === null || p.ago === undefined || p.ago <= 10) return true;
    }
    return false;
  }

  /* ---------------------------------------------------------------- 투자 기간 3단 (⚡ 1일단타 · 📈 중기 · 🏦 장기)
     수집기(scripts/discovery_periods.py)가 종목마다 계산한 period_scores 를 그대로 쓴다.
     {scores:{d,m,l}, best:'d|m|l', why:{d,m,l}, fit:{...}} — 데이터에 없으면 화면에서 간단히 추정한다. */
  var PERIOD_DEFS = [
    { id: 'd', emoji: '⚡', label: '1일단타', keep: '당일', desc: '거래대금·거래량 배수·VWAP 지지·단기 모멘텀' },
    { id: 'm', emoji: '📈', label: '중기보유', keep: '2주~3개월', desc: '외인·기관 수급·추세·중기 모멘텀' },
    { id: 'l', emoji: '🏦', label: '장기보유', keep: '6개월~1년+', desc: 'PER·PBR·ROE·배당·200일선' }
  ];
  var PERIOD_ORDER = ['d', 'm', 'l'];
  function periodDef(id) {
    for (var i = 0; i < PERIOD_DEFS.length; i++) if (PERIOD_DEFS[i].id === id) return PERIOD_DEFS[i];
    return PERIOD_DEFS[1];
  }
  function periodMinFit() {
    var d = (STATE.data || {}).discovery || {};
    return typeof d.min_fit === 'number' ? d.min_fit : 60;
  }

  // 데이터에 period_scores 가 없을 때만 쓰는 간단 추정 — 기준은 수집기와 같다(가중치만 단순화).
  function estPeriodScores(s) {
    var c = s.candles || {};
    var closes = c.close || [], highs = c.high || [], lows = c.low || [], vols = c.volume || [];
    var n = closes.length;
    var close = numOrNull(s.close) || (n ? closes[n - 1] : null);
    function ret(k) {
      return (n > k && closes[n - k - 1]) ? (closes[n - 1] / closes[n - k - 1] - 1) * 100 : null;
    }
    function vwap(k) {
      if (n < k) return null;
      var pv = 0, vv = 0;
      for (var i = n - k; i < n; i++) {
        var tp = ((highs[i] || 0) + (lows[i] || 0) + (closes[i] || 0)) / 3;
        pv += tp * (vols[i] || 0); vv += (vols[i] || 0);
      }
      return vv ? pv / vv : null;
    }
    var us = s.market === 'US';
    var day = null, mid = null, lng = null, why = { d: '', m: '', l: '' };

    // ⚡ 단타 — 거래량 배수·VWAP 지지·RSI·거래대금
    var vr = numOrNull(s.volume_ratio);
    var vw = vwap(20);
    var dist = (vw && close) ? (close / vw - 1) * 100 : null;
    var rsi = numOrNull(s.rsi14);
    if (vr !== null || dist !== null) {
      var vs = vr === null ? 50 : clampNum(20 + vr * 26, 0, 100);
      var ps2 = dist === null ? 55 : clampNum(88 + dist * 4, 15, 100);
      var rs = rsi === null ? 55 : clampNum(40 + (rsi - 45) * 3, 20, 100);
      var val = (close && vols.length) ? close * vols[vols.length - 1] : null;
      var ls = val === null ? 50 : clampNum(25 + Math.log(val / (us ? 5e6 : 5e8) + 1) * 12, 10, 100);
      day = Math.round(clampNum(0.30 * vs + 0.35 * ps2 + 0.20 * rs + 0.15 * ls, 0, 100) * 10) / 10;
      if (vr !== null && vr < 1) day = Math.min(day, 58);
      why.d = (vr !== null ? '거래량 ' + fmt(vr, 1) + '배' : '') +
        (dist !== null ? (vr !== null ? ' · ' : '') + 'VWAP ' + (dist > 0 ? '+' : '') + fmt(dist, 1) + '%' : '');
    }

    // 📈 중기 — 수급·이평 배열·20일 모멘텀·OBV
    var net = supplyNet(s);
    var align = String(s.ma_alignment || '');
    var m20 = ret(20);
    var obv = ((((s.precision || {}).indicators) || {}).obv || {}).state || '';
    var ss = net === null ? null : (net > 0 ? 80 : 35);
    var ts = align.indexOf('정배열') >= 0 ? 88 : (align.indexOf('역배열') >= 0 ? 25 : 55);
    var ms = m20 === null ? null : clampNum(60 + m20 * 1.6, 10, 100);
    var fs = obv.indexOf('상승') >= 0 ? 80 : (obv.indexOf('하락') >= 0 ? 25 : 50);
    var parts = [[ss, 0.3], [ts, 0.35], [ms, 0.2], [fs, 0.15]].filter(function (x) { return x[0] !== null; });
    if (parts.length) {
      var tw = parts.reduce(function (a, b) { return a + b[1]; }, 0);
      mid = Math.round(parts.reduce(function (a, b) { return a + b[0] * b[1]; }, 0) / tw * 10) / 10;
      if (align.indexOf('역배열') >= 0) mid = Math.min(mid, 62);
      why.m = (net !== null && net > 0 ? '외인·기관 순매수' : '') +
        (align.indexOf('정배열') >= 0 ? (why.m ? ' · ' : '') + '이평 정배열' : '') +
        (m20 !== null ? (why.m ? ' · ' : '') + '20일 ' + (m20 > 0 ? '+' : '') + fmt(m20, 1) + '%' : '');
    }

    // 🏦 장기 — PER·PBR·ROE·배당·200일선
    var per = numOrNull(s.per), pbr = numOrNull(s.pbr), div = numOrNull(s.div_yield);
    var vq = s.strategies && s.strategies.value_quality || {};
    var roe = numOrNull(vq.roe);
    var ma200p = ma200Pos(s);
    var vals = [];
    if (per !== null && per > 0) vals.push([perScore(per), 0.14]);
    if (pbr !== null && pbr > 0) vals.push([pbrScore(pbr), 0.11]);
    if (roe !== null) vals.push([clampNum(30 + roe * 3.2, 0, 100), 0.25]);
    if (div !== null) vals.push([clampNum(18 + div * 22, 0, 100), 0.15]);
    if (ma200p !== null) vals.push([clampNum(74 + ma200p * 1.6, 8, 100), 0.20]);
    var dual = numOrNull(((s.strategies || {}).dual_momentum || {}).mom_12_1_pct);
    if (dual !== null) vals.push([clampNum(60 + dual * 0.5, 10, 100), 0.15]);
    if (vals.length) {
      var lw = vals.reduce(function (a, b) { return a + b[1]; }, 0);
      lng = Math.round(vals.reduce(function (a, b) { return a + b[0] * b[1]; }, 0) / lw * 10) / 10;
      why.l = (per !== null && per > 0 ? 'PER ' + fmt(per, 1) + '배' : '') +
        (roe !== null ? (why.l ? ' · ' : '') + 'ROE ' + fmt(roe, 1) + '%' : '') +
        (div !== null && div > 0 ? (why.l ? ' · ' : '') + '배당 ' + fmt(div, 1) + '%' : '');
    }

    var scores = { d: day, m: mid, l: lng };
    var best = null, bv = -1;
    PERIOD_ORDER.forEach(function (k) { if (scores[k] !== null && scores[k] > bv) { bv = scores[k]; best = k; } });
    var fit = {};
    PERIOD_ORDER.forEach(function (k) { fit[k] = scores[k] !== null && scores[k] >= periodMinFit(); });
    return { scores: scores, best: best, why: why, fit: fit, est: true };
  }

  function periodScoresOf(s) {
    if (!s) return null;
    var ps = s.period_scores;
    if (ps && ps.scores) return ps;
    if (!STATE.psEst) STATE.psEst = {};
    var k = String(s.code);
    if (!STATE.psEst[k]) STATE.psEst[k] = estPeriodScores(s);
    return STATE.psEst[k];
  }

  // 추천 기간 배지 — 점수에 따라 진하기를 달리해 낮은 점수를 과장하지 않는다.
  function periodBadge(id, score, opts) {
    opts = opts || {};
    var d = periodDef(id);
    if (!d || score === null || score === undefined) return '<span class="per-badge none">기간 —</span>';
    var tone = score >= 70 ? ' hi' : (score >= periodMinFit() ? ' fit' : ' low');
    return '<span class="per-badge ' + d.id + tone + '" title="' + escHtml(d.label + ' ' + d.keep + ' · 적합도 ' + fmt(score, 1) + '/100') + '">' +
      d.emoji + ' ' + d.label + (opts.noScore ? '' : ' <b>' + fmt(score, 0) + '</b>') + '</span>';
  }

  // 투자 스타일 프리셋
  var PRESETS = [
    { id: 'value-bounce', label: '💎 저평가 + 바닥 탈출', hint: 'PER 20배·PBR 1.2배 이하이면서 매수 신호 또는 과매도',
      test: function (s) {
        var cheap = (((s.per || 0) > 0 && s.per <= 20) || ((s.pbr || 0) > 0 && s.pbr <= 1.2));
        return cheap && (screenGrade(s) >= 4 || (s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 <= 45));
      } },
    { id: 'pullback', label: '🌊 우상향 눌림목', hint: '200일선 위(장기 상승) + 20일선이 잠시 아래로(단기 조정)',
      test: function (s) {
        var p = ma200Pos(s);
        return p !== null && p > 0 && (s.ma20_slope_pct || 0) < 0;
      } },
    { id: 'dividend', label: '🛡 고배당·안정', hint: '배당수익률 1.5% 이상 + 하루 변동 4.5% 이하',
      test: function (s) {
        var a = atrPct(s);
        return (s.div_yield || 0) >= 1.5 && (a === null || a === undefined || a <= 4.5);
      } },
    { id: 'etf-trend', label: '🧭 ETF 추세 강세', hint: 'ETF 중 차트 점수 매수 우위',
      test: function (s) { return isEtfAsset(s) && (screenKind(s) === 'buy' || screenGrade(s) >= 4); } },
    /* ---- 검증된 4대 투자 기법 (수집기가 일봉·수급으로 미리 계산한 전략 지표) ---- */
    { id: 'dual', group: 'verified', label: '🏃 듀얼 모멘텀(12-1)',
      hint: '최근 1년 수익률에서 직전 1개월을 뺀 12-1 모멘텀 > 0 · 지수 MA200 시장 필터 병기',
      test: function (s) { var st = stgOf(s, 'dual_momentum'); return !!(st && st.pass); },
      score: function (s) { var st = stgOf(s, 'dual_momentum'); return (st && st.mom_12_1_pct !== null && st.mom_12_1_pct !== undefined) ? st.mom_12_1_pct : -999; },
      badge: function (s) { var st = stgOf(s, 'dual_momentum'); return (st && st.mom_12_1_pct !== null && st.mom_12_1_pct !== undefined) ? '12-1 모멘텀 ' + pct(st.mom_12_1_pct, 1) : ''; } },
    { id: 'valqual', group: 'verified', label: '💎 가치＋퀄리티(마법공식)',
      hint: '같은 시장 안 저PER·저PBR 백분위 + ROE·이익률 백분위 → 싸면서 돈 잘 버는 종목',
      test: function (s) { var st = stgOf(s, 'value_quality'); return !!(st && st.pass); },
      score: function (s) { var st = stgOf(s, 'value_quality'); return (st && st.score !== null && st.score !== undefined) ? st.score : -999; },
      badge: function (s) { var st = stgOf(s, 'value_quality');
        return (st && st.score !== null && st.score !== undefined) ? '가치 ' + fmt(st.value_score, 0) + '·퀄리티 ' + fmt(st.quality_score, 0) + ' = ' + fmt(st.score, 0) + '점' : ''; } },
    { id: 'vcp', group: 'verified', label: '📈 신고가 돌파·VCP 눌림',
      hint: '52주 고점 -10% 이내 + 거래량 돌파, 또는 고점 -15% 이내 + MA20·MA50 위 ATR 수축 눌림목',
      test: function (s) { var st = stgOf(s, 'vcp'); return !!(st && st.pass); },
      score: function (s) { return (s.from_high52_pct === null || s.from_high52_pct === undefined) ? -999 : s.from_high52_pct; },
      badge: function (s) { var st = stgOf(s, 'vcp');
        if (!st || !st.pass) return '';
        return '고점 ' + pct(s.from_high52_pct, 1) + ' · ' + (st.stage || '눌림목') +
          (st.atr_contract !== null && st.atr_contract !== undefined ? ' · ATR×' + fmt(st.atr_contract, 2) : ''); } },
    { id: 'supply', group: 'verified', label: '🤝 외인·기관 수급 + 정배열',
      hint: 'MA20 > MA60 정배열 + 외국인·기관 순매수(둘 다면 쌍끌이) · 미국·ETF는 정배열+거래량',
      test: function (s) { var st = stgOf(s, 'supply_trend'); return !!(st && st.pass); },
      score: function (s) { var st = stgOf(s, 'supply_trend') || {};
        return (st.both ? 1000 : 0) + (s.volume_ratio || 0) * 10; },
      badge: function (s) { var st = stgOf(s, 'supply_trend'); return (st && st.basis) ? st.basis : ''; } },
    /* C7 — 김직선 3지표 백테스트에서 채택한 시장·상대강도 필터(진입 신호가 아니라 필터) */
    { id: 'c7', group: 'verified', label: '🔥 시장주도(C7)',
      hint: '지수(코스피·코스닥·S&P 500) 200일선 위 + 종목 60거래일 상대강도 > 0 — 시장 대비 강한 주도주',
      test: function (s) { var c = c7Of(s); return !!(c && c.lead); },
      score: function (s) { var c = c7Of(s); return (c && c.rs_60d !== null && c.rs_60d !== undefined) ? c.rs_60d : -999; },
      badge: function (s) { var c = c7Of(s);
        if (!c || c.rs_60d === null || c.rs_60d === undefined) return '';
        return 'C7 · ' + (c.bench_name || '지수') + ' 대비 ' + signed(c.rs_60d, 1) + '%p'; } }
  ];

  /* 시장 분리 세그먼트 — 한국 주식 / 미국 주식 / ETF / 전체.
     각 시장 안에서 1위부터 순위와 TOP 3를 따로 매기고, '전체'는 한국·미국 TOP 3를
     각각 따로 보여 주어 두 시장이 한 순위에서 섞이지 않게 한다. */
  var ASSET_FILTERS = [
    { id: 'KR', emoji: '🇰🇷', label: '한국 주식', desc: '국내 상장 주식만 (ETF 제외)',
      test: function (s) { return s.market === 'KR' && !isEtfAsset(s); } },
    { id: 'US', emoji: '🇺🇸', label: '미국 주식', desc: '미국 상장 주식만 (ETF 제외)',
      test: function (s) { return s.market === 'US' && !isEtfAsset(s); } },
    { id: 'ETF', emoji: '📊', label: 'ETF', desc: '국내·미국 ETF만',
      test: function (s) { return isEtfAsset(s); } },
    { id: 'ALL', emoji: '🌐', label: '전체', desc: '한국·미국 주식 + ETF 전체',
      test: function () { return true; } }
  ];
  function assetFilter(id) {
    return ASSET_FILTERS.filter(function (a) { return a.id === id; })[0] || ASSET_FILTERS[3];
  }
  // 순위·TOP 3를 매기는 시장 묶음 — ETF는 국내·미국을 함께 본다.
  function marketGroup(s) {
    if (isEtfAsset(s)) return 'ETF';
    return s.market === 'US' ? 'US' : 'KR';
  }
  function marketBadge(s) {
    var g = marketGroup(s);
    if (g === 'ETF') return '<span class="mkt-badge etf">📊 ETF</span>';
    if (g === 'US') return '<span class="mkt-badge us">🇺🇸 미국</span>';
    return '<span class="mkt-badge kr">🇰🇷 한국</span>';
  }
  var TIMING_FILTERS = [
    { id: 'ALL', label: '전체', test: function () { return true; } },
    // 타이밍 칩은 표의 신호 배지와 같은 기준(10대 기법 가중치 점수)을 쓴다.
    { id: 'buy', label: '매수', test: function (s) { return screenKind(s) === 'buy'; } },
    { id: 'neutral', label: '중립', test: function (s) { return screenKind(s) === 'neutral'; } },
    { id: 'sell', label: '매도', test: function (s) { return screenKind(s) === 'sell'; } }
  ];
  var CONDITIONS = [
    { id: 'rs', label: '상대강도>지수', hint: 'C7 ② — 종목 60거래일 수익률이 그 시장 지수보다 높은 종목(지수가 200일선 아래라도 주도 후보)',
      test: function (s) { var c = c7Of(s); return !!(c && c.available && c.rs_strong); } },
    { id: 'ma200', label: '200일선 위', hint: '장기 흐름이 살아 있는 종목',
      test: function (s) { var p = ma200Pos(s); return p !== null && p > 0; } },
    { id: 'rsi35', label: '과매도(RSI≤35)', hint: '많이 빠져 반등이 나올 수 있는 종목',
      test: function (s) { return s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 <= 35; } },
    { id: 'golden', label: '골든크로스·강세', hint: '최근 10거래일 안에 상향 교차·강세 다이버전스',
      test: function (s) { return recentUpSignal(s); } },
    { id: 'vol15', label: '거래량 1.5배+', hint: '평소보다 거래가 1.5배 이상',
      test: function (s) { return (s.volume_ratio || 0) >= 1.5; } },
    { id: 'per15', label: 'PER≤15', hint: '이익에 비해 주가가 낮은 편',
      test: function (s) { return (s.per || 0) > 0 && s.per <= 15; } },
    { id: 'pbr1', label: 'PBR≤1', hint: '회사 순자산보다 주가가 낮은 편',
      test: function (s) { return (s.pbr || 0) > 0 && s.pbr <= 1; } },
    { id: 'div2', label: '배당 2%+', hint: '배당수익률 2% 이상',
      test: function (s) { return (s.div_yield || 0) >= 2; } },
    { id: 'upside', label: '목표가 여력 15%+', hint: '증권가 목표주가까지 15% 이상 남은 종목',
      test: function (s) { var u = targetUpside(s); return u !== null && u >= 15; } },
    { id: 'foreign', label: '외인+기관 순매수', hint: '외국인과 기관 합계가 순매수',
      test: function (s) { var n = supplyNet(s); return n !== null && n > 0; } },
    { id: 'paperhold', label: '🏆 모의투자 보유', hint: '모의투자 A~L 12팀이 지금 실제로 보유 중인 종목만',
      test: function (s) { return paperHeldTeams(s.code).length > 0; } }
  ];
  var SORTS = [
    { key: 'priority', label: '투자 우선순위 순', dir: -1 },
    { key: 'period', label: '기간 적합도 높은 순', dir: -1 },
    { key: 'score', label: '매수 점수 높은 순', dir: -1 },
    { key: 'rs_60d', label: '60일 상대강도 높은 순', dir: -1 },
    { key: 'upside', label: '목표가 여력 큰 순', dir: -1 },
    { key: 'rsi14', label: 'RSI 낮은 순', dir: 1 },
    { key: 'supply_net', label: '외인·기관 수급 많은 순', dir: -1 },
    { key: 'change_pct', label: '등락률 높은 순', dir: -1 },
    { key: 'market_cap', label: '시가총액 큰 순', dir: -1 }
  ];

  var SCREEN_COLUMNS = [
    { key: 'name', label: '종목', type: 'text' },
    { key: 'signal', label: '신호', type: 'sig' },
    { key: 'period', label: '추천 기간', type: 'text' },
    { key: 'close', label: '현재가', type: 'num' },
    { key: 'change_pct', label: '등락률', type: 'pct' },
    { key: 'upside', label: '목표여력', type: 'pct' },
    { key: 'per', label: 'PER', type: 'num1' },
    { key: 'pbr', label: 'PBR', type: 'num2' },
    { key: 'div_yield', label: '배당%', type: 'num2' },
    { key: 'rsi14', label: 'RSI', type: 'num1' },
    { key: 'volume_ratio', label: '거래량배', type: 'num2' },
    { key: '__act', label: '바로가기', type: 'text' }
  ];

  function macdRel(s) {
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

  function screenValue(s, key) {
    if (key === 'score' || key === 'signal') return screenScore(s) || screenGrade(s);
    if (key === 'priority') {
      var b = (STATE.pmap || {})[String(s.code)];
      return b ? b.value : 0;
    }
    if (key === 'period') {
      var pr2 = (STATE.pmap || {})[String(s.code)];
      var ps2 = pr2 && pr2.ps;
      if (!ps2) return null;
      var id2 = STATE.periodSel && STATE.periodSel !== 'ALL' ? STATE.periodSel : ps2.best;
      return (ps2.scores || {})[id2];
    }
    if (key === 'upside') return targetUpside(s);
    if (key === 'rs_60d') { var c7s = c7Of(s); return (c7s && c7s.rs_60d !== null && c7s.rs_60d !== undefined) ? c7s.rs_60d : null; }
    if (key === 'supply_net') return supplyNet(s);
    if (key === 'macd_rel') return macdRel(s);
    return s[key];
  }

  // 한 줄 이유 — 실제 지표에서만 만든다.
  function screenReason(s) {
    var bits = [];
    // C7 주도주는 맨 앞에 — 시장 대비 강한 종목이라는 사실이 가장 먼저 보여야 한다.
    var c7r = c7Of(s);
    if (c7r && c7r.lead) bits.push('C7 주도주(60일 ' + signed(c7r.rs_60d, 1) + '%p)');
    else if (c7r && c7r.available && c7r.rs_strong) bits.push('60일 상대강도 +' + fmt(c7r.rs_60d, 1) + '%p');
    // 검증 전략(4기법) 충족을 이유의 앞쪽에 먼저 보여 준다.
    var sg = priorityStrategy(s);
    if (sg && sg.count) bits.push(sg.count >= 2 ? ('검증 전략 ' + sg.count + '개: ' + sg.labels.join('·')) : sg.labels[0]);
    var net = supplyNet(s);
    if (net !== null && net > 0) bits.push('외인·기관 순매수');
    var p = ma200Pos(s);
    if (p !== null && p > 0) bits.push('200일선 위');
    if (s.ma_alignment === '정배열') bits.push('이평 정배열');
    if (s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 <= 35) bits.push('과매도 반등 자리');
    else if (s.rsi14 !== null && s.rsi14 !== undefined && s.rsi14 >= 70) bits.push('과열 주의');
    if ((s.volume_ratio || 0) >= 1.5) bits.push('거래량 급증');
    var up = targetUpside(s);
    if (up !== null && up >= 15) bits.push('목표가 여력 ' + up.toFixed(0) + '%');
    if ((s.div_yield || 0) >= 3) bits.push('배당 ' + s.div_yield.toFixed(1) + '%');
    if (!bits.length) {
      var g = screenGrade(s);
      bits.push(g >= 4 ? '차트 신호 매수 우위' : (g === 3 ? '방향을 지켜보는 구간' : '차트 신호 매도 우위'));
    }
    return bits.slice(0, 3).join(' + ');
  }

  /* ---------------------------------------------------------------- 투자 우선순위
     종목 발굴 목록의 '1위부터' 순위를 정하는 종합 점수(0~100).
     축과 비중: 차트·타이밍 30% · 목표가 여력·컨센서스 20% · 수급·거래량 15% · 실적·밸류에이션 15%
     · 검증 전략 20%(12-1 모멘텀 · 마법공식 · VCP · 쌍끌이 정배열 충족 수 + 강도)
     · C7 시장·상대강도 12%(지수 200일선 위 · 60일 상대강도 > 0).
     값이 없는 축(ETF의 목표가·재무, 미국 종목의 외국인·기관 수급 등)은 그 비중을 빼고
     남은 비중으로 100점 만점 환산한다. 매도 신호 종목은 감점해 1~3위에 올라오지 않게 한다. */

  var PRIORITY_W = { chart: 0.30, target: 0.20, supply: 0.15, funda: 0.15, strat: 0.20, c7: 0.12 };
  var PRIORITY_ORDER = ['chart', 'target', 'supply', 'funda', 'strat', 'c7'];

  function clampNum(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function numOrNull(v) {
    if (v === null || v === undefined || v === '') return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }

  // 종목의 13대 기법 가중치 점수(수집 단계 계산값 우선, 없으면 일봉에서 직접 계산)
  // · 기본은 데이터 기반 '최적 가중치' 점수이고, 표준 가중치로 전환해 볼 수 있다(STATE.c10mode).
  function optWeights() {
    var d = STATE.data || {};
    var pt = d.paper_trading || {};
    var fa = pt.factor_analysis || d.factor_analysis || null;
    return (fa && fa.recommended_weights) || null;
  }
  function weightModeIsOpt() { return STATE.c10mode !== 'std' && !!optWeights(); }
  function optScoreOf(s) {
    if (!s) return null;
    if (s.chart10_opt && typeof s.chart10_opt.score === 'number') return s.chart10_opt.score;
    var w = optWeights();
    if (!w) return null;
    var c10 = (s.chart10 && s.chart10.items && s.chart10.items.length) ? s.chart10
      : ((s.candles && (s.candles.close || []).length >= 30) ? chart10Latest(s.candles) : null);
    if (!c10 || !c10.items || !c10.items.length) return null;
    var tot = 0, ws = 0;
    c10.items.forEach(function (it) {
      var ww = (w[it.key] === undefined) ? 0 : w[it.key];
      tot += it.score * ww; ws += ww;
    });
    return ws ? tot / ws : null;
  }
  function chart10ScoreOf(s) {
    if (weightModeIsOpt()) {
      var o = optScoreOf(s);
      if (o !== null && o !== undefined) return o;
    }
    if (s && s.chart10 && typeof s.chart10.score === 'number') return s.chart10.score;
    if (s && s.candles && (s.candles.close || []).length >= 30) {
      var w = chart10Latest(s.candles);
      return w ? w.score : null;
    }
    return null;
  }

  // 10대 기법(가중치) 신호 개수 — 계산값이 없으면 예전 5기법 신호로 대신한다.
  function techCounts(s) {
    if (s && s.chart10 && s.chart10.counts) {
      return { buy: s.chart10.counts.buy || 0, neutral: s.chart10.counts.neutral || 0,
               sell: s.chart10.counts.sell || 0 };
    }
    var t = s.techniques || {}, c = { buy: 0, neutral: 0, sell: 0 };
    ['ma', 'bb', 'macd', 'rsi', 'ichimoku'].forEach(function (k) {
      var b = (t[k] || {}).bias;
      if (b === 'buy') c.buy++;
      else if (b === 'sell') c.sell++;
      else if (b) c.neutral++;
    });
    return c;
  }

  // ① 차트·타이밍: 10대 기법 가중치 점수(80%) + 4축 정밀 점수(20%) + 최근 교차·다이버전스 패턴
  function priorityChart(s) {
    var p = s.precision || {};
    var base = (typeof p.score === 'number') ? p.score : (screenGrade(s) - 3) * 12;
    var c = techCounts(s);
    var pat = 0;
    (p.patterns || []).forEach(function (pt) {
      var ago = pt.ago;
      if (ago !== null && ago !== undefined && ago > 10) return;
      var w = numOrNull(pt.weight) || 1;
      pat += (pt.dir === 'up' ? 1 : (pt.dir === 'down' ? -1 : 0)) * w * 3;
    });
    pat = clampNum(pat, -9, 9);
    var c10 = chart10ScoreOf(s);
    var score = (c10 === null)
      ? clampNum(50 + base * 0.45 + (c.buy - c.sell) * 3 + pat, 0, 100)
      : clampNum(0.8 * c10 + 0.2 * (50 + base * 0.45) + pat * 0.6, 0, 100);
    return { score: score, base: base, c10: c10, buy: c.buy, sell: c.sell };
  }

  // ② 목표가 여력·컨센서스: 증권가 목표주가까지의 상승여력 65% + 투자의견 35%
  function priorityTarget(s) {
    var up = targetUpside(s);
    var op = numOrNull((s.consensus || {}).opinion);
    var t = 0, w = 0;
    if (up !== null) { t += clampNum(50 + up * 0.6, 0, 100) * 0.65; w += 0.65; }
    if (op !== null) { t += clampNum((op - 3) / 1.5 * 100, 0, 100) * 0.35; w += 0.35; }
    if (!w) return null;
    return { score: t / w, upside: up, opinion: op };
  }

  // ③ 수급·거래량: 외국인+기관 순매수 55% + OBV 흐름 25% + 거래량 배수 20%
  /* ⑤ 검증 전략 — 4기법 충족 비율 75% + 충족 기법의 강도 25%.
     충족 수가 많을수록, 각 기법의 신호가 강할수록 높다.
     · 듀얼 모멘텀: 12-1 모멘텀 > 0, 강도 = 모멘텀/50
     · 가치+퀄리티: 마법공식 점수(0~100), 강도 = 점수/100
     · 신고가·VCP: 52주 고점 근접도, 강도 = (100 + 고점대비%)/100
     · 쌍끌이 정배열: 외국인·기관 둘 다 순매수면 강도 1.0, 한쪽만 0.6 */
  function priorityStrategy(s) {
    var st = s && s.strategies;
    if (!st) return null;
    var fh = (s.from_high52_pct === null || s.from_high52_pct === undefined) ? -100 : s.from_high52_pct;
    var slots = [
      { key: 'dual_momentum', label: '12-1 모멘텀 상위',
        strength: function (x) { return (x && x.mom_12_1_pct !== null && x.mom_12_1_pct !== undefined) ? clampNum(x.mom_12_1_pct / 50, 0, 1) : 0; } },
      { key: 'value_quality', label: '마법공식 우량가치',
        strength: function (x) { return (x && x.score !== null && x.score !== undefined) ? clampNum(x.score / 100, 0, 1) : 0; } },
      { key: 'vcp', label: 'VCP', shortLabel: true,
        strength: function () { return clampNum((100 + fh) / 100, 0, 1); } },
      { key: 'supply_trend', label: '쌍끌이 정배열', tighter: true,
        strength: function (x) { return x ? (x.both ? 1 : 0.6) : 0; }, label2: '정배열+거래량' }
    ];
    var hits = [], labels = [], strs = [];
    slots.forEach(function (sl) {
      var x = st[sl.key] || {};
      if (!x.pass) return;
      hits.push(sl.key);
      labels.push(sl.key === 'vcp' ? ('VCP ' + (x.stage || '눌림목')) : (sl.key === 'supply_trend' && !x.both ? sl.label2 : sl.label));
      strs.push(sl.strength(x));
    });
    var ratio = hits.length / slots.length;
    var strength = strs.length ? strs.reduce(function (a, b) { return a + b; }, 0) / strs.length : 0;
    return { score: 100 * (0.75 * ratio + 0.25 * strength), hits: hits, labels: labels, count: hits.length };
  }

  function prioritySupply(s) {
    var sp = s.supply || {};
    var f = numOrNull(sp.foreign), i = numOrNull(sp.institution);
    var obv = ((s.precision || {}).indicators || {}).obv || {};
    var vr = numOrNull(s.volume_ratio);
    var t = 0, w = 0, net = null, both = false;
    if (f !== null || i !== null) {
      net = (f || 0) + (i || 0);
      var sc;
      if (f !== null && i !== null) {
        both = f > 0 && i > 0;
        sc = both ? 95 : (f > 0 || i > 0 ? 68 : (f < 0 && i < 0 ? 18 : 34));
      } else {
        sc = (f !== null ? f : i) > 0 ? 78 : 26;
      }
      t += sc * 0.55; w += 0.55;
    }
    if (obv.state) {
      var st = String(obv.state);
      t += (st.indexOf('상승') >= 0 ? 80 : (st.indexOf('하락') >= 0 ? 24 : 50)) * 0.25; w += 0.25;
    }
    if (vr !== null) { t += clampNum(35 + vr * 30, 0, 100) * 0.20; w += 0.20; }
    if (!w) return null;
    return { score: t / w, net: net, both: both, obv: obv.state || null, volRatio: vr };
  }

  // ④ 실적·밸류에이션: 매출 성장률 30% + 영업이익률 25% + ROE 25% + PER·PBR 20%
  function fundaInputs(s) {
    var rep = companyByCode(s.code) || {};
    var earn = rep.earnings || {};
    var ann = earn.annual_yoy || {};
    var yoy = numOrNull(s.yoy_revenue);
    if (yoy === null) yoy = numOrNull(earn.revenue_yoy);
    if (yoy === null) yoy = numOrNull(ann.revenue_yoy);
    var opm = numOrNull(s.op_margin);
    if (opm === null) opm = numOrNull(earn.op_margin);
    var roe = numOrNull(s.roe);
    if (roe === null) roe = numOrNull(rep.roe);
    return { yoy: yoy, opm: opm, roe: roe, per: numOrNull(s.per), pbr: numOrNull(s.pbr) };
  }

  function perScore(per) {
    if (per === null || per <= 0) return null;
    if (per <= 8) return 92;
    if (per <= 12) return 82;
    if (per <= 18) return 70;
    if (per <= 25) return 58;
    if (per <= 40) return 42;
    return 26;
  }
  function pbrScore(pbr) {
    if (pbr === null || pbr <= 0) return null;
    if (pbr <= 0.7) return 92;
    if (pbr <= 1.2) return 80;
    if (pbr <= 2.0) return 66;
    if (pbr <= 4.0) return 50;
    if (pbr <= 8.0) return 35;
    return 22;
  }

  function priorityFunda(s) {
    var f = fundaInputs(s);
    var ps = perScore(f.per), bs = pbrScore(f.pbr);
    var val = null;
    if (ps !== null && bs !== null) val = ps * 0.5 + bs * 0.5;
    else if (ps !== null) val = ps;
    else if (bs !== null) val = bs;
    var t = 0, w = 0;
    if (f.yoy !== null) { t += clampNum(50 + f.yoy * 1.2, 0, 100) * 0.30; w += 0.30; }
    if (f.opm !== null) { t += clampNum(38 + f.opm * 1.6, 0, 100) * 0.25; w += 0.25; }
    if (f.roe !== null) { t += clampNum(35 + f.roe * 3.2, 0, 100) * 0.25; w += 0.25; }
    if (val !== null) { t += val * 0.20; w += 0.20; }
    if (!w) return null;
    return { score: t / w, inputs: f, valuation: val };
  }

  // 종합 점수 — 가용한 축의 비중 합으로 나눠 100점 만점 환산
  /* ⑥ C7 시장·상대강도 — 주도주는 +, 약세 국면은 −로 매수 강도를 조정하는 축(12%).
     13대 지표(차트 30%)의 정체성은 그대로 두고 시장 국면만 앞에 덧붙인다. */
  function priorityC7(s) {
    var c = c7Of(s);
    if (!c) return null;
    return { score: c.score, state: c.state, rs: c.rs_60d, lead: c.lead,
      label: c.label, bench: c.bench_name, above: c.index_above_ma200 };
  }

  function priorityOf(s) {
    var pillar = {
      chart: priorityChart(s),
      target: priorityTarget(s),
      supply: prioritySupply(s),
      funda: priorityFunda(s),
      strat: priorityStrategy(s),
      c7: priorityC7(s)
    };
    var t = 0, w = 0;
    PRIORITY_ORDER.forEach(function (k) {
      if (!pillar[k]) return;
      t += pillar[k].score * PRIORITY_W[k];
      w += PRIORITY_W[k];
    });
    var raw = w ? t / w : 50;
    // 🌐 외부 매크로 변수 반영 — 방어/공격/중립 국면에 따라 업종·밸류에 ±4점 가감
    var mj = macroAdjOf(s);
    var rawAdj = clampNum(raw + mj.adj, 0, 100);
    var kind = screenKind(s);
    var value = rawAdj, penalty = false;
    if (kind === 'sell') {
      // 매도 신호는 점수 상한을 두어, 사기 좋은 종목보다 항상 아래에 놓이게 한다.
      // (상한 안에서는 원래 점수 순서를 유지해 동점으로 뭉치지 않게 한다.)
      value = Math.min(rawAdj * 0.8, 45 + (rawAdj / 100) * 1.4);
      penalty = true;
    }
    return {
      value: Math.round(value * 10) / 10,
      raw: Math.round(raw * 10) / 10,
      kind: kind, covered: Math.round(w * 100) / 100, penalty: penalty,
      pillar: pillar, rank: 0, macro: mj
    };
  }

  // 선정 핵심 이유 — 점수에 가장 크게 기여한 축에서 쉬운 말로 1~2가지를 고른다.
  // 🎯 최적 가중치 배너(종목 발굴) — 기본값은 데이터 기반 최적 가중치, 표준 가중치와 바로 비교할 수 있다.
  function weightModeBarHtml() {
    var w = optWeights();
    if (!w) return '';
    var on = weightModeIsOpt();
    var pt = (STATE.data && STATE.data.paper_trading) || {};
    var fa = pt.factor_analysis || (STATE.data && STATE.data.factor_analysis) || {};
    var top = C10.slice().sort(function (a, b) {
      return ((w[b.key] || 0) - (w[a.key] || 0)) || (a.w - b.w);
    }).slice(0, 3);
    return '<div class="wmode-bar' + (on ? ' on' : '') + '">' +
      '<span class="wmode-badge">' + (on ? '🎯 최적 가중치 적용 중' : '📐 표준 가중치 적용 중') + '</span>' +
      '<span class="wmode-top">' + top.map(function (t) {
        return t.name + ' <b>' + (w[t.key] || 0) + '%</b>';
      }).join(' · ') + '</span>' +
      '<span class="hint">' + (fa.samples ? '10일 수익 연관성 ' + fmt(fa.samples, 0) + '구간' : '') +
        '</span>' +
      '<button class="chip' + (on ? ' on' : '') + '" data-wmode="' + (on ? 'std' : 'opt') + '" title="' +
        (on ? '기준선(13대 기법 표준 가중치)으로 다시 보기' : '10일 수익률로 검증한 최적 가중치로 다시 보기') + '">' +
        (on ? '표준으로' : '🎯 최적용') + '</button></div>';
  }

  // 선정 핵심 이유 — 점수에 가장 크게 기여한 축에서 쉬운 말로 1~2가지를 고른다.
  function priorityReason(s, pr) {
    var c = pr.pillar.chart, tg = pr.pillar.target, sp = pr.pillar.supply, fd = pr.pillar.funda;
    var sg = pr.pillar.strat;
    var cand = [];
    if (c && c.c10 !== null && c.c10 !== undefined && c.c10 >= 55) {
      cand.push({ w: PRIORITY_W.chart * c.score,
        t: (weightModeIsOpt() ? '최적 가중치 차트 점수 ' : '13대 차트 점수 ') + fmt(c.c10, 0) + '점' });
    } else if (c && c.buy > c.sell) {
      cand.push({ w: PRIORITY_W.chart * c.score, t: '차트 매수 신호 ' + c.buy + '개(13개 중)' });
    }
    if (tg && tg.upside !== null && tg.upside >= 15) cand.push({ w: PRIORITY_W.target * tg.score, t: '목표가까지 ' + (tg.upside > 0 ? '+' : '') + Math.round(tg.upside) + '% 여력' });
    if (sp && sp.both) cand.push({ w: PRIORITY_W.supply * sp.score, t: '외국인·기관 동반 순매수' });
    else if (sp && sp.net !== null && sp.net > 0) cand.push({ w: PRIORITY_W.supply * sp.score, t: '외국인·기관 순매수' });
    if (fd && fd.inputs.yoy !== null && fd.inputs.yoy >= 15) cand.push({ w: PRIORITY_W.funda * fd.score, t: '매출 ' + (fd.inputs.yoy > 0 ? '+' : '') + Math.round(fd.inputs.yoy) + '% 성장' });
    if (fd && fd.inputs.per !== null && fd.inputs.per > 0 && fd.inputs.per <= 12) cand.push({ w: PRIORITY_W.funda * fd.score, t: 'PER ' + fmt(fd.inputs.per, 1) + '배로 저렴' });
    if (fd && fd.inputs.roe !== null && fd.inputs.roe >= 15) cand.push({ w: PRIORITY_W.funda * fd.score, t: 'ROE ' + fmt(fd.inputs.roe, 1) + '% 수익성' });
    if (sg && sg.count) {
      cand.push({ w: PRIORITY_W.strat * sg.score * 1.15,
        t: sg.count >= 2 ? '검증 전략 ' + sg.count + '개 충족 — ' + sg.labels.join(' · ') : sg.labels[0] + ' 충족' });
    }
    var c7 = pr.pillar.c7;
    if (c7 && c7.lead) {
      cand.push({ w: PRIORITY_W.c7 * 100 * 1.2, t: 'C7 주도주 — ' + (c7.bench || '지수') + ' 대비 60일 ' +
        (c7.rs === null ? '—' : signed(c7.rs, 1) + '%p') });
    } else if (c7 && c7.state === 'weak') {
      cand.push({ w: PRIORITY_W.c7 * 60, t: 'C7 약세 — 지수 200일선 아래·상대강도 열위' });
    }
    cand.sort(function (a, b) { return b.w - a.w; });
    var out = cand.slice(0, 2).map(function (x) { return x.t; });
    if (!out.length) {
      out.push(pr.kind === 'sell' ? '차트 신호 매도 우위 — 추격보다 관망' : '차트·수급이 엇갈리는 중립 구간');
    }
    if (pr.kind === 'sell') out.unshift('차트 신호 매도 우위');
    if (pr.covered < 0.6) out = out.slice(0, 1).concat('지표가 적어 차트 추세 중심으로 평가');
    // 🌐 매크로 가감이 있으면 근거에 함께 남긴다(문장이 길어지지 않게 앞 항목 하나만 유지).
    var mtxt = (pr.macro && pr.macro.adj) ? '🌐 ' + pr.macro.why + ' ' +
      (pr.macro.adj > 0 ? '+' : '') + pr.macro.adj + '점' : '';
    if (mtxt) return out.slice(0, 1).concat(mtxt).join(' · ');
    return out.slice(0, 2).join(' · ');
  }

  function rankCell(rank, score) {
    var tip = (score === null || score === undefined) ? '' : ' title="투자 우선순위 ' + fmt(score, 1) + '점"';
    if (!rank) return '<span class="rank-num"' + tip + '>—</span>';
    if (rank <= 3) return '<span class="rank-badge r' + rank + '"' + tip + '>' + rank + '</span>';
    return '<span class="rank-num"' + tip + '>' + rank + '</span>';
  }

  // 상단 '오늘의 투자 우선순위 TOP 3' — 넘겨받은 목록(시장별 또는 전체)의 1~3위
  function priorityTopHtml(ranked, opts) {
    opts = opts || {};
    var top = ranked.slice(0, 3);
    if (!top.length) return '';
    var medals = ['🥇 1위', '🥈 2위', '🥉 3위'];
    var perOn = opts.period && opts.period !== 'ALL';
    var cards = top.map(function (s, i) {
      var pr = (STATE.pmap || {})[String(s.code)] || priorityOf(s);
      var ps = pr.ps || periodScoresOf(s);
      var pid = perOn ? opts.period : (ps && ps.best);
      var pval = (ps && ps.scores) ? ps.scores[pid] : null;
      var scoreVal = (perOn && pval !== null && pval !== undefined) ? pval : pr.value;
      var why = (perOn && ps && ps.why && ps.why[pid]) ? ps.why[pid] : priorityReason(s, pr);
      return '<article class="pt-card r' + (i + 1) + '">' +
        '<div class="pt-top"><span class="pt-badge">' + medals[i] + '</span>' +
        '<span class="pt-score" title="' + (perOn ? escHtml(periodDef(pid).label + ' 적합도(100점 만점)') :
          '차트·목표가·수급·실적·검증 전략을 종합한 참고 점수(100점 만점)') + '">' +
        fmt(scoreVal, 1) + '<i>점</i></span></div>' +
        '<div class="pt-name" data-target="stock:' + s.code + '" role="button" tabindex="0">' + s.name +
        (isEtfAsset(s) ? ' ' + etfBadge() : '') + '</div>' +
        '<div class="pt-meta">' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') +
        (s.sector ? ' · ' + s.sector : '') + '</div>' +
        '<div class="pt-price"><b>' + fmtPrice(s.close, s.market === 'US' ? 'USD' : 'KRW') +
        (s.market === 'US' ? '' : '원') + '</b>' +
        '<span class="' + cls(s.change_pct) + '">' + arrow(s.change_pct) + ' ' + fmt(Math.abs(s.change_pct || 0), 2) + '%</span>' +
        '<span class="pt-sig">' + triPill(pr.kind, null, 'sm') + '</span></div>' +
        (pid ? '<div class="pt-per">' + periodBadge(pid, pval) + '</div>' : '') +
        '<p class="pt-why">' + escHtml(why) + '</p>' +
        '<div class="pt-acts"><button class="mini-btn" data-target="stock:' + s.code + '">차트</button>' +
        '<button class="mini-btn" data-company-link="' + s.code + '">기업분석</button></div>' +
        '</article>';
    }).join('');
    var sellN = top.filter(function (s) { return ((STATE.pmap || {})[String(s.code)] || {}).kind === 'sell'; }).length;
    var warn = '';
    if (sellN && sellN === top.length) {
      warn = '<p class="pt-warn">지금 조건에는 매도 신호 종목만 있어요 — 순위는 이 조건 안의 상대 순위입니다.</p>';
    } else if (sellN) {
      warn = '<p class="pt-warn">매도 신호 종목이 ' + sellN + '개 섞여 있어요 — 매도 배지가 붙은 카드는 사기보다 지켜볼 때입니다.</p>';
    }
    return '<section class="priority-top"' + (opts.mkt ? ' data-mkt="' + opts.mkt + '"' : '') + '>' +
      '<div class="pt-head"><b>' + (opts.title || '🏆 오늘의 투자 우선순위 TOP 3') + '</b>' +
      '<span class="hint">' + (opts.hint || '차트·목표가·수급·실적 + 검증 전략 종합 참고 순위') + '</span></div>' +
      '<div class="pt-grid">' + cards + '</div>' + warn +
      '</section>';
  }

  /* 시장 분리 TOP 3 — '전체'에서는 한국·미국을 각각 한 블록씩, 시장 탭에서는 그 시장만.
     opts.period 가 있으면 그 기간 점수·근거로 순위를 대신 매긴 것이다(renderScreener 가 그렇게 정렬해 넘김). */
  function marketTopHtml(groups, opts) {
    opts = opts || {};
    var seg = assetFilter(STATE.asset);
    var perOn = opts.period && opts.period !== 'ALL';
    var hint = perOn
      ? periodDef(opts.period).emoji + ' ' + periodDef(opts.period).label + ' 적합도 순 (' + periodDef(opts.period).keep + ')'
      : '종합 참고 순위';
    if (seg.id === 'ALL') {
      var blocks = '';
      if ((groups.KR || []).length) {
        blocks += priorityTopHtml(groups.KR, { mkt: 'KR', title: '🇰🇷 한국 주식 TOP 3', hint: hint, period: opts.period });
      }
      if ((groups.US || []).length) {
        blocks += priorityTopHtml(groups.US, { mkt: 'US', title: '🇺🇸 미국 주식 TOP 3', hint: hint, period: opts.period });
      }
      if (!blocks) {
        return '<section class="priority-top" data-mkt="ALL">' +
          '<div class="pt-head"><b>🏆 오늘의 투자 우선순위 TOP 3</b><span class="hint">' + hint + '</span></div>' +
          '<p class="pt-warn">지금 조건에 맞는 한국·미국 주식이 없어요 — ETF는 아래 표에서 확인하세요.</p></section>';
      }
      return '<div class="pt-blocks">' + blocks + '</div>';
    }
    return priorityTopHtml(groups[seg.id] || [], {
      mkt: seg.id,
      title: seg.emoji + ' ' + seg.label + ' · 오늘의 투자 우선순위 TOP 3',
      hint: hint,
      period: opts.period
    });
  }

  function openCompany(name) {
    STATE.companyQuery = name;
    STATE.dart = null;
    var found = findCompany(name);
    STATE.company = (found && !found.__biz) ? found : null;
    STATE.companyBasic = null;
    STATE.companyMiss = '';
    if (!STATE.company) {
      var k = findKrx(name);
      if (k) STATE.companyBasic = k; else STATE.companyMiss = name;
    }
    switchTab('company');
    renderCompany();
  }

  /* 종목 발굴 화면 상단 — 매집 세력 포착 탭으로 바로 가는 연결 (환경 띠에 한 칩으로 들어간다) */
  function riseLinkHtml() {
    var info = riseInfo();
    if (!info) return '';
    var c = info.counts || {};
    return '<div class="rise-link">' +
      '<span class="rl-emoji">🔥</span>' +
      '<span class="rl-text"><b>매집 세력 포착</b> <b class="rl-num">' + (c.cond2 || 0) + '개</b>' +
      '<small>' + (info.period || '5') + '일·3배↑ 전체 ' + (c.cond1 || 0) + '</small></span>' +
      '<button class="mini-btn rl-go" data-goto-rising="1">보기 →</button></div>';
  }

  /* 🔥 C7 시장주도 스트립 — 코스피·S&P 500이 200일선 위인지, C7 주도주가 몇 종목인지,
     상대강도만 강한 종목이 몇 개인지 한 줄로 보여 주고, 누르면 바로 걸러 준다. */
  function stratTrendHtml() {
    var info = (STATE.data && STATE.data.strategy_summary) || null;
    var trend = (info && info.market_trend) || {};
    var kr = trend.KR || {}, us = trend.US || {};
    if (!kr.label && !us.label) return '';
    var c7 = (info && info.c7) || {};
    var leaders = (c7.leaders === undefined || c7.leaders === null) ? null : c7.leaders;
    var strong = (c7.rs_strong === undefined || c7.rs_strong === null) ? null : c7.rs_strong;
    var total = c7.total || ((STATE.data && STATE.data.stocks) || []).length;
    var one = function (x) {
      if (!x || !x.label) return '';
      var gap = (x.ma200_gap_pct !== undefined) ? x.ma200_gap_pct : x.position_pct;
      return '<span class="st-item ' + (x.above ? 'up' : 'down') + '">' + x.label + ' MA200 ' +
        (x.above ? '위' : '아래') + ' <b>' + pct(gap, 1) + '</b></span>';
    };
    var note = (leaders === null) ? '' : (leaders > 0
      ? '<small>지수 200일선 위 + 60일 상대강도 우위 — 오늘 ' + fmt(leaders, 0) + '종목</small>'
      : '<small>지수가 200일선 아래 — 비중 축소 구간</small>');
    var fullNote = leaders === null ? '' : (leaders > 0
      ? 'C7 = 지수 200일선 위 + 종목 60일 상대강도 > 0 — 오늘 주도주 ' + fmt(leaders, 0) + '종목'
      : '지수가 200일선 아래라 C7 주도주는 0종목 — 백테스트 규칙상 신규 매수 비중을 줄이는 구간입니다. ' +
        '상대강도만 강한 종목은 ⚡ 버튼으로 볼 수 있습니다.');
    return '<div class="strat-trend c7-strip" title="' + escHtml(fullNote) + '">' +
      '<span class="c7-mark" title="C7 = 시장 국면(지수 200일선) + 60일 상대강도">🔥 C7</span>' +
      (leaders === null ? '' : '<span class="c7-lead' + (leaders > 0 ? ' on' : '') + '" title="주도주 = 지수 200일선 위 + 종목 60일 상대강도 > 0">주도주 <b>' +
        fmt(leaders, 0) + '</b><em>/' + fmt(total, 0) + '</em></span>') +
      one(kr) + one(us) +
      (strong === null ? '' : '<button type="button" class="mini-btn c7-rs" data-c7rs="1" title="C7 ② — 종목 60거래일 수익률이 그 시장 지수보다 높은 종목만 보기">' +
        '⚡ 상대강도>지수 <b>' + fmt(strong, 0) + '</b></button>') +
      note +
      '</div>';
  }

  /* ================================================================
     🏆 종목발굴 ↔ 모의투자 연결
     스크리너에서 '모의투자 A~L 각 팀이 오늘 새로 살 종목'을 그 팀 기준으로 바로 본다.
     · 기준은 백엔드 scripts/fetch_data.py 의 _paper_candidates 와 같다
       (팀 chart_weights 로 가중평균한 팀 점수 · 팀별 조건 · 팀별 진입 기준 점수).
     · 진입 기준 점수는 데이터의 teams[key].macro.min_score 를 쓴다(매크로 방어 국면이면 +3점이 이미 반영된 값).
     · 보유 여부는 teams[key].positions 로만 판단한다(추정하지 않는다).
     ================================================================ */
  var PT_SHORT = { A: '공격', B: '균형', C: '안정', D: '수급추세', E: '눌림목',
                   F: 'C7', G: '밸류', H: 'VCP', I: '외인기관', J: '자산배분', K: '저베타밸류',
                   L: '배당인컴' };
  /* 백엔드 PAPER_TEAMS.min_score — 데이터에 macro.min_score 가 없을 때만 쓰는 기본값 */
  var PT_MIN_DEFAULT = { A: 62, B: 60, C: 0, D: 62, E: 60, F: 50, G: 0, H: 50, I: 55, J: 0, K: 0, L: 0 };
  /* 백엔드 PAPER_L_ETFS(배당 ETF 슬리브) · PAPER_L_ETF_SCORE(배당수익률 미수집 ETF의 중립 점수) */
  var PT_L_ETFS = ['458730', 'SCHD'];
  var PT_L_ETF_SCORE = 60;
  /* 백엔드 PAPER_C_ETFS(C팀 대표 ETF) · PAPER_TEAMS["J"].alloc(J팀 고정 자산배분) */
  var PT_C_ETFS = ['069500', '360750', '133690', '458730', '488770', 'SPY', 'QQQ', 'SCHD', 'TLT'];
  var PT_J_ALLOC = [{ code: '069500', w: 20, cls: '주식' }, { code: 'SPY', w: 20, cls: '주식' },
                    { code: 'TLT', w: 20, cls: '채권' }, { code: 'SCHD', w: 20, cls: '배당' },
                    { code: '488770', w: 20, cls: '머니마켓' }];

  function ptTeams() {
    return (((STATE.data || {}).paper_trading || {}).teams) || {};
  }

  /* 팀 키 순서 — 리더보드 순위(pt.ranking)를 앞에 두고 나머지 키를 뒤에 붙인다. */
  function ptOrder() {
    var pt = (STATE.data || {}).paper_trading || {};
    var teams = pt.teams || {};
    var out = (pt.ranking || []).filter(function (k) { return teams[k]; });
    Object.keys(teams).sort().forEach(function (k) { if (out.indexOf(k) < 0) out.push(k); });
    return out;
  }

  /* 종목코드 → 보유 팀 배열(['E','D']). 종목 데이터가 바뀌면 다시 만든다. */
  function ptHeldMap() {
    var teams = ptTeams();
    if (STATE.ptHeld && STATE.ptHeld.src === teams) return STATE.ptHeld.map;
    var map = {};
    ptOrder().forEach(function (k) {
      (((teams[k] || {}).positions) || []).forEach(function (p) {
        if (!p || !p.code) return;
        var c = String(p.code);
        if (!map[c]) map[c] = [];
        if (map[c].indexOf(k) < 0) map[c].push(k);
      });
    });
    STATE.ptHeld = { src: teams, map: map };
    return map;
  }

  /* 이 종목을 지금 보유 중인 모의투자 팀 배열 — 없으면 빈 배열. */
  function paperHeldTeams(code) { return ptHeldMap()[String(code)] || []; }

  /* 🏆 모의투자 보유 팀 배지 — 누르면 그 팀 상세(#paperTeamDetail)로 이동한다. */
  function ptHoldBadge(code, sm) {
    var ts = paperHeldTeams(code);
    if (!ts.length) return '';
    var teams = ptTeams();
    var tip = ts.map(function (k) {
      var t = teams[k] || {};
      var pos = (t.positions || []).filter(function (p) { return String(p.code) === String(code); })[0] || {};
      return (t.name || (k + '팀')) + ' 보유' +
        ((pos.ret_pct === undefined || pos.ret_pct === null) ? '' : ' ' + pct(pos.ret_pct, 2));
    }).join(' · ');
    return '<button type="button" class="ptag' + (sm ? ' sm' : '') + '" data-ptgoto="' + ts.join('·') +
      '" style="--tc:' + teamColor(ts[0]) + '" title="' +
      escHtml('🏆 모의투자 보유 — ' + tip + ' · 누르면 ' + ts[0] + '팀 상세로') + '" aria-label="' +
      escHtml('모의투자 보유 팀 ' + ts.join('·') + ' 상세로 이동') + '">🏆 ' + ts.join('·') + '</button>';
  }

  /* 팀 점수 — 종목의 13대 기법 점수를 그 팀 chart_weights 로 가중평균(_team_chart_score 와 같은 식). */
  function ptTeamScore(s, w) {
    if (!w) return null;
    var items = (s.chart10 || {}).items || [];
    if (!items.length) return null;
    var by = {}, tot = 0, wsum = 0;
    items.forEach(function (it) { by[it.key] = it.score; });
    Object.keys(w).forEach(function (k) {
      var sc = by[k], ww = w[k];
      if (sc === null || sc === undefined || !ww) return;
      tot += Number(sc) * Number(ww);
      wsum += Number(ww);
    });
    return wsum ? Math.round(tot / wsum * 10) / 10 : null;
  }

  /* G팀 밸류 점수 — PER·PBR·배당 세 축 중 최소 두 축이 있어야 점수를 낸다(_paper_value_points 와 같음). */
  function ptValuePoints(s) {
    var parts = [], why = [];
    var per = s.per, pbr = s.pbr, dy = s.div_yield;
    if (typeof per === 'number' && per > 0) {
      parts.push(per <= 5 ? 100 : (per <= 8 ? 90 : (per <= 10 ? 78 : (per <= 12 ? 68 : (per <= 15 ? 52 : 30)))));
      why.push('PER ' + fmt(per, 1) + '배');
    }
    if (typeof pbr === 'number' && pbr > 0) {
      parts.push(pbr <= 0.6 ? 100 : (pbr <= 0.9 ? 90 : (pbr <= 1.2 ? 80 : (pbr <= 1.5 ? 68 : (pbr <= 2 ? 52 : 30)))));
      why.push('PBR ' + fmt(pbr, 2) + '배');
    }
    if (typeof dy === 'number' && dy > 0) {
      parts.push(dy >= 4 ? 100 : (dy >= 3 ? 90 : (dy >= 2.5 ? 78 : (dy >= 2 ? 66 : 40))));
      why.push('배당 ' + fmt(dy, 1) + '%');
    }
    if (parts.length < 2) return null;
    var v = parts.reduce(function (a, b) { return a + b; }, 0) / parts.length;
    if (v < 62) return null;          // 저평가·고배당 조건이 사실상 없는 종목은 제외(밸류형 정체성 유지)
    return { score: Math.round(v * 10) / 10, why: why.join(' · ') };
  }

  /* K팀 공시·뉴스 제목 키워드 — 백엔드 PAPER_K_POS_KW·PAPER_K_NEG_KW 와 같은 목록. */
  var PT_K_POS_KW = ['주주환원', '자사주', '소각', '밸류업', '배당', '수주', '공급계약', '계약',
    '실적 개선', '실적개선', '흑자전환', '최대 실적', '호실적', '영업이익 증가',
    '목표주가 상향', '특별배당', '분기배당', '현금배당', '신규 수주', '납품'];
  var PT_K_NEG_KW = ['적자', '감자', '횡령', '배임', '유상증자', '전환사채', '불성실공시', '상장폐지',
    '관리종목', '거래정지', '소송', '제재', '과징금', '벌금', '목표주가 하향', '실적 부진',
    '영업이익 감소', '매출 감소', '파산', '회생', '리콜', '화재', '압수수색', '악재', '급락'];

  /* K팀 점수 — 한국 일반 주식 · 60일 코스피 베타 ≤ 0.6 · 0 < PER ≤ 12 · 0 < PBR ≤ 1.0 · 배당 ≥ 3.5%.
     저베타 30% + 저평가(PER·PBR) 45% + 고배당 25% + 공시·뉴스 호재 가점 / 악재 감점 (_paper_k_points 와 같음). */
  function ptKPoints(s) {
    var beta = s.beta60, per = s.per, pbr = s.pbr, dy = s.div_yield;
    if (typeof beta !== 'number' || beta > 0.6) return null;
    if (typeof per !== 'number' || !(per > 0 && per <= 12)) return null;
    if (typeof pbr !== 'number' || !(pbr > 0 && pbr <= 1)) return null;
    if (typeof dy !== 'number' || dy < 3.5) return null;
    var bS = beta <= 0.3 ? 100 : 100 - (beta - 0.3) / 0.3 * 40;
    var perS = per <= 5 ? 100 : (per <= 7 ? 90 : (per <= 9 ? 78 : (per <= 10.5 ? 68 : 55)));
    var pbrS = pbr <= 0.35 ? 100 : (pbr <= 0.5 ? 90 : (pbr <= 0.65 ? 78 : (pbr <= 0.8 ? 68 : 55)));
    var valS = (perS + pbrS) / 2;
    var divS = dy >= 7 ? 100 : (dy >= 6 ? 92 : (dy >= 5 ? 82 : (dy >= 4.5 ? 72 : (dy >= 4 ? 62 : 52))));
    var base = bS * 0.30 + valS * 0.45 + divS * 0.25;
    var titles = [];
    (s.news || []).forEach(function (n) { if (n && n.title) titles.push(String(n.title)); });
    if (Array.isArray(s.events)) s.events.forEach(function (e) {
      if (e && (e.title || e.report_nm)) titles.push(String(e.title || e.report_nm));
    });
    var text = titles.join(' ');
    var pos = PT_K_POS_KW.filter(function (k) { return text.indexOf(k) >= 0; });
    var neg = PT_K_NEG_KW.filter(function (k) { return text.indexOf(k) >= 0; });
    var adj = Math.min(12, 6 * pos.length) - Math.min(18, 6 * neg.length);
    var score = Math.max(0, Math.min(100, Math.round((base + adj) * 10) / 10));
    var why = ['β ' + beta.toFixed(2), 'PER ' + fmt(per, 1) + '배', 'PBR ' + fmt(pbr, 2) + '배',
               '배당 ' + fmt(dy, 1) + '%'];
    if (pos.length) why.push('호재 ' + pos.slice(0, 2).join('·'));
    if (neg.length) why.push('악재 ' + neg.slice(0, 2).join('·'));
    return { score: score, why: why.join(' · ') };
  }

  /* L팀 인컴 점수 — 배당수익률 70% + 배당성향 건강도 15% + 저변동 15% (_paper_div_points 와 같음).
     배당수익률 3% 미만은 인컴형 후보가 아니다(배당 ETF는 ptCandOf 에서 따로 다룬다). */
  function ptDivPoints(s) {
    var dy = s.div_yield;
    if (typeof dy !== 'number' || dy < 3) return null;
    var dS = dy >= 7 ? 100 : (dy >= 6 ? 92 : (dy >= 5 ? 82 : (dy >= 4.5 ? 72 : (dy >= 4 ? 62 : (dy >= 3.5 ? 52 : 42)))));
    var why = ['배당 ' + fmt(dy, 1) + '%'];
    var payout = null;
    if (typeof s.dps === 'number' && typeof s.eps === 'number' && s.eps > 0) payout = s.dps / s.eps * 100;
    var pS = (payout !== null && payout >= 20 && payout <= 70) ? 90
      : (payout !== null && payout < 20 ? 70 : (payout !== null ? 45 : 60));
    if (payout !== null) why.push('배당성향 ' + fmt(payout, 0) + '%');
    var beta = s.beta60;
    var bS = (typeof beta === 'number' && beta <= 0.5) ? 90
      : (typeof beta === 'number' && beta <= 0.8 ? 75 : (typeof beta === 'number' ? 60 : 65));
    if (typeof beta === 'number') why.push('β ' + beta.toFixed(2));
    return { score: Math.round((dS * 0.70 + pS * 0.15 + bS * 0.15) * 10) / 10, why: why.join(' · ') };
  }

  /* 한 종목이 그 팀의 발굴 기준에 맞는지 — 맞으면 {score, sortVals, basis} 를 돌려준다.
     sortVals 는 백엔드 rank_key 와 같은 순서(앞에서부터 큰 값이 먼저 정렬). */
  function ptCandOf(key, s) {
    if (!key || !s || !s.close) return null;
    var cfg = ptTeams()[key] || {};
    var c10 = s.chart10 || {};
    var score = (typeof c10.score === 'number') ? c10.score : null;
    var isEtf = (s.asset_type || 'STOCK') === 'ETF';
    var market = String(s.market || 'KR');
    var sector = String(s.sector || '');
    var vr = (typeof s.volume_ratio === 'number') ? s.volume_ratio : 0;
    var pr = s.priority || {};
    var sc50 = (score === null ? 50 : score);
    if (key === 'J') {                       // 고정 자산배분표로만 담는다
      var slot = PT_J_ALLOC.filter(function (a) { return a.code === String(s.code); })[0];
      if (!slot) return null;
      return { score: 100, sortVals: [-PT_J_ALLOC.indexOf(slot)],
               basis: slot.cls + ' ' + slot.w + '% 배분 · ' + s.name };
    }
    if (key === 'D' || key === 'E') {        // 팀 가중치로 계산한 팀 점수(ETF 제외 · 한국·미국)
      if (isEtf || (market !== 'KR' && market !== 'US')) return null;
      var ts = ptTeamScore(s, cfg.chart_weights);
      if (ts === null) return null;
      var wtop = (cfg.weights_top || []).slice(0, 2).map(function (x) { return x.name + ' ' + x.weight + '%'; });
      return { score: ts, sortVals: [ts, vr],
               basis: (cfg.name || (key + '팀')) + ' 팀 점수 ' + fmt(ts, 1) +
                      (wtop.length ? ' · ' + wtop.join(' · ') : '') };
    }
    if (key === 'A') {                       // 공격형 — 주식 + 레버리지 ETF(인버스 제외)
      if (sector.indexOf('인버스') >= 0) return null;
      if (isEtf && sector.indexOf('레버리지') < 0) return null;
      if (score === null) return null;
      return { score: score, sortVals: [score, vr],
               basis: '13대 점수 ' + fmt(score, 1) + ' · 거래량 ' + fmt(vr, 1) + '배' };
    }
    if (key === 'B') {                       // 표준 점수 + 종합 우선순위
      if (isEtf || (market !== 'KR' && market !== 'US')) return null;
      var pv = (typeof pr.value === 'number') ? pr.value : null;
      if (score === null || pv === null) return null;
      return { score: score, priority: pv, sortVals: [pv, score],
               basis: '종합 우선순위 ' + fmt(pv, 1) + '점 · 차트 ' + fmt(score, 1) + '점' };
    }
    if (key === 'C') {                       // 대표 ETF + 저평가·고배당 주식을 번갈아
      if (isEtf) {
        if (PT_C_ETFS.indexOf(String(s.code)) < 0) return null;
        return { score: sc50, isEtf: true, sortVals: [sc50, -(s.value_krw || 0)],
                 basis: '대표 ETF · 차트 ' + fmt(sc50, 1) + '점' };
      }
      var per = s.per, dyv = s.div_yield;
      var cheap = (typeof per === 'number' && per > 0 && per <= 10);
      var highdiv = (typeof dyv === 'number' && dyv >= 3);
      if (!cheap && !highdiv) return null;
      var why = [];
      if (cheap) why.push('PER ' + fmt(per, 1) + '배');
      if (highdiv) why.push('배당 ' + fmt(dyv, 1) + '%');
      return { score: sc50, sortVals: [(pr.value || 0), sc50], basis: '저평가·고배당 ' + why.join('·') };
    }
    if (key === 'F') {                       // C7 주도주(7/7) + 약세장 5/7 폴백
      if (isEtf || (market !== 'KR' && market !== 'US')) return null;
      var cx = s.c7 || {};
      var fLead = !!(cx.lead || (cx.index_above_ma200 && cx.rs_strong));
      var pc = (typeof cx.pass_count === 'number') ? cx.pass_count : null;
      var fNear = (pc !== null && pc >= 5 && typeof cx.rs_60d === 'number');
      if (!fLead && !fNear) return null;
      var rs = (typeof cx.rs_60d === 'number') ? cx.rs_60d : -99;
      return { score: sc50, sortVals: [fLead ? 2 : 1, rs, sc50],
               basis: (fLead ? 'C7 주도주(7/7)' : 'C7 차순위(' + pc + '/7 · 약세장 폴백)') +
                      ' · 상대강도 ' + (rs === -99 ? '—' : signed(rs, 2) + '%p') +
                      ' · 차트 ' + fmt(sc50, 1) + '점' };
    }
    if (key === 'G') {                       // 저PER·저PBR·고배당 밸류
      if (isEtf) return null;
      var vp = ptValuePoints(s);
      if (!vp) return null;
      return { score: vp.score, sortVals: [vp.score, (pr.value || 0)],
               basis: '밸류 점수 ' + fmt(vp.score, 1) + ' · ' + vp.why };
    }
    if (key === 'H') {                       // VCP 돌파·눌림목
      if (isEtf || (market !== 'KR' && market !== 'US')) return null;
      var vcp = (s.strategies || {}).vcp || {};
      if (!vcp.pass) return null;
      var fh = vcp.from_high52_pct;
      return { score: sc50, sortVals: [vcp.breakout ? 1 : 0, vr, sc50],
               basis: (vcp.breakout ? 'VCP 돌파' : 'VCP 눌림목') +
                      (typeof fh === 'number' ? ' · 52주 고점 ' + fmt(fh, 1) + '%' : '') +
                      ' · 거래량 ' + fmt(vr, 1) + '배 · 차트 ' + fmt(sc50, 1) + '점' };
    }
    if (key === 'I') {                       // 외국인·기관 쌍끌이(한국 종목)
      if (isEtf || market !== 'KR') return null;
      var sup = s.supply || {};
      var f0 = sup.foreign, i0 = sup.institution;
      if (typeof f0 !== 'number' || typeof i0 !== 'number') return null;
      if (f0 <= 0 || i0 <= 0) return null;
      var ps = (typeof pr.supply === 'number') ? pr.supply : 50;
      var avg = s.volume_avg20 || 0;
      var ratio = avg ? (f0 + i0) / avg * 100 : 0;
      return { score: ps, sortVals: [ratio, ps],
               basis: '외인 ' + fmt(f0, 0) + '주 · 기관 ' + fmt(i0, 0) + '주 쌍끌이' +
                      (avg ? ' · 20일 평균 거래량 대비 ' + fmt(ratio, 1) + '%' : '') };
    }
    if (key === 'K') {                       // 저베타·밸류·배당·공시형(한국 종목)
      if (isEtf || market !== 'KR') return null;
      var kp = ptKPoints(s);
      if (!kp) return null;
      return { score: kp.score, sortVals: [kp.score, (typeof s.div_yield === 'number' ? s.div_yield : 0)],
               basis: 'K팀 점수 ' + fmt(kp.score, 1) + ' · ' + kp.why };
    }
    if (key === 'L') {                       // 배당 인컴형 — 배당수익률 3% 이상 + 배당 ETF 슬리브
      if (market !== 'KR' && market !== 'US') return null;
      if (isEtf) {
        if (PT_L_ETFS.indexOf(String(s.code)) < 0) return null;
        var edy = (typeof s.div_yield === 'number') ? s.div_yield : 0;
        return { score: PT_L_ETF_SCORE, sortVals: [PT_L_ETF_SCORE, edy],
                 basis: '배당 ETF · ' + (edy ? '배당 ' + fmt(edy, 1) + '%' : '배당수익률 미수집(가격 추세만)') };
      }
      var dp = ptDivPoints(s);
      if (!dp) return null;
      return { score: dp.score, sortVals: [dp.score, (typeof s.div_yield === 'number' ? s.div_yield : 0)],
               basis: '인컴 점수 ' + fmt(dp.score, 1) + ' · ' + dp.why };
    }
    return null;
  }

  /* 한 팀의 발굴 결과 — 보유 중(기준 미달이어도 표시) → 다음 후보(진입 기준 점수를 넘은 종목) 순위. */
  function ptTeamView(key) {
    var teams = ptTeams();
    if (!key || !teams[key]) return null;
    var src = (STATE.data || {}).stocks || [];
    if (!STATE.pteamView || STATE.pteamView.src !== src) STATE.pteamView = { src: src, views: {} };
    if (STATE.pteamView.views[key]) return STATE.pteamView.views[key];
    var held = ptHeldMap();
    var cfg = teams[key] || {};
    var mmin = (cfg.macro && typeof cfg.macro.min_score === 'number')
      ? cfg.macro.min_score : (PT_MIN_DEFAULT[key] || 0);
    var heldRows = [], nextRows = [];
    src.forEach(function (s) {
      var c = ptCandOf(key, s);
      if (!c) return;
      c.s = s;
      if ((held[String(s.code)] || []).indexOf(key) >= 0) { c.held = true; heldRows.push(c); return; }
      if (mmin && c.score < mmin) return;                   // 팀 진입 기준 점수 미달
      if (key === 'B' && (c.priority || 0) < 50) return;    // B팀은 우선순위 50점 이상만
      nextRows.push(c);
    });
    function cmp(a, b) {
      var x = a.sortVals || [], y = b.sortVals || [];
      var n = Math.max(x.length, y.length);
      for (var i = 0; i < n; i++) {
        var u = (x[i] === undefined || x[i] === null) ? -1e9 : x[i];
        var v = (y[i] === undefined || y[i] === null) ? -1e9 : y[i];
        if (u !== v) return v - u;
      }
      return String(a.s.name).localeCompare(String(b.s.name), 'ko');
    }
    heldRows.sort(cmp);
    if (key === 'C') {
      // C팀은 대표 ETF 와 저평가·고배당 주식을 번갈아 담는다(백엔드와 같은 순서).
      var eR = nextRows.filter(function (c) { return c.isEtf; }).sort(cmp);
      var vR = nextRows.filter(function (c) { return !c.isEtf; }).sort(cmp);
      var mix = [];
      for (var i = 0; i < Math.max(eR.length, vR.length); i++) {
        if (i < eR.length) mix.push(eR[i]);
        if (i < vR.length) mix.push(vR[i]);
      }
      nextRows = mix;
    } else {
      nextRows.sort(cmp);
    }
    nextRows.forEach(function (c, i) { c.rank = i + 1; });
    var rows = heldRows.concat(nextRows);
    var byCode = {}, order = {};
    rows.forEach(function (c, i) { byCode[String(c.s.code)] = c; order[String(c.s.code)] = i; });
    var view = { key: key, rows: rows, byCode: byCode, order: order,
                 held: heldRows, next: nextRows, min: mmin,
                 label: (cfg.emoji || '') + ' ' + (cfg.name || key) + ' · ' + (PT_SHORT[key] || ''),
                 style: cfg.style || '', rule: cfg.rule || '', focus: cfg.weight_focus || '' };
    STATE.pteamView.views[key] = view;
    return view;
  }

  /* 🏆 팀별 발굴 선택 줄 — 팀을 고르면 스크리너가 그 팀 기준 발굴 화면이 된다. */
  function ptTeamBarHtml() {
    var teams = ptTeams();
    var keys = ptOrder();
    if (keys.length < 2) return '';
    var cur = (STATE.screenTeam && teams[STATE.screenTeam]) ? STATE.screenTeam : '';
    var opts = '<option value="">선택 안 함 — 스크리너 전체 종목</option>' + keys.map(function (k) {
      var t = teams[k] || {}, st = t.stats || {};
      var v = ptTeamView(k);
      var rank = st.rank ? st.rank + '위 ' : '';
      return '<option value="' + k + '"' + (cur === k ? ' selected' : '') + '>' +
        escHtml(rank + (t.emoji || '') + ' ' + k + '·' + (PT_SHORT[k] || '') +
          ' — 다음 후보 ' + (v ? v.next.length : 0) + '종목') + '</option>';
    }).join('');
    var info = '';
    if (cur) {
      var v2 = ptTeamView(cur);
      info = '<span class="scr-team-info" title="' +
        escHtml(v2.style + (v2.focus ? ' · ' + v2.focus : '') + (v2.rule ? ' · ' + v2.rule : '')) + '">' +
        '<b style="color:' + teamColor(cur) + '">' + escHtml((teams[cur].emoji || '') + ' ' + (teams[cur].name || (cur + '팀'))) + '</b>' +
        '<em class="st">' + escHtml(v2.style) + '</em> · 보유 <b>' + v2.held.length + '</b> · 기준 ' +
        (v2.min ? fmt(v2.min, 0) + '점↑' : '없음') + '</span>' +
        '<button type="button" class="chip ghost" data-ptteamgoto="' + cur + '" title="이 팀의 모의투자 상세로">🏆 ' + cur + '팀 상세 →</button>' +
        '<button type="button" class="chip ghost" data-teamclear="1">↺ 해제</button>';
    } else {
      info = '<span class="scr-team-hint">모의투자 A~L 팀이 오늘 새로 살 종목을 그 팀 기준으로 모아 봅니다</span>';
    }
    return '<div class="scr-team' + (cur ? ' on' : '') + '">' +
      '<span class="scr-team-k">🏆 팀별 발굴</span>' +
      '<select id="screenTeamSel" aria-label="모의투자 팀별 발굴 기준">' + opts + '</select>' +
      info + '</div>';
  }

  /* 🏆 배지 → 모의투자 그 팀 상세로 (종목발굴·오늘의 종목·매집·VCP 어디서든) */
  function ptDiscToPaper(t) {
    var k = String(t || '').split('·')[0].trim();
    if (!k || !ptTeams()[k]) return;
    STATE.paperTeam = k;
    if (STATE.tab === 'paper') renderPaper();
    else switchTab('paper');
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(function () { requestAnimationFrame(scrollToPaperTeam); });
    } else {
      scrollToPaperTeam();
    }
  }

  /* 모의투자 팀 상세 → 종목발굴 그 팀 기준 화면 */
  function ptTeamToScreen(k) {
    if (!k || !ptTeams()[k]) return;
    STATE.screenTeam = k;
    STATE.screenShow = 50;
    STATE.sort = { key: 'priority', dir: -1 };
    STATE.filters = [];
    STATE.preset = null;
    STATE.favOnly = false;
    STATE.screenQuery = '';
    STATE.screenKrx = 'ALL';
    STATE.asset = 'ALL';
    STATE.timing = 'ALL';
    STATE.periodSel = 'ALL';
    if (STATE.tab !== 'screener') switchTab('screener');
    renderScreener();
    if (typeof showToast === 'function') {
      showToast('🏆 ' + k + '팀 기준으로 발굴 — 보유 중 · 다음 후보 순으로 정렬했습니다');
    }
  }

  /* 배지·이동 버튼은 화면마다 다시 그려지므로 문서 한 곳에서 받는다(행 클릭=차트 보다 먼저). */
  function bindPaperLinks() {
    document.addEventListener('click', function (e) {
      var t = e.target;
      var el = (t && t.closest) ? t.closest('[data-ptgoto]') : null;
      if (!el) return;
      if (e.preventDefault) e.preventDefault();
      if (e.stopPropagation) e.stopPropagation();
      ptDiscToPaper(el.getAttribute('data-ptgoto'));
    }, true);
  }

  /* 팀 발굴 화면의 순위칸 — 보유 중이면 '보유', 다음 후보는 그 팀 기준 순위. */
  function ptRankCell(t) {
    if (!t) return '';
    var tip = t.held ? ('이 팀이 지금 보유 중 · ' + (t.basis || ''))
      : ('다음 후보 ' + (t.rank || '-') + '순위 · ' + (t.basis || ''));
    if (t.held) return '<span class="rank-num pteam-held" title="' + escHtml(tip) + '">보유</span>';
    if (t.rank && t.rank <= 3) return '<span class="rank-badge r' + t.rank + '" title="' + escHtml(tip) + '">' + t.rank + '</span>';
    return '<span class="rank-num" title="' + escHtml(tip) + '">' + (t.rank || '—') + '</span>';
  }

  /* 종목 이름 앞 배지 — 팀 발굴 화면에서는 보유/다음 후보 상태,
     다른 화면에서는 모의투자 보유 팀(🏆 E·D, 누르면 팀 상세)을 보여 준다. */
  function ptNameFlag(s, pr) {
    var t = pr && pr.pteam;
    if (!t) return ptHoldBadge(s.code);
    if (t.held) return '<span class="pt-flag hold" title="' + escHtml('이 팀이 지금 보유 중 · ' + (t.basis || '')) + '">🏆 보유 중</span>';
    return '<span class="pt-flag next" title="' + escHtml('오늘 새로 살 후보 ' + (t.rank || '') + '순위 · ' + (t.basis || '')) + '">다음 후보</span>';
  }

  function renderScreener() {
    if (STATE.asset === undefined) STATE.asset = 'ALL';
    if (STATE.timing === undefined) STATE.timing = 'ALL';
    if (!STATE.periodSel) STATE.periodSel = 'ALL';
    if (!STATE.sort) STATE.sort = { key: 'priority', dir: -1 };
    var all = STATE.data.stocks || [];
    var counts = allTags();
    // 🏆 팀별 발굴 — 팀을 골랐으면 그 팀 기준으로 거르고 그 팀 순위로 정렬한다.
    if (STATE.screenTeam && !ptTeams()[STATE.screenTeam]) STATE.screenTeam = null;
    var teamView = STATE.screenTeam ? ptTeamView(STATE.screenTeam) : null;
    var teamHtml = ptTeamBarHtml();

    var preset = activePreset();
    var asset = assetFilter(STATE.asset);
    var timing = TIMING_FILTERS.filter(function (t) { return t.id === STATE.timing; })[0] || TIMING_FILTERS[0];
    var conds = CONDITIONS.filter(function (c) { return STATE.filters.indexOf(c.id) >= 0; });

    // 1) 프리셋
    var presetHtml = PRESETS.map(function (p, i) {
      var sep = (p.group === 'verified' && (i === 0 || PRESETS[i - 1].group !== 'verified'))
        ? '<span class="preset-sep">검증 전략</span>' : '';
      return sep + '<button class="preset' + (STATE.preset === p.id ? ' on' : '') + '" data-preset="' + p.id +
        '" title="' + p.hint + '">' + p.label + '<span class="cnt">' + presetCount(p) + '</span></button>';
    }).join('');

    // 2) 시장 분리 세그먼트 — 화면 맨 위에서 한국/미국/ETF/전체를 고른다.
    var assetHtml = '<div class="mkt-seg" role="tablist" aria-label="시장 선택">' +
      ASSET_FILTERS.map(function (a) {
        var n = all.filter(a.test).length;
        var on = STATE.asset === a.id;
        return '<button class="mkt-seg-btn' + (on ? ' on' : '') + '" role="tab" aria-selected="' +
          (on ? 'true' : 'false') + '" data-asset="' + a.id + '" title="' + a.desc + '">' +
          '<span class="ms-emoji">' + a.emoji + '</span>' +
          '<span class="ms-text"><b>' + a.label + '</b><small>' + n + '종목</small></span></button>';
      }).join('') + '</div>';

    // 3) 타이밍
    var timingHtml = TIMING_FILTERS.map(function (t) {
      var n = all.filter(t.test).length;
      return '<button class="chip chip-' + (t.id === 'buy' ? 'buy' : (t.id === 'sell' ? 'sell' : 'neutral')) +
        (STATE.timing === t.id ? ' on' : '') + '" data-timing="' + t.id + '">' +
        t.label + '<span class="cnt">' + n + '</span></button>';
    }).join('');

    // 4) 조건 칩
    var chipHtml = CONDITIONS.map(function (c) {
      var n = all.filter(c.test).length;
      return '<button class="chip' + (STATE.filters.indexOf(c.id) >= 0 ? ' on' : '') + '" data-tag="' + c.id +
        '" title="' + c.hint + '">' + c.label + '<span class="cnt">' + n + '</span></button>';
    }).join('');

    var favCount = all.filter(function (s) { return isFav(s.code); }).length;

    // 4-1) 투자 기간 3단 — ⚡ 1일단타 / 📈 중기보유 / 🏦 장기보유 / 전체
    var per = STATE.periodSel;
    var minFit = periodMinFit();
    var universe = all.filter(asset.test);
    var perCount = function (id) {
      return universe.filter(function (s) {
        var ps = periodScoresOf(s), v = ps && ps.scores ? ps.scores[id] : null;
        return v !== null && v !== undefined && v >= minFit;
      }).length;
    };
    var periodHtml = '<div class="per-seg" role="tablist" aria-label="투자 기간">' +
      '<span class="per-seg-label">투자 기간</span>' +
      '<button type="button" role="tab" class="per-chip all' + (per === 'ALL' ? ' on' : '') + '"' +
        ' aria-selected="' + (per === 'ALL') + '" data-period="ALL" title="종목마다 가장 잘 맞는 기간을 배지로 보여 줍니다">' +
        '전체<span class="cnt">' + universe.length + '</span></button>' +
      PERIOD_DEFS.map(function (d) {
        return '<button type="button" role="tab" class="per-chip ' + d.id + (per === d.id ? ' on' : '') + '"' +
          ' aria-selected="' + (per === d.id) + '" data-period="' + d.id + '" title="' + escHtml(d.desc + ' · ' + d.keep) + '">' +
          d.emoji + ' ' + d.label + '<span class="cnt">' + perCount(d.id) + '</span></button>';
      }).join('') + '</div>';

    // 5) 거르기
    var q = String(STATE.screenQuery || '').trim();
    var stocks = all.filter(function (s) {
      if (STATE.favOnly && !isFav(s.code)) return false;
      if (!asset.test(s)) return false;
      if (STATE.screenKrx !== 'ALL' && (s.market !== 'KR' || (s.krx || '') !== STATE.screenKrx)) return false;
      if (q && !assetMatch(q, s.name, s.code, s.keywords)) return false;
      if (!timing.test(s)) return false;
      if (per !== 'ALL') {
        var ps0 = periodScoresOf(s);
        var pv0 = ps0 && ps0.scores ? ps0.scores[per] : null;
        if (pv0 === null || pv0 === undefined || pv0 < minFit) return false;
      }
      if (preset && !preset.test(s)) return false;
      if (teamView && !teamView.byCode[String(s.code)]) return false;
      for (var i = 0; i < conds.length; i++) if (!conds[i].test(s)) return false;
      return true;
    });

    // 6) 투자 우선순위 점수 · 순위(필터된 목록 안에서 1위부터)
    //    검증 전략 프리셋을 고르면 그 기법 점수(모멘텀·가치+퀄리티·고점 근접도 등) 높은 순서로 정렬한다.
    var presetScore = (preset && typeof preset.score === 'function') ? preset.score : null;
    STATE.pmap = {};
    stocks.forEach(function (s) {
      var pr0 = priorityOf(s);
      pr0.ps = periodScoresOf(s);
      STATE.pmap[String(s.code)] = pr0;
    });
    var periodVal = function (s) {
      var ps = (STATE.pmap[String(s.code)] || {}).ps;
      if (!ps || !ps.scores) return -1;
      var id = per !== 'ALL' ? per : ps.best;
      var v = ps.scores[id];
      return (v === null || v === undefined) ? -1 : v;
    };
    var ranked = stocks.slice().sort(function (a, b) {
      if (presetScore) {
        var ps = presetScore(b) - presetScore(a);
        if (isFinite(ps) && ps !== 0) return ps;
      }
      if (per !== 'ALL') {
        var dp = periodVal(b) - periodVal(a);
        if (dp !== 0) return dp;
      }
      var d = STATE.pmap[String(b.code)].value - STATE.pmap[String(a.code)].value;
      if (d !== 0) return d;
      var c = (numOrNull(b.market_cap) || 0) - (numOrNull(a.market_cap) || 0);
      if (c !== 0) return c;
      return String(a.name).localeCompare(String(b.name), 'ko');
    });
    ranked.forEach(function (s, i) { STATE.pmap[String(s.code)].rank = i + 1; });
    if (teamView) {
      // 팀 발굴 레이어에서는 그 팀의 기준 순서(보유 중 → 다음 후보 1위…)가 기본 정렬이다.
      ranked.sort(function (a, b) {
        return (teamView.order[String(a.code)] || 0) - (teamView.order[String(b.code)] || 0);
      });
      ranked.forEach(function (s) {
        var r = teamView.byCode[String(s.code)] || {};
        var pm = STATE.pmap[String(s.code)];
        pm.rank = r.rank || 0;
        pm.pteam = { rank: r.rank || 0, held: !!r.held, score: r.score, basis: r.basis };
      });
    }

    // 시장별 순위 — '전체'에서 한국·미국 TOP 3를 따로 보여 주기 위한 묶음
    var groups = { KR: [], US: [], ETF: [] };
    ranked.forEach(function (s) { groups[marketGroup(s)].push(s); });

    // 7) 정렬 — 기본은 투자 우선순위 순
    var key = STATE.sort.key, dir = STATE.sort.dir;
    if (key === 'priority') {
      stocks = ranked;
    } else {
      stocks.sort(function (a, b) {
        var av = screenValue(a, key), bv = screenValue(b, key);
        if (typeof av === 'string' || typeof bv === 'string') {
          return String(av || '').localeCompare(String(bv || ''), 'ko') * dir;
        }
        if (av === null || av === undefined) return 1;
        if (bv === null || bv === undefined) return -1;
        return (av - bv) * dir;
      });
    }

    // 8) 요약
    var buyN = stocks.filter(function (s) { return screenGrade(s) >= 4; }).length;
    var neuN = stocks.filter(function (s) { return screenGrade(s) === 3; }).length;
    var sellN = stocks.filter(function (s) { return screenGrade(s) <= 2; }).length;
    var avgChg = stocks.length
      ? stocks.reduce(function (t, s) { return t + (s.change_pct || 0); }, 0) / stocks.length : null;
    var netBuyN = stocks.filter(function (s) { var n = supplyNet(s); return n !== null && n > 0; }).length;
    var above200 = stocks.filter(function (s) { var p = ma200Pos(s); return p !== null && p > 0; }).length;
    var leadN = stocks.filter(function (s) { var c = c7Of(s); return !!(c && c.lead); }).length;

    var sumHtml = '<div class="screen-summary">' +
      '<div class="ss-top"><b class="ss-count">' + stocks.length + '</b><span class="ss-unit">종목</span>' +
      '<span class="ss-scope">' + asset.emoji + ' ' + asset.label +
        (per === 'ALL' ? '' : ' · ' + periodDef(per).emoji + ' ' + periodDef(per).label + ' ' + minFit + '점↑') +
        (teamView ? ' · 🏆 ' + escHtml(teamView.key) + '팀 발굴' : '') + '</span>' +
      (STATE.asset === 'ALL' ? '' : '<span class="ss-of">/ 전체 ' + all.length + '종목</span>') +
      '<span class="ss-stats">' +
      triPill('buy', '매수 ' + buyN, 'sm') + triPill('neutral', '중립 ' + neuN, 'sm') + triPill('sell', '매도 ' + sellN, 'sm') +
      (avgChg === null ? '' : '<span class="ss-stat">평균 등락 <b class="' + cls(avgChg) + '">' + pct(avgChg, 2) + '</b></span>') +
      (netBuyN ? '<span class="ss-stat">외인·기관 순매수 <b>' + netBuyN + '</b></span>' : '') +
      (above200 ? '<span class="ss-stat">200일선 위 <b>' + above200 + '</b></span>' : '') +
      (leadN ? '<span class="ss-stat c7">C7 주도 <b>' + leadN + '</b></span>' : '') +
      '</span></div>' +
      '</div>';

    var head = '<th class="fav-col">★</th>' +
      '<th class="rank-col" data-sort="priority" title="투자 우선순위 순으로 정렬">순위' +
      (STATE.sort.key === 'priority' ? '<span class="sort-ind">' + (STATE.sort.dir > 0 ? '▲' : '▼') + '</span>' : '') + '</th>' +
      SCREEN_COLUMNS.map(function (c) {
      var sortable = c.key !== '__act';
      var ind = STATE.sort.key === c.key ? '<span class="sort-ind">' + (STATE.sort.dir > 0 ? '▲' : '▼') + '</span>' : '';
      return '<th' + (sortable ? ' data-sort="' + c.key + '"' : '') + '>' + c.label + ind + '</th>';
    }).join('');

    var shown = stocks.slice(0, Math.max(20, STATE.screenShow || 50));
    var emptyMsg = teamView
      ? '이 팀의 발굴 기준에 맞는 종목이 지금은 없습니다 — 아래 「팀 해제」로 전체 종목을 보거나 다른 팀을 골라 보세요.'
      : '조건에 맞는 종목이 없습니다. 조건을 하나씩 풀어 보세요.';
    var mrows = [];
    var rows = shown.map(function (s) {
      var up = targetUpside(s);
      var kind = screenKind(s);
      var pr = STATE.pmap[String(s.code)] || { rank: 0, value: 0 };
      var rcls = [];
      if (isFav(s.code)) rcls.push('is-fav');
      if (pr.rank && pr.rank <= 3) rcls.push('is-top');
      var pbadge = (preset && typeof preset.badge === 'function') ? (preset.badge(s) || '') : '';
      // 추천 기간 칸 — 기간을 고르면 그 기간 점수·근거, '전체'면 가장 잘 맞는 기간을 보여 준다.
      var ps = pr.ps;
      var showId = per !== 'ALL' ? per : (ps && ps.best ? ps.best : 'm');
      var pv = ps && ps.scores ? ps.scores[showId] : null;
      var pwhy = (ps && ps.why) ? (ps.why[showId] || '') : '';
      // 🏆 팀 발굴에서는 이 칸의 작은 글씨를 '그 팀이 왜 이 종목을 사는지'(팀 점수·근거)로 바꿔 단다
      //   — 줄을 하나 더 넣어 표를 높이지 않으면서 팀 기준이 바로 보이게 한다.
      var teamWhy = pr.pteam ? ('🏆 ' + (pr.pteam.basis || '')) : '';
      if (teamWhy) pwhy = teamWhy;
      // 모바일 컴팩트 줄(≤768px) — 한 종목을 두 줄로 요약하고 상세보기를 펼치면 나머지 지표가 열린다.
      //  PC 표(.screen-table)는 그대로 두고, 좁은 화면에서만 표 대신 이 목록을 보여 준다.
      var mOpen = STATE.scrOpen === String(s.code);
      var mId = 'scrD-' + String(s.code).replace(/[^A-Za-z0-9_-]/g, '_');
      var mprice = fmtPrice(s.close, s.market === 'US' ? 'USD' : 'KRW');
      var mrCls = ['scr-mrow'].concat(rcls).concat(mOpen ? ['open'] : []).join(' ');
      mrows.push('<div class="' + mrCls + '" data-mrow="' + s.code + '">' +
        '<div class="scr-mhead">' +
          '<span class="scr-mrank">' + (pr.pteam ? (pr.pteam.rank || '—') : (pr.rank || '—')) + '</span>' +
          '<button type="button" class="scr-mname" data-target="stock:' + s.code + '" title="차트로 보기">' +
            '<span class="scr-mn1">' + s.name + '</span>' +
            '<span class="scr-mn2">' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') + '</span></button>' +
          '<span class="scr-mprice">' + mprice + '</span>' +
          '<span class="scr-mchg ' + cls(s.change_pct) + '">' + pct(s.change_pct) + '</span>' +
          starBtn(s.code, 'scr-mstar') +
        '</div>' +
        '<div class="scr-mmeta">' +
          triPill(kind, null, 'sm scr-sig') +
          periodBadge(showId, pv) +
          '<span class="scr-mup ' + (up === null ? '' : cls(up)) + '">목표 ' + (up === null ? '—' : pct(up, 1)) + '</span>' +
          (pbadge ? '<span class="strat-badge">' + pbadge + '</span>' : '') +
          (isEtfAsset(s) ? (STATE.asset === 'ALL' ? '' : etfBadge()) : '') +
          c7Badge(s) + ptNameFlag(s, pr).replace(/class="pt-flag /g, 'class="scr-mflag ') +
          '<button type="button" class="scr-mtoggle" data-scr-toggle="' + s.code + '" aria-expanded="' + (mOpen ? 'true' : 'false') + '" aria-controls="' + mId + '">' +
            (mOpen ? '접기 ▴' : '상세보기 ▾') + '</button>' +
        '</div>' +
        '<div class="scr-mdetail" id="' + mId + '"' + (mOpen ? '' : ' hidden') + '>' +
          '<p class="scr-mdsub">' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') +
            (s.sector ? ' · ' + s.sector : '') + '</p>' +
          '<div class="scr-md-grid">' +
            '<div><span>목표여력</span><b class="' + (up === null ? '' : cls(up)) + '">' + (up === null ? '—' : pct(up, 1)) + '</b></div>' +
            '<div><span>PER</span><b>' + fmt(s.per, 2) + '</b></div>' +
            '<div><span>PBR</span><b>' + fmt(s.pbr, 2) + '</b></div>' +
            '<div><span>배당률</span><b>' + fmt(s.div_yield, 2) + '</b></div>' +
            '<div><span>RSI(14)</span><b>' + fmt(s.rsi14, 1) + '</b></div>' +
            '<div><span>거래량배</span><b' + ((s.volume_ratio || 0) >= 1.5 ? ' class="up"' : '') + '>' + fmt(s.volume_ratio, 2) + '</b></div>' +
            '<div class="wide"><span>추천 기간</span><b>' + periodBadge(showId, pv) + '</b></div>' +
            '<div><span>등락률</span><b class="' + cls(s.change_pct) + '">' + pct(s.change_pct) + '</b></div>' +
          '</div>' +
          (pwhy ? '<p class="scr-mdwhy">' + escHtml(pwhy) + '</p>' : '') +
          '<div class="scr-mdact">' +
            '<button type="button" class="mini-btn" data-target="stock:' + s.code + '">📊 차트·시그널</button>' +
            '<button type="button" class="mini-btn" data-company-link="' + s.code + '">🏢 기업분석</button>' +
          '</div>' +
        '</div>' +
        '</div>');
      return '<tr data-mkt="' + marketGroup(s) + '"' + (rcls.length ? ' class="' + rcls.join(' ') + '"' : '') + '>' +
        '<td class="fav-col">' + starBtn(s.code) + '</td>' +
        '<td class="rank-cell">' + (pr.pteam ? ptRankCell(pr.pteam) : rankCell(pr.rank, pr.value)) + '</td>' +
        '<td class="name-cell" data-target="stock:' + s.code + '">' + s.name +
        (isEtfAsset(s) ? (STATE.asset === 'ALL' ? '' : ' ' + etfBadge()) : '') +
        (STATE.asset === 'ALL' ? ' ' + marketBadge(s) : '') + ' ' + c7Badge(s) + ' ' + ptNameFlag(s, pr) +
        '<small>' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') + ' · ' + (s.sector || '') + '</small></td>' +
        '<td>' + triPill(kind, null, 'sm scr-sig') + '</td>' +
        '<td class="scr-reason per-cell" title="' + escHtml(screenReason(s)) + '">' + periodBadge(showId, pv) +
        (pwhy ? '<small class="per-why">' + escHtml(pwhy) + '</small>' : '') +
        (pbadge ? '<span class="strat-badge">' + pbadge + '</span>' : '') + '</td>' +
        '<td class="num">' + fmtPrice(s.close, s.market === 'US' ? 'USD' : 'KRW') + '</td>' +
        '<td class="num ' + cls(s.change_pct) + '">' + pct(s.change_pct) + '</td>' +
        '<td class="num ' + (up === null ? '' : cls(up)) + '">' + (up === null ? '—' : pct(up, 1)) + '</td>' +
        '<td class="num">' + fmt(s.per, 2) + '</td>' +
        '<td class="num">' + fmt(s.pbr, 2) + '</td>' +
        '<td class="num">' + fmt(s.div_yield, 2) + '</td>' +
        '<td class="num">' + fmt(s.rsi14, 1) + '</td>' +
        '<td class="num ' + ((s.volume_ratio || 0) >= 1.5 ? 'up' : '') + '">' + fmt(s.volume_ratio, 2) + '</td>' +
        '<td class="scr-act"><button class="mini-btn" data-target="stock:' + s.code + '">차트</button>' +
        '<button class="mini-btn" data-company-link="' + s.code + '">기업분석</button></td>' +
        '</tr>';
    }).join('');

    var sortOpts = SORTS.map(function (o) {
      var lab = o.label;
      // 기간을 고르면 1순위 기준이 그 기간 적합도다 — 셀렉트에도 그렇게 보이게 한다.
      if (o.key === 'priority' && per !== 'ALL') {
        lab = periodDef(per).emoji + ' ' + periodDef(per).label + ' 적합도 순';
      }
      return '<option value="' + o.key + '"' + (STATE.sort.key === o.key ? ' selected' : '') + '>' + lab + '</option>';
    }).join('');

    // 모바일에서는 조건 묶음을 접어 두어 결과 표가 첫 화면에 보이게 한다.
    var isNarrow = (typeof window !== 'undefined' && window.innerWidth) ? window.innerWidth < 720 : false;
    var filtOpen = (STATE.scrFilterOpen === undefined || STATE.scrFilterOpen === null) ? !isNarrow : STATE.scrFilterOpen;
    var applied = (STATE.timing !== 'ALL' ? 1 : 0) + STATE.filters.length + (STATE.preset ? 1 : 0);

    // 화면 위쪽은 '① 시장·기간 → ② 투자 스타일 → ③ 지금 환경' 세 줄로 정돈한다.
    //  예전에는 안내 배너·세그먼트·기간·프리셋·추세·가중치·매크로가 각각 상자로 쌓여
    //  표가 첫 화면에 들어오지 않았다. 설명은 상자를 지우지 않고 한 줄 요약으로 줄였다.
    $('#screenBody').innerHTML =
      '<div class="scr-top">' + assetHtml + periodHtml + '</div>' +
      teamHtml +
      '<div class="preset-bar"><span class="preset-label">투자 스타일</span>' + presetHtml +
      '<button class="chip ghost" data-reset="1">↺ 초기화</button>' +
      (!STATE.data.strategy_summary ? '<span class="preset-warn">검증 전략 지표는 다음 데이터 갱신부터 표시됩니다</span>' : '') +
      '</div>' +
      '<div class="env-strip">' + stratTrendHtml() + weightModeBarHtml() + macroBarHtml() + riseLinkHtml() + '</div>' +
      '<details class="scr-filter-box"' + (filtOpen ? ' open' : '') + '><summary>필터 · 조건' +
      '<span class="hint">' + (applied ? applied + '개 적용 중' : '전체 보기') + '</span></summary>' +
      '<div class="chip-groups">' +
      '<div class="chip-group"><span class="cg-label">타이밍 신호</span>' + timingHtml +
      '<button class="chip fav-chip' + (STATE.favOnly ? ' on' : '') + '" data-favonly="1">★ 관심종목만' +
      '<span class="cnt">' + favCount + '</span></button></div>' +
      '<div class="chip-group"><span class="cg-label">기술적·가치 조건</span>' + chipHtml + '</div>' +
      '</div></details>' +
      sumHtml +
      marketTopHtml(groups, { period: per }) +
      '<div class="scr-toolbar">' +
      '<input id="screenQuery" class="scr-search" type="search" autocomplete="off"' +
      ' placeholder="종목명·코드 검색 (예: 삼성, 005930)" value="' + escHtml(STATE.screenQuery) + '"' +
      ' aria-label="종목 검색" />' +
      ((STATE.asset === 'KR' || STATE.asset === 'ALL')
        ? '<span class="scr-krx">' + [['ALL', '전체'], ['KOSPI', '코스피 200'], ['KOSDAQ', '코스닥 150']].map(function (k) {
            return '<button type="button" class="chip' + (STATE.screenKrx === k[0] ? ' on' : '') + '"' +
              ' data-skx="' + k[0] + '">' + k[1] + '</button>';
          }).join('') + '</span>'
        : '') +
      '<span class="hint">정렬</span>' +
      '<select id="sortSelect" aria-label="정렬 기준">' + sortOpts + '</select>' +
      '<span class="hint">☆ 관심 · 종목을 누르면 차트</span></div>' +
      '<div class="table-wrap screen-table-wrap"><table class="screen-table no-mcards"><thead><tr>' + head + '</tr></thead><tbody>' +
      (rows || '<tr><td colspan="14" style="text-align:center;padding:26px">' + emptyMsg + '</td></tr>') +
      '</tbody></table></div>' +
      '<div class="scr-mlist" role="list" aria-label="종목 목록">' +
      (mrows.length ? mrows.join('') : '<p class="scr-mempty">' + emptyMsg + '</p>') +
      '</div>' +
      (stocks.length > shown.length
        ? '<button type="button" class="scr-more" data-screenmore="1">' +
          '더 보기 (' + fmt(shown.length, 0) + ' / ' + fmt(stocks.length, 0) + '종목)</button>'
        : '') +
      foldNote('기준',
        '기간 점수 = ' + PERIOD_DEFS.map(function (d) { return d.emoji + ' ' + d.label + ' ' + d.desc; }).join(' / ') +
        ' (각 0~100점, 값이 없는 지표는 빼고 환산 · ' + minFit + '점 이상이면 그 기간에 적합). ' +
        '순위 = 차트·타이밍 27% + 목표가 여력 18% + 수급·거래량 13% + 실적·밸류 13% + 검증 전략 18% + C7 시장·상대강도 11%. ' +
        'C7 = 지수 200일선 위 + 60일 상대강도 > 0(주도주), 지수가 200일선 아래면 매수 강도를 낮깁니다. ' +
        'PER·PBR·배당은 국내 NAVER · 미국 Yahoo Finance.' +
        (teamView ? ' 🏆 ' + teamView.key + '팀 발굴 = 모의투자 ' + teamView.key + '팀과 같은 기준으로 거른 뒤 그 팀 순서로 정렬했습니다 — ' +
          teamView.style + ' · ' + teamView.rule + '. 진입 기준 ' + (teamView.min ? fmt(teamView.min, 0) + '점 이상' : '없음(조건만)') +
          (teamView.focus ? ' · 팀 점수 = ' + teamView.focus : '') + '. ' +
          '보유 종목은 기준에 못 미쳐도 함께 보여 주고(🏆 보유 중), 다음 후보 순위는 지금 사지 않은 종목만으로 매깁니다. ' +
          '종목에 그 팀이 보는 지표가 없으면 그 종목은 빠집니다 — G팀은 PER·PBR·배당 중 두 축 이상, ' +
          'I팀은 외인·기관 수급(한국 종목만), J팀은 고정 자산배분 5종(069500·SPY·TLT·SCHD·488770)을 씁니다.' : ''));

    var box = $('#screenBody');
    var fbox = $('.scr-filter-box', box);
    if (fbox) fbox.addEventListener('toggle', function () { STATE.scrFilterOpen = fbox.open; });

    $$('[data-period]', box).forEach(function ( b ) {
      b.addEventListener('click', function () {
        STATE.periodSel = b.getAttribute('data-period') || 'ALL';
        STATE.screenShow = 50;
        STATE.sort = { key: 'priority', dir: -1 };   // 기간을 고르면 그 기간 점수 순으로
        renderScreener();
      });
    });

    // 🏆 팀별 발굴 — 팀 선택/해제, 그리고 이 팀의 모의투자 상세로
    var tsel = $('#screenTeamSel', box);
    if (tsel) {
      tsel.addEventListener('change', function () {
        STATE.screenTeam = tsel.value || null;
        STATE.screenShow = 50;
        STATE.sort = { key: 'priority', dir: -1 };   // 팀을 고르면 그 팀 순서로
        renderScreener();
      });
    }
    $$('[data-teamclear]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.screenTeam = null;
        STATE.screenShow = 50;
        renderScreener();
      });
    });
    $$('[data-ptteamgoto]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        ptDiscToPaper(b.getAttribute('data-ptteamgoto'));
      });
    });

    $$('[data-macro]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.macroOn = b.getAttribute('data-macro') !== 'off';
        try { localStorage.setItem('si-macro', STATE.macroOn ? 'on' : 'off'); } catch (e) {}
        renderScreener();
      });
    });
    $$('[data-wmode]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.c10mode = b.getAttribute('data-wmode') === 'std' ? 'std' : 'opt';
        renderScreener();
      });
    });
    /* 🔥 C7 스트립의 '⚡ 상대강도>지수' — 조건 칩을 직접 누른 것과 같은 효과 */
    $$('[data-c7rs]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var on = STATE.filters.indexOf('rs') >= 0;
        STATE.filters = on ? STATE.filters.filter(function (x) { return x !== 'rs'; })
          : STATE.filters.concat(['rs']);
        STATE.scrFilterOpen = true;
        STATE.screenShow = 50;
        renderScreener();
        showToast(on ? '상대강도 필터를 꺼습니다' : '60일 상대강도가 지수보다 강한 종목만 보고 있습니다');
      });
    });
    $$('[data-asset]', box).forEach(function (b) {
      b.addEventListener('click', function () { STATE.asset = b.getAttribute('data-asset'); renderScreener(); });
    });
    $$('[data-timing]', box).forEach(function (b) {
      b.addEventListener('click', function () { STATE.timing = b.getAttribute('data-timing'); renderScreener(); });
    });
    $$('[data-tag]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var t = b.getAttribute('data-tag');
        var i = STATE.filters.indexOf(t);
        if (i >= 0) STATE.filters.splice(i, 1); else STATE.filters.push(t);
        renderScreener();
      });
    });
    var sel = $('#sortSelect');
    if (sel) {
      sel.addEventListener('change', function () {
        var k = sel.value;
        var o = SORTS.filter(function (x) { return x.key === k; })[0];
        STATE.sort = { key: k, dir: o ? o.dir : -1 };
        renderScreener();
      });
    }
    $$('[data-preset]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var id = b.getAttribute('data-preset');
        STATE.preset = STATE.preset === id ? null : id;
        renderScreener();
      });
    });
    $$('[data-favonly]', box).forEach(function (b) {
      b.addEventListener('click', function () { STATE.favOnly = !STATE.favOnly; renderScreener(); });
    });
    $$('[data-reset]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.filters = []; STATE.preset = null; STATE.favOnly = false;
        STATE.asset = 'ALL'; STATE.timing = 'ALL'; STATE.periodSel = 'ALL';
        STATE.screenQuery = ''; STATE.screenKrx = 'ALL'; STATE.screenShow = 50;
        STATE.screenTeam = null;
        STATE.sort = { key: 'priority', dir: -1 };
        renderScreener();
      });
    });
    $$('[data-skx]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.screenKrx = b.getAttribute('data-skx');
        STATE.screenShow = 50;
        renderScreener();
      });
    });
    $$('[data-screenmore]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.screenShow = (STATE.screenShow || 50) + 100;
        renderScreener();
      });
    });
    var sqEl = $('#screenQuery', box);
    if (sqEl) {
      // 글자를 칠 때마다 바로 거르되, 입력 중 포커스·커서가 풀리지 않게 되돌려 준다.
      sqEl.addEventListener('input', function () {
        STATE.screenQuery = sqEl.value;
        STATE.screenShow = 50;
        renderScreener();
        var again = $('#screenQuery');
        if (again && again.focus) {
          try {
            again.focus();
            var n = String(STATE.screenQuery || '').length;
            if (again.setSelectionRange) again.setSelectionRange(n, n);
          } catch (e) {}
        }
      });
    }
    $$('[data-fav]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        toggleFav(b.getAttribute('data-fav'));
      });
    });
    $$('[data-goto-rising]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        switchTab('rising');
      });
    });
    $$('[data-company-link]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        openCompany(b.getAttribute('data-company-link'));
      });
    });
    // 모바일 컴팩트 줄 — 상세보기 펼침(한 번에 한 종목만 열어 둔다)
    $$('[data-scr-toggle]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        var code = b.getAttribute('data-scr-toggle');
        var row = b.closest ? b.closest('.scr-mrow') : null;
        var det = row && row.querySelector ? row.querySelector('.scr-mdetail') : null;
        if (!row || !det) return;
        var willOpen = det.hidden;
        $$('.scr-mrow.open', box).forEach(function (r0) {
          if (r0 === row) return;
          r0.classList.remove('open');
          var d0 = r0.querySelector('.scr-mdetail');
          if (d0) d0.hidden = true;
          var t0 = r0.querySelector('[data-scr-toggle]');
          if (t0) { t0.setAttribute('aria-expanded', 'false'); t0.textContent = '상세보기 ▾'; }
        });
        det.hidden = !willOpen;
        row.classList.toggle('open', willOpen);
        b.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        b.textContent = willOpen ? '접기 ▴' : '상세보기 ▾';
        STATE.scrOpen = willOpen ? String(code) : null;
      });
    });
    $$('th[data-sort]', box).forEach(function (th) {
      th.addEventListener('click', function () {
        var k = th.getAttribute('data-sort');
        if (STATE.sort.key === k) STATE.sort.dir *= -1;
        else STATE.sort = { key: k, dir: (k === 'name' || k === 'ma_alignment') ? 1 : -1 };
        renderScreener();
      });
    });
    bindTargetCards(box);
  }

  /* ---------------------------------------------------------------- 🔥 매집 세력 포착 탭
     기간 N = 5일 · 10일 · 20일(기본 5일) — 30일 평균이 이미 오른 종목을 잡는다는 지적에 따라 나눴다.
     조건 1: 최근 N영업일 '평균' 거래량이 직전 60영업일(최근 N영업일 제외) 평균의 3배 이상
     조건 2: 조건 1을 충족하면서 같은 N영업일 주가 등락률이 +3% 이하(하락·보합 포함)인 종목
     · 비교 구간은 최근 N영업일과 겹치지 않는다.
     · 조건 충족 결과와 '평균 배수 상위 참고' 목록은 화면에서 완전히 분리한다(섞지 않음).
     · 주 기준 = N일 평균 거래량 배수, 일별 최대 거래량 배수는 보조 참고치. */
  /* ---------------------------------------------------------------- 📊 전체 ETF (국내 상장 1,194종)
     목록에는 국내 상장 ETF 전체의 현재가·등락률·NAV·설정액·거래대금·3개월 수익률이 들어 있다.
     여기서는 검색·분류·정렬로 좁힌 뒤 차트분석으로 바로 넘긴다(일봉이 없는 ETF는 즉석 조회). */
  var ETF_CATS = [
    { id: 'ALL', label: '전체', short: '전체' },
    { id: 'kr', label: '국내지수', short: '국내지수' },
    { id: 'ovs', label: '미국·해외', short: '미국·해외' },
    { id: 'theme', label: '반도체·AI·테마', short: '테마' },
    { id: 'div', label: '배당·월배당', short: '배당' },
    { id: 'bond', label: '채권·금리', short: '채권' },
    { id: 'lev', label: '레버리지·인버스', short: '레버리지' },
    { id: 'mix', label: '원자재·혼합', short: '원자재' }
  ];
  var ETF_SORTS = [
    { key: 'value', label: '거래대금순' },
    { key: 'ret3m', label: '3개월 수익률순' },
    { key: 'chgUp', label: '등락률 높은순' },
    { key: 'chgDown', label: '등락률 낮은순' },
    { key: 'aum', label: '설정액순' },
    { key: 'dev', label: '괴리율 절대값순' }
  ];

  /* 종목명·분류에서 한 가지 대표 분류를 정한다(우선순위: 레버리지 → 채권 → 배당 → 테마 → 국내지수 → 미국·해외 → 원자재·혼합). */
  function etfCatOf(e) {
    var n = String((e && e.name) || '');
    var cat = String((e && e.category) || '');
    if (/레버리지|인버스|곱버스|[23]X|레버\s*2/.test(n)) return 'lev';
    if (cat === '채권·금리' || /채권|국채|금리|머니마켓|CD|KOFR|단기|회사채|종합채|미국채|TIPS|SOFR/.test(n)) return 'bond';
    if (/배당|월분배|월배당|커버드콜|리츠|REIT/i.test(n)) return 'div';
    if (cat === '업종·테마' || /반도체|AI|인공지능|2차전지|배터리|로봇|바이오|헬스|게임|엔터|화장품|자동차|방산|우주|메타버스|전기차|수소|원자력|조선|은행|증권|보험|인터넷|소비|여행|뉴딜|빅히트|BBIG|미디어|콘텐츠|전력|원전|철강|화학|건설|운송|해운|항공|리츠|K-\S/.test(n)) return 'theme';
    if (cat === '국내지수') return 'kr';
    if (cat === '해외') return 'ovs';
    return 'mix';
  }
  function etfCatLabel(id) {
    var c = ETF_CATS.filter(function (x) { return x.id === id; })[0];
    return c ? c.short : 'ETF';
  }

  /* NAV 괴리율 표기 — |괴리율| > 50% 는 오래된 NAV로 계산된 이상치(거래정지·상장폐지 예정 등)로 보고
     숫자 대신 '이상치' 배지로 높인다. 정렬·평균에서도 빼서 전체 목록을 왜곡하지 않게 한다. */
  var ETF_DEV_ANOMALY = 50;
  function etfDevOf(e) {
    var v = numOrNull(e && e.deviation_pct);
    if (v === null) return null;
    return { v: v, anomaly: Math.abs(v) > ETF_DEV_ANOMALY };
  }
  function etfDevPlain(e, digits) {
    var d = etfDevOf(e);
    if (!d) return '—';
    if (d.anomaly) return '이상치';
    return pct(d.v, digits === undefined ? 2 : digits);
  }
  function etfDevHtml(e, digits) {
    var d = etfDevOf(e);
    if (!d) return '—';
    if (d.anomaly) {
      return '<span class="dev-anomaly" title="NAV ' + fmtPrice(e.nav, 'KRW') +
        ' 같은 오래된 기준가로 괴리율이 비정상으로 큽니다 — 거래정지·상장폐지 예정 ETF라 괴리율 해석이 어렵습니다">이상치</span>';
    }
    return '<span class="' + cls(d.v) + '">' + pct(d.v, digits === undefined ? 2 : digits) + '</span>';
  }

  /* 정렬 기준 값 — 없는 값은 항상 뒤로 보낸다. */
  function etfSortVal(e, key) {
    if (key === 'ret3m') return e.return_3m === undefined ? null : e.return_3m;
    if (key === 'chgUp' || key === 'chgDown') return e.change_pct === undefined ? null : e.change_pct;
    if (key === 'aum') return e.aum_krw === undefined ? null : e.aum_krw;
    if (key === 'dev') {
      var dd = etfDevOf(e);
      return (!dd || dd.anomaly) ? null : Math.abs(dd.v);
    }
    return e.value_krw === undefined ? null : e.value_krw;
  }

  function renderEtfAll() {
    var box = $('#etfAllBody');
    if (!box) return;
    var all = etfList();
    if (!all.length) {
      loadEtfList();
      box.innerHTML = '<div class="skeleton">ETF 1,194종 목록을 불러오는 중 <span class="loading-dot"></span></div>';
      return;
    }
    var cat = STATE.etfAllCat || 'ALL';
    var sortKey = STATE.etfAllSort || 'value';
    var q = String(STATE.etfAllQuery || '').trim();
    var cntEl = $('#etfAllCount');
    if (cntEl) cntEl.textContent = '국내 상장 ' + fmt(all.length, 0) + '종 · 일봉 즉석 조회';

    /* 1) 분류별 개수 — 칩에 붙여 한 번에 분포를 보여 준다. */
    var catN = {};
    all.forEach(function (e) { var k = etfCatOf(e); catN[k] = (catN[k] || 0) + 1; });

    /* 2) 거르기 — 검색어 + 분류 */
    var list = all.filter(function (e) {
      if (cat !== 'ALL' && etfCatOf(e) !== cat) return false;
      if (q && !assetMatch(q, e.name, e.code, e.keywords)) return false;
      return true;
    });

    /* 3) 정렬 */
    var dir = (sortKey === 'chgDown') ? 1 : -1;
    list = list.slice().sort(function (a, b) {
      var av = etfSortVal(a, sortKey), bv = etfSortVal(b, sortKey);
      if (av === null || av === undefined) return (bv === null || bv === undefined) ? 0 : 1;
      if (bv === null || bv === undefined) return -1;
      if (av === bv) return String(a.name).localeCompare(String(b.name), 'ko');
      return (av - bv) * dir;
    });

    /* 4) 요약 KPI — 전체는 검색과 무관하게 1,194종 기준, 상승/하락·평균은 지금 목록 기준 */
    var up = 0, down = 0, flat = 0, chgSum = 0, chgN = 0, valSum = 0;
    list.forEach(function (e) {
      var c = e.change_pct;
      if (c === null || c === undefined) return;
      if (c > 0) up++; else if (c < 0) down++; else flat++;
      chgSum += c; chgN++;
    });
    all.forEach(function (e) { if (isFinite(e.value_krw)) valSum += e.value_krw; });
    var avgChg = chgN ? chgSum / chgN : null;
    function kpi(label, value, sub, tone) {
      return '<div class="etf-kpi' + (tone ? ' ' + tone : '') + '"><span>' + label + '</span>' +
        '<b>' + value + '</b>' + (sub ? '<em>' + sub + '</em>' : '') + '</div>';
    }
    var kpiHtml = '<div class="etf-kpis">' +
      kpi('전체 ETF', fmt(all.length, 0) + '종', '국내 상장 전체') +
      kpi('상승 / 하락', up + ' <i>/</i> ' + down, (flat ? '보합 ' + flat + ' · ' : '') + '지금 목록 ' + fmt(list.length, 0) + '종', 'up') +
      kpi('평균 등락률', (avgChg === null ? '—' : pct(avgChg, 2)), '지금 목록 기준', cls(avgChg)) +
      kpi('총 거래대금', capFmt(valSum) + '원', '전체 합산', '') +
      '</div>';

    /* 5) 칩·정렬·검색 */
    var chipHtml = ETF_CATS.map(function (c) {
      var n = (c.id === 'ALL') ? all.length : (catN[c.id] || 0);
      return '<button type="button" class="chip' + (cat === c.id ? ' on' : '') + '" data-etfcat="' + c.id + '">' +
        c.label + '<span class="cnt">' + fmt(n, 0) + '</span></button>';
    }).join('');
    var sortHtml = ETF_SORTS.map(function (s) {
      return '<option value="' + s.key + '"' + (sortKey === s.key ? ' selected' : '') + '>' + s.label + '</option>';
    }).join('');

    var shown = list.slice(0, Math.max(50, STATE.etfAllShow || 50));
    var rows = shown.map(function (e) {
      var k = etfCatOf(e);
      var nav = (e.nav === undefined || e.nav === null) ? '—' : fmtPrice(e.nav, 'KRW');
      var devD = etfDevOf(e);
      var dev = !devD ? '' : (devD.anomaly
        ? ' <span class="dev-anomaly" title="오래된 NAV 기준 — 거래정지·상장폐지 예정 ETF로 괴리율 해석 불가">이상치</span>'
        : ' <small class="' + cls(e.deviation_pct) + '">' + pct(e.deviation_pct, 2) + '</small>');
      var ch = etfHistOf(e.code);
      var dot = (ch && ch.status === 'ok') ? '<span class="etf-ready" title="이 기기에서 일봉을 이미 받아 두었습니다">●</span>' : '';
      return '<tr data-etf="' + e.code + '">' +
        '<td class="name-cell" data-target="stock:' + e.code + '">' + escHtml(e.name || e.code) + ' ' + dot +
          '<small>' + e.code + (e.volume ? ' · 거래량 ' + volText(e.volume) : '') + (e.category ? ' · ' + escHtml(e.category) : '') + '</small></td>' +
        '<td><span class="etf-cat etf-cat-' + k + '">' + etfCatLabel(k) + '</span></td>' +
        '<td class="num">' + ((e.price === undefined || e.price === null) ? '—' : fmtPrice(e.price, 'KRW')) + '</td>' +
        '<td class="num ' + cls(e.change_pct) + '">' + pct(e.change_pct, 2) + '</td>' +
        '<td class="num">' + nav + dev + '</td>' +
        '<td class="num">' + (e.value_krw ? capFmt(e.value_krw) + '원' : '—') + '</td>' +
        '<td class="num">' + (e.aum_krw ? capFmt(e.aum_krw) + '원' : '—') + '</td>' +
        '<td class="num ' + cls(e.return_3m) + '">' + pct(e.return_3m, 2) + '</td>' +
        '<td class="scr-act"><button type="button" class="mini-btn" data-target="stock:' + e.code + '">차트분석</button></td>' +
        '</tr>';
    }).join('');

    var head = '<th>종목명</th><th>분류</th><th>현재가</th><th>등락률</th><th>NAV(괴리율)</th>' +
      '<th>거래대금</th><th>설정액</th><th>3개월</th><th></th>';

    box.innerHTML = kpiHtml +
      '<div class="etf-toolbar">' +
        '<input id="etfAllQuery" class="scr-search" type="search" autocomplete="off"' +
        ' placeholder="ETF 이름·코드 검색 (예: 배당, 360750)" value="' + escHtml(STATE.etfAllQuery) + '"' +
        ' aria-label="ETF 검색" />' +
        '<span class="hint">정렬</span>' +
        '<select id="etfAllSort" aria-label="ETF 정렬 기준">' + sortHtml + '</select>' +
        '<span class="hint">종목을 누르면 즉석 차트분석</span>' +
      '</div>' +
      '<div class="etf-cats">' + chipHtml + '</div>' +
      '<div class="etf-list-sum"><b>' + fmt(list.length, 0) + '</b>종' +
        (cat === 'ALL' ? '' : ' · ' + etfCatLabel(cat)) +
        (q ? ' · “‘' + escHtml(q) + '” 검색' : '') +
        (list.length > shown.length ? ' · ' + fmt(shown.length, 0) + '개씩 보기' : '') + '</div>' +
      '<div class="table-wrap"><table class="screen-table etf-table"><thead><tr>' + head + '</tr></thead><tbody>' +
      (rows || '<tr><td colspan="9" style="text-align:center;padding:26px">조건에 맞는 ETF가 없습니다. 검색어를 지우거나 분류를 “전체”로 바꿔 보세요.</td></tr>') +
      '</tbody></table></div>' +
      (list.length > shown.length
        ? '<button type="button" class="scr-more" data-etfmore="1">더 보기 (' +
          fmt(shown.length, 0) + ' / ' + fmt(list.length, 0) + '종)</button>'
        : '') +
      foldNote('기준',
        '목록은 NAVER 금융에서 수집한 국내 상장 ETF ' + fmt(all.length, 0) + '종(기준일 ' +
        (((etfBox() || {}).generated_at) ? fmtDateTime((etfBox() || {}).generated_at) : '—') + ')입니다. ' +
        '분류는 종목명·수집 분류로 자동으로 나눈 것이고, NAV 괴리율은 (시장가 ÷ NAV − 1)입니다. ' +
        '일봉 데이터는 수집된 ETF 23종만 들어 있어, 나머지는 [차트분석]을 누를 때마다 네이버 금융에서 250봉을 즉석으로 받아 계산합니다(서버 10분 캐시).');

    /* 6) 동작 */
    $$('[data-etfcat]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.etfAllCat = b.getAttribute('data-etfcat');
        STATE.etfAllShow = 50;
        renderEtfAll();
      });
    });
    var sel = $('#etfAllSort', box);
    if (sel) {
      sel.addEventListener('change', function () {
        STATE.etfAllSort = sel.value;
        STATE.etfAllShow = 50;
        renderEtfAll();
      });
    }
    $$('[data-etfmore]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.etfAllShow = (STATE.etfAllShow || 50) + 50;
        renderEtfAll();
      });
    });
    var inp = $('#etfAllQuery', box);
    if (inp) {
      inp.addEventListener('input', function () {
        STATE.etfAllQuery = inp.value;
        STATE.etfAllShow = 50;
        renderEtfAll();
        var again = $('#etfAllQuery');
        if (again && again.focus) {
          try {
            again.focus();
            var n = String(STATE.etfAllQuery || '').length;
            if (again.setSelectionRange) again.setSelectionRange(n, n);
          } catch (e) {}
        }
      });
    }
    // 행 전체를 눌러도 차트로 — 버튼·[data-target] 은 각자 처리하므로 건너뛴다(이중 이동·히스토리 방지).
    $$('[data-etf]', box).forEach(function (tr) {
      tr.addEventListener('click', function (e) {
        var el = e && e.target;
        while (el && el !== tr) {
          var tag = el.tagName ? String(el.tagName).toUpperCase() : '';
          if (tag === 'BUTTON' || tag === 'A' || tag === 'INPUT' ||
              (el.getAttribute && el.getAttribute('data-target'))) return;
          el = el.parentNode;
        }
        goChartByCode(tr.getAttribute('data-etf'));
      });
    });
    bindTargetCards(box);
  }

  var RISE_PERIODS = ['5', '10', '20'];

  function risePeriod() {
    var p = String(STATE.risingPeriod || '5');
    return RISE_PERIODS.indexOf(p) >= 0 ? p : '5';
  }

  function riseFormula(N) {
    return '최근 ' + N + '영업일 평균 거래량 ÷ 직전 60영업일(최근 ' + N + '영업일 제외) 평균 거래량 ≥ 3.0배 · ' +
      '최근 ' + N + '영업일 주가 등락률 ≤ +3.0%';
  }

  function riseTabs() {
    var N = risePeriod();
    return [
      { id: 'cond1', label: '조건 1 · ' + N + '일 평균 3배↑',
        desc: '최근 ' + N + '영업일 평균 거래량이 직전 60영업일(최근 ' + N + '영업일을 뺀) 평균의 3배 이상인 종목입니다. ' +
              '하루 폭증이 아니라 ' + N + '영업일 동안 평소보다 많이 거래된 흐름을 봅니다. 주가가 같이 올랐어도 거래량 조건만 보면 여기에 들어갑니다.' },
      { id: 'cond2', label: '조건 2 · ' + N + '일 평균 3배↑ · 주가 ≤ +3%',
        desc: '조건 1을 충족하면서 같은 ' + N + '영업일 주가 등락률이 +3.0% 이하인 종목입니다. ' +
              '물량은 3배 이상 늘었는데 가격이 눌려 있어 매집(조용한 매수) 의심 구간으로 봅니다.' }
    ];
  }

  function riseInfo(period) {
    var d = STATE.data;
    if (!d) return null;
    var all = d.stocks || [];
    if (!all.length) return null;
    var P = String(period || risePeriod());
    // 수집기가 넣은 요약(volume_surge.periods[N])이 있으면 산식·기준일만 쓰고, 건수는 화면에 그리는
    // 종목별 값(vsOf)과 항상 같도록 여기서 다시 센다(이전 데이터로 열어도 화면이 비지 않는다).
    var storedAll = d.volume_surge || {};
    var stored = (storedAll.periods || {})[P] || storedAll;
    var c1 = [], c2 = [], near = [], asof = storedAll.asof || stored.asof || null;
    all.forEach(function (s) {
      var v = vsOf(s, P);
      if (!v) return;
      if (v.cond1) c1.push(s);
      if (v.cond2) c2.push(s);
      if (!v.cond1) near.push(s);            // 조건 미충족 = 참고 후보
      if (v.surge_date && (!asof || v.surge_date > asof)) asof = v.surge_date;
    });
    var avgOf = function (s) { return (vsOf(s, P) || {}).avg_vol_ratio || 0; };
    near.sort(function (a, b) { return avgOf(b) - avgOf(a); });
    return {
      asof: asof,
      period: P,
      formula: stored.formula || storedAll.formula || riseFormula(P),
      universe: all.length,
      counts: { universe: all.length, cond1: c1.length, cond2: c2.length, near: near.length },
      near: near.slice(0, 10).map(function (s) {
        var v = vsOf(s, P) || {};
        return { code: s.code, name: s.name, multiple: v.avg_vol_ratio, avg_multiple: v.avg_vol_ratio, max_multiple: v.max_vol_ratio };
      })
    };
  }

  function riseAll() {
    return (STATE.data && STATE.data.stocks) || [];
  }

  /* 종목별 매집 지표 — 수집기가 계산한 volume_surge.periods[N] 을 쓰고,
     없는 예전 데이터는 일봉으로 같은 식을 화면에서 계산한다. */
  function vsOf(s, period) {
    var P = String(period || risePeriod());
    var v = s && s.volume_surge;
    var p = v && v.periods && v.periods[P];
    if (p && p.available) return p;
    return vsCompute(s, parseInt(P, 10) || 5);
  }

  function vsCompute(s, days) {
    var c = (s && s.candles) || {};
    var vol = c.volume || [], cl = c.close || [], tm = c.time || [];
    var n = Math.min(vol.length, cl.length, tm.length);
    if (n < days + 1) return null;
    var baseStart = Math.max(0, n - days - 60);
    var base = vol.slice(baseStart, n - days), recent = vol.slice(n - days);
    if (!base.length || !recent.length) return null;
    var sum = 0, i;
    for (i = 0; i < base.length; i++) sum += (base[i] || 0);
    var b = sum / base.length;
    if (!(b > 0)) return null;
    var mx = Math.max.apply(null, recent), pos = recent.indexOf(mx);
    var rsum = 0;
    for (i = 0; i < recent.length; i++) rsum += (recent[i] || 0);
    var si = n - days + pos;
    var pn = cl[n - days - 1] ? (cl[n - 1] / cl[n - days - 1] - 1) * 100 : null;
    var sd = (si > 0 && cl[si - 1]) ? (cl[si] / cl[si - 1] - 1) * 100 : null;
    var ratio = mx / b;
    var avgRatio = (rsum / recent.length) / b;
    var round2 = function (x) { return x === null || x === undefined ? null : Math.round(x * 100) / 100; };
    return {
      available: true,
      computed: 'client',
      recent_days: days,
      base_days: 60,
      max_vol_ratio: round2(ratio),
      avg_vol_ratio: round2(avgRatio),
      surge_count: recent.filter(function (x) { return (x || 0) / b >= 3; }).length,
      surge_date: kstDate(tm[si]),
      surge_day_change_pct: round2(sd),
      price_change_recent_pct: round2(pn),
      price_change_20d_pct: round2(pn),
      // 주 기준: N일 평균 거래량 배수 ≥ 3.0 · 주가 등락률 ≤ +3.0%
      cond1: avgRatio >= 3.0,
      cond2: avgRatio >= 3.0 && pn !== null && pn <= 3.0,
      near: avgRatio >= 1.5 && avgRatio < 3.0
    };
  }

  // 조건 충족 종목만 — N일 평균 거래량 배수 큰 순서(같으면 일별 최대 배수)
  function riseList(cond) {
    var P = risePeriod();
    return riseAll().filter(function (s) {
      var v = vsOf(s, P);
      return v && v[cond];
    }).sort(function (a, b) {
      var va = vsOf(a, P) || {}, vb = vsOf(b, P) || {};
      var d = (vb.avg_vol_ratio || 0) - (va.avg_vol_ratio || 0);
      if (d !== 0) return d;
      var m = (vb.max_vol_ratio || 0) - (va.max_vol_ratio || 0);
      return m !== 0 ? m : String(a.code).localeCompare(String(b.code));
    });
  }

  function riseEmptyHtml(n, cond) {
    var N = risePeriod();
    var what = cond === 'cond1' ? N + '일 평균 거래량 3배 이상' : '조건 2(' + N + '일 평균 3배↑ · 주가 +3% 이하)';
    return '<div class="rise-empty"><b>현재 유니버스(' + n + '종목) 중 ' + what + ' 충족 종목 0건</b>' +
      '<p>오늘 확정 종가 기준으로는 해당 종목이 없습니다. 기간을 바꾸거나, 바로 아래 참고 목록(' + N + '일 평균 거래량 배수 상위 10종목)에서 흐름을 이어 보세요.</p></div>';
  }

  function riseRowHtml(s, showCond2Flag) {
    var P = risePeriod();
    var v = vsOf(s, P) || {};
    var kind = screenKind(s);
    var score = chart10ScoreOf(s);
    var p30 = (v.price_change_recent_pct !== undefined && v.price_change_recent_pct !== null)
      ? v.price_change_recent_pct : v.price_change_20d_pct;
    var cur = s.market === 'US' ? 'USD' : 'KRW';
    var flag = (showCond2Flag && v.cond2)
      ? '<span class="rise-flag" title="조건 2(' + P + '영업일 주가 +3% 이하)도 충족 — ' + P + '영업일 등락률 ' + pct(p30) + '">주가 ≤ +3%</span>' : '';
    return '<tr class="rise-row' + (v.cond2 ? ' is-cond2' : '') + '" data-mkt="' + marketGroup(s) + '">' +
      '<td class="name-cell" data-target="stock:' + s.code + '">' + s.name + ' ' + marketBadge(s) + flag + ' ' +
      ptHoldBadge(s.code, true) +
      '<small>' + s.code + ' · ' + (s.market === 'KR' ? (s.krx || '국내') : '미국') +
      (s.sector ? ' · ' + s.sector : '') + '</small></td>' +
      '<td class="num">' + fmtPrice(s.close, cur) + '</td>' +
      '<td class="num ' + cls(p30) + '">' + pct(p30) + '</td>' +
      '<td class="num rise-mult"><b>' + fmt(v.avg_vol_ratio, 1) + '배</b>' +
      '<small>최대 ' + fmt(v.max_vol_ratio, 1) + '배</small></td>' +
      '<td class="rise-day">' + (v.surge_date || '—') +
      '<small class="' + cls(v.surge_day_change_pct) + '">당일 ' + pct(v.surge_day_change_pct) + '</small></td>' +
      '<td class="num rise-score-cell" title="13대 기법 가중치 종합 점수">' +
      (score === null ? '—' : fmt(score, 1) + '점') + ' ' + triPill(kind, null, 'sm') + '</td>' +
      '<td class="scr-act"><button class="mini-btn" data-target="stock:' + s.code + '">차트</button>' +
      '<button class="mini-btn" data-company-link="' + s.code + '">기업분석</button></td>' +
      '</tr>';
  }

  function renderRising() {
    var box = $('#risingBody');
    if (!box) return;
    var all = riseAll();
    if (!STATE.data || !all.length) {
      box.innerHTML = '<div class="skeleton">매집 세력 데이터를 불러오는 중 <span class="loading-dot"></span></div>';
      return;
    }
    if (STATE.rising !== 'cond1' && STATE.rising !== 'cond2') STATE.rising = 'cond1';
    if (!STATE.risingAsset) STATE.risingAsset = 'ALL';
    if (RISE_PERIODS.indexOf(String(STATE.risingPeriod)) < 0) STATE.risingPeriod = '5';

    var P = risePeriod();
    var info = riseInfo(P);
    if (!info) {
      box.innerHTML = '<div class="skeleton">매집 세력 데이터를 불러오는 중 <span class="loading-dot"></span></div>';
      return;
    }
    var tabs = riseTabs();
    var counts = info.counts || {};
    var universe = counts.universe || all.length;
    var c1 = counts.cond1 || 0;
    var c2 = counts.cond2 || 0;
    var nearN = counts.near || 0;
    var asset = assetFilter(STATE.risingAsset);
    var rows = riseList(STATE.rising).filter(asset.test);
    var tab = tabs.filter(function (t) { return t.id === STATE.rising; })[0] || tabs[0];

    // 1) 요약 — 유니버스 / 조건 1 / 조건 2 (선택 기간 기준)
    var sumHtml = '<div class="rise-sum">' +
      '<div class="rise-kpi"><span>유니버스</span><b>' + universe + '</b><em>종목·ETF</em></div>' +
      '<div class="rise-kpi c1"><span>조건 1</span><b>' + c1 + '</b><em>' + P + '일 평균 3배↑</em></div>' +
      '<div class="rise-kpi c2"><span>조건 2</span><b>' + c2 + '</b><em>주가 ≤ +3%</em></div>' +
      '<div class="rise-sum-asof">기준일 ' + (info.asof || '—') + ' 종가 · ' + P + '영업일 기준</div>' +
      '</div>';

    // 2) 기간 선택 — 5일 · 10일 · 20일 (각 기간의 조건 1·2 건수 표시)
    var perHtml = '<div class="rise-periods" role="tablist" aria-label="매집 평균 기간 선택">' +
      '<span class="rise-periods-k">평균 기간</span>' +
      RISE_PERIODS.map(function (p) {
        var pi = riseInfo(p) || { counts: {} };
        var pc = pi.counts || {};
        var on = P === p;
        return '<button class="rise-period' + (on ? ' on' : '') + '" role="tab" aria-selected="' + (on ? 'true' : 'false') +
          '" data-rise-period="' + p + '" title="최근 ' + p + '영업일 평균 거래량 기준으로 다시 계산">' +
          '<b>' + p + '일</b><small>조건1 ' + (pc.cond1 || 0) + ' · 조건2 ' + (pc.cond2 || 0) + '</small></button>';
      }).join('') + '</div>';

    // 3) 산출 공식 1줄(선택 기간의 정확한 계산식)
    var formulaHtml = '<p class="rise-formula">📐 ' + (info.formula || riseFormula(P)) + '</p>';

    // 4) 시장 필터
    var segHtml = '<div class="mkt-seg" role="tablist" aria-label="매집 세력 시장 선택">' +
      ASSET_FILTERS.map(function (a) {
        var n = riseList(STATE.rising).filter(a.test).length;
        var on = STATE.risingAsset === a.id;
        return '<button class="mkt-seg-btn' + (on ? ' on' : '') + '" role="tab" aria-selected="' +
          (on ? 'true' : 'false') + '" data-rise-asset="' + a.id + '" title="' + a.desc + '">' +
          '<span class="ms-emoji">' + a.emoji + '</span>' +
          '<span class="ms-text"><b>' + a.label + '</b><small>' + n + '종목</small></span></button>';
      }).join('') + '</div>';

    // 5) 조건 1 / 조건 2 전환(서로 섞지 않는다)
    var subHtml = '<div class="rise-subtabs" role="tablist" aria-label="조건 선택">' +
      tabs.map(function (t) {
        var n = t.id === 'cond1' ? c1 : c2;
        return '<button class="rise-sub' + (STATE.rising === t.id ? ' on' : '') + '" role="tab" aria-selected="' +
          (STATE.rising === t.id ? 'true' : 'false') + '" data-rise-tab="' + t.id + '" title="' + escHtml(t.desc) + '">' +
          t.label + '<span class="cnt">' + n + '</span></button>';
      }).join('') + '</div>';

    // 6) 조건 충족 표 — 주 기준은 N일 '평균' 거래량 배수, 일별 최대 배수는 보조
    var head = '<th>종목</th><th>현재가</th><th>최근 ' + P + '영업일 주가</th>' +
      '<th>' + P + '일 평균 거래량</th><th>폭증일</th><th>차트 점수</th><th>바로가기</th>';
    var body = rows.map(function (s) { return riseRowHtml(s, STATE.rising === 'cond1'); }).join('');
    var tableHtml = rows.length
      ? '<div class="table-wrap"><table class="rise-table"><thead><tr>' + head + '</tr></thead><tbody>' +
        body + '</tbody></table></div>'
      : riseEmptyHtml(universe, STATE.rising);

    // 7) 참고 — N일 평균 거래량 배수 상위 10종목(조건 1 미충족), 구분선 아래에 따로
    var near = info.near || [];
    var nearRows = near.map(function (n) {
      var s = riseAll().filter(function (x) { return String(x.code) === String(n.code); })[0];
      var v = (s && vsOf(s, P)) || {};
      var np = (v.price_change_recent_pct !== undefined ? v.price_change_recent_pct : v.price_change_20d_pct);
      return '<tr class="rise-near-row">' +
        '<td class="name-cell" data-target="stock:' + n.code + '">' + (n.name || (s && s.name) || n.code) +
        ' ' + (s ? marketBadge(s) : '') + '<small>' + n.code + '</small></td>' +
        '<td class="num rise-mult"><b>' + fmt(v.avg_vol_ratio, 1) + '배</b>' +
        '<small>최대 ' + fmt(v.max_vol_ratio, 1) + '배</small></td>' +
        '<td class="num ' + cls(np) + '">' + pct(np) + '</td>' +
        '<td class="rise-day">' + (v.surge_date || '—') + '</td></tr>';
    }).join('');
    var nearHtml = '<div class="rise-ref">' +
      '<div class="rise-ref-head"><b>참고 · ' + P + '일 평균 거래량 배수 상위</b>' +
      '<span>조건 미충족 상위 ' + near.length + '종목</span>' +
      '<em>조건 충족 아님</em></div>' +
      (nearRows
        ? '<div class="table-wrap"><table class="rise-table rise-near"><thead><tr>' +
          '<th>종목</th><th>' + P + '일 평균 거래량</th><th>최근 ' + P + '영업일 주가</th><th>폭증일</th></tr></thead><tbody>' +
          nearRows + '</tbody></table></div>'
        : '<p class="hint">오늘은 비교할 종목이 없습니다.</p>') +
      '<p class="hint">3배 미만은 조건 충족이 아닙니다 · 3배 미만 ' + nearN + '종목 중 상위 ' + near.length + '종목만 표시</p></div>';

    box.innerHTML = sumHtml + perHtml + formulaHtml + segHtml + subHtml + tableHtml + nearHtml +
      foldNote('산출 기준·한계',
        '<p>' + tab.desc + '</p>' +
        P + '일 평균 거래량 배수 = 최근 ' + P + '영업일 <b>평균</b> 거래량 ÷ 직전 60영업일(최근 ' + P + '영업일을 뺀) <b>평균</b> 거래량. ' +
        '비교 구간은 최근 ' + P + '영업일과 겹치지 않습니다. 일별 최대 배수는 보조 참고치입니다. ' +
        '기간을 짧게 잡을수록 최근 며칠의 물량 변화에 민감하고, 길게 잡을수록 이미 오른 종목이 섞이기 쉽습니다. ' +
        '거래량은 확정 일봉 기준(장중 실시간 아님)이고, 매집은 거래량·가격만으로 추정한 신호입니다.');

    $$('[data-rise-period]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.risingPeriod = b.getAttribute('data-rise-period');
        renderRising();
      });
    });
    $$('[data-rise-tab]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.rising = b.getAttribute('data-rise-tab');
        renderRising();
      });
    });
    $$('[data-rise-asset]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.risingAsset = b.getAttribute('data-rise-asset');
        renderRising();
      });
    });
    $$('[data-company-link]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        openCompany(b.getAttribute('data-company-link'));
      });
    });
    bindTargetCards(box);
  }

  /* ---------------------------------------------------------------- 🧭 오늘의 투자판단
     '무엇을 어떤 순서로 짚을까'를 매뉴얼로 두고, 단계마다 오늘 수집 데이터를 그대로 꽂는다.
     숫자는 data/market_data.json(추세전환·매크로·수급·채권·종목)과 클라이언트 VCP 계산에서만
     가져오고, 값이 없으면 '—'로 남긴다(빈칸을 임의 값으로 채우지 않는다). */
  var DEC_PLAN = {
    attack: { key: 'attack', label: '공격 비중 확대', tone: 'buy', icon: '🚀', cash: 30, stock: 70,
      line: '1~3단계가 모두 우호적입니다. 한 번에 다 담지 말고 3~5회로 나눠 들어가세요.' },
    select: { key: 'select', label: '선별 분할 접근', tone: 'neutral', icon: '⚖️', cash: 50, stock: 50,
      line: '신호가 엇갈립니다. 지수 전체보다 수급·실적이 받쳐 주는 종목만 골라 절반씩 나눠 들어가세요.' },
    defend: { key: 'defend', label: '관망·방어 우선', tone: 'sell', icon: '🛡️', cash: 70, stock: 30,
      line: '위험 신호가 우세합니다. 신규 매수는 멈추고 현금 비중을 먼저 확보하세요.' }
  };
  var DEC_CHECKS = [
    { id: 'size', t: '분할 진입 비중', d: '1차·2차·잔여로 나눠 정했나요? (예: 30% → 30% → 40%)' },
    { id: 'levels', t: '손절선·목표가', d: '사기 전에 숫자로 정했나요? 손절 -%, 목표 +%를 적어 두세요.' },
    { id: 'emotion', t: '감정 배제', d: '오늘 급등·급락에 끌려 결정하지 않았나요? 안 사는 것도 판단입니다.' },
    { id: 'flow', t: '수급 확인', d: '외국인 현물·비차익이 매수로 돌았는지 3단계에서 확인했나요?' },
    { id: 'note', t: '이유 기록', d: '산 이유와 나눌 자리를 한 줄로 남겼나요? 나중에 검증할 근거입니다.' }
  ];
  var DEC_LS = 'si-decision-checks';

  function decNum(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }

  function decFind(arr, key) {
    var a = arr || [];
    for (var i = 0; i < a.length; i++) if (a[i] && a[i].key === key) return a[i];
    return null;
  }

  /* 1~3단계 점수를 45:30:25로 묶어 오늘의 종합 점수(0~100, 높을수록 우호적)를 만든다.
     한 단계라도 데이터가 비면 그 가중치를 빼고 남은 비중으로 다시 나눈다. */
  function decCtx() {
    var d = STATE.data || {};
    var tr = d.trend_reversal || {};
    var g = tr.grade || {};
    var mr = d.macro_regime || {};
    var lead = tr.leading || {};
    var s1 = decNum(g.score), s2 = decNum(mr.score), s3 = decNum((tr.supply || {}).score);
    var tw = 0, tv = 0;
    if (s1 !== null) { tv += s1 * 45; tw += 45; }
    if (s2 !== null) { tv += s2 * 30; tw += 30; }
    if (s3 !== null) { tv += s3 * 25; tw += 25; }
    var score = tw ? Math.round(tv / tw) : null;
    var key = score === null ? 'select' : (score >= 62 ? 'attack' : (score >= 42 ? 'select' : 'defend'));
    var capped = false;
    if (g.level === 2 && key === 'attack') { key = 'select'; capped = true; }
    return {
      d: d, tr: tr, g: g, mr: mr, lead: lead,
      sp: d.supply || {}, bd: d.bonds || {},
      s1: s1, s2: s2, s3: s3, score: score, capped: capped, plan: DEC_PLAN[key],
      bond: function (k) { return decFind((d.bonds || {}).items, k); },
      spread: function (k) { return decFind((d.bonds || {}).spreads, k); },
      leadOf: function (k) { return decFind(lead.items, k); },
      comp: function (k) { return decFind(mr.components, k); }
    };
  }

  function decKpi(o) {
    var v = (o.v === null || o.v === undefined || o.v === '') ? '—' : o.v;
    return '<div class="dec-kpi">' +
      '<span class="dk-l">' + o.l + '</span>' +
      '<b class="dk-v ' + (o.t || '') + '">' + v + '</b>' +
      (o.s ? '<span class="dk-s">' + o.s + '</span>' : '') +
      '</div>';
  }

  function decRules(rows) {
    return '<div class="dec-rules">' + rows.map(function (r) {
      return '<div class="dec-rule' + (r.on ? ' on' : '') + '">' +
        '<b>' + r.k + '</b><span>' + r.v + '</span></div>';
    }).join('') + '</div>';
  }

  function decFold(summary, body) {
    if (!body) return '';
    return '<details class="dec-fold"><summary>' + summary + '</summary><div class="dec-fold-body">' + body + '</div></details>';
  }

  function decStep(n, title, sub, badge, body, go) {
    return '<section class="card dec-step" id="dec-step-' + n + '">' +
      '<div class="dec-step-head">' +
        '<span class="dec-no" aria-hidden="true">' + n + '</span>' +
        '<div class="dec-step-t"><h3>' + title + '</h3>' + (sub ? '<p class="dec-sub">' + sub + '</p>' : '') + '</div>' +
        (badge ? '<span class="dec-badge ' + (badge.tone || '') + '">' + badge.text + '</span>' : '') +
      '</div>' + body +
      (go ? '<div class="dec-go-row"><button type="button" class="dec-go" data-dec-go="' + go.view + '">' +
        go.label + ' <span aria-hidden="true">→</span></button></div>' : '') +
      '</section>';
  }

  /* 오늘의 종합 판단에 쓰는 세 줄 — 1~3단계의 대표 숫자만 짧게. */
  function decReasonLines(c) {
    var out = [];
    var g = c.g, rd = c.tr.radar || {}, tm = c.tr.history_meta || {};

    var es = c.leadOf('ES_F'), nq = c.leadOf('NQ_F'), vix = c.leadOf('VIX');
    var fx = (c.lead && c.lead.fx) ? c.lead.fx : null;
    var t1 = '<b>① 장 날씨</b> — ' +
      (g.label ? hl(g.label + (c.s1 === null ? '' : ' ' + c.s1 + '점'), g.level === 2 ? 'warn' : 'key') : '데이터 없음');
    var b1 = [];
    if (es && decNum(es.change_pct) !== null) b1.push('S&amp;P500 선물 ' + pct(es.change_pct, 2));
    if (nq && decNum(nq.change_pct) !== null) b1.push('나스닥100 ' + pct(nq.change_pct, 2));
    if (vix && decNum(vix.value) !== null) b1.push('VIX ' + fmt(vix.value, 1));
    if (fx && decNum(fx.value) !== null) b1.push('원/달러 ' + fmt(fx.value, 1) + '원');
    if (b1.length) t1 += '. ' + b1.join(' · ');
    if (decNum(rd.warn_count) !== null && decNum(rd.catch_count) !== null) {
      t1 += '. 차트는 하락 전환 ' + fmt(rd.warn_count, 0) + ' vs 상승 ' + fmt(rd.catch_count, 0) + '종목';
    }
    if (tm.text) t1 += '. ' + tm.text;
    out.push(t1);

    var us10 = c.bond('US10Y'), us30 = c.bond('US30Y'), kr10 = c.bond('KR10Y'), sp102 = c.spread('US_10Y_2Y');
    var liq = c.comp('liquidity');
    var t2 = '<b>② 큰 물줄기</b> — 매크로 ' +
      (c.s2 === null ? '—' : hl(fmt(c.s2, 1) + '점', 'key')) + (c.mr.regime_label ? ' ' + c.mr.regime_label : '');
    var b2 = [];
    if (us10 && decNum(us10.value) !== null) b2.push('미 10년 ' + fmt(us10.value, 2) + '%');
    if (us30 && decNum(us30.value) !== null) b2.push('30년 ' + fmt(us30.value, 2) + '%');
    if (kr10 && decNum(kr10.value) !== null) b2.push('국고 10년 ' + fmt(kr10.value, 2) + '%');
    if (sp102 && decNum(sp102.value) !== null) b2.push('10Y−2Y ' + pct(sp102.value, 2).replace('%', '%p'));
    if (b2.length) t2 += '. ' + b2.join(' · ');
    if (liq && liq.value) t2 += '. ' + liq.value;
    // 연준 기준금리와 2년물 괴리(선반영) — 인상 자체보다 시장이 무엇을 미리 값에 넣었는지를 한 줄로.
    var fedc = c.mr.fed || null;
    if (fedc && fedc.label) {
      t2 += '. 연준 ' + fedc.label +
        (fedc.chg6m_bp !== null && fedc.chg6m_bp !== undefined ? '(6개월 ' + (fedc.chg6m_bp > 0 ? '+' : '') + fmt(fedc.chg6m_bp, 0) + 'bp)' : '') +
        (fedc.gap_pctp !== null && fedc.gap_pctp !== undefined
          ? ' · 2년−기준 ' + hl((fedc.gap_pctp > 0 ? '+' : '') + fmt(fedc.gap_pctp, 2) + '%p ' + (fedc.gap_label || ''), fedc.gap_state === 'above' ? 'warn' : 'key')
          : '');
    }
    out.push(t2);

    var spot = (c.sp.spot || {}).KOSPI || {};
    var prog = (c.sp.program || {}).KOSPI || {};
    var fut = (c.sp.futures || {}).flow || {};
    var trsup = c.tr.supply || {};
    var combo = trsup.combo || {};
    var b3 = [];
    if (decNum(spot.foreign) !== null) b3.push('외국인 현물 ' + signed(spot.foreign, 0) + '억원');
    if (decNum(prog.non_arbitrage) !== null) b3.push('비차익 ' + signed(prog.non_arbitrage, 0) + '억원');
    if (decNum(fut.foreign) !== null) b3.push('선물 ' + signed(fut.foreign, 0) + '계약');
    var adr = decNum((c.tr.breadth || {}).adr);
    if (adr !== null) b3.push('ADR ' + fmt(adr, 2));
    var t3 = '<b>③ 큰손의 속내</b> — ' + (combo.current_title ? hl(combo.current_title, 'key') : '데이터 없음') +
      (b3.length ? '. ' + b3.join(' · ') : '');
    if (trsup.hedge) t3 += '. 현물 매도 + 선물 매수는 전량 이탈보다 헤지·비중 축소에 가깝습니다';
    out.push(t3);
    return out;
  }

  function decHeroHtml(c) {
    var plan = c.plan, g = c.g;
    var meta = c.d.meta || {};
    var asof = asOfStamp(meta);
    var biz = fmtBizDate(String(meta.data_date || ''));
    var reasons = decReasonLines(c).map(function (t) { return '<li>' + t + '</li>'; }).join('');
    var cash = plan.cash, stockPct = plan.stock;
    var capped = c.capped
      ? '<p class="dec-cap">추세전환 ‘경고’가 남아 있어 공격 전환은 보류했습니다.</p>' : '';
    var scale = '<div class="dec-scale">' +
      '<span class="ds-i"><em>1단계 장 날씨</em><b>' + (c.s1 === null ? '—' : fmt(c.s1, 0) + '점') + '</b></span>' +
      '<span class="ds-i"><em>2단계 큰 물줄기</em><b>' + (c.s2 === null ? '—' : fmt(c.s2, 1) + '점') + '</b></span>' +
      '<span class="ds-i"><em>3단계 큰손</em><b>' + (c.s3 === null ? '—' : fmt(c.s3, 1) + '점') + '</b></span>' +
      '<span class="ds-i ds-total"><em>종합</em><b>' + (c.score === null ? '—' : fmt(c.score, 0) + '점') + '</b></span>' +
      '</div>';
    return '<div class="card dec-hero tone-' + plan.tone + '">' +
      '<div class="dec-hero-head">' +
        '<span class="dec-kicker">🧭 오늘의 투자판단</span>' +
        '<span class="dec-stamp">기준 ' + (biz || '—') + ' · 갱신 ' + (asof || '—') + ' KST</span>' +
      '</div>' +
      '<div class="dec-verdict-row">' +
        '<b class="dec-verdict"><span aria-hidden="true">' + plan.icon + '</span> ' + plan.label + '</b>' +
        '<span class="dec-score">종합 <b>' + (c.score === null ? '—' : fmt(c.score, 0)) + '</b><small>/100</small></span>' +
      '</div>' +
      '<p class="dec-lead">' + plan.line + '</p>' +
      capped +
      '<div class="dec-mix">' +
        '<div class="dec-mix-bar" role="img" aria-label="권장 감각 — 현금 ' + cash + '%, 주식 ' + stockPct + '%">' +
          '<i class="cash" style="width:' + cash + '%"></i><i class="stock" style="width:' + stockPct + '%"></i></div>' +
        '<div class="dec-mix-legend"><span>현금 <b>' + cash + '%</b></span><span>주식 <b>' + stockPct + '%</b></span></div>' +
      '</div>' +
      scale +
      '<ol class="dec-reasons">' + reasons + '</ol>' +
      '<div class="dec-hero-btns">' +
        '<button type="button" class="dec-chip" data-dec-go="reversal">⚡ 추세전환감지</button>' +
        '<button type="button" class="dec-chip" data-dec-go="liquidity">💧 유동성·채권</button>' +
        '<button type="button" class="dec-chip" data-dec-go="supply">📊 수급·프로그램</button>' +
        '<button type="button" class="dec-chip" data-dec-go="report">📋 종합 투자 리포트</button>' +
      '</div>' +
      '<p class="dec-note">권장 비중은 ‘감각’입니다 — 1~3단계 점수를 45:30:25로 묶은 종합 점수로 정합니다 ' +
      '(62점 이상 공격 / 42~61 선별 / 41점 이하 방어). 수집 데이터를 규칙대로 계산한 참고 자료이며 투자 자문이 아닙니다.</p>' +
      '</div>';
  }

  /* 1단계 — 장 날씨 & 위험도 */
  function decStep1(c) {
    var es = c.leadOf('ES_F'), nq = c.leadOf('NQ_F'), vix = c.leadOf('VIX');
    var fx = (c.lead && c.lead.fx) ? c.lead.fx : null;
    var rd = c.tr.radar || {};
    var tm = c.tr.history_meta || {};
    var D = c.g.direction || {};
    var k = '';
    k += decKpi({ l: '추세전환 등급', v: (c.g.label || '—') + (c.s1 === null ? '' : ' ' + fmt(c.s1, 0) + '점'),
      t: c.g.level === 2 ? 'lv2' : (c.g.level === 0 ? 'lv0' : 'lv1'), s: tm.text || '' });
    if (vix) k += decKpi({ l: 'VIX(공포지수)', v: decNum(vix.value) === null ? '—' : fmt(vix.value, 2),
      t: vix.level === 2 ? 'lv2' : (vix.level === 0 ? 'lv0' : 'lv1'), s: (vix.label || '—') + ' · 28 위면 공포' });
    if (es) k += decKpi({ l: 'S&P500 선물', v: pct(es.change_pct, 2), t: cls(es.change_pct), s: es.label || '' });
    if (nq) k += decKpi({ l: '나스닥100 선물', v: pct(nq.change_pct, 2), t: cls(nq.change_pct), s: nq.label || '' });
    if (fx) k += decKpi({ l: '원/달러 환율', v: decNum(fx.value) === null ? '—' : fmt(fx.value, 1) + '원',
      t: cls(fx.change_pct), s: pct(fx.change_pct, 2) + ' · 원화 약세면 부담' });
    k += decKpi({ l: '차트 레이더(최근 3봉)',
      v: (decNum(rd.warn_count) === null && decNum(rd.catch_count) === null) ? '—' :
        '하락 ' + fmt(rd.warn_count, 0) + ' · 상승 ' + fmt(rd.catch_count, 0),
      t: (decNum(rd.warn_count) !== null && decNum(rd.catch_count) !== null && rd.warn_count > rd.catch_count) ? 'down' : 'up',
      s: rd.scanned ? '유니버스 ' + fmt(rd.scanned, 0) + '종목' : '' });

    var lvNow = (c.g.level === 0 || c.g.level === 1 || c.g.level === 2) ? c.g.level : 1;
    var guide = (TR_PF_GUIDE[lvNow] || []).map(function (t, i) {
      return '<li><b>' + (i + 1) + '</b><span>' + t + '</span></li>';
    }).join('');
    /* C7 시장 국면 — 같은 ‘장 날씨’라도 지수가 200일선 위/아래인지에 따라 매수 강도가 달라진다. */
    var mt = ((c.d.strategy_summary || {}).market_trend) || {};
    var krAbove = !!(mt.KR && mt.KR.above);
    var usAbove = !!(mt.US && mt.US.above);
    var c7row = { k: 'C7 지수 200일선',
      v: (krAbove ? '코스피 위' : '코스피 아래') + ' · ' + (usAbove ? 'S&P500 위' : 'S&P500 아래') +
        ' — ' + ((krAbove && usAbove) ? '주도주 매수 가능 구간'
          : '지수가 200일선 아래면 신규 매수를 절반으로·60일 상대강도 약한 종목은 제외'),
      on: krAbove && usAbove };
    var rules = decRules([
      { k: '안정 67~100', v: '신규 매수 가능 — 분할로 비중을 늘리고 눌림목을 기다립니다.', on: lvNow === 0 },
      { k: '주의 34~66', v: '절반만 — 수급이 돌아선 것을 확인한 뒤 나머지를 넣습니다.', on: lvNow === 1 },
      { k: '경고 0~33', v: '신규 매수 중단 — 현금을 확보하고 손절선을 반드시 지킵니다.', on: lvNow === 2 },
      c7row
    ]) + (guide ? '<ul class="dec-guide">' + guide + '</ul>' : '') +
      '<p class="dec-note">점수는 100점이 가장 좋은(안정·분할 매집) 상황, 0점이 가장 나쁜(경고·매도) 상황입니다. ' +
      '종합 = ① 해외 선행 20% + ② 수급 변곡 28% + ③ 시장 체력 18% + ④ 차트 레이더 20% + ⑤ 뉴스 14%.</p>';

    var read = D.line ? '<div class="dec-read">' + D.line +
      (D.context ? '<span class="dec-watch">' + D.context + '</span>' : '') +
      (D.watch ? '<span class="dec-watch">' + D.watch + '</span>' : '') + '</div>' : '';

    var lvWord = (TR_LV[lvNow] || TR_LV[0]).word;
    var lvRule = lvNow === 0 ? '분할로 비중 확대' : (lvNow === 1 ? '절반만, 확인 뒤 추가' : '신규 매수 중단·현금 확보');
    var body = '<div class="dec-kpis">' + k + '</div>' + decC7Line(false) + read +
      decFold('판단 기준 — 지금은 ‘' + lvWord + '’ 구간: ' + lvRule, rules);
    return decStep(1, '장 날씨 &amp; 위험도', '추세전환감지 — 해외 선물·VIX·환율·하락 전환 종목 수',
      { text: (c.g.label || '—') + ' ' + (c.s1 === null ? '' : fmt(c.s1, 0) + '점'),
        tone: c.g.level === 2 ? 'b-lv2' : (c.g.level === 0 ? 'b-lv0' : 'b-lv1') },
      body, { view: 'reversal', label: '⚡ 추세전환감지에서 신호 5개 보기' });
  }

  /* 2단계 — 큰 물줄기(유동성·채권) */
  function decStep2(c) {
    var us10 = c.bond('US10Y'), us30 = c.bond('US30Y'), us2 = c.bond('US2Y');
    var kr10 = c.bond('KR10Y'), sp102 = c.spread('US_10Y_2Y'), spKr = c.spread('KR_US_10Y');
    var liq = c.comp('liquidity');
    var temp = (c.d.liquidity || {}).temperature || {};
    var k = '';
    var ms = c.s2;
    k += decKpi({ l: '매크로 국면', v: (c.mr.regime_label || '—') + (ms === null ? '' : ' ' + fmt(ms, 1) + '점'),
      t: ms === null ? '' : (ms >= 62 ? 'lv0' : (ms <= 41 ? 'lv2' : 'lv1')), s: '62점↑ 공격 · 41점↓ 방어' });
    if (us10) {
      var usSub = [];
      if (us2 && decNum(us2.value) !== null) usSub.push('2년 ' + fmt(us2.value, 2) + '%');
      if (us30 && decNum(us30.value) !== null) usSub.push('30년 ' + fmt(us30.value, 2) + '%');
      k += decKpi({ l: '미 국채 10년', v: fmt(us10.value, 3) + '%', t: cls(us10.bp || 0),
        s: usSub.join(' · ') || '금리 상승은 주식 밸류에이션에 부담' });
    }
    if (kr10) k += decKpi({ l: '국고채 10년', v: fmt(kr10.value, 3) + '%', t: cls(kr10.bp || 0),
      s: (kr10.bp === null || kr10.bp === undefined) ? '' : signed(kr10.bp, 1) + 'bp' });
    if (sp102) {
      k += decKpi({ l: '미 10Y−2Y 금리차', v: (sp102.value > 0 ? '+' : '') + fmt(sp102.value, 3) + '%p',
        t: sp102.value >= 0 ? 'up' : 'down', s: sp102.value >= 0 ? '정상(+) 구간 — 확장 기대' : '역전 — 경기 둔화 경계' });
    }
    if (spKr) k += decKpi({ l: '한미 금리차', v: (spKr.value > 0 ? '+' : '') + fmt(spKr.value, 2) + '%p',
      t: 'warn', s: spKr.value < 0 ? '미국이 높음 — 원화 자금 이탈 압력' : '한국이 높음' });
    if (liq) k += decKpi({ l: '국내 유동성', v: decNum(liq.score) === null ? '—' : fmt(liq.score, 0) + '점',
      t: liq.score >= 60 ? 'lv0' : (liq.score <= 41 ? 'lv2' : 'lv1'), s: liq.value || '' });
    // 연준 기준금리 + 2년물 괴리(선반영) — '인상은 이미 값에 들어갔다'를 숫자로 보여 준다.
    var fedc = c.mr.fed || null;
    if (fedc && fedc.label) {
      var fedSub = [];
      if (fedc.last_date) fedSub.push(fedDay(fedc.last_date) + (fedc.last_bp ? ' ' + (fedc.last_bp > 0 ? '+' : '') + fmt(fedc.last_bp, 0) + 'bp' : ''));
      if (fedc.chg6m_bp !== null && fedc.chg6m_bp !== undefined) fedSub.push('6개월 ' + (fedc.chg6m_bp > 0 ? '+' : '') + fmt(fedc.chg6m_bp, 0) + 'bp');
      if (fedc.cycle_label) fedSub.push(fedc.cycle_label);
      k += decKpi({ l: '연준 기준금리', v: escHtml(fedc.label),
        t: fedc.cycle === 'hike' ? 'lv2' : (fedc.cycle === 'cut' ? 'lv0' : 'lv1'), s: fedSub.join(' · ') });
      if (fedc.gap_pctp !== null && fedc.gap_pctp !== undefined) {
        k += decKpi({ l: '시장 선반영(2년−기준)',
          v: (fedc.gap_pctp > 0 ? '+' : '') + fmt(fedc.gap_pctp, 2) + '%p',
          t: fedGapTone(fedc.gap_pctp),
          s: (fedc.gap_label || '') + (fedc.us2 !== null && fedc.us2 !== undefined ? ' · 2년 ' + fmt(fedc.us2, 2) + '%' : '') });
      }
    }
    if (temp && temp.level) {
      k += decKpi({ l: '실질유동성 온도', v: temp.level, t: temp.tone === 'buy' ? 'lv0' : (temp.tone === 'sell' ? 'lv2' : 'lv1'),
        s: (decNum(temp.score) === null ? '달러·금리·유가·VIX 6개 지표' : '온도 ' + signed(temp.score, 1) + '점') });
    }
    var read = (c.mr.summary ? '<div class="dec-read">' + c.mr.summary +
      ((c.mr.advice || []).length ? '<span class="dec-watch">' + c.mr.advice.join(' ') + '</span>' : '') + '</div>' : '');

    var rules = decRules([
      { k: '65점↑ 주식 유리', v: '유동성이 풍부하고 금리·환율·유가가 우호적 — 위험자산 비중을 늘려도 되는 구간.', on: ms !== null && ms >= 62 },
      { k: '43~61 중립', v: '방어(배당·저PER)와 공격(수출·성장)을 반반 — 업종별 온도차를 보고 고릅니다.', on: ms !== null && ms >= 43 && ms < 62 },
      { k: '42점↓ 채권·현금 유리', v: '돈이 조여지는 구간 — 주식 비중을 줄이고 단기채·현금·배당 방어로 옮깁니다.', on: ms !== null && ms < 43 }
    ]) + '<p class="dec-note">10Y−2Y가 역전(−)이면 경기 둔화 신호로 봅니다. 금리가 오르면(수익률 ↑) 주식 밸류에이션에는 부담, ' +
      '내려가면 완화 재료입니다. 국내 유동성은 예탁금·신용잔고 추이로 봅니다. ' +
      '기준금리는 인상 자체보다 <b>2년물 − 기준금리 상단(선반영)</b>을 봅니다 — +0.50%p 넘으면 시장이 추가 인상을 이미 값에 넣은 것, ' +
      '−0.50%p 아래면 인하를 넣은 것입니다.</p>';

    var msRule = ms === null ? '판단 보류' : (ms >= 62 ? '주식 비중 확대 가능' : (ms >= 43 ? '방어·공격 반반' : '채권·현금으로 이동'));
    var body = '<div class="dec-kpis">' + k + '</div>' + read +
      decFold('판단 기준 — ' + msRule + ' (주식 유리 vs 채권·현금 유리)', rules);
    return decStep(2, '큰 물줄기', '유동성·채권 — 매크로 국면·국채 금리·장단기차·예탁금',
      { text: (c.mr.regime_label || '—'), tone: (ms !== null && ms >= 62) ? 'b-lv0' : ((ms !== null && ms <= 41) ? 'b-lv2' : 'b-lv1') },
      body, { view: 'liquidity', label: '💧 유동성·채권에서 원자료 보기' });
  }

  /* 3단계 — 큰손의 속내(수급·옵션·체력) */
  function decStep3(c) {
    var spot = (c.sp.spot || {}).KOSPI || {};
    var prog = (c.sp.program || {}).KOSPI || {};
    var futRoot = c.sp.futures || {};
    var fut = futRoot.flow || {};
    var opt = ((c.tr.supply || {}).options) || (c.sp.options || {}).read || {};
    var trsup = c.tr.supply || {};
    var combo = trsup.combo || {};
    var br = c.tr.breadth || {};
    var k = '';
    k += decKpi({ l: '외국인 코스피 현물', v: decNum(spot.foreign) === null ? '—' : signed(spot.foreign, 0) + '억원',
      t: spot.foreign > 0 ? 'up' : (spot.foreign < 0 ? 'down' : ''), s: '기관 ' + signed(spot.institution, 0) + '억 · 개인 ' + signed(spot.personal, 0) + '억' });
    k += decKpi({ l: '프로그램 비차익', v: decNum(prog.non_arbitrage) === null ? '—' : signed(prog.non_arbitrage, 0) + '억원',
      t: prog.non_arbitrage > 0 ? 'up' : (prog.non_arbitrage < 0 ? 'down' : ''),
      s: '차익 ' + signed(prog.arbitrage, 0) + '억은 기계적 단타 — 빼고 봅니다' });
    k += decKpi({ l: '코스피200 선물', v: decNum(fut.foreign) === null ? '—' : signed(fut.foreign, 0) + '계약',
      t: fut.foreign > 0 ? 'up' : (fut.foreign < 0 ? 'down' : ''),
      s: pct(futRoot.change_pct, 2) + ' · 베이시스 ' + signed(futRoot.basis, 1) });
    if (opt && (decNum(opt.call_eok) !== null || decNum(opt.put_eok) !== null)) {
      k += decKpi({ l: '외국인 콜·풋 옵션', v: '콜 ' + signed(opt.call_eok, 0) + ' / 풋 ' + signed(opt.put_eok, 0) + '억',
        t: opt.tag === 'down' ? 'lv2' : (opt.tag === 'up' ? 'lv0' : 'lv1'), s: (opt.combo || '—') + ' → ' + (opt.label || '—') });
    }
    if (decNum(br.adr) !== null) {
      k += decKpi({ l: 'ADR(상승÷하락)', v: fmt(br.adr, 2), t: br.adr >= 1 ? 'lv0' : 'lv2',
        s: '상승 ' + fmt(br.up, 0) + ' · 하락 ' + fmt(br.down, 0) + ' · 보합 ' + fmt(br.flat, 0) });
    }
    if (combo.current_title) {
      k += decKpi({ l: '현물+선물 조합', v: combo.current_title, t: combo.current_lv === 2 ? 'lv2' : (combo.current_lv === 0 ? 'lv0' : 'lv1'),
        s: '판별법은 아래 네 칸' });
    }
    var read = '<div class="dec-read">' +
      (trsup.insight ? trsup.insight : ((c.sp.options || {}).read || {}).detail || '') +
      (opt && opt.detail && trsup.insight ? '<span class="dec-watch">' + opt.detail + '</span>' : '') +
      ((trsup.program_split || {}).line ? '<span class="dec-watch">' + trsup.program_split.line + '</span>' : '') + '</div>';

    var combos = combo.options || [];
    var comboHtml = combos.length ? '<div class="dec-combos">' + combos.map(function (o) {
      var on = o.key === combo.current;
      return '<div class="dec-combo' + (on ? ' on lv' + o.lv : '') + '">' +
        '<span class="dc-ico" aria-hidden="true">' + (o.icon || '') + '</span>' +
        '<div class="dc-t"><b>' + (o.title || '—') + '</b>' +
        '<span>' + (o.spot_label || '현물 —') + ' · ' + (o.fut_label || '선물 —') + '</span></div>' +
        (on ? '<em class="dc-now">지금</em>' : '') + '</div>';
    }).join('') + '</div>' : '';

    var rules = comboHtml +
      (combo.current_desc ? '<p class="dec-combo-desc">' + combo.current_desc + '</p>' : '') +
      '<p class="dec-note">진짜 상승은 현물 매수 + 선물 매수(몸으로도, 베팅으로도)일 때입니다. 현물만 팔고 선물을 사면 ‘비중 축소 + 반등 보험’, ' +
      '현물·선물을 둘 다 팔면 전량 이탈로 봅니다. 프로그램 중 차익은 선물·현물 가격 차를 노린 기계적 단타라 방향성에서 뺍니다.</p>';

    var body = '<div class="dec-kpis">' + k + '</div>' + read +
      decFold('판단 기준 — 진짜 상승 vs 헤지성 반등 판별법', rules);
    return decStep(3, '큰손의 속내', '외국인 수급·옵션·체력 — 현물·비차익·선물·콜풋·ADR',
      { text: (combo.current_title || '수급'), tone: combo.current_lv === 2 ? 'b-lv2' : (combo.current_lv === 0 ? 'b-lv0' : 'b-lv1') },
      body, { view: 'supply', label: '📊 수급·프로그램에서 원자료 보기' });
  }

  /* 4단계 후보 — 우선순위(차트·목표가·수급·실적·전략·C7) 상위 3 + VCP 돌파·임박 3 + C7 주도주 3 */
  function decPicks() {
    var d = STATE.data || {};
    var stocks = d.stocks || [];
    if (STATE.decPickCache && STATE.decPickCache.src === stocks) return STATE.decPickCache.out;
    // 🔥 C7 축이 포함된 우선순위(priorityOf)로 정렬한다 — 매도 신호는 후보에서 뺀다.
    var top = stocks.filter(function (s) {
      if (!s || !s.code || s.market !== 'KR') return false;
      if (isEtfAsset(s)) return false;
      return screenKind(s) !== 'sell';
    }).map(function (s) { return { s: s, v: priorityOf(s).value || 0 }; })
      .sort(function (a, b) { return b.v - a.v; })
      .slice(0, 3).map(function (x) { return x.s; });
    var lead = stocks.filter(function (s) {
      if (!s || !s.code || isEtfAsset(s)) return false;
      var c = c7Of(s);
      return !!(c && c.lead);
    }).sort(function (a, b) {
      return ((c7Of(b) || {}).rs_60d || 0) - ((c7Of(a) || {}).rs_60d || 0);
    }).slice(0, 3);
    var vlist = [];
    try { vlist = vcpList() || []; } catch (e) { vlist = []; }
    var vcp = vlist.filter(function (v) { return v && (v.status === 'bo' || v.status === 'near'); })
      .sort(function (a, b) {
        var r = (a.status === 'bo' ? 0 : 1) - (b.status === 'bo' ? 0 : 1);
        if (r) return r;
        return a.status === 'bo' ? (a.dist - b.dist) : (b.dist - a.dist);
      }).slice(0, 3);
    var out = { top: top, vcp: vcp, lead: lead };
    STATE.decPickCache = { src: stocks, out: out };
    return out;
  }

  function decMaOnly(s) {
    var p = (s || {}).ma_position_pct || {};
    var bits = [];
    ['ma20', 'ma60', 'ma200'].forEach(function (k) {
      var v = decNum(p[k]);
      if (v === null) return;
      bits.push('<span class="' + cls(v) + '">' + k.replace('ma', '') + '일선 ' + (v > 0 ? '+' : '') + fmt(v, 1) + '%</span>');
    });
    return bits.join(' · ');
  }

  function decMaLine(s) {
    var bits = [];
    var ma = decMaOnly(s);
    if (ma) bits.push(ma);
    var vr = decNum((s || {}).volume_ratio);
    if (vr !== null) bits.push('거래량 ×' + fmt(vr, 1));
    var per = decNum((s || {}).per);
    if (per !== null && per > 0) bits.push('PER ' + fmt(per, 1) + '배');
    var roe = decNum((s || {}).roe);
    if (roe !== null) bits.push('ROE ' + fmt(roe, 1) + '%');
    var c7 = c7Of(s);
    if (c7 && c7.rs_60d !== null && c7.rs_60d !== undefined) {
      bits.push('상대강도 ' + signed(c7.rs_60d, 1) + '%p(' + (c7.bench_name || '지수') + ')');
    }
    return bits.join(' · ');
  }

  /* 🧭 투자판단 1·4단계에 꿏는 C7 줄 — 지수 200일선 상태와 상대강도 우위 종목 수를 한 줄로. */
  function decC7Line(compact) {
    var d = STATE.data || {};
    var ss = d.strategy_summary || {};
    var c7 = ss.c7 || {};
    var idx = d.indices || [];
    var find = function (k) {
      for (var i = 0; i < idx.length; i++) if (idx[i].key === k) return idx[i];
      return null;
    };
    var one = function (k, label) {
      var ix = find(k);
      if (!ix) return '';
      var gap = (ix.ma200_gap_pct !== undefined) ? ix.ma200_gap_pct
        : (((ix.ma || {}).ma200 && ix.close) ? (ix.close / ix.ma.ma200 - 1) * 100 : null);
      if (gap === null || gap === undefined) return '';
      var above = (ix.above_ma200 !== undefined) ? !!ix.above_ma200 : gap > 0;
      return '<span class="dc7-ix ' + (above ? 'up' : 'down') + '">' + label + ' ' +
        '<b>' + (above ? '200일선 위' : '200일선 아래') + ' ' + pct(gap, 1) + '</b></span>';
    };
    var leaders = (c7.leaders === undefined) ? null : c7.leaders;
    var strong = (c7.rs_strong === undefined) ? null : c7.rs_strong;
    if (!one('KOSPI', '코스피') && leaders === null) return '';
    return '<div class="dc7">' +
      '<span class="dc7-mark">🔥 C7</span>' +
      one('KOSPI', '코스피') + one('KOSDAQ', '코스닥') + one('SP500', 'S&P500') +
      (leaders === null ? '' : '<span class="dc7-lead' + (leaders > 0 ? ' on' : '') + '">주도주 <b>' +
        fmt(leaders, 0) + '</b>종목</span>') +
      (strong === null ? '' : '<span class="dc7-strong">상대강도>지수 <b>' + fmt(strong, 0) + '</b></span>') +
      (compact ? '' : '<span class="dc7-note">' + (leaders ? '지수 200일선 위 + 60일 상대강도 우위만 주도주'
        : '지수가 200일선 아래 — C7 규칙상 신규 매수는 비중을 줄입니다') + '</span>') +
      '</div>';
  }

  function decPickRow(o) {
    var lines = decMaLine(o.s);
    return '<button type="button" class="dec-pick" data-dec-report="' + escHtml(o.code) + '">' +
      '<span class="dp-main">' +
        '<b class="dp-name">' + escHtml(o.name) + '</b>' +
        '<span class="dp-code">' + escHtml(o.code) + '</span>' +
        (o.tag ? '<span class="dp-tag">' + o.tag + '</span>' : '') +
      '</span>' +
      '<span class="dp-num">' +
        '<b>' + (decNum(o.price) === null ? '—' : fmtPrice(o.price, o.currency)) + '</b>' +
        '<em class="' + cls(o.chg) + '">' + pct(o.chg, 2) + '</em>' +
      '</span>' +
      '<span class="dp-sub">' + ((o.sub || '') || (lines || '—')) + '</span>' +
      '<span class="dp-go" aria-hidden="true">📋</span>' +
      '</button>';
  }

  function decStep4(c) {
    var picks = decPicks();
    var top = picks.top || [], vcp = picks.vcp || [], lead = picks.lead || [];
    var rows = '';
    if (lead.length) {
      rows += '<div class="dec-pick-group"><h4>🔥 C7 주도주 — 지수 200일선 위 + 60일 상대강도 우위</h4>' + lead.map(function (s) {
        var cx = c7Of(s) || {};
        return decPickRow({ s: s, code: s.code, name: s.name, price: s.close, chg: s.change_pct,
          currency: s.market === 'US' ? 'USD' : 'KRW',
          tag: '🔥주도 · ' + (cx.bench_name || '지수') + ' 대비 ' + signed(cx.rs_60d, 1) + '%p',
          sub: decMaLine(s) });
      }).join('') + '</div>';
    }
    if (top.length) {
      rows += '<div class="dec-pick-group"><h4>오늘의 추천 종목 — 투자 우선순위 상위</h4>' + top.map(function (s) {
        var pr = s.priority || {};
        var ps = s.period_scores || {};
        var why = ps.why && ps.best ? ps.why[ps.best] : '';
        return decPickRow({ s: s, code: s.code, name: s.name, price: s.close, chg: s.change_pct,
          currency: s.market === 'US' ? 'USD' : 'KRW',
          tag: (ps.best ? ({ d: '단타', m: '중기', l: '장기' }[ps.best] || '') : '') + (pr.value !== undefined ? ' ' + fmt(pr.value, 1) + '점' : ''),
          sub: [why, decMaLine(s)].filter(Boolean).join(' · ') || '투자 우선순위 ' + fmt(pr.value, 1) + '점' });
      }).join('') + '</div>';
    }
    if (vcp.length) {
      rows += '<div class="dec-pick-group"><h4>🚀 VCP 돌파·임박 — 변동성 수축 뒤 전고점 사정권</h4>' + vcp.map(function (v) {
        return decPickRow({ s: v.s, code: v.code, name: v.name, price: v.close, chg: (v.s || {}).change_pct,
          currency: (v.s || {}).market === 'US' ? 'USD' : 'KRW',
          tag: (v.status === 'bo' ? '돌파' : '임박') + ' · 전고점 ' + (v.dist > 0 ? '+' : '') + fmt(v.dist, 1) + '%',
          sub: ['거래량 ×' + (decNum(v.vmult) === null ? '—' : fmt(v.vmult, 1)),
                '손절 ' + fmtPrice(v.stop, 'KRW'), decMaOnly(v.s)].filter(Boolean).join(' · ') });
      }).join('') + '</div>';
    }
    if (!rows) {
      rows = '<p class="dec-empty">오늘 조건에 맞는 종목이 없습니다 — 우선순위 상위·VCP 돌파 모두 비어 있습니다. ' +
        '종목 발굴 탭에서 조건을 직접 넓혀 보세요.</p>';
    }
    var guide = '<ul class="dec-guide">' +
      '<li><b>0</b><span>C7 시장 국면 — 지수가 200일선 아래면 신규 매수는 절반으로 줄이고, 60일 상대강도(종목 − 지수)가 마이너스인 종목은 이번 후보에서 빼는 게 맞습니다.</span></li>' +
      '<li><b>1</b><span>이동평균선 — 20·60·200일선 위에 있는지, 이격이 +10%를 넘으면 추격이 아니라 눌림을 기다립니다.</span></li>' +
      '<li><b>2</b><span>거래량 — 돌파일 거래량이 20일 평균의 1.3배 이상인지. 거래량 없는 돌파는 되돌림이 잦습니다.</span></li>' +
      '<li><b>3</b><span>펀더멘털 — PER·PBR·ROE와 목표주가 여력을 함께 보고, 리포트의 손절선을 그대로 옮겨 적습니다.</span></li>' +
      '</ul>';
    var body = rows + decC7Line(true) + decFold('체크 포인트 — 이동평균·거래량·펀더멘털·C7', guide +
      '<p class="dec-note">종목을 누르면 📋 종합 투자 리포트가 열립니다(5초 요약·가격 레인지·2×2 진단). ' +
      '추천은 기술적 점수 순서일 뿐 매수 지시가 아닙니다.</p>');
    return decStep(4, '종목 자리 검증', '종목발굴·종합 리포트 — C7 주도주·우선순위 상위·VCP 돌파',
      { text: '후보 ' + (top.length + vcp.length + lead.length) + '종목', tone: 'b-key' },
      body, { view: 'report', label: '📋 종합 투자 리포트 열기' });
  }

  /* 5단계 — 실행 원칙 & 체크리스트 */
  function decChecksLoad() {
    var today = todayKstStr();
    var st = null;
    try { st = JSON.parse(localStorage.getItem(DEC_LS) || 'null'); } catch (e) { st = null; }
    if (!st || typeof st !== 'object' || st.date !== today) st = { date: today, done: {} };
    if (!st.done || typeof st.done !== 'object') st.done = {};
    return st;
  }
  function decChecksSave(st) {
    try { localStorage.setItem(DEC_LS, JSON.stringify(st)); } catch (e) {}
  }
  function decChecksPaint(box, st) {
    var n = 0;
    DEC_CHECKS.forEach(function (c) { if (st && st.done && st.done[c.id]) n++; });
    var cnt = $('#decCheckCount', box);
    if (cnt) cnt.textContent = n + '/' + DEC_CHECKS.length;
    var bar = $('#decCheckBar', box);
    if (bar && bar.style) bar.style.width = Math.round((n / DEC_CHECKS.length) * 100) + '%';
  }

  function decStep5(c) {
    var st = decChecksLoad();
    var list = '<ul class="dec-checks">' + DEC_CHECKS.map(function (it) {
      var on = !!(st.done && st.done[it.id]);
      return '<li class="' + (on ? 'on' : '') + '"><label>' +
        '<input type="checkbox" data-dec-check="' + it.id + '"' + (on ? ' checked' : '') + ' />' +
        '<span class="dck-t"><b>' + it.t + '</b><span>' + it.d + '</span></span></label></li>';
    }).join('') + '</ul>';
    var prog = '<div class="dec-check-head">' +
      '<span>오늘 체크 <b id="decCheckCount">0/' + DEC_CHECKS.length + '</b></span>' +
      '<button type="button" class="dec-mini" id="decCheckReset">오늘 체크 초기화</button></div>' +
      '<div class="dec-check-track" aria-hidden="true"><i id="decCheckBar" style="width:0%"></i></div>';

    var holds = (STATE.portfolio || []).filter(function (h) { return h && h.code; });
    var pf = '';
    if (holds.length) {
      pf = '<div class="dec-pf"><h4>💼 내 보유종목 점검 (' + holds.length + ')</h4>' + holds.map(function (h) {
        return '<button type="button" class="dec-pick dec-pf-row" data-dec-report="' + escHtml(h.code) + '">' +
          '<span class="dp-main"><b class="dp-name">' + escHtml(h.name || h.code) + '</b>' +
          '<span class="dp-code">' + escHtml(h.code) + '</span></span>' +
          '<span class="dp-num"><b>' + (decNum(h.avg) === null ? '평단 —' : '평단 ' + fmtPrice(h.avg, 'KRW')) + '</b></span>' +
          '<span class="dp-go" aria-hidden="true">📋</span></button>';
      }).join('') + '</div>';
    } else {
      pf = '<p class="dec-empty">💼 보유종목에 종목을 등록하면 여기서 바로 📋 리포트로 점검할 수 있습니다. ' +
        '<button type="button" class="dec-mini" data-dec-go="portfolio">보유종목 열기</button></p>';
    }

    var body = '<div class="dec-check-wrap">' + prog + list + pf + '</div>' +
      '<p class="dec-note">체크는 이 브라우저(localStorage)에만 저장되고 날짜가 바뀌면 자동으로 새로 시작합니다. ' +
      '어떤 체크도 매수·매도를 대신 결정하지 않습니다.</p>';
    return decStep(5, '실행 원칙 &amp; 나의 체크리스트', '사기 전에 확인하는 다섯 가지',
      { text: '실행', tone: 'b-key' }, body, null);
  }

  function bindDecision(box) {
    $$('[data-dec-go]', box).forEach(function (b) {
      b.addEventListener('click', function () { switchTab(b.getAttribute('data-dec-go')); });
    });
    $$('[data-dec-report]', box).forEach(function (b) {
      b.addEventListener('click', function () { openReportFor(b.getAttribute('data-dec-report')); });
    });
    $$('[data-dec-check]', box).forEach(function (cb) {
      cb.addEventListener('change', function () {
        var st = decChecksLoad();
        var id = cb.getAttribute('data-dec-check');
        if (cb.checked) st.done[id] = true; else delete st.done[id];
        decChecksSave(st);
        var li = cb.parentNode && cb.parentNode.parentNode;
        if (li && li.classList) li.classList.toggle('on', !!cb.checked);
        decChecksPaint(box, st);
      });
    });
    var rs = $('#decCheckReset', box);
    if (rs) rs.addEventListener('click', function () {
      var st = { date: todayKstStr(), done: {} };
      decChecksSave(st);
      $$('[data-dec-check]', box).forEach(function (cb) {
        cb.checked = false;
        var li = cb.parentNode && cb.parentNode.parentNode;
        if (li && li.classList) li.classList.remove('on');
      });
      decChecksPaint(box, st);
      showToast('오늘 체크리스트를 초기화했습니다');
    });
    decChecksPaint(box, decChecksLoad());
  }

  function renderDecision() {
    var box = $('#decisionBody');
    if (!box) return;
    if (!STATE.data) {
      box.innerHTML = '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
      return;
    }
    var c = decCtx();
    box.innerHTML = decHeroHtml(c) + '<div class="dec-steps">' +
      decStep1(c) + decStep2(c) + decStep3(c) + decStep4(c) + decStep5(c) + '</div>';
    bindDecision(box);
  }

  /* ---------------------------------------------------------------- 🚀 VCP 돌파
     VCP(변동성 축소 패턴) — 파동이 점점 좁아지다 전고점을 거래량과 함께 뚫는 모양을
     종목별 일봉(최대 250봉)에서 직접 계산한다. 수집 데이터에 새 필드를 요구하지 않는다.

       전고점 = 최근 120봉 중 '직전 5봉'을 뺀 구간의 최고가(고가 기준)
       돌파   = 최근 3봉 안에서 종가가 전고점을 처음 넘고, 그날 거래량 ≥ 직전 20봉 평균 × 1.3
       임박   = 현재가가 전고점 대비 -5%~0% + 최근 90봉 3구간의 '구간 최대 조정 폭'이
                -a → -b → -c 로 줄어드는 종목
       손절   = 마지막 작은 저점(최근 10봉 최저가). 돌파형은 전고점 -3%와 겹쳐 더 가까운 쪽.

     판정은 모두 확정 종가 기준이고, 조건에 맞는 종목이 없으면 임의로 채우지 않고
     가장 가까운 수축 종목을 '조건 미충족'으로 따로 보여 준다. */
  var VCP_MIN_BARS = 130;      // 120봉 전고점 + 최근 5봉 제외 + 구간 계산 여유
  var VCP_WIN = 90;            // 미니 차트·파동 계산에 쓰는 최근 봉수(30봉 × 3구간)
  var VCP_SEG = 30;
  var VCP_VOL_MIN = 1.3;       // 돌파 거래량 배수 하한
  var VCP_VOL_STRONG = 1.5;    // '강한 거래량' 강조 기준
  var VCP_NEAR = 5;            // 임박 — 전고점 대비 -5% 이내

  function vcpMean(a, from, to) {
    var t = 0, c = 0, i;
    for (i = from; i < to; i++) { t += a[i] || 0; c++; }
    return c ? t / c : null;
  }

  function vcpAnalyze(s) {
    var c = s && s.candles;
    if (!c) return null;
    var cl = c.close || [], hi = c.high || [], lo = c.low || [], vo = c.volume || [], tm = c.time || [];
    var n = Math.min(cl.length, hi.length, lo.length, vo.length, tm.length);
    if (n < VCP_MIN_BARS) return null;
    var i;
    // 1) 전고점 — 최근 120봉 중 직전 5봉을 뺀 구간의 최고가
    var ws = n - 120, we = n - 5, piv = -Infinity, pi = ws;
    for (i = ws; i < we; i++) { if (hi[i] > piv) { piv = hi[i]; pi = i; } }
    var close = cl[n - 1];
    if (!(piv > 0) || !(close > 0)) return null;
    var dist = (close / piv - 1) * 100;
    // 2) 돌파 — 최근 3봉 안에서 종가가 전고점을 처음 넘은 날
    var bo = -1;
    for (i = n - 3; i < n; i++) {
      if (cl[i] > piv && cl[i - 1] <= piv) { bo = i; break; }
    }
    var vmult = null;
    if (bo >= 0) {
      var vb = vcpMean(vo, Math.max(0, bo - 20), bo);   // 그날을 뺀 직전 20봉 평균
      if (vb > 0) vmult = vo[bo] / vb;
    }
    // 3) 파동 축소 — 최근 90봉 3구간의 '구간 최대 조정 폭'(고점 대비 저점, %)
    var dds = [];
    for (var k = 0; k < 3; k++) {
      var a = n - VCP_WIN + k * VCP_SEG, z = a + VCP_SEG;
      var peak = hi[a], mdd = 0;
      for (i = a; i < z; i++) {
        if (hi[i] > peak) peak = hi[i];
        var dd = peak > 0 ? (peak - lo[i]) / peak * 100 : 0;
        if (dd > mdd) mdd = dd;
      }
      dds.push(Math.round(mdd * 10) / 10);
    }
    var shrink = dds[0] > dds[1] && dds[1] > dds[2];
    var tight = shrink && dds[2] <= dds[0] * 0.75;
    // 4) 거래량 마름 — 최근 5봉 평균 ÷ 최근 50봉 평균(수축 구간의 특징)
    var v5 = vcpMean(vo, n - 5, n), v50 = vcpMean(vo, n - 50, n);
    var vdry = (v5 && v50) ? v5 / v50 : null;
    // 5) 이동평균 배열 — 종가 > 50일선 > 150일선 또는 20일선 > 60일선
    var ma50 = vcpMean(cl, n - 50, n), ma150 = n >= 150 ? vcpMean(cl, n - 150, n) : null;
    var ma = s.ma || {};
    var align50 = !!(ma50 && ma150 && close > ma50 && ma50 > ma150);
    var align = align50 || !!(ma.ma20 && ma.ma60 && ma.ma20 > ma.ma60 && close > ma.ma60);
    // 6) 손절 기준 — 마지막 작은 저점(최근 10봉 최저가). 돌파형은 전고점 -3%와 겹쳐 더 가까운 쪽
    var low10 = Infinity;
    for (i = n - 10; i < n; i++) if (lo[i] < low10) low10 = lo[i];
    var stop = bo >= 0 ? Math.max(low10, piv * 0.97) : low10;
    if (!(stop > 0) || stop >= close) stop = close * 0.95;
    var status = 'none';
    if (bo >= 0 && vmult !== null && vmult >= VCP_VOL_MIN && dist <= 10) status = 'bo';
    else if (dist >= -VCP_NEAR && dist <= 0 && shrink) status = 'near';
    return {
      s: s, code: String(s.code), name: s.name || String(s.code),
      market: s.market || 'KR', sector: s.sector || '', etf: isEtfAsset(s),
      n: n, hi: hi, lo: lo, cl: cl, vo: vo,
      piv: piv, pivIdx: pi, dist: dist, close: close,
      bo: bo, boAgo: bo >= 0 ? n - 1 - bo : null, boDate: bo >= 0 ? kstDate(tm[bo]) : '',
      vmult: vmult, dds: dds, shrink: shrink, tight: tight, vdry: vdry,
      align: align, alignKind: align50 ? '50·150 정배열' : (align ? '20·60 정배열' : '혼조'),
      stop: stop, stopGap: (stop / close - 1) * 100,
      status: status, lastDate: kstDate(tm[n - 1])
    };
  }

  function vcpList() {
    var d = STATE.data;
    if (!d || !d.stocks) return [];
    if (STATE.vcpCache && STATE.vcpCache.src === d.stocks) return STATE.vcpCache.list;
    var list = [];
    d.stocks.forEach(function (s) {
      var v = vcpAnalyze(s);
      if (v) list.push(v);
    });
    STATE.vcpCache = { src: d.stocks, list: list };
    return list;
  }

  function vcpAssetCount(list, id) {
    var f = assetFilter(id);
    return list.filter(function (v) { return f.test(v.s); }).length;
  }

  /* 미니 차트 — 최근 90봉 고저 밴드 + 종가선, 전고점(초록 점선)·손절선(빨간 점선),
     돌파 지점 점, 아래쪽 거래량 막대를 한 장에 담는다. 좌표는 모두 viewBox 안에서 계산한다. */
  function vcpSvg(v) {
    var W = VCP_WIN, off = v.n - W;
    var Wd = 320, Ht = 118, padL = 4, padR = 10, pTop = 4, pBot = 80, vTop = 88, vBot = 115;
    var mx = -Infinity, mn = Infinity, i, val;
    for (i = 0; i < W; i++) {
      val = v.hi[off + i]; if (val > mx) mx = val;
      val = v.lo[off + i]; if (val < mn) mn = val;
    }
    if (v.piv > mx) mx = v.piv;
    if (v.stop < mn) mn = v.stop;
    var span = mx - mn;
    if (!(span > 0)) span = 1;
    mx += span * 0.05; mn -= span * 0.05;
    var X = function (k) { return padL + (k * (Wd - padL - padR)) / (W - 1); };
    var Y = function (p) { return pBot - ((p - mn) / (mx - mn)) * (pBot - pTop); };
    var up = [], dn = [], line = [];
    for (i = 0; i < W; i++) {
      up.push(X(i).toFixed(1) + ',' + Y(v.hi[off + i]).toFixed(1));
      line.push(X(i).toFixed(1) + ',' + Y(v.cl[off + i]).toFixed(1));
    }
    for (i = W - 1; i >= 0; i--) dn.push(X(i).toFixed(1) + ',' + Y(v.lo[off + i]).toFixed(1));
    var vmax = 0;
    for (i = 0; i < W; i++) if ((v.vo[off + i] || 0) > vmax) vmax = v.vo[off + i];
    if (!(vmax > 0)) vmax = 1;
    var bw = Math.max(1.1, ((Wd - padL - padR) / W) * 0.6);
    var bars = '';
    for (i = 0; i < W; i++) {
      var bh = Math.max(0.7, ((v.vo[off + i] || 0) / vmax) * (vBot - vTop));
      var isB = v.bo >= 0 && (off + i) === v.bo;
      bars += '<rect x="' + (X(i) - bw / 2).toFixed(1) + '" y="' + (vBot - bh).toFixed(1) +
        '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '"' + (isB ? ' class="bo"' : '') + ' />';
    }
    var pivY = Y(v.piv), stopY = Y(v.stop);
    // 마지막 수축 구간(최근 30봉)을 은은한 띠로 칠해 '지금 다지는 자리'를 표시한다
    var zoneX = X(2 * VCP_SEG).toFixed(1);
    var zone = '<rect class="vcp-zone" x="' + zoneX + '" y="' + pTop + '" width="' +
      (Wd - padR - Number(zoneX)).toFixed(1) + '" height="' + (pBot - pTop) + '" />';
    // 파동 3구간 경계 — 카드의 '-a% → -b% → -c%' 칩과 차트를 같은 세 칸으로 읽게 한다
    var segs = '';
    for (i = 1; i < 3; i++) {
      var sx = X(i * VCP_SEG).toFixed(1);
      segs += '<line class="vcp-seg" x1="' + sx + '" y1="' + pTop + '" x2="' + sx + '" y2="' + pBot + '" />';
    }
    var mark;
    if (v.bo >= 0) {
      var bx = X(v.bo - off).toFixed(1), by = Y(v.cl[v.bo]).toFixed(1);
      mark = '<line class="vcp-bo-v" x1="' + bx + '" y1="' + pTop + '" x2="' + bx + '" y2="' + pBot + '" />' +
        '<circle class="vcp-halo" cx="' + bx + '" cy="' + by + '" r="6.5" />' +
        '<circle class="vcp-dot" cx="' + bx + '" cy="' + by + '" r="3.1" />';
    } else {
      mark = '<circle class="vcp-dot now" cx="' + X(W - 1).toFixed(1) + '" cy="' +
        Y(v.close).toFixed(1) + '" r="2.8" />';
    }
    return '<svg class="vcp-svg" viewBox="0 0 ' + Wd + ' ' + Ht + '" role="img" aria-label="' +
      escHtml('최근 90봉 주가와 거래량, 전고점·손절선 표시') + '">' +
      '<polygon class="vcp-band" points="' + up.concat(dn).join(' ') + '" />' +
      zone +
      segs +
      '<line class="vcp-piv" x1="' + padL + '" y1="' + pivY.toFixed(1) + '" x2="' + (Wd - padR) + '" y2="' + pivY.toFixed(1) + '" />' +
      '<line class="vcp-stop" x1="' + padL + '" y1="' + stopY.toFixed(1) + '" x2="' + (Wd - padR) + '" y2="' + stopY.toFixed(1) + '" />' +
      '<polyline class="vcp-line" points="' + line.join(' ') + '" />' +
      '<g class="vcp-vol">' + bars + '</g>' +
      mark +
      '</svg>';
  }

  function vcpLegendHtml(v) {
    var cur = v.market === 'US' ? 'USD' : 'KRW';
    var isBo = v.status === 'bo';
    return '<div class="vcp-legend">' +
      '<span class="lg piv"><i></i>전고점 ' + fmtPrice(v.piv, cur) + '</span>' +
      '<span class="lg stop"><i></i>손절 ' + fmtPrice(v.stop, cur) + '</span>' +
      '<span class="lg ' + (isBo ? 'bo' : 'now') + '"><i></i>' + (isBo ? '돌파 지점' : '현재가') + '</span>' +
      '</div>';
  }

  function vcpFlowHtml(v) {
    var chips = v.dds.map(function (x, i) {
      var end = i === v.dds.length - 1;
      return '<span class="vf-chip' + (end && v.shrink ? ' end' : '') + '">-' + fmt(x, 1) + '%</span>' +
        (end ? '' : '<span class="vf-arrow" aria-hidden="true">→</span>');
    }).join('');
    return '<div class="vcp-flow"><span class="vf-k">파동</span>' + chips +
      '<span class="vf-tag ' + (v.shrink ? 'ok' : 'no') + '">' +
      (v.shrink ? '수축 ' + (v.tight ? '완료' : '진행') : '수축 미확인') + '</span>' +
      '</div>';
  }

  function vcpCardHtml(v) {
    var cur = v.market === 'US' ? 'USD' : 'KRW';
    var isBo = v.status === 'bo';
    var strong = isBo && v.vmult !== null && v.vmult >= VCP_VOL_STRONG;
    var volTxt = isBo ? (v.vmult === null ? '—' : fmt(v.vmult, 2) + '×')
      : (v.vdry === null ? '—' : fmt(v.vdry, 2) + '×');
    var volEm = isBo ? (strong ? '강한 거래량 · 20봉 평균' : '직전 20봉 평균 대비') : '5일 평균 · 50일 대비';
    return '<article class="vcp-card ' + v.status + (strong ? ' strong' : '') + '" data-target="stock:' +
      escHtml(v.code) + '" role="button" tabindex="0" aria-label="' + escHtml(v.name) + ' — 차트 분석 열기">' +
      '<div class="vcp-top">' +
        '<div class="vcp-id"><b>' + escHtml(v.name) + '</b> ' + ptHoldBadge(v.code, true) +
          '<small>' + escHtml(v.code) + ' · ' +
          (v.etf ? 'ETF' : (v.market === 'US' ? '미국' : '한국')) +
          (v.sector ? ' · ' + escHtml(v.sector) : '') + '</small></div>' +
        '<span class="vcp-state ' + (isBo ? 'bo' : 'near') + (strong ? ' strong' : '') + '">' +
          (isBo ? '🚀 돌파 확정' : '⚡ 돌파 임박') + '</span>' +
      '</div>' +
      '<div class="vcp-chart">' + vcpSvg(v) + '</div>' +
      vcpLegendHtml(v) +
      vcpFlowHtml(v) +
      '<div class="vcp-stats">' +
        '<div class="vcp-v piv"><span>' + (isBo ? '전고점 대비' : '전고점까지') + '</span>' +
          '<b class="' + (isBo ? 'hl-bull' : 'hl-key') + '">' + pct(v.dist, 1) + '</b>' +
          '<em>' + (isBo ? (v.boAgo === 0 ? '오늘 종가 돌파' : v.boAgo + '일 전 돌파') : '전고점 바로 아래') + '</em></div>' +
        '<div class="vcp-v vol"><span>' + (isBo ? '돌파 거래량' : '최근 거래량') + '</span>' +
          '<b class="' + (strong ? 'hl-bull' : (isBo ? 'hl-key' : '')) + '">' + volTxt + '</b>' +
          '<em>' + volEm + '</em></div>' +
        '<div class="vcp-v stop"><span>손절 기준가</span><b>' + fmtPrice(v.stop, cur) + '</b>' +
          '<em>현재가 대비 ' + pct(v.stopGap, 1) + '</em></div>' +
        '<div class="vcp-v align"><span>이동평균</span><b class="' + (v.align ? 'up' : '') + '">' +
          (v.align ? '정배열' : '혼조') + '</b><em>' + v.alignKind + '</em></div>' +
      '</div>' +
      '</article>';
  }

  /* 조건 미충족이지만 가장 가까운 종목 — 카드로 올리지 않고 '참고'로만 보여 준다(추정 금지). */
  function vcpRefRows(list, asset) {
    var out = [];
    list.forEach(function (v) {
      if (!asset.test(v.s) || v.status !== 'none') return;
      if (v.bo >= 0 && v.vmult !== null && v.vmult >= VCP_VOL_MIN && v.dist > 10) {
        out.push({ v: v, why: '돌파 후 +' + fmt(v.dist, 1) + '% 확장 (진입 구간 지남)', k: Math.abs(v.dist) });
      } else if (v.bo >= 0 && v.vmult !== null && v.vmult < VCP_VOL_MIN) {
        out.push({ v: v, why: '거래량 ' + fmt(v.vmult, 2) + '× (1.3× 미만)', k: 0 });
      } else if (v.shrink && v.dist <= 0 && v.dist >= -15) {
        out.push({ v: v, why: '전고점 -5% 밖', k: Math.abs(v.dist) });
      }
    });
    out.sort(function (a, b) { return (a.k || 0) - (b.k || 0); });
    return out.slice(0, 4);
  }

  function vcpFlowText(v) {
    return '-' + fmt(v.dds[0], 1) + '% → -' + fmt(v.dds[1], 1) + '% → -' + fmt(v.dds[2], 1) + '%';
  }

  function vcpRefHtml(rows) {
    if (!rows.length) return '';
    return '<div class="vcp-ref">' +
      '<div class="vcp-ref-head"><b>참고 · 조건 미충족 근접 종목</b>' +
      '<span>조건을 낮춰 카드로 채우지 않고, 가장 가까운 ' + rows.length + '종목만 표시합니다</span></div>' +
      rows.map(function (r) {
        var v = r.v;
        return '<button type="button" class="vcp-ref-row" data-target="stock:' + escHtml(v.code) + '">' +
          '<span class="rf-name">' + escHtml(v.name) + '<small>' + escHtml(v.code) + ' · ' +
            (v.etf ? 'ETF' : (v.market === 'US' ? '미국' : '한국')) + '</small></span>' +
          '<span class="rf-dist">' + pct(v.dist, 1) + '</span>' +
          '<span class="rf-flow">' + vcpFlowText(v) + '</span>' +
          '<span class="rf-why">' + escHtml(r.why) + '</span>' +
          '</button>';
      }).join('') + '</div>';
  }

  function vcpEmptyHtml(tab, boN, nearN, uniN, refN) {
    var what = tab === 'bo' ? '최근 3거래일 안 거래량 1.3배 돌파' :
      (tab === 'near' ? '전고점 -5% 이내 파동 수축' : 'VCP 조건(돌파·임박)');
    var hint;
    if (!boN && !nearN) {
      hint = '오늘 확정 종가 기준으로 조건 충족 종목이 0건입니다. ' +
        (refN ? '기준을 임의로 낮춰 채우지 않고, 아래 참고 목록에서 가장 가까운 수축 종목만 보여 드립니다.'
              : '가까운 수축 종목도 없습니다 — 시장 필터를 ‘전 시장’으로 넓혀 보세요.');
    } else if (tab === 'bo') {
      hint = '돌파 확정 0건 — 임박 ' + nearN + '건은 ⚡ 임박에서 볼 수 있습니다.';
    } else {
      hint = '임박 0건 — 돌파 ' + boN + '건은 🚀 돌파에서 볼 수 있습니다.';
    }
    return '<div class="vcp-empty"><b>' + what + ' 0건</b><p>' + hint + '</p>' +
      '<p class="vcp-empty-n">검증 ' + uniN + '종목 · 기준일 확정 종가</p></div>';
  }

  function renderVcp() {
    var box = $('#vcpBody');
    if (!box) return;
    if (!STATE.data) {
      box.innerHTML = '<div class="skeleton">VCP 데이터를 불러오는 중 <span class="loading-dot"></span></div>';
      return;
    }
    var list = vcpList();
    if (!list.length) {
      box.innerHTML = '<div class="vcp-empty"><b>VCP를 계산할 일봉이 부족합니다</b>' +
        '<p>종목별 일봉이 ' + VCP_MIN_BARS + '봉 이상 있어야 전고점과 파동을 계산할 수 있습니다.</p></div>';
      return;
    }
    if (!STATE.vcpAsset) STATE.vcpAsset = 'ALL';
    if (['all', 'bo', 'near'].indexOf(STATE.vcpTab) < 0) STATE.vcpTab = 'all';
    var asset = assetFilter(STATE.vcpAsset);
    var inAsset = list.filter(function (v) { return asset.test(v.s); });
    var bo = inAsset.filter(function (v) { return v.status === 'bo'; });
    var near = inAsset.filter(function (v) { return v.status === 'near'; });
    bo.sort(function (a, b) {
      var d = (b.vmult || 0) - (a.vmult || 0);
      return d !== 0 ? d : a.dist - b.dist;
    });
    near.sort(function (a, b) {
      var d = b.dist - a.dist;              // 전고점에 가까운 순(-0.1% … -5%)
      return d !== 0 ? d : (a.vdry || 9) - (b.vdry || 9);
    });
    var cards = STATE.vcpTab === 'bo' ? bo : (STATE.vcpTab === 'near' ? near : bo.concat(near));
    var limit = Math.max(6, STATE.vcpShow || 12);
    var shown = cards.slice(0, limit);
    var asof = list[0].lastDate || asOfStamp((STATE.data.meta || {}));

    var hero = '<div class="vcp-hero">' +
      '<div class="vcp-kpi bo"><span>🚀 돌파 확정</span><b>' + bo.length + '</b><em>3일 내 종가 돌파 · 거래량 1.3×↑</em></div>' +
      '<div class="vcp-kpi near"><span>⚡ 돌파 임박</span><b>' + near.length + '</b><em>전고점 -5% 이내 · 파동 수축</em></div>' +
      '<div class="vcp-kpi"><span>검증 종목</span><b>' + inAsset.length + '</b><em>일봉 ' + VCP_MIN_BARS + '봉 이상</em></div>' +
      '<div class="vcp-hero-asof">' + (asset.id === 'ALL' ? '전체' : asset.emoji + ' ' + asset.label) +
        ' · 기준일 ' + asof + ' 종가</div>' +
      '</div>';

    var tabDefs = [['all', '전체', bo.length + near.length], ['bo', '🚀 돌파', bo.length], ['near', '⚡ 임박', near.length]];
    var filters = '<div class="vcp-filters" role="tablist" aria-label="VCP 상태">' +
      tabDefs.map(function (t) {
        var on = STATE.vcpTab === t[0];
        return '<button type="button" class="vcp-chip' + (t[0] === 'all' ? '' : ' ' + t[0]) + (on ? ' on' : '') +
          '" role="tab" aria-selected="' + (on ? 'true' : 'false') + '" data-vcp-tab="' + t[0] + '">' +
          t[1] + '<span class="cnt">' + t[2] + '</span></button>';
      }).join('') +
      '<span class="vcp-fsep" aria-hidden="true"></span>' +
      ASSET_FILTERS.map(function (a) {
        var on = STATE.vcpAsset === a.id;
        return '<button type="button" class="chip' + (on ? ' on' : '') + '" data-vcp-asset="' + a.id +
          '" title="' + escHtml(a.desc) + '">' + a.emoji + ' ' +
          (a.id === 'ALL' ? '전 시장' : a.label.replace(' 주식', '')) +
          '<span class="cnt">' + vcpAssetCount(list, a.id) + '</span></button>';
      }).join('') +
      '</div>';

    var refRows = vcpRefRows(list, asset);
    var grid = shown.length
      ? '<div class="vcp-grid">' + shown.map(vcpCardHtml).join('') + '</div>' +
        (cards.length > shown.length
          ? '<button type="button" class="vcp-more" data-vcp-more="1">더 보기 (' + shown.length + ' / ' + cards.length + '종목)</button>'
          : '')
      : vcpEmptyHtml(STATE.vcpTab, bo.length, near.length, inAsset.length, refRows.length);

    var ref = vcpRefHtml(refRows);
    var note = foldNote('VCP 산출 기준',
      '<p>전고점 = 최근 120봉 중 직전 5봉을 뺀 구간의 최고가. 돌파 = 최근 3봉 안에서 종가가 전고점을 처음 넘고 ' +
      '그날 거래량이 직전 20봉 평균의 1.3배 이상(1.5배 이상은 강한 거래량으로 강조). ' +
      '돌파 후 전고점 대비 +10%를 넘게 달아난 종목은 진입 구간을 지난 것으로 보고 카드에서 벌려 참고에 둡니다. ' +
      '임박 = 현재가가 전고점 대비 -5% 이상 -0% 이하이고, 최근 90봉을 30봉씩 3구간으로 나눈 구간 최대 조정 폭이 ' +
      '-a → -b → -c 로 줄어든 종목. 파동 축소 칩의 세 숫자는 그 세 구간의 고점 대비 최대 조정 폭입니다. ' +
      '손절 기준가 = 최근 10봉 최저가(마지막 작은 저점), 돌파형은 전고점 -3%와 겹쳐 더 가까운 쪽. ' +
      '모두 확정 종가·일봉 기준이라 장중 실시간과 다를 수 있고, 조건에 못 미친 종목은 카드로 올리지 않습니다. ' +
      '기술적 패턴 참고용이며 매수·매도 권유가 아닙니다.</p>');

    box.innerHTML = hero + filters + grid + ref + note;

    $$('[data-vcp-tab]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.vcpTab = b.getAttribute('data-vcp-tab');
        STATE.vcpShow = 12;
        renderVcp();
      });
    });
    $$('[data-vcp-asset]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.vcpAsset = b.getAttribute('data-vcp-asset');
        STATE.vcpShow = 12;
        renderVcp();
      });
    });
    var more = $('[data-vcp-more]', box);
    if (more) more.addEventListener('click', function () {
      STATE.vcpShow = (STATE.vcpShow || 12) + 12;
      renderVcp();
    });
    bindTargetCards(box);
  }

  /* ---------------------------------------------------------------- ⚡ 추세전환감지 */
  var TR_LV = {
    0: { cls: 'lv0', word: '안정', dot: '🟢' },
    1: { cls: 'lv1', word: '주의', dot: '🟡' },
    2: { cls: 'lv2', word: '경고', dot: '🔴' }
  };

  function trLv(l) { return TR_LV[l] || TR_LV[0]; }
  function trBadge(l, word) {
    var m = trLv(l);
    return '<span class="tr-badge ' + m.cls + '">' + (word || m.word) + '</span>';
  }
  function trNum(v, d) {
    if (v === null || v === undefined || (typeof v === 'number' && !isFinite(v))) return '—';
    return fmt(v, d === undefined ? 2 : d);
  }
  function trShortDate(s) {
    var m = String(s || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? (m[2] + '.' + m[3]) : (s || '—');
  }
  function trMarketLabel(s) {
    if ((s.asset_type || 'STOCK') === 'ETF') return 'ETF';
    return s.market === 'US' ? '미국' : '국내';
  }

  function trLeadItemHtml(it) {
    var m = trLv(it.level);
    var dg = it.digits === undefined ? 2 : it.digits;
    var col = cssVar(cls(it.change_pct) === 'up' ? '--up' : (cls(it.change_pct) === 'down' ? '--down' : '--text-faint'));
    var chg = (it.change_pct === null || it.change_pct === undefined) ? '' :
      '<span class="chg ' + cls(it.change_pct) + '">' + (it.change === null || it.change === undefined ? '' : fmt(it.change, dg) + ' ') + '(' + pct(it.change_pct) + ')</span>';
    return '<div class="tr-lead-item ' + m.cls + '">' +
      '<div class="tr-li-top"><b>' + it.name + '</b><small>' + (it.symbol || '') + '</small></div>' +
      '<div class="tr-li-val">' + trNum(it.value, dg) + chg + '</div>' +
      (it.spark && it.spark.length > 1
        ? '<div class="tr-li-spark">' + sparkline(it.spark, col, 26) + '</div>' : '') +
      '<p class="tr-li-note">' + (it.note || '') + '</p>' +
      trBadge(it.level) +
      '</div>';
  }

  /* 방향성 표기 — tag: down(하락 우위) / turn(전환 경계) / up(상승 유지) */
  function trDirCls(tag) { return tag === 'down' ? 'down' : (tag === 'up' ? 'up' : 'turn'); }
  function trDirWord(tag) { return tag === 'down' ? '하락 우위' : (tag === 'up' ? '상승 유지' : '전환 경계'); }
  function trDirBadge(tag) {
    var lv = tag === 'down' ? 2 : (tag === 'up' ? 0 : 1);
    return trBadge(lv, trDirWord(tag));
  }
  /* 억원 값을 '1조 2,530억'처럼 — Python _eok 와 같은 표기 */
  function trEok(v) {
    if (v === null || v === undefined || (typeof v === 'number' && !isFinite(v))) return '—';
    var s = v < 0 ? '-' : '+', a = Math.abs(v);
    if (a >= 10000) {
      var jo = Math.floor(a / 10000), rest = a - jo * 10000;
      return s + jo + '조' + (rest >= 1 ? ' ' + fmt(rest, 0) + '억' : '');
    }
    return s + fmt(a, 0) + '억';
  }
  /* 패널이 말하는 방향성 한 줄 — 라벨(방향)을 먼저, 수치 해석을 뒤에 */
  function trDirLine(d, prefix) {
    if (!d || !d.label) return '';
    return '<p class="tr-dirline ' + trDirCls(d.tag) + '">' +
      (prefix ? '<span class="k">' + prefix + '</span>' : '') +
      '<b>' + d.label + '</b>' +
      (d.line ? '<span class="tx">' + d.line + '</span>' : '') +
      '</p>';
  }

  /* ── 2단계 시점 체계 — 1차 선행(초입) + 2차 확인(확정) ─────────────────
     점수는 100 = 가장 좋은 상황(안정) · 0 = 가장 나쁜 상황(경고).
     경고→주의 = 1차매집(선행 초입) / 주의·경고→안정 = 2차매집(추세 확정)
     안정→주의 = 1차축소(선행 익절) / 안정·주의→경고 = 2차매도(전면 방어) */
  var TR_STEP = {
    buy1: { key: 'buy1', mk: '1차매집', icon: '🟢', name: '1차 선행 매집',
      range: '경고 → 주의 첫날', lv: 0,
      word: '1차 선행 매집 초입', why: '반등 초입 — 소액 분할 진입, 2차 확인(안정 67점↑) 전까지 확대 금지',
      desc: '반등 초입 구간, 소액 분할 진입 후 안정(67점↑) 확인 시 확대' },
    buy2: { key: 'buy2', mk: '2차매집', icon: '🟢', name: '2차 본격 매집',
      range: '주의·경고 → 안정 첫날', lv: 0,
      word: '2차 확인 매집 확정', why: '추세 확정 — 수급 우위 종목 중심 분할 매수·보유',
      desc: '추세 확정 구간, 수급 우위 종목 중심 분할 매수' },
    cut1: { key: 'cut1', mk: '1차축소', icon: '🟠', name: '1차 선행 축소',
      range: '안정 → 주의 첫날', lv: 1,
      word: '1차 선행 익절·축소', why: '고점 꺾임 초입 — 수익권 일부 현금화, 추가 하락 경계',
      desc: '고점 꺾임 초입, 수익권 일부 현금화 및 추가 하락 경계' },
    sell2: { key: 'sell2', mk: '2차매도', icon: '🔴', name: '2차 전면 방어',
      range: '안정·주의 → 경고 첫날', lv: 2,
      word: '2차 확인 매도·전면 방어', why: '수익권 분할 익절·현금 확보, 신규 매집 대기',
      desc: '수익권 분할 익절 및 현금 확보 (신규 매집 대기)' }
  };
  var TR_STEP_ORDER = ['buy1', 'buy2', 'cut1', 'sell2'];

  /* 그날이 새 구간에 들어온 첫날이면 그 단계, 아니면 null */
  function trStepAt(H, i) {
    if (!H || i < 1 || !H[i] || !H[i - 1]) return null;
    var p = Number(H[i - 1].level), c = Number(H[i].level);
    if (c === 1 && p === 2) return TR_STEP.buy1;
    if (c === 0 && p !== 0) return TR_STEP.buy2;
    if (c === 1 && p === 0) return TR_STEP.cut1;
    if (c === 2 && p !== 2) return TR_STEP.sell2;
    return null;
  }

  /* 지금 서 있는 단계 — 행동 배너와 가이드 '지금' 칩이 같은 판정을 쓴다. */
  function trStepNow(blk) {
    blk = blk || {};
    var G = blk.grade || {}, H = blk.history || [], M = blk.history_meta || {};
    var cur = H.length ? H[H.length - 1] : null;
    var prev = H.length >= 2 ? H[H.length - 2] : null;
    var lv = (G.level === null || G.level === undefined)
      ? (cur && cur.level !== undefined && cur.level !== null ? Number(cur.level) : 1) : Number(G.level);
    var delta = (M.delta === null || M.delta === undefined) ? null : Number(M.delta);
    if (delta === null && cur && prev) delta = Number(cur.score) - Number(prev.score);
    if (lv === 2) return TR_STEP.sell2;
    if (lv === 0) return TR_STEP.buy2;
    if (delta !== null && delta > 0) return TR_STEP.buy1;
    if (delta !== null && delta < 0) return TR_STEP.cut1;
    for (var i = H.length - 1; i >= 1; i--) {
      var st = trStepAt(H, i);
      if (st && st.lv === 1) return st;
    }
    return TR_STEP.buy1;
  }

  /* 오늘의 포지션 행동 — 현재 등급과 직전일 대비 변화로 2단계 시점을 한 줄 판정. */
  function trActionNow(blk) {
    blk = blk || {};
    var G = blk.grade || {};
    var H = blk.history || [];
    var M = blk.history_meta || {};
    var cur = H.length ? H[H.length - 1] : null;
    var prev = H.length >= 2 ? H[H.length - 2] : null;
    var lv = (G.level === null || G.level === undefined)
      ? (cur && cur.level !== undefined && cur.level !== null ? Number(cur.level) : 1) : Number(G.level);
    var delta = (M.delta === null || M.delta === undefined) ? null : Number(M.delta);
    if (delta === null && cur && prev) delta = Number(cur.score) - Number(prev.score);
    var out;
    if (lv === 2) {
      out = { lv: 2, key: 'sell2', icon: '🔴', title: '2차 전면 방어·매도', desc: TR_STEP.sell2.desc };
    } else if (lv === 0) {
      out = { lv: 0, key: 'buy2', icon: '🟢', title: '2차 본격 매집·보유', desc: TR_STEP.buy2.desc };
    } else if (delta !== null && delta > 0) {
      out = { lv: 1, key: 'buy1', icon: '🟢', title: '1차 선행 매집', desc: TR_STEP.buy1.desc };
    } else if (delta !== null && delta < 0) {
      out = { lv: 1, key: 'cut1', icon: '🟠', title: '1차 선행 익절·축소', desc: TR_STEP.cut1.desc };
    } else {
      out = { lv: 1, key: 'watch', icon: '🟡', title: '관망', desc: '점수 변화 없음, 방향 전환 대기' };
    }
    var score = (G.score === null || G.score === undefined)
      ? (cur && cur.score !== undefined && cur.score !== null ? cur.score : null) : G.score;
    var label = G.label || (cur && cur.label) || '';
    out.score = score;
    out.meta = '종합 ' + (score === null ? '—' : score + '점') + (label ? ' · ' + label : '') +
      (delta === null ? '' : ' · 직전 거래일(' + (prev ? trMMDD(prev.date) : '—') + ') 대비 ' +
        (delta > 0 ? '+' : '') + delta + '점');
    return out;
  }

  function renderReversalAlert(blk) {
    var box = $('#trAlert');
    if (!box) return;
    var g = blk.grade || {};
    var m = trLv(g.level);
    var D = g.direction || {};
    var score = (g.score === null || g.score === undefined) ? null : g.score;
    // 게이지는 왼쪽 = 상승 추세 유지(좋은 점수 100) · 오른쪽 = 하락 압력 우위(0).
    var pos = score === null ? 50 : Math.max(2, Math.min(98, 100 - score));
    var nameOf = { leading: '① 해외 선행', supply: '② 수급 변곡', breadth: '③ 시장 체력', radar: '④ 차트 레이더', news: '⑤ 뉴스·이슈' };
    var chips = (D.parts || []).map(function (x) {
      var lv = x.tag === 'down' ? 2 : (x.tag === 'up' ? 0 : 1);
      return '<span class="tr-chip ' + trLv(lv).cls + '">' + (nameOf[x.key] || x.key) +
        ' <b>' + trDirWord(x.tag) + '</b></span>';
    }).join('');
    var dirHtml = D.label ? '<div class="tr-dir ' + trDirCls(D.tag) + '">' +
        '<div class="tr-dir-top">' +
          '<span class="tr-dir-k">지금 시장의 방향성</span>' +
          '<b class="tr-dir-label">' + D.label + '</b>' +
          (score === null ? '' : '<span class="tr-dir-score">방향 점수 ' + score + '/100</span>') +
        '</div>' +
        (D.line ? '<p class="tr-dir-line">' + D.line + '</p>' : '') +
        '<div class="tr-dir-scale" aria-hidden="true">' +
          '<i class="su"></i><i class="sm"></i><i class="sd"></i>' +
          '<b class="mk" style="left:' + pos + '%"></b></div>' +
        '<div class="tr-dir-legend"><span>상승 추세 유지</span><span>방향 전환 경계</span><span>하락 압력 우위</span></div>' +
        (D.context ? '<p class="tr-dir-sub">' + D.context + '</p>' : '') +
        (D.watch ? '<p class="tr-dir-sub watch">' + D.watch + '</p>' : '') +
      '</div>' : '';
    var act = trActionNow(blk);
    var actHtml = '<div class="tr-act lv' + act.lv + ' k-' + act.key + '" data-tr-act="' + act.key + '">' +
      '<span class="tr-act-k">오늘의 행동</span>' +
      '<b class="tr-act-t"><span class="ico" aria-hidden="true">' + act.icon + '</span>' + act.title + '</b>' +
      '<span class="tr-act-d">' + act.desc + '</span>' +
      '<em class="tr-act-m">' + act.meta + '</em></div>';
    var keys = (g.key3 || []).map(function (t) { return '<li>' + t + '</li>'; }).join('');
    var detail = (g.reasons || []).map(function (t) { return '<p>' + t + '</p>'; }).join('');
    var radar = blk.radar || {};
    // ⑤ 뉴스·이슈 감성 — 판정에 쓰인 대표 헤드라인과 키워드 분석의 한계를 함께 적는다.
    var nw = blk.news || {};
    var nwHead = (nw.items || []).slice(0, 3).map(function (h) {
      var t = String(h.title || '');
      var tag = h.tag === 'neg' ? '악재' : (h.tag === 'pos' ? '호재' : '중립');
      var cls2 = h.tag === 'neg' ? 'neg' : (h.tag === 'pos' ? 'pos' : 'neu');
      return '<li class="tr-nw-brief ' + cls2 + '"><span class="tag">' + tag + '</span>' +
        (h.url ? '<a href="' + h.url + '" target="_blank" rel="noopener noreferrer">' + t + '</a>' : '<span>' + t + '</span>') +
        (h.time ? '<em>' + h.time + '</em>' : '') + '</li>';
    }).join('');
    var nwCls = (nw.level === 0) ? ' nw-pos' : ((nw.level >= 2) ? ' nw-neg' : ' nw-mid');
    var newsDetail = (nw.summary || nwHead)
      ? '<div class="tr-nw-briefbox' + nwCls + '"><b>⑤ 뉴스·이슈 감성 — ' + (nw.label || '—') + ' ' +
        (nw.score === undefined || nw.score === null ? '—' : nw.score + '점') + '</b>' +
        '<p>' + (nw.summary || '뉴스 데이터가 없습니다.') + '</p>' +
        (nwHead ? '<ul class="tr-nw-briefs">' + nwHead + '</ul>' : '') +
        '<p class="tr-nw-limit">한계: 제목의 호재·악재 키워드만 세므로 문맥·반어법 오차가 있을 수 있습니다' +
        (nw.source ? ' (' + nw.source + (nw.asof ? ' · ' + String(nw.asof).replace(/-/g, '.') : '') + ')' : '') + '.</p></div>'
      : '';
    box.innerHTML = '<article class="tr-alert ' + m.cls + '">' +
      '<div class="tr-alert-top">' +
        '<div class="tr-lamp"><i class="tr-dot"></i><b>' + (g.label || '—') + '</b><em>종합 ' +
          (g.score === null || g.score === undefined ? '—' : g.score + '점') + '</em></div>' +
        '<div class="tr-alert-copy"><h3>' + (g.headline || '') + '</h3>' +
          '<p>기준 ' + (fmtStampKST(blk.generated_at) || '—') + ' KST · 장중 30분~1시간 갱신 · 초 단위 실시간 호가 아님</p></div>' +
      '</div>' +
      dirHtml +
      actHtml +
      (keys ? '<ul class="tr-key3">' + keys + '</ul>' : '') +
      (chips ? '<div class="tr-chips">' + chips + '</div>' : '') +
      foldNote('신호별 상세 근거·한계', '<p>' + (blk.interval_note || '') + '</p>' + detail + newsDetail +
        '<p>④ 레이더는 유니버스 ' + (radar.scanned || 0) + '종목에서 최근 ' + (radar.window || 3) +
        '봉 안에 발생한 지표 전환만 세고, 오늘 -7% 넘게 빠진 종목의 상승 전환 신호는 무효로 뺍니다. ' +
        '값은 수집 시점의 확정 일봉(장중이면 오늘 장중 봉 포함) 기준입니다.</p>') +
      '</article>';
  }

  /* ⑤ 일자별 추세전환 점수 추이 — 순수 SVG(외부 라이브러리 없음) */
  var TR_PART_NAME = { leading: '① 해외', supply: '② 수급', breadth: '③ 체력', radar: '④ 레이더', news: '⑤ 뉴스' };
  var TR_PART_ORDER = ['leading', 'supply', 'breadth', 'radar', 'news'];

  function trMMDD(d) {
    var m = String(d || '').match(/^\d{4}-(\d{2})-(\d{2})/);
    return m ? (m[1] + '.' + m[2]) : (d || '—');
  }
  function trWeekday(d) {
    var m = String(d || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return '';
    var dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return '일월화수목금토'.charAt(dt.getDay());
  }

  function trFullDate(d) {
    var m = String(d || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? (m[1] + '.' + m[2] + '.' + m[3]) : (d || '—');
  }

  /* 그래프 여백 한 벌 — 그리는 쪽과 툴팁·기준선 위치를 잡는 쪽이 같은 값을 쓴다.
     폭 세 단계: 폰(<700) / 작은 창·태블릿(700~1099) / 넓은 화면(≥1100). 단계마다 viewBox 폭을
     화면 폭에 가깝게 잡아 글자가 과하게 작거나 커지지 않게 한다. */
  function trHistMode() {
    var w = window.innerWidth || 1280;
    return w < 700 ? 'm' : (w < 1100 ? 't' : 'w');
  }

  function trHistGeom(mode) {
    if (typeof mode !== 'string') mode = mode ? 'm' : 'w';
    var W = mode === 'm' ? 330 : (mode === 't' ? 760 : 980);
    var HH = mode === 'm' ? 230 : 252;
    var pl = mode === 'm' ? 26 : 40, pr = mode === 'm' ? 11 : 20, pt = 34, pb = mode === 'm' ? 46 : 40;
    return { W: W, HH: HH, pl: pl, pr: pr, pt: pt, pb: pb, iw: W - pl - pr, ih: HH - pt - pb,
      narrow: mode === 'm', mode: mode };
  }

  /* 시점 판정 — 그날이 2단계 중 어디인지 툴팁·그래프 배지와 같은 기준으로 옮긴다. */
  function trTipPhase(h, i, H) {
    var st = trStepAt(H, i);
    if (st) {
      return { cls: trLv(st.lv).cls, word: st.word, why: st.why,
        mk: st.mk + ' 배지 · 진입 첫날' };
    }
    var lv = Number(h.level);
    if (lv === 0) {
      return { cls: 'lv0', word: '2차 본격 매집 구간 유지',
        why: '추세 확정 — 수급 우위 종목 분할 매수·보유, 주의(66점↓) 이탈 시 1차 축소', mk: '' };
    }
    if (lv === 2) {
      return { cls: 'lv2', word: '2차 전면 방어 구간 유지',
        why: '현금 확보 유지, 주의(34점↑) 회복 시 1차 매집 검토', mk: '' };
    }
    return { cls: 'lv1', word: '1차 선행 관찰 구간',
      why: '안정(67점↑) 진입 시 2차 확인 매집, 경고(33점↓) 이탈 시 2차 확인 매도', mk: '' };
  }

  /* ================================================================
     💧 외국인 현물·선물·콜옵션·풋옵션 누적 순매수 추이 (② 수급 변곡 안)
     · 값은 수집기가 만든 supply.series(일별 당일값·누적값)를 그대로 씁니다.
     · 단위가 다른 선물(계약)은 탭으로 갈라 놓고, 선은 SVG로 직접 그립니다.
     ================================================================ */
  var TR_FLOW = [
    { k: 'spot', name: '현물', color: '#e5484d', pane: 'eok', unit: '억원', axis: 'l' },
    { k: 'call', name: '콜옵션', color: '#f0a02c', pane: 'eok', unit: '억원', axis: 'r' },
    { k: 'put', name: '풋옵션', color: '#5b8def', pane: 'eok', unit: '억원', axis: 'r' },
    { k: 'futures', name: '선물', color: '#22c55e', pane: 'fut', unit: '계약', axis: 'l' }
  ];

  function trFlowShort(v) {
    if (v === null || v === undefined || !isFinite(v)) return '—';
    if (Math.abs(v) >= 10000) return trEok(v);
    return (v > 0 ? '+' : '') + fmt(v, 0);
  }

  /* 축 눈금은 폭이 좁아 '4.4조'처럼 짧게 — 툴팁은 trFlowShort(자세히)로 보여 준다. */
  function trFlowAxis(v) {
    if (v === null || v === undefined || !isFinite(v)) return '';
    if (Math.abs(v) >= 5000) {
      var t = (Math.abs(v) / 10000).toFixed(1).replace(/\.0$/, '');
      return (v < 0 ? '-' : '') + t + '조';
    }
    return (v < 0 ? '-' : '') + fmt(Math.abs(v), 0);
  }

  function trFlowDate(d) {
    var s = String(d || '');
    var m = s.match(/^(\d{4})-(\d{2})-(\d{2})/) || s.match(/^(\d{4})(\d{2})(\d{2})$/);
    return m ? (m[2] + '.' + m[3]) : s;
  }

  function trFlowSvg(rows, list) {
    var hasR = list.some(function (s) { return s.axis === 'r'; });
    var W = 480, H = 205, pl = 48, pr = hasR ? 42 : 16, pt = 14, pb = 26;
    var iw = W - pl - pr, ih = H - pt - pb, n = rows.length;
    var domain = function (set) {
      var vals = [0];
      set.forEach(function (s) {
        rows.forEach(function (r) {
          var v = r['cum_' + s.k];
          if (typeof v === 'number') vals.push(v);
        });
      });
      var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
      if (hi - lo < 1) { hi += 1; lo -= 1; }
      var pd = (hi - lo) * 0.12;
      return [lo - pd, hi + pd];
    };
    var leftSet = list.filter(function (s) { return s.axis !== 'r'; });
    var rightSet = list.filter(function (s) { return s.axis === 'r'; });
    if (!leftSet.length) leftSet = list;
    var domL = domain(leftSet);
    var domR = hasR ? domain(rightSet) : null;
    var X = function (i) { return pl + (n > 1 ? iw * i / (n - 1) : iw / 2); };
    var YL = function (v) { return pt + ih * (1 - (v - domL[0]) / (domL[1] - domL[0])); };
    var YR = function (v) { return pt + ih * (1 - (v - domR[0]) / (domR[1] - domR[0])); };
    var Y = function (s, v) { return (s.axis === 'r' && domR) ? YR(v) : YL(v); };
    var g = '';
    [domL[1], (domL[1] + domL[0]) / 2, domL[0]].forEach(function (v) {
      g += '<line class="fgl" x1="' + pl + '" y1="' + YL(v).toFixed(1) + '" x2="' + (pl + iw) + '" y2="' + YL(v).toFixed(1) + '"></line>' +
        '<text class="fax" x="' + (pl - 6) + '" y="' + (YL(v) + 3.5).toFixed(1) + '" text-anchor="end">' + trFlowAxis(v) + '</text>';
    });
    if (domR) {
      [domR[1], (domR[1] + domR[0]) / 2, domR[0]].forEach(function (v) {
        g += '<text class="fax fax-r" x="' + (pl + iw + 5) + '" y="' + (YR(v) + 3.5).toFixed(1) + '" text-anchor="start">' + trFlowAxis(v) + '</text>';
      });
    }
    if (domL[0] < 0 && domL[1] > 0) {
      g += '<line class="fzero" x1="' + pl + '" y1="' + YL(0).toFixed(1) + '" x2="' + (pl + iw) + '" y2="' + YL(0).toFixed(1) + '"></line>';
    }
    [0, Math.floor((n - 1) / 2), n - 1].filter(function (v, i, a) { return a.indexOf(v) === i; }).forEach(function (i) {
      g += '<text class="fax" x="' + X(i).toFixed(1) + '" y="' + (pt + ih + 17) + '" text-anchor="middle">' + trFlowDate(rows[i].date) + '</text>';
    });
    g += '<line class="fx" x1="0" x2="0" y1="' + pt + '" y2="' + (pt + ih) + '" opacity="0"></line>';
    list.forEach(function (s) {
      var d = '', open = false, dots = '';
      rows.forEach(function (r, i) {
        var v = r['cum_' + s.k];
        if (typeof v !== 'number') { open = false; return; }
        d += (open ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(s, v).toFixed(1) + ' ';
        var dotR = (i === n - 1) ? 3.1 : (n <= 40 ? 2.1 : (n <= 80 ? 1.2 : 0));
        if (dotR > 0) dots += '<circle cx="' + X(i).toFixed(1) + '" cy="' + Y(s, v).toFixed(1) + '" r="' + dotR + '"></circle>';
        open = true;
      });
      if (!d) return;
      g += '<g class="fs" data-k="' + s.k + '" style="color:' + s.color + '">' +
        '<path class="fpath" d="' + d.trim() + '"></path>' + dots + '</g>';
    });
    return '<svg class="tr-flow-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="외국인 순매수 누적 추이" ' +
      'data-pl="' + pl + '" data-iw="' + iw + '" data-n="' + n + '" data-h="' + H + '">' + g + '</svg>';
  }

  var TR_FLOW_PERIODS = [5, 14, 20, 60, 200];
  var TR_FLOW_PERIOD_DEFAULT = 14;

  function trFlowPeriodKey() {
    var k = Number(STATE.trFlowPeriod);
    return TR_FLOW_PERIODS.indexOf(k) >= 0 ? k : TR_FLOW_PERIOD_DEFAULT;
  }

  function trFlowTabKey() {
    return STATE.trFlowTab === 'fut' ? 'fut' : 'eok';
  }

  function trFlowNormDate(d) {
    var m = String(d || '').match(/^(\d{4})-?(\d{2})-?(\d{2})/);
    return m ? (m[1] + '-' + m[2] + '-' + m[3]) : String(d || '');
  }

  /* 이 카드의 원자료를 하루 단위로 합친다.
     supply.foreign_trend = 200거래일 코스피 외국인 현물(다음 금융),
     supply.series.rows = 수집 시작일부터 현물·선물·콜·풋옵션(NAVER)이라 겹치는 날은 시리즈 값을 우선한다. */
  function trFlowAllRows(ser) {
    var byDate = {}, order = [];
    var put = function (d, src) {
      if (!d) return null;
      var r = byDate[d];
      if (!r) {
        r = byDate[d] = { date: d, spot: null, futures: null, call: null, put: null };
        order.push(d);
      }
      if (src) {
        ['spot', 'futures', 'call', 'put'].forEach(function (k) {
          if (typeof src[k] === 'number') r[k] = src[k];
        });
      }
      return r;
    };
    var ft = ((STATE.data || {}).supply || {}).foreign_trend || [];
    ft.forEach(function (r) {
      if (!r) return;
      put(trFlowNormDate(r.date), { spot: (typeof r.kospi_foreign === 'number') ? r.kospi_foreign : null });
    });
    ((ser && ser.rows) || []).forEach(function (r) {
      if (!r) return;
      put(trFlowNormDate(r.date), r);
    });
    order.sort();
    return order.map(function (d) { return byDate[d]; });
  }

  function trFlowOptionStart(ser, all) {
    var s = trFlowNormDate((ser || {}).option_start || '');
    if (s) return s;
    for (var i = 0; i < (all || []).length; i++) {
      if (typeof all[i].call === 'number' || typeof all[i].put === 'number') return all[i].date;
    }
    return '';
  }

  /* 선택 기간만큼 뒤에서 잘라 그 첫날부터 누적을 다시 쌓는다(기간을 바꾸면 시작점이 달라진다). */
  function trFlowPeriodRows(ser, period) {
    var all = trFlowAllRows(ser);
    var win = all.slice(Math.max(0, all.length - period));
    var run = { spot: null, futures: null, call: null, put: null };
    return win.map(function (r) {
      var o = { date: r.date };
      ['spot', 'futures', 'call', 'put'].forEach(function (k) {
        var v = (typeof r[k] === 'number') ? r[k] : null;
        o[k] = v;
        if (v !== null) run[k] = (run[k] === null ? 0 : run[k]) + v;
        o['cum_' + k] = (run[k] === null) ? null : Math.round(run[k] * 10) / 10;
      });
      return o;
    });
  }

  function trFlowPaneHtml(id, list, rows) {
    var offs = STATE.trFlowOff || {};
    var legend = '<div class="tr-flow-legend">' + list.map(function (s) {
      return '<button type="button" class="fl-item on' + (offs[s.k] ? ' off' : '') + '" data-k="' + s.k + '" style="color:' + s.color + '">' +
        '<i></i>' + s.name + '</button>';
    }).join('') + '</div>';
    var unit;
    if (id === 'fut') {
      var fDays = 0, fStart = '';
      rows.forEach(function (r) {
        if (typeof r.futures === 'number') { fDays++; if (!fStart) fStart = r.date; }
      });
      unit = '최근 ' + rows.length + '거래일 · 단위 계약 · 누적 순매수';
      if (fDays < rows.length) {
        unit += fStart ? ' · 선물 일별 이력은 ' + trFlowDate(fStart) + '부터 ' + fDays + '거래일'
                       : ' · 선물 일별 이력이 없습니다';
      }
    } else {
      unit = '최근 ' + rows.length + '거래일 · 단위 억원 · 왼쪽 축 현물(코스피) / 오른쪽 축 콜·풋옵션 · 누적';
    }
    return legend +
      '<div class="tr-flow-wrap">' + trFlowSvg(rows, list) + '<div class="tr-flow-tip" hidden></div></div>' +
      '<div class="tr-flow-unit">' + unit + '</div>';
  }

  function trFlowInnerHtml(ser) {
    var all = trFlowAllRows(ser);
    var period = trFlowPeriodKey();
    var rows = trFlowPeriodRows(ser, period);
    if (rows.length < 2) return '';
    var byPane = { eok: [], fut: [] };
    TR_FLOW.forEach(function (s) { byPane[s.pane].push(s); });
    var tab = trFlowTabKey();
    var periods = TR_FLOW_PERIODS.map(function (p) {
      var on = p === period;
      var hint = p === TR_FLOW_PERIOD_DEFAULT ? '수집 시작 이후 최근 ' + p + '거래일(옵션 포함)' : '최근 ' + p + '거래일';
      return '<button type="button" class="' + (on ? 'on' : '') + '" data-flow-period="' + p +
        '" aria-pressed="' + (on ? 'true' : 'false') + '" title="' + hint + '">' + p + '일</button>';
    }).join('');
    var optStart = trFlowOptionStart(ser, all);
    var optNote = (optStart && rows[0] && optStart > rows[0].date)
      ? '<span class="tr-flow-opt">옵션 누적은 ' + trFlowDate(optStart) + '부터 집계</span>' : '';
    var serRows = (ser && ser.rows) || [];
    var serStart = serRows.length ? trFlowNormDate(serRows[0].date) : '';
    var mixNote = (serStart && rows[0] && rows[0].date < serStart)
      ? '<span class="tr-flow-mix">최근 ' + serRows.length + '거래일(' + trFlowDate(serStart) +
        '~) 이전 현물 구간은 다음 금융 증시자금동향 일별 자료 기준입니다.</span>' : '';
    return '<div class="tr-subhead"><h4>외국인 누적 순매수 추이</h4>' +
        '<div class="tr-flow-tabs">' +
          '<button type="button" class="' + (tab === 'eok' ? 'on' : '') + '" data-flow-tab="eok">현물·옵션 <em>억원</em></button>' +
          '<button type="button" class="' + (tab === 'fut' ? 'on' : '') + '" data-flow-tab="fut">선물 <em>계약</em></button>' +
        '</div></div>' +
      '<div class="tr-flow-periods" role="group" aria-label="조회 기간">' +
        '<span class="tr-flow-plabel">기간</span>' + periods +
      '</div>' +
      '<div class="tr-flow-pane" data-pane="eok"' + (tab === 'eok' ? '' : ' hidden') + '>' +
        trFlowPaneHtml('eok', byPane.eok, rows) + '</div>' +
      '<div class="tr-flow-pane" data-pane="fut"' + (tab === 'fut' ? '' : ' hidden') + '>' +
        trFlowPaneHtml('fut', byPane.fut, rows) + '</div>' +
      '<p class="tr-flow-foot">' + (ser.note || '') + ' ' + optNote + ' ' + mixNote +
        ' 점 위에 마우스를 올리거나 눌러 날짜별 내역을 보세요. ' +
        '<button type="button" class="mini-btn tr-flow-more" data-goto-supply="1">' +
        '📉 수급 탭에서 200거래일 · 지수와 함께 보기 →</button></p>';
  }

  function trFlowHtml(ser) {
    if (trFlowPeriodRows(ser, trFlowPeriodKey()).length < 2) return '';
    return '<div class="tr-flow" data-flow>' + trFlowInnerHtml(ser) + '</div>';
  }

  function bindTrFlow(box, ser) {
    var root = box ? $$('.tr-flow', box)[0] : null;
    if (!root) return;

    function bindPane(pane, rows) {
      var wrap = $$('.tr-flow-wrap', pane)[0];
      var svg = $$('.tr-flow-svg', wrap)[0];
      var tip = $$('.tr-flow-tip', wrap)[0];
      var cross = $$('.fx', svg)[0];
      var pl = parseFloat(svg.getAttribute('data-pl'));
      var iw = parseFloat(svg.getAttribute('data-iw'));
      var n = parseInt(svg.getAttribute('data-n'), 10);
      var vb = String(svg.getAttribute('viewBox') || '').split(/\s+/).map(Number);
      var vw = vb[2] || 480;

      $$('.fl-item', pane).forEach(function (b) {
        var k = b.getAttribute('data-k');
        var g0 = $$('.fs[data-k="' + k + '"]', svg)[0];
        if (g0 && b.classList.contains('off')) g0.style.display = 'none';
        b.addEventListener('click', function () {
          b.classList.toggle('off');
          var isOff = b.classList.contains('off');
          STATE.trFlowOff = STATE.trFlowOff || {};
          if (isOff) STATE.trFlowOff[k] = true; else delete STATE.trFlowOff[k];
          var g = $$('.fs[data-k="' + k + '"]', svg)[0];
          if (g) g.style.display = isOff ? 'none' : '';
        });
      });

      var hideTip = function () {
        tip.hidden = true;
        if (cross) cross.setAttribute('opacity', '0');
      };
      var show = function (ev) {
        var pt2 = ev.touches ? ev.touches[0] : ev;
        var r = wrap.getBoundingClientRect();
        if (!r.width) return;
        var xv = (pt2.clientX - r.left) * (vw / r.width);
        var i = Math.round(Math.max(0, Math.min(1, (xv - pl) / iw)) * (n - 1));
        var row = rows[i];
        if (!row) return;
        var lines = $$('.fl-item', pane).filter(function (b) { return !b.classList.contains('off'); }).map(function (b) {
          var k = b.getAttribute('data-k');
          var meta = TR_FLOW.filter(function (s) { return s.k === k; })[0] || {};
          var day = row[k], cum = row['cum_' + k];
          var unit = meta.unit || '';
          // 1만 이상은 trEok 가 '5조 8,698억'처럼 이미 '억'을 붙여 주므로 뒤에 '원'만 더한다.
          var valTxt = (typeof cum !== 'number') ? '—'
            : (Math.abs(cum) >= 10000 ? trEok(cum) + '원' : trFlowShort(cum) + unit);
          return '<div class="ft-row"><span class="ft-k" style="color:' + (meta.color || '') + '">' + (meta.name || k) + '</span>' +
            '<b class="' + (typeof cum === 'number' ? cls(cum) : '') + '">' + valTxt + '</b>' +
            '<em>' + (typeof day === 'number' ? '당일 ' + trFlowShort(day) : '당일 —') + '</em></div>';
        }).join('');
        tip.innerHTML = '<div class="ft-date">' + String(row.date || '').replace(/^(\d{4})-(\d{2})-(\d{2})$/, '$1.$2.$3').replace(/^(\d{4})(\d{2})(\d{2})$/, '$1.$2.$3') + '</div>' +
          (lines || '<div class="ft-row"><em>표시할 계열이 없습니다</em></div>');
        tip.hidden = false;
        var px = (pl + (n > 1 ? iw * i / (n - 1) : iw / 2)) / vw * r.width;
        var tw = tip.offsetWidth || 150;
        tip.style.left = Math.max(2, Math.min(r.width - tw - 2, px - tw / 2)) + 'px';
        if (cross) {
          cross.setAttribute('x1', (pl + (n > 1 ? iw * i / (n - 1) : iw / 2)).toFixed(1));
          cross.setAttribute('x2', (pl + (n > 1 ? iw * i / (n - 1) : iw / 2)).toFixed(1));
          cross.setAttribute('opacity', '1');
        }
      };
      wrap.addEventListener('pointermove', show);
      wrap.addEventListener('pointerdown', show);
      wrap.addEventListener('pointerleave', hideTip);
    }

    function bindRoot() {
      // 이 카드에서 기간(5·14·20·60·200일)을 바꾸면 현물·옵션과 선물을 모두 그 기간으로 다시 그린다.
      // 200거래일 현물·지수 겹쳐 보기는 수급 탭에 있고, 아래 버튼으로 넘어간다.
      $$('[data-goto-supply]', root).forEach(function (b) {
        b.addEventListener('click', function (e) {
          if (e && e.stopPropagation) e.stopPropagation();
          switchTab('supply');
        });
      });

      $$('[data-flow-tab]', root).forEach(function (b) {
        b.addEventListener('click', function () {
          var id = b.getAttribute('data-flow-tab');
          STATE.trFlowTab = id;
          $$('[data-flow-tab]', root).forEach(function (x) { x.classList.toggle('on', x === b); });
          $$('.tr-flow-pane', root).forEach(function (p) { p.hidden = p.getAttribute('data-pane') !== id; });
        });
      });

      $$('[data-flow-period]', root).forEach(function (b) {
        b.addEventListener('click', function () {
          var p = Number(b.getAttribute('data-flow-period'));
          if (TR_FLOW_PERIODS.indexOf(p) < 0 || p === trFlowPeriodKey()) return;
          STATE.trFlowPeriod = p;
          var html = trFlowInnerHtml(ser);
          if (!html) return;
          root.innerHTML = html;
          bindRoot();
        });
      });

      var rows = trFlowPeriodRows(ser, trFlowPeriodKey());
      $$('.tr-flow-pane', root).forEach(function (pane) { bindPane(pane, rows); });
    }

    bindRoot();
  }

  function trHistTipHtml(h, i, H) {
    var prev = (H && i > 0) ? H[i - 1] : null;
    var delta = prev ? (h.score - prev.score) : null;
    var parts = TR_PART_ORDER.map(function (k) {
      var v = (h.parts || {})[k];
      if (v === null || v === undefined) {
        return '<span class="p off">' + TR_PART_NAME[k] + ' 제외</span>';
      }
      return '<span class="p ' + trLv(v).cls + '">' + TR_PART_NAME[k] + ' ' + trLv(v).word + '</span>';
    }).join('');
    var extra = '';
    if (h.supply_used === false) extra += '<p class="tt-note">이날은 수급 표에 기록이 없어 나머지 신호로 환산했습니다.</p>';
    if (!(h.parts || {}).news && h.source !== 'live') extra += '<p class="tt-note">과거 점수는 그날 뉴스가 남아 있지 않아 ⑤ 뉴스·이슈를 빼고 네 신호로 환산했습니다.</p>';
    if (h.source === 'recorded') extra += '<p class="tt-note">그날 실제로 기록해 둔 확정 점수입니다.</p>';
    else if (h.source === 'live') extra += '<p class="tt-note">' + (h.today ? '오늘' : '최근') + ' 실시간 점수(맨 위 경보와 같은 값)입니다.</p>';
    var ph = trTipPhase(h, i, H);
    var phLine = '<p class="tt-line tt-phase ' + ph.cls + '"><span class="k">시점 판정</span> <b>' +
      ph.word + '</b>' + (ph.mk ? ' <span class="tt-mk">' + ph.mk + '</span>' : '') + '</p>' +
      (ph.why ? '<p class="tt-line tt-stepwhy">' + ph.why + '</p>' : '');
    return '<div class="tt-head"><b>' + trFullDate(h.date) + ' (' + trWeekday(h.date) + ')</b>' +
      '<span class="tt-score ' + trLv(h.level).cls + '">' + h.score + '점 · ' + (h.label || '') + '</span></div>' +
      (delta === null ? '' : '<p class="tt-line tt-delta">직전 거래일(' + trMMDD(prev.date) + ') 대비 <b class="' +
        trLv(h.level).cls + '">' + (delta > 0 ? '+' : '') + delta + '점</b>' +
        (delta <= -20 ? ' <span class="tt-mk">급락</span>' : (delta >= 20 ? ' <span class="tt-mk">급등</span>' : '')) + '</p>') +
      '<div class="tt-parts">' + parts + '</div>' +
      phLine +
      (h.up !== undefined && h.down !== undefined
        ? '<p class="tt-line">상승 ' + h.up + ' · 하락 ' + h.down + '종목(ADR ' + trNum(h.adr, 2) +
          ') · 차트 하락 전환 ' + (h.warn || 0) + ' vs 상승 전환 ' + (h.catch || 0) + '</p>' : '') +
      extra;
  }

  function trHistorySvg(H) {
    var mode = trHistMode();
    var narrow = mode === 'm';
    var G = trHistGeom(mode);
    var W = G.W, HH = G.HH, pl = G.pl, pr = G.pr, pt = G.pt, pb = G.pb, iw = G.iw, ih = G.ih;
    var n = H.length;
    var axisY = pt + ih;
    var X = function (i) { return pl + (n > 1 ? iw * i / (n - 1) : iw / 2); };
    var Y = function (s) { return pt + ih * (1 - Math.max(0, Math.min(100, Number(s) || 0)) / 100); };
    var out = '';

    // 구간 띠 — 위에서 아래로 초록(67~100 안정) → 노랑(34~66 주의) → 빨강(0~33 경고)
    // 점수는 100 = 가장 좋은 상황, 0 = 가장 나쁜 상황이므로 위가 초록이다.
    [[0, 33, 'lv2'], [33, 67, 'lv1'], [67, 100, 'lv0']].forEach(function (b) {
      var top = Y(b[1]), bot = Y(b[0]);
      out += '<rect class="band ' + b[2] + '" x="' + pl + '" y="' + top.toFixed(1) + '" width="' + iw +
        '" height="' + Math.max(0, bot - top).toFixed(1) + '"></rect>';
    });
    [0, 33, 67, 100].forEach(function (v) {
      var y = Y(v);
      out += '<line class="gl' + (v === 67 ? ' thr0' : (v === 33 ? ' thr2' : '')) + '" x1="' + pl + '" y1="' + y.toFixed(1) +
        '" x2="' + (pl + iw).toFixed(1) + '" y2="' + y.toFixed(1) + '"></line>' +
        '<text class="ax" x="' + (pl - 5) + '" y="' + (y + 3.4).toFixed(1) + '" text-anchor="end">' + v + '</text>';
    });

    // 연한 세로 가이드 — 점 하나하나가 아래 날짜 눈금과 같은 자리에 있음을 보여 준다.
    H.forEach(function (h, i) {
      var x = X(i), y = Y(h.score);
      out += '<line class="trg" x1="' + x.toFixed(1) + '" y1="' + axisY.toFixed(1) + '" x2="' + x.toFixed(1) +
        '" y2="' + Math.min(axisY, y).toFixed(1) + '"></line>';
    });

    var pts = H.map(function (h, i) { return X(i).toFixed(1) + ',' + Y(h.score).toFixed(1); });
    var base = axisY.toFixed(1);
    out += '<path class="area" d="M' + X(0).toFixed(1) + ',' + base + ' L' + pts.join(' L') +
      ' L' + X(n - 1).toFixed(1) + ',' + base + ' Z"></path>';
    out += '<polyline class="line" points="' + pts.join(' ') + '"></polyline>';

    // ── 2단계 시점 배지 준비 ── 1차 선행(초입)·2차 확인(확정)이 시작된 첫날만 작은 알약으로 표시
    var pillH = narrow ? 12 : 13.5, pillFs = narrow ? 7.2 : 8.2;
    var marks = [];
    for (var mi = 1; mi < n; mi++) {
      var mStep = trStepAt(H, mi);
      if (mStep) marks.push({ i: mi, step: mStep });
    }
    // 알약 폭 — 한글 1em·숫자 0.6em 로 잡고 여백을 더해 실제 글자보다 조금 넉넉히.
    var trPillW = function (txt) {
      var em = 0;
      for (var ci = 0; ci < txt.length; ci++) em += /[0-9A-Za-z.\-]/.test(txt.charAt(ci)) ? 0.6 : 1.0;
      return Math.round(em * pillFs + (narrow ? 8 : 10));
    };

    // 마지막 점의 점수 라벨 자리를 먼저 정하고, 배지는 이 라벨도 피해서 놓는다.
    var curH = H[n - 1], curY = Y(curH.score), curX = X(n - 1);
    var curLy = curY - (narrow ? 12 : 13);
    if (curLy < pt + 9) curLy = curY + (narrow ? 17 : 19);
    var scoreW = (String(curH.score).length * 0.62 + 1) * 11.5;

    // 배지가 피해야 할 자리 — 점·마지막 링·현재 점수 라벨
    var obstacles = [];
    H.forEach(function (h, i) {
      var x = X(i), y = Y(h.score);
      var rr = (i === n - 1) ? ((narrow ? 9 : 10) + 2) : ((narrow ? 2.8 : 3.2) + 2.5);
      obstacles.push({ l: x - rr, t: y - rr, r: x + rr, b: y + rr });
    });
    obstacles.push({ l: curX - 4 - scoreW - 2, t: curLy - 9, r: curX - 2, b: curLy + 9 });

    var pillHit = function (a, b) {
      return a.l < b.r - 0.01 && b.l < a.r - 0.01 && a.t < b.b - 0.01 && b.t < a.b - 0.01;
    };
    // 겹침 0건 배치 — 점 바로 위/아래부터, 같은 쪽이 붙으면 한 칸씩 더 띄운다.
    // 연속된 날(예: 11.16~11.19)에 배지가 몰려도 위/아래를 번갈아 써 서로 비켜 간다.
    var placed = [], pills = [], lastSide = null;
    marks.forEach(function (m) {
      var y = Y(H[m.i].score), x = X(m.i);
      var w = trPillW(m.step.mk);
      var rEff = (m.i === n - 1) ? (narrow ? 9 : 10) + 2 : (narrow ? 2.8 : 3.2) + 2;
      var baseGap = rEff + 3 + pillH / 2;
      var laneGap = pillH + 3;
      var sides = lastSide === 'above' ? ['below', 'above'] : ['above', 'below'];
      var shifts = [0, -w * 0.5, w * 0.5, -w, w];
      var pick = null;
      for (var si = 0; si < 2 && !pick; si++) {
        var side = sides[si];
        for (var lane = 0; lane < 6 && !pick; lane++) {
          for (var di = 0; di < shifts.length && !pick; di++) {
            var cy = y + (side === 'below' ? 1 : -1) * (baseGap + lane * laneGap);
            var tx = Math.max(pl + w / 2 + 1, Math.min(pl + iw - w / 2 - 1, x + shifts[di]));
            var rect = { l: tx - w / 2, t: cy - pillH / 2, r: tx + w / 2, b: cy + pillH / 2 };
            if (rect.t < 2 || rect.b > axisY - 4) continue;
            var clash = false;
            for (var oi = 0; oi < obstacles.length && !clash; oi++) if (pillHit(rect, obstacles[oi])) clash = true;
            for (var pi = 0; pi < placed.length && !clash; pi++) if (pillHit(rect, placed[pi])) clash = true;
            if (!clash) pick = { m: m, x: x, tx: tx, w: w, cy: cy, y: y, side: side, lane: lane, rect: rect };
          }
        }
      }
      if (!pick) {
        // 빽빽한 날의 마지막 수단 — 옆으로 살짝 비켜 보고, 그래도 없으면 가장 덜 겹치는 자리.
        var best = null, bestN = 1e9;
        var shifts2 = [0, -w * 0.55, w * 0.55, -w * 1.1, w * 1.1];
        for (var s2 = 0; s2 < 2; s2++) {
          var sd = s2 === 0 ? 'above' : 'below';
          for (var ln = 0; ln < 8; ln++) {
            for (var dj = 0; dj < shifts2.length; dj++) {
              var cy2 = y + (sd === 'below' ? 1 : -1) * (baseGap + ln * laneGap);
              var tx2 = Math.max(pl + w / 2 + 1, Math.min(pl + iw - w / 2 - 1, x + shifts2[dj]));
              var r2 = { l: tx2 - w / 2, t: cy2 - pillH / 2, r: tx2 + w / 2, b: cy2 + pillH / 2 };
              if (r2.t < 2 || r2.b > axisY - 4) continue;
              var n2 = 0;
              for (var oj = 0; oj < obstacles.length; oj++) if (pillHit(r2, obstacles[oj])) n2++;
              for (var pj = 0; pj < placed.length; pj++) if (pillHit(r2, placed[pj])) n2++;
              if (n2 < bestN) { bestN = n2; best = { m: m, x: x, tx: tx2, w: w, cy: cy2, y: y, side: sd, lane: ln, rect: r2 }; }
            }
          }
        }
        pick = best;
      }
      if (pick) { placed.push(pick.rect); pills.push(pick); lastSide = pick.side; }
    });

    H.forEach(function (h, i) {
      var x = X(i), y = Y(h.score);
      var isLast = i === n - 1;
      out += '<circle class="dot ' + trLv(h.level).cls + '" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) +
        '" r="' + (isLast ? (narrow ? 5 : 5.5) : (narrow ? 2.8 : 3.2)) + '"></circle>';
      if (isLast) {
        out += '<circle class="halo ' + trLv(h.level).cls + '" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) +
          '" r="' + (narrow ? 9 : 10) + '"></circle>';
        out += '<text class="cur ' + trLv(h.level).cls + '" x="' + (x - 4).toFixed(1) + '" y="' +
          curLy.toFixed(1) + '" text-anchor="end">' + h.score + '점</text>';
      }
    });

    // ── 2단계 시점 배지 ── 1차매집/2차매집/1차축소/2차매도, 겹침 없는 자리에만 그린다
    pills.forEach(function (p) {
      out += '<g class="tr-mk ' + p.m.step.key + '" data-mk="' + p.m.step.key + '" data-mk-i="' + p.m.i +
        '" data-mk-side="' + p.side + '" data-mk-lane="' + p.lane + '">' +
        '<rect x="' + (p.tx - p.w / 2).toFixed(1) + '" y="' + (p.cy - pillH / 2).toFixed(1) + '" width="' + p.w +
          '" height="' + pillH + '" rx="' + (pillH / 2) + '" ry="' + (pillH / 2) + '"></rect>' +
        '<text x="' + p.tx.toFixed(1) + '" y="' + (p.cy + pillFs * 0.36).toFixed(1) +
          '" font-size="' + pillFs + '" text-anchor="middle">' + p.m.step.mk + '</text></g>';
    });

    // 날짜 눈금(tick) — 점 중심 X(i) 에서 축 아래로 짧게 내려 라벨과 1:1로 붙인다.
    H.forEach(function (h, i) {
      var x = X(i);
      out += '<line class="trt" x1="' + x.toFixed(1) + '" y1="' + axisY.toFixed(1) + '" x2="' + x.toFixed(1) +
        '" y2="' + (axisY + 4).toFixed(1) + '"></line>';
    });

    // 날짜 라벨 — 최근 20거래일을 하루도 빠짐없이. 데스크톱 -45°, 모바일 -90°(좁은 폭에서 겹치지 않는 각도).
    var rot = narrow ? -90 : -45;
    var labY = axisY + (narrow ? 10 : 11);
    H.forEach(function (h, i) {
      var x = X(i).toFixed(1), y = labY.toFixed(1);
      out += '<text class="ax-x' + (narrow ? ' sm' : '') + '" x="' + x + '" y="' + y +
        '" text-anchor="end" dominant-baseline="central" transform="rotate(' + rot + ' ' + x + ' ' + y + ')">' +
        trMMDD(h.date) + '</text>';
    });

    // 마우스오버·터치·키보드용 투명 히트 영역 — 양 끝은 축 끝까지 넓혀 준다.
    var sw = iw / Math.max(1, n - 1);
    H.forEach(function (h, i) {
      var x0 = (i === 0) ? pl : X(i) - sw / 2;
      var x1 = (i === n - 1) ? pl + iw : X(i) + sw / 2;
      out += '<rect class="hit" x="' + x0.toFixed(1) + '" y="' + pt + '" width="' + Math.max(6, x1 - x0).toFixed(1) +
        '" height="' + ih.toFixed(1) + '" data-tr-hi="' + i + '" tabindex="0" role="button" aria-label="' +
        trFullDate(h.date) + ' (' + trWeekday(h.date) + ') ' + h.score + '점 ' + (h.label || '') + '"></rect>';
    });

    // 점을 가리키면 세로 기준선(crosshair)이 그 점 위에 선다.
    out += '<line class="trX" x1="' + pl + '" y1="' + pt + '" x2="' + pl + '" y2="' + axisY.toFixed(1) + '" opacity="0"></line>' +
      '<circle class="trXdot" cx="' + pl + '" cy="' + pt + '" r="' + (narrow ? 5 : 5.5) + '" opacity="0"></circle>';

    return '<svg class="tr-hist" viewBox="0 0 ' + W + ' ' + HH + '" data-pl="' + pl + '" data-pr="' + pr +
      '" data-pt="' + pt + '" data-ih="' + ih.toFixed(1) + '" data-narrow="' + (narrow ? 1 : 0) +
      '" role="img" aria-label="최근 ' + n + '거래일 추세전환 점수 추이">' +
      '<defs>' +
        '<linearGradient id="trh-line" x1="0" y1="0" x2="0" y2="1">' +
          '<stop offset="0" stop-color="#22c55e"></stop><stop offset="0.33" stop-color="#22c55e"></stop>' +
          '<stop offset="0.3301" stop-color="#ffb020"></stop><stop offset="0.67" stop-color="#ffb020"></stop>' +
          '<stop offset="0.6701" stop-color="#ff5252"></stop><stop offset="1" stop-color="#ff5252"></stop>' +
        '</linearGradient>' +
        '<linearGradient id="trh-area" x1="0" y1="0" x2="0" y2="1">' +
          '<stop offset="0" stop-color="#22c55e" stop-opacity="0.16"></stop>' +
          '<stop offset="0.55" stop-color="#ffb020" stop-opacity="0.12"></stop>' +
          '<stop offset="1" stop-color="#ff5252" stop-opacity="0.05"></stop>' +
        '</linearGradient>' +
      '</defs>' + out + '</svg>';
  }

  function trHistoryCard(blk) {
    var H = blk.history || [];
    if (!H.length) return '';
    var M = blk.history_meta || {};
    var cur = H[H.length - 1];
    var dist = M.dist || {};
    var deltaTxt = (M.delta === null || M.delta === undefined) ? (cur.label || '—')
      : ((M.delta > 0 ? '+' : '') + M.delta + '점');
    return '<article class="card tr-card tr-hist-card">' +
      '<div class="tr-card-head"><h3>📈 추세전환 점수 추이 <small class="hint" style="margin:0">최근 ' +
        H.length + '거래일</small></h3>' + trBadge(cur.level) + '</div>' +
      '<p class="tr-hist-sum">' +
        ((M.delta === null || M.delta === undefined) ? '' : '<span class="k">어제 대비</span>') +
        '<b class="' + trLv(cur.level).cls + '">' + deltaTxt + '</b>' +
        '<span>' + (M.flow || M.text || (cur.label + ' 유지')) + '</span>' +
        '<em>최근 ' + H.length + '일 · 안정 ' + (dist['안정'] || 0) + ' · 주의 ' + (dist['주의'] || 0) +
          ' · 경고 ' + (dist['경고'] || 0) + '</em>' +
      '</p>' +
      '<div class="tr-hist-wrap">' + trHistorySvg(H) +
        '<div class="tr-hist-tip" hidden></div>' +
      '</div>' +
      '<div class="tr-hist-legend">' +
        '<span class="b0">안정 67~100</span><span class="b1">주의 34~66</span><span class="b2">경고 0~33</span>' +
        '<em>점 위에 마우스를 올리거나 눌러 날짜별 내역을 보세요</em>' +
      '</div>' +
      trPhaseGuide(blk) +
      foldNote('점수 복원 기준', M.note || '') +
      '</article>';
  }

  /* 그래프 바로 아래 4칸 — 1차 선행 매집 / 2차 본격 매집 / 1차 선행 축소 / 2차 전면 방어,
     지금 서 있는 단계는 '지금' 칩으로 강조한다. (데스크톱 4칸 · 모바일 2×2) */
  function trPhaseGuide(blk) {
    var now = trStepNow(blk);
    return '<div class="tr-phase-guide">' + TR_STEP_ORDER.map(function (k) {
      var c = TR_STEP[k];
      var on = !!now && c.key === now.key;
      return '<div class="tr-phase st-' + c.key + (on ? ' on' : '') + '" data-phase="' + c.key + '">' +
        '<b><span class="ico" aria-hidden="true">' + c.icon + '</span>' + c.name +
          ' <em>(' + c.range + ')</em></b>' +
        '<p>' + c.desc + '</p>' +
        (on ? '<span class="now">지금</span>' : '') + '</div>';
    }).join('') + '</div>' +
      '<p class="tr-phase-note">배지 = 그 단계 첫날 · 1차=초입, 2차=확정</p>';
  }

  function bindTrHistory(box, H) {
    if (!H || !H.length) return;
    var wrap = $$('.tr-hist-wrap', box)[0];
    if (!wrap) return;
    var tip = $$('.tr-hist-tip', wrap)[0];
    var svg = $$('.tr-hist', wrap)[0];
    if (!tip || !svg) return;
    var vw = parseFloat(String(svg.getAttribute('viewBox') || '').split(/\s+/)[2]) || 760;
    var vh = parseFloat(String(svg.getAttribute('viewBox') || '').split(/\s+/)[3]) || 232;
    // 여백은 그릴 때 쓴 값(data-*)을 그대로 읽어 온다 — 툴팁·기준선이 점과 어긋나지 않게.
    var pl = parseFloat(svg.getAttribute('data-pl'));
    var pr = parseFloat(svg.getAttribute('data-pr'));
    var pt = parseFloat(svg.getAttribute('data-pt'));
    var ih = parseFloat(svg.getAttribute('data-ih'));
    if (!isFinite(pl)) pl = vw < 500 ? 26 : 40;
    if (!isFinite(pr)) pr = vw < 500 ? 11 : 20;
    if (!isFinite(pt)) pt = 16;
    if (!isFinite(ih)) ih = vh - pt - 40;
    var iw = vw - pl - pr;
    var cross = $$('.trX', svg)[0], xdot = $$('.trXdot', svg)[0];
    var X = function (i) { return pl + (H.length > 1 ? iw * i / (H.length - 1) : iw / 2); };
    var Y = function (s) { return pt + ih * (1 - Math.max(0, Math.min(100, Number(s) || 0)) / 100); };
    var show = function (i) {
      var h = H[i];
      if (!h) return;
      var ty = Y(h.score) / vh * 100;
      tip.innerHTML = trHistTipHtml(h, i, H);
      tip.className = 'tr-hist-tip' + (ty < 34 ? ' below' : '');
      tip.hidden = false;
      if (cross) {
        cross.setAttribute('x1', X(i).toFixed(1));
        cross.setAttribute('x2', X(i).toFixed(1));
        cross.setAttribute('opacity', '1');
      }
      if (xdot) {
        xdot.setAttribute('cx', X(i).toFixed(1));
        xdot.setAttribute('cy', Y(h.score).toFixed(1));
        xdot.setAttribute('class', 'trXdot ' + trLv(h.level).cls);
        xdot.setAttribute('opacity', '1');
      }
      var wrapW = wrap.clientWidth || wrap.offsetWidth || 360;
      var tw = tip.offsetWidth || 180;
      var px = X(i) / vw * wrapW;
      var lx = Math.max(4, Math.min(wrapW - tw - 4, px - tw / 2));
      if (wrapW - tw - 4 < 4) lx = 4;
      tip.style.left = Math.round(lx) + 'px';
      tip.style.top = ty.toFixed(2) + '%';
    };
    var hide = function () {
      tip.hidden = true;
      if (cross) cross.setAttribute('opacity', '0');
      if (xdot) xdot.setAttribute('opacity', '0');
    };
    $$('[data-tr-hi]', wrap).forEach(function (r) {
      var i = Number(r.getAttribute('data-tr-hi'));
      r.addEventListener('mouseenter', function () { show(i); });
      r.addEventListener('click', function (e) { if (e && e.preventDefault) e.preventDefault(); show(i); });
      r.addEventListener('focus', function () { show(i); });
      r.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { if (e.preventDefault) e.preventDefault(); show(i); }
      });
    });
    // 마우스는 벗어나면 숨기고, 손가락(터치는 pointerType='touch')은 화면 밖을 눌렀을 때만 숨긴다.
    wrap.addEventListener('pointerleave', function (e) {
      if (!e || !e.pointerType || e.pointerType === 'mouse') hide();
    });
    if (!STATE.trTipOutside) {
      STATE.trTipOutside = true;
      document.addEventListener('pointerdown', function (e) {
        var w = document.querySelector('#reversalBody .tr-hist-wrap');
        if (!w || (e && w.contains(e.target))) return;
        var t = w.querySelector('.tr-hist-tip');
        if (t) t.hidden = true;
        var c = w.querySelector('.trX'), d = w.querySelector('.trXdot');
        if (c) c.setAttribute('opacity', '0');
        if (d) d.setAttribute('opacity', '0');
      }, true);
    }
  }

  /* ⑧ 오늘 장중 수급·점수 타임라인 — 평일 장중 갱신마다 한 칸씩 쌓이는 스냅샷 */
  function trItPct(v, d) {
    return (v === null || v === undefined) ? '—' : (v > 0 ? '+' : '') + fmt(v, d === undefined ? 2 : d) + '%';
  }

  function trIntradaySvg(pts) {
    var narrow = (window.innerWidth || 1280) < 700;
    var W = narrow ? 360 : 980, HH = narrow ? 170 : 210;
    var pl = narrow ? 26 : 38, pr = narrow ? 10 : 16, pt = 14, pb = narrow ? 22 : 26;
    var iw = W - pl - pr, ih = HH - pt - pb;
    var T0 = 9 * 60, T1 = 16 * 60;
    var X = function (m) { return pl + iw * Math.max(0, Math.min(1, (m - T0) / (T1 - T0))); };
    var Y = function (s) { return pt + ih * (1 - Math.max(0, Math.min(100, Number(s) || 0)) / 100); };
    var mins = function (t) {
      var m = String(t || '').match(/^(\d{2}):(\d{2})$/);
      return m ? Number(m[1]) * 60 + Number(m[2]) : T0;
    };
    var out = '';

    // 구간 띠 — 위에서 아래로 초록(67~100 안정) → 노랑(34~66 주의) → 빨강(0~33 경고)
    [[0, 33, 'lv2'], [33, 67, 'lv1'], [67, 100, 'lv0']].forEach(function (b) {
      var top = Y(b[1]), bot = Y(b[0]);
      out += '<rect class="it-band ' + b[2] + '" x="' + pl + '" y="' + top.toFixed(1) + '" width="' + iw +
        '" height="' + (bot - top).toFixed(1) + '"></rect>';
    });
    [0, 33, 67, 100].forEach(function (v) {
      out += '<line class="it-gl' + (v === 67 ? ' thr0' : (v === 33 ? ' thr2' : '')) + '" x1="' + pl + '" y1="' + Y(v).toFixed(1) +
        '" x2="' + (pl + iw) + '" y2="' + Y(v).toFixed(1) + '"></line>';
    });
    [[0, '0'], [33, '33'], [67, '67'], [100, '100']].forEach(function (t) {
      out += '<text class="it-ax" x="' + (pl - 4) + '" y="' + (Y(Number(t[0])) + 3).toFixed(1) +
        '" text-anchor="end">' + t[1] + '</text>';
    });

    // 시간축 — 매시 눈금(좀은 화면은 2시간 간격)
    var step = narrow ? 120 : 60;
    for (var m = T0; m <= T1; m += step) {
      out += '<line class="it-gl v" x1="' + X(m).toFixed(1) + '" y1="' + pt + '" x2="' + X(m).toFixed(1) +
        '" y2="' + (pt + ih) + '"></line>';
      out += '<text class="it-ax" x="' + X(m).toFixed(1) + '" y="' + (pt + ih + (narrow ? 14 : 16)) +
        '" text-anchor="middle">' + String(Math.floor(m / 60)).padStart(2, '0') + '시</text>';
    }

    if (pts.length > 1) {
      var line = pts.map(function (p) { return X(mins(p.time)).toFixed(1) + ',' + Y(p.score).toFixed(1); }).join(' ');
      out += '<polyline class="it-line" points="' + line + '"></polyline>';
    }
    var ln = pts.length - 1;
    pts.forEach(function (p, i) {
      var x = X(mins(p.time)), y = Y(p.score);
      out += '<circle class="it-dot ' + trLv(p.level).cls + '" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) +
        '" r="' + (i === ln ? (narrow ? 4.6 : 5) : (narrow ? 3 : 3.4)) + '"></circle>';
      if (i === ln) {
        var ly = y - (narrow ? 10 : 12);
        if (ly < pt + 9) ly = y + (narrow ? 16 : 18);
        var anchor = x > pl + iw - 46 ? 'end' : 'middle';
        out += '<text class="it-cur ' + trLv(p.level).cls + '" x="' + x.toFixed(1) + '" y="' + ly.toFixed(1) +
          '" text-anchor="' + anchor + '">' + p.score + '점 ' + p.time + '</text>';
      }
    });

    return '<svg class="it-chart" viewBox="0 0 ' + W + ' ' + HH + '" role="img" aria-label="오늘 ' +
      pts.length + '개 시각의 추세전환 점수·수급 타임라인">' + out + '</svg>';
  }

  function trIntradayCard(blk) {
    var T = blk.intraday_timeline || {};
    var pts = T.points || [];
    var last = T.last || (pts.length ? pts[pts.length - 1] : null);
    var cnt = pts.length;
    var day = T.date ? trMMDD(T.date) + ' (' + (T.weekday || trWeekday(T.date)) + ')' : '오늘';
    var tiles = [
      { k: '종합 점수', v: last ? (last.score + '점') : '—', c: last ? trLv(last.level).cls : '', s: last ? (last.label || '') : '' },
      { k: '외국인 현물', v: last ? trEok(last.foreign_spot) : '—', c: last ? cls(last.foreign_spot) : '', s: '억원' },
      { k: '비차익 순매수', v: last ? trEok(last.program_non_arb) : '—', c: last ? cls(last.program_non_arb) : '', s: '억원' },
      { k: 'ADR', v: (last && last.adr !== null && last.adr !== undefined) ? trNum(last.adr, 2) : '—', c: '', s: last && last.adr !== null && last.adr !== undefined ? (last.adr >= 1 ? '오른 종목이 더 많음' : '내린 종목이 더 많음') : '' }
    ];
    var tilesHtml = '<div class="tr-it-tiles">' + tiles.map(function (t) {
      return '<div class="tr-it-tile"><span class="k">' + t.k + '</span>' +
        '<b class="v ' + t.c + '">' + t.v + '</b>' +
        (t.s ? '<em class="' + t.c + '">' + t.s + '</em>' : '') + '</div>';
    }).join('') + '</div>';

    var deltaTxt = '';
    if (cnt >= 2 && T.delta !== null && T.delta !== undefined) {
      deltaTxt = (T.first ? T.first.time + ' ' + T.first.score + '점' : '') + ' → ' +
        (last ? last.time + ' ' + last.score + '점' : '') +
        ' <b class="' + (T.delta > 0 ? 'lv0' : (T.delta < 0 ? 'lv2' : '')) + '">(' +
        (T.delta > 0 ? '+' : '') + T.delta + '점)</b>';
    } else {
      deltaTxt = (last ? last.time + ' ' + last.score + '점 · ' + (last.label || '') + ' 스냅샷' : '아직 기록된 시각이 없습니다');
    }

    var tableHtml = cnt >= 2 ? '<div class="table-wrap tr-it-tablewrap"><table class="tr-it-table">' +
      '<thead><tr><th>시각</th><th>종합 점수</th><th>외국인 현물</th><th>비차익</th><th>ADR</th></tr></thead><tbody>' +
      pts.map(function (p) {
        return '<tr><td class="tm">' + p.time + '</td>' +
          '<td class="sc"><b class="' + trLv(p.level).cls + '">' + p.score + '</b>' +
            '<small>' + (p.label || '') + '</small></td>' +
          '<td class="num ' + cls(p.foreign_spot) + '">' + trEok(p.foreign_spot) + '</td>' +
          '<td class="num ' + cls(p.program_non_arb) + '">' + trEok(p.program_non_arb) + '</td>' +
          '<td class="num">' + ((p.adr === null || p.adr === undefined) ? '—' : trNum(p.adr, 2)) + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '';

    var notice = cnt < 3
      ? '<p class="tr-it-notice">⏳ 장중 30분 갱신마다 한 칸씩 쌓입니다 (지금 ' + cnt + '개 시각)</p>'
      : '';

    return '<article class="card tr-card tr-it-card">' +
      '<div class="tr-card-head"><h3>⏱️ 오늘 장중 수급·점수 타임라인 ' +
        '<small class="hint" style="margin:0">' + day + ' · ' + cnt + '개</small></h3>' +
        (last ? trBadge(last.level) : '') + '</div>' +
      '<p class="tr-it-sum">' + deltaTxt + '<em>· ' + (T.cadence || '') + ' · 08:30~16:00</em></p>' +
      (cnt >= 2 ? '<div class="tr-it-wrap">' + trIntradaySvg(pts) + '</div>' : '') +
      tilesHtml + tableHtml + notice +
      '<p class="tr-foot">' + (T.note || '') + '</p>' +
      '</article>';
  }

  /* ⑨ 과거 '경고' 신호 떴을 때 실제로 어떻게 됐을까 — 백테스트 검증 */
  function trBacktestCard(blk) {
    var B = blk.backtest || {};
    if (!B.available) {
      return '<article class="card tr-card tr-bt-card">' +
        '<div class="tr-card-head"><h3>📊 과거 ‘경고’ 신호 떴을 때 실제로 어떻게 됐을까?</h3></div>' +
        '<div class="tr-empty">' + (B.note || '검증 데이터를 만들지 못했습니다.') + '</div></article>';
    }
    var V = B.verdict || {};
    var h5 = B.h5 || {}, h10 = B.h10 || {}, b5 = B.base5 || {}, b10 = B.base10 || {};
    var per = B.period || {};
    var hit5 = (h5.hit === null || h5.hit === undefined) ? null : h5.hit;
    var stat = function (k, v, sub, c) {
      return '<div class="tr-bt-stat"><span class="k">' + k + '</span>' +
        '<b class="v ' + (c || '') + '">' + v + '</b>' +
        (sub ? '<em>' + sub + '</em>' : '') + '</div>';
    };
    var cls5 = (h5.avg > 0 ? 'up' : (h5.avg < 0 ? 'down' : ''));
    var statsHtml = '<div class="tr-bt-stats">' +
      stat('경고 사례', (B.cases || 0) + '건', '연속 경보 ' + (B.debounce || 5) + '거래일 중복 제외') +
      stat('+5일 하락 적중률', hit5 === null ? '—' : hit5 + '%',
        '아무 날 ' + (b5.hit === null || b5.hit === undefined ? '—' : b5.hit + '%'),
        (hit5 !== null && b5.hit !== null && hit5 > b5.hit) ? 'lv2' : '') +
      stat('+10일 하락 적중률', h10.hit === null || h10.hit === undefined ? '—' : h10.hit + '%',
        '아무 날 ' + (b10.hit === null || b10.hit === undefined ? '—' : b10.hit + '%'),
        (h10.hit !== null && h10.hit !== undefined && b10.hit !== null && b10.hit !== undefined && h10.hit > b10.hit) ? 'lv2' : '') +
      stat('+5일 평균 수익률', trItPct(h5.avg), '아무 날 ' + trItPct(b5.avg), cls5) +
      stat('10일 내 최대 낙폭 평균', trItPct(B.mdd_avg), '최악 ' + trItPct(B.mdd_worst), 'down') +
      stat('10일 내 -3% 조정', (B.shock && B.shock.rate !== null) ? B.shock.rate + '%' : '—',
        '아무 날 ' + ((B.shock && B.shock.base !== null) ? B.shock.base + '%' : '—')) +
      '</div>';

    var rows = (B.recent || []).map(function (c) {
      var open = c.open || (c.f5 === null && c.f10 === null);
      return '<tr><td class="dt">' + trMMDD(c.date) + ' <small>' + trWeekday(c.date) + '</small></td>' +
        '<td class="sc"><b class="lv2">' + c.score + '</b></td>' +
        (open ? '<td class="num open" colspan="3">진행 중 — +5·+10거래일 결과를 기다리는 중</td>' :
          '<td class="num ' + cls(c.f5) + '">' + trItPct(c.f5) + '</td>' +
          '<td class="num ' + cls(c.f10) + '">' + trItPct(c.f10) + '</td>' +
          '<td class="num ' + cls(c.mdd) + '">' + trItPct(c.mdd) + '</td>') + '</tr>';
    }).join('');
    var tableHtml = rows ? '<div class="tr-bt-tablewrap"><table class="tr-bt-table">' +
      '<thead><tr><th>경고일</th><th>점수</th><th>+5거래일</th><th>+10거래일</th><th>10일 최대 낙폭</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table></div>' : '';

    return '<article class="card tr-card tr-bt-card">' +
      '<div class="tr-card-head"><h3>📊 과거 ‘경고’ 신호 떴을 때 실제로 어떻게 됐을까? ' +
        '<small class="hint" style="margin:0">' + (B.index || '코스피') + ' · ' + (per.days || 0) + '거래일</small></h3>' +
        '<span class="tr-badge ' + (V.tag === 'good' ? 'lv2' : (V.tag === 'similar' ? 'lv1' : 'lv0')) + '">' +
          (V.label || '검증') + '</span></div>' +
      '<p class="tr-bt-line">' + (V.line || '') + '</p>' +
      statsHtml + tableHtml +
      '<p class="tr-foot">' + (B.method || '') + ' ' + (B.note || '') + '</p>' +
      '</article>';
  }

  /* ⑩ 외국인 고점 매도 전환(설거지·차익실현) 4대 전조 */
  function trTrapCard(blk) {
    var F = blk.foreign_trap || {};
    var items = F.items || [];
    if (!items.length) return '';
    var cnt = F.count || 0;
    var lv = F.level || 0;
    var tiles = items.map(function (x) {
      return '<div class="tr-tp-item ' + (x.hit ? 'on' : 'off') + ' lv' + lv + '">' +
        '<div class="tp-top"><i class="tp-dot" aria-hidden="true"></i>' +
          '<span class="tp-n">' + x.n + '</span>' +
          '<b class="tp-t">' + x.title + '</b>' +
          '<em class="tp-s">' + (x.hit ? '감지' : '없음') + '</em></div>' +
        '<div class="tp-v">' + (x.value || '—') + '</div>' +
        '<p class="tp-why">' + (x.why || '') + '</p>' +
      '</div>';
    }).join('');
    return '<article class="card tr-card tr-tp-card">' +
      '<div class="tr-card-head"><h3>🕵️ 외국인 고점 매도 전환 4대 전조 ' +
        '<small class="hint" style="margin:0">올려놓고 뒤에서 파는지</small></h3>' +
        '<span class="tr-badge lv' + lv + '">' + cnt + '/4 감지</span></div>' +
      '<p class="tr-tp-head lv' + lv + '">' + (F.headline || '') + '</p>' +
      '<div class="tr-tp-grid">' + tiles + '</div>' +
      '<p class="tr-foot">' + (F.note || '') + '</p>' +
      '</article>';
  }

  /* ⑥ 업종별 자금 이동 — 전면 투매 vs 업종 순환매 */
  function trSectorFlowCard(blk) {
    var S = blk.sector_flow || {};
    if (!S.available) {
      return '<article class="card tr-card"><div class="tr-card-head"><h3>🔄 업종별 자금 이동</h3></div>' +
        '<div class="tr-empty">' + (S.note || '업종 데이터를 받지 못했습니다.') + '</div></article>';
    }
    var total = S.total || 0;
    var uw = total ? S.up / total * 100 : 0;
    var dw = total ? S.down / total * 100 : 0;
    var lv = S.mode === 'selloff' ? 'lv2' : (S.mode === 'rotation' ? 'lv0' : (S.mode === 'rally' ? 'lv0' : 'lv1'));
    var row = function (x) {
      return '<li><b>' + x.name + '</b>' +
        '<span class="chg ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</span>' +
        '<small>' + (x.tag || '') + ' · 업종 비중 ' + trNum(x.weight_pct, 2) + '%' +
        (x.rising === undefined || x.rising === null ? '' : ' · 상승 ' + x.rising + '·하락 ' + x.falling) +
        '</small></li>';
    };
    return '<article class="card tr-card tr-sf-card">' +
      '<div class="tr-card-head"><h3>🔄 업종별 자금 이동 — 전면 투매 vs 순환매</h3>' +
        '<span class="tr-badge ' + lv + '">' + (S.title || '') + '</span></div>' +
      '<p class="tr-sf-line">' + (S.line || '') + '</p>' +
      '<div class="tr-sf-bar" aria-hidden="true">' +
        '<i class="u" style="width:' + uw.toFixed(1) + '%"></i>' +
        '<i class="d" style="width:' + dw.toFixed(1) + '%"></i>' +
      '</div>' +
      '<div class="tr-sf-legend">' +
        '<span><b class="up">상승 ' + (S.up || 0) + '개 업종</b> ' + uw.toFixed(1) + '%</span>' +
        '<span><b class="down">하락 ' + (S.down || 0) + '개 업종</b> ' + dw.toFixed(1) + '%</span>' +
        '<span>시총 가중 평균 <b class="' + cls(S.weighted_change) + '">' + pct(S.weighted_change) + '</b></span>' +
        '<span>상승 업종 몫 ' + trNum(S.up_weight_pct, 1) + '%</span>' +
      '</div>' +
      '<div class="tr-sf-cols">' +
        '<section><h4>상대적 강세·방어 Top 3</h4><ul class="tr-sf-list up">' +
          (S.strong || []).map(row).join('') + '</ul></section>' +
        '<section><h4>약세·이탈 Top 3</h4><ul class="tr-sf-list down">' +
          (S.weak || []).map(row).join('') + '</ul></section>' +
      '</div>' +
      '<p class="tr-foot">' + (S.note || '') + '</p>' +
      '</article>';
  }

  /* ⑦ 내 보유종목 위험 체크 + 행동 가이드 */
  var TR_PF_ORDER = { down: 0, turn: 1, soft: 2, up: 3, na: 4 };
  var TR_PF_GUIDE = {
    0: ['신규 매수는 나눠서 — 지수가 올라도 체력(ADR)과 수급이 같이 좋아지는지 확인하세요.',
        '보유종목의 목표가·손절가는 그대로 두고, 급등한 종목만 일부 익절을 검토하세요.',
        '해외 선물·VIX가 흔들리면 다음 갱신 때 이 화면의 등급 변화를 먼저 확인하세요.'],
    1: ['신규 매수는 절반만, 나머지는 수급이 돌아선 것을 확인한 뒤로 미루세요.',
        '보유종목 중 ‘전환 경계’ 종목은 손절선을 조금 올려 두고 지켜보세요.',
        '외국인 현물·비차익 매수 전환과 ADR 1.0 회복 여부를 확인하세요.'],
    2: ['신규 매수는 멈추고 현금 비중을 먼저 확보하세요.',
        '하락 전환 신호가 뜬 보유종목은 비중을 줄이거나 손절선을 반드시 지키세요.',
        '지수가 반등해도 수급(외국인·비차익)과 ADR이 돌아서기 전에는 추격 매수를 삼가세요.']
  };

  function trPfState(sg) {
    if (!sg) return { k: 'na', label: '차트 신호 없음' };
    if (sg.status === 'down') return { k: 'down', label: '하락 전환' };
    if (sg.status === 'up') return { k: 'up', label: '상승 전환' };
    if (sg.status === 'turn') return { k: 'turn', label: '전환 경계' };
    return (sg.st === 1) ? { k: 'up', label: '상승 유지' } : { k: 'soft', label: '하락 흐름 유지' };
  }

  function trHoldingsCard(blk) {
    var holds = (STATE.portfolio || []).filter(function (h) { return h && h.code; });
    var sig = blk.stock_signals || {};
    var g = blk.grade || {};
    var glv = g.level === undefined ? 0 : g.level;
    var guide = (TR_PF_GUIDE[glv] || TR_PF_GUIDE[0]).map(function (t, i) {
      return '<li><b>' + (i + 1) + '</b><span>' + t + '</span></li>';
    }).join('');
    var guideHtml = '<section class="tr-pf-guide">' +
      '<h4>지금(' + (g.label || '—') + ') 행동 가이드 <small>3줄 체크리스트</small></h4>' +
      '<ol class="tr-pf-checks">' + guide + '</ol></section>';

    if (!holds.length) {
      return '<article class="card tr-card tr-pf-card">' +
        '<div class="tr-card-head"><h3>🛡️ 내 보유종목 위험 체크</h3>' + trBadge(glv) + '</div>' +
        '<div class="tr-pf-grid">' +
          '<section><div class="tr-empty">보유종목 탭에서 종목을 등록하면 여기서 자동으로 점검합니다.<br>' +
            '등록한 종목이 최근 3봉 안에 하락 전환 신호를 내면 빨간 배지로 알려 드립니다.<br>' +
            '<button type="button" class="mini-btn tr-pf-go" data-goto-pf="1">보유종목 탭으로 이동 →</button>' +
          '</div></section>' + guideHtml +
        '</div></article>';
    }

    var items = holds.map(function (h) {
      var sg = sig[String(h.code)] || null;
      var st = trPfState(sg);
      var d5 = sg ? sg.chg5 : null;
      var reasons = sg && (sg.reasons || []).length ? sg.reasons.join(' · ') : '';
      if (!reasons) {
        reasons = sg ? (sg.note || (sg.status === 'hold'
          ? '최근 3봉 안에 전환 신호 없음 — 기존 추세가 이어지는 중' : '뚜렷한 전환 신호 없음'))
          : '이 플랫폼 유니버스에 일봉이 없어 차트 신호를 점검하지 못했습니다';
      }
      var hasChart = !!assetByCode(h.code);
      return {
        k: st.k, order: TR_PF_ORDER[st.k] || 9,
        html: '<div class="tr-pf-row st-' + st.k + (hasChart ? ' linkable' : '') + '"' +
          (hasChart ? ' role="button" tabindex="0" data-target="stock:' + h.code + '"' : '') +
          ' title="' + (hasChart ? h.name + ' 차트·시그널 보기' : h.name) + '">' +
          '<span class="nm">' + h.name + ' <small>' + h.code + ' · ' +
            (h.market === 'US' ? '미국' : '국내') + '</small></span>' +
          '<span class="st">' + st.label + '</span>' +
          '<span class="ch ' + cls(sg ? sg.change_pct : null) + '">' + pct(sg ? sg.change_pct : null) + '</span>' +
          '<span class="d5 ' + cls(d5) + '">5일 ' + pct(d5, 1) + '</span>' +
          '<span class="rs">' + reasons + '</span>' +
          '</div>'
      };
    });
    items.sort(function (a, b) { return a.order - b.order; });
    var rows = items.map(function (x) { return x.html; });
    var cnt = { down: 0, turn: 0, up: 0, soft: 0, na: 0 };
    holds.forEach(function (h) { cnt[trPfState(sig[String(h.code)]).k] += 1; });
    var downN = cnt.down;
    var badge = downN
      ? '<span class="tr-badge lv2">하락 전환 ' + downN + '종목</span>'
      : '<span class="tr-badge lv0">하락 전환 경고 없음</span>';
    var line = '보유 ' + holds.length + '종목 — 하락 전환 ' + downN + ' · 전환 경계 ' + cnt.turn +
      ' · 상승 유지·전환 ' + cnt.up + ' · 하락 흐름 ' + cnt.soft +
      (cnt.na ? ' · 차트 신호 없음 ' + cnt.na : '');
    var emptyNote = downN
      ? '하락 전환 = 최근 3봉 안에 차트가 꺾인 종목 · ④와 같은 기준'
      : '5일 등락률은 최근 5거래일 종가 기준';
    return '<article class="card tr-card tr-pf-card">' +
      '<div class="tr-card-head pf-head"><h3>🛡️ 내 보유종목 위험 체크 <small class="hint" style="margin:0">' +
        holds.length + '종목 전부 점검</small></h3>' + badge + '</div>' +
      '<div class="tr-pf-grid">' +
        '<section class="tr-pf-list">' +
          '<p class="tr-pf-line">' + line + '</p>' +
          '<div class="tr-pf-rows">' + rows.join('') + '</div>' +
      '<p class="tr-foot">' + (emptyNote || '5일 등락률은 최근 5거래일 종가 기준') + '</p>' +
        '</section>' + guideHtml +
      '</div></article>';
  }

  function renderReversal() {
    var box = $('#reversalBody');
    if (!box) return;
    var blk = (STATE.data || {}).trend_reversal;
    if (!blk || !blk.grade) {
      var sk = STATE.data
        ? '<div class="tr-empty">추세 전환 신호 데이터가 아직 없습니다. 다음 자동 갱신(1시간) 때 채워집니다 — ' +
          '지금 바로 보려면 ⟳ 새로고침을 눌러 주세요.</div>'
        : '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
      var ab = $('#trAlert');
      if (ab) ab.innerHTML = sk;
      box.innerHTML = sk;
      return;
    }
    renderReversalAlert(blk);
    renderRtLive();          // 실시간 연결 시 맨 위에 KIS 지수·수급 카드를 덧붙인다

    // ① 해외 선행 신호
    var L = blk.leading || {};
    var leadItems = (L.items || []).map(trLeadItemHtml).join('');
    var fx = L.fx;
    if (fx) {
      leadItems += trLeadItemHtml({
        key: 'USDKRW', name: fx.name || '원/달러 환율', symbol: 'KRW=X',
        value: fx.value, change: fx.change, change_pct: fx.change_pct, digits: 2,
        spark: fx.spark, note: fx.note, level: fx.level
      });
    }
    var leadHtml = '<article class="card tr-card">' +
      '<div class="tr-card-head"><h3>① 해외 선행 신호</h3>' + trBadge(L.level) + '</div>' +
      trDirLine(L.direction, '방향') +
      '<div class="tr-lead-grid">' + leadItems + '</div>' +
      '<p class="tr-foot"><b>VIX = 공포지수</b> (20 아래 평온 · 28 위 공포)' +
        (L.available !== undefined ? ' · 이번 갱신 ' + L.available + '/4개 확인' : '') +
      '</p></article>';

    // ② 수급 변곡 — 외국인 현물 × 선물 4조합 + 프로그램 차익/비차익
    var S = blk.supply || {};
    var supRows = (S.items || []).map(function (it) {
      return '<div class="tr-sup-row">' +
        '<span class="tr-sup-name">' + it.name + ' ' + trBadge(it.level) + '</span>' +
        '<span class="tr-sup-val ' + cls(it.value) + '">' +
          (it.unit === '계약' ? (it.value === null || it.value === undefined ? '—' : fmt(it.value, 0) + '계약')
                              : (it.value === null || it.value === undefined ? '—' : fmt(it.value, 0) + '억')) +
        '</span>' +
        '<span class="tr-sup-note">' + (it.note || '') + '</span>' +
        '</div>';
    }).join('');

    var combo = S.combo || {};
    var O = S.options || {};
    var oRead = O.read || O;
    var optWord = function (v, kind) {
      if (v === null || v === undefined || v === 0) return '중립';
      if (kind === 'call') return v > 0 ? '상방 베팅' : '상방 포기(순매도)';
      return v > 0 ? '하방 대비(순매수)' : '하방 낙관(순매도)';
    };
    var optHtml = '';
    if (O && O.available) {
      optHtml = '<div class="tr-opt ' + (O.tag || 'turn') + '">' +
        '<div class="tr-subhead"><h4>옵션 포지션 — 선물이 콜인지 풋인지</h4>' +
          '<small class="hint" style="margin:0">외국인 · 프리미엄 금액(억원)</small></div>' +
        '<div class="tr-opt-grid">' +
          '<div class="tr-opt-cell"><span class="k">콜옵션</span>' +
            '<b class="v ' + cls(O.call_eok) + '">' + trEok(O.call_eok) + '</b>' +
            '<span class="d">' + optWord(O.call_eok, 'call') + '</span></div>' +
          '<div class="tr-opt-cell"><span class="k">풋옵션</span>' +
            '<b class="v ' + cls(O.put_eok) + '">' + trEok(O.put_eok) + '</b>' +
            '<span class="d">' + optWord(O.put_eok, 'put') + '</span></div>' +
        '</div>' +
        '<p class="tr-opt-read ' + (O.tag || 'turn') + '"><b>' + (oRead.headline || '방향 확인 전') + '</b>' +
          (oRead.detail ? ' — ' + oRead.detail : '') + '</p>' +
        '<p class="tr-opt-src">선물은 계약 수(롱+/숏−), 옵션은 프리미엄 금액(억원)이라 크기 대신 방향만 비교하세요. ' +
          '출처: ' + (O.source || 'KB증권') + ' · 장중 잠정치</p>' +
      '</div>';
    }
    var flowHtml = trFlowHtml(S.series);
    var comboHtml = '<div class="tr-combo-grid">' + (combo.options || []).map(function (o) {
      var on = o.key === combo.current;
      return '<div class="tr-combo-chip lv' + o.lv + (on ? ' on' : '') + '">' +
        '<div class="cc-top"><span class="cc-pair">' + o.spot_label + ' · ' + o.fut_label + '</span>' +
          (on ? '<span class="cc-now">지금 여기</span>' : '') + '</div>' +
        '<b class="cc-title">' + o.icon + ' ' + o.title + '</b>' +
        (on ? '<p class="cc-desc">' + o.desc + '</p>' : '') +
        '</div>';
    }).join('') + '</div>';

    var ps = S.program_split || {};
    var progHtml = (ps.arb !== undefined || ps.non_arb !== undefined) ? '<div class="tr-prog">' +
        '<div class="tr-subhead"><h4>프로그램 매매 뜯어보기</h4><small class="hint" style="margin:0">코스피+코스닥 합계</small></div>' +
        '<div class="tr-prog-cols">' +
          '<div class="tr-prog-cell">' +
            '<span class="k">차익거래</span>' +
            '<b class="v ' + cls(ps.arb) + '">' + trEok(ps.arb) + '</b>' +
            '<p>기계적 단타(만기·괴리)</p>' +
          '</div>' +
          '<div class="tr-prog-cell core">' +
            '<span class="k">비차익거래 <em>핵심</em></span>' +
            '<b class="v ' + cls(ps.non_arb) + '">' + trEok(ps.non_arb) + '</b>' +
            '<p>큰손의 실제 주식 수급</p>' +
          '</div>' +
        '</div>' +
        (ps.line ? '<p class="tr-prog-line ' + trDirCls(ps.tag) + '">→ ' + ps.line + '</p>' : '') +
      '</div>' : '';

    var supHtml = '<article class="card tr-card">' +
      '<div class="tr-card-head"><h3>② 수급 변곡 — 외국인은 지금 어느 쪽?</h3>' + trBadge(S.level) + '</div>' +
      trDirLine(S.direction, '방향') +
      '<div class="tr-sup-grid">' +
        '<section class="tr-combo">' +
          '<div class="tr-subhead"><h4>외국인 현물 × 선물 4조합</h4>' +
            '<small class="hint" style="margin:0">강조된 칸이 오늘 상태</small></div>' +
          comboHtml +
        '</section>' +
        '<section class="tr-sup-nums">' +
          '<div class="tr-subhead"><h4>오늘 수급 숫자</h4>' +
            '<small class="hint" style="margin:0">' + fmtBizDate(S.asof) + ' · 선물=계약(롱+/숏−)</small></div>' +
          supRows +
        '</section>' +
      '</div>' +
      optHtml +
      flowHtml +
      progHtml +
      (combo.insight ? '<p class="tr-combo-why"><b>왜 이런 해석?</b> ' + combo.insight + '</p>' : '') +
      foldNote('수급 숫자 기준', S.headline || '') +
      '</article>';

    // ③ 시장 체력(ADR)
    var B = blk.breadth || {};
    var total = B.total || 0;
    var uw = total ? (B.up || 0) / total * 100 : 0;
    var dw = total ? (B.down || 0) / total * 100 : 0;
    var fw = Math.max(0, 100 - uw - dw);
    var breadthHtml = '<article class="card tr-card">' +
      '<div class="tr-card-head"><h3>③ 시장 체력 — 오르는 종목이 몇 개?</h3>' + trBadge(B.level) + '</div>' +
      trDirLine(B.direction, '방향') +
      '<div class="tr-adr-nums">' +
        '<div class="n up">' + (B.up || 0) + '<small>상승</small></div>' +
        '<div class="n flat">' + (B.flat || 0) + '<small>보합</small></div>' +
        '<div class="n down">' + (B.down || 0) + '<small>하락</small></div>' +
        '<div class="n adr">' + trNum(B.adr, 2) + '<small>ADR</small></div>' +
      '</div>' +
      '<div class="tr-adr-bar" aria-hidden="true">' +
        '<i class="u" style="width:' + uw.toFixed(1) + '%"></i>' +
        '<i class="f" style="width:' + fw.toFixed(1) + '%"></i>' +
        '<i class="d" style="width:' + dw.toFixed(1) + '%"></i>' +
      '</div>' +
      '<div class="tr-adr-legend"><span><b class="up">상승</b> ' + uw.toFixed(1) + '%</span>' +
        '<span><b class="down">하락</b> ' + dw.toFixed(1) + '%</span>' +
        '<span>코스피 ' + pct(B.index_pct) + '</span>' +
        '<span>중앙값 ' + pct(B.median_pct) + '</span>' +
        (B.markets ? Object.keys(B.markets).map(function (k) {
          var mk = B.markets[k] || {};
          return '<span>' + (k === 'KOSPI' ? '코스피' : '코스닥') + ' ' +
            (mk.rise + mk.upper) + '↑/' + (mk.fall + mk.lower) + '↓</span>';
        }).join('') : '') + '</div>' +
      '<p class="tr-adr-line">' + (B.summary || '') +
        (B.divergence === null || B.divergence === undefined ? '' :
          '<br>지수와 종목 중앙값의 괴리 ' + (B.divergence > 0 ? '+' : '') + fmt(B.divergence, 2) + '%p' +
          (B.divergence > 1 ? ' — 지수보다 체감이 나쁩니다.' : B.divergence < -1 ? ' — 지수보다 체감이 낫습니다.' : ' — 지수와 종목 흐름이 비슷합니다.')) +
      '</p>' +
      '<p class="tr-foot"><b>ADR = 오른 종목 수 ÷ 내린 종목 수</b> (1.0 = 반반) · 유니버스 ' +
        (B.total || 0) + '종목 · 중앙값 ' + pct(B.median_pct) + '</p>' +
      foldNote('집계 기준', B.note || '') +
      '</article>';

    // ④ 차트 전환 레이더
    var R = blk.radar || {};
    if (STATE.reversalTab !== 'catch') STATE.reversalTab = 'warn';
    var rows = (STATE.reversalTab === 'catch' ? R.catch : R.warn) || [];
    var listHtml = rows.length ? rows.map(function (s) {
      return '<div class="tr-name-row" role="button" tabindex="0" data-target="stock:' + s.code + '" ' +
        'title="' + s.name + ' 차트 보기">' +
        '<span class="nm">' + s.name + ' <small>' + s.code + ' · ' + trMarketLabel(s) + '</small></span>' +
        '<span class="ch ' + cls(s.change_pct) + '">' + pct(s.change_pct) + '</span>' +
        '<span class="dt">' + trShortDate(s.date) + '</span>' +
        '<span class="rs">' + (s.reasons || []).join(' · ') + '</span>' +
        '</div>';
    }).join('') : '<div class="tr-empty">최근 ' + (R.window || 3) + '봉 안에 ' +
      (STATE.reversalTab === 'catch' ? '상승 전환' : '하락 전환') + ' 신호가 잡힌 종목이 없습니다.</div>';
    var radarHtml = '<article class="card tr-card">' +
      '<div class="tr-card-head"><h3>④ 차트 추세 전환 종목 레이더</h3>' + trBadge(R.level) + '</div>' +
      trDirLine(R.direction, '방향') +
      '<div class="tr-radar-tabs" role="tablist" aria-label="전환 방향">' +
        '<button type="button" role="tab" class="tr-radar-tab' + (STATE.reversalTab === 'warn' ? ' on' : '') +
          '" aria-selected="' + (STATE.reversalTab === 'warn') + '" data-tr-tab="warn">하락 전환 경고' +
          '<span class="cnt">' + (R.warn_total || 0) + '</span></button>' +
        '<button type="button" role="tab" class="tr-radar-tab' + (STATE.reversalTab === 'catch' ? ' on' : '') +
          '" aria-selected="' + (STATE.reversalTab === 'catch') + '" data-tr-tab="catch">상승 전환 포착' +
          '<span class="cnt">' + (R.catch_total || 0) + '</span></button>' +
      '</div>' +
      '<div class="tr-names">' + listHtml + '</div>' +
      '<p class="tr-foot">최근 ' + (R.window || 3) + '봉 · 유니버스 ' + (R.scanned || 0) + '종목 중 ' +
        '하락 전환 ' + (R.warn_total || 0) + ' · 상승 전환 ' + (R.catch_total || 0) + '종목' +
        (rows.length < (STATE.reversalTab === 'catch' ? (R.catch_total || 0) : (R.warn_total || 0))
          ? ' · 상위 ' + rows.length + '종목만 표시' : '') +
        ' · 종목을 누르면 차트로 이동</p>' +
      '</article>';

    // ⑤ 뉴스·이슈 감성 — 주요 헤드라인의 호재/악재 키워드 순감성(0=악재 우위 ~ 100=호재 우위)
    var N = blk.news || {};
    var nc = N.counts || {};
    var nTot = nc.total || 0;
    var nPos = nc.pos || 0, nNeg = nc.neg || 0, nNeu = nc.neutral || (nTot - nPos - nNeg);
    var pc = function (v) { return nTot ? (v / nTot * 100).toFixed(1) : '0'; };
    var nwRows = (N.items || []).slice(0, 3).map(function (h) {
      var tag = h.tag === 'neg' ? '악재' : (h.tag === 'pos' ? '호재' : '중립');
      var k = h.tag === 'neg' ? 'neg' : (h.tag === 'pos' ? 'pos' : 'neu');
      return '<div class="tr-nw-row ' + k + '">' +
        '<span class="tag">' + tag + '</span>' +
        '<span class="t">' + (h.url
          ? '<a href="' + h.url + '" target="_blank" rel="noopener noreferrer">' + h.title + '</a>'
          : h.title) + '</span>' +
        '<span class="m">' + [h.source, String(h.time || h.date || '').trim()].filter(Boolean).join(' · ') + '</span>' +
        '</div>';
    }).join('');
    var newsHtml = '<article class="card tr-card tr-news-card">' +
      '<div class="tr-card-head"><h3>⑤ 뉴스·이슈 — 오늘 헤드라인은 어느 쪽?</h3>' + trBadge(N.level) + '</div>' +
      trDirLine(N.direction, '방향') +
      '<div class="tr-nw-top">' +
        '<div class="tr-nw-score ' + trLv(N.level).cls + '">' + (N.score === undefined || N.score === null ? '—' : N.score) +
          '<small>점 / 100</small></div>' +
        '<div class="tr-nw-counts">' +
          '<span class="pos">호재 <b>' + nPos + '</b></span>' +
          '<span class="neu">중립 <b>' + nNeu + '</b></span>' +
          '<span class="neg">악재 <b>' + nNeg + '</b></span>' +
          '<span class="tot">헤드라인 ' + nTot + '건</span>' +
        '</div>' +
      '</div>' +
      '<div class="tr-nw-bar" aria-hidden="true">' +
        '<i class="pos" style="width:' + pc(nPos) + '%"></i>' +
        '<i class="neu" style="width:' + pc(nNeu) + '%"></i>' +
        '<i class="neg" style="width:' + pc(nNeg) + '%"></i>' +
      '</div>' +
      (nwRows ? '<div class="tr-nw-list">' + nwRows + '</div>'
             : '<div class="tr-empty">' + (N.summary || '뉴스 데이터가 없습니다.') + '</div>') +
      '<p class="tr-foot"><b>0점 = 악재 우위 · 100점 = 호재 우위</b> · ' + (N.source || '') +
        (N.asof ? ' · ' + String(N.asof).replace(/-/g, '.') : '') +
        ' · 제목 키워드만 셈(문맥 오차 있음)</p>' +
      '</article>';

    // ⑤ 가이드 — 길게 풀어 쓴 설명은 'ⓘ 신호 읽는 법'으로 접어 둔다.
    var guide = (blk.guide || []).map(function (g) {
      return '<div class="tr-guide-item"><b>' + g.n + '. ' + g.title + '</b><p>' + g.desc + '</p></div>';
    }).join('');
    var guideHtml = guide ? foldNote('신호 읽는 법', '<div class="tr-guide-list">' + guide + '</div>') : '';
    // 용어는 한 곳에만 모아 둔다(카드마다 반복하지 않는다).
    var glossaryHtml = foldNote('용어 풀이',
      '<b>슈퍼트렌드</b> = 추세가 꺾일 때 선을 바꾸는 추세 추종 지표 · ' +
      '<b>VWAP</b> = 거래량까지 반영한 그날의 평균 매입 단가 · ' +
      '<b>MFI</b> = 자금흐름지수(가격과 자금이 반대로 움직이면 힘이 빠지는 신호) · ' +
      '<b>프로그램 차익</b> = 선물·현물 가격차를 노린 기계적 매매 · ' +
      '<b>비차익</b> = 큰손의 실제 주식 바스켓 매매 · 환율은 서울외환시장 종가 기준.');

    // ⑤ 일자별 추이 → 경보 바로 아래, ⑧ 오늘 장중 타임라인, ⑥ 업종 자금 이동, ⑦ 보유종목 체크,
    //   ⑨ 과거 경고 검증(백테스트), 가이드
    var histHtml = trHistoryCard(blk);
    var intradayHtml = trIntradayCard(blk);
    var trapHtml = trTrapCard(blk);
    var sectorHtml = trSectorFlowCard(blk);
    var pfHtml = trHoldingsCard(blk);
    var btHtml = trBacktestCard(blk);
    STATE.trNarrow = (window.innerWidth || 1280) < 700;

    box.innerHTML = histHtml + intradayHtml + trapHtml + leadHtml + supHtml + breadthHtml + radarHtml +
      newsHtml + sectorHtml + pfHtml + btHtml + glossaryHtml + guideHtml;

    bindTrHistory(box, blk.history || []);
    bindTrFlow(box, (blk.supply || {}).series || {});
    $$('[data-goto-pf]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        switchTab('portfolio');
      });
    });
    $$('[data-tr-tab]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.reversalTab = b.getAttribute('data-tr-tab');
        renderReversal();
      });
    });
    bindTargetCards(box);
  }

  /* ================================================================
     🎯 오늘의 종목 — ① 오늘 단타해도 되는 날? ② TOP 후보 ③ 시간대 전략·5대 철칙
     · 데이터는 수집기가 만든 daytrading 블록(점수·기준선·유형)을 그대로 씁니다.
     · 후보 카드를 누르면 차트·시그널 탭에서 그 종목 차트가 열립니다(data-target).
     ================================================================ */
  var DT_TONE = { go: 0, sel: 1, off: 2 };

  function dtPrice(v) {
    return (v === null || v === undefined) ? '—' : fmt(v, 0) + '원';
  }

  /* ================================================================
     🎯 오늘의 종목 — 장 상태(한국·미국) · 시총/거래대금 필터 · 장전 vs 다른 시각 비교
     ================================================================ */

  /* 한국 시간(KST)의 요일·시·분 — 기기 시간대와 무관하게 KST 로 본다. */
  function kstClockInfo() {
    var now = new Date();
    var t = new Date(now.getTime() + (now.getTimezoneOffset() + 540) * 60000);
    return { dow: t.getDay(), min: t.getHours() * 60 + t.getMinutes(), hh: t.getHours(), mm: t.getMinutes(),
      date: t.getFullYear() + '.' + pad2(t.getMonth() + 1) + '.' + pad2(t.getDate()),
      wd: ['일', '월', '화', '수', '목', '금', '토'][t.getDay()] };
  }

  /* 뉴욕 현지 시각·서머타임 오프셋(시간) — 서머타임이면 -4, 표준시면 -5. Intl 이 없으면 -5 로 본다. */
  function nyInfo() {
    var out = { min: null, dow: -1, offset: -5 };
    try {
      var parts = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short',
        hour: '2-digit', minute: '2-digit', hour12: false, timeZoneName: 'shortOffset' }).formatToParts(new Date());
      var o = {};
      parts.forEach(function (p) { o[p.type] = p.value; });
      var hh = Number(o.hour) % 24, mm = Number(o.minute);
      if (isFinite(hh) && isFinite(mm)) { out.min = hh * 60 + mm; }
      var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(o.weekday);
      if (wd >= 0) out.dow = wd;
      var m = /GMT([+-]\d{1,2})(?::?(\d{2}))?/.exec(o.timeZoneName || '');
      if (m) {
        var h = Number(m[1]), mi = m[2] ? Number(m[2]) / 60 : 0;
        out.offset = h < 0 ? h - mi : h + mi;
      }
    } catch (e) {}
    if (out.min === null) {
      /* Intl 이 없을 때의 폴백 — 한국시간에서 14시간(표준시)을 빼 뉴욕 시각을 어림한다. */
      var k0 = kstClockInfo();
      out.min = ((k0.min - 840) % 1440 + 1440) % 1440;
      out.dow = k0.dow;
      out.offset = -5;
    }
    return out;
  }

  /* 세션 구간(min 단위, 자정을 넘으면 to 가 from 보다 작음) 안의 위치를 찾는다. */
  function dtSegHit(segs, min) {
    for (var i = 0; i < segs.length; i++) {
      var s = segs[i], f = s.from, t = s.to;
      if (t <= f) t += 1440;
      for (var k = 0; k < 2; k++) {
        var m = min + k * 1440;
        if (m >= f && m < t) return { seg: s, left: t - m };
      }
    }
    return null;
  }

  function dtMins(v) { return pad2(Math.floor(v / 60) % 24) + ':' + pad2(v % 60); }

  /* 한국: 동시호가 08:30~09:00 · 정규 09:00~15:30 · 시간외 단일가 15:30~18:00 (평일) */
  var DT_KR_SEGS = [
    { key: 'pre', label: '동시호가', from: 8 * 60 + 30, to: 9 * 60 },
    { key: 'open', label: '정규장', from: 9 * 60, to: 15 * 60 + 30 },
    { key: 'after', label: '시간외', from: 15 * 60 + 30, to: 18 * 60 }
  ];
  /* 미국(현지 시각 기준): 프리마켓 04:00~09:30 · 정규 09:30~16:00 · 애프터 16:00~20:00 */
  var DT_US_SEGS = [
    { key: 'pre', label: '프리마켓', from: 4 * 60, to: 9 * 60 + 30 },
    { key: 'open', label: '정규장', from: 9 * 60 + 30, to: 16 * 60 },
    { key: 'after', label: '애프터', from: 16 * 60, to: 20 * 60 }
  ];

  function dtSegsToKst(segs, nyOff) {
    var shift = 540 - Math.round(nyOff * 60);      // ET 분 + shift = KST 분
    return segs.map(function (s) {
      return { key: s.key, label: s.label,
        from: ((s.from + shift) % 1440 + 1440) % 1440, to: ((s.to + shift) % 1440 + 1440) % 1440 };
    });
  }

  function dtHoursTrack(segs, nowMin) {
    var parts = [];
    segs.forEach(function (s) {
      var f = s.from, t = s.to;
      if (t <= f) { parts.push({ from: f, to: 1440, key: s.key }); parts.push({ from: 0, to: t, key: s.key }); }
      else parts.push({ from: f, to: t, key: s.key });
    });
    return '<span class="dth-track">' + parts.map(function (p) {
      return '<i class="dth-seg ' + p.key + '" style="left:' + (p.from / 1440 * 100).toFixed(2) + '%;width:' +
        ((p.to - p.from) / 1440 * 100).toFixed(2) + '%"></i>';
    }).join('') + '<i class="dth-now" style="left:' + (nowMin / 1440 * 100).toFixed(2) + '%"></i></span>' +
      '<span class="dth-ticks"><em>00</em><em>06</em><em>12</em><em>18</em><em>24</em></span>';
  }

  function dtMarketCard() {
    var k = kstClockInfo();
    var ny = nyInfo();
    var weekendKr = k.dow === 0 || k.dow === 6;
    var krHit = weekendKr ? null : dtSegHit(DT_KR_SEGS, k.min);
    var krState, krNote;
    if (weekendKr) { krState = { k: 'closed', t: '주말 휴장' }; krNote = '다음 거래일(월) 08:30 동시호가부터 다시 열립니다.'; }
    else if (krHit) {
      krState = krHit.seg.key === 'open' ? { k: 'open', t: '정규장 진행 중' }
        : (krHit.seg.key === 'pre' ? { k: 'pre', t: '장전 동시호가' } : { k: 'after', t: '시간외 단일가' });
      krNote = krHit.seg.label + ' 종료까지 ' + Math.floor(krHit.left / 60) + '시간 ' + (krHit.left % 60) + '분';
    } else {
      var next = DT_KR_SEGS[0].from - k.min;
      if (next <= 0) next += 1440;
      krState = { k: 'closed', t: '장 마감' };
      krNote = '개장(08:30 동시호가)까지 ' + Math.floor(next / 60) + '시간 ' + (next % 60) + '분';
    }
    var weekendUs = ny.dow === 0 || ny.dow === 6 || ny.dow < 0;
    var usHit = weekendUs ? null : dtSegHit(DT_US_SEGS, ny.min === null ? 0 : ny.min);
    var usState;
    if (weekendUs) usState = { k: 'closed', t: '주말 휴장' };
    else if (usHit) {
      usState = usHit.seg.key === 'open' ? { k: 'open', t: '정규장 진행 중' }
        : (usHit.seg.key === 'pre' ? { k: 'pre', t: '프리마켓' } : { k: 'after', t: '애프터마켓' });
    } else {
      var nextUs = DT_US_SEGS[0].from - (ny.min === null ? 0 : ny.min);
      if (nextUs <= 0) nextUs += 1440;
      usState = { k: 'closed', t: '장 마감' };
    }
    var usKst = dtSegsToKst(DT_US_SEGS, ny.offset);
    var usLabel = usKst.map(function (s) { return s.label + ' ' + dtMins(s.from) + '~' + dtMins(s.to); }).join(' · ');
    var dst = ny.offset === -4;
    var usNote = (dst ? '서머타임 기간 — 한국시간 기준이 이렇게 1시간 앞당겨집니다. ' : '표준시 기간 기준입니다(서머타임에는 1시간 앞당김). ') +
      '정규장 마감 뒤에는 한국시간 새벽에 애프터마켓·다음 거래일 프리마켓이 이어집니다.';

    return '<article class="card dt-hours">' +
      '<div class="dt-hours-head"><h3>🕒 지금 어느 장이 열려 있나</h3>' +
        '<span>한국시간 ' + k.date + ' (' + k.wd + ') ' + pad2(k.hh) + ':' + pad2(k.mm) + '</span></div>' +
      '<div class="dt-hours-grid">' +
        '<div class="dth-box ' + krState.k + '">' +
          '<div class="dth-top"><b>🇰🇷 한국</b><span class="dth-state ' + krState.k + '">' + krState.t + '</span></div>' +
          '<div class="dth-time">정규 09:00~15:30 · 동시호가 08:30~09:00 · 시간외 15:30~18:00 (KST)</div>' +
          dtHoursTrack(DT_KR_SEGS, k.min) +
          '<p class="dth-note">' + escHtml(krNote) + '</p></div>' +
        '<div class="dth-box ' + usState.k + '">' +
          '<div class="dth-top"><b>🇺🇸 미국</b><span class="dth-state ' + usState.k + '">' + usState.t + '</span></div>' +
          '<div class="dth-time">' + escHtml(usLabel) + ' (KST · ' + (dst ? '서머타임' : '표준시') + ')</div>' +
          dtHoursTrack(usKst, k.min) +
          '<p class="dth-note">' + escHtml(usNote) + '</p></div>' +
      '</div>' +
      '<p class="dt-hours-foot">가격은 한국 정규장 종목 기준(확정 일불·장중이면 장중 봉)이고, 실시간 연결을 하면 장중 현재가를 20초마다 받아 옵니다. ' +
        '미국장 추천은 별도 목록을 만들지 않고 이 화면에서는 장 시간만 안내합니다.</p>' +
      '</article>';
  }

  /* 시총·거래대금 필터 */
  var DT_CAP = [
    { key: 'all', label: '전체' },
    { key: 'cap3000', label: '시총 3,000억+' },
    { key: 'cap10000', label: '시총 1조+' },
    { key: 'val1000', label: '거래대금 1,000억+' }
  ];
  function dtCapOf(p) {
    var v = numOrNull(p && p.market_cap);
    if (v === null) { var s = stockByCode((p || {}).code); v = s ? numOrNull(s.market_cap) : null; }
    return v;
  }
  function dtCapPass(p, key) {
    if (!key || key === 'all') return true;
    var cap = dtCapOf(p), val = numOrNull(p && p.value_eok);
    if (key === 'cap3000') return cap !== null && cap >= 3e11;
    if (key === 'cap10000') return cap !== null && cap >= 1e12;
    if (key === 'val1000') return val !== null && val >= 1000;
    return true;
  }

  /* 장전(08:30 첫 수집) 스냅샷 — 데이터에 있으면 그것, 없으면 이 기기에서 오늘 처음 본 순간을 남긴다. */
  function dtPreSnap() {
    var blk = (STATE.data || {}).daytrading || {};
    var pre = blk.pre || null;
    if (pre && (pre.picks || []).length) return pre;
    var key = 'si-dt-pre-' + todayKstStr();
    try {
      var raw = localStorage.getItem(key);
      if (raw) {
        var o = JSON.parse(raw);
        if (o && (o.picks || []).length) return o;
      }
      var snap = { at: new Date().toISOString(), asof: blk.asof || '', device: true,
        env: (blk.env || {}).label || '',
        picks: (blk.picks || []).map(function (p) {
          return { code: p.code, name: p.name, rank: p.rank, score: p.score, price: p.price,
            change_pct: p.change_pct, type: p.type, type_key: p.type_key };
        }) };
      if (snap.picks.length) localStorage.setItem(key, JSON.stringify(snap));
      return snap;
    } catch (e) { return null; }
  }

  function dtPreClock(pre) {
    var st = fmtStampKST(pre && pre.at) || '';
    var m = /(\d{2}:\d{2})$/.exec(st);
    if (m) return m[1];
    if (pre && pre.at) {
      var mm = /T(\d{2}:\d{2})/.exec(String(pre.at));
      if (mm) return mm[1];
    }
    return '—';
  }

  function dtPreCard(blk) {
    var pre = dtPreSnap();
    if (!pre || !(pre.picks || []).length || !(blk.picks || []).length) return '';
    var nowClock = (blk.generated_at || '').slice(11, 16) || rtClock().slice(0, 5);
    var preClock = dtPreClock(pre);
    var curMap = {}, preMap = {};
    (blk.picks || []).forEach(function (p) { curMap[String(p.code)] = p; });
    (pre.picks || []).forEach(function (p) { preMap[String(p.code)] = p; });
    var codes = [];
    (blk.picks || []).forEach(function (p) { if (codes.indexOf(String(p.code)) < 0) codes.push(String(p.code)); });
    (pre.picks || []).forEach(function (p) { if (codes.indexOf(String(p.code)) < 0) codes.push(String(p.code)); });
    var rows = codes.map(function (code) {
      var c = curMap[code], b = preMap[code];
      var move = (c && b) ? ((b.rank || 0) - (c.rank || 0)) : null;
      var tag = !b ? '<span class="dtp-tag new">새</span>'
        : (!c ? '<span class="dtp-tag out">빠짐</span>' : '');
      var rankTxt = '<em>' + (b ? (b.rank || '—') + '위' : '—') + '</em> → <b>' + (c ? (c.rank || '—') + '위' : '—') + '</b>';
      var pNow = c && numOrNull(c.price), pPre = b && numOrNull(b.price);
      var since = (pNow !== null && pPre) ? (pNow / pPre - 1) * 100 : null;
      var arrowTxt = move === null ? '' : (move > 0 ? '▲' + move : (move < 0 ? '▼' + Math.abs(move) : '–'));
      return '<div class="dtp-row' + (!c ? ' out' : (!b ? ' new' : '')) + '">' +
        '<span class="dtp-name">' + escHtml((c || b).name) + ' <small>' + escHtml(code) + '</small></span>' +
        '<span class="dtp-rank">' + rankTxt + '</span>' +
        '<span class="dtp-move ' + (tag ? (!b ? 'new' : 'out') : (move > 0 ? 'up' : (move < 0 ? 'down' : ''))) + '">' +
          (tag || arrowTxt) + '</span>' +
        '<span class="dtp-since ' + cls(since) + '">' + (since === null ? '—' : signed(since, 2) + '%') + '</span>' +
        '</div>';
    }).join('');
    var keep = 0, add = 0, drop = 0;
    codes.forEach(function (code) {
      if (curMap[code] && preMap[code]) keep++;
      else if (curMap[code]) add++;
      else drop++;
    });
    var preEnv = pre.env || '';
    var nowEnv = (blk.env || {}).label || '';
    return '<article class="card dt-pre">' +
      '<div class="dt-card-head"><h3>🔁 장전 ' + escHtml(preClock) + ' → 지금 ' + escHtml(nowClock) + ' 추천 비교</h3>' +
        '<small>' + (pre.device ? '이 기기에서 오늘 처음 본 순간' : '당일 첫 수집 스냅샷') +
        ' · 순위가 올라간 종목(▲)은 그사이 수급이 붙은 후보입니다</small></div>' +
      '<div class="dtp-sum">' +
        '<span><em>유지</em><b>' + keep + '</b></span>' +
        '<span class="new"><em>새 진입</em><b>' + add + '</b></span>' +
        '<span class="out"><em>빠짐</em><b>' + drop + '</b></span>' +
        '<span class="env"><em>난이도</em><b>' + (preEnv && preEnv !== nowEnv
          ? escHtml(preEnv) + ' → ' : '') + escHtml(nowEnv || preEnv || '—') + '</b></span>' +
      '</div>' +
      '<details class="dtp-fold"><summary>종목별 순위 변화 ' + codes.length + '개 펼쳐 보기</summary>' +
      '<div class="dtp-head"><span>종목</span><span>순위(그때 → 지금)</span><span>변화</span><span>그때 대비</span></div>' +
      '<div class="dtp-list">' + rows + '</div></details>' +
      foldNote('비교 기준',
        '장전 스냅샷은 평일 08:30 첫 수집(장 시작 전 확정 일불 기준)의 후보 목록이고, ' +
        '지금 목록은 가장 최근 수집(장중이면 30분마다)의 후보입니다. 선정 조건(거래대금 100억 이상·상한가/투매 제외·점수 50점 이상)은 같지만 ' +
        '거래대금과 거래량 배수가 장중에 커지면 새 종목이 들어오고 빠집니다. 그때 대비 %는 두 시점의 현재가 차이입니다.' +
        (pre.device ? ' 데이터에 장전 스냅샷이 없는 날은 이 기기에서 처음 본 순간을 저장해 비교합니다.' : '')) +
      '</article>';
  }

  function dtEnvCard(blk) {    var e = blk.env || {};
    var lv = DT_TONE[e.key] === undefined ? 1 : DT_TONE[e.key];
    var lights = '<div class="dt-lights" aria-hidden="true"><i class="ok"></i><i class="warn"></i><i class="off"></i></div>';
    var ev = (e.evidence || []).map(function (x) {
      return '<span class="dt-ev ' + (x.tone || 'warn') + '"><em>' + escHtml(x.k) + '</em><b>' +
        escHtml(x.v) + '</b></span>';
    }).join('');
    var checks = (e.checks || []).map(function (t) {
      return '<li>' + escHtml(t) + '</li>';
    }).join('');
    return '<article class="dt-env lv' + lv + '">' +
      '<div class="dt-env-top">' +
        lights +
        '<div class="dt-lamp"><em>오늘 단타해도 되는 날?</em><b>' + escHtml(e.label || '—') + '</b></div>' +
        '<div class="dt-env-guide">' +
          '<span><em>권장 매매 비중</em><b>' + escHtml(e.size || '—') + '</b></span>' +
          '<span><em>손절폭</em><b>' + escHtml(e.stop || '—') + '</b></span>' +
        '</div>' +
      '</div>' +
      '<p class="dt-env-comment">' + escHtml(e.comment || '') + '</p>' +
      (ev ? '<div class="dt-env-ev">' + ev + '</div>' : '') +
      (checks ? foldNote('오늘 행동 지침', '<ul class="dt-env-checks">' + checks + '</ul>') : '') +
      foldNote('기준·한계', '기준 ' + fmtBizDate(blk.asof) + ' · ' + escHtml(blk.basis || '')) +
    '</article>';
  }

  function dtPickRow(p) {
    var parts = p.parts || {};
    var live = rtVal('stock:' + p.code);
    var px = live ? live.price : p.price;
    var chgPct = live ? live.change_pct : p.change_pct;
    var valueEok = (live && live.value_eok !== null && live.value_eok !== undefined) ? live.value_eok : p.value_eok;
    var cap = dtCapOf(p);
    var tip = '점수 근거 — 유동성 ' + (parts.liquidity || 0) + ' · 거래량 ' + (parts.volume || 0) +
      ' · 자리 ' + (parts.place || 0) + ' · 리스크 ' + (parts.risk || 0) + '/100';
    var badge = p.is_etf ? '<span class="dt-etf">ETF</span>' : '';
    return '<div class="dt-row" data-target="stock:' + escHtml(p.code) + '" role="button" tabindex="0" ' +
        'aria-label="' + escHtml(p.name) + ' 차트 열기" title="' + escHtml(tip) + '">' +
      '<div class="dt-rank">' + (p.rank || '') + '</div>' +
      '<div class="dt-main">' +
        '<div class="dt-name">' +
          '<b>' + escHtml(p.name) + '</b>' +
          '<small>' + escHtml(p.code || '') + '</small>' + badge + ' ' + ptHoldBadge(p.code, true) +
          '<span class="dt-badge t-' + escHtml(p.type_key) + '">' + escHtml(p.type) + '</span>' +
        '</div>' +
        '<div class="dt-nums">' +
          '<span class="px">' + dtPrice(px) + '</span>' +
          '<span class="' + cls(chgPct) + '">' + pct(chgPct, 2) + '</span>' +
          '<span>거래대금 <b>' + fmt(valueEok, 0) + '억</b></span>' +
          (cap !== null ? '<span>시총 <b>' + capFmt(cap) + '</b></span>' : '') +
          '<span>거래량 <b>' + fmt(p.volume_ratio, 2) + '배</b></span>' +
          rtTag('stock:' + p.code) +
        '</div>' +
        '<div class="dt-plan">' +
          '<span class="entry"><em>진입 참고</em><b>' + dtPrice(p.entry) + '</b></span>' +
          '<span class="stop"><em>손절</em><b>' + dtPrice(p.stop) + '</b></span>' +
          '<span class="target"><em>목표</em><b>' + dtPrice(p.target_low) +
            (p.target_high && p.target_high !== p.target_low ? '~' + fmt(p.target_high, 0) + '원' : '') + '</b></span>' +
        '</div>' +
        '<p class="dt-why">' + escHtml(p.reason || '') + '</p>' +
      '</div>' +
      '<div class="dt-score"><b>' + fmt(p.score, 1) + '</b><small>점</small></div>' +
    '</div>';
  }

  function dtPicksCard(blk) {
    var picks = blk.picks || [];
    var types = blk.types || [];
    var cur = STATE.dtFilter || 'all';
    var capKey = STATE.dtCap || 'all';
    var chips = types.map(function (t) {
      var n = picks.filter(function (p) {
        return (t.key === 'all' || p.type_key === t.key) && dtCapPass(p, capKey);
      }).length;
      return '<button type="button" class="dt-filter' + (t.key === cur ? ' on' : '') +
        '" data-dt-filter="' + escHtml(t.key) + '" aria-pressed="' + (t.key === cur ? 'true' : 'false') + '">' +
        escHtml(t.label) + ' <b>' + n + '</b></button>';
    }).join('');
    var capChips = DT_CAP.map(function (c) {
      var n = picks.filter(function (p) {
        return (cur === 'all' || p.type_key === cur) && dtCapPass(p, c.key);
      }).length;
      return '<button type="button" class="dt-cap' + (c.key === capKey ? ' on' : '') +
        '" data-dt-cap="' + c.key + '" aria-pressed="' + (c.key === capKey ? 'true' : 'false') + '">' +
        escHtml(c.label) + ' <b>' + n + '</b></button>';
    }).join('');
    var rows = picks.filter(function (p) {
      return (cur === 'all' || p.type_key === cur) && dtCapPass(p, capKey);
    });
    var list = rows.length
      ? rows.map(dtPickRow).join('')
      : '<p class="dt-empty">이 조건에 맞는 후보가 오늘은 없습니다. 유형이나 시총·거래대금 필터를 바꿔 보세요.</p>';
    var capLabel = (DT_CAP.filter(function (c) { return c.key === capKey; })[0] || {}).label || '전체';
    return '<article class="card dt-card">' +
      '<div class="dt-card-head"><h3>② 오늘의 종목 TOP 후보</h3>' +
        '<small>점수 높은 순 · 누르면 차트' +
        (rtOn() ? ' · 현재가·등락률·거래대금은 KIS 실시간' : '') +
        (blk.universe && blk.universe.kr_total
          ? ' · 국내 ' + blk.universe.kr_total + '종목 중 ' + (blk.universe.candidates || 0) + '통과'
          : '') + '</small></div>' +
      '<div class="dt-filters">' + chips + '</div>' +
      '<div class="dt-cap-row"><span class="dt-cap-lab">시총·거래대금</span><div class="dt-cap-chips">' + capChips + '</div>' +
        '<span class="dt-cap-sum">' + escHtml(capLabel) + ' · <b>' + rows.length + '</b> / ' + picks.length + '종</span></div>' +
      '<div class="dt-list">' + list + '</div>' +
      foldNote('점수 기준·공략 유형',
        (blk.score_rule ? '<p><b>점수</b> — ' + escHtml(blk.score_rule.note || '') + '</p>' : '') +
        (blk.type_note ? ['breakout', 'vwap', 'rebound'].map(function (k) {
          var lbl = null;
          (blk.types || []).forEach(function (t) { if (t.key === k) lbl = t.label; });
          return '<p><b>' + escHtml(lbl || k) + '</b> — ' + escHtml((blk.type_note || {})[k] || '') + '</p>';
        }).join('') : '') +
        '<p>목표 = 현재가(눌림목은 VWAP) +3~5%, 손절 = -2% 또는 VWAP 이탈.</p>' +
        '<p><b>시총·거래대금 필터</b> — 소형주·저유동성 노이즈를 걸러냅니다. 시총은 수집한 시가총액, ' +
        '거래대금은 당일 거래대금(종가×거래량) 기준입니다.</p>') +
    '</article>';
  }

  function dtGuideCard(blk) {
    var sessions = (blk.sessions || []).map(function (s) {
      return '<div class="dt-session ' + escHtml(s.tone || 'rest') + '" title="' + escHtml(s.care || '') + '">' +
        '<span class="dt-time">' + escHtml(s.time) + '</span>' +
        '<b>' + escHtml(s.title) + '</b>' +
        '<p class="act">' + escHtml(s.act) + '</p>' +
        (s.watch ? '<p class="watch">👀 ' + escHtml(s.watch) + '</p>' : '') +
      '</div>';
    }).join('');
    var rules = (blk.rules || []).map(function (r) {
      return '<li><b>' + escHtml(r.n) + '. ' + escHtml(r.title) + '</b><p>' + escHtml(r.desc) + '</p></li>';
    }).join('');
    var careLines = (blk.sessions || []).filter(function (s) { return s.care; }).map(function (s) {
      return '<li><b>' + escHtml(s.time) + '</b> — ' + escHtml(s.care) + '</li>';
    }).join('');
    return '<article class="card dt-card">' +
      '<div class="dt-card-head"><h3>③ 장 시간대별 단타 전략</h3></div>' +
      '<div class="dt-sessions">' + sessions + '</div>' +
      (rules || careLines ? foldNote('5대 철칙·시간대 주의',
        (rules ? '<ol class="dt-rules">' + rules + '</ol>' : '') +
        (careLines ? '<ul class="dt-cares">' + careLines + '</ul>' : '')) : '') +
    '</article>';
  }

  function renderDayTrading() {
    var envBox = $('#dtEnv'), pickBox = $('#dtPicks'), guideBox = $('#dtGuide');
    if (!envBox || !pickBox || !guideBox) return;
    var blk = (STATE.data || {}).daytrading;
    if (!blk || !blk.env) {
      var msg = STATE.data
        ? '<div class="tr-empty">오늘의 종목 데이터가 아직 없습니다. 다음 자동 갱신 때 채워집니다 — ' +
          '지금 바로 보려면 ⟳ 새로고침을 눌러 주세요.</div>'
        : '<div class="skeleton">데이터 불러오는 중 <span class="loading-dot"></span></div>';
      envBox.innerHTML = msg;
      pickBox.innerHTML = '';
      guideBox.innerHTML = '';
      return;
    }
    envBox.innerHTML = dtMarketCard() + dtEnvCard(blk);
    pickBox.innerHTML = dtPreCard(blk) + dtPicksCard(blk);
    guideBox.innerHTML = dtGuideCard(blk);
    $$('[data-dt-filter]', pickBox).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.dtFilter = b.getAttribute('data-dt-filter');
        renderDayTrading();
      });
    });
    $$('[data-dt-cap]', pickBox).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.dtCap = b.getAttribute('data-dt-cap');
        renderDayTrading();
      });
    });
    bindTargetCards(pickBox);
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
    if (s) return { kind: 'stock', obj: s, name: s.name, code: s.code,
                 currency: s.market === 'US' ? 'USD' : 'KRW',
                 lastBar: (s.candles || {}).last_bar || null };
    // 수집 데이터에 일봉이 없는 ETF — 즉석 조회로 만든 임시 객체(있으면)를 그대로 쓴다.
    var x = etfStockOf(t.key);
    if (x) return { kind: 'stock', obj: x, name: x.name, code: x.code, currency: 'KRW',
                 lastBar: (x.candles || {}).last_bar || null };
    return null;
  }

  function fmtLevel(v, cur, isIndex) {
    if (v === null || v === undefined) return '—';
    if (isIndex) return fmt(v, 2);
    if (cur === 'USD') return '$' + fmt(v, v >= 1000 ? 1 : 2);
    return fmt(v, 0) + '원';
  }

  /* ================================================================
     차트·시그널 — "매수 / 중립 / 매도" 3단계로 쉽게 읽기
     · 맨 위: 5초 결론(신호등) → 사고팔 가격 → 차트 → 근거 순서
     · 전문 용어는 쉬운 말로 풀고, 어려운 숫자는 <details>에 접어 둔다
     ================================================================ */
  var TRI = { buy: '매수', neutral: '중립', sell: '매도' };
  var TRI_SUB = {
    'strong-buy': '적극 매수 고려', 'buy': '분할 매수 권장', 'neutral': '방향성 확인 후 진입',
    'sell': '분할 익절·비중 축소', 'strong-sell': '리스크 관리 우선'
  };
  var TRI_HEAD = {
    buy: '지금은 살 만한 자리예요',
    neutral: '지금은 지켜볼 자리예요',
    sell: '지금은 팔거나 비중을 줄일 자리예요'
  };

  function triOfGrade(g) { return g >= 4 ? 'buy' : (g === 3 ? 'neutral' : 'sell'); }
  function triOfScore(s) { return s >= 0.25 ? 'buy' : (s <= -0.25 ? 'sell' : 'neutral'); }
  function triOfIndex(s) { return s >= 15 ? 'buy' : (s > -15 ? 'neutral' : 'sell'); }

  function triPill(kind, text, size) {
    return '<span class="tri ' + kind + (size ? ' ' + size : '') + '">' +
      (text === null || text === undefined ? TRI[kind] : text) + '</span>';
  }

  // 매도(왼쪽) ↔ 중립(가운데) ↔ 매수(오른쪽) 3구간 게이지. 판정 구간과 바늘 위치를 일치시킨다.
  function triBoardHtml(score, kind) {
    var s = Math.max(-100, Math.min(100, score || 0));
    var pos = s <= -15 ? 33.33 * (s + 100) / 85
      : (s < 15 ? 33.33 + 33.34 * (s + 15) / 30
        : 66.67 + 33.33 * (s - 15) / 85);
    return '<div class="tri-board">' +
      '<div class="tri-track">' +
      '<div class="tri-seg sell' + (kind === 'sell' ? ' on' : '') + '">매도</div>' +
      '<div class="tri-seg neutral' + (kind === 'neutral' ? ' on' : '') + '">중립</div>' +
      '<div class="tri-seg buy' + (kind === 'buy' ? ' on' : '') + '">매수</div>' +
      '<i class="tri-pointer" style="left:' + pos.toFixed(1) + '%"></i>' +
      '</div>' +
      '<div class="tri-scale"><span>← 팔기 좋은 쪽</span><span>사기 좋은 쪽 →</span></div>' +
      '</div>';
  }

  function countChipsHtml(c) {
    c = c || {};
    return '<span class="cnt-chip buy">매수 <b>' + (c.buy || 0) + '</b></span>' +
      '<span class="cnt-chip neutral">중립 <b>' + (c.neutral || 0) + '</b></span>' +
      '<span class="cnt-chip sell">매도 <b>' + (c.sell || 0) + '</b></span>';
  }

  function countBarHtml(c) {
    c = c || {};
    var total = (c.buy || 0) + (c.neutral || 0) + (c.sell || 0);
    if (!total) return '';
    var seg = function (n, k) {
      return n ? '<i class="' + k + '" style="width:' + (n / total * 100).toFixed(1) + '%"></i>' : '';
    };
    return '<span class="cnt-bar">' + seg(c.buy || 0, 'buy') + seg(c.neutral || 0, 'neutral') +
      seg(c.sell || 0, 'sell') + '</span>';
  }

  // ---- 전문 용어 → 쉬운 말 ----
  var EASY_LABEL = {
    'MA 배열': '이동평균선 정렬',
    'MA20 기울기': '20일 평균선 방향',
    'MA200 대비': '장기 흐름(200일선)',
    'ADX 추세강도': '추세 힘의 세기',
    '일목 구름대': '매물벽(구름대)',
    'RSI(14)': '과열·침체 온도(RSI)',
    'MACD 히스토그램': '상승·하락 힘(MACD)',
    '스토캐스틱 %K/%D': '단기 반등 탄력',
    '다이버전스': '힘의 방향 변화',
    'ATR(14)': '하루 변동 폭',
    '볼린저 %B': '밴드 안 가격 위치',
    '거래량 비율': '평소 대비 거래량',
    'OBV(20일)': '거래량 유입 흐름',
    '외국인+기관 순매수': '외국인·기관 매매'
  };

  var EASY_AXIS_NAME = { trend: '추세(방향)', momentum: '모멘텀(힘)', volatility: '변동성(출렁임)', volume: '거래량·수급' };

  function numIn(s, re) {
    var m = String(s === null || s === undefined ? '' : s).match(re || /-?\d+(?:\.\d+)?/);
    if (!m) return null;
    var v = m[1] !== undefined ? m[1] : m[0];
    v = parseFloat(String(v).replace(/,/g, ''));
    return isFinite(v) ? v : null;
  }

  // 4축 항목 하나 → {쉬운 문장, 매수/중립/매도 배지}
  function easyItem(label, value, score, p) {
    var v = String(value === null || value === undefined ? '' : value);
    var out = function (t, k) { return { t: t, k: k || null }; };
    if (label === 'MA 배열') {
      return score > 0 ? out('짧은 기간 평균선이 긴 기간 평균선 위에 있어요 — 오르는 순서로 정리된 상태예요.', 'buy')
        : score < 0 ? out('짧은 기간 평균선이 긴 기간 평균선 아래로 내려가 있어요 — 내리는 순서로 정리된 상태예요.', 'sell')
          : out('최근 주가 흐름이 아직 자리를 못 잡고 평균선끼리 엇갈려 있어요.', 'neutral');
    }
    if (label === 'MA20 기울기') {
      var g = numIn(v, /(-?\d+(?:\.\d+)?)\s*%/);
      if (g === null) return out('20일 평균선이 어느 쪽으로 가는지 계산하지 못했어요.', 'neutral');
      return g < -0.5 ? out('최근 5일 동안 20일 평균선이 ' + Math.abs(g).toFixed(1) + '% 내려왔어요 — 흐름이 아래쪽으로 기울고 있어요.', 'sell')
        : g > 0.5 ? out('최근 5일 동안 20일 평균선이 ' + g.toFixed(1) + '% 올라왔어요 — 흐름이 위쪽으로 기울고 있어요.', 'buy')
          : out('20일 평균선이 거의 평평해요 — 방향이 아직 정해지지 않았어요.', 'neutral');
    }
    if (label === 'MA200 대비') {
      var d = numIn(v, /\(([-+]?\d+(?:\.\d+)?)\s*%\)/);
      if (d === null) return out('1년 평균 가격과 비교하지 못했어요.', 'neutral');
      return d < 0 ? out('1년 평균 가격보다 ' + Math.abs(d).toFixed(1) + '% 아래에서 거래되고 있어요 — 장기 흐름은 아직 아래쪽이에요.', 'sell')
        : out('1년 평균 가격보다 ' + d.toFixed(1) + '% 위에서 거래되고 있어요 — 장기 흐름은 위쪽이에요.', 'buy');
    }
    if (label === 'ADX 추세강도') {
      var adx = numIn(v, /ADX\s*([\d.]+)/);
      var dm = v.match(/\+DI\s*([\d.]+)\s*\/\s*-DI\s*([\d.]+)/);
      var up = dm ? parseFloat(dm[1]) > parseFloat(dm[2]) : score > 0;
      if (adx !== null && adx < 20) return out('아직 한 방향으로 힘이 모이지 않았어요 — 방향이 흔들릴 수 있는 구간이에요.', 'neutral');
      var strength = adx === null ? '' : (adx >= 25 ? '힘 있게 ' : '슬슬 ');
      return out('추세가 ' + strength + (up ? '위쪽으로' : '아래쪽으로') + ' 움직이고 있어요' +
        (adx === null ? ' (힘의 세기는 계산하지 못했어요).' : ' (힘 ' + adx.toFixed(1) + ').'), up ? 'buy' : 'sell');
    }
    if (label === '일목 구름대') {
      if (v.indexOf('아래') >= 0) return out('위에 매물 벽(구름대)이 있어서 반등해도 막힐 수 있는 자리예요.', 'sell');
      if (v.indexOf('위') >= 0) return out('가격이 매물 벽(구름대) 위에 있어요 — 아래쪽이 받쳐 주는 자리예요.', 'buy');
      return out('매물 벽(구름대) 근처에서 방향을 찾고 있어요 — 위로 뚫는지 보세요.', 'neutral');
    }
    if (label === 'RSI(14)') {
      var r = numIn(v);
      if (r === null) return out('', 'neutral');
      if (r <= 30) return out('많이 빠져서 반등이 나올 수 있는 자리예요(과매도, 온도 ' + r.toFixed(0) + ').', 'buy');
      if (r >= 70) return out('많이 올라서 쉬어갈 수 있는 자리예요(과매수, 온도 ' + r.toFixed(0) + ').', 'sell');
      return out('과열도 침체도 아닌 중간 온도예요(온도 ' + r.toFixed(0) + ').', 'neutral');
    }
    if (label === 'MACD 히스토그램') {
      return v.indexOf('-') === 0
        ? out('하락 힘이 상승 힘보다 세요 — 아래로 미는 힘이 더 큽니다.', 'sell')
        : out('상승 힘이 시그널선을 웃돌고 있어요' + (v.indexOf('확대') >= 0 ? ' — 게다가 점점 커지는 중이에요.' : '.'), 'buy');
    }
    if (label === '스토캐스틱 %K/%D') {
      var kd = v.match(/([\d.]+)\s*\/\s*([\d.]+)/);
      if (!kd) return out('', 'neutral');
      return parseFloat(kd[1]) >= parseFloat(kd[2])
        ? out('단기 흐름이 위로 꺾여 반등 탄력이 붙었어요.', 'buy')
        : out('단기 흐름이 아래로 꺾여 탄력이 떨어졌어요.', 'sell');
    }
    if (label === '다이버전스') {
      if (v.indexOf('강세') >= 0) return out('주가는 더 내려갔는데 매수 힘은 오히려 살아나며 바닥을 다지는 신호가 나왔어요.', 'buy');
      if (v.indexOf('약세') >= 0) return out('주가는 더 올라갔는데 힘은 빠지고 있어요 — 고점 주의 신호예요.', 'sell');
      return out('지금은 힘의 방향이 크게 어긋난 곳이 없어요.', 'neutral');
    }
    if (label === 'ATR(14)') {
      var ap = numIn(v, /종가의\s*([\d.]+)\s*%/);
      if (ap === null) return out('', 'neutral');
      return ap >= 4 ? out('하루에도 가격이 ' + ap.toFixed(1) + '%씩 출렁여요 — 변동이 커서 손절·목표를 넉넉히 잡아야 해요.', 'sell')
        : ap >= 2 ? out('하루 변동 폭이 가격의 ' + ap.toFixed(1) + '% 정도예요 — 보통 수준이에요.', 'neutral')
          : out('하루 변동이 ' + ap.toFixed(1) + '%로 작아요 — 잠잠한 구간이에요.', 'buy');
    }
    if (label === '볼린저 %B') {
      var squeeze = !!(p && p.indicators && p.indicators.bollinger && p.indicators.bollinger.squeeze);
      var b = numIn(v);
      if (squeeze) return out('가격이 좁은 폭에 갇혀 힘을 모으고 있어요 — 곧 큰 움직임이 올 수 있어요.', 'neutral');
      if (b === null) return out('', 'neutral');
      if (b >= 80) return out('밴드 위쪽 끝에 붙어 있어요 — 과열이거나 곧 크게 흔들릴 수 있어요.', 'sell');
      if (b <= 20) return out('밴드 아래쪽 끝에 붙어 있어요 — 곧 크게 흔들릴 수 있는 자리예요.', 'sell');
      return out('밴드 안쪽 ' + b.toFixed(0) + '% 위치에서 안정적으로 움직이고 있어요.', 'buy');
    }
    if (label === '거래량 비율') {
      var vr = numIn(v, /([\d.]+)\s*배/);
      if (vr === null) return out('', 'neutral');
      return vr >= 1.5 ? out('평소보다 거래가 ' + vr.toFixed(1) + '배 많아요 — 관심이 몰리고 있어요.', 'buy')
        : vr >= 1.1 ? out('평소보다 거래가 조금 많은 편이에요.', 'neutral')
          : vr <= 0.7 ? out('평소보다 거래가 적어요 — 힘이 실리지 않은 움직임이에요.', 'neutral')
            : out('거래는 평소와 비슷한 수준이에요.', 'neutral');
    }
    if (label === 'OBV(20일)') {
      if (v.indexOf('상승') >= 0) return out('거래량으로 보면 사려는 쪽이 조금 더 세요.', 'buy');
      if (v.indexOf('하락') >= 0) return out('거래량으로 보면 팔려는 쪽이 조금 더 세요.', 'sell');
      return out('거래량은 어느 쪽으로도 기울지 않았어요.', 'neutral');
    }
    if (label === '외국인+기관 순매수') {
      return v.indexOf('-') === 0
        ? out('외국인과 기관이 최근 순매도(팔고 있어요)예요.', 'sell')
        : out('외국인과 기관이 최근 순매수(사들이고 있어요)예요.', 'buy');
    }
    return out('', null);
  }

  function axisPlain(key, ax, p) {
    var s = ax.score;
    if (key === 'trend') {
      return s >= 15 ? '주가가 위쪽으로 가는 흐름이 비교적 뚜렷해요.'
        : s <= -15 ? '주가가 아래쪽으로 가는 흐름이 우세해요.'
          : '위로도 아래로도 방향이 확실하지 않아요 — 방향이 정해질 때까지 서두를 필요가 없어요.';
    }
    if (key === 'momentum') {
      return s >= 15 ? '오르려는 힘이 살아 있는 구간이에요.'
        : s <= -15 ? '오르려는 힘이 빠지고 있는 구간이에요.'
          : '오르려는 힘과 빠지는 힘이 비슷하게 맞서고 있어요.';
    }
    if (key === 'volatility') {
      var ap = (p && p.indicators && p.indicators.atr) ? p.indicators.atr.pct : null;
      if (ap === null || ap === undefined) {
        return s >= 15 ? '가격이 비교적 얌전하게 움직여요.' : (s <= -15 ? '가격이 크게 출렁여요.' : '가격 출렁임은 보통 수준이에요.');
      }
      return ap >= 4 ? '가격이 크게 출렁여요 — 손절·목표를 넓게 잡아야 해요.'
        : ap >= 2 ? '가격 출렁임은 보통 수준이에요.'
          : '가격이 잠잠하게 움직여요 — 손절·목표를 좁게 잡아도 돼요.';
    }
    if (key === 'volume') {
      return s >= 15 ? '사려는 돈이 들어오고 있어요.'
        : s <= -15 ? '사려는 돈이 빠지고 있어요.'
          : '누가 사고파는지(수급)는 아직 뚜렷하지 않아요.';
    }
    return '';
  }

  // ---- 패턴·신호 탐지: 이름 대신 무슨 뜻인지 ----
  function patternPlain(pt) {
    var t = pt.type || '';
    var up = pt.dir === 'up';
    if (t === 'ma_cross') {
      return up ? '단기 선이 장기 선을 위로 뚫었어요(매수 신호). 오르는 힘이 붙기 시작했다는 뜻이에요.'
        : '단기 선이 장기 선을 아래로 뚫었어요(매도 신호). 흐름이 꺾였다는 뜻이에요.';
    }
    if (t === 'macd_cross') {
      return up ? '차트의 힘 지표(MACD)가 시그널선을 위로 뚫었어요(매수 신호). 상승 힘이 붙는 자리예요.'
        : '차트의 힘 지표(MACD)가 시그널선을 아래로 뚫었어요(매도 신호). 하락 힘이 커지는 자리예요.';
    }
    if (t === 'stoch_cross') {
      return up ? '단기 지표(스토캐스틱)가 바닥에서 위로 꺾였어요(매수 신호). 반등이 시작되는 자리예요.'
        : '단기 지표(스토캐스틱)가 꼭대기에서 아래로 꺾였어요(매도 신호). 쉬어가는 자리예요.';
    }
    if (t === 'divergence') {
      return up ? '주가는 더 내려갔는데 매수 힘은 오히려 살아나며 바닥을 다지는 신호가 나왔어요.'
        : '주가는 더 올라갔는데 힘은 빠지고 있어요 — 고점 주의 신호예요.';
    }
    if (t === 'rsi_reversal') {
      return up ? '과매도(많이 빠진 상태)에서 벗어나 반등 쪽으로 돌아섰어요.' : '과매수(많이 오른 상태)에서 식어 내려오고 있어요.';
    }
    var txt = String(pt.text || '');
    if (txt.indexOf('골든크로스') >= 0) return '단기 선이 장기 선을 위로 뚫었어요(매수 신호).';
    if (txt.indexOf('데드크로스') >= 0) return '단기 선이 장기 선을 아래로 뚫었어요(매도 신호).';
    if (txt.indexOf('강세') >= 0) return '주가는 더 빠졌는데 힘은 살아남았어요(바닥 신호).';
    if (txt.indexOf('약세') >= 0) return '주가는 더 올랐는데 힘은 빠졌어요(고점 주의).';
    return up ? '매수 쪽 신호가 새로 나왔어요.' : (pt.dir === 'down' ? '매도 쪽 신호가 새로 나왔어요.' : '');
  }

  function patternShort(pt) {
    var t = pt.type || '';
    var up = pt.dir === 'up';
    if (t === 'macd_cross') return up ? 'MACD가 위로 교차' : 'MACD가 아래로 교차';
    if (t === 'stoch_cross') return up ? '단기 지표가 바닥에서 반등' : '단기 지표가 꼭대기에서 꺾임';
    if (t === 'ma_cross') return up ? '이동평균선 골든크로스' : '이동평균선 데드크로스';
    if (t === 'divergence') return up ? '바닥 다지기(강세 다이버전스)' : '힘 빠짐(약세 다이버전스)';
    if (t === 'rsi_reversal') return up ? 'RSI가 과매도에서 벗어남' : 'RSI가 과매수에서 식음';
    return String(pt.text || '');
  }

  function agoText(ago) {
    if (ago === 0) return '오늘 ';
    if (ago === 1) return '어제 ';
    if (ago === undefined || ago === null) return '최근 ';
    return ago + '거래일 전 ';
  }

  function recentSignalText(p) {
    if (!p || !(p.patterns || []).length) return '';
    var pts = p.patterns.filter(function (pt) { return pt.ago === undefined || pt.ago === null || pt.ago <= 5; }).slice(0, 2);
    if (!pts.length) return '';
    return pts.map(function (pt) { return agoText(pt.ago) + patternShort(pt); }).join(', ') + ' 신호가 나왔어요.';
  }

  function flagPlain(f) {
    var t = String(f || '');
    if (/MA200/.test(t)) return '1년 평균선(200일선)보다 아래예요 — 장기 흐름은 아직 약해요.';
    if (/과매수/.test(t)) return t.replace('과매수', '') + '과열 상태예요 — 쉬어갈 수 있어요.';
    if (/과매도/.test(t)) return t.replace('과매도', '') + '많이 빠진 상태예요 — 반등이 나올 수 있어요.';
    if (/스퀴즈|수축/.test(t)) return '가격이 좁은 폭에 갇혀 힘을 모으고 있어요 — 곧 크게 움직일 수 있어요.';
    if (/ADX/.test(t)) return '추세가 강하게 붙었어요 — 방향을 거스르는 매매는 위험해요.';
    if (/골든크로스/.test(t)) return t.replace(/\s*\(.*\)\s*$/, '') + ' — 매수 쪽 신호가 나왔어요.';
    if (/데드크로스|역전/.test(t)) return t.replace(/\s*\(.*\)\s*$/, '') + ' — 매도 쪽 신호가 나왔어요.';
    return t;
  }

  // ---- 가격대 라벨을 쉬운 말로 ----
  function easyBasis(v) {
    var s = String(v || '');
    var map = [
      [/피봇 S1/g, '단기 지지선(S1)'], [/피봇 S2/g, '2차 지지선(S2)'],
      [/피봇 R1/g, '단기 저항선(R1)'], [/피봇 R2/g, '2차 저항선(R2)'],
      [/볼린저 중심/g, '볼린저 밴드 가운데'], [/20일선/g, '20일 평균선'],
      [/60일선/g, '60일 평균선'], [/일목 기준선/g, '일목 기준선(중기 균형선)'],
      [/MA200/g, '200일 평균선'], [/ATR14/g, '하루 변동 폭(ATR)']
    ];
    map.forEach(function (m) { s = s.replace(m[0], m[1]); });
    return s;
  }

  function biasBadge(bias) {
    return triPill(bias === 'buy' ? 'buy' : (bias === 'sell' ? 'sell' : 'neutral'), null, 'sm');
  }

  /* ---- ① 5초 결론 카드 ---- */
  var C10_CIRCLED = ['①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '⑩', '⑪', '⑫', '⑬'];
  var C10_TOGGLE = ['ma', 'bb', 'macd', 'rsi', 'ichimoku', 'stoch', 'fib', 'vwap', 'supertrend'];

  /* 10대 기법 가중치 점수 → 5초 결론 카드의 세 줄(지금·최근·그래서) */
  function c10HeroLines(c10, p) {
    var pos = [], neg = [];
    (c10.items || []).forEach(function (it) {
      var contrib = (it.score - 50) * it.weight / 100;
      var tag = it.name + ' ' + fmt(it.score, 0) + '점(가중치 ' + it.weight + '%)';
      if (it.score >= 55) pos.push({ t: tag, w: contrib });
      else if (it.score <= 45) neg.push({ t: tag, w: -contrib });
    });
    pos.sort(function (a, b) { return b.w - a.w; });
    neg.sort(function (a, b) { return b.w - a.w; });
    var why;
    if (pos.length && neg.length) {
      why = '힘을 실어 주는 쪽은 ' + pos.slice(0, 2).map(function (x) { return x.t; }).join(' · ') +
        ', 걸리는 쪽은 ' + neg.slice(0, 2).map(function (x) { return x.t; }).join(' · ') + '이에요.';
    } else if (pos.length) {
      why = pos.slice(0, 3).map(function (x) { return x.t; }).join(' · ') + ' 등 대부분의 기법이 매수 쪽이에요.';
    } else if (neg.length) {
      why = neg.slice(0, 3).map(function (x) { return x.t; }).join(' · ') + ' 등 대부분의 기법이 매도 쪽이에요.';
    } else {
      why = '13개 기법이 매수·매도 어느 쪽으로도 크게 기울지 않았어요.';
    }
    var lines = [{ k: '지금', v: why }];
    var recent = recentSignalText(p);
    if (recent) lines.push({ k: '최근', v: recent });
    var act = {
      buy: '한 번에 다 사기보다 아래 ‘분할 매수 자리’까지 기다려 나눠 담는 편이 안전해요.',
      neutral: '새로 사기보다 지켜보세요. ‘분할 매수 자리’까지 내려오거나 저항을 넘어서면 그때 움직이면 돼요.',
      sell: '갖고 있다면 ‘수익 실현’ 자리에서 일부를 팔아 이익을 챙기거나 비중을 줄이는 걸 생각해 볼 자리예요.'
    }[c10.kind];
    act = hlPhrase(hlPhrase(hlPhrase(act, '분할 매수 자리', 'bull'), '수익 실현', 'bear'), '지켜보세요', 'warn');
    lines.push({ k: '그래서', v: act });
    return lines;
  }

  /* 10대 기법 기여도 표(점수 × 가중치 = 기여) — 접어서 보여 준다 */
  function c10BreakdownHtml(c10) {
    var rows = (c10.items || []).slice().sort(function (a, b) {
      return (b.score - 50) * b.weight - (a.score - 50) * a.weight;
    }).map(function (it) {
      var contrib = (it.score - 50) * it.weight / 100;
      var kind = it.bias === 'buy' ? 'buy' : (it.bias === 'sell' ? 'sell' : 'neutral');
      return '<li><span class="c10-bk-name">' + it.name + '</span>' +
        '<span class="c10-bk-bar"><i class="' + kind + '" style="width:' + Math.round(Math.abs(it.score - 50) * 2) + '%"></i></span>' +
        '<span class="c10-bk-score">' + fmt(it.score, 1) + '점</span>' +
        '<span class="c10-bk-w">×' + it.weight + '%</span>' +
        '<b class="' + cls(contrib) + '">' + (contrib >= 0 ? '+' : '') + fmt(contrib, 1) + '</b></li>';
    }).join('');
    return '<ul class="c10-breakdown">' + rows + '</ul>';
  }

  function verdictHeroHtml(o, cur, isIndex, c10) {
    var a = o.advice || {};
    var p = o.precision || null;
    if (!c10) c10 = chart10For(o) || { score: 50, kind: 'neutral', grade: 3, counts: { buy: 0, neutral: 10, sell: 0 }, items: [] };
    var kind = c10.kind;
    var grade = c10.grade;
    var sub = TRI_SUB[grade >= 5 ? 'strong-buy' : (grade === 4 ? 'buy' : (grade === 3 ? 'neutral' : (grade === 2 ? 'sell' : 'strong-sell')))] || '';
    var lines = c10HeroLines(c10, p);
    var flags = (p && p.flags) || [];

    var details = '<details class="vh-more"><summary>점수와 판단 근거 자세히 보기</summary>' +
      '<div class="vh-nums">' +
      '<span>13대 기법 가중치 <b>' + fmt(c10.score, 1) + '</b> / 100</span>' +
      (p ? '<span>4축 종합 <b>' + signed(p.score, 1) + '</b> / 100</span>' : '') +
      (p && p.verdict ? '<span>4축 판정 <b>' + p.verdict + '</b></span>' : '') +
      (typeof a.score === 'number' ? '<span>5기법 합산 <b>' + signed(a.score, 0) + '</b> / 10</span>' : '') +
      '</div>' +
      c10BreakdownHtml(c10) +
      (flags.length ? '<ul class="vh-flag">' + flags.map(function (f) {
        return '<li>· ' + flagPlain(f) + '</li>';
      }).join('') + '</ul>' : '') +
      ((a.rationale || []).length ? '<ul class="advice-lines">' + a.rationale.map(function (t) {
        return '<li>' + t + '</li>';
      }).join('') + '</ul>' : '') +
      '</details>';

    return '<div class="card advice-card verdict-hero tone-' + c10.tone + ' ' + kind + '">' +
      '<div class="vh-top">' +
      '<div class="vh-left">' +
      '<div class="vh-kicker">① 지금 어떻게 할까요? <span>5초 요약</span></div>' +
      '<div class="vh-verdict">' + TRI[kind] + '</div>' +
      '<div class="vh-sub">' + TRI_HEAD[kind] + (sub ? ' · <em>' + sub + '</em>' : '') + '</div>' +
      '<div class="vh-score"><b>' + fmt(c10.score, 1) + '</b><span>점 / 100</span>' +
      '<em>13대 기법 가중치 점수 · ' + c10.verdict + '</em></div>' +
      '</div>' +
      '<div class="vh-right">' + triBoardHtml((c10.score - 50) * 2, kind) + '</div>' +
      '</div>' +
      '<ul class="vh-lines">' + lines.map(function (l) {
        return '<li><span class="vh-key">' + l.k + '</span><span class="vh-val">' + l.v + '</span></li>';
      }).join('') + '</ul>' +
      '<div class="vh-counts"><span class="vh-counts-title">10가지 기법으로 본 신호</span>' +
      countChipsHtml(c10.counts) + countBarHtml(c10.counts) + '</div>' +
      details +
      '</div>';
  }

  /* ---- ② 언제 사고, 언제 팔까 ---- */
  function planHtml(o, cur, isIndex) {
    var a = o.advice;
    if (!a) return '';
    var lv = a.levels || {};
    var close = o.close;
    var dist = function (box) { return (close && box && box.price) ? (box.price / close - 1) * 100 : null; };
    var money = function (v) { return fmtLevel(v, cur, isIndex); };

    function row(box, tag, why, tone) {
      if (!box) return '';
      var d = dist(box);
      return '<div class="plan-row ' + tone + '">' +
        '<div class="plan-line"><span class="plan-tag">' + tag + '</span>' +
        '<b class="plan-price">' + money(box.price) + '</b>' +
        '<em class="plan-dist ' + cls(d) + '">' + (d === null ? '' : (d > 0 ? '+' : '') + d.toFixed(1) + '%') + '</em></div>' +
        '<p class="plan-why">' + why + (box.label ? ' <span class="basis">· ' + easyBasis(box.label) + '</span>' : '') + '</p>' +
        '</div>';
    }

    var entry1 = lv.entry1, entry2 = lv.entry2, t1 = lv.target1, t2 = lv.target2, stop = lv.stop;
    var d1 = entry1 && dist(entry1);
    var entryWhy1 = d1 === null ? '이 가격대 부근까지 내려오면 나눠서 사기 좋은 자리예요.'
      : '지금보다 ' + Math.abs(d1).toFixed(1) + '% 더 내려오면 1차로 조금씩 사기 좋은 자리예요.';
    var d2 = entry2 && dist(entry2);
    var entryWhy2 = d2 === null ? '더 눌릴 때 한 번 더 담는 자리예요.'
      : '지금보다 ' + Math.abs(d2).toFixed(1) + '% 내려오면 2차로 한 번 더 담는 자리예요.';
    var dt1 = t1 && dist(t1);
    var targetWhy1 = dt1 === null ? '여기까지 오르면 일부를 팔아 이익을 챙기는 자리예요.'
      : '지금보다 ' + dt1.toFixed(1) + '% 오르면 일부를 팔아 이익을 챙기는 자리예요.';
    var targetWhy2 = '더 오르면 2차로 이익을 챙기는 자리예요.';

    var rr = lv.risk_reward;
    var rrText = (rr === null || rr === undefined)
      ? '지금은 손익비를 계산하기 어려운 구간이에요.'
      : (rr >= 2 ? '지금 사면 버는 폭이 잃는 폭의 ' + fmt(rr, 2) + '배예요 — 유리한 자리예요.'
        : rr >= 1 ? '지금 사면 버는 폭이 잃는 폭보다 조금 커요 — 무난한 자리예요.'
          : '지금 사면 버는 폭보다 잃는 폭이 더 커요 — 조금 더 좋은 자리를 기다리는 편이 안전해요.');

    return '<div class="card plan-card">' +
      '<div class="block-title">② 언제 사고, 언제 팔까?</div>' +
      '<div class="plan-grid">' +
      '<div class="plan-col buy"><div class="plan-h">' + triPill('buy', null, 'sm') + ' 나눠서 사는 자리</div>' +
      row(entry1, '1차', entryWhy1, 'buy') + row(entry2, '2차', entryWhy2, 'buy') + '</div>' +
      '<div class="plan-col target"><div class="plan-h">' + triPill('sell', null, 'sm') + ' 이익을 챙기는 자리</div>' +
      row(t1, '1차', targetWhy1, 'target') + row(t2, '2차', targetWhy2, 'target') + '</div>' +
      '<div class="plan-col stop"><div class="plan-h">' + triPill('neutral', null, 'sm') + ' 위험 관리</div>' +
      row(stop, '손절', '이 가격 아래로 밀리면 흐름이 깨진 것으로 보고 비중을 줄이는 자리예요.', 'stop') +
      '</div>' +
      '</div>' +
      '<div class="rr-line"><span class="rr-k">손익비</span><b>' +
      (rr === null || rr === undefined ? '—' : fmt(rr, 2) + ' : 1') + '</b><span>' + rrText + '</span></div>' +
      '</div>';
  }

  /* ---- ④ 5대 기법: 쉬운 신호 ---- */
  function techPlain(k, t) {
    var b = t.bias || 'neutral';
    if (k === 'ma') {
      return b === 'buy' ? '짧은 평균선이 긴 평균선 위로 올라서 있어요. 오르는 흐름이에요.'
        : b === 'sell' ? '짧은 평균선이 긴 평균선 아래로 내려가 있어요. 내리는 흐름이에요.'
          : '평균선들이 엇갈려 있어요. 방향이 정해질 때까지 기다려 보세요.';
    }
    if (k === 'bb') {
      return b === 'buy' ? '가격이 밴드 아래쪽에서 위로 올라서는 중이에요 — 반등 자리예요.'
        : b === 'sell' ? '가격이 밴드 위쪽에 붙어 있어요 — 과열이거나 곧 밀릴 수 있는 자리예요.'
          : '가격이 밴드 가운데에서 움직여요. 특별한 신호는 없어요.';
    }
    if (k === 'macd') {
      return b === 'buy' ? '상승 힘이 커지고 있어요(힘 막대가 점점 길어지는 중).'
        : b === 'sell' ? '하락 힘이 커지고 있어요(힘 막대가 아래로 길어지는 중).'
          : '상승 힘과 하락 힘이 비슷해요.';
    }
    if (k === 'rsi') {
      return b === 'buy' ? '많이 빠져서 반등이 나올 만한 자리예요(과매도).'
        : b === 'sell' ? '많이 올라서 쉬어갈 자리예요(과매수).'
          : '과열도 침체도 아니에요.';
    }
    if (k === 'ichimoku') {
      return b === 'buy' ? '가격이 매물 벽(구름대) 위에 있어요. 위쪽 흐름이 유지되고 있어요.'
        : b === 'sell' ? '가격이 매물 벽(구름대) 아래에 있어요. 반등해도 위에서 막힐 수 있어요.'
          : '구름대 근처에서 방향을 찾고 있어요.';
    }
    return t.note || '';
  }

  /* ---- ⑤ 차트 분석 13대 기법 · 가중치 점수 카드 ---- */
  function chart10GuideHtml(c10) {
    if (!c10 || !c10.items) return '';
    var cards = c10.items.map(function (it, idx) {
      var kind = it.bias === 'buy' ? 'buy' : (it.bias === 'sell' ? 'sell' : 'neutral');
      var clickable = C10_TOGGLE.indexOf(it.key) >= 0;
      var on = clickable ? (STATE.tech[it.key] !== false) : true;
      return '<div class="tech-card c10 ' + kind + (clickable ? '' : ' static') + (on ? '' : ' off') + '"' +
        (clickable ? ' data-tech="' + it.key + '" role="button" tabindex="0"' : '') + '>' +
        '<div class="tc-head"><b>' + C10_CIRCLED[idx] + ' ' + it.name + '</b>' + triPill(kind, null, 'sm') + '</div>' +
        '<div class="c10-meta"><span class="wchip">가중치 ' + it.weight + '%</span>' +
        '<span class="c10-score ' + kind + '">' + fmt(it.score, 1) + '점</span></div>' +
        '<div class="c10-bar"><i class="' + kind + '" style="width:' + Math.max(0, Math.min(100, it.score)) + '%"></i></div>' +
        '<p class="tc-now">' + it.note + '</p>' +
        '<div class="tc-facts">' + it.value + (clickable && !on ? ' · 차트에 꺼져 있음(눌러서 표시)' : '') + '</div>' +
        '</div>';
    }).join('');
    var counts = c10.counts || {};
    var optS = optScoreOf({ chart10: c10 });
    var optLine = (optS === null || optS === undefined) ? ''
      : '<span class="c10-opt">🎯 최적 가중치 적용 시 <b>' + fmt(optS, 1) + '점</b> (' +
        (optS >= C10_BUY ? '매수 우위' : (optS <= C10_SELL ? '매도 우위' : '중립')) +
        ') — 종목 발굴·보유종목 진단 기본 기준</span>';
    return '<div class="card" style="margin-bottom:12px">' +
      '<div class="block-title">⑤ 차트 분석 13대 기법 · 가중치 점수 <span class="hint" style="font-weight:400">' +
      '가중치 합 100% · 카드를 누르면 지표 켜기</span></div>' +
      '<div class="c10-sum">' +
      '<div class="c10-sum-num ' + c10.kind + '">' + fmt(c10.score, 1) + '<i>점</i></div>' +
      '<div class="c10-sum-txt"><b>' + c10.verdict + '</b>' +
      '<span>매수 ' + (counts.buy || 0) + ' · 중립 ' + (counts.neutral || 0) + ' · 매도 ' + (counts.sell || 0) +
      ' (13개 기법) · ' + C10_BUY + '점 이상 매수, ' + C10_SELL + '점 이하 청산</span>' + optLine + '</div>' +
      '</div>' +
      '<div class="tech-guide">' + cards + '</div></div>';
  }

  /* ---- ⑥ 지난 1년 신호 백테스트(신호 매매 vs 단순 보유) ---- */
  function backtestHtml(o) {
    if (!o || !o.candles) return '';
    var bt = backtest10(o.candles);
    if (!bt) return '';
    var maxAbs = Math.max(Math.abs(bt.signalRet), Math.abs(bt.holdRet), 1);
    function bar(label, v, kind) {
      var w = Math.min(100, Math.abs(v) / maxAbs * 100);
      return '<div class="bt-row"><span class="bt-label">' + label + '</span>' +
        '<span class="bt-track"><i class="' + kind + '" style="width:' + w.toFixed(1) + '%"></i></span>' +
        '<b class="bt-val ' + cls(v) + '">' + pct(v, 2) + '</b></div>';
    }
    var trades = bt.trades.slice(-4).reverse().map(function (t) {
      var d1 = t.inDate ? kstDate(t.inDate) : '';
      var d2 = t.outDate ? kstDate(t.outDate) : '';
      return '<li><span class="bt-date">' + d1 + ' → ' + d2 + '</span>' +
        '<b class="' + cls(t.ret) + '">' + pct(t.ret, 1) + '</b>' +
        '<span class="bt-why">' + t.why + '</span></li>';
    }).join('');
    var openNote = bt.open ? '<div class="bt-open">지금은 신호 보유 중 — ' +
      (bt.open.inDate ? kstDate(bt.open.inDate) + ' 진입, ' : '') + '평가 ' + pct(bt.open.ret, 1) + '</div>' : '';
    return '<div class="card bt-card">' +
      '<div class="block-title">⑥ 🧪 지난 1년 신호 백테스트 <span class="hint" style="font-weight:400">' +
      '13대 기법 점수 ' + C10_BUY + '점 이상 매수 · ' + C10_SELL + '점 이하 또는 -7% 손절 시 청산</span></div>' +
      '<div class="bt-bars">' +
      bar('신호 매매', bt.signalRet, 'signal') +
      bar('단순 보유', bt.holdRet, 'hold') +
      '</div>' +
      '<div class="bt-stats">' +
      '<div><span>승률</span><b>' + (bt.winRate === null ? '—' : fmt(bt.winRate, 0) + '%') + '</b>' +
      '<em>' + bt.wins + '승 / ' + Math.max(0, bt.closed - bt.wins) + '패</em></div>' +
      '<div><span>거래 횟수</span><b>' + bt.closed + '회</b><em>' + bt.bars + '거래일 중</em></div>' +
      '<div><span>최대 낙폭(MDD)</span><b class="down">' + pct(bt.mdd, 1) + '</b><em>자산 곡선 기준</em></div>' +
      '<div><span>평균 보유</span><b>' + (bt.avgHold === null ? '—' : fmt(bt.avgHold, 0) + '일') + '</b><em>신호 진입~청산</em></div>' +
      '</div>' +
      (trades ? '<div class="bt-recent"><span class="bt-recent-h">최근 매매</span><ul>' + trades + '</ul></div>' : '') +
      openNote +
      foldNote('백테스트 계산 기준',
        '최근 1년 일봉(최대 250봉, 지표 계산을 위해 앞 60봉은 관찰 구간)에서 13대 기법 가중치 점수를 매일 계산해, ' +
        C10_BUY + '점 이상이면 종가로 매수하고 ' + C10_SELL + '점 이하이거나 진입가 대비 -7%가 되면 종가로 청산한 결과입니다. ' +
        '한 번에 한 종목만 보유하고 수수료·세금·슬리피지는 반영하지 않은 참고용 시뮬레이션이며, 과거 결과가 앞으로의 수익을 보장하지 않습니다.') +
      '</div>';
  }

  /* ---- ⑦ 4축: 매수·중립·매도 배지로 ---- */
  function axisCardsHtml(p) {
    if (!p || !p.axes) return '';
    var cards = p.axes.map(function (ax) {
      var kind = triOfIndex(ax.score);
      var volWord = { buy: '안정', neutral: '보통', sell: '출렁임' };
      var headPill = triPill(kind, null, 'sm');
      if (ax.key === 'volatility') {
        // 변동성은 점수보다 실제 하루 변동 폭(ATR%)이 체감과 맞으므로 그 값으로 표기
        var vp = (p.indicators && p.indicators.atr) ? p.indicators.atr.pct : null;
        var vk = (vp === null || vp === undefined) ? kind : (vp >= 4 ? 'sell' : (vp >= 2 ? 'neutral' : 'buy'));
        headPill = triPill(vk, volWord[vk], 'sm');
      }
      var visible = (ax.items || []).map(function (it) {
        var sc = it.score === null || it.score === undefined ? 0 : it.score;
        var easy = easyItem(it.label, it.value, sc, p);
        var k = easy.k || triOfScore(sc);
        return '<li class="ax-item ' + k + '">' +
          '<div class="ax-row"><span class="ax-easy">' + (EASY_LABEL[it.label] || it.label) + '</span>' +
          triPill(k, null, 'sm') + '</div>' +
          (easy.t ? '<p class="ax-why">' + easy.t + '</p>' : '') +
          '</li>';
      }).join('');
      var raw = (ax.items || []).map(function (it) {
        var sc = it.score === null || it.score === undefined ? 0 : it.score;
        return '<li><span>' + it.label + '</span><span class="ax-raw-val">' + it.value + '</span>' +
          '<em class="' + cls(sc) + '">' + (sc > 0 ? '+' : '') + fmt(sc, 2) + '</em></li>';
      }).join('');
      var w = Math.min(50, Math.abs(ax.score) / 2);
      var bar = ax.score >= 0
        ? '<i style="left:50%;width:' + w.toFixed(1) + '%;background:' + cssVar('--buy') + '"></i>'
        : '<i style="left:' + (50 - w).toFixed(1) + '%;width:' + w.toFixed(1) + '%;background:' + cssVar('--sell') + '"></i>';
      return '<div class="axis axis-' + kind + '">' +
        '<div class="axis-head"><b>' + (EASY_AXIS_NAME[ax.key] || ax.name) + '</b>' +
        headPill + '<span class="axis-weight">영향력 ' + Math.round(ax.weight * 100) + '%</span></div>' +
        '<div class="axis-summary">' + axisPlain(ax.key, ax, p) + '</div>' +
        '<div class="score-track axis-track">' + bar + '</div>' +
        '<ul class="ax-list">' + visible + '</ul>' +
        '<details class="ax-detail"><summary>숫자로 보기</summary><ul class="axis-items">' + raw + '</ul></details>' +
        '</div>';
    }).join('');
    return '<div class="card" style="margin-bottom:12px">' +
      '<div class="block-title">⑦ 4가지 관점으로 본 신호 <span class="hint" style="font-weight:400">' +
      '추세 35% · 모멘텀 30% · 거래량 20% · 변동성 15%</span></div>' +
      '<div class="axis-grid">' + cards + '</div>' +
      '</div>';
  }

  /* ---- ⑧ 전문가용 숫자(접어 둠) ---- */
  function patternsHtml(p) {
    if (!p || !(p.patterns || []).length) {
      return '<div class="hint">최근 3개월 동안 눈에 띄는 신호는 없었어요.</div>';
    }
    return '<div class="pattern-list">' + p.patterns.map(function (pt) {
      var k = pt.dir === 'up' ? 'buy' : (pt.dir === 'down' ? 'sell' : 'neutral');
      return '<div class="pattern ' + k + '">' +
        '<div class="pattern-top">' + triPill(k, null, 'sm') + '<b>' + pt.text + '</b></div>' +
        '<p>' + patternPlain(pt) + '</p>' +
        '<small>' + (pt.date || '') + (pt.ago !== undefined ? ' · ' + pt.ago + '거래일 전' : '') + '</small>' +
        '</div>';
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
      ['단기 반등 탄력', '스토캐스틱 %K / %D', fmt(st.k, 1) + ' / ' + fmt(st.d, 1) + '<small>' + (st.state || '') + '</small>'],
      ['추세 힘의 세기', 'ADX / +DI / -DI', fmt(ax.value, 1) + '<small>' + (ax.state || '') + ' · ' + (ax.direction || '') + ' (' +
        fmt(ax.plus_di, 1) + ' / ' + fmt(ax.minus_di, 1) + ')</small>'],
      ['하루 변동 폭', 'ATR(14)', lv(at.value) + '<small>종가의 ' + fmt(at.pct, 2) + '%</small>'],
      ['거래량 유입 흐름', 'OBV', (ob.state || '—') + '<small>' + (ob.slope20 === null || ob.slope20 === undefined ? '' :
        (ob.slope20 > 0 ? '+' : '') + fmt(ob.slope20, 0) + ' (20일)') + '</small>'],
      ['밴드 안 가격 위치', '볼린저 %B / 밴드폭', fmt(bb.percent_b, 0) + '% / ' + fmt(bb.width_pct, 1) + '%' +
        '<small>' + (bb.squeeze ? '밴드 수축(곧 큰 움직임)' : '') + '</small>']
    ].map(function (c) {
      return '<div class="pi-cell"><span>' + c[0] + '<em>' + c[1] + '</em></span><b>' + c[2] + '</b></div>';
    }).join('');

    var fibRow = fib.map(function (f) {
      return '<div class="ladder-row"><span>고점에서 ' + fmt(f.ratio, 1) + '% 되돌림</span><b>' + lv(f.price) + '</b>' +
        '<em class="' + cls(f.price - (p.close || 0)) + '">' + (p.close ? pct((f.price / p.close - 1) * 100, 1) : '') + '</em></div>';
    }).join('');
    var pivRow = ['r2', 'r1', 'p', 's1', 's2'].map(function (k) {
      if (piv[k] === null || piv[k] === undefined) return '';
      var nm = { r2: '2차 저항', r1: '1차 저항', p: '오늘 중심값', s1: '1차 지지', s2: '2차 지지' }[k];
      return '<div class="ladder-row"><span>' + nm + '</span><b>' + lv(piv[k]) + '</b></div>';
    }).join('');

    return '<details class="card expert-card">' +
      '<summary><b>⑧ 전문가용 숫자 자세히 보기</b>' +
      '<span class="hint" style="font-weight:400">ATR·ADX·OBV·볼린저 %B·피보나치·피봇 · 눌러서 펼치기</span></summary>' +
      '<div class="pi-grid">' + cells + '</div>' +
      '<div class="ladder-grid">' +
      '<div><div class="ladder-title">피보나치 되돌림 <span class="hint" style="font-weight:400">' +
      '고점에서 저점까지 내려온 뒤 반등할 때 자주 걸리는 가격대 · ' + (p.fib ? p.fib.note : '') + '</span></div>' +
      (fibRow || '<div class="hint">산출 불가</div>') + '</div>' +
      '<div><div class="ladder-title">오늘 기준 지지·저항 <span class="hint" style="font-weight:400">' +
      '전일 시·고·저·종가로 계산한 하루짜리 가격대</span></div>' + (pivRow || '<div class="hint">산출 불가</div>') + '</div>' +
      '</div>' +
      '<div class="block-title" style="margin-top:16px">패턴·신호 탐지 <span class="hint" style="font-weight:400">최근 3개월</span></div>' +
      patternsHtml(p) +
      '</details>';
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

  /* 차트·시그널 — 지금 캔들 그림이 어떤 자리인지(추세·구름·밴드·VWAP·슈퍼트렌드)를 쉬운 말로 요약한다. */
  function chartShapeHtml(cur) {
    var o = cur && cur.obj;
    var c = o && o.candles;
    if (!c || !c.close || c.close.length < 30) return '';
    var a = chart10Series(c), d = a.detail || {}, n = c.close.length, i = n - 1;
    var close = a.close[i];
    if (!isFinite(close)) return '';
    var has = function (v) { return v !== null && v !== undefined && isFinite(v); };
    var rel = function (ref) { return (has(ref) && ref !== 0) ? (close / ref - 1) * 100 : null; };
    var ma20 = d.ma20 ? d.ma20[i] : null, ma60 = d.ma60 ? d.ma60[i] : null, ma200 = d.ma200 ? d.ma200[i] : null;
    var r20 = rel(ma20), r60 = rel(ma60), r200 = rel(ma200);
    var order = (has(ma20) && has(ma60) && has(ma200))
      ? (ma20 > ma60 && ma60 > ma200 ? 'up' : (ma20 < ma60 && ma60 < ma200 ? 'down' : 'mixed')) : '';

    var where = [];
    if (r20 !== null) where.push('MA20 ' + (r20 >= 0 ? '위' : '아래'));
    if (r60 !== null) where.push('MA60 ' + (r60 >= 0 ? '위' : '아래'));
    if (r200 !== null) where.push('MA200 ' + (r200 >= 0 ? '위' : '아래'));
    var orderTxt = order === 'up' ? '이동평균은 정배열(MA20이 가장 위, MA200이 가장 아래)이라 추세가 위로 정렬돼 있습니다.'
      : (order === 'down' ? '이동평균은 역배열(MA20이 가장 아래, MA200이 가장 위)이라 추세가 아래로 정렬돼 있습니다.'
        : '이동평균은 서로 엇갈려 추세가 한 방향으로 정리되지 않았습니다.');
    var line1 = '가격은 ' + (where.length ? where.join('·') : '이동평균 계산 전') +
      (r200 !== null ? ' (MA200보다 ' + fmt(Math.abs(r200), 1) + '% ' + (r200 >= 0 ? '위' : '아래') + ')' : '') + '. ' + orderTxt;

    var sa = d.spanA ? d.spanA[i] : null, sb = d.spanB ? d.spanB[i] : null;
    var cloudTxt = '';
    if (has(sa) && has(sb)) {
      var top = Math.max(sa, sb), bot = Math.min(sa, sb);
      if (close > top) cloudTxt = '일목 구름대 위(구름 상단 +' + fmt((close / top - 1) * 100, 1) + '%)라 구름이 지지선';
      else if (close < bot) cloudTxt = '일목 구름대 아래(구름 아래 −' + fmt((1 - close / bot) * 100, 1) + '%)라 구름이 저항';
      else cloudTxt = '일목 구름대 안(상단까지 +' + fmt((top / close - 1) * 100, 1) + '%)에서 방향을 정하는 중';
    }
    var bu = d.bbU ? d.bbU[i] : null, bl = d.bbL ? d.bbL[i] : null;
    var bbTxt = '';
    if (has(bu) && has(bl) && bu > bl) {
      var pb = (close - bl) / (bu - bl);
      bbTxt = '볼린저 ' + (pb >= 0.8 ? '상단 밴드 부근(단기 과열)' : (pb >= 0.5 ? '중심선 위(강세 쪽)' : (pb >= 0.2 ? '중심선 아래(약세 쪽)' : '하단 밴드 부근(과매도)')));
    }
    var v20 = d.vwap20 ? d.vwap20[i] : null, v60 = d.vwap60 ? d.vwap60[i] : null;
    var vwTxt = '';
    if (has(v20) && has(v60)) {
      if (close >= v20 && close >= v60) vwTxt = 'VWAP20·60 위(매수 평균가보다 높아 매수자가 이익 구간)';
      else if (close >= v20) vwTxt = 'VWAP20 위·VWAP60 아래(단기 매수자만 이익, 60일 평균가가 저항)';
      else if (close >= v60) vwTxt = 'VWAP20 아래·VWAP60 위(단기 매수자가 손실, 60일선이 지지)';
      else vwTxt = 'VWAP20·60 아래(평균 매수자가 손실 구간이라 반등 때 물량 소화가 필요)';
    }
    var pieces = [cloudTxt, bbTxt, vwTxt].filter(function (x) { return !!x; });
    var verdict = (cloudTxt && cloudTxt.indexOf('아래') >= 0 && r200 !== null && r200 < 0)
      ? '반등이 추세 전환인지 확인이 필요한 자리입니다.'
      : ((r20 !== null && r20 > 0 && r60 !== null && r60 > 0 && r200 !== null && r200 > 0)
        ? '추세·구름·매수 평균가가 대체로 위쪽을 가리키는 자리입니다.'
        : '서로 엇갈려 방향 확인이 필요한 자리입니다.');
    var line2 = (pieces.length ? pieces.join(', ') + '. ' : '') + verdict;

    var stT = d.stTrend ? d.stTrend[i] : null;
    var flip = 0;
    if (has(stT)) { for (var k = i; k > 0; k--) { if (d.stTrend[k] === stT) flip++; else break; } }
    var stTxt = !has(stT) ? '' : (stT > 0
      ? '슈퍼트렌드 상승(' + flip + '봉 전 전환)' : '슈퍼트렌드 하락(' + flip + '봉 전 전환)');
    var c10 = chart10For(o);
    var c10Txt = c10 ? '13대 기법 종합 ' + fmt(c10.score, 1) + '점(' + (c10.verdict || '—') + ')' : '';
    var action;
    if (c10 && c10.score >= 62 && r60 !== null && r60 >= 0 && r200 !== null && r200 >= 0) {
      action = '추세를 따라 분할 매수 쪽이 유리합니다.';
    } else if (c10 && c10.score >= 62) {
      action = '매수 신호지만 중기선(MA60·MA200) 아래라, 돌파를 확인한 뒤 비중을 늘리는 편이 안전합니다.';
    } else if (c10 && c10.score <= 42) {
      action = '반등이 나와도 추격 매수는 위험합니다. 최근 저점을 손절선으로 두고 비중을 줄이는 쪽입니다.';
    } else {
      action = '방향이 정해지지 않았습니다. 박스 상단 돌파나 하단 이탈을 기다리는 편이 낫습니다.';
    }
    var line3 = [stTxt, c10Txt].filter(function (x) { return !!x; }).join(' · ') +
      (stTxt || c10Txt ? ' — ' : '') + action;

    var tone = c10 && c10.kind === 'buy' ? 'buy' : (c10 && c10.kind === 'sell' ? 'sell' : 'neutral');
    var tag = c10 ? (c10.kind === 'buy' ? '매수 우위' : (c10.kind === 'sell' ? '매도 우위' : '중립·관망')) : '지표 계산 중';
    /* 결론 문장의 핵심 어구만 강조 — 문장 길이는 그대로. */
    line1 = hlPhrase(hlPhrase(line1, '정배열(MA20이 가장 위, MA200이 가장 아래)', 'bull'),
      '역배열(MA20이 가장 아래, MA200이 가장 위)', 'bear');
    line2 = hlPhrase(hlPhrase(hlPhrase(line2, '추세·구름·매수 평균가가 대체로 위쪽을 가리키는 자리입니다', 'bull'),
      '반등이 추세 전환인지 확인이 필요한 자리입니다', 'warn'),
      '서로 엇갈려 방향 확인이 필요한 자리입니다', 'key');
    line3 = hlPhrase(hlPhrase(hlPhrase(hlPhrase(line3, '추세를 따라 분할 매수 쪽이 유리합니다', 'bull'),
      '추격 매수는 위험합니다', 'bear'),
      '돌파를 확인한 뒤 비중을 늘리는 편이 안전합니다', 'warn'),
      '박스 상단 돌파나 하단 이탈을 기다리는 편이 낫습니다', 'key');
    var shownBars = (typeof c.time !== 'undefined' && STATE.period) ? Math.min(n, ((PERIODS.filter(function (p) {
      return p.key === STATE.period; })[0] || {}).bars || n)) : n;
    return ciHtml({
      title: '현재 차트 모양 해석', tag: tag, tone: tone,
      rows: [{ label: '추세 자리', text: line1 }, { label: '구름·밴드', text: line2 }, { label: '추세 신호', text: line3 }],
      foot: '일봉 ' + n + '봉 전체에서 계산(보이는 구간 최근 ' + shownBars + '봉) · 지표 토글과 무관하게 같은 값 · ' +
        (cur.kind === 'stock' ? cur.name + ' ' + cur.code : cur.name)
    });
  }

  /* ================================================================
     2026-12-06 · 실전 3종 — 13대 기법 점수 체계는 그대로 두고 그 위에 얹는 판정
     ① 📊 가격대별 매물대(Volume Profile) — 최근 250봉 시·저 범위에 거래량을 24구간으로 배분
     ② 🏆 지수 대비 상대강도(RS·Mansfield) — 국내 KOSPI/KOSDAQ, 미국 S&P500/NASDAQ 기준
     ③ 🕰️ 일봉·주봉 멀티타임프레임 일치 — 250봉을 주 단위로 묶어 주봉 추세를 따로 본다
     값이 모자라면 추정하지 않고 '데이터 부족'으로 비운다.
     ================================================================ */
  var VP_BARS = 250, VP_BUCKETS = 24;
  var RS_BENCH_ETF = { QQQ: 'NDX', TQQQ: 'NDX', QLD: 'NDX', SMH: 'SOX', SOXL: 'SOX', SOXS: 'SOX' };

  function vpCalc(candles, bars, buckets) {
    var h = (candles && candles.high) || [], l = (candles && candles.low) || [],
      v = (candles && candles.volume) || [], c = (candles && candles.close) || [];
    var n = Math.min(h.length, l.length, v.length, c.length);
    if (n < 30) return null;
    var from = Math.max(0, n - (bars || VP_BARS));
    var lo = Infinity, hi = -Infinity, i, j, i0, i1;
    for (i = from; i < n; i++) {
      if (l[i] > 0 && l[i] < lo) lo = l[i];
      if (h[i] > 0 && h[i] > hi) hi = h[i];
    }
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) return null;
    var B = buckets || VP_BUCKETS, step = (hi - lo) / B;
    var bins = new Array(B).fill(0), total = 0;
    for (i = from; i < n; i++) {
      var vol = v[i] || 0;
      if (!vol) continue;
      total += vol;
      // 봉 하나의 거래량은 그 봉의 시·저 범위에 고르게 나눠 담는다(종가 한 칸에 몰아넣지 않는다).
      var a = Math.max(lo, Math.min(hi, l[i])), b = Math.max(lo, Math.min(hi, h[i]));
      i0 = Math.min(B - 1, Math.floor((a - lo) / step));
      i1 = Math.min(B - 1, Math.floor((b - lo) / step));
      var cnt = i1 - i0 + 1;
      for (j = i0; j <= i1; j++) bins[j] += vol / cnt;
    }
    if (!total) return null;
    var poc = 0;
    for (i = 1; i < B; i++) if (bins[i] > bins[poc]) poc = i;
    // 밸류에어리어 70% — 최대 매물대에서 이웃 칸을 큰 쪽부터 채운다.
    var aLo = poc, aHi = poc, acc = bins[poc];
    while (acc < total * 0.7 && (aLo > 0 || aHi < B - 1)) {
      var up = aHi < B - 1 ? bins[aHi + 1] : -1, dn = aLo > 0 ? bins[aLo - 1] : -1;
      if (up >= dn) { aHi++; acc += up; } else { aLo--; acc += dn; }
    }
    var mid = function (k) { return lo + step * (k + 0.5); };
    var close = c[n - 1], above = 0, sup = null, res = null;
    for (i = 0; i < B; i++) {
      var px = mid(i);
      if (px > close) {
        above += bins[i];
        if (i !== poc && (res === null || bins[i] > bins[res])) res = i;   // POC 는 따로 보여 주므로 뺀다
      } else if (i !== poc && (sup === null || bins[i] > bins[sup])) sup = i;
    }
    // 매물 벽 — 최대 매물대 바로 옆 칸은 빼고 거래량 상위 3칸
    var wallBins = [];
    for (i = 0; i < B; i++) if (Math.abs(i - poc) > 1) wallBins.push(i);
    wallBins.sort(function (x, y) { return bins[y] - bins[x]; });
    return {
      lo: lo, hi: hi, step: step, bins: bins, B: B, total: total, close: close,
      poc: poc, pocPrice: mid(poc), pocShare: bins[poc] / total * 100,
      vaLo: mid(aLo), vaHi: mid(aHi), vaShare: acc / total * 100, abovePct: above / total * 100,
      supBin: sup, resBin: res,
      sup: sup === null ? null : mid(sup), supShare: sup === null ? 0 : bins[sup] / total * 100,
      res: res === null ? null : mid(res), resShare: res === null ? 0 : bins[res] / total * 100,
      walls: wallBins.slice(0, 3).map(function (k) { return { price: mid(k), share: bins[k] / total * 100 }; }),
      bars: n - from
    };
  }

  function vpSvgHtml(vp) {
    var W = 240, H = 160, B = vp.B, rowH = H / B;
    var maxV = 0, i;
    for (i = 0; i < B; i++) if (vp.bins[i] > maxV) maxV = vp.bins[i];
    if (!maxV) return '';
    var yOf = function (p) { return H - (p - vp.lo) / (vp.hi - vp.lo) * H; };
    var rects = '';
    for (i = 0; i < B; i++) {
      var w = Math.max(1, vp.bins[i] / maxV * (W - 3));
      var yy = H - (i + 1) * rowH + 0.5, hh = Math.max(1.2, rowH - 1.0);
      var k = 'vp-bar' + (i === vp.poc ? ' poc' : (i === vp.supBin ? ' sup' : (i === vp.resBin ? ' res' : '')));
      rects += '<rect class="' + k + '" x="0" y="' + yy.toFixed(1) + '" width="' + w.toFixed(1) +
        '" height="' + hh.toFixed(1) + '" rx="1"></rect>';
    }
    var vaTop = yOf(vp.vaHi), vaH = Math.max(1, yOf(vp.vaLo) - vaTop);
    var pocY = yOf(vp.pocPrice), curY = yOf(vp.close);
    return '<svg class="vp-svg" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" ' +
      'aria-label="가격대별 거래량 분포">' +
      '<rect class="vp-va" x="0" y="' + vaTop.toFixed(1) + '" width="' + W + '" height="' + vaH.toFixed(1) + '"></rect>' +
      rects +
      '<line class="vp-poc" x1="0" y1="' + pocY.toFixed(1) + '" x2="' + W + '" y2="' + pocY.toFixed(1) + '"></line>' +
      '<line class="vp-cur" x1="0" y1="' + curY.toFixed(1) + '" x2="' + W + '" y2="' + curY.toFixed(1) + '"></line>' +
      '</svg>';
  }

  function vpBoxHtml(cur, isIndex) {
    var o = cur.obj;
    var money = function (v) { return v === null || v === undefined ? '—' : fmtLevel(v, cur.currency, isIndex); };
    var vp = vpCalc(o.candles, VP_BARS, VP_BUCKETS);
    var head = '<div class="p3-h"><b>📊 가격대별 매물대</b><span>최근 ' +
      (vp ? vp.bars : VP_BARS) + '봉 · ' + VP_BUCKETS + '구간</span></div>';
    if (!vp) {
      return '<div class="p3-box">' + head + '<div class="p3-empty">거래량 데이터가 모자라 매물대를 계산할 수 없어요.</div></div>';
    }
    var rel = (vp.close / vp.pocPrice - 1) * 100;
    var verdict, vkind;
    if (Math.abs(rel) <= 1) {
      vkind = 'neutral';
      verdict = hl('현재가가 최대 매물대에 붙어 있어요', 'warn') + ' — 위로 벗어나면 지지, 아래로 밀리면 저항이 돼요.';
    } else if (rel > 0) {
      vkind = 'buy';
      verdict = hl('현재가가 최대 매물대 위', 'bull') + '(+' + fmt(rel, 1) + '%) — 이 가격대가 지지선 역할을 해요.';
    } else {
      vkind = 'sell';
      verdict = hl('현재가가 최대 매물대 아래', 'bear') + '(' + fmt(rel, 1) + '%) — 위쪽에 매물 ' +
        fmt(vp.abovePct, 0) + '%가 남아 반등할 때 저항이 돼요.';
    }
    var wallTxt = vp.walls.map(function (w) {
      return money(w.price) + ' <em>' + fmt(w.share, 0) + '%</em>';
    }).join(' · ');
    return '<div class="p3-box">' + head +
      '<div class="vp-wrap">' + vpSvgHtml(vp) + '</div>' +
      '<div class="vp-legend"><span class="lg poc">최대 매물대</span><span class="lg cur">현재가</span>' +
      '<span class="lg va">매물 70% 구간 ' + money(vp.vaLo) + '~' + money(vp.vaHi) + '</span></div>' +
      '<div class="p3-kv3">' +
      '<div><span>최대 매물대(POC)</span><b>' + money(vp.pocPrice) + '</b><em>전체의 ' + fmt(vp.pocShare, 0) + '%</em></div>' +
      '<div><span>지지 매물</span><b>' + money(vp.sup) + '</b><em>' + (vp.sup === null ? '—' : fmt(vp.supShare, 0) + '%') + '</em></div>' +
      '<div><span>저항 매물</span><b>' + money(vp.res) + '</b><em>' + (vp.res === null ? '—' : fmt(vp.resShare, 0) + '%') + '</em></div>' +
      '</div>' +
      '<p class="p3-line ' + vkind + '">' + verdict + '</p>' +
      '<p class="p3-sub">주요 매물 벽 ' + (wallTxt || '—') + ' · 가격 범위 ' + money(vp.lo) + '~' + money(vp.hi) + '</p>' +
      '</div>';
  }

  /* ---- ② 지수 대비 상대강도(RS · Mansfield) ---- */
  function rsBenchOf(cur) {
    var d = STATE.data || {}, o = cur.obj, key;
    if (cur.kind === 'index') {
      key = o.key === 'KOSPI' ? 'KOSDAQ' : (o.key === 'KOSDAQ' ? 'KOSPI'
        : (o.market === 'US' ? (o.key === 'SP500' ? 'NDX' : 'SP500') : 'SP500'));
    } else if (o.market === 'US') {
      key = RS_BENCH_ETF[o.code] || 'SP500';
    } else {
      key = (o.krx === 'KOSDAQ') ? 'KOSDAQ' : 'KOSPI';
    }
    var list = d.indices || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i];
    return null;
  }

  function rsCalc(cur, bench) {
    var c = (cur.obj && cur.obj.candles) || {}, b = (bench && bench.candles) || {};
    var ct = c.time || [], cc = c.close || [], bt = b.time || [], bc = b.close || [];
    if (!ct.length || !bt.length) return null;
    var bmap = {}, i;
    for (i = 0; i < bt.length; i++) bmap[bt[i]] = bc[i];
    var time = [], s = [], m = [];
    for (i = 0; i < ct.length; i++) {
      if (bmap[ct[i]]) { time.push(ct[i]); s.push(cc[i]); m.push(bmap[ct[i]]); }
    }
    var n = time.length;
    if (n < 30) return null;
    var ret = function (arr, k) { return (n - 1 - k) < 0 ? null : (arr[n - 1] / arr[n - 1 - k] - 1) * 100; };
    var out = { n: n, periods: [] };
    [20, 60, 120].forEach(function (k) {
      var a = ret(s, k), bb = ret(m, k);
      out.periods.push({ d: k, s: a, i: bb, ex: (a === null || bb === null) ? null : a - bb });
    });
    var ratio = [];
    for (i = 0; i < n; i++) ratio.push(m[i] ? s[i] / m[i] : null);
    var win = n >= 200 ? 200 : (n >= 60 ? 60 : 0);
    if (win) {
      var ma = sma(ratio, win)[n - 1];
      out.maWin = win;
      out.mansfield = (ma && isFinite(ma)) ? (ratio[n - 1] / ma - 1) * 100 : null;
    } else {
      out.maWin = 0;
      out.mansfield = null;
    }
    out.spark = ratio.slice(Math.max(0, n - 60));
    return out;
  }

  function sparkLine(vals, w, h) {
    var min = Infinity, max = -Infinity, i;
    for (i = 0; i < vals.length; i++) { if (vals[i] < min) min = vals[i]; if (vals[i] > max) max = vals[i]; }
    var rng = (max - min) || 1;
    return vals.map(function (v, k) {
      var x = vals.length === 1 ? 0 : k / (vals.length - 1) * w;
      var y = h - 1 - (v - min) / rng * (h - 2);
      return x.toFixed(2) + ',' + y.toFixed(2);
    }).join(' ');
  }

  function rsBoxHtml(cur, isIndex) {
    var head = '<div class="p3-h"><b>🏆 지수 대비 상대강도</b><span class="rs-bench"></span></div>';
    var bench = rsBenchOf(cur);
    if (!bench) return '<div class="p3-box">' + head + '<div class="p3-empty">비교할 기준 지수 시계열이 없어요.</div></div>';
    var rs = rsCalc(cur, bench);
    head = '<div class="p3-h"><b>🏆 지수 대비 상대강도</b><span>기준 ' + bench.name + '</span></div>';
    if (!rs) return '<div class="p3-box">' + head + '<div class="p3-empty">기준 지수와 겹치는 일봉이 30봉 미만이라 계산할 수 없어요.</div></div>';
    var ex = rs.periods.map(function (p) { return p.ex; });
    var valid = ex.filter(function (v) { return v !== null; }).length;
    var hits = ex.filter(function (v) { return v !== null && v > 0; }).length +
      ((rs.mansfield !== null && rs.mansfield > 0) ? 1 : 0);
    var tot = valid + (rs.mansfield !== null ? 1 : 0);
    var kind = 'neutral', badge;
    if (tot && hits >= tot - 1) { kind = 'buy'; badge = '🏆 시장을 이기는 주도주'; }
    else if (hits <= 1) { kind = 'sell'; badge = '📉 지수 대비 약세'; }
    else { kind = 'neutral'; badge = '➖ 지수와 비슷한 흐름'; }
    var chips = rs.periods.map(function (p) {
      return '<div class="rs-chip ' + (p.ex === null ? 'flat' : cls(p.ex)) + '"><span>' + p.d + '일</span>' +
        '<b>' + (p.ex === null ? '—' : signed(p.ex, 1) + '%p') + '</b></div>';
    }).join('');
    var mans = rs.mansfield === null ? '—' : signed(rs.mansfield, 1);
    var mansNote = rs.maWin === 200 ? '200일선 대비' : (rs.maWin === 60 ? '60일선 대비(200봉 미만)' : '계산 불가');
    var line = kind === 'buy'
      ? hlPhrase('오를 때 지수보다 더 오르고 빠질 때 덜 빠지는 쪽이에요.', '지수보다 더 오르고 빠질 때 덜 빠지는 쪽', 'bull')
      : (kind === 'sell' ? hlPhrase('지수가 올라도 이 종목은 따라가지 못하고 있어요.', '따라가지 못하고', 'bear')
        : hlPhrase('지수와 비슷하게 움직여 따로 실적을 내기 어려운 구간이에요.', '따로 실적을 내기 어려운 구간', 'warn'));
    var tail = '';
    if (isIndex) tail = '<p class="p3-sub">지수끼리 비교 — 기준 ' + bench.name + ' 대비 초과 등락</p>';
    return '<div class="p3-box">' + head +
      '<div class="rs-top"><span class="p3-badge ' + kind + '">' + badge + '</span>' +
      '<span class="rs-mans">Mansfield <b class="' + (rs.mansfield === null ? 'flat' : cls(rs.mansfield)) + '">' + mans + '</b>' +
      '<em>' + mansNote + '</em></span></div>' +
      '<div class="rs-chips">' + chips + '</div>' +
      '<svg class="p3-spark" viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">' +
      '<polyline class="' + (ex[1] !== null && ex[1] >= 0 ? 'up' : 'down') + '" points="' + sparkLine(rs.spark, 100, 22) + '"></polyline></svg>' +
      '<p class="p3-line ' + kind + '">' + line + '</p>' + tail +
      '</div>';
  }

  /* ---- ③ 일봉·주봉 멀티타임프레임 일치 ---- */
  function weekCalc(candles) {
    var t = (candles && candles.time) || [], o = (candles && candles.open) || [],
      h = (candles && candles.high) || [], l = (candles && candles.low) || [],
      c = (candles && candles.close) || [], v = (candles && candles.volume) || [];
    var n = Math.min(t.length, h.length, l.length, c.length);
    if (n < 40) return null;
    var wk = [], curMon = null, i;
    for (i = 0; i < n; i++) {
      var dt = new Date(t[i] * 1000);
      var dow = (dt.getUTCDay() + 6) % 7;                       // 월요일 = 0
      var mon = Date.UTC(dt.getUTCFullYear(), dt.getUTCMonth(), dt.getUTCDate() - dow);
      if (mon !== curMon) {
        curMon = mon;
        wk.push({ t: mon, o: o[i], h: h[i], l: l[i], c: c[i], v: (v[i] || 0) });
      } else {
        var w = wk[wk.length - 1];
        if (h[i] > w.h) w.h = h[i];
        if (l[i] < w.l) w.l = l[i];
        w.c = c[i];
        w.v += (v[i] || 0);
      }
    }
    if (wk.length < 26) return null;
    var closes = wk.map(function (x) { return x.c; });
    var L = closes.length;
    var ma5S = sma(closes, 5), ma10S = sma(closes, 10), ma20S = sma(closes, 20);
    var macd = macdCalc(closes);
    var ma5 = ma5S[L - 1], ma10 = ma10S[L - 1], ma20 = ma20S[L - 1];
    var line = macd.line[L - 1], sig = macd.signal[L - 1], hist = macd.hist[L - 1];
    var score = 0, align = '혼조';
    if (ma5 !== null && ma10 !== null && ma20 !== null) {
      if (ma5 > ma10 && ma10 > ma20) { score += 2; align = '정배열'; }
      else if (ma5 < ma10 && ma10 < ma20) { score -= 2; align = '역배열'; }
    }
    if (ma20 !== null) score += closes[L - 1] > ma20 ? 1 : -1;
    if (ma10 !== null && ma10S[L - 4] !== null && ma10S[L - 4] !== undefined) score += ma10 > ma10S[L - 4] ? 1 : -1;
    if (hist !== null) score += hist > 0 ? 1 : -1;
    if (line !== null) score += line > 0 ? 1 : -1;
    return {
      weeks: L, ma5: ma5, ma10: ma10, ma20: ma20, align: align, line: line, signal: sig, hist: hist,
      score: score, trend: score >= 2 ? 'up' : (score <= -2 ? 'down' : 'mixed'),
      lastT: wk[L - 1].t, lastClose: wk[L - 1].c
    };
  }

  function mtfBadge(daily, weekly) {
    if (daily === 'buy' && weekly === 'up')
      return { k: 'buy', t: '✅ 일봉·주봉 동시 강세', sub: '신뢰도 높음', note: '두 시간대가 같은 방향이라 속임수 신호일 확률이 낮아요.' };
    if (daily === 'buy' && weekly === 'down')
      return { k: 'warn', t: '⚠️ 일봉 반등 · 주봉 하락', sub: '단기 반등 주의', note: '주봉은 아직 내려가는 중이라 반등이 길게 이어지기 어려워요.' };
    if (daily === 'buy')
      return { k: 'buy', t: '일봉 매수 · 주봉 혼조', sub: '확인 필요', note: '주봉이 방향을 정하지 못했으니 비중은 작게 시작하는 편이 좋아요.' };
    if (daily === 'sell' && weekly === 'down')
      return { k: 'sell', t: '🔻 일봉·주봉 동시 약세', sub: '신뢰도 높음', note: '두 시간대가 함께 내려가 반등보다 추가 하락 쪽에 무게가 실려요.' };
    if (daily === 'sell' && weekly === 'up')
      return { k: 'neutral', t: '일봉 조정 · 주봉 상승', sub: '눌림목 가능성', note: '큰 흐름은 살아 있어 지지 확인 뒤 접근할 자리예요.' };
    if (daily === 'sell')
      return { k: 'sell', t: '일봉 매도 · 주봉 혼조', sub: '주의', note: '주봉이 버텨 주지 못해 반등 탄력이 약한 구간이에요.' };
    if (weekly === 'up')
      return { k: 'neutral', t: '주봉 상승 유지', sub: '일봉은 관망', note: '큰 흐름은 위쪽이라 매수 신호가 나오면 따라가기 좋아요.' };
    if (weekly === 'down')
      return { k: 'neutral', t: '주봉 하락 · 일봉 관망', sub: '반등 제한', note: '크게 보면 내려가는 흐름이라 반등은 짧게 보는 편이 안전해요.' };
    return { k: 'neutral', t: '방향 미정', sub: '관망', note: '일봉·주봉 모두 방향이 없어 새 신호를 기다리는 구간이에요.' };
  }

  function mtfBoxHtml(cur, isIndex, c10) {
    var wk = weekCalc(cur.obj.candles);
    var head = '<div class="p3-h"><b>🕰️ 일봉·주봉 일치</b><span>주봉 10·20주선 · MACD</span></div>';
    if (!wk) return '<div class="p3-box">' + head + '<div class="p3-empty">주봉으로 묶을 일봉이 40봉 미만이라 계산할 수 없어요.</div></div>';
    head = '<div class="p3-h"><b>🕰️ 일봉·주봉 일치</b><span>주봉 ' + wk.weeks + '주 · 10·20주선</span></div>';
    var money = function (v) { return v === null || v === undefined ? '—' : fmtLevel(v, cur.currency, isIndex); };
    var daily = c10 && c10.kind ? c10.kind : 'neutral';
    var b = mtfBadge(daily, wk.trend);
    var dailyTxt = (c10 ? ('13대 기법 ' + fmt(c10.score, 1) + '점 · ' + (c10.verdict || '—')) : '일봉 점수 없음');
    var wkTxt = (wk.align || '혼조') + (wk.ma10 !== null && wk.ma20 !== null
      ? ' (10주 ' + money(wk.ma10) + ' · 20주 ' + money(wk.ma20) + ')' : '');
    var macdTxt = wk.hist === null ? '—' : ('MACD ' + signed(wk.line, 0) + ' · 히스토그램 ' + signed(wk.hist, 0) +
      ' (' + (wk.hist > 0 ? '상승 쪽' : '하락 쪽') + ')');
    return '<div class="p3-box">' + head +
      '<div class="mtf-badge ' + b.k + '"><b>' + b.t + '</b><em>' + b.sub + '</em></div>' +
      '<div class="mtf-rows">' +
      '<div class="mtf-row"><span>일봉</span><b>' + dailyTxt + '</b></div>' +
      '<div class="mtf-row"><span>주봉</span><b>' + wkTxt + '</b></div>' +
      '<div class="mtf-row"><span>MACD</span><b>' + macdTxt + '</b></div>' +
      '</div>' +
      '<p class="p3-line ' + (b.k === 'warn' ? 'warn' : b.k) + '">' + b.note + '</p>' +
      '</div>';
  }

  function proChart3Html(o, cur, isIndex, c10) {
    var bars = ((o.candles || {}).close || []).length;
    if (!bars) return '';
    return '<div class="card p3-card">' +
      '<div class="block-title">④ 실전 3종 분석 <span class="hint" style="font-weight:400">' +
      '매물대 · 상대강도 · 주봉 일치</span></div>' +
      '<div class="p3-grid">' + vpBoxHtml(cur, isIndex) + rsBoxHtml(cur, isIndex) + mtfBoxHtml(cur, isIndex, c10) + '</div>' +
      '<p class="p3-note">매물대는 봉마다의 거래량을 그날 시·저 범위에 나눠 담아 24구간으로 합산했고, ' +
      '상대강도는 같은 날짜의 기준 지수와 비교했습니다. 주봉은 일봉을 월~금으로 묶어 만들었어요' +
      (isIndex ? ' · 지수는 지수끼리 비교' : '') + '.</p>' +
      '</div>';
  }

  function renderChartTab() {
    /* 수집 데이터에 일봉이 없는 ETF — 일봉을 즉석 조회하는 동안은 요약 카드를 먼저 보여 준다.
       자동 재시도는 첫 조회 한 번뿐 — 실패하면 안내 + [다시 시도] 버튼만 남긴다(무한 반복 방지). */
    var tgt = STATE.target;
    if (tgt && tgt.type === 'stock' && !stockByCode(tgt.key) && etfByCode(tgt.key) && !etfStockOf(tgt.key)) {
      if (!etfHistOf(tgt.key)) loadEtfHistory(tgt.key);
      $('#chartBody').innerHTML =
        '<div class="chart-toolbar"><span class="pill">' + (etfMeta(tgt.key).name || tgt.key) + '</span>' +
        '<span class="pill">' + tgt.key + '</span>' +
        '<span class="pill">일봉 250봉 즉석 조회</span>' +
        '<button class="chip" type="button" data-targettab="etfall">📊 전체 ETF 목록으로</button></div>' +
        etfInstantPanel(tgt.key);
      $$('#chartBody [data-etfretry]').forEach(function (b) {
        b.addEventListener('click', function () { loadEtfHistory(b.getAttribute('data-etfretry'), true); });
      });
      $$('#chartBody [data-targettab]').forEach(function (b) {
        b.addEventListener('click', function () { switchTab(b.getAttribute('data-targettab')); });
      });
      return;
    }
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
    /* 국내 ETF 는 수집된 23종 + 목록에만 있는 1,171종까지 모두 고를 수 있게 한다(중복 없이). */
    function allEtfOpts() {
      var seen = {};
      (d.stocks || []).forEach(function (x) { seen[String(x.code)] = 1; });
      var list = etfList().filter(function (e) {
        return e && e.code && !seen[String(e.code)] && (!STATE.chartFavOnly || isFav(e.code));
      });
      var extra = list.map(function (e) {
        return '<option value="stock:' + e.code + '"' +
          (cur.kind === 'stock' && cur.obj.code === e.code ? ' selected' : '') + '>' +
          escHtml(e.name || e.code) + '</option>';
      }).join('');
      var body = stockOpts(function (x) { return isEtfAsset(x) && x.market === 'KR'; });
      var nBody = (d.stocks || []).filter(function (x) { return isEtfAsset(x) && x.market === 'KR'; }).length;
      // 선택된 ETF 가 목록 뒤쪽에 있어도 바로 보이도록 현재 종목을 맨 앞에 한 번 더 둔다(중복 값은 브라우저가 무시).
      var extraGroup = extra ? '<optgroup label="국내 ETF 전체 ' + fmt(list.length, 0) + '종' + favLabel + '">' + extra + '</optgroup>' : '';
      return (body ? '<optgroup label="국내 ETF(수집 ' + nBody + '종)' + favLabel + '">' + body + '</optgroup>' : '') + extraGroup;
    }
    var options = indexGroups +
      optGroup('국내 종목', function (x) { return !isEtfAsset(x) && x.market === 'KR'; }) +
      allEtfOpts() +
      optGroup('미국 종목', function (x) { return !isEtfAsset(x) && x.market === 'US'; }) +
      optGroup('미국 ETF', function (x) { return isEtfAsset(x) && x.market === 'US'; });

    var o = cur.obj;
    var isIndex = cur.kind === 'index';
    /* 현재가·전일대비·등락률은 실시간 연결(장중) 중이면 KIS 값으로 따로 보여 준다. 점수·신호는 수집 데이터 그대로. */
    var oDisp = isIndex ? o : rtDispObj(o);
    var liveBadge = isIndex ? '' : rtLiveBadge(cur.code);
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
        (etfDevOf(o)
          ? '<tr><td>NAV 괴리율</td><td>' + etfDevHtml(o) + '</td></tr>' : '') +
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

    var p100 = o.precision || null;
    var c10 = chart10For(o);
    var c10map = {};
    ((c10 && c10.items) || []).forEach(function (it) { c10map[it.key] = it; });
    var optS = optScoreOf(o);
    var kind3 = c10 ? c10.kind : triOfGrade((p100 && p100.grade) || sig.grade || 3);
    var score100 = c10 ? (c10.score - 50) * 2
      : ((p100 && typeof p100.score === 'number') ? p100.score
        : (typeof sig.score === 'number' ? sig.score * 10 : 0));
    var reasonItems = '';
    if (c10 && c10.items) {
      reasonItems = c10.items.map(function (it) {
        return '<li><span class="tri ' + it.bias + ' sm">' +
          (it.bias === 'buy' ? '매수' : (it.bias === 'sell' ? '매도' : '중립')) + '</span> ' +
          '<b>' + it.name + ' <em class="c10-w">' + it.weight + '%</em></b> — ' + it.note +
          ' <span class="c10-pts">' + fmt(it.score, 1) + '점</span></li>';
      }).join('');
    }
    if (!reasonItems) {
      reasonItems = (sig.reasons || []).map(function (r) { return '<li>' + r + '</li>'; }).join('');
    }

    $('#chartBody').innerHTML =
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
      verdictHeroHtml(oDisp, cur.currency, isIndex, c10) +
      planHtml(oDisp, cur.currency, isIndex) +
      (isIndex ? '' : newsEventsHtml(o)) +
      '<div class="sec-title">③ 차트로 모양 확인하기</div>' +
      techToggleHtml() +
      '<div class="chart-grid">' +
        '<div class="chart-stack">' +
          '<div class="pane-label"><span>' + cur.name + ' · ' + cur.code + '</span><span id="ohlcNow"></span></div>' +
          '<div id="priceChart"></div>' +
          chartShapeHtml(cur) +
          rsiPane +
          macdPane +
          stochPane +
        '</div>' +
        '<div class="signal-card">' +
          '<div class="signal-head"><div><div class="hint">' + (c10 ? '13대 기법 가중치 종합' : '기술적 지표 종합') + '</div>' +
          '<div class="signal-label"><span id="rtPxNow">' + (isIndex ? fmt(oDisp.close, 2) : fmtPrice(oDisp.close, cur.currency)) +
          ' <em class="chg ' + cls(oDisp.change_pct) + '">' + pct(oDisp.change_pct) + '</em></span>' + liveBadge + '</div></div>' +
          triPill(kind3, null, 'lg') + '</div>' +
          '<div class="hint" style="margin-top:6px">' + (TRI_HEAD[kind3] || '') + '</div>' +
          triBoardHtml(score100, kind3) +
          '<div class="price-levels">' + levels.map(function (l) {
            return '<div class="level"><span>' + l[0] + '</span><b>' +
              (isIndex ? fmt(l[1], 2) : fmtPrice(l[1], cur.currency)) + '</b></div>';
          }).join('') + '</div>' +
          '<details class="sig-detail"><summary>이렇게 판단했어요 (13가지 기법 · 가중치)</summary>' +
          '<ul class="reason-list">' + reasonItems + '</ul></details>' +
          '<div class="badges" style="margin-top:12px">' +
          '<span class="badge">' + (o.trend || '—') + '</span><span class="badge">' + (o.ma_alignment || '—') + '</span>' +
          '<span class="badge">RSI ' + fmt(o.rsi14, 1) + '</span>' +
          '<span class="badge">거래량 ' + fmt(o.volume_ratio, 2) + '배</span></div>' +
          '<div class="c10-quick">' + ['vwap', 'mfi', 'supertrend'].map(function (kk) {
            var it = c10map[kk];
            if (!it) return '';
            return '<div class="cq-row"><span>' + it.name + '</span><b class="' + it.bias + '">' + it.value + '</b></div>';
          }).join('') +
          (optS !== null && optS !== undefined
            ? '<div class="cq-row cq-opt"><span>🎯 최적 가중치 점수</span><b class="' + (optS >= 62 ? 'buy' : (optS <= 42 ? 'sell' : 'neutral')) + '">' +
              fmt(optS, 1) + '점 · ' + (optS >= 62 ? '매수 우위' : (optS <= 42 ? '매도 우위' : '중립')) +
              ' <em>(표준 ' + fmt(c10 ? c10.score : null, 1) + '점)</em></b></div>' : '') +
          '</div>' +
          '<div style="margin-top:14px">' + fundamentals + '</div>' +
        '</div>' +
      '</div>' +
      proChart3Html(o, cur, isIndex, c10) +
      chart10GuideHtml(c10) +
      backtestHtml(o) +
      axisCardsHtml(o.precision) +
      precisionIndicatorsHtml(o.precision, cur.currency, isIndex) +
      foldNote('판단 기준·시세 출처',
        '매수·매도 판단은 이동평균선(14%)·일목균형표(11%)·슈퍼트렌드(11%)·MACD(10%)·VWAP(10%)·OBV(9%)·' +
        'MFI(8%)·ADX(8%)·RSI(7%)·스토캐스틱(5%)·볼린저밴드(3%)·CCI(2%)·피보나치(2%) 13대 기법을 각각 0~100점으로 점수화하고 가중치를 곱해 100점 만점으로 합산한 참고 시그널입니다. ' +
        '추세·모멘텀·변동성·수급 4축 점수는 보조로 함께 봅니다. ' +
        '지지·저항과 목표·손절 가격대는 일봉 실데이터(이동평균·볼린저밴드·일목균형표·스윙 고저점·피보나치·피봇·ATR)로 계산한 참고 수치입니다.<br>' +
        '시세: ' + (cur.kind === 'stock' && o.asset_type === 'ETF' && o.market === 'KR'
          ? 'NAVER ETF(현재가)/Yahoo(일봉)'
          : (cur.kind === 'stock' && o.market === 'KR' ? 'NAVER(종가)/Yahoo(일봉)' : 'Yahoo Finance')) +
        (o.close_source_note ? ' — ' + o.close_source_note : '') +
        (cur.lastBar ? '<br>마지막 봉(' + cur.lastBar.date + ') 시·고·저는 ' + cur.lastBar.source + '로 보완' : ''));

    var sel = $('#symbolSelect');
    if (sel) {
      sel.addEventListener('change', function () {
        var v = sel.value.split(':');
        STATE.target = { type: v[0], key: v[1] };
        if (v[0] === 'stock') STATE.reportCode = v[1];   // 📋 종합 투자 리포트도 같은 종목으로
        renderChartTab();
        pushHistory();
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

    $$('.tech-toggle [data-tech], tr[data-tech], .tech-guide [data-tech]').forEach(function (b) {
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

  /* ================================================================
     10대 차트 기법 · 가중치 100점 점수 (파이썬 scripts/fetch_data.py 와 같은 수식)
     · 기법별 0~100점(50=중립) × 가중치(합 100) → 종합 0~100점
     · 62점 이상 매수 신호, 42점 이하 청산 신호(신호 백테스트도 같은 규칙)
     ================================================================ */
  var C10 = [
    { key: 'ma', name: '이동평균선', w: 14, sub: 'MA 5·20·60·200' },
    { key: 'ichimoku', name: '일목균형표', w: 11, sub: '전환 9 · 기준 26 · 구름 52' },
    { key: 'supertrend', name: '슈퍼트렌드', w: 11, sub: 'ATR 10 · 배수 3.0' },
    { key: 'macd', name: 'MACD', w: 10, sub: '12·26·9' },
    { key: 'vwap', name: 'VWAP(20·60일)', w: 10, sub: '거래량 가중 평균가' },
    { key: 'obv', name: 'OBV 거래량 누적', w: 9, sub: '종가 방향 × 거래량 누적' },
    { key: 'mfi', name: 'MFI 자금흐름', w: 8, sub: '14일' },
    { key: 'adx', name: 'ADX 추세강도+DI', w: 8, sub: '14 · +DI / -DI' },
    { key: 'rsi', name: 'RSI', w: 7, sub: '14일' },
    { key: 'stoch', name: '스토캐스틱 %K/%D', w: 5, sub: '14 · 3 · 3' },
    { key: 'boll', name: '볼린저 밴드', w: 3, sub: '20일 · ±2σ' },
    { key: 'cci', name: 'CCI', w: 2, sub: '20일' },
    { key: 'fib', name: '피보나치 되돌림', w: 2, sub: '최근 120봉 스윙' }
  ];
  var C10_BUY = 62, C10_SELL = 42;
  var C10_MAP = {};
  C10.forEach(function (t) { C10_MAP[t.key] = t; });

  function c1(x) {
    if (x === null || x === undefined || !isFinite(x)) return 0;
    return x < -1 ? -1 : (x > 1 ? 1 : x);
  }
  function clampv(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function sgn(x) { return (x === null || x === undefined) ? 0 : (x > 0 ? 1 : (x < 0 ? -1 : 0)); }
  function lvText(v) { return (v === null || v === undefined || !isFinite(v)) ? '—' : (Math.abs(v) >= 1000 ? fmt(v, 0) : fmt(v, 2)); }

  function obvCalc(closes, vols) {
    var out = new Array(closes.length).fill(0);
    for (var i = 1; i < closes.length; i++) {
      var prev = out[i - 1];
      if (closes[i] > closes[i - 1]) out[i] = prev + (vols[i] || 0);
      else if (closes[i] < closes[i - 1]) out[i] = prev - (vols[i] || 0);
      else out[i] = prev;
    }
    return out;
  }

  function cciCalc(highs, lows, closes, n) {
    n = n || 20;
    var size = closes.length, tp = [], i, j;
    for (i = 0; i < size; i++) tp.push((highs[i] + lows[i] + closes[i]) / 3);
    var base = sma(tp, n), out = new Array(size).fill(null);
    for (i = n - 1; i < size; i++) {
      if (base[i] === null) continue;
      var md = 0;
      for (j = i - n + 1; j <= i; j++) md += Math.abs(tp[j] - base[i]);
      md = md / n;
      out[i] = md === 0 ? null : (tp[i] - base[i]) / (0.015 * md);
    }
    return out;
  }

  function atrSmaCalc(highs, lows, closes, n) {
    n = n || 14;
    var size = closes.length, tr = new Array(size).fill(0);
    if (!size) return [];
    tr[0] = highs[0] - lows[0];
    for (var i = 1; i < size; i++) {
      tr[i] = Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1]));
    }
    return sma(tr, n);
  }

  function adxCalc(highs, lows, closes, n) {
    n = n || 14;
    var size = closes.length, i;
    var none = { adx: new Array(size).fill(null), pdi: new Array(size).fill(null), ndi: new Array(size).fill(null) };
    if (size < n * 2 + 1) return none;
    var trs = new Array(size).fill(0), pdm = new Array(size).fill(0), ndm = new Array(size).fill(0);
    for (i = 1; i < size; i++) {
      var up = highs[i] - highs[i - 1], dn = lows[i - 1] - lows[i];
      pdm[i] = (up > dn && up > 0) ? up : 0;
      ndm[i] = (dn > up && dn > 0) ? dn : 0;
      trs[i] = Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1]));
    }
    var atrS = new Array(size).fill(null), pdiS = new Array(size).fill(null),
      ndiS = new Array(size).fill(null), dxS = new Array(size).fill(null);
    var s0 = 0, spd = 0, snd = 0;
    for (i = 1; i <= n; i++) { s0 += trs[i]; spd += pdm[i]; snd += ndm[i]; }
    atrS[n] = s0;
    for (i = n; i < size; i++) {
      if (i > n) {
        atrS[i] = atrS[i - 1] - atrS[i - 1] / n + trs[i];
        spd = spd - spd / n + pdm[i];
        snd = snd - snd / n + ndm[i];
      }
      var a = atrS[i];
      if (a && a > 0) {
        pdiS[i] = 100 * spd / a;
        ndiS[i] = 100 * snd / a;
        var ssum = pdiS[i] + ndiS[i];
        dxS[i] = ssum ? (100 * Math.abs(pdiS[i] - ndiS[i]) / ssum) : null;
      }
    }
    var adxS = new Array(size).fill(null), valid = [];
    for (i = n; i < size; i++) if (dxS[i] !== null) valid.push(i);
    if (valid.length >= n) {
      var seed = valid.slice(0, n), acc = 0;
      seed.forEach(function (k) { acc += dxS[k]; });
      adxS[seed[n - 1]] = acc / n;
      for (var pos = n; pos < valid.length; pos++) {
        var idx = valid[pos], prev = adxS[valid[pos - 1]];
        if (prev === null) continue;
        adxS[idx] = (prev * (n - 1) + (dxS[idx] || 0)) / n;
      }
    }
    return { adx: adxS, pdi: pdiS, ndi: ndiS };
  }

  function ichimokuCalc(highs, lows, closes) {
    var size = closes.length, shift = 26, i, j;
    function mid(at, n) {
      if (at < n - 1) return null;
      var hh = -Infinity, ll = Infinity;
      for (j = at - n + 1; j <= at; j++) { if (highs[j] > hh) hh = highs[j]; if (lows[j] < ll) ll = lows[j]; }
      return (hh + ll) / 2;
    }
    var tenkan = [], kijun = [], spanA = new Array(size).fill(null), spanB = new Array(size).fill(null);
    for (i = 0; i < size; i++) {
      tenkan.push(mid(i, 9));
      kijun.push(mid(i, 26));
    }
    for (i = shift; i < size; i++) {
      var t = tenkan[i - shift], k = kijun[i - shift], b = mid(i - shift, 52);
      spanA[i] = (t === null || k === null) ? null : (t + k) / 2;
      spanB[i] = b;
    }
    return { tenkan: tenkan, kijun: kijun, spanA: spanA, spanB: spanB };
  }

  function atrWilderCalc(highs, lows, closes, n) {
    n = n || 10;
    var size = closes.length, out = new Array(size).fill(null);
    if (size < n) return out;
    var tr = new Array(size).fill(0);
    tr[0] = highs[0] - lows[0];
    for (var i = 1; i < size; i++) {
      tr[i] = Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1]));
    }
    var s = 0;
    for (i = 0; i < n; i++) s += tr[i];
    out[n - 1] = s / n;
    for (i = n; i < size; i++) out[i] = (out[i - 1] * (n - 1) + tr[i]) / n;
    return out;
  }

  function vwapCalc(highs, lows, closes, vols, n) {
    var size = closes.length, out = new Array(size).fill(null), tp = [];
    var i, pv = 0, vv = 0;
    for (i = 0; i < size; i++) tp.push((highs[i] + lows[i] + closes[i]) / 3);
    for (i = 0; i < size; i++) {
      var v = vols[i] || 0;
      pv += tp[i] * v; vv += v;
      if (i >= n) { var v0 = vols[i - n] || 0; pv -= tp[i - n] * v0; vv -= v0; }
      if (i >= n - 1 && vv > 0) out[i] = pv / vv;
    }
    return out;
  }

  function mfiCalc(highs, lows, closes, vols, n) {
    n = n || 14;
    var size = closes.length, out = new Array(size).fill(null), tp = [], pos = new Array(size).fill(0), neg = new Array(size).fill(0);
    var i, j;
    for (i = 0; i < size; i++) tp.push((highs[i] + lows[i] + closes[i]) / 3);
    for (i = 1; i < size; i++) {
      var flow = tp[i] * (vols[i] || 0);
      if (tp[i] > tp[i - 1]) pos[i] = flow;
      else if (tp[i] < tp[i - 1]) neg[i] = flow;
    }
    for (i = n; i < size; i++) {
      var mp = 0, mn = 0;
      for (j = i - n + 1; j <= i; j++) { mp += pos[j]; mn += neg[j]; }
      if (mp + mn <= 0) out[i] = 50;
      else if (mn <= 0) out[i] = 100;
      else out[i] = 100 - 100 / (1 + mp / mn);
    }
    return out;
  }

  function supertrendCalc(highs, lows, closes, period, mult) {
    period = period || 10; mult = mult || 3;
    var size = closes.length;
    var upper = new Array(size).fill(null), lower = new Array(size).fill(null),
        line = new Array(size).fill(null), trend = new Array(size).fill(0);
    var atr = atrWilderCalc(highs, lows, closes, period), i;
    for (i = 0; i < size; i++) {
      if (i < period || atr[i] === null || atr[i] === undefined) continue;
      var hl2 = (highs[i] + lows[i]) / 2, up = hl2 + mult * atr[i], lo = hl2 - mult * atr[i];
      if (upper[i - 1] === null || trend[i - 1] === 0) {
        upper[i] = up; lower[i] = lo; trend[i] = closes[i] >= hl2 ? 1 : -1;
      } else {
        var pu = upper[i - 1], pl = lower[i - 1];
        upper[i] = (up < pu || closes[i - 1] > pu) ? up : pu;
        lower[i] = (lo > pl || closes[i - 1] < pl) ? lo : pl;
        if (trend[i - 1] > 0) trend[i] = closes[i] < lower[i] ? -1 : 1;
        else trend[i] = closes[i] > upper[i] ? 1 : -1;
      }
      line[i] = trend[i] > 0 ? lower[i] : upper[i];
    }
    return { upper: upper, lower: lower, line: line, trend: trend, atr: atr };
  }

  function chart10Series(candles) {
    var closes = (candles && candles.close) || [], highs = (candles && candles.high) || [],
      lows = (candles && candles.low) || [], vols = (candles && candles.volume) || [];
    var n = closes.length;
    var arr = { close: closes, high: highs, low: lows, vol: vols, time: (candles && candles.time) || [] };
    C10.forEach(function (t) { arr[t.key] = new Array(n).fill(50); });
    arr.total = new Array(n).fill(50);
    if (n < 30) return arr;

    var ma20 = sma(closes, 20), ma60 = sma(closes, 60), ma120 = sma(closes, 120), ma200 = sma(closes, 200);
    var macd = macdCalc(closes), line = macd.line, hist = macd.hist;
    var rsiS = rsiCalc(closes, 14);
    var bb = bollCalc(closes, 20, 2);
    var st = stochCalc(highs, lows, closes, 14, 3, 3), stK = st.k, stD = st.d;
    var adx = adxCalc(highs, lows, closes, 14), adxS = adx.adx, pdiS = adx.pdi, ndiS = adx.ndi;
    var atrS = atrSmaCalc(highs, lows, closes, 14);
    var obv = obvCalc(closes, vols);
    var cci = cciCalc(highs, lows, closes, 20);
    var ich = ichimokuCalc(highs, lows, closes);
    var vwap20 = vwapCalc(highs, lows, closes, vols, 20), vwap60 = vwapCalc(highs, lows, closes, vols, 60);
    var mfiS = mfiCalc(highs, lows, closes, vols, 14);
    var stf = supertrendCalc(highs, lows, closes, 10, 3);
    arr.detail = { ma20: ma20, ma60: ma60, ma120: ma120, ma200: ma200, macd: line, macdHist: hist,
      rsi: rsiS, bbU: bb.upper, bbL: bb.lower, k: stK, d: stD, adx: adxS, pdi: pdiS, ndi: ndiS,
      atr: atrS, obv: obv, cci: cci, tenkan: ich.tenkan, kijun: ich.kijun, spanA: ich.spanA, spanB: ich.spanB,
      vwap20: vwap20, vwap60: vwap60, mfi: mfiS, stTrend: stf.trend, stLine: stf.line,
      stUpper: stf.upper, stLower: stf.lower, stAtr: stf.atr };

    function gapOf(x, mult, atrV) {
      if (x === null || x === undefined || !atrV) return 0;
      return c1(x / atrV / (mult || 2));
    }
    for (var i = 0; i < n; i++) {
      var c = closes[i], a14 = atrS[i];
      // ① 이동평균선
      var align = 0;
      if (ma20[i] !== null && ma60[i] !== null && ma120[i] !== null) {
        align = 0.45 * gapOf(c - ma20[i], 2, a14) + 0.30 * gapOf(ma20[i] - ma60[i], 2, a14) + 0.25 * gapOf(ma60[i] - ma120[i], 2, a14);
      }
      var slope = 0;
      if (i >= 5 && ma20[i] !== null && ma20[i - 5]) slope = c1((ma20[i] / ma20[i - 5] - 1) * 100 / 3);
      var m200 = ma200[i] === null ? 0 : gapOf(c - ma200[i], 4, a14);
      arr.ma[i] = clampv(50 + 50 * (0.50 * align + 0.30 * slope + 0.20 * m200), 0, 100);

      // ② 일목균형표
      var cloud = 0, sa = ich.spanA[i], sb = ich.spanB[i];
      if (sa !== null && sb !== null && a14) {
        var top = Math.max(sa, sb), bot = Math.min(sa, sb);
        cloud = (c > top) ? c1((c - top) / a14 / 3) : ((c < bot) ? -c1((bot - c) / a14 / 3) : 0);
      }
      var tk = (ich.tenkan[i] === null || ich.kijun[i] === null) ? 0 : (a14 ? c1((ich.tenkan[i] - ich.kijun[i]) / a14 / 2) : 0);
      var chik = (i >= 26 && a14) ? c1((c - closes[i - 26]) / a14 / 3) : 0;
      arr.ichimoku[i] = clampv(50 + 50 * (0.45 * cloud + 0.30 * tk + 0.25 * chik), 0, 100);

      // ③ MACD
      var hs = 0;
      if (hist[i] !== null && hist[i] !== undefined) {
        var den = Math.max((atrS[i] || 0) * 0.6, 1e-9);
        hs = c1(hist[i] / den);
      }
      var z = (line[i] === null || line[i] === undefined) ? 0 : sgn(line[i]);
      var mom = (i >= 1 && hist[i] !== null && hist[i] !== undefined && hist[i - 1] !== null && hist[i - 1] !== undefined) ? sgn(hist[i] - hist[i - 1]) : 0;
      arr.macd[i] = clampv(50 + 50 * (0.5 * hs + 0.3 * z + 0.2 * mom), 0, 100);

      // ④ OBV
      var o1 = 0, o2 = 0;
      if (i >= 20) {
        var vsum = 0, os = 0, j;
        for (j = i - 19; j <= i; j++) { vsum += vols[j] || 0; os += obv[j]; }
        if (vsum > 0) {
          o1 = c1((obv[i] - obv[i - 20]) / vsum * 3);
          o2 = c1((obv[i] - os / 20) / (vsum / 20 * 3));
        }
      }
      arr.obv[i] = clampv(50 + 50 * (0.6 * o1 + 0.4 * o2), 0, 100);

      // ⑤ ADX
      var dd = 0;
      if (adxS[i] !== null && pdiS[i] !== null && ndiS[i] !== null) {
        var tot = pdiS[i] + ndiS[i];
        if (tot > 0) dd = (pdiS[i] - ndiS[i]) / tot * clampv(adxS[i] / 30, 0, 1);
      }
      arr.adx[i] = clampv(50 + 50 * dd, 0, 100);

      // ⑥ RSI
      arr.rsi[i] = (rsiS[i] === null || rsiS[i] === undefined) ? 50 : clampv(50 + (50 - rsiS[i]) * 0.8, 5, 95);

      // ⑦ 스토캐스틱
      var scv = 50;
      if (stK[i] !== null && stK[i] !== undefined && stD[i] !== null && stD[i] !== undefined) {
        scv = 50 + clampv((stK[i] - stD[i]) * 1.5, -20, 20);
        if (stK[i] < 20 && stK[i] > stD[i]) scv += 12;
        if (stK[i] > 80 && stK[i] < stD[i]) scv -= 12;
        if (stK[i] <= 5) scv += 8;
        if (stK[i] >= 95) scv -= 8;
      }
      arr.stoch[i] = clampv(scv, 0, 100);

      // ⑧ 볼린저
      var bu = bb.upper[i], bl = bb.lower[i];
      if (bu !== null && bl !== null && (bu - bl) > 0) {
        arr.boll[i] = clampv(100 - (c - bl) / (bu - bl) * 100, 0, 100);
      }

      // ⑨ CCI
      arr.cci[i] = (cci[i] === null || cci[i] === undefined) ? 50 : clampv(50 - cci[i] / 4, 0, 100);

      // ⑩ 피보나치
      var loW = Math.max(0, i - 119), hiV = -Infinity, loV = Infinity;
      for (var q = loW; q <= i; q++) { if (highs[q] > hiV) hiV = highs[q]; if (lows[q] < loV) loV = lows[q]; }
      var posv = hiV > loV ? (c - loV) / (hiV - loV) : 0.5;
      arr.fib[i] = clampv(20 + posv * 80, 0, 100);

      // ⑪ VWAP(20·60일)
      var v20 = vwap20[i], v60 = vwap60[i];
      var g20 = (v20 && a14) ? c1((c - v20) / a14 / 2.5) : 0;
      var g60 = (v60 && a14) ? c1((c - v60) / a14 / 3) : 0;
      var order = (v20 && v60) ? 0.5 * sgn(v20 - v60) : 0;
      arr.vwap[i] = clampv(50 + 50 * (0.42 * g20 + 0.33 * g60 + 0.25 * order), 0, 100);

      // ⑫ MFI(14일)
      var mfv = mfiS[i];
      if (mfv === null || mfv === undefined) {
        arr.mfi[i] = 50;
      } else {
        var msc = clampv(50 + (50 - mfv) * 0.8, 5, 95);
        if (mfv <= 25) msc += 8;
        if (mfv >= 80) msc -= 8;
        if (mfv > 50 && mfiS[i - 1] !== null && mfiS[i - 1] !== undefined && mfv > mfiS[i - 1]) msc += 6;
        arr.mfi[i] = clampv(msc, 0, 100);
      }

      // ⑬ 슈퍼트렌드(ATR 10 · 3.0)
      var stv = stf.trend[i], stl = stf.line[i];
      if (!stv || stl === null || stl === undefined || !c) {
        arr.supertrend[i] = 50;
      } else {
        var dist = stv > 0 ? ((c - stl) / c * 100) : ((stl - c) / c * 100);
        var fit = dist <= 0 ? 0 : Math.min(1, dist / 3);
        var flipped = i >= 2 && stf.trend[i - 1] !== stv;
        var ssc = stv > 0 ? (68 + 12 * fit + (flipped ? 6 : 0)) : (32 - 12 * fit - (flipped ? 6 : 0));
        arr.supertrend[i] = clampv(ssc, 0, 100);
      }

      var sumv = 0;
      C10.forEach(function (t) { sumv += arr[t.key][i] * t.w; });
      arr.total[i] = Math.round(sumv / 100 * 100) / 100;
    }
    return arr;
  }

  function c10Bias(sc) { return sc >= 55 ? 'buy' : (sc <= 45 ? 'sell' : 'neutral'); }

  function c10Kind(score) { return score >= C10_BUY ? 'buy' : (score <= C10_SELL ? 'sell' : 'neutral'); }

  /* 기법별 현재 값과 한 줄 해석 — 파이썬 chart10_block 과 같은 문구 */
  function c10ItemText(key, a, i) {
    var d = a.detail, c = a.close[i], sc = a[key][i];
    var out = { value: '', note: '' };
    if (key === 'ma') {
      out.value = 'MA20 ' + lvText(d.ma20[i]) + ' · MA60 ' + lvText(d.ma60[i]) + ' · MA200 ' + lvText(d.ma200[i]);
      out.note = sc >= 55 ? '짧은 평균선이 긴 평균선 위로 올라선 오름 흐름이에요.'
        : (sc <= 45 ? '짧은 평균선이 긴 평균선 아래로 내려선 내림 흐름이에요.' : '평균선이 엇갈려 방향을 정하지 못했어요.');
    } else if (key === 'ichimoku') {
      var sa = d.spanA[i], sb = d.spanB[i], where = '—';
      if (sa !== null && sb !== null) where = c > Math.max(sa, sb) ? '위' : (c < Math.min(sa, sb) ? '아래' : '안');
      out.value = '구름대 ' + where + ' · 전환선 ' + lvText(d.tenkan[i]) + ' / 기준선 ' + lvText(d.kijun[i]);
      out.note = sc >= 55 ? '가격이 구름대 위에서 전환선도 기준선을 웃돌아요.'
        : (sc <= 45 ? '가격이 구름대 아래에 머물고 있어요.' : '구름대 근처에서 방향을 찾고 있어요.');
    } else if (key === 'macd') {
      var m = d.macd[i], hh = d.macdHist[i];
      out.value = (m === null || m === undefined) ? '—'
        : 'MACD ' + (m >= 0 ? '+' : '') + fmt(m, 2) + ' · 히스토그램 ' + ((hh >= 0 ? '+' : '') + fmt(hh, 2));
      out.note = sc >= 55 ? '상승 힘(히스토그램)이 커지고 있어요.'
        : (sc <= 45 ? '하락 힘이 상승 힘보다 세요.' : '상승·하락 힘이 비슷해요.');
    } else if (key === 'obv') {
      var ch = 0;
      if (i >= 20) {
        var vsum = 0;
        for (var j = i - 19; j <= i; j++) vsum += a.vol[j] || 0;
        ch = vsum ? (d.obv[i] - d.obv[i - 20]) / vsum * 100 : 0;
      }
      var vs20 = 0, om = 0, av = 0, oi;
      if (i >= 19) {
        for (oi = i - 19; oi <= i; oi++) om += d.obv[oi];
        om = om / 20;
        for (oi = i - 19; oi <= i; oi++) av += a.vol[oi] || 0;
        av = av / 20;
        if (av) vs20 = (d.obv[i] - om) / (av * 3) * 100;
      }
      out.value = '20일 OBV ' + (ch >= 0 ? '+' : '') + fmt(ch, 1) + '% · 20일 평균 대비 ' + (vs20 > 0 ? '위' : (vs20 < 0 ? '아래' : '같음'));
      out.note = sc >= 55 ? '거래량이 20일 평균 흐름보다 매수 쪽으로 기울어 있어요.'
        : (sc <= 45 ? '거래량이 20일 평균 흐름보다 매도 쪽으로 기울어 있어요.' : '거래량은 20일 평균과 비슷한 수준이에요.');
    } else if (key === 'adx') {
      out.value = (d.adx[i] === null || d.adx[i] === undefined) ? '—'
        : 'ADX ' + fmt(d.adx[i], 1) + ' · +DI ' + fmt(d.pdi[i], 1) + ' / -DI ' + fmt(d.ndi[i], 1);
      if (d.adx[i] === null || d.adx[i] === undefined) out.note = '추세 강도를 계산하지 못했어요.';
      else if (d.adx[i] < 20) out.note = '아직 한 방향으로 힘이 모이지 않았어요(ADX ' + fmt(d.adx[i], 0) + ').';
      else if (Math.abs(d.pdi[i] - d.ndi[i]) < 4) out.note = '위·아래 힘이 거의 팽팽해요(ADX ' + fmt(d.adx[i], 0) + ').';
      else if (d.pdi[i] > d.ndi[i]) out.note = '추세가 위쪽으로 힘을 받고 있어요(ADX ' + fmt(d.adx[i], 0) + ').';
      else out.note = '추세가 아래쪽으로 힘을 받고 있어요(ADX ' + fmt(d.adx[i], 0) + ').';
    } else if (key === 'rsi') {
      var r = d.rsi[i];
      out.value = (r === null || r === undefined) ? '—' : 'RSI ' + fmt(r, 1) + ' · ' + (r <= 30 ? '과매도' : (r >= 70 ? '과매수' : '중립'));
      out.note = sc >= 55 ? '많이 빠져 반등이 나올 자리예요(과매도 근처).'
        : (sc <= 45 ? '많이 올라 쉬어갈 자리예요(과매수 근처).' : '과열도 침체도 아닌 중간 온도예요.');
    } else if (key === 'stoch') {
      var kk = d.k[i], dl = d.d[i];
      out.value = (kk === null || kk === undefined || dl === null || dl === undefined) ? '—' : '%K ' + fmt(kk, 1) + ' / %D ' + fmt(dl, 1);
      out.note = sc >= 55 ? '단기 흐름이 위로 꺾여 반등 탄력이 붙었어요.'
        : (sc <= 45 ? '단기 흐름이 아래로 꺾여 탄력이 떨어졌어요.' : '단기 흐름은 방향을 탐색 중이에요.');
    } else if (key === 'boll') {
      var bu = d.bbU[i], bl = d.bbL[i], pb = null;
      if (bu !== null && bl !== null && bu > bl) pb = (c - bl) / (bu - bl) * 100;
      out.value = pb === null ? '—' : '%B ' + fmt(pb, 0) + '%';
      if (pb === null) out.note = '볼린저 밴드를 계산하지 못했어요.';
      else if (pb >= 80) out.note = '밴드 위쪽 끝에 붙어 있어요 — 과열이거나 곧 흔들릴 자리예요.';
      else if (pb >= 60) out.note = '밴드 위쪽 절반에서 움직이고 있어요.';
      else if (pb <= 20) out.note = '밴드 아래쪽 끝에 있어요 — 반등이 나올 수 있는 자리예요.';
      else if (pb <= 40) out.note = '밴드 아래쪽 절반에서 움직이고 있어요.';
      else out.note = '밴드 가운데에서 움직이고 있어요.';
    } else if (key === 'cci') {
      out.value = (d.cci[i] === null || d.cci[i] === undefined) ? '—' : 'CCI ' + ((d.cci[i] >= 0 ? '+' : '') + fmt(d.cci[i], 0));
      var cv = d.cci[i];
      if (cv === null || cv === undefined) out.note = 'CCI를 계산하지 못했어요.';
      else if (cv >= 100) out.note = 'CCI가 +100을 넘어 과열 부담이 있는 구간이에요.';
      else if (cv >= 30) out.note = 'CCI가 플러스권이지만 과열까지는 아니에요.';
      else if (cv <= -100) out.note = 'CCI가 -100 아래로 많이 빠진 구간이에요.';
      else if (cv <= -30) out.note = 'CCI가 마이너스권이지만 침체까지는 아니에요.';
      else out.note = 'CCI는 중립 구간이에요.';
    } else if (key === 'fib') {
      var lo2 = Math.max(0, i - 119), hiV = -Infinity, loV = Infinity;
      for (var q2 = lo2; q2 <= i; q2++) { if (a.high[q2] > hiV) hiV = a.high[q2]; if (a.low[q2] < loV) loV = a.low[q2]; }
      var pos2 = hiV > loV ? (c - loV) / (hiV - loV) : 0.5;
      out.value = '스윙 ' + lvText(loV) + '~' + lvText(hiV) + '의 ' + fmt(pos2 * 100, 0) + '% 위치';
      out.note = sc >= 55 ? '스윙 고점에 가까운 강한 위치예요.'
        : (sc <= 45 ? '스윙 저점에 가까운 약한 위치예요.' : '스윙 중간 위치예요.');
    } else if (key === 'vwap') {
      var v20 = d.vwap20[i], v60 = d.vwap60[i];
      var d20 = v20 ? (c / v20 - 1) * 100 : null, d60 = v60 ? (c / v60 - 1) * 100 : null;
      out.value = (v20 && v60) ? ('VWAP20 ' + lvText(v20) + ' (' + (d20 >= 0 ? '+' : '') + fmt(d20, 1) + '%) · VWAP60 ' +
        lvText(v60) + ' (' + (d60 >= 0 ? '+' : '') + fmt(d60, 1) + '%)') : '—';
      out.note = sc >= 55 ? '가격이 20·60일 거래량 가중 평균가 위에 있어 수익권 매수세가 이기고 있어요.'
        : (sc <= 45 ? '가격이 거래량 가중 평균가 아래라 그 위 물량이 매물 저항으로 남아 있어요.'
          : '가격이 거래량 가중 평균가 근처에서 엇갈리고 있어요.');
    } else if (key === 'mfi') {
      var mfv = d.mfi[i];
      out.value = (mfv === null || mfv === undefined) ? '—' : ('MFI ' + fmt(mfv, 1) + ' · ' +
        (mfv <= 25 ? '과매도(자금 유입 대기)' : (mfv >= 80 ? '과열' : '중립')));
      out.note = sc >= 55 ? '자금이 빠져나간 뒤라 저점 매수 자금이 들어올 자리예요(MFI 낮음).'
        : (sc <= 45 ? '자금이 과하게 몰린 구간이라 차익 매물이 나올 수 있어요(MFI 높음).'
          : '자금 흐름이 중간 수준이에요.');
    } else if (key === 'supertrend') {
      var tr = d.stTrend[i], stl = d.stLine[i], dist = null;
      if (stl !== null && stl !== undefined) dist = tr > 0 ? (c - stl) / c * 100 : (stl - c) / c * 100;
      out.value = (tr && stl !== null && stl !== undefined)
        ? ((tr > 0 ? '상승' : '하락') + ' 추세 · 스톱 ' + lvText(stl) +
           (dist === null ? '' : ' · 여유 ' + fmt(dist, 1) + '%')) : '—';
      out.note = sc >= 55 ? '상승 추세가 이어지고 있어 스톱선만 지키면 보유할 자리예요.'
        : (sc <= 45 ? '하락 추세로 돌아서 스톱선 위에 있어 비중을 줄일 자리예요.' : '추세 방향이 막 바뀐 자리라 확인이 필요해요.');
    }
    return out;
  }

  /* 마지막 봉 기준 10대 기법 카드 — candles 만 있으면 계산한다(지수 포함). */
  function chart10Latest(candles) {
    var a = chart10Series(candles);
    var i = a.close.length - 1;
    if (i < 0) return null;
    var items = C10.map(function (t) {
      var sc = Math.round(a[t.key][i] * 10) / 10;
      var txt = c10ItemText(t.key, a, i);
      return { key: t.key, name: t.name, weight: t.w, sub: t.sub, score: sc,
        bias: c10Bias(sc), value: txt.value, note: txt.note };
    });
    var total = Math.round(a.total[i] * 10) / 10;
    var counts = { buy: 0, neutral: 0, sell: 0 };
    items.forEach(function (it) { counts[it.bias]++; });
    var grade = total >= 80 ? 5 : (total >= C10_BUY ? 4 : (total > C10_SELL ? 3 : (total > 25 ? 2 : 1)));
    var verdict = total >= 80 ? '적극 매수' : (total >= C10_BUY ? '매수 우위'
      : (total > C10_SELL ? '중립·관망' : (total > 25 ? '매도 우위' : '매도 주의')));
    return { available: true, score: total, kind: c10Kind(total), grade: grade,
      tone: grade >= 4 ? 'buy' : (grade <= 2 ? 'sell' : 'neutral'),
      verdict: verdict, counts: counts, items: items,
      rule: { buy: C10_BUY, sell: C10_SELL } };
  }

  /* 종목은 수집 단계(파이썬)에서 계산한 값을 쓰고, 지수·계산값이 없으면 일봉에서 직접 계산한다. */
  function chart10For(o) {
    if (o && o.chart10 && o.chart10.items && o.chart10.items.length) return o.chart10;
    if (o && o.candles && (o.candles.close || []).length >= 30) return chart10Latest(o.candles);
    return null;
  }

  /* 10대 기법 신호 백테스트 — 최근 1년(가용 일봉)에서 62점 이상 매수·42점 이하/손절 -7% 청산 */
  function backtest10(candles) {
    var a = chart10Series(candles);
    var close = a.close, tot = a.total, n = close.length;
    if (n < 80) return null;
    var start = 60, pos = null, trades = [], eq = 1, curve = [1], peak = 1, mdd = 0;
    for (var i = start + 1; i < n; i++) {
      if (pos === null) {
        if (tot[i] >= C10_BUY) pos = { i: i, price: close[i] };
      } else {
        var ret = close[i] / pos.price - 1;
        var why = ret <= -0.07 ? '손절 -7%' : (tot[i] <= C10_SELL ? '신호 이탈(42점 이하)' : '');
        if (why) {
          trades.push({ inDate: a.time[pos.i] || null, outDate: a.time[i] || null,
            inI: pos.i, outI: i, inP: pos.price, outP: close[i], ret: ret * 100, why: why });
          pos = null;
        }
      }
      var dayRet = (pos !== null) ? (close[i] / close[i - 1] - 1) : 0;
      eq = eq * (1 + dayRet);
      curve.push(eq);
      peak = Math.max(peak, eq);
      mdd = Math.min(mdd, (eq / peak - 1) * 100);
    }
    var closed = trades.length;
    var wins = trades.filter(function (t) { return t.ret > 0; }).length;
    var hold = { ret: (close[n - 1] / close[start] - 1) * 100, start: close[start], end: close[n - 1] };
    var open = null;
    if (pos !== null) {
      open = { inI: pos.i, inP: pos.price, ret: (close[n - 1] / pos.price - 1) * 100 };
    }
    var avgHold = closed ? trades.reduce(function (s, t) { return s + (t.outI - t.inI); }, 0) / closed : null;
    return { bars: n - start, signalRet: (eq - 1) * 100, holdRet: hold.ret,
      winRate: closed ? wins / closed * 100 : null, wins: wins, closed: closed,
      trades: trades, open: open, mdd: mdd, avgHold: avgHold, curve: curve };
  }

  function disposeCharts() {
    STATE.charts.forEach(function (c) { try { c.remove(); } catch (e) {} });
    STATE.charts = [];
    STATE.chartEls = [];
    STATE.chartLive = null;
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
    /* 실시간(장중)이면 오늘 마지막 봉을 KIS 시·고·저·현재가로 바꿔 그린다 — 이후 갱신은 series.update 로만 반영. */
    var liveBar = null;
    try { liveBar = rtTodayBar(cur); } catch (e) { liveBar = null; }
    if (liveBar && closes.length) {
      var li0 = closes.length - 1;
      opens[li0] = liveBar.open; highs[li0] = liveBar.high; lows[li0] = liveBar.low; closes[li0] = liveBar.close;
      if (vols.length >= closes.length && liveBar.volume !== null) vols[li0] = liveBar.volume;
    }
    STATE.chartLive = liveBar ? { code: String(cur.code), time: times[times.length - 1],
      prevClose: closes.length > 1 ? closes[closes.length - 2] : null,
      digits: cur.currency === 'USD' ? 2 : 0, series: null } : null;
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
    if (STATE.chartLive) STATE.chartLive.series = candleSeries;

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
    // 7) VWAP(20·60일) — 거래량 가중 평균가 두 줄
    var vwap20S = vwapCalc(c.high, c.low, c.close, c.volume || [], 20);
    var vwap60S = vwapCalc(c.high, c.low, c.close, c.volume || [], 60);
    if (STATE.tech.vwap) {
      addLine(priceChart, tail(vwap20S), '#38bdf8', { lineWidth: 1.6, lineStyle: 2 });
      addLine(priceChart, tail(vwap60S), '#a78bfa', { lineWidth: 1.8 });
    }
    // 8) 슈퍼트렌드(ATR 10 · 3.0) — 상승/하락 구간을 색으로 나눠 계단선을 그린다.
    var stcS = supertrendCalc(c.high, c.low, c.close, 10, 3);
    var stLineT = tail(stcS.line), stTrendT = tail(stcS.trend);
    var mfiSFull = mfiCalc(c.high, c.low, c.close, c.volume || [], 14);
    if (STATE.tech.supertrend) {
      var upArr = [], dnArr = [], si;
      for (si = 0; si < stLineT.length; si++) {
        upArr.push(stTrendT[si] > 0 ? stLineT[si] : null);
        dnArr.push(stTrendT[si] < 0 ? stLineT[si] : null);
        if (si > 0 && stTrendT[si] !== stTrendT[si - 1]) {
          upArr[si - 1] = stLineT[si - 1];
          dnArr[si - 1] = stLineT[si - 1];
        }
      }
      addLine(priceChart, upArr, cssVar('--up'), { lineWidth: 2.2 });
      addLine(priceChart, dnArr, cssVar('--down'), { lineWidth: 2.2 });
    }
    // 5) 일목균형표(전환·기준·선행스팬1·2)
    if (STATE.tech.ichimoku && o.ichimoku) {
      var ich = o.ichimoku;
      addLine(priceChart, tail(alignTo(ich.tenkan, N)), '#ffd166', { lineWidth: 1.3 });
      addLine(priceChart, tail(alignTo(ich.kijun, N)), '#ef8a62', { lineWidth: 1.3 });
      addLine(priceChart, tail(alignTo(ich.span_a, N)), 'rgba(59,130,246,.75)', { lineWidth: 1, lineStyle: 2 });
      addLine(priceChart, tail(alignTo(ich.span_b, N)), 'rgba(240,68,82,.75)', { lineWidth: 1, lineStyle: 2 });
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
        return { time: times[i], value: v, color: v >= 0 ? 'rgba(240,68,82,.55)' : 'rgba(59,130,246,.55)' };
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
      if (vwap20S[start + idx] !== null && vwap20S[start + idx] !== undefined) bits.push('VWAP20 ' + fmt(vwap20S[start + idx], priceDigits));
      if (vwap60S[start + idx] !== null && vwap60S[start + idx] !== undefined) bits.push('VWAP60 ' + fmt(vwap60S[start + idx], priceDigits));
      if (mfiSFull[start + idx] !== null && mfiSFull[start + idx] !== undefined) bits.push('MFI ' + fmt(mfiSFull[start + idx], 1));
      if (stTrendT[idx]) bits.push('슈퍼트렌드 ' + (stTrendT[idx] > 0 ? '상승' : '하락'));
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
    var live = rtVal('stock:' + h.code);      // KIS 실시간 연결 시 현재가·오늘 등락만 덮어쓴다
    var price = null, currency = 'KRW', dayChg = null;
    if (s && s.close !== null && s.close !== undefined) {
      price = (live && live.price !== null && live.price !== undefined) ? live.price : s.close;
      currency = s.market === 'US' ? 'USD' : 'KRW';
      dayChg = (live && live.change_pct !== null && live.change_pct !== undefined) ? live.change_pct : s.change_pct;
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

    // 최적 가중치(데이터 기반) 차트 점수 — 종목 발굴·모의투자와 같은 기준으로 진단한다.
    var optS = optScoreOf(s);
    var stdS = (s.chart10 && typeof s.chart10.score === 'number') ? s.chart10.score : null;
    var optKind = (optS === null || optS === undefined) ? null
      : (optS >= 62 ? 'buy' : (optS <= 42 ? 'sell' : 'neutral'));
    if (optS !== null && optS !== undefined) {
      reasons.push('최적 가중치 차트 점수 ' + fmt(optS, 1) + '점 · ' +
        (optKind === 'buy' ? '매수 우위' : (optKind === 'sell' ? '매도 우위' : '중립')) +
        (stdS !== null && Math.abs(optS - stdS) >= 0.05 ? ' (표준 ' + fmt(stdS, 1) + '점)' : ''));
    }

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
             atTarget: atTarget, atStop: atStop, targetPct: targetPct, stopPct: stopPct,
             opt: { score: (optS === undefined ? null : optS), std: stdS, kind: optKind } };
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
      if (assetMatch(q, s.name, s.code, stockKeywords(s))) {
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

  /* 종목 검색 키워드 — 수집 데이터의 keywords + 기업리포트의 한글 별칭을 합친다
     (예: GOOGL ↔ 알파벳A·알파벳·구글, SPCX ↔ 스페이스X). */
  function stockKeywords(s) {
    var kws = ((s && s.keywords) || []).slice();
    var c = companyByCode(s && s.code);
    ((c && c.aliases) || []).forEach(function (a) { if (kws.indexOf(a) < 0) kws.push(a); });
    return kws;
  }

  function pfSuggestHtml(sug, q) {
    if (!sug.length) {
      var t = String(q || '').trim();
      /* 목록에 없는 미국 티커(BRK-B, KO, LLY 등)는 바로 추가할 수 없으므로 안내한다. */
      if (/^[A-Za-z][A-Za-z0-9.\-]{0,6}$/.test(t)) {
        var up = t.toUpperCase();
        return '<div class="suggest-note hint">“' + up + '”는 상세 수록 목록(국내 33 · 미국 15 · ETF 23)에 없어 '
          + '보유종목으로 추가할 수 없습니다. 미국 종목은 티커·한글 별칭(엔비디아·알파벳A·슈드)으로 다시 검색해 보세요. '
          + '<a href="https://finance.yahoo.com/quote/' + encodeURIComponent(up) + '" target="_blank" rel="noopener">Yahoo Finance에서 '
          + up + ' 보기</a></div>';
      }
      return '';
    }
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
      (hasUsd ? '<div class="hint">미국 종목은 환율 ' + fmt(usdKrw(), 2) + '원으로 원화 환산</div>' : '');
  }

  function pfFormHtml() {
    var chosen = STATE.pfCode ? assetByCode(STATE.pfCode) : null;
    /* 종목을 고른 뒤에는 그 검색어의 추천 목록을 다시 띄우지 않는다(입력을 고치면 다시 나온다). */
    var sug = STATE.pfCode ? [] : pfSuggestList(STATE.pfQuery);
    var sugHtml = pfSuggestHtml(sug, STATE.pfQuery);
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
        '<p class="hint">종목·평균 매수가·수량을 넣으면 평가금액·수익률·비중과 매수/매도 타이밍을 계산합니다.</p>' +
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
          rtTag('stock:' + h.code) +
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
          '<button class="chip pf-report" data-pfreport="' + h.code + '" title="' + escHtml(h.name) + ' 종합 투자 리포트 열기">📋 리포트</button>' +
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
          (t.opt && t.opt.score !== null && t.opt.score !== undefined
            ? '<div class="pf-opt ' + (t.opt.kind || 'neutral') + '">🎯 최적 가중치 차트 ' + fmt(t.opt.score, 1) + '점 · ' +
              (t.opt.kind === 'buy' ? '매수 우위' : (t.opt.kind === 'sell' ? '매도 우위' : '중립')) +
              (t.opt.std !== null && t.opt.std !== undefined && Math.abs(t.opt.std - t.opt.score) >= 0.05
                ? ' <em>(표준 ' + fmt(t.opt.std, 1) + '점)</em>' : '') + '</div>' : '') +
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
      var usRow = (s && s.market === 'US') || (c && c.market === 'US');
      var cur = usRow ? 'USD' : 'KRW';
      var cell = function (v, digits, suffix) {
        return v === null || v === undefined ? '—' : fmt(v, digits === undefined ? 0 : digits) + (suffix || '');
      };
      var moneyCell = function (v) {
        if (v === null || v === undefined) return '—';
        return usRow ? usdBig(v) : fmt(v, 0) + '억';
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
          (usRow ? ' · USD' : '') + (s ? '' : ' · 시세 미수록') + '</small></td>' +
        '<td class="perf-cell">' + perfCell + '</td>' +
        '<td class="num">' + (e ? moneyCell(e.revenue) : '—') + '</td>' +
        '<td class="num">' + (e ? moneyCell(e.op_income) : '—') + '</td>' +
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
      foldNote('실적 표 기준',
        '국내 재무는 네이버 증권 기업실적(확정 연간·분기), 미국 재무는 SEC XBRL 공시값입니다. ' +
        '전년 동기 값이 없으면 전년 연간 기준(YoY에 표기)으로 비교하고, 값이 없는 항목은 추정하지 않고 —로 둡니다. ' +
        '은행처럼 영업이익을 공시하지 않는 기업은 영업이익이 —입니다. ETF는 실적이 없어 <b>ETF (실적 해당 없음)</b>으로 표시합니다.');
  }

  /* ---------------------------------------------------------------- 뉴스 · 실적/배당 일정 */
  function newsDateKo(d) {
    if (!d) return '—';
    var p = String(d).split('-');
    return p.length === 3 ? p[0] + '.' + p[1] + '.' + p[2] : String(d);
  }

  function kstTodayUtc() {
    var now = new Date();
    var kst = new Date(now.getTime() + now.getTimezoneOffset() * 60000 + 9 * 3600000);
    return Date.UTC(kst.getUTCFullYear(), kst.getUTCMonth(), kst.getUTCDate());
  }

  function dayDiff(d) {
    if (!d) return null;
    var p = String(d).split('-');
    if (p.length !== 3) return null;
    var t = Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    if (isNaN(t)) return null;
    return Math.round((t - kstTodayUtc()) / 86400000);
  }

  function ddayChip(d) {
    var diff = dayDiff(d);
    if (diff === null) return '';
    if (diff === 0) return '<span class="ev-dday today">오늘</span>';
    if (diff > 0) return '<span class="ev-dday">D-' + diff + '</span>';
    return '<span class="ev-dday past">' + (-diff) + '일 전</span>';
  }

  function newsListHtml(o) {
    var items = (o && o.news) || [];
    if (!items.length) {
      return '<div class="hint news-empty">최근 뉴스를 찾지 못했어요' +
        (o && o.news_source ? ' (' + o.news_source + ')' : '') + '.</div>';
    }
    return '<ol class="news-list">' + items.slice(0, 3).map(function (n) {
      return '<li><a href="' + n.url + '" target="_blank" rel="noopener">' + n.title + '</a>' +
        '<span class="news-meta">' + (n.source || '출처 미상') +
        (n.date ? ' · ' + newsDateKo(n.date) : '') + '</span></li>';
    }).join('') + '</ol>';
  }

  function eventsListHtml(o) {
    var ev = o && o.events;
    var isEtf = !!(o && (o.asset_type === 'ETF' || o.assetType === 'ETF'));
    if (!ev) {
      return '<div class="hint news-empty">' + (isEtf
        ? 'ETF는 기업 실적 발표가 없습니다. 분배금 일정은 운용사 공지에서 확인하세요.'
        : '실적 발표일·배당락일이 제공되지 않았어요(추정하지 않음).') + '</div>';
    }
    var rows = [];
    if (ev.earnings_date) rows.push(['다음 실적 발표', ev.earnings_date, ev.earnings_estimate]);
    if (ev.ex_dividend_date) rows.push(['배당락일', ev.ex_dividend_date, false]);
    if (ev.dividend_date) rows.push(['배당 지급일', ev.dividend_date, false]);
    if (!rows.length) return '<div class="hint news-empty">일정이 제공되지 않았어요.</div>';
    return '<div class="ev-list">' + rows.map(function (r) {
      return '<div class="ev-row"><span class="ev-label">' + r[0] + '</span>' +
        '<b class="ev-date">' + newsDateKo(r[1]) + '</b>' + ddayChip(r[1]) +
        (r[2] ? '<span class="badge ev-est">예상</span>' : '') + '</div>';
    }).join('') + '</div>';
  }

  function newsEventsHtml(o) {
    if (!o) return '';
    var src = o.news_source || '네이버 금융·Yahoo Finance';
    var isEtf = !!(o.asset_type === 'ETF' || o.assetType === 'ETF');
    var n = (o.news || []).length;
    return '<div class="card news-card">' +
      '<div class="block-title">📰 최근 핵심 뉴스 &amp; 주요 일정 ' +
        '<span class="hint" style="font-weight:400">' + (o.name || '') +
        (n ? ' · 뉴스 ' + n + '건' : '') + '</span></div>' +
      '<div class="news-grid">' +
        '<div class="news-col">' + newsListHtml(o) + '</div>' +
        '<div class="news-col events-col">' + eventsListHtml(o) + '</div>' +
      '</div>' +
      '<div class="hint">출처 ' + src + ' · 일정 Yahoo(없으면 비움)' + (isEtf ? ' · ETF는 실적 없음' : '') + '</div>' +
    '</div>';
  }

  /* ---------------------------------------------------------------- 포트폴리오 건강검진(비중·리스크) */
  function loadPfTargets() {
    try {
      var raw = localStorage.getItem('si-pf-targets');
      var o = raw ? JSON.parse(raw) : {};
      return (o && typeof o === 'object') ? o : {};
    } catch (e) { return {}; }
  }
  function savePfTargets() {
    try { localStorage.setItem('si-pf-targets', JSON.stringify(STATE.pfTargets)); } catch (e) {}
  }

  function holdingSector(r) {
    var s = r.m.stock;
    if (s) {
      if (s.asset_type === 'ETF') return etfSectorLabel(s);
      return s.sector || '업종 미분류';
    }
    var a = r.m.asset || {};
    if (a.etf) {
      var cat = String(a.etf.category || '').split('·')[0].trim();
      return 'ETF · ' + (cat || (a.market === 'US' ? '미국' : '국내'));
    }
    return '업종 미분류';
  }

  function pfMix(rows) {
    var total = 0, cur = {}, sec = {};
    rows.forEach(function (r) { if (r.m.valueKrw) total += r.m.valueKrw; });
    rows.forEach(function (r) {
      var v = r.m.valueKrw || 0;
      var ck = (r.m.currency === 'USD') ? '달러(USD)' : '원화(KRW)';
      cur[ck] = (cur[ck] || 0) + v;
      var sk = holdingSector(r);
      sec[sk] = (sec[sk] || 0) + v;
    });
    var toList = function (obj) {
      return Object.keys(obj).map(function (k) {
        return { label: k, value: obj[k], pct: total ? obj[k] / total * 100 : 0 };
      }).sort(function (a, b) { return b.value - a.value; });
    };
    return { total: total, currency: toList(cur), sector: toList(sec) };
  }

  function pfTargetOf(r, fallback) {
    var t = STATE.pfTargets[String(r.h.code)];
    if (t === undefined || t === null || t === '') return Math.round(fallback * 10) / 10;
    var n = Number(t);
    return isFinite(n) ? Math.max(0, Math.min(100, n)) : 0;
  }

  function mixBarsHtml(title, list, warnAt) {
    if (!list.length) return '';
    return '<div class="mix-block"><div class="mix-title">' + title + '</div>' +
      list.map(function (x) {
        var warn = warnAt && x.pct >= warnAt;
        return '<div class="mix-row"><span class="mix-label" title="' + x.label + '">' + x.label +
            (warn ? ' <span class="badge mix-warn">쏠림 주의</span>' : '') + '</span>' +
          '<span class="mix-track"><i style="width:' + (x.pct > 0 ? Math.max(2, x.pct) : 0) + '%"></i></span>' +
          '<span class="mix-pct">' + fmt(x.pct, 1) + '%</span></div>';
      }).join('') + '</div>';
  }

  function pfDiagnosis(rows, mix, topPct, topSector, usdPct, pnlPct) {
    if (!rows.length || !mix.total) return '';
    var top = rows.slice().sort(function (a, b) {
      return (b.m.valueKrw || 0) - (a.m.valueKrw || 0);
    })[0];
    var parts = [];
    parts.push('총 ' + rows.length + '종목 · 평가금액 ' + fmt(mix.total, 0) + '원' +
      (pnlPct === null || pnlPct === undefined ? '' :
        ' (<span class="hl-num ' + (pnlPct >= 0 ? 'buy' : 'sell') + '">평가손익 ' + pct(pnlPct, 2) + '</span>)') + '입니다.');
    if (topPct >= 40) {
      parts.push(hlPhrase(top.h.name + ' 한 종목이 ' + fmt(topPct, 1) + '%로 절반 가까이 차지해 한 종목 리스크가 큽니다.',
        '한 종목 리스크가 큽니다', 'warn'));
    } else if (topPct >= 25) {
      parts.push('가장 큰 비중은 ' + top.h.name + ' ' + fmt(topPct, 1) + '%로, 큰 쏠림은 없지만 상위 종목을 지켜볼 만합니다.');
    } else {
      parts.push('가장 큰 비중은 ' + top.h.name + ' ' + fmt(topPct, 1) + '%로 종목이 고르게 나뉘어 있습니다.');
    }
    if (topSector && topSector.pct >= 40) {
      parts.push('업종은 ' + topSector.label + ' ' + fmt(topSector.pct, 1) + '%에 몰려 있어 그 업종이 흔들리면 전체가 함께 흔들립니다.');
    } else if (topSector) {
      parts.push('업종은 ' + topSector.label + ' ' + fmt(topSector.pct, 1) + '% 등 ' + mix.sector.length + '개로 나뉘어 있습니다.');
    }
    if (usdPct > 0) {
      parts.push('달러 자산이 ' + fmt(usdPct, 1) + '%라 원/달러 환율 변동에 노출돼 있습니다.');
    } else {
      parts.push('전부 원화 자산이라 환율 변동 노출은 없습니다.');
    }
    var risky = topPct >= 40 || (topSector && topSector.pct >= 40);
    return '<div class="pf-diag ' + (risky ? 'warn' : 'ok') + '"><b>' +
      (risky ? '쏠림 주의' : '균형 양호') + '</b> ' + parts.join(' ') + '</div>';
  }

  function pfRebalanceHtml(rows, total) {
    if (!rows.length || !total) return '';
    var sumTarget = 0;
    var body = rows.map(function (r) {
      var curPct = (r.m.valueKrw && total) ? r.m.valueKrw / total * 100 : 0;
      var tgt = pfTargetOf(r, curPct);
      sumTarget += tgt;
      var price = r.m.price;
      var fx = (r.m.currency === 'USD') ? usdKrw() : 1;
      var priceKrw = (price === null || price === undefined || !fx) ? null : price * fx;
      var curValue = r.m.valueKrw || 0;
      var targetValue = total * tgt / 100;
      var diff = targetValue - curValue;
      var shares = (priceKrw && priceKrw > 0) ? diff / priceKrw : null;
      var qty = null, action = '';
      if (shares !== null && Math.abs(shares) >= 0.5) {
        var abs = r.m.currency === 'USD' ? Math.round(Math.abs(shares) * 100) / 100 : Math.floor(Math.abs(shares));
        if (abs > 0) { qty = abs; action = diff > 0 ? '매수' : '매도'; }
      }
      var amt = (qty && priceKrw) ? Math.abs(qty * priceKrw) : null;
      return '<tr>' +
        '<td class="name-cell">' + r.h.name + '<small>' + r.h.code + ' · ' + assetLabel(r.m.asset) + '</small></td>' +
        '<td class="num">' + fmt(curPct, 1) + '%</td>' +
        '<td class="num"><input class="pf-target-input" data-pftarget="' + r.h.code + '" type="number" ' +
          'inputmode="decimal" min="0" max="100" step="0.1" value="' + fmt(tgt, 1) + '" aria-label="' +
          r.h.name + ' 목표 비중" />%</td>' +
        '<td class="num">' + fmt(targetValue, 0) + '원</td>' +
        '<td class="num">' + fmt(curValue, 0) + '원</td>' +
        '<td class="num ' + cls(diff) + '">' + (diff >= 0 ? '+' : '-') + fmt(Math.abs(diff), 0) + '원</td>' +
        '<td class="num rb-order ' + (action === '매수' ? 'up' : (action === '매도' ? 'down' : '')) + '">' +
          (qty ? qty + '주 ' + action : '—') +
          (amt ? '<small>' + fmt(amt, 0) + '원</small>' : '') + '</td></tr>';
    }).join('');
    var sumGap = Math.round((100 - sumTarget) * 10) / 10;
    return '<div class="rb-head"><div class="mix-title">리밸런싱 계산기 <span class="hint" style="font-weight:400">' +
        '목표 비중을 바꾸면 몇 주 사고팔아야 하는지 계산합니다</span></div>' +
        '<div class="rb-actions"><button class="chip" data-pfequal="1">균등 비중 맞추기</button>' +
        '<button class="chip ghost" data-pfreset="1">현재 비중으로</button></div></div>' +
      '<div class="table-wrap"><table class="pf-table rb-table"><thead><tr>' +
        '<th>종목</th><th>현재 비중</th><th>목표 비중</th><th>목표 금액</th><th>현재 금액</th><th>차이</th><th>주문(수량)</th>' +
      '</tr></thead><tbody>' + body + '</tbody></table></div>' +
      (Math.abs(sumGap) >= 0.5
        ? '<div class="hint rb-sum">목표 비중 합계가 ' + fmt(sumTarget, 1) + '%입니다. ' +
          (sumGap > 0 ? fmt(sumGap, 1) + '%p를 더 채워야' : fmt(-sumGap, 1) + '%p를 줄여야') +
          ' 100%가 됩니다(합계가 100%가 아니면 주문 금액이 총 평가금액과 맞지 않습니다).</div>'
        : '<div class="hint rb-sum">합계 100% · 수량은 현재가 기준</div>');
  }

  function pfHealthHtml(rows) {
    if (!rows.length) return '';
    var mix = pfMix(rows);
    if (!mix.total) {
      return '<div class="card pf-health"><div class="block-title">⚖️ 포트폴리오 비중·리스크 건강검진</div>' +
        '<div class="hint">시세가 수집된 종목이 없어 비중을 계산할 수 없습니다.</div></div>';
    }
    var topRow = rows.slice().sort(function (a, b) { return (b.m.valueKrw || 0) - (a.m.valueKrw || 0); })[0];
    var topPct = topRow.m.valueKrw ? topRow.m.valueKrw / mix.total * 100 : 0;
    var topSector = mix.sector[0] || null;
    var usd = mix.currency.filter(function (x) { return x.label.indexOf('달러') === 0; })[0];
    var usdPct = usd ? usd.pct : 0;
    var cost = 0;
    rows.forEach(function (r) { if (r.m.costKrw) cost += r.m.costKrw; });
    var pnlPct = cost ? (mix.total / cost - 1) * 100 : null;
    var stockMix = rows.map(function (r) {
      return { label: r.h.name, value: r.m.valueKrw || 0, pct: r.m.valueKrw ? r.m.valueKrw / mix.total * 100 : 0 };
    }).sort(function (a, b) { return b.value - a.value; }).slice(0, 8);

    return '<div class="card pf-health">' +
      '<div class="block-title">⚖️ 포트폴리오 비중·리스크 건강검진 ' +
        '<span class="hint" style="font-weight:400">수집 시세 · 비중 40% 이상은 쏠림 주의</span></div>' +
      pfDiagnosis(rows, mix, topPct, topSector, usdPct, pnlPct) +
      '<div class="mix-grid">' +
        mixBarsHtml('통화 비중', mix.currency) +
        mixBarsHtml('업종·자산군 비중', mix.sector, 40) +
      '</div>' +
      mixBarsHtml('종목 비중 (상위 ' + stockMix.length + '종목)', stockMix, 40) +
      pfRebalanceHtml(rows, mix.total) +
      '<div class="hint">미국 종목은 달러/원 ' + fmt(usdKrw(), 2) + '원 환산 · 목표 비중은 이 브라우저에만 저장</div>' +
    '</div>';
  }

  /* ---------------------------------------------------------------- 오늘의 타이밍 알림 */
  function signalFlip(s) {
    var techs = (s && s.techniques) || {};
    var best = null;
    Object.keys(techs).forEach(function (k) {
      var sg = (techs[k] || {}).signal;
      if (!sg || !sg.date) return;
      var ago = (sg.ago === null || sg.ago === undefined) ? 999 : Number(sg.ago);
      if (ago > 7) return;
      if (!best || ago < best.ago) {
        best = { key: k, name: TECH_LABEL[k] || (techs[k] || {}).name || k, text: sg.text || '신호 전환',
                 dir: sg.dir, date: sg.date, ago: ago };
      }
    });
    return best;
  }

  function holdingAlerts(r) {
    var h = r.h, m = r.m, s = m.stock;
    var out = [];
    var targetPct = Math.abs(h.targetPct || 15), stopPct = Math.abs(h.stopPct || 7);
    var ret = m.ret, cur = m.price;
    var lv = (s && s.advice) ? ((s.advice || {}).levels || {}) : {};
    var curTxt = m.currency;

    if (ret !== null && ret >= targetPct) {
      out.push({ kind: 'target', tone: 'sell', label: '목표 수익률 도달',
                 detail: '평단 대비 ' + pct(ret, 2) + ' (내 목표 +' + fmt(targetPct, 0) + '%)' });
    } else if (lv.target1 && cur !== null && cur >= lv.target1.price) {
      out.push({ kind: 'target', tone: 'sell', label: '차트 1차 목표 도달',
                 detail: '1차 목표 ' + fmtPrice(lv.target1.price, curTxt) + ' 이상' });
    }
    if (ret !== null && ret <= -stopPct) {
      out.push({ kind: 'stop-hit', tone: 'strong-sell', label: '손절 기준 도달',
                 detail: '평단 대비 ' + pct(ret, 2) + ' (내 손절 -' + fmt(stopPct, 0) + '%)' });
    } else if (lv.stop && cur !== null && cur <= lv.stop.price) {
      out.push({ kind: 'stop-hit', tone: 'strong-sell', label: '차트 손절선 이탈',
                 detail: '손절선 ' + fmtPrice(lv.stop.price, curTxt) + ' 아래' });
    } else if (lv.stop && cur !== null && cur <= lv.stop.price * 1.03) {
      out.push({ kind: 'stop-near', tone: 'warn', label: '손절선 임박',
                 detail: '손절선보다 ' + pct((cur / lv.stop.price - 1) * 100, 1) + ' 위' });
    } else if (ret !== null && ret <= -(stopPct - 3) && ret > -stopPct) {
      out.push({ kind: 'stop-near', tone: 'warn', label: '손절 기준 임박',
                 detail: '내 손절 -' + fmt(stopPct, 0) + '%까지 ' + fmt(stopPct + ret, 1) + '%p' });
    }
    if (lv.entry1 && cur !== null) {
      var gap = (cur / lv.entry1.price - 1) * 100;
      if (Math.abs(gap) <= 3) {
        out.push({ kind: 'entry', tone: 'buy', label: '1차 매수 자리 근접',
                   detail: '1차 매수 ' + fmtPrice(lv.entry1.price, curTxt) + ' (현재 ' + pct(gap, 1) + ')' });
      }
    }
    var flip = signalFlip(s);
    if (flip) {
      out.push({ kind: flip.dir === 'down' ? 'signal-sell' : 'signal-buy',
                 tone: flip.dir === 'down' ? 'sell' : 'buy',
                 label: flip.text, detail: flip.name + ' · ' + newsDateKo(flip.date) +
                   (flip.ago > 0 ? ' (' + flip.ago + '거래일 전)' : ' (오늘)') });
    }
    return out;
  }

  var ALERT_ORDER = { 'stop-hit': 0, 'stop-near': 1, target: 2, 'signal-sell': 3, 'signal-buy': 4, entry: 5 };
  var ALERT_CHIP = { 'stop-hit': '손절선 이탈', 'stop-near': '손절 임박', target: '목표 도달',
                     'signal-sell': '매도 신호', 'signal-buy': '매수 신호', entry: '매수 자리' };

  function pfAlertsHtml(rows) {
    var items = [];
    var held = {};
    rows.forEach(function (r) {
      held[String(r.h.code)] = 1;
      holdingAlerts(r).forEach(function (a) {
        items.push({ name: r.h.name, code: r.h.code, kind: a.kind, tone: a.tone,
                     label: a.label, detail: a.detail, weight: r.weight });
      });
    });
    STATE.favs.forEach(function (code) {
      if (held[String(code)]) return;
      var s = stockByCode(code);
      if (!s) return;
      var flip = signalFlip(s);
      if (!flip) return;
      items.push({ name: s.name, code: s.code, fav: true,
                   kind: flip.dir === 'down' ? 'signal-sell' : 'signal-buy',
                   tone: flip.dir === 'down' ? 'sell' : 'buy', label: flip.text,
                   detail: '관심종목 · ' + flip.name + ' · ' + newsDateKo(flip.date) });
    });
    items.sort(function (a, b) { return ALERT_ORDER[a.kind] - ALERT_ORDER[b.kind]; });

    var counts = {};
    items.forEach(function (it) { counts[it.kind] = (counts[it.kind] || 0) + 1; });
    var chipKinds = Object.keys(ALERT_CHIP).filter(function (k) { return counts[k]; });
    var countHtml = chipKinds.length
      ? chipKinds.map(function (k) {
          return '<span class="alert-chip tone-' + k + '">' + ALERT_CHIP[k] + ' <b>' + counts[k] + '</b></span>';
        }).join('')
      : '<span class="alert-chip none">오늘은 알림 없음</span>';

    var listHtml = items.length
      ? '<ul class="alert-list">' + items.map(function (it) {
          return '<li class="alert-item tone-' + it.kind + '">' +
            '<span class="badge sig-' + (it.tone === 'buy' ? 4 : (it.tone === 'sell' || it.tone === 'strong-sell' ? 2 : 3)) + '">' +
              it.label + '</span>' +
            '<b>' + it.name + (it.fav ? ' <small class="fav-tag">★관심</small>' : '') + '</b>' +
            '<span class="alert-detail">' + it.detail + '</span>' +
            (it.weight ? '<span class="alert-w">비중 ' + fmt(it.weight, 1) + '%</span>' : '') +
            '<button class="chip" data-pfchart="' + it.code + '">차트</button></li>';
        }).join('') + '</ul>'
      : '<div class="hint">오늘 알릴 종목이 없습니다 (목표가·손절선·차트 신호·1차 매수 자리 ±3%).</div>';

    return '<div class="card alert-banner">' +
      '<div class="alert-head"><div class="block-title" style="margin:0">🔔 오늘의 타이밍 알림 ' +
        '<span class="hint" style="font-weight:400">보유 + ★관심 · 수집 시세</span></div>' +
        '<button class="chip" id="pfCopyBtn" data-pfcopy="1">내 보유·관심종목 목록 복사</button></div>' +
      '<div class="alert-chips">' + countHtml + '</div>' +
      listHtml +
      (STATE.pfCopyMsg ? '<div class="hint pf-msg" id="pfCopyMsg">' + STATE.pfCopyMsg + '</div>' : '') +
      '<textarea id="pfCopySrc" class="pf-copy-src" readonly aria-hidden="true" tabindex="-1">' +
        pfCopyText(rows) + '</textarea>' +
      '<div class="hint">알림 기준: 목표·손절선·1차 매수 자리(±3%)·최근 7거래일 신호 전환</div>' +
    '</div>';
  }

  function pfCopyText(rows) {
    var lines = ['[보유종목]'];
    rows.forEach(function (r) {
      var h = r.h, m = r.m, cur = m.currency;
      lines.push(h.name + '(' + h.code + ') 평단 ' + fmtPrice(h.avg, cur) + ' · ' +
        fmt(h.qty, h.qty % 1 ? 2 : 0) + '주' +
        ' · 목표 +' + fmt(Math.abs(h.targetPct || 15), 0) + '% / 손절 -' + fmt(Math.abs(h.stopPct || 7), 0) + '%' +
        ' · 현재 ' + (m.price === null ? '—' : fmtPrice(m.price, cur)) +
        ' (' + (m.ret === null ? '—' : pct(m.ret, 2)) + ')' +
        ' · 비중 ' + (r.weight ? fmt(r.weight, 1) : '—') + '%' +
        (h.sample ? ' [예시]' : ''));
    });
    if (!rows.length) lines.push('(없음)');
    if (STATE.favs.length) {
      lines.push('[관심종목] ' + STATE.favs.map(function (c) {
        var s = stockByCode(c);
        return s ? s.name + '(' + c + ')' : String(c);
      }).join(', '));
    }
    var meta = (STATE.data && STATE.data.meta) || {};
    lines.push('기준: Stock Insight 수집 시세 · ' + (meta.data_date || meta.generated_at || '') + ' (투자 자문 아님)');
    return lines.join('\n');
  }

  /* ---------------------------------------------------------------- 기기 간 복사·불러오기
     서버 없이 브라우저(localStorage)에만 저장되는 보유종목·관심종목을 JSON 한 줄로 묶어
     다른 폰/PC에서 붙여넣어 복원한다. */
  var PF_TRANSFER_APP = 'stock-insight-portfolio';

  function pfExportJson() {
    var data = {
      app: PF_TRANSFER_APP, version: 1,
      exported_at: new Date().toISOString().slice(0, 19),
      portfolio: STATE.portfolio.map(function (h) {
        return { code: String(h.code), name: h.name, market: h.market || 'KR',
                 avg: Number(h.avg) || 0, qty: Number(h.qty) || 0,
                 targetPct: Number(h.targetPct) || 15, stopPct: Number(h.stopPct) || 7 };
      }),
      favs: STATE.favs.slice()
    };
    return JSON.stringify(data);
  }

  function pfParseTransfer(text) {
    var raw = String(text || '').trim();
    if (!raw) return { error: '붙여넣은 내용이 비어 있습니다. 다른 기기에서 복사한 JSON을 붙여넣어 주세요.' };
    var obj;
    try { obj = JSON.parse(raw); } catch (e) {
      return { error: 'JSON 형식이 아닙니다. 보내는 기기에서 [다른 기기로 복사]로 복사한 내용을 그대로 붙여넣어 주세요.' };
    }
    if (!obj || typeof obj !== 'object' || !(obj.portfolio || obj.favs)) {
      return { error: '보유종목 목록(portfolio)이 없는 내용입니다. Stock Insight에서 내보낸 JSON인지 확인해 주세요.' };
    }
    var list = Array.isArray(obj.portfolio) ? obj.portfolio : [];
    if (list.length > 200) return { error: '종목이 너무 많습니다(200개 초과). 나누어서 가져와 주세요.' };
    var out = [], badCount = 0;
    list.forEach(function (h) {
      if (!h || !h.code) { badCount++; return; }
      var code = String(h.code);
      var avg = Number(h.avg), qty = Number(h.qty);
      if (!(avg > 0) || !(qty > 0)) { badCount++; return; }
      var a = assetByCode(code) || {};
      out.push({
        code: code, name: String(h.name || a.name || code),
        market: String(h.market || a.market || 'KR'),
        avg: avg, qty: qty,
        targetPct: Number(h.targetPct) > 0 ? Number(h.targetPct) : 15,
        stopPct: Number(h.stopPct) > 0 ? Number(h.stopPct) : 7,
        sample: false
      });
    });
    var favs = Array.isArray(obj.favs) ? obj.favs.map(String).filter(function (c) { return c; }).slice(0, 200) : [];
    if (!out.length && !favs.length) {
      return { error: '가져올 보유종목·관심종목이 없습니다(평균 매수가·수량이 비었거나 형식이 다릅습니다).' };
    }
    return { portfolio: out, favs: favs, skipped: badCount };
  }

  function pfTransferHtml() {
    var t = STATE.pfTransfer || { mode: '', msg: '' };
    var exportOn = t.mode === 'export', importOn = t.mode === 'import';
    return '<div class="card pf-transfer">' +
      '<div class="pf-transfer-head">' +
        '<div class="block-title" style="margin:0">📋 기기 간 복사·불러오기 ' +
          '<span class="hint" style="font-weight:400">보유종목·관심종목을 다른 기기로 옮길 때</span></div>' +
        '<div class="pf-transfer-actions">' +
          '<button class="chip" data-pfexport="1">다른 기기로 복사(내보내기)</button>' +
          '<button class="chip" data-pfimport="1">가져오기(붙여넣기)</button>' +
        '</div>' +
      '</div>' +
      (t.msg ? '<div class="hint pf-msg">' + t.msg + '</div>' : '') +
      (exportOn
        ? '<div class="pf-transfer-body">' +
            '<div class="hint">아래 내용을 다른 기기의 [가져오기]에 붙여넣으세요.</div>' +
            '<textarea id="pfExportText" class="pf-transfer-text" readonly rows="4">' +
              (STATE.pfExportJson || '') + '</textarea></div>'
        : '') +
      (importOn
        ? '<div class="pf-transfer-body">' +
            '<div class="hint">다른 기기에서 복사한 JSON을 붙여넣고 [적용] — 덮어쓰기는 교체, 병합은 없는 종목만 추가</div>' +
            '<textarea id="pfImportText" class="pf-transfer-text" rows="4" placeholder=\'{"app":"stock-insight-portfolio","portfolio":[…],"favs":[…]}\'></textarea>' +
            '<div class="pf-transfer-actions" style="margin-top:8px">' +
              '<button class="btn-primary" data-pfapply="replace">적용(덮어쓰기)</button>' +
              '<button class="chip" data-pfapply="merge">병합(없는 종목만 추가)</button>' +
              '<button class="chip ghost" data-pftcancel="1">취소</button>' +
            '</div></div>'
        : '') +
      (exportOn || importOn || t.msg ? '' :
        '<div class="hint">이 브라우저에만 저장 — 기기를 바꿀 때 이 버튼으로 옮기세요</div>') +
    '</div>';
  }

  function pfExportRun() {
    var json = pfExportJson();
    STATE.pfExportJson = json;
    var okCopy = function () {
      STATE.pfTransfer = { mode: 'export', msg: '복사했습니다. 다른 기기에서 [가져오기(붙여넣기)]를 눌러 붙여넣으세요.' };
      renderPortfolio();
    };
    var fallback = function () {
      STATE.pfTransfer = { mode: 'export', msg: '브라우저가 자동 복사를 막았어요. 아래 칸을 길게 눌러 전체 선택 → 복사하세요.' };
      renderPortfolio();
    };
    if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(json).then(okCopy, fallback);
    } else {
      fallback();
    }
  }

  function pfImportApply(mode) {
    var ta = $('#pfImportText');
    var res = pfParseTransfer(ta ? String(ta.value || '') : '');
    if (res.error) { STATE.pfTransfer = { mode: 'import', msg: res.error }; renderPortfolio(); return; }
    var added = 0;
    if (mode === 'merge') {
      var have = {};
      STATE.portfolio.forEach(function (h) { have[String(h.code)] = 1; });
      res.portfolio.forEach(function (h) {
        if (!have[String(h.code)]) { STATE.portfolio.push(h); have[String(h.code)] = 1; added++; }
      });
      res.favs.forEach(function (c) { if (STATE.favs.indexOf(c) < 0) STATE.favs.push(c); });
      saveFavs();
    } else {
      STATE.portfolio = res.portfolio;
      STATE.favs = res.favs;
      added = res.portfolio.length;
      saveFavs();
    }
    savePortfolio();
    STATE.pfTransfer = { mode: '', msg: (mode === 'merge'
      ? '병합했습니다. 새로 더한 종목 ' + added + '개 · 현재 ' + STATE.portfolio.length + '종목 · 관심종목 ' + STATE.favs.length + '개.'
      : '가져왔습니다. 보유종목 ' + STATE.portfolio.length + '종목 · 관심종목 ' + STATE.favs.length + '개로 이 기기에 저장했습니다.') +
      (res.skipped ? ' (평균가·수량이 비어 있던 ' + res.skipped + '건은 건너뛰었습니다)' : '') };
    renderPortfolio();
  }

  /* ================================================================
     🎯 성향별 포트폴리오 전략 도우미
     · 안정형·균형 성장형·공격 성장형의 이상 배분과 현재 보유 비중을 비교
     · 부족한 영역은 종목 발굴 우선순위 상위 후보로 채우도록 안내
     ================================================================ */
  var STRATEGIES = [
    { id: 'stable', emoji: '🛡️', name: '안정형', tone: '변동을 줄이고 배당·지수 ETF 중심',
      alloc: { KR: 20, US: 20, ETF: 45, CASH: 15 },
      desc: '주식 비중을 줄이고 지수·배당 ETF와 현금을 두텁게 둡니다.' },
    { id: 'balanced', emoji: '⚖️', name: '균형 성장형', tone: '성장과 안정의 중간',
      alloc: { KR: 30, US: 35, ETF: 25, CASH: 10 },
      desc: '한국·미국 성장주를 고르게 담고 ETF·현금으로 완충합니다.' },
    { id: 'growth', emoji: '🚀', name: '공격 성장형', tone: '성장주 비중을 크게',
      alloc: { KR: 35, US: 50, ETF: 10, CASH: 5 },
      desc: '미국·한국 성장주에 크게 실어 변동을 감수하고 수익을 노립니다.' }
  ];
  var STRAT_LABEL = { KR: '한국 주식', US: '미국 주식', ETF: '지수·배당 ETF', CASH: '현금성' };

  function loadStrategy() {
    try {
      var v = localStorage.getItem('si-strategy');
      return STRATEGIES.some(function (s) { return s.id === v; }) ? v : 'balanced';
    } catch (e) { return 'balanced'; }
  }
  function saveStrategy(id) { try { localStorage.setItem('si-strategy', id); } catch (e) {} }

  function pfStrategyBucket(r) {
    var s = portfolioStock(r.h) || {};
    var code = String(r.h.code);
    if (isEtfAsset(s) || (!s.code && !!etfByCode(code))) return 'ETF';
    if ((s.market || r.h.market) === 'US') return 'US';
    return 'KR';
  }

  /* 부족한 영역에 맞는 후보(보유·관심 제외, 종목 발굴 우선순위 상위) */
  function pfStrategyPicks(bucket, rows) {
    var held = {};
    rows.forEach(function (r) { held[String(r.h.code)] = 1; });
    var cands = (STATE.data && STATE.data.stocks || []).filter(function (s) {
      if (held[String(s.code)]) return false;
      var b = isEtfAsset(s) ? 'ETF' : (s.market === 'US' ? 'US' : 'KR');
      return b === bucket;
    }).map(function (s) {
      var pr = (STATE.pmap || {})[String(s.code)] || priorityOf(s);
      return { s: s, pr: pr };
    }).sort(function (a, b) { return b.pr.value - a.pr.value; });
    return cands.slice(0, 2);
  }

  function pfStrategyHtml(rows) {
    var sid = STATE.strategy || loadStrategy();
    var st = STRATEGIES.filter(function (x) { return x.id === sid; })[0] || STRATEGIES[1];
    var btns = STRATEGIES.map(function (s) {
      return '<button class="chip strat-chip' + (s.id === st.id ? ' on' : '') + '" data-strategy="' + s.id + '">' +
        s.emoji + ' ' + s.name + '</button>';
    }).join('');
    var head = '<div class="card strat-card">' +
      '<div class="block-title">🎯 성향별 포트폴리오 전략 <span class="hint" style="font-weight:400">' +
      '내 성향을 고르면 이상 배분과 지금 보유 비중을 비교해 드립니다</span></div>' +
      '<div class="strat-tabs">' + btns + '</div>' +
      '<p class="strat-desc">' + st.emoji + ' <b>' + st.name + '</b> · ' + st.tone + ' — ' + st.desc + '</p>';

    var invested = rows.reduce(function (sum, r) { return sum + (r.m.valueKrw || 0); }, 0);
    if (!invested) {
      return head + '<p class="hint">보유종목을 넣으면 지금 비중과 이상 배분을 비교해 드립니다.</p></div>';
    }
    var sums = { KR: 0, US: 0, ETF: 0, CASH: 0 };
    rows.forEach(function (r) { sums[pfStrategyBucket(r)] += (r.m.valueKrw || 0); });
    var sleeves = ['KR', 'US', 'ETF'];
    var targetSleeveSum = sleeves.reduce(function (a, k) { return a + st.alloc[k]; }, 0);

    var barRows = sleeves.map(function (k) {
      var now = invested ? sums[k] / invested * 100 : 0;
      var goal = targetSleeveSum ? st.alloc[k] / targetSleeveSum * 100 : 0;
      var gap = now - goal;
      var tag = gap <= -5 ? '<em class="gap under">부족 ' + fmt(Math.abs(gap), 1) + '%p</em>'
        : (gap >= 5 ? '<em class="gap over">과함 ' + fmt(gap, 1) + '%p</em>' : '<em class="gap ok">적정</em>');
      return '<div class="strat-row"><span class="strat-label">' + STRAT_LABEL[k] + '</span>' +
        '<span class="strat-track"><i class="now" style="width:' + Math.min(100, now).toFixed(1) + '%"></i>' +
        '<b class="goal" style="left:' + Math.min(100, goal).toFixed(1) + '%"></b></span>' +
        '<span class="strat-num">' + fmt(now, 1) + '% <small>/ 목표 ' + fmt(goal, 0) + '%</small></span>' + tag + '</div>';
    }).join('');
    var cashRow = '<div class="strat-row cash"><span class="strat-label">현금성</span>' +
      '<span class="strat-cash-note">보유 입력에 현금 항목이 없어 0%로 계산 · 목표 ' + st.alloc.CASH + '%</span></div>';

    // 진단 문장
    var gaps = sleeves.map(function (k) {
      return { k: k, gap: (invested ? sums[k] / invested * 100 : 0) - (targetSleeveSum ? st.alloc[k] / targetSleeveSum * 100 : 0) };
    }).sort(function (a, b) { return a.gap - b.gap; });
    var under = gaps.filter(function (g) { return g.gap <= -5; });
    var over = gaps.filter(function (g) { return g.gap >= 5; }).sort(function (a, b) { return b.gap - a.gap; });
    var diag = [];
    if (under.length) {
      diag.push('<b>' + STRAT_LABEL[under[0].k] + '</b> — 목표보다 ' + fmt(Math.abs(under[0].gap), 1) +
        '%p 부족해요. 이 영역을 먼저 채우면 배분이 가까워집니다.');
    }
    if (over.length) {
      diag.push('<b>' + STRAT_LABEL[over[0].k] + '</b> — 목표보다 ' + fmt(over[0].gap, 1) +
        '%p 많아요. 일부를 줄여 부족한 영역으로 옮기는 걸 생각해 볼 수 있어요.');
    }
    if (!diag.length) diag.push('지금 보유 비중이 ' + st.name + ' 목표와 거의 맞습니다.');

    // 부족 영역 추천 종목
    var picks = [];
    under.slice(0, 2).forEach(function (g) {
      pfStrategyPicks(g.k, rows).slice(0, 1).forEach(function (c) { picks.push({ bucket: g.k, s: c.s, pr: c.pr }); });
    });
    if (!picks.length) {
      sleeves.slice().sort(function (a, b) { return sums[a] - sums[b]; }).slice(0, 1).forEach(function (k) {
        pfStrategyPicks(k, rows).slice(0, 2).forEach(function (c) { picks.push({ bucket: k, s: c.s, pr: c.pr }); });
      });
    }
    picks = picks.slice(0, 2);
    var pickHtml = picks.length ? '<div class="strat-picks"><span class="strat-picks-h">부족한 영역에 채울 후보</span>' +
      picks.map(function (p) {
        return '<div class="strat-pick">' +
          '<span class="sp-tag">' + STRAT_LABEL[p.bucket] + '</span>' +
          '<b>' + p.s.name + '</b>' + (isEtfAsset(p.s) ? ' ' + etfBadge() : '') +
          '<span class="sp-score">우선순위 ' + fmt(p.pr.value, 1) + '점</span>' +
          '<span class="sp-why">' + priorityReason(p.s, p.pr) + '</span>' +
          '<button class="mini-btn" data-target="stock:' + p.s.code + '">차트</button>' +
          '</div>';
      }).join('') + '</div>' : '<p class="hint">지금 담을 만한 후보를 찾지 못했어요 — 종목 발굴 탭에서 조건을 넓혀 보세요.</p>';

    return head +
      '<div class="strat-bars">' + barRows + cashRow + '</div>' +
      '<ul class="strat-diag">' + diag.map(function (d) { return '<li>' + d + '</li>'; }).join('') + '</ul>' +
      pickHtml +
      '<div class="hint strat-foot">비중은 보유종목 평가금액 기준이며, 현금은 보유 입력에 포함되지 않아 0%로 계산합니다. ' +
      'ETF는 국내·미국을 합쳐 지수·배당 ETF 한 영역으로 봅니다.</div>' +
      '</div>';
  }

  /* ================================================================
     🤖 A~L 자동 모의투자 리그 · 12팀 — 결과만 바로 보는 화면
     ================================================================ */
  /* 팀별 고정 색 — 12팀을 리더보드·탭·자산 곡선에서 같은 색으로 알아본다(라이트·다크 공통). */
  var TEAM_COLORS = {
    A: '#2563eb', B: '#d97706', C: '#059669', D: '#dc2626', E: '#7c3aed',
    F: '#0891b2', G: '#db2777', H: '#65a30d', I: '#ea580c', J: '#475569', K: '#0d9488',
    L: '#a21caf'
  };
  function teamColor(k) { return TEAM_COLORS[k] || '#64748b'; }

  function wonFmt(v) {
    if (v === null || v === undefined) return '—';
    return fmt(v, 0) + '원';
  }

  /* ---------------------------------------------------------------- 🔍 투자종목 통합 조회
     A~L 12팀의 보유 포지션과 자동 체결 일지를 종목코드 하나로 합쳐, 팀 탭을 하나하나 열지 않고
     종목명·코드로 바로 찾는다. 청산된 종목도 '체결 포함'에 남겨 그 팀이 무엇을 사고팔았는지 보인다.
     · 검색어 입력은 목록 영역(#paperFindBody)만 다시 그린다 → 입력창·커서가 그대로 유지된다.
     · 필터 칩도 같은 영역만 갱신해 세로 스크롤 위치를 뺏지 않는다. */
  var PAPER_FIND_TOP = 8;    // 검색어가 없을 때 먼저 보여 주는 줄 수(넘으면 '모두 보기')

  function paperFindState() {
    if (!STATE.paperFind) STATE.paperFind = { q: '', market: 'all', state: 'all', team: 'all' };
    return STATE.paperFind;
  }

  /* 차트 탭에서 열 수 있는 종목인지 — 일봉이 있거나 ETF 목록에 있는 코드만 버튼을 단다. */
  function paperChartable(code) {
    var a = assetByCode(String(code || ''));
    return !!(a && a.hasChart);
  }

  /* 팀별 보유·체결을 종목코드 하나로 합산한 목록을 만든다(보유 팀 수 많은 순 → 평가금액 순). */
  function paperHoldIndex(pt) {
    var teams = (pt && pt.teams) || {};
    var idx = {}, list = [];
    function slot(code, name, market) {
      var c = String(code);
      if (!idx[c]) {
        idx[c] = { code: c, name: name || c, market: market || 'KR',
                   holders: {}, holderCount: 0, trades: {}, teamSet: {},
                   buy: 0, sell: 0, value: 0,
                   lastBuy: '', lastTrade: '', lastPrice: null, lastTradePrice: null,
                   avgLow: null, avgHigh: null, chart: false, priceFromTrade: false };
        list.push(idx[c]);
      }
      if (name) idx[c].name = String(name);
      if (market) idx[c].market = String(market);
      return idx[c];
    }
    Object.keys(teams).sort().forEach(function (k) {
      var t = teams[k] || {};
      (t.positions || []).forEach(function (p) {
        if (!p || !p.code) return;
        var o = slot(p.code, p.name, p.market);
        if (o.holders[k]) return;
        o.holders[k] = { ret: p.ret_pct, avg: p.avg_price, qty: p.qty, current: p.current,
                         value: p.value_krw, pnl: p.pnl_krw, entry: p.entry_date || '' };
        o.holderCount++;
        o.teamSet[k] = 1;
        if (typeof p.value_krw === 'number') o.value += p.value_krw;
        if (typeof p.current === 'number' && p.current > 0) o.lastPrice = p.current;
        var ed = p.entry_date ? String(p.entry_date) : '';
        if (ed && ed > o.lastBuy) o.lastBuy = ed;
      });
      (t.trades || []).forEach(function (tr) {
        if (!tr || !tr.code) return;
        var o = slot(tr.code, tr.name, tr.market);
        var s = o.trades[k] || (o.trades[k] = { buy: 0, sell: 0 });
        if (tr.side === 'buy') { s.buy++; o.buy++; } else { s.sell++; o.sell++; }
        o.teamSet[k] = 1;
        var td = tr.date ? String(tr.date) : '';
        if (td && td >= o.lastTrade) {
          o.lastTrade = td;
          if (typeof tr.price === 'number' && tr.price > 0) o.lastTradePrice = tr.price;
        }
        if (tr.side === 'buy' && td && td > o.lastBuy) o.lastBuy = td;
      });
    });
    list.forEach(function (o) {
      o.teamKeys = Object.keys(o.teamSet).sort();
      var avgs = o.teamKeys.map(function (k) { return o.holders[k] ? o.holders[k].avg : null; })
        .filter(function (v) { return typeof v === 'number' && v > 0; });
      if (avgs.length) {
        o.avgLow = Math.min.apply(null, avgs);
        o.avgHigh = Math.max.apply(null, avgs);
      }
      if ((o.lastPrice === null || !(o.lastPrice > 0)) && typeof o.lastTradePrice === 'number') {
        o.lastPrice = o.lastTradePrice;
        o.priceFromTrade = true;
      }
      o.chart = paperChartable(o.code);
    });
    list.sort(function (a, b) {
      if (b.holderCount !== a.holderCount) return b.holderCount - a.holderCount;
      if (b.value !== a.value) return b.value - a.value;
      return String(a.name).localeCompare(String(b.name), 'ko');
    });
    return list;
  }

  function paperHoldMatch(r, f) {
    if (!f) return true;
    if (f.market && f.market !== 'all' && r.market !== f.market) return false;
    if (f.state === 'hold' && !r.holderCount) return false;
    if (f.team && f.team !== 'all' && !r.holders[f.team] && !r.trades[f.team]) return false;
    if (f.q) {
      var q = String(f.q).toLowerCase().replace(/\s+/g, '');
      var hay = (String(r.name) + ' ' + r.code).toLowerCase().replace(/\s+/g, '');
      if (hay.indexOf(q) < 0) return false;
    }
    return true;
  }

  function paperMktBadge(r) {
    if (etfByCode(r.code)) return '<span class="mkt-badge etf">📊 ETF</span>';
    if (r.market === 'US') return '<span class="mkt-badge us">🇺🇸 미국</span>';
    return '<span class="mkt-badge kr">🇰🇷 한국</span>';
  }

  /* 한 종목 줄 — 팀 배지(색 점 + 수익률, 누르면 그 팀 상세로) · 현재가·평단 범위·최근 매수일 · [📊 차트] */
  function paperHoldRowHtml(r) {
    var cur = r.market === 'US' ? 'USD' : 'KRW';
    var badges = r.teamKeys.map(function (k) {
      var h = r.holders[k], tr = r.trades[k], tip = [];
      if (h) {
        tip.push('보유 · 수익률 ' + pct(h.ret, 2));
        if (h.avg) tip.push('평단 ' + fmtPrice(h.avg, cur));
        if (h.entry) tip.push('매수 ' + h.entry);
      }
      if (tr) {
        tip.push('체결 ' + (tr.buy ? '매수 ' + tr.buy + '회' : '') +
          (tr.buy && tr.sell ? ' · ' : '') + (tr.sell ? '매도 ' + tr.sell + '회' : ''));
      }
      tip.push('누르면 ' + k + '팀 상세로');
      return '<button type="button" class="ph-team' + (h ? ' hold' : '') + '" data-phgoto="' + k + '"' +
        ' style="--tc:' + teamColor(k) + '" title="' + escHtml(tip.join(' · ')) + '" aria-label="' + escHtml(k + '팀 상세로 이동') + '">' +
        '<i class="pc-dot" style="background:' + teamColor(k) + '"></i>' + k +
        (h ? ' <em class="' + cls(h.ret) + '">' + pct(h.ret, 1) + '</em>'
           : ' <em class="flat">체결 ' + fmt((tr && (tr.buy + tr.sell)) || 0, 0) + '</em>') +
        '</button>';
    }).join('');
    var avg = '';
    if (r.avgLow !== null) {
      avg = (r.avgLow === r.avgHigh) ? fmtPrice(r.avgLow, cur)
        : fmtPrice(r.avgLow, cur) + '~' + fmtPrice(r.avgHigh, cur);
    }
    var meta = [];
    if (typeof r.lastPrice === 'number' && r.lastPrice > 0) {
      meta.push('현재 ' + fmtPrice(r.lastPrice, cur) + (r.priceFromTrade ? '(체결가)' : ''));
    }
    if (avg) meta.push('평단 ' + avg);
    if (r.lastBuy) meta.push('최근 매수 ' + r.lastBuy.slice(5));
    else if (r.lastTrade) meta.push('최근 체결 ' + r.lastTrade.slice(5));
    return '<div class="ph-row' + (r.holderCount ? '' : ' closed') + '" data-code="' + escHtml(r.code) + '">' +
      '<div class="ph-id"><b class="ph-name">' + escHtml(r.name) + '</b>' +
        '<span class="ph-code">' + escHtml(r.code) + '</span>' + paperMktBadge(r) + '</div>' +
      '<div class="ph-teams">' + badges + '</div>' +
      '<div class="ph-meta">' + meta.join(' · ') + '</div>' +
      (r.chart
        ? '<button type="button" class="mini-btn ph-chart" data-target="stock:' + escHtml(r.code) + '" title="' +
          escHtml(r.name + ' 📊 종목·차트분석으로') + '">📊 차트</button>'
        : '<span class="ph-noc" title="수집 일봉이 없는 종목이라 차트를 열 수 없습니다">차트 없음</span>') +
      '</div>';
  }

  /* 빠른 필터 칩 — 시장 · 상태 · 팀 (앞의 숫자는 걸리는 종목 수) */
  function paperFindChipsHtml(all, f) {
    var c = { all: all.length, KR: 0, US: 0, hold: 0 }, teamCnt = {};
    all.forEach(function (r) {
      if (r.market === 'US') c.US++; else c.KR++;
      if (r.holderCount) c.hold++;
      r.teamKeys.forEach(function (k) { teamCnt[k] = (teamCnt[k] || 0) + 1; });
    });
    function chip(kind, val, label, count) {
      var on = (f[kind] || 'all') === val;
      return '<button type="button" class="chip ph-chip' + (on ? ' on' : '') + '" data-ph' + kind + '="' + val + '"' +
        ' aria-pressed="' + (on ? 'true' : 'false') + '">' + label +
        (count === undefined ? '' : ' <em>' + fmt(count, 0) + '</em>') + '</button>';
    }
    var mkt = '<span class="ph-fgroup">시장</span>' +
      chip('market', 'all', '전체', c.all) +
      chip('market', 'KR', '🇰🇷 한국', c.KR) +
      chip('market', 'US', '🇺🇸 미국', c.US);
    var st = '<span class="ph-fgroup">상태</span>' +
      chip('state', 'all', '🔄 체결 포함', c.all) +
      chip('state', 'hold', '📦 보유 중', c.hold);
    var tm = '<span class="ph-fgroup">팀</span>' + chip('team', 'all', '전체');
    Object.keys(teamCnt).sort().forEach(function (k) {
      tm += chip('team', k, '<i class="pc-dot" style="background:' + teamColor(k) + '"></i>' + k, teamCnt[k]);
    });
    return '<div class="ph-filters"><div class="ph-frow">' + mkt + '</div>' +
      '<div class="ph-frow">' + st + '</div><div class="ph-frow">' + tm + '</div></div>';
  }

  function paperFindCountText(rows) {
    var hold = 0;
    rows.forEach(function (r) { if (r.holderCount) hold++; });
    return '<b>' + fmt(rows.length, 0) + '</b>종목' + (rows.length ? ' · 보유 ' + fmt(hold, 0) : '');
  }

  function paperFindListHtml(rows, f) {
    if (!rows.length) {
      return '<div class="ph-empty">' + (f.q
        ? '‘' + escHtml(f.q) + '’ 에 맞는 종목이 없습니다 — 이름·코드를 다시 확인하거나 필터를 [전체]로 바꿔 보세요.'
        : '조건에 맞는 종목이 없습니다 — 필터를 [전체]로 바꿔 보세요.') + '</div>';
    }
    var openAll = !!f.q || !!STATE.paperFindAll;
    var shown = openAll ? rows : rows.slice(0, PAPER_FIND_TOP);
    var more = '';
    if (!openAll && rows.length > PAPER_FIND_TOP) {
      more = '<button type="button" class="ph-more" data-phmore="1">' + fmt(rows.length, 0) +
        '종목 모두 보기 (앞 ' + PAPER_FIND_TOP + '종목 표시 중) ▾</button>';
    } else if (!f.q && STATE.paperFindAll && rows.length > PAPER_FIND_TOP) {
      more = '<button type="button" class="ph-more" data-phmore="0">접기 ▴</button>';
    }
    return '<div class="ph-list' + (openAll ? ' is-open' : '') + '">' + shown.map(paperHoldRowHtml).join('') +
      more + '</div>';
  }

  /* 🔍 통합 조회 카드 — 검색창(#paperSearch)과 결과 영역(#paperFindBody)을 나눠 둔다.
     검색·필터 때 결과 영역만 다시 그리므로 입력창의 글자·커서가 그대로 남는다. */
  function paperFindHtml(pt) {
    var f = paperFindState();
    var all = paperHoldIndex(pt);
    var rows = all.filter(function (r) { return paperHoldMatch(r, f); });
    var nt = Object.keys(pt.teams || {}).length;
    return '<div class="card paper-find" id="paperFind">' +
      '<div class="block-title">🔍 모의투자 투자종목 통합 조회 ' +
        '<span class="hint" style="font-weight:400">' + nt + '팀의 보유·체결 종목을 종목명·코드 하나로 찾습니다</span></div>' +
      '<div class="ph-search-row">' +
        '<input type="search" id="paperSearch" class="paper-search" autocomplete="off" spellcheck="false"' +
          ' value="' + escHtml(f.q) + '"' +
          ' placeholder="종목명·코드 검색 — 셀트리온 · 068270 · NVDA"' +
          ' aria-label="모의투자 투자종목 검색(종목명·종목코드)">' +
        '<span class="ph-count" id="paperHoldCount">' + paperFindCountText(rows) + '</span>' +
      '</div>' +
      '<div id="paperFindBody">' + paperFindChipsHtml(all, f) + paperFindListHtml(rows, f) + '</div>' +
      '<p class="hint ph-foot">팀 배지를 누르면 그 팀 상세로, <b>📊 차트</b>를 누르면 종목·차트분석으로 갑니다. ' +
        '수익률은 팀별 평가 손익 기준이고, 청산된 종목은 <b>체결 포함</b>에서 보입니다.</p>' +
      '</div>';
  }

  /* 검색 결과 영역만 다시 그린다 — 입력창(#paperSearch)은 건드리지 않는다. */
  function paperFindRefresh() {
    var pt = (STATE.data || {}).paper_trading;
    if (!pt || !pt.teams) return;
    var f = paperFindState();
    var all = paperHoldIndex(pt);
    var rows = all.filter(function (r) { return paperHoldMatch(r, f); });
    var cnt = $('#paperHoldCount');
    if (cnt) cnt.innerHTML = paperFindCountText(rows);
    var body = $('#paperFindBody');
    if (body) body.innerHTML = paperFindChipsHtml(all, f) + paperFindListHtml(rows, f);
    paperFindBind(true);
  }

  /* 통합 조회 안의 누를 것들을 연결한다.
     withTarget=true 는 목록만 다시 그린 뒤(검색·필터) — 그때는 차트 버튼도 여기서 연결한다. */
  function paperFindBind(withTarget) {
    $$('#paperFindBody [data-phmarket]').forEach(function (b) {
      b.addEventListener('click', function () {
        paperFindState().market = String(b.getAttribute('data-phmarket') || 'all');
        paperFindRefresh();
      });
    });
    $$('#paperFindBody [data-phstate]').forEach(function (b) {
      b.addEventListener('click', function () {
        paperFindState().state = String(b.getAttribute('data-phstate') || 'all');
        paperFindRefresh();
      });
    });
    $$('#paperFindBody [data-phteam]').forEach(function (b) {
      b.addEventListener('click', function () {
        paperFindState().team = String(b.getAttribute('data-phteam') || 'all');
        paperFindRefresh();
      });
    });
    $$('#paperFindBody [data-phmore]').forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.paperFindAll = b.getAttribute('data-phmore') === '1';
        paperFindRefresh();
      });
    });
    $$('#paperFindBody [data-phgoto]').forEach(function (b) {
      b.addEventListener('click', function () { paperGotoTeam(b.getAttribute('data-phgoto')); });
    });
    if (withTarget) {
      $$('#paperFindBody [data-target]').forEach(function (b) {
        if (b._phChart) return;
        b._phChart = true;
        b.addEventListener('click', function () {
          var v = String(b.getAttribute('data-target') || '').split(':');
          if (v.length !== 2) return;
          STATE.target = { type: v[0], key: v[1] };
          switchTab('chart');
          pushHistory();
        });
      });
    }
  }

  /* 팀 배지·리더보드 행에서 그 팀 상세로 — 화면을 다시 그린 뒤 상세 카드로 부드럽게 내려간다.
     다시 그리면 위쪽 내용 높이가 바뀌므로, 한 프레임(레이아웃)이 끝난 뒤 목표 위치를 직접 계산해 내려간다
     (scrollIntoView 는 다시 그린 직후 목표를 잘못 잡아 엉뚱한 곳으로 가는 경우가 있었다). */
  function paperGotoTeam(k) {
    if (!k) return;
    STATE.paperTeam = k;
    renderPaper();
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(function () { requestAnimationFrame(scrollToPaperTeam); });
    } else {
      scrollToPaperTeam();
    }
  }

  /* 팀 상세 카드의 위쪽이 고정 헤더·탭 바 바로 아래에 오도록 창을 스크롤한다. */
  function scrollToPaperTeam() {
    var el = $('#paperTeamDetail');
    if (!el || !el.getBoundingClientRect || !window || !window.scrollTo) return;
    var stick = stickyStackHeight();
    var y = el.getBoundingClientRect().top + (window.pageYOffset || window.scrollY || 0) - stick - 8;
    y = Math.max(0, Math.round(y));
    try { window.scrollTo({ top: y, left: 0, behavior: 'smooth' }); }
    catch (e) { try { window.scrollTo(0, y); } catch (e2) {} }
  }

  function paperTeamHtml(key, t, pt) {
    var st = t.stats || {};
    var cur = function (market) { return market === 'US' ? 'USD' : 'KRW'; };
    var posRows = (t.positions || []).map(function (p) {
      var can = paperChartable(p.code);
      return '<tr>' +
        '<td class="name-cell' + (can ? ' clickable' : '') + '"' +
          (can ? ' data-target="stock:' + escHtml(p.code) + '" role="button" tabindex="0" title="' +
            escHtml(p.name + ' · 📊 종목·차트분석으로') + '"' : '') + '>' +
          escHtml(p.name) + '<small>' + escHtml(p.code) + ' · ' + (p.market === 'US' ? '미국' : '한국') +
          (can ? ' <span class="pd-go">📊 차트</span>' : '') + '</small></td>' +
        '<td class="num">' + fmt(p.qty, p.market === 'US' ? 3 : 0) + '</td>' +
        '<td class="num">' + fmtPrice(p.avg_price, cur(p.market)) + '</td>' +
        '<td class="num">' + fmtPrice(p.current, cur(p.market)) + '</td>' +
        '<td class="num">' + wonFmt(p.value_krw) + '</td>' +
        '<td class="num ' + cls(p.ret_pct) + '">' + pct(p.ret_pct, 2) + '</td>' +
        '<td class="num ' + cls(p.pnl_krw) + '">' + signed(p.pnl_krw) + '원</td>' +
        '<td class="paper-basis">' + (p.basis || '—') + '</td>' +
        '</tr>';
    }).join('');
    var tradeRows = (t.trades || []).slice().reverse().map(function (tr) {
      var side = tr.side === 'buy' ? '<span class="paper-side buy">매수</span>' : '<span class="paper-side sell">매도</span>';
      var can = paperChartable(tr.code);
      return '<tr>' +
        '<td>' + tr.date + '</td>' +
        '<td>' + side + '</td>' +
        '<td class="name-cell' + (can ? ' clickable' : '') + '"' +
          (can ? ' data-target="stock:' + escHtml(tr.code) + '" role="button" tabindex="0" title="' +
            escHtml(tr.name + ' · 📊 종목·차트분석으로') + '"' : '') + '>' +
          escHtml(tr.name) + '<small>' + escHtml(tr.code) + (can ? ' <span class="pd-go">📊 차트</span>' : '') + '</small></td>' +
        '<td class="num">' + fmt(tr.qty, tr.market === 'US' ? 3 : 0) + '</td>' +
        '<td class="num">' + fmtPrice(tr.price, cur(tr.market)) + '</td>' +
        '<td class="num">' + wonFmt(tr.amount_krw) + '</td>' +
        '<td class="' + (tr.pnl_krw === undefined ? '' : cls(tr.pnl_krw)) + '">' +
          (tr.pnl_krw === undefined ? '—' : signed(tr.pnl_krw) + '원 (' + pct(tr.ret_pct, 1) + ')') + '</td>' +
        '<td class="paper-reason">' + tr.reason + '</td>' +
        '</tr>';
    }).join('');
    var curve = (st.curve || []);
    var spark = curve.length >= 5
      ? sparkline(curve, teamColor(key), 46)
      : '';
    var wtop = (t.weights_top || []);
    var wbadges = wtop.length
      ? '<div class="paper-weights"><span class="pw-h">⚖️ 적용 차트 가중치 TOP3</span>' +
        wtop.map(function (x, i) {
          return '<span class="pw-badge p' + (i + 1) + '">' + x.name + ' <b>' + x.weight + '%</b></span>';
        }).join('') +
        (t.weight_focus ? '<span class="pw-focus">' + t.weight_focus + '</span>' : '') + '</div>'
      : '';
    var mm = macroBlock();
    var mac = t.macro || {};
    var dfe = t.defense;
    var defLine = (dfe && dfe.line)
      ? '<div class="paper-def ' + (dfe.on ? 'on' : 'off') + '">' + dfe.line +
        (dfe.on && (dfe.stopped || []).length
          ? ' <span class="pd-stop">재진입 금지 ' + dfe.stopped.length + '종목(' +
            dfe.stopped.slice(0, 3).map(function (x) { return x.name; }).join(' · ') +
            (dfe.stopped.length > 3 ? ' 외' : '') + ')</span>'
          : '') + '</div>'
      : '';
    var pk = t.park || null;
    var parkLine = (pk && pk.qty)
      ? '<div class="paper-park" title="무이자 현금 대신 CD금리 ETF에 넣어 두고, 매수 자금이 필요하면 자동 환매합니다">' +
        '🏦 대기자금 파킹 — ' + escHtml(pk.name || pk.code) + ' <b>' + fmt(pk.qty, 0) + '주</b> · ' +
        wonFmt(pk.value_krw) +
        (typeof pk.ret_pct === 'number' ? ' <em class="' + cls(pk.ret_pct) + '">' + pct(pk.ret_pct, 2) + '</em>' : '') +
        ' <span class="hint">매수 신호가 오면 자동 환매</span></div>'
      : '';
    var cg = t.cash_guard;
    var guardLine = (cg && cg.line)
      ? '<div class="paper-def ' + (cg.on ? 'on' : 'off') + '" title="' + escHtml(cg.rule || '') + '">' +
        escHtml(cg.line) + '</div>'
      : '';
    var adj = (typeof mac.adj === 'number') ? mac.adj
      : ((mm && mm.regime === 'defense' && ['C', 'G', 'J', 'K'].indexOf(key) < 0) ? 3 : 0);
    var macChip = mm
      ? '<span class="paper-macro-chip ' + ((mm.tone) || 'neutral') + '" title="' +
        (mac.note || '매크로 국면이 방어이면 신규 진입 기준 점수를 올립니다') + '">🌐 ' +
        (mac.label || mm.regime_label) + (adj ? ' · 진입 기준 +' + fmt(adj, 0) + '점' : ' · 기준 그대로') +
        '</span>'
      : '';
    return '<div class="paper-team" id="paperTeamDetail">' +
      '<div class="paper-team-head">' +
      '<div><b>' + (t.emoji || '') + ' ' + (t.name || key) + '</b> <span class="hint">' + (t.style || '') + '</span>' +
      macChip +
      '<p class="hint">' + (t.desc || '') + ' · ' + (t.rule || '') + '</p>' +
      '<button type="button" class="pt-disc-btn" data-papertodisc="' + key + '" title="🔍 종목 스크리너를 ' + key + '팀 발굴 기준으로 열기">' +
        '🎯 종목발굴에서 이 팀 기준으로 전체 보기 →</button></div>' +
      '<div class="paper-team-kpi"><b class="' + cls(st.return_pct) + '">' + pct(st.return_pct, 2) + '</b>' +
      '<span>' + wonFmt(st.equity) + '</span></div>' +
      '</div>' +
      defLine +
      guardLine +
      parkLine +
      wbadges +
      '<div class="paper-kpis">' +
      '<div><span>현금</span><b>' + wonFmt(st.cash_equiv === undefined || st.cash_equiv === null ? st.cash : st.cash_equiv) + '</b><em>투자 ' + fmt(st.invested_pct, 1) + '%' +
        (st.park_value ? ' · 파킹 ' + wonFmt(st.park_value) : '') + '</em></div>' +
      (t.dividend_rule
        ? '<div><span>배당 인컴</span><b class="up">' + signed(st.dividend_income || 0) + '원</b><em>일할 적립(연 배당/252)</em></div>'
        : '') +
      '<div><span>실현 손익</span><b class="' + cls(st.realized) + '">' + signed(st.realized) + '원</b><em>완료 ' + (st.closed || 0) + '건</em></div>' +
      '<div><span>평가 손익</span><b class="' + cls(st.unrealized) + '">' + signed(st.unrealized) + '원</b><em>보유 ' + (st.positions || 0) + '종목</em></div>' +
      '<div><span>최대 낙폭(MDD)</span><b class="down">' + pct(st.mdd, 2) + '</b><em>자산 곡선</em></div>' +
      '</div>' +
      (spark ? '<div class="paper-curve">' + spark + '<span>일별 총 평가자산 흐름(원금 1억 → 오늘)</span></div>'
        : '<div class="paper-curve-note">일별 자산 흐름은 거래일이 5일 이상 쌓이면 그래프로 보여 드립니다.</div>') +
      '<div class="paper-sec-h">현재 보유 포지션 <span class="hint">' + (st.positions || 0) + ' / 최대 ' + (t.max_pos || 0) + '종목</span></div>' +
      (posRows
        ? '<div class="table-wrap"><table class="paper-table"><thead><tr><th>종목</th><th>수량</th><th>평단가</th><th>현재가</th>' +
          '<th>평가금액</th><th>수익률</th><th>평가손익</th><th>매수 근거</th></tr></thead><tbody>' + posRows + '</tbody></table></div>'
        : '<p class="hint">아직 보유 포지션이 없습니다 — 다음 종가 수집 때 신호에 맞춰 채웁니다.</p>') +
      '<div class="paper-sec-h">자동 체결 일지 <span class="hint">' + ((t.trades || []).length) + '건</span></div>' +
      (tradeRows
        ? '<div class="table-wrap"><table class="paper-table trades"><thead><tr><th>날짜</th><th>구분</th><th>종목</th><th>수량</th>' +
          '<th>가격</th><th>금액</th><th>손익</th><th>사유</th></tr></thead><tbody>' + tradeRows + '</tbody></table></div>'
        : '<p class="hint">체결 내역이 없습니다.</p>') +
      '</div>';
  }

  /* 📈 팀별 자산 곡선 비교 — 12팀을 같은 축에 색으로 구분해 겹쳐 그린다(원금 1억 기준선 포함). */
  function paperCurvesHtml(pt) {
    var teams = pt.teams || {};
    var keys = (pt.ranking || Object.keys(teams).sort()).filter(function (k) { return teams[k]; });
    var series = keys.map(function (k) {
      var t = teams[k] || {}, st = t.stats || {};
      var c = (st.curve || []).slice();
      if (c.length < 2) return null;
      return { k: k, name: t.name || k, emoji: t.emoji || '', color: teamColor(k),
               curve: c, ret: st.return_pct, rank: st.rank };
    }).filter(Boolean);
    if (series.length < 2) return '';
    var maxLen = 0, vals = [];
    series.forEach(function (s) { maxLen = Math.max(maxLen, s.curve.length); vals = vals.concat(s.curve); });
    var lo = Math.min.apply(null, vals.concat([100000000]));
    var hi = Math.max.apply(null, vals.concat([100000000]));
    var pad = (hi - lo) * 0.08 || 100000;
    lo -= pad; hi += pad;
    var W = 100, H = 40, top = 3, bot = 3;
    function yOf(v) { return (H - bot - ((v - lo) / (hi - lo || 1)) * (H - top - bot)).toFixed(2); }
    var lines = series.map(function (s) {
      var pts = s.curve.map(function (v, i) {
        var x = maxLen > 1 ? (i / (maxLen - 1) * W) : 0;
        return x.toFixed(2) + ',' + yOf(v);
      }).join(' ');
      return '<polyline points="' + pts + '" fill="none" stroke="' + s.color + '" stroke-width="1.6" ' +
        'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke">' +
        '<title>' + s.emoji + ' ' + s.name + ' ' + pct(s.ret, 2) + '</title></polyline>';
    }).join('');
    var baseY = yOf(100000000);
    var chart = '<svg class="paper-curves-svg" viewBox="0 0 ' + W + ' ' + H + '" ' +
      'preserveAspectRatio="none" role="img" aria-label="팀별 자산 곡선 비교">' +
      '<line x1="0" y1="' + baseY + '" x2="' + W + '" y2="' + baseY + '" stroke="currentColor" ' +
      'stroke-opacity="0.3" stroke-dasharray="2 2" stroke-width="1" vector-effect="non-scaling-stroke"/>' + lines + '</svg>';
    var legend = series.slice().sort(function (a, b) { return (b.ret || 0) - (a.ret || 0); })
      .map(function (s) {
        return '<span class="pc-leg"><i style="background:' + s.color + '"></i>' +
          s.emoji + ' ' + s.name + ' <b class="' + cls(s.ret) + '">' + pct(s.ret, 2) + '</b></span>';
      }).join('');
    return '<div class="card" style="margin:12px 0">' +
      '<div class="block-title">📈 팀별 자산 곡선 비교 ' +
      '<span class="hint" style="font-weight:400">원금 1억(점선) → 오늘 · ' + (Object.keys(teams).length) + '팀</span></div>' +
      '<div class="paper-curves">' + chart + '</div>' +
      '<div class="pc-legs">' + legend + '</div>' +
      '</div>';
  }

  /* ⚖️ 팀별 차트 기법 가중치 — 위 리더보드와 같은 숫자(수익률·승률·손익비·MDD)를 두 번 보여 주지 않도록
     성과표는 걷어내고, 13대 기법 × 12팀 가중치 매트릭스만 접이식(<details>)으로 둔다.
     리더보드의 '팀 · 전략' 칸에 적용 가중치 TOP2를 작은 글씨로 붙여 그 정보도 한 곳에서 본다. */
  function paperWeightsCompareHtml(pt) {
    var teams = pt.teams || {};
    var keys = Object.keys(teams).sort();
    if (keys.length < 2) return '';

    var head = '<th>차트 기법</th><th class="num">표준</th>' + keys.map(function (k) {
      return '<th class="num"><i class="pc-dot" style="background:' + teamColor(k) + '"></i>' + (teams[k].emoji || '') + ' ' + k + '</th>';
    }).join('');
    function cell(w, max) {
      if (!w) return '<td class="num w0">0</td>';
      var lv = (w >= max && max >= 12) ? 'w4' : (w >= 12 ? 'w3' : (w >= 7 ? 'w2' : 'w1'));
      return '<td class="num ' + lv + '">' + w + '</td>';
    }
    var body = C10.map(function (t) {
      var ws = keys.map(function (k) { return ((teams[k] || {}).chart_weights || {})[t.key] || 0; });
      var mx = Math.max.apply(null, ws.concat([t.w]));
      return '<tr><td class="name-cell">' + t.name + '<small>' + (t.sub || '') + '</small></td>' +
        '<td class="num w0">' + t.w + '</td>' +
        keys.map(function (k, i) { return cell(ws[i], mx); }).join('') + '</tr>';
    }).join('');

    return '<details class="paper-wfold">' +
      '<summary><span class="pwf-t">⚖️ 팀별 13대 기법 가중치 상세 비교</span>' +
        '<span class="hint">13대 기법 × ' + keys.length + '팀 · 표준 대비 %</span>' +
        '<i class="pwf-caret" aria-hidden="true">▸</i></summary>' +
      '<div class="paper-wfold-body">' +
        '<div class="table-wrap"><table class="paper-table wmatrix no-mcards"><thead><tr>' + head +
          '</tr></thead><tbody>' + body + '</tbody></table></div>' +
        foldNote('가중치 비교 기준',
          '팀 점수 = 13대 기법 점수(0~100)의 가중평균입니다. 표준 열은 차트·시그널·종목 발굴의 표준 가중치이고 A·B팀이 씁니다. ' +
          '팀별 성과(수익률·승률·손익비·MDD)는 위 실시간 리더보드에 있습니다.') +
      '</div></details>';
  }

  /* 🔬 13대 기법별 실제 수익 연관성 & 최적 가중치 분석 */
  function paperFactorHtml(pt) {
    var fa = pt.factor_analysis;
    if (!fa || !(fa.items || []).length) return '';
    var rec = fa.recommended_weights || {};
    var items = fa.items.slice().sort(function (a, b) { return (b.corr_10d || -9) - (a.corr_10d || -9); });
    var maxAbs = 0.01;
    items.forEach(function (it) { if (it.corr_10d !== null && Math.abs(it.corr_10d) > maxAbs) maxAbs = Math.abs(it.corr_10d); });
    var rows = items.map(function (it) {
      var c = it.corr_10d;
      var w = maxAbs ? Math.max(2, Math.abs(c || 0) / maxAbs * 100) : 2;
      var recW = rec[it.key] === undefined ? 0 : rec[it.key];
      var diff = recW - (it.weight_std || 0);
      return '<div class="fa-row">' +
        '<span class="fa-name">' + it.name + '</span>' +
        '<span class="fa-track"><i class="' + (c >= 0 ? 'up' : 'down') + '" style="width:' + fmt(w, 0) + '%"></i></span>' +
        '<b class="fa-val ' + cls(c) + '">' + (c === null ? '—' : (c >= 0 ? '+' : '') + fmt(c, 3)) + '</b>' +
        '<span class="fa-meta">상위30% ' + (it.top_ret_10d === null ? '—' : pct(it.top_ret_10d, 2)) +
          ' · 승률 ' + (it.win_rate_10d === null ? '—' : fmt(it.win_rate_10d, 0) + '%') + '</span>' +
        '<span class="fa-w">표준 ' + (it.weight_std || 0) + '% → 추천 <b>' + recW + '%</b>' +
          (diff ? ' <em class="' + cls(diff) + '">' + (diff > 0 ? '+' : '') + diff + '%p</em>' : '') + '</span></div>';
    }).join('');
    var topRec = C10.slice().sort(function (a, b) { return (rec[b.key] || 0) - (rec[a.key] || 0); }).slice(0, 4);
    var rank = (pt.ranking || []).filter(function (k) { return pt.teams && pt.teams[k]; });
    var bestK = rank[0];
    var bestT = bestK ? pt.teams[bestK] : null;
    var topCorr = items.slice(0, 3).filter(function (it) { return (it.corr_10d || 0) > 0; })
      .map(function (it) { return it.name + ' ' + (it.corr_10d >= 0 ? '+' : '') + fmt(it.corr_10d, 3); }).join(' · ');
    return '<div class="card" style="margin:12px 0">' +
      '<div class="block-title">🔬 13대 차트 기법별 수익 연관성 · 추천 가중치 ' +
      '<span class="hint" style="font-weight:400">기법 점수 ↔ 이후 10영업일 수익률 상관</span></div>' +
      '<div class="fa-kpis">' +
      '<div><span>분석 표본</span><b>' + fmt(fa.samples || 0, 0) + '구간</b><em>종목 ' + fmt(fa.stocks || 0, 0) + '개 · 5봉 간격</em></div>' +
      '<div><span>예측 구간</span><b>' + (fa.horizon_days || 10) + '영업일</b><em>점수 시점 → 이후 수익률</em></div>' +
      '<div><span>수익 연관성 1위</span><b>' + (topCorr || '—') + '</b><em>피어슨 상관계수</em></div>' +
      '<div><span>현재 1위 팀</span><b>' + (bestT ? ((bestT.emoji || '') + ' ' + (bestT.name || bestK)) : '—') + '</b><em>' +
        (bestT ? pct((bestT.stats || {}).return_pct, 2) + ' · ' + ((bestT.weights_top || [])[0] ? bestT.weights_top[0].name + ' ' + bestT.weights_top[0].weight + '%' : '') : '') + '</em></div>' +
      '</div>' +
      '<div class="fa-bars">' + rows + '</div>' +
      '<div class="fa-reco"><b>🎯 데이터 기반 추천 가중치</b><span>' + topRec.map(function (t) {
        return t.name + ' <b>' + (rec[t.key] || 0) + '%</b>';
      }).join(' · ') + '</span>' +
      '<em>합계 ' + fmt(Object.keys(rec).reduce(function (a, k) { return a + (rec[k] || 0); }, 0), 0) + '% · 종목 발굴·보유종목 진단에 기본 적용</em></div>' +
      '<p class="hint fa-sum">' + (fa.method || '') + ' ' + (fa.blend ? '실증 60% + 표준 40% 혼합, 상한 22%' : '') +
      ' · 추천 가중치는 종목 발굴·보유종목 진단의 기본 기준입니다.</p>' +
      foldNote('분석 방법·한계', (fa.note || '') +
        ' 상위30% 평균수익·승률은 기법 점수 상위 30% 표본의 값입니다.') +
      '</div>';
  }

  function renderPaper() {
    var box = $('#paperBody');
    if (!box) return;
    var d = STATE.data;
    var pt = d && d.paper_trading;
    if (!pt || !pt.teams) {
      box.innerHTML = '<div class="skeleton">모의투자 데이터가 없습니다 — <code>scripts/fetch_data.py</code> 로 데이터를 만들면 표시됩니다.</div>';
      return;
    }
    var teams = pt.teams;
    var order = (pt.ranking || ['A', 'B', 'C']).filter(function (k) { return teams[k]; });
    var bench = pt.benchmark || {};
    var medals = { 1: '🥇', 2: '🥈', 3: '🥉' };
    var rows = order.map(function (k) {
      var t = teams[k], s = t.stats || {};
      var w2 = (t.weights_top || []).slice(0, 2).map(function (x) { return x.name + ' ' + x.weight + '%'; }).join(' · ');
      return '<tr class="paper-lb-row' + (s.rank === 1 ? ' leader' : '') + '" data-paperrow="' + k + '"' +
        ' tabindex="0" title="' + escHtml((t.name || k) + ' 상세로 이동') + '">' +
        '<td class="num"><b>' + (medals[s.rank] || '') + ' ' + (s.rank || '-') + '</b></td>' +
        '<td class="name-cell"><b><i class="pc-dot" style="background:' + teamColor(k) + '"></i>' +
          (t.emoji || '') + ' ' + (t.name || k) + '</b><small>' + (t.style || '') + '</small>' +
          (w2 ? '<span class="lb-w">⚖️ ' + w2 + '</span>' : '') + '</td>' +
        '<td class="num">' + wonFmt(s.equity) + '</td>' +
        '<td class="num ' + cls(s.return_pct) + '"><b>' + pct(s.return_pct, 2) + '</b></td>' +
        '<td class="num m-full"><span class="' + cls(s.realized) + '">' + signed(s.realized) + '원</span> / ' +
          '<span class="' + cls(s.unrealized) + '">' + signed(s.unrealized) + '원</span></td>' +
        '<td class="num">' + (s.win_rate === null || s.win_rate === undefined ? '—' : fmt(s.win_rate, 0) + '%') +
          ' <small>' + (s.wins || 0) + '승 ' + (s.losses || 0) + '패</small></td>' +
        '<td class="num">' + (s.profit_factor === null || s.profit_factor === undefined ? '—' : fmt(s.profit_factor, 2)) + '</td>' +
        '<td class="num down">' + pct(s.mdd, 2) + '</td>' +
        '<td class="num ' + cls(s.excess_vs_kospi) + '">' + pct(s.excess_vs_kospi, 2) + '</td>' +
        '<td class="num">' + (s.trades || 0) + '회</td>' +
        '</tr>';
    }).join('');

    var sel = STATE.paperTeam || order[0];
    if (!teams[sel]) sel = order[0];
    var teamKeys = Object.keys(teams).sort();
    var teamLabel = teamKeys.join('·');
    var tabs = order.map(function (k) {
      var t = teams[k], s = t.stats || {};
      return '<button class="chip paper-tab' + (k === sel ? ' on' : '') + '" data-paperteam="' + k + '" ' +
        'style="--tc:' + teamColor(k) + '">' +
        '<i class="pc-dot" style="background:' + teamColor(k) + '"></i>' +
        (t.emoji || '') + ' ' + (t.name || k) + ' <em class="' + cls(s.return_pct) + '">' + pct(s.return_pct, 2) + '</em></button>';
    }).join('');

    var period = pt.period || {};
    var fills = (pt.today_fills || []);
    // 모바일 밀도 — 체결이 많을 때는 앞 8건만 보이고 나머지는 건수로 접는다.
    var fillsShow = fills.length > 8 ? fills.slice(0, 8) : fills;
    var fillsMore = fills.length > fillsShow.length ? ' 외 ' + (fills.length - fillsShow.length) + '건' : '';
    box.innerHTML =
      '<div class="paper-banner">' +
        '<div class="pb-left"><b>🤖 원금 1억 원 · ' + (teamKeys.length > 1 ? 'A~' + teamKeys[teamKeys.length - 1] + ' ' + teamKeys.length + '팀' : teamLabel) + ' 자동 모의투자 리그</b>' +
        '<span>' + (period.label || '') + ' · ' + (period.note || '') + '</span>' +
        '<span class="hint">마지막 갱신 ' + fmtDateTime(pt.updated_at) + ' · 달러/원 ' + fmt((pt.fx || {}).usdkrw, 2) +
        '원 · ' + (pt.note || '') + '</span></div>' +
        '<div class="pb-right"><span>벤치마크 ' + (bench.name || '코스피') + '</span>' +
        '<b class="' + cls(bench.return_pct) + '">' + pct(bench.return_pct, 2) + '</b>' +
        '<em>' + fmt(bench.start_close, 2) + ' → ' + fmt(bench.now_close, 2) + '</em></div>' +
      '</div>' +
      (fills.length ? '<div class="paper-fills"><b>최근 수집 체결 ' + fills.length + '건</b><span>' + fillsShow.join(' · ') + fillsMore + '</span></div>' : '') +
      (macroBlock() ? '<div class="paper-macro ' + ((macroBlock().tone) || 'neutral') + '" title="' +
        escHtml(macroBlock().summary || '') + '">' +
        '<b>🌐 매크로 국면 ' + (macroBlock().regime_label || '') +
        (typeof macroBlock().score === 'number' ? ' ' + fmt(macroBlock().score, 0) + '점' : '') + '</b>' +
        '<span>' + ((pt.macro || {}).regime === 'defense'
          ? '방어 국면 — 진입 기준 +' + fmt((pt.macro || {}).entry_adj || 3, 0) + '점(A·B·D·E·F·H·I) · C·G·J·K는 현금 비중으로 대응'
          : '진입 기준 그대로 — 팀별 적용은 팀 상세 배지에') + '</span></div>' : '') +
      '<div class="card">' +
        '<div class="block-title">🏆 실시간 리더보드 <span class="hint" style="font-weight:400">A~' +
          (teamKeys.length > 1 ? teamKeys[teamKeys.length - 1] + ' ' + teamKeys.length + '팀' : '') + '</span></div>' +
        '<div class="table-wrap"><table class="paper-table leader"><thead><tr>' +
          '<th>순위</th><th>팀 · 전략</th><th>총 평가자산</th><th>수익률</th><th>실현/평가 손익</th>' +
          '<th>승률</th><th>손익비</th><th>MDD</th><th>코스피 대비</th><th>거래</th>' +
        '</tr></thead><tbody>' + rows + '</tbody></table></div>' +
      '</div>' +
      (pt.defense_note ? '<div class="paper-def on" title="' + escHtml(pt.defense_note) + '">' +
        '🛡 하락장 방어 규칙 — 200일선 아래·추세전환 경고 2단계면 신규 매수 중단, 손절 종목은 재진입 금지' +
        ' <span class="pd-stop">적용 팀·종목은 팀 상세에</span></div>' : '') +
      paperCurvesHtml(pt) +
      paperWeightsCompareHtml(pt) +
      paperFindHtml(pt) +
      '<div class="paper-tabs">' + tabs + '</div>' +
      paperTeamHtml(sel, teams[sel], pt) +
      paperFactorHtml(pt) +
      foldNote('모의투자 계산 기준',
        '실제 주문이 아닌 가상 매매입니다. 평일 08:30·16:00 수집 때 그 시장의 새 확정 종가로만 체결하고(같은 종가로 두 번 체결하지 않음), ' +
        '미국 종목은 수집한 달러/원으로 원화 환산합니다. 수수료·세금·슬리피지는 반영하지 않습니다.');
    paperFindBind(false);
    // 표 카드 모드(≤768px)를 이 자리에서 한 번에 적용한다 —
    // MutationObserver 가 90ms 뒤에 하면, 그 전에 잰 위치로 스크롤할 때 어긌아 들어간다.
    if (typeof decorateTables === 'function') decorateTables(box);
    var pin = $('#paperSearch');
    if (pin) {
      pin.addEventListener('input', function () {
        paperFindState().q = String(pin.value || '');
        paperFindRefresh();
      });
      pin.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && pin.value) {
          pin.value = '';
          paperFindState().q = '';
          paperFindRefresh();
        }
      });
    }
    $$('#paperBody [data-paperteam]').forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.paperTeam = b.getAttribute('data-paperteam');
        renderPaper();
      });
    });
    // 🎯 팀 상세 → 종목발굴에서 그 팀 기준으로 전체 보기(양방향 연결)
    $$('#paperBody [data-papertodisc]').forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        ptTeamToScreen(b.getAttribute('data-papertodisc'));
      });
    });
    $$('#paperBody tr[data-paperrow]').forEach(function (tr) {
      var go = function () { paperGotoTeam(tr.getAttribute('data-paperrow')); };
      tr.addEventListener('click', go);
      tr.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); }
      });
    });
    $$('#paperBody [data-target]').forEach(function (b) {
      b.addEventListener('click', function () {
        var v = String(b.getAttribute('data-target') || '').split(':');
        if (v.length !== 2) return;
        STATE.target = { type: v[0], key: v[1] };
        switchTab('chart');
      });
    });
  }

  /* ---------------------------------------------------------------- 🪙 금·은 투자
     금·은 선물(COMEX)·현물·원화 환산·금/은 비율을 한 화면에 모으고, 매크로(달러·금리)와
     추세를 묶은 투자의견, 국내 상장 금·은 ETF, 투자 수단별 세금·비용 비교를 함께 보여 준다.
     수치는 scripts/fetch_data.py 의 precious_metals 블록을 그대로 쓰고 화면에서 만들지 않는다. */
  var MT_MODES = [
    { key: 'both', label: '금·은 함께' },
    { key: 'gold', label: '금' },
    { key: 'silver', label: '은' },
    { key: 'ratio', label: '금/은 비율' }
  ];
  /* 관찰 기간 — 서버(precious_metals.*.ranges)가 1·3·5·10년 구간의 시작일·등락률·고점·저점을
     계산해 두고, 차트는 같은 start_date 이후 봉만 잘라 그려서 배지 숫자와 그림이 어긋나지 않는다. */
  var MT_RANGES = [
    { key: '1y', label: '1년' },
    { key: '3y', label: '3년' },
    { key: '5y', label: '5년' },
    { key: '10y', label: '10년' }
  ];
  var MT_RANGE_DEFAULT = '1y';

  /* 투자 수단별 세금·비용 — 상품 설명서가 아니라 '무엇이 다른지' 비교용 요약이다.
     세율·수수료는 상품·시점·금융소득 종합과세 여부에 따라 달라진다(화면에 함께 적는다). */
  var MT_TAX_ROWS = [
    { med: 'KRX 금시장 (금 현물)', tax: '양도소득세·배당소득세 비과세',
      cost: '부가세 면제(실물 인출 시 10%) · 거래수수료 0.1~0.4%',
      use: '계좌에서 1g 단위로 금을 사고팜. 은은 거래 대상이 아님' },
    { med: '국내 상장 금·은 ETF', tax: '매매차익 배당소득세 15.4%',
      cost: '총보수 0.3~0.5% · 연금저축·IRP에 담으면 과세이연',
      use: '소액·분할 매매에 편하고 은 ETF까지 고를 수 있음' },
    { med: '골드뱅킹 (금 통장)', tax: '차익 비과세',
      cost: '환전 스프레드·수수료 0.1~1%',
      use: '은행 앱에서 0.01g 단위 거래. 이자는 없음' },
    { med: '실물 골드바·은괴', tax: '개인 간 거래 차익 비과세',
      cost: '부가세 10% + 세공비·프리미엄 · 되팔 때 스프레드 큼',
      use: '보관·소장 목적. 현금화가 느리고 유통 비용이 큼' }
  ];

  function mtData() { return (STATE.data && STATE.data.precious_metals) || null; }

  function mtSigClass(tone) {
    return tone === 'buy' ? 'buy' : (tone === 'hold' ? 'hold' : 'watch');
  }

  function mtToneClass(tone) {
    // 금/은 비율 존 — 저평가(buy)는 매수 색, 저평가 심화·고평가는 주의(앰버), 그 외는 중립.
    return tone === 'buy' ? 'buy' : ((tone === 'warn' || tone === 'sell') ? 'watch' : 'flat');
  }

  /* 금·은 투자의견 카드 — 신호 배지 + 점수 + 핵심 근거 3줄 + 단기·중기·비중 */
  function mtOutlookCard(key, o, m) {
    if (!o) return '';
    var sigCls = mtSigClass(o.tone);
    var score = Math.max(0, Math.min(100, Number(o.score) || 0));
    var f = (m && m.futures) || {};
    var checks = (o.checks || []).slice().sort(function (a, b) {
      return Math.abs(b.delta || 0) - Math.abs(a.delta || 0);
    });
    var reasons = checks.slice(0, 3).map(function (c) {
      var hc = c.verdict === '긍정' ? 'bull' : (c.verdict === '부정' ? 'bear' : 'key');
      return '<li><span class="mt-rv hl-' + hc + '">' + escHtml(c.verdict || '중립') + '</span>' +
        escHtml(c.reason || '') + '</li>';
    }).join('');
    var plan = [
      { k: '단기', v: o.short },
      { k: '중기', v: o.mid },
      { k: '비중', v: o.weight }
    ].map(function (r) {
      return '<div class="mt-plan-row"><b>' + r.k + '</b><span>' + escHtml(r.v || '—') + '</span></div>';
    }).join('');
    var priceHtml = (f.price === null || f.price === undefined) ? '' :
      '<span class="mt-op-price">' + fmt(f.price, key === 'gold' ? 2 : 3) + '<small> USD/oz</small>' +
      ' <em class="' + cls(f.change_pct) + '">' + pct(f.change_pct, 2) + '</em></span>';
    return '<div class="card mt-op ' + key + '">' +
      '<div class="mt-op-head">' +
        '<span class="mt-op-title"><i class="mt-dot ' + key + '"></i>' +
        (key === 'gold' ? '금' : '은') + ' 투자의견</span>' +
        '<span class="mt-sig ' + sigCls + '">' + escHtml(o.signal || '—') + '</span>' +
      '</div>' +
      '<div class="mt-op-score">' +
        '<b class="' + sigCls + '">' + fmt(score, 0) + '</b><small>/100</small>' +
        '<div class="mt-score-bar"><i class="' + sigCls + '" style="width:' + score.toFixed(0) + '%"></i></div>' +
        priceHtml +
      '</div>' +
      '<ul class="mt-reasons">' + reasons + '</ul>' +
      '<div class="mt-plan">' + plan + '</div>' +
      (o.risk ? '<p class="mt-risk">⚠ ' + escHtml(o.risk) + '</p>' : '') +
      (checks.length ? '<details class="note-fold mt-checks"><summary>ⓘ 채점 근거 ' + checks.length + '개</summary>' +
        '<div class="note-body"><ul>' + checks.map(function (c) {
          return '<li><b>' + escHtml(c.name || '') + '</b> ' + escHtml(c.value || '') + ' · ' +
            (c.delta > 0 ? '+' : '') + fmt(c.delta, 1) + '점</li>';
        }).join('') + '</ul></div></details>' : '') +
      '</div>';
  }

  /* 매크로 신호 — 달러 인덱스·미 10년물·금/은 비율 */
  function mtMacroCard(pm) {
    var items = ((pm.outlook || {}).macro) || [];
    if (!items.length) return '';
    return '<div class="card mt-macro">' +
      '<div class="block-title">🧭 매크로 신호 <span class="hint">금·은값을 움직이는 달러·금리·금은비율</span></div>' +
      '<div class="mt-macro-grid">' + items.map(function (x) {
        return '<div class="mt-macro-item ' + (x.tone || 'flat') + '">' +
          '<span class="mt-macro-name">' + escHtml(x.name || '') + '</span>' +
          '<b>' + escHtml(x.value || '—') + '</b>' +
          '<span class="mt-macro-sub">' + escHtml(x.sub || '') + '</span>' +
          '<p>' + escHtml(x.note || '') + '</p></div>';
      }).join('') + '</div></div>';
  }

  function mtKpi(label, value, unit, sub, cls2) {
    return '<div class="mt-kpi ' + (cls2 || '') + '">' +
      '<span class="mt-kpi-label">' + label + '</span>' +
      '<b class="mt-kpi-val">' + value + (unit ? '<small>' + unit + '</small>' : '') + '</b>' +
      (sub ? '<span class="mt-kpi-sub">' + sub + '</span>' : '') + '</div>';
  }

  /* 시세 KPI — 선물·현물·원화 환산·금은비율 */
  function mtKpiHtml(pm) {
    var g = pm.gold || {}, s = pm.silver || {};
    var gf = g.futures || {}, sf = s.futures || {};
    var gs = g.spot, ss = s.spot;
    var out = '';
    out += mtKpi('금 선물 (COMEX)', fmt(gf.price, 2), ' USD/oz',
      '<em class="' + cls(gf.change_pct) + '">' + pct(gf.change_pct, 2) + '</em> · 20일 ' + pct(gf.change_20d, 2), 'gold');
    out += mtKpi('은 선물 (COMEX)', fmt(sf.price, 3), ' USD/oz',
      '<em class="' + cls(sf.change_pct) + '">' + pct(sf.change_pct, 2) + '</em> · 20일 ' + pct(sf.change_20d, 2), 'silver');
    if (gs) {
      out += mtKpi('금 현물 (XAU)', fmt(gs.price, 2), ' USD/oz',
        g.basis ? '선물 괴리 ' + pct(g.basis.pct, 2) + ' · ' + escHtml(g.basis.state) : '15분 지연', 'gold');
    }
    if (ss) {
      out += mtKpi('은 현물 (XAG)', fmt(ss.price, 3), ' USD/oz',
        s.basis ? '선물 괴리 ' + pct(s.basis.pct, 2) + ' · ' + escHtml(s.basis.state) : '15분 지연', 'silver');
    }
    if (g.krw) {
      out += mtKpi('금 1돈 (3.75g)', fmt(g.krw.per_don, 0), ' 원',
        '1g ' + fmt(g.krw.per_g, 0) + '원 · 환율 ' + fmt(g.krw.usdkrw, 2) + '원', 'gold');
    }
    if (s.krw) {
      out += mtKpi('은 1돈 (3.75g)', fmt(s.krw.per_don, 0), ' 원',
        '1g ' + fmt(s.krw.per_g, 0) + '원 · 환율 ' + fmt(s.krw.usdkrw, 2) + '원', 'silver');
    }
    if (pm.ratio) {
      out += mtKpi('금/은 비율', fmt(pm.ratio.value, 1), '배', escHtml(pm.ratio.zone || ''), 'ratio');
    }
    return '<div class="mt-kpis">' + out + '</div>';
  }

  /* 금/은 비율 — 3개월 밴드 위 현재 위치 */
  function mtRatioCard(pm) {
    var r = pm.ratio;
    if (!r) return '';
    var band = r.band || {};
    var lo = Math.min(65, band.min === undefined ? 65 : band.min);
    var hi = Math.max(90, band.max === undefined ? 90 : band.max);
    var pos = Math.max(0, Math.min(100, (r.value - lo) / (hi - lo) * 100));
    var ticks = [70, 80, 85].map(function (t) {
      var p = (t - lo) / (hi - lo) * 100;
      return '<span class="mt-rscale-tick" style="left:' + p.toFixed(1) + '%"><i></i><b>' + t + '</b></span>';
    }).join('');
    var chg = (r.change_20d === null || r.change_20d === undefined) ? '' :
      ' · 20일 ' + (r.change_20d > 0 ? '+' : '') + fmt(r.change_20d, 2) + '배';
    return '<div class="card mt-ratio">' +
      '<div class="mt-ratio-head">' +
        '<div class="block-title">⚖️ 금/은 비율 <span class="hint">금 1온스 ÷ 은 1온스</span></div>' +
        '<span class="mt-sig ' + mtToneClass(r.zone_tone) + '">' + fmt(r.value, 1) + '배</span>' +
      '</div>' +
      '<div class="mt-rscale">' + ticks + '<i class="mt-rscale-pin" style="left:' + pos.toFixed(1) + '%"></i></div>' +
      '<div class="mt-rscale-legend"><span>← 70배 이하 은 고평가</span><span>85배 이상 은 저평가 →</span></div>' +
      '<p class="mt-ratio-note">' + escHtml(r.zone || '') +
        (band.min !== undefined ? ' · 최근 3개월 밴드 ' + fmt(band.min, 1) + '~' + fmt(band.max, 1) + '배(평균 ' + fmt(band.avg, 1) + '배)' : '') +
        chg + '</p>' +
      (r.note ? foldNote('비율 읽는 법', escHtml(r.note)) : '') +
      '</div>';
  }

  /* 관찰 기간(1·3·5·10년) × 대상(금·은 함께 / 금 / 은 / 금·은 비율) 시계열.
     서버가 계산한 ranges[기간].start_date 이후 봉만 잘라 쓰고, 봉이 많으면(10년 ≈ 2,500봉)
     화면 폭에 맞춰 균등 샘플링해 SVG 문자열·렌더 부담을 줄인다(배지 수치는 서버 원값). */
  var MT_MAX_POINTS = 520;

  function mtRangeKey() {
    var k = STATE.mtRange;
    var ok = MT_RANGES.some(function (r) { return r.key === k; });
    return ok ? k : MT_RANGE_DEFAULT;
  }

  function mtRangeLabel(key) {
    var want = key || mtRangeKey();
    var hit = MT_RANGES.filter(function (r) { return r.key === want; })[0];
    return hit ? hit.label : '1년';
  }

  function mtSliceFrom(dates, vals, startDate) {
    var s = 0, i;
    if (startDate) {
      for (i = 0; i < dates.length; i++) {
        if (dates[i] >= startDate) { s = i; break; }
      }
    }
    return { dates: dates.slice(s), values: vals.slice(s) };
  }

  function mtSampleSeries(S, limit) {
    var n = S.dates.length, cap = limit || MT_MAX_POINTS;
    if (n <= cap) return S;
    var step = Math.ceil(n / cap), idx = [], i;
    for (i = 0; i < n; i += step) idx.push(i);
    if (idx[idx.length - 1] !== n - 1) idx.push(n - 1);
    function take(arr) {
      return (arr && arr.length) ? idx.map(function (k) { return arr[k]; }) : [];
    }
    return {
      dates: idx.map(function (k) { return S.dates[k]; }),
      gold: take(S.gold), silver: take(S.silver), ratio: take(S.ratio)
    };
  }

  function mtSeriesFor(mode, range) {
    var pm = mtData() || {};
    function longOf(f) {
      f = f || {};
      var d = (f.dates_long && f.dates_long.length ? f.dates_long : f.dates) || [];
      var c = (f.closes_long && f.closes_long.length ? f.closes_long : f.closes) || [];
      var rs = (f.ranges || {})[range];
      return mtSliceFrom(d, c, rs && rs.start_date);
    }
    if (mode === 'ratio') {
      var r = pm.ratio || {};
      var rd = (r.dates_long && r.dates_long.length ? r.dates_long : r.dates) || [];
      var rv = (r.series_long && r.series_long.length ? r.series_long : r.series) || [];
      var rr = (r.ranges || {})[range];
      var rw = mtSliceFrom(rd, rv, rr && rr.start_date);
      return { dates: rw.dates, gold: [], silver: [], ratio: rw.values };
    }
    var gw = longOf((pm.gold || {}).futures);
    var sw = longOf((pm.silver || {}).futures);
    if (mode === 'gold') return { dates: gw.dates, gold: gw.values, silver: [], ratio: [] };
    if (mode === 'silver') return { dates: sw.dates, gold: [], silver: sw.values, ratio: [] };
    var gm = {}, sm = {}, i;
    for (i = 0; i < gw.dates.length; i++) gm[gw.dates[i]] = gw.values[i];
    for (i = 0; i < sw.dates.length; i++) sm[sw.dates[i]] = sw.values[i];
    var dates = gw.dates.filter(function (d) { return sm[d] !== undefined && gm[d] !== undefined; });
    return {
      dates: dates,
      gold: dates.map(function (d) { return gm[d]; }),
      silver: dates.map(function (d) { return sm[d]; }),
      ratio: []
    };
  }

  function mtChartSeries(mode, range) {
    return mtSampleSeries(mtSeriesFor(mode || 'both', range || mtRangeKey()));
  }

  function mtAreaPath(arr, yf, n, xf, baseY) {
    var d = '', started = false, firstX = 0, lastX = 0, k, v;
    for (k = 0; k < n; k++) {
      v = arr[k];
      if (v === null || v === undefined) continue;
      if (!started) { d += 'M' + xf(k).toFixed(1) + ',' + yf(v).toFixed(1); firstX = xf(k); started = true; }
      else d += 'L' + xf(k).toFixed(1) + ',' + yf(v).toFixed(1);
      lastX = xf(k);
    }
    if (!started) return '';
    return d + 'L' + lastX.toFixed(1) + ',' + baseY + 'L' + firstX.toFixed(1) + ',' + baseY + 'Z';
  }

  function mtLegendHtml(mode) {
    if (mode === 'ratio') return '<span class="mt-legend" id="mtLegend"><i class="ratio"></i>금/은 비율</span>';
    if (mode === 'gold') return '<span class="mt-legend" id="mtLegend"><i class="gold"></i>금</span>';
    if (mode === 'silver') return '<span class="mt-legend" id="mtLegend"><i class="silver"></i>은</span>';
    return '<span class="mt-legend" id="mtLegend"><i class="gold"></i>금 <i class="silver"></i>은</span>';
  }

  function mtChartHtml(mode, range) {
    var S = mtChartSeries(mode, range);
    var rl = mtRangeLabel(range);
    if (S.dates.length < 2) {
      return '<div class="note">선택한 기간(' + escHtml(rl) + ')의 시세가 2일 이상 모여야 차트를 그릴 수 있습니다.</div>';
    }
    var host = $('#mtChartHost');
    var W = Math.max(320, (host && host.clientWidth) || 720);
    var narrow = W <= 640;
    var isRatio = mode === 'ratio';
    var H = narrow ? 220 : 280, L = 46, R = (mode === 'both' ? (narrow ? 54 : 58) : 16), T = 14, B = 26;
    var n = S.dates.length;
    var modeCls = isRatio ? 'ratio' : (mode === 'silver' ? 'silver' : 'gold');

    function span(arr) {
      var vals = arr.filter(function (v) { return v !== null && v !== undefined; });
      if (!vals.length) return [0, 1];
      var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
      var pad = (mx - mn) * 0.1 || (mx * 0.02) || 1;
      return [mn - pad, mx + pad];
    }
    var pri = isRatio ? S.ratio : (mode === 'silver' ? S.silver : S.gold);
    var sec = mode === 'both' ? S.silver : null;
    var ra = span(pri), rb = sec ? span(sec) : [0, 1];
    var xf = function (i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); };
    var ya = function (v) { return T + (H - T - B) * (1 - (v - ra[0]) / (ra[1] - ra[0])); };
    var yb = function (v) { return T + (H - T - B) * (1 - (v - rb[0]) / (rb[1] - rb[0])); };
    var adg = isRatio ? 1 : (ra[1] >= 200 ? 0 : 1);
    var ads = rb[1] >= 200 ? 0 : 1;

    var grid = '', i, gy, va, vb;
    for (i = 0; i <= 3; i++) {
      gy = T + (H - T - B) * i / 3;
      va = ra[1] - (ra[1] - ra[0]) * i / 3;
      vb = rb[1] - (rb[1] - rb[0]) * i / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>';
      grid += '<text class="mt-axis ' + modeCls + '" x="' + (L - 7) + '" y="' + (gy + 3.4).toFixed(1) +
        '" text-anchor="end">' + fmt(va, adg) + '</text>';
      if (mode === 'both') {
        grid += '<text class="mt-axis silver" x="' + (W - R + 7) + '" y="' + (gy + 3.4).toFixed(1) +
          '" text-anchor="start">' + fmt(vb, ads) + '</text>';
      }
    }

    /* 가로축 — 1년은 월.일, 3·5년은 연.월, 10년은 연도만 적어 눈금이 겹치지 않게 한다. */
    function tickLabel(d) {
      if (range === '10y') return d.slice(0, 4);
      if (range === '1y') return d.slice(5, 7) + '.' + d.slice(8, 10);
      return d.slice(2, 4) + '.' + d.slice(5, 7);
    }
    var tn = narrow ? 3 : 5, ticks = [];
    for (i = 0; i < tn; i++) ticks.push(Math.round((n - 1) * i / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = xf(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".5"/>' +
        '<text class="mt-axis" x="' + tx + '" y="' + (H - B + 17) + '" text-anchor="middle">' +
        escHtml(tickLabel(S.dates[idx])) + '</text>';
    }).join('');

    function linePts(arr, yf) {
      var pts = [], k, v;
      for (k = 0; k < n; k++) {
        v = arr[k];
        if (v === null || v === undefined) continue;
        pts.push(xf(k).toFixed(1) + ',' + yf(v).toFixed(1));
      }
      return pts.join(' ');
    }
    function lastDot(arr, yf, cls) {
      if (!arr || !arr.length || arr[n - 1] === undefined) return '';
      return '<circle class="mt-dot-line ' + cls + '" cx="' + xf(n - 1).toFixed(1) + '" cy="' +
        yf(arr[n - 1]).toFixed(1) + '" r="3.2"/>';
    }

    var gp = '', sp = '', rp = '', area = '', dots = '';
    if (mode === 'both') { gp = linePts(S.gold, ya); sp = linePts(S.silver, yb); }
    else if (mode === 'gold') gp = linePts(S.gold, ya);
    else if (mode === 'silver') sp = linePts(S.silver, ya);
    else rp = linePts(S.ratio, ya);
    if (mode === 'gold') area = '<path class="mt-area" fill="url(#mtFill)" d="' + mtAreaPath(S.gold, ya, n, xf, H - B) + '"/>';
    if (mode === 'silver') area = '<path class="mt-area" fill="url(#mtFill)" d="' + mtAreaPath(S.silver, ya, n, xf, H - B) + '"/>';
    if (isRatio) area = '<path class="mt-area" fill="url(#mtFill)" d="' + mtAreaPath(S.ratio, ya, n, xf, H - B) + '"/>';
    if (mode === 'both') dots = lastDot(S.gold, ya, 'gold') + lastDot(S.silver, yb, 'silver');
    else if (mode === 'gold') dots = lastDot(S.gold, ya, 'gold');
    else if (mode === 'silver') dots = lastDot(S.silver, ya, 'silver');
    else dots = lastDot(S.ratio, ya, 'ratio');

    STATE.mtChart = { W: W, H: H, L: L, R: R, T: T, B: B, n: n, mode: mode, range: range,
                      isRatio: isRatio,
                      fyA: ya, fyB: mode === 'both' ? yb : ya };

    var aria = isRatio ? '최근 ' + rl + ' 금/은 비율 추이' : '최근 ' + rl + ' 금·은 선물 가격 추이';
    return '<svg class="mt-chart" viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H +
        '" role="img" aria-label="' + escHtml(aria) + '">' +
      '<defs><linearGradient id="mtFill" x1="0" y1="0" x2="0" y2="1">' +
        '<stop offset="0%" stop-color="var(--mt-' + modeCls + ')" stop-opacity=".26"/>' +
        '<stop offset="100%" stop-color="var(--mt-' + modeCls + ')" stop-opacity="0"/>' +
      '</linearGradient></defs>' +
      grid + area +
      (gp ? '<polyline class="mt-line gold" points="' + gp + '"/>' : '') +
      (sp ? '<polyline class="mt-line silver" points="' + sp + '"/>' : '') +
      (rp ? '<polyline class="mt-line ratio" points="' + rp + '"/>' : '') +
      xlab + dots +
      '<line class="mt-cross" x1="0" y1="' + T + '" x2="0" y2="' + (H - B) +
        '" stroke="var(--text-faint)" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      (gp ? '<circle class="mt-hdot gold" cx="0" cy="0" r="3.2" opacity="0"/>' : '') +
      (sp ? '<circle class="mt-hdot silver" cx="0" cy="0" r="3.2" opacity="0"/>' : '') +
      (rp ? '<circle class="mt-hdot ratio" cx="0" cy="0" r="3.2" opacity="0"/>' : '') +
      '<rect class="mt-hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) +
        '" height="' + (H - T - B) + '" fill="transparent"/>' +
      '</svg>';
  }

  /* 선택한 기간의 수익률·최고·저점 배지 — 숫자는 서버 ranges 값을 그대로 쓰고 화면에서 만들지 않는다. */
  function mtStatCell(kind, label, value, sub, trend) {
    return '<div class="mt-stat ' + kind + '">' +
      '<span class="mt-stat-l">' + escHtml(label) + '</span>' +
      '<b class="' + (trend || '') + '">' + value + '</b>' +
      '<small>' + escHtml(sub || '') + '</small></div>';
  }

  function mtStatsHtml(mode, range) {
    var pm = mtData() || {};
    var rl = mtRangeLabel(range);
    var cells = [];
    function shortDate(d) { return d ? d.slice(2).replace(/-/g, '.') : ''; }
    function addSet(series, name, kind, digits, unit) {
      var r = ((series || {}).ranges || {})[range];
      if (!r || r.change_pct === null || r.change_pct === undefined) return;
      cells.push(mtStatCell(kind, name + ' ' + rl + ' 수익률', pct(r.change_pct, 2),
        (r.start_date ? r.start_date.replace(/-/g, '.') + ' 기준' : r.bars + '봉'), cls(r.change_pct)));
      cells.push(mtStatCell(kind, name + ' 최고', fmt(r.high, digits) + (unit || ''), shortDate(r.high_date), ''));
      cells.push(mtStatCell(kind, name + ' 최저', fmt(r.low, digits) + (unit || ''), shortDate(r.low_date), ''));
    }
    if (mode === 'ratio') addSet(pm.ratio, '금/은 비율', 'ratio', 2, '배');
    else if (mode === 'gold') addSet((pm.gold || {}).futures, '금', 'gold', 2, '');
    else if (mode === 'silver') addSet((pm.silver || {}).futures, '은', 'silver', 3, '');
    else {
      addSet((pm.gold || {}).futures, '금', 'gold', 2, '');
      addSet((pm.silver || {}).futures, '은', 'silver', 3, '');
    }
    return cells.join('');
  }

  function drawMetalsStats() {
    var host = $('#mtStatsHost');
    if (!host) return;
    var html = mtStatsHtml(STATE.mtMode || 'both', mtRangeKey());
    host.innerHTML = html;
    host.hidden = !html;
  }

  function drawMetalsChart() {
    var host = $('#mtChartHost');
    var mode = STATE.mtMode || 'both';
    var range = mtRangeKey();
    var isRatio = mode === 'ratio';
    var titleEl = $('#mtChartTitle');
    if (titleEl) {
      titleEl.textContent = '📈 최근 ' + mtRangeLabel(range) + (isRatio ? ' 금/은 비율 추이' : ' 금·은 추이');
    }
    var legendEl = $('#mtLegend');
    if (legendEl) legendEl.outerHTML = mtLegendHtml(mode);
    if (!host) return;
    host.innerHTML = mtChartHtml(mode, range);
    drawMetalsStats();
    bindMetalsChart();
  }

  function bindMetalsChart() {
    var host = $('#mtChartHost');
    if (!host) return;
    var svg = host.querySelector('.mt-chart');
    var st = STATE.mtChart;
    if (!svg || !st) return;
    var tip = $('#mtTip');
    var cross = svg.querySelector('.mt-cross');
    var hit = svg.querySelector('.mt-hit');
    var dotG = svg.querySelector('.mt-hdot.gold');
    var dotS = svg.querySelector('.mt-hdot.silver');
    var dotR = svg.querySelector('.mt-hdot.ratio');
    if (!cross || !hit) return;
    var S = mtChartSeries(st.mode, st.range);
    var pm = mtData() || {};
    var isRatio = !!st.isRatio;

    function money(v, digits) { return (v === null || v === undefined) ? '—' : fmt(v, digits); }

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * st.W;
      var idx = Math.round((vx - st.L) / (st.W - st.L - st.R) * (st.n - 1));
      idx = Math.max(0, Math.min(st.n - 1, idx));
      var px = (st.L + (st.W - st.L - st.R) * idx / (st.n - 1)).toFixed(1);
      cross.setAttribute('x1', px); cross.setAttribute('x2', px); cross.setAttribute('opacity', '1');
      if (dotG && st.fyA && S.gold[idx] !== undefined) {
        dotG.setAttribute('cx', px); dotG.setAttribute('cy', st.fyA(S.gold[idx]).toFixed(1));
        dotG.setAttribute('opacity', '1');
      }
      if (dotS && st.fyB && S.silver[idx] !== undefined) {
        dotS.setAttribute('cx', px); dotS.setAttribute('cy', st.fyB(S.silver[idx]).toFixed(1));
        dotS.setAttribute('opacity', '1');
      }
      if (dotR && st.fyA && S.ratio[idx] !== undefined) {
        dotR.setAttribute('cx', px); dotR.setAttribute('cy', st.fyA(S.ratio[idx]).toFixed(1));
        dotR.setAttribute('opacity', '1');
      }
      if (tip) {
        var html = '<b>' + escHtml(S.dates[idx]) + '</b>';
        if (isRatio) {
          html += '<span class="ratio">금/은 <b>' + money(S.ratio[idx], 2) + '배</b></span>';
        } else {
          if (S.gold.length && S.gold[idx] !== undefined) {
            html += '<span class="gold">금 <b>' + money(S.gold[idx], 2) + '</b></span>';
          }
          if (S.silver.length && S.silver[idx] !== undefined) {
            html += '<span class="silver">은 <b>' + money(S.silver[idx], 3) + '</b></span>';
          }
          if (st.mode === 'both' && S.gold[idx] !== undefined && S.silver[idx] &&
              pm.ratio && S.gold[idx] / S.silver[idx]) {
            html += '<span class="dim">비율 ' + fmt(S.gold[idx] / S.silver[idx], 1) + '배</span>';
          }
        }
        tip.innerHTML = html;
        tip.hidden = false;
        var left = px / st.W * rect.width;
        left = Math.max(64, Math.min(rect.width - 64, left));
        tip.style.left = left + 'px';
      }
    }

    function leave() {
      cross.setAttribute('opacity', '0');
      if (dotG) dotG.setAttribute('opacity', '0');
      if (dotS) dotS.setAttribute('opacity', '0');
      if (dotR) dotR.setAttribute('opacity', '0');
      if (tip) tip.hidden = true;
    }

    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  /* 국내 상장 금·은 ETF 표 */
  function mtEtfCard(pm) {
    var etfs = pm.etfs || [];
    if (!etfs.length) {
      return '<div class="card mt-etf"><div class="block-title">📊 국내 상장 금·은 ETF</div>' +
        '<div class="note">금·은 ETF 목록을 받지 못했습니다. 다음 수집 뒤에 다시 확인해 주세요.</div></div>';
    }
    var rows = etfs.map(function (e) {
      var dev = (e.deviation_pct === null || e.deviation_pct === undefined) ? '—' : pct(e.deviation_pct, 2);
      var aum = e.aum_krw ? fmt(e.aum_krw / 100000000, 0) + '억' : '—';
      var ret = (e.return_3m === null || e.return_3m === undefined) ? '—' : pct(e.return_3m, 1);
      var t = e.type || '';
      var tcls = t === 'KRX현물' ? 'krx' : (t === '액티브' ? 'act' : (t === '레버리지' ? 'lev' : (t === '인버스' ? 'inv' : 'fut')));
      return '<tr>' +
        '<td class="name-cell"><b>' + escHtml(e.name) + '</b><small>' + escHtml(e.code) + ' · ' + escHtml(e.metal || '') + '</small></td>' +
        '<td><span class="mt-badge ' + tcls + '">' + escHtml(t) + '</span></td>' +
        '<td class="num">' + fmt(e.price, 0) + '</td>' +
        '<td class="num ' + cls(e.change_pct) + '">' + pct(e.change_pct, 2) + '</td>' +
        '<td class="num">' + dev + '</td>' +
        '<td class="num">' + ret + '</td>' +
        '<td class="num">' + aum + '</td>' +
        '</tr>';
    }).join('');
    return '<div class="card mt-etf">' +
      '<div class="block-title">📊 국내 상장 금·은 ETF <span class="hint">' + etfs.length +
        '종 · 설정액 큰 순 · 현재가·등락은 수집 시점 기준</span></div>' +
      '<div class="table-wrap"><table class="paper-table mt-etf-table">' +
        '<thead><tr><th>종목</th><th>유형</th><th>현재가</th><th>등락</th><th>NAV괴리</th><th>3개월</th><th>순자산</th></tr></thead>' +
        '<tbody>' + rows + '</tbody></table></div>' +
      '<p class="mt-note">KRX현물 = 금 실물을 보유하는 현물형(은 없음) · 선물(H) = 해외 금·은 선물을 원화로 환헤지 · ' +
        '액티브 = 운용역 재량 · 레버리지·인버스는 일간 수익률의 2배·−1배라 오래 들고 있으면 가치가 흐려질 수 있습니다.</p>' +
      '</div>';
  }

  /* 투자 수단별 세금·비용 비교 */
  function mtTaxCard() {
    var rows = MT_TAX_ROWS.map(function (r) {
      return '<tr><td class="name-cell"><b>' + escHtml(r.med) + '</b></td>' +
        '<td>' + escHtml(r.tax) + '</td>' +
        '<td>' + escHtml(r.cost) + '</td>' +
        '<td class="m-wide">' + escHtml(r.use) + '</td></tr>';
    }).join('');
    return '<div class="card mt-tax">' +
      '<div class="block-title">💡 투자 수단별 세금·비용 <span class="hint">무엇으로 담을지 고르는 비교표</span></div>' +
      '<div class="table-wrap"><table class="paper-table mt-tax-table">' +
        '<thead><tr><th>수단</th><th>세금</th><th>부가세·비용</th><th>이럴 때</th></tr></thead>' +
        '<tbody>' + rows + '</tbody></table></div>' +
      '<p class="mt-note">일반 개인·금융소득 종합과세 대상이 아닌 경우를 가정한 요약입니다. 세율·수수료·과세 방식은 ' +
        '상품과 시점에 따라 달라지므로 가입 전 상품설명서와 세무 안내를 확인하세요.</p>' +
      '</div>';
  }

  function renderMetals() {
    var box = $('#metalsBody');
    if (!box) return;
    var pm = mtData();
    if (!pm || !pm.available) {
      box.innerHTML = '<div class="card"><div class="block-title">🪙 금·은 투자</div>' +
        '<div class="note">' + escHtml((pm && pm.note) || '금·은 시세 데이터를 아직 받지 못했습니다.') +
        ' 데이터는 평일 자동 수집(08:30·16:00) 뒤에 채워집니다.</div></div>';
      return;
    }
    var o = pm.outlook || {};
    var html = '';
    html += '<div class="mt-ops">' + mtOutlookCard('gold', o.gold, pm.gold) +
      mtOutlookCard('silver', o.silver, pm.silver) + '</div>';
    html += mtMacroCard(pm);
    html += '<div class="panel-head mt-sec"><h2>🪙 실시간 시세 &amp; 금·은 추이</h2>' +
      '<p class="hint">선물은 COMEX 일봉, 현물은 15분 지연 공개 데이터 · 관찰 기간 1·3·5·10년 · 원화 환산은 수집 시점 환율 기준</p></div>';
    html += mtKpiHtml(pm);
    html += '<div class="mt-chart-row">' +
      '<div class="card mt-chart-card">' +
        '<div class="mt-chart-head">' +
          '<div class="block-title"><span id="mtChartTitle">📈 최근 ' + mtRangeLabel(mtRangeKey()) +
            ' 금·은 추이</span>' + mtLegendHtml(STATE.mtMode || 'both') + '</div>' +
          '<div class="chips mt-modes">' + MT_MODES.map(function (m) {
            return '<button type="button" class="chip ' + ((STATE.mtMode || 'both') === m.key ? 'on' : '') +
              '" data-mt-mode="' + m.key + '">' + m.label + '</button>';
          }).join('') + '</div>' +
        '</div>' +
        '<div class="chips mt-ranges">' +
          '<span class="mt-ranges-label">관찰 기간</span>' + MT_RANGES.map(function (r) {
          return '<button type="button" class="chip ' + (mtRangeKey() === r.key ? 'on' : '') +
              '" data-mt-range="' + r.key + '">' + r.label + '</button>';
        }).join('') + '</div>' +
        '<div class="mt-stats" id="mtStatsHost"></div>' +
        '<div class="mt-chart-wrap"><div id="mtChartHost" class="mt-chart-host"></div>' +
          '<div class="mt-tip" id="mtTip" hidden></div></div>' +
        '<p class="mt-note">' + (pm.unit || '') + ' · 점 위에 마우스를 올리거나 손가락으로 짚으면 그날 날짜·가격이 나옵니다.</p>' +
      '</div>' +
      mtRatioCard(pm) +
      '</div>';
    html += mtEtfCard(pm);
    html += mtTaxCard();
    var warn = (pm.warnings || []).filter(Boolean);
    html += foldNote('데이터 기준·한계', escHtml(pm.note || '') +
      (warn.length ? '<ul>' + warn.map(function (w2) { return '<li>' + escHtml(w2) + '</li>'; }).join('') + '</ul>' : '') +
      '<div class="hint" style="margin-top:6px">' + escHtml(o.disclaimer || '') + '</div>');
    box.innerHTML = html;

    $$('#metalsBody [data-mt-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.mtMode = btn.getAttribute('data-mt-mode');
        $$('#metalsBody [data-mt-mode]').forEach(function (b) {
          b.classList.toggle('on', b === btn);
        });
        drawMetalsChart();
      });
    });
    $$('#metalsBody [data-mt-range]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.mtRange = btn.getAttribute('data-mt-range');
        $$('#metalsBody [data-mt-range]').forEach(function (b) {
          b.classList.toggle('on', b === btn);
        });
        drawMetalsChart();
      });
    });
    drawMetalsChart();
  }


  /* ======================================================================================
     💱 환율 투자 · 🏦 채권 투자 (금·환율·채권 메뉴의 하위 탭 2개)
       수치는 scripts/fetch_data.py 의 fx_invest / bond_invest 블록을 그대로 쓰고 화면에서 만들지 않는다.
       카드·표·형광펜·차트는 🪙 금·은 투자(.mt-*)와 같은 부품을 그대로 써서 톤을 맞춘다.
     ====================================================================================== */
  var FX_MODES = [
    { key: 'usd', label: '원/달러' },
    { key: 'jpy', label: '100엔/원' },
    { key: 'eur', label: '원/유로' },
    { key: 'cny', label: '원/위안' },
    { key: 'dxy', label: '달러지수' },
    { key: 'both', label: '달러+엔' }
  ];
  var BD_MODES = [
    { key: 'rate', label: '미 금리 3종' },
    { key: 'etf', label: 'TLT·IEF·SHY' },
    { key: 'both', label: '미 10Y+TLT' }
  ];

  /* 환테크 수단별 세금·비용 — 상품 설명서가 아니라 '무엇이 다른지' 비교용 요약이다.
     세율·수수료는 상품·시점·금융소득 종합과세 여부에 따라 달라진다(표 아래에 함께 적는다). */
  var FX_TAX_ROWS = [
    { med: '은행 외화예금 (달러·엔)', tax: '이자소득세 15.4% · 환차익은 비과세',
      cost: '환전 스프레드(현찰 기준 최대 1.75% 수준, 우대율에 따라 축소)',
      use: '만기 없이 굴리는 목돈. 환차익에 세금이 없어 장기 보유에 유리' },
    { med: '증권사 환전 + 외화 RP·MMF', tax: 'RP·MMF 이자 15.4% · 환차익 비과세',
      cost: '환전 스프레드 0.1~0.5% + 운용 수수료',
      use: '주식 계좌 안에서 달러를 잠시 대기시킬 때' },
    { med: '환율 선물 ETF (미국달러선물·엔선물)',
      tax: '매매차익 배당소득세 15.4% (연금저축·IRP는 과세이연)',
      cost: '총보수 0.1~0.45% + 선물 롤오버 비용',
      use: '소액·분할 매매. 레버리지·인버스는 일간 배수라 오래 들면 흐려짐' },
    { med: '달러 단기채 ETF (SOFR·미국달러단기채)',
      tax: '매매차익 배당소득세 15.4% · 이자분에 미국 원천징수',
      cost: '총보수 0.05~0.25% · 환헤지 없는(UH) 상품이 대부분',
      use: '달러 이자와 환차를 함께. 주식 대기자금을 달러로 둘 때' },
    { med: '엔화 노출 상품 (엔선물·엔화 초단기국채)',
      tax: '매매차익 배당소득세 15.4%',
      cost: '총보수 0.15~0.5% · 엔 금리가 낮아 기대 이자는 작음',
      use: '여행·결제용 엔 자금을 굴리거나 엔 강세에 베팅할 때' }
  ];

  /* 채권 투자 수단별 세금·비용 */
  var BD_TAX_ROWS = [
    { med: '장내 채권 직접매수 (개인)', tax: '이자소득세 15.4% · 개인 매매차익은 비과세',
      cost: '증권사 수수료 + 호가 스프레드 · 최소 거래 단위가 큼',
      use: '만기까지 들고 이자를 받는 방식. 중간 매도는 유동성이 얇음' },
    { med: '장외 채권 (발행시장·은행 판매)', tax: '이자소득세 15.4%',
      cost: '판매사 수수료(가입·중도해지) · 상품마다 조건이 다름',
      use: '은행·증권사에서 권하는 채권형 상품. 중도해지 손실 확인 필수' },
    { med: '국내 채권 ETF (국고채·미국채)', tax: '매매차익 배당소득세 15.4% (연금저축·IRP는 과세이연)',
      cost: '총보수 0.05~0.3% · 환헤지(H) 상품은 헤지 비용이 보수에 반영',
      use: '소액·분할 매매. 듀레이션(만기)을 골라 금리 방향에 대응' },
    { med: '파킹형 ETF (CD·KOFR·머니마켓)', tax: '매매차익 배당소득세 15.4%',
      cost: '총보수 0.02~0.1% · 사실상 원금 변동이 거의 없음',
      use: '대기자금 보관. 하루만 맡겨도 이자가 붙는 구조' },
    { med: 'RP·MMF·정기예금', tax: '이자소득세 15.4% (비과세 종합저축은 감면)',
      cost: 'RP·MMF 운용 수수료 / 예금은 중도해지 시 약정금리 미만',
      use: '확정 이자를 원할 때. 예금은 만기 전 인출에 불리' }
  ];

  function fxData() { return (STATE.data && STATE.data.fx_invest) || null; }
  function bdData() { return (STATE.data && STATE.data.bond_invest) || null; }

  function fxPair(key) {
    var list = (fxData() || {}).pairs || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i];
    return null;
  }

  function bdItem(key) {
    var list = (bdData() || {}).benchmarks || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i];
    return null;
  }

  /* 투자의견 카드 — 신호 배지 + 점수 게이지 + 핵심 근거 3줄 + 전략 줄 + 채점 근거 접기 */
  function twOutlookCard(o, opt) {
    if (!o) return '';
    var cfg = opt || {};
    var sigCls = mtSigClass(o.tone);
    var score = Math.max(0, Math.min(100, Number(o.score) || 0));
    var checks = (o.checks || []).slice().sort(function (a, b) {
      return Math.abs(b.delta || 0) - Math.abs(a.delta || 0);
    });
    var lead = checks.filter(function (c) { return (c.delta || 0) !== 0; });
    var reasons = (lead.length >= 3 ? lead : checks).slice(0, 3).map(function (c) {
      var hc = c.verdict === '긍정' ? 'bull' : (c.verdict === '부정' ? 'bear' : 'key');
      return '<li><span class="mt-rv hl-' + hc + '">' + escHtml(c.verdict || '중립') + '</span>' +
        escHtml(c.reason || '') + '</li>';
    }).join('');
    var plan = (cfg.plan || []).map(function (r) {
      return '<div class="mt-plan-row"><b>' + escHtml(r.k) + '</b><span>' + escHtml(r.v || '—') + '</span></div>';
    }).join('');
    return '<div class="card mt-op ' + (cfg.cls || '') + '">' +
      '<div class="mt-op-head">' +
        '<span class="mt-op-title"><i class="mt-dot ' + (cfg.dot || '') + '"></i>' + escHtml(cfg.title || '') + '</span>' +
        '<span class="mt-sig ' + sigCls + '">' + escHtml(o.signal || '—') + '</span>' +
      '</div>' +
      '<div class="mt-op-score">' +
        '<b class="' + sigCls + '">' + fmt(score, 0) + '</b><small>/100</small>' +
        '<div class="mt-score-bar"><i class="' + sigCls + '" style="width:' + score.toFixed(0) + '%"></i></div>' +
        (cfg.price || '') +
      '</div>' +
      '<ul class="mt-reasons">' + reasons + '</ul>' +
      '<div class="mt-plan">' + plan + '</div>' +
      (o.risk ? '<p class="mt-risk">⚠ ' + escHtml(o.risk) + '</p>' : '') +
      (checks.length ? '<details class="note-fold mt-checks"><summary>ⓘ 채점 근거 ' + checks.length + '개</summary>' +
        '<div class="note-body"><ul>' + checks.map(function (c) {
          return '<li><b>' + escHtml(c.name || '') + '</b> ' + escHtml(c.value || '') + ' · ' +
            (c.delta > 0 ? '+' : '') + fmt(c.delta, 1) + '점</li>';
        }).join('') + '</ul></div></details>' : '') +
      '</div>';
  }

  /* 매크로·금리 신호 3칸 — 금·은 블록과 같은 카드 형태를 제목만 바꿔 쓴다 */
  function twMacroCard(block, title, hint) {
    var items = ((block || {}).outlook || {}).macro || [];
    if (!items.length) return '';
    return '<div class="card mt-macro">' +
      '<div class="block-title">' + escHtml(title) + ' <span class="hint">' + escHtml(hint) + '</span></div>' +
      '<div class="mt-macro-grid">' + items.map(function (x) {
        return '<div class="mt-macro-item ' + (x.tone || 'flat') + '">' +
          '<span class="mt-macro-name">' + escHtml(x.name || '') + '</span>' +
          '<b>' + escHtml(x.value || '—') + '</b>' +
          '<span class="mt-macro-sub">' + escHtml(x.sub || '') + '</span>' +
          '<p>' + escHtml(x.note || '') + '</p></div>';
      }).join('') + '</div></div>';
  }

  /* 통화 시세 — 현재가 + 단위 + 전일 대비 */
  function twPriceSpan(p) {
    if (!p || p.value === null || p.value === undefined) return '';
    return '<span class="mt-op-price">' + fmt(p.value, p.digits) + '<small> ' + escHtml(p.unit || '') + '</small>' +
      ' <em class="' + cls(p.change_pct) + '">' + pct(p.change_pct, 2) + '</em></span>';
  }

  /* ---------- 공용 추이 차트(선 여러 개 · 왼/오른쪽 축 · 크로스헤어 툴팁) ----------
     lines: [{ cls, label, values, digits, unit, axis:'left'|'right' }]
     호스트마다 계산 결과를 STATE.twGeo 에 남겨 두고 툴팁이 그 값을 읽어 이동한다. */
  function twRangeOf(lines) {
    var vals = [];
    lines.forEach(function (l) {
      (l.values || []).forEach(function (v) { if (v !== null && v !== undefined && isFinite(v)) vals.push(v); });
    });
    if (!vals.length) return [0, 1];
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    var pad = (mx - mn) * 0.1 || Math.abs(mx) * 0.02 || 1;
    return [mn - pad, mx + pad];
  }

  function twChartHtml(o) {
    var host = $('#' + o.host);
    var dates = (o.dates || []).slice();
    var lines = (o.lines || []).filter(function (l) { return (l.values || []).length === dates.length; });
    if (dates.length < 2 || !lines.length) {
      return '<div class="note">최근 3개월 시계열이 모이면 차트가 그려집니다.</div>';
    }
    var W = Math.max(320, (host && host.clientWidth) || 720);
    var narrow = W <= 640;
    var H = narrow ? 220 : 280, L = 54, T = 14, B = 26;
    var hasRight = lines.some(function (l) { return l.axis === 'right'; });
    var R = hasRight ? 54 : 16;
    var n = dates.length;
    var leftLines = lines.filter(function (l) { return l.axis !== 'right'; });
    var rightLines = lines.filter(function (l) { return l.axis === 'right'; });
    var ra = twRangeOf(leftLines.length ? leftLines : lines);
    var rb = twRangeOf(rightLines.length ? rightLines : leftLines);
    var xf = function (i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); };
    function rangeOf(axis) { return axis === 'right' ? rb : ra; }
    var yOf = function (v, axis) {
      var r = rangeOf(axis);
      return T + (H - T - B) * (1 - (v - r[0]) / (r[1] - r[0]));
    };
    var dL = (leftLines[0] && leftLines[0].digits) || 2;
    var dR = (rightLines[0] && rightLines[0].digits) || 2;

    var grid = '', i, gy, vL, vR;
    for (i = 0; i <= 3; i++) {
      gy = T + (H - T - B) * i / 3;
      vL = ra[1] - (ra[1] - ra[0]) * i / 3;
      vR = rb[1] - (rb[1] - rb[0]) * i / 3;
      grid += '<line x1="' + L + '" y1="' + gy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + gy.toFixed(1) +
        '" stroke="var(--line-soft)" stroke-width="1" stroke-dasharray="3 4"/>';
      grid += '<text class="tw-axis" x="' + (L - 7) + '" y="' + (gy + 3.4).toFixed(1) +
        '" text-anchor="end">' + fmt(vL, dL) + '</text>';
      if (hasRight) {
        grid += '<text class="tw-axis alt" x="' + (W - R + 7) + '" y="' + (gy + 3.4).toFixed(1) +
          '" text-anchor="start">' + fmt(vR, dR) + '</text>';
      }
    }

    var tn = narrow ? 3 : 5, ticks = [];
    for (i = 0; i < tn; i++) ticks.push(Math.round((n - 1) * i / (tn - 1)));
    var xlab = ticks.map(function (idx) {
      var tx = xf(idx).toFixed(1);
      return '<line x1="' + tx + '" y1="' + (H - B) + '" x2="' + tx + '" y2="' + (H - B + 4) +
          '" stroke="var(--text-faint)" stroke-width="1" stroke-opacity=".5"/>' +
        '<text class="tw-axis" x="' + tx + '" y="' + (H - B + 17) + '" text-anchor="middle">' +
        escHtml(String(dates[idx]).slice(5).replace('-', '.')) + '</text>';
    }).join('');

    var paths = '', dots = '';
    lines.forEach(function (l, li) {
      var pts = [], k, v;
      for (k = 0; k < n; k++) {
        v = l.values[k];
        if (v === null || v === undefined || !isFinite(v)) continue;
        pts.push(xf(k).toFixed(1) + ',' + yOf(v, l.axis).toFixed(1));
        if (k === n - 1) {
          dots += '<circle class="tw-dot ' + l.cls + '" cx="' + xf(k).toFixed(1) + '" cy="' +
            yOf(v, l.axis).toFixed(1) + '" r="3.2"/>';
        }
      }
      if (pts.length > 1) paths += '<polyline class="tw-line tw-' + l.cls + '" points="' + pts.join(' ') + '"/>';
    });

    var ax = (lines[0] && lines[0].axis) || 'left';
    var area = '';
    if (lines.length === 1) {
      var arr = lines[0].values, d = '', started = false, firstX = 0, lastX = 0, k2, v2;
      for (k2 = 0; k2 < n; k2++) {
        v2 = arr[k2];
        if (v2 === null || v2 === undefined || !isFinite(v2)) continue;
        if (!started) { d += 'M' + xf(k2).toFixed(1) + ',' + yOf(v2, ax).toFixed(1); firstX = xf(k2); started = true; }
        else d += 'L' + xf(k2).toFixed(1) + ',' + yOf(v2, ax).toFixed(1);
        lastX = xf(k2);
      }
      if (started) {
        area = '<path class="tw-area" fill="url(#twFill-' + o.host + ')" d="' + d +
          'L' + lastX.toFixed(1) + ',' + (H - B) + 'L' + firstX.toFixed(1) + ',' + (H - B) + 'Z"/>';
      }
    }

    var geo = {
      W: W, H: H, L: L, R: R, T: T, B: B, n: n, ra: ra, rb: rb,
      dates: dates,
      lines: lines.map(function (l) {
        return { cls: l.cls, label: l.label || '', digits: l.digits, unit: l.unit || '',
                 axis: l.axis || 'left', values: l.values };
      })
    };
    STATE.twGeo = STATE.twGeo || {};
    STATE.twGeo[o.host] = geo;

    var legend = '';
    if (lines.length > 1) {
      legend = '<span class="mt-legend">' + lines.map(function (l) {
        return '<i class="tw-' + l.cls + '"></i>' + escHtml(l.label);
      }).join('') + '</span>';
    }

    var grad = lines.length === 1 ? (lines[0].cls || 'c1') : 'c1';
    return '<svg class="tw-chart" viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H +
        '" role="img" aria-label="' + escHtml(o.aria || '최근 3개월 추이') + '">' +
      '<defs><linearGradient id="twFill-' + o.host + '" x1="0" y1="0" x2="0" y2="1">' +
        '<stop offset="0%" stop-color="var(--tw-' + grad + ')" stop-opacity=".26"/>' +
        '<stop offset="100%" stop-color="var(--tw-' + grad + ')" stop-opacity="0"/>' +
      '</linearGradient></defs>' +
      grid + area + paths + xlab + dots +
      '<line class="tw-cross" x1="0" y1="' + T + '" x2="0" y2="' + (H - B) +
        '" stroke="var(--text-faint)" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>' +
      lines.map(function (l) {
        return '<circle class="tw-hdot ' + l.cls + '" cx="0" cy="0" r="3.4" opacity="0"/>';
      }).join('') +
      '<rect class="tw-hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) +
        '" height="' + (H - T - B) + '" fill="transparent"/>' +
      '</svg>' + (legend ? '<p class="tw-legend-row">' + legend + '</p>' : '');
  }

  function twBind(hostId, tipId) {
    var host = $('#' + hostId);
    if (!host) return;
    var svg = host.querySelector('.tw-chart');
    var geo = (STATE.twGeo || {})[hostId];
    var tip = $('#' + tipId);
    if (!svg || !geo) return;
    var cross = svg.querySelector('.tw-cross');
    var dots = svg.querySelectorAll('.tw-hdot');
    if (!cross) return;

    function move(ev) {
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX);
      var vx = (cx - rect.left) / rect.width * geo.W;
      var idx = Math.round((vx - geo.L) / (geo.W - geo.L - geo.R) * (geo.n - 1));
      idx = Math.max(0, Math.min(geo.n - 1, idx));
      var px = (geo.L + (geo.W - geo.L - geo.R) * idx / (geo.n - 1)).toFixed(1);
      cross.setAttribute('x1', px); cross.setAttribute('x2', px); cross.setAttribute('opacity', '1');
      var html = '<b>' + escHtml(String(geo.dates[idx]).slice(5).replace('-', '.')) + '</b>';
      geo.lines.forEach(function (l, i) {
        var v = l.values[idx];
        var dot = dots[i];
        if (v === null || v === undefined || !isFinite(v)) { if (dot) dot.setAttribute('opacity', '0'); return; }
        if (dot) {
          var r = l.axis === 'right' ? geo.rb : geo.ra;
          dot.setAttribute('cx', px);
          dot.setAttribute('cy', (geo.T + (geo.H - geo.T - geo.B) *
            (1 - (v - r[0]) / (r[1] - r[0]))).toFixed(1));
          dot.setAttribute('opacity', '1');
        }
        html += '<span class="tw-' + l.cls + '">' + escHtml(l.label) + ' <b>' +
          fmt(v, l.digits) + escHtml(l.unit || '') + '</b></span>';
      });
      if (tip) {
        tip.innerHTML = html;
        tip.hidden = false;
        var left = px / geo.W * rect.width;
        left = Math.max(70, Math.min(rect.width - 70, left));
        tip.style.left = left + 'px';
      }
    }

    function leave() {
      cross.setAttribute('opacity', '0');
      for (var i = 0; i < dots.length; i++) dots[i].setAttribute('opacity', '0');
      if (tip) tip.hidden = true;
    }
    svg.addEventListener('mousemove', move);
    svg.addEventListener('touchstart', move, { passive: true });
    svg.addEventListener('touchmove', move, { passive: true });
    svg.addEventListener('mouseleave', leave);
    svg.addEventListener('touchend', leave);
  }

  /* ---------- 환율 차트 모델 ---------- */
  function fxChartModel(mode) {
    var usd = fxPair('USDKRW') || {}, jpy = fxPair('JPYKRW100') || {};
    var eur = fxPair('EURKRW') || {}, cny = fxPair('CNYKRW') || {}, dxy = fxPair('DXY') || {};
    var pick = mode === 'jpy' ? jpy : (mode === 'eur' ? eur : (mode === 'cny' ? cny : (mode === 'dxy' ? dxy : usd)));
    if (mode === 'both') {
      var jmap = {}, dates = [], i;
      for (i = 0; i < (jpy.dates || []).length; i++) jmap[jpy.dates[i]] = jpy.closes[i];
      (usd.dates || []).forEach(function (d) { if (jmap[d] !== undefined) dates.push(d); });
      var umap = {};
      for (i = 0; i < (usd.dates || []).length; i++) umap[usd.dates[i]] = usd.closes[i];
      return {
        dates: dates,
        lines: [
          { cls: 'c1', label: '원/달러', digits: 2, unit: '원', axis: 'left',
            values: dates.map(function (d) { return umap[d]; }) },
          { cls: 'c2', label: '100엔/원', digits: 2, unit: '원', axis: 'right',
            values: dates.map(function (d) { return jmap[d]; }) }
        ]
      };
    }
    return {
      dates: (pick.dates || []).slice(),
      lines: [{ cls: 'c1', label: pick.name || '환율', digits: pick.digits || 2,
                unit: pick.unit || '원', axis: 'left', values: (pick.closes || []).slice() }]
    };
  }

  function drawFxChart() {
    var host = $('#fxChartHost');
    if (!host) return;
    var m = fxChartModel(STATE.fxMode || 'usd');
    host.innerHTML = twChartHtml({ host: 'fxChartHost', dates: m.dates, lines: m.lines,
      aria: '최근 3개월 환율 추이' });
    twBind('fxChartHost', 'fxTip');
  }

  /* ---------- 채권 차트 모델 ---------- */
  function bdChartModel(mode) {
    var u10 = bdItem('US10Y') || {}, u30 = bdItem('US30Y') || {}, u5 = bdItem('US5Y') || {};
    var tlt = bdItem('TLT') || {}, ief = bdItem('IEF') || {}, shy = bdItem('SHY') || {};
    if (mode === 'etf') {
      var dates = (tlt.dates || []).slice();
      return {
        dates: dates,
        lines: [
          { cls: 'c3', label: 'TLT(20년+)', digits: 2, unit: '', axis: 'left', values: (tlt.closes || []).slice() },
          { cls: 'c1', label: 'IEF(7-10년)', digits: 2, unit: '', axis: 'left', values: (ief.closes || []).slice() },
          { cls: 'c2', label: 'SHY(1-3년)', digits: 2, unit: '', axis: 'left', values: (shy.closes || []).slice() }
        ]
      };
    }
    if (mode === 'both') {
      var d2 = [], tmap = {}, i;
      for (i = 0; i < (tlt.dates || []).length; i++) tmap[tlt.dates[i]] = tlt.closes[i];
      (u10.dates || []).forEach(function (d) { if (tmap[d] !== undefined) d2.push(d); });
      var umap = {};
      for (i = 0; i < (u10.dates || []).length; i++) umap[u10.dates[i]] = u10.closes[i];
      return {
        dates: d2,
        lines: [
          { cls: 'c1', label: '미 10년물', digits: 3, unit: '%', axis: 'left',
            values: d2.map(function (d) { return umap[d]; }) },
          { cls: 'c3', label: 'TLT 가격', digits: 2, unit: '', axis: 'right',
            values: d2.map(function (d) { return tmap[d]; }) }
        ]
      };
    }
    var dates2 = (u10.dates || []).slice();
    return {
      dates: dates2,
      lines: [
        { cls: 'c1', label: '미 10년', digits: 3, unit: '%', axis: 'left', values: (u10.closes || []).slice() },
        { cls: 'c3', label: '미 30년', digits: 3, unit: '%', axis: 'left', values: (u30.closes || []).slice() },
        { cls: 'c2', label: '미 5년', digits: 3, unit: '%', axis: 'left', values: (u5.closes || []).slice() }
      ]
    };
  }

  function drawBdChart() {
    var host = $('#bdChartHost');
    if (!host) return;
    var m = bdChartModel(STATE.bdMode || 'rate');
    host.innerHTML = twChartHtml({ host: 'bdChartHost', dates: m.dates, lines: m.lines,
      aria: '최근 3개월 금리·채권 가격 추이' });
    twBind('bdChartHost', 'bdTip');
  }

  /* ---------- ETF 표(환율·채권 공용) ---------- */
  function twBadgeCls(type) {
    var t = String(type || '');
    if (t.indexOf('인버스') >= 0) return 'inv';
    if (t.indexOf('레버리지') >= 0) return 'lev';
    if (t.indexOf('파킹') >= 0 || t.indexOf('단기채') >= 0) return 'cash';
    if (t.indexOf('국고채') >= 0) return 'krx';
    if (t.indexOf('미국') >= 0 || t.indexOf('선물') >= 0) return 'fut';
    return 'act';
  }

  function twEtfCard(block, title, hint, foot) {
    var etfs = (block || {}).etfs || [];
    if (!etfs.length) {
      return '<div class="card mt-etf"><div class="block-title">' + escHtml(title) + '</div>' +
        '<div class="note">ETF 목록을 받지 못했습니다. 다음 수집 뒤에 다시 확인해 주세요.</div></div>';
    }
    var rows = etfs.map(function (e) {
      var dev = (e.deviation_pct === null || e.deviation_pct === undefined) ? '—' : pct(e.deviation_pct, 2);
      var aum = e.aum_krw ? fmt(e.aum_krw / 100000000, 0) + '억' : '—';
      var ret = (e.return_3m === null || e.return_3m === undefined) ? '—' : pct(e.return_3m, 1);
      return '<tr>' +
        '<td class="name-cell"><b>' + escHtml(e.name) + '</b><small>' + escHtml(e.code) +
          (e.asset ? ' · ' + escHtml(e.asset) : '') + '</small></td>' +
        '<td><span class="mt-badge ' + twBadgeCls(e.type) + '">' + escHtml(e.type || '') + '</span></td>' +
        '<td class="num">' + fmt(e.price, 0) + '</td>' +
        '<td class="num ' + cls(e.change_pct) + '">' + pct(e.change_pct, 2) + '</td>' +
        '<td class="num">' + dev + '</td>' +
        '<td class="num">' + ret + '</td>' +
        '<td class="num">' + aum + '</td>' +
        '</tr>';
    }).join('');
    return '<div class="card mt-etf">' +
      '<div class="block-title">' + escHtml(title) + ' <span class="hint">' + etfs.length + '종 · ' +
        escHtml(hint) + '</span></div>' +
      '<div class="table-wrap"><table class="paper-table mt-etf-table">' +
        '<thead><tr><th>종목</th><th>유형</th><th>현재가</th><th>등락</th><th>NAV괴리</th><th>3개월</th><th>순자산</th></tr></thead>' +
        '<tbody>' + rows + '</tbody></table></div>' +
      '<p class="mt-note">' + escHtml(foot) + '</p></div>';
  }

  /* ---------- 세금·비용 비교표 ---------- */
  function twTaxCard(rows, title, hint, foot) {
    var body = rows.map(function (r) {
      return '<tr><td class="name-cell"><b>' + escHtml(r.med) + '</b></td>' +
        '<td>' + escHtml(r.tax) + '</td>' +
        '<td>' + escHtml(r.cost) + '</td>' +
        '<td class="m-wide">' + escHtml(r.use) + '</td></tr>';
    }).join('');
    return '<div class="card mt-tax">' +
      '<div class="block-title">' + escHtml(title) + ' <span class="hint">' + escHtml(hint) + '</span></div>' +
      '<div class="table-wrap"><table class="paper-table mt-tax-table">' +
        '<thead><tr><th>수단</th><th>세금</th><th>부가세·비용</th><th>이럴 때</th></tr></thead>' +
        '<tbody>' + body + '</tbody></table></div>' +
      '<p class="mt-note">' + escHtml(foot) + '</p></div>';
  }

  /* ---------- 💱 환율 투자 ---------- */
  function renderFxInvest() {
    var box = $('#fxBody');
    if (!box) return;
    var fx = fxData();
    if (!fx || !fx.available) {
      box.innerHTML = '<div class="card"><div class="block-title">💱 환율 투자</div>' +
        '<div class="note">' + escHtml((fx && fx.note) || '환율 시세 데이터를 아직 받지 못했습니다.') +
        ' 데이터는 평일 자동 수집(08:30·16:00) 뒤에 채워집니다.</div></div>';
      return;
    }
    var o = fx.outlook || {};
    var usd = fxPair('USDKRW') || {}, jpy = fxPair('JPYKRW100') || {};
    var eur = fxPair('EURKRW') || {}, cny = fxPair('CNYKRW') || {}, dxy = fxPair('DXY') || {};
    var html = '';

    html += '<div class="mt-ops">' +
      twOutlookCard(o.usd, {
        title: '달러 투자의견', cls: 'usd', dot: 'k1', price: twPriceSpan(usd),
        plan: [{ k: '단기', v: o.usd && o.usd.short }, { k: '중기', v: o.usd && o.usd.mid },
               { k: '비중', v: o.usd && o.usd.weight }]
      }) +
      twOutlookCard(o.jpy, {
        title: '엔화 투자의견', cls: 'jpy', dot: 'k2', price: twPriceSpan(jpy),
        plan: [{ k: '단기', v: o.jpy && o.jpy.short }, { k: '중기', v: o.jpy && o.jpy.mid },
               { k: '비중', v: o.jpy && o.jpy.weight }]
      }) + '</div>';

    html += twMacroCard(fx, '🧭 매크로 신호', '환율을 움직이는 달러지수·금리차·레인지');

    html += '<div class="panel-head mt-sec"><h2>💱 주요 통화 시세 &amp; 3개월 추이</h2>' +
      '<p class="hint">원화 1단위 표기 · 100엔/원은 100엔을 원으로 환산한 값 · 달러지수는 지수 포인트</p></div>';
    html += '<div class="mt-kpis">' +
      mtKpi('원/달러 (USD/KRW)', fmt(usd.value, 2), ' 원',
        '<em class="' + cls(usd.change_pct) + '">' + pct(usd.change_pct, 2) + '</em> · 20일 ' + pct(usd.change_20d, 2), 'k1') +
      mtKpi('100엔/원', fmt(jpy.value, 2), ' 원',
        '<em class="' + cls(jpy.change_pct) + '">' + pct(jpy.change_pct, 2) + '</em> · 20일 ' + pct(jpy.change_20d, 2), 'k2') +
      mtKpi('원/유로 (EUR/KRW)', fmt(eur.value, 2), ' 원',
        '<em class="' + cls(eur.change_pct) + '">' + pct(eur.change_pct, 2) + '</em> · 20일 ' + pct(eur.change_20d, 2), 'k1') +
      mtKpi('원/위안 (CNY/KRW)', fmt(cny.value, 2), ' 원',
        '<em class="' + cls(cny.change_pct) + '">' + pct(cny.change_pct, 2) + '</em> · 20일 ' + pct(cny.change_20d, 2), 'k2') +
      mtKpi('달러 인덱스 (DXY)', fmt(dxy.value, 3), ' pt',
        '<em class="' + cls(dxy.change_pct) + '">' + pct(dxy.change_pct, 2) + '</em> · 20일 ' + pct(dxy.change_20d, 2), 'k3') +
      '</div>';

    html += '<div class="card mt-chart-card fx-chart-card">' +
      '<div class="mt-chart-head">' +
        '<div class="block-title">📈 최근 3개월 환율 추이</div>' +
        '<div class="chips mt-modes">' + FX_MODES.map(function (m) {
          return '<button type="button" class="chip ' + ((STATE.fxMode || 'usd') === m.key ? 'on' : '') +
            '" data-fx-mode="' + m.key + '">' + m.label + '</button>';
        }).join('') + '</div>' +
      '</div>' +
      '<div class="mt-chart-wrap"><div id="fxChartHost" class="mt-chart-host"></div>' +
        '<div class="mt-tip tw-tip" id="fxTip" hidden></div></div>' +
      '<p class="mt-note">' + escHtml(fx.note || '') + '</p>' +
      '</div>';

    html += twEtfCard(fx, '📊 국내 상장 환율 ETF',
      '설정액 큰 순 · 현재가·등락은 수집 시점 기준',
      '달러선물 = 원/달러 선물을 추종 · 달러인버스·레버리지는 일간 수익률의 −1배·2배라 오래 들고 있으면 가치가 흐려집니다 · ' +
      '달러단기채 = 미국 단기금리(SOFR)에 달러로 예치하는 구조 · 국내에는 유로 환율 자체를 추종하는 ETF가 없어 ' +
      '유로 노출 주식형(유로자산)으로 대신 표시합니다.');

    html += twTaxCard(FX_TAX_ROWS, '💡 환테크 수단별 세금·비용', '무엇으로 달러·엔을 담을지 고르는 비교표',
      '일반 개인·금융소득 종합과세 대상이 아닌 경우를 가정한 요약입니다. 세율·수수료·과세 방식은 ' +
      '상품과 시점에 따라 달라지므로 가입 전 상품설명서와 세무 안내를 확인하세요.');

    var warn = (fx.warnings || []).filter(Boolean);
    html += foldNote('데이터 기준·한계', escHtml(fx.note || '') +
      (warn.length ? '<ul>' + warn.map(function (w2) { return '<li>' + escHtml(w2) + '</li>'; }).join('') + '</ul>' : '') +
      '<div class="hint" style="margin-top:6px">' + escHtml(o.disclaimer || '') + '</div>');
    box.innerHTML = html;

    $$('#fxBody [data-fx-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.fxMode = btn.getAttribute('data-fx-mode');
        $$('#fxBody [data-fx-mode]').forEach(function (b) { b.classList.toggle('on', b === btn); });
        drawFxChart();
      });
    });
    drawFxChart();
  }

  /* ---------- 🏦 채권 투자 ---------- */
  function renderBondInvest() {
    var box = $('#bondinvestBody');
    if (!box) return;
    var bd = bdData();
    if (!bd || !bd.available) {
      box.innerHTML = '<div class="card"><div class="block-title">🏦 채권 투자</div>' +
        '<div class="note">' + escHtml((bd && bd.note) || '채권·금리 데이터를 아직 받지 못했습니다.') +
        ' 데이터는 평일 자동 수집(08:30·16:00) 뒤에 채워집니다.</div></div>';
      return;
    }
    var o = bd.outlook || {};
    var u10 = bdItem('US10Y') || {}, u30 = bdItem('US30Y') || {}, u5 = bdItem('US5Y') || {};
    var kr3 = bdItem('KR3Y') || {}, kr10 = bdItem('KR10Y') || {}, kr5 = bdItem('KR5Y') || {};
    var tlt = bdItem('TLT') || {}, ief = bdItem('IEF') || {}, shy = bdItem('SHY') || {};
    var html = '';

    html += '<div class="mt-ops three">' +
      twOutlookCard(o.us_long, {
        title: '미국 장기채 (TLT·30년)', cls: 'usb', dot: 'k1', price: twPriceSpan(tlt),
        plan: [{ k: '단기', v: o.us_long && o.us_long.short }, { k: '중기', v: o.us_long && o.us_long.mid },
               { k: '비중', v: o.us_long && o.us_long.weight }, { k: '헤지', v: o.us_long && o.us_long.hedge },
               { k: '듀레이션', v: o.us_long && o.us_long.duration }]
      }) +
      twOutlookCard(o.kr_bond, {
        title: '국내 국고채 (10·30년)', cls: 'krb', dot: 'k3', price: '',
        plan: [{ k: '단기', v: o.kr_bond && o.kr_bond.short }, { k: '중기', v: o.kr_bond && o.kr_bond.mid },
               { k: '비중', v: o.kr_bond && o.kr_bond.weight }, { k: '헤지', v: o.kr_bond && o.kr_bond.hedge },
               { k: '듀레이션', v: o.kr_bond && o.kr_bond.duration }]
      }) +
      twOutlookCard(o.parking, {
        title: '단기·파킹형 (CD·KOFR)', cls: 'park', dot: 'k2', price: '',
        plan: [{ k: '단기', v: o.parking && o.parking.short }, { k: '중기', v: o.parking && o.parking.mid },
               { k: '비중', v: o.parking && o.parking.weight }, { k: '헤지', v: o.parking && o.parking.hedge },
               { k: '듀레이션', v: o.parking && o.parking.duration }]
      }) + '</div>';

    html += twMacroCard(bd, '📐 금리·스프레드 신호', '채권 가격을 움직이는 금리·커브·한미차');

    html += '<div class="panel-head mt-sec"><h2>🏦 주요 금리·채권 벤치마크 &amp; 3개월 추이</h2>' +
      '<p class="hint">금리는 %, 채권 ETF는 가격(USD) · 금리가 내려가면 채권 가격은 올라갑니다</p></div>';
    html += '<div class="mt-kpis">' +
      mtKpi('미 국채 10년', fmt(u10.value, 3), '%',
        '<em class="' + cls(u10.change_20d_bp) + '">20일 ' + signed(u10.change_20d_bp, 0) + 'bp</em> · 일간 ' +
        signed(u10.bp, 1) + 'bp', 'k1') +
      mtKpi('미 국채 30년', fmt(u30.value, 3), '%',
        '<em class="' + cls(u30.change_20d_bp) + '">20일 ' + signed(u30.change_20d_bp, 0) + 'bp</em> · 일간 ' +
        signed(u30.bp, 1) + 'bp', 'k1') +
      mtKpi('한국 국고채 10년', fmt(kr10.value, 3), '%',
        '<em class="' + cls(kr10.bp) + '">일간 ' + signed(kr10.bp, 1) + 'bp</em>' +
        (kr3.value !== null && kr3.value !== undefined ? ' · 3년 ' + fmt(kr3.value, 3) + '%' : ''), 'k3') +
      mtKpi('한국 국고채 3년', fmt(kr3.value, 3), '%',
        '5년 ' + fmt(kr5.value, 3) + '% · 커브(10−3) ' +
        signed((kr10.value !== null && kr3.value !== null) ? (kr10.value - kr3.value) : null, 2) + '%p', 'k3') +
      mtKpi('TLT (미 20년+ 장기채)', fmt(tlt.value, 2), ' USD',
        '<em class="' + cls(tlt.change_20d) + '">20일 ' + pct(tlt.change_20d, 2) + '</em> · 듀레이션 16~17년', 'k2') +
      mtKpi('IEF (미 7-10년 중기채)', fmt(ief.value, 2), ' USD',
        '<em class="' + cls(ief.change_20d) + '">20일 ' + pct(ief.change_20d, 2) + '</em> · 듀레이션 7~8년', 'k2') +
      mtKpi('SHY (미 1-3년 단기채)', fmt(shy.value, 2), ' USD',
        '<em class="' + cls(shy.change_20d) + '">20일 ' + pct(shy.change_20d, 2) + '</em> · 듀레이션 1.8년', 'k2') +
      '</div>';

    html += '<div class="card mt-chart-card">' +
      '<div class="mt-chart-head">' +
        '<div class="block-title">📈 최근 3개월 금리·채권 가격</div>' +
        '<div class="chips mt-modes">' + BD_MODES.map(function (m) {
          return '<button type="button" class="chip ' + ((STATE.bdMode || 'rate') === m.key ? 'on' : '') +
            '" data-bd-mode="' + m.key + '">' + m.label + '</button>';
        }).join('') + '</div>' +
      '</div>' +
      '<div class="mt-chart-wrap"><div id="bdChartHost" class="mt-chart-host"></div>' +
        '<div class="mt-tip tw-tip" id="bdTip" hidden></div></div>' +
      '<p class="mt-note">미 국채 금리는 ^TNX·^TYX·^FVX 지수(일봉 종가), 채권 ETF는 달러 가격입니다. ' +
      '한국 국고채는 일별 시계열을 쓰는 공개 소스가 없어 현재값만 표시합니다.</p>' +
      '</div>';

    html += twEtfCard(bd, '📊 국내 상장 채권 ETF',
      '설정액 큰 순 · 현재가·등락은 수집 시점 기준',
      '미국장기(H) = 환헤지, 미국장기(UH) = 환노출 · 국고채10년·30년은 국내 금리에 직접 반응하고 ' +
      '파킹형(MMF·CD·KOFR)은 원금 변동이 거의 없는 대기자금용입니다.');

    html += twTaxCard(BD_TAX_ROWS, '💡 채권 투자 수단별 세금·비용', '직접매수·ETF·파킹·예금 비교',
      '일반 개인·금융소득 종합과세 대상이 아닌 경우를 가정한 요약입니다. 세율·수수료·과세 방식은 ' +
      '상품과 시점에 따라 달라지므로 가입 전 상품설명서와 세무 안내를 확인하세요.');

    var warn = (bd.warnings || []).filter(Boolean);
    html += foldNote('데이터 기준·한계', escHtml(bd.note || '') +
      (warn.length ? '<ul>' + warn.map(function (w2) { return '<li>' + escHtml(w2) + '</li>'; }).join('') + '</ul>' : '') +
      '<div class="hint" style="margin-top:6px">' + escHtml(o.disclaimer || '') + '</div>');
    box.innerHTML = html;

    $$('#bondinvestBody [data-bd-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        STATE.bdMode = btn.getAttribute('data-bd-mode');
        $$('#bondinvestBody [data-bd-mode]').forEach(function (b) { b.classList.toggle('on', b === btn); });
        drawBdChart();
      });
    });
    drawBdChart();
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
      rtNote() +
      pfAlertsHtml(rows) +
      pfTransferHtml() +
      (rows.length ? pfSummaryHtml(rows) : '') +
      pfFormHtml() +
      holdingsTableHtml(rows) +
      pfHealthHtml(rows) +
      pfStrategyHtml(rows) +
      holdingsTimingHtml(rows) +
      earningsBoardHtml(rows) +
      foldNote('계산 기준',
        '평가금액·손익은 평균 매수가×수량과 수집 현재가로 계산합니다. 비중·리스크 건강검진은 통화·업종·종목 비중을 수집 시세로 계산하고, ' +
        '40% 이상 쏠림은 주의로 표시합니다. 리밸런싱 계산기는 직접 넣은 목표 비중과 현재 평가금액의 차이를 현재가로 나눠 사고팔 수량을 참고로 제시합니다. ' +
        '보유종목 타이밍은 내 평균 매수가 손익률과 종목의 4축 점수·지지/저항·ATR·RSI를 결합한 참고 의견이며, 목표 수익률·손절 기준은 직접 입력한 값입니다. ' +
        '차트 점수는 기본으로 데이터 기반 최적 가중치(13대 기법 성과 연관성)를 쓰고, 표준 가중치 점수를 함께 표시합니다. ' +
        '국내 ETF는 NAVER ETF 목록의 현재가·등락률로 평가하고, 일별 차트가 수록된 주요 ETF는 일반 종목과 같은 4축 정밀 차트·타이밍을, ' +
        '그 외 ETF는 목표·손절 기준 대비 현재 수익률로만 판단합니다. 시세가 지연·결측이면 그대로 표시하고 추정하지 않습니다.');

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
        var note = $('.suggest-note');
        if (note) note.remove();
        if (holder) {
          var sugHtml = pfSuggestHtml(sug, q.value);
          if (sugHtml) {
            holder.insertAdjacentHTML('beforeend', sugHtml);
            if (sug.length) bindSuggestionClicks();
          }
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
    $$('[data-strategy]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.strategy = b.getAttribute('data-strategy') || 'balanced';
        saveStrategy(STATE.strategy);
        renderPortfolio();
      });
    });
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
        if (goChartByCode(code)) return;
        STATE.company = null; STATE.companyBasic = krxByCode(code); STATE.companyQuery = code; switchTab('company');
      });
    });
    $$('[data-pfreport]', box).forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        openReportFor(b.getAttribute('data-pfreport'));
      });
    });
    $$('[data-pfchart]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-pfchart');
        if (!goChartByCode(code)) { STATE.pfMsg = '이 종목은 상세 차트가 수록되지 않았습니다.'; renderPortfolio(); }
      });
    });
    /* 리밸런싱 계산기 — 목표 비중 직접 입력 · 균등/현재 비중 맞추기 */
    $$('[data-pftarget]', box).forEach(function (inp) {
      inp.addEventListener('change', function () {
        var code = inp.getAttribute('data-pftarget');
        var v = Number(inp.value);
        if (!isFinite(v) || v < 0) v = 0;
        STATE.pfTargets[String(code)] = Math.min(100, Math.round(v * 10) / 10);
        savePfTargets();
        renderPortfolio();
      });
    });
    $$('[data-pfequal]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var n = STATE.portfolio.length;
        if (!n) return;
        var each = Math.floor((100 / n) * 10) / 10;
        STATE.pfTargets = {};
        STATE.portfolio.forEach(function (h, i) {
          STATE.pfTargets[h.code] = (i === n - 1) ? Math.round((100 - each * (n - 1)) * 10) / 10 : each;
        });
        savePfTargets();
        STATE.pfCopyMsg = '';
        renderPortfolio();
      });
    });
    $$('[data-pfreset]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.pfTargets = {};
        savePfTargets();
        STATE.pfCopyMsg = '';
        renderPortfolio();
      });
    });
    /* 기기 간 복사·불러오기 */
    $$('[data-pfexport]', box).forEach(function (b) {
      b.addEventListener('click', function () { pfExportRun(); });
    });
    $$('[data-pfimport]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.pfTransfer = { mode: 'import', msg: '' };
        renderPortfolio();
      });
    });
    $$('[data-pfapply]', box).forEach(function (b) {
      b.addEventListener('click', function () { pfImportApply(b.getAttribute('data-pfapply')); });
    });
    $$('[data-pftcancel]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.pfTransfer = { mode: '', msg: '' };
        renderPortfolio();
      });
    });
    /* [내 보유·관심종목 목록 복사] — 피클(메인 에이전트)에게 붙여넣어 매일 같이 확인할 수 있게 한다. */
    $$('[data-pfcopy]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var src = $('#pfCopySrc');
        var text = src ? String(src.value || src.textContent || '') : '';
        var done = function (msg) { STATE.pfCopyMsg = msg; renderPortfolio(); };
        if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () {
            done('보유·관심종목 목록을 복사했어요. 피클에게 붙여넣으면 매일 타이밍을 같이 점검할 수 있습니다.');
          }, function () { done('브라우저가 복사를 막았어요. 목록을 직접 선택해 복사해 주세요.'); });
        } else if (src && src.select) {
          try {
            src.select();
            if (typeof document !== 'undefined' && document.execCommand) document.execCommand('copy');
            done('보유·관심종목 목록을 복사했어요. 피클에게 붙여넣으면 매일 타이밍을 같이 점검할 수 있습니다.');
          } catch (e) { done('브라우저가 복사를 막았어요. 목록을 직접 선택해 복사해 주세요.'); }
        } else {
          done('이 브라우저에서는 자동 복사가 어려워요. 목록을 직접 선택해 복사해 주세요.');
        }
      });
    });
    $$('[data-earn]', box).forEach(function (el) {
      el.addEventListener('click', function () {
        var code = el.getAttribute('data-earn');
        var c = companyByCode(code);
        if (c) { STATE.company = c; STATE.companyBasic = null; STATE.companyMiss = ''; STATE.companyQuery = c.name; switchTab('company'); }
        else if (goChartByCode(code)) { /* 차트로 이동 */ }
      });
    });
    $$('[data-earnchart]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var code = b.getAttribute('data-earnchart');
        if (!goChartByCode(code)) { STATE.pfMsg = '이 종목은 차트 시세가 수집되지 않았습니다.'; renderPortfolio(); }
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
        if (STATE.data) renderScreener();   // 실적·밸류 축이 채워졌으니 우선순위를 다시 계산
        if (STATE.tab === 'company') renderCompany();
        if (STATE.tab === 'portfolio') renderPortfolio();
        if (STATE.tab === 'report') renderReportTab();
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
    var up = s.toUpperCase();
    var byAlias = list.filter(function (c) {
      return (c.aliases || []).some(function (a) {
        return String(a).toUpperCase().replace(/\s+/g, '').indexOf(up.replace(/\s+/g, '')) >= 0;
      });
    })[0];
    if (byAlias) return byAlias;
    return list.filter(function (c) { return String(c.name).toLowerCase().indexOf(s.toLowerCase()) >= 0; })[0] || null;
  }

  /* 기업 검색 추천: 상세 리포트 종목(한글 별칭 포함) + 전 상장사 색인을 함께 찾는다. */
  function searchSuggest(q) {
    var s = String(q || '').trim();
    if (!s) return [];
    var up = s.toUpperCase().replace(/\s+/g, '');
    var out = [], seen = {};
    companyList().forEach(function (c) {
      if (out.length >= 4) return;
      var hit = String(c.code).toUpperCase().indexOf(up) === 0 ||
        String(c.name).toUpperCase().replace(/\s+/g, '').indexOf(up) === 0 ||
        (c.aliases || []).some(function (a) { return String(a).toUpperCase().replace(/\s+/g, '').indexOf(up) >= 0; });
      if (hit) {
        out.push({ code: c.code, name: c.name, market: c.market === 'US' ? '미국' : (c.krx || '국내'), us: c.market === 'US' });
        seen[c.code] = 1;
      }
    });
    krxItems().forEach(function (c) {
      if (out.length >= 8 || seen[c.code]) return;
      if (c.name.indexOf(s) === 0 || String(c.code).indexOf(s) === 0 || c.name.indexOf(s) >= 0) {
        out.push({ code: c.code, name: c.name, market: c.market });
        seen[c.code] = 1;
      }
    });
    return out;
  }

  /* 재무제표 기간 열은 항상 최신이 왼쪽 — 라벨(YYYY.MM/YYYY) 내림차순으로 다시 배열한다.
     수집 원본은 과거→최신 순이라 화면에서만 뒤집어, 가장 최근 연도·분기를 첫 열에 둔다. */
  function finPeriodsLatestFirst(rows) {
    if (!rows || !rows.length) return rows || [];
    return rows.slice().sort(function (a, b) {
      var ka = String((a && (a.label || a.end)) || '');
      var kb = String((b && (b.label || b.end)) || '');
      if (ka === kb) return 0;
      return ka < kb ? 1 : -1;
    });
  }

  function finTable(rows) {
    if (!rows || !rows.length) return '<div class="hint">재무제표 데이터가 없습니다(원본 미제공).</div>';
    rows = finPeriodsLatestFirst(rows);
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
      '<div class="hint">단위: 억원 (ROE는 %) · 최신 기간이 왼쪽부터</div>';
  }

  function bizFallbackHtml(digits) {
    var pretty = digits.slice(0, 3) + '-' + digits.slice(3, 5) + '-' + digits.slice(5);
    return '<div class="report-card">' +
      '<div class="report-head"><div><h3>사업자번호 ' + pretty + '</h3>' +
      '<p class="hint">수록된 28개 상장사 데이터에서 이 사업자번호를 찾지 못했습니다.</p></div></div>' +
      '<div class="note"><b>임의 사업자번호는 CORS로 조회할 수 없습니다.</b> 아래 DART 링크로 확인하거나 피클(제네시스)에게 알려 주시면 조회해 드립니다.</div>' +
      '<div class="company-links">' +
      '<a href="https://dart.fss.or.kr/dsab007/main.do?option=num&textCrpNm=' + digits + '&textCrpNm100=' + digits +
      '" target="_blank" rel="noopener">DART에서 사업자번호로 검색</a>' +
      '<a href="https://dart.fss.or.kr/dsab007/main.do" target="_blank" rel="noopener">DART 공시통합검색</a>' +
      '<a href="https://finance.naver.com/" target="_blank" rel="noopener">네이버 증권</a>' +
      '</div></div>';
  }

  /* ---------------------------------------------------------------- 미국 기업분석(SEC·목표주가) */
  function usdBig(v) {
    if (v === null || v === undefined || !isFinite(v)) return '—';
    var s = v < 0 ? '-' : '', a = Math.abs(v);
    if (a >= 1e12) return s + '$' + (a / 1e12).toFixed(2) + 'T';
    if (a >= 1e9) return s + '$' + (a / 1e9).toFixed(1) + 'B';
    if (a >= 1e6) return s + '$' + (a / 1e6).toFixed(0) + 'M';
    return s + '$' + fmt(a, 0);
  }
  function usdPrice(v) { return v === null || v === undefined ? '—' : '$' + fmt(v, v >= 1000 ? 0 : 2); }
  function usBadge(tone, text) { return '<span class="badge sig-' + tone + '">' + text + '</span>'; }

  function usFinTable(rows) {
    if (!rows || !rows.length) return '<div class="hint">재무제표 데이터가 없습니다(SEC XBRL 미수집).</div>';
    rows = finPeriodsLatestFirst(rows);
    var head = '<tr><th>구분</th>' + rows.map(function (p) { return '<th>' + p.label + '</th>'; }).join('') + '</tr>';
    function row(label, key, fn) {
      return '<tr><td>' + label + '</td>' + rows.map(function (p) {
        var v = p[key];
        return '<td class="num">' + (v === null || v === undefined ? '—' : fn(v)) + '</td>';
      }).join('') + '</tr>';
    }
    return '<div class="table-wrap"><table class="fin-table"><thead>' + head + '</thead><tbody>' +
      row('매출액', 'revenue', usdBig) + row('영업이익', 'op_income', usdBig) +
      row('순이익', 'net_income', usdBig) +
      row('영업이익률', 'op_margin', function (v) { return fmt(v, 1) + '%'; }) +
      row('매출 YoY', 'revenue_yoy', function (v) { return pct(v, 1); }) +
      '</tbody></table></div>' +
      '<div class="hint">단위: 미국 달러(USD) · B=10억 달러·M=100만 달러 · 라벨은 회계연도 기말(YYYY.MM) · 최신 기간이 왼쪽부터</div>';
  }

  function usConsensusHtml(c, price, upside) {
    var con = c.consensus || {};
    var cnt = con.counts || {};
    var total = 0;
    ['strongBuy', 'buy', 'hold', 'sell', 'strongSell'].forEach(function (k) { total += (cnt[k] || 0); });
    var segs = [
      ['strongBuy', '강력매수', 'sc-sb'], ['buy', '매수', 'sc-b'], ['hold', '중립', 'sc-h'],
      ['sell', '축소', 'sc-s'], ['strongSell', '매도', 'sc-ss']
    ].filter(function (s) { return (cnt[s[0]] || 0) > 0; });
    var bar = (total && segs.length) ? '<div class="cons-bar" title="최근 1개월 애널리스트 투자의견 분포">' +
      segs.map(function (s) {
        var n = cnt[s[0]] || 0, w = (n / total * 100);
        return '<span class="cons-seg ' + s[2] + '" style="width:' + w.toFixed(2) + '%" title="' + s[1] + ' ' + n + '명"></span>';
      }).join('') + '</div><div class="cons-legend hint">' +
      segs.map(function (s) { return s[1] + ' ' + (cnt[s[0]] || 0); }).join(' · ') + '</div>' : '';

    if (!con.target) {
      return '<div class="hint">월가 목표주가·투자의견을 수집하지 못했습니다(Yahoo Finance 응답 없음).</div>';
    }
    return '<div class="kv-grid">' +
        '<div><span>평균 목표주가</span><b>' + usdPrice(con.target) + '</b></div>' +
        '<div><span>최고 목표주가</span><b>' + usdPrice(con.target_high) + '</b></div>' +
        '<div><span>최저 목표주가</span><b>' + usdPrice(con.target_low) + '</b></div>' +
        '<div><span>상승여력</span><b class="' + cls(upside) + '">' + pct(upside, 1) + '</b></div>' +
        '<div><span>투자의견</span><b>' + (con.opinion_label || '—') +
          (con.opinion ? ' <small class="hint">' + fmt(con.opinion, 2) + '/5</small>' : '') + '</b></div>' +
        '<div><span>애널리스트</span><b>' + (con.analysts ? con.analysts + '명' : '—') + '</b></div>' +
      '</div>' + bar +
      '<div class="hint" style="margin-top:8px">현재가 ' + usdPrice(price) + ' 대비 평균 목표주가 · Yahoo 컨센서스(5점 척도)</div>';
  }

  function usFilingsHtml(c) {
    var list = c.disclosures || [];
    if (!list.length) {
      return '<div class="hint">SEC 공시 목록을 수집하지 못했습니다. 아래 SEC EDGAR 링크에서 직접 확인하세요.</div>';
    }
    return '<ul class="disc-list sec-list">' + list.map(function (d) {
      var form = String(d.form || '');
      var cls2 = 'form-' + form.toLowerCase().replace(/[^a-z0-9]/g, '');
      return '<li><span class="badge ' + cls2 + '">' + form + '</span>' +
        '<span class="d-date">' + String(d.filed || '').slice(0, 10) + '</span>' +
        '<span class="d-title"><a href="' + (d.url || '#') + '" target="_blank" rel="noopener">' +
        (d.title || d.form_label || form) + '</a>' +
        (d.report_date ? ' <small class="hint">기준일 ' + d.report_date + '</small>' : '') + '</span></li>';
    }).join('') + '</ul>' +
      '<div class="hint">SEC EDGAR 원문 연결 · 8-K 수시공시, 20-F·6-K 외국기업</div>';
  }

  function usInsights(c, price, upside) {
    var con = c.consensus || {}, prof = c.profile || {}, e = c.earnings || {};
    var pts = [], risks = [];
    if (con.analysts && con.counts) {
      var buy = (con.counts.strongBuy || 0) + (con.counts.buy || 0);
      var pctBuy = con.analysts ? buy / con.analysts * 100 : null;
      if (pctBuy !== null && pctBuy >= 60) {
        pts.push('애널리스트 ' + con.analysts + '명 중 ' + buy + '명(' + fmt(pctBuy, 0) + '%)이 매수 의견입니다.');
      } else if (pctBuy !== null && pctBuy < 40) {
        risks.push('매수 의견이 ' + fmt(pctBuy, 0) + '%로 낮아 월가 시각이 갈리는 구간입니다.');
      }
      var hold = (con.counts.hold || 0);
      if (hold >= 5 && con.analysts && hold / con.analysts >= 0.3) {
        risks.push('중립 의견이 ' + hold + '명(' + fmt(hold / con.analysts * 100, 0) + '%)으로, 단기 재료 소화 국면일 수 있습니다.');
      }
    }
    if (upside !== null && upside !== undefined) {
      if (upside >= 15) pts.push('평균 목표주가까지 ' + pct(upside, 1) + ' 여력이 있습니다.');
      else if (upside < 5) risks.push('현재가가 평균 목표주가에 근접(' + pct(upside, 1) + ')해 추가 상승 여력이 크지 않습니다.');
    }
    if (e.revenue_yoy !== null && e.revenue_yoy !== undefined) {
      if (e.revenue_yoy >= 10) pts.push('최근 실적 매출이 전년 동기 대비 ' + pct(e.revenue_yoy, 1) + ' 늘었습니다.');
      else if (e.revenue_yoy < 0) risks.push('최근 실적 매출이 전년 동기 대비 ' + pct(e.revenue_yoy, 1) + ' 줄었습니다.');
    }
    if (e.op_margin !== null && e.op_margin !== undefined) {
      if (e.op_margin >= 20) pts.push('영업이익률 ' + fmt(e.op_margin, 1) + '%로 수익성이 높은 편입니다.');
      else if (e.op_margin < 5) risks.push('영업이익률이 ' + fmt(e.op_margin, 1) + '%로 낮아 이익 여력이 얇습니다.');
    }
    if (c.roe !== null && c.roe !== undefined) {
      if (c.roe >= 15) pts.push('ROE ' + fmt(c.roe, 1) + '%로 자본을 효율적으로 쓰고 있습니다.');
      else if (c.roe < 0) risks.push('ROE가 ' + fmt(c.roe, 1) + '%로 자본을 잠식하고 있습니다.');
    }
    if (prof.total_cash !== null && prof.total_cash !== undefined &&
        prof.total_debt !== null && prof.total_debt !== undefined &&
        prof.sector !== 'Financial Services') {
      if (prof.total_cash > prof.total_debt) {
        pts.push('현금성 자산(' + usdBig(prof.total_cash) + ')이 총차입금(' + usdBig(prof.total_debt) + ')보다 많습니다.');
      } else if (prof.total_debt > prof.total_cash * 2) {
        risks.push('총차입금(' + usdBig(prof.total_debt) + ')이 현금성 자산의 2배를 넘습니다.');
      }
    }
    if (c.per !== null && c.per !== undefined) {
      if (c.per >= 40) risks.push('PER ' + fmt(c.per, 1) + '배로 이익 대비 주가 부담이 큽니다(성장 기대가 반영된 값).');
      else if (c.per > 0 && c.per <= 10) pts.push('PER ' + fmt(c.per, 1) + '배로 이익 대비 주가가 낮은 편입니다.');
    }
    if (c.from_high52_pct !== null && c.from_high52_pct !== undefined) {
      if (c.from_high52_pct <= -30) risks.push('52주 고점 대비 ' + pct(c.from_high52_pct, 1) + '로 하락 추세가 길어졌습니다.');
    } else if (c.high52 && price) {
      var fh = (price / c.high52 - 1) * 100;
      if (fh <= -30) risks.push('52주 고점 대비 ' + pct(fh, 1) + '로 하락 추세가 길어졌습니다.');
    }
    if (prof.beta !== null && prof.beta !== undefined && prof.beta >= 1.6) {
      risks.push('베타 ' + fmt(prof.beta, 2) + '로 시장보다 변동성이 큰 종목입니다.');
    }
    if (!pts.length) pts.push('수집된 수치에서 두드러진 강점 신호가 잡히지 않았습니다. 실적·가이던스 발표를 확인하세요.');
    if (!risks.length) risks.push('수집된 수치에서 두드러진 위험 신호는 없습니다. 다만 지수·금리·환율 변화는 함께 봐야 합니다.');
    function li(arr, cls3) {
      return '<ul class="' + cls3 + '">' + arr.slice(0, 5).map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>';
    }
    return '<div class="insight-grid"><div><div class="block-title">투자 포인트</div>' + li(pts, 'insight-list good') + '</div>' +
      '<div><div class="block-title">리스크</div>' + li(risks, 'insight-list risk') + '</div></div>';
  }

  function usSummaryHtml(c, price, upside) {
    var con = c.consensus || {}, prof = c.profile || {}, fin = c.financials || {}, e = c.earnings || {};
    var lines = [], badges = [];
    var l1 = [];
    if (con.target) l1.push('월가 평균 목표주가 ' + usdPrice(con.target) + '(현재가 대비 ' + pct(upside, 1) + ')');
    if (con.opinion_label) l1.push('투자의견 ' + con.opinion_label + (con.analysts ? '·애널리스트 ' + con.analysts + '명' : ''));
    if (c.per) l1.push('PER ' + fmt(c.per, 1) + '배');
    if (l1.length) lines.push('<b>밸류에이션</b> — ' + l1.join(', ') + '.');
    var l2 = [];
    if (e.revenue !== null && e.revenue !== undefined) {
      l2.push((e.period === 'quarter' ? '최근 분기' : '최근 연간') + ' 매출 ' + usdBig(e.revenue) +
        (e.revenue_yoy !== null && e.revenue_yoy !== undefined ? '(전년 대비 ' + pct(e.revenue_yoy, 1) + ')' : ''));
    }
    if (e.op_income !== null && e.op_income !== undefined) l2.push('영업이익 ' + usdBig(e.op_income));
    if (e.op_margin !== null && e.op_margin !== undefined) l2.push('영업이익률 ' + fmt(e.op_margin, 1) + '%');
    if (l2.length) lines.push('<b>성장·수익성</b> — ' + l2.join(', ') + '.');
    var l3 = [];
    if (c.roe !== null && c.roe !== undefined) l3.push('ROE ' + fmt(c.roe, 1) + '%');
    if (fin.annual && fin.annual.length) {
      var last = fin.annual[fin.annual.length - 1];
      if (last.debt_ratio !== null && last.debt_ratio !== undefined) {
        l3.push((prof.sector === 'Financial Services' ? '총부채/자본(예수금 포함) ' : '부채비율 ') +
          fmt(last.debt_ratio, 1) + '%');
      }
    }
    if (c.high52) l3.push('52주 고점 대비 ' + pct((price / c.high52 - 1) * 100, 1));
    if (l3.length) lines.push('<b>재무 상태</b> — ' + l3.join(', ') + '.');

    if (con.opinion_label) {
      var tone = (con.opinion && con.opinion >= 3.5) ? 4 : (con.opinion && con.opinion < 2.5 ? 2 : 3);
      badges.push(usBadge(tone, '월가 ' + con.opinion_label));
    }
    if (upside !== null && upside !== undefined) badges.push(usBadge(upside >= 15 ? 4 : (upside < 0 ? 2 : 3), '목표가 여력 ' + pct(upside, Math.abs(upside) < 10 ? 1 : 0)));
    if (e.revenue_yoy !== null && e.revenue_yoy !== undefined) badges.push(usBadge(e.revenue_yoy >= 10 ? 4 : (e.revenue_yoy < 0 ? 2 : 3), '매출 YoY ' + pct(e.revenue_yoy, Math.abs(e.revenue_yoy) < 10 ? 1 : 0)));
    if (e.op_margin !== null && e.op_margin !== undefined) badges.push(usBadge(e.op_margin >= 20 ? 4 : 3, '영업이익률 ' + fmt(e.op_margin, 0) + '%'));
    if (c.roe !== null && c.roe !== undefined) badges.push(usBadge(c.roe >= 15 ? 4 : 3, 'ROE ' + fmt(c.roe, 0) + '%'));
    return '<div class="report-sec"><div class="block-title">한눈에 보는 기업분석 요약</div>' +
      '<ul class="us-summary">' + lines.map(function (t) { return '<li>' + t + '</li>'; }).join('') + '</ul>' +
      '<div class="badges">' + badges.join('') + '</div></div>';
  }

  function techSectionHtml(c, no) {
    var tech = c.tech || {};
    var lv = tech.levels || {};
    var cur = c.currency;
    // 10대 기법 가중치 점수 — 기업리포트에 실린 계산값을 쓰고, 없으면 수집 시세에서 다시 계산한다.
    var c10 = c.chart10 && c.chart10.items ? c.chart10 : null;
    if (!c10) {
      var live = stockByCode(c.code);
      c10 = chart10For(live || {});
    }
    var counts = (c10 && c10.counts) || tech.counts || {};
    var rows = c10 && c10.items ? c10.items.map(function (it) {
      return '<li>' + biasBadge(it.bias) + ' <b>' + it.name + ' <em class="c10-w">' + it.weight + '%</em></b> ' +
        fmt(it.score, 1) + '점 · ' + it.note + '</li>';
    }).join('') : '';
    var boxes = [
      ['entry1', '1차 매수(지지)', lv.entry1],
      ['target1', '목표·차익 1차', lv.target1],
      ['stop', '손절·리스크선', lv.stop]
    ].filter(function (b) { return b[2]; }).map(function (b) {
      return '<div class="level-box ' + b[0] + '"><span>' + b[1] + '</span><b>' +
        fmtLevel(b[2].price, cur, false) + '</b><small>' + (b[2].label || '') + '</small></div>';
    }).join('');
    var verdict = c10 ? c10.verdict : (tech.verdict || '—');
    var grade = c10 ? c10.grade : (tech.verdict ? (counts.buy >= counts.sell ? 4 : 2) : 3);
    return '<div class="report-sec"><div class="block-title">' + no + ' 차트 13대 기법 가중치 요약</div>' +
        '<div class="report-verdict"><span class="badge sig-' + grade + '">' + verdict + '</span>' +
          (c10 ? '<b class="c10-score ' + c10.kind + '">' + fmt(c10.score, 1) + '점 / 100</b>' : '') +
          '<span class="hint">매수 ' + (counts.buy || 0) + ' · 중립 ' + (counts.neutral || 0) + ' · 매도 ' + (counts.sell || 0) + ' (10개 기법)</span></div>' +
        '<ul class="tech-brief">' + rows + '</ul>' +
        '<div class="levels-grid">' + boxes + '</div>' +
        '<div class="hint">점수는 기법별 0~100점에 가중치(이동평균선 18%·일목균형표 14%·MACD 13%·OBV 12%·ADX 10%·RSI 10%·스토캐스틱 8%·볼린저 5%·CCI 5%·피보나치 5%)를 곱해 합산했고, ' +
        '지지·목표·손절 가격대는 일봉의 이동평균·볼린저밴드·일목균형표·스윙 고저점·ATR로 계산한 참고치입니다.</div>' +
      '</div>';
  }

  function usCountryKo(name) {
    var m = { 'United States': '미국', 'Taiwan': '대만', 'China': '중국', 'Japan': '일본', 'Korea': '한국',
              'South Korea': '한국', 'Ireland': '아일랜드', 'Netherlands': '네덜란드', 'United Kingdom': '영국',
              'Germany': '독일', 'Israel': '이스라엘', 'Singapore': '싱가포르', 'Canada': '캐나다' };
    return m[name] || name || '—';
  }

  function usReportHtml(c) {
    var prof = c.profile || {}, con = c.consensus || {}, fin = c.financials || {};
    var tech = c.tech || {};
    var links = c.links || {};
    var live = null;
    (STATE.data.stocks || []).forEach(function (s) { if (s.code === c.code) live = s; });
    var price = (live && live.close !== null && live.close !== undefined) ? live.close : c.price;
    var chgPct = (live && live.change_pct !== undefined) ? live.change_pct : c.change_pct;
    var priceAsof = (live && live.asof) ? live.asof : c.asof;
    var upside = (con.target && price) ? (con.target / price - 1) * 100 : null;
    var liveNote = (live && c.price !== null && c.price !== undefined && price !== c.price)
      ? ' · 리포트 수록 시세 ' + usdPrice(c.price) + ' (시세는 최신 수집값 우선)' : '';
    var profRows = [
      ['SEC CIK', c.cik || '—'],
      ['업종', (c.sector || '—') + (prof.industry ? ' · ' + prof.industry : '')],
      ['본사', ((prof.city ? prof.city + ', ' : '') + usCountryKo(prof.country))],
      ['홈페이지', prof.website || '—'],
      ['직원 수', prof.employees ? fmt(prof.employees, 0) + '명' : '—'],
      ['시가총액', usdBig(c.market_cap)],
      ['PER / PBR', fmt(c.per, 1) + '배 / ' + fmt(c.pbr, 1) + '배'],
      ['배당수익률', c.div_yield !== null && c.div_yield !== undefined ? fmt(c.div_yield, 2) + '%' : '—']
    ];
    var kv = profRows.map(function (r) {
      var v = String(r[1]);
      if (r[0] === '홈페이지' && v !== '—') {
        v = '<a href="' + v + '" target="_blank" rel="noopener">' + v.replace(/^https?:\/\//, '') + '</a>';
      }
      return '<div><span>' + r[0] + '</span><b>' + v + '</b></div>';
    }).join('');
    var notes = (fin.notes || []).map(function (n) { return '<div class="hint">· ' + n + '</div>'; }).join('');
    return '<div class="report-card" id="reportCard">' +
      '<div class="report-head">' +
        '<div><h3>' + c.name + ' <small>' + c.code + '</small>' + starBtn(c.code, 'star-lg') + '</h3>' +
        '<p class="hint">미국 상장 · ' + (c.sector || '업종 미분류') + ' · 기준 ' + fmtDateTime(priceAsof) + liveNote + '</p></div>' +
        '<div class="report-price"><b>' + usdPrice(price) + '</b>' +
        '<span class="chg ' + cls(chgPct) + '">' + pct(chgPct) + '</span></div>' +
      '</div>' +

      newsEventsHtml(c) +

      usSummaryHtml(c, price, upside) +

      '<div class="report-sec"><div class="block-title">1. 기업 개요</div>' +
        '<div class="hint us-bio">' + (c.bio_ko || '') + '</div>' +
        '<div class="kv-grid" style="margin-top:8px">' + kv + '</div>' +
        (prof.summary_en ? '<details class="us-bio-en"><summary>영문 사업 개요 원문(Yahoo Finance)</summary>' +
          '<div class="hint">' + prof.summary_en + '</div></details>' : '') +
        '<div class="hint">' + (c.biz_no_note || '') + ' · SEC 제출 법인명: ' + (c.sec_entity_name || '—') + '</div></div>' +

      '<div class="report-sec"><div class="block-title">2. 월가 애널리스트 컨센서스</div>' +
        usConsensusHtml(c, price, upside) + '</div>' +

      '<div class="report-sec"><div class="block-title">3. 연간·분기 실적 (SEC 공시 기준)</div>' +
        '<div class="block-title" style="margin-top:4px;font-size:13px">연간</div>' + usFinTable(fin.annual) +
        '<div class="block-title" style="margin-top:12px;font-size:13px">분기</div>' +
        (fin.quarter && fin.quarter.length ? usFinTable(fin.quarter)
          : '<div class="hint">분기 실적은 SEC XBRL에서 확인되지 않아 비어 있습니다(10-Q·6-K 미수집).</div>') +
        notes + '</div>' +

      '<div class="report-sec"><div class="block-title">4. SEC EDGAR 공식 공시</div>' + usFilingsHtml(c) +
        (links.sec_all ? '<div class="company-links small"><a href="' + links.sec_all + '" target="_blank" rel="noopener">SEC EDGAR에서 전체 공시 보기</a></div>' : '') +
      '</div>' +

      '<div class="report-sec"><div class="block-title">5. 투자 포인트 &amp; 리스크</div>' + usInsights(c, price, upside) + '</div>' +

      techSectionHtml(c, '6.') +

      '<div class="report-tools">' +
        '<button id="printReport" class="btn-primary">인쇄 / PDF 저장</button>' +
        (links.naver ? '<a href="' + links.naver + '" target="_blank" rel="noopener">네이버 해외주식</a>' : '') +
        (links.sec ? '<a href="' + links.sec + '" target="_blank" rel="noopener">SEC EDGAR</a>' : '') +
        (c.cik ? '<a href="https://data.sec.gov/submissions/CIK' + String(c.cik).padStart(10, '0') + '.json" target="_blank" rel="noopener">SEC 제출 이력(JSON)</a>' : '') +
      '</div>' +
      '</div>';
  }

  function reportHtml(c) {
    if (c.market === 'US') return usReportHtml(c);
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

      newsEventsHtml(c) +

      '<div class="report-sec"><div class="block-title">1. 기업 개요</div>' +
        '<div class="kv-grid">' +
          '<div><span>기업명</span><b>' + c.name + '</b></div>' +
          '<div><span>종목코드</span><b>' + c.code + '</b></div>' +
          '<div class="kv-wide"><span>사업자등록번호</span><b>' + (c.biz_no || '-') + '</b></div>' +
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

      techSectionHtml(c, '4.') +

      '<div class="report-tools">' +
        '<button id="printReport" class="btn-primary">인쇄 / PDF 저장</button>' +
        (links.naver ? '<a href="' + links.naver + '" target="_blank" rel="noopener">네이버 증권</a>' : '') +
        (links.dart ? '<a href="' + links.dart + '" target="_blank" rel="noopener">DART 전자공시</a>' : '') +
        (links.sec ? '<a href="' + links.sec + '" target="_blank" rel="noopener">SEC EDGAR</a>' : '') +
      '</div>' +
      '</div>';
  }

  /* ================================================================
     📋 종합 투자 리포트 (2026-12-07)
     종목 하나를 1페이지 애널리스트 요약처럼 — 5초 안에 결론·가격 자리·근거가 보이게.
     · ① 5초 요약(의견 배지 + 0~100 종합점수 링 + 강점/리스크/행동 3줄)
     · ② 가격 레인지 바(손절→2차·1차 매수→현재→1차·2차 목표) + 손익비·52주 위치·백테스트 KPI
     · ③ 4대 진단 2×2 (차트·추세 | 수급 | 실적·밸류에이션(ETF 지표) | 시장·공시·뉴스)
     · ④ 인쇄/PDF · 요약 복사 · 차트·기업분석 바로가기
     점수는 13대 기법(차트)·수급·펀더멘털/컨센서스·시장 국면을 투명한 가중치로 합산하고,
     자료가 없는 축(미국주식 수급 등)은 빼고 남은 축의 비중을 다시 100%로 나눈다.
     ================================================================ */
  var RP_WEIGHTS = {
    stock: { chart: 40, supply: 15, funda: 20, target: 15, market: 10 },
    etf: { chart: 50, supply: 15, etf: 30, market: 20 }
  };
  var RP_QUICK = [['005930', '삼성전자'], ['000660', 'SK하이닉스'], ['NVDA', 'NVDA'], ['069500', 'KODEX 200']];

  function rpOpinion(score) {
    if (score === null || score === undefined || !isFinite(score)) return { label: '판단 보류', kind: 'neutral', tone: 'neutral' };
    if (score >= 75) return { label: '적극 매수', kind: 'buy', tone: 'buy' };
    if (score >= 62) return { label: '분할 매수', kind: 'buy', tone: 'buy' };
    if (score >= 45) return { label: '중립·관망', kind: 'neutral', tone: 'neutral' };
    if (score >= 32) return { label: '비중 축소', kind: 'warn', tone: 'warn' };
    return { label: '매도 주의', kind: 'sell', tone: 'sell' };
  }
  function rpToneOf(score) {
    return (score === null || score === undefined) ? 'neutral'
      : (score >= 62 ? 'buy' : (score <= 42 ? 'sell' : 'neutral'));
  }
  function rpMarketScore() {
    var m = macroBlock() || (STATE.data || {}).macro_regime || null;
    return (m && typeof m.score === 'number')
      ? { score: m.score, label: m.regime_label || '중립', tone: m.tone || 'neutral' } : null;
  }
  function rpMoney(v, cur) {
    return (v === null || v === undefined || !isFinite(v)) ? '—' : fmtLevel(v, cur, false);
  }
  function rpShares(v) {
    if (v === null || v === undefined || !isFinite(v)) return '—';
    var a = Math.abs(v);
    if (a >= 1e8) return signed(v / 1e8, 2) + '억주';
    if (a >= 1e4) return signed(v / 1e4, 1) + '만주';
    return signed(v, 0) + '주';
  }
  function rpBigMoney(v, unit) {
    if (v === null || v === undefined || !isFinite(v)) return '—';
    var a = Math.abs(v);
    if (unit === 'USD') {
      if (a >= 1e9) return '$' + fmt(v / 1e9, 1) + 'B';
      if (a >= 1e6) return '$' + fmt(v / 1e6, 1) + 'M';
      return '$' + fmt(v, 0);
    }
    if (a >= 1e4) return fmt(v / 1e4, 1) + '조원';
    return fmt(v, 0) + '억원';
  }
  function rpStrip(html) {
    return String(html || '').replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
  }

  /* ETF 고유 지표 점수 — 거래대금 35% · 3개월 수익률 30% · NAV 괴리 20% · 설정액 15% */
  function rpEtfScore(o) {
    var t = 0, w = 0, vk = numOrNull(o.value_krw);
    if (vk !== null && vk > 0) {
      t += (vk >= 1e11 ? 92 : (vk >= 3e10 ? 78 : (vk >= 1e10 ? 62 : (vk >= 3e9 ? 48 : 32)))) * 0.35; w += 0.35;
    }
    var r3 = numOrNull(o.return_3m);
    if (r3 !== null) { t += clampNum(50 + r3 * 1.2, 0, 100) * 0.30; w += 0.30; }
    var dv = numOrNull(o.deviation_pct);
    if (dv !== null) {
      var ad = Math.abs(dv);
      t += (ad <= 0.3 ? 85 : (ad <= 0.8 ? 70 : (ad <= 1.5 ? 52 : 32))) * 0.20; w += 0.20;
    }
    var au = numOrNull(o.aum_krw);
    if (au !== null && au > 0) {
      t += (au >= 1e12 ? 88 : (au >= 3e11 ? 74 : (au >= 1e11 ? 60 : 44))) * 0.15; w += 0.15;
    }
    return w ? t / w : null;
  }

  /* 축별 점수 — 화면·복사에 같은 값을 쓴다. */
  function rpPillars(o, cur, c10) {
    var isEtf = isEtfAsset(o);
    var W = isEtf ? RP_WEIGHTS.etf : RP_WEIGHTS.stock;
    var out = [];
    var chart = (c10 && typeof c10.score === 'number') ? c10.score : null;
    out.push({ key: 'chart', label: '차트·추세', score: chart, weight: W.chart,
      note: c10 ? ((c10.verdict || '') + ' · 13대 기법') : '차트 점수 없음' });
    var sup = prioritySupply(o);
    var supNote = '수급 자료 없음';
    if (sup) {
      if (o.supply) supNote = (sup.net > 0 ? '외국인·기관 합산 순매수' : '외국인·기관 합산 순매도');
      else supNote = 'OBV·거래량으로 대체';
    }
    out.push({ key: 'supply', label: '수급', score: sup ? sup.score : null, weight: W.supply, note: supNote });
    if (isEtf) {
      out.push({ key: 'etf', label: 'ETF 지표', score: rpEtfScore(o), weight: W.etf,
        note: '거래대금·3개월 수익률·괴리율' });
    } else {
      var fd = priorityFunda(o), tg = priorityTarget(o);
      out.push({ key: 'funda', label: '펀더멘털', score: fd ? fd.score : null, weight: W.funda,
        note: fd ? '매출·이익률·ROE·밸류' : '재무 자료 없음' });
      out.push({ key: 'target', label: '컨센서스', score: tg ? tg.score : null, weight: W.target,
        note: tg ? (tg.upside === null || tg.upside === undefined ? '투자의견' : '목표가 여력 ' + pct(tg.upside, 1)) : '목표주가 없음' });
    }
    var mk = rpMarketScore();
    out.push({ key: 'market', label: '시장 국면', score: mk ? mk.score : null, weight: W.market,
      note: mk ? mk.label : '자료 없음' });
    return out;
  }
  function rpComposite(pillars) {
    var t = 0, w = 0, used = [];
    pillars.forEach(function (p) {
      if (p.score === null || p.score === undefined || !isFinite(p.score)) return;
      t += p.score * p.weight; w += p.weight; used.push(p);
    });
    used.forEach(function (p) { p.pct = Math.round(p.weight / w * 100); });
    return { score: w ? t / w : null, used: used, totalW: w };
  }

  function rpRsInfo(rs) {
    if (!rs || !rs.periods) return null;
    var ex = rs.periods.map(function (p) { return p.ex; });
    var valid = ex.filter(function (v) { return v !== null; }).length;
    var hits = ex.filter(function (v) { return v !== null && v > 0; }).length +
      ((rs.mansfield !== null && rs.mansfield > 0) ? 1 : 0);
    var tot = valid + (rs.mansfield !== null ? 1 : 0);
    var kind = (tot && hits >= tot - 1) ? 'buy' : (hits <= 1 ? 'sell' : 'neutral');
    return { kind: kind, label: kind === 'buy' ? '주도주' : (kind === 'sell' ? '약세' : '지수와 유사'),
      ex60: (rs.periods[1] || {}).ex, mansfield: rs.mansfield };
  }
  function rpVcpInfo(o) {
    var v = (o.strategies || {}).vcp;
    if (v) {
      if (v.breakout) return { t: '돌파', k: 'buy' };
      if (v.near_high_vcp) return { t: '돌파 임박', k: 'buy' };
      if (v.pullback) return { t: '눌림목', k: 'neutral' };
      if (v.near_high) return { t: '고점 근접', k: 'neutral' };
      return { t: '아님', k: 'neutral' };
    }
    try {
      var a = (o.candles && (o.candles.close || []).length >= 120) ? vcpAnalyze(o) : null;
      if (!a) return null;
      if (a.status === 'bo') return { t: '돌파', k: 'buy' };
      if (a.status === 'near') return { t: '돌파 임박', k: 'neutral' };
      return { t: '아님', k: 'neutral' };
    } catch (e) { return null; }
  }
  function rpAccumInfo(o) {
    var v = null;
    try { v = vsOf(o, '5'); } catch (e) { v = null; }
    if (!v) return null;
    if (v.cond2) return { t: '매집 포착', k: 'buy', note: fmt(v.avg_vol_ratio, 1) + '배 · 주가 ' + pct(v.price_change_recent_pct, 1) };
    if (v.cond1) return { t: '거래량 급증', k: 'neutral', note: fmt(v.avg_vol_ratio, 1) + '배' };
    return { t: '특이 없음', k: 'neutral', note: '5일 ' + fmt(v.avg_vol_ratio, 1) + '배' };
  }

  /* 종목코드 → 리포트에 그릴 시리즈(수집 일봉 또는 즉석 ETF) */
  function reportSeries(code) {
    var s = stockByCode(code);
    if (s) return { kind: 'stock', obj: s, name: s.name, code: s.code,
      currency: s.market === 'US' ? 'USD' : 'KRW' };
    var x = etfStockOf(code);
    if (x) return { kind: 'stock', obj: x, name: x.name, code: x.code, currency: 'KRW' };
    return null;
  }
  function rpCode() {
    var list = [STATE.reportCode];
    var t = STATE.target;
    if (t && t.type === 'stock') list.push(String(t.key));
    if (STATE.company && STATE.company.code) list.push(String(STATE.company.code));
    if (STATE.companyBasic && STATE.companyBasic.code) list.push(String(STATE.companyBasic.code));
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (c && (stockByCode(c) || etfStockOf(c) || etfByCode(c))) return String(c);
    }
    var first = ((STATE.data && STATE.data.stocks) || [])[0];
    return first ? String(first.code) : '';
  }

  /* 검색 대상 — 수집 종목(국내 350·미국 15·ETF 포함) + 국내 상장 ETF 1,194종 */
  function rpUniverse() {
    var out = [], seen = {};
    ((STATE.data && STATE.data.stocks) || []).forEach(function (s) {
      if (!s || !s.code || seen[s.code]) return;
      seen[s.code] = 1;
      out.push({ code: String(s.code), name: s.name || String(s.code), market: s.market || 'KR',
        krx: s.krx || '', etf: isEtfAsset(s), price: s.close, chg: s.change_pct,
        keys: (s.keywords || []).concat(s.aliases || []) });
    });
    etfList().forEach(function (e) {
      if (!e || !e.code || seen[e.code]) return;
      seen[e.code] = 1;
      out.push({ code: String(e.code), name: e.name || String(e.code), market: e.market || 'KR',
        krx: e.krx || 'KOSPI', etf: true, price: e.price, chg: e.change_pct, keys: e.keywords || [] });
    });
    return out;
  }
  function reportSuggest(q) {
    var s = String(q || '').trim();
    var all = rpUniverse();
    if (!s) {
      var picks = [];
      RP_QUICK.forEach(function (p) {
        all.forEach(function (a) { if (picks.length < 6 && a.code === p[0]) picks.push(a); });
      });
      return picks;
    }
    var up = s.toUpperCase().replace(/\s+/g, '');
    var scored = [];
    all.forEach(function (a) {
      var nm = String(a.name || '').toUpperCase();
      var nmc = nm.replace(/\s+/g, '');
      var code = String(a.code || '').toUpperCase();
      var sc = -1;
      if (code === s.toUpperCase()) sc = 120;
      else if (nmc === up) sc = 110;
      else if (nmc.indexOf(up) === 0) sc = 90;
      else if (code.indexOf(s.toUpperCase()) === 0) sc = 80;
      else if (nmc.indexOf(up) > 0) sc = 60;
      else if (code.indexOf(s.toUpperCase()) > 0) sc = 50;
      else {
        for (var i = 0; i < a.keys.length && sc < 0; i++) {
          if (String(a.keys[i]).toUpperCase().replace(/\s+/g, '').indexOf(up) >= 0) sc = 65;
        }
      }
      if (sc >= 0) scored.push({ a: a, s: sc });
    });
    scored.sort(function (x, y) { return y.s - x.s || String(x.a.name).length - String(y.a.name).length; });
    return scored.slice(0, 8).map(function (x) { return x.a; });
  }

  function rpRing(score, kind) {
    var p = (score === null || score === undefined || !isFinite(score)) ? 0 : clampNum(score, 0, 100);
    var C = 2 * Math.PI * 34;
    var dash = (C * p / 100).toFixed(1) + ' ' + C.toFixed(1);
    return '<div class="rp-ring">' +
      '<svg viewBox="0 0 84 84" role="img" aria-label="종합 점수 ' + fmt(p, 0) + '점">' +
      '<circle class="rp-ring-bg" cx="42" cy="42" r="34"></circle>' +
      '<circle class="rp-ring-fg ' + kind + '" cx="42" cy="42" r="34" stroke-dasharray="' + dash + '"' +
      ' transform="rotate(-90 42 42)"></circle></svg>' +
      '<span class="rp-ring-num">' + (score === null ? '—' : fmt(score, 0)) + '<i>점</i></span>' +
      '</div>';
  }

  function rpContext(cur) {
    var o = rtDispObj(cur.obj);      // 장중 실시간 연결 시 현재가·변동만 KIS 값으로(점수 계산은 같은 일봉)
    var c10 = chart10For(o);
    var pillars = rpPillars(o, cur, c10);
    var comp = rpComposite(pillars);
    var lv = (o.advice || {}).levels || {};
    var bt = null;
    try { bt = (o.candles && (o.candles.close || []).length >= 80) ? backtest10(o.candles) : null; } catch (e) { bt = null; }
    var bench = rsBenchOf(cur);
    var rs = bench ? rsCalc(cur, bench) : null;
    var wk = null;
    try { wk = o.candles ? weekCalc(o.candles) : null; } catch (e) { wk = null; }
    var rep = companyByCode(o.code) || null;
    /* 내 보유종목(기기 localStorage)에 있으면 평단가 기준 평가손익·목표/손절 상태를 같이 보여 준다. */
    var hold = null;
    if (cur.kind === 'stock') {
      for (var hi = 0; hi < (STATE.portfolio || []).length; hi++) {
        if (String(STATE.portfolio[hi].code) === String(o.code)) { hold = STATE.portfolio[hi]; break; }
      }
    }
    var ctx = {
      cur: cur, o: o, isEtf: isEtfAsset(o), c10: c10, pillars: pillars, comp: comp,
      opinion: rpOpinion(comp.score), lv: lv, close: o.close, bt: bt, rs: rs, rsInfo: rpRsInfo(rs),
      bench: bench, wk: wk, mk: rpMarketScore(),
      tr: (STATE.data || {}).trend_reversal || null, rep: rep,
      live: !!(cur.kind === 'stock' && rtStockPx(o.code)), hold: hold,
      vcp: rpVcpInfo(o), accum: rpAccumInfo(o)
    };
    ctx.holdInfo = rpHoldInfo(ctx);
    ctx.bullets = rpBullets(ctx);
    return ctx;
  }

  /* 강점 / 리스크 / 지금 행동 — 각 1줄, 인라인 하이라이트로만 강조 */
  function rpBullets(ctx) {
    var o = ctx.o, cur = ctx.cur, lv = ctx.lv, close = ctx.close;
    var up = targetUpside(o);
    var fd = priorityFunda(o);
    var sp = o.supply || null;
    var flags = (((o.precision || {}).flags) || []).filter(function (f) {
      return /아래|이탈|데드크로스|과매수|약세|하락|부담|위험|경고|눌림/.test(String(f));
    });
    var atr = (((o.precision || {}).indicators || {}).atr || {}).pct;
    var used = ctx.pillars.filter(function (p) { return p.score !== null && p.score !== undefined && isFinite(p.score); })
      .sort(function (a, b) { return b.score - a.score; });
    var best = used[0] || null, worst = used[used.length - 1] || null;

    /* 강점 */
    var strong = '';
    if (up !== null && up >= 15 && (o.consensus || {}).target) {
      strong = '증권가 목표가 ' + rpMoney(o.consensus.target, cur.currency) + '까지 ' +
        hl(signed(up, 1) + '% 여력', 'bull') + ' — 컨센서스가 위쪽입니다.';
    } else if (ctx.rsInfo && ctx.rsInfo.kind === 'buy') {
      strong = '지수 대비 ' + hl('주도주', 'bull') + ' — 60일 초과수익 ' +
        (ctx.rsInfo.ex60 === null || ctx.rsInfo.ex60 === undefined ? '—' : signed(ctx.rsInfo.ex60, 1) + '%p') + '.';
    } else if (sp && sp.foreign > 0 && sp.institution > 0) {
      strong = '외국인·기관 ' + hl('쌍끌이 순매수', 'bull') + ' — ' + rpShares(sp.foreign + sp.institution) + '.';
    } else if (fd && fd.score >= 62) {
      strong = 'PER ' + fmt(o.per, 1) + '배 · ROE ' + fmt(o.roe !== null && o.roe !== undefined ? o.roe : (ctx.rep || {}).roe, 1) +
        '% — ' + hl('밸류에이션 매력', 'bull') + '이 있습니다.';
    } else if (ctx.c10 && ctx.c10.items && ctx.c10.items.length) {
      var bi = ctx.c10.items.slice().sort(function (a, b) { return b.score - a.score; })[0];
      if (bi && bi.score >= 65) strong = bi.name + ' ' + fmt(bi.score, 0) + '점 등 ' + hl('매수 신호 우위', 'bull') + '인 기법이 있습니다.';
    }
    if (!strong) {
      strong = best ? (best.label + ' ' + fmt(best.score, 0) + '점이 가장 앞서는 축이지만 ' + hl('강한 강점은 아직 없습니다', 'warn') + '.')
        : '뚜렷하게 앞서는 강점이 아직 없습니다.';
    }

    /* 리스크 */
    var risk = '';
    if (flags.length) {
      risk = hl(String(flags[0]), 'bear') + '.';
    } else if (o.from_high52_pct !== null && o.from_high52_pct !== undefined && o.from_high52_pct <= -20) {
      risk = '52주 고점 대비 ' + hl(pct(o.from_high52_pct, 1), 'bear') + ' — 반등해도 매물벽이 두껍습니다.';
    } else if (sp && sp.foreign < 0 && sp.institution < 0) {
      risk = '외국인·기관 ' + hl('동반 순매도', 'bear') + ' (' + rpShares(sp.foreign + sp.institution) + ').';
    } else if (o.rsi14 !== null && o.rsi14 !== undefined && o.rsi14 >= 70) {
      risk = 'RSI ' + fmt(o.rsi14, 0) + ' — ' + hl('과매수 구간', 'bear') + '이라 쉬어갈 수 있습니다.';
    } else if (worst && worst.score <= 42) {
      risk = worst.label + ' ' + fmt(worst.score, 0) + '점 — ' + hl('약한 축', 'bear') + '이 발목을 잡습니다.';
    } else {
      risk = '뚜렷한 경고 신호는 없습니다. 하루 변동 폭(ATR) ' +
        (atr === null || atr === undefined ? '—' : fmt(atr, 1) + '%') + '만 유의하세요.';
    }

    /* 지금 행동 */
    var act = '';
    var e1 = lv.entry1 && lv.entry1.price, e2 = lv.entry2 && lv.entry2.price;
    var t1 = lv.target1 && lv.target1.price, st = lv.stop && lv.stop.price;
    var d1 = (e1 && close) ? (e1 / close - 1) * 100 : null;
    if (ctx.opinion.kind === 'buy') {
      act = (e1 ? hl('1차 ' + rpMoney(e1, cur.currency), 'key') : '') +
        (e2 ? ' · ' + hl('2차 ' + rpMoney(e2, cur.currency), 'key') : '') + ' 분할 매수, ' +
        (st ? hl('손절 ' + rpMoney(st, cur.currency), 'warn') : '손절은 2차 매수 아래') + ' 기준.';
    } else if (ctx.opinion.kind === 'neutral') {
      act = (e1 ? hl('1차 매수 ' + rpMoney(e1, cur.currency), 'key') +
        (d1 === null ? '' : ' (' + signed(d1, 1) + '%)') + '까지 기다려' : '지금 자리에서는') +
        ' 추격 매수 없이 분할로 접근하세요.';
    } else {
      act = '신규 매수는 보류' + (t1 ? ', 보유 중이면 ' + hl('1차 목표 ' + rpMoney(t1, cur.currency), 'key') + '에서 분할 익절' : '') + '.';
    }
    return { strength: strong, risk: risk, action: act };
  }

  /* 내 보유종목 기준 총평 — 평단가 손익률·목표/손절 도달 상태와 가격 바 위치.
     보유종목(localStorage)에 평단가와 함께 등록된 종목에서만 만든다. */
  function rpHoldInfo(ctx) {
    var h = ctx.hold;
    if (!h || !(h.avg > 0)) return null;
    var close = numOrNull(ctx.close);
    if (close === null) return null;
    var targetPct = Math.abs(h.targetPct === undefined || h.targetPct === null ? 15 : h.targetPct) || 15;
    var stopPct = Math.abs(h.stopPct === undefined || h.stopPct === null ? 7 : h.stopPct) || 7;
    var tp = h.avg * (1 + targetPct / 100), sp = h.avg * (1 - stopPct / 100);
    var ret = (close / h.avg - 1) * 100;
    var toTp = (tp / close - 1) * 100, toSp = (sp / close - 1) * 100;   // 목표·손절까지 남은 폭
    var state;
    if (close >= tp) state = { k: 'buy', t: '목표 도달', note: '내 목표 +' + fmt(targetPct, 0) + '%를 넘었습니다 — 분할 익절 자리' };
    else if (close >= tp * 0.98) state = { k: 'buy', t: '목표 근접', note: '목표까지 ' + fmt(toTp, 1) + '% 남음' };
    else if (close <= sp) state = { k: 'sell', t: '손절선 이탈', note: '내 손절 -' + fmt(stopPct, 0) + '%를 밑돗습니다 — 원칙대로 정리할 자리' };
    else if (close <= sp * 1.02) state = { k: 'warn', t: '손절선 근접', note: '손절까지 ' + fmt(Math.abs(toSp), 1) + '% 여유' };
    else state = { k: 'neutral', t: '진행 중', note: '목표까지 ' + fmt(toTp, 1) + '% · 손절까지 ' + fmt(Math.abs(toSp), 1) + '%' };
    var lv = ctx.lv || {};
    var rows = [];
    function chartRow(label, box) {
      var v = box && box.price;
      if (!v) return;
      var reach = close >= v;
      var dist = (v / close - 1) * 100;
      rows.push({ label: label, price: v, ok: reach, dist: dist, txt: label === '차트 손절' ? (reach ? '이탈' : '위') : (reach ? '도달' : '여유') });
    }
    chartRow('차트 손절', lv.stop);
    chartRow('차트 1차 목표', lv.target1);
    return { hold: h, ret: ret, targetPct: targetPct, stopPct: stopPct, tp: tp, sp: sp,
      toTp: toTp, toSp: toSp, state: state, chart: rows };
  }

  function rpHoldHtml(ctx) {
    var info = ctx.holdInfo;
    if (!info) return '';
    var cur = ctx.cur.currency, h = info.hold;
    var value = (numOrNull(ctx.close) === null ? null : ctx.close * (h.qty || 0));
    var pnl = value === null ? null : (ctx.close - h.avg) * (h.qty || 0);
    function cell(label, main, sub, tone) {
      return '<div class="rp-hold-cell' + (tone ? ' ' + tone : '') + '"><span>' + label + '</span><b>' + main + '</b><em>' + sub + '</em></div>';
    }
    var chartTxt = info.chart.map(function (r) {
      return '<span class="rp-hold-chip ' + (r.label === '차트 손절' ? (r.ok ? 'sell' : 'neutral') : (r.ok ? 'buy' : 'neutral')) + '">' +
        r.label + ' ' + rpMoney(r.price, cur) + ' · ' + r.txt + '</span>';
    }).join('');
    return '<div class="card rp-hold tone-' + info.state.k + '">' +
      '<div class="rp-hold-head"><b>💼 내 보유종목 기준</b>' +
        '<span class="rp-hold-state ' + info.state.k + '">' + info.state.t + '</span></div>' +
      '<div class="rp-hold-grid">' +
        cell('내 평단', rpMoney(h.avg, cur), (h.qty ? fmt(h.qty, h.qty % 1 ? 2 : 0) + '주' : '수량 미입력')) +
        cell('내 손익률', pct(info.ret, 2), (pnl === null ? '—' : signed(pnl, cur === 'USD' ? 2 : 0) + (cur === 'USD' ? '$' : '원')),
          cls(info.ret)) +
        cell('내 목표 +' + fmt(info.targetPct, 0) + '%', rpMoney(info.tp, cur),
          (numOrNull(ctx.close) === null ? '—' : (info.toTp > 0 ? '+' + fmt(info.toTp, 1) + '% 남음' : '달성')), 'buy') +
        cell('내 손절 -' + fmt(info.stopPct, 0) + '%', rpMoney(info.sp, cur),
          (numOrNull(ctx.close) === null ? '—' : (info.toSp < 0 ? '-' + fmt(Math.abs(info.toSp), 1) + '% 여유' : '이탈')), 'sell') +
      '</div>' +
      '<p class="rp-hold-note">' + escHtml(info.state.note) +
        (value === null ? '' : ' · 평가금액 ' + rpMoney(value, cur)) + '</p>' +
      (chartTxt ? '<div class="rp-hold-chart">' + chartTxt + '</div>' : '') +
      '</div>';
  }

  function rpScoreLineHtml(comp) {
    if (!comp.used.length) return '';
    return '<div class="rp-scoreline">' + comp.used.map(function (p) {
      return '<span class="rp-wchip ' + rpToneOf(p.score) + '"><b>' + p.label + '</b> ' +
        fmt(p.score, 1) + '<i>· ' + p.pct + '%</i></span>';
    }).join('') + '<span class="rp-wnote">자료 없는 축은 빼고 비중 재분배</span></div>';
  }

  function rpHeroHtml(ctx) {
    var o = ctx.o, cur = ctx.cur, op = ctx.opinion, comp = ctx.comp;
    var marketPill = ctx.isEtf
      ? ('ETF · ' + (o.category || (o.market === 'US' ? '미국' : '국내')))
      : (o.market === 'US' ? ('미국 · ' + (o.sector || '업종 미분류'))
        : ((o.krx || '국내') + ' · ' + (o.sector || '업종 미분류')));
    var dateTxt = o.asof ? fmtDateTime(o.asof) : (o.candles && o.candles.last_bar ? o.candles.last_bar.date : '—');
    return '<div class="card rp-hero tone-' + op.tone + '">' +
      '<div class="rp-hero-main">' +
      '<div class="rp-ident">' +
      '<div class="rp-title"><b>' + escHtml(o.name) + '</b><span class="rp-code">' + escHtml(o.code) + '</span>' +
      (ctx.isEtf ? etfBadge() : '') + starBtn(o.code, 'star-lg') + '</div>' +
      '<div class="rp-badges"><span class="pill">' + escHtml(marketPill) + '</span>' +
      '<span class="pill">기준 ' + escHtml(dateTxt) + '</span>' +
      (o.volume_ratio ? '<span class="pill">거래량 ' + fmt(o.volume_ratio, 2) + '배</span>' : '') + '</div>' +
      '<div class="rp-price"><b>' + rpMoney(o.close, cur.currency) + '</b>' +
      (ctx.live ? rtLiveBadge(o.code) : '') +
      '<em class="chg ' + cls(o.change_pct) + '">' + arrow(o.change_pct) + ' ' + fmt(Math.abs(o.change_pct || 0), 2) + '%</em>' +
      '<small>' + (o.change === null || o.change === undefined ? '' : signed(o.change, o.market === 'US' ? 2 : 0)) + '</small></div>' +
      '</div>' +
      '<div class="rp-verdict">' +
      '<div class="rp-opinion ' + op.kind + '">' + op.label + '</div>' +
      rpRing(comp.score, op.tone) +
      '<div class="rp-ring-cap">종합 투자 의견 · 100점 만점</div>' +
      '</div>' +
      '</div>' +
      '<ul class="rp-bullets">' +
      '<li class="bull"><span>강점</span><p>' + ctx.bullets.strength + '</p></li>' +
      '<li class="bear"><span>리스크</span><p>' + ctx.bullets.risk + '</p></li>' +
      '<li class="key"><span>지금 행동</span><p>' + ctx.bullets.action + '</p></li>' +
      '</ul>' +
      rpScoreLineHtml(comp) +
      '</div>';
  }

  function rpLaneHtml(ctx) {
    var lv = ctx.lv, close = ctx.close, cur = ctx.cur.currency;
    var items = [
      { k: 'stop', label: '손절', price: lv.stop && lv.stop.price, cls: 'stop' },
      { k: 'entry2', label: '2차 매수', price: lv.entry2 && lv.entry2.price, cls: 'buy' },
      { k: 'entry1', label: '1차 매수', price: lv.entry1 && lv.entry1.price, cls: 'buy' },
      { k: 'cur', label: '현재가', price: close, cls: 'cur' },
      { k: 'target1', label: '1차 목표', price: lv.target1 && lv.target1.price, cls: 'goal' },
      { k: 'target2', label: '2차 목표', price: lv.target2 && lv.target2.price, cls: 'goal' }
    ];
    /* 보유종목이면 내 평단가를 가격 바 위에 함께 표시한다(가격 범위에도 내 평단을 포함). */
    var myAvg = (ctx.hold && ctx.hold.avg > 0) ? ctx.hold.avg : null;
    if (myAvg !== null) items.push({ k: 'me', label: '내 평단', price: myAvg, cls: 'me' });
    items = items.filter(function (x) { return x.price !== null && x.price !== undefined && isFinite(x.price) && x.price > 0; });
    if (items.length < 3) {
      return '<div class="rp-empty">매수·목표 가격대를 계산할 만큼 일봉이 충분하지 않습니다.</div>';
    }
    var vals = items.map(function (x) { return x.price; });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    var rng = (hi - lo) || (hi * 0.02) || 1;
    function pos(v) { return Math.max(1.5, Math.min(98.5, (v - lo) / rng * 100)); }
    var sorted = items.slice().sort(function (a, b) { return a.price - b.price; });
    var buyLo = null, buyHi = null, goalHi = null;
    sorted.forEach(function (x) {
      if (x.k === 'entry1' || x.k === 'entry2' || x.k === 'stop') {
        buyLo = (buyLo === null ? x.price : Math.min(buyLo, x.price));
        if (x.k !== 'stop') buyHi = (buyHi === null ? x.price : Math.max(buyHi, x.price));
      }
      if (x.k === 'target1' || x.k === 'target2') goalHi = (goalHi === null ? x.price : Math.max(goalHi, x.price));
    });
    var zones = '';
    if (buyLo !== null) {
      var zHi = (buyHi !== null ? buyHi : buyLo);
      zones += '<span class="rpl-zone buy" style="left:' + pos(buyLo).toFixed(2) + '%;width:' +
        Math.max(1, pos(zHi) - pos(buyLo)).toFixed(2) + '%"></span>';
    }
    if (goalHi !== null && goalHi > close) {
      zones += '<span class="rpl-zone goal" style="left:' + pos(close).toFixed(2) + '%;width:' +
        Math.max(0, pos(goalHi) - pos(close)).toFixed(2) + '%"></span>';
    }
    var dots = sorted.map(function (x) {
      return '<i class="rpl-dot ' + x.cls + '" style="left:' + pos(x.price).toFixed(2) + '%" title="' +
        escHtml(x.label + ' ' + rpMoney(x.price, cur)) + '"></i>';
    }).join('');
    var cp = pos(close);
    var align = cp > 68 ? 'right' : (cp < 32 ? 'left' : 'mid');
    /* 내 평단 표시 — 현재가 딱지와 겹치지 않게 반대편에 붙인다. */
    var meHtml = '';
    var meNote = '';
    if (myAvg !== null) {
      var mp = pos(myAvg);
      var meAlign = Math.abs(mp - cp) < 18 ? (cp > 50 ? 'left' : 'right') : (mp > 68 ? 'right' : (mp < 32 ? 'left' : 'mid'));
      meHtml = '<span class="rpl-me ' + meAlign + '" style="left:' + mp.toFixed(2) + '%"><b>내 평단 ' +
        rpMoney(myAvg, cur) + '</b><i></i></span>';
      meNote = '<div class="rpl-me-note">내 평단 ' + rpMoney(myAvg, cur) + ' 기준 ' +
        '<b class="' + cls((close / myAvg - 1) * 100) + '">' + pct((close / myAvg - 1) * 100, 2) + '</b>' +
        (ctx.holdInfo ? ' · <span class="rph-state ' + ctx.holdInfo.state.k + '">' + escHtml(ctx.holdInfo.state.t) + '</span>' : '') +
        '</div>';
    }
    var legend = sorted.map(function (x) {
      var d = close ? (x.price / close - 1) * 100 : null;
      var dTxt = (x.k === 'cur') ? '현재' : (d === null ? '—' : signed(d, 1) + '%');
      return '<div class="rpl-cell ' + x.cls + '"><span>' + x.label + '</span><b>' +
        rpMoney(x.price, cur) + '</b><em class="' + (d === null ? '' : cls(d)) + '">' + dTxt + '</em></div>';
    }).join('');
    return '<div class="rpl">' +
      '<div class="rpl-track">' + zones +
      '<span class="rpl-axis"></span>' + dots +
      '<span class="rpl-cur ' + align + '" style="left:' + cp.toFixed(2) + '%"><b>' + rpMoney(close, cur) + '</b><i></i></span>' +
      meHtml +
      '</div>' +
      meNote +
      '<div class="rpl-legend">' + legend + '</div>' +
      '</div>';
  }

  function rpKpiHtml(ctx) {
    var o = ctx.o, bt = ctx.bt, cur = ctx.cur.currency;
    var rr = ctx.lv.risk_reward;
    var rrTxt = (rr === null || rr === undefined) ? '—' : fmt(rr, 2) + ' : 1';
    var rrKind = (rr === null || rr === undefined) ? 'neutral' : (rr >= 2 ? 'buy' : (rr >= 1 ? 'neutral' : 'sell'));
    var p52 = (o.high52 && o.low52 && o.close && o.high52 > o.low52)
      ? (o.close - o.low52) / (o.high52 - o.low52) * 100 : null;
    var wr = bt ? bt.winRate : null;
    var exp = null;
    if (bt && bt.closed && bt.trades && bt.trades.length) {
      exp = bt.trades.reduce(function (a, t) { return a + (t.ret || 0); }, 0) / bt.trades.length;
    }
    function tile(label, value, sub, kind) {
      return '<div class="rp-kpi ' + (kind || '') + '"><span>' + label + '</span><b>' + value + '</b><em>' + sub + '</em></div>';
    }
    return '<div class="rp-kpis">' +
      tile('손익비', rrTxt, rrKind === 'buy' ? '유리한 자리' : (rrKind === 'sell' ? '불리한 자리' : '무난한 자리'), rrKind) +
      tile('52주 위치', p52 === null ? '—' : fmt(p52, 0) + '%',
        o.high52 ? ('고점 ' + rpMoney(o.high52, cur)) : '—',
        p52 === null ? 'neutral' : (p52 >= 70 ? 'buy' : (p52 <= 30 ? 'sell' : 'neutral'))) +
      tile('1년 백테스트 승률', wr === null ? '—' : fmt(wr, 0) + '%',
        bt ? (bt.wins + '승 / ' + Math.max(0, bt.closed - bt.wins) + '패 · ' + bt.closed + '회') : '거래일 부족',
        wr === null ? 'neutral' : (wr >= 50 ? 'buy' : 'sell')) +
      tile('기대수익률', exp === null ? '—' : pct(exp, 1),
        bt ? ('신호매매 1년 ' + pct(bt.signalRet, 1) + ' · 보유 ' + pct(bt.holdRet, 1)) : '—',
        exp === null ? 'neutral' : (exp > 0 ? 'buy' : 'sell')) +
      '</div>';
  }

  function rpChartCard(ctx) {
    var c10 = ctx.c10;
    var kind = c10 ? c10.kind : 'neutral';
    var counts = c10 ? c10.counts : { buy: 0, neutral: 0, sell: 0 };
    var rows = '';
    var vcp = ctx.vcp;
    var acc = ctx.accum;
    var rs = ctx.rsInfo;
    var wk = ctx.wk;
    var mtf = wk ? mtfBadge(kind, wk.trend) : null;
    function row(label, html) {
      return '<div class="rp-row"><span>' + label + '</span><b>' + html + '</b></div>';
    }
    if (vcp) rows += row('VCP', '<span class="rp-tag ' + vcp.k + '">' + vcp.t + '</span>');
    if (acc) rows += row('매집 세력', '<span class="rp-tag ' + acc.k + '">' + acc.t + '</span><em>' + (acc.note || '') + '</em>');
    if (rs) rows += row('상대강도', '<span class="rp-tag ' + rs.kind + '">' + rs.label + '</span><em>60일 ' +
      (rs.ex60 === null || rs.ex60 === undefined ? '—' : signed(rs.ex60, 1) + '%p') +
      (ctx.bench && ctx.bench.name ? ' vs ' + escHtml(ctx.bench.name) : '') + '</em>');
    var c7r = c7Of(ctx.o);
    if (c7r && c7r.available) rows += row('C7', '<span class="rp-tag ' + (c7r.tone || 'neutral') + '">' +
      escHtml(c7r.label) + '</span><em>' + escHtml(c7r.bench_name || '지수') +
      (c7r.index_above_ma200 ? ' 200일선 위' : ' 200일선 아래') + ' · 상대강도 ' +
      (c7r.rs_strong ? '우위' : '열위') + '</em>');
    if (mtf) rows += row('일봉·주봉', '<span class="rp-tag ' + (mtf.k === 'buy' ? 'buy' : (mtf.k === 'sell' ? 'sell' : 'neutral')) + '">' +
      mtf.t.replace(/^[^\w가-힣]+/, '') + '</span>');
    return '<div class="rp-diag rp-d1">' +
      '<div class="rp-diag-h"><b>① 차트·추세</b>' + triPill(kind, null, 'sm') + '</div>' +
      '<div class="rp-big ' + kind + '"><b>' + (c10 ? fmt(c10.score, 1) : '—') + '</b><i>점</i>' +
      '<em>' + (c10 ? c10.verdict : '계산값 없음') + '</em></div>' +
      '<div class="rp-cnt">' + countChipsHtml(counts) + '</div>' + countBarHtml(counts) +
      '<div class="rp-rows">' + rows + '</div>' +
      '</div>';
  }

  function rpSupplyCard(ctx) {
    var o = ctx.o, sp = o.supply || null;
    var head = '<div class="rp-diag-h"><b>② 수급 동향</b>' +
      (sp ? '<span class="hint">' + fmtBizDate(sp.bizdate) + ' 기준</span>' : '') + '</div>';
    if (!sp) {
      var obv = (((o.precision || {}).indicators || {}).obv) || {};
      return '<div class="rp-diag rp-d2">' + head +
        '<div class="rp-empty">외국인·기관 수급을 제공하지 않는 종목입니다.<br>OBV <b>' +
        escHtml(obv.state || '—') + '</b> · 거래량 <b>' + (o.volume_ratio ? fmt(o.volume_ratio, 2) + '배' : '—') + '</b>로 대체합니다.</div>' +
        rpMarketSupplyLine(ctx) + '</div>';
    }
    var rows = [['외국인', sp.foreign], ['기관', sp.institution], ['개인', sp.personal]];
    var max = 1;
    rows.forEach(function (r) { if (isFinite(r[1]) && Math.abs(r[1]) > max) max = Math.abs(r[1]); });
    var body = rows.map(function (r) {
      var v = r[1];
      var w = Math.min(100, Math.abs(v) / max * 100);
      var tone = v > 0 ? 'buy' : (v < 0 ? 'sell' : 'neutral');
      return '<div class="rp-sup-row ' + tone + '">' +
        '<span class="rp-sup-name">' + r[0] + '</span>' +
        '<span class="rp-sup-bar"><i class="' + tone + '" style="width:' + w.toFixed(1) + '%"></i></span>' +
        '<b>' + rpShares(v) + '</b>' +
        '<em class="' + cls(v) + '">' + (v > 0 ? '순매수' : (v < 0 ? '순매도' : '보합')) + '</em></div>';
    }).join('');
    var both = sp.foreign > 0 && sp.institution > 0;
    var sum = (sp.foreign || 0) + (sp.institution || 0);
    var judge = both ? { k: 'buy', t: '쌍끌이 순매수' }
      : (sp.foreign < 0 && sp.institution < 0 ? { k: 'sell', t: '쌍끌이 순매도' }
        : { k: 'neutral', t: sum > 0 ? '한쪽만 매수' : (sum < 0 ? '한쪽만 매도' : '방향 혼조') });
    return '<div class="rp-diag rp-d2">' + head +
      '<div class="rp-judge"><span class="rp-tag ' + judge.k + '">' + judge.t + '</span><em>외국인+기관 ' + rpShares(sum) + '</em></div>' +
      body + rpMarketSupplyLine(ctx) + '</div>';
  }

  function rpMarketSupplyLine(ctx) {
    var o = ctx.o;
    if (o.market !== 'KR') return '';
    var s = (STATE.data || {}).supply || {};
    var spot = ((s.spot || {})[String(o.krx || 'KOSPI').replace('KOSDAQ', 'KOSDAQ').toUpperCase()] || null);
    if (!spot && o.krx === 'KOSDAQ') spot = (s.spot || {}).KOSDAQ;
    if (!spot) spot = (s.spot || {}).KOSPI;
    if (!spot) return '';
    return '<div class="rp-market-line">시장 수급 — ' + escHtml(o.krx || 'KOSPI') +
      ' 외국인 <b class="' + cls(spot.foreign) + '">' + signed(spot.foreign, 0) + '억</b>' +
      ' · 기관 <b class="' + cls(spot.institution) + '">' + signed(spot.institution, 0) + '억</b></div>';
  }

  function rpFundaCard(ctx) {
    var o = ctx.o, cur = ctx.cur, rep = ctx.rep || {};
    if (ctx.isEtf) {
      var cells = [
        ['NAV', o.nav === null || o.nav === undefined ? '—' : rpMoney(o.nav, cur.currency)],
        ['괴리율', o.deviation_pct === null || o.deviation_pct === undefined ? '—' : pct(o.deviation_pct, 2)],
        ['설정액', o.aum_krw ? capFmt(o.aum_krw) + '원' : '—'],
        ['거래대금', o.value_krw ? capFmt(o.value_krw) + '원' : '—'],
        ['3개월', o.return_3m === null || o.return_3m === undefined ? '—' : pct(o.return_3m, 2)],
        ['분류', o.category || 'ETF']
      ];
      return '<div class="rp-diag rp-d3">' +
        '<div class="rp-diag-h"><b>③ ETF 핵심 지표</b>' + etfBadge() + '</div>' +
        '<div class="rp-tiles">' + cells.map(function (c, i) {
          return '<div class="rp-tile"><span>' + c[0] + '</span><b' +
            ((i === 1 || i === 4) ? ' class="' + cls(i === 1 ? o.deviation_pct : o.return_3m) + '"' : '') + '>' + c[1] + '</b></div>';
        }).join('') + '</div>' +
        (o.close_source_note ? '<div class="rp-foot-note">' + escHtml(o.close_source_note) + '</div>' : '') +
        '</div>';
    }
    var roe = numOrNull(o.roe);
    if (roe === null) roe = numOrNull(rep.roe);
    var tiles = [
      ['PER', o.per === null || o.per === undefined ? '—' : fmt(o.per, 1) + '배'],
      ['PBR', o.pbr === null || o.pbr === undefined ? '—' : fmt(o.pbr, 2) + '배'],
      ['ROE', roe === null ? '—' : fmt(roe, 1) + '%'],
      ['배당수익률', o.div_yield === null || o.div_yield === undefined ? '—' : fmt(o.div_yield, 2) + '%']
    ];
    var cons = o.consensus || {};
    var tgt = numOrNull(cons.target);
    var gap = (tgt && o.close) ? (tgt / o.close - 1) * 100 : null;
    var consLine = tgt
      ? '<div class="rp-target"><span>증권가 목표주가</span><b>' + rpMoney(tgt, cur.currency) + '</b>' +
        '<em class="' + cls(gap) + '">' + (gap === null ? '—' : signed(gap, 1) + '%') + '</em>' +
        (cons.opinion ? '<small>의견 ' + fmt(cons.opinion, 2) + '/5' + (cons.analysts ? ' · ' + cons.analysts + '명' : '') + '</small>' : '') +
        '</div>'
      : '<div class="rp-target off"><span>증권가 목표주가</span><b>—</b><small>커버리지 없음</small></div>';
    var fin = rpFinBarsHtml(ctx, rep);
    return '<div class="rp-diag rp-d3">' +
      '<div class="rp-diag-h"><b>③ 실적·밸류에이션</b></div>' +
      '<div class="rp-tiles">' + tiles.map(function (c) {
        return '<div class="rp-tile"><span>' + c[0] + '</span><b>' + c[1] + '</b></div>';
      }).join('') + '</div>' + consLine + fin + '</div>';
  }

  function rpFinBarsHtml(ctx, rep) {
    var o = ctx.o;
    var rows = [], unit = 'KRW';
    var f = rep.financials || null;
    if (f && f.quarter && f.quarter.length) {
      rows = f.quarter.slice(-3); unit = f.currency || 'KRW';
    } else if (f && f.annual && f.annual.length) {
      rows = f.annual.slice(-3); unit = f.currency || 'KRW';
    } else if (o.recent_revenue) {
      rows = [{ label: o.earnings_label || '최근 분기', revenue: o.recent_revenue, op_income: o.recent_op_income,
        op_margin: o.op_margin, revenue_yoy: o.yoy_revenue }];
      unit = 'USD';
    }
    if (!rows.length) {
      return '<div class="rp-foot-note">매출·영업이익 재무제표는 수집되지 않았습니다(밸류에이션만 표시).</div>';
    }
    var max = 1;
    rows.forEach(function (r) { if (r.revenue > max) max = r.revenue; });
    var bars = rows.map(function (r) {
      var rw = Math.max(2, (r.revenue / max) * 100);
      var ow = Math.max(1, ((r.op_income || 0) / max) * 100);
      return '<div class="rp-fin-row">' +
        '<span class="rp-fin-lab">' + escHtml(r.label) + '</span>' +
        '<span class="rp-fin-bars">' +
        '<span class="rp-fin-bar rev"><i style="width:' + rw.toFixed(1) + '%"></i><em>매출 ' + rpBigMoney(r.revenue, unit) + '</em></span>' +
        '<span class="rp-fin-bar op"><i style="width:' + ow.toFixed(1) + '%"></i><em>영업익 ' + rpBigMoney(r.op_income, unit) +
        (r.op_margin !== null && r.op_margin !== undefined ? ' · ' + fmt(r.op_margin, 1) + '%' : '') + '</em></span>' +
        '</span>' +
        (r.revenue_yoy !== null && r.revenue_yoy !== undefined
          ? '<em class="' + cls(r.revenue_yoy) + ' rp-fin-yoy">' + signed(r.revenue_yoy, 1) + '%</em>' : '') +
        '</div>';
    }).join('');
    return '<div class="rp-fin"><div class="rp-fin-head"><b>매출·영업이익</b><span>최근 ' + rows.length + '개 기간 · ' +
      (unit === 'USD' ? 'USD' : '연결') + '</span></div>' + bars + '</div>';
  }

  /* 📋 리포트 ④ — 지수 200일선 국면과 C7 주도주 판정을 한 줄씩. */
  function rpC7Rows(ctx) {
    var o = ctx.o || {};
    var c7 = c7Of(o);
    var bench = ctx.bench || null;
    var out = '';
    if (bench) {
      var gap = (bench.ma200_gap_pct !== undefined) ? bench.ma200_gap_pct
        : (((bench.ma || {}).ma200 && bench.close) ? (bench.close / bench.ma.ma200 - 1) * 100 : null);
      var above = (bench.above_ma200 !== undefined) ? !!bench.above_ma200 : (gap !== null && gap > 0);
      out += '<div class="rp-mk-row"><span>' + escHtml((bench.name || '기준 지수') + ' 200일선') + '</span>' +
        '<b class="rp-tag ' + (above ? 'buy' : 'sell') + '">' + (above ? '위 ' : '아래 ') +
        (gap === null || gap === undefined ? '—' : pct(gap, 1)) + '</b></div>';
    }
    if (c7 && c7.available) {
      out += '<div class="rp-mk-row"><span>C7 시장·상대강도</span>' +
        '<b class="rp-tag ' + (c7.tone || 'neutral') + '">' + escHtml(c7.label) + ' ' +
        signed(c7.rs_60d, 1) + '%p</b></div>';
    }
    return out;
  }

  function rpMarketCard(ctx) {
    var tr = ctx.tr, mk = ctx.mk, rep = ctx.rep || {}, o = ctx.o;
    var g = tr && tr.grade ? tr.grade : null;
    var gKind = g ? (g.level >= 2 ? 'sell' : (g.level === 1 ? 'warn' : 'buy')) : 'neutral';
    var gLabel = g ? (g.label || '') : '자료 없음';
    var gScore = g && typeof g.score === 'number' ? g.score : null;
    var disc = (rep.disclosures || []).slice(0, 3);
    var news = (rep.news || o.news || []).slice(0, 3);
    var discLink = (rep.links || {}).naver_disclosure || (rep.links || {}).dart || '';
    var discHtml = disc.length ? disc.map(function (d) {
      var date = String(d.filed || d.datetime || '').slice(0, 10);
      var title = d.title || (d.form ? (d.form + ' ' + (d.form_label || '')) : '공시');
      var url = d.url || discLink;
      return '<li><span>' + escHtml(date) + '</span>' +
        (url ? '<a href="' + escHtml(url) + '" target="_blank" rel="noopener">' + escHtml(title) + '</a>'
          : '<b>' + escHtml(title) + '</b>') + '</li>';
    }).join('') : '<li class="rp-none">최근 공시 자료가 없습니다.</li>';
    var newsHtml = news.length ? news.map(function (n) {
      return '<li><span>' + escHtml(String(n.date || '').slice(5, 10)) + '</span>' +
        (n.url ? '<a href="' + escHtml(n.url) + '" target="_blank" rel="noopener">' + escHtml(n.title || '') + '</a>'
          : '<b>' + escHtml(n.title || '') + '</b>') + '</li>';
    }).join('') : '<li class="rp-none">최근 종목 뉴스가 없습니다.</li>';
    return '<div class="rp-diag rp-d4">' +
      '<div class="rp-diag-h"><b>④ 시장 환경 · 공시·뉴스</b></div>' +
      rpC7Rows(ctx) +
      '<div class="rp-mk-row"><span>추세전환감지</span><b class="rp-tag ' + gKind + '">' + escHtml(gLabel) +
      (gScore === null ? '' : ' ' + fmt(gScore, 0) + '점') + '</b></div>' +
      '<div class="rp-mk-row"><span>매크로 국면</span><b class="rp-tag ' + (mk ? mk.tone : 'neutral') + '">' +
      (mk ? escHtml(mk.label) + ' ' + fmt(mk.score, 0) + '점' : '자료 없음') + '</b></div>' +
      '<div class="rp-list-h">공시<span>최근 3건</span></div><ul class="rp-list">' + discHtml + '</ul>' +
      '<div class="rp-list-h">뉴스<span>최근 3건</span></div><ul class="rp-list">' + newsHtml + '</ul>' +
      '</div>';
  }

  function rpActionsHtml() {
    return '<div class="rp-actions">' +
      '<button type="button" class="btn-primary" data-rp="print">🖨️ 인쇄 / PDF 저장</button>' +
      '<button type="button" class="chip" data-rp="copy">📋 요약 복사</button>' +
      '<button type="button" class="chip" data-rp="chart">📊 차트 상세</button>' +
      '<button type="button" class="chip" data-rp="company">🏢 기업분석</button>' +
      '</div>';
  }

  function rpTopHtml(code) {
    var uni = rpUniverse();
    var chips = RP_QUICK.map(function (p) {
      var hit = null;
      uni.forEach(function (a) { if (!hit && a.code === p[0]) hit = a; });
      if (!hit) return '';
      return '<button type="button" class="chip' + (String(code) === p[0] ? ' on' : '') +
        '" data-rp-pick="' + escHtml(hit.code) + '">' + escHtml(p[1]) + '</button>';
    }).join('');
    return '<div class="rp-top">' +
      '<div class="rp-search-wrap">' +
      '<input id="reportQuery" type="search" class="rp-search" autocomplete="off" spellcheck="false"' +
      ' aria-label="종목명·종목코드 검색" placeholder="종목명 · 코드 (예: 삼성전자, 005930, NVDA, KODEX 200)" />' +
      '<div id="rpSuggest" class="rp-suggest" hidden></div>' +
      '</div>' +
      '<div class="rp-quick">' + chips +
      '<span class="rp-uni">국내 350 · 미국 15 · ETF 1,194 검색</span></div>' +
      '</div>';
  }

  function rpSuggestRender(q) {
    var box = $('#rpSuggest');
    if (!box) return;
    var list = reportSuggest(q);
    if (!list.length) {
      box.innerHTML = '<div class="rp-sug-none">검색 결과가 없습니다. 종목명 또는 6자리 코드로 입력해 주세요.</div>';
      box.hidden = false;
      return;
    }
    box.innerHTML = list.map(function (a) {
      var label = a.etf ? 'ETF' : (a.market === 'US' ? 'US' : (a.krx || '국내'));
      return '<button type="button" class="rp-sug" data-rp-pick="' + escHtml(a.code) + '">' +
        '<span class="rp-sug-name">' + escHtml(a.name) + '</span>' +
        '<span class="rp-sug-meta">' + escHtml(a.code) + ' · ' + escHtml(label) + '</span>' +
        (a.price ? '<b class="' + cls(a.chg) + '">' + rpMoney(a.price, a.market === 'US' ? 'USD' : 'KRW') + '</b>' : '') +
        '</button>';
    }).join('');
    box.hidden = false;
    $$('#rpSuggest [data-rp-pick]').forEach(function (b) {
      b.addEventListener('click', function () { rpPick(b.getAttribute('data-rp-pick')); });
    });
  }

  function rpPick(code) {
    code = String(code || '');
    if (!code) return;
    STATE.reportCode = code;
    STATE.target = { type: 'stock', key: code };
    var box = $('#rpSuggest');
    if (box) { box.hidden = true; box.innerHTML = ''; }
    renderReportTab();
    pushHistory();
  }

  function rpCopyText(ctx) {
    var o = ctx.o, cur = ctx.cur, comp = ctx.comp;
    var lines = [];
    lines.push('[종합 투자 리포트] ' + o.name + ' (' + o.code + ')');
    lines.push('현재가 ' + rpMoney(o.close, cur.currency) + ' (' + pct(o.change_pct, 2) + ') · 기준 ' +
      (o.asof ? fmtDateTime(o.asof) : '—'));
    lines.push('종합 ' + (comp.score === null ? '—' : fmt(comp.score, 1) + '점') + ' · ' + ctx.opinion.label);
    lines.push('· 강점: ' + rpStrip(ctx.bullets.strength));
    lines.push('· 리스크: ' + rpStrip(ctx.bullets.risk));
    lines.push('· 지금 행동: ' + rpStrip(ctx.bullets.action));
    var lv = ctx.lv;
    var parts = [];
    [['손절', lv.stop], ['2차 매수', lv.entry2], ['1차 매수', lv.entry1], ['현재가', { price: o.close }],
      ['1차 목표', lv.target1], ['2차 목표', lv.target2]].forEach(function (p) {
      if (p[1] && p[1].price) parts.push(p[0] + ' ' + rpMoney(p[1].price, cur.currency));
    });
    if (parts.length) lines.push('· 가격: ' + parts.join(' / '));
    lines.push('· 축별: ' + comp.used.map(function (p) {
      return p.label + ' ' + fmt(p.score, 1) + '(' + p.pct + '%)';
    }).join(' · '));
    var bt = ctx.bt;
    if (bt) lines.push('· 1년 백테스트: 승률 ' + (bt.winRate === null ? '—' : fmt(bt.winRate, 0) + '%') +
      ' · 신호매매 ' + pct(bt.signalRet, 1) + ' vs 보유 ' + pct(bt.holdRet, 1));
    lines.push('※ 기술적 참고 자료이며 투자 자문이 아닙니다.');
    return lines.join('\n');
  }

  function rpFallbackCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      return true;
    } catch (e) { return false; }
  }

  function rpCopyHandled(text) {
    var done = function () { showToast('종합 리포트 요약을 복사했습니다'); };
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {
          if (rpFallbackCopy(text)) done(); else showToast('복사하지 못했습니다. 화면의 내용을 선택해 복사해 주세요.');
        });
        return;
      }
    } catch (e) {}
    if (rpFallbackCopy(text)) done();
    else showToast('복사하지 못했습니다. 화면의 내용을 선택해 복사해 주세요.');
  }

  function rpInstantHtml(code) {
    var meta = etfMeta(code);
    var rec = etfHistOf(code) || {};
    var loading = rec.status === 'loading' || !rec.status;
    var rows = [
      ['현재가', meta.price === undefined || meta.price === null ? '—' : rpMoney(meta.price, 'KRW')],
      ['등락률', meta.change_pct === undefined || meta.change_pct === null ? '—' : pct(meta.change_pct, 2)],
      ['NAV', meta.nav === undefined || meta.nav === null ? '—' : rpMoney(meta.nav, 'KRW')],
      ['NAV 괴리율', etfDevPlain(meta, 2)],
      ['설정액', meta.aum_krw ? capFmt(meta.aum_krw) + '원' : '—'],
      ['거래대금', meta.value_krw ? capFmt(meta.value_krw) + '원' : '—'],
      ['3개월 수익률', meta.return_3m === undefined || meta.return_3m === null ? '—' : pct(meta.return_3m, 2)],
      ['분류', meta.category || '국내 상장 ETF']
    ];
    var status = '';
    if (loading) {
      status = '<div class="rp-inst-state loading"><span class="loading-dot"></span>' +
        '<b>250봉 일봉을 불러와 리포트를 만드는 중입니다…</b><span>처음 조회는 1~2초, 같은 종목은 10분간 바로 열립니다.</span></div>';
    } else if (rec.status === 'err') {
      status = '<div class="rp-inst-state err"><b>일봉을 불러오지 못했습니다</b>' +
        '<span>' + escHtml(rec.err || '차트 서버가 응답하지 않습니다.') + '</span>' +
        '<button type="button" class="btn-primary" data-rpretry="' + escHtml(code) + '">↻ 다시 시도</button></div>';
    }
    return '<div class="card rp-hero tone-neutral rp-instant">' +
      '<div class="rp-hero-main"><div class="rp-ident">' +
      '<div class="rp-title"><b>' + escHtml(meta.name || code) + '</b><span class="rp-code">' + escHtml(code) + '</span>' + etfBadge() + '</div>' +
      '<div class="rp-badges"><span class="pill">ETF · ' + escHtml(meta.category || '국내') + '</span>' +
      '<span class="pill">일봉 250봉 즉석 조회</span></div>' +
      '<div class="rp-price"><b>' + (meta.price === undefined || meta.price === null ? '—' : rpMoney(meta.price, 'KRW')) + '</b>' +
      '<em class="chg ' + cls(meta.change_pct) + '">' + (meta.change_pct === undefined || meta.change_pct === null ? '—' : pct(meta.change_pct, 2)) + '</em></div>' +
      '</div></div>' +
      status +
      '<div class="rp-tiles rp-inst-tiles">' + rows.map(function (r) {
        return '<div class="rp-tile"><span>' + r[0] + '</span><b>' + r[1] + '</b></div>';
      }).join('') + '</div>' +
      '<div class="rp-foot-note">이 ETF는 수집 데이터에 일봉이 없어 고를 때마다 네이버 금융에서 250봉을 받아 차트·13대 기법·가격 자리를 계산합니다.</div>' +
      '</div>';
  }

  function reportDocHtml(cur) {
    var ctx = rpContext(cur);
    return rpHeroHtml(ctx) +
      rpHoldHtml(ctx) +
      '<div class="card rp-lane-card">' +
      '<div class="rp-sec-title">가격 전략 <span>손절 → 분할 매수 → 목표</span></div>' +
      rpLaneHtml(ctx) + rpKpiHtml(ctx) + '</div>' +
      '<div class="rp-diag-grid">' +
      rpChartCard(ctx) + rpSupplyCard(ctx) + rpFundaCard(ctx) + rpMarketCard(ctx) +
      '</div>' +
      rpActionsHtml() +
      foldNote('점수·가격 계산 기준',
        '종합 점수 = 차트 13대 기법 가중치 점수(주식 40% · ETF 50) + 수급(15) + 펀더멘털(20) + 컨센서스(15) + 시장 국면(10)을 ' +
        '자료가 있는 축만으로 다시 100%로 나눠 합산한 0~100점입니다(ETF는 펀더멘털·컨센서스 대신 거래대금·3개월 수익률·괴리율·설정액 30%). ' +
        '의견 구간은 75점 이상 적극 매수 · 62~74 분할 매수 · 45~61 중립·관망 · 32~44 비중 축소 · 32 미만 매도 주의입니다. ' +
        '가격 자리는 일봉의 지지·저항(이동평균·피봇·스윙 고저점·피보나치·ATR)으로 계산했고, 52주 위치는 최근 1년 고저 범위에서의 현재가 위치입니다. ' +
        '1년 백테스트는 13대 기법 62점 이상 매수·42점 이하 또는 -7% 손절 청산 규칙으로 과거 일봉을 돌린 결과이며 미래 수익을 보장하지 않습니다. ' +
        '본 리포트는 기술적 참고 자료로 투자 자문·권유가 아닙니다.');
  }

  function rpBind() {
    var input = $('#reportQuery');
    if (input) {
      input.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
          var list = reportSuggest(input.value);
          if (list.length) rpPick(list[0].code);
        }
      });
      input.addEventListener('input', function () { rpSuggestRender(input.value); });
      input.addEventListener('focus', function () { rpSuggestRender(input.value); });
    }
    if (input && input.addEventListener) {
      input.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') { var sb = $('#rpSuggest'); if (sb) sb.hidden = true; }
      });
    }
    if (!STATE.rpOutClose && typeof document !== 'undefined' && document.addEventListener) {
      STATE.rpOutClose = true;
      document.addEventListener('click', function (e) {
        var box = $('#rpSuggest');
        if (!box || box.hidden) return;
        var t = e.target;
        var inside = !!(t && t.closest && t.closest('.rp-search-wrap'));
        if (!inside) box.hidden = true;
      });
    }
    $$('#reportBody [data-rp-pick]').forEach(function (b) {
      b.addEventListener('click', function () { rpPick(b.getAttribute('data-rp-pick')); });
    });
    $$('#reportBody [data-rpretry]').forEach(function (b) {
      b.addEventListener('click', function () { loadEtfHistory(b.getAttribute('data-rpretry'), true); });
    });
    $$('#reportBody [data-fav]').forEach(function (b) {
      b.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        toggleFav(b.getAttribute('data-fav'));
      });
    });
    $$('#reportBody [data-rp]').forEach(function (b) {
      b.addEventListener('click', function () {
        var act = b.getAttribute('data-rp');
        if (act === 'print') { try { window.print(); } catch (e) {} return; }
        var code = rpCode();
        if (act === 'copy') {
          var cur = reportSeries(code);
          if (cur) rpCopyHandled(rpCopyText(rpContext(cur)));
          return;
        }
        if (act === 'chart') {
          if (code) { STATE.target = { type: 'stock', key: code }; STATE.reportCode = code; }
          switchTab('chart');
          return;
        }
        if (act === 'company') {
          STATE.companyQuery = code;
          var found = findCompany(code);
          STATE.company = (found && !found.__biz) ? found : null;
          STATE.companyBasic = null; STATE.companyMiss = '';
          if (!STATE.company) {
            var k = findKrx(code);
            if (k) STATE.companyBasic = k; else STATE.companyMiss = code;
          }
          switchTab('company');
        }
      });
    });
  }

  function renderReportTab() {
    var box = $('#reportBody');
    if (!box || !STATE.data) return;
    var code = rpCode();
    var top = rpTopHtml(code);
    var body = '';
    if (!code) {
      body = '<div class="note">종목을 찾지 못했습니다. 위 검색창에서 종목명이나 코드를 입력해 주세요.</div>';
    } else if (!stockByCode(code) && !etfStockOf(code) && etfByCode(code)) {
      if (!etfHistOf(code)) loadEtfHistory(code);
      body = rpInstantHtml(code);
    } else {
      var cur = reportSeries(code);
      body = cur ? reportDocHtml(cur) : '<div class="note">이 종목의 시세·일봉 자료가 없습니다.</div>';
    }
    box.innerHTML = top + body;
    rpBind();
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
        '<div class="hint">전 상장사 색인 기본 정보 · 가격은 수집 시점 스냅샷</div>' +
      '</div>' +
      '<div class="note">상세 리포트(재무·공시·차트)는 주요 상장사만 발행합니다. 이 종목은 기본 정보와 바로가기만 제공합니다.</div>' +
      '<div class="report-tools">' +
        '<a href="https://finance.naver.com/item/main.naver?code=' + k.code + '" target="_blank" rel="noopener">네이버 증권 (실시간 시세)</a>' +
        '<a href="https://dart.fss.or.kr/dsab007/main.do?option=corp&textCrpNm=' + encodeURIComponent(k.name || '') + '" target="_blank" rel="noopener">DART 전자공시</a>' +
        '<a href="https://m.stock.naver.com/domestic/stock/' + k.code + '/total" target="_blank" rel="noopener">네이버 증권(모바일)</a>' +
      '</div>' +
      dartLiveHtml(k) +
      '<div class="hint">공시까지 보려면 DART 인증키 입력 ' +
        '<button class="chip" data-dartopen="1">열기</button></div>' +
      '</div>';
  }

  /* ---------------------------------------------------------------- DART OpenAPI(선택) */
  function dartKeyStatus() {
    if (!STATE.dartKey) return '키 없음';
    var tail = STATE.dartKey.slice(-4);
    return '키 저장됨 (끝 ' + tail + ')';
  }

  function dartPanelHtml() {
    var hasKey = !!STATE.dartKey;
    return '<details class="card dart-panel" id="dartPanel"' + (STATE.dartOpen ? ' open' : '') + '>' +
      '<summary class="dart-summary">' +
        '<span class="dart-sum-title">국내 전 종목 실시간 DART 공시 연동 설정 <small>(선택)</small></span>' +
        (hasKey ? '<span class="pill dart-on">DART 연동됨 · 끝 ' + STATE.dartKey.slice(-4) + '</span>'
                : '<span class="hint">인증키를 넣으면 기업개황·공시를 바로 조회</span>') +
      '</summary>' +
      '<div class="dart-body">' +
        '<div class="hint">무료 인증키를 넣으면 이 브라우저에서 기업개황·최근 공시를 DART OpenAPI로 조회해 봅니다. ' +
          '키는 이 브라우저(localStorage)에만 저장되고 저장소나 다른 곳으로 전송되지 않으며, 요청은 opendart.fss.or.kr 로만 나갑니다. ' +
          '키가 없어도 수록 종목의 상세 리포트는 그대로 열립니다.</div>' +
        '<div class="dart-row">' +
          '<input id="dartKey" type="password" autocomplete="off" aria-label="DART OpenAPI 인증키" placeholder="DART 인증키(40자리)" value="' + (STATE.dartKey || '') + '" />' +
          '<button id="dartSave" class="btn-primary">저장</button>' +
          '<button id="dartClear" class="chip ghost"' + (hasKey ? '' : ' disabled') + '>삭제</button>' +
          '<span class="pill" id="dartStatus">' + dartKeyStatus() + '</span>' +
        '</div>' +
        '<details class="dart-guide">' +
          '<summary>1분 만에 무료 인증키 발급받는 법</summary>' +
          '<ol class="dart-steps">' +
            '<li><b>1단계</b> <a href="https://opendart.fss.or.kr/" target="_blank" rel="noopener">opendart.fss.or.kr</a> 접속 → 오른쪽 위 <b>[인증키 신청]</b> (회원가입 무료)</li>' +
            '<li><b>2단계</b> 신청서 작성 — 사용목적은 “개인 조회·학습”, 기관·기업은 해당 정보 입력 → 신청</li>' +
            '<li><b>3단계</b> 승인된 <b>40자리 인증키</b>를 복사해 아래 칸에 붙여넣고 [저장]</li>' +
          '</ol>' +
          '<div class="hint">보통 바로~1영업일 안에 승인되고, 승인 알림은 신청할 때 적은 메일로 옵니다.</div>' +
        '</details>' +
        '<div class="hint dart-cors">⚠️ GitHub Pages처럼 서버가 없는 정적 페이지에서 opendart.fss.or.kr 을 직접 호출하면 ' +
          '브라우저 보안(CORS) 때문에 차단될 수 있습니다. 그때는 인증키를 피클에게 알려 주시면 수집 스크립트가 대신 받아 ' +
          '리포트에 실어 드립니다(<code>python3 scripts/fetch_data.py --dart-key KEY</code> 또는 저장소 Secrets 의 <code>DART_API_KEY</code>). ' +
          '차단되어도 각 종목의 DART 전자공시 링크로 바로 이동할 수 있습니다.</div>' +
      '</div>' +
      '</details>';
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
    if (STATE.company && STATE.company.code) STATE.reportCode = String(STATE.company.code);
    var list = companyList();
    var quick = [
      ['삼성전자', '삼성전자'], ['SK하이닉스', 'SK하이닉스'], ['NAVER', 'NAVER'],
      ['NVDA', '엔비디아'], ['TSLA', '테슬라'], ['AAPL', '애플'], ['MSFT', '마이크로소프트']
    ];
    var quickChips = quick.filter(function (q) {
      return list.some(function (c) { return c.code === q[0] || c.name === q[0]; });
    }).map(function (q) {
      return '<button class="chip" data-company="' + q[0] + '">' + q[1] +
        (q[0] !== q[1] ? ' <small>' + q[0] + '</small>' : '') + '</button>';
    }).join('');

    var krxCount = krxItems().length;
    var html = '<div class="company-search">' +
      '<input id="companyQuery" type="search" aria-label="기업 검색" autocomplete="off" placeholder="종목명 · 티커(NVDA) · 한글 별칭(엔비디아) · 사업자등록번호" value="' +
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
      var miss = String(STATE.companyMiss);
      var tickerLike = /^[A-Za-z][A-Za-z0-9.\-]{0,6}$/.test(miss);
      var usCount = companyList().filter(function (c) { return c.market === 'US'; }).length;
      html += '<div class="note">“' + miss + '” 기업을 찾지 못했습니다. 종목명·코드로 다시 찾거나 사업자번호 10자리를 넣어 주세요.' +
        (tickerLike ? '<br>미국 상세 리포트 ' + usCount + '개사 · ' +
          '<a href="https://finance.yahoo.com/quote/' + encodeURIComponent(miss.toUpperCase()) + '" target="_blank" rel="noopener">' +
          'Yahoo Finance에서 ' + miss.toUpperCase() + ' 보기</a>' : '') + '</div>';
    } else {
      html += '<div class="note">상세 리포트 ' + list.length + '개사 · 전 상장사 ' + krxCount + '종목 검색.</div>';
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
      pushHistory();
    };
    if (input) {
      input.addEventListener('keydown', function (e) { if (e.key === 'Enter') run(); });
      input.addEventListener('input', function () {
        var box2 = $('#companySuggest');
        if (!box2) return;
        var sug = searchSuggest(input.value);
        box2.innerHTML = sug.length ? sug.map(function (c) {
          return '<button class="chip" data-suggest="' + c.code + '">' + c.name +
            (c.us ? ' <span class="badge ccy">US</span>' : '') +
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
            pushHistory();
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
        pushHistory();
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
    /* 미수록 국내 종목에서 「인증키 입력 열기」 → DART 설정 페널을 펼친다. */
    $$('[data-dartopen]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        STATE.dartOpen = true;
        renderCompany();
        var panel = $('#dartPanel');
        if (panel && panel.scrollIntoView) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });
    var dartPanelEl = $('#dartPanel');
    if (dartPanelEl && dartPanelEl.addEventListener) {
      dartPanelEl.addEventListener('toggle', function () { STATE.dartOpen = !!dartPanelEl.open; });
    }
    if ($('#printReport')) {
      $('#printReport').addEventListener('click', function () { window.print(); });
    }
  }

  function input_value(el) { return el ? String(el.value || '').trim() : ''; }

  /* ================================================================
     ⚡ 실시간(KIS) 연결 — Railway 실시간 서버
     · 상단 버튼 → 서버 주소 모달 → /health + /api/realtime/snapshot 테스트
     · 연결되면 장중 20초(장 마감 뒤 60초)마다 스냅샷을 받아 지수·단타·보유종목·수급에 덮어쓴다.
     · 서버가 없거나 실패하면 STATE.rt.px 를 비워 기존 market_data 값으로 그대로 돌아간다(원본은 건드리지 않는다).
     ================================================================ */
  var RT_LS = 'si-rt-url';
  var RT_POLL_OPEN = 20000;
  var RT_POLL_CLOSED = 60000;
  var _setT = (typeof setTimeout === 'function') ? setTimeout : null;
  var _clrT = (typeof clearTimeout === 'function') ? clearTimeout : null;

  function rtState() {
    if (!STATE.rt) {
      STATE.rt = { url: '', on: false, busy: false, last: null, at: '', px: {}, idx: {}, supply: {},
                   err: '', timer: 0, fails: 0, health: null, marketOpen: false };
    }
    return STATE.rt;
  }

  function rtNormUrl(v) {
    var s = String(v || '').trim().replace(/\s+/g, '');
    if (!s) return '';
    if (!/^https?:\/\//i.test(s)) s = 'https://' + s;
    return s.replace(/\/+$/, '');
  }

  function rtLoadUrl() {
    try { return rtNormUrl(localStorage.getItem(RT_LS) || ''); } catch (e) { return ''; }
  }

  function rtSaveUrl(url) {
    try {
      if (url) localStorage.setItem(RT_LS, url);
      else localStorage.removeItem(RT_LS);
    } catch (e) {}
  }

  function rtClock() {
    var d = new Date();
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  }

  /* 서버가 준 KST 시각(2026-12-04T10:12:33+09:00)에서 HH:MM:SS 만 꺼낸다. */
  function rtKstClock(stamp) {
    var m = /T(\d{2}:\d{2}:\d{2})/.exec(String(stamp || ''));
    return m ? m[1] : rtClock();
  }

  /* 지수·종목 실시간 값 조회 — 연결 전에는 늘 null 이라 기존 값이 그대로 쓰인다. */
  function rtOn() {
    return !!(STATE.rt && STATE.rt.on);
  }

  function rtVal(key) {
    var rt = STATE.rt;
    if (!rt || !rt.on || !rt.px) return null;
    return rt.px[key] || null;
  }

  function rtTag(key) {
    if (!rtVal(key)) return '';
    var rt = rtState();
    return '<span class="rt-tag" title="KIS 실시간 · ' + (rt.at || '') + ' 기준">실시간</span>';
  }

  /* ── 차트·리포트 현재가 실시간 반영 ──
     실시간 연결이 살아 있고 장중일 때만 표시 값(현재가·전일대비·등락률·오늘 봉)을 KIS 값으로 덮어쓴다.
     장 마감·미연결·실패면 null 이라 수집 데이터의 종가·일봉이 그대로 쓰인다. 원본 객체는 건드리지 않는다. */
  function rtLiveUi() {
    var rt = STATE.rt;
    return !!(rt && rt.on && rt.marketOpen);
  }

  function rtStockPx(code) {
    if (!rtLiveUi()) return null;
    var v = rtVal('stock:' + String(code || ''));
    if (!v || v.price === null || v.price === undefined || !isFinite(v.price)) return null;
    return v;
  }

  /* 수집 객체(o)의 현재가·전일대비·등락률만 실시간 값으로 바꾼 얕은 사본 — 점수·신호 계산은 원본 그대로 쓴다. */
  function rtDispObj(o) {
    var live = o ? rtStockPx(o.code) : null;
    if (!live) return o;
    var copy = {};
    Object.keys(o).forEach(function (k) { copy[k] = o[k]; });
    copy.close = live.price;
    if (live.change !== null && live.change !== undefined && isFinite(live.change)) copy.change = live.change;
    if (live.change_pct !== null && live.change_pct !== undefined && isFinite(live.change_pct)) copy.change_pct = live.change_pct;
    return copy;
  }

  /* 현재가 옆의 자그마한 LIVE 배지 — 정적 종가와 구분한다. */
  function rtLiveBadge(code) {
    if (!rtStockPx(code)) return '';
    var rt = rtState();
    return '<span class="rt-live-badge" title="KIS 실시간 현재가 · ' + escHtml(rt.at || '') + ' 기준">LIVE</span>';
  }

  /* 오늘(KST) 마지막 봉을 KIS 시·고·저·현재가로 덮어쓸 값 — 오늘 봉이 없으면(휴장·다음 날) null. */
  function rtTodayBar(cur) {
    var live = (cur && cur.kind === 'stock') ? rtStockPx(cur.code) : null;
    if (!live) return null;
    var c = (cur.obj || {}).candles || {};
    var n = (c.time || []).length;
    if (!n || !c.open) return null;
    if (String(kstDate(c.time[n - 1])) !== todayKstStr()) return null;
    var px = numOrNull(live.price);
    if (px === null) return null;
    var open = numOrNull(live.open), high = numOrNull(live.high), low = numOrNull(live.low);
    return {
      open: (open && open > 0) ? open : numOrNull(c.open[n - 1]),
      high: Math.max(px, high || 0),
      low: Math.min(px, (low && low > 0) ? low : px),
      close: px,
      volume: numOrNull(live.volume)
    };
  }

  function rtNote() {
    var rt = STATE.rt;
    if (!rt || !rt.on) return '';
    return '<div class="rt-note">🟢 <b>실시간 시세</b> ' + (rt.at || '') + ' 기준 · ' +
      (rt.marketOpen ? '장중 20초마다' : '장 마감 상태 · 60초마다') + ' 현재가·등락률을 다시 받습니다. ' +
      '수집 데이터(기준일)와 값이 다를 수 있습니다.</div>';
  }

  function rtEok(v) {
    if (v === null || v === undefined) return '—';
    return (v > 0 ? '+' : '') + fmt(v, 0) + '억';
  }

  /* 실시간으로 덮어쓴 값을 화면에 반영한다. 차트는 다시 그리지 않고 오늘 봉만 갈아 끼운다(확대·스크롤 유지). */
  function rtRerender() {
    if (!STATE.data) return;
    renderIndices();
    if (STATE.tab === 'daytrading') renderDayTrading();
    if (STATE.tab === 'portfolio' && rtFormSafe('#portfolioBody')) renderPortfolio();
    if (STATE.tab === 'chart') rtPatchChart();
    if (STATE.tab === 'report' && rtFormSafe('#reportBody')) renderReportTab();
    if (STATE.tab === 'reversal') renderRtLive();
    if (STATE.tab === 'decision') renderDecision();
  }

  /* 차트 탭 — 시리즈를 통째로 다시 그리지 않고 현재가 글자와 오늘 마지막 봉만 update 로 바꾼다. */
  function rtPatchChart() {
    var cur = (typeof currentSeries === 'function') ? currentSeries() : null;
    if (!cur || cur.kind !== 'stock') return;
    var live = rtStockPx(cur.code);
    if (!live) return;
    var box = $('#rtPxNow');
    if (box) {
      box.innerHTML = fmtPrice(live.price, cur.currency) +
        ' <em class="chg ' + cls(live.change_pct) + '">' + pct(live.change_pct) + '</em>' + rtLiveBadge(cur.code);
    }
    var refs = STATE.chartLive;
    if (!refs || String(refs.code) !== String(cur.code) || !refs.series) {
      /* 실시간 연결 전에 그린 차트면 오늘 봉을 실시간으로 맞추기 위해 한 번만 다시 그린다. */
      if (STATE.rtChartDrawnFor !== String(cur.code)) {
        STATE.rtChartDrawnFor = String(cur.code);
        renderChartTab();
      }
      return;
    }
    var bar = rtTodayBar(cur);
    if (!bar) return;
    try {
      refs.series.update({ time: refs.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close });
    } catch (e) { return; }
    var rd = $('#ohlcNow');
    if (rd) {
      var chg = refs.prevClose ? (bar.close / refs.prevClose - 1) * 100 : null;
      rd.textContent = refs.time + '  시 ' + fmt(bar.open, refs.digits) + ' · 고 ' + fmt(bar.high, refs.digits) +
        ' · 저 ' + fmt(bar.low, refs.digits) + ' · 종 ' + fmt(bar.close, refs.digits) + ' (' + pct(chg, 1) + ')' +
        (bar.volume !== null ? '  ·  거래량 ' + volText(bar.volume) : '') + '  ·  LIVE';
    }
  }

  /* 입력 중인 폼이 있으면 다시 그리지 않는다(타이핑이 날아가지 않게). */
  function rtFormSafe(sel) {
    var a = (typeof document !== 'undefined') ? document.activeElement : null;
    if (!a) return true;
    var tag = String(a.tagName || '').toUpperCase();
    if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') return true;
    var box = $(sel);
    return !(box && box.contains && box.contains(a));
  }

  function rtApply(json) {
    var rt = rtState();
    if (!json || typeof json !== 'object') return;
    var px = {};
    var idx = json.indices || {};
    Object.keys(idx).forEach(function (k) {
      var v = idx[k] || {};
      if (v.price === null || v.price === undefined) return;
      px['index:' + k] = v;
    });
    (json.stocks || []).forEach(function (s) {
      if (s && s.code && s.price !== null && s.price !== undefined) px['stock:' + String(s.code)] = s;
    });
    rt.last = json;
    rt.px = px;
    rt.idx = idx;
    rt.supply = json.supply || {};
    rt.marketOpen = !!json.market_open;
    rt.at = rtKstClock(json.server_time_kst);
    rt.err = '';
    rt.fails = 0;
    if (Object.keys(px).length) rt.on = true;   // 살아 있는 값을 받았으면 연결 상태로 본다
    rtPaint();
    rtRerender();
  }

  /* 지수·시황/단타/보유종목/수급에 실시간 값을 쓰기 위해 화면에 보여 줄 종목코드를 모은다(최대 30). */
  function rtCodes() {
    var out = [], seen = {};
    function add(code) {
      var c = String(code || '');
      if (!/^\d{6}$/.test(c) || seen[c]) return;
      seen[c] = 1;
      out.push(c);
    }
    (STATE.portfolio || []).forEach(function (h) { add(h.code); });
    var d = STATE.data || {};
    ((d.daytrading || {}).picks || []).forEach(function (p) { add(p.code); });
    return out.slice(0, 30);
  }

  function rtPaint() {
    var btn = $('#rtBtn');
    if (!btn) return;
    var rt = rtState();
    if (btn.classList && btn.classList.toggle) btn.classList.toggle('is-on', !!rt.on);
    var dot = btn.querySelector ? btn.querySelector('.rt-dot') : null;
    var lab = btn.querySelector ? btn.querySelector('.rt-label') : null;
    var tm = btn.querySelector ? btn.querySelector('.rt-time') : null;
    if (rt.on) {
      if (dot) dot.textContent = '🟢';
      if (lab) lab.textContent = '실시간';
      if (tm) { tm.textContent = '(' + (rt.at || rtClock()) + ')'; tm.hidden = false; }
      btn.setAttribute('aria-label', 'KIS 실시간 연결됨 ' + (rt.at || '') +
        (rt.marketOpen ? ' · 장중' : ' · 장 마감') + ' — 눌러서 설정');
      btn.title = 'KIS 실시간 연결됨 · ' + (rt.at || '') + (rt.marketOpen ? ' · 장중 20초 갱신' : ' · 장 마감 60초 갱신');
    } else {
      if (dot) dot.textContent = '⚡';
      if (lab) lab.textContent = '실시간 연결';
      if (tm) { tm.textContent = ''; tm.hidden = true; }
      btn.setAttribute('aria-label', 'KIS 실시간 연결 — 눌러서 서버 주소 입력');
      btn.title = rt.err ? ('실시간 연결 대기 · ' + rt.err) : 'KIS 실시간 시세 연결';
    }
  }

  function rtStatusHtml(h) {
    if (!h) return '';
    var rows = [
      ['서버', h.ok === false ? '⚠ 응답 이상' : '✅ 정상'],
      ['KIS 키', h.kis_configured ? '✅ 설정됨' : '⚠ 없음(환경변수 필요)'],
      ['접근토큰', h.token_valid ? '✅ 유효' : '· 대기(첫 호출 때 발급)'],
      ['장 상태', h.market_open ? '🟢 장중' : '⚪ 장 마감'],
      ['환경', (h.env || 'prod') + ' · 캐시 ' + (h.cache_ttl_sec || 20) + '초']
    ];
    return '<div class="rt-status-head">서버 상태 <b>' + escHtml(h.server_time_kst || '') + '</b></div>' +
      '<div class="rt-status-grid">' + rows.map(function (r) {
        return '<span>' + r[0] + '</span><b>' + r[1] + '</b>';
      }).join('') + '</div>';
  }

  function rtMsg(text, tone) {
    var el = $('#rtMsg');
    if (!el) return;
    el.className = 'rt-msg' + (tone ? ' ' + tone : '');
    el.innerHTML = text || '';
  }

  function rtOpenModal() {
    var m = $('#rtModal');
    if (!m) return;
    var rt = rtState();
    m.hidden = false;
    var btn = $('#rtBtn');
    if (btn) btn.setAttribute('aria-expanded', 'true');
    var inp = $('#rtUrl');
    if (inp) {
      inp.value = rt.url || '';
      try { inp.focus(); } catch (e) {}
    }
    var st = $('#rtStatus');
    if (st) {
      st.innerHTML = rtStatusHtml(rt.health);
      st.hidden = !rt.health;
    }
    if (rt.on) rtMsg('🟢 지금 연결되어 있습니다 · ' + (rt.at || '') + ' 기준', 'good');
    else if (rt.err) rtMsg('마지막 오류 · ' + escHtml(rt.err), 'bad');
    else rtMsg('');
  }

  function rtCloseModal() {
    var m = $('#rtModal');
    if (m) m.hidden = true;
    var btn = $('#rtBtn');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function rtSchedule(ms) {
    var rt = rtState();
    if (rt.timer && _clrT) { _clrT(rt.timer); rt.timer = 0; }
    if (!rt.on || !_setT) return;
    rt.timer = _setT(function () { rtPoll(); }, ms);
  }

  function rtStopTimer() {
    var rt = rtState();
    if (rt.timer && _clrT) _clrT(rt.timer);
    rt.timer = 0;
  }

  function rtStart() {
    var rt = rtState();
    rt.fails = 0;
    rtSchedule(rt.marketOpen ? RT_POLL_OPEN : RT_POLL_CLOSED);
  }

  function rtPoll() {
    var rt = rtState();
    if (!rt.on || !rt.url || rt.busy) return;
    if (typeof document !== 'undefined' && document.hidden) { rtSchedule(5000); return; }
    rt.busy = true;
    var codes = rtCodes();
    fetch(rt.url + '/api/realtime/snapshot?codes=' + encodeURIComponent(codes.join(',')), { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (json) {
        rt.busy = false;
        if (json && json.kis_configured === false) throw new Error('KIS 키 없음');
        rtApply(json);
        rtSchedule(rt.marketOpen ? RT_POLL_OPEN : RT_POLL_CLOSED);
      })
      .catch(function (e) {
        rt.busy = false;
        rt.fails = (rt.fails || 0) + 1;
        rt.err = String((e && e.message) || e);
        if (rt.fails >= 3) {
          rt.on = false;
          rt.px = {};
          STATE.rtChartDrawnFor = '';
          rtStopTimer();
          rtPaint();
          rtRerender();
          showToast('실시간 연결이 끊겨 수집 데이터로 표시합니다');
        } else {
          rtPaint();
          rtSchedule(30000);
        }
      });
  }

  function rtTestAndSave() {
    var rt = rtState();
    var url = rtNormUrl(($('#rtUrl') || {}).value);
    if (!url) { rtMsg('실시간 서버 주소를 넣어 주세요. 예: https://k0147.up.railway.app', 'bad'); return; }
    if (!/^https?:\/\//i.test(url)) { rtMsg('주소는 https:// 로 시작해야 합니다.', 'bad'); return; }
    var btn = $('#rtTest');
    if (btn) btn.disabled = true;
    rtMsg('확인 중… 서버 상태와 스냅샷을 보고 있습니다');
    var codes = rtCodes();
    fetch(url + '/health', { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('/health HTTP ' + r.status);
        return r.json();
      })
      .then(function (h) {
        rt.health = h;
        var st = $('#rtStatus');
        if (st) { st.innerHTML = rtStatusHtml(h); st.hidden = false; }
        if (h && h.ok === false) throw new Error('서버가 정상 상태가 아닙니다');
        return fetch(url + '/api/realtime/snapshot?codes=' + encodeURIComponent(codes.join(',')), { cache: 'no-store' })
          .then(function (r) {
            if (!r.ok) throw new Error('/api/realtime/snapshot HTTP ' + r.status);
            return r.json();
          });
      })
      .then(function (snap) {
        rt.url = url;
        rtSaveUrl(url);
        if (!snap || snap.ok === false) throw new Error('스냅샷 응답이 비어 있습니다');
        if (snap.kis_configured === false) {
          rt.on = false;
          rtStopTimer();
          rtPaint();
          rtMsg('서버는 연결됐지만 <b>KIS 키가 아직 없습니다</b>. Railway 환경변수에 ' +
            '<code>KIS_APP_KEY</code>·<code>KIS_APP_SECRET</code>을 넣고 재배포한 뒤 다시 테스트해 주세요.', 'warn');
          return;
        }
        rt.on = true;
        rtApply(snap);
        rtStart();
        var warn = ((snap.warnings || [])[0]) || '';
        rtMsg('✅ 연결됨 · ' + (rt.marketOpen ? '장중 20초마다' : '장 마감 상태(60초마다)') +
          ' 자동 갱신합니다' + (warn ? '<br><span class="rt-warn">참고: ' + escHtml(warn) + '</span>' : ''), 'good');
        showToast('실시간 시세 연결됨');
      })
      .catch(function (e) {
        rt.on = false;
        rtStopTimer();
        rt.px = {};
        rtPaint();
        rtRerender();
        rtMsg('연결하지 못했습니다 · ' + escHtml(String((e && e.message) || e)) +
          '<br>주소(<code>https://….up.railway.app</code>)와 Railway 로그를 확인해 주세요. ' +
          '배포 직후라면 서버가 뜰 때까지 1~2분 걸릴 수 있습니다.', 'bad');
      })
      .then(function () {
        var b = $('#rtTest');
        if (b) b.disabled = false;
      });
  }

  function rtDisconnect() {
    var rt = rtState();
    rt.on = false;
    STATE.rtChartDrawnFor = '';
    rt.last = null;
    rt.px = {};
    rt.idx = {};
    rt.supply = {};
    rt.at = '';
    rt.err = '';
    rt.url = '';
    rtSaveUrl('');
    rtStopTimer();
    var inp = $('#rtUrl');
    if (inp) inp.value = '';
    rtPaint();
    rtRerender();
    renderRtLive();
    rtMsg('연결을 해제했습니다. 이제 수집 데이터(기준일)로 표시합니다.', '');
    showToast('실시간 연결을 해제했습니다');
  }

  /* ⚡ 추세전환감지 맨 위 — 실시간 지수·수급 카드 */
  function renderRtLive() {
    var box = $('#trLive');
    if (!box) return;
    var rt = STATE.rt;
    if (!rt || !rt.on || !rt.idx || !Object.keys(rt.idx).length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    var ks = rt.idx.KOSPI || {}, kq = rt.idx.KOSDAQ || {};
    var sup = (rt.supply || {}).KOSPI || {};
    var prog = sup.program || {};
    box.hidden = false;
    box.innerHTML = '<article class="card rt-live-card">' +
      '<div class="rt-live-head"><h3>🟢 실시간 지수·수급</h3>' +
        '<span class="rt-live-stamp">' + escHtml(rt.at || '') + ' · ' +
        (rt.marketOpen ? '장중 20초 갱신' : '장 마감 60초 갱신') + '</span></div>' +
      '<div class="rt-live-grid">' +
        '<div class="rt-live-cell"><span>코스피</span><b class="' + cls(ks.change_pct) + '">' +
          fmt(ks.price, 2) + '</b><small class="' + cls(ks.change_pct) + '">' + arrow(ks.change_pct) + ' ' +
          pct(ks.change_pct) + '</small></div>' +
        '<div class="rt-live-cell"><span>코스닥</span><b class="' + cls(kq.change_pct) + '">' +
          fmt(kq.price, 2) + '</b><small class="' + cls(kq.change_pct) + '">' + arrow(kq.change_pct) + ' ' +
          pct(kq.change_pct) + '</small></div>' +
        '<div class="rt-live-cell"><span>외국인 현물(코스피)</span><b class="' + cls(sup.foreign_eok) + '">' +
          rtEok(sup.foreign_eok) + '</b><small>기관 ' + rtEok(sup.institution_eok) + ' · 개인 ' + rtEok(sup.individual_eok) + '</small></div>' +
        '<div class="rt-live-cell"><span>프로그램 매매</span><b class="' + cls((prog.total_eok || 0)) + '">' +
          rtEok(prog.total_eok) + '</b><small>차익 ' + rtEok(prog.arb_eok) + ' · 비차익 ' + rtEok(prog.nonarb_eok) + '</small></div>' +
      '</div>' +
      '<p class="rt-live-foot">KIS 장중 가집계입니다 — 투자자별 수급은 하루 네 번, 프로그램은 당일 누계로 갱신되고 ' +
        '확정치는 장 마감 뒤에 나옵니다. 점수(경고/안전)는 위 카드의 1시간 주기 계산값 그대로입니다.</p>' +
      '</article>';
  }

  function bindRealtime() {
    var btn = $('#rtBtn');
    if (btn) {
      btn.addEventListener('click', function (e) {
        if (e && e.stopPropagation) e.stopPropagation();
        var m = $('#rtModal');
        if (m && m.hidden === false) rtCloseModal(); else rtOpenModal();
      });
    }
    var close = $('#rtClose');
    if (close) close.addEventListener('click', rtCloseModal);
    var modal = $('#rtModal');
    if (modal) {
      modal.addEventListener('click', function (e) {
        var t = e && e.target;
        if (t === modal) rtCloseModal();      // 바깥(어두운 배경)을 누르면 닫는다
      });
    }
    var test = $('#rtTest');
    if (test) test.addEventListener('click', rtTestAndSave);
    var off = $('#rtOff');
    if (off) off.addEventListener('click', rtDisconnect);
    var inp = $('#rtUrl');
    if (inp) {
      inp.addEventListener('keydown', function (e) {
        if (e && (e.key === 'Enter' || e.keyCode === 13)) rtTestAndSave();
      });
    }
    if (typeof document !== 'undefined' && document.addEventListener) {
      document.addEventListener('keydown', function (e) {
        if (!e || (e.key !== 'Escape' && e.key !== 'Esc')) return;
        var m = $('#rtModal');
        if (m && m.hidden === false) rtCloseModal();
      });
    }
    if (typeof document !== 'undefined' && document.addEventListener) {
      document.addEventListener('visibilitychange', function () {
        var rt = rtState();
        if (rt.on && !document.hidden) rtPoll();
      });
    }
  }

  /* 저장된 주소가 있으면 화면을 열 때 조용히 한 번 붙어 본다(실패해도 조용히 수집 데이터로). */
  function rtReconnect() {
    var rt = rtState();
    rt.url = rtLoadUrl();
    if (!rt.url) return;
    fetch(rt.url + '/health', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (h) {
        rt.health = h;
        if (!h || h.ok === false || h.kis_configured === false) throw new Error('KIS 키 없음');
        return fetch(rt.url + '/api/realtime/snapshot?codes=' + encodeURIComponent(rtCodes().join(',')), { cache: 'no-store' })
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
      })
      .then(function (snap) {
        rt.on = true;
        rtApply(snap);
        rtSchedule(3000);   // 데이터 로딩이 끝난 뒤 종목코드까지 담아 한 번 더 받는다
      })
      .catch(function (e) {
        rt.on = false;
        rt.err = String((e && e.message) || e);
        rtPaint();
      });
  }

  function initRealtime() {
    rtState().url = rtLoadUrl();
    bindRealtime();
    rtPaint();
    rtReconnect();
  }

  // 개발·자체 점검용 계산 함수 노출(화면 동작에는 영향 없음)
  if (typeof window !== 'undefined' && window) {
    window.__siCalc = { chart10Series: chart10Series, chart10Latest: chart10Latest, backtest10: backtest10,
      fmtStampKST: fmtStampKST, asOfStamp: asOfStamp,
      // 🪙 금·은 투자 — 렌더·차트 점검용
      renderMetals: renderMetals, drawMetalsChart: drawMetalsChart,
      metalsMode: function (m) { if (m) STATE.mtMode = m; return STATE.mtMode || 'both'; },
      metalsRange: function (r) { if (r) STATE.mtRange = r; return mtRangeKey(); },
      metalsSeries: function (m, r) { return mtSeriesFor(m || STATE.mtMode || 'both', r || mtRangeKey()); },
      // 💱 환율 투자 · 🏦 채권 투자 — 렌더·차트 점검용
      renderFxInvest: renderFxInvest, drawFxChart: drawFxChart, fxChartModel: fxChartModel,
      renderBondInvest: renderBondInvest, drawBdChart: drawBdChart, bdChartModel: bdChartModel,
      fxMode: function (m) { if (m) STATE.fxMode = m; return STATE.fxMode || 'usd'; },
      bdMode: function (m) { if (m) STATE.bdMode = m; return STATE.bdMode || 'rate'; },
      // ④ 실전 3종(매물대·상대강도·주봉 일치) 자체 점검용
      vpCalc: vpCalc, rsCalc: rsCalc, rsBenchOf: rsBenchOf, weekCalc: weekCalc, mtfBadge: mtfBadge,
      // ⚡ 추세전환감지 시점 판정 자체 점검용 — 오늘 행동 배지·툴팁 판정을 합성 데이터로 확인한다
      trActionNow: trActionNow, trHistTip: trHistTipHtml,
      // ⚡ 외국인 누적 순매수 추이 기간 전환 점검용
      trFlowPeriodRows: trFlowPeriodRows, trFlowAllRows: trFlowAllRows,
      // ⚡ 실시간(KIS) 연결 자체 점검용 — 스냅샷을 넣어 화면 반영·배지·복원을 확인한다
      rt: {
        state: function () { return rtState(); },
        apply: function (payload) { rtApply(payload); },
        disconnect: function () { rtDisconnect(); },
        codes: function () { return rtCodes(); },
        tab: function () { return STATE.tab; },
        open: function () { rtOpenModal(); },
        close: function () { rtCloseModal(); },
        val: function (key) { return rtVal(key); }
      },
      // 업종·테마 히트맵 자체 점검용(레이아웃 계산·색 단계·보기 전환)
      squarify: function (items, w, h) { return hmSquarify(items, w, h); },
      hmClass: hmClass,
      setSectorView: function (v) {
        if (v) { STATE.sectorView = v; STATE.sectorPick = null; renderSectors(); }
        return STATE.sectorView;
      } };
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
