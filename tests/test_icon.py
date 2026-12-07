"""tools/make_icon.py: 아이콘 그리기와 ICO 파일 구조 검사."""

import struct  # ICO 헤더 읽기
import sys  # 모듈 경로 추가
from pathlib import Path  # 경로

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))  # tools는 패키지가 아니므로 경로로 불러옴

import make_icon  # noqa: E402  # 검사 대상


def test_render_corners_transparent_and_center_opaque():
    """둥근 모서리 바깥은 투명, 가운데는 불투명해야 한다."""
    rows = make_icon.render(16)  # 가장 작은 크기 (빠름)
    assert len(rows) == 16 and all(len(r) == 16 for r in rows)  # 크기
    assert rows[0][0][3] == 0  # 왼쪽 위 모서리 투명
    assert rows[8][8][3] == 255  # 가운데 불투명


def test_build_ico_header_and_offsets():
    """ICO 목록의 크기 표기·데이터 위치가 실제 데이터와 맞아야 한다."""
    images = [(16, make_icon.to_dib(make_icon.render(16))), (256, b"\x89PNGfake")]  # BMP 칸 + PNG 칸
    data = make_icon.build_ico(images)  # 묶기
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)  # ICONDIR
    assert (reserved, kind, count) == (0, 1, 2)  # 아이콘 2개
    for i, (size, blob) in enumerate(images):
        w, h, _, _, _, bpp, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)  # ICONDIRENTRY
        assert w == h == (0 if size == 256 else size)  # 256은 0으로 표기
        assert bpp == 32  # 알파 포함
        assert data[offset:offset + length] == blob  # 위치와 길이가 정확


def test_dib_size():
    """16px BMP = 헤더 40 + BGRA 16*16*4 + 마스크(행당 4바이트)*16."""
    blob = make_icon.to_dib(make_icon.render(16))  # 변환
    assert len(blob) == 40 + 16 * 16 * 4 + 4 * 16  # 예상 길이
