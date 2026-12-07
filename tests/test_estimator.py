"""위치 추정 규칙(getip.estimate.estimator, 설계 4.5절) 테스트. 가짜 증거만 넣고 네트워크를 쓰지 않는다."""

from datetime import datetime, timezone  # 측정 시각

from conftest import make_geo  # 테스트용 위치 정보
from getip.estimate.estimator import estimate  # 대상
from getip.models import EdgeReport, Hop, LatencyReport, LatencyResult, LookupResult, Origin, Target, TraceReport  # 데이터 클래스

NOW = datetime(2026, 12, 8, tzinfo=timezone.utc)  # 고정 시각
SEOUL = Origin(37.5665, 126.9780, "manual")  # 측정 위치
CLOUDFLARE_TORONTO = make_geo("162.159.137.232", city="Toronto", country_code="CA", lat=43.65, lon=-79.38,
                              asn="AS13335 Cloudflare, Inc.")  # 실측: Cloudflare IP의 DB 위치
ASHBURN = make_geo("5.6.7.8", city="Ashburn", country_code="US", lat=39.04, lon=-77.49)  # 서울에서 약 11,000km
BUSAN = make_geo("5.6.7.9", city="Busan", country_code="KR", lat=35.18, lon=129.08)  # 서울에서 약 325km


def make_result(geo=None, ip="1.2.3.4", rdns=None, rtt=None, origin=SEOUL, edge=None, hops=None):
    """증거를 골라 넣은 조회 결과."""
    latency = LatencyReport(NOW, origin, [LatencyResult("icmp", [rtt], 1, rtt, 0.0)]) if rtt is not None else None  # 지연
    trace = TraceReport(NOW, origin, hops, "done") if hops is not None else None  # 경로
    return LookupResult(Target(ip, ip, True), ip, [ip], geo, rdns, latency=latency, trace=trace, edge=edge)  # 결과


def edge_found(code="ICN", provider="Cloudflare"):
    """거점을 찾은 엣지 확인 결과."""
    return EdgeReport(NOW, "found", provider, code, f"CF-RAY: abc-{code}", "cloudflare", 403)  # 헤더 확인


# --- 규칙 1: 접속 거점 ---

def test_rule1_edge_header_beats_db():
    est = estimate(make_result(CLOUDFLARE_TORONTO, rtt=3.0, edge=edge_found()))  # 토론토 DB + 서울 거점
    assert est.basis == "edge" and est.confidence == "high" and est.db_status == "ignored"  # 거점 채택, DB 버림
    assert 37 < est.lat < 38 and "ICN" in est.label and est.cdn == "Cloudflare" and est.is_anycast  # 인천 좌표
    roles = {ev.kind: ev.role for ev in est.evidences}  # 근거 역할
    assert roles["edge"] == "chosen" and roles["geo_db"] == "rejected" and roles["rtt"] == "check"  # 채택·제외·검증
    assert any("원본 서버" in w for w in est.warnings)  # 한계 안내


def test_rule1_cloudfront_pop_from_reverse_dns_without_measuring():
    geo = make_geo(asn="AS16509 Amazon.com, Inc.", city="Ashburn", lat=39.04, lon=-77.49)  # DB는 미국
    est = estimate(make_result(geo, rdns="server-3-170-221-92.icn57.r.cloudfront.net"))  # 접속 측정 없음
    assert est.basis == "edge" and est.confidence == "high" and est.cdn == "CloudFront"  # 역방향 DNS만으로 거점
    assert est.max_radius_km is None  # 지연을 재지 않음


def test_rule1_edge_beyond_rtt_lowers_confidence():
    london = Origin(51.5, -0.12, "manual")  # 측정 위치가 런던이라고 잘못 지정된 경우
    est = estimate(make_result(CLOUDFLARE_TORONTO, rtt=2.0, origin=london, edge=edge_found()))  # 상한 200km인데 거점은 서울
    assert est.basis == "edge" and est.confidence == "medium"  # 낮춤
    assert any("거리보다 멉니다" in w for w in est.warnings)  # 확인 안내


def test_rule1_unknown_airport_code_falls_back():
    est = estimate(make_result(CLOUDFLARE_TORONTO, edge=edge_found("ZZZ")))  # 표에 없는 코드
    assert est.basis == "none" and est.lat is None  # 좌표를 모르므로 거점 채택 불가
    assert any(ev.kind == "edge" and "ZZZ" in ev.summary for ev in est.evidences)  # 코드는 근거로 남김


# --- 규칙 2: 거점 모르는 CDN ---

def test_rule2_cdn_without_measurement_is_unknown_with_hint():
    est = estimate(make_result(CLOUDFLARE_TORONTO))  # 일반 조회만
    assert est.confidence == "unknown" and est.db_status == "ignored" and est.lat is None  # DB 버림
    assert "[접속 측정]" in est.hint and est.is_anycast  # 버튼 안내


def test_rule2_cdn_with_rtt_only_gives_radius():
    est = estimate(make_result(CLOUDFLARE_TORONTO, rtt=3.0, edge=EdgeReport(NOW, "no_hint", message="거점 헤더 없음")))  # 헤더 없음
    assert est.basis == "rtt" and est.confidence == "low" and est.lat is None and est.max_radius_km == 300  # 반경만
    assert "[경로 추적]" in est.hint  # 다음 할 일


def test_rule2_cdn_last_hop_near_target():
    hops = [Hop(1, "10.0.0.1", 1.0), Hop(2, "9.9.9.1", 2.0, geo=make_geo("9.9.9.1")), Hop(3, CLOUDFLARE_TORONTO.ip, 3.5)]  # 서울 홉 → 대상
    est = estimate(make_result(CLOUDFLARE_TORONTO, ip=CLOUDFLARE_TORONTO.ip, hops=hops))  # 지연 측정 없이 추적만
    assert est.basis == "last_hop" and est.confidence == "medium"  # 대상과 1.5ms 차이 → 근처
    assert est.lat == 37.5 and "[접속 측정]" in est.hint  # 홉 좌표, 거점 확인하면 더 정확하다는 안내는 유지


# --- 규칙 3: 일반 IP, DB가 지연과 맞음 ---

def test_rule3_db_unverified_without_rtt():
    est = estimate(make_result(make_geo()))  # 서울 DB, 측정 없음
    assert est.basis == "geo_db" and est.confidence == "medium" and est.db_status == "unverified"  # 미검증
    assert est.cdn is None and "[접속 측정]" in est.hint  # 검증 안내


def test_rule3_db_inside_typical_radius_is_high():
    est = estimate(make_result(make_geo(), rtt=5.0))  # 서울 DB, 서울에서 5ms
    assert est.basis == "geo_db" and est.confidence == "high" and est.db_status == "ok"  # 채택


def test_rule3_db_between_typical_and_upper_is_medium():
    est = estimate(make_result(BUSAN, rtt=4.0))  # 325km, 현실 260km < 거리 < 상한 400km
    assert est.basis == "geo_db" and est.confidence == "medium" and est.db_status == "ok"  # 가능하지만 빠듯


def test_rule3_akamai_keeps_db():
    est = estimate(make_result(make_geo(asn="AS16625 Akamai Technologies, Inc."), rtt=5.0))  # Akamai, 서울
    assert est.basis == "geo_db" and est.confidence == "high" and est.cdn == "Akamai" and not est.is_anycast  # DB 그대로


# --- 규칙 4: DB가 물리적으로 불가능 ---

def test_rule4_db_beyond_upper_is_suspect():
    est = estimate(make_result(ASHBURN, rtt=5.0))  # 11,000km인데 5ms (상한 500km)
    assert est.db_status == "suspect" and est.basis == "rtt" and est.confidence == "low" and est.is_anycast  # 반경으로 대체
    assert any(ev.kind == "geo_db" and ev.role == "rejected" for ev in est.evidences)  # DB 제외
    assert any("애니캐스트" in w for w in est.warnings)  # 경고


def test_rule4_skips_hop_outside_radius():
    hops = [Hop(1, "9.9.9.2", 1.0, geo=make_geo("9.9.9.2")), Hop(2, "9.9.9.3", 4.0, geo=ASHBURN)]  # 마지막 홉 위치가 상한 밖
    est = estimate(make_result(ASHBURN, rtt=5.0, hops=hops))  # 대상도 DB가 틀림
    assert est.basis == "last_hop" and est.lat == 37.5  # 상한 안의 앞 홉(서울)을 씀
    assert est.confidence == "low"  # 대상과 4ms 차이 → 근처라고 보기 어려움


# --- 규칙 5: DB 없음 ---

def test_rule5_nothing_is_unknown():
    est = estimate(make_result(None))  # 아무 정보 없음
    assert est.basis == "none" and est.confidence == "unknown" and est.db_status == "none" and est.lat is None  # 추정 불가


def test_rule5_rtt_only():
    est = estimate(make_result(make_geo(lat=None, lon=None), rtt=10.0))  # 좌표 없는 DB + 지연
    assert est.basis == "rtt" and est.confidence == "low" and est.max_radius_km == 1000  # 반경만
