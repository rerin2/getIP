"""GUI 진입점. 로컬 서버를 띄우고 pywebview 창(또는 개발용 브라우저 탭)으로 화면을 연다.

실행:
  python -m getip.desktop            전용 창 (배포용)
  python -m getip.desktop --browser  기본 브라우저 탭 (개발용, Ctrl+C로 종료)

WebView2 런타임이 없는 PC에서는 pywebview가 예전 IE 엔진으로 대체해 화면 코드(ES 모듈 등)가 돌지 않는다.
그래서 창 대신 기본 브라우저로 열고, 안내 창의 [확인]을 누르면 종료한다 (6단계).
"""

import argparse  # 실행 옵션
import sys  # 운영체제 판별, 종료 코드
import time  # 브라우저 모드 대기
import webbrowser  # 기본 브라우저 열기

from getip import config  # 창 제목·크기·배경색
from getip.web import server  # 로컬 서버


def os_prefers_dark() -> bool:
    """Windows가 앱 다크 모드인지. 확인할 수 없으면 False(라이트)."""
    if sys.platform != "win32":  # Windows가 아니면
        return False  # 라이트로 간주
    try:
        import winreg  # Windows 레지스트리 (Windows에서만 존재)

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")  # 개인 설정 키
        with key:  # 사용 후 닫기
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")  # 0 = 다크, 1 = 라이트
        return value == 0  # 다크 여부
    except OSError:  # 키가 없는 오래된 Windows 등
        return False  # 라이트로 간주


def window_background(theme: str) -> str:
    """창이 처음 그려질 때의 배경색. 화면 바탕(--bg)과 같게 해 흰 화면 깜빡임을 막는다."""
    if theme == "system":  # OS 설정 따름
        theme = "dark" if os_prefers_dark() else "light"  # 레지스트리로 판단
    return config.WINDOW_BG.get(theme, config.WINDOW_BG["light"])  # 테마별 색


def run_browser(running: server.RunningServer) -> None:
    """기본 브라우저로 화면을 열고 Ctrl+C까지 서버를 유지한다."""
    print(f"getIP 화면: {running.url}  (종료: Ctrl+C)")  # 주소 안내
    webbrowser.open(running.url)  # 브라우저 탭 열기
    try:
        while True:  # 서버 스레드가 일하는 동안
            time.sleep(1)  # 주 스레드는 대기
    except KeyboardInterrupt:  # Ctrl+C
        pass  # 정상 종료로 진행


def webview2_available() -> bool:
    """전용 창을 제대로 띄울 수 있는지. Windows에서는 pywebview가 WebView2(Edge Chromium) 엔진을 고를 때만 True."""
    if sys.platform != "win32":  # 다른 운영체제는 pywebview가 알아서 고름
        return True  # 판단하지 않음
    try:
        from webview.platforms import winforms  # 불러오는 순간 WebView2 설치 여부로 엔진을 정함 (창을 띄울 때 어차피 불러옴)
    except Exception as exc:  # pythonnet·.NET 문제 등 어떤 이유든 창 모듈을 못 불러오면 창을 띄울 수 없음
        print(f"[!] 창 모듈을 불러오지 못했습니다: {exc}", file=sys.stderr)  # exe에서는 desktop.log에 남음
        return False  # 브라우저로 대체
    if winforms.renderer != "edgechromium":  # IE(mshtml) 또는 다른 엔진으로 대체됨
        print(f"[!] WebView2 런타임이 없어 브라우저로 엽니다 (pywebview 엔진: {winforms.renderer})", file=sys.stderr)  # 진단용
        return False  # 브라우저로 대체
    return True  # 정상


def show_message(text: str, title: str = config.WINDOW_TITLE) -> None:
    """Windows 안내 창을 띄우고 [확인]을 누를 때까지 기다린다. Windows가 아니면 표준 출력에 쓴다."""
    if sys.platform != "win32":  # 다른 운영체제
        print(text)  # 글자로 대신
        return  # 끝
    import ctypes  # Windows API 호출

    MB_OK_INFORMATION = 0x00000040  # [확인] 버튼 + 정보 아이콘
    ctypes.windll.user32.MessageBoxW(None, text, title, MB_OK_INFORMATION)  # 닫힐 때까지 멈춤


def run_browser_fallback(running: server.RunningServer, notify=show_message, open_url=webbrowser.open) -> None:
    """WebView2가 없을 때: 기본 브라우저로 화면을 열고, 안내 창이 닫히면 돌아온다 (호출한 쪽이 서버를 끔)."""
    open_url(running.url)  # 브라우저 탭 열기 (토큰은 페이지에 들어 있어 주소만 열면 됨)
    notify("이 PC에는 Microsoft Edge WebView2 런타임이 없어 기본 브라우저로 화면을 열었습니다.\n\n"
           "브라우저에서 getIP를 쓰는 동안 이 창을 열어 두세요. [확인]을 누르면 getIP가 종료됩니다.\n\n"
           f"전용 창으로 쓰려면 WebView2 런타임을 설치하세요:\n{config.WEBVIEW2_URL}")  # 안내 (닫으면 종료)


def run_window(running: server.RunningServer) -> None:
    """pywebview 창으로 화면을 연다. 창을 닫으면 돌아온다."""
    import webview  # 창 라이브러리 (브라우저 모드에서는 필요 없으므로 여기서 불러옴)

    width, height = config.WINDOW_SIZE  # 기본 크기
    webview.create_window(
        config.WINDOW_TITLE,  # 창 제목
        running.url,  # 로컬 서버 화면
        width=width,  # 가로
        height=height,  # 세로
        min_size=(720, 480),  # 너무 작게 줄이지 못하게
        background_color=window_background(running.settings.theme()),  # 첫 배경색
    )  # 창 등록
    webview.start(private_mode=True)  # 창 실행 (닫힐 때까지 대기). 쿠키·저장소를 디스크에 남기지 않음


def main(argv=None) -> int:
    """실행 옵션을 읽고 서버와 화면을 띄운다. 종료 코드를 돌려준다."""
    parser = argparse.ArgumentParser(prog="getip.desktop", description="getIP 지도 화면")  # 옵션 정의
    parser.add_argument("--browser", action="store_true", help="전용 창 대신 기본 브라우저로 열기 (개발용)")  # 브라우저 모드
    args = parser.parse_args(argv)  # 옵션 읽기

    try:
        running = server.start()  # 로컬 서버 시작 (127.0.0.1, 임의 포트)
    except RuntimeError as exc:  # 시작 실패
        print(f"[!] {exc}", file=sys.stderr)  # 사유 출력
        return 1  # 실패 코드
    try:
        if args.browser:  # 개발 모드
            run_browser(running)  # 브라우저 탭
        elif webview2_available():  # 기본: WebView2가 있으면
            run_window(running)  # 전용 창
        else:  # WebView2 없음
            run_browser_fallback(running)  # 브라우저 + 안내 창
    finally:
        running.stop()  # 창을 닫거나 Ctrl+C를 누르면 서버도 종료
    return 0  # 정상 종료


if __name__ == "__main__":  # 직접 실행된 경우에만
    sys.exit(main())  # 종료 코드 전달
