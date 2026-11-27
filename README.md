# Stock Insight — 개인투자용 시장 분석 대시보드

국내외 주요 지수, 현물·선물 수급, 글로벌 유동성, 종목 스크리너, 차트 시그널을 한 화면에서 보는
정적(static) 대시보드입니다. 서버 없이 GitHub Pages 로 배포되고, GitHub Actions 가 평일 두 번
공개 데이터를 수집해 `data/market_data.json` 을 갱신합니다.

> ⚠️ 이 화면의 모든 수치와 시그널은 공개 시장 데이터를 기술적으로 계산한 **참고 자료**입니다.
> 투자 자문·권유가 아니며, 투자 판단과 그 결과의 책임은 투자자 본인에게 있습니다.

## 구성

```
stock-platform/
├── index.html                     # 5개 탭 대시보드 (지수·수급·유동성·스크리너·차트)
├── styles.css                     # 다크/라이트 테마, 반응형 레이아웃
├── app.js                         # 데이터 렌더링 + 지표 계산 + 차트
├── data/
│   └── market_data.json           # 수집 결과 (스크립트가 생성)
├── scripts/
│   ├── fetch_data.py              # 시장 데이터 수집기 (표준 라이브러리만 사용)
│   └── dev_render_check.py        # 개발용 렌더 점검 하네스 (배포물 아님)
├── requirements.txt               # 서드파티 패키지 없음 (stdlib only)
├── .github/workflows/
│   └── update-market-data.yml     # 평일 08:30 / 16:00 KST 자동 수집·커밋
└── README.md
```

## 5개 모듈

| 탭 | 내용 |
| --- | --- |
| **지수 분석** | 코스피·코스닥·S&P500·나스닥100·나스닥종합·필라델피아 반도체(SOX)의 최신 종가, 등락률, 5/20/60/120일 이평선 대비 위치(%), RSI(14), MACD, 추세 진단 |
| **수급** | 코스피·코스닥 개인/외국인/기관 **현물 순매수**(억원), 코스피200 **선물 순매수**(계약), 선물·현물 **베이시스**, 프로그램 매매(차익/비차익), 일별 수급 이력. 수집 한계를 화면에 함께 표기 |
| **유동성** | 미국 10년물 금리(`^TNX`), 달러/원(`KRW=X`), 달러인덱스(`DX-Y.NYB`), VIX, 금(GC=F), WTI(CL=F)의 값·등락·20거래일 변화, 유동성 온도(완화/중립/긴축) |
| **종목 발굴** | 국내 14 + 미국 14 = **28종목**의 현재가, 등락률, PER/PBR/배당수익률, 거래량 비율(당일÷20일 평균), RSI, MACD, 이평선 배열, 조건 필터(저평가·과매도·정배열·거래량 급증 등)와 정렬 |
| **차트·시그널** | 6개월 일봉 캔들 + 20/60일선 + 볼린저밴드 + RSI + MACD(3단 패널, 시간축 동기화), 지표 합산 **타이밍 스코어**(강한 매수/분할 매수/관망/분할 매도/매도), 20·60거래일 기준 지지·저항 참고 가격대 |

## 데이터 출처

| 출처 | 사용 항목 |
| --- | --- |
| Yahoo Finance chart API (`v8`) | 지수·종목 일봉(OHLCV), 글로벌 지표 시계열 |
| Yahoo Finance quote API (`v7`) | 미국 종목 PER·PBR·배당수익률·시가총액 |
| NAVER 주식 공개 API (`m.stock.naver.com/api`) | 국내 지수·종목 시세, 국내 PER/PBR/배당/52주 고저, 증권가 목표주가, 투자자별 순매수, 프로그램 매매, 코스피200 선물 |

**원칙**
- 어떤 값도 만들어내지 않습니다. 수집 실패 항목은 비우고 `meta.warnings` 에 남깁니다.
- 파생 값(이동평균, RSI, MACD, 볼린저밴드, 베이시스, 유동성 온도, 시그널)은 수집한 실제 시세로만 계산하며,
  산식과 한계를 `market_data.json` 과 화면에 함께 적습니다.
- 국내 종목의 대표 종가는 NAVER(국내 원천)를 쓰고, 일봉 지표·차트는 Yahoo 일봉으로 계산합니다
  (차이 발생 시 `close_source_note` 에 기록).

## 수집 기준과 한계

- 현물 수급은 NAVER 공개 API가 제공하는 **최신 확정 거래일** 값입니다(장 마감 후 확정, 단위 억원).
- 선물 수급은 코스피200 선물 투자자별 순매수 **계약수**입니다.
- 베이시스는 `선물 종가 − 코스피200 현물 종가` 의 단순 차이이며 이론가·조정 베이시스가 아닙니다.
- 선물 미결제약정, 투자자별 만기 구조, 장중 수급은 무료 공개 API로 제공되지 않아 수집하지 않습니다.
- 일별 수급 이력은 스크립트가 실행될 때마다 하루씩 누적됩니다(최대 120거래일 보관).

## 로컬 실행

```bash
cd stock-platform
python3 scripts/fetch_data.py            # data/market_data.json 생성 (네트워크 필요)
python3 -m http.server 8000              # 브라우저에서 http://localhost:8000
```

> `index.html` 을 파일로 직접 열면(`file://`) 브라우저 보안 정책으로 JSON 을 읽지 못합니다.
> 반드시 위처럼 로컬 서버로 열어 주세요.

필요 환경: Python 3.9+ (설치할 패키지 없음). 차트는 CDN(`lightweight-charts` 4.1.3)을 사용합니다.

## 자동 갱신 (GitHub Actions)

`.github/workflows/update-market-data.yml`

- **평일 08:30 KST** (장전) 과 **16:00 KST** (장후) 에 실행 — UTC 크론 `30 23 * * 0-4`, `0 7 * * 1-5`
- `workflow_dispatch` 로 수동 실행 가능
- `fetch_data.py` 실행 후 `data/market_data.json` 이 바뀌면 `github-actions[bot]` 이름으로 커밋·푸시
- 저장소 설정에서 **Settings → Actions → General → Workflow permissions** 가
  *Read and write permissions* 여야 푸시가 됩니다(워크플로우에 `permissions: contents: write` 선언됨).

## 배포 (GitHub Pages)

1. 이 폴더의 내용을 저장소 **루트**에 푸시 (Public 저장소 — 무료 플랜 Pages 조건)
2. **Settings → Pages → Source: Deploy from a branch → `main` / `(root)`**
3. 잠시 뒤 `https://<사용자>.github.io/<저장소>/` 로 접속

## 개발용 점검

```bash
python3 scripts/dev_render_check.py   # app.js 렌더 경로를 스텁 DOM 에서 실행해 오류 검사
```

## 면책

본 프로젝트는 개인 학습·참고용입니다. 데이터 제공처의 지연·오류·정책 변경으로 값이 달라질 수 있고,
기술적 지표 기반 시그널은 미래 수익을 보장하지 않습니다. 투자 판단과 책임은 투자자 본인에게 있습니다.
