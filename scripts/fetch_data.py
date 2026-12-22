#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
개인투자용 주식 분석 플랫폼 - 시장 데이터 수집기
================================================

외부 공개 데이터만 수집해 stock-platform/data/market_data.json 을 생성한다.

데이터 출처
-----------
1) Yahoo Finance v8 chart API      : 지수/종목 일봉 시세(시·고·저·종가·거래량), 글로벌 지표
2) Yahoo Finance v7 quote API      : 미국 종목 PER/PBR/배당수익률/시가총액 (crumb 쿠키 사용)
3) NAVER 주식 모바일 API           : 국내 지수·종목 시세, 국내 종목 PER/PBR/배당수익률,
                                     투자자별(개인/외국인/기관) 순매수, 프로그램 매매, 선물 수급,
                                     상장법인 목록(KOSPI·KOSDAQ)·업종 분류
   NAVER ETF 목록 API              : 국내 상장 ETF 전체 목록·현재가·등락률·NAV·설정액·거래대금
4) NAVER 증시자금동향(신형)         : 고객예탁금·신용잔고(신용거래융자) 일별 잔고
5) NAVER 일봉(siseJson)            : 코스피·코스닥 일봉 OHLCV — Yahoo 가 시·고·저를 비울 때 보완
6) 한국은행 ECOS OpenAPI           : M2 통화량(평잔, 원계열) 월별
7) CNBC quote API                  : 주요국 국채금리, 일부 해외지수의 당일 시·고·저 보완
8) DART OpenAPI(선택)              : 사용자 인증키를 넣었을 때만 기업개황·공시 원문 조회
9) NAVER 종목 뉴스 / Yahoo 검색 뉴스 : 상세 수록 68개 종목·ETF의 최근 뉴스 최대 3건
10) Yahoo quoteSummary calendarEvents : 실적 발표일·배당락일·배당 지급일(제공되지 않으면 비움)
11) NAVER 증권 업종·테마 랭킹 API   : 국내 업종 79개·테마 266개의 등락률·시총·상승/하락 종목수·주도주
                                     (지수·시황 탭의 업종·테마 히트맵 트리맵)
12) 한국은행 ECOS 817Y002 / FRED    : 국고채(10년) 금리 — 일별(최근 3년, ECOS)·월평균(2000-10~, FRED OECD)
13) FRED WTISPLC / Yahoo CL=F      : WTI 유가 — 월평균·일봉 (채권 탭 장기 시계열)
14) ECOS 901Y009                    : 소비자물가지수 총지수 → 전년동월비(%) 계산
15) KB증권 공개 투자자별 매매동향   : 코스피200 콜옵션·풋옵션 외국인 순매수(억원) — NAVER는 옵션 미제공,
                                      KRX 정보데이터시스템은 로그인 필수라 같은 집계의 KB 공개 페이지를 쓴다

원칙
----
* 어떤 값도 만들어내지 않는다. 수집에 실패한 항목은 None 또는 누락으로 두고 warnings 에 기록한다.
* 파생 값(이동평균, RSI, MACD, 볼린저밴드, 베이시스, 유동성 온도 등)은 수집한 실제 시세로만 계산하며
  계산 방식과 한계를 JSON 과 UI 에 함께 남긴다.
* 서드파티 패키지 없이 파이썬 표준 라이브러리만 사용한다(요구사항: Python 3.9+).

사용법
------
    python3 scripts/fetch_data.py                 # data/market_data.json 갱신
    python3 scripts/fetch_data.py --verbose       # 수집 로그 상세 출력
    python3 scripts/fetch_data.py --out /tmp/x.json
    python3 scripts/fetch_data.py --refresh-list  # 상장법인 목록(krx_list.json) 캐시 무시하고 재수집
    python3 scripts/fetch_data.py --dart-key KEY  # DART OpenAPI 키(없으면 환경변수 DART_API_KEY)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import html
import http.client
import http.cookiejar
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------------------
# 수집 대상 정의
# --------------------------------------------------------------------------------------

# 지수: (내부키, 표시이름, Yahoo 심볼, 시장구분, 지역표시, 통화)
# 지역(market) 순서가 UI 카드 그룹 순서가 된다: KR → US → EU → JP → CN → HK → IN
INDICES: Sequence[Dict[str, str]] = (
    {"key": "KOSPI", "name": "코스피", "symbol": "^KS11", "market": "KR", "region": "한국", "currency": "KRW"},
    {"key": "KOSDAQ", "name": "코스닥", "symbol": "^KQ11", "market": "KR", "region": "한국", "currency": "KRW"},
    {"key": "SP500", "name": "S&P 500", "symbol": "^GSPC", "market": "US", "region": "미국", "currency": "USD"},
    {"key": "NDX", "name": "나스닥 100", "symbol": "^NDX", "market": "US", "region": "미국", "currency": "USD"},
    {"key": "SOX", "name": "필라델피아 반도체", "symbol": "^SOX", "market": "US", "region": "미국", "currency": "USD"},
    {"key": "NASDAQ", "name": "나스닥 종합", "symbol": "^IXIC", "market": "US", "region": "미국", "currency": "USD"},
    {"key": "STOXX50E", "name": "유로스톡스 50", "symbol": "^STOXX50E", "market": "EU", "region": "유럽", "currency": "EUR"},
    {"key": "N225", "name": "닛케이 225", "symbol": "^N225", "market": "JP", "region": "일본", "currency": "JPY"},
    {"key": "SSEC", "name": "상하이종합", "symbol": "000001.SS", "market": "CN", "region": "중국", "currency": "CNY"},
    {"key": "HSI", "name": "항셍지수", "symbol": "^HSI", "market": "HK", "region": "홍콩", "currency": "HKD"},
    {"key": "NIFTY", "name": "니프티 50", "symbol": "^NSEI", "market": "IN", "region": "인도", "currency": "INR"},
)

# 유동성/리스크 지표: (내부키, 표시이름, Yahoo 심볼, 단위, 소수자릿수, 성격)
LIQUIDITY: Sequence[Dict[str, Any]] = (
    {"key": "US10Y", "name": "미국 10년물 국채금리", "symbol": "^TNX", "unit": "%", "digits": 3, "kind": "rate"},
    {"key": "USDKRW", "name": "달러/원 환율", "symbol": "KRW=X", "unit": "원", "digits": 2, "kind": "fx"},
    {"key": "DXY", "name": "달러 인덱스", "symbol": "DX-Y.NYB", "unit": "pt", "digits": 3, "kind": "fx"},
    {"key": "VIX", "name": "VIX(변동성)", "symbol": "^VIX", "unit": "pt", "digits": 2, "kind": "vol"},
    {"key": "GOLD", "name": "금(선물)", "symbol": "GC=F", "unit": "USD", "digits": 2, "kind": "commodity"},
    {"key": "WTI", "name": "WTI 유가(선물)", "symbol": "CL=F", "unit": "USD", "digits": 2, "kind": "commodity"},
)

# 주요 환율: (내부키, 표시이름, Yahoo 심볼, 단위, 소수자릿수, 표기 페어)
# ※ 달러 인덱스(DXY, DX-Y.NYB)는 2026-12-20 지수 탭 4단 Money Flow 1단계의 핵심 환율로 함께 싣는다.
FX: Sequence[Dict[str, Any]] = (
    {"key": "USDKRW", "name": "달러/원", "symbol": "KRW=X", "unit": "원", "digits": 2, "pair": "USD/KRW"},
    {"key": "USDJPY", "name": "달러/엔", "symbol": "JPY=X", "unit": "엔", "digits": 2, "pair": "USD/JPY"},
    {"key": "DXY", "name": "달러 인덱스", "symbol": "DX-Y.NYB", "unit": "pt", "digits": 2, "pair": "DXY"},
    {"key": "EURUSD", "name": "유로/달러", "symbol": "EURUSD=X", "unit": "달러", "digits": 4, "pair": "EUR/USD"},
    {"key": "USDCNY", "name": "달러/위안", "symbol": "CNY=X", "unit": "위안", "digits": 4, "pair": "USD/CNY"},
    {"key": "GBPUSD", "name": "파운드/달러", "symbol": "GBPUSD=X", "unit": "달러", "digits": 4, "pair": "GBP/USD"},
)

# 종목 유니버스: 상세 리포트 대상(국내 32 / 미국 14 = 46종목).
# krx 는 국내 시장구분(KOSPI/KOSDAQ)이며, 상세 수록 대상이 아닌 나머지 상장사는
# data/krx_list.json(전 상장법인 목록)으로 검색·기본정보를 제공한다.
STOCKS: Sequence[Dict[str, str]] = (
    # 국내 · 코스피
    {"code": "005930", "ticker": "005930.KS", "name": "삼성전자", "market": "KR", "krx": "KOSPI", "sector": "반도체"},
    {"code": "000660", "ticker": "000660.KS", "name": "SK하이닉스", "market": "KR", "krx": "KOSPI", "sector": "반도체"},
    {"code": "005380", "ticker": "005380.KS", "name": "현대차", "market": "KR", "krx": "KOSPI", "sector": "자동차"},
    {"code": "000270", "ticker": "000270.KS", "name": "기아", "market": "KR", "krx": "KOSPI", "sector": "자동차"},
    {"code": "105560", "ticker": "105560.KS", "name": "KB금융", "market": "KR", "krx": "KOSPI", "sector": "금융"},
    {"code": "035420", "ticker": "035420.KS", "name": "NAVER", "market": "KR", "krx": "KOSPI", "sector": "인터넷"},
    {"code": "035720", "ticker": "035720.KS", "name": "카카오", "market": "KR", "krx": "KOSPI", "sector": "인터넷"},
    {"code": "068270", "ticker": "068270.KS", "name": "셀트리온", "market": "KR", "krx": "KOSPI", "sector": "바이오"},
    {"code": "207940", "ticker": "207940.KS", "name": "삼성바이오로직스", "market": "KR", "krx": "KOSPI", "sector": "바이오"},
    {"code": "012450", "ticker": "012450.KS", "name": "한화에어로스페이스", "market": "KR", "krx": "KOSPI", "sector": "방산"},
    {"code": "329180", "ticker": "329180.KS", "name": "HD현대중공업", "market": "KR", "krx": "KOSPI", "sector": "조선"},
    {"code": "034020", "ticker": "034020.KS", "name": "두산에너빌리티", "market": "KR", "krx": "KOSPI", "sector": "기계"},
    {"code": "005490", "ticker": "005490.KS", "name": "POSCO홀딩스", "market": "KR", "krx": "KOSPI", "sector": "철강"},
    {"code": "006400", "ticker": "006400.KS", "name": "삼성SDI", "market": "KR", "krx": "KOSPI", "sector": "2차전지"},
    {"code": "373220", "ticker": "373220.KS", "name": "LG에너지솔루션", "market": "KR", "krx": "KOSPI", "sector": "2차전지"},
    {"code": "028260", "ticker": "028260.KS", "name": "삼성물산", "market": "KR", "krx": "KOSPI", "sector": "건설·상사"},
    {"code": "012330", "ticker": "012330.KS", "name": "현대모비스", "market": "KR", "krx": "KOSPI", "sector": "자동차부품"},
    {"code": "051910", "ticker": "051910.KS", "name": "LG화학", "market": "KR", "krx": "KOSPI", "sector": "화학"},
    {"code": "055550", "ticker": "055550.KS", "name": "신한지주", "market": "KR", "krx": "KOSPI", "sector": "금융"},
    {"code": "086790", "ticker": "086790.KS", "name": "하나금융지주", "market": "KR", "krx": "KOSPI", "sector": "금융"},
    {"code": "009150", "ticker": "009150.KS", "name": "삼성전기", "market": "KR", "krx": "KOSPI", "sector": "전자부품"},
    {"code": "066570", "ticker": "066570.KS", "name": "LG전자", "market": "KR", "krx": "KOSPI", "sector": "가전"},
    {"code": "096770", "ticker": "096770.KS", "name": "SK이노베이션", "market": "KR", "krx": "KOSPI", "sector": "정유"},
    {"code": "259960", "ticker": "259960.KS", "name": "크래프톤", "market": "KR", "krx": "KOSPI", "sector": "게임"},
    {"code": "352820", "ticker": "352820.KS", "name": "하이브", "market": "KR", "krx": "KOSPI", "sector": "엔터테인먼트"},
    {"code": "017670", "ticker": "017670.KS", "name": "SK텔레콤", "market": "KR", "krx": "KOSPI", "sector": "통신"},
    {"code": "033780", "ticker": "033780.KS", "name": "KT&G", "market": "KR", "krx": "KOSPI", "sector": "담배"},
    {"code": "090430", "ticker": "090430.KS", "name": "아모레퍼시픽", "market": "KR", "krx": "KOSPI", "sector": "화장품"},
    {"code": "018260", "ticker": "018260.KS", "name": "삼성에스디에스", "market": "KR", "krx": "KOSPI", "sector": "IT서비스"},
    # 국내 · 코스닥
    {"code": "247540", "ticker": "247540.KQ", "name": "에코프로비엠", "market": "KR", "krx": "KOSDAQ", "sector": "2차전지"},
    {"code": "196170", "ticker": "196170.KQ", "name": "알테오젠", "market": "KR", "krx": "KOSDAQ", "sector": "바이오"},
    {"code": "058470", "ticker": "058470.KQ", "name": "리노공업", "market": "KR", "krx": "KOSDAQ", "sector": "반도체부품"},
    {"code": "293490", "ticker": "293490.KQ", "name": "카카오게임즈", "market": "KR", "krx": "KOSDAQ", "sector": "게임"},
    # 미국
    {"code": "NVDA", "ticker": "NVDA", "name": "NVIDIA", "market": "US", "sector": "반도체"},
    {"code": "AAPL", "ticker": "AAPL", "name": "Apple", "market": "US", "sector": "하드웨어"},
    {"code": "MSFT", "ticker": "MSFT", "name": "Microsoft", "market": "US", "sector": "소프트웨어"},
    {"code": "TSLA", "ticker": "TSLA", "name": "Tesla", "market": "US", "sector": "자동차"},
    {"code": "AVGO", "ticker": "AVGO", "name": "Broadcom", "market": "US", "sector": "반도체"},
    {"code": "PLTR", "ticker": "PLTR", "name": "Palantir", "market": "US", "sector": "소프트웨어"},
    {"code": "GOOGL", "ticker": "GOOGL", "name": "Alphabet", "market": "US", "sector": "인터넷"},
    {"code": "AMZN", "ticker": "AMZN", "name": "Amazon", "market": "US", "sector": "커머스"},
    {"code": "META", "ticker": "META", "name": "Meta Platforms", "market": "US", "sector": "인터넷"},
    {"code": "AMD", "ticker": "AMD", "name": "AMD", "market": "US", "sector": "반도체"},
    {"code": "TSM", "ticker": "TSM", "name": "TSMC", "market": "US", "sector": "반도체"},
    {"code": "MU", "ticker": "MU", "name": "Micron", "market": "US", "sector": "반도체"},
    {"code": "NFLX", "ticker": "NFLX", "name": "Netflix", "market": "US", "sector": "미디어"},
    {"code": "JPM", "ticker": "JPM", "name": "JPMorgan Chase", "market": "US", "sector": "금융"},
    {"code": "SPCX", "ticker": "SPCX", "name": "SpaceX", "market": "US", "sector": "우주항공",
     "keywords": ["SPCX", "SpaceX", "스페이스X", "스페이스엑스", "스타링크"]},
)

# 미국 종목 검색용 한글 별칭(티커·영문명과 함께 검색된다).
# 보유종목·기업분석 검색은 공백·대소문자를 무시하므로 "알파벳 A"도 "알파벳A"와 같이 찾아진다.
US_ALIAS: Dict[str, Sequence[str]] = {
    "NVDA": ("엔비디아", "엔비디아코퍼레이션", "nvidia", "엔비디아주식"),
    "AAPL": ("애플", "애플컴퓨터", "애플주식", "apple"),
    "MSFT": ("마이크로소프트", "마소", "microsoft", "마이크로소프트코퍼레이션"),
    "TSLA": ("테슬라", "테슬라모터스", "tesla", "테슬라주식"),
    "AVGO": ("브로드컴", "아바고", "broadcom", "브로드컴주식"),
    "PLTR": ("팔란티어", "팔란티어테크놀로지스", "palantir", "팔란티어주식"),
    "GOOGL": ("구글", "알파벳", "알파벳A", "알파벳 A", "알파벳a", "구글A", "구글a",
              "google", "alphabet", "알파벳Inc", "구글클래스A"),
    "AMZN": ("아마존", "아마존닷컴", "amazon", "아마존주식"),
    "META": ("메타", "메타플랫폼", "메타플랫폼스", "페이스북", "인스타그램", "인스타",
             "facebook", "meta", "메타주식"),
    "AMD": ("에이엠디", "어드밴스드마이크로디바이시스", "amd", "에이엠디주식"),
    "TSM": ("티에스엠씨", "tsmc", "대만반도체", "타이완세미컨덕터"),
    "MU": ("마이크론", "마이크론테크놀로지", "micron", "마이크론주식"),
    "NFLX": ("넷플릭스", "netflix", "넷플릭스주식"),
    "JPM": ("제이피모건", "jp모건", "제피모건", "jp모간", "제이피모간체이스",
            "jpmorgan", "jpmorganchase"),
    "SPCX": ("스페이스X", "스페이스엑스", "스타링크", "spacex", "스페이스X주식"),
}

# 미국 종목 사업 요약(한국어). 공개 정보를 바탕으로 정리한 요약이며,
# 영문 원문(Yahoo Finance longBusinessSummary)은 report.profile.summary_en 에 함께 싣는다.
US_BIO_KO: Dict[str, str] = {
    "NVDA": "AI 데이터센터용 GPU와 네트워킹 장비·CUDA 소프트웨어를 함께 파는 AI 인프라 기업. 게임용 GPU에서 출발해 "
            "지금은 데이터센터 매출이 대부분을 차지합니다.",
    "AAPL": "아이폰·맥·아이패드 등 하드웨어와 앱스토어·구독 등 서비스 매출을 함께 내는 소비자 전자 기업. 자체 실리콘과 "
            "iOS 생태계, 대규모 자사주 매입이 특징입니다.",
    "MSFT": "윈도·오피스·애저(Azure) 클라우드 등 기업용 소프트웨어를 파는 기업. 코파일럿 등 생성형 AI 기능을 오피스와 "
            "클라우드에 붙여 매출을 늘리고 있습니다.",
    "TSLA": "전기차(모델 3·Y·사이버트럭)와 에너지 저장장치(ESS), 충전망을 운영하는 기업. 자율주행(FSD)·로보택시와 "
            "휴머노이드 로봇이 주가의 주요 변수입니다.",
    "AVGO": "네트워크·무선·광통신용 반도체와 인프라 소프트웨어(VMware)를 함께 파는 기업. AI 데이터센터용 맞춤형 "
            "ASIC·네트워킹 칩 매출이 빠르게 늘고 있습니다.",
    "PLTR": "정부·기업용 데이터 분석 플랫폼(고담·파운드리·AIP)을 구독으로 제공하는 소프트웨어 기업. 미국 정부·국방 "
            "계약과 상업 부문 확장이 실적을 이끕니다.",
    "GOOGL": "검색·유튜브 광고와 구글 클라우드, 안드로이드·플레이스토어를 운영하는 알파벳의 핵심 사업. 자체 AI 모델"
             "(제미나이)과 TPU 인프라가 투자 포인트입니다.",
    "AMZN": "북미·글로벌 이커머스와 AWS 클라우드, 광고 사업을 함께 운영하는 기업. 영업이익의 대부분은 AWS와 광고에서 "
            "나옵니다.",
    "META": "페이스북·인스타그램·왓츠앱의 광고 수익이 중심인 소셜 플랫폼 기업. AI 추천·광고 최적화와 메타 AI, "
            "스마트글래스가 투자 포인트입니다.",
    "AMD": "CPU(라이젠)·GPU(라데온)·데이터센터 가속기(인스팅트)를 설계하는 팹리스 반도체 기업. 데이터센터 AI 가속기 "
           "경쟁력이 주가의 핵심 변수입니다.",
    "TSM": "애플·엔비디아 등 팹리스 기업의 칩을 위탁 생산하는 세계 최대 파운드리. 3나노·2나노 선단 공정과 첨단 "
           "패키징(CoWoS)이 실적을 이끕니다.",
    "MU": "DRAM·NAND 메모리를 만드는 미국의 메모리 반도체 기업. HBM(고대역폭메모리) 공급 확대가 AI 사이클의 핵심 "
          "변수입니다.",
    "NFLX": "전 세계 구독형 동영상 스트리밍 서비스. 광고 요금제와 계정 공유 유료화, 라이브 스포츠·게임 확장이 성장 "
            "동력입니다.",
    "JPM": "미국 최대 은행 지주회사로 소매·투자은행·자산관리·카드 사업을 운영. 순이자이익과 투자은행 수수료, "
           "대손충당금이 실적을 좌우합니다(은행은 영업이익 항목을 공시하지 않아 —로 표시됩니다).",
    "SPCX": "팰컨 9·스타십 로켓과 스타링크 위성 인터넷으로 민간·정부 우주 수송과 통신망을 제공하는 우주항공 기업. "
            "2026년 나스닥에 상장해 상장 기간이 짧아, 200일선·1년 일봉처럼 긴 기간 지표는 봉이 쌓인 뒤에 계산됩니다"
            "(계산할 수 없는 값은 비우고 화면에 한계를 표시합니다).",
}

# 주요 ETF 상세 수록 대상 — 보유종목·차트에서 일반 종목과 똑같이 4축 정밀 차트·지지/저항·피보나치·
# 매수/매도 타이밍까지 계산한다. ETF 는 기업 실적이 없으므로 PER/PBR/매출/영업이익 등 밸류에이션
# 항목은 수집·추정하지 않고 비워 둔다(asset_type = 'ETF').
#   · 국내: 설정액(AUM)·거래대금 상위이면서 국내지수·레버리지/인버스·해외지수·테마·금리형을 고루 포함(15종)
#   · 미국: 한국 개인투자자가 가장 많이 찾는 대표 ETF(6종)
ETFS: Sequence[Dict[str, Any]] = (
    {"code": "069500", "ticker": "069500.KS", "name": "KODEX 200", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 국내지수", "asset_type": "ETF"},
    {"code": "102110", "ticker": "102110.KS", "name": "TIGER 200", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 국내지수", "asset_type": "ETF"},
    {"code": "229200", "ticker": "229200.KS", "name": "KODEX 코스닥150", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 국내지수", "asset_type": "ETF"},
    {"code": "122630", "ticker": "122630.KS", "name": "KODEX 레버리지", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 레버리지", "asset_type": "ETF"},
    {"code": "233740", "ticker": "233740.KS", "name": "KODEX 코스닥150레버리지", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 레버리지", "asset_type": "ETF"},
    {"code": "252670", "ticker": "252670.KS", "name": "KODEX 200선물인버스2X", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 인버스", "asset_type": "ETF"},
    {"code": "360750", "ticker": "360750.KS", "name": "TIGER 미국S&P500", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 해외지수", "asset_type": "ETF"},
    {"code": "379800", "ticker": "379800.KS", "name": "KODEX 미국S&P500", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 해외지수", "asset_type": "ETF"},
    {"code": "133690", "ticker": "133690.KS", "name": "TIGER 미국나스닥100", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 해외지수", "asset_type": "ETF"},
    {"code": "379810", "ticker": "379810.KS", "name": "KODEX 미국나스닥100", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 해외지수", "asset_type": "ETF"},
    {"code": "458730", "ticker": "458730.KS", "name": "TIGER 미국배당다우존스", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 해외배당", "asset_type": "ETF"},
    {"code": "396500", "ticker": "396500.KS", "name": "TIGER 반도체TOP10", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 테마(반도체)", "asset_type": "ETF"},
    {"code": "091160", "ticker": "091160.KS", "name": "KODEX 반도체", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 테마(반도체)", "asset_type": "ETF"},
    {"code": "488770", "ticker": "488770.KS", "name": "KODEX 머니마켓액티브", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 금리(MMF)", "asset_type": "ETF"},
    {"code": "459580", "ticker": "459580.KS", "name": "KODEX CD금리액티브(합성)", "market": "KR", "krx": "KOSPI",
     "sector": "ETF · 금리(CD)", "asset_type": "ETF"},
    {"code": "SPY", "ticker": "SPY", "name": "SPDR S&P 500", "market": "US",
     "sector": "ETF · 미국지수", "asset_type": "ETF",
     "keywords": ["SPY", "SPDR", "S&P500", "스파이", "에스피이", "미국S&P500"]},
    {"code": "QQQ", "ticker": "QQQ", "name": "Invesco QQQ", "market": "US",
     "sector": "ETF · 미국지수", "asset_type": "ETF",
     "keywords": ["QQQ", "Invesco", "나스닥100", "큐큐큐", "인베스코", "나스닥"]},
    {"code": "VOO", "ticker": "VOO", "name": "Vanguard S&P 500", "market": "US",
     "sector": "ETF · 미국지수", "asset_type": "ETF",
     "keywords": ["VOO", "Vanguard", "S&P500", "뱅가드", "브이오오"]},
    {"code": "SCHD", "ticker": "SCHD", "name": "Schwab US Dividend Equity", "market": "US",
     "sector": "ETF · 미국배당", "asset_type": "ETF",
     "keywords": ["SCHD", "Schwab", "배당", "슈드", "슈왑", "미국배당"]},
    {"code": "TLT", "ticker": "TLT", "name": "iShares 20+ Year Treasury", "market": "US",
     "sector": "ETF · 미국채권", "asset_type": "ETF",
     "keywords": ["TLT", "iShares", "미국채", "장기채", "티엘티", "아이셰어즈"]},
    {"code": "SMH", "ticker": "SMH", "name": "VanEck Semiconductor", "market": "US",
     "sector": "ETF · 미국반도체", "asset_type": "ETF",
     "keywords": ["SMH", "VanEck", "반도체", "필라델피아", "에스엠에이치", "밴에크"]},
    {"code": "TQQQ", "ticker": "TQQQ", "name": "ProShares UltraPro QQQ", "market": "US",
     "sector": "ETF · 미국레버리지", "asset_type": "ETF",
     "keywords": ["TQQQ", "ProShares", "프로셰어즈", "나스닥3배", "나스닥레버리지", "레버리지",
                  "티큐큐큐", "3배"]},
    {"code": "SOXL", "ticker": "SOXL", "name": "Direxion Semiconductor Bull 3X", "market": "US",
     "sector": "ETF · 미국레버리지", "asset_type": "ETF",
     "keywords": ["SOXL", "Direxion", "다이렉션", "반도체3배", "속슬", "속스엘",
                  "반도체레버리지", "필라델피아반도체3배"]},
)

# 상세 수록 대상 전체(주식 + ETF). ETF 는 asset_type 으로 구분한다.
# 국내 유니버스 — 매 실행마다 코스피·코스닥 시가총액 상위(보통주)를 새로 뽑는다.
#   수동 33종목은 여기에 자연히 포함되고, 처음 보는 종목도 시총 상위면 자동으로 들어온다.
KR_UNIVERSE_COUNT: Dict[str, int] = {"KOSPI": 200, "KOSDAQ": 150}
KR_UNIVERSE_NOTE = "코스피 시가총액 상위 200 · 코스닥 시가총액 상위 150(보통주, 우선주·스팩 제외)"
KR_REPORT_TOP = 120          # 기업분석 리포트(재무·공시)를 만드는 국내 종목 수(시총순)

UNIVERSE: Sequence[Dict[str, Any]] = tuple(STOCKS) + tuple(ETFS)


def set_universe(specs: Sequence[Dict[str, Any]]) -> None:
    """이번 실행의 수집 유니버스를 바꾼다(모듈 전역)."""
    global UNIVERSE
    UNIVERSE = tuple(specs)


def _is_preferred_share(name: str) -> bool:
    """우선주(삼성전자우·현대차2우B)인가 — 보통주만 유니버스에 넣는다."""
    return bool(re.search(r"우[BC]?$", str(name or "").strip()))


def build_kr_universe(industry_of: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """코스피 200 + 코스닥 150 종목 사양(spec)과 수집 메타를 만든다.

    시가총액 순위는 NAVER 증권 시세 목록(시가총액순)을 쓴다. 목록을 못 받으면
    정적 STOCKS 의 국내 33종목으로 되돌아간다(화면이 비지 않게).
    """
    static_kr = {s["code"]: s for s in STOCKS if s["market"] == "KR"}
    specs: List[Dict[str, Any]] = []
    seen: set = set()
    info: Dict[str, Any] = {"requested": dict(KR_UNIVERSE_COUNT), "picked": {}, "source": "NAVER 증권 시가총액순",
                            "note": KR_UNIVERSE_NOTE, "fallback": False}
    for market, want in KR_UNIVERSE_COUNT.items():
        rows = naver_market_list(market)
        if not rows:
            warn(f"{market} 시가총액 순위를 받지 못했습니다")
            continue
        n = 0
        for r in rows:
            code = str(r.get("itemCode") or "").strip()
            name = str(r.get("stockName") or "").strip()
            if not code or not name or code in seen:
                continue
            if (r.get("stockEndType") or "stock") != "stock":
                continue            # ETF·ETN·리츠 상장 상품 제외
            if _is_preferred_share(name) or "스팩" in name or "SPAC" in name.upper():
                continue            # 우선주·기업인수목적회사 제외
            spec = dict(static_kr.get(code) or {})
            spec.update({"code": code, "name": spec.get("name") or name,
                         "market": "KR", "krx": market,
                         "ticker": code + (".KS" if market == "KOSPI" else ".KQ")})
            if not spec.get("sector"):
                spec["sector"] = (industry_of or {}).get(code) or None
            spec["cap"] = num(r.get("marketValueRaw")) or 0
            spec["cap_rank"] = n + 1
            specs.append(spec)
            seen.add(code)
            n += 1
            if n >= want:
                break
        info["picked"][market] = n

    if not specs:                                  # 순위 API 실패 → 정적 목록으로 폴백
        info["fallback"] = True
        specs = [dict(s) for s in STOCKS if s["market"] == "KR"]
        info["picked"] = {"fallback": len(specs)}
        warn("국내 시가총액 순위를 받지 못해 기존 33종목으로 수집합니다")

    # 기업분석 리포트는 코스피·코스닥을 합친 시총 상위 KR_REPORT_TOP 종목만 만든다(파일 용량·첫 로딩 보호).
    kr_only = [sp for sp in specs if sp.get("market") == "KR"]
    kr_only.sort(key=lambda sp: -(sp.get("cap") or 0))
    report_codes_kr = {sp["code"] for sp in kr_only[:KR_REPORT_TOP]} | set(static_kr.keys())
    for sp in kr_only:
        sp["report"] = sp["code"] in report_codes_kr

    # 시총 상위에서 빠진 정적 종목이 있으면(순위 밖으로 밀림) 그래도 남긴다 — 화면·모의투자 기록 보호
    missing = [dict(s) for s in STOCKS if s["market"] == "KR" and s["code"] not in seen]
    if missing:
        specs.extend(missing)
        info["kept_extra"] = [s["name"] for s in missing]

    # 미국·ETF 는 정적 목록 그대로 붙인다.
    specs.extend(dict(s) for s in STOCKS if s["market"] == "US")
    specs.extend(dict(e) for e in ETFS)
    info["kr_count"] = sum(1 for s in specs if s["market"] == "KR")
    info["total"] = len(specs)
    return specs, info

# NAVER ETF 목록 API — 국내 상장 ETF 전체(종목코드·종목명·현재가·등락률·NAV·설정액·거래대금).
# 응답이 EUC-KR 이라 http_get 으로 받아 euc-kr 로 디코딩한다.
ETF_LIST_URL = "https://finance.naver.com/api/sise/etfItemList.nhn"

# NAVER ETF 탭 구분(etfTabCode) → 화면 분류명. 목록의 탭 번호를 그대로 옮긴 것이며,
# 네이버가 탭 구성을 바꾸면 이름만 달라질 뿐 수집 값에는 영향이 없다.
ETF_TAB_LABEL = {1: "국내지수", 2: "업종·테마", 3: "레버리지·인버스", 4: "해외", 5: "원자재",
                 6: "채권·금리", 7: "자산배분(혼합)"}

# ETF 브랜드 한글 표기(검색용). 운용사 영문 브랜드를 한글로 쳐도 찾을 수 있게 한다.
ETF_BRAND_ALIAS = (("KODEX", "코덱스"), ("TIGER", "타이거"), ("ARIRANG", "아리랑"), ("KBSTAR", "KB스타"),
                   ("HANARO", "하나로"), ("RISE", "라이즈"), ("PLUS", "플러스"), ("ACE", "에이스"),
                   ("SOL", "솔"), ("TIMEFOLIO", "타임폴리오"), ("KTOP", "케이탑"), ("WOORI", "우리"),
                   ("MIDAS", "마이다스"), ("HEROZ", "히어로즈"), ("MIGHTY", "마이티"), ("파워", "POWER"))

# 주요국 국채금리(시장 호가 — CNBC quote/Tradeweb)
BOND_YIELDS: Sequence[Dict[str, str]] = (
    {"key": "KR10Y", "country": "한국", "name": "국고채 10년", "tenor": "10년", "symbol": "KR10Y", "market": "KR"},
    {"key": "US2Y", "country": "미국", "name": "미 국채 2년", "tenor": "2년", "symbol": "US2Y", "market": "US"},
    {"key": "US10Y", "country": "미국", "name": "미 국채 10년", "tenor": "10년", "symbol": "US10Y", "market": "US"},
    {"key": "US30Y", "country": "미국", "name": "미 국채 30년", "tenor": "30년", "symbol": "US30Y", "market": "US"},
    {"key": "JP10Y", "country": "일본", "name": "일본 국채 10년(JGB)", "tenor": "10년", "symbol": "JP10Y", "market": "JP"},
    {"key": "DE10Y", "country": "독일", "name": "독일 국채 10년(Bund)", "tenor": "10년", "symbol": "DE10Y", "market": "DE"},
    {"key": "GB10Y", "country": "영국", "name": "영국 국채 10년(Gilt)", "tenor": "10년", "symbol": "GB10Y", "market": "GB"},
)

# 국채금리 임시 대체 소스(공식): 미국 재무부 일별 수익률곡선
TREASURY_XML = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
                "?data=daily_treasury_yield_curve&field_tdr_date_value_month={month}")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CANDLE_DAYS = 250          # 차트용 1년(약 250거래일) — MA200·장기 추세 계산용
HISTORY_KEEP = 260         # 수급 이력 보관 일수(외국인 누적 200거래일 추이를 이어 보려면 200 이상 필요)
FLOW_SERIES_DAYS = 200     # 누적 추이 그래프에 쓰는 최근 거래일 수(추세·유동성 카드 200일 버튼)
NEWS_LIMIT = 3             # 종목별 최근 뉴스 최대 건수
KST = dt.timezone(dt.timedelta(hours=9))

# 주요 증시 빅 이벤트 — 공식 발표 일정(연준 FOMC·미 노동통계국·미 노동부·한국은행)만 싣는다.
# 임의 추정 날짜를 만들지 않으며, 지난 일정도 기록으로 남겨 화면에서 "지난 일정"으로 접어 보여 준다.
MARKET_EVENTS: List[Dict[str, Any]] = [
    {"date": "2026-12-04", "time_kst": "22:30", "country": "US", "kind": "고용",
     "title": "미국 11월 고용보고서",
     "impact": "고용이 예상보다 강하면 금리 인하 기대가 줄어 성장주에 부담, 약하면 위험자산에 우호적입니다."},
    {"date": "2026-12-10", "time_kst": "04:00", "country": "US", "kind": "FOMC",
     "title": "미국 FOMC 금리 결정·점도표",
     "impact": "금리 결정과 점도표(향후 금리 전망)가 함께 나와 달러·미국 성장주 방향을 가릅니다."},
    {"date": "2026-12-10", "time_kst": "09:00", "country": "KR", "kind": "만기",
     "title": "한국 선물·옵션 동시만기일(네 마녀의 날)",
     "impact": "수급이 몰려 장중 변동성이 커지는 날입니다 — 추격 매수보다 관망이 안전합니다."},
    {"date": "2026-12-10", "time_kst": "22:30", "country": "US", "kind": "CPI",
     "title": "미국 11월 소비자물가지수(CPI)",
     "impact": "물가가 예상보다 높으면 금리 인하 기대가 후퇴해 지수 조정 위험이 커집니다."},
    {"date": "2027-01-13", "time_kst": "22:30", "country": "US", "kind": "CPI",
     "title": "미국 12월 소비자물가지수(CPI)",
     "impact": "연초 물가 흐름을 확인하는 지표 — 인하 시점 기대가 달러와 금리에 반영됩니다."},
    {"date": "2027-01-14", "time_kst": "10:00", "country": "KR", "kind": "금통위",
     "title": "한국은행 금통위 통화정책방향 회의",
     "impact": "기준금리 결정과 총재 기자회견 — 원/달러와 은행·성장주에 직접 영향입니다."},
    {"date": "2027-01-28", "time_kst": "04:00", "country": "US", "kind": "FOMC",
     "title": "미국 1월 FOMC 금리 결정",
     "impact": "연준의 첫 회의 — 금리 동결 여부와 향후 인하 시점 신호를 봅니다."},
    {"date": "2027-02-11", "time_kst": "22:30", "country": "US", "kind": "CPI",
     "title": "미국 1월 소비자물가지수(CPI)",
     "impact": "1월 물가로 올해 인하 경로를 가늠합니다."},
    {"date": "2027-02-25", "time_kst": "10:00", "country": "KR", "kind": "금통위",
     "title": "한국은행 2월 금통위",
     "impact": "국내 기준금리 결정 — 예금·대출 금리와 원화 자산에 영향입니다."},
]

VERBOSE = False
WARNINGS: List[str] = []


def log(msg: str) -> None:
    if VERBOSE:
        print(f"[fetch] {msg}", file=sys.stderr, flush=True)


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"[warn] {msg}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------------------

_TL = threading.local()
_YAHOO_CRUMB: Optional[str] = None
_CRUMB_LOCK = threading.Lock()


def _new_opener() -> urllib.request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [
        ("User-Agent", USER_AGENT),
        ("Accept", "application/json,text/plain,*/*"),
        ("Accept-Language", "ko-KR,ko;q=0.9,en;q=0.8"),
    ]
    return op


def _opener() -> urllib.request.OpenerDirector:
    """스레드별 opener. 병렬 수집(ThreadPoolExecutor)에서 쿠키·커넥션 상태가 섞이지 않게 한다."""
    op = getattr(_TL, "opener", None)
    if op is None:
        op = _new_opener()
        _TL.opener = op
    return op


def http_get(url: str, *, timeout: int = 25, retries: int = 3,
             headers: Optional[Dict[str, str]] = None) -> Optional[bytes]:
    """GET 요청. 실패 시 지수 백오프로 재시도하고, 끝내 실패하면 None."""
    last_err: Optional[BaseException] = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=headers or {})
        try:
            with _opener().open(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise urllib.error.HTTPError(url, resp.status, "bad status", resp.headers, None)
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            # 4xx 는 재시도해도 결과가 같다(404/409 등). 단 429 는 재시도.
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:  # noqa: PERF203
            last_err = e
        time.sleep(0.8 * (attempt + 1) + random.random() * 0.3)
    log(f"GET 실패 {url} :: {last_err}")
    return None


def get_json(url: str, **kw) -> Optional[Any]:
    raw = http_get(url, **kw)
    if raw is None:
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as e:
        log(f"JSON 파싱 실패 {url} :: {e}")
        return None


def yahoo_crumb() -> Optional[str]:
    """Yahoo quote API 용 crumb(쿠키 기반) 획득."""
    global _YAHOO_CRUMB
    if _YAHOO_CRUMB:
        return _YAHOO_CRUMB
    try:
        http_get("https://fc.yahoo.com", retries=1, timeout=10)  # 쿠키(A3) 발급용, 404 정상
    except Exception:  # pragma: no cover
        pass
    raw = http_get("https://query1.finance.yahoo.com/v1/test/getcrumb", retries=2, timeout=15)
    if raw:
        crumb = raw.decode("utf-8", "replace").strip()
        if crumb and "<" not in crumb and len(crumb) < 32:
            _YAHOO_CRUMB = crumb
            return crumb
    warn("Yahoo crumb 발급 실패 — 미국 종목 밸류에이션(PER/PBR/배당) 항목은 비게 됩니다.")
    return None


# --------------------------------------------------------------------------------------
# Yahoo Finance
# --------------------------------------------------------------------------------------

def yahoo_chart(symbol: str, rng: str = "1y", interval: str = "1d") -> Optional[Dict[str, Any]]:
    """일봉 시계열 수집. 실패 시 None."""
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(symbol)}?range={rng}&interval={interval}&includePrePost=false"
    )
    data = get_json(url)
    if not data or "chart" not in data:
        return None
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        log(f"chart 결과 없음 {symbol} :: {data.get('chart', {}).get('error')}")
        return None
    r = res[0]
    meta = r.get("meta") or {}
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    opens, highs, lows, closes, vols = (q.get(k) or [] for k in ("open", "high", "low", "close", "volume"))

    rows: Optional[List[Dict[str, Any]]] = None
    last_ts = int(ts[-1]) if ts else None
    rm_price = meta.get("regularMarketPrice")
    rm_time = meta.get("regularMarketTime")

    for idx in range(len(ts) - 1, -1, -1):
        c = closes[idx] if idx < len(closes) else None
        if c is None and idx == len(ts) - 1 and rm_price is not None and rm_time is not None:
            # 마지막 봉의 종가가 아직 비어 있으면(장 마감 직후 등) Yahoo 가 준 최신 체결가로 채운다.
            # 단, 봉 날짜와 최신 체결가 날짜가 같은 경우에만 — 다음 거래일 봉을 다른 날 값으로 표시하지 않는다.
            bar_day = dt.datetime.fromtimestamp(int(ts[idx]), dt.timezone.utc).date()
            rm_day = dt.datetime.fromtimestamp(int(rm_time), dt.timezone.utc).date()
            if bar_day == rm_day:
                c = rm_price
        if c is None:
            continue
        t = int(ts[idx])
        # Yahoo는 당일 봉의 시·고·저를 0.0 으로 주는 경우가 있어, 양수가 아닌 값은 종가로 대체한다.
        o = opens[idx] if idx < len(opens) and opens[idx] else c
        h = highs[idx] if idx < len(highs) and highs[idx] else c
        l = lows[idx] if idx < len(lows) and lows[idx] else c
        if h < l:
            h, l = l, h
        h = max(h, c, o)
        l = min(l, c, o)
        v = vols[idx] if idx < len(vols) and vols[idx] is not None else 0
        if rows is None:
            rows = []
        rows.append({"t": t, "o": float(o), "h": float(h), "l": float(l),
                     "c": float(c), "v": float(v)})

    if rows:
        rows.sort(key=lambda r: r["t"])
    if not rows:
        return None
    return {"meta": meta, "rows": rows, "last_ts": last_ts}


def yahoo_quotes(symbols: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """v7 quote(배치). 미국 종목 밸류에이션 지표용. 실패 시 빈 dict."""
    global _YAHOO_CRUMB
    out: Dict[str, Dict[str, Any]] = {}
    for attempt in range(2):
        crumb = yahoo_crumb()
        if not crumb:
            _YAHOO_CRUMB = None
            time.sleep(1.5 * (attempt + 1))
            continue
        # 한 번에 너무 많이 넣지 않도록 10개씩 나눠 호출
        for i in range(0, len(symbols), 10):
            chunk = symbols[i:i + 10]
            url = (
                "https://query1.finance.yahoo.com/v7/finance/quote?symbols="
                + urllib.parse.quote(",".join(chunk))
                + "&crumb=" + urllib.parse.quote(crumb)
            )
            data = get_json(url, retries=1)
            if not data:
                continue
            for q in (data.get("quoteResponse") or {}).get("result") or []:
                out[q.get("symbol")] = q
            time.sleep(0.25)
        if out:
            return out
        # crumb 만료·요청 한도(401·429)일 수 있으니 새 crumb 로 한 번 더 시도한다.
        _YAHOO_CRUMB = None
        time.sleep(1.5 * (attempt + 1))
    return out


# --------------------------------------------------------------------------------------
# 미국 기업분석 — SEC EDGAR 공시·XBRL 재무 + Yahoo quoteSummary(월가 목표주가·기업개요)
#
#   · SEC EDGAR 는 공식 공개 API(company_tickers·submissions·companyfacts)만 쓴다.
#     SEC 이용 규칙에 따라 User-Agent 에 연락처를 넣고 요청 간 0.15초 이상 띄운다.
#   · 재무 수치는 XBRL companyfacts 의 실제 공시값만 쓰고, 없는 항목은 None 으로 둔다(추정 금지).
#   · 월가 목표주가·투자의견은 Yahoo Finance quoteSummary(financialData·recommendationTrend) 값이다.
# --------------------------------------------------------------------------------------

SEC_USER_AGENT = "StockInsight/1.0 (semin0147@gmail.com)"   # SEC 요청 규칙: 연락처 포함 UA
SEC_REQUEST_INTERVAL = 0.15     # 초당 10회 이하 유지
SEC_FORMS = ("10-K", "10-K/A", "10-Q", "8-K", "20-F", "20-F/A", "6-K")
SEC_FORM_LABEL = {
    "10-K": "연차보고서", "10-K/A": "연차보고서(정정)", "10-Q": "분기보고서",
    "8-K": "수시공시", "20-F": "외국기업 연차보고서", "20-F/A": "외국기업 연차보고서(정정)",
    "6-K": "외국기업 수시공시",
}
# 8-K 항목(item) 코드 → 쉬운 한국어 설명
SEC_8K_ITEMS = {
    "1.01": "중요 계약 체결", "1.02": "계약 종료", "2.01": "자산 취득·처분", "2.02": "실적 발표",
    "2.03": "직접 재무채무 발생", "2.04": "채무 불이행", "2.05": "구조조정 비용", "3.01": "상장 요건 통지",
    "3.02": "미등록 주식 발행", "3.03": "주주권 변경", "4.01": "회계법인 변경", "4.02": "회계 오류 정정",
    "5.01": "지배권 변경", "5.02": "경영진·이사 변동", "5.03": "정관·회계연도 변경", "5.07": "주주총회 표결",
    "7.01": "공정공시", "8.01": "기타 중요 사항", "9.01": "재무제표·첨부",
}
# XBRL 태그 후보(우선순위 순). 실제 값이 가장 최근까지 보고된 태그를 채택한다.
SEC_REVENUE_TAGS = (
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "Revenues"),
    ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
    ("us-gaap", "SalesRevenueNet"),
    ("ifrs-full", "Revenue"),
    ("ifrs-full", "RevenueFromContractsWithCustomers"),
)
SEC_OP_TAGS = (("us-gaap", "OperatingIncomeLoss"), ("ifrs-full", "ProfitLossFromOperatingActivities"))
SEC_NET_TAGS = (("us-gaap", "NetIncomeLoss"), ("ifrs-full", "ProfitLoss"),
                ("ifrs-full", "ProfitLossAttributableToOwnersOfParent"))
SEC_EQUITY_TAGS = (("us-gaap", "StockholdersEquity"),
                   ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
                   ("ifrs-full", "Equity"), ("ifrs-full", "EquityAttributableToOwnersOfParent"))
SEC_ASSET_TAGS = (("us-gaap", "Assets"), ("ifrs-full", "Assets"))
SEC_LIAB_TAGS = (("us-gaap", "Liabilities"), ("ifrs-full", "Liabilities"))
SEC_FACT_CURRENCIES = ("USD", "EUR", "JPY", "CNY", "HKD", "TWD", "GBP")

_SEC_LOCK = threading.Lock()
_SEC_LAST = 0.0
_SEC_CIK: Dict[str, int] = {}
_SEC_CIK_LOCK = threading.Lock()


def sec_get(url: str, *, timeout: int = 45, retries: int = 3) -> Optional[bytes]:
    """SEC 요청. 연락처가 담긴 User-Agent 를 쓰고 요청 간 최소 간격을 지킨다."""
    global _SEC_LAST
    last_err: Optional[BaseException] = None
    for attempt in range(retries):
        with _SEC_LOCK:
            gap = SEC_REQUEST_INTERVAL - (time.monotonic() - _SEC_LAST)
            if gap > 0:
                time.sleep(gap)
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": SEC_USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                })
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = resp.read()
                _SEC_LAST = time.monotonic()
                return data
            except urllib.error.HTTPError as e:
                last_err = e
                _SEC_LAST = time.monotonic()
                if e.code not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:  # noqa: PERF203
                # IncompleteRead(연결이 끊긴 채 본문이 잘림)도 재시도 대상 — 2026-12-04 16:05 자동 수집이
                # SEC companyfacts 응답 절단으로 통째로 실패한 사례가 있어 예외 범위에 넣었다.
                last_err = e
                _SEC_LAST = time.monotonic()
        time.sleep(0.6 * (attempt + 1))
    warn(f"SEC 요청 실패 {url} :: {last_err}")
    return None


def sec_json(url: str, **kw) -> Optional[Any]:
    raw = sec_get(url, **kw)
    if raw is None:
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as e:
        log(f"SEC JSON 파싱 실패 {url} :: {e}")
        return None


def sec_cik_map() -> Dict[str, int]:
    """티커 → CIK(중앙 10자리) 매핑. SEC company_tickers.json 1회 조회 후 재사용."""
    global _SEC_CIK
    with _SEC_CIK_LOCK:
        if _SEC_CIK:
            return _SEC_CIK
        d = sec_json("https://www.sec.gov/files/company_tickers.json")
        out: Dict[str, int] = {}
        if isinstance(d, dict):
            for v in d.values():
                if isinstance(v, dict) and v.get("ticker") and v.get("cik_str") is not None:
                    try:
                        out[str(v["ticker"]).upper()] = int(v["cik_str"])
                    except (TypeError, ValueError):
                        continue
        if not out:
            warn("SEC 티커→CIK 매핑(company_tickers.json) 수집 실패 — 미국 기업 공시·재무가 비게 됩니다.")
        _SEC_CIK = out
        return out


def _sec_filing_title(form: str, items: str, desc: str) -> str:
    """공시 제목: 폼 유형 + (8-K 항목 설명) 또는 SEC 설명."""
    base = form + " " + SEC_FORM_LABEL.get(form, "공시")
    labels: List[str] = []
    for code in re.split(r"[,\s]+", str(items or "")):
        code = code.strip()
        if code in SEC_8K_ITEMS and SEC_8K_ITEMS[code] not in labels:
            labels.append(SEC_8K_ITEMS[code])
    if labels:
        return base + " · " + "·".join(labels[:2])
    d = re.sub(r"^FORM\s+", "", str(desc or "").strip(), flags=re.I)
    if d and d not in SEC_FORM_LABEL and d.upper() != form.upper():
        return base + " · " + d[:60]
    return base


def sec_recent_filings(cik: int, limit: int = 8) -> List[Dict[str, Any]]:
    """최근 10-K/10-Q/8-K/20-F/6-K 공시(최신순). SEC 원문 URL 포함."""
    d = sec_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    rec = ((d or {}).get("filings") or {}).get("recent") or {}
    forms = rec.get("form") or []
    accs = rec.get("accessionNumber") or []
    dates = rec.get("filingDate") or []
    reports = rec.get("reportDate") or []
    docs = rec.get("primaryDocument") or []
    descs = rec.get("primaryDocDescription") or []
    items = rec.get("items") or []
    out: List[Dict[str, Any]] = []
    for i, form in enumerate(forms):
        if form not in SEC_FORMS:
            continue
        acc = str(accs[i] if i < len(accs) else "")
        if not acc:
            continue
        acc_nodash = acc.replace("-", "")
        doc = str(docs[i]) if i < len(docs) and docs[i] else ""
        url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{doc}" if doc
               else f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/")
        item = str(items[i]) if i < len(items) and items[i] else ""
        desc = str(descs[i]) if i < len(descs) and descs[i] else ""
        out.append({
            "form": form,
            "form_label": SEC_FORM_LABEL.get(form, "공시"),
            "title": _sec_filing_title(form, item, desc),
            "filed": str(dates[i] if i < len(dates) else ""),
            "report_date": str(reports[i] if i < len(reports) else ""),
            "items": item,
            "accession": acc,
            "url": url,
        })
    # 8-K 수시공시가 밀려 정기보고서(10-K·10-Q·20-F)가 목록에서 사라지지 않도록 폼별 상한을 둔다.
    quota = {"10-K": 1, "10-K/A": 1, "10-Q": 3, "20-F": 1, "20-F/A": 1, "6-K": 2, "8-K": 3}
    picked: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    for e in out:
        k = e["form"]
        if counts.get(k, 0) >= quota.get(k, 1):
            continue
        counts[k] = counts.get(k, 0) + 1
        picked.append(e)
    picked.sort(key=lambda x: x.get("filed") or "", reverse=True)
    if len(picked) < limit:      # 상한에 걸리지 않은 나머지(8-K 등)로 빈자리를 채운다.
        chosen = {e["accession"] for e in picked}
        for e in out:
            if len(picked) >= limit:
                break
            if e["accession"] not in chosen:
                picked.append(e)
        picked.sort(key=lambda x: x.get("filed") or "", reverse=True)
    return picked[:limit]


def _sec_days(entry: Dict[str, Any]) -> Optional[int]:
    try:
        s = dt.date.fromisoformat(str(entry.get("start")))
        e = dt.date.fromisoformat(str(entry.get("end")))
    except (TypeError, ValueError):
        return None
    return (e - s).days


def _sec_unit(units: Dict[str, Any], prefer: Optional[str] = None) -> Optional[str]:
    for u in ((prefer,) if prefer else ()) + SEC_FACT_CURRENCIES:
        if u and units.get(u):
            return u
    for u, arr in units.items():
        if arr and "/" not in u:
            return u
    return None


def _sec_series(facts: Dict[str, Any], tags: Sequence[Tuple[str, str]], period: str,
                prefer_unit: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """태그 후보 중 '가장 최근까지 보고된' 시계열 하나를 고른다(없으면 None).

    period='annual' 은 10-K/20-F 의 1년(330~400일) 구간, 'quarter' 는 10-Q/6-K 의 분기(60~110일) 구간.
    """
    best: Optional[Dict[str, Any]] = None
    for tax, tag in tags:
        node = (facts.get(tax) or {}).get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units") or {}
        unit = _sec_unit(units, prefer_unit)
        if not unit:
            continue
        points: Dict[str, Dict[str, Any]] = {}
        for e in units.get(unit) or []:
            if not isinstance(e, dict) or not e.get("end"):
                continue
            days = _sec_days(e)
            form = str(e.get("form") or "")
            if period == "annual":
                if days is None or not (330 <= days <= 400) or not form.startswith(("10-K", "20-F")):
                    continue
            else:
                if days is None or not (60 <= days <= 110) or not form.startswith(("10-Q", "6-K")):
                    continue
            end = str(e["end"])
            prev = points.get(end)
            if prev is None or str(e.get("filed") or "") > str(prev.get("filed") or ""):
                points[end] = {"val": e.get("val"), "filed": e.get("filed"), "form": form}
        if not points:
            continue
        latest = max(points)
        if best is None or latest > best["latest"]:
            best = {"unit": unit, "points": points, "latest": latest, "tag": tag, "taxonomy": tax}
    return best


def _sec_instant(facts: Dict[str, Any], tags: Sequence[Tuple[str, str]],
                 prefer_unit: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """잔액 항목(자본·자산·부채)의 기말 시점 값 시계열."""
    best: Optional[Dict[str, Any]] = None
    for tax, tag in tags:
        node = (facts.get(tax) or {}).get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units") or {}
        unit = _sec_unit(units, prefer_unit)
        if not unit:
            continue
        points: Dict[str, Dict[str, Any]] = {}
        for e in units.get(unit) or []:
            if not isinstance(e, dict) or e.get("start") or not e.get("end"):
                continue
            end = str(e["end"])
            prev = points.get(end)
            if prev is None or str(e.get("filed") or "") > str(prev.get("filed") or ""):
                points[end] = {"val": e.get("val"), "filed": e.get("filed")}
        if not points:
            continue
        latest = max(points)
        if best is None or latest > best["latest"]:
            best = {"unit": unit, "points": points, "latest": latest, "tag": tag, "taxonomy": tax}
    return best


def _sec_value(series: Optional[Dict[str, Any]], end: str, tol_days: int = 25) -> Optional[float]:
    """같은 기말의 값. 정확히 없으면 tol 일 이내 가장 가까운 기간 값을 쓴다."""
    if not series:
        return None
    pts = series["points"]
    if end in pts and pts[end].get("val") is not None:
        return float(pts[end]["val"])
    try:
        d0 = dt.date.fromisoformat(end)
    except ValueError:
        return None
    best: Optional[Tuple[int, float]] = None
    for k, v in pts.items():
        if v.get("val") is None:
            continue
        try:
            gap = abs((dt.date.fromisoformat(k) - d0).days)
        except ValueError:
            continue
        if gap <= tol_days and (best is None or gap < best[0]):
            best = (gap, float(v["val"]))
    return best[1] if best else None


def _sec_shift_year(end: str, years: int = 1) -> str:
    try:
        d = dt.date.fromisoformat(end)
        return d.replace(year=d.year - years).isoformat()
    except ValueError:
        return ""


def sec_financials(facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """SEC XBRL companyfacts → 연간(최대 4기)·분기(최대 4기) 매출·영업이익·순이익·이익률·ROE·부채비율."""
    rev_a = _sec_series(facts, SEC_REVENUE_TAGS, "annual")
    if not rev_a:
        return None
    unit = rev_a.get("unit") or "USD"
    op_a = _sec_series(facts, SEC_OP_TAGS, "annual", unit)
    net_a = _sec_series(facts, SEC_NET_TAGS, "annual", unit)
    eq = _sec_instant(facts, SEC_EQUITY_TAGS, unit)
    li = _sec_instant(facts, SEC_LIAB_TAGS, unit)
    rev_q = _sec_series(facts, SEC_REVENUE_TAGS, "quarter", unit)
    op_q = _sec_series(facts, SEC_OP_TAGS, "quarter", unit)
    net_q = _sec_series(facts, SEC_NET_TAGS, "quarter", unit)

    def alt_points(tags: Sequence[Tuple[str, str]], period: str, u: str) -> Dict[str, Dict[str, Any]]:
        """같은 기간을 다른 매출 태그로만 공시한 해가 있으면 그 값을 보탠다(기간이 겹치지 않을 때만)."""
        out: Dict[str, Dict[str, Any]] = {}
        for tax, tag in tags:
            node = (facts.get(tax) or {}).get(tag)
            if not isinstance(node, dict):
                continue
            for e in (node.get("units") or {}).get(u) or []:
                if not isinstance(e, dict) or not e.get("end"):
                    continue
                days = _sec_days(e)
                if days is None:
                    continue
                form = str(e.get("form") or "")
                if period == "annual":
                    if not (330 <= days <= 400) or not form.startswith(("10-K", "20-F")):
                        continue
                elif not (60 <= days <= 110) or not form.startswith(("10-Q", "6-K")):
                    continue
                end = str(e["end"])
                prev = out.get(end)
                if prev is None or str(e.get("filed") or "") > str(prev.get("filed") or ""):
                    out[end] = {"val": e.get("val"), "filed": e.get("filed"), "form": form}
        return out

    def with_alt(series: Optional[Dict[str, Any]], period: str) -> Optional[Dict[str, Any]]:
        if not series:
            return series
        pts = alt_points(SEC_REVENUE_TAGS, period, series["unit"])
        pts.update(series["points"])      # 주 태그 값이 우선
        return dict(series, points=pts)

    rev_a = with_alt(rev_a, "annual") or rev_a
    rev_q = with_alt(rev_q, "quarter")

    def periods(rev: Optional[Dict[str, Any]], op: Optional[Dict[str, Any]],
                net: Optional[Dict[str, Any]], n: int, with_yoy: bool,
                max_age_days: int) -> List[Dict[str, Any]]:
        if not rev:
            return []
        today = dt.date.today()
        rows: List[Dict[str, Any]] = []
        ends: List[str] = []
        for end in sorted(rev["points"]):
            try:
                # 오래된 공시만 남은 경우(예: 분기 태그가 수년 전에서 끊긴 기업)는 최근 실적으로 쓰지 않는다.
                if (today - dt.date.fromisoformat(end)).days > max_age_days:
                    continue
            except ValueError:
                continue
            ends.append(end)
        for end in ends[-n:]:
            revenue = _sec_value(rev, end)
            if revenue is None:
                continue
            op_income = _sec_value(op, end)
            net_income = _sec_value(net, end)
            equity = _sec_value(eq, end, 40)
            liab = _sec_value(li, end, 40)
            row: Dict[str, Any] = {
                "label": end[:7].replace("-", "."),
                "key": end,
                "consensus": False,
                "revenue": revenue,
                "op_income": op_income,
                "net_income": net_income,
                "op_margin": rnd(op_income / revenue * 100, 2) if (op_income is not None and revenue) else None,
                "net_margin": rnd(net_income / revenue * 100, 2) if (net_income is not None and revenue) else None,
                "roe": rnd(net_income / equity * 100, 2) if (net_income is not None and equity) else None,
                "debt_ratio": rnd(liab / equity * 100, 2) if (liab is not None and equity) else None,
            }
            if with_yoy:
                prev_end = _sec_shift_year(end)
                ref_rev = _sec_value(rev, prev_end, 45) if prev_end else None
                ref_op = _sec_value(op, prev_end, 45) if prev_end else None
                row["revenue_yoy"] = pct(revenue, ref_rev) if ref_rev else None
                row["op_income_yoy"] = pct(op_income, ref_op) if (op_income is not None and ref_op) else None
            rows.append(row)
        return rows

    annual = periods(rev_a, op_a, net_a, 4, with_yoy=True, max_age_days=3000)
    quarter = periods(rev_q, op_q, net_q, 4, with_yoy=True, max_age_days=450)
    if not annual and not quarter:
        return None
    notes: List[str] = []
    if not quarter:
        notes.append("분기 재무는 이 기업의 최근 10-Q·6-K XBRL에 잡히지 않아 비어 있습니다.")
    if annual and all(p.get("op_income") is None for p in annual):
        notes.append("이 기업은 손익계산서에 영업이익(OperatingIncomeLoss)을 따로 공시하지 않아 "
                     "영업이익·영업이익률을 비웁니다(은행 등).")
    if quarter and len(quarter) < 4:
        notes.append("최근 10-Q 공시분만 보였습니다. 10-K에 포함된 4분기는 별도 분기 공시가 없어 표에 없습니다.")
    return {
        "annual": annual,
        "quarter": quarter,
        "unit": unit,
        "currency": unit,
        "basis": "SEC XBRL companyfacts(10-K·10-Q·20-F 원문 태그)",
        "fiscal_note": "라벨은 회계연도 기말(YYYY.MM)이며, 미국 기업은 12월 결산이 아닌 경우가 있습니다.",
        "notes": notes,
    }


# ---- Yahoo quoteSummary (목표주가·투자의견·기업개요·투자지표) ----

US_QS_MODULES = ("financialData,defaultKeyStatistics,recommendationTrend,assetProfile,price,summaryDetail,"
                 "calendarEvents")
US_OPINION_KO = {"strong_buy": "강력 매수", "buy": "매수", "hold": "중립", "sell": "축소",
                 "strong_sell": "매도", "underperform": "축소", "outperform": "매수", "none": "—"}


def yahoo_quote_summary(symbol: str, modules: str = US_QS_MODULES, attempts: int = 3) -> Optional[Dict[str, Any]]:
    """Yahoo quoteSummary(v10) — crumb 세션 재사용. 한도 응답이면 crumb 을 새로 받아 재시도한다."""
    global _YAHOO_CRUMB
    for attempt in range(attempts):
        crumb = yahoo_crumb()
        if not crumb:
            _YAHOO_CRUMB = None
            time.sleep(1.5 * (attempt + 1))
            continue
        url = (f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{urllib.parse.quote(symbol)}"
              f"?modules={modules}&crumb={urllib.parse.quote(crumb)}")
        d = get_json(url, retries=1, timeout=25)
        res = ((d or {}).get("quoteSummary") or {}).get("result") or []
        if res:
            return res[0]
        _YAHOO_CRUMB = None
        time.sleep(1.2 * (attempt + 1))
    return None


def _yraw(node: Any, key: str) -> Optional[float]:
    """Yahoo 응답의 {"raw": 값} 형태에서 숫자만 꺼낸다."""
    if not isinstance(node, dict):
        return None
    v = node.get(key)
    if isinstance(v, dict):
        v = v.get("raw")
    if isinstance(v, (int, float)):
        return float(v)
    return None


def us_consensus(qs: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """월가 애널리스트 컨센서스 — 평균·최고·최저 목표주가, 투자의견, 애널리스트 수, 의견 분포."""
    if not qs:
        return None
    fd = qs.get("financialData") or {}
    target = _yraw(fd, "targetMeanPrice")
    if target is None:
        return None
    mean = _yraw(fd, "recommendationMean")      # Yahoo: 1(강력매수)~5(매도)
    key = fd.get("recommendationKey")
    trend = ((qs.get("recommendationTrend") or {}).get("trend") or [])
    cur = next((t for t in trend if t.get("period") == "0m"), trend[0] if trend else {}) or {}
    counts = {k: cur.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}
    return {
        "target": rnd(target, 2),
        "target_high": rnd(_yraw(fd, "targetHighPrice"), 2),
        "target_low": rnd(_yraw(fd, "targetLowPrice"), 2),
        "target_median": rnd(_yraw(fd, "targetMedianPrice"), 2),
        "opinion": rnd(6 - mean, 2) if mean else None,       # 국내 표기(5점)로 환산
        "opinion_mean_raw": rnd(mean, 2),                    # Yahoo 원값(1이 가장 좋음)
        "opinion_key": key,
        "opinion_label": US_OPINION_KO.get(str(key or "none"), None),
        "analysts": int(_yraw(fd, "numberOfAnalystOpinions") or 0) or None,
        "counts": counts,
        "source": "Yahoo Finance quoteSummary(financialData·recommendationTrend)",
    }


def us_profile(qs: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """기업 개요·투자지표 — 업종, 사업 요약(영문 원문), ROE·성장률·부채·베타 등."""
    if not qs:
        return None
    ap = qs.get("assetProfile") or {}
    fd = qs.get("financialData") or {}
    sd = qs.get("summaryDetail") or {}
    ks = qs.get("defaultKeyStatistics") or {}
    pr = qs.get("price") or {}
    roe = _yraw(fd, "returnOnEquity")
    rev_g = _yraw(fd, "revenueGrowth")
    eq_g = _yraw(fd, "earningsGrowth")
    margin = _yraw(fd, "profitMargins")
    cur = pr.get("currency") or sd.get("currency")
    # 현금·차입금은 Yahoo 가 해당 기업의 보고통화로 준다. 달러(USD) 표시 기업이 아니면
    # 다른 통화 금액을 달러처럼 비교하지 않도록 비워 둔다(예: TSM 은 TWD 로 응답).
    usd_ok = str(cur or "").upper() == "USD"
    return {
        "sector": ap.get("sector"),
        "industry": ap.get("industry"),
        "country": ap.get("country"),
        "city": ap.get("city"),
        "website": ap.get("website"),
        "employees": ap.get("fullTimeEmployees"),
        "summary_en": (ap.get("longBusinessSummary") or "")[:1400] or None,
        "currency": cur,
        "roe": rnd(roe * 100, 2) if roe is not None else None,
        "revenue_growth": rnd(rev_g * 100, 2) if rev_g is not None else None,
        "earnings_growth": rnd(eq_g * 100, 2) if eq_g is not None else None,
        "profit_margin": rnd(margin * 100, 2) if margin is not None else None,
        "total_cash": _yraw(fd, "totalCash") if usd_ok else None,
        "total_debt": _yraw(fd, "totalDebt") if usd_ok else None,
        "debt_to_equity": rnd(_yraw(fd, "debtToEquity"), 2) if usd_ok else None,
        "beta": rnd(_yraw(sd, "beta") if _yraw(sd, "beta") is not None else _yraw(ks, "beta"), 2),
        "forward_pe": rnd(_yraw(ks, "forwardPE"), 2),
        "price_to_book": rnd(_yraw(ks, "priceToBook"), 2),
        "source": "Yahoo Finance quoteSummary(assetProfile·financialData·defaultKeyStatistics)",
    }


def collect_us_company(ticker: str) -> Dict[str, Any]:
    """미국 종목 1개의 SEC 공시·XBRL 재무 + Yahoo 컨센서스·기업개요·실적/배당 일정."""
    out: Dict[str, Any] = {"ticker": ticker, "cik": None, "entity_name": None,
                           "filings": [], "financials": None, "consensus": None, "profile": None,
                           "calendar": None}
    cik = sec_cik_map().get(ticker.upper())
    if cik:
        out["cik"] = cik
        out["filings"] = sec_recent_filings(cik, 8)
        facts = sec_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", timeout=90)
        if facts:
            out["entity_name"] = facts.get("entityName")
            out["financials"] = sec_financials(facts.get("facts") or {})
        else:
            warn(f"SEC XBRL companyfacts 수집 실패 {ticker}(CIK {cik})")
    else:
        warn(f"SEC CIK 를 찾지 못했습니다 {ticker} — 공시·재무 미수집")
    qs = yahoo_quote_summary(ticker)
    if not qs:
        warn(f"Yahoo quoteSummary 수집 실패 {ticker} — 월가 목표주가·기업개요가 비게 됩니다.")
    out["consensus"] = us_consensus(qs)
    out["profile"] = us_profile(qs)
    out["calendar"] = calendar_events(qs)
    return out


# --------------------------------------------------------------------------------------
# 종목별 최근 뉴스 · 실적/배당 일정
# --------------------------------------------------------------------------------------

def _clean_title(value: Any) -> str:
    """뉴스 제목의 HTML 엔티티(&quot; 등)와 제로폭 문자를 정리한다."""
    return html.unescape(str(value or "")).replace("\u200b", "").strip()


def _news_row(title: Any, source: Any, date: Optional[str], url: Any) -> Optional[Dict[str, Any]]:
    t = _clean_title(title)
    u = str(url or "").strip()
    if not t or not u.startswith("http"):
        return None
    return {"title": t, "source": str(source or "").strip() or "출처 미상",
            "date": date or None, "url": u}


def naver_stock_news(code: str, limit: int = NEWS_LIMIT) -> List[Dict[str, Any]]:
    """NAVER 종목 뉴스(모바일 API) — 종목코드로 최신 기사 최대 limit 건(제목·언론사·날짜·URL)."""
    d = naver_json(f"/news/stock/{code}")
    if not isinstance(d, list):
        return []
    rows: List[Dict[str, Any]] = []
    seen = set()
    for block in d:
        for it in ((block or {}).get("items") or []):
            stamp = str(it.get("datetime") or "")
            date = (f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}" if len(stamp) >= 8 and stamp[0:8].isdigit()
                    else None)
            row = _news_row(it.get("title") or it.get("titleFull"), it.get("officeName"),
                            date, it.get("mobileNewsUrl") or it.get("link"))
            if row and row["url"] not in seen:
                seen.add(row["url"])
                rows.append(row)
            if len(rows) >= limit:
                return rows
    return rows


def yahoo_stock_news(symbol: str, limit: int = NEWS_LIMIT) -> List[Dict[str, Any]]:
    """Yahoo Finance 검색 뉴스 — 관련 티커(relatedTickers)에 이 종목이 있는 기사를 우선한다."""
    q = urllib.parse.quote(symbol)
    d = get_json(f"https://query1.finance.yahoo.com/v1/finance/search"
                 f"?q={q}&newsCount={limit * 3}&quotesCount=0", retries=2, timeout=20)
    items = (d or {}).get("news") or []
    up = symbol.upper()
    hits: List[Dict[str, Any]] = []
    others: List[Dict[str, Any]] = []
    for it in items:
        if (it.get("type") or "STORY") != "STORY":
            continue
        ts = it.get("providerPublishTime")
        date = None
        if isinstance(ts, (int, float)) and ts > 0:
            date = dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(KST).date().isoformat()
        row = _news_row(it.get("title"), it.get("publisher"), date, it.get("link"))
        if not row:
            continue
        rel = [str(x).upper() for x in (it.get("relatedTickers") or [])]
        (hits if up in rel else others).append(row)
    out = hits[:limit]
    if len(out) < limit:      # 관련 표기가 있는 기사가 모자랄 때만 나머지로 채운다.
        out += others[:limit - len(out)]
    return out


def _fmt_date_node(node: Any) -> Optional[str]:
    """Yahoo 일정 노드({raw, fmt} 또는 그 목록)에서 YYYY-MM-DD 만 꺼낸다."""
    if isinstance(node, list):
        node = node[0] if node else None
    if not isinstance(node, dict):
        return None
    fmt = node.get("fmt")
    if isinstance(fmt, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", fmt):
        return fmt
    raw = node.get("raw")
    if isinstance(raw, (int, float)) and raw > 0:
        return dt.datetime.fromtimestamp(raw, dt.timezone.utc).astimezone(KST).date().isoformat()
    return None


def calendar_events(qs: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """실적 발표일·배당락일·배당 지급일 — Yahoo quoteSummary calendarEvents 값만 쓴다.

    네 항목이 모두 비어 있으면 None 을 돌려주고, 화면은 '일정 미제공'으로 표시한다(추정 금지).
    """
    ce = (qs or {}).get("calendarEvents")
    if not isinstance(ce, dict):
        return None
    earnings = ce.get("earnings") or {}
    ev = {
        "earnings_date": _fmt_date_node(earnings.get("earningsDate")),
        "earnings_estimate": bool(earnings.get("isEarningsDateEstimate")),
        "earnings_call_date": _fmt_date_node(earnings.get("earningsCallDate")),
        "ex_dividend_date": _fmt_date_node(ce.get("exDividendDate")),
        "dividend_date": _fmt_date_node(ce.get("dividendDate")),
        "source": "Yahoo Finance quoteSummary(calendarEvents)",
    }
    if not any(ev[k] for k in ("earnings_date", "earnings_call_date",
                               "ex_dividend_date", "dividend_date")):
        return None
    return ev


# --------------------------------------------------------------------------------------
# NAVER (국내 시세 / 수급 / 밸류에이션)
# --------------------------------------------------------------------------------------

NAVER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json",
}


def naver_json(path: str) -> Optional[Any]:
    return get_json("https://m.stock.naver.com/api" + path, headers=NAVER_HEADERS, retries=3, timeout=20)


def num(value: Any) -> Optional[float]:
    """'+11,625' / '-1.23%' / '1,111,000원' 같은 문자열을 숫자로."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "").replace("+", "")
    if s in ("", "-", "N/A", "nan", "None"):
        return None
    m = re.match(r"^-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def naver_index_basic(code: str) -> Optional[Dict[str, Any]]:
    d = naver_json(f"/index/{code}/basic")
    if not d:
        return None
    return {
        "name": d.get("stockName"),
        "close": num(d.get("closePrice")),
        "change": num(d.get("compareToPreviousClosePrice")),
        "change_pct": num(d.get("fluctuationsRatio")),
        "market_status": d.get("marketStatus"),
        "traded_at": d.get("localTradedAt"),
    }


def naver_index_integration(code: str) -> Optional[Dict[str, Any]]:
    d = naver_json(f"/index/{code}/integration")
    if not d:
        return None
    return {
        "deal": d.get("dealTrendInfo") or None,
        "program": d.get("programTrendInfo") or None,
        "traded_at": (d.get("dealTrendInfo") or {}).get("bizdate") if d.get("dealTrendInfo") else None,
        "market_status": d.get("marketStatus"),
        "month": d.get("month"),
        "close": num(d.get("closePrice")),
        "change_pct": num(d.get("fluctuationsRatio")),
    }


def krw_big(value: Any) -> Optional[float]:
    """'1,049조 4,070억' / '4조 1,218억' 같은 한국식 금액 표기를 원 단위 숫자로."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace(",", "").strip()
    total = 0.0
    matched = False
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(조|억|만)?", s):
        amount = float(m.group(1))
        unit = m.group(2)
        mult = 1.0
        if unit == "조":
            mult = 1e12
        elif unit == "억":
            mult = 1e8
        elif unit == "만":
            mult = 1e4
        total += amount * mult
        matched = True
    return total if matched else None


def naver_stock(code: str) -> Optional[Dict[str, Any]]:
    basic = naver_json(f"/stock/{code}/basic")
    integ = naver_json(f"/stock/{code}/integration")
    if not basic and not integ:
        return None
    basic = basic or {}
    integ = integ or {}
    infos = {}
    for it in integ.get("totalInfos") or []:
        infos[it.get("code")] = it.get("value")
    deals = integ.get("dealTrendInfos") or []
    consensus = integ.get("consensusInfo") or {}
    return {
        "name": basic.get("stockName") or integ.get("stockName"),
        "close": num(basic.get("closePrice")),
        "change": num(basic.get("compareToPreviousClosePrice")),
        "change_pct": num(basic.get("fluctuationsRatio")),
        "volume": num(infos.get("accumulatedTradingVolume")),
        "market_status": basic.get("marketStatus"),
        "traded_at": basic.get("localTradedAt"),
        "per": num(infos.get("per")),
        "pbr": num(infos.get("pbr")),
        "eps": num(infos.get("eps")),
        "bps": num(infos.get("bps")),
        "div_yield": num(infos.get("dividendYieldRatio")),
        "dps": num(infos.get("dividend")),
        "market_cap": krw_big(infos.get("marketValue")),
        "foreign_ratio": num(infos.get("foreignRate")),
        "high52": num(infos.get("highPriceOf52Weeks")),
        "low52": num(infos.get("lowPriceOf52Weeks")),
        "consensus": {
            "opinion": num(consensus.get("recommMean")),
            "target": num(consensus.get("priceTargetMean")),
            "date": consensus.get("createDate"),
        } if consensus else None,
        "deal": deals[0] if deals else None,
    }


# --------------------------------------------------------------------------------------
# NAVER 신형 증권 웹(stock.naver.com) 공개 API — 상장법인 목록 / 증시자금동향
# --------------------------------------------------------------------------------------

NAVER_WEB = "https://stock.naver.com"

NAVER_WEB_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": NAVER_WEB + "/",
    "Accept": "application/json",
}


def naver_web_json(path: str) -> Optional[Any]:
    return get_json(NAVER_WEB + path, headers=NAVER_WEB_HEADERS, retries=3, timeout=25)


def naver_market_list(market: str, page_size: int = 100, max_pages: int = 40) -> List[Dict[str, Any]]:
    """코스피·코스닥 전 종목 목록(시가총액순). ETF·ETN 은 제외한다."""
    first = naver_json(f"/stocks/marketValue/{market}?page=1&pageSize={page_size}")
    if not first:
        return []
    rows: List[Dict[str, Any]] = list(first.get("stocks") or [])
    total = int(first.get("totalCount") or 0)
    pages = min(max_pages, max(1, (total + page_size - 1) // page_size)) if total else 1
    if pages > 1:
        def fetch(page: int) -> List[Dict[str, Any]]:
            d = naver_json(f"/stocks/marketValue/{market}?page={page}&pageSize={page_size}")
            return list((d or {}).get("stocks") or [])
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for chunk in ex.map(fetch, range(2, pages + 1)):
                rows.extend(chunk)
    return [r for r in rows if (r.get("stockEndType") or "stock") == "stock"]


def naver_industry_map() -> Dict[str, str]:
    """업종 그룹별 종목을 모아 {종목코드: 업종명} 을 만든다(업종 그룹 79개 × 페이지)."""
    groups: List[Dict[str, Any]] = []
    page = 1
    while page <= 5:
        d = naver_json(f"/stocks/industry?page={page}&pageSize=100")
        if not d:
            break
        rows = d.get("groups") or []
        total = int(d.get("totalCount") or 0)
        groups.extend(rows)
        if not rows or len(groups) >= total:
            break
        page += 1
    name_by_no = {int(g["no"]): g.get("name") for g in groups if g.get("no") is not None}

    def fetch(no: int) -> Tuple[int, List[Dict[str, Any]]]:
        items: List[Dict[str, Any]] = []
        page = 1
        while page <= 20:
            dd = naver_json(f"/stocks/industry/{no}?page={page}&pageSize=100")
            if not dd:
                break
            rows = dd.get("stocks") or []
            total = int(dd.get("totalCount") or 0)
            items.extend(rows)
            if not rows or len(items) >= total:
                break
            page += 1
        return no, items

    mapping: Dict[str, str] = {}
    if not name_by_no:
        return mapping
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for no, items in ex.map(fetch, list(name_by_no.keys())):
            industry = name_by_no.get(no)
            for it in items:
                code = it.get("itemCode")
                if code and code not in mapping and industry:
                    mapping[code] = industry
    return mapping


def naver_daily(symbol: str, days: int = 45) -> Dict[str, Dict[str, float]]:
    """네이버 일봉(siseJson) — 날짜별 OHLCV. Yahoo 가 시·고·저를 비우는 국내 지수 보완용."""
    end = dt.datetime.now().astimezone()
    start = end - dt.timedelta(days=days)
    url = ("https://api.finance.naver.com/siseJson.naver?symbol=" + urllib.parse.quote(symbol)
           + "&requestType=1&startTime=" + start.strftime("%Y%m%d")
           + "&endTime=" + end.strftime("%Y%m%d") + "&timeframe=day")
    raw = http_get(url, retries=2, timeout=20)
    if not raw:
        return {}
    text = raw.decode("utf-8", "replace")
    out: Dict[str, Dict[str, float]] = {}
    for m in re.finditer(r'\["(\d{8})",\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+)', text):
        d = m.group(1)
        try:
            out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = {
                "o": float(m.group(2)), "h": float(m.group(3)),
                "l": float(m.group(4)), "c": float(m.group(5)), "v": float(m.group(6)),
            }
        except ValueError:
            continue
    return out


def naver_kr_deposit(page_size: int = 80) -> List[Dict[str, Any]]:
    """네이버 증시자금동향 — 고객예탁금·신용잔고(신용거래융자) 일별 잔고(단위 억원)."""
    d = naver_web_json(f"/api/domestic/market/trendDeposit?startIdx=0&pageSize={page_size}")
    rows = (d or {}).get("content") or []
    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append({
            "date": r.get("bizdate"),
            "deposit": num(r.get("customerDeposit")),
            "deposit_diff": num(r.get("customerDepositDiff")),
            "credit": num(r.get("creditLoan")),
            "credit_diff": num(r.get("creditLoanDiff")),
            "fund_stock": num(r.get("beneficiaryCertificateStock")),
            "fund_stock_diff": num(r.get("beneficiaryCertificateStockDiff")),
        })
    out = [r for r in out if r["date"]]
    out.sort(key=lambda r: r["date"])
    return out


# 한국은행 ECOS OpenAPI — M2(평잔, 원계열) 월별. 인증키가 없으면 공개 샘플키(호출당 10건) 사용.
ECOS_KEY = os.environ.get("ECOS_API_KEY", "sample")
ECOS_M2_URL = ("https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/10/161Y006/M/"
               "{start}/{end}/BBHA00")


def ecos_m2(months: int = 24) -> List[Dict[str, Any]]:
    """최근 months 개월 M2(평잔, 원계열). 반환값 단위는 조원(원천 십억원 ÷ 1,000)."""
    today = dt.date.today()
    last = today.year * 12 + today.month - 1
    first = last - (months - 1)
    got: Dict[str, float] = {}
    start = first
    while start <= last:
        end = min(start + 9, last)          # 샘플키 제한(호출당 10건)에 맞춰 10개월씩
        sa = f"{start // 12}{start % 12 + 1:02d}"
        sb = f"{end // 12}{end % 12 + 1:02d}"
        d = get_json(ECOS_M2_URL.format(key=urllib.parse.quote(ECOS_KEY), start=sa, end=sb),
                     retries=2, timeout=25)
        for r in ((d or {}).get("StatisticSearch") or {}).get("row") or []:
            t = str(r.get("TIME") or "")
            v = num(r.get("DATA_VALUE"))
            if len(t) == 6 and v is not None:
                got[t] = v
        start = end + 1
    return [{"month": f"{k[:4]}-{k[4:]}", "value": round(v / 1000.0, 1)}
            for k, v in sorted(got.items())]


# --------------------------------------------------------------------------------------
# 지표 계산 (수집한 실제 시세로부터)
# --------------------------------------------------------------------------------------

def sma(values: Sequence[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if n <= 0:
        return out
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(values: Sequence[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if not values:
        return out
    k = 2.0 / (n + 1)
    prev: Optional[float] = None
    for i, v in enumerate(values):
        if prev is None:
            if i == n - 1:
                prev = sum(values[:n]) / n
                out[i] = prev
        else:
            prev = v * k + prev * (1 - k)
            out[i] = prev
    return out


def rsi(values: Sequence[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) <= n:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, n + 1):
        d = values[i] - values[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / n, losses / n
    out[n] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1 + avg_g / avg_l)
    for i in range(n + 1, len(values)):
        d = values[i] - values[i - 1]
        avg_g = (avg_g * (n - 1) + max(d, 0.0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0.0)) / n
        out[i] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1 + avg_g / avg_l)
    return out


def macd(values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9):
    ef, es = ema(values, fast), ema(values, slow)
    line: List[Optional[float]] = []
    for a, b in zip(ef, es):
        line.append(None if (a is None or b is None) else a - b)
    valid = [x for x in line if x is not None]
    sig_valid = ema(valid, signal)
    sig: List[Optional[float]] = [None] * len(line)
    j = 0
    for i, x in enumerate(line):
        if x is not None:
            sig[i] = sig_valid[j]
            j += 1
    hist: List[Optional[float]] = [
        None if (l is None or s is None) else l - s for l, s in zip(line, sig)
    ]
    return line, sig, hist


def bollinger(values: Sequence[float], n: int = 20, k: float = 2.0):
    mid = sma(values, n)
    upper: List[Optional[float]] = [None] * len(values)
    lower: List[Optional[float]] = [None] * len(values)
    for i in range(n - 1, len(values)):
        window = values[i - n + 1:i + 1]
        m = mid[i]
        if m is None:
            continue
        var = sum((x - m) ** 2 for x in window) / n
        sd = var ** 0.5
        upper[i] = m + k * sd
        lower[i] = m - k * sd
    return upper, mid, lower


def ichimoku(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
             tenkan_n: int = 9, kijun_n: int = 26, span_b_n: int = 52, shift: int = 26):
    """일목균형표. 선행스팬1·2는 26봉 앞으로 이동시킨 값으로 표시한다( 미래 봉 생성 없음)."""
    def mid(i: int, n: int) -> Optional[float]:
        if i < n - 1:
            return None
        return (max(highs[i - n + 1:i + 1]) + min(lows[i - n + 1:i + 1])) / 2

    size = len(closes)
    tenkan = [mid(i, tenkan_n) for i in range(size)]
    kijun = [mid(i, kijun_n) for i in range(size)]
    span_a_raw = [None if (t is None or k is None) else (t + k) / 2 for t, k in zip(tenkan, kijun)]
    span_b_raw = [mid(i, span_b_n) for i in range(size)]
    span_a: List[Optional[float]] = [None] * size
    span_b: List[Optional[float]] = [None] * size
    for i in range(shift, size):
        span_a[i] = span_a_raw[i - shift]
        span_b[i] = span_b_raw[i - shift]
    # 후행스팬(26봉 뒤로 이동) — 종가를 26봉 뒤 지점에 표시
    chikou: List[Optional[float]] = [None] * size
    for i in range(0, size - shift):
        chikou[i] = closes[i + shift]
    return tenkan, kijun, span_a, span_b, chikou


def _series_date(rows: List[Dict[str, Any]], idx: int) -> Optional[str]:
    if idx < 0 or idx >= len(rows):
        return None
    return dt.datetime.fromtimestamp(
        rows[idx]["t"], dt.timezone.utc).astimezone().date().isoformat()


def _crosses(a: Sequence[Optional[float]], b: Sequence[Optional[float]]) -> List[Dict[str, Any]]:
    """a가 b를 상향/하향 돌파한 인덱스 목록."""
    out: List[Dict[str, Any]] = []
    for i in range(1, len(a)):
        if None in (a[i], b[i], a[i - 1], b[i - 1]):
            continue
        if a[i - 1] <= b[i - 1] and a[i] > b[i]:
            out.append({"i": i, "dir": "up"})
        elif a[i - 1] >= b[i - 1] and a[i] < b[i]:
            out.append({"i": i, "dir": "down"})
    return out


def technique_analysis(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """대표적 차트 분석기법 5가지(이동평균·볼린저·MACD·RSI·일목균형표)의 현재 상태를 계산한다.

    반환값은 UI 비교 패널용이며, 숫자는 모두 수집한 실제 일봉에서 계산한다(추정 없음).
    bias 는 'buy' | 'sell' | 'neutral' 의 방향 의견이고 과거 신호일 뿐 미래 예측이 아니다.
    """
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    n = len(closes)
    if n < 30:
        return {"available": False, "reason": f"일봉 {n}개로는 기법 계산에 부족합니다(최소 30개)."}

    close = closes[-1]
    prev = closes[-2] if n > 1 else None
    last_i = n - 1

    # ---------------- 1) 이동평균선 ----------------
    ma5, ma20, ma60, ma120, ma200 = (sma(closes, k) for k in (5, 20, 60, 120, 200))
    c5, c20, c60, c120, c200 = ma5[-1], ma20[-1], ma60[-1], ma120[-1], ma200[-1]
    ma_cross = _crosses(ma20, ma60)
    ma_sig = ma_cross[-1] if ma_cross else None
    if None not in (c20, c60, c120) and close > c20 > c60 > c120:
        ma_state, ma_bias = "정배열", "buy"
    elif None not in (c20, c60, c120) and close < c20 < c60 < c120:
        ma_state, ma_bias = "역배열", "sell"
    elif c20 and c60 and c20 > c60:
        ma_state, ma_bias = "단기 우위(혼조)", "neutral"
    elif c20 and c60:
        ma_state, ma_bias = "단기 열위(혼조)", "neutral"
    else:
        ma_state, ma_bias = "산출 불가", "neutral"
    ma_slope = None
    ma20_valid = [x for x in ma20 if x is not None]
    if len(ma20_valid) >= 6 and ma20_valid[-6]:
        ma_slope = (ma20_valid[-1] / ma20_valid[-6] - 1) * 100
    ma_note = (
        f"주가가 20·60·120일선 위에 순서대로 놓인 정배열이고 20일선이 "
        f"{'상승' if (ma_slope or 0) > 0 else '하락'} 중입니다." if ma_state == "정배열" else
        f"주가가 20·60·120일선 아래로 역배열이고 20일선이 "
        f"{'상승' if (ma_slope or 0) > 0 else '하락'} 중입니다." if ma_state == "역배열" else
        "이동평균선이 서로 엇갈려 방향성이 약한 구간입니다."
    )

    # ---------------- 2) 볼린저밴드 ----------------
    bb_u, bb_m, bb_l = bollinger(closes, 20, 2.0)
    bu, bm, bl = bb_u[-1], bb_m[-1], bb_l[-1]
    percent_b = None
    width_pct = None
    if None not in (bu, bm, bl) and (bu - bl) > 0:
        percent_b = (close - bl) / (bu - bl) * 100
        width_pct = (bu - bl) / bm * 100
    width_series = [((u - l) / m * 100) if (u is not None and l is not None and m) else None
                    for u, m, l in zip(bb_u, bb_m, bb_l)]
    width_valid = [w for w in width_series if w is not None]
    squeeze = False
    if len(width_valid) >= 60 and width_pct is not None:
        hist = width_valid[-60:]
        rank = sum(1 for w in hist if w <= width_pct) / len(hist)
        squeeze = rank <= 0.2       # 최근 60거래일 중 하위 20% = 밴드 수축
    # 밴드 터치/이탈 신호
    bb_events: List[Dict[str, Any]] = []
    for i in range(1, n):
        if bb_u[i] is None or bb_l[i] is None:
            continue
        if closes[i] >= bb_u[i] and closes[i - 1] < (bb_u[i - 1] or bb_u[i]):
            bb_events.append({"i": i, "dir": "up", "text": "상단 밴드 돌파"})
        elif closes[i] <= bb_l[i] and closes[i - 1] > (bb_l[i - 1] or bb_l[i]):
            bb_events.append({"i": i, "dir": "down", "text": "하단 밴드 이탈"})
    bb_sig = bb_events[-1] if bb_events else None
    if percent_b is None:
        bb_state, bb_bias = "산출 불가", "neutral"
    elif percent_b >= 100:
        bb_state, bb_bias = "상단 밴드 돌파", "sell"
    elif percent_b <= 0:
        bb_state, bb_bias = "하단 밴드 이탈", "buy"
    elif squeeze:
        bb_state, bb_bias = "밴드 수축(스퀴즈)", "neutral"
    elif percent_b >= 80:
        bb_state, bb_bias = "상단 근접", "neutral"
    elif percent_b <= 20:
        bb_state, bb_bias = "하단 근접", "neutral"
    else:
        bb_state, bb_bias = "밴드 내부", "neutral"
    _pb = f"{percent_b:.0f}" if percent_b is not None else "—"
    bb_note = (
        f"밴드폭이 최근 60거래일 하위 20%로 수축했습니다. 방향성 돌파를 기다리는 구간입니다."
        if squeeze and bb_bias == "neutral" else
        f"종가가 상단 밴드를 넘어 %B {_pb}%로 과열권입니다." if bb_bias == "sell" else
        f"종가가 하단 밴드를 벗어나 %B {_pb}%로 과매도권입니다." if bb_bias == "buy" else
        f"종가가 밴드 안(%B {_pb}%)에서 움직이고 있습니다."
    )

    # ---------------- 3) MACD ----------------
    macd_line, macd_sig_line, macd_hist = macd(closes)
    m_line, m_sig, m_hist = macd_line[-1], macd_sig_line[-1], macd_hist[-1]
    macd_cross = _crosses(macd_line, macd_sig_line)
    macd_sig_ev = macd_cross[-1] if macd_cross else None
    hist_prev = None
    hist_valid_idx = [i for i in range(n) if macd_hist[i] is not None]
    if len(hist_valid_idx) >= 2:
        hist_prev = macd_hist[hist_valid_idx[-2]]
    if m_hist is None:
        macd_state, macd_bias = "산출 불가", "neutral"
    elif m_hist > 0:
        macd_state = "히스토그램 양전"
        macd_bias = "buy" if (hist_prev is None or m_hist >= hist_prev) else "neutral"
    else:
        macd_state = "히스토그램 음전"
        macd_bias = "sell" if (hist_prev is None or m_hist <= hist_prev) else "neutral"
    # 상장 직후처럼 봉이 짧으면 MACD 값이 None 일 수 있다 — 문구를 지어내지 않고 산출 불가로 둔다.
    _mh = f"{m_hist:+.2f}" if m_hist is not None else "산출 불가"
    macd_note = (
        f"MACD선이 시그널선 위에서 히스토그램이 확대되는 국면입니다({_mh})."
        if macd_bias == "buy" else
        f"MACD선이 시그널선 아래에서 히스토그램이 확대되는 약세 국면입니다({_mh})."
        if macd_bias == "sell" else
        f"MACD가 0선 부근에서 방향을 탐색 중입니다(히스토그램 {_mh})."
    )

    # ---------------- 4) RSI ----------------
    rsi_series = rsi(closes, 14)
    r = rsi_series[-1]
    rsi_events: List[Dict[str, Any]] = []
    for i in range(1, n):
        a, b = rsi_series[i - 1], rsi_series[i]
        if a is None or b is None:
            continue
        if a >= 30 > b:
            rsi_events.append({"i": i, "dir": "down", "text": "RSI 30 하향 이탈(과매도 진입)"})
        elif a <= 70 < b:
            rsi_events.append({"i": i, "dir": "up", "text": "RSI 70 상향 돌파(과매수 진입)"})
        elif a < 30 <= b:
            rsi_events.append({"i": i, "dir": "up", "text": "RSI 30 회복(과매도 탈출)"})
        elif a > 70 >= b:
            rsi_events.append({"i": i, "dir": "down", "text": "RSI 70 하향(과매수 이탈)"})
    rsi_sig = rsi_events[-1] if rsi_events else None
    if r is None:
        rsi_state, rsi_bias = "산출 불가", "neutral"
    elif r <= 30:
        rsi_state, rsi_bias = "과매도", "buy"
    elif r >= 70:
        rsi_state, rsi_bias = "과매수", "sell"
    elif r <= 45:
        rsi_state, rsi_bias = "약세권", "neutral"
    elif r >= 55:
        rsi_state, rsi_bias = "강세권", "neutral"
    else:
        rsi_state, rsi_bias = "중립", "neutral"
    _rv = f"{r:.1f}" if r is not None else "—"
    rsi_note = (
        f"RSI 14가 {_rv}로 30 이하 과매도권입니다. 반등 시도 여부를 보는 구간입니다."
        if rsi_bias == "buy" else
        f"RSI 14가 {_rv}로 70 이상 과매수권입니다. 단기 조정 가능성을 함께 봅니다."
        if rsi_bias == "sell" else
        f"RSI 14가 {_rv}로 중간 구간, 추세 지속 여부를 지켜보는 국면입니다."
    )

    # ---------------- 5) 일목균형표 ----------------
    tenkan, kijun, span_a, span_b, chikou = ichimoku(highs, lows, closes)
    t_now, k_now = tenkan[-1], kijun[-1]
    sa_now, sb_now = span_a[-1], span_b[-1]
    cloud_top = max(x for x in (sa_now, sb_now) if x is not None) if None not in (sa_now, sb_now) else None
    cloud_bot = min(x for x in (sa_now, sb_now) if x is not None) if None not in (sa_now, sb_now) else None
    ich_events: List[Dict[str, Any]] = []
    tk_cross = _crosses(tenkan, kijun)
    for ev in tk_cross:
        ich_events.append({"i": ev["i"], "dir": ev["dir"],
                           "text": "전환선이 기준선을 상향 돌파(호전)" if ev["dir"] == "up"
                           else "전환선이 기준선을 하향 돌파(역전)"})
    for i in range(1, n):
        if None in (span_a[i], span_b[i], span_a[i - 1], span_b[i - 1]):
            continue
        top_i, bot_i = max(span_a[i], span_b[i]), min(span_a[i], span_b[i])
        top_p, bot_p = max(span_a[i - 1], span_b[i - 1]), min(span_a[i - 1], span_b[i - 1])
        if closes[i] > top_i and closes[i - 1] <= top_p:
            ich_events.append({"i": i, "dir": "up", "text": "구름대 상향 돌파"})
        elif closes[i] < bot_i and closes[i - 1] >= bot_p:
            ich_events.append({"i": i, "dir": "down", "text": "구름대 하향 이탈"})
    ich_events.sort(key=lambda e: e["i"])
    ich_sig = ich_events[-1] if ich_events else None
    cloud_pos = None
    if cloud_top is not None and cloud_bot is not None:
        cloud_pos = "above" if close > cloud_top else ("below" if close < cloud_bot else "inside")
    if cloud_pos is None or t_now is None or k_now is None:
        ich_state, ich_bias = "산출 불가", "neutral"
    elif cloud_pos == "above" and t_now > k_now:
        ich_state, ich_bias = "구름대 위·호전", "buy"
    elif cloud_pos == "below" and t_now < k_now:
        ich_state, ich_bias = "구름대 아래·역전", "sell"
    else:
        ich_state, ich_bias = ("구름대 위" if cloud_pos == "above" else
                               "구름대 아래" if cloud_pos == "below" else "구름대 내부"), "neutral"
    cloud_color = "양운" if (sa_now is not None and sb_now is not None and sa_now >= sb_now) else "음운"
    ich_note = (
        f"주가가 구름대 위에서 전환선이 기준선을 웃돌아 추세 상승 구조입니다({cloud_color})."
        if ich_bias == "buy" else
        f"주가가 구름대 아래에서 전환선이 기준선을 밑돌아 하락 구조입니다({cloud_color})."
        if ich_bias == "sell" else
        f"주가가 구름대 {'안' if cloud_pos == 'inside' else ('위' if cloud_pos == 'above' else '아래')}에 있어 방향 확인이 필요한 구간입니다({cloud_color})."
    )

    def sig_block(ev: Optional[Dict[str, Any]], text: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if not ev:
            return None
        return {"date": _series_date(rows, ev["i"]),
                "text": text or ev.get("text"),
                "dir": ev.get("dir"),
                "ago": n - 1 - ev["i"]}

    return {
        "available": True,
        "asof": _series_date(rows, last_i),
        "close": rnd(close),
        "techniques": {
            "ma": {
                "name": "이동평균선", "sub": "MA 5·20·60·120·200", "bias": ma_bias, "state": ma_state,
                "values": [
                    {"label": "MA5", "value": rnd(c5)}, {"label": "MA20", "value": rnd(c20)},
                    {"label": "MA60", "value": rnd(c60)}, {"label": "MA120", "value": rnd(c120)},
                    {"label": "MA200", "value": rnd(c200)},
                    {"label": "20일선 기울기", "value": rnd(ma_slope), "unit": "%"},
                ],
                "note": ma_note,
                "signal": sig_block(ma_sig, ("골든크로스 (MA20 > MA60)" if ma_sig and ma_sig["dir"] == "up"
                                             else "데드크로스 (MA20 < MA60)") if ma_sig else None),
            },
            "bb": {
                "name": "볼린저 밴드", "sub": "20일 · ±2σ", "bias": bb_bias, "state": bb_state,
                "values": [
                    {"label": "상단", "value": rnd(bu)}, {"label": "중심", "value": rnd(bm)},
                    {"label": "하단", "value": rnd(bl)},
                    {"label": "%B", "value": rnd(percent_b, 1), "unit": "%"},
                    {"label": "밴드폭", "value": rnd(width_pct, 2), "unit": "%"},
                ],
                "note": bb_note,
                "signal": sig_block(bb_sig),
            },
            "macd": {
                "name": "MACD", "sub": "12·26·9", "bias": macd_bias, "state": macd_state,
                "values": [
                    {"label": "MACD", "value": rnd(m_line, 3)}, {"label": "시그널", "value": rnd(m_sig, 3)},
                    {"label": "히스토그램", "value": rnd(m_hist, 3)},
                ],
                "note": macd_note,
                "signal": sig_block(macd_sig_ev, ("MACD 골든크로스" if macd_sig_ev and macd_sig_ev["dir"] == "up"
                                                  else "MACD 데드크로스") if macd_sig_ev else None),
            },
            "rsi": {
                "name": "RSI", "sub": "14일", "bias": rsi_bias, "state": rsi_state,
                "values": [{"label": "RSI14", "value": rnd(r, 1)}],
                "note": rsi_note,
                "signal": sig_block(rsi_sig),
            },
            "ichimoku": {
                "name": "일목균형표", "sub": "9·26·52", "bias": ich_bias, "state": ich_state,
                "values": [
                    {"label": "전환선(9)", "value": rnd(t_now)}, {"label": "기준선(26)", "value": rnd(k_now)},
                    {"label": "선행스팬1", "value": rnd(sa_now)}, {"label": "선행스팬2", "value": rnd(sb_now)},
                ],
                "note": ich_note,
                "signal": sig_block(ich_sig),
            },
        },
        "ichimoku": {
            "tenkan": [rnd(v) for v in tenkan[-CANDLE_DAYS:]],
            "kijun": [rnd(v) for v in kijun[-CANDLE_DAYS:]],
            "span_a": [rnd(v) for v in span_a[-CANDLE_DAYS:]],
            "span_b": [rnd(v) for v in span_b[-CANDLE_DAYS:]],
        },
    }


def atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14) -> Optional[float]:
    """ATR(14, Wilder). 실제 고·저·종가로만 계산한다."""
    if len(closes) <= n:
        return None
    trs: List[float] = []
    for i in range(1, len(closes)):
        trs.append(max(highs[i] - lows[i],
                       abs(highs[i] - closes[i - 1]),
                       abs(lows[i] - closes[i - 1])))
    a = sum(trs[:n]) / n
    for t in trs[n:]:
        a = (a * (n - 1) + t) / n
    return a


# --------------------------------------------------------------------------------------
# 정밀 지표(스토캐스틱·ADX·ATR·OBV·피보나치·피봇) + 패턴 탐지 + 4축 점수
# --------------------------------------------------------------------------------------

def _sma_optional(values: Sequence[Optional[float]], n: int) -> List[Optional[float]]:
    """None 을 포함할 수 있는 시계열의 단순이동평균(창 안이 모두 값일 때만 산출)."""
    out: List[Optional[float]] = [None] * len(values)
    if n <= 0:
        return out
    for i in range(n - 1, len(values)):
        window = values[i - n + 1:i + 1]
        if any(v is None for v in window):
            continue
        out[i] = sum(v for v in window if v is not None) / n
    return out


def stochastic_slow(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                    n: int = 14, k_smooth: int = 3, d_smooth: int = 3):
    """스토캐스틱 슬로우. %K = SMA3(원 %K), %D = SMA3(%K). 실제 고·저·종가로만 계산."""
    size = len(closes)
    raw: List[Optional[float]] = [None] * size
    for i in range(n - 1, size):
        hh = max(highs[i - n + 1:i + 1])
        ll = min(lows[i - n + 1:i + 1])
        raw[i] = None if hh == ll else (closes[i] - ll) / (hh - ll) * 100
    k = _sma_optional(raw, k_smooth)
    d = _sma_optional(k, d_smooth)
    return k, d


def adx_wilder(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14):
    """Wilder 방식 ADX/+DI/-DI. 수집한 실제 고·저·종가로만 계산한다."""
    size = len(closes)
    empty = {"adx": None, "plus_di": None, "minus_di": None,
             "series": {"adx": [None] * size, "plus_di": [None] * size, "minus_di": [None] * size}}
    if size < n * 2 + 1:
        return empty
    trs = [0.0] * size
    pdm = [0.0] * size
    ndm = [0.0] * size
    for i in range(1, size):
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        pdm[i] = up if (up > dn and up > 0) else 0.0
        ndm[i] = dn if (dn > up and dn > 0) else 0.0
        trs[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))

    atr_s = [None] * size
    pdi_s: List[Optional[float]] = [None] * size
    ndi_s: List[Optional[float]] = [None] * size
    dx_s: List[Optional[float]] = [None] * size
    atr_s[n] = sum(trs[1:n + 1])
    spd = sum(pdm[1:n + 1])
    snd = sum(ndm[1:n + 1])
    for i in range(n, size):
        if i > n:
            atr_s[i] = atr_s[i - 1] - atr_s[i - 1] / n + trs[i]
            spd = spd - spd / n + pdm[i]
            snd = snd - snd / n + ndm[i]
        a = atr_s[i]
        if a and a > 0:
            pdi_s[i] = 100.0 * spd / a
            ndi_s[i] = 100.0 * snd / a
            s = pdi_s[i] + ndi_s[i]
            dx_s[i] = (100.0 * abs(pdi_s[i] - ndi_s[i]) / s) if s else None

    adx_s: List[Optional[float]] = [None] * size
    valid = [i for i in range(n, size) if dx_s[i] is not None]
    if len(valid) >= n:
        seed = valid[:n]
        adx_s[seed[-1]] = sum(dx_s[i] for i in seed if dx_s[i] is not None) / n
        for pos in range(n, len(valid)):
            i = valid[pos]
            prev = adx_s[valid[pos - 1]]
            if prev is None:
                continue
            adx_s[i] = (prev * (n - 1) + (dx_s[i] or 0.0)) / n
    return {"adx": last(adx_s), "plus_di": last(pdi_s), "minus_di": last(ndi_s),
            "series": {"adx": adx_s, "plus_di": pdi_s, "minus_di": ndi_s}}


def obv_series(closes: Sequence[float], vols: Sequence[float]) -> List[float]:
    """OBV(On-Balance Volume). 종가 방향에 따라 거래량을 누적한다."""
    out = [0.0] * len(closes)
    for i in range(1, len(closes)):
        prev = out[i - 1]
        if closes[i] > closes[i - 1]:
            out[i] = prev + (vols[i] or 0)
        elif closes[i] < closes[i - 1]:
            out[i] = prev - (vols[i] or 0)
        else:
            out[i] = prev
    return out


# --------------------------------------------------------------------------------------
# 13대 차트 기법 가중치 점수
#   각 기법을 0~100점(50=중립)으로 점수화하고 가중치(합 100)를 곱해 0~100점 종합 점수를 낸다.
#   화면(app.js)의 같은 계산과 값이 일치해야 하므로 두 구현의 수식을 같게 유지한다.
#   (필드 이름 chart10 은 하위 호환을 위해 그대로 두고, items 에 13개 기법을 담는다.)
# --------------------------------------------------------------------------------------

CHART10 = (
    ("ma", "이동평균선", 14, "MA 5·20·60·200"),
    ("ichimoku", "일목균형표", 11, "전환 9 · 기준 26 · 구름 52"),
    ("supertrend", "슈퍼트렌드", 11, "ATR 10 · 배수 3.0"),
    ("macd", "MACD", 10, "12·26·9"),
    ("vwap", "VWAP(20·60일)", 10, "거래량 가중 평균가"),
    ("obv", "OBV 거래량 누적", 9, "종가 방향 × 거래량 누적"),
    ("mfi", "MFI 자금흐름", 8, "14일"),
    ("adx", "ADX 추세강도+DI", 8, "14 · +DI / -DI"),
    ("rsi", "RSI", 7, "14일"),
    ("stoch", "스토캐스틱 %K/%D", 5, "14 · 3 · 3"),
    ("boll", "볼린저 밴드", 3, "20일 · ±2σ"),
    ("cci", "CCI", 2, "20일"),
    ("fib", "피보나치 되돌림", 2, "최근 120봉 스윙"),
)
CHART10_KEYS = tuple(k for k, _, _, _ in CHART10)
CHART10_NAME = {k: n for k, n, _, _ in CHART10}
CHART10_WEIGHT = {k: w for k, _, w, _ in CHART10}
CHART10_BUY = 62.0        # 이 점수 이상이면 매수 진입
CHART10_SELL = 42.0       # 이 점수 이하이면 청산


def _c1(x: Optional[float]) -> float:
    """-1 ~ +1 로 자른다(계산 불가 값은 0 = 중립)."""
    if x is None or x != x:
        return 0.0
    return -1.0 if x < -1 else (1.0 if x > 1 else x)


def _sgn(x: Optional[float]) -> float:
    return 0.0 if x is None else (1.0 if x > 0 else (-1.0 if x < 0 else 0.0))


def cci_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
               n: int = 20) -> List[Optional[float]]:
    """CCI(Commodity Channel Index). 기준선 대비 평균편차로 과열·침체를 잰다."""
    size = len(closes)
    tp = [(h + l + c) / 3.0 for h, l, c in zip(highs, lows, closes)]
    base = sma(tp, n)
    out: List[Optional[float]] = [None] * size
    for i in range(n - 1, size):
        m = base[i]
        if m is None:
            continue
        md = sum(abs(tp[j] - m) for j in range(i - n + 1, i + 1)) / n
        out[i] = None if md == 0 else (tp[i] - m) / (0.015 * md)
    return out


def atr_sma_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                   n: int = 14) -> List[Optional[float]]:
    """ATR(단순이동평균 방식) — MACD 히스토그램을 종목 간 비교할 수 있게 정규화할 때 쓴다."""
    size = len(closes)
    tr: List[float] = [0.0] * size
    if not size:
        return []
    tr[0] = highs[0] - lows[0]
    for i in range(1, size):
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    return sma(tr, n)


def atr_wilder_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                      n: int = 10) -> List[Optional[float]]:
    """ATR(Wilder 평활) — 슈퍼트렌드 밴드 계산용."""
    size = len(closes)
    out: List[Optional[float]] = [None] * size
    if size < n:
        return out
    tr: List[float] = [0.0] * size
    tr[0] = highs[0] - lows[0]
    for i in range(1, size):
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    out[n - 1] = sum(tr[:n]) / n
    for i in range(n, size):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def vwap_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                vols: Sequence[float], n: int) -> List[Optional[float]]:
    """롤링 VWAP(거래량 가중 평균가) — 최근 n봉의 (대표가 × 거래량) 합 ÷ 거래량 합."""
    size = len(closes)
    out: List[Optional[float]] = [None] * size
    tp = [(h + l + c) / 3.0 for h, l, c in zip(highs, lows, closes)]
    pv = 0.0
    vv = 0.0
    for i in range(size):
        v = float(vols[i] or 0)
        pv += tp[i] * v
        vv += v
        if i >= n:
            v0 = float(vols[i - n] or 0)
            pv -= tp[i - n] * v0
            vv -= v0
        if i >= n - 1 and vv > 0:
            out[i] = pv / vv
    return out


def mfi_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
               vols: Sequence[float], n: int = 14) -> List[Optional[float]]:
    """자금흐름지수(MFI) — 상승일 자금흐름과 하락일 자금흐름의 비율(0~100)."""
    size = len(closes)
    out: List[Optional[float]] = [None] * size
    tp = [(h + l + c) / 3.0 for h, l, c in zip(highs, lows, closes)]
    pos = [0.0] * size
    neg = [0.0] * size
    for i in range(1, size):
        flow = tp[i] * float(vols[i] or 0)
        if tp[i] > tp[i - 1]:
            pos[i] = flow
        elif tp[i] < tp[i - 1]:
            neg[i] = flow
    for i in range(n, size):
        mp = sum(pos[i - n + 1:i + 1])
        mn = sum(neg[i - n + 1:i + 1])
        if mp + mn <= 0:
            out[i] = 50.0
        elif mn <= 0:
            out[i] = 100.0
        else:
            out[i] = 100.0 - 100.0 / (1.0 + mp / mn)
    return out


def supertrend_series(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float],
                      period: int = 10, mult: float = 3.0) -> Dict[str, Any]:
    """슈퍼트렌드 — ATR(period) 기반 상단/하단 밴드와 추세 방향(+1 상승 / -1 하락), 스톱 가격."""
    size = len(closes)
    upper: List[Optional[float]] = [None] * size
    lower: List[Optional[float]] = [None] * size
    line: List[Optional[float]] = [None] * size
    trend: List[int] = [0] * size
    atr = atr_wilder_series(highs, lows, closes, period)
    for i in range(size):
        if i < period or atr[i] is None:
            continue
        hl2 = (highs[i] + lows[i]) / 2.0
        up = hl2 + mult * atr[i]
        lo = hl2 - mult * atr[i]
        if upper[i - 1] is None or trend[i - 1] == 0:
            upper[i] = up
            lower[i] = lo
            trend[i] = 1 if closes[i] >= hl2 else -1
        else:
            prev_up, prev_lo = upper[i - 1], lower[i - 1]
            upper[i] = up if (up < prev_up or closes[i - 1] > prev_up) else prev_up
            lower[i] = lo if (lo > prev_lo or closes[i - 1] < prev_lo) else prev_lo
            if trend[i - 1] > 0:
                trend[i] = -1 if closes[i] < lower[i] else 1
            else:
                trend[i] = 1 if closes[i] > upper[i] else -1
        line[i] = lower[i] if trend[i] > 0 else upper[i]
    return {"upper": upper, "lower": lower, "line": line, "trend": trend, "atr": atr}


def chart10_series(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """봉별 13대 기법 점수(0~100)와 가중치 종합 점수(0~100)를 계산한다.

    기법별 점수는 CHART10 의 키(ma·ichimoku·supertrend·macd·vwap·obv·mfi·adx·rsi·stoch·boll·cci·fib)에,
    계산에 쓴 원시 지표는 'i_' 접두사 키에 담는다(이름 충돌 방지).
    """
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    vols = [r["v"] for r in rows]
    n = len(closes)
    arr: Dict[str, Any] = {"close": closes, "high": highs, "low": lows, "vol": vols}
    for k, _, _, _ in CHART10:
        arr[k] = [50.0] * n
    arr["total"] = [50.0] * n
    if n < 30:
        return arr

    ma20, ma60, ma120, ma200 = sma(closes, 20), sma(closes, 60), sma(closes, 120), sma(closes, 200)
    line, sig, hist = macd(closes)
    rsi_s = rsi(closes, 14)
    bu, bm, bl = bollinger(closes, 20, 2.0)
    st_k, st_d = stochastic_slow(highs, lows, closes, 14, 3, 3)
    adx_all = adx_wilder(highs, lows, closes, 14)
    adx_s = adx_all["series"]["adx"]
    pdi_s = adx_all["series"]["plus_di"]
    ndi_s = adx_all["series"]["minus_di"]
    atr_s = atr_sma_series(highs, lows, closes, 14)
    obv = obv_series(closes, vols)
    cci = cci_series(highs, lows, closes, 20)
    tenkan, kijun, span_a, span_b, _ = ichimoku(highs, lows, closes)
    vwap20 = vwap_series(highs, lows, closes, vols, 20)
    vwap60 = vwap_series(highs, lows, closes, vols, 60)
    mfi_s = mfi_series(highs, lows, closes, vols, 14)
    st_trend = supertrend_series(highs, lows, closes, 10, 3.0)
    arr.update({"i_ma20": ma20, "i_ma60": ma60, "i_ma120": ma120, "i_ma200": ma200,
                "i_macd": line, "i_macd_sig": sig, "i_macd_hist": hist, "i_rsi": rsi_s,
                "i_bb_u": bu, "i_bb_m": bm, "i_bb_l": bl, "i_k": st_k, "i_d": st_d,
                "i_adx": adx_s, "i_pdi": pdi_s, "i_ndi": ndi_s, "i_atr": atr_s, "i_obv": obv,
                "i_cci": cci, "i_tenkan": tenkan, "i_kijun": kijun,
                "i_span_a": span_a, "i_span_b": span_b,
                "i_vwap20": vwap20, "i_vwap60": vwap60, "i_mfi": mfi_s,
                "i_st_trend": st_trend["trend"], "i_st_line": st_trend["line"],
                "i_st_upper": st_trend["upper"], "i_st_lower": st_trend["lower"],
                "i_st_atr": st_trend["atr"]})

    for i in range(n):
        c = closes[i]

        # ① 이동평균선 — 가격·평균선 간격(ATR 대비) 0.50 + 20일선 기울기 0.30 + 200일선 위치 0.20
        a14 = atr_s[i]
        def _gap(x: Optional[float], mult: float = 2.0) -> float:
            if x is None or not a14:
                return 0.0
            return _c1(x / a14 / mult)
        align = 0.0
        if ma20[i] is not None and ma60[i] is not None and ma120[i] is not None:
            align = (0.45 * _gap(c - ma20[i]) +
                     0.30 * _gap(ma20[i] - ma60[i]) +
                     0.25 * _gap(ma60[i] - ma120[i]))
        slope = 0.0
        if i >= 5 and ma20[i] is not None and ma20[i - 5]:
            slope = _c1((ma20[i] / ma20[i - 5] - 1) * 100 / 3.0)
        m200 = 0.0 if ma200[i] is None else _gap(c - ma200[i], 4.0)
        arr["ma"][i] = _clamp(50 + 50 * (0.50 * align + 0.30 * slope + 0.20 * m200), 0, 100)

        # ② 일목균형표 — 구름대와의 거리(0.45) + 전환/기준선(0.30) + 후행스팬(0.25)
        cloud = 0.0
        if span_a[i] is not None and span_b[i] is not None and a14:
            top, bot = max(span_a[i], span_b[i]), min(span_a[i], span_b[i])
            cloud = (_c1((c - top) / a14 / 3.0) if c > top else
                     (-_c1((bot - c) / a14 / 3.0) if c < bot else 0.0))
        tk = 0.0 if (tenkan[i] is None or kijun[i] is None) else (
            _c1((tenkan[i] - kijun[i]) / a14 / 2.0) if a14 else 0.0)
        chik = _c1((c - closes[i - 26]) / a14 / 3.0) if (i >= 26 and a14) else 0.0
        arr["ichimoku"][i] = _clamp(50 + 50 * (0.45 * cloud + 0.30 * tk + 0.25 * chik), 0, 100)

        # ③ MACD — 히스토그램 크기(ATR 대비, 0.5) + 0선 위치(0.3) + 히스토그램 방향(0.2)
        hs = 0.0
        if hist[i] is not None:
            den = max((atr_s[i] or 0) * 0.6, 1e-9)
            hs = _c1(hist[i] / den)
        z = 0.0 if line[i] is None else _sgn(line[i])
        mom = _sgn(hist[i] - hist[i - 1]) if (i >= 1 and hist[i] is not None and hist[i - 1] is not None) else 0.0
        arr["macd"][i] = _clamp(50 + 50 * (0.5 * hs + 0.3 * z + 0.2 * mom), 0, 100)

        # ④ OBV — 20일 누적 거래량 대비 OBV 변화(0.6) + OBV 20일선 위치(0.4)
        c1 = c2 = 0.0
        if i >= 20:
            vsum = sum(vols[i - 19:i + 1])
            if vsum > 0:
                c1 = _c1((obv[i] - obv[i - 20]) / vsum * 3)
                c2 = _c1((obv[i] - sum(obv[i - 19:i + 1]) / 20) / (vsum / 20 * 3))
        arr["obv"][i] = _clamp(50 + 50 * (0.6 * c1 + 0.4 * c2), 0, 100)

        # ⑤ ADX — 방향(+DI/-DI) × 추세 강도(ADX/30)
        d = 0.0
        if adx_s[i] is not None and pdi_s[i] is not None and ndi_s[i] is not None:
            tot = pdi_s[i] + ndi_s[i]
            if tot > 0:
                d = (pdi_s[i] - ndi_s[i]) / tot * _clamp(adx_s[i] / 30.0, 0, 1)
        arr["adx"][i] = _clamp(50 + 50 * d, 0, 100)

        # ⑥ RSI — 50을 중립으로, 과매도(낮음)일수록 매수 쪽 점수
        arr["rsi"][i] = _clamp(50 + (50 - rsi_s[i]) * 0.8, 5, 95) if rsi_s[i] is not None else 50.0

        # ⑦ 스토캐스틱 — %K/%D 방향(최대 ±20) + 과매도/과매수 구간 보정
        sc = 50.0
        if st_k[i] is not None and st_d[i] is not None:
            sc = 50 + _clamp((st_k[i] - st_d[i]) * 1.5, -20, 20)
            if st_k[i] < 20 and st_k[i] > st_d[i]:
                sc += 12
            if st_k[i] > 80 and st_k[i] < st_d[i]:
                sc -= 12
            if st_k[i] <= 5:
                sc += 8
            if st_k[i] >= 95:
                sc -= 8
        arr["stoch"][i] = _clamp(sc, 0, 100)

        # ⑧ 볼린저 밴드 — 밴드 안 가격 위치(%B). 아래쪽 끝에 가까울수록 매수 쪽
        if bu[i] is not None and bl[i] is not None and (bu[i] - bl[i]) > 0:
            pb = (c - bl[i]) / (bu[i] - bl[i]) * 100
            arr["boll"][i] = _clamp(100 - pb, 0, 100)

        # ⑨ CCI — +100 과열, -100 침체를 중립 50으로
        arr["cci"][i] = _clamp(50 - (cci[i] or 0) / 4.0, 0, 100) if cci[i] is not None else 50.0

        # ⑩ 피보나치 되돌림 — 최근 120봉 스윙 안에서 현재 가격의 위치
        lo_w = max(0, i - 119)
        hi = max(highs[lo_w:i + 1])
        lo = min(lows[lo_w:i + 1])
        pos = (c - lo) / (hi - lo) if hi > lo else 0.5
        arr["fib"][i] = _clamp(20 + pos * 80, 0, 100)

        # ⑪ VWAP(20·60일) — 20일 VWAP 위(0.42) + 60일 VWAP 위(0.33) + 20일>60일 정배열(0.25)
        v20, v60 = vwap20[i], vwap60[i]
        g20 = _c1((c - v20) / a14 / 2.5) if (v20 and a14) else 0.0
        g60 = _c1((c - v60) / a14 / 3.0) if (v60 and a14) else 0.0
        order = 0.5 * _sgn(v20 - v60) if (v20 and v60) else 0.0
        arr["vwap"][i] = _clamp(50 + 50 * (0.42 * g20 + 0.33 * g60 + 0.25 * order), 0, 100)

        # ⑫ MFI(14일) — 낮을수록 반등 대기(매수), 높을수록 과열(매도). 자금 유입 가점
        mfv = mfi_s[i]
        if mfv is None:
            arr["mfi"][i] = 50.0
        else:
            msc = _clamp(50 + (50 - mfv) * 0.8, 5, 95)
            if mfv <= 25:
                msc += 8
            if mfv >= 80:
                msc -= 8
            if mfv > 50 and mfi_s[i - 1] is not None and mfv > mfi_s[i - 1]:
                msc += 6
            arr["mfi"][i] = _clamp(msc, 0, 100)

        # ⑬ 슈퍼트렌드(ATR 10 · 3.0) — 상승 추세면 매수, 하락 추세면 매도. 스톱선 여유·전환 직후 가점
        stv = arr["i_st_trend"][i]
        stl = arr["i_st_line"][i]
        if not stv or stl is None or not c:
            arr["supertrend"][i] = 50.0
        else:
            dist = ((c - stl) / c * 100.0) if stv > 0 else ((stl - c) / c * 100.0)
            fit = 0.0 if dist <= 0 else min(1.0, dist / 3.0)
            flipped = i >= 2 and arr["i_st_trend"][i - 1] != stv
            if stv > 0:
                ssc = 68 + 12 * fit + (6 if flipped else 0)
            else:
                ssc = 32 - 12 * fit - (6 if flipped else 0)
            arr["supertrend"][i] = _clamp(ssc, 0, 100)

        arr["total"][i] = round(sum(arr[k][i] * w for k, _, w, _ in CHART10) / 100.0, 2)

    return arr


def chart10_kind(score: float) -> str:
    return "buy" if score >= CHART10_BUY else ("sell" if score <= CHART10_SELL else "neutral")


def _lv(v: Optional[float]) -> str:
    if v is None:
        return "—"
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"


def chart10_block(rows: List[Dict[str, Any]], limit: int = CANDLE_DAYS) -> Dict[str, Any]:
    """마지막 봉 기준 13대 기법 가중치 점수 카드(기법별 점수·가중치·한 줄 해석)."""
    sel = rows[-limit:]
    if len(sel) < 30:
        return {"available": False, "reason": f"일봉 {len(sel)}개로는 계산에 부족합니다(최소 30개)."}
    a = chart10_series(sel)
    i = len(sel) - 1
    close = a["close"][i]
    items: List[Dict[str, Any]] = []
    for key, name, w, sub in CHART10:
        sc = round(a[key][i], 1)
        bias = "buy" if sc >= 55 else ("sell" if sc <= 45 else "neutral")
        value, note = "", ""
        if key == "ma":
            m20, m60, m200 = a["i_ma20"][i], a["i_ma60"][i], a["i_ma200"][i]
            value = f"MA20 {_lv(m20)} · MA60 {_lv(m60)} · MA200 {_lv(m200)}"
            note = ("짧은 평균선이 긴 평균선 위로 올라선 오름 흐름이에요." if sc >= 55 else
                    "짧은 평균선이 긴 평균선 아래로 내려선 내림 흐름이에요." if sc <= 45 else
                    "평균선이 엇갈려 방향을 정하지 못했어요.")
        elif key == "ichimoku":
            t, kk, sa, sb = a["i_tenkan"][i], a["i_kijun"][i], a["i_span_a"][i], a["i_span_b"][i]
            where = "—"
            if sa is not None and sb is not None:
                where = "위" if close > max(sa, sb) else ("아래" if close < min(sa, sb) else "안")
            value = f"구름대 {where} · 전환선 {_lv(t)} / 기준선 {_lv(kk)}"
            note = ("가격이 구름대 위에서 전환선도 기준선을 웃돌아요." if sc >= 55 else
                    "가격이 구름대 아래에 머물고 있어요." if sc <= 45 else
                    "구름대 근처에서 방향을 찾고 있어요.")
        elif key == "macd":
            value = f"MACD {a['i_macd'][i]:+,.2f} · 히스토그램 {a['i_macd_hist'][i]:+,.2f}" \
                if a['i_macd'][i] is not None and a['i_macd_hist'][i] is not None else "—"
            note = ("상승 힘(히스토그램)이 커지고 있어요." if sc >= 55 else
                    "하락 힘이 상승 힘보다 세요." if sc <= 45 else
                    "상승·하락 힘이 비슷해요.")
        elif key == "obv":
            ch = 0.0
            if i >= 20 and a["vol"]:
                vsum = sum(a["vol"][i - 19:i + 1])
                ch = (a["i_obv"][i] - a["i_obv"][i - 20]) / vsum * 100 if vsum else 0.0
            vs20 = 0.0
            if i >= 19:
                om = sum(a["i_obv"][i - 19:i + 1]) / 20
                vsum2 = sum(a["vol"][i - 19:i + 1]) / 20
                vs20 = (a["i_obv"][i] - om) / (vsum2 * 3) * 100 if vsum2 else 0.0
            value = (f"20일 OBV {ch:+.1f}% · 20일 평균 대비 "
                     f"{'위' if vs20 > 0 else ('아래' if vs20 < 0 else '같음')}")
            note = ("거래량이 20일 평균 흐름보다 매수 쪽으로 기울어 있어요." if sc >= 55 else
                    "거래량이 20일 평균 흐름보다 매도 쪽으로 기울어 있어요." if sc <= 45 else
                    "거래량은 20일 평균과 비슷한 수준이에요.")
        elif key == "adx":
            value = (f"ADX {a['i_adx'][i]:.1f} · +DI {a['i_pdi'][i]:.1f} / -DI {a['i_ndi'][i]:.1f}"
                     if a['i_adx'][i] is not None and a['i_pdi'][i] is not None else "—")
            _adx, _pdi, _ndi = a["i_adx"][i], a["i_pdi"][i], a["i_ndi"][i]
            if _adx is None or _pdi is None or _ndi is None:
                note = "추세 강도를 계산하지 못했어요."
            elif _adx < 20:
                note = f"아직 한 방향으로 힘이 모이지 않았어요(ADX {_adx:.0f})."
            elif abs(_pdi - _ndi) < 4:
                note = f"위·아래 힘이 거의 팽팽해요(ADX {_adx:.0f})."
            elif _pdi > _ndi:
                note = f"추세가 위쪽으로 힘을 받고 있어요(ADX {_adx:.0f})."
            else:
                note = f"추세가 아래쪽으로 힘을 받고 있어요(ADX {_adx:.0f})."
        elif key == "rsi":
            r = a["i_rsi"][i]
            value = f"RSI {r:.1f} · {'과매도' if r <= 30 else ('과매수' if r >= 70 else '중립')}" if r is not None else "—"
            note = ("많이 빠져 반등이 나올 자리예요(과매도 근처)." if sc >= 55 else
                    "많이 올라 쉬어갈 자리예요(과매수 근처)." if sc <= 45 else
                    "과열도 침체도 아닌 중간 온도예요.")
        elif key == "stoch":
            kk, dd = a["i_k"][i], a["i_d"][i]
            value = f"%K {kk:.1f} / %D {dd:.1f}" if kk is not None and dd is not None else "—"
            note = ("단기 흐름이 위로 꺾여 반등 탄력이 붙었어요." if sc >= 55 else
                    "단기 흐름이 아래로 꺾여 탄력이 떨어졌어요." if sc <= 45 else
                    "단기 흐름은 방향을 탐색 중이에요.")
        elif key == "boll":
            bu_, bl_ = a["i_bb_u"][i], a["i_bb_l"][i]
            pb = ((close - bl_) / (bu_ - bl_) * 100) if (bu_ is not None and bl_ is not None and bu_ > bl_) else None
            value = f"%B {pb:.0f}%" if pb is not None else "—"
            if pb is None:
                note = "볼린저 밴드를 계산하지 못했어요."
            elif pb >= 80:
                note = "밴드 위쪽 끝에 붙어 있어요 — 과열이거나 곧 흔들릴 자리예요."
            elif pb >= 60:
                note = "밴드 위쪽 절반에서 움직이고 있어요."
            elif pb <= 20:
                note = "밴드 아래쪽 끝에 있어요 — 반등이 나올 수 있는 자리예요."
            elif pb <= 40:
                note = "밴드 아래쪽 절반에서 움직이고 있어요."
            else:
                note = "밴드 가운데에서 움직이고 있어요."
        elif key == "cci":
            value = f"CCI {a['i_cci'][i]:+.0f}" if a['i_cci'][i] is not None else "—"
            _cci = a['i_cci'][i]
            if _cci is None:
                note = "CCI를 계산하지 못했어요."
            elif _cci >= 100:
                note = "CCI가 +100을 넘어 과열 부담이 있는 구간이에요."
            elif _cci >= 30:
                note = "CCI가 플러스권이지만 과열까지는 아니에요."
            elif _cci <= -100:
                note = "CCI가 -100 아래로 많이 빠진 구간이에요."
            elif _cci <= -30:
                note = "CCI가 마이너스권이지만 침체까지는 아니에요."
            else:
                note = "CCI는 중립 구간이에요."
        elif key == "fib":
            lo_i, hi_i = max(0, i - 119), i
            hi, lo = max(a["high"][lo_i:hi_i + 1]), min(a["low"][lo_i:hi_i + 1])
            pos = (close - lo) / (hi - lo) if hi > lo else 0.5
            value = f"스윙 {_lv(lo)}~{_lv(hi)}의 {pos * 100:.0f}% 위치"
            note = ("스윙 고점에 가까운 강한 위치예요." if sc >= 55 else
                    "스윙 저점에 가까운 약한 위치예요." if sc <= 45 else
                    "스윙 중간 위치예요.")
        elif key == "vwap":
            v20, v60 = a["i_vwap20"][i], a["i_vwap60"][i]
            d20 = (close / v20 - 1) * 100 if v20 else None
            d60 = (close / v60 - 1) * 100 if v60 else None
            value = (f"VWAP20 {_lv(v20)} ({d20:+.1f}%) · VWAP60 {_lv(v60)} ({d60:+.1f}%)"
                     if v20 and v60 else "—")
            note = ("가격이 20·60일 거래량 가중 평균가 위에 있어 수익권 매수세가 이기고 있어요." if sc >= 55 else
                    "가격이 거래량 가중 평균가 아래라 그 위 물량이 매물 저항으로 남아 있어요." if sc <= 45 else
                    "가격이 거래량 가중 평균가 근처에서 엇갈리고 있어요.")
        elif key == "mfi":
            m = a["i_mfi"][i]
            value = (f"MFI {m:.1f} · {'과매도(자금 유입 대기)' if m <= 25 else ('과열' if m >= 80 else '중립')}"
                     if m is not None else "—")
            note = ("자금이 빠져나간 뒤라 저점 매수 자금이 들어올 자리예요(MFI 낮음)." if sc >= 55 else
                    "자금이 과하게 몰린 구간이라 차익 매물이 나올 수 있어요(MFI 높음)." if sc <= 45 else
                    "자금 흐름이 중간 수준이에요.")
        elif key == "supertrend":
            tr = a["i_st_trend"][i]
            stl = a["i_st_line"][i]
            dist = None
            if stl:
                dist = ((close - stl) / close * 100) if tr > 0 else ((stl - close) / close * 100)
            value = ((f"{'상승' if tr > 0 else '하락'} 추세 · 스톱 {_lv(stl)}"
                      + (f" · 여유 {dist:.1f}%" if dist is not None else "")) if (stl and tr) else "—")
            note = ("상승 추세가 이어지고 있어 스톱선만 지키면 보유할 자리예요." if sc >= 55 else
                    "하락 추세로 돌아서 스톱선 위에 있어 비중을 줄일 자리예요." if sc <= 45 else
                    "추세 방향이 막 바뀐 자리라 확인이 필요해요.")
        items.append({"key": key, "name": name, "weight": w, "sub": sub,
                      "score": sc, "bias": bias, "value": value, "note": note})

    total = round(a["total"][i], 1)
    if total >= 80:
        grade, tone, verdict = 5, "strong-buy", "적극 매수"
    elif total >= CHART10_BUY:
        grade, tone, verdict = 4, "buy", "매수 우위"
    elif total > CHART10_SELL:
        grade, tone, verdict = 3, "neutral", "중립·관망"
    elif total > 25:
        grade, tone, verdict = 2, "sell", "매도 우위"
    else:
        grade, tone, verdict = 1, "strong-sell", "매도 주의"
    counts = {"buy": 0, "neutral": 0, "sell": 0}
    for it in items:
        counts[it["bias"]] += 1
    return {"available": True, "asof": _series_date(sel, i), "close": rnd(close),
            "score": total, "kind": chart10_kind(total), "grade": grade, "tone": tone,
            "verdict": verdict, "counts": counts, "items": items,
            "rule": {"buy": CHART10_BUY, "sell": CHART10_SELL}}


def pivot_levels(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> Dict[str, float]:
    """마지막 봉 기준 클래식 피봇(P)·지지(S1/S2)·저항(R1/R2)."""
    h, l, c = highs[-1], lows[-1], closes[-1]
    p = (h + l + c) / 3.0
    return {"p": rnd(p), "r1": rnd(2 * p - l), "s1": rnd(2 * p - h),
            "r2": rnd(p + (h - l)), "s2": rnd(p - (h - l))}


def fib_levels(rows: List[Dict[str, Any]], lookback: int = 120) -> Optional[Dict[str, Any]]:
    """최근 스윙 고·저점(기본 120봉) 기준 피보나치 되돌림/반등 수준.

    저점이 고점보다 먼저 나온 상승 파동이면 고점에서 아래로 되돌림(지지) 수준을,
    고점이 먼저 나온 하락 파동이면 저점에서 위로 반등(저항) 수준을 계산한다.
    """
    n = len(rows)
    if n < 20:
        return None
    start = max(0, n - lookback)
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    hi_i = max(range(start, n), key=lambda i: highs[i])
    lo_i = min(range(start, n), key=lambda i: lows[i])
    hi, lo = highs[hi_i], lows[lo_i]
    if hi <= lo:
        return None
    up_swing = lo_i < hi_i
    levels: List[Dict[str, Any]] = []
    for ratio in (23.6, 38.2, 50.0, 61.8, 78.6):
        price = hi - (hi - lo) * ratio / 100.0 if up_swing else lo + (hi - lo) * ratio / 100.0
        levels.append({"ratio": ratio, "price": rnd(price)})
    return {
        "direction": "up" if up_swing else "down",
        "swing_high": {"price": rnd(hi), "date": _series_date(rows, hi_i), "ago": n - 1 - hi_i},
        "swing_low": {"price": rnd(lo), "date": _series_date(rows, lo_i), "ago": n - 1 - lo_i},
        "levels": levels,
        "note": ("상승 파동(저점→고점) 뒤 되돌림 구간" if up_swing else "하락 파동(고점→저점) 뒤 반등 구간"),
    }


def _divergence(prices: Sequence[float], osc: Sequence[Optional[float]],
                last_n: int = 90, win: int = 3, min_gap: float = 0.5):
    """가격 스윙과 보조지표 스윙의 방향이 어긋나는 다이버전스를 찾는다."""
    n = len(prices)
    start = max(win, n - last_n)
    highs_i: List[int] = []
    lows_i: List[int] = []
    for i in range(start, n - win):
        seg = prices[i - win:i + win + 1]
        if prices[i] == max(seg):
            highs_i.append(i)
        if prices[i] == min(seg):
            lows_i.append(i)
    out: List[Dict[str, Any]] = []
    if len(highs_i) >= 2:
        a, b = highs_i[-2], highs_i[-1]
        oa, ob = osc[a], osc[b]
        if b - a >= 5 and oa is not None and ob is not None and prices[b] > prices[a] and ob < oa - min_gap:
            out.append({"i": b, "dir": "down", "kind": "bearish",
                        "text": "가격 고점은 높아졌는데 보조지표 고점은 낮아진 약세 다이버전스"})
    if len(lows_i) >= 2:
        a, b = lows_i[-2], lows_i[-1]
        oa, ob = osc[a], osc[b]
        if b - a >= 5 and oa is not None and ob is not None and prices[b] < prices[a] and ob > oa + min_gap:
            out.append({"i": b, "dir": "up", "kind": "bullish",
                        "text": "가격 저점은 낮아졌는데 보조지표 저점은 높아진 강세 다이버전스"})
    return out


def detect_patterns(rows: List[Dict[str, Any]], closes, highs, lows, ma5, ma20, ma60,
                    rsi_s, macd_line, macd_sig, bb_u, bb_m, bb_l, stoch_k, stoch_d,
                    squeeze: bool) -> List[Dict[str, Any]]:
    """골든·데드크로스, 볼린저 스퀴즈/돌파, RSI·MACD 다이버전스, 과매수·과매도 반전을 탐지한다.

    모두 실제 일봉에서 계산한 과거 신호이며 미래 예측이 아니다.
    """
    n = len(closes)
    events: List[Dict[str, Any]] = []

    def add(kind: str, dirn: str, idx: int, text: str, weight: int = 1) -> None:
        if idx is None or idx < 0 or idx >= n:
            return
        events.append({"type": kind, "dir": dirn, "date": _series_date(rows, idx),
                       "ago": n - 1 - idx, "text": text, "weight": weight})

    # 1) 이동평균·MACD 크로스 (최근 20거래일)
    for a, b, up_txt, dn_txt, kind in (
            (ma5, ma20, "MA5·MA20 골든크로스", "MA5·MA20 데드크로스", "ma_cross_fast"),
            (ma20, ma60, "MA20·MA60 골든크로스", "MA20·MA60 데드크로스", "ma_cross"),
            (macd_line, macd_sig, "MACD 골든크로스", "MACD 데드크로스", "macd_cross")):
        recent = [c for c in _crosses(a, b) if n - 1 - c["i"] <= 20]
        if recent:
            c = recent[-1]
            add(kind, c["dir"], c["i"], up_txt if c["dir"] == "up" else dn_txt)

    # 2) 볼린저 밴드 스퀴즈·돌파
    if squeeze:
        add("bb_squeeze", "neutral", n - 1, "볼린저 밴드 수축(스퀴즈) — 방향성 돌파 대기", 0)
    for i in range(max(1, n - 5), n):
        if None in (bb_u[i], bb_l[i], bb_u[i - 1], bb_l[i - 1]):
            continue
        if closes[i] >= bb_u[i] and closes[i - 1] < bb_u[i - 1]:
            add("bb_break", "up", i, "볼린저 상단 밴드 돌파(과열권)")
        elif closes[i] <= bb_l[i] and closes[i - 1] > bb_l[i - 1]:
            add("bb_break", "down", i, "볼린저 하단 밴드 이탈(과매도권)")

    # 3) RSI 과매수·과매도 반전
    for i in range(max(1, n - 12), n):
        p, q = rsi_s[i - 1], rsi_s[i]
        if p is None or q is None:
            continue
        if p <= 30 < q:
            add("rsi_reversal", "up", i, "RSI 30 회복 — 과매도 반전 시도")
        elif p >= 70 > q:
            add("rsi_reversal", "down", i, "RSI 70 이탈 — 과매수 진정")

    # 4) 스토캐스틱 크로스(과매수·과매도 구간)
    for i in range(max(1, n - 8), n):
        if None in (stoch_k[i], stoch_d[i], stoch_k[i - 1], stoch_d[i - 1]):
            continue
        if stoch_k[i - 1] <= stoch_d[i - 1] and stoch_k[i] > stoch_d[i] and stoch_k[i] <= 30:
            add("stoch_cross", "up", i, "스토캐스틱 과매도 구간 골든크로스")
        elif stoch_k[i - 1] >= stoch_d[i - 1] and stoch_k[i] < stoch_d[i] and stoch_k[i] >= 70:
            add("stoch_cross", "down", i, "스토캐스틱 과매수 구간 데드크로스")

    # 5) 다이버전스(RSI·MACD)
    for osc, name, gap in ((rsi_s, "RSI", 0.5), (macd_line, "MACD", 0.0)):
        for dv in _divergence(closes, osc, 90, 3, gap):
            add("divergence", dv["dir"], dv["i"], name + " " + dv["text"], 2)

    # 최근 신호 우선, 같은 날짜면 무게 큰 것 우선
    events.sort(key=lambda e: (e["ago"], -e["weight"]))
    return events[:8]


AXIS_WEIGHTS = {"trend": 0.35, "momentum": 0.30, "volatility": 0.15, "volume": 0.20}


def _axis(key: str, name: str, items: List[Dict[str, Any]], summary: str) -> Dict[str, Any]:
    vals = [it["score"] for it in items if it.get("score") is not None]
    avg = sum(vals) / len(vals) if vals else 0.0
    return {"key": key, "name": name, "weight": AXIS_WEIGHTS[key],
            "score": round(avg * 100, 1), "items": items, "summary": summary}


def _clamp(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def precision_block(rows: List[Dict[str, Any]], tech: Dict[str, Any], sig: Dict[str, Any],
                    ta: Optional[Dict[str, Any]] = None,
                    supply: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """정밀 차트 분석: 4축(추세·모멘텀·변동성·거래량) 점수, 패턴, 스토캐스틱·ADX·ATR·OBV·피보나치·피봇.

    모든 수치는 수집한 실제 일봉에서 계산하며 추정값을 만들지 않는다.
    """
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    vols = [r["v"] for r in rows]
    n = len(closes)
    close = closes[-1]
    if n < 30:
        return {"available": False, "reason": f"일봉 {n}개로는 정밀 분석에 부족합니다(최소 30개)."}

    ma5, ma20, ma60, ma120, ma200 = (sma(closes, k) for k in (5, 20, 60, 120, 200))
    rsi_s = rsi(closes, 14)
    macd_line, macd_sig, macd_hist = macd(closes)
    bb_u, bb_m, bb_l = bollinger(closes, 20, 2.0)
    stoch_k, stoch_d = stochastic_slow(highs, lows, closes, 14, 3, 3)
    adx = adx_wilder(highs, lows, closes, 14)
    atr14 = atr(highs, lows, closes, 14)
    obv = obv_series(closes, vols)
    fib = fib_levels(rows, 120)
    piv = pivot_levels(highs, lows, closes)

    c20, c60, c120 = last(ma20), last(ma60), last(ma120)
    c200 = last(ma200)
    k_now, d_now = last(stoch_k), last(stoch_d)
    r_now = last(rsi_s)
    hist_now = last(macd_hist)
    hist_prev = macd_hist[-2] if n > 1 and macd_hist[-2] is not None else None
    a14 = atr14 if atr14 else close * 0.02
    atr_pct = a14 / close * 100 if close else None

    # 볼린저 밴드폭 위치(스퀴즈 여부) — 최근 60거래일 하위 20%
    width_series = [((u - l) / m * 100) if (u is not None and l is not None and m) else None
                    for u, m, l in zip(bb_u, bb_m, bb_l)]
    width_valid = [w for w in width_series if w is not None]
    width_now = width_valid[-1] if width_valid else None
    squeeze = False
    if len(width_valid) >= 60 and width_now is not None:
        hist60 = width_valid[-60:]
        squeeze = sum(1 for w in hist60 if w <= width_now) / len(hist60) <= 0.2
    bu, bm, bl = last(bb_u), last(bb_m), last(bb_l)
    percent_b = None
    if None not in (bu, bm, bl) and (bu - bl) > 0:
        percent_b = (close - bl) / (bu - bl) * 100

    # ---- 추세 축 ----
    align = tech.get("ma_alignment") or "산출 불가"
    align_score = 1.0 if align == "정배열" else (-1.0 if align == "역배열" else 0.0)
    slope20 = tech.get("ma20_slope_pct")
    slope_score = _clamp((slope20 or 0) / 3.0)
    ma200_score = None if c200 is None else (1.0 if close > c200 else -1.0)
    adx_v, pdi_v, ndi_v = adx["adx"], adx["plus_di"], adx["minus_di"]
    adx_score = 0.0
    if adx_v is not None and pdi_v is not None and ndi_v is not None:
        if adx_v >= 20:
            adx_score = 1.0 if pdi_v > ndi_v else -1.0
        else:
            adx_score = 0.3 * (1 if pdi_v > ndi_v else -1)   # 추세 약함 → 방향 신뢰 낮음
    ich_state = (((ta or {}).get("techniques") or {}).get("ichimoku") or {}).get("state") or \
        ((tech.get("techniques") or {}).get("ichimoku") or {}).get("state") or ""
    ich_score = 1.0 if "호전" in ich_state else (-1.0 if "역전" in ich_state else 0.0)
    trend_items = [
        {"label": "MA 배열", "value": align, "score": align_score},
        {"label": "MA20 기울기",
         "value": (f"{slope20:+.2f}% (5일)" if slope20 is not None else "—"),
         "score": round(slope_score, 2)},
        {"label": "MA200 대비",
         "value": (f"종가 {close:,.0f} / MA200 {c200:,.0f} ({pct(close, c200):+.1f}%)"
                   if c200 else "MA200 산출 불가(일봉 부족)"),
         "score": ma200_score},
        {"label": "ADX 추세강도",
         "value": (f"ADX {adx_v:.1f} · +DI {pdi_v:.1f} / -DI {ndi_v:.1f}" if adx_v is not None else "—"),
         "score": round(adx_score, 2)},
        {"label": "일목 구름대", "value": ich_state or "—", "score": ich_score},
    ]
    trend_summary = (
        "중기 추세는 상승 구조입니다(정배열·MA200 위)." if align_score > 0 and (ma200_score or 0) >= 0 else
        "중기 추세는 하락 구조입니다(역배열·MA200 아래)." if align_score < 0 and (ma200_score or 0) <= 0 else
        "추세 신호가 엇갈려 방향성 확인이 필요한 구간입니다.")
    if adx_v is not None and adx_v < 20:
        trend_summary += " ADX가 20 미만이라 추세 강도는 약합니다."

    # ---- 모멘텀 축 ----
    if r_now is None:
        rsi_score = None
    elif r_now >= 70:
        rsi_score = 0.2       # 과열 부담
    elif r_now >= 55:
        rsi_score = 0.6
    elif r_now > 45:
        rsi_score = 0.0
    elif r_now > 30:
        rsi_score = -0.6
    else:
        rsi_score = -0.2      # 과매도 → 반등 여지
    if hist_now is None:
        macd_score = None
    elif hist_now > 0:
        macd_score = 1.0 if (hist_prev is None or hist_now >= hist_prev) else 0.3
    else:
        macd_score = -1.0 if (hist_prev is None or hist_now <= hist_prev) else -0.3
    stoch_score = None
    if k_now is not None and d_now is not None:
        if k_now > d_now:
            stoch_score = 0.7 if k_now < 80 else 0.2
        elif k_now < d_now:
            stoch_score = -0.7 if k_now > 20 else -0.2
        else:
            stoch_score = 0.0
    patterns = detect_patterns(rows, closes, highs, lows, ma5, ma20, ma60, rsi_s,
                               macd_line, macd_sig, bb_u, bb_m, bb_l, stoch_k, stoch_d, squeeze)
    div_score = 0.0
    for pt in patterns:
        if pt["type"] == "divergence" and pt["ago"] <= 30:
            div_score = 1.0 if pt["dir"] == "up" else -1.0
            break
    mom_items = [
        {"label": "RSI(14)",
         "value": (f"{r_now:.1f}" + (" · 과매수" if r_now >= 70 else (" · 과매도" if r_now <= 30 else "")))
                  if r_now is not None else "—",
         "score": rsi_score},
        {"label": "MACD 히스토그램",
         "value": (f"{hist_now:+.2f}" + (" · 확대" if (hist_prev is not None and abs(hist_now) >= abs(hist_prev)) else " · 축소"))
                  if hist_now is not None else "—",
         "score": macd_score},
        {"label": "스토캐스틱 %K/%D",
         "value": (f"{k_now:.1f} / {d_now:.1f}" + (" · 과매수" if k_now >= 80 else (" · 과매도" if k_now <= 20 else "")))
                  if k_now is not None and d_now is not None else "—",
         "score": stoch_score},
        {"label": "다이버전스",
         "value": ("강세 다이버전스" if div_score > 0 else ("약세 다이버전스" if div_score < 0 else "없음")),
         "score": div_score},
    ]
    mom_summary = (
        "모멘텀이 살아 있는 구간입니다(MACD·스토캐스틱 우위)." if (macd_score or 0) > 0 and (stoch_score or 0) > 0 else
        "모멘텀이 둔화된 구간입니다(MACD·스토캐스틱 열위)." if (macd_score or 0) < 0 and (stoch_score or 0) < 0 else
        "모멘텀 신호가 엇갈려 추세 전환 여부를 지켜볼 구간입니다.")

    # ---- 변동성 축 ----
    if atr_pct is None:
        atr_score = None
    elif atr_pct <= 2:
        atr_score = 1.0
    elif atr_pct <= 3.5:
        atr_score = 0.5
    elif atr_pct <= 5:
        atr_score = 0.0
    else:
        atr_score = -1.0
    if squeeze:
        bb_score = -0.3
        bb_note = "밴드 수축(돌파 대기)"
    elif percent_b is None:
        bb_score = None
        bb_note = "산출 불가"
    elif percent_b >= 95:
        bb_score = -0.8
        bb_note = "상단 밴드 과열"
    elif percent_b >= 80:
        bb_score = -0.4
        bb_note = "상단 근접"
    elif percent_b <= 5:
        bb_score = 0.3
        bb_note = "하단 밴드 이탈(과매도)"
    elif percent_b <= 20:
        bb_score = 0.0
        bb_note = "하단 근접"
    else:
        bb_score = 0.5
        bb_note = "밴드 내부(안정)"
    vol_items = [
        {"label": "ATR(14)",
         "value": (f"{a14:,.0f} · 종가의 {atr_pct:.2f}%" if atr_pct is not None else f"{a14:,.0f}"),
         "score": atr_score},
        {"label": "볼린저 %B",
         "value": (f"{percent_b:.0f}% · {bb_note}" if percent_b is not None else bb_note),
         "score": bb_score},
    ]
    vol_summary = (
        "변동성이 낮아 손절 폭을 좁게 잡을 수 있는 구간입니다." if (atr_score or 0) >= 0.5 else
        "변동성이 커 손절·목표 폭을 넓게 잡아야 하는 구간입니다." if (atr_score or 0) < 0 else
        "변동성이 중간 수준입니다.")
    if squeeze:
        vol_summary += " 볼린저 밴드가 수축해 곧 방향성 돌파가 나올 수 있습니다."

    # ---- 거래량(수급) 축 ----
    vr = tech.get("volume_ratio")
    if vr is None:
        vr_score = None
    elif vr >= 1.5:
        vr_score = 1.0 if (tech.get("change_pct") or 0) > 0 else -1.0
    elif vr <= 0.7:
        vr_score = 0.0
    else:
        vr_score = 0.3 if (tech.get("change_pct") or 0) > 0 else -0.3
    obv_slope = None
    if n >= 21:
        obv_slope = obv[-1] - obv[-21]
    obv_score = None if obv_slope is None else _clamp(obv_slope / (abs(obv[-1]) + 1) * 50)
    if obv_slope is None:
        obv_state = "산출 불가"
    elif obv_slope > 0:
        obv_state = "상승(매수 우위)"
    elif obv_slope < 0:
        obv_state = "하락(매도 우위)"
    else:
        obv_state = "보합"
    volu_items = [
        {"label": "거래량 비율",
         "value": (f"20일 평균의 {vr:.2f}배" if vr is not None else "—"),
         "score": vr_score},
        {"label": "OBV(20일)",
         "value": obv_state, "score": round(obv_score, 2) if obv_score is not None else None},
    ]
    sup = supply or tech.get("supply") or {}
    if sup and (sup.get("foreign") is not None or sup.get("institution") is not None):
        net = (sup.get("foreign") or 0) + (sup.get("institution") or 0)
        volu_items.append({"label": "외국인+기관 순매수",
                           "value": f"{net:+,.0f}주 ({sup.get('bizdate') or '최근'})",
                           "score": 1.0 if net > 0 else (-1.0 if net < 0 else 0.0)})
    volume_summary = (
        "거래량과 OBV가 함께 늘어 수급이 유입되는 구간입니다." if (vr_score or 0) > 0 and (obv_score or 0) > 0 else
        "거래량·OBV가 약해 수급이 빠지는 구간입니다." if (vr_score or 0) < 0 and (obv_score or 0) < 0 else
        "수급 신호가 뚜렷하지 않은 구간입니다.")

    axes = [_axis("trend", "추세", trend_items, trend_summary),
            _axis("momentum", "모멘텀", mom_items, mom_summary),
            _axis("volatility", "변동성", vol_items, vol_summary),
            _axis("volume", "거래량·수급", volu_items, volume_summary)]
    score = round(sum(a["score"] * a["weight"] for a in axes), 1)
    if score >= 45:
        verdict, grade, tone = "강력 매수", 5, "strong-buy"
    elif score >= 15:
        verdict, grade, tone = "분할 매수", 4, "buy"
    elif score > -15:
        verdict, grade, tone = "관망·보유", 3, "neutral"
    elif score > -45:
        verdict, grade, tone = "분할 익절", 2, "sell"
    else:
        verdict, grade, tone = "매도 주의", 1, "strong-sell"

    flags: List[str] = []
    if c200 is not None and close < c200:
        flags.append("종가가 MA200 아래(장기 추세 이탈)")
    if r_now is not None and r_now >= 70:
        flags.append(f"RSI {r_now:.1f} 과매수")
    if r_now is not None and r_now <= 30:
        flags.append(f"RSI {r_now:.1f} 과매도")
    if squeeze:
        flags.append("볼린저 밴드 수축(스퀴즈)")
    if adx_v is not None and adx_v >= 25:
        flags.append(f"ADX {adx_v:.1f} — 추세 강함")
    for pt in patterns[:3]:
        if pt["ago"] <= 5 and pt["type"] in ("ma_cross", "macd_cross", "stoch_cross", "rsi_reversal"):
            flags.append(pt["text"] + f" ({pt['ago']}거래일 전)")

    ma200_tail = [rnd(v) for v in ma200[-CANDLE_DAYS:]]
    return {
        "available": True,
        "asof": _series_date(rows, n - 1),
        "close": rnd(close),
        "verdict": verdict, "grade": grade, "tone": tone, "score": score,
        "axes": axes,
        "indicators": {
            "stoch": {"k": rnd(k_now, 1), "d": rnd(d_now, 1),
                      "state": ("과매수" if (k_now is not None and k_now >= 80) else
                                ("과매도" if (k_now is not None and k_now <= 20) else "중립"))},
            "adx": {"value": rnd(adx_v, 1), "plus_di": rnd(pdi_v, 1), "minus_di": rnd(ndi_v, 1),
                    "state": ("추세 강함" if (adx_v is not None and adx_v >= 25) else
                              ("추세 형성" if (adx_v is not None and adx_v >= 20) else "추세 약함")),
                    "direction": ("상승" if (pdi_v is not None and ndi_v is not None and pdi_v > ndi_v) else "하락")},
            "atr": {"value": rnd(a14), "pct": rnd(atr_pct, 2)},
            "obv": {"value": round(obv[-1]) if obv else None, "state": obv_state,
                    "slope20": round(obv_slope) if obv_slope is not None else None},
            "bollinger": {"percent_b": rnd(percent_b, 1), "width_pct": rnd(width_now, 2), "squeeze": squeeze},
        },
        "fib": fib,
        "pivots": piv,
        "patterns": patterns,
        "flags": flags[:8],
        "series": {"ma200": ma200_tail},
    }


def earnings_summary(fin: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """기업분석 재무제표에서 실적 모니터링용 최근 실적과 전년 대비 증감률을 뽑는다.

    전년 동기(같은 분기) 값이 있으면 그것을, 없으면 최근 연간 vs 전년 연간을 쓴다.
    비교할 값이 없으면 증감률을 비워 둔다(추정하지 않음).
    """
    if not fin:
        return None
    annual = [p for p in (fin.get("annual") or []) if not p.get("consensus")]
    quarter = [p for p in (fin.get("quarter") or []) if not p.get("consensus")]
    latest = None
    basis = None
    ref = None
    if quarter:
        latest = quarter[-1]
        key = str(latest.get("key") or "")
        if key.isdigit() and len(key) == 6:
            prev_key = str(int(key) - 100).zfill(6)
            ref = next((p for p in (fin.get("quarter") or []) if str(p.get("key")) == prev_key), None)
        basis = "전년 동기"
    if latest is None and annual:
        latest = annual[-1]
        ref = annual[-2] if len(annual) >= 2 else None
        basis = "전년 연간"
    if latest is None:
        return None

    def yoy(cur_v, ref_v):
        if cur_v is None or ref_v in (None, 0):
            return None
        return round((cur_v / ref_v - 1) * 100, 2)

    revenue_yoy = latest.get("revenue_yoy")
    if revenue_yoy is None:
        revenue_yoy = yoy(latest.get("revenue"), (ref or {}).get("revenue"))
    op_yoy = latest.get("op_income_yoy")
    if op_yoy is None:
        op_yoy = yoy(latest.get("op_income"), (ref or {}).get("op_income"))
    if not ref and revenue_yoy is None and op_yoy is None:
        basis = "전년 동기 자료 없음" if quarter else "비교 불가"

    # 분기 전년동기 값이 없을 때 참고할 수 있는 연간 YoY(다른 기간끼리 섞어 비교하지 않고 따로 둔다).
    annual_yoy = None
    if len(annual) >= 2:
        annual_yoy = {"label": str(annual[-1].get("label")),
                      "revenue_yoy": (annual[-1].get("revenue_yoy")
                                      if annual[-1].get("revenue_yoy") is not None
                                      else yoy(annual[-1].get("revenue"), annual[-2].get("revenue"))),
                      "op_income_yoy": (annual[-1].get("op_income_yoy")
                                        if annual[-1].get("op_income_yoy") is not None
                                        else yoy(annual[-1].get("op_income"), annual[-2].get("op_income")))}

    return {
        "label": ("최근 분기 " + str(latest.get("label"))) if quarter else ("최근 연간 " + str(latest.get("label"))),
        "period": "quarter" if quarter else "annual",
        "revenue": latest.get("revenue"), "op_income": latest.get("op_income"),
        "net_income": latest.get("net_income"), "op_margin": latest.get("op_margin"),
        "revenue_yoy": revenue_yoy, "op_income_yoy": op_yoy,
        "yoy_basis": basis, "yoy_available": bool(ref) or revenue_yoy is not None or op_yoy is not None,
        "annual_yoy": annual_yoy,
        "unit": fin.get("unit") or "억원",
    }


def technique_signal(tech: Dict[str, Any]) -> Dict[str, Any]:
    """5개 기법의 매수·중립·매도 신호를 점수화해 하나의 타이밍 의견으로 묶는다.

    buy +2 / neutral 0 / sell -2 → 합계 -10 ~ +10.
    """
    weight = {"buy": 2, "neutral": 0, "sell": -2}
    counts = {"buy": 0, "neutral": 0, "sell": 0}
    reasons: List[str] = []
    score = 0.0
    for key in ("ma", "bb", "macd", "rsi", "ichimoku"):
        t = (tech.get("techniques") or {}).get(key)
        if not t:
            continue
        b = t.get("bias") or "neutral"
        counts[b] += 1
        score += weight[b]
        tag = {"buy": "매수", "neutral": "중립", "sell": "매도"}[b]
        reasons.append(f"{t['name']} {t.get('state')}({tag})")

    score = round(max(-10.0, min(10.0, score)), 2)
    if score >= 6:
        label, grade, tone = "적극 매수 고려", 5, "strong-buy"
    elif score >= 3:
        label, grade, tone = "분할 매수 우위", 4, "buy"
    elif score >= -2.5:
        label, grade, tone = "중립·관망", 3, "neutral"
    elif score >= -5.5:
        label, grade, tone = "분할 매도·차익 실현", 2, "sell"
    else:
        label, grade, tone = "리스크 관리·관망", 1, "strong-sell"
    return {"label": label, "grade": grade, "tone": tone, "score": score,
            "counts": counts, "reasons": reasons}


def timing_advice(rows: List[Dict[str, Any]], tech: Dict[str, Any],
                  sig: Dict[str, Any]) -> Dict[str, Any]:
    """기법 종합 의견 + 실측 가격대(지지/목표/손절)로 타이밍 조언을 만든다."""
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    close = closes[-1]
    a = atr(highs, lows, closes, 14)
    a = a if a else close * 0.02
    techniques = tech.get("techniques") or {}

    def val(key: str, field: str) -> Optional[float]:
        t = techniques.get(key) or {}
        for v in t.get("values") or []:
            if v.get("label") == field:
                return v.get("value")
        return None

    ma20, ma60, ma120 = val("ma", "MA20"), val("ma", "MA60"), val("ma", "MA120")
    bb_u, bb_m, bb_l = val("bb", "상단"), val("bb", "중심"), val("bb", "하단")
    tenkan, kijun = val("ichimoku", "전환선(9)"), val("ichimoku", "기준선(26)")
    low20, low60 = min(lows[-20:]), min(lows[-60:])
    high20, high60 = max(highs[-20:]), max(highs[-60:])
    high_all, low_all = (max(highs[-252:]), min(lows[-252:])) if len(highs) >= 252 else (max(highs), min(lows))

    cands: List[Dict[str, Any]] = []

    def add(name: str, v: Optional[float]) -> None:
        if v and v > 0:
            cands.append({"name": name, "value": float(v)})

    add("20일선", ma20); add("60일선", ma60); add("120일선", ma120)
    add("볼린저 하단", bb_l); add("볼린저 중심", bb_m); add("볼린저 상단", bb_u)
    add("일목 전환선", tenkan); add("일목 기준선", kijun)
    add("20일 저점", low20); add("60일 저점", low60)
    add("20일 고점", high20); add("60일 고점", high60)
    add("52주 고점", high_all); add("52주 저점", low_all)

    # 피보나치 되돌림(최근 120봉 스윙 고·저점)과 클래식 피봇을 추가 후보로 넣는다.
    fib = fib_levels(rows, 120)
    if fib:
        for lv in fib["levels"]:
            add("피보나치 " + str(lv["ratio"]) + "%", lv["price"])
    piv = pivot_levels(highs, lows, closes)
    for pk, pname in (("s1", "피봇 S1"), ("s2", "피봇 S2"), ("r1", "피봇 R1"), ("r2", "피봇 R2")):
        add(pname, piv.get(pk))

    supports = sorted([c for c in cands if c["value"] < close * 0.995],
                      key=lambda c: c["value"], reverse=True)
    resistances = sorted([c for c in cands if c["value"] > close * 1.005],
                         key=lambda c: c["value"])

    def zone(level: float, items: List[Dict[str, Any]], names: List[str]) -> Dict[str, Any]:
        """level ±1% 안에 뭉친 지지/저항 이름을 합쳐 하나의 가격대 "로 표시."""
        group = [c["name"] for c in items if abs(c["value"] / level - 1) <= 0.012]
        merged: List[str] = []
        for nm in names + group:
            if nm and nm not in merged:
                merged.append(nm)
        return {"price": rnd(level), "basis": merged, "label": " · ".join(merged[:4])}

    if supports:
        entry1 = zone(supports[0]["value"], supports, [])
        entry1["kind"] = "1차 매수 고려(직전 지지)"
    else:
        entry1 = {"price": rnd(close * 0.97), "basis": ["단기 지지선 부재 — 변동성 기준 -3%"],
                  "label": "단기 지지선 부재(변동성 -3%)", "kind": "1차 매수 고려(직전 지지)"}
    entry2_cands = [c for c in supports if c["value"] < entry1["price"] * 0.988]
    if entry2_cands:
        entry2 = zone(entry2_cands[0]["value"], supports, [])
    else:
        entry2 = {"price": rnd(entry1["price"] - a),
                  "label": "1차 - ATR14", "basis": [f"ATR14 {rnd(a)} 만큼 완만한 2차 구간"]}
    entry2["kind"] = "2차 분할 매수(보조 지지)"

    if resistances:
        target1 = zone(resistances[0]["value"], resistances, [])
    else:
        target1 = {"price": rnd(close + 2 * a), "label": "현재가 + ATR14×2",
                   "basis": ["저항선 부재 — 변동성 기준 +2 ATR"]}
    target1["kind"] = "목표·차익실현 1차"
    t1_above = [c for c in resistances if c["value"] > target1["price"] * 1.012]
    if t1_above:
        target2 = zone(t1_above[0]["value"], resistances, [])
    else:
        target2 = {"price": rnd(target1["price"] + a),
                   "label": "1차 목표 + ATR14", "basis": ["상위 저항 부재 — 변동성 기준 확장"]}
    target2["kind"] = "목표·차익실현 2차"

    stop_price = entry1["price"] - max(a * 0.5, entry1["price"] * 0.01)
    stop = {"price": rnd(stop_price),
            "label": "직전 지지 이탈 + ATR14 보정",
            "basis": [f"1차 지지 {rnd(entry1['price'])} 아래로 이탈 시 추세 훼손",
                      f"ATR14 {rnd(a)}의 절반({rnd(a * 0.5)})만큼 여유"],
            "kind": "손절·리스크 관리선"}

    rr = None
    if stop_price and close > stop_price:
        rr = round((target1["price"] - close) / (close - stop_price), 2)
    elif stop_price and close < stop_price:
        rr = None

    c = sig.get("counts") or {}
    tone = sig.get("tone")
    lines: List[str] = []
    lines.append(f"5개 기법 중 매수 {c.get('buy', 0)} · 중립 {c.get('neutral', 0)} · "
                 f"매도 {c.get('sell', 0)} 신호로 합산 점수 {sig['score']:+.0f}/10입니다.")
    ma_bias = ((techniques.get("ma") or {}).get("bias"))
    ich_bias = ((techniques.get("ichimoku") or {}).get("bias"))
    if ma_bias == ich_bias == "buy":
        lines.append("이동평균선과 일목균형표가 함께 매수 쪽이라 중기 추세는 상승 구조입니다.")
    elif ma_bias == ich_bias == "sell":
        lines.append("이동평균선과 일목균형표가 함께 매도 쪽이라 중기 추세는 하락 구조입니다.")
    else:
        lines.append("추세 기법(이동평균선·일목균형표)의 방향이 엇갈려 추세 신뢰도가 낮습니다.")
    if tone in ("strong-buy", "buy"):
        lines.append("모멘텀(MACD·RSI)이 받쳐 주는 구간이라면 조정 시 분할로 접근하고, "
                     "추격 매수보다 지지선 확인 후 진입이 유리합니다.")
    elif tone in ("strong-sell", "sell"):
        lines.append("보유 중이라면 반등 시 비중 축소·차익 실현을, 신규 진입은 추세 전환 신호를 기다리는 편이 안전합니다.")
    else:
        lines.append("방향성이 약한 구간이라 현금 비중을 유지하며 지지·저항 돌파를 확인하는 접근이 적합합니다.")
    rsi_state = ((techniques.get("rsi") or {}).get("state"))
    if rsi_state == "과매수":
        lines.append("RSI가 과매수권이라 단기 과열 조정을 염두에 두세요.")
    elif rsi_state == "과매도":
        lines.append("RSI가 과매도권이라 기술적 반등 가능성을 함께 봅니다.")
    if ((techniques.get("bb") or {}).get("state")) == "밴드 수축(스퀴즈)":
        lines.append("볼린저 밴드가 수축해 있어 돌파 방향이 나오는 쪽으로 움직임이 커질 수 있습니다.")

    return {
        "verdict": sig["label"], "grade": sig["grade"], "tone": tone, "score": sig["score"],
        "counts": c, "rationale": lines,
        "levels": {"entry1": entry1, "entry2": entry2, "target1": target1,
                   "target2": target2, "stop": stop, "atr14": rnd(a), "risk_reward": rr},
        "disclaimer": ("기술적 지표 기반 참고용 분석입니다. 미래 수익을 보장하지 않으며, "
                       "최종 투자 판단과 그 결과의 책임은 투자자 본인에게 있습니다."),
    }


def pct(a: Optional[float], b: Optional[float], digits: int = 2) -> Optional[float]:
    if a is None or b in (None, 0):
        return None
    return round((a / b - 1) * 100, digits)


def rnd(x: Optional[float], digits: int = 2) -> Optional[float]:
    return None if x is None else round(x, digits)


def last(seq: Sequence[Optional[float]]) -> Optional[float]:
    for v in reversed(seq):
        if v is not None:
            return v
    return None


# --------------------------------------------------------------------------------------
# 기술적 지표 묶음 + 시그널 스코어
# --------------------------------------------------------------------------------------

def technical_block(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """일봉 rows 로부터 지표·추세·시그널을 계산한다."""
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    vols = [r["v"] for r in rows]

    ma5, ma20, ma60, ma120, ma200 = (sma(closes, n) for n in (5, 20, 60, 120, 200))
    rsis = rsi(closes, 14)
    macd_line, macd_sig, macd_hist = macd(closes)
    bb_u, bb_m, bb_l = bollinger(closes, 20, 2)

    close = closes[-1]
    prev = closes[-2] if len(closes) > 1 else None
    cur = {
        "ma5": last(ma5), "ma20": last(ma20), "ma60": last(ma60), "ma120": last(ma120),
        "ma200": last(ma200),
        "rsi14": last(rsis),
        "macd": last(macd_line), "macd_signal": last(macd_sig), "macd_hist": last(macd_hist),
        "bb_upper": last(bb_u), "bb_mid": last(bb_m), "bb_lower": last(bb_l),
    }

    # 이동평균 대비 위치(%)
    pos = {k: pct(close, cur[v]) for k, v in
           (("ma5", "ma5"), ("ma20", "ma20"), ("ma60", "ma60"), ("ma120", "ma120"),
            ("ma200", "ma200"))}

    # 이동평균 배열
    m20, m60, m120 = cur["ma20"], cur["ma60"], cur["ma120"]
    if None not in (m20, m60, m120):
        if close > m20 > m60 > m120:
            alignment = "정배열"
        elif close < m20 < m60 < m120:
            alignment = "역배열"
        elif m20 > m60:
            alignment = "단기 우위(혼조)"
        else:
            alignment = "단기 열위(혼조)"
    else:
        alignment = "산출 불가(상장/데이터 부족)"

    # 20일선 기울기(상승/하락)
    slope20 = None
    ma20_series = [x for x in ma20 if x is not None]
    if len(ma20_series) >= 6:
        base = ma20_series[-6]
        if base:
            slope20 = round((ma20_series[-1] / base - 1) * 100, 2)

    # 추세 진단 (MA200 장기 추세 포함)
    m200 = cur.get("ma200")
    if alignment.startswith("정배열") and (slope20 or 0) > 0 and (m200 is None or close > m200):
        trend = "상승 추세(정배열)"
    elif alignment.startswith("역배열") and (slope20 or 0) < 0 and (m200 is None or close < m200):
        trend = "하락 추세(역배열)"
    elif m200 and close < m200 and (slope20 or 0) < 0:
        trend = "장기 하락(MA200 아래)"
    elif m200 and close > m200 and (slope20 or 0) > 0:
        trend = "장기 상승(MA200 위)"
    elif m60 and close > m60 and (slope20 or 0) > 0:
        trend = "상승 흐름(조정 후 반등)"
    elif m60 and close < m60 and (slope20 or 0) < 0:
        trend = "하락 흐름(반등 실패)"
    else:
        trend = "횡보·혼조"

    # 거래량 비율 (당일 / 직전 20일 평균)
    vol_ratio = None
    if len(vols) >= 21:
        base_vols = vols[-21:-1]
        avg20 = sum(base_vols) / len(base_vols)
        if avg20 > 0:
            vol_ratio = round(vols[-1] / avg20, 2)

    # 볼린저밴드 내 위치 (%B)
    percent_b = None
    if cur["bb_upper"] is not None and cur["bb_lower"] is not None:
        rng_ = cur["bb_upper"] - cur["bb_lower"]
        if rng_ > 0:
            percent_b = round((close - cur["bb_lower"]) / rng_ * 100, 1)

    # 지지/저항: 최근 20·60거래일 스윙 저점/고점
    support1 = min(lows[-20:]) if len(lows) >= 20 else min(lows)
    support2 = min(lows[-60:]) if len(lows) >= 60 else min(lows)
    resist1 = max(highs[-20:]) if len(highs) >= 20 else max(highs)
    resist2 = max(highs[-60:]) if len(highs) >= 60 else max(highs)

    # 52주 고저(최근 252거래일). 지수는 2년치를 받으므로 전체 구간이 아니라 52주만 사용한다.
    win = 252
    high52 = max(highs[-win:]) if len(highs) >= win else max(highs)
    low52 = min(lows[-win:]) if len(lows) >= win else min(lows)

    # ---- 시그널 스코어 (기술적 지표 합성) ----
    score = 0.0
    reasons: List[str] = []
    r = cur["rsi14"]
    if r is not None:
        if r <= 30:
            score += 2.0
            reasons.append(f"RSI {r:.1f} 과매도")
        elif r <= 40:
            score += 1.0
            reasons.append(f"RSI {r:.1f} 약세권")
        elif r >= 70:
            score -= 2.0
            reasons.append(f"RSI {r:.1f} 과매수")
        elif r >= 60:
            score -= 0.5
            reasons.append(f"RSI {r:.1f} 강세권")
    h = cur["macd_hist"]
    if h is not None:
        if h > 0:
            score += 1.0
            reasons.append("MACD 히스토그램 양전")
        else:
            score -= 1.0
            reasons.append("MACD 히스토그램 음전")
    hist_series = [x for x in macd_hist if x is not None]
    if len(hist_series) >= 4:
        if hist_series[-1] > 0 >= hist_series[-2]:
            score += 1.0
            reasons.append("MACD 골든크로스 발생")
        elif hist_series[-1] < 0 <= hist_series[-2]:
            score -= 1.0
            reasons.append("MACD 데드크로스 발생")
    if m20 and m60:
        if close > m20 > m60:
            score += 1.0
            reasons.append("주가·20일선 > 60일선")
        elif close < m20 < m60:
            score -= 1.0
            reasons.append("주가·20일선 < 60일선")
    if percent_b is not None:
        if percent_b <= 0:
            score += 1.5
            reasons.append("볼린저 하단 이탈")
        elif percent_b >= 100:
            score -= 1.5
            reasons.append("볼린저 상단 돌파")
    if vol_ratio is not None and prev is not None:
        if vol_ratio >= 1.5:
            if close > prev:
                score += 0.5
                reasons.append(f"거래량 {vol_ratio:.1f}배 동반 상승")
            elif close < prev:
                score -= 0.5
                reasons.append(f"거래량 {vol_ratio:.1f}배 동반 하락")

    if score >= 3.5:
        signal, grade = "강한 매수", 5
    elif score >= 1.5:
        signal, grade = "분할 매수", 4
    elif score > -1.5:
        signal, grade = "관망", 3
    elif score > -3.5:
        signal, grade = "분할 매도", 2
    else:
        signal, grade = "매도", 1

    return {
        "close": rnd(close),
        "prev_close": rnd(prev),
        "change": rnd(closes[-1] - prev) if prev is not None else None,
        "change_pct": pct(closes[-1], prev),
        "ma": {k: rnd(v) for k, v in cur.items() if k.startswith("ma") and k != "macd"},
        "ma_position_pct": pos,
        "ma_alignment": alignment,
        "ma20_slope_pct": slope20,
        "rsi14": rnd(cur["rsi14"], 1),
        "macd": {k: rnd(cur[k], 3) for k in ("macd", "macd_signal", "macd_hist")},
        "bollinger": {
            "upper": rnd(cur["bb_upper"]), "mid": rnd(cur["bb_mid"]),
            "lower": rnd(cur["bb_lower"]), "percent_b": percent_b,
        },
        "volume_ratio": vol_ratio,
        "volume_avg20": round(sum(vols[-21:-1]) / 20) if len(vols) >= 21 else None,
        "support": {"s1": rnd(support1), "s2": rnd(support2)},
        "resistance": {"r1": rnd(resist1), "r2": rnd(resist2)},
        "high52": rnd(high52),
        "low52": rnd(low52),
        "from_high52_pct": pct(close, high52),
        "trend": trend,
        "signal": {"label": signal, "grade": grade, "score": rnd(score, 2),
                   "reasons": reasons[:6]},
        "spark": [rnd(c) for c in closes[-60:]],
    }


def _px(v: Any) -> Optional[float]:
    """가격 표기 — 소수점이 0이면 정수로 써서 JSON 을 가볍게 한다(원화 가격은 모두 정수)."""
    x = num(v)
    if x is None:
        return None
    x = round(x, 2)
    return int(x) if float(x).is_integer() else x


def candles_for_chart(rows: List[Dict[str, Any]], days: int = CANDLE_DAYS) -> Dict[str, Any]:
    """차트용 압축 일봉(최근 days 거래일)."""
    sel = rows[-days:]
    return {
        "time": [r["t"] for r in sel],
        "open": [_px(r["o"]) for r in sel],
        "high": [_px(r["h"]) for r in sel],
        "low": [_px(r["l"]) for r in sel],
        "close": [_px(r["c"]) for r in sel],
        "volume": [round(r["v"]) for r in sel],
    }


# --------------------------------------------------------------------------------------
# 마지막 일봉 보완 — Yahoo 가 당일 시·고·저를 0/종가로 주는 경우
# --------------------------------------------------------------------------------------

# 네이버 일봉(siseJson) 심볼 — 국내 지수
NAVER_INDEX_SYMBOL = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ"}
# CNBC 심볼 — 해외 지수의 당일 시·고·저 보완
CNBC_INDEX_SYMBOL = {"STOXX50E": ".STOXX50E", "N225": ".N225", "HSI": ".HSI",
                     "SSEC": ".SSEC", "NIFTY": ".NSEI", "SP500": ".SPX"}


def _flat_bar(bar: Dict[str, Any]) -> bool:
    """시·고·저가 모두 종가와 같거나 0인 퇴화 봉인가."""
    o, h, l, c = bar["o"], bar["h"], bar["l"], bar["c"]
    if h <= 0 or l <= 0:
        return True
    return abs(h - l) <= 1e-9 and abs(h - c) <= 1e-9 and abs(o - c) <= 1e-9


def fill_missing_index_days(spec: Dict[str, str], rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """야후가 최근 확정 거래일 봉을 비워 보낼 때(예: ^KS11 12-08 종가 null) 국내 지수는 네이버 일봉으로 채운다.

    채우는 대상은 '오늘보다 앞선 확정 거래일' 중 최근 10일 안에서 비어 있는 날뿐이다
    (장중에 만들어지는 오늘 봉은 넣지 않는다). 오늘 장중 봉이 이미 rows 에 들어 있어도
    그 앞의 빈 날까지 채워야 전일 종가(prev_close)가 엉뚱한 날 종가로 잡히지 않으므로,
    합친 뒤 시간순으로 정렬한다.
    """
    kr_symbol = NAVER_INDEX_SYMBOL.get(spec.get("key"))
    if not kr_symbol or not rows:
        return rows
    tz_kst = dt.timezone(dt.timedelta(hours=9))

    def _day(bar: Dict[str, Any]) -> dt.date:
        return dt.datetime.fromtimestamp(bar["t"], dt.timezone.utc).astimezone(tz_kst).date()

    today = dt.datetime.now(tz_kst).date()
    have = {_day(r) for r in rows}
    # 최근 10일 안에서 빠진 확정 거래일만 채운다 — 오래된 이력은 건드리지 않는다.
    floor = today - dt.timedelta(days=10)
    if not any(floor < d < today for d in have):
        return rows                     # 최근 구간이 통째로 비었으면 손대지 않는다
    nav = naver_daily(kr_symbol, days=20)
    add: List[Dict[str, Any]] = []
    for day, r in sorted(nav.items()):
        try:
            d = dt.date.fromisoformat(day)
        except ValueError:
            continue
        if d <= floor or d >= today or d in have or r["c"] <= 0 or r["h"] < r["l"]:
            continue
        add.append({"t": int(dt.datetime.combine(d, dt.time(9, 0), tz_kst).timestamp()),
                    "o": r["o"], "h": max(r["h"], r["c"], r["o"]),
                    "l": min(r["l"], r["c"], r["o"]), "c": r["c"], "v": r["v"]})
    if add:
        log(f"빠진 확정 봉 보완 {spec['key']} +{len(add)}봉 ← NAVER 일봉(siseJson) "
            f"({', '.join(dt.datetime.fromtimestamp(r['t'], tz_kst).date().isoformat() for r in add)})")
        # 오늘 장중 봉 뒤에 붙이면 순서가 깨져 prev_close 가 틀어지므로 시간순으로 합친다.
        return sorted(rows + add, key=lambda r: r["t"])
    return rows


def last_bar_patch(spec: Dict[str, str], rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """마지막 일봉이 퇴화(점)일 때 실제 OHLCV 로 보완한다. 불가능하면 None."""
    if not rows:
        return None
    bar = rows[-1]
    if not _flat_bar(bar):
        return None
    day = dt.datetime.fromtimestamp(bar["t"], dt.timezone.utc).date().isoformat()

    # 1) 국내 지수 → 네이버 일봉
    kr_symbol = NAVER_INDEX_SYMBOL.get(spec.get("key"))
    if kr_symbol:
        row = naver_daily(kr_symbol).get(day)
        if row and row["c"] > 0 and row["h"] >= row["l"]:
            o, h, l, c = row["o"], row["h"], row["l"], row["c"]
            return {"o": o, "h": max(h, c, o), "l": min(l, c, o), "c": c,
                    "v": row["v"], "date": day, "source": "NAVER 일봉(siseJson)"}

    # 2) 해외 지수 → CNBC 당일 호가
    cn = CNBC_INDEX_SYMBOL.get(spec.get("key"))
    if cn:
        q = _cnbc_quotes([cn]).get(cn) or {}
        o, h, l = _num_from(q.get("open")), _num_from(q.get("high")), _num_from(q.get("low"))
        last = _num_from(q.get("last"))
        m = re.match(r"(\d{4}-\d{2}-\d{2})", str(q.get("last_time") or ""))
        qday = m.group(1) if m else None
        if None not in (o, h, l, last) and o and h and l and last and (qday is None or qday == day):
            vol = _num_from(q.get("volume")) or 0.0
            return {"o": o, "h": max(h, last, o), "l": min(l, last, o), "c": last,
                    "v": vol, "date": day, "source": "CNBC quote"}
    return None


# --------------------------------------------------------------------------------------
# 매집 세력 포착 — 거래량 폭증 대비 주가가 눌린 종목
# --------------------------------------------------------------------------------------
# 사용자 정의(2026-12-05 개정)
#   · 30일 단일 기준이 '이미 많이 오른 종목'을 잡는다는 지적에 따라 5일 · 10일 · 20일 세 기간으로 나눈다.
#   조건 1: 최근 N영업일(N=5·10·20) '평균' 거래량이 직전 60영업일(최근 N영업일 제외) 평균의 3배 이상인 종목
#   조건 2: 조건 1을 충족하면서 같은 N영업일 주가 등락률이 +3.0% 이하(<= 3.0%, 하락·보합 포함)인 종목
# 비교 기준은 최근 N영업일 바로 앞의 60영업일(candles[n-N-60:n-N])이며 최근 N영업일과 절대 겹치지 않는다.
# 봉이 모자라면 남아 있는 직전 구간을 그대로 평소 기준으로 쓴다(base_days_used).
VS_PERIODS = (5, 10, 20)  # 기간 세분화 — 5일 단타·10일 단기·20일 스윙
VS_DEFAULT_PERIOD = 5     # 화면 기본 선택 기간
VS_BASE_DAYS = 60         # '평소' 기준 — 최근 N영업일 직전의 3개월(60영업일, 최근 N영업일 제외)
VS_MULT = 3.0             # 조건 1: N일 평균 거래량이 평소 대비 3배 이상
VS_NEAR_MULT = 1.5        # 참고: 1.5배 이상~3배 미만(조건 충족 아님)
VS_PRICE_CAP = 3.0        # 조건 2: 같은 기간 주가 등락률 +3.0% 이하
VS_REF_TOP = 10           # 참고 목록 — N일 평균 배수 상위 10종목


def vs_rule_text(days: int) -> str:
    return (f"최근 {days}영업일 평균 거래량 ÷ 직전 {VS_BASE_DAYS}영업일(최근 {days}영업일 제외) "
            f"평균 거래량 ≥ {VS_MULT:.1f}배 · 최근 {days}영업일 주가 등락률 ≤ +{VS_PRICE_CAP:.1f}%")


VS_RULE_TEXT = vs_rule_text(VS_DEFAULT_PERIOD)


def volume_surge_period(candles: Optional[Dict[str, Any]], days: int) -> Dict[str, Any]:
    """일봉(250봉)에서 기간 N영업일 기준 '거래량 폭증 + 주가 눌림' 지표를 계산한다.

    * 평균 배수(avg_vol_ratio)   = 최근 N영업일 평균 거래량 ÷ 직전 60영업일(최근 N영업일 제외) 평균 거래량
    * 거래량 배수(max_vol_ratio) = 최근 N영업일 일별 거래량 최대값 ÷ 같은 직전 60영업일 평균 거래량(보조 지표)
    * 주가 등락률(price_change_recent_pct) = N영업일 전 종가 → 최신 종가
    """
    if not candles:
        return {"available": False, "recent_days": days, "reason": "일봉 없음"}
    times = candles.get("time") or []
    closes = candles.get("close") or []
    vols = candles.get("volume") or []
    n = min(len(times), len(closes), len(vols))
    if n < days + 1:
        return {"available": False, "recent_days": days, "reason": f"일봉 부족({n}봉 < {days + 1}봉)"}

    # 직전 60영업일 = 최근 N영업일 바로 앞 구간. 봉이 모자라면 남은 구간을 쓴다.
    base_start = max(0, n - days - VS_BASE_DAYS)
    base = [float(v or 0) for v in vols[base_start: n - days]]
    recent = [float(v or 0) for v in vols[n - days:]]
    if not base or not recent:
        return {"available": False, "recent_days": days, "reason": "비교 구간 일봉 없음"}
    base_avg = sum(base) / len(base)
    if base_avg <= 0:
        return {"available": False, "recent_days": days, "reason": f"직전 {VS_BASE_DAYS}영업일 평균 거래량 0"}

    max_vol = max(recent)
    max_pos = recent.index(max_vol)          # 최근 N영업일 구간 안 위치
    surge_idx = n - days + max_pos           # 전체 일봉 기준 위치
    max_ratio = max_vol / base_avg
    avg_ratio = (sum(recent) / len(recent)) / base_avg
    surge_count = sum(1 for v in recent if base_avg > 0 and v / base_avg >= VS_MULT)

    price_change = pct(closes[-1], closes[n - days - 1])
    surge_day_change = pct(closes[surge_idx], closes[surge_idx - 1]) if surge_idx > 0 else None
    since_surge = pct(closes[-1], closes[surge_idx - 1]) if surge_idx > 0 else None
    surge_date = dt.datetime.fromtimestamp(times[surge_idx], dt.timezone.utc).date().isoformat()

    # 주 기준은 'N일 평균 거래량 배수', 일별 최대 배수는 보조 참고치.
    # 저장·표시하는 소수 2자리 값(avg_ratio_r)으로 조건을 판정한다 — 원값이 2.996 이면 화면에는 3.00배로 보이는데
    # 조건 1은 '3배 미만'으로 떨어지는 경계 반올림 오차를 막는다(엑스게이트 356680 사례, 2026-12-10 관찰).
    avg_ratio_r = rnd(avg_ratio, 2)
    cond1 = avg_ratio_r >= VS_MULT
    cond2 = bool(cond1 and price_change is not None and price_change <= VS_PRICE_CAP)
    return {
        "available": True,
        "recent_days": days,
        "base_days": VS_BASE_DAYS,
        "base_days_used": len(base),
        "base_avg_volume": round(base_avg),
        "recent_avg_volume": round(sum(recent) / len(recent)),
        "max_volume": round(max_vol),
        "max_vol_ratio": rnd(max_ratio, 2),
        "avg_vol_ratio": avg_ratio_r,
        "surge_count": sum(1 for v in recent if base_avg > 0 and rnd(v / base_avg, 2) >= VS_MULT),
        "surge_date": surge_date,
        "surge_day_close": rnd(closes[surge_idx]),
        "surge_day_change_pct": surge_day_change,
        "price_change_recent_pct": price_change,
        "price_change_20d_pct": price_change,   # (호환) 예전 화면·기존 데이터 키
        "price_change_since_surge_pct": since_surge,
        "multiple_rule": VS_MULT,
        "price_cap_pct": VS_PRICE_CAP,
        "cond1": cond1,
        "cond2": cond2,
        "near": bool(VS_NEAR_MULT <= avg_ratio_r < VS_MULT),
    }


def volume_surge_block(candles: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """종목 하나의 매집 지표 — 5일·10일·20일 세 기간을 함께 담는다."""
    periods = {str(d): volume_surge_period(candles, d) for d in VS_PERIODS}
    ready = [p for p in periods.values() if p.get("available")]
    if not ready:
        return {"available": False, "reason": (periods[str(VS_PERIODS[0])] or {}).get("reason") or "일봉 없음",
                "default_period": VS_DEFAULT_PERIOD, "periods": periods}
    return {"available": True, "default_period": VS_DEFAULT_PERIOD, "periods": periods}


def volume_surge_summary(stocks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """화면 상단용 요약 — 기간(5·10·20일)마다 조건별 종목 코드·건수·참고 목록."""
    def pblock(s, days):
        return (((s.get("volume_surge") or {}).get("periods") or {}).get(str(days)) or {})

    periods_out: Dict[str, Any] = {}
    asof = None
    for days in VS_PERIODS:
        rows = [s for s in stocks if pblock(s, days).get("available")]
        # 주 기준은 N일 평균 거래량 배수(내림차순).
        key = lambda s: (-(pblock(s, days).get("avg_vol_ratio") or 0),
                         -(pblock(s, days).get("max_vol_ratio") or 0), str(s.get("code")))
        cond1 = sorted([s for s in rows if pblock(s, days).get("cond1")], key=key)
        cond2 = sorted([s for s in rows if pblock(s, days).get("cond2")], key=key)
        # 참고 목록 = 조건 1 미충족 중 N일 평균 배수 상위 10종목
        refs = sorted([s for s in rows if not pblock(s, days).get("cond1")], key=key)[:VS_REF_TOP]
        for s in rows:
            sd = pblock(s, days).get("surge_date")
            if sd and (not asof or sd > asof):
                asof = sd
        periods_out[str(days)] = {
            "recent_days": days,
            "base_days": VS_BASE_DAYS,
            "multiple": VS_MULT,
            "near_multiple": VS_NEAR_MULT,
            "price_cap_pct": VS_PRICE_CAP,
            "main_metric": "avg_vol_ratio",
            "formula": vs_rule_text(days),
            "universe": len(stocks),
            "counts": {"universe": len(stocks), "cond1": len(cond1), "cond2": len(cond2),
                       "near": len(refs)},
            "cond1": [s["code"] for s in cond1],
            "cond2": [s["code"] for s in cond2],
            "near": [{"code": s["code"], "name": s.get("name"),
                      "multiple": pblock(s, days).get("avg_vol_ratio"),
                      "avg_multiple": pblock(s, days).get("avg_vol_ratio"),
                      "max_multiple": pblock(s, days).get("max_vol_ratio")}
                     for s in refs],
            "note": (f"조건 1은 최근 {days}영업일 '평균' 거래량이 직전 {VS_BASE_DAYS}영업일(최근 {days}영업일 제외) "
                     f"평균의 {VS_MULT:.1f}배 이상인 종목, 조건 2는 그중 같은 기간 주가 등락률이 +{VS_PRICE_CAP:.0f}% "
                     f"이하로 눌린 종목(매집 의심)입니다. 참고 목록은 조건 1 미충족 종목의 {days}일 평균 배수 "
                     f"상위 {VS_REF_TOP}개이며 조건 1·2 결과와 섞지 않습니다."),
        }

    base = periods_out[str(VS_DEFAULT_PERIOD)]
    return {
        "asof": asof,
        "default_period": VS_DEFAULT_PERIOD,
        "periods_list": list(VS_PERIODS),
        "rule": {"recent_days": VS_DEFAULT_PERIOD, "base_days": VS_BASE_DAYS, "multiple": VS_MULT,
                 "near_multiple": VS_NEAR_MULT, "price_cap_pct": VS_PRICE_CAP,
                 "main_metric": "avg_vol_ratio", "periods": list(VS_PERIODS)},
        "formula": base["formula"],
        "universe": len(stocks),
        "counts": base["counts"],          # (호환) 기본 기간(5일) 건수
        "cond1": base["cond1"],            # (호환) 기본 기간(5일)
        "cond2": base["cond2"],
        "near": base["near"],
        "note": (f"기간을 5일·10일·20일로 나눠 봅니다(기본 {VS_DEFAULT_PERIOD}일). "
                 f"조건 1은 최근 N영업일 '평균' 거래량이 직전 {VS_BASE_DAYS}영업일 평균의 {VS_MULT:.1f}배 이상, "
                 f"조건 2는 그중 같은 기간 주가 등락률이 +{VS_PRICE_CAP:.0f}% 이하로 눌린 종목입니다. "
                 f"참고 목록은 조건 1 미충족 종목의 N일 평균 배수 상위 {VS_REF_TOP}개입니다."),
        "periods": periods_out,
    }


# --------------------------------------------------------------------------------------
# 4대 검증 전략 — 종목 발굴 프리셋용 지표
# --------------------------------------------------------------------------------------
# 1) 듀얼 모멘텀(12-1): 최근 1년 수익률에서 직전 1개월을 뺀 상대 모멘텀 + 지수 MA200 시장 필터
# 2) 가치 + 퀄리티(한국형 마법공식): 저PER·저PBR(가치) + ROE·이익률(퀄리티) 백분위 결합
# 3) 신고가 돌파 · VCP 눌림목: 52주 고점 근접 + ATR 축소 + 거래량 돌파 / MA20·MA50 위 눌림
# 4) 외국인·기관 쌍끌이 + 정배열: 외국인·기관 동반 순매수 + MA20 > MA60 (수급 미제공 시 정배열+거래량)
ST_MOM_MIN_BARS = 240      # 12-1 모멘텀에 필요한 최소 일봉(약 1년)
ST_NEAR_HIGH_PCT = -10.0   # 52주 고점 -10% 이내 = 돌파 후보(신고가 근접)
ST_NEAR_HIGH_VCP = -15.0   # VCP 눌림목은 고점 -15% 이내까지 허용
ST_VCP_CONTRACT = 1.10     # ATR20/ATR60 이 이 값 이하면 단기 변동성이 확대되지 않은 구간(수축)
ST_VOL_BREAKOUT = 1.5      # 돌파 거래량 배수(당일 ÷ 20일 평균)
ST_VQ_PASS = 60.0          # 가치+퀄리티 통과 점수


def _pct_ranks(pairs: Sequence[Tuple[str, Optional[float]]], higher_better: bool = True) -> Dict[str, float]:
    """(키, 값) 목록을 0~100 백분위로 바꿔 준다. 값이 클수록 100(또는 higher_better=False면 작을수록 100)."""
    vals = [(k, float(v)) for k, v in pairs if v is not None]
    n = len(vals)
    out: Dict[str, float] = {}
    if n == 0:
        return out
    if n == 1:
        out[vals[0][0]] = 50.0
        return out
    for k, v in vals:
        less = sum(1 for _, x in vals if x < v)
        eq = sum(1 for _, x in vals if x == v)
        p = (less + 0.5 * eq) / n * 100
        out[k] = round(p if higher_better else 100 - p, 1)
    return out


def _mean(vals: Sequence[Optional[float]]) -> Optional[float]:
    xs = [float(v) for v in vals if v is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def strategy_summary(stocks: List[Dict[str, Any]], indices: List[Dict[str, Any]]) -> Dict[str, Any]:
    """4대 전략 + C7 시장·상대강도 필터의 시장 추세와 종목 수 요약(화면 상단·프리셋 배지용)."""
    trend: Dict[str, Any] = {}
    for key, label, mk in (("KOSPI", "코스피", "KR"), ("SP500", "S&P 500", "US")):
        ix = next((i for i in indices if i.get("key") == key), None) or {}
        close = ix.get("close")
        ma200 = (ix.get("ma") or {}).get("ma200")
        above = ix.get("above_ma200")
        gap = ix.get("ma200_gap_pct")
        if gap is None and close and ma200:
            gap = pct(close, ma200)
        if above is None:
            above = bool(close and ma200 and close > ma200)
        trend[mk] = {"key": key, "label": label, "close": close, "ma200": ma200,
                     "above": bool(above), "above_ma200": bool(above),
                     "position_pct": gap if gap is not None else (pct(close, ma200) if (close and ma200) else None),
                     "ma200_gap_pct": gap if gap is not None else (pct(close, ma200) if (close and ma200) else None),
                     "ret_60d_pct": ix.get("ret_60d_pct")}
    counts = {"dual_momentum": 0, "value_quality": 0, "vcp": 0, "supply_trend": 0}
    c7 = {"leaders": 0, "rs_strong": 0, "available": 0}
    for s in stocks:
        st = s.get("strategies") or {}
        for k in counts:
            if (st.get(k) or {}).get("pass"):
                counts[k] += 1
        cx = s.get("c7") or st.get("c7") or {}
        if cx.get("available") or cx.get("rs_60d") is not None:
            c7["available"] += 1
            if cx.get("rs_strong"):
                c7["rs_strong"] += 1
            if cx.get("lead") or (cx.get("state") == "lead"):
                c7["leaders"] += 1
    c7.update({"total": len(stocks), "rs_days": C7_RS_DAYS, "ma_days": C7_MA_DAYS, "rule": C7_RULE})
    return {
        "market_trend": trend,
        "counts": counts,
        "c7": c7,
        "rules": {
            "dual_momentum": (f"최근 1년 수익률에서 직전 1개월을 뺀 12-1 모멘텀(D-21 ÷ D-250 - 1) > 0, "
                              "지수 MA200 상회 여부를 함께 표시"),
            "value_quality": ("같은 시장 안에서 PER·PBR 백분위(낮을수록 우수)와 ROE·영업이익률 백분위를 "
                              "반반 합산한 0~100점. 가치·퀄리티 각 55점 이상 + 흑자만 통과"),
            "vcp": (f"52주 고점 {ST_NEAR_HIGH_PCT:.0f}% 이내 + MA20 위 + 거래량 {ST_VOL_BREAKOUT}배 돌파, "
                    f"또는 고점 {ST_NEAR_HIGH_VCP:.0f}% 이내 + MA20·MA50 위 + ATR20/ATR60 ≤ {ST_VCP_CONTRACT} "
                    "변동성 미확대 눌림목"),
            "supply_trend": ("MA20 > MA60 정배열 + 외국인·기관 순매수(둘 다 +면 '쌍끌이', 한쪽만이면 그 방향 표시). "
                             "수급이 없는 미국·ETF는 정배열 + 거래량 1.5배 이상으로 대신 판정"),
            "c7": C7_RULE,
        },
        "note": ("모든 전략은 확정 일봉·공개 수급 데이터로만 계산한 참고 지표입니다. "
                 "백분위 순위는 같은 시장(한국/미국) 안에서 매깁니다."),
    }


def apply_strategy_scores(stocks: List[Dict[str, Any]]) -> None:
    """종목별 strategies(4대 전략) 지표를 채운다. 배분위 계산이 필요해 2단계로 돌린다."""
    for s in stocks:
        c = s.get("candles") or {}
        cl = [float(x) for x in (c.get("close") or []) if x is not None]
        hi = [float(x) for x in (c.get("high") or []) if x is not None]
        lo = [float(x) for x in (c.get("low") or []) if x is not None]
        n = len(cl)
        close = s.get("close") or (cl[-1] if cl else None)

        # 1) 듀얼 모멘텀(12-1)
        mom_12_1 = pct(cl[-21], cl[0]) if n >= ST_MOM_MIN_BARS else None
        mom_1m = pct(cl[-1], cl[-21]) if n >= 21 else None
        s.setdefault("strategies", {})["dual_momentum"] = {
            "mom_12_1_pct": mom_12_1,
            "mom_1m_pct": mom_1m,
            "pass": bool(mom_12_1 is not None and mom_12_1 > 0),
            "bars": n,
        }

        # 3) 신고가 돌파 · VCP
        a20 = atr(hi, lo, cl, 20) if n > 25 else None
        a60 = atr(hi, lo, cl, 60) if n > 65 else None
        ma50 = last(sma(cl, 50)) if n >= 50 else None
        ma20 = (s.get("ma") or {}).get("ma20")
        atr_pct = rnd(a20 / close * 100, 2) if (a20 and close) else None
        contract = rnd(a20 / a60, 2) if (a20 and a60) else None
        fh = s.get("from_high52_pct")
        near_high = bool(fh is not None and fh >= ST_NEAR_HIGH_PCT)
        near_vcp = bool(fh is not None and fh >= ST_NEAR_HIGH_VCP)
        above20 = bool(close and ma20 and close > ma20)
        above50 = bool(close and ma50 and close > ma50)
        volr = s.get("volume_ratio") or 0
        rsi14 = s.get("rsi14")
        breakout = bool(near_high and above20 and volr >= ST_VOL_BREAKOUT)
        pullback = bool(near_vcp and above20 and above50 and contract is not None
                        and contract <= ST_VCP_CONTRACT and rsi14 is not None and 40 <= rsi14 <= 75)
        s["strategies"]["vcp"] = {
            "near_high": near_high,
            "near_high_vcp": near_vcp,
            "from_high52_pct": s.get("from_high52_pct"),
            "atr20_pct": atr_pct,
            "atr_contract": contract,
            "above_ma20": above20,
            "above_ma50": above50,
            "volume_ratio": volr,
            "breakout": breakout,
            "pullback": pullback,
            "stage": "돌파" if breakout else ("눌림목" if pullback else ""),
            "pass": bool(breakout or pullback),
        }

        # 4) 외국인·기관 쌍끌이 + 정배열
        sup = s.get("supply") or {}
        f0, i0 = sup.get("foreign"), sup.get("institution")
        ma60 = (s.get("ma") or {}).get("ma60")
        aligned = bool(ma20 and ma60 and ma20 > ma60)
        has_supply = (s.get("market") == "KR" and (f0 is not None or i0 is not None))
        both = bool(aligned and (f0 or 0) > 0 and (i0 or 0) > 0)
        if has_supply:
            passed = bool(aligned and ((f0 or 0) > 0 or (i0 or 0) > 0))
            basis = "외국인·기관 쌍끌이" if both else ("외국인 순매수" if (f0 or 0) > 0 else ("기관 순매수" if (i0 or 0) > 0 else ""))
        else:
            both = False
            passed = bool(aligned and volr >= ST_VOL_BREAKOUT)
            basis = "정배열 + 거래량(수급 미제공)"
        s["strategies"]["supply_trend"] = {
            "foreign": f0, "institution": i0, "unit": sup.get("unit") or "주",
            "ma20_gt_ma60": aligned, "basis": basis, "has_supply": has_supply,
            "both": both, "pass": passed,
        }

    # 2) 가치 + 퀄리티 — 같은 시장(한국/미국) 안에서 백분위
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for s in stocks:
        if (s.get("asset_type") or "STOCK") == "ETF":
            s["strategies"]["value_quality"] = {"available": False, "reason": "ETF(기업 실적 없음)", "pass": False}
            continue
        groups.setdefault(s.get("market") or "ETC", []).append(s)

    for _, rows in groups.items():
        per_r = _pct_ranks([(s["code"], s.get("per") if (s.get("per") or 0) > 0 else None) for s in rows], False)
        pbr_r = _pct_ranks([(s["code"], s.get("pbr") if (s.get("pbr") or 0) > 0 else None) for s in rows], False)
        roe_map: Dict[str, Optional[float]] = {}
        for s in rows:
            r = s.get("roe")
            if r is None:
                eps, bps = s.get("eps"), s.get("bps")
                if eps is not None and bps:
                    r = eps / bps * 100
            roe_map[s["code"]] = rnd(r, 2) if r is not None else None
        roe_r = _pct_ranks([(s["code"], roe_map.get(s["code"])) for s in rows], True)
        mar_r = _pct_ranks([(s["code"], s.get("op_margin") if s.get("op_margin") is not None else None) for s in rows], True)
        for s in rows:
            code = s["code"]
            value = _mean([per_r.get(code), pbr_r.get(code)])
            quality = _mean([roe_r.get(code), mar_r.get(code)])
            if value is None and quality is None:
                score = None
            elif value is None:
                score = quality
            elif quality is None:
                score = value
            else:
                score = round(value * 0.5 + quality * 0.5, 1)
            roe = roe_map.get(code)
            profitable = bool((roe is not None and roe > 0) or (s.get("eps") or 0) > 0)
            passed = bool(score is not None and score >= ST_VQ_PASS
                          and (value is None or value >= 55) and (quality is None or quality >= 55)
                          and profitable)
            s["strategies"]["value_quality"] = {
                "available": True,
                "value_score": value, "quality_score": quality, "score": score,
                "per_rank": per_r.get(code), "pbr_rank": pbr_r.get(code),
                "roe_rank": roe_r.get(code), "margin_rank": mar_r.get(code),
                "roe": roe, "per": s.get("per"), "pbr": s.get("pbr"),
                "profitable": profitable, "pass": passed,
            }


# --------------------------------------------------------------------------------------
# C7 시장·상대강도 필터  (김직선 3지표 백테스트 2026-12-08 결과에서 채택한 부분)
#
#   C7 = ① 지수(코스피·코스닥·S&P500)가 200일선 위인가 + ② 종목 60거래일 수익률이
#        그 시장 지수 60거래일 수익률보다 높은가(상대강도 우위)
#
#   백테스트(한국 357종목·10년)에서 이 두 조건을 함께 걸면 20일 초과수익이 +1.0%p → +2.3%p,
#   10종목 슬롯 포트폴리오 CAGR 20.1%→25.0%, MDD −58.6%→−37.6%, 샤프 0.90→1.28 로 개선됐다.
#   진입 기법(김직선 이중 돌파)의 고유 성과는 기존 13대 지표와 비슷했으므로,
#   플랫폼에는 **진입 신호가 아니라 시장/상대강도 필터**만 얹는다.
# --------------------------------------------------------------------------------------
C7_RS_DAYS = 60        # 상대강도 비교 기간(거래일)
C7_MA_DAYS = 200       # 시장 국면 판단 이동평균
C7_BENCH_KR = "KOSPI"  # 코스닥은 자기 지수, 미국은 S&P 500
C7_BENCH_US = "SP500"

# 상태별 (라벨, 점수 0~100) — 점수는 화면의 우선순위 축(0.12 가중)에 그대로 쓰인다.
C7_STATES: Dict[str, Dict[str, Any]] = {
    "lead": {"label": "🔥 시장 주도주", "short": "🔥주도", "score": 100,
             "tone": "buy", "note": "지수 200일선 위 + 60일 상대강도 우위 — C7 주도주"},
    "strong_index_weak": {"label": "⚡ 역풍 속 강세", "short": "⚡역풍강세", "score": 45,
                          "tone": "neutral", "note": "지수는 200일선 아래지만 종목은 지수보다 강함"},
    "index_only": {"label": "🌊 시장 순풍·상대 약세", "short": "🌊상대약세", "score": 40,
                   "tone": "neutral", "note": "지수는 200일선 위지만 종목이 지수를 못 따라감"},
    "weak": {"label": "🛡 약세 국면", "short": "🛡약세", "score": 10,
             "tone": "sell", "note": "지수 200일선 아래 + 60일 상대강도 열위"},
    "unknown": {"label": "— 자료 없음", "short": "—", "score": 50,
                "tone": "neutral", "note": "일봉이 60거래일보다 짧아 상대강도를 계산할 수 없음"},
}
C7_RULE = ("C7 필터 = ① 지수(코스피·코스닥·S&P 500) 200일선 위 + ② 종목 60거래일 수익률이 "
           "그 시장 지수보다 높음(상대강도 > 0). 둘 다면 주도주, 지수가 200일선 아래면 신규 매수 비중을 줄입니다. "
           "근거: 김직선 3지표 일봉 백테스트(2016~2026, 한국 357종목) — 지수 200일선 + 60일 상대강도를 "
           "함께 걸면 20일 초과수익 +1.0%p→+2.3%p, 포트폴리오 CAGR 20.1%→25.0%·MDD −58.6%→−37.6%.")


def c7_bench_key(s: Dict[str, Any]) -> str:
    """종목이 비교해야 할 지수 — 미국은 S&P 500, 국내는 상장 시장(코스피/코스닥)."""
    if (s.get("market") or "KR") == "US":
        return C7_BENCH_US
    return "KOSDAQ" if str(s.get("krx") or "").upper() == "KOSDAQ" else C7_BENCH_KR


def _c7_aligned_ret(stock_candles: Dict[str, Any], bench_candles: Dict[str, Any],
                    days: int) -> Tuple[Optional[float], Optional[float]]:
    """같은 날짜로 맞춘 뒤 종목·지수의 days거래일 수익률(%%)을 함께 돌려준다.

    두 계열의 마지막 봉 날짜가 어긋나도(휴장·시차) 실제 겹치는 봉만으로 비교해 왜곡을 막는다.
    """
    st = stock_candles.get("time") or []
    sc = stock_candles.get("close") or []
    bt = bench_candles.get("time") or []
    bc = bench_candles.get("close") or []
    if not st or not sc or not bt or not bc:
        return None, None
    bmap = {t: c for t, c in zip(bt, bc) if c is not None}
    pairs = [(t, c) for t, c in zip(st, sc) if c is not None and t in bmap]
    if len(pairs) <= days:
        return None, None
    s_cl = [p[1] for p in pairs]
    b_cl = [bmap[p[0]] for p in pairs]
    return pct(s_cl[-1], s_cl[-1 - days]), pct(b_cl[-1], b_cl[-1 - days])


def apply_c7_filter(stocks: List[Dict[str, Any]], indices: List[Dict[str, Any]]) -> Dict[str, Any]:
    """지수 200일선 위치와 종목 60일 상대강도(C7)를 채운다.

    indices 각 항목에 above_ma200 · ma200_gap_pct · ret_60d_pct 를 명시하고,
    stocks 각 항목에 rs_60d · rs_strong · c7 블록을 넣는다(화면 배지·필터·우선순위가 읽는다).
    """
    idx = {i.get("key"): i for i in (indices or []) if i.get("key")}
    blocks: Dict[str, Dict[str, Any]] = {}
    for key, ix in idx.items():
        ma200 = (ix.get("ma") or {}).get("ma200")
        close = ix.get("close")
        cl = [float(x) for x in ((ix.get("candles") or {}).get("close") or []) if x is not None]
        ret60 = pct(cl[-1], cl[-1 - C7_RS_DAYS]) if len(cl) > C7_RS_DAYS else None
        above = bool(close and ma200 and close > ma200)
        gap = pct(close, ma200) if (close and ma200) else None
        blocks[key] = {"above_ma200": above, "ma200_gap_pct": gap, "ma200": ma200,
                       "ret_60d_pct": ret60}
        # 지수 항목에도 같은 값을 명시한다(화면·다른 스크립트가 ma 안쪽을 뒤지지 않게).
        ix["above_ma200"] = above
        ix["ma200_gap_pct"] = gap
        ix["ret_60d_pct"] = ret60
        ix["c7"] = {"ma_days": C7_MA_DAYS, "rs_days": C7_RS_DAYS,
                    "above_ma200": above, "ma200_gap_pct": gap, "ret_60d_pct": ret60}

    leaders = strong = 0
    for s in stocks or []:
        key = c7_bench_key(s)
        bench = idx.get(key) or {}
        b = blocks.get(key) or {}
        bench_name = bench.get("name") or key
        sret, bret = _c7_aligned_ret(s.get("candles") or {}, bench.get("candles") or {}, C7_RS_DAYS)
        if bret is None:
            bret = b.get("ret_60d_pct")
        rs = round(sret - bret, 2) if (sret is not None and bret is not None) else None
        above = b.get("above_ma200")
        rs_strong = bool(rs is not None and rs > 0)
        if rs is None or above is None:
            state = "unknown"
        elif above and rs_strong:
            state = "lead"
        elif (not above) and rs_strong:
            state = "strong_index_weak"
        elif above and not rs_strong:
            state = "index_only"
        else:
            state = "weak"
        meta = C7_STATES[state]
        lead = state == "lead"
        note = meta["note"]
        if rs is not None and bret is not None:
            note = f"{bench_name} 60일 {bret:+.2f}% · 종목 {sret:+.2f}% → 상대강도 {rs:+.2f}%p" + \
                   (" · 지수 200일선 위" if above else " · 지수 200일선 아래")
        s["rs_60d"] = rs
        s["rs_strong"] = rs_strong
        s["c7"] = {
            "available": rs is not None,
            "bench": key, "bench_name": bench_name,
            "rs_days": C7_RS_DAYS, "ma_days": C7_MA_DAYS,
            "ret_60d_pct": rnd(sret, 2), "bench_ret_60d_pct": rnd(bret, 2),
            "rs_60d": rs, "rs_strong": rs_strong,
            "index_above_ma200": above,
            "index_ma200": b.get("ma200"),
            "index_ma200_gap_pct": b.get("ma200_gap_pct"),
            "state": state, "label": meta["label"], "short": meta["short"],
            "score": meta["score"], "tone": meta["tone"],
            "lead": lead, "note": note,
        }
        # C7 7개 조건 체크리스트 — 7/7 이 주도주이고, 5개 이상이면 '차순위'(약세장 폴백)로 본다.
        pos_pct = s.get("ma_position_pct") or {}
        ret60 = sret
        fh52 = s.get("from_high52_pct")
        vr = s.get("volume_ratio")
        checks = [
            {"key": "index_ma200", "name": "지수 200일선 위", "pass": bool(above)},
            {"key": "rs_strong", "name": "60일 상대강도 > 지수", "pass": bool(rs_strong)},
            {"key": "ret60_pos", "name": "종목 60일 수익률 > 0",
             "pass": bool(isinstance(ret60, (int, float)) and ret60 > 0)},
            {"key": "above_ma200", "name": "종목 200일선 위",
             "pass": bool(isinstance(pos_pct.get("ma200"), (int, float)) and pos_pct.get("ma200") > 0)},
            {"key": "above_ma60", "name": "종목 60일선 위",
             "pass": bool(isinstance(pos_pct.get("ma60"), (int, float)) and pos_pct.get("ma60") > 0)},
            {"key": "near_high52", "name": "52주 고점 -15% 이내",
             "pass": bool(isinstance(fh52, (int, float)) and fh52 >= -15.0)},
            {"key": "volume", "name": "거래량 20일 평균 이상",
             "pass": bool(isinstance(vr, (int, float)) and vr >= 1.0)},
        ]
        pass_count = sum(1 for c in checks if c["pass"])
        s["c7"]["checks"] = checks
        s["c7"]["pass_count"] = pass_count
        s.setdefault("strategies", {})["c7"] = {
            "pass": lead, "state": state, "score": meta["score"],
            "rs_60d": rs, "rs_strong": rs_strong,
            "index_above_ma200": above, "bench": key,
            "pass_count": pass_count,
            # 7/7 이 없거나 부족한 약세장에서 쓰는 차순위(5개 이상 + 상대강도 우위)
            "fallback": bool(pass_count >= 5 and rs is not None),
        }
        if lead:
            leaders += 1
        if rs_strong:
            strong += 1
    return {"leaders": leaders, "rs_strong": strong, "total": len(stocks or []),
            "rs_days": C7_RS_DAYS, "ma_days": C7_MA_DAYS,
            "market_above": {k: v.get("above_ma200") for k, v in blocks.items()},
            "market_ma200_gap_pct": {k: v.get("ma200_gap_pct") for k, v in blocks.items()}}


# --------------------------------------------------------------------------------------
# 수집 단계
# --------------------------------------------------------------------------------------

def collect_indices() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for spec in INDICES:
        ch = yahoo_chart(spec["symbol"], "2y")
        if not ch:
            warn(f"지수 {spec['name']}({spec['symbol']}) 시세 수집 실패")
            continue
        rows = ch["rows"]
        rows = fill_missing_index_days(spec, rows)
        patch = last_bar_patch(spec, rows)
        if patch:
            last_bar = rows[-1]
            vol = patch.get("v") or 0
            rows[-1] = {"t": last_bar["t"], "o": patch["o"], "h": patch["h"], "l": patch["l"],
                        "c": patch["c"], "v": vol if vol > 0 else last_bar["v"]}
            log(f"마지막 봉 보완 {spec['key']} {patch['date']} ← {patch['source']}")
        # 보완도 안 되는 점(시·고·저·종가가 같은) 봉은 장중 임시값이므로 차트·지표에서 뺀다.
        if len(rows) > 2 and _flat_bar(rows[-1]):
            log(f"마지막 봉이 점(시·고·저 동일) — 제외 {spec['key']} {rows[-1].get('t')}")
            rows = rows[:-1]
        tech = technical_block(rows)
        ta = technique_analysis(rows)
        sig = technique_signal(ta)
        advice = timing_advice(rows, ta, sig)
        precision = precision_block(rows, tech, sig, ta)
        candles = candles_for_chart(rows)
        if patch:
            candles["last_bar"] = {"date": patch["date"], "source": patch["source"],
                                   "patched": ["open", "high", "low"] +
                                              (["volume"] if (patch.get("v") or 0) > 0 else [])}
        out.append({
            "key": spec["key"], "name": spec["name"], "symbol": spec["symbol"],
            "market": spec["market"], "region": spec.get("region", spec["market"]),
            "currency": spec["currency"],
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "close": tech["close"], "prev_close": tech["prev_close"],
            "change": tech["change"], "change_pct": tech["change_pct"],
            "ma": tech["ma"], "ma_position_pct": tech["ma_position_pct"],
            "rsi14": tech["rsi14"], "macd": tech["macd"],
            "trend": tech["trend"], "ma_alignment": tech["ma_alignment"],
            "ma20_slope_pct": tech["ma20_slope_pct"],
            "bollinger": tech["bollinger"], "volume_ratio": tech["volume_ratio"],
            "high52": tech["high52"], "low52": tech["low52"],
            "from_high52_pct": tech["from_high52_pct"],
            "support": tech["support"], "resistance": tech["resistance"],
            "techniques": ta.get("techniques"),
            "ichimoku": ta.get("ichimoku"),
            "signal": {"label": sig["label"], "grade": sig["grade"], "score": sig["score"],
                       "tone": sig["tone"], "reasons": sig["reasons"]},
            "advice": advice,
            "precision": precision,
            "chart10": chart10_block(rows),
            "spark": tech["spark"],
            "candles": candles,
        })
        log(f"지수 수집 {spec['key']} {tech['close']} ({tech['change_pct']}%) → {sig['label']}")
    return out


def collect_fx() -> Dict[str, Any]:
    """주요 환율(달러/원·달러/엔·유로/달러·달러/위안 등)을 Yahoo 일봉으로 수집한다."""
    items: List[Dict[str, Any]] = []
    for spec in FX:
        ch = yahoo_chart(spec["symbol"], "6mo")
        if not ch or not ch["rows"]:
            warn(f"환율 {spec['pair']} 수집 실패")
            continue
        rows = ch["rows"]
        closes = [r["c"] for r in rows]
        cur = closes[-1]
        prev = closes[-2] if len(closes) > 1 else None
        items.append({
            "key": spec["key"], "name": spec["name"], "pair": spec["pair"],
            "symbol": spec["symbol"], "unit": spec["unit"], "digits": spec["digits"],
            "value": rnd(cur, spec["digits"]),
            "change": rnd(cur - prev, spec["digits"]) if prev is not None else None,
            "change_pct": pct(cur, prev),
            "high20": rnd(max(closes[-20:]), spec["digits"]) if len(closes) >= 20 else None,
            "low20": rnd(min(closes[-20:]), spec["digits"]) if len(closes) >= 20 else None,
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "spark": [rnd(c, spec["digits"]) for c in closes[-60:]],
        })
        log(f"환율 {spec['pair']} {cur}")
    return {"items": items,
            "note": ("주요 환율은 Yahoo Finance 일봉 종가(지연) 기준입니다. 원/달러는 1달러당 원화, "
                     "달러/엔은 1달러당 엔, 유로/달러·달러/위안은 1단위당 달러·위안 표기이며, "
                     "달러 인덱스(DXY)는 주요 통화 대비 달러 가치를 지수화한 값(pt)입니다.")}


def collect_liquidity() -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for spec in LIQUIDITY:
        ch = yahoo_chart(spec["symbol"], "1y")
        if not ch:
            warn(f"유동성 지표 {spec['name']}({spec['symbol']}) 수집 실패")
            continue
        rows = ch["rows"]
        closes = [r["c"] for r in rows]
        cur = closes[-1]
        prev = closes[-2] if len(closes) > 1 else None
        chg20 = pct(cur, closes[-21]) if len(closes) > 21 else None
        d20 = round(cur - closes[-21], 4) if len(closes) > 21 else None
        items.append({
            "key": spec["key"], "name": spec["name"], "symbol": spec["symbol"],
            "unit": spec["unit"], "kind": spec["kind"], "digits": spec["digits"],
            "value": rnd(cur, spec["digits"]),
            "change": rnd(cur - prev, spec["digits"]) if prev is not None else None,
            "change_pct": pct(cur, prev),
            "change_20d": rnd(d20, spec["digits"]) if spec["kind"] == "rate" else chg20,
            "change_20d_type": "pp" if spec["kind"] == "rate" else "%",
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "spark": [rnd(c, spec["digits"]) for c in closes[-60:]],
        })
        log(f"유동성 {spec['key']} {cur}")

    temp = liquidity_temperature(items)
    return {
        "indicators": items,
        "temperature": temp,
        "note": ("유동성 온도는 미국 10년물 금리·달러인덱스·달러/원·VIX·금·유가의 최근 20거래일 변화와 "
                 "VIX 절대수준을 가중 합산한 자체 산식(참고용)입니다. 투자 판단의 근거로 쓰기 위한 "
                 "정량 모델이 아니며, 원천 데이터의 기준시각은 각 지표의 asof를 따릅니다."),
    }


def _cnbc_quotes(symbols: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """CNBC quote API(공개)로 시장 호가를 받는다. 국채금리는 이 한 곳에서 통일해 수집한다."""
    url = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols="
           + urllib.parse.quote("|".join(symbols))
           + "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
    data = get_json(url, retries=2, timeout=25)
    out: Dict[str, Dict[str, Any]] = {}
    res = ((data or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote")
    if isinstance(res, dict):
        res = [res]
    for q in res or []:
        if isinstance(q, dict) and q.get("symbol"):
            out[q["symbol"]] = q
    return out


def _num_from(s: Any) -> Optional[float]:
    if s is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(s).replace(",", ""))
    return float(m.group(0)) if m else None


def _treasury_yields() -> Optional[Dict[str, Any]]:
    """미국 재무부 일별 수익률곡현(XML, 공식)으로 2·10·30년물을 교차검증한다."""
    now = dt.datetime.now().astimezone()
    prev_month_end = now.replace(day=1) - dt.timedelta(days=1)
    months = [now.strftime("%Y%m"), prev_month_end.strftime("%Y%m")]
    fields = {"2Y": "BC_2YEAR", "10Y": "BC_10YEAR", "30Y": "BC_30YEAR"}
    best: Optional[Dict[str, Any]] = None
    for month in months:
        raw = http_get(TREASURY_XML.format(month=month), retries=2, timeout=30)
        if not raw:
            continue
        txt = raw.decode("utf-8", "replace")
        for block in re.findall(r"<m:properties>(.*?)</m:properties>", txt, re.S):
            dm = re.search(r"<d:NEW_DATE[^>]*>(.*?)</d:NEW_DATE>", block)
            if not dm:
                continue
            date = dm.group(1)[:10]
            vals: Dict[str, float] = {}
            for k, tag in fields.items():
                vm = re.search(rf"<d:{tag}[^>]*>(.*?)</d:{tag}>", block)
                v = _num_from(vm.group(1)) if vm else None
                if v is not None:
                    vals[k] = v
            if len(vals) == len(fields) and (best is None or date > best["date"]):
                best = {"date": date, "values": vals}
    return best


def collect_bonds() -> Dict[str, Any]:
    """주요국 국채금리 + 금리차 해석 카드. 수집한 실제 호가만 사용한다."""
    quotes = _cnbc_quotes([b["symbol"] for b in BOND_YIELDS])
    items: List[Dict[str, Any]] = []
    for spec in BOND_YIELDS:
        q = quotes.get(spec["symbol"]) or {}
        last = _num_from(q.get("last"))
        if last is None:
            warn(f"국채금리 {spec['name']}({spec['symbol']}) 미수집 — 화면에서 제외")
            continue
        chg = _num_from(q.get("change"))
        prev = _num_from(q.get("previous_day_closing"))
        if chg is None and prev is not None:
            chg = round(last - prev, 4)          # 전일 대비 필드가 비어 있으면 종가 차이로 계산
        if chg is not None:
            prev = round(last - chg, 4)          # 표시용 직전값은 값−변동으로 맞춰 일관성 유지
        items.append({
            "key": spec["key"], "country": spec["country"], "market": spec["market"],
            "name": spec["name"], "tenor": spec["tenor"], "symbol": spec["symbol"],
            "value": round(last, 3), "prev": rnd(prev, 3), "change": rnd(chg, 4),
            "bp": rnd(chg * 100, 1) if chg is not None else None,
            "unit": "%", "asof": q.get("last_time"),
            "source": "CNBC(Tradeweb)", "exchange": q.get("exchange"),
        })
        log(f"국채금리 {spec['country']} {spec['tenor']} {last}% ({chg})")

    ust = _treasury_yields()
    if ust:
        for it in items:
            key = {"US2Y": "2Y", "US10Y": "10Y", "US30Y": "30Y"}.get(it["key"])
            if key and key in ust["values"]:
                it["official"] = {"value": ust["values"][key], "asof": ust["date"],
                                  "source": "미국 재무부 일별 수익률곡선"}
    else:
        warn("미국 재무부 수익률곡선(XML) 교차검증 실패 — CNBC 호가만 표시합니다.")

    by = {i["key"]: i for i in items}

    def spread(key: str, name: str, a: str, b: str, note: str, invert_note: str,
               invert_level: float = 0.0) -> Optional[Dict[str, Any]]:
        x, y = by.get(a), by.get(b)
        if not x or not y:
            return None
        v = round(x["value"] - y["value"], 3)
        return {"key": key, "name": name, "value": v, "unit": "%p", "bp": round(v * 100, 1),
                "parts": [{"country": x["country"], "tenor": x["tenor"], "value": x["value"],
                           "asof": x["asof"]},
                          {"country": y["country"], "tenor": y["tenor"], "value": y["value"],
                           "asof": y["asof"]}],
                "interpretation": note if v > invert_level else invert_note}

    spreads = [s for s in (
        spread("KR_US_10Y", "한미 금리차 (한국 10년 − 미국 10년)", "KR10Y", "US10Y",
               "한국 금리가 미국보다 높습니다. 외국인 자금 유입에 우호적인 방향이지만, "
               "국내 경기·재정 리스크 프리미엄이 반영된 결과일 수도 있습니다.",
               "미국 금리가 한국보다 높습니다. 원화 자금의 해외 이탈 압력과 환율 상방 요인으로 "
               "해석되는 구간입니다."),
        spread("US_10Y_2Y", "미국 장단기 금리차 (10년 − 2년)", "US10Y", "US2Y",
               "장단기 스프레드가 정상(+) 구간입니다. 경기 확장 기대가 유지되는 모습입니다.",
               "장단기 금리가 역전(−)된 구간입니다. 과거 경기 둔화 신호로 해석되어 온 지표입니다."),
        spread("US_30Y_10Y", "미국 장기 금리차 (30년 − 10년)", "US30Y", "US10Y",
               "장기물에 기간 프리미엄이 붙어 있습니다(가팔라짐).",
               "장기물 금리가 더 낮은 역전 구간입니다(평탄화·역전)."),
    ) if s]

    missing = [b["name"] for b in BOND_YIELDS if b["key"] not in by]
    return {
        "items": items,
        "spreads": spreads,
        "note": ("국채금리는 CNBC(Tradeweb) 공개 호가를 기준으로 하며, 미국 2·10·30년물은 "
                 "미국 재무부 일별 수익률곡선(XML)과 교차검증해 official 값을 함께 표시합니다. "
                 "금리는 채권시장 마감·호가 시점에 따라 지연될 수 있고, 국가별 기준일(asof)이 다를 수 있습니다."),
        "limits": [
            "한국 국고채 3년물은 현재 사용하는 공개 소스(CNBC)에서 제공되지 않아 싣지 않았습니다"
            "(한국은행 ECOS·KRX 데이터는 API 키 또는 인증 필요). 추정치를 만들지 않았습니다.",
            "일본 국채는 일본 재무성(MOF) 공식 일별 CSV도 수집 가능하지만, 당일 기준을 맞추기 위해 "
            "시장 호가(CNBC)를 기준으로 통일했습니다.",
            "금리차 카드는 두 국가·만기의 기준시각(asof)이 다를 수 있어, 같은 시점의 스프레드와 "
            "정확히 일치하지 않을 수 있습니다.",
        ],
        "missing": missing,
        "sources": [
            {"name": "CNBC quote API (Tradeweb 호가)", "use": "주요국 국채 2·10·30년물 금리와 전일 대비"},
            {"name": "U.S. Department of the Treasury", "use": "미국 2·10·30년물 공식 일별 수익률 교차검증"},
        ],
    }


def collect_kr_liquidity() -> Dict[str, Any]:
    """국내 증시 유동성 — 고객예탁금·신용잔고(네이버 증시자금동향), M2(한국은행 ECOS).

    네이버 증시자금동향의 금액 단위는 억원, ECOS M2 단위는 십억원이므로 M2 는 조원으로 환산한다.
    값이 없으면 카드를 만들지 않고 warnings 에 남긴다(추정치 생성 없음).
    """
    def iso(d: Any) -> Optional[str]:
        s = str(d or "")
        return f"{s[:4]}-{s[4:6]}-{s[6:]}" if len(s) == 8 else None

    items: List[Dict[str, Any]] = []
    rows = naver_kr_deposit(80)
    asof = iso(rows[-1].get("date")) if rows else None
    if rows:
        last, prev = rows[-1], (rows[-2] if len(rows) > 1 else {})
        for key, name in (("deposit", "고객예탁금"),
                          ("credit", "신용거래융자 잔고(신용잔고)"),
                          ("fund_stock", "주식형 펀드(수익증권) 잔고")):
            vals = [r[key] for r in rows if r.get(key) is not None]
            if not vals:
                continue
            v, p = last.get(key), prev.get(key)
            items.append({
                "key": key.upper(), "name": name, "unit": "억원", "digits": 0, "freq": "일",
                "value": rnd(v, 0), "prev": rnd(p, 0),
                "change": rnd(v - p, 0) if (v is not None and p is not None) else None,
                "change_pct": pct(v, p),
                "asof": asof, "spark": [rnd(x, 0) for x in vals[-60:]],
                "spark_dates": [iso(r["date"]) for r in rows if r.get(key) is not None][-60:],
            })
        ratio = [(r["date"], r["credit"] / r["deposit"] * 100)
                 for r in rows if r.get("deposit") and r.get("credit") is not None]
        if ratio:
            v = ratio[-1][1]
            p = ratio[-2][1] if len(ratio) > 1 else None
            items.append({
                "key": "CREDIT_RATIO", "name": "신용잔고 / 예탁금", "unit": "%", "digits": 2,
                "freq": "일", "value": rnd(v, 2),
                "change": rnd(v - p, 2) if p is not None else None, "change_pct": pct(v, p),
                "asof": iso(ratio[-1][0]), "spark": [rnd(x, 2) for _, x in ratio[-60:]],
                "spark_dates": [iso(d2) for d2, _ in ratio[-60:]],
                "derived": "신용거래융자 잔고 ÷ 고객예탁금 × 100 (수집한 두 값으로만 계산)",
            })
    else:
        warn("국내 증시자금(고객예탁금·신용잔고) 수집 실패 — 네이버 증시자금동향")

    m2 = ecos_m2(24)
    if m2:
        vals = [m["value"] for m in m2]
        v = vals[-1]
        p = vals[-2] if len(vals) > 1 else None
        items.append({
            "key": "M2", "name": "M2 통화량(평잔, 원계열)", "unit": "조원", "digits": 1, "freq": "월",
            "value": v, "prev": p, "change": rnd(v - p, 1) if p is not None else None,
            "change_pct": pct(v, p),
            "asof": m2[-1]["month"] + "-01", "asof_label": m2[-1]["month"],
            "spark": vals[-24:], "spark_labels": [m["month"] for m in m2[-24:]],
        })
    else:
        warn("M2 통화량 수집 실패 — 한국은행 ECOS OpenAPI")

    return {
        "items": items,
        "asof": asof,
        "note": ("고객예탁금·신용잔고는 네이버 금융 증시자금동향(금융투자협회 통계 기반)의 최신 확정치이고, "
                 "M2는 한국은행 ECOS OpenAPI의 월별 M2(평잔, 원계열)입니다. 신용잔고/예탁금 비율은 "
                 "이 두 값을 나눠 계산한 참고 지표입니다."),
        "limits": [
            "증시자금동향의 금액 단위는 억원이며, 발표 기준일(영업일)과 거래일은 다를 수 있습니다.",
            "신용거래융자 잔고(신용잔고)는 증권사 신용공여 중 신용융자 잔고이며, 신용대주·예탁증권담보융자는 포함하지 않습니다.",
            "M2는 월평균 잔액(평잔, 원계열)으로 발표 주기가 월 1회이고, 최근 1~2개월은 잠정치입니다.",
            "ECOS OpenAPI 인증키가 없는 경우 공개 샘플키를 사용하므로 호출당 10건까지만 받을 수 있습니다(기간을 나눠 호출).",
            "수집되지 않은 항목은 추정치를 만들지 않고 카드를 비웁니다.",
        ],
        "sources": [
            {"name": "NAVER 증시자금동향(stock.naver.com)", "use": "고객예탁금·신용잔고·주식형 펀드 설정액 일별"},
            {"name": "한국은행 ECOS OpenAPI (161Y006)", "use": "M2(평잔, 원계열) 월별 — 십억원을 조원으로 환산"},
        ],
    }


KRX_LIST_CACHE_HOURS = 72


def collect_krx_list(path: str, refresh: bool = False) -> Dict[str, Any]:
    """코스피·코스닥 전 상장사 목록(종목명·종목코드·시장구분·업종 + 수집 시점 시세/시가총액).

    네이버 증권 공개 API 기준. 상세 리포트 대상이 아닌 종목까지 검색할 수 있게 하는 경량 색인이며,
    매번 100여 회를 호출하지 않도록 72시간 캐시를 파일로 둔다(data/krx_list.json 이 커밋되면 재사용).
    """
    if not refresh and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                old = json.load(f)
            gen = dt.datetime.fromisoformat(old.get("generated_at"))
            age = dt.datetime.now().astimezone() - gen
            if old.get("items") and len(old["items"]) > 1500 and age < dt.timedelta(hours=KRX_LIST_CACHE_HOURS):
                log(f"상장법인 목록 재사용 {len(old['items'])}종목 (생성 {old.get('generated_at')})")
                return old
        except (OSError, ValueError, TypeError):
            pass

    kospi = naver_market_list("KOSPI")
    kosdaq = naver_market_list("KOSDAQ")
    industries = naver_industry_map()

    items: List[Dict[str, Any]] = []
    for market, rows in (("KOSPI", kospi), ("KOSDAQ", kosdaq)):
        for r in rows:
            code = r.get("itemCode")
            name = r.get("stockName")
            if not code or not name:
                continue
            cap = num(str(r.get("marketValue") or "").replace(",", ""))
            items.append({
                "code": code, "name": name, "market": market,
                "industry": industries.get(code),
                "price": num(r.get("closePrice")),
                "change_pct": num(r.get("fluctuationsRatio")),
                "market_cap": int(cap * 1e8) if cap else None,
            })
    items.sort(key=lambda x: (-(x.get("market_cap") or 0), x["code"]))
    if not items:
        warn("상장법인 목록 수집 실패 — 네이버 증권 종목 목록")

    missing_industry = sum(1 for i in items if not i.get("industry"))
    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "counts": {
            "total": len(items),
            "KOSPI": sum(1 for i in items if i["market"] == "KOSPI"),
            "KOSDAQ": sum(1 for i in items if i["market"] == "KOSDAQ"),
            "industry_missing": missing_industry,
        },
        "note": ("코스피·코스닥 상장 종목(ETF·ETN 제외)의 종목명·종목코드·시장구분·업종을 담은 검색용 색인입니다. "
                 "가격·시가총액은 수집 시점 스냅샷이며 실시간이 아닙니다. "
                 f"업종은 네이버 증권 업종 분류 기준이고, 미분류 {missing_industry}건은 업종이 비어 있습니다."),
        "sources": [
            {"name": "NAVER 증권 종목 목록(marketValue)", "use": "종목명·종목코드·시장구분·가격·시가총액"},
            {"name": "NAVER 증권 업종 분류(industry)", "use": "종목별 업종명"},
        ],
        "items": items,
    }


def _etf_keywords(name: str, extra: Optional[Sequence[str]] = None) -> List[str]:
    """ETF 검색용 키워드 — 종목명·공백 제거명·브랜드 한글/영문 상호 표기를 함께 담는다."""
    keys: List[str] = []

    def add(v: Any) -> None:
        v = str(v or "").strip()
        if v and v not in keys:
            keys.append(v)

    add(name)
    add(name.replace(" ", ""))
    for en, ko in ETF_BRAND_ALIAS:
        if en in name:
            add(name.replace(en, ko))
            add(name.replace(en, ko).replace(" ", ""))
        if ko in name:
            add(name.replace(ko, en))
    for v in extra or ():
        add(v)
        add(str(v).replace(" ", ""))
    return keys


def collect_etf_list() -> Dict[str, Any]:
    """국내 상장 ETF 전체 목록(네이버 증권 ETF 목록 API).

    종목코드·종목명·현재가·등락률·NAV·설정액(순자산)·거래대금·3개월 수익률을 담은 검색·평가용 색인이다.
    상세 일봉·4축 차트는 이 목록이 아니라 collect_stocks() 의 ETF 상세 수록 대상(ETFS)에 들어간다.
    """
    raw = http_get(ETF_LIST_URL, timeout=25, retries=3,
                   headers={"User-Agent": USER_AGENT, "Referer": "https://finance.naver.com/"})
    if not raw:
        warn("ETF 목록 수집 실패 — 네이버 증권 ETF 목록 API")
        return {"generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                "counts": {"total": 0}, "note": "ETF 목록을 수집하지 못했습니다.",
                "sources": [{"name": "NAVER 증권 ETF 목록 API", "use": "국내 상장 ETF 목록·시세"}],
                "items": []}
    try:
        payload = json.loads(raw.decode("euc-kr", "replace"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        warn(f"ETF 목록 응답 해석 실패 — {e}")
        payload = None
    rows = ((payload or {}).get("result") or {}).get("etfItemList") or []

    items: List[Dict[str, Any]] = []
    for r in rows:
        code = str(r.get("itemcode") or "").strip()
        name = str(r.get("itemname") or "").strip()
        if not code or not name:
            continue
        price = num(r.get("nowVal"))
        change = num(r.get("changeVal"))
        nav = num(r.get("nav"))
        aum = num(r.get("marketSum"))          # 단위: 억원
        value = num(r.get("amonut"))           # 단위: 백만원(거래대금)
        tab = r.get("etfTabCode")
        items.append({
            "code": code, "name": name, "asset_type": "ETF", "market": "KR",
            "category": ETF_TAB_LABEL.get(tab, None),
            "price": price,
            "change": change,
            "change_pct": num(r.get("changeRate")),
            "nav": nav,
            "deviation_pct": pct(price, nav),
            "aum_krw": int(aum * 1e8) if aum is not None else None,
            "value_krw": int(value * 1e6) if value is not None else None,
            "volume": num(r.get("quant")),
            "return_3m": num(r.get("threeMonthEarnRate")),
            "keywords": _etf_keywords(name),
        })
    if not items:
        warn("ETF 목록이 비었습니다 — 네이버 증권 ETF 목록 API 응답")
    # 설정액 큰 순서(목록 API 순서와 같지만, 혹시 섞여 와도 같게 정렬)
    items.sort(key=lambda x: (-(x.get("aum_krw") or 0), x["code"]))
    covered = sum(1 for i in items if i.get("nav"))
    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "counts": {"total": len(items), "with_nav": covered,
                   "detail_charted": len(ETFS)},
        "note": ("국내 상장 ETF 전체 목록입니다. 현재가·등락률·NAV·설정액·거래대금은 수집 시점(네이버 증권) "
                 "스냅샷이라 실시간이 아니고, NAV·괴리율·3개월 수익률이 비어 있는 항목은 원천에 값이 없는 것입니다"
                 "(추정치를 만들지 않음). 상세 일봉·4축 차트·매수/매도 타이밍은 이 목록이 아니라 "
                 "market_data.json 의 stocks 중 asset_type=ETF 항목에 들어 있습니다. 화면이 읽는 것은 같은 내용을 "
                 "담은 market_data.json.etf_list 이고(자동 갱신 대상), 이 파일은 참고용 스냅샷입니다."),
        "sources": [
            {"name": "NAVER 증권 ETF 목록 API(etfItemList)",
             "use": "국내 상장 ETF 종목코드·종목명·현재가·등락률·NAV·설정액·거래대금·3개월 수익률"},
        ],
        "items": items,
    }


# --------------------------------------------------------------------------------------
# 🪙 금·은 투자 — 선물·현물 시세, 원화 환산, 금/은 비율, 국내 금·은 ETF, 매크로 연동 투자의견
# --------------------------------------------------------------------------------------
METALS_SPOT_API = "https://api.goldprice.dev/v1/prices?symbol={symbol}"
METALS_SPECS: Sequence[Dict[str, Any]] = (
    {"key": "gold", "name": "금", "future": "GC=F", "spot": "XAU-USD-SPOT", "digits": 2},
    {"key": "silver", "name": "은", "future": "SI=F", "spot": "XAG-USD-SPOT", "digits": 3},
)
# 국내 상장 금·은 ETF — 유형은 상품명·운용 방식으로 나눈 표기다(매매 판단용 분류일 뿐 추천이 아니다).
METAL_ETF_SPECS: Sequence[Dict[str, str]] = (
    {"code": "411060", "type": "KRX현물", "metal": "금"},
    {"code": "0072R0", "type": "KRX현물", "metal": "금"},
    {"code": "132030", "type": "선물(H)", "metal": "금"},
    {"code": "319640", "type": "선물(H)", "metal": "금"},
    {"code": "144600", "type": "선물(H)", "metal": "은"},
    {"code": "139320", "type": "선물(H)", "metal": "금·은"},
    {"code": "0064K0", "type": "액티브", "metal": "금"},
    {"code": "0066W0", "type": "액티브", "metal": "금"},
    {"code": "0172V0", "type": "액티브", "metal": "은"},
    {"code": "0189B0", "type": "액티브", "metal": "은"},
    {"code": "225130", "type": "레버리지", "metal": "금"},
    {"code": "280940", "type": "인버스", "metal": "금"},
)
TROY_OUNCE_GRAM = 31.1035          # 1 트로이온스 = 31.1035g
DON_GRAM = 3.75                    # 금 1돈 = 3.75g


def _metal_usd(v: Optional[float], digits: int = 2) -> str:
    return "—" if v is None else f"{v:,.{digits}f}"


def _metal_sgn(v: Optional[float], digits: int = 2, unit: str = "") -> str:
    return "—" if v is None else f"{v:+.{digits}f}{unit}"


def _metal_spot(symbol: str) -> Optional[Dict[str, Any]]:
    """금·은 현물가(공개 JSON API, 약 15분 지연). 실패하면 None — 선물가로 대체한다."""
    data = get_json(METALS_SPOT_API.format(symbol=urllib.parse.quote(symbol)),
                    retries=2, timeout=20, headers={"User-Agent": USER_AGENT})
    rows = (data or {}).get("symbols") or []
    if not rows or not isinstance(rows[0], dict):
        return None
    row = rows[0]
    price = num(row.get("price"))
    if price is None or price <= 0:
        return None
    return {"price": float(price), "unit": "USD/oz",
            "asof": row.get("computed_at"), "is_stale": bool(row.get("is_stale")),
            "delayed_minutes": (data or {}).get("delayed_minutes"),
            "source": "goldprice.dev 현물(지연)"}


def metals_outlook(key: str, metal: Dict[str, Any], macro: Dict[str, Any],
                   ratio: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """금·은 투자의견 — 수집한 값(추세·달러·금리·금은비율)으로만 점수를 매긴 참고용 판단.

    점수는 50점에서 시작해 항목별 가감(합 0~100)하고, 65점 이상 비중확대 /
    45~64점 중립(분할매수) / 45점 미만 관망으로 나눈다. 값을 못 받은 항목은 빼고 계산한다.
    """
    digits = 2 if key == "gold" else 3
    fut = (metal or {}).get("futures") or {}
    px = fut.get("price") or ((metal or {}).get("spot") or {}).get("price")
    ma20, ma60 = fut.get("ma20"), fut.get("ma60")
    lo60, hi60 = fut.get("low_60d"), fut.get("high_60d")
    checks: List[Dict[str, Any]] = []
    score = 50.0

    def add(name: str, value: str, verdict: str, delta: float, reason: str) -> None:
        nonlocal score
        score += delta
        checks.append({"name": name, "value": value, "verdict": verdict,
                       "delta": round(delta, 1), "reason": reason})

    if px and ma20:
        above = px >= ma20
        vs = pct(px, ma20)
        add("추세 · 20일선",
            f"{_metal_usd(px, digits)} · 20일선 {_metal_usd(ma20, digits)} ({_metal_sgn(vs, 2, '%')})",
            "긍정" if above else "부정", 15 if above else -15,
            f"20일선({_metal_usd(ma20, digits)})보다 {abs(vs or 0):.2f}% " + ("위 — 단기 흐름은 상승" if above else "아래 — 단기 흐름은 하락"))
    if px and ma60:
        above = px >= ma60
        vs = pct(px, ma60)
        add("중기 추세 · 60일선",
            f"{_metal_usd(px, digits)} · 60일선 {_metal_usd(ma60, digits)} ({_metal_sgn(vs, 2, '%')})",
            "긍정" if above else "부정", 10 if above else -10,
            f"60일선({_metal_usd(ma60, digits)})보다 {abs(vs or 0):.2f}% " + ("위 — 중기 추세도 살아 있음" if above else "아래 — 중기 추세는 아직 회복 전"))
    c20 = fut.get("change_20d")
    if c20 is not None:
        v = "긍정" if c20 > 2 else ("부정" if c20 < -2 else "중립")
        add("20일 모멘텀", _metal_sgn(c20, 2, "%"), v,
            10 if c20 > 2 else (-10 if c20 < -2 else 0),
            f"최근 20거래일 {_metal_sgn(c20, 2, '%')} — " + ("상승 탄력 있음" if c20 > 2 else ("하락 압력" if c20 < -2 else "방향성 약함")))
    d = (macro or {}).get("dxy") or {}
    d20 = d.get("change_20d")
    if d20 is not None:
        v = "긍정" if d20 <= -0.5 else ("부정" if d20 >= 0.5 else "중립")
        add("달러 인덱스", f"{_metal_usd(d.get('value'), 3)} · 20일 {_metal_sgn(d20, 2, '%')}", v,
            15 if d20 <= -0.5 else (-15 if d20 >= 0.5 else 0),
            f"달러 인덱스 {_metal_usd(d.get('value'), 3)}(20일 {_metal_sgn(d20, 2, '%')}) — " +
            ("달러 약세는 금·은에 우호적" if d20 <= -0.5 else ("달러 강세는 금·은 상단을 누르는 요인" if d20 >= 0.5 else "달러는 중립 구간")))
    t = (macro or {}).get("us10y") or {}
    t20 = t.get("change_20d")
    if t20 is not None:
        v = "긍정" if t20 <= -0.1 else ("부정" if t20 >= 0.1 else "중립")
        add("미 10년물 금리", f"{_metal_usd(t.get('value'), 3)}% · 20일 {_metal_sgn(t20, 3, '%p')}", v,
            10 if t20 <= -0.1 else (-10 if t20 >= 0.1 else 0),
            f"미 10년물 {_metal_usd(t.get('value'), 3)}%(20일 {_metal_sgn(t20, 3, '%p')}) — " +
            ("금리 하락은 이자를 주지 않는 금·은에 우호적" if t20 <= -0.1 else ("금리 상승은 보유 비용 부담" if t20 >= 0.1 else "금리는 중립")))
    r = (ratio or {}).get("value")
    if r is not None:
        if key == "silver":
            v = "긍정" if r >= 80 else ("부정" if r <= 70 else "중립")
            add("금/은 비율", f"{r:.1f}배 · {ratio.get('zone', '')}", v,
                10 if r >= 80 else (-10 if r <= 70 else 0),
                f"금/은 비율 {r:.1f}배 — " + ("은이 금 대비 싼 구간이라 은의 반등 여지가 큼" if r >= 80 else
                                             ("은이 금 대비 비싼 구간" if r <= 70 else "역사적 중간대")))
        else:
            hi = r >= 85
            add("금/은 비율", f"{r:.1f}배 · " + ("은 대비 금 프리미엄 확대" if hi else "극단 아님"),
                "부정" if hi else "중립", -5 if hi else 0,
                f"금/은 비율 {r:.1f}배 — " + ("은 대비 금값 부담이 커 추격 매수는 신중" if hi else "금값이 은 대비 극단으로 비싸지는 않음"))

    score = max(5.0, min(95.0, score))
    if score >= 65:
        signal_, tone = "비중확대", "buy"
    elif score >= 45:
        signal_, tone = "중립(분할매수)", "hold"
    else:
        signal_, tone = "관망", "watch"

    reasons = [c["reason"] for c in sorted(checks, key=lambda c: -abs(c["delta"]))[:3]]
    if not reasons:
        reasons = ["시세를 받지 못해 투자의견을 계산하지 못했습니다."]

    if key == "gold":
        base_w = "총자산의 5~10%"
        vol_note = "금은 변동성이 낮은 편이지만 달러·금리에 민감합니다."
    else:
        base_w = "총자산의 1~3%"
        vol_note = "은은 금보다 변동성이 2~3배 커서 손절폭을 넓게 잡거나 비중을 줄여 접근합니다."
    if tone == "buy":
        weight = base_w + " 범위의 상단까지 (분할로 늘리기)"
    elif tone == "hold":
        weight = base_w + " 범위의 중간, 3~4회 분할 진입"
    else:
        weight = base_w + " 범위의 하단 유지, 신규 매수는 보류"

    if ma20:
        short_txt = (f"20일선({_metal_usd(ma20, digits)}) 부근 조정에서 분할, " +
                     (f"60일 저점({_metal_usd(lo60, digits)}) 이탈 시 손절·비중 축소" if lo60 else "20일선 이탈 시 관망"))
    else:
        short_txt = "이동평균을 계산할 만큼 시세가 모이지 않아 단기 자리는 관망"
    d_ok = (d20 is not None and d20 <= 0.5) or d20 is None
    t_ok = (t20 is not None and t20 <= 0.05) or t20 is None
    mid_txt = ("달러 " + ("약세·중립" if d_ok else "강세") + ", 금리 " + ("하락·중립" if t_ok else "상승") +
               " — 두 축이 함께 우호적이면 비중 유지, 하나라도 뒤집히면 축소")
    if hi60 and px and hi60 > 0 and px >= hi60 * 0.98:
        mid_txt += f". 60일 고점({_metal_usd(hi60, digits)}) 부근이라 추격보다 눌림 대기"

    return {
        "signal": signal_, "tone": tone, "score": round(score, 1),
        "reasons": reasons,
        "checks": checks,
        "short": short_txt,
        "mid": mid_txt,
        "weight": weight,
        "risk": vol_note,
    }


PM_PERIODS: Sequence[str] = ("1y", "3y", "5y", "10y")
PM_PERIOD_YEARS: Dict[str, int] = {"1y": 1, "3y": 3, "5y": 5, "10y": 10}


def _pm_shift_years(d: dt.date, years: int) -> dt.date:
    """N년 전 같은 날 — 2월 29일은 2월 28일로 보정한다."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def _pm_period_ranges(dates: Sequence[str], values: Sequence[Optional[float]],
                      digits: int = 2) -> Dict[str, Any]:
    """기간(1·3·5·10년)별 등락률·고점·저점 — 기간 시작일 이후 첫 봉을 기준가로 삼는다.

    화면의 관찰 기간 버튼이 서버가 계산한 이 값과 같은 구간을 보도록 start_date 를 함께 저장한다
    (프론트엔드는 start_date 이후 봉만 잘라 그린다). 데이터가 기간보다 짧으면 complete=false."""
    out: Dict[str, Any] = {}
    if not dates or len(dates) != len(values):
        return out
    pairs: List[Tuple[dt.date, float]] = []
    for d, v in zip(dates, values):
        if v is None:
            continue
        try:
            pairs.append((dt.date.fromisoformat(str(d)), float(v)))
        except ValueError:
            continue
    if len(pairs) < 2:
        return out
    dts = [p[0] for p in pairs]
    vals = [p[1] for p in pairs]
    last_d, cur = dts[-1], vals[-1]
    for key in PM_PERIODS:
        years = PM_PERIOD_YEARS[key]
        target = _pm_shift_years(last_d, years)
        start = next((i for i, d in enumerate(dts) if d >= target), None)
        if start is None:
            out[key] = {"years": years, "change_pct": None, "high": None, "low": None,
                        "start_date": None, "bars": 0, "complete": False}
            continue
        window = vals[start:]
        hi, lo = max(window), min(window)
        out[key] = {
            "years": years,
            "start_date": dts[start].isoformat(),
            "base": rnd(vals[start], digits),
            "last": rnd(cur, digits),
            "change_pct": pct(cur, vals[start]),
            "change_abs": rnd(cur - vals[start], digits),
            "high": rnd(hi, digits),
            "low": rnd(lo, digits),
            "high_date": dts[start + window.index(hi)].isoformat(),
            "low_date": dts[start + window.index(lo)].isoformat(),
            "bars": len(window),
            "complete": dts[0] <= target,
        }
    return out


def collect_precious_metals(liquidity: Dict[str, Any], fx: Dict[str, Any],
                            etf_block: Dict[str, Any]) -> Dict[str, Any]:
    """🪙 금·은 투자 블록 — 금·은 선물(COMEX 일봉)·현물(공개 API)·원화 환산·금/은 비율·
    국내 금·은 ETF·매크로 연동 투자의견을 한 번에 모은다. 한 항목이 실패해도 나머지는 살린다."""
    now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    by_key = {i.get("key"): i for i in (liquidity or {}).get("indicators") or []}
    fx_by = {i.get("key"): i for i in (fx or {}).get("items") or []}
    usdkrw = (fx_by.get("USDKRW") or {}).get("value")
    warn_list: List[str] = []

    metals: Dict[str, Any] = {}
    for spec in METALS_SPECS:
        # 10년 일봉(약 2,500봉)을 한 번에 받아 장기 시계열·기간별 등락률까지 만든다.
        # 기존 65일 지표(ma20·ma60·change_20d…)와 dates/closes 는 그대로 두어 하위 호환을 지킨다.
        ch = yahoo_chart(spec["future"], "10y")
        if not ch or not ch.get("rows"):
            warn(f"금·은 선물 {spec['name']}({spec['future']}) 수집 실패")
            warn_list.append(f"{spec['name']} 선물 시세를 받지 못했습니다(투자의견에서 그 항목 제외).")
            continue
        rows = ch["rows"]
        closes = [r["c"] for r in rows]
        n = len(closes)
        cur = closes[-1]
        prev = closes[-2] if n > 1 else None
        ma20 = sum(closes[-20:]) / 20 if n >= 20 else None
        ma60 = sum(closes[-60:]) / 60 if n >= 60 else None
        win = closes[-60:] if n >= 20 else closes
        hi, lo = max(win), min(win)
        futures = {
            "symbol": spec["future"],
            "contract": (ch.get("meta") or {}).get("shortName"),
            "price": rnd(cur, spec["digits"]),
            "prev_close": rnd(prev, spec["digits"]) if prev is not None else None,
            "change": rnd(cur - prev, spec["digits"]) if prev is not None else None,
            "change_pct": pct(cur, prev),
            "change_20d": pct(cur, closes[-21]) if n > 21 else None,
            "change_60d": pct(cur, closes[-61]) if n > 61 else None,
            "ma20": rnd(ma20, spec["digits"]),
            "ma60": rnd(ma60, spec["digits"]),
            "vs_ma20_pct": pct(cur, ma20),
            "vs_ma60_pct": pct(cur, ma60),
            "high_60d": rnd(hi, spec["digits"]),
            "low_60d": rnd(lo, spec["digits"]),
            "range_pos_pct": round((cur - lo) / (hi - lo) * 100, 1) if hi > lo else None,
            "dates": [dt.datetime.fromtimestamp(r["t"], dt.timezone.utc).strftime("%Y-%m-%d")
                      for r in rows[-65:]],
            "closes": [rnd(r["c"], spec["digits"]) for r in rows[-65:]],
            "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
            "source": "Yahoo Finance COMEX 선물 일봉(지연)",
        }
        _all_dates = [dt.datetime.fromtimestamp(r["t"], dt.timezone.utc).strftime("%Y-%m-%d")
                      for r in rows]
        _all_closes = [rnd(r["c"], spec["digits"]) for r in rows]
        futures["dates_long"] = _all_dates
        futures["closes_long"] = _all_closes
        futures["ranges"] = _pm_period_ranges(_all_dates, _all_closes, spec["digits"])

        spot = _metal_spot(spec["spot"])
        if not spot:
            warn(f"금·은 현물 {spec['spot']} 수집 실패 — 선물가로 대체 표시")
            warn_list.append(f"{spec['name']} 현물가를 받지 못해 원화 환산·선물 괴리는 선물가 기준입니다.")

        basis = None
        if spot and spot.get("price") and futures["price"]:
            diff = futures["price"] - spot["price"]
            basis = {
                "usd": rnd(diff, spec["digits"]),
                "pct": pct(futures["price"], spot["price"]),
                "state": ("콘탱고(선물 > 현물)" if diff > 0 else
                          ("백워데이션(선물 < 현물)" if diff < 0 else "평행(선물 = 현물)")),
            }

        base_px = (spot or {}).get("price") or futures["price"]
        krw = None
        if base_px and usdkrw:
            per_oz = float(base_px) * float(usdkrw)
            krw = {
                "usdkrw": rnd(usdkrw, 2),
                "per_oz": round(per_oz),
                "per_g": round(per_oz / TROY_OUNCE_GRAM),
                "per_don": round(per_oz / TROY_OUNCE_GRAM * DON_GRAM),
                "base": "현물" if spot else "선물",
            }

        metals[spec["key"]] = {"name": spec["name"], "futures": futures, "spot": spot,
                               "basis": basis, "krw": krw}

    # ---- 금/은 비율 ----
    ratio: Optional[Dict[str, Any]] = None
    g = (metals.get("gold") or {}).get("futures") or {}
    s = (metals.get("silver") or {}).get("futures") or {}
    if g.get("price") and s.get("price"):
        gmap = dict(zip(g.get("dates") or [], g.get("closes") or []))
        smap = dict(zip(s.get("dates") or [], s.get("closes") or []))
        days = [d for d in (g.get("dates") or []) if smap.get(d) and gmap.get(d)]
        series = [round(gmap[d] / smap[d], 2) for d in days]
        cur_ratio = g["price"] / s["price"]
        band = None
        pos = None
        if series:
            lo_r, hi_r = min(series), max(series)
            ordered = sorted(series)
            band = {"min": lo_r, "max": hi_r,
                    "avg": round(sum(series) / len(series), 2),
                    "median": ordered[len(ordered) // 2]}
            if hi_r > lo_r:
                pos = round((cur_ratio - lo_r) / (hi_r - lo_r) * 100, 1)
        if cur_ratio >= 85:
            zone, tone = "은 상대 저평가 심화 · 변동성 확대 구간", "warn"
        elif cur_ratio >= 80:
            zone, tone = "은 상대 저평가 구간", "buy"
        elif cur_ratio <= 70:
            zone, tone = "은 상대 고평가(금 대비 은 강세)", "sell"
        else:
            zone, tone = "중간대(추세 판단 구간)", "flat"
        # 장기(10년) 비율 시계열 — 관찰 기간을 1·3·5·10년으로 바꾸면 비율 차트도 같은 구간이 된다.
        gl = dict(zip(g.get("dates_long") or [], g.get("closes_long") or []))
        sl = dict(zip(s.get("dates_long") or [], s.get("closes_long") or []))
        long_days = [d for d in (g.get("dates_long") or [])
                     if gl.get(d) and sl.get(d) and sl[d]]
        long_series = [round(gl[d] / sl[d], 2) for d in long_days]
        ratio = {
            "value": round(cur_ratio, 2),
            "change_20d": round(cur_ratio - series[-21], 2) if len(series) > 21 else None,
            "dates": days, "series": series,
            "dates_long": long_days, "series_long": long_series,
            "ranges": _pm_period_ranges(long_days, long_series, 2),
            "band": band, "position_pct": pos,
            "zone": zone, "zone_tone": tone,
            "note": ("금/은 비율 = 금 1온스 가격 ÷ 은 1온스 가격입니다. 높을수록 은값이 금 대비 싸다는 뜻이고, "
                     "80배 이상은 은 상대 저평가·변동성 확대 구간, 70배 이하는 은 상대 고평가 구간으로 봅니다. "
                     "밴드는 이번 수집에서 받은 최근 3개월 선물 종가로 계산했습니다."),
        }

    # ---- 매크로(달러·금리) ----
    dxy = by_key.get("DXY") or {}
    us10 = by_key.get("US10Y") or {}
    macro = {
        "dxy": {"value": dxy.get("value"), "change_pct": dxy.get("change_pct"),
                "change_20d": dxy.get("change_20d"), "asof": dxy.get("asof")},
        "us10y": {"value": us10.get("value"), "change": us10.get("change"),
                  "change_20d": us10.get("change_20d"), "asof": us10.get("asof")},
    }

    # ---- 국내 상장 금·은 ETF ----
    etf_by = {i.get("code"): i for i in (etf_block or {}).get("items") or []}
    etfs: List[Dict[str, Any]] = []
    for spec in METAL_ETF_SPECS:
        it = etf_by.get(spec["code"])
        if not it:
            warn(f"금·은 ETF {spec['code']} 를 ETF 목록에서 찾지 못했습니다")
            warn_list.append(f"{spec['code']} ETF가 목록에 없습니다.")
            continue
        etfs.append({
            "code": it.get("code"), "name": it.get("name"),
            "type": spec["type"], "metal": spec["metal"],
            "category": it.get("category"),
            "price": it.get("price"), "change": it.get("change"),
            "change_pct": it.get("change_pct"), "nav": it.get("nav"),
            "deviation_pct": it.get("deviation_pct"),
            "aum_krw": it.get("aum_krw"), "value_krw": it.get("value_krw"),
            "volume": it.get("volume"), "return_3m": it.get("return_3m"),
        })
    etfs.sort(key=lambda x: (-(x.get("aum_krw") or 0), x["code"]))

    # ---- 투자의견(금·은) ----
    outlook = {
        "gold": metals_outlook("gold", metals.get("gold") or {}, macro, ratio),
        "silver": metals_outlook("silver", metals.get("silver") or {}, macro, ratio),
        "macro": [],
        "disclaimer": ("수집한 시세·지표로만 계산한 참고용 신호입니다. 투자 자문·권유가 아니며, "
                       "목표가·수익률을 보장하지 않습니다."),
    }
    if macro["dxy"]["value"] is not None:
        d20 = macro["dxy"]["change_20d"]
        outlook["macro"].append({
            "name": "달러 인덱스(DXY)", "value": _metal_usd(macro["dxy"]["value"], 3),
            "sub": "20일 " + _metal_sgn(d20, 2, "%"),
            "tone": "good" if (d20 is not None and d20 <= -0.5) else ("bad" if (d20 is not None and d20 >= 0.5) else "flat"),
            "note": "달러 강세는 금·은에 부담, 약세는 우호적",
        })
    if macro["us10y"]["value"] is not None:
        t20 = macro["us10y"]["change_20d"]
        outlook["macro"].append({
            "name": "미 10년물 국채금리", "value": _metal_usd(macro["us10y"]["value"], 3) + "%",
            "sub": "20일 " + _metal_sgn(t20, 3, "%p"),
            "tone": "good" if (t20 is not None and t20 <= -0.1) else ("bad" if (t20 is not None and t20 >= 0.1) else "flat"),
            "note": "금리 하락은 무이자 자산에 우호적, 상승은 부담",
        })
    if ratio:
        outlook["macro"].append({
            "name": "금/은 비율", "value": f"{ratio['value']:.1f}배",
            "sub": f"3개월 밴드 {ratio['band']['min']:.1f}~{ratio['band']['max']:.1f}배" if ratio.get("band") else "",
            "tone": {"buy": "good", "sell": "bad", "warn": "bad"}.get(ratio.get("zone_tone"), "flat"),
            "note": ratio.get("zone", ""),
        })

    return {
        "available": bool(metals),
        "asof": now_iso,
        "periods": list(PM_PERIODS),
        "unit": "USD/oz (1 트로이온스 = 31.1035g, 금 1돈 = 3.75g)",
        "usdkrw": rnd(usdkrw, 2),
        "gold": metals.get("gold"),
        "silver": metals.get("silver"),
        "ratio": ratio,
        "macro": macro,
        "etfs": etfs,
        "outlook": outlook,
        "warnings": warn_list,
        "note": (
            "선물 시세는 Yahoo Finance 의 COMEX 금(GC=F)·은(SI=F) 일봉 종가(지연)이고, 현물은 goldprice.dev "
            "공개 JSON(XAU·XAG, 약 15분 지연)입니다. 기간별 등락률은 10년 일봉에서 1·3·5·10년 전 같은 날 "
            "이후 첫 봉 종가를 기준가로 계산했고, 고점·저점도 같은 구간의 종가 기준입니다(장중 고가·저가 아님). "
            "원화 환산은 수집 시점의 달러/원 환율로 계산한 참고가이며, "
            "국내 금 거래소·은행 고시가와는 스프레드·부가세·수수료만큼 다릅니다. 투자의견은 추세(20·60일선), "
            "20일 모멘텀, 달러 인덱스, 미 10년물 금리, 금/은 비율을 가감한 자체 점수(0~100)로, 수익률 예측이 아닙니다."
        ),
        "sources": [
            {"name": "Yahoo Finance chart API", "use": "금·은 COMEX 선물(GC=F·SI=F) 10년 일봉 — 추세·모멘텀·1·3·5·10년 차트"},
            {"name": "goldprice.dev 공개 API", "use": "금·은 현물(XAU·XAG-USD-SPOT) 현재가(약 15분 지연)"},
            {"name": "NAVER 증권 ETF 목록 API", "use": "국내 상장 금·은 ETF 현재가·NAV·순자산·3개월 수익률"},
            {"name": "FRED·Yahoo(유동성 지표)", "use": "달러 인덱스(DXY)·미 10년물 금리 20일 변화 — 금·은 매크로 신호"},
        ],
    }


# --------------------------------------------------------------------------------------
# 💱 환율 투자 · 🏦 채권 투자 — 통화별 시세·65일 일봉, 국내 상장 ETF, 수단별 세금 비교,
#   수집값만으로 계산하는 자동 투자의견(0~100점). 기존 fx·bonds·liquidity·precious_metals 는
#   하위 호환을 위해 그대로 두고, 이 두 블록(fx_invest·bond_invest)을 따로 더한다.
#   도우미 함수는 기존 이름(_sgn·_metal_* 등)과 겹치지 않게 _fx_* · _bond_* 접두사를 쓴다.
# --------------------------------------------------------------------------------------

FX_INVEST_SPECS: Sequence[Dict[str, Any]] = (
    {"key": "USDKRW", "name": "원/달러", "pair": "USD/KRW", "symbol": "KRW=X",
     "unit": "원", "digits": 2, "mult": 1.0, "cur": "달러"},
    {"key": "JPYKRW100", "name": "100엔/원", "pair": "JPY/KRW ×100", "symbol": "JPYKRW=X",
     "unit": "원", "digits": 2, "mult": 100.0, "cur": "엔",
     "fallback": {"num": "KRW=X", "den": "JPY=X", "mult": 100.0}},
    {"key": "EURKRW", "name": "원/유로", "pair": "EUR/KRW", "symbol": "EURKRW=X",
     "unit": "원", "digits": 2, "mult": 1.0, "cur": "유로",
     "fallback": {"num": "KRW=X", "den": "EURUSD=X", "mult": 1.0}},
    {"key": "CNYKRW", "name": "원/위안", "pair": "CNY/KRW", "symbol": "CNYKRW=X",
     "unit": "원", "digits": 2, "mult": 1.0, "cur": "위안",
     "fallback": {"num": "KRW=X", "den": "CNY=X", "mult": 1.0}},
    {"key": "DXY", "name": "달러 인덱스", "pair": "DXY", "symbol": "DX-Y.NYB",
     "unit": "pt", "digits": 3, "mult": 1.0, "cur": "달러"},
)

# 국내 상장 환율 ETF — 유형은 상품명·기초자산으로 나눈 표기다(매매 판단용 분류일 뿐 추천이 아니다).
#   ※ 국내에는 유로 환율 자체를 추종하는 ETF 가 없어, 유로 노출 상품은 '유로자산'으로 구분해 싣는다.
FX_INVEST_ETF_SPECS: Sequence[Dict[str, str]] = (
    {"code": "261240", "type": "달러선물", "asset": "달러"},
    {"code": "138230", "type": "달러선물", "asset": "달러"},
    {"code": "261250", "type": "달러레버리지", "asset": "달러"},
    {"code": "261270", "type": "달러인버스", "asset": "달러"},
    {"code": "261260", "type": "달러인버스", "asset": "달러"},
    {"code": "329750", "type": "달러단기채", "asset": "달러"},
    {"code": "456610", "type": "달러단기채", "asset": "달러"},
    {"code": "455030", "type": "달러단기채", "asset": "달러"},
    {"code": "292560", "type": "엔선물", "asset": "엔"},
    {"code": "489000", "type": "엔단기채", "asset": "엔"},
    {"code": "195930", "type": "유로자산", "asset": "유로"},
    {"code": "379790", "type": "유로자산", "asset": "유로"},
)

# 채권 벤치마크 — 미국 금리 3종(야후 선물환율 지수)과 미국 채권 ETF 3종은 65일 일봉을 함께 받는다.
BOND_INVEST_SPECS: Sequence[Dict[str, Any]] = (
    {"key": "US10Y", "name": "미 국채 10년", "short": "미 10Y", "symbol": "^TNX",
     "kind": "yield", "unit": "%", "digits": 3},
    {"key": "US30Y", "name": "미 국채 30년", "short": "미 30Y", "symbol": "^TYX",
     "kind": "yield", "unit": "%", "digits": 3},
    {"key": "US5Y", "name": "미 국채 5년", "short": "미 5Y", "symbol": "^FVX",
     "kind": "yield", "unit": "%", "digits": 3},
    {"key": "TLT", "name": "미 20년+ 장기채 ETF", "short": "TLT", "symbol": "TLT",
     "kind": "price", "unit": "USD", "digits": 2},
    {"key": "IEF", "name": "미 7-10년 중기채 ETF", "short": "IEF", "symbol": "IEF",
     "kind": "price", "unit": "USD", "digits": 2},
    {"key": "SHY", "name": "미 1-3년 단기채 ETF", "short": "SHY", "symbol": "SHY",
     "kind": "price", "unit": "USD", "digits": 2},
)

# 한국·미국 주요 만기 금리(시장 호가) — 일봉 시계열은 공개 소스에 없어 현재값·전일 변동(bp)만 쓴다.
BOND_INVEST_QUOTES: Sequence[Dict[str, str]] = (
    {"key": "KR3Y", "name": "한국 국고채 3년", "short": "한 3Y", "symbol": "KR3YT=RR", "market": "KR"},
    {"key": "KR5Y", "name": "한국 국고채 5년", "short": "한 5Y", "symbol": "KR5Y", "market": "KR"},
    {"key": "KR10Y", "name": "한국 국고채 10년", "short": "한 10Y", "symbol": "KR10Y", "market": "KR"},
    {"key": "US2Y", "name": "미 국채 2년", "short": "미 2Y", "symbol": "US2Y", "market": "US"},
    {"key": "US10Y", "name": "미 국채 10년", "short": "미 10Y", "symbol": "US10Y", "market": "US"},
    {"key": "US30Y", "name": "미 국채 30년", "short": "미 30Y", "symbol": "US30Y", "market": "US"},
)

# 국내 상장 채권 ETF — 미국 장기(H/UH)·한국 국고채(3·10·30년)·단기·파킹형.
BOND_INVEST_ETF_SPECS: Sequence[Dict[str, str]] = (
    {"code": "453850", "type": "미국장기(H)"},
    {"code": "484790", "type": "미국장기(H)"},
    {"code": "304660", "type": "미국장기(H)"},
    {"code": "476760", "type": "미국장기(UH)"},
    {"code": "305080", "type": "미국중기"},
    {"code": "0091C0", "type": "미국중기(H)"},
    {"code": "0085P0", "type": "미국중기(UH)"},
    {"code": "385560", "type": "국고채30년"},
    {"code": "439870", "type": "국고채30년"},
    {"code": "365780", "type": "국고채10년"},
    {"code": "471230", "type": "국고채10년"},
    {"code": "114260", "type": "국고채3년"},
    {"code": "488770", "type": "파킹(MMF)"},
    {"code": "459580", "type": "파킹(CD)"},
    {"code": "423160", "type": "파킹(KOFR)"},
)


def _fx_num(v: Optional[float], digits: int = 2) -> str:
    """환율·금리 표시용 숫자(천 단위 쉼표)."""
    return "—" if v is None else f"{v:,.{digits}f}"


def _fx_sign(v: Optional[float], digits: int = 2, unit: str = "") -> str:
    """부호를 붙인 표시(+는 상승, −는 하락)."""
    return "—" if v is None else f"{v:+.{digits}f}{unit}"


def _fx_rows(symbol: str) -> List[Dict[str, Any]]:
    ch = yahoo_chart(symbol, "6mo")
    return list((ch or {}).get("rows") or [])


def _fx_pair_series(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """통화쌍 일봉 — 직수집이 얇으면(예: 원/위안 1행) 기준 통화 두 개로 환산해 만든다."""
    rows = _fx_rows(spec["symbol"])
    if len(rows) >= 20:
        return rows
    fb = spec.get("fallback")
    if not fb:
        return rows
    num, den = _fx_rows(fb["num"]), _fx_rows(fb["den"])
    if len(num) < 20 or len(den) < 20:
        return rows
    dmap: Dict[str, float] = {}
    for r in den:
        dmap[_fx_day(r)] = r["c"]
    out: List[Dict[str, Any]] = []
    for r in num:
        d = _fx_day(r)
        d2 = dmap.get(d)
        if not d2:
            continue
        out.append({"t": r["t"], "c": r["c"] / d2 * float(fb.get("mult") or 1.0)})
    return out if len(out) >= 20 else rows


def _fx_day(row: Dict[str, Any]) -> str:
    return dt.datetime.fromtimestamp(row["t"], dt.timezone.utc).strftime("%Y-%m-%d")


def _fx_pair_block(spec: Dict[str, Any], rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """통화 하나의 시세 요약 — 현재가·전일 대비·20/60일 등락·이동평균·60일 레인지·65일 일봉."""
    if not rows:
        return None
    mult = float(spec.get("mult") or 1.0)
    digits = int(spec.get("digits") or 2)
    closes = [r["c"] * mult for r in rows]
    n = len(closes)
    cur = closes[-1]
    prev = closes[-2] if n > 1 else None
    ma20 = sum(closes[-20:]) / 20 if n >= 20 else None
    ma60 = sum(closes[-60:]) / 60 if n >= 60 else None
    win = closes[-60:] if n >= 20 else closes
    hi, lo = max(win), min(win)
    return {
        "key": spec["key"], "name": spec["name"], "pair": spec["pair"],
        "symbol": spec["symbol"], "unit": spec["unit"], "digits": digits,
        "currency": spec.get("cur"),
        "value": rnd(cur, digits),
        "prev_close": rnd(prev, digits) if prev is not None else None,
        "change": rnd(cur - prev, digits) if prev is not None else None,
        "change_pct": pct(cur, prev),
        "change_20d": pct(cur, closes[-21]) if n > 21 else None,
        "change_60d": pct(cur, closes[-61]) if n > 61 else None,
        "ma20": rnd(ma20, digits),
        "ma60": rnd(ma60, digits),
        "vs_ma20_pct": pct(cur, ma20),
        "vs_ma60_pct": pct(cur, ma60),
        "high_60d": rnd(hi, digits),
        "low_60d": rnd(lo, digits),
        "range_pos_pct": round((cur - lo) / (hi - lo) * 100, 1) if hi > lo else None,
        "dates": [_fx_day(r) for r in rows[-65:]],
        "closes": [rnd(r["c"] * mult, digits) for r in rows[-65:]],
        "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone()
                .isoformat(timespec="seconds"),
        "source": "Yahoo Finance 일봉(지연)",
    }


def _fx_etf_rows(etf_block: Dict[str, Any], specs: Sequence[Dict[str, str]]) -> List[Dict[str, Any]]:
    """국내 상장 ETF 목록에서 지정 종목만 추려 설정액 순으로 돌려준다(없는 종목은 건너뛴다)."""
    by = {i.get("code"): i for i in (etf_block or {}).get("items") or []}
    out: List[Dict[str, Any]] = []
    for spec in specs:
        it = by.get(spec["code"])
        if not it:
            warn(f"ETF {spec['code']} 를 ETF 목록에서 찾지 못했습니다")
            continue
        row = {
            "code": it.get("code"), "name": it.get("name"),
            "type": spec.get("type"), "asset": spec.get("asset"),
            "category": it.get("category"),
            "price": it.get("price"), "change": it.get("change"),
            "change_pct": it.get("change_pct"), "nav": it.get("nav"),
            "deviation_pct": it.get("deviation_pct"),
            "aum_krw": it.get("aum_krw"), "value_krw": it.get("value_krw"),
            "volume": it.get("volume"), "return_3m": it.get("return_3m"),
        }
        out.append(row)
    out.sort(key=lambda x: (-(x.get("aum_krw") or 0), x["code"]))
    return out


def _fx_signal(score: float) -> Tuple[str, str]:
    """점수 → 신호·색조. 금·은 블록과 같은 기준(65/45)을 쓴다."""
    if score >= 65:
        return "비중확대", "buy"
    if score >= 45:
        return "중립(분할매수)", "hold"
    return "관망", "watch"


def _fx_outlook(key: str, pair: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    """환율 투자의견 — 20·60일선 추세, 20일 모멘텀, 금리차, 달러지수, 60일 레인지 위치를 가감한 참고 점수.

    점수는 50에서 시작해 항목별 가감(5~95로 자름)하며, 65점 이상 비중확대 /
    45~64점 중립(분할매수) / 45점 미만 관망이다. 값을 못 받은 항목은 빼고 계산한다.
    """
    digits = int(pair.get("digits") or 2)
    px, ma20, ma60 = pair.get("value"), pair.get("ma20"), pair.get("ma60")
    lo60, hi60 = pair.get("low_60d"), pair.get("high_60d")
    us_kr = (ctx.get("spreads") or {}).get("US_KR_10Y")
    us_jp = (ctx.get("spreads") or {}).get("US_JP_10Y")
    dxy = ctx.get("dxy") or {}
    checks: List[Dict[str, Any]] = []
    score = 50.0

    def add(name: str, value: str, verdict: str, delta: float, reason: str) -> None:
        nonlocal score
        score += delta
        checks.append({"name": name, "value": value, "verdict": verdict,
                       "delta": round(delta, 1), "reason": reason})

    if px and ma20:
        above = px >= ma20
        vs = pct(px, ma20)
        add("추세 · 20일선",
            f"{_fx_num(px, digits)}{pair.get('unit') or ''} · 20일선 {_fx_num(ma20, digits)} ({_fx_sign(vs, 2, '%')})",
            "긍정" if above else "부정", 12 if above else -12,
            f"20일선({_fx_num(ma20, digits)}{pair.get('unit') or ''})보다 {abs(vs or 0):.2f}% " +
            ("위 — 단기 흐름은 이 통화의 강세" if above else "아래 — 단기 흐름은 이 통화의 약세"))
    if px and ma60:
        above = px >= ma60
        vs = pct(px, ma60)
        add("중기 추세 · 60일선",
            f"{_fx_num(px, digits)} · 60일선 {_fx_num(ma60, digits)} ({_fx_sign(vs, 2, '%')})",
            "긍정" if above else "부정", 10 if above else -10,
            f"60일선({_fx_num(ma60, digits)})보다 {abs(vs or 0):.2f}% " +
            ("위 — 3개월 흐름도 같은 방향" if above else "아래 — 3개월 흐름은 반대 방향"))
    c20 = pair.get("change_20d")
    if c20 is not None:
        v = "긍정" if c20 > 2 else ("부정" if c20 < -2 else "중립")
        add("20일 모멘텀", _fx_sign(c20, 2, "%"), v,
            10 if c20 > 2 else (-10 if c20 < -2 else 0),
            f"최근 20거래일 {_fx_sign(c20, 2, '%')} — " +
            ("상승 탄력이 붙은 구간" if c20 > 2 else ("하락 압력이 이어지는 구간" if c20 < -2 else "방향성이 약한 구간")))

    if key == "USDKRW" and us_kr is not None:
        v10 = us_kr.get("value")
        v = "긍정" if v10 >= 1.0 else ("부정" if v10 <= -0.5 else "중립")
        add("한미 10년물 금리차", _fx_sign(v10, 2, "%p") + " (미 − 한)", v,
            10 if v10 >= 1.0 else (-10 if v10 <= -0.5 else 4 if v10 > 0 else 0),
            f"미국 10년물 − 한국 10년물 = {_fx_sign(v10, 2, '%p')} — " +
            ("달러 예금·채권 금리 우위가 커 원화 자금의 달러 이동 압력(원화 약세 요인)" if v10 >= 1.0 else
             ("한국 금리가 더 높아 원화 매력이 살아 있는 구간" if v10 <= -0.5 else "금리차가 크지 않아 방향성 중립")))
    if key == "JPYKRW100" and us_jp is not None:
        v10 = us_jp.get("value")
        v = "긍정" if v10 <= 1.0 else "부정"
        add("미일 10년물 금리차", _fx_sign(v10, 2, "%p") + " (미 − 일)", v,
            8 if v10 <= 1.0 else (-10 if v10 >= 2.5 else -5),
            f"미국 10년물 − 일본 10년물 = {_fx_sign(v10, 2, '%p')} — " +
            ("금리차가 좁혀지면 엔 강세(100엔/원 상승) 압력" if v10 <= 1.0 else
             ("금리차가 크게 벌어진 상태라 엔 약세 압력이 이어짐" if v10 >= 2.5 else "금리차가 넓은 편이라 엔에는 부담")))
    if dxy.get("change_20d") is not None:
        d20 = dxy["change_20d"]
        if key == "USDKRW":
            v = "긍정" if d20 >= 0.5 else ("부정" if d20 <= -0.5 else "중립")
            add("달러 인덱스(DXY)", f"{_fx_num(dxy.get('value'), 3)} · 20일 {_fx_sign(d20, 2, '%')}", v,
                10 if d20 >= 0.5 else (-10 if d20 <= -0.5 else 0),
                f"달러 인덱스 20일 {_fx_sign(d20, 2, '%')} — " +
                ("달러가 주요 통화 대비 강해 원/달러에도 상방 압력" if d20 >= 0.5 else
                 ("달러 약세 구간이라 원/달러 상단은 눌리는 모습" if d20 <= -0.5 else "달러는 방향성 중립")))
        else:
            v = "긍정" if d20 <= -0.5 else ("부정" if d20 >= 0.5 else "중립")
            add("달러 인덱스(DXY)", f"{_fx_num(dxy.get('value'), 3)} · 20일 {_fx_sign(d20, 2, '%')}", v,
                6 if d20 <= -0.5 else (-6 if d20 >= 0.5 else 0),
                f"달러 인덱스 20일 {_fx_sign(d20, 2, '%')} — " +
                ("달러 약세는 엔에 우호적" if d20 <= -0.5 else ("달러 강세는 엔 약세로 이어지는 구간" if d20 >= 0.5 else "달러는 방향성 중립")))
    pos = pair.get("range_pos_pct")
    if pos is not None:
        if pos >= 85:
            add("60일 레인지 위치", f"{pos:.0f}% (고점 부근)", "부정", -6,
                f"최근 3개월 범위 {_fx_num(lo60, digits)}~{_fx_num(hi60, digits)}의 {pos:.0f}% 지점 — 고점 추격보다 눌림 대기")
        elif pos <= 15:
            add("60일 레인지 위치", f"{pos:.0f}% (저점 부근)", "긍정", 6,
                f"최근 3개월 범위의 {pos:.0f}% 지점 — 저점 부근이라 분할 진입 부담이 작음")
        else:
            add("60일 레인지 위치", f"{pos:.0f}%", "중립", 0,
                f"최근 3개월 범위의 {pos:.0f}% 지점 — 위아래 여지가 남은 자리")

    score = max(5.0, min(95.0, score))
    signal_, tone = _fx_signal(score)
    checks.sort(key=lambda c: -abs(c.get("delta") or 0))
    reasons = [c["reason"] for c in checks if (c.get("delta") or 0) != 0][:3]
    if len(reasons) < 3:
        reasons += [c["reason"] for c in checks if c["reason"] not in reasons][:3 - len(reasons)]

    if key == "USDKRW":
        base_w, name_kr = "총자산의 10~20%", "달러"
        risk = ("달러/원은 하루 1% 안팎으로도 움직입니다. 한 번에 담지 말고 3~4회로 나눠 평균 단가를 만드세요.")
    else:
        base_w, name_kr = "총자산의 3~5%", "엔"
        risk = ("엔화는 금리차·정책 변화에 크게 흔들리고 원/엔 시세는 변동성이 큽니다. "
                "여행·결제 목적 자금과 투자 목적 자금을 나눠 두세요.")
    if tone == "buy":
        weight = base_w + " 범위의 상단까지 (분할로 늘리기)"
    elif tone == "hold":
        weight = base_w + " 범위의 중간, 3~4회 분할 진입"
    else:
        weight = base_w + " 범위의 하단 유지, 신규 매수는 보류"

    if ma20:
        short_txt = (f"20일선({_fx_num(ma20, digits)}{pair.get('unit') or ''}) 부근 조정에서 분할, " +
                     (f"60일 저점({_fx_num(lo60, digits)}) 이탈 시 손절·비중 축소" if lo60 else "20일선 이탈 시 관망"))
    else:
        short_txt = "이동평균을 계산할 만큼 시세가 모이지 않아 단기 자리는 관망"
    if key == "USDKRW":
        mid_txt = ("한미 금리차 " + (_fx_sign((us_kr or {}).get("value"), 2, "%p")) +
                   "와 달러지수 흐름이 같은 방향이면 비중 유지, 둘 중 하나가 뒤집히면 축소")
    else:
        mid_txt = ("미일 금리차 " + (_fx_sign((us_jp or {}).get("value"), 2, "%p")) +
                   "가 좁혀지는지와 달러지수가 꺾이는지를 함께 봅니다. 둘 다 확인되면 비중 확대")
    if hi60 and px and hi60 > 0 and px >= hi60 * 0.98:
        mid_txt += f". 60일 고점({_fx_num(hi60, digits)}) 부근이라 추격보다 눌림 대기"

    return {"signal": signal_, "tone": tone, "score": round(score, 1),
            "reasons": reasons, "checks": checks,
            "short": short_txt, "mid": mid_txt, "weight": weight, "risk": risk}


def collect_fx_invest(fx: Dict[str, Any], bonds: Dict[str, Any],
                      etf_block: Dict[str, Any]) -> Dict[str, Any]:
    """💱 환율 투자 블록 — 주요 통화 시세·65일 일봉, 한미/미일 금리차 연계 투자의견, 국내 환율 ETF."""
    now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    warn_list: List[str] = []
    pairs: List[Dict[str, Any]] = []
    for spec in FX_INVEST_SPECS:
        rows = _fx_pair_series(spec)
        blk = _fx_pair_block(spec, rows)
        if not blk:
            warn(f"환율 투자 {spec['name']}({spec['symbol']}) 수집 실패")
            warn_list.append(f"{spec['name']} 시세를 받지 못했습니다(화면에서 제외).")
            continue
        pairs.append(blk)
        log(f"환율 투자 {spec['name']} {blk['value']}")
    by_pair = {p["key"]: p for p in pairs}

    bmap = {i.get("key"): i for i in (bonds or {}).get("items") or []}
    us10 = bmap.get("US10Y") or {}
    kr10 = bmap.get("KR10Y") or {}
    jp10 = bmap.get("JP10Y") or {}

    def spread(key: str, a: Dict[str, Any], b: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
        if a.get("value") is None or b.get("value") is None:
            return None
        v = round(float(a["value"]) - float(b["value"]), 3)
        return {"key": key, "name": name, "value": v, "unit": "%p", "bp": round(v * 100, 1),
                "parts": [a.get("name"), b.get("name")]}

    spreads = {s["key"]: s for s in (
        spread("US_KR_10Y", us10, kr10, "한미 10년물 금리차(미 − 한)"),
        spread("US_JP_10Y", us10, jp10, "미일 10년물 금리차(미 − 일)"),
    ) if s}

    dxy = by_pair.get("DXY") or {}
    ctx = {"spreads": spreads, "dxy": dxy}

    outlook = {"disclaimer": ("수집한 시세·금리차로만 계산한 참고용 신호입니다. 투자 자문·권유가 아니며, "
                              "환율의 방향을 예측하거나 수익률을 보장하지 않습니다.")}
    if by_pair.get("USDKRW"):
        outlook["usd"] = _fx_outlook("USDKRW", by_pair["USDKRW"], ctx)
    if by_pair.get("JPYKRW100"):
        outlook["jpy"] = _fx_outlook("JPYKRW100", by_pair["JPYKRW100"], ctx)

    # ---- 매크로 신호 3칸 (달러지수 · 한미 금리차 · 원/달러 60일 레인지) ----
    macro: List[Dict[str, Any]] = []
    if dxy.get("value") is not None:
        d20 = dxy.get("change_20d")
        macro.append({
            "name": "달러 인덱스(DXY)", "value": _fx_num(dxy.get("value"), 3),
            "sub": "20일 " + _fx_sign(d20, 2, "%"),
            "tone": "good" if (d20 is not None and d20 <= -0.5) else ("bad" if (d20 is not None and d20 >= 0.5) else "flat"),
            "note": "달러 강세는 원·엔 모두에 부담, 약세는 우호적(지수 상승 = 달러 강세)",
        })
    sk = spreads.get("US_KR_10Y")
    if sk:
        macro.append({
            "name": "한미 10년물 금리차", "value": _fx_sign(sk["value"], 2, "%p"),
            "sub": f"미 {_fx_num(us10.get('value'), 3)}% · 한 {_fx_num(kr10.get('value'), 3)}%",
            "tone": "bad" if sk["value"] >= 1.0 else ("good" if sk["value"] <= -0.5 else "flat"),
            "note": "미국 금리가 더 높을수록 원화 자금의 달러 이동 압력(원화 약세 요인)",
        })
    usd = by_pair.get("USDKRW") or {}
    if usd.get("value") is not None:
        pos = usd.get("range_pos_pct")
        macro.append({
            "name": "원/달러 60일 레인지", "value": f"{pos:.0f}%" if pos is not None else "—",
            "sub": f"{_fx_num(usd.get('low_60d'), 2)} ~ {_fx_num(usd.get('high_60d'), 2)}원",
            "tone": "bad" if (pos is not None and pos >= 85) else ("good" if (pos is not None and pos <= 15) else "flat"),
            "note": "100%에 가까울수록 3개월 고점(원화 약세 극단), 0%에 가까울수록 저점",
        })
    outlook["macro"] = macro

    etfs = _fx_etf_rows(etf_block, FX_INVEST_ETF_SPECS)
    if not etfs:
        warn_list.append("국내 상장 환율 ETF 목록을 받지 못했습니다.")

    return {
        "available": bool(pairs),
        "asof": now_iso,
        "usdkrw": (by_pair.get("USDKRW") or {}).get("value"),
        "pairs": pairs,
        "spreads": list(spreads.values()),
        "outlook": outlook,
        "etfs": etfs,
        "warnings": warn_list,
        "note": ("환율 시세는 Yahoo Finance 일봉 종가(지연)이고, 원/달러·100엔/원·원/유로·원/위안은 "
                 "1단위당 원화로 표기했습니다(100엔/원은 100엔을 원으로 환산). 100엔·유로·위안이 "
                 "직접 시세를 받지 못하면 달러 환율 두 개로 환산해 계산하며, 그 경우 값은 교차환율입니다. "
                 "USD/KRW·EUR/KRW 계열은 표기 통화가 달라 서로 더하거나 비교하지 마세요."),
        "sources": [
            {"name": "Yahoo Finance chart API", "use": "원/달러(KRW=X)·100엔/원(JPYKRW=X)·원/유로(EURKRW=X)·"
                                                    "원/위안(CNYKRW=X)·달러지수(DX-Y.NYB) 6개월 일봉 — 추세·모멘텀·차트"},
            {"name": "CNBC quote API (Tradeweb 호가)", "use": "한미·미일 10년물 국채금리 — 금리차 연계 신호"},
            {"name": "NAVER 증권 ETF 목록 API", "use": "국내 상장 환율 ETF 현재가·NAV·순자산·3개월 수익률"},
        ],
    }


def _bond_quote_block(spec: Dict[str, str], quotes: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """시장 호가 한 건 — 금리(%), 전일 대비, bp 변동."""
    q = quotes.get(spec["symbol"]) or {}
    val = _num_from(q.get("last"))
    if val is None:
        return None
    chg = _num_from(q.get("change"))
    prev = _num_from(q.get("previous_day_closing"))
    if chg is None and prev is not None:
        chg = round(val - prev, 4)
    return {
        "key": spec["key"], "name": spec["name"], "short": spec.get("short") or spec["name"],
        "market": spec.get("market"), "symbol": spec["symbol"],
        "kind": "yield", "unit": "%", "digits": 3,
        "value": round(val, 3), "prev": rnd(prev, 3), "change": rnd(chg, 4),
        "bp": rnd(chg * 100, 1) if chg is not None else None,
        "asof": q.get("last_time"), "source": "CNBC(Tradeweb)",
        "has_series": False,
    }


def _bond_series_block(spec: Dict[str, Any], rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """금리·채권 ETF 하나의 65일 일봉 요약 — 금리는 bp, 가격은 %로 20·60일 변화를 낸다."""
    if not rows:
        return None
    digits = int(spec["digits"])
    closes = [r["c"] for r in rows]
    n = len(closes)
    cur, prev = closes[-1], (closes[-2] if n > 1 else None)
    ma20 = sum(closes[-20:]) / 20 if n >= 20 else None
    ma60 = sum(closes[-60:]) / 60 if n >= 60 else None
    is_yield = spec["kind"] == "yield"
    d20 = (cur - closes[-21]) if n > 21 else None
    d60 = (cur - closes[-61]) if n > 61 else None
    win = closes[-60:] if n >= 20 else closes
    return {
        "key": spec["key"], "name": spec["name"], "short": spec.get("short") or spec["name"],
        "symbol": spec["symbol"], "kind": spec["kind"], "unit": spec["unit"],
        "digits": digits, "has_series": True,
        "value": rnd(cur, digits),
        "prev": rnd(prev, digits) if prev is not None else None,
        "change": rnd(cur - prev, digits) if prev is not None else None,
        "change_pct": pct(cur, prev),
        "bp": rnd((cur - prev) * 100, 1) if (is_yield and prev is not None) else None,
        "change_20d_bp": rnd(d20 * 100, 1) if (is_yield and d20 is not None) else None,
        "change_60d_bp": rnd(d60 * 100, 1) if (is_yield and d60 is not None) else None,
        "change_20d": pct(cur, closes[-21]) if n > 21 else None,
        "mas": {"ma20": rnd(ma20, digits), "ma60": rnd(ma60, digits)},
        "high_60d": rnd(max(win), digits), "low_60d": rnd(min(win), digits),
        "dates": [_fx_day(r) for r in rows[-65:]],
        "closes": [rnd(r["c"], digits) for r in rows[-65:]],
        "asof": dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).astimezone()
                .isoformat(timespec="seconds"),
        "source": "Yahoo Finance 일봉(지연)",
    }


def _bond_etf_return(etfs: List[Dict[str, Any]], code: str) -> Optional[float]:
    for e in etfs:
        if e.get("code") == code:
            return e.get("return_3m")
    return None


def _bond_outlook(key: str, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """듀레이션별 채권 투자의견 — 금리 추세(20·60일 bp), 커브·한미 금리차, 금리 수준, ETF 모멘텀을 가감.

    점수는 50에서 시작해 항목별 가감(5~95로 자름)한다. 금리는 '내려가면 채권 가격이 오른다'는
    방향만 반영하며, 값을 못 받은 항목은 빼고 계산한다.
    """
    by = ctx.get("by") or {}
    us10, us30, us5 = by.get("US10Y") or {}, by.get("US30Y") or {}, by.get("US5Y") or {}
    tlt, ief, shy = by.get("TLT") or {}, by.get("IEF") or {}, by.get("SHY") or {}
    kr3, kr10 = by.get("KR3Y") or {}, by.get("KR10Y") or {}
    us2 = by.get("US2Y") or {}
    checks: List[Dict[str, Any]] = []
    score = 50.0

    def add(name: str, value: str, verdict: str, delta: float, reason: str) -> None:
        nonlocal score
        score += delta
        checks.append({"name": name, "value": value, "verdict": verdict,
                       "delta": round(delta, 1), "reason": reason})

    def bp_verdict(bp: Optional[float], good_down: bool = True) -> str:
        if bp is None:
            return "중립"
        if good_down:
            return "긍정" if bp <= -10 else ("부정" if bp >= 10 else "중립")
        return "긍정" if bp >= 10 else ("부정" if bp <= -10 else "중립")

    if key == "us_long":
        d20, d60 = us30.get("change_20d_bp"), us30.get("change_60d_bp")
        if d20 is not None:
            add("30년물 금리 20일", _fx_sign(d20, 0, "bp"), bp_verdict(d20),
                14 if d20 <= -15 else (-14 if d20 >= 15 else 0),
                f"미 30년물 {_fx_num(us30.get('value'), 3)}% · 20거래일 {_fx_sign(d20, 0, 'bp')} — " +
                ("금리가 내려 장기채 가격에는 순풍" if d20 <= -15 else
                 ("금리가 올라 장기채 가격에는 역풍" if d20 >= 15 else "금리 방향이 뚜렷하지 않음")))
        if d60 is not None:
            add("30년물 금리 60일", _fx_sign(d60, 0, "bp"), bp_verdict(d60),
                10 if d60 <= -25 else (-10 if d60 >= 25 else 0),
                f"3개월 {_fx_sign(d60, 0, 'bp')} — " +
                ("중기적으로도 금리 하락 흐름" if d60 <= -25 else
                 ("중기 금리 상승 흐름이 이어짐" if d60 >= 25 else "3개월 금리는 횡보")))
        c20 = tlt.get("change_20d")
        if c20 is not None:
            add("TLT 20일 모멘텀", _fx_sign(c20, 2, "%"), "긍정" if c20 >= 1 else ("부정" if c20 <= -1 else "중립"),
                10 if c20 >= 1 else (-10 if c20 <= -1 else 0),
                f"미 20년+ 장기채 ETF(TLT) 20일 {_fx_sign(c20, 2, '%')} — " +
                ("가격 흐름이 살아 있음" if c20 >= 1 else ("가격 흐름이 꺾임" if c20 <= -1 else "가격은 횡보")))
        sp = (ctx.get("spreads") or {}).get("US_30Y_10Y")
        if sp:
            v = sp["value"]
            add("미 30−10년 커브", _fx_sign(v, 2, "%p"), "부정" if v >= 0.5 else ("긍정" if v < 0 else "중립"),
                -8 if v >= 0.5 else (8 if v < 0 else 0),
                f"30년물 − 10년물 = {_fx_sign(v, 2, '%p')} — " +
                ("장기물에 기간 프리미엄이 붙어 있어(가팔라짐) 장기채 부담" if v >= 0.5 else
                 ("장기물 금리가 더 낮은 역전 구간이라 장기채 매력" if v < 0 else "커브가 평평해 추가 신호 없음")))
        if us30.get("value") is not None:
            v30 = float(us30["value"])
            add("30년물 금리 수준", f"{_fx_num(v30, 3)}%",
                "긍정" if v30 >= 4.8 else ("부정" if v30 < 4.0 else "중립"),
                8 if v30 >= 4.8 else (-6 if v30 < 4.0 else 0),
                f"미 30년물 {_fx_num(v30, 3)}% — " +
                ("4.8% 이상은 장기 보유 이자 매력 구간으로 보는 자체 기준" if v30 >= 4.8 else
                 ("4.0% 미만은 이자 매력이 낮은 구간" if v30 < 4.0 else "이자 매력이 중간 구간")))
        hedge = ("환헤지(H): 금리 하락 이익이 헤지 비용으로 일부 상쇄될 수 있음. "
                 "한미 금리차가 벌어져 있으면 환노출(UH) 쪽이 유리한 경우가 많습니다.")
        dur = ("듀레이션: 30년물·TLT(Long)는 금리 1%p 하락 시 가격이 15~20% 오르는 대신 반대로도 크게 움직입니다. "
               "처음이면 TLT 40% + IEF 60%처럼 중기채를 섞어 변동을 낮추세요.")
        base_w = "채권 자산의 20~40%"
    elif key == "kr_bond":
        c10 = _bond_etf_return(ctx.get("etfs") or [], "365780")
        if c10 is not None:
            add("국고채10년 ETF 3개월", _fx_sign(c10, 2, "%"),
                "긍정" if c10 >= 5 else ("부정" if c10 <= -3 else "중립"),
                10 if c10 >= 5 else (-8 if c10 <= -3 else 0),
                f"ACE 국고채10년 3개월 {_fx_sign(c10, 2, '%')} — " +
                ("금리 하락(가격 상승) 흐름이 진행된 구간, 추격은 나눠서" if c10 >= 5 else
                 ("가격이 밀린 구간" if c10 <= -3 else "가격은 횡보")))
        if kr10.get("value") is not None:
            v = float(kr10["value"])
            add("국고 10년물 금리 수준", f"{_fx_num(v, 3)}%",
                "긍정" if v >= 3.5 else ("부정" if v < 2.8 else "중립"),
                8 if v >= 3.5 else (-6 if v < 2.8 else 0),
                f"한국 국고채 10년 {_fx_num(v, 3)}% — " +
                ("3.5% 이상은 만기 보유 이자 매력 구간으로 보는 자체 기준" if v >= 3.5 else
                 ("2.8% 미만은 이자 매력이 낮은 구간" if v < 2.8 else "이자 매력이 중간 구간")))
        if kr3.get("value") is not None and kr10.get("value") is not None:
            sp = round(float(kr10["value"]) - float(kr3["value"]), 3)
            add("국고 10−3년 커브", _fx_sign(sp, 2, "%p"),
                "부정" if sp >= 0.5 else ("긍정" if sp < 0 else "중립"),
                -6 if sp >= 0.5 else (6 if sp < 0 else 0),
                f"10년물 − 3년물 = {_fx_sign(sp, 2, '%p')} — " +
                ("장기물에 기간 프리미엄이 붙은 구간" if sp >= 0.5 else
                 ("장단기 역전 구간(경기 둔화 신호로 읽혀 온 형태)" if sp < 0 else "커브가 평평한 구간")))
        kr_us = (ctx.get("spreads") or {}).get("KR_US_10Y")
        if kr_us:
            v = kr_us["value"]
            add("한미 10년물 금리차", _fx_sign(v, 2, "%p") + " (한 − 미)",
                "부정" if v <= -0.5 else ("긍정" if v >= 0 else "중립"),
                -8 if v <= -0.5 else (8 if v >= 0 else 0),
                f"한국 − 미국 = {_fx_sign(v, 2, '%p')} — " +
                ("미국 금리가 더 높아 국내 채권에는 금리 상방(가격 하방) 압력" if v <= -0.5 else
                 ("한국 금리가 더 높아 외국인 자금 유입에 우호적" if v >= 0 else "금리차가 작아 중립")))
        hedge = ("국내 국고채 ETF는 원화 자산이라 환헤지가 필요 없습니다. "
                 "달러 자금으로 국내 채권에 접근할 때만 환전·헤지 비용을 따로 계산하세요.")
        dur = ("듀레이션: 국고채10년 ETF는 중기(약 8~9년), 30년 ETF·스트립은 장기(15년 이상)입니다. "
               "금리 하락에는 장기가 유리하지만 상승에는 손실이 커집니다.")
        base_w = "채권 자산의 40~70%"
    else:                                    # 단기·파킹형
        us2v = us2.get("value")
        if us2v is not None:
            add("미 2년물 금리", f"{_fx_num(us2v, 3)}%",
                "긍정" if us2v >= 4.3 else ("부정" if us2v < 3.5 else "중립"),
                8 if us2v >= 4.3 else (-6 if us2v < 3.5 else 0),
                f"미 2년물 {_fx_num(us2v, 3)}% — " +
                ("단기 달러 자금의 이자 매력이 높은 구간" if us2v >= 4.3 else
                 ("단기 이자 매력이 낮아 파킹 대기 이유가 약함" if us2v < 3.5 else "단기 이자는 중간 구간")))
        sp = (ctx.get("spreads") or {}).get("US_10Y_2Y")
        if sp:
            v = sp["value"]
            add("미 10−2년 커브", _fx_sign(v, 2, "%p"), "긍정" if v < 0 else "중립",
                8 if v < 0 else 0,
                f"10년물 − 2년물 = {_fx_sign(v, 2, '%p')} — " +
                ("역전 구간이라 짧게 굴리는 쪽이 안전" if v < 0 else "정상 커브라 단기물에 특별한 우위는 없음"))
        c30 = _bond_etf_return(ctx.get("etfs") or [], "385560")
        if c30 is not None and c30 >= 10:
            add("장기채 랠리 강도", _fx_sign(c30, 2, "%") + " (국고채30년 3개월)",
                "긍정", 6,
                f"국고채30년 ETF 3개월 {_fx_sign(c30, 2, '%')} — 장기채가 크게 올라 추격 부담, 대기자금 몫을 남겨 둘 구간")
        vix = (ctx.get("vix") or {}).get("value")
        if vix is not None:
            add("시장 변동성(VIX)", f"{_fx_num(vix, 2)}",
                "긍정" if vix >= 22 else "중립",
                6 if vix >= 22 else 0,
                f"VIX {_fx_num(vix, 2)} — " + ("변동성이 높아 현금성 자산을 두는 편이 편한 구간" if vix >= 22 else "변동성이 낮아 파킹 대기의 이점이 작음"))
        hedge = ("달러 파킹(미국달러 SOFR·단기채 ETF)은 환노출(UH) 상품이라 원/차익이 환율에 따라 달라집니다. "
                 "원화 파킹(CD·KOFR)은 환율 영향이 없습니다.")
        dur = "듀레이션: 0.1~1년 수준. 금리 변동에 거의 영향이 없어 '자리 비우기' 용도로 씁니다."
        base_w = "대기자금의 50~100%"

    score = max(5.0, min(95.0, score))
    signal_, tone = _fx_signal(score)
    checks.sort(key=lambda c: -abs(c.get("delta") or 0))
    reasons = [c["reason"] for c in checks if (c.get("delta") or 0) != 0][:3]
    if len(reasons) < 3:
        reasons += [c["reason"] for c in checks if c["reason"] not in reasons][:3 - len(reasons)]
    if not reasons:
        reasons = ["금리·가격 데이터를 받지 못해 투자의견을 계산하지 못했습니다."]

    if tone == "buy":
        weight = base_w + " 범위의 상단까지 (분할로 늘리기)"
    elif tone == "hold":
        weight = base_w + " 범위의 중간, 2~3회 분할 진입"
    else:
        weight = base_w + " 범위의 하단 유지, 신규 매수는 보류"

    if key == "us_long":
        short_txt = ("30년물 금리가 20일선 흐름에서 꺾이면 TLT·장기채 ETF를 2~3회 분할, "
                     "반대로 20일 변화가 +15bp를 넘으면 신규 매수를 멈춥니다")
        mid_txt = "금리 인하 사이클이 확인되고 커브가 평평해질 때 장기채 비중을 늘리고, 커브가 다시 가팔라지면 중기채로 옮깁니다"
    elif key == "kr_bond":
        short_txt = "국고채10년 ETF를 기준으로 3.5% 이상 구간에서 분할, 3개월 급등 뒤에는 눌림을 기다립니다"
        mid_txt = "한미 금리차가 -0.5%p보다 벌어지면 국내 채권에는 역풍, 좁혀지면 외국인 유입과 함께 순풍"
    else:
        short_txt = "파킹형(CD·KOFR·머니마켓)으로 대기하면서, 장기채가 3개월 급등한 뒤 눌릴 때 분할 이동"
        mid_txt = "미 2년물이 4.3% 위에 있는 동안은 달러 단기채, 3.5% 아래로 내려오면 만기를 조금씩 늘립니다"

    return {"signal": signal_, "tone": tone, "score": round(score, 1),
            "reasons": reasons, "checks": checks,
            "short": short_txt, "mid": mid_txt, "weight": weight,
            "hedge": hedge, "duration": dur}


def collect_bond_invest(bonds: Dict[str, Any], etf_block: Dict[str, Any],
                        liquidity: Dict[str, Any]) -> Dict[str, Any]:
    """🏦 채권 투자 블록 — 미·한 금리, 미국 채권 ETF 65일 일봉, 커브·한미 금리차, 듀레이션별 투자의견."""
    now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    warn_list: List[str] = []
    marks: List[Dict[str, Any]] = []

    for spec in BOND_INVEST_SPECS:
        rows = _fx_rows(spec["symbol"])
        blk = _bond_series_block(spec, rows)
        if not blk:
            warn(f"채권 벤치마크 {spec['name']}({spec['symbol']}) 수집 실패")
            warn_list.append(f"{spec['name']}({spec['symbol']}) 일봉을 받지 못했습니다(화면에서 제외).")
            continue
        marks.append(blk)
        log(f"채권 벤치마크 {spec['key']} {blk['value']}")

    quotes = _cnbc_quotes([q["symbol"] for q in BOND_INVEST_QUOTES])
    bmap = {i.get("key"): i for i in (bonds or {}).get("items") or []}
    series_keys = {m["key"] for m in marks}
    for spec in BOND_INVEST_QUOTES:
        blk = _bond_quote_block(spec, quotes)
        if not blk and spec["key"] in bmap:
            # CNBC 이 비었으면 기존 bonds 블록 값으로 채운다(미 2·10·30년·한 10년은 여기 있다).
            old = bmap[spec["key"]]
            blk = {"key": spec["key"], "name": spec["name"], "short": spec.get("short"),
                   "market": spec.get("market"), "symbol": spec["symbol"],
                   "kind": "yield", "unit": "%", "digits": 3,
                   "value": old.get("value"), "prev": old.get("prev"), "change": old.get("change"),
                   "bp": old.get("bp"), "asof": old.get("asof"), "source": old.get("source"),
                   "has_series": False}
        if not blk:
            warn_list.append(f"{spec['name']} 금리를 받지 못했습니다.")
            continue
        if spec["key"] in series_keys and blk.get("value") is not None:
            # 일봉으로 이미 들어온 미국 10·30년물은 행을 두 개 만들지 않고, 같은 시점의 시장 호가를
            #   교차검증 값으로만 붙인다(화면 값은 일봉 종가를 그대로 쓴다).
            for m in marks:
                if m["key"] != spec["key"]:
                    continue
                m["quote"] = {"value": blk["value"], "asof": blk.get("asof"),
                              "source": blk.get("source"), "bp": blk.get("bp")}
                gap = round(float(blk["value"]) - float(m["value"]), 3)
                if abs(gap) >= 0.02:
                    warn_list.append(f"{spec['name']} 일봉 종가({m['value']}%)와 시장 호가({blk['value']}%)가 "
                                     f"{gap:+.3f}%p 차이 — 기준 시점이 다를 수 있습니다.")
            continue
        marks.append(blk)

    by = {m["key"]: m for m in marks}

    def spread(key: str, a: str, b: str, name: str, a_name: str, b_name: str) -> Optional[Dict[str, Any]]:
        x, y = by.get(a) or {}, by.get(b) or {}
        if x.get("value") is None or y.get("value") is None:
            return None
        v = round(float(x["value"]) - float(y["value"]), 3)
        return {"key": key, "name": name, "value": v, "unit": "%p", "bp": round(v * 100, 1),
                "parts": [a_name, b_name]}

    spreads = {s["key"]: s for s in (
        spread("US_10Y_2Y", "US10Y", "US2Y", "미 장단기 금리차 (10년 − 2년)", "미 10년", "미 2년"),
        spread("US_30Y_10Y", "US30Y", "US10Y", "미 장기 금리차 (30년 − 10년)", "미 30년", "미 10년"),
        spread("KR_10Y_3Y", "KR10Y", "KR3Y", "국고채 커브 (10년 − 3년)", "한 10년", "한 3년"),
        spread("KR_US_10Y", "KR10Y", "US10Y", "한미 10년물 금리차 (한 − 미)", "한 10년", "미 10년"),
    ) if s}

    etfs = _fx_etf_rows(etf_block, BOND_INVEST_ETF_SPECS)
    if not etfs:
        warn_list.append("국내 상장 채권 ETF 목록을 받지 못했습니다.")

    lq = {i.get("key"): i for i in (liquidity or {}).get("indicators") or []}
    ctx = {"by": by, "spreads": spreads, "etfs": etfs, "vix": lq.get("VIX") or {}}

    outlook = {"disclaimer": ("수집한 금리·가격으로만 계산한 참고용 신호입니다. 투자 자문·권유가 아니며, "
                              "금리의 방향이나 채권 가격을 예측하지 않습니다.")}
    for key in ("us_long", "kr_bond", "parking"):
        outlook[key] = _bond_outlook(key, ctx)

    # ---- 금리·스프레드 신호 3칸 ----
    macro: List[Dict[str, Any]] = []
    if by.get("US10Y", {}).get("value") is not None:
        u = by["US10Y"]
        macro.append({
            "name": "미 10년물", "value": f"{_fx_num(u['value'], 3)}%",
            "sub": "20일 " + _fx_sign(u.get("change_20d_bp"), 0, "bp"),
            "tone": "good" if (u.get("change_20d_bp") is not None and u["change_20d_bp"] <= -10)
                    else ("bad" if (u.get("change_20d_bp") is not None and u["change_20d_bp"] >= 10) else "flat"),
            "note": "금리 하락 = 채권 가격 상승. 20일 변화가 -10bp 이하면 순풍",
        })
    s2 = spreads.get("US_10Y_2Y")
    if s2:
        macro.append({
            "name": "미 장단기 금리차", "value": _fx_sign(s2["value"], 2, "%p"),
            "sub": "10년 − 2년", "tone": "good" if s2["value"] < 0 else "flat",
            "note": "역전(−)이면 경기 둔화 신호로 읽혀 왔고, 짧은 만기가 상대적으로 유리",
        })
    sk = spreads.get("KR_US_10Y")
    if sk:
        macro.append({
            "name": "한미 10년물 금리차", "value": _fx_sign(sk["value"], 2, "%p"),
            "sub": f"한 {_fx_num((by.get('KR10Y') or {}).get('value'), 3)}% · 미 {_fx_num((by.get('US10Y') or {}).get('value'), 3)}%",
            "tone": "bad" if sk["value"] <= -0.5 else ("good" if sk["value"] >= 0 else "flat"),
            "note": "한국이 −0.5%p보다 낮으면 원화 채권에는 금리 상방 압력",
        })
    outlook["macro"] = macro

    return {
        "available": bool(marks),
        "asof": now_iso,
        "benchmarks": marks,
        "spreads": list(spreads.values()),
        "outlook": outlook,
        "etfs": etfs,
        "warnings": warn_list,
        "note": ("미국 금리는 Yahoo Finance 의 10·30·5년물 지수(^TNX·^TYX·^FVX)와 미국 채권 ETF(TLT·IEF·SHY) "
                 "일봉 종가(지연)이고, 한국 국고채 3·5·10년과 미국 2·10·30년의 현재값은 CNBC(Tradeweb) 시장 "
                 "호가입니다. 한국 국고채의 일별 시계열은 쓰는 공개 소스에 없어 현재값·전일 변동(bp)만 싣고, "
                 "추정 시계열을 만들지 않았습니다. 금리와 채권 ETF 가격은 서로 반대로 움직입니다(금리↓ → 가격↑)."),
        "sources": [
            {"name": "Yahoo Finance chart API", "use": "미 국채 10·30·5년물 지수(^TNX·^TYX·^FVX)와 "
                                                    "미국 채권 ETF(TLT·IEF·SHY) 6개월 일봉 — 금리 추세·차트"},
            {"name": "CNBC quote API (Tradeweb 호가)", "use": "한국 국고채 3·5·10년, 미국 2·10·30년 현재 금리와 전일 변동"},
            {"name": "NAVER 증권 ETF 목록 API", "use": "국내 상장 채권 ETF 현재가·NAV·순자산·3개월 수익률"},
            {"name": "FRED·Yahoo(유동성 지표)", "use": "VIX — 단기·파킹형 판단의 변동성 신호"},
        ],
    }


def liquidity_temperature(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """수집된 지표로만 계산하는 유동성 온도(참고용)."""
    by = {i["key"]: i for i in items}

    def clamp(x: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, x))

    score = 0.0
    components: List[Dict[str, Any]] = []

    t = by.get("US10Y")
    if t and t.get("change_20d") is not None:
        s = clamp(-t["change_20d"] * 100, -25, 25)   # 금리 0.1%p 상승 → -10점
        score += s
        components.append({"key": "US10Y", "name": t["name"], "score": round(s, 1),
                           "detail": f"20거래일 {t['change_20d']:+.2f}%p"})

    d = by.get("DXY")
    if d and d.get("change_20d") is not None:
        s = clamp(-d["change_20d"] * 8, -20, 20)
        score += s
        components.append({"key": "DXY", "name": d["name"], "score": round(s, 1),
                           "detail": f"20거래일 {d['change_20d']:+.2f}%"})

    k = by.get("USDKRW")
    if k and k.get("change_20d") is not None:
        s = clamp(-k["change_20d"] * 8, -15, 15)     # 원화 약세 = 긴축적
        score += s
        components.append({"key": "USDKRW", "name": k["name"], "score": round(s, 1),
                           "detail": f"20거래일 {k['change_20d']:+.2f}%"})

    v = by.get("VIX")
    if v:
        s = clamp((18 - v["value"]) * 1.5, -20, 15)  # VIX 18 기준선
        score += s
        components.append({"key": "VIX", "name": v["name"], "score": round(s, 1),
                           "detail": f"현재 {v['value']}"})

    g = by.get("GOLD")
    if g and g.get("change_20d") is not None:
        s = clamp(-g["change_20d"] * 3, -10, 10)     # 안전자산 선호 = 위험회피
        score += s
        components.append({"key": "GOLD", "name": g["name"], "score": round(s, 1),
                           "detail": f"20거래일 {g['change_20d']:+.2f}%"})

    o = by.get("WTI")
    if o and o.get("change_20d") is not None:
        s = clamp(-o["change_20d"] * 2, -10, 10)     # 유가 급등 = 물가·긴축 압력
        score += s
        components.append({"key": "WTI", "name": o["name"], "score": round(s, 1),
                           "detail": f"20거래일 {o['change_20d']:+.2f}%"})

    score = round(clamp(score, -100, 100), 1)
    if score >= 15:
        level, tone = "완화", "risk-on"
    elif score <= -15:
        level, tone = "긴축", "risk-off"
    else:
        level, tone = "중립", "neutral"

    strongest = sorted(components, key=lambda c: abs(c["score"]), reverse=True)[:3]
    return {
        "level": level, "tone": tone, "score": score,
        "components": components,
        "drivers": strongest,
        "summary": ("0 기준 ±15점 구간을 중립으로 보고, +15 이상 완화 / -15 이하 긴축으로 표시합니다."),
    }


def _supply_row(deal: Optional[Dict[str, Any]], unit: str) -> Optional[Dict[str, Any]]:
    if not deal:
        return None
    return {
        "personal": rnd(num(deal.get("personalValue")), 1),
        "foreign": rnd(num(deal.get("foreignValue")), 1),
        "institution": rnd(num(deal.get("institutionalValue")), 1),
        "unit": unit,
        "bizdate": deal.get("bizdate"),
    }


# --------------------------------------------------------------------------------------
# NAVER 증권 업종·테마 랭킹 — 지수·시황 탭의 "업종별·테마별 등락 히트맵(트리맵)" 데이터
#   타일 넓이 = 시가총액 비중, 타일 색 = 전일 대비 등락률. 값은 공개 랭킹 API 응답 그대로 쓴다.
# --------------------------------------------------------------------------------------

KR_SECTOR_SIZE = 100         # 한 페이지 요청 건수(API 최대)
KR_SECTOR_MAX_PAGES = 6      # 테마는 300개가 넘어 커서로 여러 장 받는다
KR_THEMES_SHOWN = 60         # 화면(트리맵)에 싣는 테마 수 — 시가총액 상위


def _kr_sector_rankings(kind: str, size: int = KR_SECTOR_SIZE,
                        max_pages: int = KR_SECTOR_MAX_PAGES) -> List[Dict[str, Any]]:
    """업종(industries)·테마(themes) 등락률 랭킹 전체. 커서 페이지네이션을 끝까지 따라간다."""
    rows: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    for _page in range(max_pages):
        path = (f"/api/stockSecurity/rankings/v2/domestic/{kind}"
                f"?sortType=changeRate&size={size}&period=daily")
        if cursor:
            path += "&cursor=" + urllib.parse.quote(cursor, safe="")
        d = naver_web_json(path)
        if not d:
            break
        rows.extend(d.get("items") or [])
        cursor = d.get("cursor")
        if not d.get("hasNext") or not cursor:
            break
    return rows


def _kr_sector_item(it: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """랭킹 한 행 → 화면용 레코드. 이름·등락률이 없으면 버린다(값을 만들어내지 않는다)."""
    name = (it.get("name") or "").strip()
    chg = num(it.get("changeRate"))
    if not name or chg is None:
        return None
    cap = num(it.get("totalMarketCap"))
    tops = it.get("topByMarketCap") or []
    hot = it.get("topByChangeRate") or []
    leader = tops[0] if tops else {}
    lead_cap = num(leader.get("value")) if leader else None
    row: Dict[str, Any] = {
        "name": name,
        "code": str(it.get("code") or ""),
        "change_pct": rnd(chg, 2),
        "rising": int(num(it.get("risingCount")) or 0),
        "flat": int(num(it.get("unchangedCount")) or 0),
        "falling": int(num(it.get("fallingCount")) or 0),
        "market_cap": cap,
        "trading_value": num(it.get("totalTradingValue")),
        "leader": (leader.get("name") or None) if leader else None,
        "leader_change_pct": num(leader.get("value")) if leader else None,
        "leader_share_pct": (rnd(lead_cap / cap * 100, 1)
                             if (lead_cap and cap and cap > 0) else None),
        "hot": (hot[0].get("name") if hot else None),
        "hot_change_pct": num(hot[0].get("value")) if hot else None,
    }
    return row


def _kr_sector_block(kind: str, label: str, shown: int,
                     note: str) -> Dict[str, Any]:
    raw = _kr_sector_rankings(kind)
    rows = [r for r in (_kr_sector_item(it) for it in raw) if r]
    if not rows:
        return {}
    total_cap = sum(r["market_cap"] for r in rows if r.get("market_cap"))
    for r in rows:                       # 타일 넓이 = 같은 목록 안에서의 시가총액 비중(%)
        cap = r.get("market_cap")
        r["weight_pct"] = rnd(cap / total_cap * 100, 2) if (cap and total_cap) else None
    rows.sort(key=lambda r: (-(r.get("market_cap") or 0), -abs(r.get("change_pct") or 0)))
    keep = rows[:shown]
    return {
        "label": label,
        "count": len(rows),
        "shown": len(keep),
        "total_market_cap": total_cap,
        "shown_market_cap_pct": rnd(sum(r["market_cap"] or 0 for r in keep) / total_cap * 100, 1)
        if total_cap else None,
        "up": sum(1 for r in rows if (r.get("change_pct") or 0) > 0),
        "down": sum(1 for r in rows if (r.get("change_pct") or 0) < 0),
        "flat": sum(1 for r in rows if (r.get("change_pct") or 0) == 0),
        "note": note,
        "items": keep,
    }


# --------------------------------------------------------------------------------------
# NAVER 증권 업종·테마 소속 종목 — 히트맵 큐브를 눌렀을 때 보여 주는 기업 리스트
#   m.stock.naver.com/api/stocks/{industry|theme}/{no}  (시가총액순, pageSize 최대 100)
#   업종 79개 + 테마 60개(6,700행)를 각 항목의 stocks 에 그대로 담는다.
#   시장 데이터 자동 갱신 워크플로가 market_data.json 만 커밋하므로, 화면이 따로 받는
#   파일을 두면 갱신이 끊긴다 — 그래서 본문(item.stocks)에 함께 싣는다.
# --------------------------------------------------------------------------------------

KR_STOCK_PAGE_SIZE = 100     # 소속 종목 API 한 장 최대 건수
KR_STOCK_MAX_PAGES = 30      # 한 업종·테마에서 따라갈 최대 장수(안전장치, 최대 3,000종목)
KR_STOCK_WORKERS = 6         # 동시 요청 수(업종·테마 139개를 20초 안팎에 받는다)
KR_STOCK_GROUP_KIND = {"i": "industry", "t": "theme"}


def _kr_group_stock_row(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """소속 종목 한 행 → 화면용 레코드. 코드·이름이 없으면 버린다(값을 만들어내지 않는다)."""
    code = str(s.get("itemCode") or "").strip()
    name = str(s.get("stockName") or "").strip()
    if not code or not name:
        return None
    cap = num(s.get("marketValueRaw"))          # 원 단위 → 억원으로 줄여 싣는다
    if cap is None:
        cap_eok = num(s.get("marketValue"))      # 없으면 이미 억원 단위인 값
    else:
        cap_eok = cap / 1e8
    val = num(s.get("accumulatedTradingValueRaw"))
    price = num(s.get("closePriceRaw"))
    if price is None:
        price = num(s.get("closePrice"))
    return {
        "code": code,
        "name": name,
        "price": rnd(price, 0),
        "chg": rnd(num(s.get("fluctuationsRatio")), 2),
        "cap": rnd(cap_eok, 0),
        "val": rnd(val / 1e8, 0) if val is not None else None,
        "mkt": ((s.get("stockExchangeType") or {}).get("name") or None),
    }


def _kr_group_stocks(kind: str, code: str) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """한 업종·테마의 소속 종목 전체(시가총액순)와 groupInfo. 실패한 장은 건너뛴다."""
    rows: List[Dict[str, Any]] = []
    info: Optional[Dict[str, Any]] = None
    for page in range(1, KR_STOCK_MAX_PAGES + 1):
        d = naver_json(f"/stocks/{kind}/{urllib.parse.quote(str(code), safe='')}"
                       f"?page={page}&pageSize={KR_STOCK_PAGE_SIZE}")
        if not d:
            break
        info = info or d.get("groupInfo")
        page_rows = d.get("stocks") or []
        rows.extend(r for r in (_kr_group_stock_row(x) for x in page_rows) if r)
        total = int(num(d.get("totalCount")) or 0)
        if not page_rows or (total and len(rows) >= total):
            break
    rows.sort(key=lambda r: (-(r.get("cap") or 0), -(r.get("chg") or 0)))
    return rows, info


def collect_kr_sector_stocks(sectors: Dict[str, Any], themes: Dict[str, Any],
                             prev: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """히트맵에 그리는 업종 79개·테마 60개의 소속 종목 목록(현재가·등락률·시가총액).

    키는 화면 타일과 같은 'i:<업종코드>' / 't:<테마코드>'.
    한 묶음이라도 받지 못하면 직전 파일의 같은 묶음을 그대로 남겨 화면이 비지 않게 한다.
    """
    asof = dt.datetime.now(KST).isoformat(timespec="seconds")
    targets: Dict[str, Tuple[str, str, str]] = {}
    for prefix, blk in (("i", sectors), ("t", themes)):
        for it in (blk or {}).get("items") or []:
            code = str(it.get("code") or "").strip()
            if code:
                targets[prefix + ":" + code] = (KR_STOCK_GROUP_KIND[prefix], code,
                                                 str(it.get("name") or ""))
    prev_groups = (prev or {}).get("groups") or {}
    groups: Dict[str, Any] = {}
    failed: List[str] = []

    def one(item: Tuple[str, Tuple[str, str, str]]) -> Tuple[str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        key, (kind, code, _name) = item
        rows, info = _kr_group_stocks(kind, code)
        return key, rows, info

    if targets:
        with concurrent.futures.ThreadPoolExecutor(max_workers=KR_STOCK_WORKERS) as ex:
            for key, rows, info in ex.map(one, targets.items()):
                name = targets[key][2]
                if not rows:
                    failed.append(name or key)
                    if prev_groups.get(key):           # 직전 수집분 유지(화면이 빈칸이 되지 않게)
                        groups[key] = dict(prev_groups[key])
                        groups[key]["stale"] = True
                    continue
                info = info or {}
                groups[key] = {
                    "name": name,
                    "total": int(num(info.get("totalCount")) or len(rows)),
                    "rise": int(num(info.get("riseCount")) or 0),
                    "fall": int(num(info.get("fallCount")) or 0),
                    "steady": int(num(info.get("steadyCount")) or 0),
                    "stocks": rows,
                }
    if failed:
        warn(f"업종·테마 소속 종목을 받지 못한 묶음 {len(failed)}개 :: " + ", ".join(failed[:6]) +
             (" 외" if len(failed) > 6 else ""))
    return {
        "asof": asof,
        "source": "NAVER 증권 업종·테마 소속 종목 API",
        "unit": {"price": "원", "chg": "%", "cap": "억원", "val": "억원"},
        "note": ("업종·테마에 속한 종목을 시가총액순으로 싣습니다. 값은 수집 시점의 시세이고, "
                 "한 종목이 여러 테마에 들어가면 각 테마에 모두 나옵니다."),
        "count": len(groups),
        "rows": sum(len(g.get("stocks") or []) for g in groups.values()),
        "failed": failed,
        "groups": groups,
    }


def attach_sector_stocks(sectors: Dict[str, Any], themes: Dict[str, Any],
                         groups: Dict[str, Any]) -> int:
    """업종·테마 항목(item)마다 소속 종목 목록을 붙인다. 붙인 묶음 수를 돌려준다."""
    attached = 0
    for prefix, blk in (("i", sectors), ("t", themes)):
        for it in (blk or {}).get("items") or []:
            g = groups.get(prefix + ":" + str(it.get("code") or ""))
            if not g:
                continue
            it["stocks"] = g.get("stocks") or []
            it["stock_total"] = g.get("total")
            attached += 1
        if blk:
            blk["stocks_unit"] = {"price": "원", "chg": "%", "cap": "억원", "val": "억원"}
            blk["stocks_note"] = ("큐브를 누르면 그 업종·테마의 소속 종목(시가총액순)과 현재가·등락률을 보여 줍니다. "
                                   "한 종목이 여러 테마에 들어가면 각 테마에 모두 나옵니다.")
    return attached


def collect_kr_sectors() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """국내 업종별·테마별 등락률 블록(업종 79개 전체 · 테마는 시총 상위 60개)."""
    asof = dt.datetime.now(KST).isoformat(timespec="seconds")
    sectors = _kr_sector_block(
        "industries", "업종", 999,
        "타일 넓이는 업종 시가총액 비중, 색은 전일 대비 등락률입니다(NAVER 증권 업종 분류 기준).")
    themes = _kr_sector_block(
        "themes", "테마", KR_THEMES_SHOWN,
        "타일 넓이는 테마 시가총액 비중입니다. 한 종목이 여러 테마에 속해 시가총액이 겹치므로 "
        "국내 전체 시총 대비 비중은 아닙니다. 등락률 상위 위주로 시총 상위 "
        f"{KR_THEMES_SHOWN}개만 싣습니다.")
    for blk in (sectors, themes):
        if blk:
            blk["asof"] = asof
            blk["source"] = "NAVER 증권 업종·테마 랭킹 API"
    if not sectors:
        warn("업종별 등락률을 받지 못했습니다(NAVER 증권 랭킹 API)")
    if not themes:
        warn("테마별 등락률을 받지 못했습니다(NAVER 증권 랭킹 API)")
    return sectors, themes


# --------------------------------------------------------------------------------------
# 코스피200 옵션(콜·풋) 투자자별 수급 — KB증권 공개 '투자자별 매매동향' 페이지
#   왜 NAVER가 아닌가: NAVER 금융 공개 API는 주식·코스피200 선물까지만 투자자별로 주고
#   옵션(콜/풋) 투자자별 자료는 없다. KRX 정보데이터시스템은 2026-02-27부터 비회원 조회를
#   막아 getJsonData 가 'LOGOUT' 만 돌려준다. KB증권 공개 페이지는 NAVER와 같은 집계
#   (코스피·코스닥 외국인/개인/기관 수치가 같은 값)를 쓰면서 코스피200 콜옵션·풋옵션
#   순매수를 (단위: 억원) 보여 준다. 장중에는 잠정치로 계속 바뀐다.
# --------------------------------------------------------------------------------------

KB_FLOW_URL = "https://m.kbsec.com/go.able?linkcd=m05040000"
KB_FLOW_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
    "Referer": "https://m.kbsec.com/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9",
}
OPTION_BAND_EOK = 5.0      # 억원 — 이 폭 미만이면 '거의 0'으로 읽는다(장중 잠정치는 몇 분 만에 부호가 바뀐다)
FUT_BAND_CC = 300          # 계약 — 선물 롱/숏 판정 폭


def _kb_investor_rows(raw: bytes) -> List[Dict[str, Any]]:
    """KB증권 모바일 '투자자별 매매동향' 표의 <tr>을 [시장, 외국인, 개인, 기관계]로 뽑는다."""
    txt = raw.decode("euc-kr", "replace")
    out: List[Dict[str, Any]] = []
    for m in re.finditer(r"<tr>(.*?)</tr>", txt, flags=re.S):
        cells = re.sub(r"<[^>]+>", " ", m.group(1))
        cells = re.sub(r"\s+", " ", cells).strip()
        mm = re.match(r"(.+?)\s+(-?[\d,]+)\s+(-?[\d,]+)\s+(-?[\d,]+)$", cells)
        if not mm:
            continue                      # 머리글 행(구분/외국인/개인/기관계)
        out.append({
            "label": mm.group(1).strip(),
            "foreign": num(mm.group(2)),
            "personal": num(mm.group(3)),
            "institution": num(mm.group(4)),
        })
    return out


def _option_read(call_eok: Optional[float], put_eok: Optional[float],
                 fut_cc: Optional[float]) -> Dict[str, Any]:
    """외국인 콜·풋 순매수(억원) + 선물 롱/숏을 한 줄 해석으로 묶는다."""
    def state(v: Optional[float]) -> Optional[str]:
        if not isinstance(v, (int, float)):
            return None
        if v > OPTION_BAND_EOK:
            return "buy"
        if v < -OPTION_BAND_EOK:
            return "sell"
        return "flat"

    def won(v: Optional[float]) -> str:
        return "—" if not isinstance(v, (int, float)) else f"{v:+,.0f}억"

    cs, ps = state(call_eok), state(put_eok)
    pair = f"콜옵션 {won(call_eok)} · 풋옵션 {won(put_eok)}"
    if cs is None or ps is None:
        return {"tag": "turn", "label": "확인 불가", "combo": "", "pair": pair,
                "headline": "옵션 수급을 확인하지 못했습니다.", "detail": "",
                "call_state": cs, "put_state": ps, "band": OPTION_BAND_EOK}

    table = {
        ("buy", "sell"): ("상승 베팅", "up", "콜 매수 + 풋 매도",
                           "콜을 사고 풋을 팔아 위쪽에 걸었습니다."),
        ("sell", "buy"): ("하락 베팅", "down", "콜 매도 + 풋 매수",
                           "콜을 팔고 풋을 사서 아래쪽에 걸었습니다."),
        ("buy", "buy"): ("변동성 확대", "vol", "콜·풋 동시 매수",
                          "방향보다 크게 흔들릴 것에 걸었습니다(이벤트·만기 대비)."),
        ("sell", "sell"): ("횡보·프리미엄", "quiet", "콜·풋 동시 매도",
                            "양쪽 프리미엄을 받아 가는 자리라 큰 방향은 보지 않습니다."),
        ("buy", "flat"): ("상방 우위", "up", "콜 매수", "콜만 사들여 위쪽에 무게를 뒀습니다."),
        ("sell", "flat"): ("상방 제한", "turn", "콜 매도",
                            "콜을 팔아 큰 상승에는 베팅하지 않았습니다."),
        ("flat", "buy"): ("하방 대비", "down", "풋 매수", "풋으로 하방 보험을 들었습니다."),
        ("flat", "sell"): ("하방 낙관", "turn", "풋 매도",
                            "풋을 팔아 큰 하락은 보지 않는다는 쪽입니다."),
        ("flat", "flat"): ("중립", "turn", "콜·풋 모두 중립", "옵션 포지션은 사실상 중립입니다."),
    }
    label, tag, combo, line = table[(cs, ps)]

    detail = ""
    if isinstance(fut_cc, (int, float)):
        fdir = "롱" if fut_cc > FUT_BAND_CC else ("숏" if fut_cc < -FUT_BAND_CC else "중립")
        fnum = f"{fut_cc:+,.0f}계약"
        if fdir == "롱" and cs == "buy":
            detail = f"선물 롱({fnum})과 같은 방향이라 상승 베팅이 한층 분명합니다."
        elif fdir == "롱" and ps == "buy":
            detail = f"선물 롱({fnum})에 풋 보험까지 든 모양 — 오르는 쪽을 보되 하방은 막아 둔 헤지 롱입니다."
        elif fdir == "롱" and cs == "sell":
            detail = f"선물 롱({fnum})인데 콜은 팔아, 큰 상승 폭까지는 보지 않는 롱입니다."
        elif fdir == "숏" and ps == "buy":
            detail = f"선물 숏({fnum})과 풋 매수가 같은 방향 — 하락 베팅이 겹쳤습니다."
        elif fdir == "숏" and cs == "buy":
            detail = f"선물 숏({fnum})인데 콜을 사 반등에 대비 — 숏 커버·반등 베팅으로 읽힙니다."
        elif fdir == "중립":
            detail = f"선물은 중립({fnum})이라 옵션 쪽 방향이 상대적으로 또렷합니다."
        else:
            detail = f"선물 {fdir}({fnum})과 옵션 방향이 엇갈려 확신은 약합니다."

    return {"tag": tag, "label": label, "combo": combo, "pair": pair,
            "headline": f"{combo} → {label}", "detail": (line + (" " + detail if detail else "")).strip(),
            "call_state": cs, "put_state": ps, "band": OPTION_BAND_EOK}


def collect_option_flow() -> Optional[Dict[str, Any]]:
    """코스피200 콜옵션·풋옵션 외국인 순매수(억원) — KB증권 공개 페이지.

    장전·휴장으로 표가 비면 None. 값은 반올림된 정수 억원이고 장중 잠정치다.
    """
    raw = http_get(KB_FLOW_URL, headers=KB_FLOW_HEADERS, retries=2, timeout=20)
    if not raw:
        return None
    rows = _kb_investor_rows(raw)
    pick = {r["label"]: r for r in rows}
    call = pick.get("코스피200 콜옵션") or pick.get("코스피200콜옵션")
    put = pick.get("코스피200 풋옵션") or pick.get("코스피200풋옵션")
    if not call or not put:
        log("KB증권 표에서 코스피200 콜·풋옵션 행을 찾지 못했습니다")
        return None
    if not isinstance(call.get("foreign"), (int, float)) or not isinstance(put.get("foreign"), (int, float)):
        return None
    return {
        "market": "코스피200 옵션",
        "unit": "억원",
        "source": "KB증권 공개 투자자별 매매동향(모바일 웹)",
        "source_url": KB_FLOW_URL,
        "foreign_call_eok": call["foreign"],
        "foreign_put_eok": put["foreign"],
        "call_flow": {"foreign": call["foreign"], "personal": call["personal"],
                      "institution": call["institution"], "unit": "억원"},
        "put_flow": {"foreign": put["foreign"], "personal": put["personal"],
                     "institution": put["institution"], "unit": "억원"},
        "note": "장중 잠정치(프리미엄 금액 기준). 마감 뒤 확정치로 바뀌며, 몇 분 단위로도 흔들립니다.",
    }


FOREIGN_TREND_DAYS = 200          # 외국인 누적 순매수 추이에 쓰는 거래일 수(최대 관찰 기간)
DAUM_INDEX_DAYS_URL = ("https://finance.daum.net/api/market_index/days"
                       "?market={market}&page={page}&perPage={per_page}")
DAUM_INVESTOR_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://finance.daum.net/domestic/investors",
}


def _daum_market_days(market: str, need: int = FOREIGN_TREND_DAYS) -> List[Dict[str, Any]]:
    """다음 금융 증시자금동향의 일별 지수 종가 + 외국인 순매수 거래대금.

    지수 종가와 외국인 순매수가 같은 응답에 들어 있어 200거래일을 한 번에 맞출 수 있다.
    실패하면 빈 목록(값을 만들어 내지 않는다).
    """
    per_page = 100
    raw: List[Dict[str, Any]] = []
    for page in range(1, (need // per_page) + 3):
        url = DAUM_INDEX_DAYS_URL.format(market=market, page=page, per_page=per_page)
        data = get_json(url, headers=DAUM_INVESTOR_HEADERS, timeout=20)
        rows = (data or {}).get("data") or []
        if not rows:
            break
        raw.extend(rows)
        if len(raw) >= need + 20:
            break

    by_date: Dict[str, Dict[str, Any]] = {}
    for r in raw:
        if not isinstance(r, dict):
            continue
        d = str(r.get("date") or "")[:10]
        if len(d) != 10:
            continue
        close = num(r.get("tradePrice"))
        vol = num(r.get("accTradeVolume"))
        # 장 개시 전(거래량 0)의 당일 행은 종가가 전일 값이라 시계열에 넣지 않는다.
        if not close or not vol:
            continue
        fbuy = num(r.get("foreignStraightPurchasePrice"))
        by_date[d] = {
            "date": d,
            "close": round(close, 2),
            "foreign": None if fbuy is None else round(fbuy / 100000000.0, 1),   # 원 → 억원
        }
    return [by_date[k] for k in sorted(by_date)][-need:]


def collect_foreign_trend(spot: Optional[Dict[str, Any]] = None,
                          indices: Optional[List[Dict[str, Any]]] = None,
                          prev_rows: Optional[List[Dict[str, Any]]] = None,
                          prev_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """코스피·코스닥 200거래일 외국인 순매수와 지수 종가 시계열(과거→현재).

    수집에 실패하면 직전 수집분을 그대로 이어 써서 화면에서 차트가 사라지지 않게 한다.
    """
    try:
        kospi = {r["date"]: r for r in _daum_market_days("KOSPI")}
        kosdaq = {r["date"]: r for r in _daum_market_days("KOSDAQ")}
    except Exception as _e:                    # noqa: BLE001 — 추이 차트가 없어도 전체 수집은 계속한다
        kospi, kosdaq = {}, {}
        warn(f"외국인 누적 순매수 추이(다음 금융) 수집 실패 — {_e}")

    dates = sorted(set(kospi) | set(kosdaq))[-FOREIGN_TREND_DAYS:]
    rows: List[Dict[str, Any]] = []
    for d in dates:
        a, b = kospi.get(d) or {}, kosdaq.get(d) or {}
        rows.append({
            "date": d,
            "kospi_close": a.get("close"),
            "kospi_foreign": a.get("foreign"),
            "kosdaq_close": b.get("close"),
            "kosdaq_foreign": b.get("foreign"),
        })

    # 다음 금융이 막혀 새 시계열을 못 받으면, 직전 수집분을 그대로 깔고 당일 값만 얹는다.
    stale = False
    if len(rows) < 2 and len(prev_rows or []) >= 2:
        rows = [dict(r) for r in prev_rows if isinstance(r, dict)]
        stale = True
        warn("외국인 누적 순매수 추이를 새로 받지 못해 직전 수집분에 당일 값만 이어 붙입니다.")

    spot = spot or {}
    def _iso(bizdate: Any) -> str:
        s = str(bizdate or "")
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else ""

    sp_bd = _iso((spot.get("KOSPI") or {}).get("bizdate")) or \
            _iso((spot.get("KOSDAQ") or {}).get("bizdate"))
    sp_vals = [num((spot.get(m) or {}).get("foreign")) for m in ("KOSPI", "KOSDAQ")]
    # 장 개시 전에는 NAVER가 당일 날짜에 0을 주므로, 0뿐이면 아직 거래가 없는 것으로 보고 얹지 않는다.
    if sp_bd and all((v is None or v == 0) for v in sp_vals):
        sp_bd = ""
    merged_today = False
    if sp_bd and (not rows or sp_bd >= rows[-1]["date"]):
        # 당일 장중 값(NAVER 투자자별 수급)이 가장 최신 날짜면 그 날 행에 자연스럽게 얹는다.
        # 같은 기준일의 다른 화면(수급 총괄 카드·일별 이력)과 숫자가 어긋나지 않게 하기 위함이다.
        target = rows[-1] if rows and sp_bd == rows[-1]["date"] else None
        if target is None:
            target = {"date": sp_bd, "kospi_close": None, "kospi_foreign": None,
                      "kosdaq_close": None, "kosdaq_foreign": None}
            rows.append(target)
        for mk, src in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
            v = num(((spot.get(src) or {}).get("foreign")))
            if v is not None:
                target[f"{mk}_foreign"] = round(v, 1)
                merged_today = True

    # 지수 종가는 다음 금융 값을 그대로 쓰고, 비어 있는 최신 행만 지수 수집값으로 채운다(덮어쓰지 않음).
    if indices and rows:
        last = rows[-1]
        for mk, key in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
            if last.get(f"{mk}_close") is not None:
                continue
            for it in indices:
                if (it or {}).get("key") != key:
                    continue
                close = num(it.get("close"))
                if close and str(it.get("asof") or "")[:10] == last["date"]:
                    last[f"{mk}_close"] = round(close, 2)
                break

    for r in rows:
        f = [r.get("kospi_foreign"), r.get("kosdaq_foreign")]
        f = [v for v in f if isinstance(v, (int, float))]
        r["total_foreign"] = round(sum(f), 1) if f else None

    rows = [r for r in rows if r.get("kospi_foreign") is not None or r.get("kosdaq_foreign") is not None
            or r.get("kospi_close") is not None or r.get("kosdaq_close") is not None]

    if len(rows) < 2:
        keep = [r for r in (prev_rows or []) if isinstance(r, dict)]
        out = dict(prev_meta or {})
        out["unit"] = out.get("unit") or {"flow": "억원", "index": "pt"}
        out["days"] = len(keep)
        out["from"] = keep[0].get("date") if keep else None
        out["to"] = keep[-1].get("date") if keep else None
        out["stale"] = True
        out["rows"] = keep
        return out

    meta = {
        "days": len(rows),
        "from": rows[0]["date"] if rows else None,
        "to": rows[-1]["date"] if rows else None,
        "unit": {"flow": "억원", "index": "pt"},
        "today_merged": merged_today,
        "stale": stale,
        "source": ("다음 금융 증시자금동향 일별(지수 종가·외국인 순매수 거래대금) "
                   "— 당일 값은 NAVER 금융 투자자별 수급으로 맞춤"),
        "note": ("외국인 순매수는 거래대금(억원) 기준입니다. 선물·옵션은 넣지 않은 현물 숫자이고, "
                 "누적은 기간 첫날부터 그날까지의 합이라 기간을 바꾸면 시작점이 달라집니다."),
        "rows": rows,
    }
    return meta


def _intraday_flow_slot(now_kst: dt.datetime) -> Optional[str]:
    """KST 시각 → 30분 슬롯 라벨(HH:MM).
    · 09:00~15:29 는 30분 내림(09:00, 09:30, ... 15:00), 15:30~16:59 는 마감 슬롯 '15:30'.
    · 그 밖(장 시작 전·마감 뒤)은 None — 기록하지 않는다."""
    m = now_kst.hour * 60 + now_kst.minute
    if m < 9 * 60 or m >= 17 * 60:
        return None
    if m >= 15 * 60 + 30:
        return "15:30"
    sm = (m // 30) * 30
    return "%02d:%02d" % (sm // 60, sm % 60)


def _sum_num(*vals: Any) -> Optional[float]:
    ok = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return round(sum(ok), 1) if ok else None


def update_intraday_flow(prev_flow: Optional[Dict[str, Any]],
                         spot: Dict[str, Any], fut_row: Optional[Dict[str, Any]],
                         program: Dict[str, Any], bizdate: Optional[str],
                         stale_note: Optional[str],
                         indices: Optional[List[Dict[str, Any]]] = None,
                         now_kst: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """장중 투자자별 수급 스냅샷 누적(intraday_flow).
    평일 09:00~15:30 KST 에 수집기가 돌 때마다 30분 슬롯별로 1개씩 기록한다.
    · 당일 KST 시각별 외국인·기관·개인 코스피/코스닥 현물 + 외국인 선물 + 비차익 순매수
    · 새 거래일이 시작되면 그날 기록만 남기고 초기화, 같은 슬롯은 최신 값으로 덮어쓴다(중복 방지).
    · 휴장일·장 시작 전·마감 후에는 직전 거래일 기록을 그대로 둔다(값을 만들지 않는다)."""
    now = now_kst or dt.datetime.now(KST)
    today = now.date().isoformat()
    today_compact = now.strftime("%Y%m%d")
    base = prev_flow if isinstance(prev_flow, dict) else {}
    points = [p for p in (base.get("points") or []) if isinstance(p, dict) and p.get("slot")]
    out: Dict[str, Any] = {
        "date": base.get("date") or today,
        "updated_at": now.isoformat(timespec="seconds"),
        "slot_minutes": 30,
        "unit": {"spot": "억원", "futures": "계약", "program": "억원"},
        "points": points,
        "note": ("평일 09:00~15:30 KST 30분 간격 수집 때마다 당일 투자자별 순매수(코스피·코스닥 현물), "
                 "외국인 선물, 프로그램 비차익 순매수 스냅샷을 시각 슬롯별 1개씩 기록합니다. "
                 "새 거래일이 시작되면 초기화하고 같은 시각 슬롯은 최신 값으로 덮어씁니다. "
                 "휴장일·장 시작 전·마감 후에는 직전 거래일 기록을 그대로 둡니다."),
    }
    slot = _intraday_flow_slot(now)
    valid = (now.weekday() < 5 and slot is not None and not stale_note
             and bool(bizdate) and str(bizdate) == today_compact)
    if not valid:
        return out
    if out["date"] != today:                 # 새 거래일 → 초기화
        out["date"] = today
        out["points"] = []
    k = spot.get("KOSPI") or {}
    q = spot.get("KOSDAQ") or {}
    f = fut_row or {}
    pk = program.get("KOSPI") or {}
    pq = program.get("KOSDAQ") or {}
    idx_map: Dict[str, Any] = {}
    for it in (indices or []):
        if isinstance(it, dict) and it.get("key") in ("KOSPI", "KOSDAQ"):
            idx_map[it["key"]] = {"close": it.get("close"), "change_pct": it.get("change_pct")}
    point = {
        "slot": slot,
        "time": now.strftime("%H:%M"),
        "kospi": {"foreign": num(k.get("foreign")), "institution": num(k.get("institution")),
                  "personal": num(k.get("personal"))},
        "kosdaq": {"foreign": num(q.get("foreign")), "institution": num(q.get("institution")),
                   "personal": num(q.get("personal"))},
        "futures": {"foreign": num(f.get("foreign")), "institution": num(f.get("institution")),
                    "personal": num(f.get("personal"))},
        "program": {"non_arb": _sum_num(pk.get("non_arbitrage"), pq.get("non_arbitrage")),
                    "arb": _sum_num(pk.get("arbitrage"), pq.get("arbitrage")),
                    "total": _sum_num(pk.get("total"), pq.get("total"))},
        "index": idx_map,
        "collected_at": now.isoformat(timespec="seconds"),
    }
    out["points"] = [p for p in out["points"] if p.get("slot") != slot] + [point]
    out["points"].sort(key=lambda p: str(p.get("slot") or ""))
    out["date"] = today
    return out


def collect_supply(prev_history: List[Dict[str, Any]],
                   prev_supply: Optional[Dict[str, Any]] = None,
                   indices: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """국내 현물·선물 수급 + 프로그램 매매 + 코스피200 콜·풋옵션. NAVER 공개 API·KB증권 기준."""
    kospi = naver_index_integration("KOSPI")
    kosdaq = naver_index_integration("KOSDAQ")
    kpi200 = naver_index_integration("KPI200")
    fut = naver_index_integration("FUT")
    fut_basic = naver_index_basic("FUT")
    spot_basic = naver_index_basic("KPI200")

    spot = {
        "KOSPI": _supply_row((kospi or {}).get("deal"), "억원"),
        "KOSDAQ": _supply_row((kosdaq or {}).get("deal"), "억원"),
    }
    if spot["KOSPI"] is None:
        warn("코스피 투자자별 순매수 수집 실패")
    if spot["KOSDAQ"] is None:
        warn("코스닥 투자자별 순매수 수집 실패")

    fut_row = _supply_row((fut or {}).get("deal"), "계약")
    spot_fut_index = {
        "futures_close": (fut_basic or {}).get("close"),
        "futures_change_pct": (fut_basic or {}).get("change_pct"),
        "spot_close": (spot_basic or {}).get("close"),
        "spot_change_pct": (spot_basic or {}).get("change_pct"),
    }
    basis = None
    if spot_fut_index["futures_close"] is not None and spot_fut_index["spot_close"]:
        basis = round(spot_fut_index["futures_close"] - spot_fut_index["spot_close"], 2)

    program = {}
    for market, src in (("KOSPI", kospi), ("KOSDAQ", kosdaq)):
        p = (src or {}).get("program")
        if p:
            program[market] = {
                "arbitrage": rnd(num(p.get("indexDifferenceReal")), 1),
                "non_arbitrage": rnd(num(p.get("indexBiDifferenceReal")), 1),
                "total": rnd(num(p.get("indexTotalReal")), 1),
                "unit": "억원",
                "bizdate": p.get("bizdate"),
            }
    if not program:
        warn("프로그램 매매(차익/비차익) 수집 실패")

    bizdate = None
    for row in (spot.get("KOSPI"), spot.get("KOSDAQ"), fut_row):
        if row and row.get("bizdate"):
            bizdate = row["bizdate"]
            break

    def _all_zero(row: Optional[Dict[str, Any]]) -> bool:
        return (not row) or all((row.get(k) or 0) == 0 for k in ("personal", "foreign", "institution"))

    # 장 개시 전(오전)에는 NAVER가 당일 날짜에 0 값을 주므로, 직전 거래일 확정치로 대체한다.
    stale_note: Optional[str] = None
    if bizdate and _all_zero(spot.get("KOSPI")) and _all_zero(spot.get("KOSDAQ")):
        older = [h for h in prev_history if isinstance(h, dict) and (h.get("date") or "") < bizdate]
        if older:
            last = sorted(older, key=lambda h: h.get("date") or "")[-1]
            spot = {"KOSPI": last.get("kospi"), "KOSDAQ": last.get("kosdaq")}
            fut_row = last.get("futures") or fut_row
            restored = {k: v for k, v in (("KOSPI", last.get("program_kospi")),
                                          ("KOSDAQ", last.get("program_kosdaq"))) if v}
            if restored:
                program = restored
            stale_note = (f"당일 장이 아직 열리지 않아 직전 거래일({last.get('date')}) 확정 수급으로 "
                          f"표시합니다. 장 마감 후 갱신됩니다.")
            bizdate = last.get("date")

    # 코스피200 콜·풋옵션 외국인 순매수(억원) — 장전·수집 실패 때는 직전 거래일 값을 그대로 쓴다
    option_flow = collect_option_flow()
    opt_note: Optional[str] = None
    if option_flow is None:
        warn("코스피200 콜·풋옵션 투자자별 수급 수집 실패(KB증권 공개 페이지)")
        # 수집 실패로 화면에서 사라지지 않게 직전 수집분을 그대로 이어 쓴다(값을 만들어 내지 않음).
        prev_opt = (prev_supply or {}).get("options") or {}
        if isinstance(prev_opt.get("foreign_call_eok"), (int, float)):
            option_flow = dict(prev_opt)
            opt_note = "오늘 옵션 수급을 새로 받지 못해 직전 수집분을 그대로 표시합니다."
    elif all((option_flow.get(k) or 0) == 0 for k in ("foreign_call_eok", "foreign_put_eok")):
        older_opt = [h for h in prev_history
                     if isinstance(h, dict) and isinstance((h.get("options") or {}).get("call_eok"), (int, float))]
        if older_opt:
            last_opt = sorted(older_opt, key=lambda h: h.get("date") or "")[-1]
            o = last_opt.get("options") or {}
            option_flow["foreign_call_eok"] = o.get("call_eok")
            option_flow["foreign_put_eok"] = o.get("put_eok")
            opt_note = f"옵션 값이 비어 있어 직전 거래일({last_opt.get('date')}) 값으로 표시합니다."
    if option_flow is not None:
        option_flow["bizdate"] = bizdate
        option_flow["read"] = _option_read(option_flow.get("foreign_call_eok"),
                                           option_flow.get("foreign_put_eok"),
                                           (fut_row or {}).get("foreign"))
        if opt_note:
            option_flow["note"] = (option_flow.get("note") or "") + " " + opt_note

    # 일별 이력 누적(매 실행 시 하루씩 쌓임) — 기존 파일 내용에 오늘 관측치를 upsert
    # (장 개시 전 0값으로 기록된 과거 항목은 이력에서 걸러낸다.)
    history = [h for h in prev_history
               if isinstance(h, dict) and not (_all_zero(h.get("kospi")) and _all_zero(h.get("kosdaq")))]
    if bizdate and not stale_note and (spot.get("KOSPI") or spot.get("KOSDAQ") or fut_row):
        entry = {
            "date": bizdate,
            "kospi": spot.get("KOSPI"),
            "kosdaq": spot.get("KOSDAQ"),
            "futures": fut_row,
            "program_kospi": program.get("KOSPI"),
            "program_kosdaq": program.get("KOSDAQ"),
        }
        if option_flow is not None and not opt_note:
            entry["options"] = {"call_eok": option_flow.get("foreign_call_eok"),
                                "put_eok": option_flow.get("foreign_put_eok")}

        history = [h for h in history if h.get("date") != bizdate]
        history.append(entry)
        history.sort(key=lambda h: h.get("date") or "")
        history = history[-HISTORY_KEEP:]

    # 누적 추이 그래프용 일별 시계열 — history 에서 최근 FLOW_SERIES_DAYS 거래일을 떼어
    #   당일값과 누적값을 함께 만든다. 값이 없는 날은 누적을 이어 가고(당일값은 null),
    #   그 항목 첫 관측일부터 누적선이 시작된다(없는 과거를 0으로 채우지 않는다).
    series_rows: List[Dict[str, Any]] = []
    running = {"spot": None, "futures": None, "call": None, "put": None}
    for h in history[-FLOW_SERIES_DAYS:]:
        if not isinstance(h, dict):
            continue
        vals = {"spot": (h.get("kospi") or {}).get("foreign"),
                "futures": (h.get("futures") or {}).get("foreign"),
                "call": (h.get("options") or {}).get("call_eok"),
                "put": (h.get("options") or {}).get("put_eok")}
        row: Dict[str, Any] = {"date": h.get("date")}
        for k, v in vals.items():
            row[k] = v if isinstance(v, (int, float)) else None
            if isinstance(v, (int, float)):
                running[k] = round((running[k] or 0.0) + float(v), 1)
            row["cum_" + k] = running[k]
        series_rows.append(row)
    first_opt = next((r["date"] for r in series_rows
                      if isinstance(r.get("call"), (int, float)) or isinstance(r.get("put"), (int, float))), None)
    flow_series = {
        "unit": {"spot": "억원", "futures": "계약", "call": "억원", "put": "억원"},
        "days": len(series_rows),
        "rows": series_rows,
        "option_start": first_opt,
        "source": ("현물·선물 = NAVER 금융 투자자별 순매수 일별 이력, "
                   "콜·풋옵션 = KB증권 공개 투자자별 매매동향(수집 시작일부터)"),
        "note": ("누적 = 기간 첫날부터 그날까지 순매수의 합입니다. 선물은 계약 수, 나머지는 억원이라 "
                 "단위가 다른 선물은 따로 보여 줍니다."),
    }

    # 외국인 누적 순매수 추이 — 코스피·코스닥 200거래일 외국인 순매수(억원)와 지수 종가
    f_trend = collect_foreign_trend(spot, indices,
                                    (prev_supply or {}).get("foreign_trend") or None,
                                    (prev_supply or {}).get("foreign_trend_meta") or None)
    f_trend_meta = {k: v for k, v in f_trend.items() if k != "rows"}

    # 장중 수급 궤적 — 평일 09:00~15:30 KST 30분 슬롯별 스냅샷 누적(새 날짜 초기화·같은 슬롯 덮어쓰기)
    intraday_flow = update_intraday_flow((prev_supply or {}).get("intraday_flow"),
                                         spot, fut_row, program, bizdate, stale_note, indices)

    return {
        "bizdate": bizdate,
        "note": stale_note,
        "spot": spot,
        "futures": {
            "market": "코스피200 선물",
            "flow": fut_row,
            "close": spot_fut_index["futures_close"],
            "change_pct": spot_fut_index["futures_change_pct"],
            "spot_index": spot_fut_index["spot_close"],
            "basis": basis,
            "basis_pct": rnd(basis / spot_fut_index["spot_close"] * 100, 3)
            if (basis is not None and spot_fut_index["spot_close"]) else None,
            "spot_supply": _supply_row((kpi200 or {}).get("deal"), "억원"),
            "contract_month": (fut or {}).get("month"),
            "spot_index_asof": (fut or {}).get("traded_at"),
        },
        "program": program,
        "options": option_flow,
        "series": flow_series,
        "history": history,
        # 장중 수급 궤적(1단계 현미경) — 당일 KST 시각 슬롯별 투자자별 스냅샷
        "intraday_flow": intraday_flow,
        # 외국인 누적 순매수 추이 — 과거→현재(오래된 순) 정렬 리스트 + 메타
        "foreign_trend": f_trend.get("rows") or [],
        "foreign_trend_meta": f_trend_meta,
        "limits": [
            "현물 수급(개인/외국인/기관 순매수)은 NAVER 금융 공개 API가 제공하는 최신 확정 거래일 값입니다(단위: 억원).",
            "선물 수급은 코스피200 선물 투자자별 순매수 계약수이며, 코스피200 현물지수 수급은 별도 항목(spot_supply)으로 표시합니다.",
            "옵션 수급(콜·풋옵션 외국인 순매수)은 KB증권 공개 '투자자별 매매동향' 페이지의 프리미엄 금액(억원, 정수 반올림)입니다. "
            "NAVER 금융은 옵션 투자자별 자료를 주지 않고, KRX 정보데이터시스템은 2026-02-27부터 로그인 없이 조회할 수 없어 "
            "같은 집계를 쓰는 KB증권 공개 페이지를 씁니다. 장중에는 잠정치로 계속 바뀝니다.",
            "선물은 계약 수, 옵션은 프리미엄 금액(억원)이라 두 값을 크기로 직접 비교하지 말고 방향(롱/숏·콜/풋)만 대조하세요.",
            "베이시스는 '코스피200 선물 종가 − 코스피200 현물지수 종가'로 계산한 단순 차이입니다(이론가·조정 베이시스 아님).",
            "선물 미결제약정·투자자별 만기 구조·장중 수급은 공개 API로 제공되지 않아 수집하지 않습니다(추정치 생성 없음).",
            "일별 수급 이력은 이 스크립트가 실행될 때마다 하루씩 누적되므로, 최초 실행 시에는 1일치만 존재합니다.",
            "장중 수급 궤적(intraday_flow)은 평일 09:00~15:30 KST 30분 슬롯마다 그 시점의 누적 순매수 스냅샷을 "
            "1개씩 기록한 것입니다(같은 슬롯은 덮어쓰기, 새 거래일에 초기화). 휴장일·장 시작 전에는 기록하지 않습니다.",
        ],
    }


PREFETCH_WORKERS = 14       # 종목별 느린 요청(일봉·시세·재무·공시) 동시 수
CAL_WORKERS = 8             # 실적·배당 일정(Yahoo quoteSummary) 동시 수

PRE: Dict[str, Dict[str, Any]] = {"charts": {}, "chart_alt": {}, "naver": {}, "finance": {},
                                 "disclosure": {}, "dart": {},
                                 "etf": {},           # etf: 국내 ETF 목록(code→행)
                                 "news": {},          # news: 종목별 최근 뉴스 3건(code→목록)
                                 "calendar": {},      # calendar: 실적·배당 일정(code→일정)
                                 "daily": {},          # daily: 국내 종목 네이버 일봉(마지막 봉 보정용)
                                 "us_company": {}}    # us_company: 미국 종목 SEC 공시·재무·컨센서스


def prefetch_all() -> None:
    """종목별 느린 요청(일봉·시세·재무·공시·DART)을 병렬로 미리 받아 둔다.

    본 수집 루프는 이 캐시만 읽으므로 종목이 늘어나도 전체 실행 시간이 크게 늘지 않는다.
    """
    def chart_job(spec: Dict[str, str]):
        ch = yahoo_chart(spec["ticker"], "2y")
        alt = None
        if not ch and spec["market"] == "KR" and spec["ticker"].endswith(".KS"):
            alt_ticker = spec["ticker"][:-3] + ".KQ"
            alt_ch = yahoo_chart(alt_ticker, "2y")
            if alt_ch:
                alt, ch = alt_ticker, alt_ch
        return spec["code"], ch, alt

    def is_etf(spec: Dict[str, Any]) -> bool:
        return (spec.get("asset_type") or "STOCK") == "ETF"

    def naver_job(spec: Dict[str, Any]):
        # ETF 는 기업 실적·밸류에이션이 없으므로 종목 시세 API 를 부르지 않는다(ETF 목록의 현재가를 쓴다).
        return spec["code"], (naver_stock(spec["code"])
                              if spec["market"] == "KR" and not is_etf(spec) else None)

    def finance_job(spec: Dict[str, Any]):
        if spec["market"] != "KR" or is_etf(spec):
            return spec["code"], (None, None)
        return spec["code"], (naver_finance(spec["code"], "annual"),
                              naver_finance(spec["code"], "quarter"))

    def misc_job(spec: Dict[str, Any]):
        if spec["market"] != "KR" or is_etf(spec):
            return spec["code"], ([], {"biz_no": None, "corp_code": None})
        return spec["code"], (naver_disclosures(spec["code"], 5),
                              dart_biz_no(spec["name"] or "", spec["code"]))

    def daily_job(spec: Dict[str, Any]):
        # 마지막 봉이 퇴화(시·고·저=종가)일 때 보정에 쓰는 네이버 일봉 — 미리 병렬로 받아 둔다.
        if spec["market"] != "KR":
            return spec["code"], None
        return spec["code"], naver_daily(spec["code"])

    def news_job(spec: Dict[str, Any]):
        # 국내(주식·ETF)는 네이버 종목 뉴스, 미국(주식·ETF)은 Yahoo 검색 뉴스.
        if spec["market"] == "KR":
            return spec["code"], naver_stock_news(spec["code"])
        return spec["code"], yahoo_stock_news(spec["ticker"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=PREFETCH_WORKERS) as ex:
        for code, ch, alt in ex.map(chart_job, UNIVERSE):
            if ch:
                PRE["charts"][code] = ch
            if alt:
                PRE["chart_alt"][code] = alt
        for code, nv in ex.map(naver_job, UNIVERSE):
            if nv:
                PRE["naver"][code] = nv
        for code, pair in ex.map(finance_job, UNIVERSE):
            PRE["finance"][code] = pair
        for code, pair in ex.map(misc_job, UNIVERSE):
            PRE["disclosure"][code], PRE["dart"][code] = pair
        for code, items in ex.map(news_job, UNIVERSE):
            PRE["news"][code] = items or []
        for code, daily in ex.map(daily_job, UNIVERSE):
            if daily:
                PRE["daily"][code] = daily
    # 미국 기업분석은 Yahoo 호출 한도(429)를 피하려고 병렬 풀 밖에서 순차·간격을 두고 수집한다.
    for spec in (s for s in UNIVERSE if s["market"] == "US" and not is_etf(s)):
        try:
            uc = collect_us_company(spec["code"])
        except Exception as _e:              # noqa: BLE001 — 한 종목 실패로 시간별 수집 전체를 멈추지 않는다
            warn(f"미국 기업분석 수집 실패 {spec['code']} — {type(_e).__name__}: {_e}")
            uc = None
        if uc:
            PRE["us_company"][spec["code"]] = uc
            if uc.get("calendar"):
                PRE["calendar"][spec["code"]] = uc["calendar"]
        time.sleep(0.35)
    # 국내 주식과 ETF 도 실적 발표일·배당락일 일정을 Yahoo calendarEvents 로 확인한다.
    # (제공되는 종목만 싣고, 없으면 비워 두어 화면이 '일정 미제공'으로 표시한다)
    cal_specs = [sp for sp in UNIVERSE
                 if not (sp["market"] == "US" and not is_etf(sp))
                 and not (sp["market"] == "KR" and is_etf(sp))]   # 국내 ETF 는 기업 실적 일정이 없다

    def cal_job(sp: Dict[str, Any]):
        try:
            return sp["code"], calendar_events(yahoo_quote_summary(sp["ticker"], "calendarEvents"))
        except Exception as _e:              # noqa: BLE001 — 일정 수집 실패가 전체를 막지 않게
            log(f"일정 수집 실패 {sp.get('code')} — {type(_e).__name__}: {_e}")
            return sp["code"], None

    with concurrent.futures.ThreadPoolExecutor(max_workers=CAL_WORKERS) as ex:
        for code, cal in ex.map(cal_job, cal_specs):
            if cal:
                PRE["calendar"][code] = cal
    log(f"사전 병렬 수집 완료 — 일봉 {len(PRE['charts'])} · 국내시세 {len(PRE['naver'])} · "
        f"재무 {sum(1 for v in PRE['finance'].values() if v[0])} · DART {sum(1 for v in PRE['dart'].values() if v.get('corp_code'))} · "
        f"뉴스 {sum(1 for v in PRE['news'].values() if v)} · 일정 {len(PRE['calendar'])} · "
        f"미국 기업 {sum(1 for v in PRE['us_company'].values() if v.get('financials'))}개사")


def _apply_etf_quote(row: Dict[str, Any], spec: Dict[str, Any],
                     us_quotes: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """ETF 현재가를 일봉 기반 지표(마지막 봉·스파크·이동평균 괴리·52주 고점 대비)에 반영한다.

    국내 ETF 는 NAVER ETF 목록(현재가·등락률·NAV·설정액·거래대금), 미국 ETF 는 Yahoo quote 를 쓴다.
    """
    upd: Dict[str, Any] = {}
    if spec["market"] == "KR":
        etf = (PRE.get("etf") or {}).get(spec["code"]) or {}
        for k in ("nav", "aum_krw", "value_krw", "return_3m", "deviation_pct", "category"):
            upd[k] = etf.get(k)
        quote = {"close": etf.get("price"), "change": etf.get("change"),
                 "change_pct": etf.get("change_pct"), "volume": etf.get("volume")}
        source = "NAVER ETF"
    else:
        q = us_quotes.get(spec["ticker"]) or {}
        quote = {"close": rnd(q.get("regularMarketPrice")), "change": rnd(q.get("regularMarketChange")),
                 "change_pct": rnd(q.get("regularMarketChangePercent"), 2),
                 "volume": num(q.get("regularMarketVolume"))}
        source = "Yahoo"

    cur = quote.get("close")
    if not cur:
        return upd
    if row.get("close") and abs(cur / row["close"] - 1) > 0.001:
        row["close_source_note"] = (f"Yahoo 일봉 {row['close']:,.0f} / {source} 현재가 {cur:,.0f} — "
                                    "표시·지표는 수집 시점 현재가 기준, 일봉 차트 마지막 봉은 현재가로 보정")
    row["close"] = cur
    if quote.get("change") is not None:
        row["change"] = quote["change"]
        row["prev_close"] = rnd(cur - quote["change"], 2)
    if quote.get("change_pct") is not None:
        row["change_pct"] = quote["change_pct"]
    upd["quote_source"] = source

    candles = row.get("candles") or {}
    if candles.get("close"):
        candles["close"][-1] = cur
    if row.get("spark"):
        row["spark"][-1] = cur
    vol = quote.get("volume")
    if vol and candles.get("volume"):
        candles["volume"][-1] = round(vol)
        if row.get("volume_avg20"):
            row["volume_ratio"] = round(vol / row["volume_avg20"], 2)
    if row.get("high52"):
        row["from_high52_pct"] = pct(cur, row["high52"])
    ma_pos = row.get("ma_position_pct") or {}
    for k in ("ma5", "ma20", "ma60", "ma120"):
        if (row.get("ma") or {}).get(k):
            ma_pos[k] = pct(cur, row["ma"][k])
    return upd


def collect_stocks() -> List[Dict[str, Any]]:
    us_symbols = [s["ticker"] for s in UNIVERSE if s["market"] == "US"]
    us_quotes = yahoo_quotes(us_symbols)
    if not us_quotes:
        warn("미국 종목 밸류에이션(PER/PBR/배당) 일괄 조회 실패")

    out: List[Dict[str, Any]] = []
    for spec in UNIVERSE:
        try:
            asset_type = spec.get("asset_type") or "STOCK"
            row: Dict[str, Any] = {
                "code": spec["code"], "ticker": spec["ticker"], "name": spec["name"],
                "market": spec["market"], "krx": spec.get("krx"), "sector": spec.get("sector"),
                "asset_type": asset_type,
            }
            if spec.get("keywords"):
                row["keywords"] = list(spec["keywords"])
            # 미국 종목은 한글 별칭(엔비디아·알파벳A 등)도 검색 키워드에 넣는다(보유종목·기업분석 검색 공통).
            if spec["market"] == "US":
                kws = list(row.get("keywords") or [])
                for a in (US_ALIAS.get(spec["code"]) or []):
                    if a not in kws:
                        kws.append(a)
                if kws:
                    row["keywords"] = kws

            # 1) 가격·지표: Yahoo 일봉(사전 병렬 수집 결과)
            ch = PRE["charts"].get(spec["code"])
            if PRE["chart_alt"].get(spec["code"]):
                row["ticker"] = PRE["chart_alt"][spec["code"]]
            if not ch:
                warn(f"종목 {spec['name']}({spec['ticker']}) 시세 수집 실패 — 목록에서 제외")
                continue
            rows = ch["rows"]
            if spec["market"] == "KR" and rows and _flat_bar(rows[-1]):
                day = dt.datetime.fromtimestamp(rows[-1]["t"], dt.timezone.utc).date().isoformat()
                nb = (PRE["daily"].get(spec["code"]) or {}).get(day) or naver_daily(spec["code"]).get(day)
                if nb and nb["c"] > 0 and nb["h"] >= nb["l"]:
                    rows[-1] = {"t": rows[-1]["t"], "o": nb["o"],
                                "h": max(nb["h"], nb["c"], nb["o"]),
                                "l": min(nb["l"], nb["c"], nb["o"]), "c": nb["c"],
                                "v": nb["v"] if nb["v"] > 0 else rows[-1]["v"]}
            tech = technical_block(rows)
            ta = technique_analysis(rows)
            sig = technique_signal(ta)
            row.update({k: tech[k] for k in (
                "close", "prev_close", "change", "change_pct", "ma", "ma_position_pct",
                "ma_alignment", "ma20_slope_pct", "rsi14", "macd", "bollinger",
                "volume_ratio", "volume_avg20", "support", "resistance", "high52", "low52",
                "from_high52_pct", "trend", "spark",
            )})
            row["techniques"] = ta.get("techniques")
            row["ichimoku"] = ta.get("ichimoku")
            row["signal"] = {"label": sig["label"], "grade": sig["grade"], "score": sig["score"],
                             "tone": sig["tone"], "reasons": sig["reasons"]}
            row["advice"] = timing_advice(ch["rows"], ta, sig)
            row["candles"] = candles_for_chart(ch["rows"])
            row["asof"] = dt.datetime.fromtimestamp(
                ch["rows"][-1]["t"], dt.timezone.utc).astimezone().isoformat(timespec="seconds")

            # 2) 시세·밸류에이션
            if asset_type == "ETF":
                # ETF 는 기업 실적이 없다 → PER/PBR/배당/컨센서스를 비우고 ETF 고유 정보를 싣다.
                for k in ("per", "pbr", "div_yield", "eps", "bps", "dps", "foreign_ratio", "consensus"):
                    row[k] = None
                row.update(_apply_etf_quote(row, spec, us_quotes))
            elif spec["market"] == "KR":
                nv = PRE["naver"].get(spec["code"])
                if nv:
                    row["name"] = nv.get("name") or row["name"]
                    row["per"] = nv.get("per")
                    row["pbr"] = nv.get("pbr")
                    row["div_yield"] = nv.get("div_yield")
                    row["eps"] = nv.get("eps")
                    row["bps"] = nv.get("bps")
                    row["dps"] = nv.get("dps")
                    row["market_cap"] = nv.get("market_cap")
                    row["foreign_ratio"] = nv.get("foreign_ratio")
                    deal = nv.get("deal") or {}
                    row["supply"] = {
                        "foreign": rnd(num(deal.get("foreignerPureBuyQuant")), 0),
                        "institution": rnd(num(deal.get("organPureBuyQuant")), 0),
                        "personal": rnd(num(deal.get("individualPureBuyQuant")), 0),
                        "unit": "주",
                        "bizdate": deal.get("bizdate"),
                    } if deal else None
                    row["consensus"] = nv.get("consensus")
                    if nv.get("high52") and nv.get("low52"):
                        row["high52"], row["low52"] = nv["high52"], nv["low52"]
                    # 국내 종목은 NAVER(국내 원천)의 확정 종가를 대표값으로 쓴다.
                    nv_close = nv.get("close")
                    if nv_close:
                        if row.get("close") and abs(nv_close / row["close"] - 1) > 0.001:
                            row["close_source_note"] = (
                                f"Yahoo 일봉 {row['close']:,.0f} / NAVER 종가 {nv_close:,.0f} — "
                                "표시·지표는 NAVER 종가 기준, 일봉 차트 마지막 봉은 NAVER 종가로 보정"
                            )
                        row["close"] = nv_close
                        row["change"] = nv.get("change")
                        row["change_pct"] = nv.get("change_pct")
                        row["quote_source"] = "NAVER"
                        if row["candles"]["close"]:
                            row["candles"]["close"][-1] = nv_close
                        if row["spark"]:
                            row["spark"][-1] = nv_close
                        if nv.get("volume") and row["candles"]["volume"]:
                            vol_day = nv["volume"]
                            row["candles"]["volume"][-1] = round(vol_day)
                            if row.get("volume_avg20"):
                                row["volume_ratio"] = round(vol_day / row["volume_avg20"], 2)
                        if nv.get("high52"):
                            row["from_high52_pct"] = pct(nv_close, nv["high52"])
                        for k in ("ma5", "ma20", "ma60", "ma120"):
                            if row["ma"].get(k):
                                row["ma_position_pct"][k] = pct(nv_close, row["ma"][k])
                else:
                    warn(f"종목 {spec['name']} 국내 밸류에이션 수집 실패")
            else:
                q = us_quotes.get(spec["ticker"]) or {}
                row["per"] = rnd(q.get("trailingPE"), 2)
                row["pbr"] = rnd(q.get("priceToBook"), 2)
                row["div_yield"] = rnd(q.get("dividendYield"), 2)   # Yahoo 는 % 단위
                row["market_cap"] = q.get("marketCap")
                row["eps"] = rnd(q.get("epsTrailingTwelveMonths"), 2)
                row["quote_source"] = "Yahoo"
                if q.get("regularMarketPrice"):
                    row["close"] = rnd(q["regularMarketPrice"])
                    row["change_pct"] = rnd(q.get("regularMarketChangePercent"), 2)
                    row["change"] = rnd(q.get("regularMarketChange"), 2)
                if q.get("regularMarketPrice") and row.get("close"):
                    if abs(q["regularMarketPrice"] / row["close"] - 1) > 0.001:
                        row["close_source_note"] = (
                            f"Yahoo quote {q['regularMarketPrice']} / chart {row['close']} — 원천 간 차이"
                        )
                # 미국 종목 기업분석 기반 값: 월가 목표주가·투자의견·실적 요약을 종목 행에도 채운다.
                # (보유종목·실적 보드와 종목 발굴의 '목표가 여력' 필터가 같은 값을 쓰게 한다)
                uc = PRE["us_company"].get(spec["code"]) or {}
                cons = uc.get("consensus")
                if cons:
                    con = {k: cons.get(k) for k in ("target", "target_high", "target_low", "target_median",
                                                    "opinion", "opinion_mean_raw", "opinion_key",
                                                    "opinion_label", "analysts", "counts", "source")}
                    row["consensus"] = con
                    row["target_price"] = con.get("target")
                    row["opinion"] = con.get("opinion")
                    row["opinion_label"] = con.get("opinion_label")
                    row["analyst_count"] = con.get("analysts")
                    if con.get("target") and row.get("close"):
                        row["upside_pct"] = rnd((con["target"] / row["close"] - 1) * 100, 2)
                ear = earnings_summary(uc.get("financials"))
                if ear:
                    row["recent_revenue"] = ear.get("revenue")
                    row["recent_op_income"] = ear.get("op_income")
                    row["op_margin"] = ear.get("op_margin")
                    row["yoy_revenue"] = ear.get("revenue_yoy")
                    row["yoy_op_income"] = ear.get("op_income_yoy")
                    row["earnings_label"] = ear.get("label")
                    row["earnings_unit"] = ear.get("unit") or "USD"
                    row["financials_basis"] = "SEC XBRL"
                prof = uc.get("profile") or {}
                if prof:
                    row["roe"] = prof.get("roe")
                    row["revenue_growth"] = prof.get("revenue_growth")
                    row["profit_margin"] = prof.get("profit_margin")
                    row["debt_to_equity"] = prof.get("debt_to_equity")
                    row["beta"] = prof.get("beta")
                row["aliases"] = list(US_ALIAS.get(spec["code"]) or [])
                row["sec_cik"] = uc.get("cik")

            # 3) 최근 뉴스 · 실적/배당 일정
            row["news"] = list(PRE["news"].get(spec["code"]) or [])
            row["news_source"] = "NAVER 종목 뉴스" if spec["market"] == "KR" else "Yahoo Finance 검색"
            if not row["news"]:
                warn(f"종목 뉴스 미수집 {spec['name']}({spec['code']})")
            row["events"] = PRE["calendar"].get(spec["code"])

            # 4) 스크리너 태그
            row["precision"] = precision_block(ch["rows"], tech, sig, ta, row.get("supply"))
            row["tags"] = screen_tags(row)
            # 5) 10대 기법 가중치 점수 · 종합 우선순위 — 화면에 그리는 마지막 봉(종가·거래량 보정)과 같은 값으로 계산
            cd = row.get("candles") or {}
            if ch["rows"] and cd.get("close"):
                last = ch["rows"][-1]
                last["c"] = cd["close"][-1]
                if cd.get("open"):
                    last["o"] = cd["open"][-1]
                if cd.get("high"):
                    last["h"] = cd["high"][-1]
                if cd.get("low"):
                    last["l"] = cd["low"][-1]
                if cd.get("volume") and cd["volume"][-1]:
                    last["v"] = cd["volume"][-1]
            # 6) 매집 세력 포착 — 화면에 그리는 확정 일봉(NAVER 종가·거래량 보정 반영)으로 계산한다.
            row["volume_surge"] = volume_surge_block(row.get("candles"))
            row["chart10"] = chart10_block(ch["rows"])
            row["priority"] = priority_proxy(row, row["chart10"])
            out.append(row)
            log(f"종목 수집 {row['name']} {row['close']} ({row['change_pct']}%)")
        except Exception as e:               # 한 종목의 계산 오류가 전체 수집을 막지 않게 한다
            warn(f"종목 {spec.get('name')}({spec.get('code')}) 계산 오류 — 목록에서 제외 :: {e}")
            continue

    # 4대 전략(듀얼 모멘텀·가치+퀄리티·VCP·수급 정배열)은 전 종목이 모인 뒤 백분위로 계산한다.
    apply_strategy_scores(out)
    return out


def naver_finance(code: str, period: str) -> Optional[Dict[str, Any]]:
    """네이버 증권 기업실적(annual/quarter). 실적 항목과 기간을 정리해 돌려준다."""
    d = naver_json(f"/stock/{code}/finance/{period}")
    if not d:
        return None
    info = d.get("financeInfo") or {}
    titles = info.get("trTitleList") or []
    rows = info.get("rowList") or []
    if not titles or not rows:
        return None
    periods: List[Dict[str, Any]] = []
    for t in titles:
        periods.append({"key": t.get("key"), "label": (t.get("title") or "").rstrip("."),
                        "consensus": (t.get("isConsensus") == "Y")})
    want = {
        "매출액": "revenue", "영업이익": "op_income", "당기순이익": "net_income",
        "영업이익률": "op_margin", "순이익률": "net_margin", "ROE": "roe",
        "EPS": "eps", "BPS": "bps", "부채비율": "debt_ratio",
    }
    series: Dict[str, Dict[str, float]] = {}
    for r in rows:
        title = (r.get("title") or "").strip()
        key = want.get(title)
        if not key:
            continue
        vals: Dict[str, float] = {}
        for pk, col in (r.get("columns") or {}).items():
            v = num((col or {}).get("value"))
            if v is not None:
                vals[pk] = v
        if vals:
            series[key] = vals
    if not series:
        return None
    out_periods: List[Dict[str, Any]] = []
    for p in periods:
        row: Dict[str, Any] = {"label": p["label"], "key": p["key"], "consensus": p["consensus"]}
        for k, vals in series.items():
            row[k] = vals.get(p["key"])
        out_periods.append(row)
    return {"period_type": period, "periods": out_periods,
            "unit": "억원" if period in ("annual", "quarter") else None}


def naver_disclosures(code: str, limit: int = 5) -> List[Dict[str, Any]]:
    """네이버 증권 공시 목록(최근 limit 건)."""
    d = naver_json(f"/stock/{code}/disclosure")
    if not isinstance(d, list):
        return []
    out: List[Dict[str, Any]] = []
    for it in d[:limit]:
        out.append({"title": it.get("title"), "datetime": it.get("datetime"),
                    "author": it.get("author"), "id": it.get("disclosureId")})
    return out


DART_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"
# DART 공시검색이 인식하는 정식 상호 (약칭으로는 검색되지 않는 경우)
DART_NAME_ALIAS = {"현대차": "현대자동차"}

# DART 공개 페이지는 GitHub 러너에서 응답이 끊기거나 SSL 핸드셰이크·읽기가 타임아웃되는 일이 잦다.
# 사업자등록번호·공시는 보조 정보이므로, 연속 실패가 쌓이거나 총 대기 시간이 예산을 넘으면
# 이번 실행에서는 남은 DART 조회를 통째로 건너뛴다(워크플로 15분 제한 안에서 본 수집을 지키기 위함).
DART_TIMEOUT = 8                    # 요청당 대기(초)
DART_FAIL_LIMIT = 6                 # 연속 실패 허용 횟수
DART_BUDGET_SECONDS = 120           # DART 조회에 쓸 수 있는 총 시간(초)
_DART_STATE: Dict[str, Any] = {"fail_streak": 0, "disabled": False, "started": None}


def _dart_skip() -> bool:
    """DART 조회를 이번 실행에서 건너뛸지 판정한다(연속 실패 또는 시간 예산 초과)."""
    st = _DART_STATE
    if st["disabled"]:
        return True
    started = st["started"]
    if started is not None and time.time() - started > DART_BUDGET_SECONDS:
        st["disabled"] = True
        warn(f"DART 조회 {DART_BUDGET_SECONDS}초 예산 초과 — 이번 실행의 남은 DART 조회를 건너뜁니다.")
        return True
    return False


def _dart_get(url: str) -> Optional[str]:
    """DART 공개 페이지(HTML) 요청. 실패 시 None."""
    st = _DART_STATE
    if st["started"] is None:
        st["started"] = time.time()
    if _dart_skip():
        return None
    req = urllib.request.Request(url, headers={"User-Agent": DART_UA, "Referer": "https://dart.fss.or.kr/"})
    try:
        with urllib.request.urlopen(req, timeout=DART_TIMEOUT) as r:
            raw = r.read()
    except Exception as e:
        st["fail_streak"] += 1
        warn(f"DART 요청 실패 {url} :: {e}")
        if st["fail_streak"] >= DART_FAIL_LIMIT and not st["disabled"]:
            st["disabled"] = True
            warn(f"DART 연속 {st['fail_streak']}회 실패 — 이번 실행의 남은 DART 조회를 건너뜁니다.")
        return None
    st["fail_streak"] = 0
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _dart_text(html: str) -> str:
    t = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t).replace("&nbsp;", " ").replace("&amp;", "&")
    return re.sub(r"\s+", " ", t)


def dart_biz_no(name: str, code: str) -> Dict[str, Any]:
    """DART 공개 페이지로 사업자등록번호를 찾는다(API 키 불필요).

    ① 공시검색(detailSearch.ax)에서 corp_code 후보를 얻고
    ② 기업개황 팝업(selectPopup.ax)에서 사업자등록번호를 읽되,
    ③ 종목코드가 일치하는 기업만 채택한다(동명이인·유사상호 오검색 방지).
    """
    if not name or not code:
        return {"biz_no": None, "corp_code": None}
    queries = [name] + ([DART_NAME_ALIAS[name]] if name in DART_NAME_ALIAS else [])
    for q in queries:
        html = _dart_get("https://dart.fss.or.kr/dsab007/detailSearch.ax?textCrpNm="
                         + urllib.parse.quote(q) + "&currentPage=1")
        if not html:
            continue
        seen: List[str] = []
        for c in re.findall(r"openCorpInfoNew\('(\d{8})'", html):
            if c not in seen:
                seen.append(c)
        for corp in seen[:4]:
            pop = _dart_get(f"https://dart.fss.or.kr/dsae001/selectPopup.ax?selectKey={corp}")
            if not pop:
                continue
            t = _dart_text(pop)
            m_code = re.search(r"종목코드\s*([0-9A-Z]{6})", t)
            if not m_code or m_code.group(1) != code:
                continue
            m_biz = re.search(r"사업자\s*등록번호\s*([0-9]{3}-[0-9]{2}-[0-9]{5})", t)
            return {"biz_no": m_biz.group(1) if m_biz else None, "corp_code": corp}
    return {"biz_no": None, "corp_code": None}


# DART OpenAPI (선택 — 사용자 인증키가 있을 때만). 키는 저장소에 커밋되지 않고 이 실행에서만 사용된다.
DART_API_KEY: Optional[str] = None
DART_API = "https://opendart.fss.or.kr/api"


def _dart_api_json(path: str, key: str) -> Optional[Dict[str, Any]]:
    sep = "&" if "?" in path else "?"
    url = f"{DART_API}/{path}{sep}crtfc_key={urllib.parse.quote(key)}"
    raw = http_get(url, retries=2, timeout=25)
    if not raw:
        return None
    try:
        d = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        return None
    return d if isinstance(d, dict) else None


DART_PROFILE_FIELDS = {
    "corp_name": "기업명", "corp_name_eng": "영문명", "stock_name": "종목명", "ceo_nm": "대표자",
    "corp_cls": "법인구분", "bizr_no": "사업자등록번호", "jurir_no": "법인등록번호", "adres": "주소",
    "hm_url": "홈페이지", "phn_no": "대표전화", "induty_code": "업종코드", "est_dt": "설립일",
    "acc_mt": "결산월",
}


def dart_api_company(key: str, corp_code: str) -> Dict[str, Any]:
    """DART OpenAPI 기업개황(company.json). 인증키가 유효하지 않으면 status/message 를 싣는다."""
    d = _dart_api_json(f"company.json?corp_code={urllib.parse.quote(corp_code)}", key)
    if not d:
        return {"error": "응답 없음(네트워크 또는 DART 점검)"}
    if d.get("status") != "000":
        return {"error": d.get("message") or f"status {d.get('status')}", "status": d.get("status")}
    profile = {label: d.get(field) for field, label in DART_PROFILE_FIELDS.items() if d.get(field)}
    return {"profile": profile}


def dart_api_disclosures(key: str, corp_code: str, days: int = 120, limit: int = 8) -> List[Dict[str, Any]]:
    """DART OpenAPI 공시검색(list.json) — 최근 days 일, 최대 limit 건."""
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    d = _dart_api_json(
        "list.json?corp_code=" + urllib.parse.quote(corp_code)
        + f"&bgn_de={start:%Y%m%d}&end_de={end:%Y%m%d}&page_count={limit}&sort=date&sort_mth=desc", key)
    if not d or d.get("status") != "000":
        return []
    out: List[Dict[str, Any]] = []
    for it in (d.get("list") or [])[:limit]:
        out.append({
            "date": it.get("rcept_dt"), "title": it.get("report_nm"), "corp": it.get("corp_name"),
            "filer": it.get("flr_nm"), "url": ("https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
                                                 + str(it.get("rcept_no") or "")),
        })
    return out


# --------------------------------------------------------------------------------------
# A~L 자동 모의투자 리그 12팀 (원금 1억 원 · 2026.12.01 ~ 12.31)
#   · 상태는 market_data.json["paper_trading"] 에 남기고 다음 수집 때 이어받는다.
#   · 각 시장(한국·미국)의 새 종가가 들어오면 그 시장 종목만 익절·손절 판정 후 신규 매수.
#   · 같은 종가로 두 번 체결되지 않도록 시장별 마지막 체결 봉 날짜를 기록한다.
#   · 수집이 장중에도 돌기 때문에 **매도(익절·손절·트레일링)는 장중 실시간 현재가로 즉시** 체결하고,
#     **신규 매수(진입)는 그 시장의 장 마감 확정 봉이 나온 뒤에만** 한다(_bar_is_final).
#   · 팀마다 13대 차트 기법의 가중치를 다르게 주고, 그 가중치로 계산한 팀 점수로 종목을 고른다.
#     (각 팀 chart_weights 합계 100%. 표준 가중치는 A·B팀이 쓴다.)
# --------------------------------------------------------------------------------------

PAPER_START = "2026-12-01"
PAPER_END = "2026-12-31"
PAPER_INITIAL = 100_000_000.0
# 경고(추세전환 2단계 이상) 국면에서 신규 매수 시 지켜야 하는 최소 현금 비중(총 평가액 대비).
# 이미 보유한 종목은 강제 청산하지 않고, 이 하한을 깨는 신규 매수만 보류한다.
PAPER_ALERT_CASH_PCT = 0.40
# 대기자금 파킹 — 무이자 현금 대신 CD금리·머니마켓 ETF에 넣어 두고, 매수 자금이 필요하면 환매한다.
#   앞에서부터 시세가 수집되는 종목을 채택한다(둘 다 stocks 에 일봉이 있다).
PAPER_PARK_ETFS = ("459580",   # KODEX CD금리액티브(합성)
                   "488770")   # KODEX 머니마켓액티브(차선)
PAPER_PARK_BUFFER_KRW = 300_000.0   # 현금으로 남겨 두는 최소 금액(체결·반올림 여유)
PAPER_PARK_MIN_KRW = 1_000_000.0    # 이보다 적으면 파킹하지 않는다(소액 왕복 방지)
PAPER_PARK_TOL_PCT = 1.0            # 평가액 대비 1% 미만 조정은 건드리지 않는다(잦은 매매 방지)

# 표준 가중치 — A·B팀이 쓰는 13대 기법 배분 (CHART10 과 같은 값)
PAPER_STD_WEIGHTS = dict(CHART10_WEIGHT)

PAPER_TEAMS = {
    "A": {"name": "A팀", "emoji": "🅰️", "style": "표준 추세형 · 모멘텀",
          "desc": "표준 가중치 13대 차트 점수가 높고 거래량이 붙은 종목(레버리지 ETF 포함)을 공격적으로",
          "max_pos": 6, "day1": 5, "tp": 10.0, "sl": 5.0, "min_score": CHART10_BUY,
          "cash_floor": 0.0, "note": "익절 +10% · 손절 -5% · 최대 6종목",
          "chart_weights": dict(PAPER_STD_WEIGHTS),
          "weight_focus": "표준 추세 가중치(이동평균·일목·슈퍼트렌드 중심)",
          "defense": True},
    "B": {"name": "B팀", "emoji": "🅱️", "style": "균형형 종합 우선순위",
          "desc": "표준 가중치 차트 점수 60 이상이면서 종합 우선순위 상위권인 한국·미국 우량주",
          "max_pos": 5, "day1": 4, "tp": 15.0, "sl": 7.0, "min_score": 60.0,
          "cash_floor": 0.0, "note": "익절 +15% · 손절 -7% · 최대 5종목",
          "chart_weights": dict(PAPER_STD_WEIGHTS),
          "weight_focus": "표준 가중치 + 종합 우선순위(차트·목표가·수급·실적)",
          "defense": True},
    "C": {"name": "C팀", "emoji": "🅲️", "style": "안정 · 과열억제형",
          "desc": "과열을 억제하는 가중치로 대표 지수·배당 ETF와 저PER·고배당 우량주를 나눠 담고 현금 20% 이상 유지",
          "max_pos": 5, "day1": 4, "tp": 12.0, "sl": 6.0, "min_score": 0.0,
          "cash_floor": 0.20, "note": "익절 +12% · 손절 -6% · 최대 5종목 · 현금 20% 이상",
          "chart_weights": {"boll": 14, "rsi": 14, "fib": 12, "vwap": 12, "ma": 12, "mfi": 10,
                             "obv": 8, "stoch": 8, "supertrend": 4, "ichimoku": 3, "macd": 1,
                             "adx": 1, "cci": 1},
          "weight_focus": "볼린저·RSI·피보나치·VWAP — 지지선과 과열 억제"},
    "D": {"name": "D팀", "emoji": "🅳️", "style": "수급·추세강도 집중형",
          "desc": "실제 돈(OBV·MFI·VWAP)과 추세 힘(슈퍼트렌드·ADX)이 함께 붙은 한국·미국 종목에 집중",
          "max_pos": 5, "day1": 4, "tp": 12.0, "sl": 6.0, "min_score": 62.0,
          "cash_floor": 0.0, "note": "익절 +12% · 손절 -6% · 최대 5종목 · 팀 점수 62점 이상",
          "chart_weights": {"obv": 18, "vwap": 18, "supertrend": 16, "adx": 14, "mfi": 12, "ma": 10,
                             "macd": 8, "ichimoku": 4, "rsi": 0, "stoch": 0, "boll": 0, "cci": 0, "fib": 0},
          "weight_focus": "OBV·VWAP·슈퍼트렌드·ADX — 거래량·추세 힘"},
    "E": {"name": "E팀", "emoji": "🅴️", "style": "과매도 반등·눌림목 집중형",
          "desc": "과매도·자금이탈 뒤 반등 탄력(RSI·MFI·스토캐스틱·볼린저)이 붙는 한국·미국 종목에 집중",
          "max_pos": 5, "day1": 4, "tp": 12.0, "sl": 6.0, "min_score": 60.0,
          "cash_floor": 0.0, "note": "익절 +12% · 손절 -6% · 최대 5종목 · 팀 점수 60점 이상",
          "chart_weights": {"rsi": 18, "mfi": 18, "stoch": 16, "boll": 14, "cci": 12, "fib": 10,
                             "vwap": 6, "obv": 4, "macd": 2, "ma": 0, "ichimoku": 0, "adx": 0,
                             "supertrend": 0},
          "weight_focus": "RSI·MFI·스토캐스틱·볼린저 — 과매도 반등 탄력"},
    # ---- 2026-12-09 추가: F~J 5팀(총 10팀 리그) --------------------------------------
    "F": {"name": "F팀", "emoji": "🅵️", "style": "C7 주도주형",
          "desc": ("C7 7개 조건을 모두 채운 주도주(지수 200일선 위 + 60일 상대강도 우위)를 우선 담고, "
                   "약세장에서 7/7 종목이 없으면 5개 이상 충족 + 상대강도 우위 종목을 차순위로 담습니다"),
          "max_pos": 5, "day1": 4, "tp": 20.0, "sl": 8.0, "min_score": 50.0,
          "cash_floor": 0.0, "note": ("익절 +20% · 손절 -8% · 최대 5종목 · C7 7/7 주도주 우선, "
                                      "없으면 7조건 중 5개↑ + 상대강도 상위 차순위"),
          "chart_weights": {"ma": 16, "ichimoku": 14, "supertrend": 14, "macd": 12, "adx": 12, "vwap": 10,
                             "obv": 8, "mfi": 6, "rsi": 4, "stoch": 2, "boll": 1, "cci": 0, "fib": 1},
          "weight_focus": "이동평균·일목·슈퍼트렌드·ADX — 추세 지속력",
          "c7": True},
    "G": {"name": "G팀", "emoji": "🅶️", "style": "저평가·고배당 밸류형",
          "desc": "저PER·저PBR·배당수익률 상위 우량주를 PER·PBR·배당 세 축의 밸류 점수로 담는 가치투자형(현금 10% 이상)",
          "max_pos": 6, "day1": 5, "tp": 18.0, "sl": 8.0, "min_score": 0.0,
          "cash_floor": 0.10, "note": "익절 +18% · 손절 -8% · 최대 6종목 · 현금 10% 이상 · PER·PBR·배당 점수 순",
          "chart_weights": {"boll": 12, "rsi": 12, "fib": 12, "vwap": 12, "mfi": 10, "ma": 10,
                             "obv": 8, "stoch": 8, "cci": 6, "macd": 4, "supertrend": 2, "ichimoku": 2,
                             "adx": 2},
          "weight_focus": "볼린저·RSI·피보나치·VWAP — 저평가 구간과 지지선",
          "value": True},
    "H": {"name": "H팀", "emoji": "🅷️", "style": "VCP 거래량 돌파 스윙형",
          "desc": "변동성 축소(VCP) 뒤 거래량이 터지며 고점을 돌파하는 종목을 짧은 손절·트레일링 익절로 빠르게 회전",
          "max_pos": 4, "day1": 3, "tp": 14.0, "sl": 4.0, "min_score": 50.0,
          "cash_floor": 0.0, "note": "익절 +14% · 손절 -4% · 고점 대비 -4% 트레일링 · 최대 4종목 · VCP 돌파·눌림목만",
          "chart_weights": {"obv": 20, "vwap": 16, "supertrend": 14, "adx": 12, "ma": 12, "macd": 8,
                             "ichimoku": 6, "boll": 6, "rsi": 6, "mfi": 0, "stoch": 0, "cci": 0, "fib": 0},
          "weight_focus": "OBV·VWAP·슈퍼트렌드 — 거래량 돌파와 변동성 축소",
          "vcp": True, "trail": 4.0, "trail_arm": 6.0},
    "I": {"name": "I팀", "emoji": "🅸️", "style": "외인·기관 쌍끌이 수급형",
          "desc": "외국인과 기관이 함께 순매수(쌍끌이)하면서 정배열인 한국 종목을 수급 점수 순으로 추종",
          "max_pos": 5, "day1": 4, "tp": 15.0, "sl": 6.0, "min_score": 55.0,
          "cash_floor": 0.0, "note": "익절 +15% · 손절 -6% · 최대 5종목 · 외인·기관 쌍끌이 + 정배열",
          "chart_weights": {"obv": 18, "mfi": 16, "vwap": 16, "adx": 12, "supertrend": 12, "ma": 10,
                             "macd": 8, "ichimoku": 4, "rsi": 2, "boll": 2, "stoch": 0, "cci": 0, "fib": 0},
          "weight_focus": "OBV·MFI·VWAP — 실제 자금 유입",
          "supply": True},
    "J": {"name": "J팀", "emoji": "🅹️", "style": "글로벌 ETF 자산배분형",
          "desc": "주식 40%·채권 20%·배당 20%·머니마켓 20%로 나눠 담고 월말까지 그대로 보유하는 올웨더형",
          "max_pos": 5, "day1": 5, "tp": 0.0, "sl": 0.0, "min_score": 0.0,
          "cash_floor": 0.0, "note": "주식 40%(코스피200·S&P500) · 채권 20% · 배당 20% · 머니마켓 20% · 익절·손절 없이 보유",
          "chart_weights": dict(PAPER_STD_WEIGHTS),
          "weight_focus": "ETF 자산배분 — 차트 가중치는 편입 시점 참고",
          "hold": True,
          "alloc": [{"code": "069500", "w": 20, "class": "주식"},
                    {"code": "SPY", "w": 20, "class": "주식"},
                    {"code": "TLT", "w": 20, "class": "채권"},
                    {"code": "SCHD", "w": 20, "class": "배당"},
                    {"code": "488770", "w": 20, "class": "머니마켓"}]},
    # ---- 2026-12-16 추가: K팀(11번째 팀 · 저베타·밸류·배당·공시형) -----------------
    "K": {"name": "K팀", "emoji": "🅺️", "style": "저베타·밸류·배당·공시형",
          "desc": ("60일 코스피 베타 0.6 이하 · PER 12배 이하 · PBR 1배 이하 · 배당 3.5% 이상인 방어적 가치주를 "
                   "공시·뉴스 호재(주주환원·자사주·밸류업·수주 등)까지 반영해 담는 저변동 가치형(현금 15% 이상)"),
          "max_pos": 5, "day1": 4, "tp": 12.0, "sl": 6.0, "min_score": 0.0,
          "cash_floor": 0.15, "note": ("익절 +12% · 손절 -6% · 최대 5종목 · 현금 15% 이상 · "
                                       "β≤0.6 · PER≤12 · PBR≤1.0 · 배당≥3.5% · 공시 호재 가점"),
          "chart_weights": {"boll": 14, "rsi": 14, "mfi": 12, "vwap": 12, "fib": 12, "ma": 10,
                             "obv": 8, "stoch": 8, "cci": 2, "macd": 2, "supertrend": 2,
                             "ichimoku": 2, "adx": 2},
          "weight_focus": "볼린저·RSI·MFI·VWAP — 저변동 방어 구간과 배당 매력",
          "lowbeta": True},
    # ---- 2026-12-16 추가: L팀(12번째 팀 · 배당 현금흐름(인컴) 집중형) ----------------
    "L": {"name": "L팀", "emoji": "🅻️", "style": "배당 현금흐름(인컴) 집중형",
          "desc": ("배당수익률을 가장 크게 보고 리츠·고배당 금융·통신 종목과 배당 ETF를 넓게 나눠 담아 "
                   "평가차익보다 '꾸준한 배당 현금흐름'을 노리는 인컴형(현금 5% 이상·최대 8종목)"),
          "max_pos": 8, "day1": 6, "tp": 25.0, "sl": 10.0, "min_score": 0.0,
          "cash_floor": 0.05, "note": ("익절 +25% · 손절 -10% · 최대 8종목 · 현금 5% 이상 · "
                                       "배당수익률 3% 이상 우선(리츠·고배당 ETF 포함) · 장기 보유 · "
                                       "일할 배당 인컴(연 배당수익률/252)을 매 거래일 현금에 적립"),
          "chart_weights": {"boll": 10, "rsi": 10, "fib": 10, "vwap": 10, "ma": 12, "mfi": 8,
                             "obv": 8, "stoch": 6, "cci": 4, "macd": 6, "supertrend": 6,
                             "ichimoku": 6, "adx": 4},
          "weight_focus": "이동평균·볼린저·VWAP — 배당주의 지지선과 추세 이탈 확인",
          "dividend": True},
}

# L팀 배당 ETF 슬리브 — 배당수익률 데이터가 수집되지 않는 ETF 라 점수(중립 60)로 뒤에 두고,
# 일반 고배당주가 모자란 날에만 채운다(실제 시세·일봉이 stocks 에 있는 종목만).
PAPER_L_ETFS = ("458730",   # TIGER 미국배당다우존스
                "SCHD")     # Schwab US Dividend Equity
PAPER_L_ETF_SCORE = 60.0

# C팀이 담는 대표 ETF(있으면 차트 점수 순으로 고른다)
PAPER_C_ETFS = ("069500", "360750", "133690", "458730", "488770", "SPY", "QQQ", "SCHD", "TLT")
# A팀이 인버스 ETF 는 담지 않는다(모멘텀 전략)
PAPER_A_EXCLUDE_KW = ("인버스",)
# K팀 공시·뉴스 제목 키워드 — 호재는 가점, 악재는 감점
PAPER_K_POS_KW = ("주주환원", "자사주", "소각", "밸류업", "배당", "수주", "공급계약", "계약",
                  "실적 개선", "실적개선", "흑자전환", "최대 실적", "호실적", "영업이익 증가",
                  "목표주가 상향", "특별배당", "분기배당", "현금배당", "신규 수주", "납품")
PAPER_K_NEG_KW = ("적자", "감자", "횡령", "배임", "유상증자", "전환사채", "불성실공시", "상장폐지",
                  "관리종목", "거래정지", "소송", "제재", "과징금", "벌금", "목표주가 하향", "실적 부진",
                  "영업이익 감소", "매출 감소", "파산", "회생", "리콜", "화재", "압수수색", "악재", "급락")


def _team_chart_score(s: Dict[str, Any], weights: Dict[str, int]) -> Optional[float]:
    """한 종목의 13대 기법 점수를 팀 가중치로 가중평균한 팀 점수(0~100)."""
    items = (s.get("chart10") or {}).get("items") or []
    if not items:
        return None
    by = {it.get("key"): it.get("score") for it in items}
    tot = 0.0
    wsum = 0.0
    for k, w in weights.items():
        sc = by.get(k)
        if sc is None or not w:
            continue
        tot += float(sc) * float(w)
        wsum += float(w)
    return round(tot / wsum, 1) if wsum else None


def _team_top_weights(weights: Dict[str, int], n: int = 3) -> List[Dict[str, Any]]:
    """팀 가중치 상위 n개 기법(이름·가중치) — 화면 배지·비교표용."""
    rows = [{"key": k, "name": CHART10_NAME.get(k, k), "weight": w}
            for k, w in weights.items() if w]
    rows.sort(key=lambda r: (-r["weight"], r["key"]))
    return rows[:n]


def _bar_date(stock: Dict[str, Any]) -> Optional[str]:
    """종목 일봉의 마지막 봉 날짜(한국 시간 기준, YYYY-MM-DD)."""
    times = ((stock.get("candles") or {}).get("time") or [])
    if not times:
        return None
    return dt.datetime.fromtimestamp(times[-1], dt.timezone.utc).astimezone().date().isoformat()


def priority_proxy(s: Dict[str, Any], c10: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """화면(app.js)의 종합 투자 우선순위를 같은 수식으로 계산한다(모의투자 B팀 선정용).

    차트 35% · 목표가 여력 25% · 수급 20% · 실적·밸류에이션 20% 를 가용한 축만으로 평균한다.
    """
    def cl(v: float, lo: float = 0, hi: float = 100) -> float:
        return lo if v < lo else (hi if v > hi else v)

    p = s.get("precision") or {}
    chart10_score = (c10 or {}).get("score")
    base = p.get("score") if isinstance(p.get("score"), (int, float)) else 0.0
    # 차트 축: 10대 가중치 점수 80% + 4축 정밀 점수 20% + 최근 패턴 보정
    pat = 0.0
    for pt in (p.get("patterns") or []):
        ago = pt.get("ago")
        if ago is not None and ago > 10:
            continue
        w = pt.get("weight") or 1
        pat += (1 if pt.get("dir") == "up" else (-1 if pt.get("dir") == "down" else 0)) * w * 3
    pat = max(-9.0, min(9.0, pat))
    c10v = chart10_score if isinstance(chart10_score, (int, float)) else 50.0
    chart = cl(0.8 * c10v + 0.2 * (50 + base * 0.45) + pat)

    # 목표가 여력·투자의견
    cons = s.get("consensus") or {}
    up = None
    if cons.get("target") and s.get("close"):
        up = (cons["target"] / s["close"] - 1) * 100
    op = cons.get("opinion") if isinstance(cons.get("opinion"), (int, float)) else None
    t = w = 0.0
    if up is not None:
        t += cl(50 + up * 0.6) * 0.65
        w += 0.65
    if op is not None:
        t += cl((op - 3) / 1.5 * 100) * 0.35
        w += 0.35
    target = (t / w) if w else None

    # 수급·거래량
    sp = s.get("supply") or {}
    f, inst = sp.get("foreign"), sp.get("institution")
    obv = ((p.get("indicators") or {}).get("obv") or {})
    vr = s.get("volume_ratio")
    t = w = 0.0
    if f is not None or inst is not None:
        if f is not None and inst is not None:
            sc = 95 if (f > 0 and inst > 0) else (68 if (f > 0 or inst > 0) else (18 if (f < 0 and inst < 0) else 34))
        else:
            sc = 78 if (f if f is not None else inst) > 0 else 26
        t += sc * 0.55
        w += 0.55
    obv_state = str(obv.get("state") or "")
    if obv_state:
        t += (80 if "상승" in obv_state else (24 if "하락" in obv_state else 50)) * 0.25
        w += 0.25
    if isinstance(vr, (int, float)):
        t += cl(35 + vr * 30) * 0.20
        w += 0.20
    supply = (t / w) if w else None

    # 실적·밸류에이션
    rep = None
    earn = (s.get("earnings") or {})
    yoy = s.get("yoy_revenue")
    if yoy is None:
        yoy = earn.get("revenue_yoy")
    opm = s.get("op_margin")
    roe = s.get("roe")
    per, pbr = s.get("per"), s.get("pbr")

    def per_s(v):
        if v is None or v <= 0:
            return None
        return 92 if v <= 8 else (82 if v <= 12 else (70 if v <= 18 else (58 if v <= 25 else (42 if v <= 40 else 26))))

    def pbr_s(v):
        if v is None or v <= 0:
            return None
        return 92 if v <= 0.7 else (80 if v <= 1.2 else (66 if v <= 2.0 else (50 if v <= 4.0 else (35 if v <= 8.0 else 22))))

    ps, bs = per_s(per), pbr_s(pbr)
    val = None
    if ps is not None and bs is not None:
        val = ps * 0.5 + bs * 0.5
    elif ps is not None:
        val = ps
    elif bs is not None:
        val = bs
    t = w = 0.0
    if yoy is not None:
        t += cl(50 + yoy * 1.2) * 0.30
        w += 0.30
    if opm is not None:
        t += cl(38 + opm * 1.6) * 0.25
        w += 0.25
    if roe is not None:
        t += cl(35 + roe * 3.2) * 0.25
        w += 0.25
    if val is not None:
        t += val * 0.20
        w += 0.20
    funda = (t / w) if w else None

    pillars = {"chart": (chart, 0.35), "target": (target, 0.25),
               "supply": (supply, 0.20), "funda": (funda, 0.20)}
    t = w = 0.0
    for k, (v, wt) in pillars.items():
        if v is None:
            continue
        t += v * wt
        w += wt
    raw = (t / w) if w else 50.0
    kind = (c10 or {}).get("kind") or "neutral"
    if kind == "sell":
        raw = min(raw * 0.8, 45 + (raw / 100) * 1.4)
    return {"value": round(raw, 1), "chart": round(chart, 1),
            "target": None if target is None else round(target, 1),
            "supply": None if supply is None else round(supply, 1),
            "funda": None if funda is None else round(funda, 1),
            "covered": round(w, 2), "kind": kind}


def _empty_team(key: str) -> Dict[str, Any]:
    cfg = PAPER_TEAMS[key]
    return {"key": key, "cash": PAPER_INITIAL, "positions": [], "trades": [], "daily": [],
            "realized": 0.0, "wins": 0, "losses": 0, "gross_win": 0.0, "gross_loss": 0.0,
            "last_bar": {}, "day1_done": False,
            # 장중 실시간 매도 기록 · 대기자금 CD금리 ETF 파킹 · 배당 인컴 누적(L팀)
            "intraday": [], "park": None, "park_log": [], "park_realized": 0.0,
            "dividend_income": 0.0, "div_through": ""}


def _bar_is_final(market: str, bd: str,
                  now_kst: Optional[dt.datetime] = None) -> bool:
    """해당 시장의 그 봉이 '확정 종가'인지 판정한다.

    수집이 장중에도 여러 번 돌기 때문에, 마지막 봉이 오늘 장중에 만들어지는 중이면
    그 봉으로는 매매하지 않는다(장중 현재가로 체결되는 것을 막고 종가 기준을 지킨다).
    봉 날짜는 각 시장의 거래일이고, 판정 기준 시각은 한국 시간(KST)이다.
    """
    if not bd:
        return False
    now = now_kst or dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    try:
        d = dt.date.fromisoformat(bd)
    except ValueError:
        return False
    if market == "KR":
        # 국내 정규장은 그 거래일 15:30 KST 에 마감된다.
        cutoff = dt.datetime.combine(d, dt.time(15, 30), dt.timezone(dt.timedelta(hours=9)))
    else:
        # 미국 정규장은 그 거래일 다음날 KST 07:00(서머타임이면 06:00) 에 마감된다.
        cutoff = dt.datetime.combine(d + dt.timedelta(days=1), dt.time(7, 0),
                                    dt.timezone(dt.timedelta(hours=9)))
    return now >= cutoff


def _paper_krw(qty: float, price: float, market: str, fx: float) -> float:
    return qty * price * (fx if market == "US" else 1.0)


def _market_bar_dates(stocks: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """시장별 일봉 날짜 목록(최신 순) — 확정 봉을 찾아 밀린 하루를 따라잡을 때 쓴다."""
    days: Dict[str, set] = {"KR": set(), "US": set()}
    for s in stocks:
        market = s.get("market") or "KR"
        times = ((s.get("candles") or {}).get("time") or [])
        bucket = days.setdefault(market, set())
        for t in times[-5:]:                       # 최근 5봉만 보면 충분하다
            bucket.add(dt.datetime.fromtimestamp(t, dt.timezone.utc).astimezone().date().isoformat())
    return {m: sorted(v, reverse=True) for m, v in days.items()}


def _paper_value_points(per: Optional[float], pbr: Optional[float],
                        div_yield: Optional[float]) -> Optional[tuple]:
    """G팀(저평가·고배당) 밸류 점수 — PER·PBR·배당 세 축을 0~100점으로 바꿔 평균한다.

    세 축 중 최소 두 축이 있어야 점수를 낸다(한 축만으로는 가치 판단이 약하다).
    반환: (점수, 근거 문구) 또는 None.
    """
    def clamp(v):
        return 0.0 if v < 0 else (100.0 if v > 100 else v)

    parts: List[float] = []
    why: List[str] = []
    if isinstance(per, (int, float)) and per > 0:
        p = 100.0 if per <= 5 else (90.0 if per <= 8 else (78.0 if per <= 10 else
             (68.0 if per <= 12 else (52.0 if per <= 15 else 30.0))))
        parts.append(p)
        why.append(f"PER {per:.1f}배")
    if isinstance(pbr, (int, float)) and pbr > 0:
        p = 100.0 if pbr <= 0.6 else (90.0 if pbr <= 0.9 else (80.0 if pbr <= 1.2 else
             (68.0 if pbr <= 1.5 else (52.0 if pbr <= 2.0 else 30.0))))
        parts.append(p)
        why.append(f"PBR {pbr:.2f}배")
    if isinstance(div_yield, (int, float)) and div_yield > 0:
        p = 100.0 if div_yield >= 4.0 else (90.0 if div_yield >= 3.0 else
             (78.0 if div_yield >= 2.5 else (66.0 if div_yield >= 2.0 else 40.0)))
        parts.append(p)
        why.append(f"배당 {div_yield:.1f}%")
    if len(parts) < 2:
        return None
    # 저평가·고배당 조건이 사실상 없는 종목은 제외(밸류형 팀의 정체성 유지)
    if clamp(sum(parts) / len(parts)) < 62.0:
        return None
    return round(clamp(sum(parts) / len(parts)), 1), " · ".join(why)


def _kospi_close_map(indices: List[Dict[str, Any]]) -> Dict[str, float]:
    """코스피 지수 일봉 종가를 날짜(YYYY-MM-DD) → 종가로 펼친다(K팀 베타 계산용)."""
    kospi = next((x for x in (indices or []) if x.get("key") == "KOSPI"), None)
    if not kospi:
        return {}
    cd = kospi.get("candles") or {}
    times = cd.get("time") or []
    closes = cd.get("close") or []
    out: Dict[str, float] = {}
    for t, c in zip(times, closes):
        if isinstance(c, (int, float)) and c > 0:
            d = dt.datetime.fromtimestamp(t, dt.timezone.utc).astimezone().date().isoformat()
            out[d] = float(c)
    return out


def _paper_beta60(s: Dict[str, Any], kclose: Dict[str, float],
                  n: int = 60) -> Optional[float]:
    """종목의 최근 n거래일 코스피 대비 베타 — 같은 날짜 일간 수익률끼리 단순 회귀.

    짝지어지는 수익률이 30개 미만이면 계산하지 않는다(None).
    """
    if not kclose:
        return None
    cd = s.get("candles") or {}
    times = cd.get("time") or []
    closes = cd.get("close") or []
    if len(times) < 2 or len(closes) < 2:
        return None
    xs: List[float] = []          # 코스피 수익률
    ys: List[float] = []          # 종목 수익률
    for i in range(max(1, len(times) - n), len(times)):
        c0, c1 = closes[i - 1], closes[i]
        if not isinstance(c0, (int, float)) or not isinstance(c1, (int, float)) or not c0:
            continue
        d = dt.datetime.fromtimestamp(times[i], dt.timezone.utc).astimezone().date().isoformat()
        pd_ = dt.datetime.fromtimestamp(times[i - 1], dt.timezone.utc).astimezone().date().isoformat()
        k0, k1 = kclose.get(pd_), kclose.get(d)
        if not k0 or not k1:
            continue
        xs.append(k1 / k0 - 1.0)
        ys.append(c1 / c0 - 1.0)
    m = len(xs)
    if m < 30:
        return None
    mx = sum(xs) / m
    my = sum(ys) / m
    var = sum((x - mx) ** 2 for x in xs)
    if var <= 0:
        return None
    beta = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var
    return round(beta, 2)


def _paper_k_points(s: Dict[str, Any]) -> Optional[tuple]:
    """K팀(저베타·밸류·배당·공시형) 점수 — 조건을 만족할 때만 (점수, 근거)를 돌려준다.

    조건: 한국 일반 주식 · 60일 코스피 베타 ≤ 0.6 · 0 < PER ≤ 12 · 0 < PBR ≤ 1.0 · 배당수익률 ≥ 3.5%.
    점수(0~100): 저베타 30% + 저평가(PER·PBR) 45% + 고배당 25% + 공시·뉴스 호재 가점 / 악재 감점.
    """
    beta = s.get("beta60")
    per, pbr, dy = s.get("per"), s.get("pbr"), s.get("div_yield")
    if not isinstance(beta, (int, float)) or beta > 0.6:
        return None
    if not isinstance(per, (int, float)) or not (0 < per <= 12):
        return None
    if not isinstance(pbr, (int, float)) or not (0 < pbr <= 1.0):
        return None
    if not isinstance(dy, (int, float)) or dy < 3.5:
        return None

    # 1) 저베타(30%) — 0.3 이하면 만점, 0.6 이면 60점
    b_s = 100.0 if beta <= 0.3 else 100.0 - (beta - 0.3) / 0.3 * 40.0
    # 2) 저평가(45%) — PER·PBR 각각 구간 점수 후 평균(낮을수록 높음)
    per_s = (100.0 if per <= 5 else 90.0 if per <= 7 else 78.0 if per <= 9 else
             68.0 if per <= 10.5 else 55.0)
    pbr_s = (100.0 if pbr <= 0.35 else 90.0 if pbr <= 0.5 else 78.0 if pbr <= 0.65 else
             68.0 if pbr <= 0.8 else 55.0)
    val_s = (per_s + pbr_s) / 2.0
    # 3) 고배당(25%) — 3.5% 이상, 높을수록 가점
    div_s = (100.0 if dy >= 7.0 else 92.0 if dy >= 6.0 else 82.0 if dy >= 5.0 else
             72.0 if dy >= 4.5 else 62.0 if dy >= 4.0 else 52.0)
    base = b_s * 0.30 + val_s * 0.45 + div_s * 0.25

    # 4) 공시·뉴스 제목의 호재 가점 / 악재 감점
    titles: List[str] = []
    for n in (s.get("news") or []):
        if isinstance(n, dict) and n.get("title"):
            titles.append(str(n.get("title")))
    ev = s.get("events")
    if isinstance(ev, list):
        for e in ev:
            if isinstance(e, dict) and (e.get("title") or e.get("report_nm")):
                titles.append(str(e.get("title") or e.get("report_nm")))
    text = " ".join(titles)
    pos = [k for k in PAPER_K_POS_KW if k in text]
    neg = [k for k in PAPER_K_NEG_KW if k in text]
    adj = min(12.0, 6.0 * len(pos)) - min(18.0, 6.0 * len(neg))
    score = max(0.0, min(100.0, base + adj))

    why = [f"β {beta:.2f}", f"PER {per:.1f}배", f"PBR {pbr:.2f}배", f"배당 {dy:.1f}%"]
    if pos:
        why.append("호재 " + "·".join(pos[:2]))
    if neg:
        why.append("악재 " + "·".join(neg[:2]))
    return round(score, 1), " · ".join(why)


def _paper_guard_line(on: bool, level: int, label: str, cash_pct: float) -> str:
    """경고 국면 현금 가드 한 줄 — 켜짐/제외(J)/대기와 현재 현금 비중(파킹 포함)을 담는다."""
    floor = int(PAPER_ALERT_CASH_PCT * 100)
    cap = int(round((1 - PAPER_ALERT_CASH_PCT) * 100))
    if on:
        tail = (f" · 신규 매수는 투자 {cap}%까지만" if cash_pct >= floor - 0.05 else
                " · 하한 아래 — 이미 보유한 종목은 그대로 두고 신규 매수만 보류")
        return (f"🛡 경고 국면 현금 가드 가동 — 총 평가액의 {floor}% 이상 현금(파킹 포함) 유지"
                f"(현재 {cash_pct:.1f}%){tail}")
    if level >= 2:
        return (f"🛡 경고 국면 현금 가드 — 자산배분형은 배분표 유지를 위해 제외"
                f"(추세전환 {label or '경고'} {level}단계)")
    return "🛡 경고 국면 현금 가드 대기 — 추세전환 경고(2단계)가 아니어서 신규 매수 제한 없음"


def _paper_div_points(s: Dict[str, Any]) -> Optional[tuple]:
    """L팀(배당 인컴형) 점수 — 배당수익률 70% + 배당성향 건강도 15% + 저변동 15%.

    배당수익률이 3% 미만이면 인컴형 후보가 아니다(ETF 는 호출부에서 따로 다룬다).
    """
    dy = s.get("div_yield")
    if not isinstance(dy, (int, float)) or dy < 3.0:
        return None
    d_s = (100.0 if dy >= 7.0 else 92.0 if dy >= 6.0 else 82.0 if dy >= 5.0 else
           72.0 if dy >= 4.5 else 62.0 if dy >= 4.0 else 52.0 if dy >= 3.5 else 42.0)
    why = [f"배당 {dy:.1f}%"]
    # 배당성향(DPS/EPS) — 20~70% 를 건강 구간으로 본다(지나치게 높으면 지속성 의문).
    payout = None
    dps, eps = s.get("dps"), s.get("eps")
    if isinstance(dps, (int, float)) and isinstance(eps, (int, float)) and eps > 0:
        payout = dps / eps * 100.0
    p_s = (90.0 if (payout is not None and 20.0 <= payout <= 70.0) else
           70.0 if (payout is not None and payout < 20.0) else
           45.0 if payout is not None else 60.0)
    if payout is not None:
        why.append(f"배당성향 {payout:.0f}%")
    beta = s.get("beta60")
    b_s = (90.0 if isinstance(beta, (int, float)) and beta <= 0.5 else
           75.0 if isinstance(beta, (int, float)) and beta <= 0.8 else
           60.0 if isinstance(beta, (int, float)) else 65.0)
    if isinstance(beta, (int, float)):
        why.append(f"β {beta:.2f}")
    score = d_s * 0.70 + p_s * 0.15 + b_s * 0.15
    return round(score, 1), " · ".join(why)


def _paper_candidates(key: str, stocks: List[Dict[str, Any]], held: set,
                      c10map: Dict[str, Dict[str, Any]],
                      primap: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """팀 전략에 맞는 후보를 점수 순으로 정렬한다(이미 보유한 종목 제외)."""
    cfg = PAPER_TEAMS[key]
    out: List[Dict[str, Any]] = []
    etfs: List[Dict[str, Any]] = []
    vals: List[Dict[str, Any]] = []
    for s in stocks:
        code = s.get("code")
        if code in held or not s.get("close"):
            continue
        c10 = c10map.get(code) or {}
        score = c10.get("score")
        is_etf = (s.get("asset_type") or "STOCK") == "ETF"
        sector = str(s.get("sector") or "")
        if key == "J":
            # J팀은 종목 점수가 아니라 고정 자산배분표로 담는다(아래에서 한 번에 만든다).
            continue
        if key in ("D", "E"):
            # 신규 두 팀은 팀별 가중치로 계산한 팀 점수로 고른다(ETF 제외 · 한국·미국 종목).
            if is_etf or str(s.get("market")) not in ("KR", "US"):
                continue
            tscore = _team_chart_score(s, cfg["chart_weights"])
            if tscore is None:
                continue
            tops = _team_top_weights(cfg["chart_weights"], 2)
            focus = " · ".join(f"{t['name']} {t['weight']}%" for t in tops)
            out.append({"s": s, "score": tscore, "rank_key": (tscore, s.get("volume_ratio") or 0),
                        "basis": f"{cfg['name']} 팀 점수 {tscore:.1f} · {focus}"})
        elif key == "A":
            if any(k in sector for k in PAPER_A_EXCLUDE_KW):
                continue
            # 공격형은 주식 + 레버리지 ETF 만 담는다(일반 지수·채권 ETF 는 C팀 몫)
            if is_etf and "레버리지" not in sector:
                continue
            if not isinstance(score, (int, float)):
                continue
            vr = s.get("volume_ratio") or 0
            out.append({"s": s, "score": score, "rank_key": (score, vr),
                        "basis": f"13대 점수 {score:.1f} · 거래량 {vr:.1f}배"})
        elif key == "B":
            if is_etf or str(s.get("market")) not in ("KR", "US"):
                continue
            if not isinstance(score, (int, float)):
                continue
            pr = (primap.get(code) or {}).get("value")
            if pr is None:
                continue
            out.append({"s": s, "score": score, "priority": pr, "rank_key": (pr, score),
                        "basis": f"종합 우선순위 {pr:.1f}점 · 차트 {score:.1f}점"})
        elif key == "F":
            if is_etf or str(s.get("market")) not in ("KR", "US"):
                continue
            cx = s.get("c7") or {}
            lead = bool(cx.get("lead") or (cx.get("index_above_ma200") and cx.get("rs_strong")))
            pc = cx.get("pass_count")
            # 7/7 완전 충족(주도주)이 없거나 부족한 약세장에서는 7조건 중 5개 이상 + 상대강도 우위를
            # 차순위로 허용한다(0건 폴백). 둘 다 없으면 그 종목은 후보가 아니다.
            near = bool(isinstance(pc, int) and pc >= 5 and isinstance(cx.get("rs_60d"), (int, float)))
            if not (lead or near):
                continue
            sc = score if isinstance(score, (int, float)) else 50.0
            rs = cx.get("rs_60d")
            rs_v = rs if isinstance(rs, (int, float)) else -99.0
            out.append({"s": s, "score": sc,
                        # 1순위 = 7/7 주도주(tier 2) → 그 안에서 상대강도·차트점수 순, 차순위 = 5개 이상(tier 1)
                        "rank_key": (2 if lead else 1, rs_v, sc),
                        "basis": (("C7 주도주(7/7)" if lead else f"C7 차순위({pc}/7 · 약세장 폴백)") +
                                  " · 상대강도 " +
                                  (f"{rs:+.2f}%p" if isinstance(rs, (int, float)) else "—") +
                                  f" · 차트 {sc:.1f}점")})
        elif key == "G":
            if is_etf:
                continue
            vp = _paper_value_points(s.get("per"), s.get("pbr"), s.get("div_yield"))
            if vp is None:
                continue
            vscore, why = vp
            out.append({"s": s, "score": vscore,
                        "rank_key": (vscore, (primap.get(code) or {}).get("value") or 0),
                        "basis": f"밸류 점수 {vscore:.1f} · {why}"})
        elif key == "K":
            # 저베타·밸류·배당·공시형 — 한국 일반 주식만(60일 코스피 베타 기준)
            if is_etf or str(s.get("market")) != "KR":
                continue
            kp = _paper_k_points(s)
            if kp is None:
                continue
            kscore, kwhy = kp
            out.append({"s": s, "score": kscore,
                        "rank_key": (kscore, s.get("div_yield") or 0),
                        "basis": f"K팀 점수 {kscore:.1f} · {kwhy}"})
        elif key == "L":
            # 배당 인컴형 — 배당수익률 3% 이상(한국·미국 주식·리츠) + 배당 ETF 슬리브
            if str(s.get("market")) not in ("KR", "US"):
                continue
            if is_etf:
                if str(s.get("code")) not in PAPER_L_ETFS:
                    continue
                dy = s.get("div_yield")
                out.append({"s": s, "score": PAPER_L_ETF_SCORE,
                            "rank_key": (PAPER_L_ETF_SCORE,
                                         dy if isinstance(dy, (int, float)) else 0.0),
                            "basis": ("배당 ETF · " +
                                      (f"배당 {dy:.1f}%" if isinstance(dy, (int, float))
                                       else "배당수익률 미수집(가격 추세만)"))})
                continue
            dp = _paper_div_points(s)
            if dp is None:
                continue
            dscore, dwhy = dp
            out.append({"s": s, "score": dscore,
                        "rank_key": (dscore, s.get("div_yield") or 0),
                        "basis": f"인컴 점수 {dscore:.1f} · {dwhy}"})
        elif key == "H":
            if is_etf or str(s.get("market")) not in ("KR", "US"):
                continue
            vcp = (s.get("strategies") or {}).get("vcp") or {}
            if not vcp.get("pass"):
                continue
            sc = score if isinstance(score, (int, float)) else 50.0
            vr = s.get("volume_ratio") or 0
            fh = vcp.get("from_high52_pct")
            out.append({"s": s, "score": sc,
                        "rank_key": (1 if vcp.get("breakout") else 0, vr, sc),
                        "basis": (("VCP 돌파" if vcp.get("breakout") else "VCP 눌림목") +
                                  (f" · 52주 고점 {fh:.1f}%" if isinstance(fh, (int, float)) else "") +
                                  f" · 거래량 {vr:.1f}배 · 차트 {sc:.1f}점")})
        elif key == "I":
            if is_etf or str(s.get("market")) != "KR":
                continue
            sup = s.get("supply") or {}
            f0, i0 = sup.get("foreign"), sup.get("institution")
            if not isinstance(f0, (int, float)) or not isinstance(i0, (int, float)):
                continue
            if f0 <= 0 or i0 <= 0:
                continue                       # 외국인·기관이 함께 살 때만(쌍끌이)
            ps = (primap.get(code) or {}).get("supply")
            sc = ps if isinstance(ps, (int, float)) else 50.0
            avg = s.get("volume_avg20") or 0
            ratio = ((f0 + i0) / avg * 100) if avg else 0.0
            out.append({"s": s, "score": sc, "rank_key": (ratio, sc),
                        "basis": (f"외인 {f0:+,.0f}주 · 기관 {i0:+,.0f}주 쌍끌이" +
                                  (f" · 20일 평균 거래량 대비 {ratio:.1f}%" if avg else ""))})
        else:  # C — 대표 ETF 와 저평가·고배당 주식을 번갈아 담는다(분산)
            if is_etf:
                if code not in PAPER_C_ETFS:
                    continue
                sc = score if isinstance(score, (int, float)) else 50.0
                etfs.append({"s": s, "score": sc, "rank_key": (sc, -(s.get("value_krw") or 0)),
                             "basis": f"대표 ETF · 차트 {sc:.1f}점"})
            else:
                per, dy = s.get("per"), s.get("div_yield")
                cheap = isinstance(per, (int, float)) and 0 < per <= 10
                highdiv = isinstance(dy, (int, float)) and dy >= 3.0
                if not (cheap or highdiv):
                    continue
                pr = (primap.get(code) or {}).get("value") or 0
                why = []
                if cheap:
                    why.append(f"PER {per:.1f}배")
                if highdiv:
                    why.append(f"배당 {dy:.1f}%")
                vals.append({"s": s, "score": score if isinstance(score, (int, float)) else 50.0,
                             "rank_key": (pr, score), "basis": "저평가·고배당 " + "·".join(why)})
    if key == "J":
        plan: List[Dict[str, Any]] = []
        for a in (cfg.get("alloc") or []):
            s = next((x for x in stocks if x.get("code") == a.get("code")), None)
            if not s or not s.get("close") or s.get("code") in held:
                continue
            plan.append({"s": s, "score": 100.0, "rank_key": (0, 0),
                         "slot_krw": PAPER_INITIAL * float(a.get("w") or 0) / 100.0,
                         "basis": f"{a.get('class')} {a.get('w')}% 배분 · {s.get('name')}"})
        return plan
    if key == "C":
        etfs.sort(key=lambda x: x["rank_key"], reverse=True)
        vals.sort(key=lambda x: x["rank_key"], reverse=True)
        mixed: List[Dict[str, Any]] = []
        for i in range(max(len(etfs), len(vals))):
            if i < len(etfs):
                mixed.append(etfs[i])
            if i < len(vals):
                mixed.append(vals[i])
        return mixed
    out.sort(key=lambda x: x["rank_key"], reverse=True)
    return out


def _close_on(s: Dict[str, Any], bd: str) -> Optional[float]:
    """그 종목 일봉의 'bd 날짜' 종가 — 체결을 그 봉의 종가로 맞추기 위해 쓴다.

    수집이 장중에 돌면 현재가(장중가)로 체결되는 문제가 생기므로, 확정된 봉의
    종가를 직접 찾아 쓴다(봉이 없으면 None → 호출부에서 현재가로 대체한다).
    """
    cd = s.get("candles") or {}
    times = cd.get("time") or []
    closes = cd.get("close") or []
    for i in range(len(times) - 1, max(-1, len(times) - 8), -1):
        d = dt.datetime.fromtimestamp(times[i], dt.timezone.utc).astimezone().date().isoformat()
        if d == bd:
            return closes[i]
        if d < bd:
            break
    return None


def _paper_park_etf(stocks: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """대기자금을 넣어 둘 CD금리·머니마켓 ETF — PAPER_PARK_ETFS 순서로 시세가 있는 첫 종목."""
    for code in PAPER_PARK_ETFS:
        s = next((x for x in (stocks or []) if str(x.get("code")) == code and x.get("close")), None)
        if s:
            return s
    return None


def _paper_park_value(team: Dict[str, Any], price: Dict[str, float]) -> float:
    """파킹(CD금리 ETF) 보유 평가금액."""
    pk = team.get("park") or {}
    qty = pk.get("qty") or 0
    if not qty:
        return 0.0
    cur = price.get(pk.get("code")) or pk.get("last_price") or pk.get("avg_price") or 0
    return float(qty) * float(cur)


def _paper_cash_equiv(team: Dict[str, Any], price: Dict[str, float]) -> float:
    """현금 + 파킹 평가금액 — 방어자금(현금 비중) 판정에 쓰는 '즉시 쓸 수 있는 돈'."""
    return float(team.get("cash") or 0.0) + _paper_park_value(team, price)


def _paper_park_in(team: Dict[str, Any], etf: Dict[str, Any], amount: float,
                   date: str) -> float:
    """대기 현금을 CD금리 ETF로 파킹한다(매수). 실제로 넣은 금액을 돌려준다."""
    px = float(etf.get("close") or 0)
    code = str(etf.get("code"))
    if px <= 0 or amount <= 0:
        return 0.0
    pk = team.get("park") or {}
    if pk and str(pk.get("code")) != code:
        return 0.0                      # 다른 파킹 종목으로는 갈아타지 않는다(환매가 먼저)
    qty = int(amount // px)
    if qty <= 0:
        return 0.0
    cost = qty * px
    if cost > float(team.get("cash") or 0.0):
        return 0.0
    team["cash"] = float(team["cash"]) - cost
    old_qty = float(pk.get("qty") or 0)
    old_avg = float(pk.get("avg_price") or 0)
    new_qty = old_qty + qty
    avg = ((old_qty * old_avg) + cost) / new_qty if new_qty else px
    team["park"] = {"code": code, "name": etf.get("name"), "market": "KR",
                     "qty": new_qty, "avg_price": round(avg, 2), "last_price": px,
                     "entry_date": (pk.get("entry_date") or date)}
    team.setdefault("park_log", []).append(
        {"date": date, "side": "park_in", "code": code, "name": etf.get("name"),
         "qty": qty, "price": round(px, 2), "amount_krw": round(cost),
         "reason": "대기자금 CD금리 ETF 파킹"})
    return cost


def _paper_park_out(team: Dict[str, Any], need_krw: float, price: Dict[str, float],
                    date: str, reason: str) -> float:
    """매수 자금이 모자랄 때 파킹을 환매해 현금으로 만든다. 만든 현금을 돌려준다."""
    pk = team.get("park") or {}
    qty = float(pk.get("qty") or 0)
    if qty <= 0 or need_krw <= 0:
        return 0.0
    px = float(price.get(pk.get("code")) or pk.get("last_price") or pk.get("avg_price") or 0)
    if px <= 0:
        return 0.0
    sell_qty = int(min(qty, -(-need_krw // px)))      # 필요한 만큼만(올림)
    if sell_qty <= 0:
        return 0.0
    proceeds = sell_qty * px
    team["cash"] = float(team["cash"]) + proceeds
    left = qty - sell_qty
    avg = float(pk.get("avg_price") or px)
    pnl = (px - avg) * sell_qty
    team["park"] = ({"code": pk.get("code"), "name": pk.get("name"), "market": "KR",
                      "qty": left, "avg_price": round(avg, 2), "last_price": px,
                      "entry_date": pk.get("entry_date") or date} if left > 0 else None)
    team.setdefault("park_log", []).append(
        {"date": date, "side": "park_out", "code": pk.get("code"), "name": pk.get("name"),
         "qty": sell_qty, "price": round(px, 2), "amount_krw": round(proceeds),
         "pnl_krw": round(pnl), "reason": reason})
    team["park_realized"] = round(float(team.get("park_realized") or 0.0) + pnl)
    return proceeds


def _paper_buy(team: Dict[str, Any], cfg: Dict[str, Any], cand: Dict[str, Any],
               fx: float, date: str, slot: float, reason_prefix: str,
               price_override: Optional[float] = None) -> bool:
    s = cand["s"]
    price = price_override or s.get("close")
    market = s.get("market") or "KR"
    if not price:
        return False
    budget = min(slot, team["cash"])
    need = price * fx if market == "US" else price
    if budget < need:
        return False
    if market == "US":
        qty = round(budget / (price * fx), 3)
    else:
        qty = int(budget // price)
    if qty <= 0:
        return False
    amount = _paper_krw(qty, price, market, fx)
    if amount > team["cash"] + 1:
        return False
    team["cash"] -= amount
    team["positions"].append({
        "code": s.get("code"), "name": s.get("name"), "market": market,
        "qty": qty, "avg_price": float(price), "entry_fx": fx if market == "US" else None,
        "entry_date": date, "basis": cand.get("basis"), "score": cand.get("score")})
    team["trades"].append({"date": date, "side": "buy", "code": s.get("code"),
                           "name": s.get("name"), "market": market, "qty": qty,
                           "price": float(price), "fx": fx if market == "US" else None,
                           "amount_krw": round(amount), "reason": reason_prefix})
    return True


def _paper_sell(team: Dict[str, Any], pos: Dict[str, Any], price: float, fx: float,
                date: str, reason: str) -> None:
    market = pos.get("market") or "KR"
    amount = _paper_krw(pos["qty"], price, market, fx)
    cost = _paper_krw(pos["qty"], pos["avg_price"], market,
                      pos.get("entry_fx") or fx)
    pnl = amount - cost
    team["cash"] += amount
    team["realized"] += pnl
    if pnl >= 0:
        team["wins"] += 1
        team["gross_win"] += pnl
    else:
        team["losses"] += 1
        team["gross_loss"] += -pnl
    team["trades"].append({"date": date, "side": "sell", "code": pos.get("code"),
                           "name": pos.get("name"), "market": market, "qty": pos["qty"],
                           "price": float(price), "fx": fx if market == "US" else None,
                           "amount_krw": round(amount), "pnl_krw": round(pnl),
                           "ret_pct": round((price / pos["avg_price"] - 1) * 100, 2),
                           "reason": reason})
    team["positions"] = [p for p in team["positions"] if p.get("code") != pos.get("code")]


def update_paper_trading(prev: Optional[Dict[str, Any]], stocks: List[Dict[str, Any]],
                         indices: List[Dict[str, Any]], fx_rate: float,
                         today: str,
                         now_kst: Optional[dt.datetime] = None,
                         macro: Optional[Dict[str, Any]] = None,
                         reversal: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """이전 상태를 이어받아 오늘 확정 종가 기준으로 A~L 12팀의 매매·평가를 갱신한다.

    same bar_date → same result(멱등)이고, 장중에 생성 중인 봉은 매매하지 않는다.
    `macro`(매크로 국면 점수)가 방어(Risk-Off)면 신규 진입 기준 점수를 +3점 올린다(위험 관리).
    `reversal`(추세 전환 등급)이 경고(2단계 이상)이면 하락장 방어 팀(A·B)은 신규 매수를 멈춘다.
    이미 체결된 내역은 건드리지 않고, 앞으로의 진입 판단에만 적용한다.
    """
    pt: Dict[str, Any] = {}
    if isinstance(prev, dict) and isinstance(prev.get("teams"), dict):
        pt = json.loads(json.dumps(prev))
    if not pt.get("teams"):
        pt = {"teams": {k: _empty_team(k) for k in PAPER_TEAMS}}
    for k in PAPER_TEAMS:
        pt["teams"].setdefault(k, _empty_team(k))
        for f, v in _empty_team(k).items():
            pt["teams"][k].setdefault(f, v)

    # 🌐 매크로 국면 연동 — 방어 국면이면 신규 진입 기준을 +3점 올린다(기준이 0인 C팀은 그대로).
    macro_regime = str((macro or {}).get("regime") or "neutral")
    macro_adj = 3.0 if macro_regime == "defense" else 0.0
    pt["macro"] = {"regime": macro_regime,
                   "label": (macro or {}).get("regime_label") or "중립(Neutral)",
                   "score": (macro or {}).get("score"),
                   "entry_adj": macro_adj,
                   "note": ("매크로 국면이 방어(Risk-Off)일 때 진입 기준 점수가 있는 팀(A·B·D·E·F·H·I)의 "
                            "신규 진입 기준 점수를 "
                            "+3점 올립니다(C·G·J·K는 현금 비중으로 이미 방어적이라 그대로). "
                            "이미 체결된 매매에는 적용하지 않습니다.")}

    # K팀 저베타 점수용 — 한국 종목의 60거래일 코스피 베타를 매번 갱신해 종목에 싣는다(화면 계산도 같은 값 사용).
    kclose = _kospi_close_map(indices)
    for s in stocks:
        if (s.get("market") or "KR") == "KR":
            s["beta60"] = _paper_beta60(s, kclose, 60)

    by_code = {s.get("code"): s for s in stocks}
    c10map = {s.get("code"): (s.get("chart10") or {}) for s in stocks}
    primap = {s.get("code"): (s.get("priority") or {}) for s in stocks}
    price = {s.get("code"): s.get("close") for s in stocks}
    # 🏦 대기자금 파킹 종목(CD금리 ETF) — 시세가 수집되는 첫 종목. 없으면 파킹하지 않는다.
    park_etf = _paper_park_etf(stocks)
    bar_date: Dict[str, str] = {}
    for s in stocks:
        bd = _bar_date(s)
        if not bd:
            continue
        m = s.get("market") or "KR"
        if bd > bar_date.get(m, ""):
            bar_date[m] = bd
    # 시장별 일봉 날짜(최신순) — 최신 봉이 장중이면 그 앞의 확정 봉까지 거슬러 올라간다.
    market_days = _market_bar_dates(stocks)

    # 🛡 하락장·경고장 방어 판정 재료 — 지수 200일선 위치(시장별)와 추세 전환 등급.
    idx_above: Dict[str, Optional[bool]] = {}
    idx_gap: Dict[str, Optional[float]] = {}
    for i in (indices or []):
        if i.get("key"):
            idx_above[i.get("key")] = i.get("above_ma200")
            idx_gap[i.get("key")] = i.get("ma200_gap_pct")
    _grade = ((reversal or {}).get("grade") or {})
    trend_level = int(_grade.get("level") or 0)
    trend_label = str(_grade.get("label") or "")

    facts: List[str] = []
    for key, cfg in PAPER_TEAMS.items():
        team = pt["teams"][key]
        slot = PAPER_INITIAL * (1 - cfg["cash_floor"]) / cfg["max_pos"]
        base_min = float(cfg["min_score"] or 0)
        min_score = base_min + (macro_adj if base_min > 0 else 0.0)
        team["macro"] = {"regime": macro_regime, "label": pt["macro"]["label"],
                         "score": pt["macro"]["score"], "base_min_score": base_min,
                         "min_score": min_score, "adj": min_score - base_min}
        # 🛡 하락장·경고장 방어(A·B팀) — 지수 200일선 아래 또는 추세전환 경고(2단계 이상)이면 신규 매수 중단.
        defense = cfg.get("defense") is True
        dblocks: List[Dict[str, Any]] = list((team.get("defense") or {}).get("blocks") or []) if defense else []
        stopped: List[Dict[str, Any]] = []
        if defense:
            for t in team["trades"]:
                if t.get("side") == "sell" and str(t.get("reason") or "").startswith("손절"):
                    if not any(x.get("code") == t.get("code") for x in stopped):
                        stopped.append({"code": t.get("code"), "name": t.get("name"),
                                        "date": t.get("date"), "ret_pct": t.get("ret_pct")})
        # --- 0) 🕒 장중 실시간 매도(하이브리드) — 당일 봉이 아직 확정 전(장중)이면 최신 현재가로 익절·손절·트레일링만 본다.
        #    · 매도(익절·손절·트레일링): 장중 실시간 즉시 체결 / 신규 매수(진입): 장 마감 확정 봉에서만(아래 1).
        #    · 같은 봉 날짜에 산 종목은 장중에 팔지 않고, J팀(자산배분)은 익절·손절 자체가 없다.
        #    · 체결 날짜는 그 시장의 '진행 중인 봉 날짜'라서, 그날 확정 봉이 들어오면 같은 날 재진입 금지에 걸린다.
        if not cfg.get("hold"):
            for market in ("KR", "US"):
                days = market_days.get(market) or []
                if not days:
                    continue
                live_bd = days[0]                       # 가장 최근 봉(장중이면 오늘 · 마감 뒤면 확정 봉)
                if live_bd < PAPER_START or live_bd > PAPER_END:
                    continue
                if _bar_is_final(market, live_bd, now_kst):
                    continue                            # 확정 봉은 아래 확정 봉 판정에서 한 번만 처리한다
                trail = float(cfg.get("trail") or 0)
                trail_arm = float(cfg.get("trail_arm") or 0)
                for pos in list(team["positions"]):
                    if (pos.get("market") or "KR") != market:
                        continue
                    if str(pos.get("entry_date") or "") >= live_bd:
                        continue                        # 그 봉 종가에 산 종목 — 장중에 팔지 않는다
                    p = price.get(pos.get("code"))
                    if not p or not pos.get("avg_price"):
                        continue
                    ret = (p / pos["avg_price"] - 1) * 100
                    reason = None
                    if ret >= cfg["tp"] - 1e-9:
                        reason = f"익절 +{cfg['tp']:.0f}% 달성 ({ret:+.1f}%) · 장중 실시간"
                    elif ret <= -cfg["sl"] + 1e-9:
                        reason = f"손절 -{cfg['sl']:.0f}% 이탈 ({ret:+.1f}%) · 장중 실시간"
                    elif trail > 0:
                        # 트레일링은 장중에도 고점을 갱신한다(실제 트레일링 주문과 같은 동작).
                        peak = max(float(pos.get("peak_price") or pos["avg_price"]), p)
                        pos["peak_price"] = peak
                        peak_ret = (peak / pos["avg_price"] - 1) * 100
                        give_back = (p / peak - 1) * 100
                        if ret > 0 and peak_ret >= trail_arm - 1e-9 and give_back <= -trail + 1e-9:
                            reason = f"트레일링 익절 고점 대비 {give_back:+.1f}% ({ret:+.1f}%) · 장중 실시간"
                    if not reason:
                        continue
                    _paper_sell(team, pos, p, fx_rate, live_bd, reason)
                    facts.append(f"{cfg['name']} {pos['name']} 장중 매도 {ret:+.1f}%")
                    team.setdefault("intraday", []).append(
                        {"date": live_bd, "code": pos.get("code"), "name": pos.get("name"),
                         "market": market, "price": round(float(p), 2), "ret_pct": round(ret, 2),
                         "reason": reason})
                    team["intraday"] = team["intraday"][-12:]
        # --- 1) 새 확정 종가가 들어온 시장만 판정(같은 종가로 두 번 체결 방지)
        for market in ("KR", "US"):
            last = str(team["last_bar"].get(market) or "")
            # 아직 처리하지 않은 봉 중 '확정된' 가장 최근 봉. 수집이 마감 전에 돌아 장중 봉만 있던 날을
            # 다음 수집에서 따라잡는다(장중 봉으로 체결하지 않는 원칙은 그대로).
            bd = next((d for d in (market_days.get(market) or [])
                       if d > last and _bar_is_final(market, d, now_kst)), None)
            if not bd:
                continue
            if bd < PAPER_START or bd > PAPER_END:
                team["last_bar"][market] = bd
                continue
            # 그 봉의 종가로만 체결한다(수집 시각이 마감 뒤여도 장중가로 사지 않도록).
            px = {sl.get("code"): (_close_on(sl, bd) or price.get(sl.get("code")))
                  for sl in stocks if (sl.get("market") or "KR") == market}
            # 익절·손절
            trail = float(cfg.get("trail") or 0)
            trail_arm = float(cfg.get("trail_arm") or 0)
            for pos in list(team["positions"]):
                if (pos.get("market") or "KR") != market:
                    continue
                p = px.get(pos.get("code"))
                if not p:
                    continue
                ret = (p / pos["avg_price"] - 1) * 100
                if cfg.get("hold"):
                    # 자산배분형(J팀)은 익절·손절 없이 월말까지 보유한다.
                    continue
                # 임계값 경계(예: 정확히 -7.00%)에서 부동소수 오차로 놓치지 않게 아주 작은 여유를 둔다
                if ret >= cfg["tp"] - 1e-9:
                    _paper_sell(team, pos, p, fx_rate, bd, f"익절 +{cfg['tp']:.0f}% 달성 ({ret:+.1f}%)")
                    facts.append(f"{cfg['name']} {pos['name']} 익절 {ret:+.1f}%")
                elif ret <= -cfg["sl"] + 1e-9:
                    _paper_sell(team, pos, p, fx_rate, bd, f"손절 -{cfg['sl']:.0f}% 이탈 ({ret:+.1f}%)")
                    facts.append(f"{cfg['name']} {pos['name']} 손절 {ret:+.1f}%")
                elif trail > 0:
                    # 트레일링 익절(확정봉에서만 고점을 갱신) — 고점 대비 trail% 밀리면 익절
                    peak = max(float(pos.get("peak_price") or pos["avg_price"]), p)
                    pos["peak_price"] = peak
                    peak_ret = (peak / pos["avg_price"] - 1) * 100
                    give_back = (p / peak - 1) * 100
                    if ret > 0 and peak_ret >= trail_arm - 1e-9 and give_back <= -trail + 1e-9:
                        _paper_sell(team, pos, p, fx_rate, bd,
                                    f"트레일링 익절 고점 대비 {give_back:+.1f}% ({ret:+.1f}%)")
                        facts.append(f"{cfg['name']} {pos['name']} 트레일링 익절 {ret:+.1f}%")
            # 신규 매수
            free = cfg["max_pos"] - len(team["positions"])
            if not team["day1_done"]:
                free = min(free, cfg["day1"] - len(team["positions"]))
            # 🛡 하락장·경고장 방어(A·B): 위험 국면이면 이 시장의 신규 매수를 멈추고 현금을 지킨다.
            risk: List[str] = []
            if defense:
                mname = "코스피" if market == "KR" else "S&P 500"
                mkey = "KOSPI" if market == "KR" else "SP500"
                above = idx_above.get(mkey)
                if above is False:
                    gap = idx_gap.get(mkey)
                    risk.append(mname + " 200일선 아래" +
                                (f"({gap:+.1f}%)" if isinstance(gap, (int, float)) else ""))
                if trend_level >= 2:
                    risk.append(f"추세전환 {trend_label or '경고'} {trend_level}단계")
                if risk and free > 0 and not any(b.get("date") == bd and b.get("market") == market
                                                 for b in dblocks):
                    dblocks.append({"date": bd, "market": market, "reasons": risk})
                    facts.append(f"{cfg['name']} 신규 매수 중단(현금 대기) — " + " · ".join(risk))
            if free > 0 and not risk:
                held = {p.get("code") for p in team["positions"]}
                # 같은 날 판 종목은 그날 다시 사지 않는다(익절·손절 직후 되사기 방지)
                held |= {t.get("code") for t in team["trades"]
                         if t.get("side") == "sell" and t.get("date") == bd}
                if defense:
                    # 손절된 종목은 이 파일럿 기간 동안 재진입하지 않는다(약세장 추격 손절 방지).
                    held |= {x.get("code") for x in stopped}
                cands = _paper_candidates(key, stocks, held, c10map, primap)
                # 새 종가가 들어온 시장의 종목만 신규 매수한다(다른 시장 종목은 그 시장 종가가 확정될 때 산다).
                # 장중 수집이 그 시장의 장중 현재가로 다른 시장 종목을 사지 않도록 하는 가드.
                cands = [c for c in cands
                         if ((c.get("s") or {}).get("market") or "KR") == market]
                def _strict(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
                    """팀 기준을 만족하는 후보(차트 점수 기준 + B팀은 우선순위 기준)."""
                    sel = [c for c in items if c["score"] >= min_score] if min_score else list(items)
                    if key == "B":
                        sel = [c for c in sel if (c.get("priority") or 0) >= 50]
                    return sel
                if not team["day1_done"]:
                    # 1일 차: 기준 후보로 먼저 채우고, 3종목이 안 되면 기준에 가까운(-5점) 후보로 보충
                    picked = _strict(cands)[:free]
                    need_n = min(3, cfg["day1"])
                    if len(picked) < need_n and min_score:
                        near = [c for c in cands if c not in picked and c["score"] >= min_score - 5
                                and (key != "B" or (c.get("priority") or 0) >= 45)]
                        picked += near[:need_n - len(picked)]
                    if len(picked) < need_n:
                        rest = [c for c in cands if c not in picked and c["score"] >= 45]
                        picked += rest[:need_n - len(picked)]
                else:
                    picked = _strict(cands)[:free]
                picked = picked[:free]
                # 🛡 경고(2단계) 국면 현금 가드 — 총 평가액의 40% 이상을 '즉시 쓸 수 있는 돈'으로 남긴다.
                #    그 방어자금은 무이자 현금이 아니라 CD금리 ETF 파킹으로 굴린다(_paper_cash_equiv = 현금 + 파킹).
                #    이미 보유한 종목은 강제 청산하지 않고, 하한을 지킬 수 없는 신규 매수만 보류한다.
                alert_on = trend_level >= 2 and not cfg.get("hold")
                equity_now = _paper_cash_equiv(team, price) + sum(
                    _paper_krw(p["qty"], px.get(p.get("code")) or price.get(p.get("code")) or p["avg_price"],
                               p.get("market") or "KR", fx_rate)
                    for p in team["positions"])
                guard_min = equity_now * PAPER_ALERT_CASH_PCT if alert_on else 0.0
                guard_hit = False
                for c in picked:
                    slot_krw = float(c.get("slot_krw") or slot)
                    # 현금 가드가 막는 매수는 파킹을 건드리지 않는다(환매→보류→재파킹 왕복 방지).
                    if guard_min and (_paper_cash_equiv(team, price) - slot_krw) < guard_min:
                        guard_hit = True
                        continue
                    # 살 돈이 모자라면 파킹(CD금리 ETF)을 환매해 현금으로 만든다.
                    if team["cash"] < slot_krw:
                        got = _paper_park_out(team, slot_krw - float(team["cash"]), price, bd,
                                              "매수 자금 — CD금리 ETF 환매")
                        if got:
                            facts.append(f"{cfg['name']} 대기자금 파킹 환매 {round(got):,}원")
                    if team["cash"] < slot_krw * 0.2:
                        break
                    first_day = not team["day1_done"]
                    why = ("1일 차 초기 분산 매수" if first_day else "신호 매수") + " · " + str(c.get("basis") or "")
                    if _paper_buy(team, cfg, c, fx_rate, bd, slot_krw, why, px.get(c["s"].get("code"))):
                        facts.append(f"{cfg['name']} {c['s']['name']} 매수")
                if guard_hit:
                    facts.append(f"{cfg['name']} 신규 매수 보류 — 추세전환 {trend_label or '경고'} "
                                 f"{trend_level}단계 현금(파킹 포함) {int(PAPER_ALERT_CASH_PCT * 100)}% 하한")
            team["last_bar"][market] = bd
        # 💰 배당 인컴 적립(L팀) — 연 배당수익률/252 을 새 거래일 수만큼 현금에 더한다.
        #    같은 봉 날짜로 다시 돌아도 두 번 적립하지 않는다(div_through 로 날짜를 기억).
        if cfg.get("dividend"):
            cur_bar = bar_date.get("KR") or ""
            last_div = str(team.get("div_through") or "")
            if cur_bar and cur_bar > last_div and _bar_is_final("KR", cur_bar, now_kst):
                bars = sorted(d for d in (market_days.get("KR") or []) if d > last_div)
                acc = 0.0
                rows: List[Dict[str, Any]] = []
                max_days = 0
                for p in team["positions"]:
                    if (p.get("market") or "KR") != "KR":
                        continue                    # 배당락 기준일·세금이 다른 미국분은 이번 파일럿에서 제외
                    st0 = by_code.get(p.get("code")) or {}
                    dy = st0.get("div_yield")
                    if not isinstance(dy, (int, float)) or dy <= 0:
                        continue
                    start = max(last_div, str(p.get("entry_date") or ""))
                    days_p = len([d for d in bars if d > start])   # 보유하기 시작한 뒤의 거래일만
                    if days_p <= 0:
                        continue                    # 오늘 산 종목은 다음 거래일부터 적립
                    val = _paper_krw(p["qty"], price.get(p.get("code")) or p["avg_price"],
                                     "KR", fx_rate)
                    amt = val * (dy / 100.0) / 252.0 * days_p
                    if amt <= 0:
                        continue
                    acc += amt
                    max_days = max(max_days, days_p)
                    rows.append({"code": p.get("code"), "name": p.get("name"),
                                 "div_yield": round(dy, 2), "amount_krw": round(amt)})
                if acc > 0:
                    team["cash"] = float(team["cash"]) + acc
                    team["dividend_income"] = round(float(team.get("dividend_income") or 0.0) + acc)
                    team.setdefault("div_log", []).append(
                        {"date": cur_bar, "days": max_days, "amount_krw": round(acc), "items": rows})
                    team["div_log"] = team["div_log"][-30:]
                    facts.append(f"{cfg['name']} 배당 인컴 {round(acc):,}원 적립({max_days}일치)")
                team["div_through"] = cur_bar
        # 🏦 남는 대기자금을 CD금리 ETF에 파킹 — 무이자 현금으로 두지 않는다(자산배분형 J팀은 자체 배분표 유지).
        if park_etf and not cfg.get("hold"):
            eq_park = _paper_cash_equiv(team, price) + sum(
                _paper_krw(p["qty"], price.get(p.get("code")) or p["avg_price"],
                           p.get("market") or "KR", fx_rate)
                for p in team["positions"])
            spare = float(team["cash"]) - PAPER_PARK_BUFFER_KRW
            if spare >= max(PAPER_PARK_MIN_KRW, eq_park * PAPER_PARK_TOL_PCT / 100.0):
                eta = _paper_park_in(team, park_etf, spare, bar_date.get("KR") or today)
                if eta:
                    facts.append(f"{cfg['name']} 대기자금 {round(eta):,}원 → {park_etf.get('name')} 파킹")
        team["day1_done"] = team["day1_done"] or bool(team["positions"] or team["trades"])
        if defense:
            # 화면에 한 줄로 보일 방어 상태(현재 지수·등급 기준 — 새 봉이 없어도 매번 계산한다)
            now_risk: Dict[str, List[str]] = {}
            for m in ("KR", "US"):
                mname = "코스피" if m == "KR" else "S&P 500"
                mkey = "KOSPI" if m == "KR" else "SP500"
                rs: List[str] = []
                if idx_above.get(mkey) is False:
                    gap = idx_gap.get(mkey)
                    rs.append(mname + " 200일선 아래" +
                              (f"({gap:+.1f}%)" if isinstance(gap, (int, float)) else ""))
                if trend_level >= 2:
                    rs.append(f"추세전환 {trend_label or '경고'} {trend_level}단계")
                now_risk[m] = rs
            all_reasons = list(dict.fromkeys([r for rs in now_risk.values() for r in rs]))
            team["defense"] = {
                "on": bool(all_reasons),
                "trend_level": trend_level, "trend_label": trend_label,
                "markets": {m: {"above_ma200": idx_above.get("KOSPI" if m == "KR" else "SP500"),
                                "gap_pct": idx_gap.get("KOSPI" if m == "KR" else "SP500"),
                                "blocked": bool(now_risk[m]), "reasons": now_risk[m]}
                             for m in ("KR", "US")},
                "blocks": dblocks[-12:],
                "stopped": stopped,
                "rule": ("추세전환 경고(2단계 이상)이거나 해당 시장 지수가 200일선 아래이면 신규 매수를 "
                         "중단하고 현금을 지킵니다. 손절된 종목은 파일럿 기간 동안 재진입하지 않습니다."),
                "line": (("🛡 하락장 방어 가동 — 신규 매수 중단(" + " · ".join(all_reasons) +
                          ") · 손절 종목 재진입 금지 · 현금 대기")
                         if all_reasons else
                         "🛡 방어 대기 — 신규 매수 가능(지수 200일선 위 · 추세전환 주의 이하)"),
            }

        # --- 2) 오늘 평가 스냅샷(같은 날짜는 덮어쓴다)
        snap = bar_date.get("KR") or bar_date.get("US") or today
        snap = max([snap, str((team["daily"][-1] or {}).get("date") or "")]) if team["daily"] else snap
        # 시가평가 기준 — 보유 미국 종목은 **현재 환율**(fx_rate)로 원화 환산한다.
        #   (entry_fx 는 매수 원가에만 쓴다. 예전에는 자산 스냅샷·통계만 entry_fx 로 환산해
        #    보유 행의 value_krw·unrealized(현재 환율)와 금액이 어긋났다 — 2026-12-22 정비.)
        equity = (_paper_cash_equiv(team, price) + sum(
            _paper_krw(p["qty"], price.get(p["code"]) or p["avg_price"],
                       p.get("market") or "KR", fx_rate)
            for p in team["positions"]))
        row = {"date": snap, "equity": round(equity), "cash": round(team["cash"]),
               "positions": len(team["positions"]),
               "return_pct": round((equity / PAPER_INITIAL - 1) * 100, 2)}
        if team["daily"] and team["daily"][-1].get("date") == snap:
            team["daily"][-1] = row
        else:
            team["daily"].append(row)

    # --- 3) 벤치마크(코스피) 수익률
    bench = {"name": "코스피", "start_date": PAPER_START, "start_close": None,
             "now_close": None, "return_pct": None}
    kospi = next((x for x in indices if x.get("key") == "KOSPI"), None)
    if kospi:
        candles = kospi.get("candles") or {}
        times, closes = candles.get("time") or [], candles.get("close") or []
        start_close = None
        for i, t in enumerate(times):
            d = dt.datetime.fromtimestamp(t, dt.timezone.utc).astimezone().date().isoformat()
            if d <= PAPER_START:
                start_close = closes[i]
        if start_close and closes:
            bench.update({"start_close": start_close, "now_close": closes[-1],
                          "return_pct": round((closes[-1] / start_close - 1) * 100, 2)})

    # --- 4) 팀별 성과 지표
    for key, cfg in PAPER_TEAMS.items():
        team = pt["teams"][key]
        equity = (_paper_cash_equiv(team, price) + sum(
            _paper_krw(p["qty"], price.get(p["code"]) or p["avg_price"],
                       p.get("market") or "KR", fx_rate)
            for p in team["positions"]))
        unreal = 0.0
        for p in team["positions"]:
            cur = price.get(p.get("code")) or p["avg_price"]
            unreal += (_paper_krw(p["qty"], cur, p.get("market") or "KR", fx_rate) -
                       _paper_krw(p["qty"], p["avg_price"], p.get("market") or "KR",
                                  p.get("entry_fx") or fx_rate))
            cur_krw = _paper_krw(p["qty"], cur, p.get("market") or "KR", fx_rate)
            p.update({"current": cur,
                      "ret_pct": round((cur / p["avg_price"] - 1) * 100, 2),
                      "value_krw": round(cur_krw),
                      "pnl_krw": round(cur_krw - _paper_krw(p["qty"], p["avg_price"],
                                                            p.get("market") or "KR",
                                                            p.get("entry_fx") or fx_rate))})
        # 일별 자산 곡선(초기 원금 → 오늘)
        curve = [PAPER_INITIAL] + [d.get("equity") or PAPER_INITIAL for d in team["daily"]]
        peak = curve[0]
        mdd = 0.0
        for v in curve:
            peak = max(peak, v)
            if peak:
                mdd = min(mdd, (v / peak - 1) * 100)
        closed = team["wins"] + team["losses"]
        ret_pct = (equity / PAPER_INITIAL - 1) * 100
        park_val = _paper_park_value(team, price)
        team["stats"] = {
            "equity": round(equity), "cash": round(team["cash"]),
            "park_value": round(park_val), "cash_equiv": round(float(team["cash"]) + park_val),
            "park_pct": round(park_val / equity * 100, 1) if equity else 0.0,
            "park_realized": round(float(team.get("park_realized") or 0.0)),
            "dividend_income": round(float(team.get("dividend_income") or 0.0)),
            "return_pct": round(ret_pct, 2),
            "realized": round(team["realized"]), "unrealized": round(unreal),
            "total_pnl": round(team["realized"] + unreal),
            "win_rate": round(team["wins"] / closed * 100, 1) if closed else None,
            "wins": team["wins"], "losses": team["losses"], "closed": closed,
            "profit_factor": (round(team["gross_win"] / team["gross_loss"], 2)
                              if team["gross_loss"] > 0 else (None if not team["gross_win"] else 9.99)),
            "mdd": round(mdd, 2),
            "trades": sum(1 for t in team["trades"] if t["side"] == "sell"),
            "orders": len(team["trades"]),
            "positions": len(team["positions"]),
            # 투자 비중 = 주식·ETF(신호 매수분)만. 파킹(CD금리 ETF)은 현금성으로 본다.
            "invested_pct": (round((equity - float(team["cash"]) - park_val) / equity * 100, 1)
                             if equity else 0),
            "excess_vs_kospi": (round(ret_pct - bench["return_pct"], 2)
                                if bench.get("return_pct") is not None else None),
            "curve": [round(v) for v in curve],
        }
        # 🛡 경고 국면 현금 가드 상태(화면 한 줄) — 경고(2단계 이상)이고 자산배분형이 아니면 켜진다.
        g_on = trend_level >= 2 and not cfg.get("hold")
        team["cash_guard"] = {
            "on": g_on, "trend_level": trend_level, "trend_label": trend_label,
            "min_cash_pct": int(PAPER_ALERT_CASH_PCT * 100),
            "invested_cap_pct": int(round((1 - PAPER_ALERT_CASH_PCT) * 100)),
            # 현금 비중은 파킹(CD금리 ETF)까지 포함한 '즉시 쓸 수 있는 돈' 기준으로 보여 준다.
            "cash_pct": (round((float(team["cash"]) + _paper_park_value(team, price)) / equity * 100, 1)
                         if equity else 0.0),
            "rule": ("추세전환 경고(2단계 이상)일 때 총 평가액의 "
                     f"{int(PAPER_ALERT_CASH_PCT * 100)}% 이상을 현금으로 유지합니다"
                     "(최대 투자 비중 "
                     f"{int(round((1 - PAPER_ALERT_CASH_PCT) * 100))}%). 이미 보유한 종목은 강제 청산하지 않고, "
                     "현금 하한을 깨는 신규 매수만 보류합니다(J팀 자산배분은 배분표 유지를 위해 제외)."),
            "line": _paper_guard_line(g_on, trend_level, trend_label,
                                      (round((float(team["cash"]) + _paper_park_value(team, price))
                                             / equity * 100, 1) if equity else 0.0),),
        }
        pk = team.get("park") or {}
        team["park"] = ({
            "code": pk.get("code"), "name": pk.get("name"), "qty": pk.get("qty"),
            "avg_price": pk.get("avg_price"), "current": price.get(pk.get("code")) or pk.get("last_price"),
            "value_krw": round(park_val),
            "ret_pct": (round((float(price.get(pk.get("code")) or pk.get("last_price") or 0)
                               / float(pk.get("avg_price") or 1) - 1) * 100, 2)
                        if pk.get("avg_price") else None),
            "entry_date": pk.get("entry_date"),
        } if pk.get("qty") else None)
        team["park_log"] = (team.get("park_log") or [])[-20:]
        team.update({"name": cfg["name"], "emoji": cfg["emoji"], "style": cfg["style"],
                     "desc": cfg["desc"], "rule": cfg["note"],
                     "max_pos": cfg["max_pos"], "tp": cfg["tp"], "sl": cfg["sl"],
                     "chart_weights": dict(cfg["chart_weights"]),
                     "weight_focus": cfg.get("weight_focus"),
                     "weights_top": _team_top_weights(cfg["chart_weights"], 3),
                     "defense_rule": bool(cfg.get("defense")),
                     "defense": team.get("defense") if cfg.get("defense") else None,
                     "hold": bool(cfg.get("hold")),
                     "dividend_income": round(float(team.get("dividend_income") or 0.0)),
                     "div_log": (team.get("div_log") or [])[-6:],
                     "dividend_rule": bool(cfg.get("dividend")),
                     "park": team.get("park"),
                     "strategy": next((k for k in ("c7", "value", "lowbeta", "dividend", "vcp",
                                                   "supply") if cfg.get(k)),
                                      ("asset_alloc" if cfg.get("hold") else "chart"))})

    ranking = sorted(PAPER_TEAMS.keys(),
                     key=lambda k: pt["teams"][k]["stats"]["equity"], reverse=True)
    for i, k in enumerate(ranking):
        pt["teams"][k]["stats"]["rank"] = i + 1

    pt.update({
        "period": {"start": PAPER_START, "end": PAPER_END,
                   "label": "2026.12.01 ~ 12.31 · 1개월 파일럿 (A~L 12팀)",
                   "note": ("평일 30분 수집 — 매도는 장중 실시간 즉시, 신규 매수는 그 시장의 새 확정 종가")},
        "initial_capital": PAPER_INITIAL,
        "fx": {"usdkrw": fx_rate, "asof": today},
        "benchmark": bench,
        "ranking": ranking,
        "defense_note": ("A·B팀은 추세전환 경고(2단계 이상)이거나 해당 시장 지수가 200일선 아래이면 "
                         "신규 매수를 중단하고 현금으로 대기하며, 손절된 종목은 재진입하지 않습니다."),
        "cash_guard": {"on": trend_level >= 2, "trend_level": trend_level, "trend_label": trend_label,
                       "min_cash_pct": int(PAPER_ALERT_CASH_PCT * 100),
                       "invested_cap_pct": int(round((1 - PAPER_ALERT_CASH_PCT) * 100)),
                       "rule": ("추세전환 등급이 경고(2단계 이상)일 때 모든 팀(J 자산배분 제외)은 신규 매수 시 "
                                "총 평가액 대비 현금 "
                                f"{int(PAPER_ALERT_CASH_PCT * 100)}% 이상(투자 "
                                f"{int(round((1 - PAPER_ALERT_CASH_PCT) * 100))}% 이내)을 유지합니다. "
                                "보유 종목은 강제로 팔지 않고, 현금 하한을 깨는 신규 매수만 보류합니다.")},
        "updated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "bar_dates": bar_date,
        "today_fills": facts,
        "fill_mode": {"sells": "intraday", "buys": "close",
                      "label": ("매도(익절·손절·트레일링): 장중 실시간 즉시 체결 · "
                                "신규 매수: 장 마감 확정 종가 진입")},
        "note": ("매도(익절·손절·트레일링): 장중 실시간 즉시 체결 · 신규 매수: 장 마감 확정 종가 진입. "
                 "실제 주문이 아닌 가상 모의투자이며, 미국 종목은 수집한 원/달러 환율로 원화 환산합니다."),
    })
    return pt


# --------------------------------------------------------------------------------------
# 13대 차트 기법별 실제 수익 연관성 · 데이터 기반 추천 가중치 (factor_analysis)
#   · 유니버스 종목의 일봉에서 5봉 간격으로 표본을 뽑아, 그 시점의 기법 점수와
#     향후 10영업일 수익률의 관계를 본다(피어슨 상관 · 상위 30% 평균수익 · 승률).
#   · 양의 상관이 큰 기법에 가중치를 더 실은 추천 가중치(합 100)를 만든다.
#   · 이 가중치는 종목 발굴·보유종목 탭이 기본으로 쓰고, 모의투자 우승 가중치가 확정되기
#     전까지의 '데이터 기반 기준'으로도 함께 보여 준다.
# --------------------------------------------------------------------------------------

def _pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    n = len(xs)
    if n < 30:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / (sxx * syy) ** 0.5


def _largest_remainder(shares: Dict[str, float], total: int = 100) -> Dict[str, int]:
    """비율(dict)을 합계 total 인 정수로 바꾼다(최대잔여법)."""
    keys = list(shares.keys())
    s = sum(max(0.0, shares[k]) for k in keys)
    if s <= 0:
        base = total // max(1, len(keys))
        return {k: base for k in keys}
    raw = {k: max(0.0, shares[k]) / s * total for k in keys}
    out = {k: int(raw[k]) for k in keys}
    rest = total - sum(out.values())
    for k in sorted(keys, key=lambda x: (-(raw[x] - int(raw[x])), x))[:max(0, rest)]:
        out[k] += 1
    return out


def factor_analysis(stocks: List[Dict[str, Any]], horizon: int = 10,
                    step: int = 5, min_bars: int = 120, warmup: int = 60) -> Dict[str, Any]:
    """13대 기법 점수 × 향후 10영업일 수익률의 표본을 모아 기법별 성과 연관성을 낸다."""
    techs = list(CHART10_KEYS)
    vals: Dict[str, List[float]] = {k: [] for k in techs}
    fwds: List[float] = []
    used = 0
    for s in stocks:
        cd = s.get("candles") or {}
        closes = cd.get("close") or []
        n = len(closes)
        if n < max(min_bars, warmup + horizon + 20):
            continue
        try:
            rows = [{"t": cd["time"][i], "o": cd["open"][i], "h": cd["high"][i],
                     "l": cd["low"][i], "c": cd["close"][i], "v": cd["volume"][i]}
                    for i in range(n)]
        except (KeyError, IndexError, TypeError):
            continue
        try:
            a = chart10_series(rows)
        except Exception:                       # noqa: BLE001 — 한 종목 실패는 전체를 막지 않는다
            continue
        took = False
        for i in range(warmup, n - horizon, step):
            p0 = closes[i]
            p1 = closes[i + horizon]
            if not p0 or not p1:
                continue
            fwd = (p1 / p0 - 1) * 100
            if abs(fwd) > 300:                  # 액면분할·데이터 오류 같은 극단값은 뺀다
                continue
            fwds.append(fwd)
            for k in techs:
                vals[k].append(float(a[k][i]))
            took = True
        if took:
            used += 1

    items: List[Dict[str, Any]] = []
    for k in techs:
        xs = vals[k]
        corr = _pearson(xs, fwds) if xs else None
        top_ret = None
        win = None
        if xs:
            order = sorted(range(len(xs)), key=lambda i: -xs[i])
            take = max(1, int(len(order) * 0.3))
            sel = order[:take]
            rs = [fwds[i] for i in sel]
            top_ret = sum(rs) / len(rs)
            win = sum(1 for r in rs if r > 0) / len(rs) * 100
        items.append({"key": k, "name": CHART10_NAME.get(k, k),
                      "weight_std": CHART10_WEIGHT.get(k, 0),
                      "corr_10d": None if corr is None else round(corr, 3),
                      "top_ret_10d": None if top_ret is None else round(top_ret, 2),
                      "win_rate_10d": None if win is None else round(win, 1),
                      "avg_score": round(sum(xs) / len(xs), 1) if xs else None,
                      "samples": len(xs)})

    # 추천 가중치 — 양의 상관(55%) · 상위 30% 평균수익(30%) · 상위 30% 승률(15%)을 정규화해 배분
    def _norm(key: str) -> Dict[str, float]:
        raw = {it["key"]: (it.get(key) if isinstance(it.get(key), (int, float)) else 0.0)
               for it in items}
        raw = {k: max(0.0, v - (50.0 if key == "win_rate_10d" else 0.0)) for k, v in raw.items()}
        mx = max(raw.values()) if raw else 0.0
        if mx <= 0:
            return {k: 1.0 / len(raw) for k in raw} if raw else {}
        return {k: v / mx for k, v in raw.items()}

    nc, nr, nw = _norm("corr_10d"), _norm("top_ret_10d"), _norm("win_rate_10d")
    combined = {k: 0.55 * nc.get(k, 0) + 0.30 * nr.get(k, 0) + 0.15 * nw.get(k, 0) for k in techs}
    # 모든 기법에 최소 1%는 준다(가중치 0 인 기법이 기준 비교에서 사라지지 않게)
    shares = {k: 1.0 + 86.0 * combined[k] for k in techs}
    empirical = _largest_remainder(shares, 100)
    # 표본 잡음으로 한 기법에 몰리지 않도록 표준 가중치와 6:4로 섞고 상한 22%·하한 1%를 둔다.
    blend: Dict[str, float] = {}
    for k in techs:
        blend[k] = 0.6 * empirical[k] + 0.4 * CHART10_WEIGHT.get(k, 0)
    for _ in range(3):
        tot = sum(blend.values())
        if tot <= 0:
            break
        blend = {k: v * 100.0 / tot for k, v in blend.items()}
        if max(blend.values()) <= 22.0:
            break
        blend = {k: min(22.0, v) for k, v in blend.items()}
    rec = _largest_remainder({k: max(1.0, v) for k, v in blend.items()}, 100)

    ranked = sorted([it for it in items if it.get("corr_10d") is not None],
                    key=lambda it: -it["corr_10d"])
    return {
        "method": ("유니버스 종목의 일봉에서 5봉 간격으로 표본을 뽑아, 각 시점의 13대 기법 점수와 "
                   "그 시점 이후 10영업일 수익률의 피어슨 상관계수를 계산했습니다. "
                   "상위 30% 평균수익·승률은 기법 점수가 높은 상위 30% 표본의 평균입니다."),
        "horizon_days": horizon, "sample_step": step, "warmup_bars": warmup,
        "stocks": used, "samples": len(fwds),
        "asof": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
        "recommended_weights": rec,
        "empirical_weights": empirical,
        "blend": {"empirical": 0.6, "standard": 0.4, "cap": 22,
                   "note": "표본 잡음으로 한 기법에 몰리지 않게 실증 배분 60% + 표준 가중치 40%로 섞고 상한 22%"},
        "top_corr": [it["key"] for it in ranked[:3]],
        "note": ("추천 가중치는 13대 기법 중 향후 10일 수익률과의 연관성이 큰 기법에 가중치를 더 실은 "
                 "데이터 기반 값입니다(합계 100%). 과거 표본의 통계라 미래 수익을 보장하지 않으며, "
                 "모의투자 우승 가중치가 확정되기 전까지 종목 발굴·보유종목 진단의 기본 기준으로 씁니다."),
    }


def opt_chart_block(s: Dict[str, Any], weights: Dict[str, int]) -> Optional[Dict[str, Any]]:
    """추천(최적) 가중치로 다시 계산한 종목의 차트 점수 — 표준 점수와 함께 보여 준다."""
    items = (s.get("chart10") or {}).get("items") or []
    if not items:
        return None
    by = {it.get("key"): it.get("score") for it in items}
    wsum = sum(v for k, v in weights.items() if by.get(k) is not None)
    if not wsum:
        return None
    total = sum(float(by[k]) * v for k, v in weights.items() if by.get(k) is not None) / wsum
    std = (s.get("chart10") or {}).get("score")
    return {"score": round(total, 1), "kind": chart10_kind(total),
            "std": std, "diff": (round(total - std, 1) if isinstance(std, (int, float)) else None),
            "weights": "recommended"}


def collect_companies(stocks: List[Dict[str, Any]],
                      report_codes: Optional[set] = None) -> Dict[str, Any]:
    """기업분석 탭용 리포트 데이터(국내 상장사 중심). 수집 실패 항목은 비우고 한계를 남긴다.

    ETF 는 기업이 아니므로 이 리포트에서 제외한다(자산 구성은 ETF 탭·차트에서 본다).
    """
    reports: List[Dict[str, Any]] = []
    for s in stocks:
        if (s.get("asset_type") or "STOCK") == "ETF":
            continue
        code = s.get("code")
        if report_codes is not None and s.get("market") == "KR" and code not in report_codes:
            continue          # 유니버스가 350종목으로 늘어 리포트는 시총 상위만 만든다
        kr = s.get("market") == "KR"
        rep: Dict[str, Any] = {
            "code": code, "name": s.get("name"), "market": s.get("market"),
            "krx": s.get("krx") or ("KOSPI" if str(s.get("ticker") or "").endswith(".KS") else
                                     ("KOSDAQ" if str(s.get("ticker") or "").endswith(".KQ") else None)),
            "sector": s.get("sector"), "currency": "KRW" if kr else "USD",
            "price": s.get("close"), "change_pct": s.get("change_pct"),
            "market_cap": s.get("market_cap"), "per": s.get("per"), "pbr": s.get("pbr"),
            "div_yield": s.get("div_yield"), "eps": s.get("eps"), "bps": s.get("bps"),
            "high52": s.get("high52"), "low52": s.get("low52"),
            "biz_no": None,
            "biz_no_note": ("사업자등록번호를 확인하지 못했습니다 — DART 사업보고서 표지에서 확인"
                            if kr else "미국 법인 — 사업자등록번호 해당 없음(SEC EDGAR 참고)"),
            "asof": s.get("asof"),
            "links": {
                "dart": ("https://dart.fss.or.kr/dsab007/main.do?option=corp&textCrpNm="
                         + urllib.parse.quote(s.get("name") or "")) if kr else None,
                "naver": (f"https://finance.naver.com/item/main.naver?code={code}" if kr
                          else f"https://m.stock.naver.com/worldstock/stock/{code}/total"),
                "naver_disclosure": (f"https://finance.naver.com/item/news_notice.naver?code={code}" if kr else None),
                "sec": None if kr else f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={code}&type=10-K",
            },
        }
        if kr:
            dart = PRE["dart"].get(code) or {"biz_no": None, "corp_code": None}
            if dart.get("biz_no"):
                rep["biz_no"] = dart["biz_no"]
                rep["biz_no_note"] = "금융감독원 DART 기업개황 기준 (" + dart["biz_no"] + ")"
            if dart.get("corp_code"):
                rep["dart_corp_code"] = dart["corp_code"]
            if DART_API_KEY and rep.get("dart_corp_code"):
                api = dart_api_company(DART_API_KEY, rep["dart_corp_code"])
                discs = dart_api_disclosures(DART_API_KEY, rep["dart_corp_code"])
                rep["dart_api"] = {"profile": api.get("profile"), "error": api.get("error"),
                                   "disclosures": discs, "key_source": "DART OpenAPI(인증키)"}
                prof = api.get("profile") or {}
                if prof.get("사업자등록번호") and not rep.get("biz_no"):
                    rep["biz_no"] = prof["사업자등록번호"]
                    rep["biz_no_note"] = "DART OpenAPI 기업개황 기준 (" + prof["사업자등록번호"] + ")"
                log(f"DART OpenAPI {rep['name']} 프로필 {'O' if prof else 'X'} / 공시 {len(discs)}건")
        fin_annual, fin_quarter = PRE["finance"].get(code, (None, None))
        if kr:
            if fin_annual:
                act = [p for p in fin_annual["periods"] if not p["consensus"]]
                rep["financials"] = {"annual": act[-3:], "quarter": (fin_quarter or {}).get("periods", [])[-2:],
                                     "unit": "억원", "currency": "KRW"}
                roe_vals = [p.get("roe") for p in act if p.get("roe") is not None]
                if roe_vals:
                    rep["roe"] = roe_vals[-1]
            else:
                rep["financials"] = None
                warn(f"기업실적 수집 실패 {s.get('name')}({code})")
        else:
            # 미국 종목: SEC EDGAR 공시·XBRL 재무 + Yahoo 월가 목표주가·기업개요
            uc = PRE["us_company"].get(code) or {}
            rep["financials"] = uc.get("financials")
            rep["cik"] = uc.get("cik")
            rep["sec_entity_name"] = uc.get("entity_name")
            rep["profile"] = uc.get("profile")
            rep["aliases"] = list(US_ALIAS.get(code) or [])
            rep["bio_ko"] = US_BIO_KO.get(code)
            if uc.get("cik"):
                rep["links"]["sec"] = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK="
                                         f"{int(uc['cik']):010d}&type=10-K")
                rep["links"]["sec_all"] = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK="
                                            f"{int(uc['cik']):010d}&type=&dateb=&owner=include&count=40")
            if not rep["financials"]:
                warn(f"미국 기업 재무(SEC XBRL) 미수집 {s.get('name')}({code})")
            if isinstance(rep["financials"], dict):
                act = rep["financials"].get("annual") or rep["financials"].get("quarter") or []
                roe_vals = [p.get("roe") for p in act if p.get("roe") is not None]
                if roe_vals:
                    rep["roe"] = roe_vals[-1]
            if (rep.get("profile") or {}).get("roe") is not None and rep.get("roe") is None:
                rep["roe"] = rep["profile"]["roe"]
        # 실적 모니터링 보드용 요약(최근 분기/연간 + 전년 대비)
        rep["earnings"] = earnings_summary(rep.get("financials"))
        rep["news"] = list(s.get("news") or [])
        rep["news_source"] = s.get("news_source")
        rep["events"] = s.get("events")
        rep["consensus"] = s.get("consensus") or (PRE["us_company"].get(code) or {}).get("consensus")
        rep["precision_verdict"] = (s.get("precision") or {}).get("verdict")
        if kr:
            rep["disclosures"] = PRE["disclosure"].get(code, [])
        else:
            rep["disclosures"] = (PRE["us_company"].get(code) or {}).get("filings") or []
        rep["chart10"] = s.get("chart10")
        rep["tech"] = {
            "verdict": (s.get("advice") or {}).get("verdict"),
            "score": (s.get("advice") or {}).get("score"),
            "counts": (s.get("advice") or {}).get("counts"),
            "techniques": {k: {"name": v.get("name"), "state": v.get("state"), "bias": v.get("bias")}
                           for k, v in ((s.get("techniques") or {})).items()},
            "levels": (s.get("advice") or {}).get("levels"),
        }
        reports.append(rep)
        log(f"기업리포트 {rep['name']} 실적 {'O' if rep['financials'] else 'X'} 공시 {len(rep['disclosures'])}건")

    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "count": len(reports),
        "reports": reports,
        "sources": [
            {"name": "네이버 증권 기업실적(annual/quarter)", "use": "국내 종목 매출·영업이익·순이익·ROE(억원)"},
            {"name": "네이버 증권 공시 목록", "use": "국내 종목 최근 공시 5건"},
            {"name": "금융감독원 DART 공개 페이지", "use": "기업개황의 사업자등록번호·DART 고유번호"},
            {"name": "DART OpenAPI(인증키 입력 시)", "use": "기업개황·최근 공시 원문(선택)"},
            {"name": "SEC EDGAR submissions API", "use": "미국 종목 10-K·10-Q·8-K·20-F·6-K 공시 목록과 원문 URL"},
            {"name": "SEC EDGAR XBRL companyfacts API", "use": "미국 종목 연간·분기 매출·영업이익·순이익·자본·부채(공시 태그값)"},
            {"name": "Yahoo Finance quoteSummary", "use": "월가 목표주가·투자의견·애널리스트 수·기업개요·ROE·성장률"},
            {"name": "네이버 증권·DART·SEC EDGAR", "use": "원문 바로가기 링크"},
            {"name": "NAVER 종목 뉴스·Yahoo 검색 뉴스", "use": "종목별 최근 뉴스 3건"},
            {"name": "Yahoo Finance calendarEvents", "use": "실적 발표일·배당락일·배당 지급일"},
        ],
        "limits": [
            "상세 리포트는 코스피·코스닥 32개 + 미국 14개사만 수록하며, 나머지 상장사는 "
            "data/krx_list.json(전 상장법인 목록)으로 기본 정보와 원문 링크를 제공합니다.",
            "사업자등록번호는 DART 기업개황 팝업에서 종목코드가 일치하는 기업만 채택하고, 확인되지 않으면 비웁니다.",
            "DART OpenAPI(기업개황·공시 원문)는 사용자가 인증키를 넣었을 때만 수집합니다(키가 없으면 미수집).",
            "사업자번호로 검색할 때는 DART 공시통합검색(사업자등록번호 검색) 링크를 안내합니다.",
            "국내 재무제표는 네이버 증권이 제공하는 최근 확정 연간·분기 값이며, 추정(컨센서스) 기간은 제외했습니다.",
            "미국 종목 재무는 SEC XBRL(10-K·10-Q·20-F)에 공시된 태그값만 씁니다. 은행(JPM)처럼 영업이익을 "
            "공시하지 않는 기업과 외국기업(TSM)의 분기 실적은 비어 있을 수 있습니다(추정하지 않음).",
            "미국 종목의 회계연도는 12월 결산이 아닐 수 있어 실적 표의 라벨은 회계연도 기말(YYYY.MM)입니다.",
            "월가 목표주가·투자의견은 Yahoo Finance quoteSummary 값으로, 증권사별 산정 기준·갱신 시점이 달라 "
            "실제 컨센서스와 차이가 있을 수 있습니다. 투자의견은 5점 척도로 환산해 표시합니다.",
            "공시 목록은 KOSCOM 제공 네이버 증권 데이터와 SEC EDGAR 제출 목록 기준이며, 실시간 원문과 지연이 있을 수 있습니다.",
            "종목 뉴스는 국내=네이버 종목 뉴스, 미국=Yahoo 검색 뉴스의 최신 기사 최대 3건입니다. "
            "선정은 각 제공처의 최신순이라 시장 전반 기사가 섞일 수 있고, 제목·업론사·날짜·원문 URL 만 싣습니다.",
            "실적 발표일·배당락일은 Yahoo Finance calendarEvents 값이며, 제공되지 않는 종목(일부 ETF·국내 종목)은 "
            "비워 두고 추정하지 않습니다. '예상'으로 표시된 일정은 확정 전 추정치입니다.",
        ],
    }


def screen_tags(s: Dict[str, Any]) -> List[str]:
    """조건 필터용 태그(모두 수집·계산된 값 기준)."""
    tags: List[str] = []
    per, pbr, dy = s.get("per"), s.get("pbr"), s.get("div_yield")
    if per is not None and 0 < per <= 10:
        tags.append("저평가")
    if pbr is not None and 0 < pbr <= 1:
        tags.append("PBR 1배 이하")
    if dy is not None and dy >= 3:
        tags.append("고배당")
    r = s.get("rsi14")
    if r is not None and r <= 30:
        tags.append("과매도")
    if r is not None and r >= 70:
        tags.append("과매수")
    if s.get("ma_alignment") == "정배열":
        tags.append("정배열")
    if s.get("ma_alignment") == "역배열":
        tags.append("역배열")
    m = s.get("macd") or {}
    if m.get("macd") is not None and m.get("macd_signal") is not None:
        if m["macd"] > m["macd_signal"]:
            tags.append("MACD 상향")
        else:
            tags.append("MACD 하향")
    vr = s.get("volume_ratio")
    if vr is not None and vr >= 1.5:
        tags.append("거래량 급증")
    fh = s.get("from_high52_pct")
    if fh is not None and fh <= -30:
        tags.append("고점 대비 -30%")
    return tags


# --------------------------------------------------------------------------------------
# 메인
# --------------------------------------------------------------------------------------

def _region_order(indices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """UI 카드 그룹 순서(수집된 지수의 시장 등장 순서)와 지역별 지수 개수."""
    out: List[Dict[str, Any]] = []
    for ix in indices:
        m = ix.get("market")
        if not m or any(r["market"] == m for r in out):
            continue
        out.append({"market": m, "label": ix.get("region") or m,
                    "count": sum(1 for x in indices if x.get("market") == m)})
    return out


def load_previous(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def attach_us_spread(data: Dict[str, Any], data_dir: str) -> bool:
    """미국 장단기 금리차(10Y−2Y) vs S&P 500·코스피 시계열을 `data` 안에 싣는다.

    채권 탭의 역전 구간 그래프용이다. FRED T10Y2Y 일별 + Yahoo ^GSPC·^KS11 일별에서
    받아 월별은 일별에서 접는다. 수집이 실패하면 직전에 저장해 둔 파일을 그대로 싣는다
    (부가 데이터라 전체 수집을 막지 않는다).
    """
    path = os.path.join(data_dir, "us_spread_series.json")
    try:
        import us_spread_series as _us      # scripts/ 디렉터리(이 파일과 같은 위치)
        built = _us.build()
        if built and built.get("count") and built.get("daily_count"):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(built, f, ensure_ascii=False, separators=(",", ":"))
            data["us_spread_series"] = built
        else:
            warn("미국 장단기 금리차 시계열을 만들지 못했습니다(기존 파일 유지)")
    except Exception as _e:                   # noqa: BLE001
        warn(f"미국 장단기 금리차 시계열 생성 실패 — {_e}")
    if not data.get("us_spread_series") and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data["us_spread_series"] = json.load(f)
            warn("미국 장단기 금리차 시계열은 직전 저장본을 그대로 실었습니다(이번 수집 실패)")
        except Exception:                    # noqa: BLE001
            pass
    cur = data.get("us_spread_series") or {}
    counts = data.setdefault("meta", {}).setdefault("counts", {})
    counts["us_spread_months"] = cur.get("count")
    counts["us_spread_days"] = cur.get("daily_count")
    counts["us_spread_inverted_months"] = cur.get("inverted_months")
    return bool(cur.get("count"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    global VERBOSE, DART_API_KEY
    here = os.path.dirname(os.path.abspath(__file__))
    project = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="시장 데이터 수집 → market_data.json")
    ap.add_argument("--out", default=os.path.join(project, "data", "market_data.json"))
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--refresh-list", action="store_true",
                    help="상장법인 목록(data/krx_list.json) 캐시를 무시하고 재수집")
    ap.add_argument("--dart-key", default=os.environ.get("DART_API_KEY", "").strip(),
                    help="DART OpenAPI 인증키(선택). 없으면 DART API 수집을 건너뜁니다.")
    ap.add_argument("--only-sectors", action="store_true",
                    help="업종별·테마별 등락률만 다시 받아 기존 market_data.json 에 덮어쓴다(빠른 갱신)")
    ap.add_argument("--only-reversal", action="store_true",
                    help="⚡ 추세 전환 감지 블록(trend_reversal)만 다시 만들어 덮어쓴다(다른 데이터는 그대로)")
    ap.add_argument("--only-daytrading", action="store_true",
                    help="🎯 오늘의 단타 블록(daytrading)만 다시 만들어 덮어쓴다(다른 데이터는 그대로)")
    ap.add_argument("--only-discovery", action="store_true",
                    help="🔍 종목 발굴 기간 3단(단타·중기·장기) 점수만 다시 계산해 덮어쓴다(수집 없이 수 초)")
    ap.add_argument("--only-c7", action="store_true",
                    help="🔥 C7 시장·상대강도 필터(지수 200일선·종목 60일 상대강도)만 다시 계산해 덮어쓴다(수집 없이 1초)")
    ap.add_argument("--only-money-flow", action="store_true",
                    help="💸 지수 탭 4단 Money Flow 핵심 데이터(지수·환율(DXY 포함)·국채금리·VIX·수급·국내 종목 수급)만 다시 받아 덮어쓴다(전체 수집 없이 1~2분)")
    ap.add_argument("--only-assets", action="store_true",
                    help="🪙 금·은 · 💱 환율 투자 · 🏦 채권 투자 블록만 다시 받아 덮어쓴다(전체 수집 없이 수십 초)")
    args = ap.parse_args(argv)
    VERBOSE = bool(args.verbose)
    DART_API_KEY = (args.dart_key or None) if args.dart_key else None

    started = dt.datetime.now(dt.timezone.utc)

    if args.only_reversal:                      # 추세 전환 블록만 갱신(전체 수집 없이 수 초)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 추세 전환만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        try:
            import trend_reversal as _tr
            _blk = _tr.build(fx=prev_data.get("fx"), supply=prev_data.get("supply"),
                             stocks=prev_data.get("stocks"), indices=prev_data.get("indices"),
                             sectors=prev_data.get("sectors_kr"),
                             news=prev_data.get("market_news"),
                             prev_reversal=prev_data.get("trend_reversal"), warn=warn)
            _tr.record_history(_blk)
        except Exception as _e:                 # noqa: BLE001 — 부가 데이터라 기존 값을 그대로 둔다
            warn(f"추세 전환 감지 생성 실패 — {_e}")
            return 1
        prev_data["trend_reversal"] = _blk
        _c = prev_data.setdefault("meta", {}).setdefault("counts", {})
        _c["trend_grade"] = _blk["grade"]["label"]
        _c["trend_score"] = _blk["grade"]["score"]
        _c["trend_warn_stocks"] = _blk["radar"]["warn_total"]
        _c["trend_catch_stocks"] = _blk["radar"]["catch_total"]
        _c["trend_sector_mode"] = (_blk.get("sector_flow") or {}).get("mode")
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        _g = _blk["grade"]
        print(f"[fetch] ⚡ 추세 전환 {_blk.get('asof')} {_g['label']}({_g['score']}점) · "
              f"하락 전환 {_blk['radar']['warn_total']} / 상승 전환 {_blk['radar']['catch_total']} · "
              f"⑤ 뉴스 {(_blk.get('news') or {}).get('label')} {(_blk.get('news') or {}).get('score')}점 → {args.out}")
        return 0

    if args.only_daytrading:                    # 오늘의 단타 블록만 갱신(수집 없이 1초 이내)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 단타 블록만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        try:
            import daytrading as _dt               # scripts/ 디렉터리(이 파일과 같은 위치)
            _blk = _dt.build(stocks=prev_data.get("stocks"),
                             reversal=prev_data.get("trend_reversal"),
                             supply=prev_data.get("supply"), warn=warn)
            _blk = _dt.with_pre(_blk, prev_data.get("daytrading"))
        except Exception as _e:                 # noqa: BLE001 — 부가 데이터라 기존 값을 그대로 둔다
            warn(f"오늘의 단타 생성 실패 — {_e}")
            return 1
        prev_data["daytrading"] = _blk
        _c = prev_data.setdefault("meta", {}).setdefault("counts", {})
        _c["daytrading_env"] = (_blk.get("env") or {}).get("label")
        _c["daytrading_picks"] = len(_blk.get("picks") or [])
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        _env = _blk.get("env") or {}
        print("[fetch] 🎯 오늘의 단타 {} '{}' (추세전환 {} {}점 · ADR {}) · 후보 {}종목 → {}".format(
            _blk.get("asof"), _env.get("label"), _env.get("trend_label"), _env.get("trend_score"),
            _env.get("adr"), len(_blk.get("picks") or []), args.out))
        return 0

    if args.only_discovery:                     # 기간 3단 점수만 재계산(수집 없이 수 초)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 기간 점수만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        try:
            import discovery_periods as _dp
            _blk2 = _dp.build(stocks=prev_data.get("stocks") or [],
                              daytrading=prev_data.get("daytrading"), warn=warn)
        except Exception as _e:                 # noqa: BLE001 — 부가 데이터라 기존 값을 그대로 둔다
            warn(f"종목 발굴 기간 점수 생성 실패 — {_e}")
            return 1
        prev_data["discovery"] = _blk2
        _c2 = prev_data.setdefault("meta", {}).setdefault("counts", {})
        for _p in (_blk2.get("periods") or []):
            _c2["discovery_best_" + str(_p.get("id"))] = _p.get("best")
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        print("[fetch] 🔍 기간 3단 점수 " +
              " · ".join("{} {}: 추천 {} / 적합 {}".format(_p.get("emoji"), _p.get("label"),
                                                      _p.get("best"), _p.get("fit"))
                        for _p in (_blk2.get("periods") or [])) + f" → {args.out}")
        return 0

    if args.only_c7:                            # C7 필터만 재계산(수집 없이 1초)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 C7만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        _st = prev_data.get("stocks") or []
        _ix = prev_data.get("indices") or []
        _c7 = apply_c7_filter(_st, _ix)
        prev_data["strategy_summary"] = strategy_summary(_st, _ix)
        _c3 = prev_data.setdefault("meta", {}).setdefault("counts", {})
        _c3["c7_leaders"] = _c7["leaders"]
        _c3["c7_rs_strong"] = _c7["rs_strong"]
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        print(f"[fetch] 🔥 C7 주도주 {_c7['leaders']}/{_c7['total']}종목 "
              f"(60일 상대강도>0 {_c7['rs_strong']}) → {args.out}")
        return 0

    if args.only_money_flow:                    # 💸 지수 탭 4단 Money Flow 핵심 데이터만 갱신(약 1~2분)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 Money Flow 데이터만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        _mf_indices = collect_indices()
        _mf_liq = collect_liquidity()
        _mf_fx = collect_fx()
        _mf_bonds = collect_bonds()
        _mf_supply = collect_supply((prev_data.get("supply") or {}).get("history") or [],
                                    prev_data.get("supply") or {}, _mf_indices)
        prev_data["indices"] = _mf_indices
        prev_data["liquidity"] = _mf_liq
        prev_data["fx"] = _mf_fx
        prev_data["bonds"] = _mf_bonds
        prev_data["supply"] = _mf_supply
        prev_data["intraday_flow"] = _mf_supply.get("intraday_flow") or prev_data.get("intraday_flow") or {}
        # 지수 항목에 above_ma200·ma200_gap_pct·ret_60d_pct 를 다시 채운다(전체 수집 경로와 같은 주석 — C7 필터가 읽는다).
        try:
            apply_c7_filter(prev_data.get("stocks") or [], _mf_indices)
            prev_data["strategy_summary"] = strategy_summary(prev_data.get("stocks") or [], _mf_indices)
        except Exception as _e:                 # noqa: BLE001 — 주석 실패로 Money Flow 갱신을 막지 않는다
            warn(f"지수 C7 주석 실패 — {_e}")
        # 국내 350종목 수급(외국인·기관 순매수 주수)만 NAVER 에서 다시 받는다 — 업종별·종목별 Money Flow(3·4단계)에 쓰인다.
        _mf_code = {s.get("code"): s for s in (prev_data.get("stocks") or [])
                    if s.get("market") == "KR" and (s.get("asset_type") or "STOCK") != "ETF"}
        _mf_upd = 0
        if _mf_code:
            def _mf_nv(code):
                try:
                    return code, naver_stock(code)
                except Exception:              # noqa: BLE001 — 한 종목 실패로 전체를 멈추지 않는다
                    return code, None
            with concurrent.futures.ThreadPoolExecutor(max_workers=PREFETCH_WORKERS) as ex:
                for code, nv in ex.map(_mf_nv, list(_mf_code.keys())):
                    deal = ((nv or {}).get("deal") or {})
                    row = _mf_code.get(code)
                    if not deal or row is None:
                        continue
                    row["supply"] = {
                        "foreign": rnd(num(deal.get("foreignerPureBuyQuant")), 0),
                        "institution": rnd(num(deal.get("organPureBuyQuant")), 0),
                        "personal": rnd(num(deal.get("individualPureBuyQuant")), 0),
                        "unit": "주",
                        "bizdate": deal.get("bizdate"),
                    }
                    _mf_upd += 1
        _mf_meta = prev_data.setdefault("meta", {})
        _mf_meta["generated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        _mf_meta["generated_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        _mf_meta["data_date"] = _mf_supply.get("bizdate")
        _mf_c = _mf_meta.setdefault("counts", {})
        _mf_c["indices"] = len(_mf_indices)
        _mf_c["indices_regions"] = len({i.get("market") for i in _mf_indices})
        _mf_c["liquidity"] = len(_mf_liq["indicators"])
        _mf_c["fx"] = len(_mf_fx["items"])
        _mf_c["bonds"] = len(_mf_bonds["items"])
        _mf_c["supply_history_days"] = len(_mf_supply.get("history") or [])
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        print(f"[fetch] 💸 Money Flow 핵심 데이터 갱신 — 지수 {len(_mf_indices)} / 환율 {len(_mf_fx['items'])} "
              f"(DXY 포함) / 유동성 {len(_mf_liq['indicators'])} / 국채 {len(_mf_bonds['items'])} / "
              f"수급 {_mf_supply.get('bizdate')} / 종목 수급 {_mf_upd}종목 → {args.out}")
        return 0

    if args.only_assets:                        # 금·은 + 환율·채권 투자 블록만 갱신(전체 수집은 수십 분)
        prev_data = load_previous(args.out)
        if not prev_data:
            print("[fetch] 기존 market_data.json 이 없어 자산 블록만 갱신할 수 없습니다", file=sys.stderr)
            return 1
        etf_list = collect_etf_list()
        if not etf_list.get("items"):
            etf_list = prev_data.get("etf_list") or {"items": []}
            warn("ETF 목록을 새로 받지 못해 직전 목록으로 ETF 표를 만듭니다")
        fx_blk = prev_data.get("fx") or {}
        bonds_blk = prev_data.get("bonds") or {}
        liq_blk = prev_data.get("liquidity") or {}
        try:
            precious = collect_precious_metals(liq_blk, fx_blk, etf_list)
        except Exception as _e:                 # noqa: BLE001 — 한 블록이 실패해도 나머지를 살린다
            warn(f"금·은 투자 블록 생성 실패 — {_e}")
            precious = prev_data.get("precious_metals") or {}
        try:
            fx_invest = collect_fx_invest(fx_blk, bonds_blk, etf_list)
        except Exception as _e:                 # noqa: BLE001
            warn(f"환율 투자 블록 생성 실패 — {_e}")
            fx_invest = prev_data.get("fx_invest") or {}
        try:
            bond_invest = collect_bond_invest(bonds_blk, etf_list, liq_blk)
        except Exception as _e:                 # noqa: BLE001
            warn(f"채권 투자 블록 생성 실패 — {_e}")
            bond_invest = prev_data.get("bond_invest") or {}
        prev_data["precious_metals"] = precious
        prev_data["fx_invest"] = fx_invest
        prev_data["bond_invest"] = bond_invest
        _c = prev_data.setdefault("meta", {}).setdefault("counts", {})
        _c["precious_metals_etfs"] = len((precious or {}).get("etfs") or [])
        _c["fx_invest_pairs"] = len((fx_invest or {}).get("pairs") or [])
        _c["fx_invest_etfs"] = len((fx_invest or {}).get("etfs") or [])
        _c["usd_signal"] = (((fx_invest or {}).get("outlook") or {}).get("usd") or {}).get("signal")
        _c["jpy_signal"] = (((fx_invest or {}).get("outlook") or {}).get("jpy") or {}).get("signal")
        _c["bond_invest_marks"] = len((bond_invest or {}).get("benchmarks") or [])
        _c["bond_invest_etfs"] = len((bond_invest or {}).get("etfs") or [])
        _c["us_long_signal"] = (((bond_invest or {}).get("outlook") or {}).get("us_long") or {}).get("signal")
        _c["kr_bond_signal"] = (((bond_invest or {}).get("outlook") or {}).get("kr_bond") or {}).get("signal")
        _c["parking_signal"] = (((bond_invest or {}).get("outlook") or {}).get("parking") or {}).get("signal")
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        print(f"[fetch] 자산 블록 갱신 — 금·은 ETF {_c['precious_metals_etfs']} / "
              f"환율 {_c['fx_invest_pairs']}통화·ETF {_c['fx_invest_etfs']} (달러 {_c['usd_signal']}·엔 {_c['jpy_signal']}) / "
              f"채권 {_c['bond_invest_marks']}벤치·ETF {_c['bond_invest_etfs']} "
              f"(미장기 {_c['us_long_signal']}·국고채 {_c['kr_bond_signal']}·파킹 {_c['parking_signal']}) → {args.out}")
        if WARNINGS:
            print(f"[fetch] 경고 {len(WARNINGS)}건:")
            for w in WARNINGS:
                print(f"        - {w}")
        return 0

    if args.only_sectors:                       # 업종·테마만 갱신(전체 수집은 수 분 걸린다)        prev_data = load_previous(args.out)
        sectors, themes = collect_kr_sectors()
        if not (sectors or themes):
            print("[fetch] 업종·테마 데이터를 받지 못했습니다", file=sys.stderr)
            return 1
        if sectors:
            prev_data["sectors_kr"] = sectors
        if themes:
            prev_data["themes_kr"] = themes
        meta = prev_data.setdefault("meta", {})
        counts = meta.setdefault("counts", {})
        counts["sectors_kr"] = (prev_data.get("sectors_kr") or {}).get("count", 0)
        counts["themes_kr"] = (prev_data.get("themes_kr") or {}).get("count", 0)
        src_name = "NAVER 증권 업종·테마 랭킹 API"
        if not any((x or {}).get("name") == src_name for x in meta.setdefault("sources", [])):
            meta["sources"].append(
                {"name": src_name,
                 "use": "국내 업종·테마별 등락률·상승/하락 종목수·시가총액·주도주(히트맵)"})
        # 큐브를 눌렀을 때 보여 줄 소속 종목 목록도 같이 갱신한다(각 항목의 stocks).
        sector_stocks = collect_kr_sector_stocks(
            prev_data.get("sectors_kr") or {}, prev_data.get("themes_kr") or {})
        attach_sector_stocks(prev_data.get("sectors_kr") or {}, prev_data.get("themes_kr") or {},
                             sector_stocks.get("groups") or {})
        counts["sector_stocks_groups"] = sector_stocks.get("count", 0)
        counts["sector_stocks_rows"] = sector_stocks.get("rows", 0)
        if not any((x or {}).get("name") == sector_stocks["source"] for x in meta.setdefault("sources", [])):
            meta["sources"].append(
                {"name": sector_stocks["source"],
                 "use": "업종·테마 소속 종목 목록·현재가·등락률·시가총액(큐브 클릭 상세)"})
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(prev_data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        print(f"[fetch] 업종 {counts['sectors_kr']}개 · 테마 {counts['themes_kr']}개 · "
              f"소속 종목 {sector_stocks.get('count', 0)}묶음 {sector_stocks.get('rows', 0)}행 갱신 "
              f"→ {args.out}")
        return 0

    prev = load_previous(args.out)
    prev_history = (prev.get("supply") or {}).get("history") or []
    data_dir = os.path.dirname(args.out)

    print(f"[fetch] 수집 시작 {started.astimezone().isoformat(timespec='seconds')}")
    indices = collect_indices()
    liquidity = collect_liquidity()
    fx = collect_fx()
    kr_liquidity = collect_kr_liquidity()
    bonds = collect_bonds()
    supply = collect_supply(prev_history, prev.get("supply") or {}, indices)
    kr_sectors, kr_themes = collect_kr_sectors()
    # 업종·테마 소속 종목(큐브 클릭 상세) — 업종명은 국내 유니버스의 업종 표기로도 쓴다.
    sector_stocks = collect_kr_sector_stocks(kr_sectors, kr_themes)
    attach_sector_stocks(kr_sectors, kr_themes, sector_stocks.get("groups") or {})
    industry_of: Dict[str, str] = {}
    for it in kr_sectors.get("items") or []:
        label = it.get("name")
        if not label or label == "기타":
            continue                                  # '기타'는 업종 미분류 — 구체 업종이 있으면 그쪽을 쓴다
        for row in it.get("stocks") or []:
            industry_of.setdefault(row["code"], label)
    universe_specs, universe_info = build_kr_universe(industry_of)
    set_universe(universe_specs)
    print(f"[fetch] 국내 유니버스 {universe_info.get('kr_count')}종목 " +
          " · ".join(f"{k} {v}" for k, v in (universe_info.get("picked") or {}).items()) +
          f" (+미국·ETF) 총 {universe_info.get('total')}종목")
    etf_list = collect_etf_list()
    PRE["etf"] = {i["code"]: i for i in etf_list.get("items") or []}
    # 🪙 금·은 투자 — 선물·현물·원화 환산·금/은 비율·국내 금·은 ETF·매크로 연동 투자의견
    try:
        precious = collect_precious_metals(liquidity, fx, etf_list)
        if precious.get("available"):
            print(f"[fetch] 🪙 금·은 투자 — 금 {((precious.get('gold') or {}).get('futures') or {}).get('price')} / "
                  f"은 {((precious.get('silver') or {}).get('futures') or {}).get('price')} / "
                  f"금은비율 {(precious.get('ratio') or {}).get('value')} / ETF {len(precious.get('etfs') or [])}종")
    except Exception as _e:                   # noqa: BLE001 — 금·은 탭이 없어도 전체 수집을 막지 않는다
        warn(f"금·은 투자 블록 생성 실패 — {_e}")
        precious = {"available": False,
                    "note": "금·은 투자 데이터를 만들지 못했습니다.",
                    "warnings": [str(_e)], "gold": None, "silver": None,
                    "ratio": None, "macro": {}, "etfs": [], "outlook": None}
    # 💱 환율 투자 · 🏦 채권 투자 — 통화별 시세·일봉, 한미/미일 금리차 연계 투자의견, 금리·채권 ETF
    try:
        fx_invest = collect_fx_invest(fx, bonds, etf_list)
        if fx_invest.get("available"):
            print(f"[fetch] 💱 환율 투자 — 통화 {len(fx_invest.get('pairs') or [])}종 / "
                  f"달러 {(fx_invest.get('outlook') or {}).get('usd', {}).get('signal')} / "
                  f"엔 {(fx_invest.get('outlook') or {}).get('jpy', {}).get('signal')} / "
                  f"ETF {len(fx_invest.get('etfs') or [])}종")
    except Exception as _e:                   # noqa: BLE001 — 환율 탭이 없어도 전체 수집을 막지 않는다
        warn(f"환율 투자 블록 생성 실패 — {_e}")
        fx_invest = {"available": False, "note": "환율 투자 데이터를 만들지 못했습니다.",
                     "warnings": [str(_e)], "pairs": [], "outlook": {}, "etfs": []}
    try:
        bond_invest = collect_bond_invest(bonds, etf_list, liquidity)
        if bond_invest.get("available"):
            print(f"[fetch] 🏦 채권 투자 — 벤치마크 {len(bond_invest.get('benchmarks') or [])}종 / "
                  f"미장기 {(bond_invest.get('outlook') or {}).get('us_long', {}).get('signal')} / "
                  f"국고채 {(bond_invest.get('outlook') or {}).get('kr_bond', {}).get('signal')} / "
                  f"파킹 {(bond_invest.get('outlook') or {}).get('parking', {}).get('signal')} / "
                  f"ETF {len(bond_invest.get('etfs') or [])}종")
    except Exception as _e:                   # noqa: BLE001 — 채권 탭이 없어도 전체 수집을 막지 않는다
        warn(f"채권 투자 블록 생성 실패 — {_e}")
        bond_invest = {"available": False, "note": "채권 투자 데이터를 만들지 못했습니다.",
                       "warnings": [str(_e)], "benchmarks": [], "outlook": {}, "etfs": []}
    prefetch_all()
    stocks = collect_stocks()
    # 🔥 C7 시장·상대강도 필터 — 지수 200일선 위/아래와 종목 60일 상대강도를 전 종목에 계산한다.
    #   (4대 전략 백분위 계산 뒤에 해야 전 종목이 모여 있고, indices 가 있어야 지수 수익률을 맞춘다)
    try:
        c7 = apply_c7_filter(stocks, indices)
        print(f"[fetch] 🔥 C7 주도주 {c7['leaders']}/{c7['total']}종목 (60일 상대강도>0 {c7['rs_strong']})")
    except Exception as e:                     # noqa: BLE001 — 필터 계산 실패가 전체 수집을 막지 않게
        warn(f"C7 필터 계산 오류 — {e}")
    volume_surge = volume_surge_summary(stocks)
    strategy = strategy_summary(stocks, indices)
    report_codes = {sp["code"] for sp in universe_specs
                    if sp.get("market") != "KR" or sp.get("report")}
    companies = collect_companies(stocks, report_codes)
    krx = collect_krx_list(os.path.join(data_dir, "krx_list.json"), refresh=args.refresh_list)

    now_local = dt.datetime.now().astimezone()
    today = now_local.date().isoformat()

    # 📰 오늘의 주요 뉴스 — ⑤ 뉴스·이슈 감성 신호가 같은 수집분을 읽도록 추세 전환보다 앞에서 만든다.
    #   실패하면 직전 market_news 를 그대로 쓰고 수집 전체를 막지 않는다.
    market_news_block = None
    try:
        import market_news as _mnews           # scripts/ 디렉터리(이 파일과 같은 위치)
        market_news_block = _mnews.attach(data_dir, prev, today=today, warn=warn)
    except Exception as _e:                    # noqa: BLE001 — 부가 데이터라 전체 수집을 막지 않는다
        warn(f"오늘의 주요 뉴스 생성 실패 — {_e}")
    if not market_news_block:
        market_news_block = prev.get("market_news") or {}
        warn("오늘의 주요 뉴스를 만들지 못했습니다(직전 값 유지)")

    # 📑 증권사 리포트 종합 — 네이버 금융 리서치(경제분석·투자전략) 최근 7일 리포트를 모아
    #   공통 의견·엇갈리는 전망·향후 1주일 핵심 지표로 정리한다. 실패하면 직전 값을 그대로 싣는다.
    brokerage_reports_block = None
    try:
        import fetch_broker_reports as _bkr          # scripts/ 디렉터리(이 파일과 같은 위치)
        brokerage_reports_block = _bkr.attach(data_dir, prev, today=today, warn=warn)
        if brokerage_reports_block:
            print(f"[fetch] 📑 증권사 리포트 {brokerage_reports_block.get('total_collected')}건"
                  f" · 증권사 {len(brokerage_reports_block.get('brokers') or [])}곳"
                  f" · 공통 {len(brokerage_reports_block.get('consensus') or [])}"
                  f" / 이견 {len(brokerage_reports_block.get('disagreements') or [])}"
                  f" / 지표 {len(brokerage_reports_block.get('indicators') or [])}"
                  f" ({brokerage_reports_block.get('analysis_source')})")
    except Exception as _e:                    # noqa: BLE001 — 부가 데이터라 전체 수집을 막지 않는다
        warn(f"증권사 리포트 종합 생성 실패 — {_e}")
    if not brokerage_reports_block:
        brokerage_reports_block = prev.get("brokerage_reports") or {}
        if brokerage_reports_block:
            warn("증권사 리포트 종합을 새로 만들지 못했습니다(직전 값 유지)")

    # ⚡ 추세 전환 감지 — 해외 선물·VIX·환율, 수급 변곡, 시장 체력(ADR), 차트 전환 레이더,
    #   뉴스·이슈 감성을 한 블록으로. 실패해도 직전 값을 그대로 실어 화면이 비지 않게 한다(수집 전체를 막지 않는다).
    try:
        import trend_reversal as _tr
        reversal = _tr.build(fx=fx, supply=supply, stocks=stocks, indices=indices,
                             sectors=kr_sectors, news=market_news_block,
                             prev_reversal=(prev.get("trend_reversal") or {}), warn=warn)
        _tr.record_history(reversal)
        print(f"[fetch] ⚡ 추세 전환 {reversal.get('asof')} {reversal['grade']['label']}"
              f"({reversal['grade']['score']}점) · 하락 전환 {reversal['radar']['warn_total']} / "
              f"상승 전환 {reversal['radar']['catch_total']} · 업종 "
              f"{(reversal.get('sector_flow') or {}).get('mode')} · 뉴스 "
              f"{(reversal.get('news') or {}).get('label')} {(reversal.get('news') or {}).get('score')}점")
    except Exception as e:                     # noqa: BLE001
        warn(f"추세 전환 감지 생성 실패 — {e}")
        reversal = prev.get("trend_reversal") or {}

    # 🎯 오늘의 단타 — 거래대금·거래량 폭발·VWAP 자리·변동성으로 오늘 단타 후보 12종목과
    #   시장 난이도(추세전환 등급·ADR 연동)를 한 블록으로. 실패해도 직전 값을 실어 화면이 비지 않게 한다.
    try:
        import daytrading as _dt
        daytrading = _dt.build(stocks=stocks, reversal=reversal, supply=supply, warn=warn)
        daytrading = _dt.with_pre(daytrading, prev.get("daytrading"))
        _env = daytrading.get("env") or {}
        _first = (daytrading.get("picks") or [{}])[0].get("name")
        print("[fetch] 🎯 오늘의 단타 '{}' — 후보 {}종목 (1위 {})".format(
            _env.get("label"), len(daytrading.get("picks") or []), _first))
    except Exception as e:                     # noqa: BLE001
        warn(f"오늘의 단타 생성 실패 — {e}")
        daytrading = prev.get("daytrading") or {}

    # 🔍 종목 발굴 — 투자 기간 3단(1일단타·중기·장기) 점수. 종목마다 period_scores 로 실어
    #   화면이 기간별 세그먼트·추천 기간 배지를 그린다. 실패해도 직전 값을 그대로 실어 화면이 비지 않게 한다.
    try:
        import discovery_periods as _dp
        discovery = _dp.build(stocks=stocks, daytrading=daytrading, warn=warn)
    except Exception as e:                     # noqa: BLE001
        warn(f"종목 발굴 기간 점수 생성 실패 — {e}")
        discovery = prev.get("discovery") or {}

    # 13대 기법별 실제 수익 연관성 분석 → 데이터 기반 추천(최적) 가중치.
    #   실패해도 화면이 비지 않게 표준 가중치로 대신한다(수집 전체를 막지 않는다).
    try:
        fa = factor_analysis(stocks)
    except Exception as e:                     # noqa: BLE001
        warn(f"기법 성과 연관성 분석 실패 :: {e}")
        fa = {}
    if not fa.get("recommended_weights"):
        fa["recommended_weights"] = dict(CHART10_WEIGHT)
        fa["fallback"] = True
    rec_w = fa["recommended_weights"]
    for s in stocks:
        s["chart10_opt"] = opt_chart_block(s, rec_w)

    # 🇺🇸 미국 기준금리 사이클 vs 3대 주가지수(1992~) — 채권 탭 장기 시계열 + 매크로 통화정책 점수의 근거.
    #   fedratecalc 공개 이력(기준금리 목표범위) + FRED DGS2(2년물) + Yahoo ^GSPC·^IXIC·^DJI 일봉.
    #   지수 일봉은 부가 데이터라, 실패하면 직전 저장본을 그대로 싣고 전체 수집을 막지 않는다.
    us_rate = None
    _rate_path = os.path.join(data_dir, "us_rate_series.json")
    try:
        import us_rate_cycle as _ur            # scripts/ 디렉터리(이 파일과 같은 위치)
        us_rate = _ur.build()
        if us_rate and us_rate.get("count"):
            with open(_rate_path, "w", encoding="utf-8") as f:
                json.dump(us_rate, f, ensure_ascii=False, separators=(",", ":"))
        else:
            warn("미국 기준금리 사이클 시계열을 만들지 못했습니다(기존 파일 유지)")
    except Exception as _e:                    # noqa: BLE001 — 부가 데이터라 전체 수집을 막지 않는다
        warn(f"미국 기준금리 사이클 시계열 생성 실패 — {_e}")
    if not us_rate and os.path.exists(_rate_path):
        try:
            with open(_rate_path, encoding="utf-8") as f:
                us_rate = json.load(f)
            warn("미국 기준금리 사이클 시계열은 직전 저장본을 그대로 실었습니다(이번 수집 실패)")
        except Exception:                      # noqa: BLE001
            pass
    if not us_rate:
        us_rate = prev.get("us_rate_series") or None

    # 🌐 매크로 국면 점수 — 유동성·금리·유가·실업률·환율·D램 6대 외부 변수를 0~100점으로 묶는다.
    #   모의투자의 신규 진입 기준과 종목 발굴 가점에 쓰이므로 매매 판정보다 먼저 계산한다.
    #   통화정책·금리 축에는 기준금리 사이클과 2년물 괴리(선반영)를 함께 넣는다.
    try:
        import macro_regime as _mr             # scripts/ 디렉터리(이 파일과 같은 위치)
        macro = _mr.build(fx=fx, bonds=bonds, liquidity_kr=kr_liquidity, indices=indices,
                          stocks=stocks, liquidity=liquidity, prev=prev.get("macro_regime"),
                          us_rate=us_rate)
        print(f"[fetch] 매크로 국면 {macro.get('regime_label')} {macro.get('score')}점 — " +
              " / ".join(f"{c['name']} {c['score']}" for c in macro.get("components") or []))
    except Exception as e:                     # noqa: BLE001 — 실패해도 기존 값으로 화면을 채운다
        warn(f"매크로 국면 점수 생성 실패 :: {e}")
        macro = prev.get("macro_regime") or {}

    # A~L 자동 모의투자: 이전 상태(paper_trading)를 이어받아 이번 시세로 매매·평가를 갱신한다.
    usdkrw = next((x.get("value") for x in (fx.get("items") or [])
                   if x.get("key") == "USDKRW"), None) or 0.0
    try:
        paper = update_paper_trading(prev.get("paper_trading"), stocks, indices, float(usdkrw), today,
                                     macro=macro, reversal=reversal)
    except Exception as e:                     # 모의투자 계산 실패가 전체 수집을 막지 않게 한다
        warn(f"모의투자 갱신 실패 :: {e}")
        paper = prev.get("paper_trading") or {}
    if isinstance(paper, dict) and paper:
        paper["factor_analysis"] = fa
        paper.setdefault("macro", {"regime": (macro or {}).get("regime") or "neutral",
                                   "label": (macro or {}).get("regime_label") or "중립(Neutral)",
                                   "score": (macro or {}).get("score"), "entry_adj": 0.0,
                                   "note": "매크로 국면 점수"})
        paper["note"] = (paper.get("note") or "") + (
            " 팀별 가중치는 13대 차트 기법의 배분을 달리한 것이고, 성과 연관성 분석에서 나온 "
            "추천 가중치는 종목 발굴·보유종목 진단의 기본 기준으로 쓰입니다.")
    events = {"asof": today, "items": MARKET_EVENTS,
              "note": ("미 연준(FOMC)·미 노동통계국(고용보고서·CPI)·한국은행 금통위의 공식 발표 일정만 싣습니다. "
                       "시각은 한국 시간(KST) 기준이고, 지난 일정은 접어서 보여 줍니다.")}
    data = {
        "meta": {
            "generated_at": now_local.isoformat(timespec="seconds"),
            "generated_at_utc": started.isoformat(timespec="seconds"),
            "data_date": supply.get("bizdate"),
            "timezone": "Asia/Seoul",
            "collector": "stock-platform/scripts/fetch_data.py",
            "sources": [
                {"name": "Yahoo Finance chart/v8 API", "use": "지수·종목 일봉, 글로벌 지표·주요 환율"},
                {"name": "Yahoo Finance quote/v7 API", "use": "미국 종목 PER/PBR/배당수익률/시총"},
                {"name": "Yahoo Finance quoteSummary/v10 API", "use": "미국 종목 월가 목표주가·투자의견·애널리스트 수·기업개요·성장률"},
                {"name": "NAVER 종목 뉴스 API", "use": "국내 종목·ETF 최근 뉴스 3건(제목·언론사·날짜·원문 URL)"},
                {"name": "Yahoo Finance 검색 뉴스", "use": "미국 종목·ETF 최근 뉴스 3건"},
                {"name": "Yahoo Finance quoteSummary(calendarEvents)", "use": "실적 발표일·배당락일·배당 지급일(제공되는 종목만, 없으면 비움)"},
                {"name": "SEC EDGAR 공개 API", "use": "미국 종목 10-K·10-Q·8-K·20-F·6-K 공시 목록·원문 URL·XBRL 재무(companyfacts)"},
                {"name": "NAVER 주식 공개 API", "use": "국내 지수·종목 시세, 국내 PER/PBR/배당, 투자자별 수급, 프로그램 매매, 선물, 상장법인 목록·업종"},
                {"name": "KB증권 공개 투자자별 매매동향",
                 "use": "코스피200 콜옵션·풋옵션 외국인 순매수(억원, 장중 잠정치) — NAVER·KRX 공개 API에 없는 항목"},
                {"name": "NAVER 증권 ETF 목록 API", "use": "국내 상장 ETF 전체 목록·현재가·등락률·NAV·설정액·거래대금"},
                {"name": "NAVER 증권 업종·테마 랭킹 API",
                 "use": "국내 업종·테마별 등락률·상승/하락 종목수·시가총액·주도주(히트맵)"},
                {"name": "NAVER 증권 업종·테마 소속 종목 API",
                 "use": "업종·테마 소속 종목 목록·현재가·등락률·시가총액(큐브 클릭 상세)"},
                {"name": "NAVER 증시자금동향", "use": "고객예탁금·신용잔고·주식형 펀드 설정액 일별"},
                {"name": "NAVER 일봉(siseJson)", "use": "코스피·코스닥 일봉 OHLCV 보완"},
                {"name": "한국은행 ECOS OpenAPI", "use": "M2 통화량(평잔, 원계열) 월별"},
                {"name": "금융감독원 DART OpenAPI(선택)", "use": "기업개황·최근 공시(사용자 인증키 입력 시)"},
                {"name": "Yahoo Finance 선물·변동성(ES=F·NQ=F·^VIX)",
                 "use": "⚡ 추세 전환 감지 — 해외 선행 신호(선물·VIX 최신 체결가)"},
                {"name": "TradingView 공식 임베드 위젯",
                 "use": "⚡ 추세 전환 감지 — 실시간 시세 보드(나스닥100·S&P500 선물, VIX, 원/달러)"},
            ],
            "regions": _region_order(indices),
            "techniques": [{"key": k, "name": n, "sub": sub, "weight": w}
                           for k, n, w, sub in CHART10],
            "chart10_rule": {"buy": CHART10_BUY, "sell": CHART10_SELL,
                             "count": len(CHART10),
                             "note": (f"{len(CHART10)}대 기법별 0~100점 × 가중치(합 100) → 종합 0~100점. "
                                      "62점 이상 매수, 42점 이하 청산")},
            "opt_weights": {"key": "recommended_weights",
                            "source": "paper_trading.factor_analysis",
                            "note": ("최적 가중치 = 13대 기법 점수와 향후 10영업일 수익률의 실증 연관성으로 "
                                     "다시 배분한 값(합 100%). 종목 발굴·보유종목 진단 기본값.")},
            "precision_indicators": [
                {"key": "stoch", "name": "스토캐스틱 슬로우", "sub": "%K 14·3 · %D 3"},
                {"key": "adx", "name": "ADX", "sub": "14 · +DI/-DI"},
                {"key": "atr", "name": "ATR", "sub": "14 (변동성)"},
                {"key": "obv", "name": "OBV", "sub": "거래량 에너지"},
                {"key": "fib", "name": "피보나치", "sub": "최근 120봉 스윙 23.6~78.6%"},
                {"key": "pivot", "name": "피봇 지지·저항", "sub": "P·S1·S2·R1·R2"},
            ],
            "universe": {
                "kr": universe_info.get("kr_count"),
                "us": sum(1 for s in stocks if s.get("market") == "US"),
                "etf": sum(1 for s in stocks if (s.get("asset_type") or "STOCK") == "ETF"),
                "rule": KR_UNIVERSE_NOTE,
                "picked": universe_info.get("picked"),
                "source": universe_info.get("source"),
                "fallback": universe_info.get("fallback"),
                "kept_extra": universe_info.get("kept_extra"),
            },
            "counts": {
                "indices": len(indices),
                "indices_regions": len({i.get("market") for i in indices}),
                "stocks": len(stocks),
                "stocks_kr": sum(1 for s in stocks if s.get("market") == "KR"),
                "stocks_us": sum(1 for s in stocks if s.get("market") == "US"),
                "stocks_etf": sum(1 for s in stocks if (s.get("asset_type") or "STOCK") == "ETF"),
                "news_stocks": sum(1 for s in stocks if s.get("news")),
                "news_items": sum(len(s.get("news") or []) for s in stocks),
                "calendar_stocks": sum(1 for s in stocks if s.get("events")),
                "etf_list": (etf_list.get("counts") or {}).get("total", 0),
                "liquidity": len(liquidity["indicators"]),
                "precious_metals_etfs": len((precious or {}).get("etfs") or []),
                "gold_signal": (((precious or {}).get("outlook") or {}).get("gold") or {}).get("signal"),
                "silver_signal": (((precious or {}).get("outlook") or {}).get("silver") or {}).get("signal"),
                "fx_invest_pairs": len((fx_invest or {}).get("pairs") or []),
                "fx_invest_etfs": len((fx_invest or {}).get("etfs") or []),
                "usd_signal": (((fx_invest or {}).get("outlook") or {}).get("usd") or {}).get("signal"),
                "jpy_signal": (((fx_invest or {}).get("outlook") or {}).get("jpy") or {}).get("signal"),
                "bond_invest_marks": len((bond_invest or {}).get("benchmarks") or []),
                "bond_invest_etfs": len((bond_invest or {}).get("etfs") or []),
                "us_long_signal": (((bond_invest or {}).get("outlook") or {}).get("us_long") or {}).get("signal"),
                "kr_bond_signal": (((bond_invest or {}).get("outlook") or {}).get("kr_bond") or {}).get("signal"),
                "parking_signal": (((bond_invest or {}).get("outlook") or {}).get("parking") or {}).get("signal"),
                "fx": len(fx["items"]),
                "liquidity_kr": len(kr_liquidity["items"]),
                "bonds": len(bonds["items"]),
                "sectors_kr": (kr_sectors or {}).get("count", 0),
                "themes_kr": (kr_themes or {}).get("count", 0),
                "sector_stocks_groups": sector_stocks.get("count", 0),
                "sector_stocks_rows": sector_stocks.get("rows", 0),
                "companies": len(companies["reports"]),
                "krx_list": (krx.get("counts") or {}).get("total", 0),
                "supply_spot_markets": sum(1 for v in supply["spot"].values() if v),
                "supply_history_days": len(supply["history"]),
                "supply_foreign_trend_days": len(supply.get("foreign_trend") or []),
                "volume_surge_cond1": volume_surge["counts"]["cond1"],
                "volume_surge_cond2": volume_surge["counts"]["cond2"],
                **{f"volume_surge_cond{_n}_{_d}": (((volume_surge.get("periods") or {}).get(str(_d)) or {}).get("counts") or {}).get(f"cond{_n}", 0)
                   for _d in VS_PERIODS for _n in (1, 2)},
                "strategy_dual_momentum": strategy["counts"]["dual_momentum"],
                "strategy_value_quality": strategy["counts"]["value_quality"],
                "strategy_vcp": strategy["counts"]["vcp"],
                "strategy_supply_trend": strategy["counts"]["supply_trend"],
                "c7_leaders": (strategy.get("c7") or {}).get("leaders", 0),
                "c7_rs_strong": (strategy.get("c7") or {}).get("rs_strong", 0),
                "macro_components": len((macro or {}).get("components") or []),
                "us_rate_months": (us_rate or {}).get("count"),
                "us_rate_gap_months": (us_rate or {}).get("gap_months"),
                "us_rate_cycle": ((us_rate or {}).get("cycle") or {}).get("cycle_label"),
                "us_rate_gap_pctp": ((us_rate or {}).get("cycle") or {}).get("gap_pctp"),
            },
            "warnings": WARNINGS,
        },
        "indices": indices,
        "liquidity": liquidity,
        "fx": fx,
        "liquidity_kr": kr_liquidity,
        "bonds": bonds,
        "sectors_kr": kr_sectors,
        "themes_kr": kr_themes,
        "supply": supply,
        "intraday_flow": supply.get("intraday_flow") or prev.get("intraday_flow") or {},
        "stocks": stocks,
        "volume_surge": volume_surge,
        "strategy_summary": strategy,
        "etf_list": etf_list,
        "precious_metals": precious,
        "fx_invest": fx_invest,
        "bond_invest": bond_invest,
        "market_events": events,
        "paper_trading": paper,
        "macro_regime": macro,
        "us_rate_series": us_rate,
        "trend_reversal": reversal,
        "daytrading": daytrading,
        "discovery": discovery,
        "disclaimer": ("본 화면의 수치와 시그널은 공개 시장 데이터를 기술적으로 계산한 참고 자료이며, "
                       "투자 자문·권유가 아닙니다. 데이터는 지연·오류·결측이 있을 수 있고, 투자 판단과 "
                       "그 결과의 책임은 투자자 본인에게 있습니다."),
    }

    # ⚡ 추세 전환 감지 요약을 meta.counts 에도 남긴다(헤더·점검 스크립트가 읽는다).
    if reversal:
        data["meta"]["counts"]["trend_grade"] = (reversal.get("grade") or {}).get("label")
        data["meta"]["counts"]["trend_score"] = (reversal.get("grade") or {}).get("score")
        data["meta"]["counts"]["trend_warn_stocks"] = (reversal.get("radar") or {}).get("warn_total")
        data["meta"]["counts"]["trend_catch_stocks"] = (reversal.get("radar") or {}).get("catch_total")
        data["meta"]["counts"]["trend_sector_mode"] = (reversal.get("sector_flow") or {}).get("mode")

    # 🎯 오늘의 단타 요약도 meta.counts 에 남긴다(헤더·점검 스크립트가 읽는다).
    if daytrading:
        data["meta"]["counts"]["daytrading_env"] = (daytrading.get("env") or {}).get("label")
        data["meta"]["counts"]["daytrading_picks"] = len(daytrading.get("picks") or [])

    # 🔍 기간 3단 구분 요약
    if discovery:
        for _p in (discovery.get("periods") or []):
            data["meta"]["counts"]["discovery_best_" + str(_p.get("id"))] = _p.get("best")

    # 매크로 국면 점수의 출처(FRED·TrendForce 등)를 화면 하단 출처 목록에도 남긴다.
    for _s in (macro or {}).get("sources") or []:
        if not any((x or {}).get("name") == _s.get("name") for x in data["meta"]["sources"]):
            data["meta"]["sources"].append(_s)

    # 기준금리 사이클 시계열의 출처도 함께 남긴다(채권 탭 장기 차트 근거).
    for _s in (us_rate or {}).get("sources") or []:
        if not any((x or {}).get("name") == _s.get("name") for x in data["meta"]["sources"]):
            data["meta"]["sources"].append(_s)

    # 💱 환율 투자 · 🏦 채권 투자의 출처도 화면 하단 목록에 남긴다(자료가 겹치면 한 번만).
    for _s in ((fx_invest or {}).get("sources") or []) + ((bond_invest or {}).get("sources") or []):
        if not any((x or {}).get("name") == _s.get("name") for x in data["meta"]["sources"]):
            data["meta"]["sources"].append(_s)

    # 시총 대비 예탁금·신용잔고 비중 시계열(2002~) — 따로 파일로 남기고 화면이 지연 로드한다.
    # 시가총액은 공개 데이터셋(parquet)에서 오므로 pyarrow 가 없으면 건너뛰고 기존 파일을 유지한다.
    ratio_path = os.path.join(data_dir, "liquidity_ratio.json")
    try:
        import liquidity_ratio as _ratio      # scripts/ 디렉터리(이 파일과 같은 위치)
        _payload = _ratio.build(ratio_path, rebuild=False)
        if _payload:
            data["meta"]["counts"]["liquidity_ratio_days"] = _payload.get("count")
            data["meta"]["counts"]["liquidity_ratio_asof"] = _payload.get("asof")
            # 화면이 별도 파일을 받지 않아도 되게 수집 결과에도 함께 싣는다(자동 갱신 워크플로가 커밋하는 파일).
            data["liquidity_ratio"] = _payload
        else:
            warn("시총 대비 예탁금·신용잔고 시계열을 갱신하지 못했습니다(기존 파일 유지)")
    except Exception as _e:                   # noqa: BLE001 — 부가 데이터라 전체 수집을 막지 않는다
        warn(f"시총 대비 유동성 시계열 생성 실패 — {_e}")

    # 장기 거시 시계열(국고채 10년·소비자물가·WTI·시총) — 채권 탭의 일·주·월·연 그래프.
    # 시총은 위 liquidity_ratio 결과를 그대로 쓰고, 금리·물가·유가는 ECOS·FRED·Yahoo 에서 받는다.
    macro_path = os.path.join(data_dir, "macro_series.json")
    try:
        import macro_series as _macro           # scripts/ 디렉터리(이 파일과 같은 위치)
        _m = _macro.build(data.get("liquidity_ratio"))
        if _m and _m.get("count"):
            with open(macro_path, "w", encoding="utf-8") as f:
                json.dump(_m, f, ensure_ascii=False, separators=(",", ":"))
            data["meta"]["counts"]["macro_months"] = _m.get("count")
            data["meta"]["counts"]["macro_days"] = _m.get("daily_count")
            data["macro_series"] = _m
        else:
            warn("장기 거시 시계열을 만들지 못했습니다(기존 파일 유지)")
    except Exception as _e:                   # noqa: BLE001 — 부가 데이터라 전체 수집을 막지 않는다
        warn(f"장기 거시 시계열 생성 실패 — {_e}")
    # 생성에 실패해도 화면이 비지 않게, 직전에 저장해 둔 파일을 그대로 싣는다.
    if not data.get("macro_series") and os.path.exists(macro_path):
        try:
            with open(macro_path, encoding="utf-8") as f:
                _prev = json.load(f)
            data["macro_series"] = _prev
            data["meta"]["counts"]["macro_months"] = _prev.get("count")
            data["meta"]["counts"]["macro_days"] = _prev.get("daily_count")
            warn("장기 거시 시계열은 직전 저장본을 그대로 실었습니다(이번 수집 실패)")
        except Exception:                    # noqa: BLE001
            pass

    # 미국 장단기 금리차(10Y−2Y) vs S&P 500·코스피 — 채권 탭의 역전 구간 그래프.
    # FRED T10Y2Y 일별 + Yahoo ^GSPC·^KS11 일별에서 받는다(월별은 일별에서 접는다).
    attach_us_spread(data, data_dir)

    # 📰 오늘의 주요 뉴스 — 위에서 ⑤ 신호가 읽은 수집분을 그대로 싣는다(여기서 RSS 를 다시 받지 않는다).
    if market_news_block:
        data["market_news"] = market_news_block
        data["meta"]["counts"]["market_news"] = sum(
            len(c.get("items") or []) for c in market_news_block.get("categories") or [])
        data["meta"]["counts"]["market_news_auto"] = len(
            (market_news_block.get("auto") or {}).get("items") or [])
        _src = "연합뉴스 공개 RSS(경제·산업·증권)"
        if not any((x or {}).get("name") == _src for x in data["meta"]["sources"]):
            data["meta"]["sources"].append(
                {"name": _src, "use": "오늘의 주요 뉴스 자동 수집 헤드라인(제목·링크) · ⑤ 뉴스·이슈 감성"})

    # 📑 증권사 리포트 종합 — 위에서 모은 최근 7일 리포트 분석을 그대로 싣는다.
    if brokerage_reports_block:
        data["brokerage_reports"] = brokerage_reports_block
        data["meta"]["counts"]["brokerage_reports"] = (
            brokerage_reports_block.get("total_collected") or len(brokerage_reports_block.get("reports") or []))
        data["meta"]["counts"]["brokerage_reports_brokers"] = len(brokerage_reports_block.get("brokers") or [])
        _brs = "NAVER 금융 리서치 공개 API"
        if not any((x or {}).get("name") == _brs for x in data["meta"]["sources"]):
            data["meta"]["sources"].append(
                {"name": _brs, "use": "📑 증권사 리포트 종합 — 최근 7일 경제분석·투자전략 리포트(제목·요약·PDF 링크)"})

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    companies_path = os.path.join(data_dir, "company_reports.json")
    with open(companies_path, "w", encoding="utf-8") as f:
        json.dump(companies, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    krx_path = os.path.join(data_dir, "krx_list.json")
    with open(krx_path, "w", encoding="utf-8") as f:
        json.dump(krx, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    # ETF 목록은 따로 파일로도 남긴다. 시장 데이터 자동 갱신 위크플로가 커밋하는 것은 market_data.json 뿐이므로
    # 화면은 market_data.json.etf_list 를 먼지저 읽고, 이 파일은 참고·재사용용이다.
    etf_path = os.path.join(data_dir, "etf_list.json")
    with open(etf_path, "w", encoding="utf-8") as f:
        json.dump(etf_list, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    size = os.path.getsize(args.out)
    print(f"[fetch] 완료 {args.out} ({size/1024:.1f} KB) / {companies_path} "
          f"({os.path.getsize(companies_path)/1024:.1f} KB) / {krx_path} "
          f"({os.path.getsize(krx_path)/1024:.1f} KB) / {etf_path} "
          f"({os.path.getsize(etf_path)/1024:.1f} KB)")
    if data.get("market_news"):
        _mn = data["market_news"]
        print(f"[fetch] 오늘의 주요 뉴스 {len(_mn.get('categories') or [])}분류 "
              f"{sum(len(c.get('items') or []) for c in _mn.get('categories') or [])}건 "
              f"(기준 {_mn.get('asof')}) + 자동 {(len((_mn.get('auto') or {}).get('items') or []))}건")
    print(f"[fetch] 지수 {len(indices)} / 종목 {len(stocks)} (ETF {(etf_list.get('counts') or {}).get('detail_charted', 0)}종 상세) /"
          f" 유동성 {len(liquidity['indicators'])} + {len(kr_liquidity['items'])} / 환율 {len(fx['items'])} / "
          f"국채금리 {len(bonds['items'])} / 기업리포트 {len(companies['reports'])} / "
          f"ETF목록 {(etf_list.get('counts') or {}).get('total', 0)} / "
          f"뉴스 {sum(1 for s in stocks if s.get('news'))}종·{sum(len(s.get('news') or []) for s in stocks)}건 / "
          f"일정 {sum(1 for s in stocks if s.get('events'))}종 / "
          f"상장법인 {krx.get('counts', {}).get('total', 0)} / "
          f"매집 포착 " + " · ".join(
              f"{_d}일 {(((volume_surge.get('periods') or {}).get(str(_d)) or {}).get('counts') or {}).get('cond1', 0)}"
              f"/{(((volume_surge.get('periods') or {}).get(str(_d)) or {}).get('counts') or {}).get('cond2', 0)}"
              for _d in VS_PERIODS) + " (조건1/조건2) / "
          f"수급 기준일 {supply.get('bizdate')} (이력 {len(supply['history'])}일)")
    if WARNINGS:
        print(f"[fetch] 경고 {len(WARNINGS)}건:")
        for w in WARNINGS:
            print(f"        - {w}")
    return 0 if indices and stocks else 1


if __name__ == "__main__":
    sys.exit(main())
