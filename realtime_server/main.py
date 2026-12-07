"""Stock Insight 실시간 서버 — 한국투자증권(KIS) Open API 프록시.

정적 대시보드(GitHub Pages)는 장중 20초마다 이 서버의 /api/realtime/snapshot 을 불러
코스피·코스닥 지수, 투자자별·프로그램 수급, 요청 종목의 현재가를 받아 화면에 덮어 쓴다.

설계 원칙
- KIS 앱키/시크릿은 환경변수로만 받는다(코드·로그에 남기지 않는다).
- 접근토큰은 메모리에 캐시하고 만료 10분 전에만 재발급한다(KIS 는 재발급 때 이전 토큰을 무효화).
- 인메모리 TTL 캐시(기본 20초)로 KIS 초당 20건 제한을 지킨다.
- KIS 개별 호출이 실패해도 500 을 내지 않는다. 부분 결과 + warnings 로 응답한다.
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

VERSION = "1.1.0"
KST = timezone(timedelta(hours=9))

PROD_BASE = "https://openapi.koreainvestment.com:9443"
VPS_BASE = "https://openapivts.koreainvestment.com:29443"


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip()
    return value if value else default


KIS_APP_KEY = _env("KIS_APP_KEY")
KIS_APP_SECRET = _env("KIS_APP_SECRET")
KIS_ENV = _env("KIS_ENV", "prod").lower()
if KIS_ENV not in ("prod", "vps"):
    KIS_ENV = "prod"
BASE_URL = VPS_BASE if KIS_ENV == "vps" else PROD_BASE

ALLOWED_ORIGINS = _env("ALLOWED_ORIGINS", "*")
try:
    CACHE_TTL_SEC = max(1.0, float(_env("CACHE_TTL_SEC", "20")))
except ValueError:
    CACHE_TTL_SEC = 20.0

MAX_CODES = 30
TOKEN_SAFETY_SEC = 600          # 만료 10분 전에 미리 재발급
TOKEN_COOLDOWN_SEC = 60         # 발급 실패 뒤 재시도 간격
RATE_LIMIT_PER_SEC = 16.0       # KIS 초당 20건 제한보다 여유 있게

CODE_RE = re.compile(r"^\d{6}$")
# 국내 ETF는 2023년 이후 영문이 섞인 6자리 코드(예: 0167A0)도 쓰인다 — ETF 조회는 둘 다 받는다.
ETF_CODE_RE = re.compile(r"^[0-9A-Z]{6}$")

# ---------------------------------------------------------------- ETF 일봉(네이버 금융)
# 국내 상장 ETF 1,194종 중 수집 데이터에 일봉이 없는 종목을 화면에서 바로 분석하려면
# 종목코드만으로 일봉이 필요하다. 네이버 금융 차트 XML 은 키 없이 호출되고 EUC-KR 로 온다.
NAVER_CHART_URL = "https://fchart.stock.naver.com/sise.nhn"
ETF_BARS_DEFAULT = 260          # 약 1년치 일봉(주말·휴일 제외)
ETF_BARS_MIN = 30
ETF_BARS_MAX = 600
ETF_CACHE_TTL_SEC = 600.0       # 같은 종목 재조회는 10분간 메모리에서 즉시 응답

ETF_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

INDICES: List[Tuple[str, str, str]] = [("KOSPI", "코스피", "0001"), ("KOSDAQ", "코스닥", "1001")]
# 시장별 투자자매매동향(시세) 파라미터: 시장코드 / 업종코드
MARKET_INVESTOR_CODE = {"KOSPI": ("KSP", "0001"), "KOSDAQ": ("KSQ", "1001")}
PROGRAM_MARKET_CODE = {"KOSPI": "1", "KOSDAQ": "4"}   # 프로그램매매 투자자매매동향(당일)


class KisError(Exception):
    """KIS 응답이 rt_cd != 0 이거나 통신이 실패했을 때."""

    def __init__(self, code: str, message: str, status: int = 0):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def num(value: Any) -> Optional[float]:
    """KIS 문자열 숫자(''·'-'·',' 포함)를 float 로. 값이 없으면 None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if text in ("", "-", "null", "None"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def eok(million_krw: Optional[float]) -> Optional[float]:
    """KIS 금액(백만원)을 억원으로. (1억원 = 100백만원)"""
    if million_krw is None:
        return None
    return round(million_krw / 100.0, 1)


def now_kst() -> datetime:
    return datetime.now(KST)


def market_open_now() -> bool:
    """평일 09:00~15:30(KST). 공휴일은 반영하지 않는다(README 참고)."""
    n = now_kst()
    if n.weekday() >= 5:
        return False
    minutes = n.hour * 60 + n.minute
    return 9 * 60 <= minutes < 15 * 60 + 30


def parse_codes(raw: str, warnings: List[str]) -> List[str]:
    codes: List[str] = []
    seen = set()
    for piece in (raw or "").split(","):
        code = piece.strip()
        if not code:
            continue
        if not CODE_RE.match(code):
            warnings.append("종목코드 형식이 아니어서 건너뜀: %s" % code[:12])
            continue
        if code in seen:
            continue
        seen.add(code)
        codes.append(code)
    if len(codes) > MAX_CODES:
        warnings.append("종목코드는 최대 %d개까지 조회합니다(요청 %d개)." % (MAX_CODES, len(codes)))
        codes = codes[:MAX_CODES]
    return codes


class RateLimiter:
    """호출 간 최소 간격을 두어 초당 호출 수를 지킨다(프로세스 안 단일 인스턴스)."""

    def __init__(self, per_sec: float) -> None:
        self._gap = 1.0 / max(1.0, per_sec)
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self._gap
        if delay > 0:
            await asyncio.sleep(delay)


class TTLCache:
    def __init__(self) -> None:
        self._data: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str) -> Any:
        item = self._data.get(key)
        if not item:
            return None
        expires, value = item
        if expires < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: float) -> None:
        self._data[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        self._data.clear()


class TokenManager:
    """KIS 접근토큰(1일 유효) 메모리 캐시. 만료 전 재발급만 하고, 실패 시 쿨다운을 둔다."""

    def __init__(self) -> None:
        self._token: str = ""
        self._expires_at: float = 0.0
        self._lock = asyncio.Lock()
        self._fail_until: float = 0.0
        self._last_error: str = ""

    @property
    def configured(self) -> bool:
        return bool(KIS_APP_KEY and KIS_APP_SECRET)

    @property
    def valid(self) -> bool:
        return bool(self._token) and time.time() < self._expires_at - TOKEN_SAFETY_SEC

    def invalidate(self) -> None:
        self._token = ""
        self._expires_at = 0.0

    async def get(self) -> str:
        if self.valid:
            return self._token
        if not self.configured:
            raise KisError("KIS_NOT_CONFIGURED", "KIS_APP_KEY / KIS_APP_SECRET 환경변수가 없습니다.")
        async with self._lock:
            if self.valid:
                return self._token
            if time.time() < self._fail_until:
                raise KisError("KIS_TOKEN_COOLDOWN", self._last_error or "토큰 발급 대기 중입니다.")
            try:
                token, expires_in = await _issue_token()
            except KisError as exc:
                self._fail_until = time.time() + TOKEN_COOLDOWN_SEC
                self._last_error = exc.message
                raise
            self._token = token
            self._expires_at = time.time() + max(300.0, expires_in)
            self._last_error = ""
            return self._token

    def status(self) -> Dict[str, Any]:
        return {"token_valid": self.valid, "token_error": self._last_error}


limiter = RateLimiter(RATE_LIMIT_PER_SEC)
cache = TTLCache()
tokens = TokenManager()

# ETF 일봉 메모리 캐시 — 코드:봉수 → (만료 epoch, 응답 본문)
_etf_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_ETF_SEM = asyncio.Semaphore(4)      # 네이버에 동시에 4건까지만(과도한 동시 요청 방지)

@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """첫 사용자 요청 지연을 줄이려고 토큰을 미리 발급한다. 실패해도 서버는 뜬다."""
    if tokens.configured:
        try:
            await tokens.get()
        except Exception:  # noqa: BLE001
            pass
    yield


app = FastAPI(title="Stock Insight Realtime (KIS)", version=VERSION, lifespan=lifespan)

_origins = [o.strip() for o in ALLOWED_ORIGINS.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


async def _issue_token() -> Tuple[str, float]:
    payload = {
        "grant_type": "client_credentials",
        "appkey": KIS_APP_KEY,
        "appsecret": KIS_APP_SECRET,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(BASE_URL + "/oauth2/tokenP", json=payload)
    except httpx.HTTPError as exc:
        raise KisError("KIS_TOKEN_NETWORK", "토큰 발급 통신 실패: %s" % type(exc).__name__)
    if resp.status_code != 200:
        raise KisError(
            "KIS_TOKEN_HTTP_%d" % resp.status_code,
            "토큰 발급 실패(HTTP %d). 앱키/시크릿과 KIS_ENV 를 확인하세요." % resp.status_code,
            resp.status_code,
        )
    try:
        body = resp.json()
    except ValueError:
        raise KisError("KIS_TOKEN_BODY", "토큰 응답을 해석할 수 없습니다.")
    token = str(body.get("access_token") or "")
    if not token:
        raise KisError("KIS_TOKEN_EMPTY", str(body.get("error_description") or "토큰이 비어 있습니다."))
    try:
        expires_in = float(body.get("expires_in") or 86400)
    except (TypeError, ValueError):
        expires_in = 86400.0
    return token, expires_in


async def kis_get(path: str, tr_id: str, params: Dict[str, str], retry_on_auth: bool = True) -> Dict[str, Any]:
    """KIS GET 호출. rt_cd != 0 이면 KisError, 401 이면 토큰을 버리고 한 번만 재시도한다."""
    token = await tokens.get()
    headers = {
        "authorization": "Bearer %s" % token,
        "appkey": KIS_APP_KEY,
        "appsecret": KIS_APP_SECRET,
        "tr_id": tr_id,
        "custtype": "P",
    }
    await limiter.wait()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(BASE_URL + path, headers=headers, params=params)
    except httpx.HTTPError as exc:
        raise KisError("KIS_NETWORK", "통신 실패(%s): %s" % (tr_id, type(exc).__name__))
    if resp.status_code == 401 and retry_on_auth:
        tokens.invalidate()
        return await kis_get(path, tr_id, params, retry_on_auth=False)
    if resp.status_code == 429:
        raise KisError("KIS_RATE_LIMIT", "KIS 호출 한도(초당 20건)를 넘었습니다.", 429)
    try:
        body = resp.json()
    except ValueError:
        raise KisError("KIS_BODY_%d" % resp.status_code, "응답을 해석할 수 없습니다(%s)." % tr_id, resp.status_code)
    if resp.status_code != 200:
        raise KisError(
            "KIS_HTTP_%d" % resp.status_code,
            str(body.get("msg1") or "HTTP %d (%s)" % (resp.status_code, tr_id)),
            resp.status_code,
        )
    if str(body.get("rt_cd", "0")) != "0":
        raise KisError(
            str(body.get("msg_cd") or "KIS_ERROR"),
            "%s: %s" % (tr_id, str(body.get("msg1") or "KIS 오류")),
        )
    return body


async def cached_call(key: str, ttl: float, coro_factory) -> Any:
    hit = cache.get(key)
    if hit is not None:
        return hit
    value = await coro_factory()
    cache.set(key, value, ttl)
    return value


def first_dict(payload: Any) -> Dict[str, Any]:
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        return payload[0]
    return {}


async def fetch_index(code: str) -> Dict[str, Any]:
    body = await kis_get(
        "/uapi/domestic-stock/v1/quotations/inquire-index-price",
        "FHPUP02100000",
        {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": code},
    )
    out = first_dict(body.get("output"))
    price = num(out.get("bstp_nmix_prpr"))
    if price is None:
        raise KisError("KIS_INDEX_EMPTY", "지수 현재가가 비어 있습니다(장 시작 전이거나 업종코드 오류).")
    rise = num(out.get("ascn_issu_cnt"))
    fall = num(out.get("down_issu_cnt"))
    return {
        "price": price,
        "change": num(out.get("bstp_nmix_prdy_vrss")),
        "change_pct": num(out.get("bstp_nmix_prdy_ctrt")),
        "volume": num(out.get("acml_vol")),
        "value_eok": eok(num(out.get("acml_tr_pbmn"))),
        "adv": rise,
        "dec": fall,
        "unchanged": num(out.get("stnr_issu_cnt")),
        "adr": (round(rise / fall, 2) if (rise is not None and fall) else None),
        "open": num(out.get("bstp_nmix_oprc")),
        "high": num(out.get("bstp_nmix_hgpr")),
        "low": num(out.get("bstp_nmix_lwpr")),
    }


async def fetch_investor_flows(market: str) -> Dict[str, Any]:
    mkt_code, sector_code = MARKET_INVESTOR_CODE[market]
    body = await kis_get(
        "/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market",
        "FHPTJ04030000",
        {"FID_INPUT_ISCD": mkt_code, "FID_INPUT_ISCD_2": sector_code},
    )
    out = first_dict(body.get("output"))
    return {
        "foreign_eok": eok(num(out.get("frgn_ntby_tr_pbmn"))),
        "institution_eok": eok(num(out.get("orgn_ntby_tr_pbmn"))),
        "individual_eok": eok(num(out.get("prsn_ntby_tr_pbmn"))),
        "foreign_qty": num(out.get("frgn_ntby_qty")),
        "institution_qty": num(out.get("orgn_ntby_qty")),
        "individual_qty": num(out.get("prsn_ntby_qty")),
    }


async def fetch_program_flows(market: str) -> Dict[str, Any]:
    body = await kis_get(
        "/uapi/domestic-stock/v1/quotations/investor-program-trade-today",
        "HHPPG046600C1",
        {"MRKT_DIV_CLS_CODE": PROGRAM_MARKET_CODE[market]},
    )
    rows = body.get("output1") or body.get("output") or []
    if isinstance(rows, dict):
        rows = [rows]
    arb = 0.0
    nonarb = 0.0
    investors: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        a = num(row.get("arbt_ntby_amt")) or 0.0
        n = num(row.get("nabt_ntby_amt")) or 0.0
        t = num(row.get("all_ntby_amt"))
        arb += a
        nonarb += n
        investors.append({
            "name": str(row.get("invr_cls_name") or row.get("invr_cls_code") or ""),
            "arb_eok": eok(a),
            "nonarb_eok": eok(n),
            "total_eok": eok(t if t is not None else a + n),
        })
    return {
        "arb_eok": eok(arb),
        "nonarb_eok": eok(nonarb),
        "total_eok": eok(arb + nonarb),
        "investors": investors[:8],
    }


async def fetch_stock_price(code: str) -> Dict[str, Any]:
    body = await kis_get(
        "/uapi/domestic-stock/v1/quotations/inquire-price",
        "FHKST01010100",
        {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code},
    )
    out = first_dict(body.get("output"))
    price = num(out.get("stck_prpr"))
    if price is None:
        raise KisError("KIS_PRICE_EMPTY", "%s 현재가가 비어 있습니다." % code)
    return {
        "code": code,
        "price": price,
        "change": num(out.get("prdy_vrss")),
        "change_pct": num(out.get("prdy_ctrt")),
        "volume": num(out.get("acml_vol")),
        "value_eok": eok(num(out.get("acml_tr_pbmn"))),
        "open": num(out.get("stck_oprc")),
        "high": num(out.get("stck_hgpr")),
        "low": num(out.get("stck_lwpr")),
    }


async def fetch_strength(code: str) -> Optional[float]:
    """체결강도 — 주식현재가 체결(FHKST01010300)의 최신 행 tday_rltv. 실패해도 None."""
    body = await kis_get(
        "/uapi/domestic-stock/v1/quotations/inquire-ccnl",
        "FHKST01010300",
        {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code},
    )
    rows = body.get("output2") or body.get("output") or []
    row = first_dict(rows)
    return num(row.get("tday_rltv"))


async def build_index_block(warnings: List[str]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, name, code in INDICES:
        try:
            live = await cached_call("idx:%s" % code, CACHE_TTL_SEC, lambda c=code: fetch_index(c))
            result[key] = dict(live, key=key, name=name, code=code)
        except KisError as exc:
            warnings.append("%s 지수: %s" % (name, exc.message))
        except Exception as exc:  # noqa: BLE001 — 어떤 오류도 500 으로 새지 않게
            warnings.append("%s 지수: 예기치 않은 오류(%s)" % (name, type(exc).__name__))
    return result


async def build_supply_block(warnings: List[str]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for market in ("KOSPI", "KOSDAQ"):
        block: Dict[str, Any] = {}
        try:
            flows = await cached_call(
                "inv:%s" % market, CACHE_TTL_SEC, lambda m=market: fetch_investor_flows(m)
            )
            block.update(flows)
        except KisError as exc:
            warnings.append("%s 투자자 수급: %s" % (market, exc.message))
        except Exception as exc:  # noqa: BLE001
            warnings.append("%s 투자자 수급: 예기치 않은 오류(%s)" % (market, type(exc).__name__))
        try:
            prog = await cached_call(
                "prog:%s" % market, max(CACHE_TTL_SEC, 60.0), lambda m=market: fetch_program_flows(m)
            )
            block["program"] = prog
        except KisError as exc:
            warnings.append("%s 프로그램 수급: %s" % (market, exc.message))
        except Exception as exc:  # noqa: BLE001
            warnings.append("%s 프로그램 수급: 예기치 않은 오류(%s)" % (market, type(exc).__name__))
        if block:
            result[market] = block
    return result


async def build_stock_block(codes: List[str], warnings: List[str]) -> List[Dict[str, Any]]:
    async def one(code: str) -> Optional[Dict[str, Any]]:
        try:
            live = await cached_call("px:%s" % code, CACHE_TTL_SEC, lambda c=code: fetch_stock_price(c))
        except KisError as exc:
            warnings.append("%s 현재가: %s" % (code, exc.message))
            return None
        except Exception as exc:  # noqa: BLE001
            warnings.append("%s 현재가: 예기치 않은 오류(%s)" % (code, type(exc).__name__))
            return None
        item = dict(live)
        try:
            strength = await cached_call(
                "cttr:%s" % code, max(CACHE_TTL_SEC, 30.0), lambda c=code: fetch_strength(c)
            )
            if strength is not None:
                item["strength"] = strength
        except KisError:
            pass        # 체결강도는 없어도 현재가는 보여 준다
        except Exception:  # noqa: BLE001
            pass
        return item

    results = await asyncio.gather(*[one(c) for c in codes]) if codes else []
    return [r for r in results if r]


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "name": "Stock Insight Realtime (KIS)",
        "version": VERSION,
        "docs": "/docs",
        "health": "/health",
        "snapshot": "/api/realtime/snapshot?codes=005930,000660",
        "etf_history": "/api/etf/history/069500",
    }


@app.get("/health")
def health() -> Dict[str, Any]:
    """KIS 토큰을 새로 발급하지 않는 가벼운 상태 확인."""
    return {
        "ok": True,
        "kis_configured": tokens.configured,
        "env": KIS_ENV,
        "token_valid": tokens.valid,
        "market_open": market_open_now(),
        "server_time_kst": now_kst().isoformat(timespec="seconds"),
        "cache_ttl_sec": CACHE_TTL_SEC,
        "version": VERSION,
    }


@app.get("/api/realtime/snapshot")
async def snapshot(codes: str = Query("", description="쉼표로 구분한 6자리 종목코드, 최대 30개")):
    warnings: List[str] = []
    code_list = parse_codes(codes, warnings)
    started = time.monotonic()
    payload: Dict[str, Any] = {
        "ok": True,
        "kis_configured": tokens.configured,
        "env": KIS_ENV,
        "market_open": market_open_now(),
        "server_time_kst": now_kst().isoformat(timespec="seconds"),
        "cache_ttl_sec": CACHE_TTL_SEC,
        "indices": {},
        "supply": {},
        "stocks": [],
        "warnings": warnings,
    }
    if not tokens.configured:
        warnings.append(
            "서버에 KIS_APP_KEY / KIS_APP_SECRET 이 없습니다. Railway 환경변수에 앱키를 넣고 재배포하면 "
            "실시간 시세가 켜집니다. 화면은 기존 수집 데이터로 그대로 동작합니다."
        )
        payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        return JSONResponse(payload)

    try:
        await tokens.get()
    except KisError as exc:
        warnings.append("접근토큰: %s" % exc.message)
        payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        return JSONResponse(payload)
    except Exception as exc:  # noqa: BLE001
        warnings.append("접근토큰: 예기치 않은 오류(%s)" % type(exc).__name__)
        payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        return JSONResponse(payload)

    indices, supply, stocks = await asyncio.gather(
        build_index_block(warnings),
        build_supply_block(warnings),
        build_stock_block(code_list, warnings),
    )
    payload["indices"] = indices
    payload["supply"] = supply
    payload["stocks"] = stocks
    if not indices and not supply and not stocks and not warnings:
        warnings.append("KIS 가 빈 응답을 돌려줬습니다. 잠시 뒤 다시 시도해 주세요.")
    payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    return JSONResponse(payload)


@app.get("/api/etf/history/{code}")
async def etf_history(code: str, count: int = Query(0, ge=0, le=ETF_BARS_MAX)):
    """국내 상장 ETF(6자리 코드)의 일봉 OHLCV 를 돌려준다. KIS 앱키 없이도 호출된다.

    · 화면(정적 페이지)이 1,194종 중 수집 데이터에 없는 ETF 를 골랐을 때 바로 차트를 그리는 용도다.
    · 응답은 {ok, code, name, count, bars:[{date,time,open,high,low,close,volume}], ...}.
    · 실패해도 화면이 깨지지 않도록 ok:false 와 message 를 담아 돌려준다(캐시는 성공만).
    """
    code_s = str(code or "").strip().upper()
    if not ETF_CODE_RE.match(code_s):
        return JSONResponse(
            {"ok": False, "code": code_s, "error": "BAD_CODE",
             "message": "6자리 종목코드(숫자·영문)만 조회할 수 있습니다."},
            status_code=400,
        )
    bars_n = int(count) if int(count or 0) >= ETF_BARS_MIN else ETF_BARS_DEFAULT
    bars_n = min(bars_n, ETF_BARS_MAX)
    cache_key = "%s:%d" % (code_s, bars_n)
    hit = _etf_cache.get(cache_key)
    if hit and hit[0] > time.time():
        payload = dict(hit[1])
        payload["cached"] = True
        payload["cache_age_sec"] = round(max(0.0, ETF_CACHE_TTL_SEC - (hit[0] - time.time())), 1)
        return JSONResponse(payload)

    started = time.monotonic()
    try:
        payload = await fetch_etf_bars(code_s, bars_n)
    except httpx.HTTPStatusError as exc:
        return JSONResponse(
            {"ok": False, "code": code_s, "error": "NAVER_HTTP_%s" % exc.response.status_code,
             "message": "네이버 금융이 응답하지 않습니다. 잠시 뒤 다시 시도해 주세요."},
            status_code=502,
        )
    except asyncio.TimeoutError:
        return JSONResponse(
            {"ok": False, "code": code_s, "error": "NAVER_TIMEOUT",
             "message": "네이버 금융 응답이 늦어 조회를 멈췄습니다. 잠시 뒤 다시 시도해 주세요."},
            status_code=504,
        )
    except httpx.HTTPError as exc:
        return JSONResponse(
            {"ok": False, "code": code_s, "error": "NAVER_NETWORK",
             "message": "네이버 금융 연결에 실패했습니다(%s)." % type(exc).__name__},
            status_code=502,
        )

    if payload.get("ok"):
        _etf_cache[cache_key] = (time.time() + ETF_CACHE_TTL_SEC, dict(payload))
        if len(_etf_cache) > 512:            # 무한히 쌓이지 않게 오래된 것부터 버린다
            for k in list(_etf_cache.keys())[:128]:
                if _etf_cache.get(k, (0, {}))[0] <= time.time():
                    _etf_cache.pop(k, None)
    payload["cached"] = False
    payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    status = 200 if payload.get("ok") else 404
    return JSONResponse(payload, status_code=status)


async def fetch_etf_bars(code: str, bars_n: int) -> Dict[str, Any]:
    """네이버 금융 차트 XML → 일봉 dict. 표준 라이브러리 파싱만 쓴다(새 패키지 없음)."""
    params = {"symbol": code, "timeframe": "day", "count": str(bars_n), "requestType": "0"}
    headers = {
        "User-Agent": ETF_UA,
        "Referer": "https://finance.naver.com/item/main.naver?code=%s" % code,
        "Accept": "*/*",
    }
    timeout = httpx.Timeout(9.0, connect=5.0)
    async with _ETF_SEM:
        async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
            resp = await client.get(NAVER_CHART_URL, params=params)
    resp.raise_for_status()
    text = _decode_naver_xml(resp.content)

    name_m = re.search(r"<chartdata[^>]*name=\"([^\"]*)\"", text)
    name = html.unescape(name_m.group(1)).strip() if name_m else ""
    rows = re.findall(r"<item data=\"([^\"]+)\"", text)

    bars: List[Dict[str, Any]] = []
    for row in rows:
        parts = row.split("|")
        if len(parts) < 6:
            continue
        date_s = parts[0].strip()
        if len(date_s) != 8 or not date_s.isdigit():
            continue
        try:
            day = datetime(int(date_s[:4]), int(date_s[4:6]), int(date_s[6:8]), tzinfo=timezone.utc)
            open_p = float(parts[1])
            high_p = float(parts[2])
            low_p = float(parts[3])
            close_p = float(parts[4])
            vol = float(parts[5] or 0)
        except (TypeError, ValueError):
            continue
        if close_p <= 0:
            continue
        bars.append({
            "date": "%s-%s-%s" % (date_s[:4], date_s[4:6], date_s[6:8]),
            "time": int(day.timestamp()),
            "open": open_p, "high": high_p, "low": low_p, "close": close_p, "volume": vol,
        })

    if not bars:
        return {"ok": False, "code": code, "name": name, "error": "NO_DATA",
                "message": "이 코드의 일봉을 네이버 금융에서 찾지 못했습니다. ETF 코드가 맞는지 확인해 주세요."}

    bars.sort(key=lambda b: b["time"])
    if len(bars) > bars_n:
        bars = bars[-bars_n:]
    return {
        "ok": True,
        "code": code,
        "name": name,
        "market": "KR",
        "asset_type": "ETF",
        "timeframe": "day",
        "count": len(bars),
        "requested": bars_n,
        "first_date": bars[0]["date"],
        "last_date": bars[-1]["date"],
        "bars": bars,
        "source": "finance.naver.com (fchart XML)",
        "ttl_sec": ETF_CACHE_TTL_SEC,
        "fetched_at": now_kst().isoformat(timespec="seconds"),
        "note": "당일 봉은 장중이면 잠정치입니다.",
    }


def _decode_naver_xml(raw: bytes) -> str:
    """네이버 차트 XML 은 EUC-KR 로 오지만 UTF-8 로 오는 경우도 있어 둘 다 받는다."""
    for enc in ("euc-kr", "cp949", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


@app.get("/api/realtime/debug/{tr}")
async def debug_tr(tr: str, market: str = Query("KOSPI")) -> Dict[str, Any]:
    """TR 원본 응답 확인용(키가 설정된 서버에서만 의미 있음). 실제 배포 화면은 쓰지 않는다."""
    paths = {
        "index": ("/uapi/domestic-stock/v1/quotations/inquire-index-price", "FHPUP02100000",
                  {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": "0001"}),
        "investor": ("/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market",
                     "FHPTJ04030000",
                     dict(zip(("FID_INPUT_ISCD", "FID_INPUT_ISCD_2"), MARKET_INVESTOR_CODE.get(market, ("KSP", "0001"))))),
        "program": ("/uapi/domestic-stock/v1/quotations/investor-program-trade-today", "HHPPG046600C1",
                    {"MRKT_DIV_CLS_CODE": PROGRAM_MARKET_CODE.get(market, "1")}),
    }
    if tr not in paths:
        return {"ok": False, "error": "지원하지 않는 TR: %s" % tr}
    path, tr_id, params = paths[tr]
    try:
        body = await kis_get(path, tr_id, params)
    except KisError as exc:
        return {"ok": False, "error": exc.message, "code": exc.code}
    return {"ok": True, "tr_id": tr_id, "params": params, "body": body}

