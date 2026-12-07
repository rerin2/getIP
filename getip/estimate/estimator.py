"""위치 추정 (설계 4.5절). 저장된 증거로 추정 위치·신뢰도·근거를 계산하는 순수 함수. 네트워크를 쓰지 않는다.

규칙 (위가 우선):
  1. 접속 거점 코드가 있음(엣지 헤더 또는 CloudFront 역방향 DNS) → 그 도시, 신뢰도 high
  2. DB를 믿을 수 없는 CDN인데 거점 모름 → DB 버림, 마지막 홉 또는 지연 반경으로 대체
  3. 일반 IP, DB 위치가 지연 상한 안 → DB 채택 (현실 반경 안이면 high, 아니면 medium, 측정 안 했으면 medium)
  4. 일반 IP, DB 위치가 지연 상한 밖(물리적으로 불가능) → DB 의심, 2번처럼 대체
  5. DB 좌표 없음 → 마지막 홉 + 지연 반경, 둘 다 없으면 unknown
결과를 저장하지 않고 볼 때마다 계산하므로, 규칙이나 공항 표를 고치면 옛 기록에도 바로 반영된다.
"""

from typing import Callable, List, Optional, Tuple  # 타입 표기

from getip import config  # 홉 근접 기준
from getip.cdn import airports  # 거점 코드 → 좌표
from getip.cdn.detect import CdnInfo, detect  # CDN 판별
from getip.estimate import geomath  # 거리·반경
from getip.models import Evidence, GeoInfo, Hop, LocationEstimate, LookupResult, Origin  # 데이터 클래스

FindAirport = Callable[[Optional[str]], Optional[airports.Airport]]  # 공항 찾기 함수 모양 (테스트에서 바꿈)


def _place(geo: GeoInfo) -> str:
    """위치 DB 결과의 짧은 이름 (예: "Seoul, KR")."""
    return ", ".join(p for p in (geo.city, geo.country_code or geo.country) if p) or "위치 이름 없음"  # 있는 것만


def _km(value: float) -> str:
    """1234.5 → "1,235 km"."""
    return f"{round(value):,} km"  # 천 단위 쉼표


def _has_point(geo: Optional[GeoInfo]) -> bool:
    """좌표가 있는 위치인지."""
    return geo is not None and geo.lat is not None and geo.lon is not None  # 둘 다 있어야 함


class _Rtt:
    """지연 측정에서 얻은 반경. 측정하지 않았거나 측정 위치를 모르면 known=False."""

    def __init__(self, result: LookupResult):
        report = result.latency  # 측정 결과
        self.ms: Optional[float] = report.min_ms if report else None  # 최소 지연
        self.origin: Optional[Origin] = report.origin if report else None  # 측정 위치 (원의 중심)
        self.known = self.ms is not None and self.origin is not None  # 반경 판정 가능 여부
        self.upper = geomath.rtt_upper_km(self.ms) if self.ms is not None else None  # 물리적 상한
        self.typical = geomath.rtt_typical_km(self.ms) if self.ms is not None else None  # 현실 추정

    def distance(self, lat: float, lon: float) -> Optional[float]:
        """측정 위치에서 그 좌표까지 거리. 판정할 수 없으면 None."""
        if not self.known:  # 근거 없음
            return None  # 모름
        return geomath.haversine_km(self.origin.lat, self.origin.lon, lat, lon)  # 대권 거리

    def beyond_upper(self, lat: float, lon: float) -> bool:
        """그 좌표가 물리적 상한 밖인지 (판정할 수 없으면 False)."""
        distance = self.distance(lat, lon)  # 거리
        return distance is not None and distance > self.upper  # 상한 밖


def _edge_pop(result: LookupResult, cdn: Optional[CdnInfo]) -> Tuple[Optional[str], Optional[str], str]:
    """(사업자, 거점 코드, 근거 설명). 엣지 헤더가 역방향 DNS보다 우선. 없으면 (None, None, "")."""
    edge = result.edge  # 엣지 확인 결과
    if edge and edge.status == "found" and edge.code:  # 헤더로 확인
        return edge.provider, edge.code, f"응답 헤더 {edge.header}"  # 접속 측정 결과
    if cdn and cdn.pop:  # 역방향 DNS에 거점 코드 (CloudFront)
        return cdn.provider, cdn.pop, f"역방향 DNS {result.reverse_dns}"  # 대상에 접속하지 않고 얻은 근거
    return None, None, ""  # 없음


def _last_hop(result: LookupResult, rtt: _Rtt) -> Optional[Tuple[Hop, Optional[float]]]:
    """대상 직전의 위치를 아는 홉과, 대상과의 지연 차이(ms, 모르면 None). 지연 상한 밖의 홉은 제외."""
    trace = result.trace  # 경로 추적
    if trace is None:  # 추적 안 함
        return None  # 없음
    target_rtt = rtt.ms  # 대상 지연 (지연 측정 우선)
    for hop in trace.hops:  # 추적에서 대상에 도달했다면 그 홉의 지연도 쓸 수 있음
        if hop.ip == result.ip and hop.rtt_ms is not None and target_rtt is None:  # 측정값이 없을 때만
            target_rtt = hop.rtt_ms  # 대체
    candidates = [h for h in trace.hops if h.ip and h.ip != result.ip and _has_point(h.geo)]  # 위치를 아는 중간 홉
    for hop in reversed(candidates):  # 대상에 가까운 것부터
        if rtt.beyond_upper(hop.geo.lat, hop.geo.lon):  # 지연상 대상이 거기 있을 수 없음
            continue  # 다음 후보
        gap = target_rtt - hop.rtt_ms if target_rtt is not None and hop.rtt_ms is not None else None  # 지연 차이
        return hop, gap  # 채택
    return None  # 쓸 홉 없음


def _fallback(result: LookupResult, rtt: _Rtt, evidences: List[Evidence]) -> dict:
    """DB를 쓸 수 없을 때: 마지막 홉 → 지연 반경 → 추정 불가 순으로 대체한다. LocationEstimate 인자 일부를 돌려준다."""
    found = _last_hop(result, rtt)  # 마지막 홉
    if found:  # 홉 있음
        hop, gap = found  # 홉, 지연 차이
        near = gap is not None and gap <= config.ESTIMATE_NEAR_HOP_MS  # 대상 바로 앞인지
        gap_text = f"대상과 지연 차이 {gap:.1f} ms" if gap is not None else "대상과 지연 차이 모름"  # 설명
        evidences.append(Evidence("last_hop", f"마지막 응답 홉 {hop.ip}: {_place(hop.geo)} ({gap_text})", "chosen",
                                  hop.geo.lat, hop.geo.lon))  # 근거
        return dict(lat=hop.geo.lat, lon=hop.geo.lon, label=f"{_place(hop.geo)} 부근 (마지막 응답 홉)",
                    confidence="medium" if near else "low", basis="last_hop")  # 홉 위치
    if rtt.known:  # 반경만 있음
        return dict(lat=None, lon=None, label=f"측정 위치에서 {_km(rtt.typical)} 이내 (현실 추정)",
                    confidence="low", basis="rtt")  # 점은 모르고 원만 앎
    return dict(lat=None, lon=None, label="추정 불가 — 근거 부족", confidence="unknown", basis="none")  # 아무것도 없음


def _rtt_evidence(rtt: _Rtt, role: str) -> Evidence:
    """지연 반경 근거 한 건."""
    return Evidence("rtt", f"지연 최소 {rtt.ms:g} ms → 측정 위치에서 현실 추정 {_km(rtt.typical)}, 물리적 상한 {_km(rtt.upper)} 이내",
                    role, rtt.origin.lat, rtt.origin.lon, rtt.upper)  # 원의 중심과 상한 반경


def _cdn_evidence(cdn: CdnInfo, geo: Optional[GeoInfo]) -> Evidence:
    """CDN 판별 근거 한 건."""
    via = f"ASN {geo.asn}" if cdn.source == "asn" and geo else "역방향 DNS" if cdn.source == "reverse_dns" else "응답 헤더"  # 판별 근거
    meaning = ("사용자 근처 서버를 쓰는 CDN이라 DB 위치가 대체로 맞습니다" if cdn.db_reliable
               else "같은 IP가 여러 곳에서 응답하거나 DB가 본사 주소를 적는 사업자라 DB 위치를 믿을 수 없습니다")  # 의미
    return Evidence("cdn", f"{via} → {cdn.provider}: {meaning}", "info")  # 참고 근거


def _edge_check_evidence(result: LookupResult) -> Optional[Evidence]:
    """엣지 확인을 했지만 거점을 못 찾은 경우의 참고 근거."""
    edge = result.edge  # 결과
    if edge is None or edge.status in ("found", "skipped"):  # 안 했거나, 찾았거나(채택 근거로 따로 씀), 사설 IP
        return None  # 없음
    server = f" (Server: {edge.server})" if edge.server else ""  # 짐작용 서버 이름
    return Evidence("edge", f"접속 측정: {edge.message or '거점 정보 없음'}{server}", "info")  # 참고


def estimate(result: LookupResult, find_airport: FindAirport = airports.lookup) -> LocationEstimate:
    """조회 결과 하나의 추정 위치를 계산한다."""
    geo = result.geo  # 위치 DB
    rtt = _Rtt(result)  # 지연 반경
    cdn = detect(geo, result.reverse_dns)  # CDN 판별 (접속 없이)
    provider, code, pop_source = _edge_pop(result, cdn)  # 접속 거점
    if cdn is None and provider:  # ASN·이름으로는 몰랐지만 헤더가 CDN이라고 알려줌
        cdn = CdnInfo(provider, False, "header")  # 헤더 근거
    evidences: List[Evidence] = []  # 근거 목록
    warnings: List[str] = []  # 주의 문구
    hint: Optional[str] = None  # 다음에 할 일
    if cdn:  # CDN이면 판별 근거부터
        evidences.append(_cdn_evidence(cdn, geo))  # 참고
    db_unreliable = bool(cdn and not cdn.db_reliable)  # DB를 버려야 하는 CDN인지
    db_point = _has_point(geo)  # DB 좌표가 있는지
    airport = find_airport(code) if code else None  # 거점 좌표

    if airport:  # 규칙 1: 접속 거점 확인
        evidences.append(Evidence("edge", f"{provider} 접속 거점 {code} ({airport.city}, {airport.country_code}) — {pop_source}",
                                  "chosen", airport.lat, airport.lon))  # 채택 근거
        if db_point:  # DB 위치는 검증 대상에서 제외
            evidences.append(Evidence("geo_db", f"위치 DB({geo.source}): {_place(geo)} — 접속 거점이 확인돼 쓰지 않음", "rejected", geo.lat, geo.lon))  # 버림
        confidence = "high"  # 기본
        if rtt.known:  # 지연으로 거점 검증
            evidences.append(_rtt_evidence(rtt, "check"))  # 검증 근거
            if rtt.beyond_upper(airport.lat, airport.lon):  # 거점이 상한 밖 (측정 위치가 틀렸거나 표가 틀림)
                confidence = "medium"  # 낮춤
                warnings.append("접속 거점이 지연으로 갈 수 있는 거리보다 멉니다. 내 위치 설정이나 거점 코드를 확인하세요.")  # 안내
        warnings.append("CDN의 접속 거점 위치입니다. 원본 서버의 위치는 알 수 없고, 다른 곳에서 접속하면 다른 거점이 나올 수 있습니다.")  # 한계
        return LocationEstimate(airport.lat, airport.lon, f"{airport.city}, {airport.country_code} — {provider} 접속 거점 {code}",
                                confidence, "edge", "ignored" if db_point else "none", cdn.provider if cdn else provider,
                                db_unreliable, rtt.upper, evidences, warnings)  # 결과

    if code:  # 거점 코드는 있는데 표에 없음
        evidences.append(Evidence("edge", f"{provider} 접속 거점 {code} — 공항 표에 없는 코드라 좌표를 모름 ({pop_source})", "info"))  # 참고

    edge_note = _edge_check_evidence(result)  # 거점을 못 찾은 접속 측정
    if edge_note:  # 있으면
        evidences.append(edge_note)  # 참고

    db_status = "none"  # DB 판정 기본값
    if db_point and not db_unreliable:  # 규칙 3·4: 일반 IP (또는 DB가 대체로 맞는 CDN)
        distance = rtt.distance(geo.lat, geo.lon)  # 측정 위치 → DB 위치
        if distance is None:  # 지연을 재지 않음 → 검증 못 함
            evidences.append(Evidence("geo_db", f"위치 DB({geo.source}): {_place(geo)} — 지연으로 검증하지 않음", "chosen", geo.lat, geo.lon))  # 채택
            return LocationEstimate(geo.lat, geo.lon, _place(geo), "medium", "geo_db", "unverified", cdn.provider if cdn else None,
                                    False, None, evidences, warnings,
                                    "[접속 측정]을 누르면 지연으로 DB 위치를 검증하고 CDN 거점을 확인합니다.")  # 규칙 3 (미검증)
        if distance <= rtt.upper:  # 규칙 3: 물리적으로 가능
            close = distance <= rtt.typical  # 현실 반경 안
            fit = "현실 추정 반경 안" if close else "물리적 상한 안이지만 현실 추정 반경 밖"  # 설명
            evidences.append(Evidence("geo_db", f"위치 DB({geo.source}): {_place(geo)} — 측정 위치에서 {_km(distance)}, {fit}", "chosen", geo.lat, geo.lon))  # 채택
            evidences.append(_rtt_evidence(rtt, "check"))  # 검증 근거
            return LocationEstimate(geo.lat, geo.lon, _place(geo), "high" if close else "medium", "geo_db", "ok",
                                    cdn.provider if cdn else None, False, rtt.upper, evidences, warnings)  # 규칙 3
        db_status = "suspect"  # 규칙 4: 물리적으로 불가능
        evidences.append(Evidence("geo_db", f"위치 DB({geo.source}): {_place(geo)} — 측정 위치에서 {_km(distance)}, 물리적 상한 {_km(rtt.upper)} 밖", "rejected", geo.lat, geo.lon))  # 버림
        warnings.append("지연이 너무 짧아 DB 위치에 있을 수 없습니다. 여러 곳에서 응답하는 주소(애니캐스트)이거나 DB가 틀렸습니다.")  # 경고
    elif db_point:  # 규칙 2: DB를 믿을 수 없는 CDN
        db_status = "ignored"  # 버림
        evidences.append(Evidence("geo_db", f"위치 DB({geo.source}): {_place(geo)} — {cdn.provider}라 쓰지 않음", "rejected", geo.lat, geo.lon))  # 버림

    parts = _fallback(result, rtt, evidences)  # 규칙 2·4·5: 홉 → 반경 → 추정 불가
    if rtt.known:  # 반경 근거
        evidences.append(_rtt_evidence(rtt, "chosen" if parts["basis"] == "rtt" else "check"))  # 반경이 결론이면 채택
    if result.edge is None and db_unreliable:  # CDN인데 아직 접속 측정 안 함
        hint = "[접속 측정]을 누르면 응답 헤더로 접속 거점 도시를 확인합니다."  # 다음 할 일
    elif result.edge is None and parts["basis"] != "last_hop":  # 일반 IP, 근거 부족
        hint = "[접속 측정]으로 지연 반경을, [경로 추적]으로 대상 근처 홉을 확인할 수 있습니다."  # 다음 할 일
    elif result.trace is None and parts["basis"] != "last_hop":  # 측정은 했지만 추적은 안 함
        hint = "[경로 추적]을 하면 대상 근처 홉 위치로 추정할 수 있습니다."  # 다음 할 일
    if db_unreliable:  # CDN 한계 안내
        warnings.append(f"{cdn.provider} 주소라 위치 DB의 좌표는 실제 접속 지점과 무관할 수 있습니다.")  # 경고
    return LocationEstimate(cdn=cdn.provider if cdn else None, is_anycast=db_unreliable or db_status == "suspect",
                            max_radius_km=rtt.upper, db_status=db_status, evidences=evidences, warnings=warnings,
                            hint=hint, **parts)  # 결과
