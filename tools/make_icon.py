"""앱 아이콘(assets/getip.ico)을 만든다. 외부 라이브러리 없이 표준 라이브러리만 쓴다.

모양: 파란 둥근 사각형 바탕 + 흰 지구본 선 + 주황 위치 핀.
실행: python tools/make_icon.py   (결과는 저장소에 커밋해 두므로 모양을 바꿀 때만 다시 실행)
"""

import math  # 거리·각도 계산
import struct  # ICO·BMP 헤더 바이트 만들기
import sys  # 종료 코드
import zlib  # PNG 압축
from pathlib import Path  # 경로

SIZES = (16, 24, 32, 48, 64, 128, 256)  # Windows가 탐색기·작업표시줄·시작 메뉴에서 고르는 크기들
SUPERSAMPLE = 4  # 픽셀 하나를 4x4 점으로 나눠 가장자리를 부드럽게(안티앨리어싱)
OUTPUT = Path(__file__).resolve().parent.parent / "assets" / "getip.ico"  # 저장 위치

BG_TOP = (59, 130, 246)  # 바탕 위쪽 색 (#3b82f6)
BG_BOTTOM = (29, 78, 216)  # 바탕 아래쪽 색 (#1d4ed8) — 화면 강조색 #2563eb 주변
WHITE = (255, 255, 255)  # 지구본 선·핀 테두리
PIN = (249, 115, 22)  # 핀 색 (#f97316)

GLOBE_C = (0.43, 0.45)  # 지구본 중심 (0~1 좌표, 왼쪽 위가 원점)
GLOBE_R = 0.30  # 지구본 반지름
PIN_C = (0.70, 0.60)  # 핀 머리 원의 중심
PIN_R = 0.135  # 핀 머리 반지름
PIN_TIP = (0.70, 0.88)  # 핀 끝점
PIN_HOLE = 0.05  # 핀 가운데 구멍 반지름
OUTLINE = 0.035  # 핀 둘레 흰 테두리 두께


def in_round_rect(x, y, inset, radius):
    """(x, y)가 둥근 사각형 안인지."""
    lo, hi = inset + radius, 1 - inset - radius  # 모서리 원 중심이 놓이는 범위
    dx = max(lo - x, 0, x - hi)  # 가로로 모서리 원 중심에서 벗어난 거리
    dy = max(lo - y, 0, y - hi)  # 세로로 벗어난 거리
    return dx * dx + dy * dy <= radius * radius  # 모서리 원 안이면 사각형 안


def in_globe_lines(x, y, stroke):
    """(x, y)가 지구본 선(테두리·적도·위선·경선) 위인지."""
    cx, cy = GLOBE_C  # 중심
    dx, dy = x - cx, y - cy  # 중심 기준 좌표
    dist = math.hypot(dx, dy)  # 중심까지 거리
    half = stroke / 2  # 선 두께의 절반
    if abs(dist - GLOBE_R) <= half:  # 바깥 원
        return True
    if dist > GLOBE_R:  # 원 밖은 나머지 선 없음
        return False
    if abs(dy) <= half:  # 적도
        return True
    if abs(abs(dy) - GLOBE_R * 0.5) <= half:  # 위아래 위선 두 줄
        return True
    rx = GLOBE_R * 0.45  # 가운데 경선(타원)의 가로 반지름
    ex = dx / rx  # 타원 정규화 좌표
    ey = dy / GLOBE_R
    grad = math.hypot(2 * ex / rx, 2 * ey / GLOBE_R)  # 타원 방정식의 기울기 크기 (거리 근사용)
    if grad and abs(ex * ex + ey * ey - 1) / grad <= half:  # 타원 선까지 근사 거리
        return True
    return abs(dx) <= half  # 세로 중심선


def tangent_points(center, radius, tip):
    """끝점에서 원에 그은 두 접점. 핀의 원과 삼각형을 매끄럽게 잇는다."""
    vx, vy = center[0] - tip[0], center[1] - tip[1]  # 끝점→중심 벡터
    d = math.hypot(vx, vy)  # 거리
    base = math.atan2(-vy, -vx)  # 중심→끝점 방향
    spread = math.acos(radius / d)  # 접점이 중심선에서 벌어진 각
    return [(center[0] + radius * math.cos(base + s), center[1] + radius * math.sin(base + s)) for s in (spread, -spread)]


def in_triangle(p, a, b, c):
    """점 p가 삼각형 abc 안인지 (세 변에 대한 부호가 같으면 안)."""
    def side(p1, p2, p3):  # p3가 p1→p2 선의 어느 쪽인지
        return (p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    s1, s2, s3 = side(a, b, p), side(b, c, p), side(c, a, p)  # 세 변 기준 부호
    return (s1 >= 0 and s2 >= 0 and s3 >= 0) or (s1 <= 0 and s2 <= 0 and s3 <= 0)


def in_pin(x, y, grow):
    """(x, y)가 핀 모양(원 + 아래 뾰족한 삼각형) 안인지. grow만큼 키운 모양으로 테두리를 만든다."""
    r = PIN_R + grow  # 키운 반지름
    tip = (PIN_TIP[0], PIN_TIP[1] + grow * 1.6)  # 끝점도 아래로 (뾰족한 각이라 더 내려야 두께가 맞음)
    if math.hypot(x - PIN_C[0], y - PIN_C[1]) <= r:  # 머리 원
        return True
    t1, t2 = tangent_points(PIN_C, r, tip)  # 접점
    return in_triangle((x, y), t1, t2, tip)  # 아래 삼각형


def sample(x, y, detailed):
    """한 점의 색(RGBA). 위에 그린 것이 아래를 덮는 순서로 판정한다."""
    if not in_round_rect(x, y, 0.03, 0.2):  # 바탕 밖
        return (0, 0, 0, 0)  # 투명
    if math.hypot(x - PIN_C[0], y - PIN_C[1]) <= PIN_HOLE:  # 핀 구멍
        return WHITE + (255,)
    if in_pin(x, y, 0):  # 핀 몸통
        return PIN + (255,)
    if in_pin(x, y, OUTLINE):  # 핀 테두리 (지구본 선과 구분)
        return WHITE + (255,)
    stroke = 0.035 if detailed else 0.07  # 작은 크기는 선을 굵게 해 뭉개지지 않게
    if detailed and in_globe_lines(x, y, stroke):  # 큰 크기: 지구본 전체 선
        return WHITE + (255,)
    if not detailed and abs(math.hypot(x - GLOBE_C[0], y - GLOBE_C[1]) - GLOBE_R) <= stroke / 2:  # 작은 크기: 바깥 원만
        return WHITE + (255,)
    if not detailed and abs(y - GLOBE_C[1]) <= stroke / 2 and abs(x - GLOBE_C[0]) <= GLOBE_R:  # 작은 크기: 적도
        return WHITE + (255,)
    t = y  # 세로 위치에 따른 그라데이션 비율
    return tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)) + (255,)  # 바탕색


def render(size):
    """size x size 이미지를 RGBA 행 목록으로 그린다 (위쪽 행부터)."""
    detailed = size >= 32  # 32px 미만은 단순한 모양
    n = SUPERSAMPLE  # 픽셀당 분할 수
    rows = []  # 결과
    for py in range(size):  # 각 행
        row = []  # 이 행의 픽셀들
        for px in range(size):  # 각 열
            acc = [0, 0, 0, 0]  # 미리 곱한 알파 기준 합 (가장자리 색이 검게 번지지 않게)
            for sy in range(n):  # 픽셀 안의 세로 분할
                for sx in range(n):  # 가로 분할
                    r, g, b, a = sample((px + (sx + 0.5) / n) / size, (py + (sy + 0.5) / n) / size, detailed)  # 분할 점 색
                    acc[0] += r * a  # 알파를 곱해 누적
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            alpha = acc[3] / (n * n)  # 평균 알파
            if acc[3]:  # 보이는 부분이 있으면
                row.append(tuple(round(c / acc[3]) for c in acc[:3]) + (round(alpha),))  # 알파로 나눠 원래 색 복원
            else:
                row.append((0, 0, 0, 0))  # 완전 투명
        rows.append(row)
    return rows


def to_png(rows):
    """RGBA 행 목록을 PNG 바이트로 (256px 칸에 사용)."""
    size = len(rows)  # 정사각형 한 변
    raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in rows)  # 행마다 필터 0(없음) + RGBA

    def chunk(kind, data):  # PNG 청크: 길이 + 종류 + 데이터 + CRC
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 가로, 세로, 8비트, RGBA, 기본 압축·필터·비인터레이스
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def to_dib(rows):
    """RGBA 행 목록을 ICO용 BMP(DIB) 바이트로 (작은 크기 칸에 사용, 오래된 프로그램 호환)."""
    size = len(rows)  # 한 변
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)  # BITMAPINFOHEADER. 높이 2배 = 색 + 마스크
    pixels = b"".join(bytes((b, g, r, a)) for row in reversed(rows) for r, g, b, a in row)  # 아래 행부터, BGRA 순서
    mask_stride = ((size + 31) // 32) * 4  # 1비트 마스크 한 행 바이트 수 (4바이트 정렬)
    mask = b"\x00" * mask_stride * size  # 알파 채널을 쓰므로 마스크는 전부 0
    return header + pixels + mask


def build_ico(images):
    """(크기, 바이트) 목록을 ICO 파일 바이트로 묶는다."""
    out = struct.pack("<HHH", 0, 1, len(images))  # ICONDIR: 예약, 종류 1(아이콘), 개수
    offset = 6 + 16 * len(images)  # 첫 이미지 데이터 위치 (헤더 + 목록 뒤)
    entries, blobs = b"", b""  # 목록과 데이터
    for size, data in images:
        dim = 0 if size >= 256 else size  # 256은 0으로 표기하는 규칙
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)  # ICONDIRENTRY
        blobs += data  # 데이터 이어 붙이기
        offset += len(data)  # 다음 위치
    return out + entries + blobs


def main() -> int:
    """모든 크기를 그려 ICO로 저장한다."""
    images = []  # (크기, 바이트)
    for size in SIZES:
        rows = render(size)  # 그리기
        images.append((size, to_png(rows) if size >= 256 else to_dib(rows)))  # 256은 PNG(용량), 나머지는 BMP(호환)
        print(f"  {size}px 완료")  # 진행 표시
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)  # assets 폴더 준비
    OUTPUT.write_bytes(build_ico(images))  # 저장
    print(f"저장: {OUTPUT}")  # 결과 경로
    return 0


if __name__ == "__main__":  # 직접 실행된 경우에만
    sys.exit(main())
