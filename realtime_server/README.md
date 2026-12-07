# Stock Insight 실시간 서버 (KIS Open API + FastAPI)

정적 대시보드(`https://kbman0147.github.io/k0147/`)는 5분~1시간 단위로 수집한
`data/market_data.json` 을 씁니다. 이 서버는 **장중 20초마다** 한국투자증권 Open API(KIS)에서
코스피·코스닥 지수, 투자자별·프로그램 수급, 요청 종목의 현재가·등락률·거래대금·체결강도를 받아
JSON 으로 돌려줍니다. 화면은 위쪽 **⚡ 실시간 연결** 버튼에 이 서버 주소를 넣으면 켜지고,
서버가 없거나 오류가 나면 기존 수집 데이터로 그대로 돌아갑니다(화면이 깨지지 않습니다).

- 키는 **환경변수로만** 받습니다. 코드에 앱키/시크릿을 넣지 마세요.
- KIS 개별 호출이 실패해도 **500 을 내지 않고** 부분 결과 + `warnings` 로 응답합니다.
- 인메모리 TTL 캐시(기본 20초)로 KIS 초당 20건 제한을 지킵니다.

---

## 1. 준비 (2분)

1. [KIS Developers](https://apiportal.koreainvestment.com/) 에서 **앱키(App Key)** 와 **앱시크릿(App Secret)** 을 발급합니다.
   - 실전투자 계정이면 그대로 `KIS_ENV=prod`.
   - 모의투자 계정이면 `KIS_ENV=vps` (모의 도메인). 단, 아래 4번의 시세분석 TR 일부는 모의투자에서 지원되지 않아 `warnings` 로 표시됩니다.
2. 이 저장소(`kbman0147/k0147`)가 Railway 에 연결되어 있어야 합니다(GitHub 계정으로 로그인).

## 2. Railway 에 올리기 (3분)

1. Railway → **New Project → Deploy from GitHub repo** → `kbman0147/k0147` 선택
2. 서비스 → **Settings**
   - **Root Directory**: `realtime_server`  ← 이 폴더를 루트로 지정
   - **Build**: Dockerfile 자동 인식(`railway.toml` 의 `DOCKERFILE` 설정)
   - **Replicas**: **1** 로 유지 (아래 4번 참고)
3. **Variables** 탭에 아래를 넣습니다.

   | 변수 | 필수 | 값 예시 | 설명 |
   |---|---|---|---|
   | `KIS_APP_KEY` | ✅ | `PSxxxxxxxxxxxxxxxx` | KIS 앱키 |
   | `KIS_APP_SECRET` | ✅ | `xxxxxxxx...` | KIS 앱시크릿 |
   | `KIS_ENV` | | `prod` (기본) / `vps` | 실전/모의 도메인 |
   | `ALLOWED_ORIGINS` | | `https://kbman0147.github.io` | CORS 허용 주소. `*`(기본)면 어디서나 |
   | `CACHE_TTL_SEC` | | `20` | KIS 응답 캐시 초 |

4. **Deploy** → **Settings → Networking → Generate Domain** 으로 공개 주소를 만듭니다.
   예: `https://k0147-realtime-production.up.railway.app`

## 3. 동작 확인

```bash
# 1) 서버 상태 (토큰을 새로 발급하지 않는 가벼운 확인)
curl https://<발급받은-주소>/health
# {"ok":true,"kis_configured":true,"env":"prod","token_valid":true,
#  "market_open":true,"server_time_kst":"2026-12-04T10:12:33+09:00", ...}

# 2) 스냅샷 (종목코드는 최대 30개)
curl "https://<발급받은-주소>/api/realtime/snapshot?codes=005930,000660,035420"
```

`/health` 에서 `kis_configured:false` 면 환경변수가 서비스에 들어가지 않은 것입니다.
`warnings` 에 `장중이 아닙니다`·`모의투자 미지원` 같은 문구가 보이면 그 항목만 빠지고
나머지 값은 정상으로 옵니다.

## 4. 화면에서 켜기

1. `https://kbman0147.github.io/k0147/` 접속 → 상단 **⚡ 실시간 연결** 클릭
2. Railway 주소(`https://....up.railway.app`) 입력 → **연결 테스트 및 저장**
3. 성공하면 버튼이 **🟢 실시간 (HH:MM:SS)** 로 바뀌고, 장중에는 20초·장 마감 뒤에는 60초마다 자동 갱신됩니다.
   - 지수·시황의 코스피/코스닥 카드, 🎯 오늘의 종목 후보 12종목, 보유종목 현재가, ⚡ 추세전환감지의 실시간 수급 카드에 값이 덮어 씌워지고 `실시간` 배지가 붙습니다.
   - **연결 해제**를 누르면 즉시 기존 수집 데이터로 돌아갑니다.
   - 주소는 그 브라우저의 `localStorage`(`si-rt-url`)에만 저장됩니다.

## 5. API

| 경로 | 설명 |
|---|---|
| `GET /health` | `{ok, kis_configured, env, token_valid, market_open, server_time_kst}` |
| `GET /api/realtime/snapshot?codes=005930,...` | 지수 2개 + 시장별 투자자·프로그램 수급 + 종목 현재가(최대 30개) |
| `GET /api/etf/history/069500` | 국내 ETF 일봉 250~260봉 OHLCV — **KIS 앱키 없이** 동작(네이버 금융, 10분 캐시) |
| `GET /api/realtime/debug/investor?market=KOSPI` | (개발용) KIS 원본 응답 확인 |

### ETF 일봉 API (KIS 키 불필요)

국내 상장 ETF 1,194종 중 수집 데이터에 일봉이 없는 종목을 화면에서 바로 차트분석하기 위한 경로입니다.
네이버 금융 차트 XML을 서버가 대신 받아 오므로 브라우저 CORS 문제가 없고, 앱키도 필요 없습니다.

```bash
curl -s https://<서버주소>/api/etf/history/069500      # 숫자 6자리
curl -s https://<서버주소>/api/etf/history/0167A0      # 영문이 섞인 신형 코드도 조회
```

```json
{
  "ok": true, "code": "069500", "name": "KODEX 200", "market": "KR", "asset_type": "ETF",
  "timeframe": "day", "count": 260, "requested": 260,
  "first_date": "2025-11-14", "last_date": "2026-12-07",
  "bars": [{"date": "2026-12-07", "time": 1796601600, "open": 84000, "high": 84130,
            "low": 80450, "close": 81760, "volume": 21881788}],
  "source": "finance.naver.com (fchart XML)", "ttl_sec": 600, "cached": false
}
```

- 코드 형식이 아니면 `400 {ok:false, error:"BAD_CODE"}`, 네이버에 없는 코드면 `404 {ok:false, error:"NO_DATA"}`.
- 같은 코드는 10분(`ETF_CACHE_TTL_SEC`) 메모리 캐시로 즉시 응답하고, 봉 수는 `?count=30~600`으로 조절합니다(기본 260).
- 당일 봉은 장중이면 잠정치입니다.

응답 예시(축약):

```json
{
  "ok": true, "kis_configured": true, "market_open": true,
  "server_time_kst": "2026-12-04T10:12:33+09:00",
  "indices": {
    "KOSPI": {"price": 4021.35, "change": 12.4, "change_pct": 0.31,
              "value_eok": 84210.5, "adv": 512, "dec": 380, "adr": 1.35}
  },
  "supply": {
    "KOSPI": {"foreign_eok": -9888.0, "institution_eok": 4577.0, "individual_eok": 5210.0,
              "program": {"arb_eok": -120.0, "nonarb_eok": -12530.0, "total_eok": -12650.0}}
  },
  "stocks": [
    {"code": "005930", "price": 189400, "change": -11600, "change_pct": -5.77,
     "value_eok": 4210.5, "strength": 92.1}
  ],
  "warnings": []
}
```

## 6. 꼭 알아 둘 것

- **접근토큰은 하루 1회 발급**이 원칙이고, 재발급하면 이전 토큰이 무효가 됩니다.
  그래서 이 서버는 토큰을 메모리에 캐시하고 만료 10분 전에만 재발급합니다.
  **레플리카를 2개 이상으로 늘리면** 서로 토큰을 무효화해 401 이 반복될 수 있으니 **1개로 유지**하세요.
  (재배포로 프로세스가 새로 뜨면 토큰을 다시 발급합니다.)
- **수급은 실시간 체결 집계가 아닙니다.** KIS 시세분석의 투자자별 값은 장중 가집계(하루 네 번 갱신)이고,
  확정치는 장 마감 뒤에 나옵니다. 프로그램 매매(차익/비차익)는 `프로그램매매 투자자매매동향(당일)` 합계입니다.
- **모의투자(`KIS_ENV=vps`)에서는** 시세분석 TR(투자자·프로그램)이 지원되지 않을 수 있습니다.
  지수·종목 현재가는 조회됩니다.
- **공휴일은 반영하지 않습니다.** `market_open` 은 평일 09:00~15:30(KST) 기준입니다.
- 금액 단위: KIS 는 백만원으로 주므로 서버가 **억원**으로 환산해 `*_eok` 로 내려 줍니다.
- 초 단위 호가/체결을 주는 API 가 아니라 **20초 스냅샷**입니다. 단타 진입 전에는 HTS/MTS 호가를 다시 확인하세요.

## 7. 로컬 실행

```bash
cd realtime_server
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 키 없이도 뜹니다(스냅샷은 warnings 와 함께 빈 값)
uvicorn main:app --host 0.0.0.0 --port 8000
curl http://127.0.0.1:8000/health
```

키를 넣고 로컬에서 확인하려면:

```bash
export KIS_APP_KEY=... KIS_APP_SECRET=... KIS_ENV=prod
uvicorn main:app --host 0.0.0.0 --port 8000
```

## 8. 사용하는 KIS TR

| 용도 | TR ID | 경로 |
|---|---|---|
| 국내업종 현재지수(코스피 0001·코스닥 1001) | `FHPUP02100000` | `/uapi/domestic-stock/v1/quotations/inquire-index-price` |
| 주식현재가 시세(현재가·등락률·거래대금) | `FHKST01010100` | `/uapi/domestic-stock/v1/quotations/inquire-price` |
| 주식현재가 체결(체결강도) | `FHKST01010300` | `/uapi/domestic-stock/v1/quotations/inquire-ccnl` |
| 시장별 투자자매매동향(시세) | `FHPTJ04030000` | `/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market` |
| 프로그램매매 투자자매매동향(당일, 차익/비차익) | `HHPPG046600C1` | `/uapi/domestic-stock/v1/quotations/investor-program-trade-today` |
| 접근토큰 발급 | — | `POST /oauth2/tokenP` |
