"""CDN 거점 코드(공항 코드) → 도시·좌표 표를 만든다: getip/cdn/data/airports.csv

원본: OurAirports (https://ourairports.com/data/, 퍼블릭 도메인)의 airports.csv (약 12MB).
원본은 임시 폴더에만 내려받고, IATA 코드가 있는 중·대형 공항(+정기편 있는 소형 공항)만 추려 저장한다.
CDN 거점은 공항 코드로 이름을 붙이므로(Cloudflare `CF-RAY: …-ICN`, CloudFront `ICN57-P6`, Fastly `cache-icn…-ICN`)
이 표로 위치를 찾는다. 공항 목록에 없는 도시 묶음 코드(TYO, LON 등)는 아래 METRO_CODES로 보충한다.

실행: python tools/update_airports.py   (공항은 거의 바뀌지 않으므로 가끔만)
"""

import csv  # CSV 읽기·쓰기
import io  # 내려받은 바이트를 글자로
import sys  # 종료 코드
import tempfile  # 원본을 둘 임시 폴더
import urllib.request  # 내려받기
from datetime import date  # 생성일 기록
from pathlib import Path  # 경로

SOURCE_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"  # OurAirports 공식 배포 주소
OUTPUT = Path(__file__).resolve().parent.parent / "getip" / "cdn" / "data" / "airports.csv"  # 저장 위치
TYPE_RANK = {"large_airport": 3, "medium_airport": 2, "small_airport": 1}  # 같은 코드가 겹치면 큰 공항 우선

# 공항이 아니라 도시 전체를 뜻하는 IATA 코드. 일부 CDN이 거점 이름으로 씀. 좌표는 도심 기준
METRO_CODES = {
    "TYO": ("Tokyo", "JP", 35.6812, 139.7671),  # 도쿄
    "OSA": ("Osaka", "JP", 34.6937, 135.5023),  # 오사카
    "SEL": ("Seoul", "KR", 37.5665, 126.9780),  # 서울
    "BJS": ("Beijing", "CN", 39.9042, 116.4074),  # 베이징
    "LON": ("London", "GB", 51.5074, -0.1278),  # 런던
    "PAR": ("Paris", "FR", 48.8566, 2.3522),  # 파리
    "MIL": ("Milan", "IT", 45.4642, 9.1900),  # 밀라노
    "ROM": ("Rome", "IT", 41.9028, 12.4964),  # 로마
    "STO": ("Stockholm", "SE", 59.3293, 18.0686),  # 스톡홀름
    "MOW": ("Moscow", "RU", 55.7558, 37.6173),  # 모스크바
    "NYC": ("New York", "US", 40.7128, -74.0060),  # 뉴욕
    "WAS": ("Washington", "US", 38.9072, -77.0369),  # 워싱턴
    "CHI": ("Chicago", "US", 41.8781, -87.6298),  # 시카고
    "YTO": ("Toronto", "CA", 43.6532, -79.3832),  # 토론토
    "YMQ": ("Montreal", "CA", 45.5019, -73.5674),  # 몬트리올
    "SAO": ("Sao Paulo", "BR", -23.5505, -46.6333),  # 상파울루
    "BUE": ("Buenos Aires", "AR", -34.6037, -58.3816),  # 부에노스아이레스
}


def download(url: str, folder: Path) -> Path:
    """url을 folder 안에 내려받고 파일 경로를 돌려준다."""
    target = folder / "airports_source.csv"  # 원본 파일
    with urllib.request.urlopen(url, timeout=60) as response:  # 내려받기
        target.write_bytes(response.read())  # 그대로 저장
    return target  # 경로


def select_rows(source: Path) -> dict:
    """원본에서 쓸 공항만 골라 {코드: (도시, 국가, 위도, 경도)}로 돌려준다."""
    best: dict = {}  # 코드별 (순위, 값)
    text = source.read_bytes().decode("utf-8")  # 원본은 UTF-8
    for row in csv.DictReader(io.StringIO(text)):  # 한 줄씩
        code = (row.get("iata_code") or "").strip().upper()  # IATA 코드
        rank = TYPE_RANK.get(row.get("type", ""), 0)  # 공항 크기 (헬기장·폐쇄 공항은 0)
        if len(code) != 3 or not code.isalpha() or rank == 0:  # 코드 없음·형식 이상·대상 아님
            continue  # 건너뜀
        if rank == 1 and row.get("scheduled_service") != "yes":  # 정기편 없는 소형 공항
            continue  # CDN 거점일 가능성 거의 없음
        try:
            lat, lon = float(row["latitude_deg"]), float(row["longitude_deg"])  # 좌표
        except (KeyError, ValueError):  # 좌표 없음
            continue  # 건너뜀
        value = ((row.get("municipality") or row.get("name") or "").strip(), row.get("iso_country", ""), lat, lon)  # 저장할 값
        if code not in best or rank > best[code][0]:  # 처음이거나 더 큰 공항
            best[code] = (rank, value)  # 기록
    selected = {code: value for code, (_, value) in best.items()}  # 순위 제거
    for code, value in METRO_CODES.items():  # 도시 묶음 코드
        selected.setdefault(code, value)  # 실제 공항 코드와 겹치면 공항을 우선
    return selected  # 결과


def write_table(rows: dict, output: Path) -> None:
    """코드순으로 정렬해 CSV로 저장한다. 첫 줄들은 출처 주석."""
    output.parent.mkdir(parents=True, exist_ok=True)  # 폴더 준비
    with output.open("w", encoding="utf-8", newline="") as f:  # 줄바꿈은 csv 모듈이 처리
        f.write(f"# source: OurAirports ({SOURCE_URL}), public domain. generated {date.today().isoformat()} by tools/update_airports.py\n")  # 출처
        writer = csv.writer(f)  # 쓰기 도구
        writer.writerow(["iata", "city", "country", "lat", "lon"])  # 머리 줄
        for code in sorted(rows):  # 코드순
            city, country, lat, lon = rows[code]  # 값
            writer.writerow([code, city, country, f"{lat:.4f}", f"{lon:.4f}"])  # 좌표는 소수 넷째 자리(약 10m)까지


def main() -> int:
    """내려받고 → 추리고 → 저장한다."""
    with tempfile.TemporaryDirectory(prefix="getip-airports-") as tmp:  # 원본 전용 빈 폴더 (끝나면 삭제)
        print(f"내려받는 중: {SOURCE_URL}")  # 진행 표시
        source = download(SOURCE_URL, Path(tmp))  # 원본
        rows = select_rows(source)  # 추리기
    write_table(rows, OUTPUT)  # 저장
    print(f"저장: {OUTPUT} ({len(rows)}개 코드)")  # 결과
    return 0  # 성공


if __name__ == "__main__":  # 직접 실행된 경우에만
    sys.exit(main())
