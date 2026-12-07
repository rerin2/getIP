"""엣지 힌트 (증거 E3): 대상 IP에 HTTP HEAD를 보내 CDN 거점 헤더에서 공항 코드를 읽는다.

실측(2026-12-08): 도메인 없이 IP로만 보내도 거점 헤더가 온다(403·500 응답이어도 됨).
  Cloudflare  CF-RAY: a664b030dc4257d8-ICN
  CloudFront  X-Amz-Cf-Pop: ICN57-P6
  Fastly      X-Served-By: cache-icn1450065-ICN   (중계 거점이 여럿이면 쉼표로 이어지고 마지막이 내 쪽 거점)
HTTPS가 아니라 80 포트를 쓰는 이유: IP로 TLS 접속하면 SNI가 없어 CDN이 연결을 거부한다. 헤더만 보면 되므로 평문으로 충분하다.
대상 서버 로그에 내 IP가 남으므로 사용자가 [접속 측정]을 눌렀을 때만 실행한다 (D3).
"""

import ipaddress  # IPv6 주소 괄호 처리
import re  # 헤더 패턴
from datetime import datetime, timezone  # 확인 시각
from typing import Mapping, Optional, Tuple  # 타입 표기

import requests  # HTTP 요청

from getip import config  # 대기 시간
from getip.models import EdgeReport  # 결과 데이터 클래스

_CF_RAY = re.compile(r"^[0-9a-f]+-([A-Z]{3})$", re.IGNORECASE)  # "a664b030dc4257d8-ICN"
_CF_POP = re.compile(r"^([A-Z]{3})\d", re.IGNORECASE)  # "ICN57-P6" → ICN
_FASTLY = re.compile(r"^cache-[a-z0-9-]*?-([A-Z]{3})$", re.IGNORECASE)  # "cache-icn1450065-ICN" → ICN


def parse_headers(headers: Mapping[str, str]) -> Optional[Tuple[str, str, str]]:
    """헤더에서 (사업자, 거점 코드, 근거 헤더 원문)을 찾는다. 없으면 None. headers는 대소문자를 구분하지 않는 사전이어야 한다."""
    ray = (headers.get("CF-RAY") or "").strip()  # Cloudflare
    match = _CF_RAY.match(ray)  # 끝 세 글자
    if match:  # 거점 코드 있음
        return "Cloudflare", match.group(1).upper(), f"CF-RAY: {ray}"  # 결과
    pop = (headers.get("X-Amz-Cf-Pop") or "").strip()  # CloudFront
    match = _CF_POP.match(pop)  # 앞 세 글자
    if match:  # 거점 코드 있음
        return "CloudFront", match.group(1).upper(), f"X-Amz-Cf-Pop: {pop}"  # 결과
    served = (headers.get("X-Served-By") or "").strip()  # Fastly
    last = served.split(",")[-1].strip()  # 마지막 항목이 내 쪽 거점
    match = _FASTLY.match(last)  # 끝 세 글자
    if match:  # 거점 코드 있음
        return "Fastly", match.group(1).upper(), f"X-Served-By: {served}"  # 결과
    return None  # 거점 헤더 없음


def _url(ip: str) -> str:
    """IP로 접속할 주소. IPv6는 대괄호로 감싼다."""
    host = f"[{ip}]" if ipaddress.ip_address(ip).version == 6 else ip  # 주소 형식
    return f"http://{host}/"  # 80 포트, 루트 경로


def _now() -> datetime:
    """현재 시각(UTC)."""
    return datetime.now(timezone.utc)  # 시간대 포함


def probe(ip: str, timeout: float = config.EDGE_TIMEOUT_SEC) -> EdgeReport:
    """대상 IP에 HEAD 한 번을 보내 거점을 확인한다. 실패해도 예외 없이 status로 알린다."""
    try:
        response = requests.head(_url(ip), timeout=timeout, allow_redirects=False)  # 리디렉션은 따라가지 않음 (다른 서버로 갈 수 있음)
    except requests.RequestException as exc:  # 80 포트 닫힘, 시간 초과 등
        reason = "응답 시간 초과" if isinstance(exc, requests.Timeout) else "80 포트 연결 실패"  # 짧은 사유
        return EdgeReport(measured_at=_now(), status="error", message=f"{reason} — HTTP로 응답하지 않는 서버입니다.")  # 실패
    server = response.headers.get("Server")  # 사업자 짐작용
    found = parse_headers(response.headers)  # 거점 헤더 찾기
    if found is None:  # 헤더 없음
        return EdgeReport(measured_at=_now(), status="no_hint", server=server, http_status=response.status_code,
                          message="응답에 CDN 거점 헤더가 없습니다.")  # 거점 모름
    provider, code, header = found  # 찾은 값
    return EdgeReport(measured_at=_now(), status="found", provider=provider, code=code, header=header,
                      server=server, http_status=response.status_code)  # 성공


def skipped() -> EdgeReport:
    """사설 IP라 확인하지 않았다는 결과."""
    return EdgeReport(measured_at=_now(), status="skipped", message="사설·특수 주소라 CDN 거점을 확인하지 않았습니다.")  # 건너뜀
