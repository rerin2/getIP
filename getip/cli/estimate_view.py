"""CLI 추정 위치·엣지 확인 출력. 화면(detail.js)과 같은 계산 결과를 글자로 보여준다."""

from typing import Dict, Optional  # 타입 표기

from getip.cdn import airports  # 거점 코드 → 도시
from getip.estimate.estimator import estimate  # 위치 추정
from getip.models import EdgeReport, LookupResult  # 데이터 클래스

CONFIDENCE_TEXT = {"high": "높음", "medium": "보통", "low": "낮음", "unknown": "모름"}  # 신뢰도 글자
ROLE_TEXT = {"chosen": "채택", "check": "검증", "rejected": "제외", "info": "참고"}  # 근거 역할 글자


def format_edge(edge: Optional[EdgeReport]) -> Optional[str]:
    """엣지 확인 결과 한 줄. 확인하지 않았으면 None."""
    if edge is None:  # 접속 측정 안 함
        return None  # 없음
    if edge.status == "found":  # 거점 확인
        place = airports.lookup(edge.code)  # 도시
        where = f" ({place.city}, {place.country_code})" if place else " (공항 표에 없는 코드)"  # 도시 글자
        return f"CDN 거점: {edge.provider} {edge.code}{where} — {edge.header}"  # 결과
    server = f" (Server: {edge.server})" if edge.server else ""  # 짐작용 서버 이름
    return f"CDN 거점: 확인 못 함 — {edge.message or edge.status}{server}"  # 실패·없음


def format_estimate(result: LookupResult) -> Dict[str, str]:
    """추정 결과를 '항목: 값' 묶음으로 (조회 결과 출력에 덧붙임)."""
    est = estimate(result)  # 계산
    lines = {"Estimate": est.label, "Confidence": CONFIDENCE_TEXT.get(est.confidence, est.confidence)}  # 결론
    if est.cdn:  # CDN이면
        lines["CDN"] = est.cdn + (" (DB 위치를 믿을 수 없는 주소)" if est.is_anycast else "")  # 사업자 (애니캐스트·CDN 거점 모두 해당)
    for number, ev in enumerate(est.evidences, start=1):  # 근거마다
        lines[f"Evidence {number}"] = f"[{ROLE_TEXT.get(ev.role, ev.role)}] {ev.summary}"  # 역할과 설명
    for number, warning in enumerate(est.warnings, start=1):  # 주의 문구
        lines[f"Note {number}"] = warning  # 한 줄씩
    if est.hint:  # 다음에 할 일
        hint = est.hint.replace("[접속 측정]을 누르면", "'l' 명령을 입력하면")  # 버튼 문장을 명령 문장으로
        lines["Hint"] = hint.replace("[접속 측정]", "'l' 명령").replace("[경로 추적]", "'t' 명령")  # 나머지 버튼 이름도 CLI 명령으로
    return lines  # 출력용 묶음
