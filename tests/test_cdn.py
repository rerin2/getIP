"""CDN 판별(getip.cdn.detect), 엣지 헤더 해석(getip.cdn.edge_hint), 공항 표(getip.cdn.airports) 테스트. 네트워크를 쓰지 않는다."""

from requests.structures import CaseInsensitiveDict  # 실제 응답 헤더와 같은 대소문자 무시 사전

from conftest import make_geo  # 테스트용 위치 정보
from getip.cdn import airports, detect, edge_hint  # 대상

# 2026-12-08 서울에서 http://IP/ 에 HEAD를 보내 받은 실제 헤더 (설계 9절)
CLOUDFLARE = {"Server": "cloudflare", "CF-RAY": "a664b030dc4257d8-ICN"}  # 403
CLOUDFRONT = {"Server": "CloudFront", "X-Amz-Cf-Pop": "ICN57-P6", "X-Cache": "Error from cloudfront"}  # 403
FASTLY = {"Server": "Varnish", "X-Served-By": "cache-icn1450065-ICN"}  # 500 Domain Not Found
FASTLY_SHIELD = {"X-Served-By": "cache-iad-kjyo7100044-IAD, cache-icn1450037-ICN"}  # 중계 거점이 있으면 마지막이 내 쪽
AKAMAI = {"Server": "AkamaiGHost"}  # 400, 거점 헤더 없음


# --- 엣지 헤더 ---

def test_parse_real_headers():
    assert edge_hint.parse_headers(CaseInsensitiveDict(CLOUDFLARE)) == ("Cloudflare", "ICN", "CF-RAY: a664b030dc4257d8-ICN")  # 끝 세 글자
    assert edge_hint.parse_headers(CaseInsensitiveDict(CLOUDFRONT))[:2] == ("CloudFront", "ICN")  # 앞 세 글자
    assert edge_hint.parse_headers(CaseInsensitiveDict(FASTLY))[:2] == ("Fastly", "ICN")  # 끝 세 글자
    assert edge_hint.parse_headers(CaseInsensitiveDict(FASTLY_SHIELD))[:2] == ("Fastly", "ICN")  # 중계 거점(IAD)이 아니라 마지막
    assert edge_hint.parse_headers(CaseInsensitiveDict(AKAMAI)) is None  # 거점 정보 없음


def test_parse_ignores_lowercase_names_and_bad_values():
    assert edge_hint.parse_headers(CaseInsensitiveDict({"cf-ray": "abc123-nrt"}))[:2] == ("Cloudflare", "NRT")  # 헤더 이름·값 대소문자 무관
    assert edge_hint.parse_headers(CaseInsensitiveDict({"CF-RAY": "not-a-ray-value"})) is None  # 형식이 다르면 무시
    assert edge_hint.parse_headers(CaseInsensitiveDict({})) is None  # 헤더 없음


def test_url_brackets_ipv6():
    assert edge_hint._url("1.2.3.4") == "http://1.2.3.4/"  # IPv4
    assert edge_hint._url("2606:4700::1111") == "http://[2606:4700::1111]/"  # IPv6는 대괄호


# --- CDN 판별 ---

def test_detect_by_asn():
    cf = detect.detect(make_geo(asn="AS13335 Cloudflare, Inc."), None)  # Cloudflare ASN
    assert cf.provider == "Cloudflare" and not cf.db_reliable and cf.source == "asn"  # DB 못 믿음
    akamai = detect.detect(make_geo(asn="AS16625 Akamai Technologies, Inc."), None)  # Akamai
    assert akamai.provider == "Akamai" and akamai.db_reliable  # 유니캐스트라 DB 대체로 맞음
    assert detect.detect(make_geo(asn="AS64500 Example"), None) is None  # 모르는 ASN
    assert detect.detect(None, None) is None  # 정보 없음


def test_detect_cloudfront_pop_from_reverse_dns():
    info = detect.detect(make_geo(asn="AS16509 Amazon.com, Inc."), "server-3-170-221-92.icn57.r.cloudfront.net")  # EC2와 같은 ASN
    assert info.provider == "CloudFront" and info.pop == "ICN" and info.source == "reverse_dns"  # 이름에서 거점까지
    assert detect.detect(make_geo(asn="AS16509 Amazon.com, Inc."), "ec2-13-124-199-1.ap-northeast-2.compute.amazonaws.com") is None  # EC2는 CDN 아님


def test_detect_reverse_dns_suffix_when_asn_unknown():
    info = detect.detect(make_geo(asn=None), "a23-49-205-28.deploy.static.akamaitechnologies.com")  # ASN 없음
    assert info.provider == "Akamai" and info.source == "reverse_dns"  # 이름으로 판별


def test_asn_number():
    assert detect.asn_number("AS13335 Cloudflare, Inc.") == 13335  # 번호
    assert detect.asn_number("Cloudflare") is None and detect.asn_number(None) is None  # 형식 다름


# --- 공항 표 ---

def test_airport_table_has_cdn_codes():
    icn = airports.lookup("icn")  # 소문자도 찾음
    assert icn.city == "Seoul" and icn.country_code == "KR" and 37 < icn.lat < 38  # 인천공항
    for code in ("NRT", "FRA", "IAD", "SIN", "LHR", "TYO"):  # 주요 거점 + 도시 묶음 코드
        assert airports.lookup(code) is not None, code  # 표에 있음
    assert airports.lookup("ZZZ") is None and airports.lookup(None) is None  # 없는 코드
