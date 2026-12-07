"""PyInstaller 창 모드(getIP.exe) 진입점. getip.spec이 이 파일을 묶는다.

콘솔 없는 exe에서는 sys.stdout/sys.stderr가 None이라, 출력을 시도하는 라이브러리(uvicorn 로그 등)가
오류를 낸다. 실행 전에 출력은 버리고 오류는 사용자 데이터 폴더의 로그 파일로 보낸다.
"""

import os  # devnull 경로
import sys  # 표준 출력 교체, 종료 코드


def redirect_missing_streams() -> None:
    """콘솔이 없을 때만 표준 출력·오류를 대체한다. 콘솔이 있으면(개발 실행) 그대로 둔다."""
    if sys.stdout is None:  # 창 모드 exe
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # 일반 출력은 버림
    if sys.stderr is None:  # 창 모드 exe
        try:
            from getip import config  # 데이터 폴더 위치 (%APPDATA%\getIP)

            log_dir = config.data_dir()  # 기록 DB와 같은 폴더
            log_dir.mkdir(parents=True, exist_ok=True)  # 처음 실행이면 만들기
            sys.stderr = open(log_dir / "desktop.log", "w", encoding="utf-8")  # 실행마다 새로 씀 (커지지 않게)
        except OSError:  # 폴더를 만들 수 없는 경우
            sys.stderr = open(os.devnull, "w", encoding="utf-8")  # 그래도 실행은 되게 버림


if __name__ == "__main__":  # 직접 실행된 경우에만
    redirect_missing_streams()  # 출력 대상 준비 (getip.desktop을 불러오기 전에 해야 uvicorn이 안전)
    from getip.desktop import main  # 서버 + 전용 창

    sys.exit(main([]))  # exe에 붙은 인자는 무시하고 전용 창으로 실행
