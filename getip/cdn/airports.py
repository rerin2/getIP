"""공항(IATA) 코드 → 도시·좌표. CDN 거점 이름이 공항 코드라서 위치를 찾는 데 쓴다.

표는 tools/update_airports.py가 만든 data/airports.csv (OurAirports, 퍼블릭 도메인).
"""

import csv  # 표 읽기
from dataclasses import dataclass  # 결과 묶음
from functools import lru_cache  # 표는 한 번만 읽음
from pathlib import Path  # 경로
from typing import Dict, Optional  # 타입 표기

TABLE_PATH = Path(__file__).parent / "data" / "airports.csv"  # 패키지 안의 표 (exe에도 함께 묶음)


@dataclass(frozen=True)  # 생성 후 변경 불가
class Airport:
    """공항 하나."""

    code: str  # IATA 코드 (예: ICN)
    city: str  # 도시 (예: Seoul)
    country_code: str  # 두 글자 국가 코드 (예: KR)
    lat: float  # 위도
    lon: float  # 경도


@lru_cache(maxsize=1)  # 첫 호출 때만 파일을 읽음
def _table() -> Dict[str, Airport]:
    """표 전체를 {코드: 공항}으로. 파일이 없거나 깨졌으면 빈 표 (거점 좌표 없이 코드만 표시됨)."""
    try:
        text = TABLE_PATH.read_text(encoding="utf-8")  # 표 파일
    except OSError:  # 파일 없음
        return {}  # 빈 표
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]  # 출처 주석 줄 제외
    table: Dict[str, Airport] = {}  # 결과
    for row in csv.DictReader(lines):  # 한 줄씩
        try:
            table[row["iata"]] = Airport(row["iata"], row["city"], row["country"], float(row["lat"]), float(row["lon"]))  # 변환
        except (KeyError, ValueError):  # 형식이 깨진 줄
            continue  # 건너뜀
    return table  # 완성


def lookup(code: Optional[str]) -> Optional[Airport]:
    """코드에 해당하는 공항. 모르는 코드면 None."""
    if not code:  # 코드 없음
        return None  # 없음
    return _table().get(code.strip().upper())  # 대소문자 무시
