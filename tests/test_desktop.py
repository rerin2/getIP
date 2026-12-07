"""데스크톱 진입점(getip.desktop) 테스트: WebView2가 없을 때 브라우저로 대체하는 흐름. 실제 창·서버는 띄우지 않는다."""

import sys  # 운영체제 판별

import pytest  # 건너뛰기 표시

from getip import config, desktop  # 대상


class FakeRunning:
    """server.start()가 돌려주는 실행 중 서버 흉내."""

    def __init__(self):
        self.url = "http://127.0.0.1:1234/"  # 화면 주소
        self.settings = None  # 창 모드에서만 씀
        self.stopped = False  # stop() 호출 여부

    def stop(self):
        self.stopped = True  # 기록


def test_fallback_opens_browser_then_waits_for_notice():
    events = []  # 일어난 순서
    desktop.run_browser_fallback(FakeRunning(), notify=lambda text: events.append(("notify", text)),
                                 open_url=lambda url: events.append(("open", url)))  # 가짜 브라우저·안내 창
    assert events[0] == ("open", "http://127.0.0.1:1234/")  # 브라우저를 먼저 열고
    assert events[1][0] == "notify" and config.WEBVIEW2_URL in events[1][1]  # 설치 안내 창 (닫히면 돌아옴)


def test_main_uses_fallback_without_webview2(monkeypatch):
    running = FakeRunning()  # 가짜 서버
    calls = []  # 어떤 화면이 쓰였는지
    monkeypatch.setattr(desktop.server, "start", lambda: running)  # 서버 대신
    monkeypatch.setattr(desktop, "webview2_available", lambda: False)  # WebView2 없는 PC
    monkeypatch.setattr(desktop, "run_window", lambda r: calls.append("window"))  # 창
    monkeypatch.setattr(desktop, "run_browser_fallback", lambda r: calls.append("fallback"))  # 대체
    assert desktop.main([]) == 0 and calls == ["fallback"] and running.stopped  # 대체 후 서버 정리


def test_main_uses_window_with_webview2(monkeypatch):
    running = FakeRunning()  # 가짜 서버
    calls = []  # 어떤 화면이 쓰였는지
    monkeypatch.setattr(desktop.server, "start", lambda: running)  # 서버 대신
    monkeypatch.setattr(desktop, "webview2_available", lambda: True)  # 정상 PC
    monkeypatch.setattr(desktop, "run_window", lambda r: calls.append("window"))  # 창
    assert desktop.main([]) == 0 and calls == ["window"] and running.stopped  # 창 후 서버 정리


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 전용 (WebView2)")
def test_webview2_detected_on_this_pc():
    assert desktop.webview2_available()  # 개발 PC에는 WebView2가 있음 (Windows 11 기본 포함)
