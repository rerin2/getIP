"""CDN 판별 (증거 E2). 대상에 접속하지 않고 이미 가진 정보(ASN, 역방향 DNS)만 쓴다.

공식 IP 대역 파일 대신 ASN을 쓰는 이유(5단계 결정): ip-api가 ASN을 이미 주므로 내려받아 갱신할 목록이 없다.
CloudFront는 ASN(AS16509)이 EC2와 같아 ASN으로 못 가르므로 역방향 DNS(*.r.cloudfront.net)로 찾는다.
"""

import re  # 이름 패턴
from dataclasses import dataclass  # 결과 묶음
from typing import Optional  # 타입 표기

from getip.models import GeoInfo  # 위치 DB 결과


@dataclass(frozen=True)  # 생성 후 변경 불가
class CdnInfo:
    """CDN 판별 결과."""

    provider: str  # 사업자 이름 (예: "Cloudflare")
    db_reliable: bool  # DB 위치를 믿을 수 있는지. False면 같은 IP가 여러 곳에서 응답하거나 DB가 본사 주소를 적음
    source: str  # 판별 근거: "asn" | "reverse_dns"
    pop: Optional[str] = None  # 역방향 DNS에 거점 코드가 있으면 그 코드 (예: "ICN")


# ASN 번호 → (사업자, DB 위치 신뢰 여부). 실측(2026-12-08): Cloudflare·Fastly·Google은 DB가 미국·캐나다인데 실제 접속은 서울
_ASN_TABLE = {
    13335: ("Cloudflare", False),  # 애니캐스트
    209242: ("Cloudflare", False),  # Cloudflare Spectrum 등
    54113: ("Fastly", False),  # 거점 IP가 DB에는 본사 근처로 나옴
    15169: ("Google", False),  # 구글 서비스 앞단 (일부 애니캐스트, DB는 미국으로 나옴)
    19551: ("Imperva", False),  # Incapsula 애니캐스트 (4단계 실측에서 상한 초과)
    15133: ("Edgio", False),  # 옛 Edgecast 애니캐스트
    16625: ("Akamai", True),  # 유니캐스트 서버가 사용자 근처에 있어 DB가 대체로 맞음 (실측: 용인·영동)
    20940: ("Akamai", True),  # Akamai 국제망
}

_ASN_NUMBER = re.compile(r"^AS(\d+)\b")  # "AS13335 Cloudflare, Inc." → 13335
_CLOUDFRONT_PTR = re.compile(r"\.([a-z]{3})\d+(?:-[a-z0-9]+)?\.r\.cloudfront\.net$")  # server-1-2-3-4.icn57.r.cloudfront.net → icn
_PTR_SUFFIXES = (
    (".akamaitechnologies.com", "Akamai", True),  # a23-49-205-28.deploy.static.akamaitechnologies.com
    (".1e100.net", "Google", False),  # 구글 서버
)


def asn_number(asn: Optional[str]) -> Optional[int]:
    """ASN 글자에서 번호만. 형식이 다르면 None."""
    match = _ASN_NUMBER.match(asn or "")  # 앞부분 확인
    return int(match.group(1)) if match else None  # 번호


def from_reverse_dns(name: Optional[str]) -> Optional[CdnInfo]:
    """역방향 DNS 이름으로 판별. 모르는 이름이면 None."""
    if not name:  # 이름 없음
        return None  # 판별 불가
    name = name.lower().rstrip(".")  # 비교하기 쉽게
    match = _CLOUDFRONT_PTR.search(name)  # CloudFront 거점 이름
    if match:  # 거점 코드 포함
        return CdnInfo("CloudFront", False, "reverse_dns", match.group(1).upper())  # IP가 속한 거점
    for suffix, provider, reliable in _PTR_SUFFIXES:  # 다른 사업자
        if name.endswith(suffix):  # 이름 끝이 일치
            return CdnInfo(provider, reliable, "reverse_dns")  # 거점 코드 없음
    return None  # 모름


def detect(geo: Optional[GeoInfo], reverse_dns: Optional[str]) -> Optional[CdnInfo]:
    """CDN이면 판별 결과, 아니거나 모르면 None. 거점 코드를 주는 역방향 DNS를 ASN보다 먼저 본다."""
    by_name = from_reverse_dns(reverse_dns)  # 역방향 DNS
    if by_name and by_name.pop:  # 거점 코드까지 알면
        return by_name  # 가장 구체적
    number = asn_number(geo.asn if geo else None)  # ASN 번호
    if number in _ASN_TABLE:  # 아는 CDN
        provider, reliable = _ASN_TABLE[number]  # 이름, 신뢰 여부
        return CdnInfo(provider, reliable, "asn")  # ASN 근거
    return by_name  # 이름으로만 안 경우 (없으면 None)
